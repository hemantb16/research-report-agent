# Research report agent

A local multi-agent system that answers a research question with a cited Markdown report.
A planner splits the question, a ReAct researcher gathers evidence from Wikipedia, arXiv and a
small local database, a writer drafts the report and a reviewer checks that every claim has a source.

Everything runs locally and for free: Ollama for the language model, PostgreSQL for agent memory.

_Architecture, example report, evaluation and limitations follow in later steps._

## Setup

Requirements: Python 3.14, Ollama, PostgreSQL 18 (installed locally or via Docker).

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # then put your contact e-mail into .env
ollama pull qwen3:8b
```

Database, either way (both listen on port 5440):

```powershell
docker compose up -d postgres     # Docker
.\scripts\local_pg.ps1            # or the locally installed PostgreSQL, data kept in .\data\pg
```

## Model

| Model | Source | Licence |
|---|---|---|
| `qwen3:8b` (Qwen3 8B, Alibaba Qwen team) | [Ollama library](https://ollama.com/library/qwen3) | Apache 2.0 |

`OLLAMA_MODEL` in `.env` switches the model; `qwen3:4b` (also Apache 2.0) fits smaller GPUs.
