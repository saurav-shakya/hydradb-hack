"""One Anthropic client for everything: graph extraction, RAG answers, graph answers.

- Same model for both systems (default `claude-haiku-4-5`).
- Every request is cached on disk (SQLite), keyed by a hash of the full request.
  A rerun of `make eval` reads the cache, so it is free and returns the same text.
  The cache stores the original token usage and latency, so reruns report the
  numbers measured when the call was really made.
- Every call is recorded in a ledger with a tag (`ingest`, `answer:rag`, ...), so cost
  and latency per question come from real `usage` fields, not estimates.
- `generate(system=, user=, output=)` makes this object a SelfGraph `LLMClient`.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sqlite3
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from bench.config import settings

T = TypeVar("T", bound=BaseModel)

# USD per million tokens (Anthropic list price).
PRICES = {
    "claude-haiku-4-5": (1.00, 5.00),
}

# SelfGraph runs four extraction passes per chunk. News has no user preferences or
# decision traces, so those two passes are answered empty without an LLM call.
SKIPPED_PASSES = {"preferences", "decisions"}

# WIREPATH_FAKE_LLM=1 answers every call with a fixed reply. For testing the pipeline
# without a key; run names get a "fake-" prefix so these never pass for real results.
FAKE = os.getenv("WIREPATH_FAKE_LLM") == "1"


@dataclass
class CallRecord:
    tag: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    cached: bool

    @property
    def cost_usd(self) -> float:
        p_in, p_out = PRICES.get(settings.llm_model, (0.0, 0.0))
        return (self.input_tokens * p_in + self.output_tokens * p_out) / 1e6


@dataclass
class Ledger:
    records: list[CallRecord] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, rec: CallRecord) -> None:
        with self._lock:
            self.records.append(rec)

    def summary(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for r in self.records:
            s = out[r.tag]
            s["calls"] += 1
            s["cached_calls"] += int(r.cached)
            s["input_tokens"] += r.input_tokens
            s["output_tokens"] += r.output_tokens
            s["cost_usd"] += r.cost_usd
        return {k: dict(v) for k, v in out.items()}


class _Cache:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS calls (key TEXT PRIMARY KEY, response TEXT, "
            "input_tokens INT, output_tokens INT, latency_s REAL, created_at REAL)"
        )
        self._lock = threading.Lock()

    def get(self, key: str) -> tuple[str, int, int, float] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT response, input_tokens, output_tokens, latency_s FROM calls WHERE key=?", (key,)
            ).fetchone()
        return row

    def put(self, key: str, response: str, inp: int, out: int, latency: float) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO calls VALUES (?,?,?,?,?,?)", (key, response, inp, out, latency, time.time())
            )
            self._conn.commit()


class LLM:
    """Cached Anthropic client. Also a SelfGraph `LLMClient` through `generate`."""

    def __init__(
        self,
        model: str | None = None,
        *,
        concurrency: int = 8,
        cache_path: Path | None = None,
        offline: bool = False,
        tag: str = "ingest",
    ) -> None:
        self.model = model or settings.llm_model
        self.concurrency = concurrency  # SelfGraph reads this: chunks extracted at once
        self.ledger = Ledger()
        self.tag = tag
        self._cache = _Cache(cache_path or settings.cache_dir / "llm.sqlite")
        self._offline = offline or os.getenv("WIREPATH_OFFLINE") == "1"
        self._gate = asyncio.Semaphore(concurrency)
        self._client = None

    @property
    def client(self):
        if self._client is None:
            from anthropic import AsyncAnthropic

            # Explicit base URL: some shells (e.g. agent sandboxes) set ANTHROPIC_BASE_URL to a proxy.
            self._client = AsyncAnthropic(
                base_url=os.getenv("WIREPATH_ANTHROPIC_BASE_URL", "https://api.anthropic.com"),
                max_retries=6,
                timeout=120,
            )
        return self._client

    @staticmethod
    def _key(payload: dict[str, Any]) -> str:
        return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    async def _call(self, payload: dict[str, Any], tag: str) -> tuple[Any, CallRecord]:
        if FAKE:
            # Pipeline smoke tests only: no API call, nothing cached, zero tokens.
            rec = CallRecord(tag, 0, 0, 0.0, cached=False)
            self.ledger.add(rec)
            return [{"type": "text", "text": "Fake reply.\nAnswer: Yes"}], rec
        key = self._key(payload)
        hit = self._cache.get(key)
        if hit is not None:
            response, inp, out, latency = hit
            rec = CallRecord(tag, inp, out, latency, cached=True)
            self.ledger.add(rec)
            return json.loads(response), rec
        if self._offline:
            raise RuntimeError("offline mode: request not in cache (run without WIREPATH_OFFLINE=1)")
        async with self._gate:
            start = time.perf_counter()
            msg = await self.client.messages.create(**payload)
            latency = time.perf_counter() - start
        if msg.stop_reason == "max_tokens":
            raise RuntimeError(f"hit max_tokens ({payload['max_tokens']}) for tag {tag}")
        content = [b.model_dump() for b in msg.content]
        self._cache.put(key, json.dumps(content), msg.usage.input_tokens, msg.usage.output_tokens, latency)
        rec = CallRecord(tag, msg.usage.input_tokens, msg.usage.output_tokens, latency, cached=False)
        self.ledger.add(rec)
        return content, rec

    async def complete(self, system: str, user: str, *, max_tokens: int = 1024, tag: str = "answer") -> tuple[str, CallRecord]:
        """Plain text answer. No temperature is sent (model default); the cache makes reruns identical."""
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        content, rec = await self._call(payload, tag)
        text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
        return text.strip(), rec

    async def generate(self, *, system: str, user: str, output: type[T]) -> T | dict:
        """SelfGraph extraction hook: structured output through one forced tool call."""
        fields = set(output.model_fields)
        if fields & SKIPPED_PASSES:
            return {name: [] for name in fields}
        tool_name = "record_" + "_".join(sorted(fields))
        payload = {
            "model": self.model,
            "max_tokens": 8192,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "tools": [
                {
                    "name": tool_name,
                    "description": f"Record the extracted {', '.join(sorted(fields))}.",
                    "input_schema": output.model_json_schema(),
                }
            ],
            "tool_choice": {"type": "tool", "name": tool_name},
        }
        content, _ = await self._call(payload, self.tag)
        for block in content:
            if block.get("type") == "tool_use":
                return output.model_validate(block["input"])
        raise RuntimeError(f"no tool_use block in reply for {tool_name}")


async def _check() -> None:
    """`make llm-check`: one tiny real call, to confirm the key and model work."""
    llm = LLM(cache_path=settings.cache_dir / "llm-check.sqlite")
    text, rec = await llm.complete("Reply with one word.", "Say OK.", max_tokens=10, tag="check")
    print(f"model={llm.model} reply={text!r} tokens={rec.input_tokens}+{rec.output_tokens} latency={rec.latency_s:.2f}s")


if __name__ == "__main__":
    asyncio.run(_check())
