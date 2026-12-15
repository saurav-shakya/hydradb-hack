"""Build the news graph in HydraDB with SelfGraph.

Per article:
1. `insert.text(body, source_id=url, event_time=published_at)`: SelfGraph extracts
   entities and relations with the LLM and stores the article's chunks as passages.
   Every fact carries the article's publication time, so `as_of` reads work.
2. `insert.facts`: an `Article` node (title, url, date), its `NewsSource`
   (`PUBLISHED_BY`), and `MENTIONS` edges from the article to every entity extracted
   from it. These edges are what let one hop join "Fortune said X" with
   "TechCrunch said Y" about the same person.

Inserts are idempotent upserts and LLM replies are cached, so a rerun is safe and cheap.
`--extraction regex` builds a graph with no LLM (for local tests).
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import re
import time

from selfgraph import SelfGraph

from bench.chunks import article_text
from bench.config import settings
from bench.data import Article, load_corpus
from bench.llm import LLM

log = logging.getLogger("wirepath.ingest")

ENTITY_INSTRUCTIONS = (
    "The text is a news article. Extract the people, organizations, companies, products, "
    "places, events, laws, and sports teams it is about. Use each one's full proper name "
    "(e.g. 'Sam Bankman-Fried', not 'SBF' or 'Bankman-Fried'); put short forms in aliases."
)
RELATION_INSTRUCTIONS = (
    "Extract factual relations stated in the news article between the named entities, "
    "such as who leads, founded, sued, acquired, accused, testified against, partnered with, "
    "competes with, or played for whom. Use short UPPER_SNAKE_CASE relation types."
)


def article_entity_id(article: Article) -> str:
    return "article:" + hashlib.sha256(article.id.encode()).hexdigest()[:16]


def source_entity_id(source: str) -> str:
    return "newssource:" + re.sub(r"[^a-z0-9]+", "-", source.lower()).strip("-")


def article_facts(article: Article, mentioned: list[str]) -> dict:
    aid, sid = article_entity_id(article), source_entity_id(article.source)
    date = article.published_at[:10]
    return {
        "entities": [
            {
                "id": aid,
                "type": "Article",
                "name": f"{article.source} {date}: {article.title}",
                "properties": {
                    "title": article.title,
                    "url": article.id,
                    "source": article.source,
                    "published_at": article.published_at,
                    "author": article.author,
                    "category": article.category,
                },
            },
            {"id": sid, "type": "NewsSource", "name": article.source},
        ],
        "relations": [
            {"from_entity": aid, "type": "PUBLISHED_BY", "to_entity": sid, "event_time": article.published_at},
            *(
                {"from_entity": aid, "type": "MENTIONS", "to_entity": eid, "event_time": article.published_at}
                for eid in mentioned
            ),
        ],
    }


async def ingest_article(graph: SelfGraph, article: Article) -> dict:
    t0 = time.perf_counter()
    text = article_text(article)
    result = await graph.insert.text(
        text,
        source_id=article.id,
        event_time=article.published_at,
        metadata={"source": article.source, "title": article.title, "published_at": article.published_at},
        instructions={"entities": ENTITY_INSTRUCTIONS, "relations": RELATION_INSTRUCTIONS},
    )
    mentioned = sorted({e.id for e in result.entities})
    await graph.insert.facts(article_facts(article, mentioned))
    return {
        "article": article.id,
        "entities": len(result.entities),
        "relations": len(result.relations),
        "warnings": [w.code for w in result.warnings if w.code != "basic_extraction"],
        "seconds": round(time.perf_counter() - t0, 2),
    }


async def run(limit: int | None, extraction: str, workers: int, namespace: str) -> None:
    articles = load_corpus()[:limit] if limit else load_corpus()
    llm = LLM(tag="ingest") if extraction == "llm" else None
    progress_path = settings.cache_dir / f"ingest-{namespace}.jsonl"
    settings.cache_dir.mkdir(parents=True, exist_ok=True)
    done = set()
    if progress_path.exists():
        done = {json.loads(line)["article"] for line in progress_path.read_text().splitlines() if line.strip()}
    todo = [a for a in articles if a.id not in done]
    print(f"namespace={namespace} extraction={extraction} articles={len(articles)} done={len(done)} todo={len(todo)}")

    # News has no user preferences or decision traces: turn those two LLM passes off.
    kwargs = (
        {"llm": llm, "llm_tasks": {"preferences": {"enabled": False}, "decisions": {"enabled": False}}}
        if llm
        else {"extraction": extraction}
    )
    queue: asyncio.Queue[Article] = asyncio.Queue()
    for a in todo:
        queue.put_nowait(a)
    start = time.perf_counter()
    count = 0

    async with SelfGraph(store=settings.hydradb_store(), namespace=namespace, **kwargs) as graph:
        with progress_path.open("a") as progress:

            async def worker() -> None:
                nonlocal count
                while not queue.empty():
                    article = queue.get_nowait()
                    try:
                        row = await ingest_article(graph, article)
                    except Exception as exc:  # keep going; the article is retried on the next run
                        log.error("failed %s: %s", article.id, exc)
                        continue
                    progress.write(json.dumps(row) + "\n")
                    progress.flush()
                    count += 1
                    if count % 10 == 0 or count == len(todo):
                        rate = count / (time.perf_counter() - start)
                        print(f"  {count}/{len(todo)} articles, {rate:.2f}/s")

            await asyncio.gather(*(worker() for _ in range(workers)))

    if llm:
        for tag, s in llm.ledger.summary().items():
            print(f"{tag}: {int(s['calls'])} calls ({int(s['cached_calls'])} cached), "
                  f"{int(s['input_tokens'])} in / {int(s['output_tokens'])} out tokens, ${s['cost_usd']:.2f}")
        (settings.cache_dir / f"ingest-cost-{namespace}.json").write_text(json.dumps(llm.ledger.summary(), indent=2))


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--extraction", choices=["llm", "regex"], default="llm")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--namespace", default=settings.namespace)
    args = parser.parse_args()
    asyncio.run(run(args.limit, args.extraction, args.workers, args.namespace))


if __name__ == "__main__":
    main()
