"""Scripted OpenAI-compatible chat server for exercising the CodeAct loop.

Not a model: each scenario is a fixed list of replies, served in order. The
scenario is chosen by the request's model name (fake-<scenario>, see SCENARIOS).
Stdlib only.

    python fake_llm_server.py --port 8765
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_counter: dict[str, int] = defaultdict(int)


def _tool(name: str, args: dict | str, n: int) -> dict:
    raw = args if isinstance(args, str) else json.dumps(args)
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {"id": f"call_{n}", "type": "function", "function": {"name": name, "arguments": raw}}
        ],
    }


def _tools(calls: list[tuple[str, dict]], n: int) -> dict:
    """One reply carrying several tool calls."""
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": f"call_{n}_{i}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
            for i, (name, args) in enumerate(calls)
        ],
    }


def _text(text: str) -> dict:
    return {"role": "assistant", "content": text}


def branches(n: int) -> tuple[dict, str]:
    """One reply per branch of the loop, ending in a successful return."""
    steps = [
        # 1. A cell that raises: becomes cell output, not a harness error.
        (_tool("execute_python", {"code": "x = 1 / 0"}, n), "tool_calls"),
        # 2. A tool call cut off by the output limit: must not be executed.
        (_tool("execute_python", '{"code": "total = sum(self.price(i) for i in ite', n), "length"),
        # 3. Plain text with no tool call.
        (_text("I am done. The total is 60."), "stop"),
        # 4. A tool that does not exist.
        (_tool("lookup_price", {"item": "apple"}, n), "tool_calls"),
        # 5. A working cell that leaves `answer` in the session, without returning.
        (
            _tool(
                "execute_python",
                {
                    "code": "total = sum(self.price(i) for i in items)\n"
                    "answer = Report(total=total, count=len(items))\n"
                    "print(answer)"
                },
                n,
            ),
            "tool_calls",
        ),
        # 6. return_result with a value of the wrong type.
        (_tool("return_result", {"result": {"total": "sixty", "count": 3}}, n), "tool_calls"),
        # 7. return_result naming the session variable as a string.
        (_tool("return_result", {"result": "answer"}, n), "tool_calls"),
    ]
    return steps[min(n, len(steps) - 1)]


def nonstop(n: int) -> tuple[dict, str]:
    """A different failing cell every turn, never returning."""
    return _tool("execute_python", {"code": f"raise ValueError('attempt {n} failed')"}, n), "tool_calls"


def loopguard(n: int) -> tuple[dict, str]:
    """The same failing cell every turn (comments differ, code does not)."""
    code = f"# try {n}\nraise ValueError('same failure')"
    return _tool("execute_python", {"code": code}, n), "tool_calls"


# ── scenarios that end because a budget runs out ────────────────────────────


def textonly(n: int) -> tuple[dict, str]:
    """Plain text every turn, never a tool call."""
    return _text(f"The total is 60 and there are 3 items. (reply {n})"), "stop"


def retrylimit(n: int) -> tuple[dict, str]:
    """A tool that does not exist, every turn: a harness error each time."""
    return _tool("lookup_price", {"item": "apple"}, n), "tool_calls"


def badresult(n: int) -> tuple[dict, str]:
    """A return_result value of the wrong type, every turn."""
    return _tool("return_result", {"result": {"total": f"wrong {n}", "count": 3}}, n), "tool_calls"


def truncated(n: int) -> tuple[dict, str]:
    """A tool call cut off by the output limit, every turn."""
    return _tool("execute_python", '{"code": "total = sum(self.price(i) for i in ite', n), "length"


def apierror(n: int) -> int:
    """HTTP 500 on every request."""
    return 500


# ── tool-call handling and the ways a call can finish ───────────────────────

_GOOD_RESULT = {"result": {"total": 60, "count": 3}}
_COMPUTE = "total = sum(self.price(i) for i in items)"


def _then_return(steps: list[tuple[dict, str]], n: int) -> tuple[dict, str]:
    """The scripted steps in order, then a valid return_result for any later turn."""
    if n < len(steps):
        return steps[n]
    return _tool("return_result", _GOOD_RESULT, n), "tool_calls"


def multicall(n: int) -> tuple[dict, str]:
    """Several tool calls in one reply: first with a failing call, then a finishing one."""
    steps = [
        # 1. The first of three cells fails: the other two must not run.
        (
            _tools(
                [
                    ("execute_python", {"code": "raise RuntimeError('first call fails')"}),
                    ("execute_python", {"code": "print('second call ran')"}),
                    ("execute_python", {"code": "print('third call ran')"}),
                ],
                n,
            ),
            "tool_calls",
        ),
        # 2. A cell, a valid return_result, then a cell after the finish.
        (
            _tools(
                [
                    ("execute_python", {"code": _COMPUTE + "\nprint(total)"}),
                    ("return_result", _GOOD_RESULT),
                    ("execute_python", {"code": "print('call after the finish ran')"}),
                ],
                n,
            ),
            "tool_calls",
        ),
    ]
    return _then_return(steps, n)


def inlinereturn(n: int) -> tuple[dict, str]:
    """return_result() called inside the cell, with code after it."""
    code = (
        _COMPUTE + "\n"
        "print('before return_result')\n"
        "return_result(Report(total=total, count=len(items)))\n"
        "print('after return_result')"
    )
    return _then_return([(_tool("execute_python", {"code": code}, n), "tool_calls")], n)


def explicitreturn(n: int) -> tuple[dict, str]:
    """A bare expression of the return type, then an explicit `return` of it."""
    steps = [
        # 1. A bare expression: shown as the cell's value, but must not finish the call.
        (_tool("execute_python", {"code": "Report(total=60, count=3)"}, n), "tool_calls"),
        # 2. An explicit return of the wrong type: must not finish either.
        (_tool("execute_python", {"code": "return 'sixty'"}, n), "tool_calls"),
        # 3. An explicit return of the right type.
        (_tool("execute_python", {"code": "return Report(total=60, count=3)"}, n), "tool_calls"),
    ]
    return _then_return(steps, n)


def fenced(n: int) -> tuple[dict, str]:
    """The cell's code wrapped in a markdown fence."""
    code = "```python\n" + _COMPUTE + "\nprint('total is', total)\n```"
    return _then_return([(_tool("execute_python", {"code": code}, n), "tool_calls")], n)


