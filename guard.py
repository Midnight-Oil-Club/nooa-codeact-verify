"""Run a function in its own process and end that process at a wall-clock limit.

Nothing inside an asyncio event loop can stop code that never awaits, so a
CodeAct cell such as ``while True: pass`` holds its process for good. The only
limit that always works is one enforced from another process.

    from guard import WallClockExceeded, run_with_wall_clock

    def job(question: str) -> str:          # module-level, so it can be pickled
        return asyncio.run(agent_call(question))

    try:
        answer = run_with_wall_clock(job, "…", limit=120)
    except WallClockExceeded:
        ...                                  # the child process is already gone

The function and its arguments and result cross a process boundary, so they
must be picklable, and nothing the child changed in memory comes back. Only the
child itself is killed: processes it started (a shell tool's commands, for
example) are not. Stdlib only.
"""

from __future__ import annotations

import multiprocessing
import time
from collections.abc import Callable
from typing import Any


class WallClockExceeded(TimeoutError):
    """The child did not finish within the limit and was killed."""


class ChildDied(RuntimeError):
    """The child process ended without reporting a result."""


def _child(conn: Any, target: Callable[..., Any], args: tuple[Any, ...]) -> None:
    try:
        outcome = ("ok", target(*args))
    except BaseException as exc:  # report every failure, SystemExit included
        outcome = ("error", f"{type(exc).__name__}: {exc}")
    try:
        conn.send(outcome)
    finally:
        conn.close()


def run_with_wall_clock(target: Callable[..., Any], *args: Any, limit: float) -> Any:
    """Return ``target(*args)`` computed in a child process, or raise.

    Raises ``WallClockExceeded`` (after killing the child) when ``limit``
    seconds pass, ``ChildDied`` when the child exits without a result, and
    ``RuntimeError`` carrying the child's error text when ``target`` raised.
    """
    ctx = multiprocessing.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    process = ctx.Process(target=_child, args=(sender, target, args), daemon=True)
    started = time.monotonic()
    process.start()
    sender.close()
    try:
        if not receiver.poll(limit):
            process.kill()
            process.join()
            raise WallClockExceeded(
                f"no result after {time.monotonic() - started:.1f}s (limit {limit:g}s); "
                f"the process was killed"
            )
        try:
            status, value = receiver.recv()
        except EOFError:
            process.join()
            raise ChildDied(f"child exited with code {process.exitcode} and no result") from None
        process.join()
    finally:
        receiver.close()
    if status == "error":
        raise RuntimeError(value)
    return value
