"""The product API: sources, workspaces, saved answers, entity pages, connections.

Unit tests need nothing. The end-to-end test needs a HydraDB node (`make hydradb-up`); it
builds a workspace with regex extraction and answers with the offline replier, so it needs
no API key and spends nothing.
"""
from __future__ import annotations

import asyncio
import socket
import time

import pytest

from app import sources
from bench.data import load_corpus


def test_text_becomes_an_article_titled_by_its_first_line():
    body = "Acme buys Globex\n" + "Acme Corp agreed to buy Globex for $2B, people familiar said. " * 5
    a = sources.from_text(body, source="Wire")
    assert a.title == "Acme buys Globex"
    assert a.source == "Wire"
    assert a.id.startswith("text:")
    assert not a.body.startswith("Acme buys Globex")


def test_text_too_short_is_refused():
    with pytest.raises(sources.SourceError, match="at least"):
        sources.from_text("too short")


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:9090/readyz",
    "http://localhost:7687/",
    "http://10.0.0.5/x",
    "http://169.254.169.254/latest/meta-data/",
    "file:///etc/passwd",
    "ftp://example.com/x",
])
def test_private_and_non_http_addresses_are_refused(url):
    with pytest.raises(sources.SourceError):
        asyncio.run(sources._check_public(url))


def test_html_page_becomes_an_article():
    para = "<p>" + "OpenAI's board removed Sam Altman as chief executive on Friday, the company said. " * 4 + "</p>"
    html = f"""<html><head><title>Board ousts Altman</title>
      <meta property="og:site_name" content="Example News">
      <meta property="article:published_time" content="2023-11-17T20:00:00Z"></head>
      <body><article><h1>Board ousts Altman</h1>{para}{para}</article></body></html>"""
    a = sources.article_from_html("https://example.com/altman", html.encode())
    assert a.title == "Board ousts Altman"
    assert a.source == "Example News"
    assert a.published_at.startswith("2023-11-17")
    assert "Sam Altman" in a.body


# end to end
def _hydradb_up() -> bool:
    from urllib.parse import urlparse

    from bench.config import settings

    u = urlparse(settings.hydradb_uri)
    try:
        socket.create_connection((u.hostname, u.port or 7687), timeout=1).close()
        return True
    except OSError:
        return False


@pytest.fixture
def client(tmp_path, monkeypatch):
    if not _hydradb_up():
        pytest.skip("HydraDB not running")
    from fastapi.testclient import TestClient

    import app.hub as hub_mod
    import bench.llm as llm_mod
    from app.main import app

    monkeypatch.setenv("WIREPATH_DB", str(tmp_path / "wirepath.sqlite"))
    monkeypatch.setattr(hub_mod, "EXTRACTION", "regex")
    monkeypatch.setattr(llm_mod, "FAKE", True)
    with TestClient(app) as c:
        yield c


def _wait_until_ingested(client, wid: str, n: int, timeout: float = 180) -> list[dict]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        rows = client.get(f"/api/workspaces/{wid}/articles").json()
        if len(rows) == n and all(r["status"] in ("done", "failed") for r in rows):
            return rows
        time.sleep(0.5)
    raise AssertionError(f"ingest did not finish: {rows}")


def test_a_workspace_goes_from_pasted_articles_to_a_cited_answer(client):
    ws = client.post("/api/workspaces", json={"name": "SBF desk"}).json()
    assert ws["id"].startswith("sbf-desk-") and ws["namespace"] == "ws-" + ws["id"]

    picked = [a for a in load_corpus() if "Bankman-Fried" in a.body][:3]
    for a in picked:
        res = client.post(f"/api/workspaces/{ws['id']}/sources", json={
            "kind": "text", "value": f"{a.title}\n\n{a.body}", "source": a.source, "published_at": a.published_at})
        assert res.status_code == 200, res.text
        assert len(res.json()["added"]) == 1
    again = client.post(f"/api/workspaces/{ws['id']}/sources", json={
        "kind": "text", "value": f"{picked[0].title}\n\n{picked[0].body}", "source": picked[0].source,
        "published_at": picked[0].published_at}).json()
    assert again["skipped"] and not again["added"]

    rows = _wait_until_ingested(client, ws["id"], 3)
    assert {r["status"] for r in rows} == {"done"}, rows
    assert all(r["entities"] for r in rows)

    answer = client.post("/api/ask", json={"question": "Who is Sam Bankman-Fried?", "workspace": ws["id"]}).json()
    assert answer["offline"] is True
    passages = [c for c in answer["citations"] if c["kind"] == "passage"]
    assert passages and {c["article"]["source"] for c in passages} <= {a.source for a in picked}
    shared = client.get(f"/api/answers/{answer['id']}").json()
    assert shared["question"] == "Who is Sam Bankman-Fried?"
    assert shared["citations"] == answer["citations"]
    assert shared["workspace_name"] == "SBF desk"

    hits = client.get("/api/search", params={"q": "Bankman-Fried", "workspace": ws["id"]}).json()
    assert hits, "search found no entity"
    brief = client.get("/api/entity", params={"id": hits[0]["id"], "workspace": ws["id"], "since": "2023-10-01"}).json()
    assert brief["entity"]["id"] == hits[0]["id"]
    assert brief["timeline"], "no article mentions the entity"
    assert brief["first_seen"] <= brief["last_seen"]

    overview = client.get(f"/api/workspaces/{ws['id']}").json()
    assert overview["article_count"] == 3
    assert overview["recent_answers"][0]["id"] == answer["id"]


def test_the_demo_workspace_is_read_only(client):
    res = client.post("/api/workspaces/news-2023/sources", json={"kind": "text", "value": "x" * 300})
    assert res.status_code == 403
    assert "read-only" in res.json()["detail"]


def test_unknown_workspace_and_answer_are_404(client):
    assert client.get("/api/workspaces/nope-000000").status_code == 404
    assert client.get("/api/answers/nope").status_code == 404


def test_health_checks_a_real_write(client):
    res = client.get("/api/health")
    assert res.status_code == 200, res.text
    assert res.json()["writable"] is True
