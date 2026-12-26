"""Watch NOOA's CodeAct loop turn by turn.

Runs a generation method and prints every event the loop records, together
with the session counters (iteration, error_count, text-only, result errors)
at the moment each one changes. With --json, each run also appends one record
to a JSON Lines file (see summarize_results.py).

Real local model (Ollama):
    python verify_codeact.py --model ollama_chat/qwen2.5-coder:14b \
        --api-base http://localhost:11434

Any OpenAI-compatible server (LM Studio, llama.cpp, vLLM):
    python verify_codeact.py --model openai/<model-id> \
        --api-base http://localhost:1234/v1 --api-key none

Every task, five times each, one record per run:
    python verify_codeact.py --model ... --task all --repeat 5 \
        --wall-clock 600 --json results/models/<name>.jsonl

Scripted scenarios (start fake_llm_server.py first):
    python verify_codeact.py --scenario branches
    python verify_codeact.py --scenario <name>     # --help lists them
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import contextvars
import datetime
import json
import os
import sys
import threading
import time
import urllib.request
from collections import Counter
from dataclasses import dataclass
from typing import Any

from nooa.config import CodeActConfig
from nooa.config.strategy_config import LoopGuardConfig
from nooa.runtime.event_manager import EventManager
from nooa.runtime.harness_metrics import HarnessMetrics
from nooa.strategies import codeact as codeact_module
from nooa.strategies.codeact import CodeActSession
from nooa.unifiedllm.http_config import HttpConfig
from nooa.unifiedllm.registry import get_llm_client
from nooa.unifiedllm.retry_config import RetryConfig

from shop import (
    PRICES,
    STOCK,
    Inventory,
    Line,
    Order,
    Partial,
    Price,
    Report,
    make_agent_class,
)

# ── tasks ───────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Task:
    """One generation method, the arguments to call it with, and the right answer."""

    method: str
    kwargs: dict[str, Any]
    expected: Any
    kind: str


def _tasks() -> dict[str, Task]:
    items = ["apple", "pear", "plum"]
    quantities = {"apple": 2, "plum": 3}
    mixed = ["apple", "kiwi", "plum", "fig"]
    lines = [
        Line(item=item, quantity=n, subtotal=n * PRICES[item]) for item, n in quantities.items()
    ]
    return {
        "lookup": Task(
            "lookup", {"item": "pear"}, Price(item="pear", price=PRICES["pear"]), "one lookup"
        ),
        "summarize": Task(
            "summarize",
            {"items": items},
            Report(total=sum(PRICES[i] for i in items), count=len(items)),
            "several steps of arithmetic",
        ),
        "inventory": Task(
            "inventory",
            {"items": items},
            Inventory(
                value=sum(PRICES[i] * STOCK[i] for i in items),
                out_of_stock=[i for i in items if STOCK[i] == 0],
            ),
            "two methods combined",
        ),
        "order": Task(
            "order",
            {"quantities": quantities},
            Order(lines=lines, total=sum(line.subtotal for line in lines)),
            "nested return type",
        ),
        "tolerant": Task(
            "tolerant",
            {"items": mixed},
            Partial(
                total=sum(PRICES[i] for i in mixed if i in PRICES),
                skipped=[i for i in mixed if i not in PRICES],
            ),
            "an error to recover from",
        ),
    }


TASKS = _tasks()

# ── instrumentation ─────────────────────────────────────────────────────────

_t0 = time.monotonic()
_last_event = time.monotonic()
_session: CodeActSession | None = None
_stats: Counter[str] = Counter()
_branches: Counter[str] = Counter()
_harness: Counter[str] = Counter()


@dataclass
class _Call:
    """One generation call. ``depth`` is 1 for the call under test and 2 or more
    for a call a cell made to another generation method of the agent."""

    depth: int = 1
    in_turns: bool = False  # False while the prefill cells run, before the first turn


_top_call = _Call()
# Set while a generation call runs. Tasks started inside it (a cell, a nested
# call) inherit the value, so every event can be traced back to its call.
_current_call: contextvars.ContextVar[_Call | None] = contextvars.ContextVar(
    "verify_codeact_call", default=None
)


def _call() -> _Call:
    return _current_call.get() or _top_call


def _reset_run_state() -> None:
    global _t0, _last_event, _session, _top_call
    _t0 = _last_event = time.monotonic()
    _session = None
    _top_call = _Call()
    _stats.clear()
    _branches.clear()
    _harness.clear()


def _log(kind: str, text: str) -> None:
    """Print one event line; events of a nested call are marked with ``┆``.

    NOOA redirects ``sys.stdout`` while a cell runs and shows what was printed to
    the model. An event of a nested call happens inside a cell, so the line goes
    to the process's real stdout: the model must never see this script's output.
    """
    global _last_event
    _last_event = time.monotonic()
    mark = "┆ " * (_call().depth - 1)
    out = sys.__stdout__ or sys.stdout
    out.write(f"[{_last_event - _t0:6.2f}s] {mark}{kind:<9} {text}\n")
    out.flush()


def start_watchdog(limit: float) -> None:
    """End the process when nothing has been logged for ``limit`` seconds.

    A cell that never awaits holds the event loop, so nothing inside the loop
    can stop it; a thread still gets to run and can end the process.
    """

    def watch() -> None:
        while True:
            time.sleep(0.5)
            idle = time.monotonic() - _last_event
            if idle >= limit:
                print(
                    f"\n── watchdog ──\nno event for {idle:.0f}s: the process is stuck "
                    f"(most likely inside a cell that never yields). Ending it.\n"
                    f"counters at the time: {_counters()}",
                    flush=True,
                )
                os._exit(3)

    threading.Thread(target=watch, daemon=True).start()


def _clip(value: object, limit: int = 150) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _counter_values() -> dict[str, int]:
    s = _session
    if s is None:
        return {}
    return {
        "iteration": s.iteration,
        "error_count": s.error_count,
        "text_only": s.consecutive_text_only,
        "result_errors": s.result_error_count,
        "api_errors": s.consecutive_api_errors,
        "length_recoveries": s.length_recoveries,
    }


def _counters() -> str:
    s = _session
    if s is None:
        return ""
    return (
        f"iteration={s.iteration} error_count={s.error_count}/{s.max_retries} "
        f"text_only={s.consecutive_text_only} result_errors={s.result_error_count} "
        f"api_errors={s.consecutive_api_errors} length_recoveries={s.length_recoveries}"
    )


# Recorded on every turn and not part of the loop's control flow.
_QUIET = {
    "BeforeAgentCall", "AfterAgentCall", "SystemPrompt", "LiveContext",
    "LLMCallStart", "LLMCallEnd",
}


def _classify_cell(event: object) -> None:
    """Count what happened to one of the model's cells (prefill cells are not counted)."""
    if not _call().in_turns:
        _stats["prefill_cells"] += 1
        return
    _stats["model_cells"] += 1
    error = str(getattr(event, "error", "") or "")
    stderr = str(getattr(event, "stderr", "") or "")
    status = getattr(getattr(event, "execution_status", None), "name", "")
    if "return_result validation error" in stderr:
        _branches["result_invalid"] += 1
    elif error.startswith("TimeoutError: Code execution timed out"):
        _branches["cell_timeout"] += 1
    elif "Code validation failed" in error or error.startswith("RestrictedCodeError"):
        _branches["cell_rejected"] += 1
    elif status == "ERROR":
        _branches["cell_exception"] += 1
    elif status == "CANCELLED":
        _branches["cell_cancelled"] += 1


