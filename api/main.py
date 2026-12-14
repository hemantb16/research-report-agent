"""REST API. Research runs as a background job; clients poll for status and fetch the report.

Run: uvicorn api.main:app
"""
import logging
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from agent import memory
from agent.llm import get_llm

log = logging.getLogger("api")
# shortcut: in-process thread pool, jobs lost on restart (marked failed); use a task queue if that matters
WORKERS = int(os.environ.get("JOB_WORKERS", "2"))

JOBS_SCHEMA = """create table if not exists research_jobs (
    id text primary key,
    session_id text not null,
    question text not null,
    status text not null default 'queued',  -- queued, running, done, failed
    error text,
    report text,
    self_corrections int,
    created_at timestamptz not null default now(),
    started_at timestamptz,
    finished_at timestamptz
)"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = memory.get_pool()
    app.state.llm = get_llm()
    app.state.executor = ThreadPoolExecutor(max_workers=WORKERS)
    with app.state.pool.connection() as con:
        con.execute(JOBS_SCHEMA)
        con.execute("update research_jobs set status = 'failed', error = 'interrupted by API restart', "
                    "finished_at = now() where status in ('queued', 'running')")
    yield
    app.state.executor.shutdown(wait=False, cancel_futures=True)
    app.state.pool.close()


app = FastAPI(title="Research report agent", lifespan=lifespan)


class ResearchRequest(BaseModel):
    question: str = Field(min_length=5, max_length=500)
    session_id: str | None = Field(None, max_length=100)


class FollowUp(BaseModel):
    question: str = Field(min_length=5, max_length=500)


def run_job(job_id: str, session_id: str, question: str) -> None:
    pool = app.state.pool
    with pool.connection() as con:
        con.execute("update research_jobs set status = 'running', started_at = now() where id = %s", (job_id,))
    try:
        state = memory.research(question, session_id, app.state.llm, pool, run_id=job_id)
    except Exception as e:  # any failure must end up in the job row, not vanish in the thread
        log.exception("job %s failed", job_id)
        with pool.connection() as con:
            con.execute("update research_jobs set status = 'failed', error = %s, finished_at = now() where id = %s",
                        (f"{type(e).__name__}: {e}", job_id))
        return
    corrections = sum(e.startswith("self-correction") for e in state["log"])
    with pool.connection() as con:
        con.execute("update research_jobs set status = 'done', report = %s, self_corrections = %s, "
                    "finished_at = now() where id = %s", (state["markdown"], corrections, job_id))


def submit(session_id: str, question: str) -> dict:
    job_id = uuid.uuid4().hex
    with app.state.pool.connection() as con:
        con.execute("insert into research_jobs (id, session_id, question) values (%s, %s, %s)",
                    (job_id, session_id, question))
    app.state.executor.submit(run_job, job_id, session_id, question)
    return {"job_id": job_id, "session_id": session_id, "status": "queued"}


def get_job(job_id: str) -> dict:
    with app.state.pool.connection() as con:
        job = con.execute("select * from research_jobs where id = %s", (job_id,)).fetchone()
    if not job:
        raise HTTPException(404, "job not found")
    return job


@app.post("/research", status_code=202)
def start_research(req: ResearchRequest) -> dict:
    return submit(req.session_id or uuid.uuid4().hex, req.question)


@app.get("/research/{job_id}")
def job_status(job_id: str) -> dict:
    job = get_job(job_id)
    return {k: v for k, v in job.items() if k != "report"}


@app.get("/research/{job_id}/report", response_class=PlainTextResponse)
def job_report(job_id: str) -> str:
    job = get_job(job_id)
    if job["status"] != "done":
        raise HTTPException(409, f"job is {job['status']}" + (f": {job['error']}" if job["error"] else ""))
    return PlainTextResponse(job["report"], media_type="text/markdown")


@app.post("/research/{job_id}/follow-up", status_code=202)
def follow_up(job_id: str, req: FollowUp) -> dict:
    return submit(get_job(job_id)["session_id"], req.question)
