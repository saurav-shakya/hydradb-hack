"""MultiHop-RAG data: download a pinned revision, verify checksums, load, split.

Dataset: https://huggingface.co/datasets/yixuantt/MultiHopRAG (ODC-BY).
The dataset ships one evaluation set and no train/test split, so we fix one here,
stratified by question type, with a seed committed to the repo. `dev` is the only
set used while building; `test` is run once after the freeze commit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from bench.config import settings

REVISION = "71ac0d0bd1f951d2d6b70311f7d2ae404e1ffa82"
BASE_URL = f"https://huggingface.co/datasets/yixuantt/MultiHopRAG/resolve/{REVISION}"
FILES = {
    "corpus.json": "20b61b5ab84de84a927420c5d265b7ec8d859ae49980699958a787ade9e4d28f",
    "MultiHopRAG.json": "03cfb4926461f868684903aadc8024447bdda5bb3f6804741424cce338515bff",
}
SPLIT_SEED = 20261213
DEV_FRACTION = 0.10


@dataclass(frozen=True)
class Article:
    id: str  # the article URL, unique in the corpus
    title: str
    author: str
    source: str
    published_at: str  # ISO 8601
    category: str
    body: str


@dataclass(frozen=True)
class Query:
    id: str  # q0000 .. q2555, by position in the official file
    query: str
    answer: str
    question_type: str
    evidence_urls: tuple[str, ...]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(data_dir: Path = settings.data_dir) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        path = data_dir / name
        if not path.exists() or _sha256(path) != digest:
            print(f"downloading {name}")
            urllib.request.urlretrieve(f"{BASE_URL}/{name}", path)
        got = _sha256(path)
        if got != digest:
            raise SystemExit(f"checksum mismatch for {name}: {got}")
        print(f"ok {name} sha256={digest[:12]}")


def load_corpus(data_dir: Path = settings.data_dir) -> list[Article]:
    raw = json.loads((data_dir / "corpus.json").read_text(encoding="utf-8"))
    return [
        Article(
            id=a["url"],
            title=a["title"],
            author=a.get("author") or "",
            source=a["source"],
            published_at=a["published_at"],
            category=a.get("category") or "",
            body=a["body"],
        )
        for a in raw
    ]


def load_queries(data_dir: Path = settings.data_dir) -> list[Query]:
    raw = json.loads((data_dir / "MultiHopRAG.json").read_text(encoding="utf-8"))
    return [
        Query(
            id=f"q{i:04d}",
            query=q["query"],
            answer=q["answer"],
            question_type=q["question_type"],
            evidence_urls=tuple(e["url"] for e in q["evidence_list"]),
        )
        for i, q in enumerate(raw)
    ]


def make_split(queries: list[Query]) -> dict[str, list[str]]:
    """Stratified split by question type. Deterministic for a given seed."""
    rng = random.Random(SPLIT_SEED)
    by_type: dict[str, list[str]] = defaultdict(list)
    for q in queries:
        by_type[q.question_type].append(q.id)
    dev, test = [], []
    for qtype in sorted(by_type):
        ids = sorted(by_type[qtype])
        rng.shuffle(ids)
        n_dev = round(len(ids) * DEV_FRACTION)
        dev.extend(ids[:n_dev])
        test.extend(ids[n_dev:])
    return {"dev": sorted(dev), "test": sorted(test)}


SPLIT_FILE = Path(__file__).resolve().parent / "split.json"


def load_split() -> dict[str, list[str]]:
    return json.loads(SPLIT_FILE.read_text())


def queries_for(split: str, limit: int | None = None) -> list[Query]:
    ids = set(load_split()[split])
    chosen = [q for q in load_queries() if q.id in ids]
    return chosen[:limit] if limit else chosen


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["download", "split"])
    args = parser.parse_args()
    if args.command == "download":
        download()
    else:
        split = make_split(load_queries())
        SPLIT_FILE.write_text(json.dumps(split, indent=0) + "\n")
        print(f"dev={len(split['dev'])} test={len(split['test'])} -> {SPLIT_FILE}")


if __name__ == "__main__":
    main()