def _classify_text(name: str, event: object) -> None:
    content = str(getattr(event, "content", "") or "")
    if name == "TextOnlyReply":
        _branches["text_only"] += 1
    elif name == "LoopGuardTriggered":
        _branches[f"loop_guard_{getattr(event, 'action', 'unknown')}"] += 1
    elif name == "DebugTrace" and content.startswith("Truncated response"):
        _branches["truncated"] += 1
    elif name == "DebugTrace" and content.startswith("Empty response"):
        _branches["empty_response"] += 1
    elif name == "Error" and content.startswith("LLM API error"):
        _branches["api_error"] += 1
    elif name == "Error" and content.startswith("Invalid arguments for tool"):
        _branches["invalid_arguments"] += 1


def _classify_tool_result(content: object) -> None:
    text = str(content or "")
    if text.startswith("Unknown tool"):
        _branches["unknown_tool"] += 1
    elif text.startswith("Invalid result") or text.startswith("return_result validation failed"):
        _branches["result_invalid"] += 1
    elif text.startswith("Not executed") and "loop guard" not in text:
        _branches["tool_call_not_executed"] += 1


def _describe(event: object) -> str | None:
    name = type(event).__name__
    get = lambda field, default="": getattr(event, field, default)  # noqa: E731
    if name == "BeforeTurn":
        _call().in_turns = True
        _stats["llm_turns"] += 1
        if _call().depth > 1:
            _stats["nested_turns"] += 1
        if _call().depth > 1:  # the counters shown are those of the call under test
            return f"turn {get('turn_number')} begins"
        return f"turn {get('turn_number')} begins   [{_counters()}]"
    if name == "AfterTurn":
        return (
            f"turn {get('turn_number')} ends: final={get('is_final')} "
            f"success={get('success')} exception={get('exception_type')}"
        )
    if name == "ToolCallEvent":
        result = get("result", None)
        if result is not None:
            _classify_tool_result(result.content)
        suffix = f" -> {result.result_status.name}: {_clip(result.content, 80)}" if result else ""
        return f"{get('name')}({_clip(get('arguments'), 110)}){suffix}"
    if name == "PythonOutput":
        _stats["cells"] += 1
        _classify_cell(event)
        parts = [f"Out[{get('execution_count')}] status={get('execution_status').name}"]
        for field in ("stdout", "stderr", "error"):
            if get(field):
                parts.append(f"{field}={_clip(get(field), 110)!r}")
        if get("value", None) is not None:
            parts.append(f"value={_clip(get('value'), 60)!r}")
        return " ".join(parts)
    if name in ("Error", "Feedback", "DebugTrace", "LoopGuardTriggered"):
        _classify_text(name, event)
        return _clip(get("content"))
    if name == "TextOnlyReply":
        _classify_text(name, event)
        return f"handler={get('handler')} action={get('action')} text={_clip(get('content'), 80)!r}"
    if name == "Task":
        return _clip(get("prompt"), 100)
    if name == "LLMResponse":
        return f"finish_reason={get('finish_reason')} tool_calls={len(get('tool_calls', None) or [])}"
    if name in _QUIET:
        return None
    return _clip(event, 120)


