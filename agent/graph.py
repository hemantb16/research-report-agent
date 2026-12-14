"""The agent graph: planner -> researcher (once per sub-question) -> writer -> reviewer -> writer (once) -> end."""
import logging
import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from agent import config, tools
from agent.llm import ask
from agent.schemas import Plan, Reflection, Report, Review

log = logging.getLogger("agent")

MAX_ATTEMPTS = 3  # tool calls per sub-question, including retries
MAX_SOURCES = 3   # sources kept per sub-question

TOOL_DESCRIPTIONS = """- wikipedia_search: general knowledge, definitions, history, people, places (search terms)
- arxiv_search: scientific papers and recent research (search terms)
- sql_query: one DuckDB SELECT on table synthetic_country_stats(country, year, population_millions, gdp_billion_eur, renewable_energy_share); SYNTHETIC data about fictional countries only"""


class State(TypedDict, total=False):
    question: str
    history: str                                   # earlier turns of this conversation (step 4)
    plan: list[dict]
    current: int                                   # index of the sub-question being researched
    findings: list[dict]                           # one per sub-question: question, tool, sources
    report: dict
    issues: list[dict]
    revised: bool
    log: Annotated[list[str], operator.add]        # self-corrections and tool errors; appended by nodes
    markdown: str


def run_tool(name: str, query: str) -> list[dict]:
    fn = {"wikipedia_search": tools.wikipedia_search, "arxiv_search": tools.arxiv_search,
          "sql_query": tools.sql_query}[name]
    return fn(query)


def planner_prompt() -> str:
    text = (config.ROOT / "prompts" / "planner.md").read_text(encoding="utf-8")
    if text.startswith("TODO"):
        raise RuntimeError("prompts/planner.md is still the placeholder: write the planner prompt first")
    return text


def format_sources(findings: list[dict]) -> str:
    return "\n\n".join(
        f"Sub-question: {f['question']}\n" + ("\n".join(
            f"[S{s['id']}] {s['title']} ({s['url']}): {s['text']}" for s in f["sources"]) or "NO SOURCES FOUND")
        for f in findings)


