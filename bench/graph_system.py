"""Graph retrieval: SelfGraph `retrieve` over HydraDB, rendered like the RAG context.

Passages are rendered exactly as RAG renders its chunks (same header: source, date,
title), so the only difference between the systems is which text gets picked and the
graph facts that come with it.
"""
from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

from selfgraph import SelfGraph, ids

from bench.chunks import article_chunks, article_text, corpus, render_passage
from bench.config import settings
from bench.data import Article
from bench.rag import Retrieved

# Navigation edges added at ingest. They join articles to entities and outlets; their
# lines repeat long article titles, so they are walked but not printed in the prompt.
NAV_RELATIONS = ("-[MENTIONS]->", "-[PUBLISHED_BY]->")


@lru_cache(maxsize=1)
def chunk_index() -> dict[str, tuple[str, str]]:
    """SelfGraph chunk id -> (article id, chunk text), derived the way SelfGraph derives it."""
    articles, _ = corpus()
    return {cid: (a.id, text) for a in articles.values() for cid, text in chunk_ids(a)}


@dataclass(frozen=True)
class GraphParams:
    budget_tokens: int = 3000
    depth: int = 2
    k: int = 20
    show_nav: bool = False


def chunk_ids(article: Article) -> list[tuple[str, str]]:
    """(SelfGraph chunk id, chunk text) for every chunk `insert.text` stores for this article."""
    sv = ids.source_version_id(article.id, ids.content_hash(article_text(article).encode()))
    return [(ids.chunk_id(sv, c.index), c.text) for c in article_chunks(article)]


class GraphRetriever:
    """`articles` (id -> Article) and `chunks` (chunk id -> (article id, text)) default to the
    benchmark corpus; the product passes a workspace's own."""

    def __init__(
        self,
        graph: SelfGraph,
        params: GraphParams = GraphParams(),
        *,
        articles: Mapping[str, Article] | None = None,
        chunks: Mapping[str, tuple[str, str]] | None = None,
    ) -> None:
        self.graph = graph
        self.params = params
        self.articles = articles if articles is not None else corpus()[0]
        self.chunks = chunks if chunks is not None else chunk_index()

    async def search(self, question: str, *, as_of: str | None = None) -> Retrieved:
        p = self.params
        start = time.perf_counter()
        result = await self.graph.retrieve(
            question, numbered=True, budget_tokens=p.budget_tokens, depth=p.depth, k=p.k, as_of=as_of
        )
        latency = time.perf_counter() - start
        parts: list[str] = []
        items: list[dict] = []
        seen: list[str] = []
        n = 0
        for rec in result.context_records:
            if rec.kind == "passage":
                hit = self.chunks.get(rec.id)
                if hit is None:
                    continue
                article_id, text = hit
                n += 1
                parts.append(render_passage(n, self.articles[article_id], text))
                items.append({"kind": "passage", "n": n, "article_id": article_id, "chunk_id": rec.id})
                if article_id not in seen:
                    seen.append(article_id)
            elif rec.kind == "relation":
                if not p.show_nav and any(t in rec.text for t in NAV_RELATIONS):
                    continue
                n += 1
                parts.append(f"[{n}] GRAPH: {rec.text}")
                items.append({"kind": "relation", "n": n, "id": rec.id, "text": rec.text})
        return Retrieved(context="\n\n".join(parts), article_ids=seen, latency_s=latency, items=items, raw=result)


def open_graph(namespace: str | None = None) -> SelfGraph:
    return SelfGraph(store=settings.hydradb_store(), namespace=namespace or settings.namespace)
