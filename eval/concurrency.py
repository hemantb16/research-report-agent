"""Send 5 research jobs to the running API at once; record completion, total time and errors."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx

API = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
HERE = Path(__file__).parent
TIMEOUT = 60 * 60  # give up after an hour


def run_one(question: str) -> dict:
    with httpx.Client(base_url=API, timeout=30) as c:
        start = time.perf_counter()
        job = c.post("/research", json={"question": question}).raise_for_status().json()
        while time.perf_counter() - start < TIMEOUT:
            status = c.get(f"/research/{job['job_id']}").json()
            if status["status"] in ("done", "failed"):
                break
            time.sleep(5)
        return {"job_id": job["job_id"], "question": question, "status": status["status"],
                "error": status.get("error"), "seconds": round(time.perf_counter() - start, 1)}


def main() -> None:
    questions = [q["question"] for q in json.loads((HERE / "questions.json").read_text(encoding="utf-8"))[:5]]
    start = time.perf_counter()
    with ThreadPoolExecutor(len(questions)) as pool:
        jobs = list(pool.map(run_one, questions))
    result = {"total_seconds": round(time.perf_counter() - start, 1),
              "completed": sum(j["status"] == "done" for j in jobs),
              "failed": sum(j["status"] == "failed" for j in jobs), "jobs": jobs}
    out = HERE / "results" / f"concurrency-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
