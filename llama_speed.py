#!/usr/bin/env python3
"""Token throughput of llama-server runs, read from their logs.

    python llama_speed.py results/models/*/server.log

llama-server prints two ``print_timing`` lines per request: one for the prompt
tokens it had to process (tokens already in its cache are not counted) and one
for the tokens it generated. This adds them up per log and prints a Markdown
table. The name of a model is the name of the directory its log is in.
"""

from __future__ import annotations

import re
import statistics
import sys
from pathlib import Path

_TIMING = re.compile(
    r"print_timing:.*?\|\s*(prompt eval|eval) time =\s*([\d.]+) ms /\s*(\d+) tokens"
)


def read_log(path: Path) -> dict[str, list[tuple[float, int]]]:
    """Return (milliseconds, tokens) pairs for prompt processing and generation."""
    found: dict[str, list[tuple[float, int]]] = {"prompt eval": [], "eval": []}
    for line in path.read_text(errors="replace").splitlines():
        match = _TIMING.search(line)
        if match:
            found[match.group(1)].append((float(match.group(2)), int(match.group(3))))
    return found


def _rate(pairs: list[tuple[float, int]]) -> str:
    milliseconds = sum(ms for ms, _ in pairs)
    tokens = sum(n for _, n in pairs)
    return f"{tokens / (milliseconds / 1000):.1f}" if milliseconds else "-"


def _median_tokens(pairs: list[tuple[float, int]]) -> str:
    return f"{statistics.median(n for _, n in pairs):.0f}" if pairs else "-"


def main() -> int:
    paths = [Path(arg) for arg in sys.argv[1:]]
    if not paths:
        print(__doc__, file=sys.stderr)
        return 2
    print(
        "| model | requests | prompt tokens processed | prompt tokens/s "
        "| generated tokens | generated tokens/s | median generated tokens per request |"
    )
    print("|---|---|---|---|---|---|---|")
    for path in paths:
        found = read_log(path)
        prompt, generated = found["prompt eval"], found["eval"]
        print(
            f"| {path.parent.name} | {len(generated)} "
            f"| {sum(n for _, n in prompt)} | {_rate(prompt)} "
            f"| {sum(n for _, n in generated)} | {_rate(generated)} "
            f"| {_median_tokens(generated)} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
