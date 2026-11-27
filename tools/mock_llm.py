#!/usr/bin/env python3
"""Minimal OpenAI-compatible mock used to test the agent loop without credentials.

    ./tools/mock_llm.py --port 8099 --log /tmp/mock_llm.jsonl

Behaviour:
  * first turn  -> returns a `miner_control` tool call (status/pause/resume based
                   on the user text)
  * second turn -> returns a human readable summary of the tool result

Every request body is appended to the log as one JSON line, which is what the
end-to-end test asserts on.
"""

import argparse
import datetime as dt
import json
import pathlib
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG_PATH = pathlib.Path("/tmp/mock_llm.jsonl")


def last_user_text(messages) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user":
            content = msg.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return " ".join(part.get("text", "") for part in content if isinstance(part, dict))
    return ""


def tool_result(messages):
    for msg in reversed(messages):
        if msg.get("role") == "tool":
            content = msg.get("content")
            if isinstance(content, list):
                content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
            try:
                return json.loads(content)
            except (TypeError, ValueError):
                return {"raw": content}
    return None


def pick_call(text: str) -> dict:
    lowered = text.lower()
    if "pause" in lowered:
        return {"action": "pause", "duration_s": 20}
    if "resume" in lowered:
        return {"action": "resume"}
    if "frequency" in lowered or "mhz" in lowered:
        return {"action": "limits"}
    return {"action": "status"}


def completion(message: dict, finish_reason: str) -> dict:
    return {
        "id": f"chatcmpl-{int(dt.datetime.now().timestamp())}",
        "object": "chat.completion",
        "created": int(dt.datetime.now().timestamp()),
        "model": "mock-miner",
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 - http.server API
        if self.path.rstrip("/").endswith("/models"):
            self._send({"object": "list", "data": [{"id": "mock-miner", "object": "model"}]})
        else:
            self._send({"error": "not found"}, 404)

    def do_POST(self):  # noqa: N802 - http.server API
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw)
        except ValueError:
            self._send({"error": "invalid json"}, 400)
            return

        messages = body.get("messages", [])
        result = tool_result(messages)

        if result is None:
            args = pick_call(last_user_text(messages))
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call_miner_1",
                    "type": "function",
                    "function": {"name": "miner_control", "arguments": json.dumps(args)},
                }],
            }
            payload = completion(message, "tool_calls")
        else:
            hashrate = result.get("hashrate_1m_ghs") or result.get("hashrate_1h_ghs")
            temp = result.get("chip_temp_c")
            if result.get("error"):
                text = f"The miner tool returned an error: {result['error']}"
            elif result.get("auto_resume_in_s"):
                text = f"Mining paused for {result['auto_resume_in_s']} s; it resumes automatically."
            elif result.get("paused") is not None and hashrate:
                text = f"Mining is {'paused' if result['paused'] else 'running'} at {hashrate:.1f} GH/s."
            elif hashrate:
                text = (f"Your miner is hashing at {hashrate:.1f} GH/s "
                        f"with a chip temperature of {temp:.1f} C.")
            else:
                text = "The miner tool answered: " + json.dumps(result)[:200]
            payload = completion({"role": "assistant", "content": text}, "stop")

        with LOG_PATH.open("a") as fh:
            fh.write(json.dumps({"request": body, "response": payload}) + "\n")
        self._send(payload)

    def log_message(self, fmt, *args):  # keep the console quiet
        return


def main() -> int:
    global LOG_PATH
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8099)
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--log", default=str(LOG_PATH))
    args = ap.parse_args()

    LOG_PATH = pathlib.Path(args.log)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((args.bind, args.port), Handler)
    print(f"mock OpenAI endpoint on http://{args.bind}:{args.port}/v1  (log {LOG_PATH})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
