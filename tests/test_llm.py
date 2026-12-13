"""LLM client tests with a fake Anthropic client (no key, no network)."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from selfgraph.extraction.extractor import _EntitiesOut

from bench.llm import LLM


class _Block(SimpleNamespace):
    def model_dump(self):
        return dict(self.__dict__)


class FakeMessages:
    def __init__(self):
        self.calls = 0

    async def create(self, **payload):
        self.calls += 1
        if "tools" in payload:
            block = _Block(type="tool_use", id="t1", name=payload["tools"][0]["name"],
                           input={"entities": [{"type": "Person", "name": "Sam Bankman-Fried"}]})
        else:
            block = _Block(type="text", text="Yes")
        return SimpleNamespace(content=[block], stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=100, output_tokens=10))


def _llm(tmp_path):
    llm = LLM(model="claude-haiku-4-5", cache_path=tmp_path / "c.sqlite")
    fake = FakeMessages()
    llm._client = SimpleNamespace(messages=fake)
    return llm, fake


def test_complete_is_cached(tmp_path):
    llm, fake = _llm(tmp_path)
    a, r1 = asyncio.run(llm.complete("sys", "q", tag="answer:rag"))
    b, r2 = asyncio.run(llm.complete("sys", "q", tag="answer:rag"))
    assert a == b == "Yes" and fake.calls == 1
    assert not r1.cached and r2.cached and r2.input_tokens == 100
    assert abs(r1.cost_usd - (100 * 1 + 10 * 5) / 1e6) < 1e-12


def test_generate_validates_and_skips_unused_passes(tmp_path):
    llm, fake = _llm(tmp_path)
    out = asyncio.run(llm.generate(system="s", user="u", output=_EntitiesOut))
    assert out.entities[0].name == "Sam Bankman-Fried"
    from selfgraph.extraction.extractor import _DecisionsOut, _PreferencesOut
    assert asyncio.run(llm.generate(system="s", user="u", output=_PreferencesOut)) == {"preferences": []}
    assert asyncio.run(llm.generate(system="s", user="u", output=_DecisionsOut)) == {"decisions": []}
    assert fake.calls == 1
