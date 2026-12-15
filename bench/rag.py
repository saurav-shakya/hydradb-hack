"""Vector RAG baseline: bge-base-en-v1.5 embeddings, exact cosine top-k (FAISS flat).

Each chunk is embedded with its article header (source, date, title), and the header is
shown in the prompt, so the baseline sees the same metadata the graph does.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass

import numpy as np

from bench.chunks import Chunk, corpus, header, render_passage
from bench.config import settings

EMBED_MODEL = "BAAI/bge-base-en-v1.5"
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


@dataclass
class Retrieved:
    context: str
    article_ids: list[str]  # in rank order, deduplicated
    latency_s: float
    items: list[dict]
    raw: object = None  # the SelfGraph RetrievalResult, for graph systems


class RagIndex:
    def __init__(self) -> None:
        import faiss
        from sentence_transformers import SentenceTransformer

        self.articles, self.chunks = corpus()
        self.model = SentenceTransformer(EMBED_MODEL, device="cpu")
        texts = [f"{header(self.articles[c.article_id])}\n{c.text}" for c in self.chunks]
        digest = hashlib.sha256(("\n\x00".join(texts) + EMBED_MODEL).encode()).hexdigest()[:16]
        path = settings.cache_dir / f"rag-embeddings-{digest}.npy"
        if path.exists():
            vectors = np.load(path)
        else:
            settings.cache_dir.mkdir(parents=True, exist_ok=True)
            print(f"embedding {len(texts)} chunks with {EMBED_MODEL} (one time, cached at {path.name})")
            vectors = self.model.encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=True)
            np.save(path, vectors)
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors.astype(np.float32))

    def search(self, question: str, k: int) -> Retrieved:
        start = time.perf_counter()
        q = self.model.encode([QUERY_INSTRUCTION + question], normalize_embeddings=True)
        scores, ids = self.index.search(q.astype(np.float32), k)
        hits: list[tuple[Chunk, float]] = [(self.chunks[i], float(s)) for i, s in zip(ids[0], scores[0]) if i >= 0]
        latency = time.perf_counter() - start
        parts, items, seen = [], [], []
        for n, (chunk, score) in enumerate(hits, 1):
            article = self.articles[chunk.article_id]
            parts.append(render_passage(n, article, chunk.text))
            items.append({"article_id": chunk.article_id, "chunk": chunk.index, "score": round(score, 4)})
            if chunk.article_id not in seen:
                seen.append(chunk.article_id)
        return Retrieved(context="\n\n".join(parts), article_ids=seen, latency_s=latency, items=items)
