"""Turn the JSON Lines records of verify_codeact.py --json into Markdown tables.

    python summarize_results.py results/models/*.jsonl

Prints how many runs were correct per model and task, how the other runs
ended, how many turns and seconds a run took, and how often each recovery
branch was taken. Stdlib only.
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


def _nested(runs: list[dict]) -> str:
    """Nested generation calls in these runs; records made before the field existed give "–"."""
    known = [run["nested_calls"] for run in runs if run.get("nested_calls") is not None]
    return str(sum(known)) if known else "–"


def _outcome_cells(runs: list[dict]) -> list[str]:
    correct = sum(1 for run in runs if run["correct"])
    wrong = sum(1 for run in runs if run["completed"] and not run["correct"])
    ended = Counter(run["ended_by"] for run in runs if not run["completed"])
    return [
        str(len(runs)),
        f"{correct} ({100 * correct / len(runs):.0f}%)",
        str(wrong),
        ", ".join(f"{name} ×{count}" for name, count in sorted(ended.items())) or "–",
        _median([run["llm_turns"] for run in runs]),
        _median([run["seconds"] for run in runs]),
    ]


_OUTCOME_HEADER = ["Runs", "Correct", "Wrong answer", "Ended without a result",
                   "Median turns", "Median seconds"]


def outcomes(records: list[dict]) -> str:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for record in records:
        groups[(record["model"], record["task"])].append(record)
    rows = [[model, task, *_outcome_cells(runs), _nested(runs)]
            for (model, task), runs in sorted(groups.items())]
    return _table(["Model", "Task", *_OUTCOME_HEADER, "Nested calls"], rows)


def per_model(records: list[dict]) -> str:
    """All runs of a model taken together."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        groups[record["model"]].append(record)
    rows = []
    for model, runs in sorted(groups.items()):
        minutes = sum(run["seconds"] or 0 for run in runs) / 60
        rows.append([model, *_outcome_cells(runs), f"{minutes:.0f}", _nested(runs)])
    return _table(["Model", *_OUTCOME_HEADER, "Total minutes", "Nested calls"], rows)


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
    print(f"## Outcomes per model\n\n{per_model(records)}\n")
    print(f"## Outcomes per model and task\n\n{outcomes(records)}\n")
    print("Turns count every LLM turn of a run, those of nested generation calls included.\n")
    print("## Recovery branches taken (total over all runs)\n")
    print("Counted by verify_codeact.py from the events of each run.\n")
    print(counts(records, "branches") + "\n")
    print("## NOOA's own counters (total over all runs)\n")
    print(counts(records, "harness"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
