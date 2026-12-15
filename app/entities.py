"""Entity pages and connections: the views a vector index cannot give.

- brief: one entity's connections, each with when it happened and the article and quote
  it came from; the articles that mention it, oldest first; and what changed since a date
  (relations whose event time is after it).
- connect: the shortest chain of facts between two entities, each step with its source.
"""
from __future__ import annotations

import asyncio
from collections.abc import Mapping

from selfgraph import SelfGraph
from selfgraph.models import Relation

from bench.data import Article

NAV = {"MENTIONS", "PUBLISHED_BY"}
MAX_CONNECTIONS = 60


def _iso(dt) -> str | None:
    return dt.isoformat() if dt else None


def article_card(articles: Mapping[str, Article], source_id: str) -> dict:
    a = articles.get(source_id)
    if a is None:
        return {"id": source_id, "url": source_id if source_id.startswith("http") else None,
                "title": source_id, "source": "", "published_at": None}
    return {"id": a.id, "url": a.id if a.id.startswith("http") else None, "title": a.title,
            "source": a.source, "published_at": a.published_at}


async def sources_of(graph: SelfGraph, articles: Mapping[str, Article], rel: Relation, limit: int = 3) -> list[dict]:
    """The articles (and quotes) a relation was extracted from."""
    try:
        page = await graph.relations.evidence(rel.id, limit=limit)
    except Exception:  # an edge with no evidence record (e.g. added by hand)
        return []
    out, seen = [], set()
    for ev in page.items:
        if ev.source_id in seen:
            continue
        seen.add(ev.source_id)
        out.append({**article_card(articles, ev.source_id), "quote": (ev.quote or "").strip()[:400] or None})
    return out


async def brief(graph: SelfGraph, articles: Mapping[str, Article], entity_id: str, *,
                since: str | None = None, as_of: str | None = None) -> dict | None:
    entity = await graph.entities.get(entity_id)
    if entity is None:
        return None
    nb = await graph.neighbors(entity_id, depth=1, direction="both", limit=400, as_of=as_of)
    names = {n.entity.id: n.entity for n in nb.neighbors}
    mentioned_in: dict[str, dict] = {}
    rels: list[Relation] = []
    for r in nb.relations:
        if entity.id not in (r.from_entity, r.to_entity):
            continue
        if r.type in NAV:
            other = names.get(r.from_entity if r.to_entity == entity.id else r.to_entity)
            if other is not None and other.type == "Article":
                p = other.properties
                mentioned_in[other.id] = {"title": p.get("title"), "source": p.get("source"),
                                          "published_at": p.get("published_at"), "url": p.get("url")}
            continue
        rels.append(r)
    # newest first; facts with no event time last
    rels.sort(key=lambda r: _iso(r.event_time) or "", reverse=True)
    rels = rels[:MAX_CONNECTIONS]
    gate = asyncio.Semaphore(8)

    async def with_sources(r: Relation) -> dict:
        async with gate:
            src = await sources_of(graph, articles, r)
        out_going = r.from_entity == entity.id
        other_id = r.to_entity if out_going else r.from_entity
        other = names.get(other_id)
        return {
            "id": r.id,
            "type": r.type,
            "direction": "out" if out_going else "in",
            "other": {"id": other_id, "name": other.name if other else other_id, "type": other.type if other else "Thing"},
            "event_time": _iso(r.event_time),
            "source_count": r.source_count,
            "sources": src,
        }

    connections = await asyncio.gather(*(with_sources(r) for r in rels))
    changes = [c for c in connections if since and c["event_time"] and c["event_time"][:10] >= since[:10]]
    timeline = sorted(mentioned_in.values(), key=lambda a: a["published_at"] or "")
    return {
        "entity": {"id": entity.id, "name": entity.name, "type": entity.type, "aliases": entity.aliases,
                   "source_count": entity.source_count, "created_at": _iso(entity.created_at)},
        "connections": connections,
        "since": since,
        "changes": changes,
        "timeline": timeline,
        "first_seen": timeline[0]["published_at"] if timeline else None,
        "last_seen": timeline[-1]["published_at"] if timeline else None,
    }


async def connect(graph: SelfGraph, articles: Mapping[str, Article], src: str, dst: str, *,
                  as_of: str | None = None) -> dict:
    p = await graph.find_path(src, dst, max_depth=4, as_of=as_of)
    steps = await asyncio.gather(*(sources_of(graph, articles, s.relation, limit=2) for s in p.steps))
    return {
        "found": p.found,
        "start": {"id": p.start.id, "name": p.start.name, "type": p.start.type},
        "end": {"id": p.end.id, "name": p.end.name, "type": p.end.type},
        "steps": [
            {"relation": s.relation.type, "direction": s.direction,
             "entity": {"id": s.entity.id, "name": s.entity.name, "type": s.entity.type},
             "event_time": _iso(s.relation.event_time), "sources": srcs}
            for s, srcs in zip(p.steps, steps, strict=True)
        ],
    }
