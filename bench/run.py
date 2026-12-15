"""Run one system on one split and write per-question results.

    python -m bench.run --system rag --split dev --k 6
    python -m bench.run --system graph --split dev --budget 3000
    python -m bench.run --system hybrid --split dev --k 6 --budget 3000

Output: results/runs/<split>/<name>.jsonl (one line per question) and <name>.summary.json.
Every line holds the retrieved articles, the raw reply, the extracted answer, both
scores, tokens, cost, and latency, so any number in the report can be traced back.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import statistics
import time
from pathlib import Path

from bench.config import settings
from bench.data import Query, SPLIT_FILE, queries_for
from bench.llm import LLM
from bench.prompts import ANSWER_SYSTEM, ANSWER_USER, PROMPT_VERSION, extract_answer
from bench.score import bootstrap_ci, official, strict

SYSTEMS = ("rag", "graph", "hybrid")


def config_hash(cfg: dict) -> str:
    blob = json.dumps(cfg, sort_keys=True) + ANSWER_SYSTEM + ANSWER_USER + SPLIT_FILE.read_text()
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def merge_contexts(graph_ctx, rag_ctx):
    """Hybrid: graph records first, then RAG chunks not already present; renumbered."""
    from bench.rag import Retrieved

    # Split only where a numbered block starts: chunk text itself can hold blank lines.
    def split(context: str) -> list[str]:
        return [b for b in re.split(r"\n\n(?=\[\d+\])", context) if b] if context else []

    blocks = split(graph_ctx.context)
    have = {b.partition("\n")[2] for b in blocks}
    for b in split(rag_ctx.context):
        if b.partition("\n")[2] not in have:
            blocks.append(b)
    renumbered = []
    for i, b in enumerate(blocks, 1):
        renumbered.append(f"[{i}]" + b.split("]", 1)[1])
    articles = list(dict.fromkeys(graph_ctx.article_ids + rag_ctx.article_ids))
    return Retrieved(
        context="\n\n".join(renumbered),
        article_ids=articles,
        latency_s=graph_ctx.latency_s + rag_ctx.latency_s,
        items=graph_ctx.items + rag_ctx.items,
    )


async def answer_all(system: str, queries: list[Query], args) -> list[dict]:
    llm = LLM(concurrency=args.concurrency)
    rag = graph = None
    if system in ("rag", "hybrid"):
        from bench.rag import RagIndex

        rag = RagIndex()
    graph_cm = None
    if system in ("graph", "hybrid"):
        from bench.graph_system import GraphParams, GraphRetriever, open_graph

        graph_cm = open_graph(args.namespace)
        sg = await graph_cm.__aenter__()
        graph = GraphRetriever(sg, GraphParams(budget_tokens=args.budget, depth=args.depth))

    retrieve_lock = asyncio.Lock()  # retrieval runs one at a time so its latency is not inflated by contention
    rows: list[dict] = []

    async def one(q: Query) -> None:
        async with retrieve_lock:
            if system == "rag":
                ctx = await asyncio.to_thread(rag.search, q.query, args.k)
            elif system == "graph":
                ctx = await graph.search(q.query)
            else:
                g = await graph.search(q.query)
                r = await asyncio.to_thread(rag.search, q.query, args.k)
                ctx = merge_contexts(g, r)
        user = ANSWER_USER.format(context=ctx.context or "(no context)", question=q.query)
        reply, rec = await llm.complete(ANSWER_SYSTEM, user, max_tokens=400, tag=f"answer:{system}")
        pred = extract_answer(reply)
        gold_urls = set(q.evidence_urls)
        rows.append(
            {
                "id": q.id,
                "type": q.question_type,
                "query": q.query,
                "gold": q.answer,
                "pred": pred,
                "strict": strict(pred, q.answer),
                "official": official(pred, q.answer),
                "evidence_recall": (len(gold_urls & set(ctx.article_ids)) / len(gold_urls)) if gold_urls else None,
                "retrieved_articles": ctx.article_ids,
                "retrieval_s": round(ctx.latency_s, 4),
                "llm_s": round(rec.latency_s, 4),
                "input_tokens": rec.input_tokens,
                "output_tokens": rec.output_tokens,
                "cost_usd": rec.cost_usd,
                "cached": rec.cached,
                "reply": reply,
            }
        )
        if len(rows) % 25 == 0:
            print(f"  {len(rows)}/{len(queries)}", flush=True)

    try:
        await asyncio.gather(*(one(q) for q in queries))
    finally:
        if graph_cm is not None:
            await graph_cm.__aexit__(None, None, None)
    rows.sort(key=lambda r: r["id"])
    return rows


def summarize(rows: list[dict], cfg: dict) -> dict:
    def block(rs: list[dict]) -> dict:
        s = [float(r["strict"]) for r in rs]
        o = [float(r["official"]) for r in rs]
        rec = [r["evidence_recall"] for r in rs if r["evidence_recall"] is not None]
        total = [r["retrieval_s"] + r["llm_s"] for r in rs]
        q = statistics.quantiles(total, n=20) if len(total) >= 2 else [0] * 19
        return {
            "n": len(rs),
            "strict": statistics.mean(s),
            "strict_ci95": bootstrap_ci(s),
            "official": statistics.mean(o),
            "official_ci95": bootstrap_ci(o),
            "evidence_recall": statistics.mean(rec) if rec else None,
            "cost_usd_per_q": statistics.mean(r["cost_usd"] for r in rs),
            "input_tokens_per_q": statistics.mean(r["input_tokens"] for r in rs),
            "retrieval_s_p50": statistics.median(r["retrieval_s"] for r in rs),
            "latency_s_p50": statistics.median(total),
            "latency_s_p95": q[18],
        }

    out = {"config": cfg, "overall": block(rows), "by_type": {}}
    for t in sorted({r["type"] for r in rows}):
        out["by_type"][t] = block([r for r in rows if r["type"] == t])
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--system", choices=SYSTEMS, required=True)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--k", type=int, default=6, help="RAG chunks")
    parser.add_argument("--budget", type=int, default=3000, help="graph context tokens")
    parser.add_argument("--depth", type=int, default=2, help="graph hops")
    parser.add_argument("--namespace", default=settings.namespace)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--name", help="run name (default: derived from the settings)")
    args = parser.parse_args()

    cfg = {"system": args.system, "split": args.split, "model": settings.llm_model, "prompt": PROMPT_VERSION}
    if args.system in ("rag", "hybrid"):
        cfg["k"] = args.k
    if args.system in ("graph", "hybrid"):
        cfg.update(budget=args.budget, depth=args.depth, namespace=args.namespace)
    cfg["hash"] = config_hash(cfg)
    name = args.name or "-".join(f"{k}{v}" for k, v in cfg.items() if k in ("system", "k", "budget", "depth"))
    if args.limit:
        name += f"-limit{args.limit}"
    from bench.llm import FAKE

    if FAKE:
        name = "fake-" + name

    queries = queries_for(args.split, args.limit)
    print(f"run {name} on {len(queries)} {args.split} questions (config {cfg['hash']})")
    t0 = time.perf_counter()
    rows = asyncio.run(answer_all(args.system, queries, args))
    out_dir = settings.results_dir / "runs" / args.split
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / f"{name}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = summarize(rows, cfg)
    summary["wall_s"] = round(time.perf_counter() - t0, 1)
    Path(out_dir / f"{name}.summary.json").write_text(json.dumps(summary, indent=2))
    o = summary["overall"]
    print(
        f"{name}: strict {o['strict']:.3f} official {o['official']:.3f} recall {o['evidence_recall'] or 0:.3f} "
        f"${o['cost_usd_per_q']:.5f}/q p50 {o['latency_s_p50']:.2f}s"
    )


if __name__ == "__main__":
    main()
