"""One SelfGraph per workspace over one shared HydraDB store, and the ingest queue.

Ingest runs in the background: adding a source returns at once with the article queued,
and the library shows queued -> processing -> done (or failed, with the reason).
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import UTC, datetime

from selfgraph import SelfGraph

from app.registry import DEMO_ID, Registry, Workspace
from bench.chunks import corpus
from bench.config import settings
from bench.data import Article
from bench.graph_system import GraphParams, GraphRetriever, chunk_index
from bench.ingest import ingest_article
from bench.llm import LLM

log = logging.getLogger("wirepath.hub")

PARAMS = GraphParams(budget_tokens=3000, depth=2)
# `regex` builds graphs with no LLM: for local development and UI tests only.
EXTRACTION = os.getenv("WIREPATH_EXTRACTION", "llm")
MAX_ARTICLES_PER_WORKSPACE = int(os.getenv("WIREPATH_MAX_ARTICLES", "60"))
MAX_ARTICLES_PER_DAY = int(os.getenv("WIREPATH_MAX_ARTICLES_PER_DAY", "400"))
INGEST_WORKERS = int(os.getenv("WIREPATH_INGEST_WORKERS", "2"))


class LimitError(ValueError):
    """A workspace or the whole deploy is at its ingest limit."""


class Hub:
    def __init__(self, registry: Registry, store=None) -> None:
        self.registry = registry
        self.store = store if store is not None else settings.hydradb_store()
        self.graphs: dict[str, SelfGraph] = {}
        self.answer_llm = LLM(tag="answer:product", concurrency=4)
        self.ingest_llm = LLM(tag="ingest:product", concurrency=4) if EXTRACTION == "llm" else None
        self._gate = asyncio.Semaphore(INGEST_WORKERS)
        self._tasks: set[asyncio.Task] = set()

    def graph(self, ws: Workspace) -> SelfGraph:
        g = self.graphs.get(ws.namespace)
        if g is None:
            if self.ingest_llm is not None:
                kwargs = {"llm": self.ingest_llm,
                          "llm_tasks": {"preferences": {"enabled": False}, "decisions": {"enabled": False}}}
            else:
                kwargs = {"extraction": EXTRACTION}
            g = self.graphs[ws.namespace] = SelfGraph(store=self.store, namespace=ws.namespace, **kwargs)
        return g

    def articles(self, ws: Workspace) -> dict[str, Article]:
        return corpus()[0] if ws.id == DEMO_ID else self.registry.articles(ws.id)

    def retriever(self, ws: Workspace) -> GraphRetriever:
        if ws.id == DEMO_ID:
            articles, chunks = corpus()[0], chunk_index()
        else:
            articles, chunks = self.registry.articles(ws.id), self.registry.chunks(ws.id)
        return GraphRetriever(self.graph(ws), PARAMS, articles=articles, chunks=chunks)

    # ingest
    def check_room(self, ws: Workspace, adding: int) -> None:
        if ws.readonly:
            raise LimitError("the demo workspace is read-only; create your own workspace to add sources")
        if self.registry.count_articles(ws.id) + adding > MAX_ARTICLES_PER_WORKSPACE:
            raise LimitError(f"a workspace holds up to {MAX_ARTICLES_PER_WORKSPACE} articles on this deploy")
        day = datetime.now(UTC).strftime("%Y-%m-%dT00:00:00")
        if self.registry.count_ingested_since(day) + adding > MAX_ARTICLES_PER_DAY:
            raise LimitError("this deploy has reached today's ingest limit; try again tomorrow")

    def enqueue(self, ws: Workspace, article: Article) -> bool:
        """Queue one article; False when the workspace already has it."""
        if not self.registry.add_article(ws.id, article):
            return False
        self._spawn(ws, article)
        return True

    def retry(self, ws: Workspace, article_id: str) -> bool:
        article = self.registry.articles(ws.id).get(article_id)
        if article is None:
            return False
        self.registry.retry_article(ws.id, article_id)
        self._spawn(ws, article)
        return True

    def resume(self) -> int:
        """Requeue what a restart interrupted."""
        n = 0
        for ws_id, article in self.registry.unfinished():
            ws = self.registry.workspace(ws_id)
            if ws is not None:
                self.registry.retry_article(ws_id, article.id)
                self._spawn(ws, article)
                n += 1
        return n

    def _spawn(self, ws: Workspace, article: Article) -> None:
        task = asyncio.create_task(self._ingest(ws, article))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _ingest(self, ws: Workspace, article: Article) -> None:
        async with self._gate:
            self.registry.set_status(ws.id, article.id, "processing")
            try:
                row = await ingest_article(self.graph(ws), article)
            except Exception as exc:  # shown in the library; the user can retry
                log.exception("ingest failed: %s", article.id)
                self.registry.set_status(ws.id, article.id, "failed", error=f"{type(exc).__name__}: {exc}"[:300])
                return
            self.registry.save_chunks(ws.id, article)
            self.registry.set_status(ws.id, article.id, "done", entities=row["entities"], relations=row["relations"])

    async def drain(self) -> None:
        """Wait for queued ingests (tests and shutdown)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    async def close(self) -> None:
        for t in list(self._tasks):
            t.cancel()
        await self.store.close()
