# Research report agent

Ask a research question and get back a Markdown report in which every claim links to its source.
Four agents share the work: a planner splits the question, a researcher gathers evidence in a ReAct
loop (reason, act, observe, retry), a writer drafts the report and a reviewer checks every claim
against its cited source. Everything runs locally and free: Ollama for the language model,
PostgreSQL for agent memory, Wikipedia and arXiv through their official APIs.

## Problem

Answering a research question means searching several places, reading, keeping track of where each
fact came from and writing it up. This project automates that loop and measures how well it does it,
including where it fails.

## Architecture

```mermaid
graph TD
    start([question + session history]) --> planner
    planner -->|3-5 sub-questions, one tool each| researcher
    researcher -->|next sub-question| researcher
    researcher -->|all researched| writer
    writer --> reviewer
    reviewer -->|unsupported claims, first time| writer
    reviewer -->|clean, or already revised once| finish
    finish --> done([Markdown report])
```

| Part | What it does | Code |
|---|---|---|
| Planner | Splits the question into 3–5 sub-questions and picks a tool for each | `agent/graph.py`, prompt in `prompts/planner.md` |
| Researcher | Per sub-question: call the tool, reflect on the result, retry with a better tool or query (max 3 tries), log every retry | `agent/graph.py` |
| Tools | `wikipedia_search`, `arxiv_search`, `sql_query` (read-only DuckDB, synthetic data), `summarize` | `agent/tools.py` |
| Writer | Structured report: claims, each citing source ids | `agent/graph.py` |
| Reviewer | Code check: every claim cites a real source. LLM check: the source supports the claim. The writer fixes flagged claims once | `agent/graph.py` |
| Memory | Postgres checkpoints per run, conversation history per session ([why both](docs/memory.md)) | `agent/memory.py` |
| API | Background jobs with status polling and follow-ups | `api/main.py` |

All LLM outputs are JSON validated by pydantic (`agent/schemas.py`); an invalid answer gets one retry
with the error message. The Markdown, including source titles and URLs, is assembled by code, so the
model cannot invent a citation. Sub-questions without sources are reported as
"No reliable source was found".

## Example report

An unedited report from the evaluation run: [docs/example-report.md](docs/example-report.md)
(question 6, the CAP theorem). It shows the typical shape: correct, cited claims, some repetition
between sections, and one sub-question answered with "No reliable source was found".

## Evaluation

One run on 2026-12-14: `qwen3:8b` through Ollama on a laptop RTX 3050 (6 GB), 10 questions with
4 key facts each (`eval/questions.json`). The questions and the answer key were written alongside
the agent, not independently of it, so the scores may be optimistic. Method: [eval/README.md](eval/README.md).
Raw numbers: `eval/results/eval-20261214-161301.json`, judge verdicts: `eval/results/fact_checks-20261214-161301.csv`.

| Metric | Result |
|---|---|
| Questions completed | 10 of 10, no crashes |
| Fact coverage, as judged by the model | 23 of 40 key facts (58%) |
| Fact coverage after a manual check of the judge's 23 "yes" verdicts | 21 of 40 (52%); 18 of 40 (45%) counting 3 generous verdicts as misses |
| Claims citing a retrieved source, not flagged by the reviewer | 80 of 81 (99%) |
| Self-corrections (retries with a new query or tool) | 21 in total, 2.1 per question (range 0–6) |
| Time per report | 183 s on average (range 105–302 s) |

What the numbers hide:

- **Sourced does not mean correct.** On question 10 the report gives Galvorn's renewable share as 0.697;
  the database says 0.722. The claim cites the right source, so it counts as sourced, and the reviewer
  did not catch the wrong number.
- **The reflection step can be too strict.** On question 4 (PostgreSQL) Wikipedia returned the PostgreSQL
  article, but the researcher judged the results too general and retried 6 times across its 3 sub-questions, so the report says
  "No reliable source was found" for every sub-question: honest, but a 0% answer.