_installed = False


def install_instrumentation() -> None:
    global _installed
    if _installed:
        return
    _installed = True
    original_add, original_update = EventManager.add, EventManager.update

    def add(self: EventManager, event: object, **kwargs: object) -> str:
        text = _describe(event)
        if text is not None:
            _log(type(event).__name__[:9], text)
        return original_add(self, event, **kwargs)

    def update(self: EventManager, key: str, **fields: object) -> bool:
        result = fields.get("result")
        if result is not None:
            _classify_tool_result(result.content)
            _log("  update", f"tool result -> {result.result_status.name}: {_clip(result.content, 90)}")
        return original_update(self, key, **fields)

    EventManager.add, EventManager.update = add, update  # type: ignore[method-assign]

    original_init = CodeActSession.__post_init__

    def post_init(self: CodeActSession) -> None:
        global _session
        original_init(self)
        if _call().depth == 1:  # the final counters reported are those of the call under test
            _session = self
        _log("session", f"max_iterations={self.max_iterations} max_retries={self.max_retries} "
             f"loop_guard={'on' if self.loop_guard else 'off'}")

    CodeActSession.__post_init__ = post_init  # type: ignore[method-assign]

    # A cell may await another generation method of the agent, which starts a
    # second CodeAct session inside the first. CodeActStrategy.execute enters
    # the call's namespace once per generation call, so wrapping that context
    # manager marks where each call begins and ends.
    original_enter = codeact_module.enter_call_namespace

    @contextlib.contextmanager
    def enter_call_namespace(*args: Any, **kwargs: Any) -> Any:
        outer = _current_call.get()
        this = _Call(depth=outer.depth + 1) if outer else _top_call
        if outer:
            _stats["nested_calls"] += 1
        token = _current_call.set(this)
        try:
            with original_enter(*args, **kwargs) as namespace:
                yield namespace
        finally:
            _current_call.reset(token)

    codeact_module.enter_call_namespace = enter_call_namespace

    for method in ("record_error", "reset_errors", "record_text_only", "record_api_error"):
        original = getattr(CodeActSession, method)

        def wrapper(self: CodeActSession, _original=original, _method=method) -> None:
            before = (self.error_count, self.consecutive_text_only, self.consecutive_api_errors)
            _original(self)
            after = (self.error_count, self.consecutive_text_only, self.consecutive_api_errors)
            if before != after:
                _stats["counter_changes"] += 1
                _log("  counter", f"{_method}()  error_count={self.error_count}/{self.max_retries} "
                     f"text_only={self.consecutive_text_only} api_errors={self.consecutive_api_errors}")

        setattr(CodeActSession, method, wrapper)

    # NOOA's own per-generation counters (repairs it applied to the model's
    # output, among others). They are only written to a trace span, so take a
    # copy when the generation flushes them.
    original_flush = HarnessMetrics.flush_to_span

    def flush_to_span(self: HarnessMetrics) -> None:
        try:
            for key, value in self.to_span_attributes().items():
                if isinstance(value, bool) or not isinstance(value, int | float):
                    continue
                if "time" in key or "tracing" in key:
                    continue  # durations, not counts
                _harness[key.removeprefix("harness.")] += value
        except Exception:  # never let bookkeeping break the run
            pass
        original_flush(self)

    HarnessMetrics.flush_to_span = flush_to_span  # type: ignore[method-assign]


