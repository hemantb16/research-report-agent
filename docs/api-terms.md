# API terms and how this project complies

Checked 2026-12-14 against the official pages listed below.

## Wikipedia (MediaWiki Action API)

Sources: [User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:User-Agent_policy),
[API etiquette](https://www.mediawiki.org/wiki/API:Etiquette),
[Reusing Wikipedia content](https://en.wikipedia.org/wiki/Wikipedia:Reusing_Wikipedia_content).

| Rule | How we comply (`agent/tools.py`) |
|---|---|
| Every request needs an informative User-Agent with contact details; generic ones may be blocked | `ResearchReportAgentBot/0.1 (<CONTACT>) httpx/<version>`; the contact is the project repository URL (`CONTACT` in `.env`) |
| Make requests in series, not in parallel | A process-wide lock: one request at a time, even when the API runs several jobs |
| No hard read limit, but back off when rate-limited | On HTTP 429 the tool waits (`Retry-After` or exponential) and retries up to 3 times |
| Batch where possible | Search, intro extracts and URLs come from one `generator=search` request |
| Cache results | Results are cached in memory per process, keyed by query |
| Text is CC BY-SA 4.0: credit with a link, mark changes | Every claim in a report links the article URL; reports are summaries, i.e. modified material |

## arXiv API

Sources: [API terms of use](https://info.arxiv.org/help/api/tou.html),
[API user manual](https://info.arxiv.org/help/api/user-manual.html).

| Rule | How we comply |
|---|---|
| No more than one request every three seconds, one connection at a time, across all your machines | The same lock plus a 3-second gap since the previous arXiv call |
| Do not circumvent rate limits | A single process, no parallel clients |
| Metadata is CC0; e-prints may not be stored and served without permission | Only titles, authors and abstracts are used; no PDFs are fetched or stored |
| Link to the abstract page | Sources point to `arxiv.org/abs/...` |
| Do not claim endorsement by arXiv | The README says the project uses the public API and is not affiliated |
| Cache results | Same in-memory cache |