- **The judge is lenient.** It marked 2 facts present that the report never states (a GDP figure, low-rank
  matrices in LoRA). That is why the manually checked figure is given next to the judged one.
- All 4 author-and-year facts (Yao 2022, Gilbert & Lynch 2002, Wei 2022, Hu 2021) were missed. For
  chain-of-thought and LoRA the arXiv search returned newer follow-up papers instead of the original;
  for ReAct it found the original paper, but the report left out authors and year, and it also cited an
  unrelated robotics paper that happens to be called "REACT".

### 5 research jobs at once

`eval/concurrency.py` sent questions 1–5 to the API at the same time (2 job workers).
Result: `eval/results/concurrency-20261214-170038.json`.

| | Result |
|---|---|
| Completed | 5 of 5, no errors |
| Total time | 862 s |
| Waiting in the queue | 0 s for the first 2 jobs, 403–604 s for the other 3 |
| Run time per job | 199–405 s |

The same 5 questions took 820 s one after another in the evaluation run. Running 2 jobs side by side
gave no speed-up: both share one GPU, so each job ran about 1.7–3 times slower. On this hardware one
worker would do as well; more workers only help with more GPU capacity.

## Agent vs manual research time

Not measured. The comparison needs stopwatch times for 5 questions researched by hand
(`eval/manual_times.csv`, template in `eval/manual_times.example.csv`); `python -m eval.evaluate`
then adds the comparison. The agent's side is known: 183 s per report on average.

## How to run

Requirements: Python 3.14, [Ollama](https://ollama.com), PostgreSQL 18 (local install or Docker).

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
ollama pull qwen3:8b
.\.venv\Scripts\python scripts\make_stats_db.py
```

Database (both listen on port 5440):

```powershell
.\scripts\local_pg.ps1                  # installed PostgreSQL, data kept in .\data\pg
docker compose up -d postgres           # or Docker
```

Use it:

```powershell
.\.venv\Scripts\python -m agent "How does retrieval-augmented generation reduce hallucinations?" --session demo
.\.venv\Scripts\python -m agent "Which papers evaluate it?" --session demo      # follow-up, same session
.\.venv\Scripts\uvicorn api.main:app                                         # REST API on :8000, docs at /docs
.\.venv\Scripts\python -m pytest -q                                          # tests, everything external mocked
```

Everything in Docker (PostgreSQL and the API; Ollama stays on the host for the GPU):

```powershell
docker compose up -d --build            # API on http://localhost:8000, docs at /docs
```

Tested on 2026-12-14: one research job through the containerised API finished in 181 s with a cited report.

API: `POST /research` → `GET /research/{id}` (status) → `GET /research/{id}/report`;
`POST /research/{id}/follow-up` asks a follow-up in the same session.

## Limitations

- A small local model (8B parameters) plans, writes and reviews. It is slower and less careful than
  large hosted models, and the reviewer is the same model that wrote the report.
- Only two outside sources: Wikipedia (general knowledge) and arXiv (paper abstracts, not full texts).
- The SQL database holds synthetic data about fictional countries; it shows the tool works, it does
  not answer real-world questions ([docs/data.md](docs/data.md)).
- Calls to Wikipedia and arXiv are serialised (one at a time, 3 s between arXiv calls) to respect the API terms,
  so parallel jobs wait for each other at the tools; Ollama also queues requests from parallel jobs.
- Jobs run in the API process: a restart marks running jobs as failed.

## Sources, licences and terms

| Item | Licence / terms |
|---|---|
| `qwen3:8b` via the [Ollama library](https://ollama.com/library/qwen3) | Apache 2.0 |
| Wikipedia text | CC BY-SA 4.0; reports link every article used |
| arXiv metadata | CC0; only titles, authors and abstracts are used, linked to the abstract page |
| Python packages | open source, see `requirements.txt` |
| Synthetic statistics | written for this project |

How the project follows the Wikipedia and arXiv API terms: [docs/api-terms.md](docs/api-terms.md).
This project uses the public arXiv API and is not affiliated with or endorsed by arXiv.
