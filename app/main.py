"""Wirepath API.

    uvicorn app.main:app --port 8000

A workspace is one HydraDB namespace. `news-2023` is the read-only demo (the MultiHop-RAG
corpus); anyone can create a workspace and feed it article links, RSS feeds, or text.

Workspaces
- POST /api/workspaces                         {name} -> a new workspace (its id is its link)
- GET  /api/workspaces/{ws}                    name, article count, recent articles and answers
- POST /api/workspaces/{ws}/sources            {kind: url|rss|text, value, ...} -> articles queued for ingest
- GET  /api/workspaces/{ws}/articles           every article and its ingest status
- POST /api/workspaces/{ws}/articles/retry     {id} -> requeue a failed article
Questions
- POST /api/ask                                {question, workspace, as_of?} -> cited answer + its graph, saved
- GET  /api/answers/{id}                       a saved answer (the share link)
Graph
- GET  /api/search?workspace=&q=               entity lookup
- GET  /api/entity?workspace=&id=&since=       connections with sources, timeline, what changed since
- GET  /api/connect?workspace=&src=&dst=       the chain of facts between two entities
- GET  /api/health
"""
from __future__ import annotations

import logging
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app import entities as ent
from app import sources
from app.hub import Hub, LimitError
from app.registry import DEMO_ID, Registry, Workspace, workspace_dict
from bench import llm as llm_mod
from bench.chunks import corpus
from bench.prompts import extract_answer

log = logging.getLogger("wirepath.api")

PRODUCT_SYSTEM = """You are Wirepath, a news intelligence analyst. Answer using only the numbered context.
Each item is a news passage (with source and date) or a GRAPH fact linking two entities.

Rules:
- Cite the items you rely on as [n] after each claim.
- Prefer facts stated by named sources; say which outlet reported what and when.
- If the context does not answer the question, say so plainly; do not guess.
- Keep it under 120 words, then end with one line:
Answer: <short final answer>"""

ASKS_PER_HOUR = int(os.getenv("WIREPATH_ASKS_PER_HOUR", "40"))
SOURCES_PER_HOUR = int(os.getenv("WIREPATH_SOURCES_PER_HOUR", "20"))

STATE: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    registry = Registry()
    hub = Hub(registry)
    STATE.update(registry=registry, hub=hub)
    resumed = hub.resume()
    if resumed:
        log.warning("requeued %d articles a restart interrupted", resumed)
    yield
    await hub.close()


app = FastAPI(title="Wirepath", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("WIREPATH_CORS", "http://localhost:3000").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# helpers
_hits: dict[tuple[str, str], deque] = defaultdict(deque)


def rate_limit(request: Request, bucket: str, per_hour: int) -> None:
    ip = (request.headers.get("fly-client-ip") or request.headers.get("x-forwarded-for", "").split(",")[0]
          or (request.client.host if request.client else "?")).strip()
    q = _hits[(bucket, ip)]
    t = time.monotonic()
    while q and t - q[0] > 3600:
        q.popleft()
    if len(q) >= per_hour:
        raise HTTPException(429, f"limit of {per_hour} {bucket} per hour reached; try again later")
    q.append(t)


def hub() -> Hub:
    return STATE["hub"]


def registry() -> Registry:
    return STATE["registry"]


def workspace(wid: str) -> Workspace:
    ws = registry().workspace(wid)
    if ws is None:
        raise HTTPException(404, f"no workspace {wid!r}")
    return ws


# workspaces
class WorkspaceIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)


@app.post("/api/workspaces")
async def create_workspace(body: WorkspaceIn, request: Request) -> dict:
    rate_limit(request, "workspaces", 10)
    return workspace_dict(registry().create_workspace(body.name))


@app.get("/api/workspaces/{wid}")
async def get_workspace(wid: str) -> dict:
    ws = workspace(wid)
    if ws.id == DEMO_ID:
        arts = sorted(corpus()[0].values(), key=lambda a: a.published_at, reverse=True)
        recent = [{"id": a.id, "title": a.title, "source": a.source, "published_at": a.published_at, "status": "done"}
                  for a in arts[:12]]
        count = len(arts)
    else:
        rows = registry().article_rows(ws.id)
        recent = [r.__dict__ for r in rows[:12]]
        count = len(rows)
    return {**workspace_dict(ws), "article_count": count, "recent_articles": recent,
            "recent_answers": registry().recent_answers(ws.id)}


class SourceIn(BaseModel):
    kind: Literal["url", "rss", "text"]
    value: str = Field(min_length=4, max_length=60_000)
    title: str | None = Field(default=None, max_length=300)
    source: str | None = Field(default=None, max_length=120)
    published_at: str | None = Field(default=None, max_length=40)
    limit: int = Field(default=10, ge=1, le=25)


