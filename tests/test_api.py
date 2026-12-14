"""API tests with the agent mocked. Need PostgreSQL; skipped when it is not reachable."""
import time

import psycopg
import pytest
from fastapi.testclient import TestClient

from agent import config

try:
    psycopg.connect(config.DATABASE_URL, connect_timeout=3).close()
except psycopg.OperationalError:
    pytest.skip("PostgreSQL not reachable", allow_module_level=True)

from api import main  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    calls = []

    def fake_research(question, session_id, llm, pool, run_id=None):
        calls.append((question, session_id))
        if "fail" in question:
            raise RuntimeError("model unavailable")
        return {"markdown": f"# {question}\n", "log": ["self-correction 1: x", "plan: 3"], "run_id": run_id}

    monkeypatch.setattr(main.memory, "research", fake_research)
    monkeypatch.setattr(main, "get_llm", lambda: None)
    with TestClient(main.app) as c:
        c.calls = calls
        yield c


def wait(client, job_id):
    for _ in range(100):
        job = client.get(f"/research/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_job_lifecycle(client):
    resp = client.post("/research", json={"question": "What is ReAct prompting?"})
    assert resp.status_code == 202
    job = wait(client, resp.json()["job_id"])
    assert job["status"] == "done" and job["self_corrections"] == 1
    report = client.get(f"/research/{job['id']}/report")
    assert report.status_code == 200 and report.text == "# What is ReAct prompting?\n"


def test_follow_up_reuses_session(client):
    first = client.post("/research", json={"question": "What is ReAct prompting?", "session_id": "s-api"}).json()
    wait(client, first["job_id"])
    second = client.post(f"/research/{first['job_id']}/follow-up", json={"question": "Who wrote the paper?"}).json()
    wait(client, second["job_id"])
    assert second["session_id"] == "s-api"
    assert client.calls[-1] == ("Who wrote the paper?", "s-api")


def test_failed_job_reports_error(client):
    job = wait(client, client.post("/research", json={"question": "please fail now"}).json()["job_id"])
    assert job["status"] == "failed" and "model unavailable" in job["error"]
    assert client.get(f"/research/{job['id']}/report").status_code == 409


def test_unknown_job_and_bad_input(client):
    assert client.get("/research/nope").status_code == 404
    assert client.post("/research", json={"question": "hi"}).status_code == 422