# ── configuration ───────────────────────────────────────────────────────────

SCENARIO_CONFIGS = {
    # A real model gets the three loop-level limits of docs/termination.md.
    "real": CodeActConfig(max_iterations=20, cell_timeout=60.0, loop_guard=LoopGuardConfig()),
    # Defaults, except for a cap so a model that never returns still ends.
    "branches": CodeActConfig(max_iterations=20),
    # max_retries stays 3: eight failing cells in a row must not trip it.
    "nonstop": CodeActConfig(max_iterations=8),
    "loopguard": CodeActConfig(
        max_iterations=20, loop_guard=LoopGuardConfig(repeat_threshold=3, window=10)
    ),
    # The five below keep every budget at its default; max_iterations is set
    # high so that it cannot be the reason the run ends.
    "textonly": CodeActConfig(max_iterations=20),
    "retrylimit": CodeActConfig(max_iterations=20),
    "badresult": CodeActConfig(max_iterations=20),
    "truncated": CodeActConfig(max_iterations=20),
    "apierror": CodeActConfig(max_iterations=20),
    # Tool-call handling and completion paths: defaults.
    "multicall": CodeActConfig(max_iterations=20),
    "inlinereturn": CodeActConfig(max_iterations=20),
    "explicitreturn": CodeActConfig(max_iterations=20),
    "fenced": CodeActConfig(max_iterations=20),
    "empty": CodeActConfig(max_iterations=20),
    # Guards.
    "repeatok": CodeActConfig(
        max_iterations=20, loop_guard=LoopGuardConfig(repeat_threshold=3, window=10)
    ),
    "celltimeout": CodeActConfig(max_iterations=20, cell_timeout=1.0),
    "astcheck": CodeActConfig(max_iterations=20),
    # cell_timeout is set to show that it does not end this cell.
    "infiniteloop": CodeActConfig(max_iterations=20, cell_timeout=1.0),
    # A cell that awaits another generation method of the agent.
    "nested": CodeActConfig(max_iterations=20),
    # The same, with a nested call that would take 30 s: the outer cell's
    # cell_timeout is what ends it.
    "nestedslow": CodeActConfig(max_iterations=20, cell_timeout=1.0),
}
# Scenarios that exist only to be run with --profile recommended.
for _name in ("busywork", "alternating", "emptyforever", "slowcell", "slowserver"):
    SCENARIO_CONFIGS[_name] = CodeActConfig(max_iterations=20)
# Scenarios for checking the tasks and the records: a correct solution of the
# chosen task, and a well-typed but wrong answer.
for _name in ("solve", "wronganswer"):
    SCENARIO_CONFIGS[_name] = CodeActConfig(max_iterations=20)
SCENARIOS = [name for name in SCENARIO_CONFIGS if name != "real"]

