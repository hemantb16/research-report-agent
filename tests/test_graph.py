import pytest

from agent import graph as g
from agent import tools
from agent.llm import LLMOutputError, ask
from agent.schemas import Plan
from tests.fakes import GOOD, NO_ISSUES, PLAN, REPORT, FakeLLM

TEMPLATE = "Plan: {question} {history} {tools}"


def fake_tool(results):
    """results: dict (tool, query) -> list of sources, default one source per tool."""
    def run(name, query):
        if (name, query) in results:
            value = results[(name, query)]
            if isinstance(value, Exception):
                raise value
            return value
        return [{"title": f"{name} result", "url": f"https://example.org/{name}", "text": "text"}]
    return run


def run(llm, monkeypatch, results=None, question="How do agents work?"):
    monkeypatch.setattr(g, "run_tool", fake_tool(results or {}))
    return g.build_graph(llm, template=TEMPLATE).invoke({"question": question})


def test_happy_path_builds_cited_report(monkeypatch):
    llm = FakeLLM(Plan=[PLAN], Reflection=[GOOD], Report=[REPORT], Review=[NO_ISSUES])
    out = run(llm, monkeypatch)
    md = out["markdown"]
    assert "ReAct interleaves thoughts and tool calls. [S1]" in md
    assert "- [S2] [wikipedia_search result](https://example.org/wikipedia_search)" in md
    assert "(unsupported" not in md and not out["revised"]
    assert [t for t, _ in llm.calls].count("Report") == 1


def test_poor_result_triggers_logged_self_correction(monkeypatch):
    retry = {"thought": "empty, try broader terms", "verdict": "retry",
             "next_tool": "wikipedia_search", "next_query": "ReAct"}
    llm = FakeLLM(Plan=[PLAN], Reflection=[retry, GOOD], Report=[REPORT], Review=[NO_ISSUES])
    out = run(llm, monkeypatch, {("arxiv_search", "ReAct reasoning acting"): []})
    corrections = [e for e in out["log"] if e.startswith("self-correction")]
    assert corrections == ["self-correction 1: arxiv_search('ReAct reasoning acting') -> "
                           "wikipedia_search('ReAct'): empty, try broader terms"]
    assert out["findings"][0]["tool"] == "wikipedia_search"


def test_tool_error_is_logged_and_retried(monkeypatch):
    retry = {"thought": "error", "verdict": "retry"}
    llm = FakeLLM(Plan=[PLAN], Reflection=[retry, GOOD], Report=[REPORT], Review=[NO_ISSUES])
    calls = iter([tools.ToolError("HTTP 503")])

    def flaky(name, query):
        if name == "arxiv_search" and (err := next(calls, None)):
            raise err
        return [{"title": "t", "url": "https://example.org/x", "text": "x"}]
    monkeypatch.setattr(g, "run_tool", flaky)
    out = g.build_graph(llm, template=TEMPLATE).invoke({"question": "q?"})
    assert any(e.startswith("tool error: arxiv_search") for e in out["log"])
    assert out["findings"][0]["sources"]


def test_nothing_found_is_stated_in_report(monkeypatch):
    give_up = {"thought": "no tool covers this", "verdict": "give_up"}
    report = {**REPORT, "sections": [{**REPORT["sections"][0], "claims": []}] + REPORT["sections"][1:]}
    llm = FakeLLM(Plan=[PLAN], Reflection=[give_up, GOOD], Report=[report], Review=[NO_ISSUES])
    out = run(llm, monkeypatch, {("arxiv_search", "ReAct reasoning acting"): []})
    assert out["findings"][0]["sources"] == []
    assert "### What is ReAct prompting?\n\nNo reliable source was found for this sub-question." in out["markdown"]


def test_reviewer_flags_and_writer_fixes_once(monkeypatch):
    bad = {**REPORT, "summary": [{"text": "Made-up claim.", "sources": []}]}
    flagged = {"issues": [{"claim": "LangGraph builds agent graphs.", "reason": "not in source"}]}
    llm = FakeLLM(Plan=[PLAN], Reflection=[GOOD], Report=[bad, bad], Review=[flagged, flagged])
    out = run(llm, monkeypatch)
    assert [t for t, _ in llm.calls].count("Report") == 2  # one fix, not more
    assert "not in source" in [p for t, p in llm.calls if t == "Report"][1]  # fix prompt names the issue
    assert "Made-up claim. (unsupported: no valid source)" in out["markdown"]
    assert "LangGraph builds agent graphs. [S2] (flagged by reviewer)" in out["markdown"]
    assert out["revised"]


def test_invalid_structured_output_is_retried_once():
    llm = FakeLLM(Plan=["not json", PLAN])
    assert len(ask(llm, Plan, "plan").sub_questions) == 3
    assert "Your previous answer was invalid" in llm.calls[1][1]


def test_invalid_structured_output_twice_raises():
    llm = FakeLLM(Plan=[{"sub_questions": []}])  # fails min_length every time
    with pytest.raises(LLMOutputError):
        ask(llm, Plan, "plan")


def test_placeholder_planner_prompt_refuses_to_run(monkeypatch, tmp_path):
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "planner.md").write_text("TODO(Hemant): write it")
    monkeypatch.setattr(g.config, "ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="placeholder"):
        g.planner_prompt()


def test_same_url_keeps_one_source_id(monkeypatch):
    plan = {"sub_questions": [{**PLAN["sub_questions"][1], "question": q} for q in ("What is A?", "What is B?", "What is C?")]}
    llm = FakeLLM(Plan=[plan], Reflection=[GOOD], Report=[REPORT], Review=[NO_ISSUES])
    out = run(llm, monkeypatch)
    assert {s["id"] for f in out["findings"] for s in f["sources"]} == {1}


def test_sources_list_only_cited(monkeypatch):
    report = {**REPORT, "summary": [], "sections": REPORT["sections"][:1]}
    llm = FakeLLM(Plan=[PLAN], Reflection=[GOOD], Report=[report], Review=[NO_ISSUES])
    md = run(llm, monkeypatch)["markdown"]
    assert "[S1]" in md.split("## Sources")[1] and "[S2]" not in md.split("## Sources")[1]
