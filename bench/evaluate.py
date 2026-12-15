"""`make eval`: run every frozen system on a split, then write the report.

    python -m bench.evaluate --split test

The settings come from bench/frozen.json, fixed on dev before the test run.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

from bench.report import FROZEN


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="test", choices=["dev", "test"])
    parser.add_argument("--limit", type=int, help="only the first N questions of the split (a smoke run)")
    args = parser.parse_args()
    limit = ["--limit", str(args.limit)] if args.limit else []
    frozen = json.loads(FROZEN.read_text())
    for label, run in frozen["runs"].items():
        cmd = [sys.executable, "-m", "bench.run", *run["args"], "--split", args.split, "--name", run["name"], *limit]
        print("$", " ".join(cmd[1:]), flush=True)
        subprocess.run(cmd, check=True)
    subprocess.run([sys.executable, "-m", "bench.report", "--split", args.split, *limit], check=True)


if __name__ == "__main__":
    main()
