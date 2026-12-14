# Evaluation

Files Hemant writes (copy the `.example` files):

- `questions.json`: 10 questions, each with the key facts a good answer must contain.
- `manual_times.csv`: stopwatch minutes for 5 of them, researched without the agent and before seeing its answers.

Scripts (need Ollama, PostgreSQL, `CONTACT_EMAIL` in `.env` and the planner prompt):

```powershell
.\.venv\Scripts\python -m eval.evaluate          # all metrics; writes eval/results/
.\.venv\Scripts\uvicorn api.main:app             # in one terminal, then:
.\.venv\Scripts\python -m eval.concurrency       # 5 jobs at once through the API
```

## Metrics

| Metric | How it is measured |
|---|---|
| Fact coverage | For each key fact, the local model answers "does the report state this?" (yes/no plus the sentence it relied on). Share of facts marked yes. Every verdict is saved in `fact_checks.csv` for manual spot checks. |
| Claims with a valid source | Claims citing at least one retrieved source and not flagged by the reviewer, divided by all claims. |
| Self-corrections | Retry entries in the run log (`self-correction ...`). |
| Time per report | Wall-clock seconds for one `research()` call. |
| Agent vs manual time | Agent seconds vs Hemant's stopwatch minutes for the same 5 questions. |

Known weakness: the fact judge is the same small local model that wrote the report.
