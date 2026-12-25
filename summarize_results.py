"""Turn the JSON Lines records of verify_codeact.py --json into Markdown tables.

    python summarize_results.py results/models/*.jsonl

Prints how many runs were correct per model and task, how the other runs
ended, and how often each recovery branch was taken. Stdlib only.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path


def load(paths: list[str]) -> list[dict]:
    records = []
    for path in paths:
        for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}:{number}: not a JSON record ({exc})") from None
    return records


def _median(values: list[float]) -> str:
    values = [value for value in values if value is not None]
    if not values:
        return "–"
    middle = statistics.median(values)
    return f"{middle:g}" if float(middle).is_integer() else f"{middle:.1f}"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def outcomes(records: list[dict]) -> str:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for record in records:
        groups[(record["model"], record["task"])].append(record)
    rows = []
    for (model, task), runs in sorted(groups.items()):
        correct = sum(1 for run in runs if run["correct"])
        wrong = sum(1 for run in runs if run["completed"] and not run["correct"])
        ended = Counter(run["ended_by"] for run in runs if not run["completed"])
        rows.append([
            model,
            task,
            str(len(runs)),
            f"{correct} ({100 * correct / len(runs):.0f}%)",
            str(wrong),
            ", ".join(f"{name} ×{count}" for name, count in sorted(ended.items())) or "–",
            _median([run["llm_turns"] for run in runs]),
            _median([run["seconds"] for run in runs]),
        ])
    header = ["Model", "Task", "Runs", "Correct", "Wrong answer", "Ended without a result",
              "Median turns", "Median seconds"]
    return _table(header, rows)


def matrix(records: list[dict]) -> str:
    """Correct runs out of all runs, one row per model and one column per task."""
    cells: dict[tuple[str, str], list[bool]] = defaultdict(list)
    for record in records:
        cells[(record["model"], record["task"])].append(bool(record["correct"]))
    models = sorted({model for model, _ in cells})
    tasks = sorted({task for _, task in cells})
    rows = []
    for model in models:
        row, right, total = [model], 0, 0
        for task in tasks:
            runs = cells.get((model, task))
            row.append(f"{sum(runs)}/{len(runs)}" if runs else "–")
            right += sum(runs or [])
            total += len(runs or [])
        rows.append([*row, f"{right}/{total} ({100 * right / total:.0f}%)"])
    return _table(["Model", *tasks, "All tasks"], rows)


# NOOA counters that restate the turn and cell counts of the outcome table.
_SKIP = ("turn_count", "exec_python.")


def counts(records: list[dict], source: str) -> str:
    """How often each thing was counted, one row per name and one column per model."""
    per_model: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        per_model[record["model"]]  # a model with no counts still gets its column
        for name, count in (record.get(source) or {}).items():
            if not name.startswith(_SKIP):
                per_model[record["model"]][name] += count
    names = sorted({name for found in per_model.values() for name in found})
    if not names:
        return "Nothing was counted in any run."
    models = sorted(per_model)
    rows = [[f"`{name}`", *[str(per_model[m].get(name, 0)) for m in models]] for name in names]
    return _table(["", *models], rows)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    records = load(sys.argv[1:])
    if not records:
        print("no records", file=sys.stderr)
        return 1
    print(f"## Correct runs out of all runs\n\n{matrix(records)}\n")
    print(f"## Outcomes\n\n{outcomes(records)}\n")
    print("## Recovery branches taken (total over all runs)\n")
    print("Counted by verify_codeact.py from the events of each run.\n")
    print(counts(records, "branches") + "\n")
    print("## NOOA's own counters (total over all runs)\n")
    print(counts(records, "harness"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