def empty(n: int) -> tuple[dict, str]:
    """Replies with neither text nor a tool call, under two finish reasons."""
    steps = [
        # 1. Empty, and the provider says it stopped normally.
        ({"role": "assistant", "content": ""}, "stop"),
        # 2. Empty, and the provider says it made tool calls (but sent none).
        ({"role": "assistant", "content": ""}, "tool_calls"),
    ]
    return _then_return(steps, n)


# ── guards ──────────────────────────────────────────────────────────────────


def repeatok(n: int) -> tuple[dict, str]:
    """The same succeeding cell every turn (comments differ, code and output do not)."""
    code = f"# look again, attempt {n}\nprint(sum(self.price(i) for i in items))"
    return _tool("execute_python", {"code": code}, n), "tool_calls"


def celltimeout(n: int) -> tuple[dict, str]:
    """Cells that outlast cell_timeout: one that awaits, one that never yields."""
    steps = [
        # 1. Waits at an await point for far longer than the timeout.
        (
            _tool("execute_python", {"code": "import asyncio\nawait asyncio.sleep(30)"}, n),
            "tool_calls",
        ),
        # 2. Spins for 4 seconds without ever awaiting.
        (
            _tool(
                "execute_python",
                {
                    "code": "import time\n"
                    "end = time.monotonic() + 4\n"
                    "while time.monotonic() < end:\n"
                    "    pass\n"
                    "print('busy loop finished')"
                },
                n,
            ),
            "tool_calls",
        ),
    ]
    return _then_return(steps, n)


# ── more ways of never returning (used with --profile recommended) ──────────


def busywork(n: int) -> tuple[dict, str]:
    """A different succeeding cell every turn, never returning."""
    return _tool("execute_python", {"code": f"print('still working, step {n}')"}, n), "tool_calls"


def alternating(n: int) -> tuple[dict, str]:
    """A harness error, then a working cell, repeated: the cell resets the error count."""
    if n % 2 == 0:
        return _tool("lookup_price", {"item": f"item {n}"}, n), "tool_calls"
    return _tool("execute_python", {"code": f"print('recovered, step {n}')"}, n), "tool_calls"


