"""Smoke test: SelfGraph writes versioned facts to HydraDB and reads them back.

Runs with no LLM. Uses a throwaway namespace so it never touches benchmark data.
"""
from __future__ import annotations

import asyncio
import uuid

from selfgraph import SelfGraph

from bench.config import settings


async def main() -> None:
    ns = f"smoke-{uuid.uuid4().hex[:8]}"
    async with SelfGraph(store=settings.hydradb_store(), namespace=ns) as graph:
        await graph.insert.facts(
            {
                "entities": [
                    {"id": "person:ann", "type": "Person", "name": "Ann Lee"},
                    {"id": "company:acme", "type": "Company", "name": "Acme"},
                    {"id": "company:globex", "type": "Company", "name": "Globex"},
                ],
            }
        )
        await graph.relations.create("person:ann", "WORKS_AT", "company:acme", event_time="2023-09-01")
        await graph.relations.create("person:ann", "WORKS_AT", "company:globex", event_time="2023-11-01")
        await graph.insert.text(
            "Ann Lee joined Globex in November after two years at Acme.",
            source_id="smoke-article",
            event_time="2023-11-02",
        )
        now = await graph.retrieve("where does Ann Lee work")
        then = await graph.retrieve("where does Ann Lee work", as_of="2023-10-01")
        print("namespace:", ns)
        print("--- now ---\n" + now.context)
        print("--- as of 2023-10-01 ---\n" + then.context)
        assert "Globex" in now.context, "expected the newer fact"
        print("OK: HydraDB + SelfGraph round trip works")


if __name__ == "__main__":
    asyncio.run(main())
