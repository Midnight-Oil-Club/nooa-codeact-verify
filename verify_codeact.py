"""Watch NOOA's CodeAct loop turn by turn.

Runs one generation method and prints every event the loop records, together
with the session counters (iteration, error_count, text-only, result errors)
at the moment each one changes.

Real local model (Ollama):
    python verify_codeact.py --model ollama_chat/qwen2.5-coder:14b \
        --api-base http://localhost:11434

Any OpenAI-compatible server (LM Studio, llama.cpp, vLLM):
    python verify_codeact.py --model openai/<model-id> \
        --api-base http://localhost:1234/v1 --api-key none

Scripted scenarios (start fake_llm_server.py first):
    python verify_codeact.py --scenario branches
    python verify_codeact.py --scenario <name>     # --help lists them
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import threading
import time
import urllib.request

from pydantic import BaseModel

from nooa import Agent, CodeActStrategy, hidden, strategy
from nooa.config import CodeActConfig

with hidden:
    from nooa.config.strategy_config import LoopGuardConfig
    from nooa.runtime.event_manager import EventManager
    from nooa.strategies.codeact import CodeActSession
    from nooa.unifiedllm.registry import get_llm_client
    from nooa.unifiedllm.http_config import HttpConfig
    from nooa.unifiedllm.retry_config import RetryConfig

PRICES = {"apple": 10, "pear": 20, "plum": 30}


class Report(BaseModel):
    """Total price of the items and how many there were."""

    total: int
    count: int


def make_agent_class(config: CodeActConfig) -> type[Agent]:
    """The agent under test, with the scenario's CodeAct config on its method."""

    class ShopAgent(Agent):
        """You are a careful shop assistant."""

        def price(self, item: str) -> int:
            """Price of one item."""
            return PRICES[item]

        @strategy(CodeActStrategy(config=config))
        async def summarize(self, items: list[str]) -> Report:
            """Add up the prices of the items with self.price() and report the total and the count."""
            ...

    return ShopAgent


# ── instrumentation ─────────────────────────────────────────────────────────

_t0 = time.monotonic()
_session: CodeActSession | None = None
_stats = {"llm_turns": 0, "cells": 0, "counter_changes": 0}


_last_event = time.monotonic()


def _log(kind: str, text: str) -> None:
    global _last_event
    _last_event = time.monotonic()
    print(f"[{_last_event - _t0:6.2f}s] {kind:<9} {text}", flush=True)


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


def _describe(event: object) -> str | None:
    name = type(event).__name__
    get = lambda field, default="": getattr(event, field, default)  # noqa: E731
    if name == "BeforeTurn":
        _stats["llm_turns"] += 1
        return f"turn {get('turn_number')} begins   [{_counters()}]"
    if name == "AfterTurn":
        return (
            f"turn {get('turn_number')} ends: final={get('is_final')} "
            f"success={get('success')} exception={get('exception_type')}"
        )
    if name == "ToolCallEvent":
        result = get("result", None)
        suffix = f" -> {result.result_status.name}: {_clip(result.content, 80)}" if result else ""
        return f"{get('name')}({_clip(get('arguments'), 110)}){suffix}"
    if name == "PythonOutput":
        _stats["cells"] += 1
        parts = [f"Out[{get('execution_count')}] status={get('execution_status').name}"]
        for field in ("stdout", "stderr", "error"):
            if get(field):
                parts.append(f"{field}={_clip(get(field), 110)!r}")
        if get("value", None) is not None:
            parts.append(f"value={_clip(get('value'), 60)!r}")
        return " ".join(parts)
    if name in ("Error", "Feedback", "DebugTrace", "LoopGuardTriggered"):
        return _clip(get("content"))
    if name == "TextOnlyReply":
        return f"handler={get('handler')} action={get('action')} text={_clip(get('content'), 80)!r}"
    if name == "Task":
        return _clip(get("prompt"), 100)
    if name == "LLMResponse":
        return f"finish_reason={get('finish_reason')} tool_calls={len(get('tool_calls', None) or [])}"
    if name in _QUIET:
        return None
    return _clip(event, 120)


def install_instrumentation() -> None:
    original_add, original_update = EventManager.add, EventManager.update

    def add(self: EventManager, event: object, **kwargs: object) -> str:
        text = _describe(event)
        if text is not None:
            _log(type(event).__name__[:9], text)
        return original_add(self, event, **kwargs)

    def update(self: EventManager, key: str, **fields: object) -> bool:
        result = fields.get("result")
        if result is not None:
            _log("  update", f"tool result -> {result.result_status.name}: {_clip(result.content, 90)}")
        return original_update(self, key, **fields)

    EventManager.add, EventManager.update = add, update  # type: ignore[method-assign]

    original_init = CodeActSession.__post_init__

    def post_init(self: CodeActSession) -> None:
        global _session
        original_init(self)
        _session = self
        _log("session", f"max_iterations={self.max_iterations} max_retries={self.max_retries} "
             f"loop_guard={'on' if self.loop_guard else 'off'}")

    CodeActSession.__post_init__ = post_init  # type: ignore[method-assign]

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


