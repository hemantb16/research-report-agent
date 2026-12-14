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

_Not generated yet: needs the planner prompt and a contact e-mail for the Wikipedia User-Agent._

## Evaluation

_Not run yet._ The evaluation uses 10 questions with an answer key written by hand
(`eval/questions.json`); metrics and method are in [eval/README.md](eval/README.md).

| Metric | Result |
|---|---|
| Fact coverage | not run yet |
| Claims with a valid source | not run yet |
| Self-corrections per run | not run yet |
| Time per report | not run yet |
| 5 research jobs at once | not run yet |

## Agent vs manual research time

_Not run yet._ Compares the agent's time with stopwatch times for 5 questions researched by hand.

## How to run

Requirements: Python 3.14, [Ollama](https://ollama.com), PostgreSQL 18 (local install or Docker).

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env                  # put your contact e-mail in CONTACT_EMAIL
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
