"""A scripted stand-in for ChatOllama: responses are queued per output schema."""
import json
from types import SimpleNamespace


class FakeLLM:
    def __init__(self, **queues):
        self.queues = {k: list(v) for k, v in queues.items()}  # schema title -> list of responses
        self.calls = []

    def bind(self, format):
        return SimpleNamespace(invoke=lambda prompt: self._next(format["title"], prompt))

    def invoke(self, prompt):  # unstructured call (summarize)
        self.calls.append(("text", prompt))
        return SimpleNamespace(content="Summary of the source.")

    def _next(self, title, prompt):
        self.calls.append((title, prompt))
        queue = self.queues[title]
        item = queue.pop(0) if len(queue) > 1 else queue[0]  # last response repeats
        return SimpleNamespace(content=item if isinstance(item, str) else json.dumps(item))


PLAN = {"sub_questions": [
    {"question": "What is ReAct prompting?", "tool": "arxiv_search", "query": "ReAct reasoning acting"},
    {"question": "What is LangGraph?", "tool": "wikipedia_search", "query": "LangGraph"},
    {"question": "Which country had the largest GDP in 2020?", "tool": "sql_query",
     "query": "select country from synthetic_country_stats where year = 2020 order by gdp_billion_eur desc limit 1"},
]}
GOOD = {"thought": "answers it", "verdict": "good"}
REPORT = {
    "summary": [{"text": "ReAct mixes reasoning and acting.", "sources": [1]}],
    "sections": [
        {"sub_question": "What is ReAct prompting?", "claims": [{"text": "ReAct interleaves thoughts and tool calls.", "sources": [1]}]},
        {"sub_question": "What is LangGraph?", "claims": [{"text": "LangGraph builds agent graphs.", "sources": [2]}]},
        {"sub_question": "Which country had the largest GDP in 2020?", "claims": [{"text": "Avalia (synthetic data).", "sources": [3]}]},
    ],
    "open_questions": ["How well does it scale?"],
}
NO_ISSUES = {"issues": []}
