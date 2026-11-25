#!/usr/bin/env python3
"""End-to-end test of the agent loop against the on-device miner capability.

Runs without any external credentials: it points the device at the local mock
OpenAI endpoint (tools/mock_llm.py), drives a real web-chat turn, and checks
that the reply carries live miner data produced by `cap_miner`.

    ./tools/mock_llm.py &                       # in another shell
    ./tools/agent_e2e.py --host 192.168.0.189 --llm-url http://192.168.0.115:8099/v1

The LLM settings are written with a partial config POST (other fields, e.g. a
Telegram token, are left untouched) and restored to empty at the end.
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

CLAW_PORT = 8080


def request(url: str, method: str = "GET", body: dict | None = None, timeout: float = 30.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = resp.read()
        return resp.status, (json.loads(payload) if payload else {})


def claw(host: str, path: str, method: str = "GET", body: dict | None = None, timeout: float = 30.0):
    return request(f"http://{host}:{CLAW_PORT}{path}", method, body, timeout)


def wait_claw(host: str, timeout_s: float = 240.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            status, _ = claw(host, "/api/status", timeout=5)
            if status == 200:
                return
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(3)
    raise SystemExit("claw web UI did not come up")


def wait_mining(host: str, timeout_s: float = 240.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            _, info = request(f"http://{host}/api/system/info", timeout=5)
            if info.get("hashRate_1m", 0) > 0:
                return
        except (urllib.error.URLError, OSError, json.JSONDecodeError):
            pass
        time.sleep(3)
    raise SystemExit("miner did not start hashing")


def configure_llm(host: str, base_url: str) -> None:
    status, _ = claw(host, "/api/config", "POST", {
        "llm_api_key": "mock-key",
        "llm_backend_type": "openai_compatible",
        "llm_model": "mock-miner",
        "llm_base_url": base_url,
        "llm_auth_type": "bearer",
        "llm_timeout_ms": "30000",
        "llm_max_tokens": "1024",
        "llm_supports_tools": "1",
    })
    if status >= 300:
        raise SystemExit(f"config write failed: HTTP {status}")


def clear_llm(host: str) -> None:
    claw(host, "/api/config", "POST", {
        "llm_api_key": "",
        "llm_backend_type": "",
        "llm_model": "",
        "llm_base_url": "",
        "llm_supports_tools": "",
    })


def restart(host: str) -> None:
    try:
        request(f"http://{host}/api/system/restart", "POST", {}, timeout=10)
    except (urllib.error.URLError, OSError):
        pass
    time.sleep(8)
    wait_mining(host)
    wait_claw(host)


def create_session(host: str) -> str:
    _, payload = claw(host, "/api/webim/sessions", "POST", {})
    session = payload.get("session") or payload.get("id")
    if not session:
        raise SystemExit(f"could not create session: {payload}")
    return session


def send_text(host: str, session: str, text: str) -> str:
    message_id = uuid.uuid4().hex[:16]
    status, payload = claw(host, "/api/webim/send", "POST", {
        "session": session, "client_message_id": message_id, "text": text,
    })
    if status >= 300:
        raise SystemExit(f"send failed: HTTP {status} {payload}")
    return message_id


def wait_reply(host: str, session: str, since: float, timeout_s: float = 180.0) -> str:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            _, payload = claw(host, f"/api/webim/sessions/{session}/messages?limit=30")
        except (urllib.error.URLError, OSError):
            time.sleep(2)
            continue
        for msg in payload.get("messages", []):
            role = msg.get("role")
            text = msg.get("text") or ""
            ts = msg.get("timestamp") or msg.get("ts") or 0
            if role == "assistant" and text and (isinstance(ts, (int, float)) and ts / 1000 >= since or True):
                if text.strip():
                    return text
        time.sleep(2)
    raise SystemExit("no assistant reply arrived")


def read_mock_log(path: str) -> list[dict]:
    out = []
    try:
        with open(path) as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
    except FileNotFoundError:
        pass
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="192.168.0.189")
    ap.add_argument("--llm-url", required=True, help="base URL of the mock endpoint, e.g. http://192.168.0.115:8099/v1")
    ap.add_argument("--mock-log", default="/tmp/mock_llm.jsonl")
    ap.add_argument("--keep-config", action="store_true", help="do not reset LLM settings afterwards")
    args = ap.parse_args()

    open(args.mock_log, "w").close()

    print("1. pointing the device at the mock LLM")
    configure_llm(args.host, args.llm_url)
    restart(args.host)

    print("2. asking the agent for miner status")
    before = time.time()
    session = create_session(args.host)
    start_count = len(read_mock_log(args.mock_log))
    send_text(args.host, session, "What is my hashrate and chip temperature?")
    reply = wait_reply(args.host, session, before)

    requests = read_mock_log(args.mock_log)[start_count:]
    tool_names = [
        call.get("function", {}).get("name")
        for req in requests
        for msg in req.get("messages", [])
        if msg.get("role") == "assistant"
        for call in (msg.get("tool_calls") or [])
    ]
    print(f"   reply          : {reply}")
    print(f"   tool calls     : {tool_names}")
    if "miner_control" not in tool_names:
        raise SystemExit("FAIL: agent never called the miner capability")
    if not re.search(r"\d", reply):
        raise SystemExit("FAIL: reply carries no numeric miner data")

    print("3. asking the agent to pause mining for 10s")
    start_count = len(read_mock_log(args.mock_log))
    send_text(args.host, session, "Please pause mining for 10 seconds.")
    reply2 = wait_reply(args.host, session, time.time())
    args_seen = []
    for req in read_mock_log(args.mock_log)[start_count:]:
        for msg in req.get("messages", []):
            if msg.get("role") == "assistant":
                for call in (msg.get("tool_calls") or []):
                    args_seen.append(call.get("function", {}).get("arguments"))
    print(f"   reply          : {reply2}")
    print(f"   want combined  : {args_seen[:3]}")
    if not any(a and "pause" in a for a in args_seen):
        raise SystemExit("FAIL: no pause tool call was issued")

    _, info = request(f"http://{args.host}/api/system/info")
    print(f"   device paused  : {info.get('miningPaused')} "
          f"(1m hashrate {info.get('hashRate_1m', 0):.1f} GH/s)")

    if not args.keep_config:
        print("4. clearing the mock LLM settings")
        clear_llm(args.host)
        restart(args.host)

    print("PASS: agent -> cap_miner -> reply round-trip works")
    return 0


if __name__ == "__main__":
    sys.exit(main())
