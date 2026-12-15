"""Write results/report.md from run summaries.

    python -m bench.report --split test

Reads bench/frozen.json for the runs that make up the headline table, then compares
each system against RAG on the same questions with a paired bootstrap test.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from bench.config import ROOT, settings
from bench.score import paired_bootstrap_p

FROZEN = ROOT / "bench" / "frozen.json"
README = ROOT / "README.md"
START, END = "<!-- results:start -->", "<!-- results:end -->"
TYPES = ("inference_query", "comparison_query", "temporal_query", "null_query")


def load(split: str, name: str) -> tuple[dict, list[dict]]:
    d = settings.results_dir / "runs" / split
    summary = json.loads((d / f"{name}.summary.json").read_text())
    rows = [json.loads(line) for line in (d / f"{name}.jsonl").read_text().splitlines()]
    return summary, rows


def pct(x: float | None) -> str:
    return "-" if x is None else f"{100 * x:.1f}"


def update_readme(table: list[str], path: Path = README) -> bool:
    """Put the headline table between the README's results markers, so the README shows what make eval wrote.

    Returns False when the README has no markers, and leaves it unchanged.
    """
    text = path.read_text()
    if START not in text or END not in text:
        return False
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    path.write_text(head + START + "\n" + "\n".join(table) + "\n" + END + tail)
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="test")
    parser.add_argument("--limit", type=int, help="report the runs made with the same --limit")
    args = parser.parse_args()
    frozen = json.loads(FROZEN.read_text())
    suffix = f"-limit{args.limit}" if args.limit else ""
    runs = {label: load(args.split, run["name"] + suffix) for label, run in frozen["runs"].items()}
    base_rows = runs["rag"][1]

    lines = [
        f"# Results: MultiHop-RAG `{args.split}` split",
        "",
        f"Model: `{frozen['model']}` for every system. Questions: {runs['rag'][0]['overall']['n']}. "
        f"Frozen at commit `{frozen.get('commit', 'see git log')}`.",
        "",
        *([f"**Subset:** the first {args.limit} questions of the seeded `{args.split}` split "
           "(`bench/split.json` order), not the whole split. Run without `--limit` for every question.", ""]
          if args.limit else []),
        "**Strict** = normalized exact match (headline). **Official** = MultiHop-RAG's own scorer "
        "(one shared word counts). 95% bootstrap intervals in brackets. "
        "p = paired bootstrap, one-sided, that the system is not better than RAG on strict.",
        "",
        "| System | Strict | Official | Evidence recall | $/question | p50 latency | p95 latency | p vs RAG |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for label, (summary, rows) in runs.items():
        o = summary["overall"]
        lo, hi = o["strict_ci95"]
        p = "-" if label == "rag" else f"{paired_bootstrap_p([r['strict'] for r in base_rows], [r['strict'] for r in rows]):.3f}"
        lines.append(
            f"| {label} | {pct(o['strict'])} [{pct(lo)}, {pct(hi)}] | {pct(o['official'])} | {pct(o['evidence_recall'])} "
            f"| ${o['cost_usd_per_q']:.4f} | {o['latency_s_p50']:.2f}s | {o['latency_s_p95']:.2f}s | {p} |"
        )
    headline = lines[2:]
    lines += ["", "## By question type (strict / official)", "", "| System | " + " | ".join(TYPES) + " |", "|---" * (len(TYPES) + 1) + "|"]
    for label, (summary, _) in runs.items():
        cells = []
        for t in TYPES:
            b = summary["by_type"].get(t)
            cells.append("-" if b is None else f"{pct(b['strict'])} / {pct(b['official'])} (n={b['n']})")
        lines.append(f"| {label} | " + " | ".join(cells) + " |")

    ingest = settings.cache_dir / f"ingest-cost-{settings.namespace}.json"
    if ingest.exists():
        cost = sum(v["cost_usd"] for v in json.loads(ingest.read_text()).values())
        lines += ["", f"One-time graph build (LLM extraction of 609 articles): ${cost:.2f}."]
    lines += ["", "Every row traces to `results/runs/<split>/<run>.jsonl`, one line per question.", ""]
    table = {
        "split": args.split,
        "model": frozen["model"],
        "systems": {
            label: {
                "overall": summary["overall"],
                "by_type": summary["by_type"],
                "p_vs_rag": None if label == "rag" else paired_bootstrap_p(
                    [r["strict"] for r in base_rows], [r["strict"] for r in rows]),
            }
            for label, (summary, rows) in runs.items()
        },
    }
    web_json = ROOT / "web" / "public" / "benchmark.json"
    web_json.write_text(json.dumps(table, indent=1))
    out = settings.results_dir / f"report-{args.split}{suffix}.md"
    out.write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"wrote {out}")
    if args.split == "test" and update_readme(headline + ["", f"Full report: [{out.relative_to(ROOT)}]({out.relative_to(ROOT)})."]):
        print(f"updated {README.name}")


if __name__ == "__main__":
    main()
