"""Wirepath API.

    uvicorn app.main:app --port 8000

Endpoints
- POST /api/ask        question (+ optional as_of date) -> answer, numbered citations,
                       the graph around the cited facts, timings, and cost
- GET  /api/path       how two entities connect (shortest path, <= 4 hops)
- GET  /api/timeline   the articles that mention an entity, oldest first
- GET  /api/search     entity lookup for the UI's autocomplete
- GET  /api/health     HydraDB reachable and graph populated
"""
from __future__ import annotations

import os
import re
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from bench.chunks import corpus
from bench.graph_system import GraphParams, GraphRetriever, open_graph
from bench.llm import LLM
from bench.prompts import extract_answer

PRODUCT_SYSTEM = """You are Wirepath, a news intelligence analyst. Answer using only the numbered context.
Each item is a news passage (with source and date) or a GRAPH fact linking two entities.

Rules:
- Cite the items you rely on as [n] after each claim.
- Prefer facts stated by named sources; say which outlet reported what and when.
- If the context does not answer the question, say so plainly; do not guess.
- Keep it under 120 words, then end with one line:
Answer: <short final answer>"""

STATE: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    graph = open_graph()
    STATE["graph"] = await graph.__aenter__()
    STATE["retriever"] = GraphRetriever(STATE["graph"], GraphParams(budget_tokens=3000, depth=2))
    STATE["llm"] = LLM(tag="answer:product", concurrency=4)
    STATE["articles"], _ = corpus()
    yield
    await graph.__aexit__(None, None, None)


app = FastAPI(title="Wirepath", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("WIREPATH_CORS", "http://localhost:3000").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    as_of: str | None = Field(default=None, description="ISO date; read the graph as it was then")


def _article_card(article_id: str) -> dict:
    a = STATE["articles"][article_id]
    return {"id": a.id, "url": a.id, "title": a.title, "source": a.source, "published_at": a.published_at}


MAX_GRAPH_EDGES = 12
_CITE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def cited_numbers(reply: str) -> set[int]:
    return {int(n) for group in _CITE.findall(reply) for n in group.split(",")}


def _graph_view(result_items: list[dict], subgraph, cited: set[int]) -> dict:
    """Nodes and edges for the UI: the graph facts the answer cited (else the nearest few),
    their endpoints, and the articles it cited."""
    names = {e.id: e for e in subgraph.entities}
    facts = [i for i in result_items if i["kind"] == "relation"]
    chosen = [i for i in facts if i["n"] in cited] or facts
    cited_rel_ids = {i["id"] for i in chosen[:MAX_GRAPH_EDGES]}
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    for r in subgraph.relations:
        if r.id not in cited_rel_ids:
            continue
        for eid in (r.from_entity, r.to_entity):
            e = names.get(eid)
            nodes[eid] = {"id": eid, "label": e.name if e else eid, "type": e.type if e else "Thing"}
        edges.append({"id": r.id, "source": r.from_entity, "target": r.to_entity, "label": r.type,
                      "event_time": r.event_time.isoformat() if r.event_time else None})
    for i in result_items:
        if i["kind"] == "passage" and (not cited or i["n"] in cited):
            a = STATE["articles"][i["article_id"]]
            nid = "article:" + a.id
            nodes[nid] = {"id": nid, "label": f"{a.source} · {a.published_at[:10]}", "type": "Article"}
    return {"nodes": list(nodes.values()), "edges": edges}


@app.post("/api/ask")
async def ask(body: AskIn) -> dict:
    t0 = time.perf_counter()
    retriever: GraphRetriever = STATE["retriever"]
    ctx = await retriever.search(body.question, as_of=body.as_of)
    if not ctx.context:
        return {"answer": "Insufficient information.", "explanation": "Nothing in the graph matched this question.",
                "citations": [], "graph": {"nodes": [], "edges": []}, "timings": {}, "cost_usd": 0.0}
    user = f"Context:\n{ctx.context}\n\nQuestion: {body.question}"
    reply, rec = await STATE["llm"].complete(PRODUCT_SYSTEM, user, max_tokens=600, tag="answer:product")
    citations = []
    for i in ctx.items:
        if i["kind"] == "passage":
            text = retriever.chunks[i["chunk_id"]][1]
            title = STATE["articles"][i["article_id"]].title
            if text.startswith(title):
                text = text[len(title):].lstrip()
            citations.append({"n": i["n"], "kind": "passage", "article": _article_card(i["article_id"]), "text": text})
        else:
            citations.append({"n": i["n"], "kind": "fact", "text": i["text"]})
    explanation = reply.rsplit("\nAnswer:", 1)[0].strip()
    return {
        "answer": extract_answer(reply),
        "explanation": explanation,
        "citations": citations,
        "graph": _graph_view(ctx.items, ctx.raw.subgraph, cited_numbers(reply)),
        "as_of": body.as_of,
        "timings": {"retrieval_s": round(ctx.latency_s, 3), "llm_s": round(rec.latency_s, 3),
                    "total_s": round(time.perf_counter() - t0, 3)},
        "cost_usd": round(rec.cost_usd, 6),
    }


@app.get("/api/search")
async def search(q: str = Query(min_length=2), limit: int = 8) -> list[dict]:
    res = await STATE["graph"].search(q, k=limit, kinds=["entity"])
    return [{"id": h.entity.id, "name": h.entity.name, "type": h.entity.type} for h in res.hits if h.entity]


@app.get("/api/path")
async def path(src: str, dst: str, as_of: str | None = None) -> dict:
    try:
        p = await STATE["graph"].find_path(src, dst, max_depth=4, as_of=as_of)
    except Exception as exc:  # NotFoundError, ValidationError
        raise HTTPException(404, str(exc)) from exc
    return {
        "found": p.found,
        "start": {"id": p.start.id, "name": p.start.name},
        "end": {"id": p.end.id, "name": p.end.name},
        "steps": [
            {"relation": s.relation.type, "direction": s.direction, "entity": {"id": s.entity.id, "name": s.entity.name, "type": s.entity.type},
             "event_time": s.relation.event_time.isoformat() if s.relation.event_time else None}
            for s in p.steps
        ],
    }


@app.get("/api/timeline")
async def timeline(entity_id: str, limit: int = 50) -> dict:
    res = await STATE["graph"].neighbors(entity_id, depth=1, direction="in", types=["MENTIONS"], limit=limit)
    articles = []
    for n in res.neighbors:
        if n.entity.type == "Article":
            props = n.entity.properties
            articles.append({"title": props.get("title"), "source": props.get("source"),
                             "published_at": props.get("published_at"), "url": props.get("url")})
    articles.sort(key=lambda a: a["published_at"] or "")
    return {"entity": {"id": res.start.id, "name": res.start.name, "type": res.start.type}, "articles": articles}


@app.get("/api/health")
async def health() -> dict:
    res = await STATE["graph"].search("Google", k=1, kinds=["entity"])
    return {"ok": True, "graph_populated": bool(res.hits)}