def emptyforever(n: int) -> tuple[dict, str]:
    """Says it made tool calls but sends none, every turn."""
    return {"role": "assistant", "content": ""}, "tool_calls"


def slowcell(n: int) -> tuple[dict, str]:
    """A cell that waits at an await for about 30 seconds, a different one every turn."""
    code = f"import asyncio\nawait asyncio.sleep({30 + n})"
    return _tool("execute_python", {"code": code}, n), "tool_calls"


def slowserver(n: int) -> tuple[dict, str]:
    """The server takes 15 seconds to answer every request."""
    time.sleep(15)
    return _tool("return_result", _GOOD_RESULT, n), "tool_calls"


def infiniteloop(n: int) -> tuple[dict, str]:
    """`while True` with no exit. Run it only with the script's watchdog on."""
    return _tool("execute_python", {"code": "while True:\n    pass"}, n), "tool_calls"


def astcheck(n: int) -> tuple[dict, str]:
    """Cells the static checks are expected to reject before they run."""
    cells = [
        "class Helper:\n    pass\nprint('class defined')",
        "return_result = 5\nprint('return_result rebound')",
        # Blocking calls are recognised by looking the name up in the session:
        # `time` is unknown while the cell that imports it is checked, and
        # known to the cell after it.
        "import time\ntime.sleep(1)\nprint('slept in the importing cell')",
        "time.sleep(1)\nprint('slept in the next cell')",
        "print(eval('1 + 1'))",
        "import subprocess\nprint('subprocess imported')",
        "print(().__class__.__subclasses__())",
        "raise SystemExit(1)",
    ]
    steps = [(_tool("execute_python", {"code": code}, n), "tool_calls") for code in cells]
    return _then_return(steps, n)


# ── a cell that calls another generation method of the agent ────────────────

_RETURN_REPORT = "return_result(Report(total=sum(self.price(i) for i in items), count=len(items)))"


def nested(n: int) -> tuple[dict, str]:
    """A cell calls the method being generated, then another generation method.

    The first is rejected before it runs. The second, self.lookup(), starts a
    second CodeAct session inside the cell. Replies are served in the order the
    requests arrive: two turns of the outer call, the nested call's only turn,
    then the outer call's last turn.
    """
    cells = [
        "report = await self.summarize(items)",
        "pear = await self.lookup('pear')\nprint(pear)",
        "return_result(Price(item=item, price=self.price(item)))",
        "total = self.price('apple') + pear.price + self.price('plum')\n"
        "return_result(Report(total=total, count=len(items)))",
    ]
    code = cells[min(n, len(cells) - 1)]
    return _tool("execute_python", {"code": code}, n), "tool_calls"


def nestedslow(n: int) -> tuple[dict, str]:
    """As nested, but the nested call never returns: its cell waits for 30 seconds."""
    cells = [
        "pear = await self.lookup('pear')",
        "import asyncio\nawait asyncio.sleep(30)",
        _RETURN_REPORT,
    ]
    code = cells[min(n, len(cells) - 1)]
    return _tool("execute_python", {"code": code}, n), "tool_calls"


# ── checks of the tasks and of the run records ──────────────────────────────


def wronganswer(n: int) -> tuple[dict, str]:
    """A result of the right type with the wrong value (for the summarize task)."""
    return _tool("return_result", {"result": {"total": 61, "count": 3}}, n), "tool_calls"


# A correct solution of each task, as the cells a model could write.
_SOLUTIONS = {
    "lookup": ["return_result(Price(item=item, price=self.price(item)))"],
    "summarize": [
        "total = sum(self.price(i) for i in items)\n"
        "return_result(Report(total=total, count=len(items)))"
    ],
    "inventory": [
        "value = sum(self.price(i) * self.stock(i) for i in items)\n"
        "empty = [i for i in items if self.stock(i) == 0]\n"
        "return_result(Inventory(value=value, out_of_stock=empty))"
    ],
    "order": [
        "lines = [Line(item=i, quantity=q, subtotal=q * self.price(i))"
        " for i, q in quantities.items()]\n"
        "return_result(Order(lines=lines, total=sum(line.subtotal for line in lines)))"
    ],
    # The first cell runs into the unknown item; the second handles it.
    "tolerant": [
        "total = sum(self.price(i) for i in items)",
        "total, skipped = 0, []\n"
        "for i in items:\n"
        "    try:\n"
        "        total += self.price(i)\n"
        "    except KeyError:\n"
        "        skipped.append(i)\n"
        "return_result(Partial(total=total, skipped=skipped))",
    ],
}


