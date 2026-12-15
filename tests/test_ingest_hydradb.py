"""Integration: ingest one article through SelfGraph into HydraDB with a fake LLM.

Skipped when no HydraDB node is reachable (run `make hydradb-up`).
"""
from __future__ import annotations

import asyncio
import socket
import uuid

import pytest
from selfgraph import SelfGraph

from bench.config import settings
from bench.data import Article
from bench.ingest import article_entity_id, ingest_article
from tests.test_llm import FakeMessages, _llm


def _hydradb_up() -> bool:
    try:
        socket.create_connection(("127.0.0.1", 7687), timeout=1).close()
        return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not _hydradb_up(), reason="HydraDB not running")

ARTICLE = Article(
    id="https://example.com/sbf-trial",
    title="SBF trial opens",
    author="A. Writer",
    source="Fortune",
    published_at="2023-10-04T23:32:53+00:00",
    category="business",
    body="Sam Bankman-Fried went on trial in New York. Prosecutors say he defrauded FTX customers.",
)


def test_ingest_uses_two_passes_and_links_article(tmp_path):
    llm, fake = _llm(tmp_path)
    ns = f"test-{uuid.uuid4().hex[:8]}"

    async def go():
        async with SelfGraph(
            store=settings.hydradb_store(),
            namespace=ns,
            llm=llm,
            llm_tasks={"preferences": {"enabled": False}, "decisions": {"enabled": False}},
        ) as graph:
            row = await ingest_article(graph, ARTICLE)
            result = await graph.retrieve("Sam Bankman-Fried Fortune", numbered=True)
            return row, result

    row, result = asyncio.run(go())
    assert fake.calls == 2  # entities + relations only, one chunk
    assert row["entities"] >= 1
    ids = {e.id for e in result.subgraph.entities}
    assert article_entity_id(ARTICLE) in ids
    assert any(r.kind == "passage" for r in result.context_records)
