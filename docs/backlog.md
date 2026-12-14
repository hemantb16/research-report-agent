# Backlog

Two one-week sprints. Each story is one card on the GitHub Projects board.
Suggested board columns: `Backlog`, `Sprint 1`, `Sprint 2`, `In progress`, `Review`, `Done`.
Suggested labels: `setup`, `tool`, `agent`, `memory`, `api`, `eval`, `ci`, `docs`, `owner:hemant`.

Sizes: S = under half a day, M = about a day, L = two days.

Stories labelled `owner:hemant` are written by Hemant alone; the code side only reviews them.

---

## Sprint 1: a working agent on the command line

Goal: ask a question in the terminal and get a cited Markdown report back, with state saved in PostgreSQL.

### S1-1 Repository and environment (setup, M)
As a developer, I want a reproducible local setup, so that anyone can run the project from a clean machine for free.
- [ ] `requirements.txt` with every version pinned
- [ ] `docker-compose.yml` starts PostgreSQL from the official image, data volume on D:
- [ ] `.gitignore` covers venv, `.env`, DuckDB files, caches
- [ ] README skeleton with setup commands, including the Ollama model pull
- [ ] Model name and licence written in the README before it is pulled

### S1-2 Wikipedia search tool (tool, M)
As the researcher agent, I want to search Wikipedia and read article extracts, so that I can answer general-knowledge sub-questions with a citable URL.
- [ ] Uses the official MediaWiki Action API only
- [ ] Descriptive User-Agent with a contact address taken from `.env`
- [ ] Respects rate limits (requests made one after another, with a backoff on HTTP 429)
- [ ] Returns title, URL and extract; returns an explicit "no results" value
- [ ] Unit tests with mocked HTTP responses (hit, empty, error)

### S1-3 arXiv search tool (tool, M)
As the researcher agent, I want to search arXiv, so that I can answer research sub-questions with paper titles and links.
- [ ] Uses the official arXiv API (Atom feed)
- [ ] At most one request every 3 seconds, as the arXiv terms ask
- [ ] Returns title, authors, abstract, `arxiv.org/abs/...` URL
- [ ] Unit tests with a mocked Atom response

### S1-4 Local statistics database and SQL tool (tool, M)
As the researcher agent, I want read-only SQL access to a small local DuckDB database, so that I can answer numeric sub-questions.
- [ ] Dataset source and licence recorded in the README (see open question 2)
- [ ] Connection opened read-only; anything other than a single `SELECT` is rejected
- [ ] Row limit on results
- [ ] Unit tests: valid query, write attempt rejected, bad SQL handled

### S1-5 Summarize tool (tool, S)
As the researcher agent, I want to shorten long texts while keeping their source, so that the context window stays small.
- [ ] Output keeps the source title and URL attached
- [ ] Unit test with a mocked LLM

### S1-6 API terms review (docs, S)
As the project owner, I want the Wikipedia and arXiv terms summarised with how we comply, so that I can explain the legal side in an interview.
- [ ] `docs/api-terms.md` with links to the official terms pages and a compliance checklist

### S1-7 Planner prompt (agent, `owner:hemant`, S)
As Hemant, I write the planner prompt myself, so that I understand and own the core of the planning step.
- [ ] Prompt splits a question into 3–5 sub-questions and picks a tool for each
- [ ] Reviewed (not rewritten) before it is wired in

### S1-8 Agent graph (agent, L)
As a user, I want a planner, researcher, writer and reviewer working together, so that I get a structured, cited report.
- [ ] LangGraph nodes: planner, researcher (ReAct loop), writer, reviewer
- [ ] Pydantic models for plan, findings, report and review; validation failure triggers one retry
- [ ] Researcher reflects after each step and retries or reformulates on poor results; every retry is logged
- [ ] Reviewer flags claims without a source; writer fixes them once
- [ ] Report says plainly when nothing reliable was found
- [ ] Graph drawn as a Mermaid diagram in `docs/`
- [ ] Unit tests for routing with a mocked LLM

### S1-9 Agent memory in PostgreSQL (memory, M)
As a user, I want follow-up questions in the same session to use earlier context, so that I don't have to repeat myself.
- [ ] LangGraph Postgres checkpointer stores graph state per thread
- [ ] Separate `conversation_history` table stores questions and final reports per session
- [ ] Test: a follow-up question sees the earlier question and report
- [ ] Short note in `docs/` on checkpointing vs conversation memory