@app.post("/api/workspaces/{wid}/sources")
async def add_sources(wid: str, body: SourceIn, request: Request) -> dict:
    ws = workspace(wid)
    try:
        hub().check_room(ws, 1)
    except LimitError as exc:
        raise HTTPException(403, str(exc)) from exc
    rate_limit(request, "sources", SOURCES_PER_HOUR)
    try:
        if body.kind == "url":
            found: list = [await sources.from_url(body.value)]
        elif body.kind == "rss":
            found = await sources.from_feed(body.value, limit=body.limit)
        else:
            found = [sources.from_text(body.value, title=body.title, source=body.source, published_at=body.published_at)]
    except sources.SourceError as exc:
        raise HTTPException(422, str(exc)) from exc
    articles = [a for a in found if not isinstance(a, sources.SourceError)]
    errors = [str(e) for e in found if isinstance(e, sources.SourceError)]
    try:
        hub().check_room(ws, len(articles))
    except LimitError as exc:
        raise HTTPException(403, str(exc)) from exc
    added, skipped = [], []
    for a in articles:
        card = {"id": a.id, "title": a.title, "source": a.source, "published_at": a.published_at}
        (added if hub().enqueue(ws, a) else skipped).append(card)
    return {"added": added, "skipped": skipped, "errors": errors}


@app.get("/api/workspaces/{wid}/articles")
async def list_articles(wid: str) -> list[dict]:
    ws = workspace(wid)
    return [r.__dict__ for r in registry().article_rows(ws.id)]


class RetryIn(BaseModel):
    id: str


@app.post("/api/workspaces/{wid}/articles/retry")
async def retry_article(wid: str, body: RetryIn) -> dict:
    ws = workspace(wid)
    if ws.readonly or not hub().retry(ws, body.id):
        raise HTTPException(404, "no such article in this workspace")
    return {"queued": body.id}


# questions
class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    workspace: str = DEMO_ID
    as_of: str | None = Field(default=None, description="ISO date; read the graph as it was then")


MAX_GRAPH_EDGES = 12
_CITE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def cited_numbers(reply: str) -> set[int]:
    return {int(n) for group in _CITE.findall(reply) for n in group.split(",")}


def _article_card(articles, article_id: str) -> dict:
    a = articles[article_id]
    return {"id": a.id, "url": a.id if a.id.startswith("http") else None, "title": a.title, "source": a.source,
            "published_at": a.published_at}


def _graph_view(articles, chunks, result_items: list[dict], subgraph, cited: set[int]) -> dict:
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
    # Each cited article, joined to the graph entities its passage names, so the picture shows
    # which reports the answer rests on and what they are about.
    passages = [i for i in result_items if i["kind"] == "passage" and (not cited or i["n"] in cited)]
    candidates = [e for e in subgraph.entities if e.type not in ("Article", "NewsSource") and len(e.name) >= 4]
    mentions: dict[str, list[str]] = {}
    for i in passages:
        text = chunks[i["chunk_id"]][1]
        mentions["article:" + i["article_id"]] = [e.id for e in candidates if e.name in text]
    counts: dict[str, int] = {}
    for ids in mentions.values():
        for eid in ids:
            counts[eid] = counts.get(eid, 0) + 1
    keep = set(nodes) | set(sorted(counts, key=lambda k: -counts[k])[: max(0, 8 - len(nodes))])
    for i in passages:
        a = articles[i["article_id"]]
        nid = "article:" + a.id
        nodes[nid] = {"id": nid, "label": f"{a.source} · {a.published_at[:10]}", "type": "Article"}
        for eid in mentions[nid]:
            if eid not in keep:
                continue
            e = names[eid]
            nodes.setdefault(eid, {"id": eid, "label": e.name, "type": e.type})
            edges.append({"id": f"{nid}->{eid}", "source": nid, "target": eid, "label": "MENTIONS",
                          "event_time": a.published_at})
    return {"nodes": list(nodes.values()), "edges": edges}


def _offline_reply(items: list[dict]) -> str:
    """WIREPATH_FAKE_LLM=1 (local UI work, no key): point at the top items instead of answering."""
    picks = ", ".join(f"[{i['n']}]" for i in items[:3])
    return f"Offline mode: no model was called. The most relevant items are {picks}.\nAnswer: (offline mode)"


