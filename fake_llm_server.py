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


SCENARIOS = {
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
    names = ", ".join(name.removeprefix("fake-") for name in SCENARIOS)
    print(f"fake LLM on http://127.0.0.1:{port}/v1  scenarios: {names}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