### S1-10 Evaluation questions and answer key (eval, `owner:hemant`, M)
As Hemant, I write 10 evaluation questions and the key facts each good answer must contain, so that the evaluation measures against my own standard.
- [ ] `eval/questions.yaml` (or similar) with 10 questions and key facts each
- [ ] Reviewed for clarity and for whether Wikipedia/arXiv can answer them

Written in Sprint 1 so they are fixed before the agent is tuned; writing them after seeing outputs would bias the evaluation.

---

## Sprint 2: API, measurement and publishing

Goal: the agent runs behind an API, is measured honestly and is documented with real numbers.

### S2-1 Research API (api, L)
As a client, I want REST endpoints to start research, poll its status, fetch the report and ask a follow-up, so that long research does not block a request.
- [ ] `POST /research` returns a job id at once; research runs as a background job
- [ ] `GET /research/{id}` returns status (queued, running, done, failed)
- [ ] `GET /research/{id}/report` returns the Markdown report
- [ ] `POST /research/{id}/follow-up` reuses the session's memory
- [ ] Job status stored in PostgreSQL so it survives an API restart
- [ ] API tests with the agent mocked

### S2-2 API in Docker (api, S)
As a developer, I want the API in a container next to PostgreSQL, so that the whole system starts with one command.
- [ ] `Dockerfile` for the API, added to `docker-compose.yml`
- [ ] API reaches Ollama on the host

### S2-3 Concurrency test (eval, M)
As the project owner, I want to know what happens when 5 research jobs start at once, so that I can describe the system's limits honestly.
- [ ] Script sends 5 jobs at once and records completion, total time and errors
- [ ] Result written to `eval/results/` and summarised, whatever it shows

### S2-4 Manual research times (eval, `owner:hemant`, M)
As Hemant, I research 5 of the 10 questions myself with a stopwatch, without the agent, so that the time comparison has a real baseline.
- [ ] Times and notes recorded in `eval/manual_times.csv`
- [ ] Done before seeing the agent's answers to those 5 questions

### S2-5 Evaluation script (eval, L)
As the project owner, I want an evaluation run over the 10 questions, so that every number in the README comes from a measurement.
- [ ] Fact coverage against the answer key, per question and on average
- [ ] Share of claims with a valid source (cites a retrieved source and is not flagged by the reviewer)
- [ ] Self-corrections per run, from the retry log
- [ ] Average time per report
- [ ] Agent time vs manual time on the 5 timed questions
- [ ] Raw results saved next to the summary table; how fact coverage is judged is documented

### S2-6 Continuous integration (ci, S)
As a developer, I want GitHub Actions to run the unit tests on every push, so that breakage shows up early.
- [ ] Workflow installs pinned requirements and runs `pytest`
- [ ] No network or LLM calls in CI (all mocked)

### S2-7 README and example report (docs, M)
As a recruiter or interviewer, I want a README that explains the problem, design and results, so that I can judge the project in five minutes.
- [ ] Problem, Mermaid architecture diagram, how to run
- [ ] One unedited example report
- [ ] Evaluation table and time comparison, copied from the actual run
- [ ] Limitations: local model quality, only Wikipedia and arXiv as sources, plus whatever the evaluation shows
- [ ] Sources and licences of all data and models

---

## Open questions to settle before step 1

1. **LLM model and hardware.** Which GPU/RAM does the machine have? My candidate is `qwen2.5:7b` from the Ollama library (Apache 2.0, about 4.7 GB, good at tool calling). Llama 3.x models use the Llama Community Licence, which is not an open-source licence, so I would avoid them.
2. **Data for the DuckDB database.** Statistics we write ourselves would be made-up numbers, which clashes with "never invent numbers" as soon as a report cites them. Options: (a) clearly labelled toy data, with reports marking it as synthetic; (b) a public-domain or openly licensed dataset, which means downloading from a source not yet on the allowed list, so it needs your OK.
3. **Docker storage on C:.** Docker Desktop keeps images and volumes on C: by default. Keeping them on D: means moving Docker Desktop's disk image location (Settings → Resources → Advanced) or using a bind mount on D: for the PostgreSQL data.