@app.post("/api/ask")
async def ask(body: AskIn, request: Request) -> dict:
    ws = workspace(body.workspace)
    rate_limit(request, "questions", ASKS_PER_HOUR)
    t0 = time.perf_counter()
    retriever = hub().retriever(ws)
    ctx = await retriever.search(body.question, as_of=body.as_of)
    if not ctx.context:
        payload = {"answer": "Insufficient information.",
                   "explanation": "Nothing in this workspace's graph matched the question.",
                   "citations": [], "graph": {"nodes": [], "edges": []}, "timings": {}, "cost_usd": 0.0}
        return {**payload, "id": registry().save_answer(ws.id, body.question, body.as_of, payload),
                "workspace": ws.id, "question": body.question, "as_of": body.as_of}
    user = f"Context:\n{ctx.context}\n\nQuestion: {body.question}"
    if llm_mod.FAKE:
        reply, llm_s, cost = _offline_reply(ctx.items), 0.0, 0.0
    else:
        reply, rec = await hub().answer_llm.complete(PRODUCT_SYSTEM, user, max_tokens=600, tag="answer:product")
        llm_s, cost = rec.latency_s, rec.cost_usd
    articles = retriever.articles
    citations = []
    for i in ctx.items:
        if i["kind"] == "passage":
            text = retriever.chunks[i["chunk_id"]][1]
            title = articles[i["article_id"]].title
            if text.startswith(title):
                text = text[len(title):].lstrip()
            citations.append({"n": i["n"], "kind": "passage", "article": _article_card(articles, i["article_id"]),
                              "text": text})
        else:
            citations.append({"n": i["n"], "kind": "fact", "text": i["text"]})
    payload = {
        "answer": extract_answer(reply),
        "explanation": reply.rsplit("\nAnswer:", 1)[0].strip(),
        "citations": citations,
        "graph": _graph_view(articles, retriever.chunks, ctx.items, ctx.raw.subgraph, cited_numbers(reply)),
        "timings": {"retrieval_s": round(ctx.latency_s, 3), "llm_s": round(llm_s, 3),
                    "total_s": round(time.perf_counter() - t0, 3)},
        "cost_usd": round(cost, 6),
        "offline": llm_mod.FAKE,
    }
    answer_id = registry().save_answer(ws.id, body.question, body.as_of, payload)
    return {**payload, "id": answer_id, "workspace": ws.id, "question": body.question, "as_of": body.as_of}


@app.get("/api/answers/{answer_id}")
async def get_answer(answer_id: str) -> dict:
    found = registry().answer(answer_id)
    if found is None:
        raise HTTPException(404, "no such answer")
    ws = registry().workspace(found["workspace"])
    return {**found, "workspace_name": ws.name if ws else found["workspace"]}


# graph
@app.get("/api/search")
async def search(q: str = Query(min_length=2, max_length=100), workspace_id: str = Query(DEMO_ID, alias="workspace"),
                 limit: int = Query(8, ge=1, le=25)) -> list[dict]:
    ws = workspace(workspace_id)
    res = await hub().graph(ws).search(q, k=limit * 2, kinds=["entity"])
    out = [{"id": h.entity.id, "name": h.entity.name, "type": h.entity.type}
           for h in res.hits if h.entity and h.entity.type not in ("Article",)]
    return out[:limit]


@app.get("/api/entity")
async def entity(id: str, workspace_id: str = Query(DEMO_ID, alias="workspace"), since: str | None = None,
                 as_of: str | None = None) -> dict:
    ws = workspace(workspace_id)
    found = await ent.brief(hub().graph(ws), hub().articles(ws), id, since=since, as_of=as_of)
    if found is None:
        raise HTTPException(404, f"no entity {id!r} in this workspace")
    return found


@app.get("/api/connect")
async def connect(src: str, dst: str, workspace_id: str = Query(DEMO_ID, alias="workspace"),
                  as_of: str | None = None) -> dict:
    ws = workspace(workspace_id)
    try:
        return await ent.connect(hub().graph(ws), hub().articles(ws), src, dst, as_of=as_of)
    except Exception as exc:  # NotFoundError, ValidationError from SelfGraph
        raise HTTPException(404, str(exc)) from exc


HEALTH = Workspace("health", "health", "wirepath-health", False, "")


@app.get("/api/health")
async def health() -> dict:
    """Reads the demo graph and writes a heartbeat: HydraDB can answer /readyz and still refuse
    every write (see docs/UPSTREAM.md), so only a real write shows ingest will work."""
    from fastapi.responses import JSONResponse

    from app.registry import now

    demo = await hub().graph(workspace(DEMO_ID)).search("Google", k=1, kinds=["entity"])
    try:
        await hub().graph(HEALTH).insert.facts(
            {"entities": [{"id": "heartbeat:api", "type": "Heartbeat", "name": "api", "properties": {"at": now()}}]}
        )
        writable, error = True, None
    except Exception as exc:
        writable, error = False, f"{type(exc).__name__}: {str(exc)[:200]}"
    body = {"ok": writable, "writable": writable, "error": error, "demo_graph_populated": bool(demo.hits),
            "offline": llm_mod.FAKE}
    return body if writable else JSONResponse(body, status_code=503)
