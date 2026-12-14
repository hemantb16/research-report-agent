import httpx
import pytest

from agent import tools


@pytest.fixture
def mock_http(monkeypatch):
    """Route all tool HTTP calls to a handler; returns the list of requests made."""
    requests = []

    def install(handler):
        def record(request):
            requests.append(request)
            return handler(request)
        monkeypatch.setattr(tools, "_client", httpx.Client(transport=httpx.MockTransport(record),
                                                           headers={"User-Agent": tools.USER_AGENT}))
        return requests

    monkeypatch.setattr(tools, "_cache", {})
    monkeypatch.setattr(tools, "ARXIV_INTERVAL", 0.0)
    monkeypatch.setattr(tools.time, "sleep", lambda s: None)
    return install
