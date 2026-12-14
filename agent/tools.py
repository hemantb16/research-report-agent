"""Research tools. Each returns a list of sources: {"title", "url", "text"}; an empty list means nothing found.

Compliance (details in docs/api-terms.md):
- Wikipedia: descriptive User-Agent with contact, requests in series, backoff on HTTP 429, results cached.
- arXiv: at most one request every 3 seconds on one connection, metadata only, results cached.
"""
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import duckdb
import httpx

from agent import config

USER_AGENT = f"ResearchReportAgentBot/0.1 ({config.CONTACT_EMAIL or 'contact not set'}) httpx/{httpx.__version__}"
WIKI_API = "https://en.wikipedia.org/w/api.php"
ARXIV_API = "https://export.arxiv.org/api/query"
ARXIV_INTERVAL = 3.0  # seconds, from the arXiv API terms of use
MAX_ROWS = 50

_client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30)
_lock = threading.Lock()  # one request at a time, across threads (the API runs several jobs)
_last_arxiv = 0.0
_cache: dict[tuple, list[dict]] = {}


class ToolError(Exception):
    """A tool could not get an answer (network, HTTP or query error). The message is shown to the agent."""


def _get(url: str, params: dict, retries: int = 3) -> httpx.Response:
    for attempt in range(retries):
        try:
            resp = _client.get(url, params=params)
        except httpx.HTTPError as e:
            raise ToolError(f"request failed: {e}") from e
        if resp.status_code != 429:
            break
        time.sleep(float(resp.headers.get("Retry-After", 2 ** attempt)))
    if resp.status_code != 200:
        raise ToolError(f"HTTP {resp.status_code} from {url}")
    return resp


def wikipedia_search(query: str, limit: int = 3) -> list[dict]:
    """Search English Wikipedia and return the intro of the best-matching articles."""
    key = ("wiki", query, limit)
    if key not in _cache:
        params = {  # one batched request: search + intro extracts + canonical URLs
            "action": "query", "format": "json", "formatversion": 2, "generator": "search",
            "gsrsearch": query, "gsrlimit": limit, "prop": "extracts|info", "exintro": 1,
            "explaintext": 1, "exlimit": limit, "inprop": "url",
        }
        with _lock:
            data = _get(WIKI_API, params).json()
        pages = sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
        _cache[key] = [
            {"title": p["title"], "url": p["fullurl"], "text": p.get("extract", "")}
            for p in pages if p.get("extract")
        ]
    return _cache[key]


def arxiv_search(query: str, limit: int = 3) -> list[dict]:
    """Search arXiv paper metadata (title, authors, abstract)."""
    global _last_arxiv
    key = ("arxiv", query, limit)
    if key not in _cache:
        with _lock:
            time.sleep(max(0.0, _last_arxiv + ARXIV_INTERVAL - time.monotonic()))
            try:
                resp = _get(ARXIV_API, {"search_query": f"all:{query}", "max_results": limit})
            finally:
                _last_arxiv = time.monotonic()
        ns = {"a": "http://www.w3.org/2005/Atom"}
        try:
            root = ET.fromstring(resp.text)
        except ET.ParseError as e:
            raise ToolError(f"arXiv returned unreadable XML: {e}") from e
        results = []
        for entry in root.findall("a:entry", ns):
            url = entry.findtext("a:id", "", ns).strip()
            if "/abs/" not in url:  # arXiv reports query errors as an entry without an abstract URL
                continue
            authors = ", ".join(a.findtext("a:name", "", ns) for a in entry.findall("a:author", ns))
            title = " ".join(entry.findtext("a:title", "", ns).split())
            summary = " ".join(entry.findtext("a:summary", "", ns).split())
            results.append({"title": title, "url": url, "text": f"Authors: {authors}. Abstract: {summary}"})
        _cache[key] = results
    return _cache[key]


def sql_query(sql: str, db_path=None) -> list[dict]:
    """Run one read-only SELECT against the local statistics database (synthetic data, see docs/data.md)."""
    statement = sql.strip().rstrip(";")
    if ";" in statement or not statement.lower().startswith(("select", "with")):
        raise ToolError("only a single SELECT statement is allowed")
    path = db_path or config.DUCKDB_PATH
    # read_only blocks writes to the database; no external access blocks reading or writing files.
    con = duckdb.connect(str(path), read_only=True, config={"enable_external_access": False})
    try:
        cur = con.execute(statement)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchmany(MAX_ROWS)
    except duckdb.Error as e:
        raise ToolError(f"SQL error: {e}") from e
    finally:
        con.close()
    table = "\n".join([" | ".join(cols)] + [" | ".join(map(str, r)) for r in rows])
    return [{"title": "Local statistics database (SYNTHETIC data, not real-world figures)",
             "url": f"local://duckdb/{Path(path).name}", "text": table}] if rows else []


def summarize(source: dict, question: str, llm) -> dict:
    """Shorten one source to what matters for the question; the title and URL stay attached."""
    prompt = (
        f"Summarize the text below in at most 5 sentences, keeping only facts relevant to: {question}\n"
        "Use only facts stated in the text. If nothing is relevant, answer exactly: NOTHING RELEVANT\n\n"
        f"{source['text'][:6000]}"
    )
    return {**source, "text": llm.invoke(prompt).content.strip()}
