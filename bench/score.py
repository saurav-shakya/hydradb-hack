"""Scoring. Two metrics, reported side by side.

- `official`: MultiHop-RAG's own rule from `qa_evaluate.py` in github.com/yixuantt/MultiHop-RAG:
  correct if the lowercased answer and gold share at least one whitespace token.
  It is lenient: a long answer can match by accident. We keep it for comparability.
- `strict`: normalized exact match (lowercase, punctuation and articles removed).
  This is the number we lead with.
"""
from __future__ import annotations

import random
import re
import string

_PUNCT = re.compile(f"[{re.escape(string.punctuation)}‘’“”]")
_ARTICLES = re.compile(r"\b(a|an|the)\b")


def official(pred: str, gold: str) -> bool:
    return bool(set(pred.lower().split()) & set(gold.lower().split()))


def normalize(text: str) -> str:
    text = _PUNCT.sub(" ", text.lower())
    text = _ARTICLES.sub(" ", text)
    return " ".join(text.split())


def strict(pred: str, gold: str) -> bool:
    return normalize(pred) == normalize(gold)


def bootstrap_ci(values: list[float], *, iters: int = 2000, seed: int = 7) -> tuple[float, float]:
    """95% percentile bootstrap interval of the mean."""
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(iters))
    return means[int(0.025 * iters)], means[int(0.975 * iters) - 1]


def paired_bootstrap_p(a: list[float], b: list[float], *, iters: int = 5000, seed: int = 11) -> float:
    """One-sided p-value that system b is not better than system a, on the same questions."""
    assert len(a) == len(b)
    n = len(a)
    if n == 0:
        return 1.0
    rng = random.Random(seed)
    diffs = [y - x for x, y in zip(a, b)]
    worse = 0
    for _ in range(iters):
        s = sum(diffs[rng.randrange(n)] for _ in range(n))
        worse += s <= 0
    return worse / iters