def build_graph(llm, checkpointer=None, template: str | None = None):
    def planner(state: State) -> State:
        prompt = (template or planner_prompt()).replace("{question}", state["question"]) \
            .replace("{history}", state.get("history", "")).replace("{tools}", TOOL_DESCRIPTIONS)
        plan = ask(llm, Plan, prompt)
        return {"plan": [s.model_dump() for s in plan.sub_questions], "current": 0, "findings": [],
                "revised": False, "log": [f"plan: {len(plan.sub_questions)} sub-questions"]}

    def researcher(state: State) -> State:
        """ReAct loop for one sub-question: act (tool call), observe, reflect, then retry or stop."""
        sub = state["plan"][state["current"]]
        tool, query, events, kept = sub["tool"], sub["query"], [], []
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                observation = run_tool(tool, query)                                       # act
            except tools.ToolError as e:
                observation, error = [], str(e)
                events.append(f"tool error: {tool}({query!r}): {e}")
            else:
                error = ""
            shown = "\n".join(f"- {s['title']}: {s['text'][:800]}" for s in observation) or f"No results. {error}"
            thought = ask(llm, Reflection, (                                              # reflect
                f"Sub-question: {sub['question']}\nTool call: {tool}({query!r})\nResults:\n{shown}\n\n"
                f"Do these results answer the sub-question? verdict 'good' if yes; 'retry' with a better "
                f"next_tool and next_query if not (attempt {attempt} of {MAX_ATTEMPTS}); 'give_up' if no "
                f"tool can answer it.\nTools:\n{TOOL_DESCRIPTIONS}"))
            if thought.verdict == "good" and observation:
                kept = observation[:MAX_SOURCES]
                break
            if thought.verdict == "give_up" or attempt == MAX_ATTEMPTS:
                events.append(f"no reliable source: {sub['question']!r} ({thought.thought})")
                break
            new_tool, new_query = thought.next_tool or tool, thought.next_query or query
            events.append(f"self-correction {attempt}: {tool}({query!r}) -> {new_tool}({new_query!r}): {thought.thought}")
            tool, query = new_tool, new_query
        known = {s["url"]: s["id"] for f in state["findings"] for s in f["sources"]}  # same URL keeps its id
        sources, next_id = [], max(known.values(), default=0) + 1
        for s in kept:
            if not s["url"].startswith("local://"):  # tables stay verbatim; long text is summarized
                s = tools.summarize(s, sub["question"], llm)
                if s["text"] == "NOTHING RELEVANT":
                    continue
            if s["url"] not in known:
                known[s["url"]] = next_id
                next_id += 1
            sources.append({**s, "id": known[s["url"]]})
        for e in events:
            log.info(e)
        finding = {"question": sub["question"], "tool": tool, "sources": sources}
        return {"findings": state["findings"] + [finding], "current": state["current"] + 1, "log": events}

    def writer(state: State) -> State:
        fix = ""
        if state.get("issues"):
            fix = "\n\nA reviewer flagged these claims. Remove each one or fix it so the cited source supports it:\n" + \
                  "\n".join(f"- {i['claim']}: {i['reason']}" for i in state["issues"])
            fix += f"\n\nPrevious report:\n{state['report']}"
        report = ask(llm, Report, (
            f"Write a research report answering: {state['question']}\n"
            f"Earlier conversation:\n{state.get('history') or 'none'}\n\n"
            f"Use ONLY the sources below. Every claim is one sentence and cites the ids of the sources "
            f"that state it. The summary has 2 to 4 claims that answer the question directly. "
            f"Write one section per sub-question, in the same order. If a sub-question has no sources, "
            f"give it no claims. List what remains unanswered as open questions.\n\n"
            f"{format_sources(state['findings'])}{fix}"))
        return {"report": report.model_dump(), "revised": bool(state.get("issues")), "issues": []}

    def reviewer(state: State) -> State:
        valid = {s["id"] for f in state["findings"] for s in f["sources"]}
        claims = [c for c in state["report"]["summary"]] + \
                 [c for sec in state["report"]["sections"] for c in sec["claims"]]
        issues = [{"claim": c["text"], "reason": "no valid source cited"}
                  for c in claims if not c["sources"] or not set(c["sources"]) <= valid]
        if claims:
            listed = "\n".join(f"- {c['text']} [cites {', '.join(f'S{i}' for i in c['sources'])}]" for c in claims)
            review = ask(llm, Review, (
                f"Check each claim against the sources it cites. Report only claims that the cited sources "
                f"do not support. Return an empty list if all are supported.\n\nClaims:\n{listed}\n\n"
                f"Sources:\n{format_sources(state['findings'])}"))
            issues += [i.model_dump() for i in review.issues]
        return {"issues": issues, "log": [f"reviewer flagged: {i['claim']!r}: {i['reason']}" for i in issues]}

    def finish(state: State) -> State:
        return {"markdown": render(state)}

    g = StateGraph(State)
    for name, fn in [("planner", planner), ("researcher", researcher), ("writer", writer),
                     ("reviewer", reviewer), ("finish", finish)]:
        g.add_node(name, fn)
    g.add_edge(START, "planner")
    g.add_edge("planner", "researcher")
    g.add_conditional_edges("researcher", lambda s: "researcher" if s["current"] < len(s["plan"]) else "writer",
                            ["researcher", "writer"])
    g.add_edge("writer", "reviewer")
    g.add_conditional_edges("reviewer", lambda s: "writer" if s["issues"] and not s["revised"] else "finish",
                            ["writer", "finish"])
    g.add_edge("finish", END)
    return g.compile(checkpointer=checkpointer)


def render(state: State) -> str:
    """Markdown is built here, not by the LLM, so source titles and URLs are always the real ones."""
    sources = {s["id"]: s for f in state["findings"] for s in f["sources"]}
    flagged = {i["claim"] for i in state.get("issues", [])}

    def claim(c: dict) -> str:
        cited = [i for i in c["sources"] if i in sources]
        mark = " (unsupported: no valid source)" if not cited else " (flagged by reviewer)" if c["text"] in flagged else ""
        return " ".join([c["text"], *(f"[S{i}]" for i in cited)]) + mark

    report = state["report"]
    out = [f"# {state['question']}", "", "## Summary", ""]
    out += [f"- {claim(c)}" for c in report["summary"]] or ["No reliable sources were found for this question."]
    out += ["", "## Findings"]
    sections = {s["sub_question"]: s for s in report["sections"]}
    for i, f in enumerate(state["findings"]):
        sec = sections.get(f["question"]) or (report["sections"][i] if i < len(report["sections"]) else None)
        out += ["", f"### {f['question']}", ""]
        if not f["sources"] or not sec or not sec["claims"]:
            out.append("No reliable source was found for this sub-question.")
        else:
            out += [f"- {claim(c)}" for c in sec["claims"]]
    out += ["", "## Sources", ""]
    report_claims = report["summary"] + [c for sec in report["sections"] for c in sec["claims"]]
    cited = sorted({i for c in report_claims for i in c["sources"] if i in sources})
    out += [f"- [S{i}] [{sources[i]['title']}]({sources[i]['url']})" for i in cited] or ["None."]
    out += ["", "## Open questions", ""]
    out += [f"- {q}" for q in report["open_questions"]] or ["None."]
    return "\n".join(out) + "\n"
