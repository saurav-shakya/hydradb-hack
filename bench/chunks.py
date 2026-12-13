"""One chunking for every system: SelfGraph's own `chunk_text` (512 tokens, 64 overlap).

RAG indexes these chunks; SelfGraph stores the same chunks as its passages. So both
systems read the same text, cut the same way. The lookup from chunk text back to its
article is also how the graph system cites sources (see docs/UPSTREAM.md, issue 1).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from selfgraph.extraction.chunking import chunk_text

from bench.data import Article, load_corpus


@dataclass(frozen=True)
class Chunk:
    article_id: str
    index: int
    text: str


def article_text(article: Article) -> str:
    """The exact text both systems index: title, blank line, body."""
    return f"{article.title}\n\n{article.body}"


def article_chunks(article: Article) -> list[Chunk]:
    return [Chunk(article.id, c.index, c.text) for c in chunk_text(article_text(article))]


@lru_cache(maxsize=1)
def corpus() -> tuple[dict[str, Article], list[Chunk]]:
    articles = {a.id: a for a in load_corpus()}
    chunks = [c for a in articles.values() for c in article_chunks(a)]
    return articles, chunks


@lru_cache(maxsize=1)
def chunk_lookup() -> dict[str, Chunk]:
    """Chunk text (stripped) to its chunk. Used to cite the article behind a graph passage."""
    _, chunks = corpus()
    return {c.text.strip(): c for c in chunks}


def header(article: Article) -> str:
    return f"{article.source} | {article.published_at[:10]} | {article.title}"


def render_passage(n: int, article: Article, text: str) -> str:
    """How a passage appears in a prompt. Identical for RAG and graph."""
    return f"[{n}] {header(article)}\n{text.strip()}"