# The settings docs/termination.md recommends, with small numbers so that the
# runs are short. Used instead of the scenario's own config by --profile recommended.
RECOMMENDED = CodeActConfig(
    max_iterations=12,  # bounds the number of turns
    cell_timeout=2.0,  # bounds a cell that waits at an await
    loop_guard=LoopGuardConfig(),  # ends exact repeats early (7 repeats in 15 calls)
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", help="LiteLLM model string, e.g. ollama_chat/qwen2.5-coder:14b")
    parser.add_argument("--api-base", help="Endpoint of the local server")
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--scenario", choices=SCENARIOS,
                        help="Use the scripted fake server instead of a real model")
    parser.add_argument("--task", choices=[*TASKS, "all"], default="summarize",
                        help="Which task to run (default: summarize)")
    parser.add_argument("--repeat", type=int, default=1, metavar="N",
                        help="Run each task this many times")
    parser.add_argument("--json", metavar="PATH",
                        help="Append one JSON record per run to this file")
    parser.add_argument("--fake-port", type=int, default=8765)
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument("--watchdog", type=float, default=300.0, metavar="SECONDS",
                        help="End the process after this long without any event (0 disables)")
    parser.add_argument("--profile", choices=["scenario", "recommended"], default="scenario",
                        help="CodeActConfig to use: the scenario's own, or the recommended one")
    parser.add_argument("--wall-clock", type=float, default=0.0, metavar="SECONDS",
                        help="Run each run in a child process and kill it after this long (0 disables)")
    parser.add_argument("--llm-request-timeout", type=float, default=None, metavar="SECONDS",
                        help="Ceiling for one request to the model server (NOOA default: 600)")
    parser.add_argument("--llm-read-timeout", type=float, default=None, metavar="SECONDS",
                        help="Longest gap between bytes from the model server (NOOA default: 60)")
    return parser


