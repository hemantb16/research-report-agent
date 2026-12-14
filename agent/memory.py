"""PostgreSQL memory.

- Checkpoints (LangGraph PostgresSaver): the full graph state after every node, per run (thread_id).
  Used to resume or inspect a run.
- Conversation history (our table): question and final report per turn, per session.
  Used as context for follow-up questions.
"""
import uuid

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from agent import config

HISTORY_TURNS = 3
HISTORY_CHARS = 2000  # shortcut: earlier reports are cut, not summarized; summarize them if follow-ups lose detail

SCHEMA = """
create table if not exists conversation_history (
    id bigserial primary key,
    session_id text not null,
    question text not null,
    report text not null,
    created_at timestamptz not null default now()
);
create index if not exists conversation_history_session on conversation_history (session_id, id);
"""


def get_pool(url: str = config.DATABASE_URL) -> ConnectionPool:
    # autocommit and dict rows are what PostgresSaver expects; max_size covers parallel jobs.
    pool = ConnectionPool(url, max_size=10, open=True,
                          kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    PostgresSaver(pool).setup()
    with pool.connection() as con:
        for statement in SCHEMA.split(";")[:-1]:
            con.execute(statement)
    return pool


def get_history(pool: ConnectionPool, session_id: str) -> str:
    with pool.connection() as con:
        rows = con.execute(
            "select question, report from conversation_history where session_id = %s order by id desc limit %s",
            (session_id, HISTORY_TURNS)).fetchall()
    return "\n\n".join(f"Earlier question: {r['question']}\nEarlier report:\n{r['report'][:HISTORY_CHARS]}"
                       for r in reversed(rows))


def add_turn(pool: ConnectionPool, session_id: str, question: str, report: str) -> None:
    with pool.connection() as con:
        con.execute("insert into conversation_history (session_id, question, report) values (%s, %s, %s)",
                    (session_id, question, report))


def research(question: str, session_id: str, llm, pool: ConnectionPool, run_id: str | None = None) -> dict:
    """One research run: load session history, run the graph with checkpoints, store the turn."""
    from agent.graph import build_graph  # avoids a circular import for callers that only need memory

    run_id = run_id or uuid.uuid4().hex
    graph = build_graph(llm, checkpointer=PostgresSaver(pool))
    state = graph.invoke({"question": question, "history": get_history(pool, session_id)},
                         {"configurable": {"thread_id": run_id}})
    add_turn(pool, session_id, question, state["markdown"])
    return {**state, "run_id": run_id}
