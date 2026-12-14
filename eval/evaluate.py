"""Run the agent on every evaluation question and measure it. Writes eval/results/eval-<time>.{json,md}."""
import csv
import json
import time
import uuid
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from agent.llm import ask, get_llm
from agent.memory import get_pool, research

HERE = Path(__file__).parent


class FactCheck(BaseModel):
    evidence: str  # the report sentence relied on, or "" if none
    present: bool


def claim_stats(state: dict) -> tuple[int, int]:
    """(claims with a valid source, all claims) for one finished run."""
    valid = {s["id"] for f in state["findings"] for s in f["sources"]}
    flagged = {i["claim"] for i in state.get("issues", [])}
    report = state["report"]
    claims = report["summary"] + [c for sec in report["sections"] for c in sec["claims"]]
    ok = sum(bool(set(c["sources"]) & valid) and c["text"] not in flagged for c in claims)
    return ok, len(claims)


def compare_times(agent_seconds: dict[int, float], manual_minutes: dict[int, float]) -> list[dict]:
    rows = []
    for qid, minutes in sorted(manual_minutes.items()):
        if qid in agent_seconds:
            agent_min = agent_seconds[qid] / 60
            rows.append({"id": qid, "manual_min": minutes, "agent_min": round(agent_min, 1),
                         "difference_min": round(minutes - agent_min, 1),
                         "agent_share_of_manual": round(agent_min / minutes, 2) if minutes else None})
    return rows


def check_facts(llm, report: str, facts: list[str]) -> list[dict]:
    return [{"fact": fact, **ask(llm, FactCheck, (
        f"Report:\n{report}\n\nDoes the report state this fact (same meaning, wording may differ)?\n"
        f"Fact: {fact}\nQuote the sentence you rely on as evidence, or leave it empty.")).model_dump()}
        for fact in facts]


def main() -> None:
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    manual_path = HERE / "manual_times.csv"
    manual = {int(r["id"]): float(r["minutes"]) for r in csv.DictReader(manual_path.open())} \
        if manual_path.exists() else {}
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = HERE / "results"
    raw_dir = out_dir / "raw" / stamp
    raw_dir.mkdir(parents=True, exist_ok=True)
    llm = get_llm()
    rows, checks, seconds = [], [], {}
    with get_pool() as pool:
        for q in questions:
            start = time.perf_counter()
            try:
                state = research(q["question"], f"eval-{uuid.uuid4().hex}", llm, pool)
            except Exception as e:  # a failed question is a result too
                rows.append({"id": q["id"], "error": f"{type(e).__name__}: {e}"})
                print(f"q{q['id']}: FAILED {e}")
                continue
            seconds[q["id"]] = time.perf_counter() - start
            (raw_dir / f"q{q['id']}.md").write_text(state["markdown"], encoding="utf-8")
            (raw_dir / f"q{q['id']}.log").write_text("\n".join(state["log"]), encoding="utf-8")
            (raw_dir / f"q{q['id']}.sources.json").write_text(json.dumps(state["findings"], indent=2), encoding="utf-8")
            facts = check_facts(llm, state["markdown"], q["key_facts"])
            checks += [{"id": q["id"], **f} for f in facts]
            ok, total = claim_stats(state)
            rows.append({"id": q["id"], "seconds": round(seconds[q["id"]], 1),
                         "fact_coverage": round(sum(f["present"] for f in facts) / len(facts), 2),
                         "sourced_claims": ok, "claims": total,
                         "self_corrections": sum(e.startswith("self-correction") for e in state["log"])})
            print(rows[-1])
    done = [r for r in rows if "error" not in r]
    summary = {
        "questions": len(questions), "failed": len(rows) - len(done),
        "mean_fact_coverage": round(sum(r["fact_coverage"] for r in done) / len(done), 2) if done else None,
        "sourced_claim_share": round(sum(r["sourced_claims"] for r in done) / max(1, sum(r["claims"] for r in done)), 2),
        "mean_self_corrections": round(sum(r["self_corrections"] for r in done) / len(done), 2) if done else None,
        "mean_seconds": round(sum(r["seconds"] for r in done) / len(done), 1) if done else None,
    }
    times = compare_times(seconds, manual)
    result = {"run": stamp, "summary": summary, "questions": rows, "time_comparison": times}
    (out_dir / f"eval-{stamp}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    with (raw_dir / "fact_checks.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, ["id", "fact", "present", "evidence"])
        writer.writeheader()
        writer.writerows(checks)
    print(json.dumps(summary, indent=2))
    print(json.dumps(times, indent=2))


if __name__ == "__main__":
    main()
