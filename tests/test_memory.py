"""Needs PostgreSQL (DATABASE_URL); skipped when it is not reachable."""
import uuid

import psycopg
import pytest

from agent import config
from agent import graph as g
from agent import memory
from tests.fakes import GOOD, NO_ISSUES, PLAN, REPORT, FakeLLM
from tests.test_graph import fake_tool

try:
    psycopg.connect(config.DATABASE_URL, connect_timeout=3).close()
except psycopg.OperationalError:
    pytest.skip("PostgreSQL not reachable", allow_module_level=True)


@pytest.fixture(scope="module")
def pool():
    with memory.get_pool() as p:
        yield p


@pytest.fixture
def llm(monkeypatch):
    monkeypatch.setattr(g, "run_tool", fake_tool({}))
    monkeypatch.setattr(g, "planner_prompt", lambda: "Plan: {question}\nEarlier: {history}\n{tools}")
    return FakeLLM(Plan=[PLAN], Reflection=[GOOD], Report=[REPORT], Review=[NO_ISSUES])


def prompts(llm, title):
    return [p for t, p in llm.calls if t == title]


def test_follow_up_uses_earlier_context(pool, llm):
    session = uuid.uuid4().hex
    memory.research("How does ReAct prompting work?", session, llm, pool)
    llm.calls.clear()
    memory.research("Which papers extend it?", session, llm, pool)
    planner, writer = prompts(llm, "Plan")[0], prompts(llm, "Report")[0]
    for prompt in (planner, writer):
        assert "Earlier question: How does ReAct prompting work?" in prompt
        assert "ReAct interleaves thoughts and tool calls." in prompt  # text of the earlier report


def test_other_session_does_not_see_context(pool, llm):
    memory.research("How does ReAct prompting work?", uuid.uuid4().hex, llm, pool)
    llm.calls.clear()
    memory.research("Which papers extend it?", uuid.uuid4().hex, llm, pool)
    assert "Earlier question" not in prompts(llm, "Plan")[0]


def test_run_state_is_checkpointed(pool, llm):
    out = memory.research("How does ReAct prompting work?", uuid.uuid4().hex, llm, pool)
    graph = g.build_graph(llm, checkpointer=memory.PostgresSaver(pool))
    saved = graph.get_state({"configurable": {"thread_id": out["run_id"]}})
    assert saved.values["markdown"] == out["markdown"]
    steps = list(graph.get_state_history({"configurable": {"thread_id": out["run_id"]}}))
    assert len(steps) > 5  # one checkpoint per node execution
