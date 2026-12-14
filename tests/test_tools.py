from types import SimpleNamespace

import httpx
import pytest

from agent import tools
from scripts.make_stats_db import build

WIKI_HIT = {"query": {"pages": [
    {"index": 2, "title": "LangGraph", "fullurl": "https://en.wikipedia.org/wiki/LangGraph", "extract": "Second."},
    {"index": 1, "title": "Agent", "fullurl": "https://en.wikipedia.org/wiki/Agent", "extract": "First."},
]}}

ARXIV_FEED = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/abs/2210.03629v3</id><title>ReAct: Synergizing
 Reasoning and Acting</title><summary> We explore LLMs. </summary>
<author><name>Shunyu Yao</name></author><author><name>Jeffrey Zhao</name></author></entry></feed>"""

ARXIV_ERROR = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/api/errors#bad</id><title>Error</title><summary>bad query</summary></entry></feed>"""


def test_wikipedia_returns_sources_in_rank_order_with_user_agent(mock_http):
    reqs = mock_http(lambda r: httpx.Response(200, json=WIKI_HIT))
    result = tools.wikipedia_search("agents")
    assert [s["title"] for s in result] == ["Agent", "LangGraph"]
    assert result[0]["url"] == "https://en.wikipedia.org/wiki/Agent"
    assert reqs[0].headers["User-Agent"].startswith("ResearchReportAgentBot/")


def test_wikipedia_empty_result(mock_http):
    mock_http(lambda r: httpx.Response(200, json={"batchcomplete": True}))
    assert tools.wikipedia_search("zzzz") == []


def test_wikipedia_retries_after_429_then_succeeds(mock_http):
    responses = iter([httpx.Response(429, headers={"Retry-After": "1"}), httpx.Response(200, json=WIKI_HIT)])
    reqs = mock_http(lambda r: next(responses))
    assert len(tools.wikipedia_search("agents")) == 2
    assert len(reqs) == 2


def test_wikipedia_server_error_raises_tool_error(mock_http):
    mock_http(lambda r: httpx.Response(503))
    with pytest.raises(tools.ToolError):
        tools.wikipedia_search("agents")


def test_wikipedia_results_are_cached(mock_http):
    reqs = mock_http(lambda r: httpx.Response(200, json=WIKI_HIT))
    tools.wikipedia_search("agents")
    tools.wikipedia_search("agents")
    assert len(reqs) == 1


def test_arxiv_parses_entries(mock_http):
    mock_http(lambda r: httpx.Response(200, text=ARXIV_FEED))
    [paper] = tools.arxiv_search("react")
    assert paper["title"] == "ReAct: Synergizing Reasoning and Acting"
    assert paper["url"] == "http://arxiv.org/abs/2210.03629v3"
    assert "Shunyu Yao, Jeffrey Zhao" in paper["text"]


def test_arxiv_error_entry_is_not_a_result(mock_http):
    mock_http(lambda r: httpx.Response(200, text=ARXIV_ERROR))
    assert tools.arxiv_search("bad") == []


def test_arxiv_waits_between_requests(mock_http, monkeypatch):
    waits = []
    monkeypatch.setattr(tools, "ARXIV_INTERVAL", 3.0)
    monkeypatch.setattr(tools.time, "sleep", waits.append)
    mock_http(lambda r: httpx.Response(200, text=ARXIV_FEED))
    tools.arxiv_search("one")
    tools.arxiv_search("two")
    assert waits[-1] > 2.5  # second call waited most of the 3 seconds


@pytest.fixture
def stats_db(tmp_path):
    path = tmp_path / "stats.duckdb"
    build(path)
    return path


def test_sql_select_returns_labelled_table(stats_db):
    [result] = tools.sql_query("select country, year from synthetic_country_stats where year = 2020 limit 2", stats_db)
    assert "SYNTHETIC" in result["title"]
    assert result["text"].splitlines()[0] == "country | year"


@pytest.mark.parametrize("sql", [
    "drop table synthetic_country_stats",
    "select 1; drop table synthetic_country_stats",
    "insert into synthetic_country_stats values ('X', 1, 1, 1, 1)",
])
def test_sql_rejects_anything_but_one_select(stats_db, sql):
    with pytest.raises(tools.ToolError):
        tools.sql_query(sql, stats_db)


def test_sql_cannot_read_files(stats_db):
    with pytest.raises(tools.ToolError):
        tools.sql_query("select * from read_csv('requirements.txt')", stats_db)


def test_sql_bad_query_is_tool_error(stats_db):
    with pytest.raises(tools.ToolError):
        tools.sql_query("select nope from synthetic_country_stats", stats_db)


def test_sql_row_limit(stats_db):
    [result] = tools.sql_query("select * from synthetic_country_stats", stats_db)
    assert len(result["text"].splitlines()) == tools.MAX_ROWS + 1


def test_summarize_keeps_source():
    llm = SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content=" Short. "))
    out = tools.summarize({"title": "T", "url": "U", "text": "long text"}, "q", llm)
    assert out == {"title": "T", "url": "U", "text": "Short."}