def _check(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if bool(args.scenario) == bool(args.model):
        parser.error("give exactly one of --model (real local model) or --scenario (fake server)")
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    if args.scenario and args.scenario != "solve" and args.task != "summarize":
        parser.error(f"scenario {args.scenario!r} is written for the summarize task; "
                     f"use --scenario solve to run another task with the fake server")


def _fake_model(args: argparse.Namespace, task: str) -> str:
    return f"fake-solve-{task}" if args.scenario == "solve" else f"fake-{args.scenario}"


# ── one run ─────────────────────────────────────────────────────────────────


async def run_once(
    args: argparse.Namespace, task_name: str, repeat: int, position: int, total: int
) -> dict:
    """Run one task once; print its events and return its record.

    ``repeat`` counts the runs of this task from 1; ``position`` counts all runs from 1.
    """
    parser = build_parser()
    task = TASKS[task_name]
    client_options: dict[str, object] = {"max_tokens": args.max_tokens}
    timeouts = {
        "request_timeout": args.llm_request_timeout,
        "read_timeout": args.llm_read_timeout,
    }
    timeouts = {name: value for name, value in timeouts.items() if value is not None}
    if timeouts:
        client_options["http_config"] = HttpConfig(**timeouts)

    if args.scenario:
        mode = args.scenario
        model = _fake_model(args, task_name)
        fake = f"http://127.0.0.1:{args.fake_port}"
        try:  # start the scenario's replies from the first one
            urllib.request.urlopen(f"{fake}/reset/{model}", timeout=5).close()
        except OSError as exc:
            parser.error(f"fake server not reachable at {fake} ({exc}); start fake_llm_server.py")
        llm = get_llm_client(
            f"openai/{model}",
            api_base=f"{fake}/v1",
            api_key="none",
            **client_options,
            # No endpoint-level retries: every failure reaches the CodeAct loop,
            # so the loop's own budget is what is being observed.
            retry_config=RetryConfig(max_retries=0, rate_limit_extra_retries=0),
        )
    else:
        mode = "real"
        model = args.model
        overrides = dict(client_options)
        if args.api_base:
            overrides["api_base"] = args.api_base
        if args.api_key:
            overrides["api_key"] = args.api_key
        llm = get_llm_client(args.model, **overrides)

    # LiteLLM prints a coloured help banner on every failed request.
    import litellm

    litellm.suppress_debug_info = True

    install_instrumentation()
    _reset_run_state()
    config = RECOMMENDED if args.profile == "recommended" else SCENARIO_CONFIGS[mode]
    agent = make_agent_class(config)(llm=llm)
    if total > 1:
        print(f"\n══ run {position}/{total}  task={task_name} ══")
    profile = "  profile=recommended" if args.profile == "recommended" else ""
    shown_model = args.model or f"fake-{mode}"
    print(f"mode={mode}  model={shown_model}{profile}")
    print(f"expected result: {task.expected!r}\n")

    started_at = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    started = time.monotonic()
    completed, correct, ended_by, detail = False, None, "?", ""
    try:
        result = await getattr(agent, task.method)(**task.kwargs)
        completed, correct, ended_by = True, result == task.expected, "return"
        detail = _clip(repr(result), 220)
        outcome = f"returned {result!r}  ({'correct' if correct else 'WRONG VALUE'})"
    except Exception as exc:  # the loop's own terminal errors are the thing under test
        ended_by, detail = type(exc).__name__, _clip(exc, 220)
        outcome = f"raised {ended_by}: {detail}"
    finally:
        await llm.aclose()
    seconds = round(time.monotonic() - started, 2)

    print("\n── summary ──")
    print(f"outcome:        {outcome}")
    print(f"LLM turns:      {_stats['llm_turns']}")
    if _stats["nested_calls"]:
        print(f"nested calls:   {_stats['nested_calls']} "
              f"({_stats['nested_turns']} of the LLM turns were theirs)")
    print(f"cells executed: {_stats['cells']} (includes prefill cells)")
    print(f"final counters: {_counters()}")
    return {
        "schema": 1,
        "started_at": started_at,
        "model": model,
        "scenario": args.scenario,
        "task": task_name,
        "profile": args.profile,
        "max_tokens": args.max_tokens,
        "run": repeat,
        "completed": completed,
        "correct": correct,
        "ended_by": ended_by,
        "detail": detail,
        "llm_turns": _stats["llm_turns"],
        "nested_calls": _stats["nested_calls"],
        "nested_turns": _stats["nested_turns"],
        "model_cells": _stats["model_cells"],
        "prefill_cells": _stats["prefill_cells"],
        "seconds": seconds,
        "counters": _counter_values(),
        "branches": dict(sorted(_branches.items())),
        "harness": dict(sorted(_harness.items())),
    }


def run_in_child(argv: list[str], task_name: str, repeat: int, position: int, total: int) -> dict:
    """Entry point of the child process started for --wall-clock."""
    args = build_parser().parse_args(argv)
    if args.watchdog > 0:
        start_watchdog(args.watchdog)
    return asyncio.run(run_once(args, task_name, repeat, position, total))


def _killed_record(
    args: argparse.Namespace, task_name: str, repeat: int, ended_by: str, text: str
) -> dict:
    """The record of a run whose process ended before it could report."""
    return {
        "schema": 1,
        "started_at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "model": args.model or _fake_model(args, task_name),
        "scenario": args.scenario,
        "task": task_name,
        "profile": args.profile,
        "max_tokens": args.max_tokens,
        "run": repeat,
        "completed": False,
        "correct": None,
        "ended_by": ended_by,
        "detail": text,
        "llm_turns": None,
        "nested_calls": None,
        "nested_turns": None,
        "model_cells": None,
        "prefill_cells": None,
        "seconds": args.wall_clock,
        "counters": {},
        "branches": {},
        "harness": {},
    }


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    _check(parser, args)
    task_names = list(TASKS) if args.task == "all" else [args.task]
    runs = [(name, i) for name in task_names for i in range(1, args.repeat + 1)]
    total = len(runs)
    if args.watchdog > 0 and args.wall_clock <= 0:
        start_watchdog(args.watchdog)

    exit_code = 0
    for position, (task_name, repeat) in enumerate(runs, 1):
        if args.wall_clock > 0:
            from guard import ChildDied, WallClockExceeded, run_with_wall_clock

            try:
                record = run_with_wall_clock(
                    run_in_child, sys.argv[1:], task_name, repeat, position, total,
                    limit=args.wall_clock,
                )
            except WallClockExceeded as exc:
                print(f"\n── wall clock ──\n{exc}", flush=True)
                record = _killed_record(args, task_name, repeat, "WallClockExceeded", str(exc))
                exit_code = 4
            except ChildDied as exc:  # the watchdog ended it, or it crashed
                print(f"\n── child died ──\n{exc}", flush=True)
                record = _killed_record(args, task_name, repeat, "ChildDied", str(exc))
                exit_code = 4
        else:
            record = asyncio.run(run_once(args, task_name, repeat, position, total))
        if args.json:
            os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
            with open(args.json, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