def _solver(task: str):
    def solve(n: int) -> tuple[dict, str]:
        cells = _SOLUTIONS[task]
        code = cells[min(n, len(cells) - 1)]
        return _tool("execute_python", {"code": code}, n), "tool_calls"

    solve.__doc__ = f"A correct solution of the {task} task."
    return solve


SCENARIOS = {
    "fake-wronganswer": wronganswer,
    **{f"fake-solve-{task}": _solver(task) for task in _SOLUTIONS},
    "fake-nested": nested,
    "fake-nestedslow": nestedslow,
    "fake-multicall": multicall,
    "fake-inlinereturn": inlinereturn,
    "fake-explicitreturn": explicitreturn,
    "fake-fenced": fenced,
    "fake-empty": empty,
    "fake-repeatok": repeatok,
    "fake-celltimeout": celltimeout,
    "fake-astcheck": astcheck,
    "fake-infiniteloop": infiniteloop,
    "fake-busywork": busywork,
    "fake-alternating": alternating,
    "fake-emptyforever": emptyforever,
    "fake-slowcell": slowcell,
    "fake-slowserver": slowserver,
    "fake-branches": branches,
    "fake-nonstop": nonstop,
    "fake-loopguard": loopguard,
    "fake-textonly": textonly,
    "fake-retrylimit": retrylimit,
    "fake-badresult": badresult,
    "fake-truncated": truncated,
    "fake-apierror": apierror,
}


def _sse(chunk: dict) -> bytes:
    return f"data: {json.dumps(chunk)}\n\n".encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_: object) -> None:  # keep the terminal quiet
        pass

    def do_GET(self) -> None:  # noqa: N802
        """GET /reset/<scenario> starts that scenario's replies from the first one."""
        if self.path.startswith("/reset/"):
            _counter.pop(self.path.removeprefix("/reset/"), None)
            self.send_response(204)
            self.end_headers()
            return
        self.send_error(404)

    def do_POST(self) -> None:  # noqa: N802
        try:
            self._reply()
        except (BrokenPipeError, ConnectionResetError):
            pass  # the client gave up waiting

    def _reply(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        model = str(body.get("model", "")).split("/")[-1]
        scenario = SCENARIOS.get(model)
        if scenario is None:
            self.send_error(404, f"unknown scenario model {model!r}")
            return
        n = _counter[model]
        _counter[model] += 1
        reply = scenario(n)
        if isinstance(reply, int):  # the scenario asks for an HTTP error
            payload = json.dumps(
                {"error": {"message": f"scripted failure {n}", "type": "server_error"}}
            ).encode()
            self.send_response(reply)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        message, finish = reply
        base = {"id": f"chatcmpl-{n}", "created": int(time.time()), "model": model}
        usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}

        if body.get("stream"):
            delta = dict(message)
            for i, call in enumerate(delta.get("tool_calls") or []):
                call["index"] = i
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for choice in (
                {"index": 0, "delta": delta, "finish_reason": None},
                {"index": 0, "delta": {}, "finish_reason": finish},
            ):
                self.wfile.write(
                    _sse({**base, "object": "chat.completion.chunk", "choices": [choice]})
                )
            self.wfile.write(
                _sse({**base, "object": "chat.completion.chunk", "choices": [], "usage": usage})
            )
            self.wfile.write(b"data: [DONE]\n\n")
            return

        payload = json.dumps(
            {
                **base,
                "object": "chat.completion",
                "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                "usage": usage,
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    port = parser.parse_args().port
    names = ", ".join(
        name.removeprefix("fake-") for name in SCENARIOS if not name.startswith("fake-solve-")
    )
    names += ", solve (one per task)"
    print(f"fake LLM on http://127.0.0.1:{port}/v1  scenarios: {names}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