# ── run ─────────────────────────────────────────────────────────────────────

SCENARIO_CONFIGS = {
    # Defaults, except for a cap so a model that never returns still ends.
    "real": CodeActConfig(max_iterations=20),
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
}
# Scenarios that exist only to be run with --profile recommended.
for _name in ("busywork", "alternating", "emptyforever", "slowcell", "slowserver"):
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
    parser.add_argument("--fake-port", type=int, default=8765)
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument("--watchdog", type=float, default=300.0, metavar="SECONDS",
                        help="End the process after this long without any event (0 disables)")
    parser.add_argument("--profile", choices=["scenario", "recommended"], default="scenario",
                        help="CodeActConfig to use: the scenario's own, or the recommended one")
    parser.add_argument("--wall-clock", type=float, default=0.0, metavar="SECONDS",
                        help="Run in a child process and kill it after this long (0 disables)")
    parser.add_argument("--llm-request-timeout", type=float, default=None, metavar="SECONDS",
                        help="Ceiling for one request to the model server (NOOA default: 600)")
    parser.add_argument("--llm-read-timeout", type=float, default=None, metavar="SECONDS",
                        help="Longest gap between bytes from the model server (NOOA default: 60)")
    return parser


async def run(args: argparse.Namespace) -> int:
    parser = build_parser()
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
        fake = f"http://127.0.0.1:{args.fake_port}"
        try:  # start the scenario's replies from the first one
            urllib.request.urlopen(f"{fake}/reset/fake-{mode}", timeout=5).close()
        except OSError as exc:
            parser.error(f"fake server not reachable at {fake} ({exc}); start fake_llm_server.py")
        llm = get_llm_client(
            f"openai/fake-{mode}",
            api_base=f"{fake}/v1",
            api_key="none",
            **client_options,
            # No endpoint-level retries: every failure reaches the CodeAct loop,
            # so the loop's own budget is what is being observed.
            retry_config=RetryConfig(max_retries=0, rate_limit_extra_retries=0),
        )
    elif args.model:
        mode = "real"
        overrides = dict(client_options)
        if args.api_base:
            overrides["api_base"] = args.api_base
        if args.api_key:
            overrides["api_key"] = args.api_key
        llm = get_llm_client(args.model, **overrides)
    else:
        parser.error("give --model (real local model) or --scenario (fake server)")

    # LiteLLM prints a coloured help banner on every failed request.
    import litellm

    litellm.suppress_debug_info = True

    install_instrumentation()
    if args.watchdog > 0:
        start_watchdog(args.watchdog)
    config = RECOMMENDED if args.profile == "recommended" else SCENARIO_CONFIGS[mode]
    agent = make_agent_class(config)(llm=llm)
    items = ["apple", "pear", "plum"]
    expected = Report(total=sum(PRICES[i] for i in items), count=len(items))
    profile = "  profile=recommended" if args.profile == "recommended" else ""
    print(f"mode={mode}  model={args.model or 'fake-' + mode}{profile}")
    print(f"expected result: {expected!r}\n")

    outcome = "?"
    try:
        result = await agent.summarize(items)
        outcome = f"returned {result!r}  ({'correct' if result == expected else 'WRONG VALUE'})"
    except Exception as exc:  # the loop's own terminal errors are the thing under test
        outcome = f"raised {type(exc).__name__}: {_clip(exc, 220)}"
    finally:
        await llm.aclose()

    print("\n── summary ──")
    print(f"outcome:        {outcome}")
    print(f"LLM turns:      {_stats['llm_turns']}")
    print(f"cells executed: {_stats['cells']} (includes prefill cells)")
    print(f"final counters: {_counters()}")
    return 0


def run_in_this_process(argv: list[str]) -> int:
    """Entry point of the child process started for --wall-clock."""
    return asyncio.run(run(build_parser().parse_args(argv)))


def main() -> int:
    args = build_parser().parse_args()
    if args.wall_clock <= 0:
        return asyncio.run(run(args))

    from guard import WallClockExceeded, run_with_wall_clock

    # The child gets the same arguments without --wall-clock.
    argv, skip = [], False
    for arg in sys.argv[1:]:
        if skip:
            skip = False
        elif arg == "--wall-clock":
            skip = True
        elif not arg.startswith("--wall-clock="):
            argv.append(arg)
    try:
        return run_with_wall_clock(run_in_this_process, argv, limit=args.wall_clock)
    except WallClockExceeded as exc:
        print(f"\n── wall clock ──\n{exc}", flush=True)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
