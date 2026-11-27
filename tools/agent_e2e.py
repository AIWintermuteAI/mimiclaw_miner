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
    status, _ = claw(host, "/api/config", "POST", {
        "llm_api_key": "",
        "llm_backend_type": "",
        "llm_model": "",
        "llm_base_url": "",
        "llm_supports_tools": "0",
    })
    if status >= 300:
        raise SystemExit(f"config clear failed: HTTP {status}")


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


def assistant_replies(host: str, session: str) -> list[str]:
    """Assistant messages currently stored for the session."""
    try:
        _, payload = claw(host, f"/api/webim/sessions/{session}/messages?limit=40")
    except (urllib.error.URLError, OSError):
        return []
    return [m.get("text") or "" for m in payload.get("messages", [])
            if m.get("role") == "assistant" and (m.get("text") or "").strip()]


def wait_reply(host: str, session: str, after_count: int, timeout_s: float = 180.0) -> str:
    """Wait for a new assistant message beyond `after_count`."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        replies = assistant_replies(host, session)
        if len(replies) > after_count:
            return replies[-1]
        time.sleep(2)
    raise SystemExit("no assistant reply arrived")


def wait_paused(host: str, timeout_s: float = 25.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            _, info = request(f"http://{host}/api/system/info", timeout=5)
            if info.get("miningPaused"):
                return True
        except (urllib.error.URLError, OSError, json.JSONDecodeError):
            pass
        time.sleep(1)
    return False


def read_mock_log(path: str) -> list[dict]:
    """Each entry is {"request": ..., "response": [...]} once the turn completed."""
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


def issued_tool_calls(entries: list[dict]) -> list[tuple[str, str]]:
    """(tool name, arguments) actually returned by the model, not history."""
    calls = []
    for entry in entries:
        payload = entry.get("response")
        payloads = payload if isinstance(payload, list) else [payload]
        for resp in payloads:
            if not isinstance(resp, dict):
                continue
            for choice in resp.get("choices", []):
                for call in (choice.get("message", {}).get("tool_calls") or []):
                    fn = call.get("function", {})
                    calls.append((fn.get("name", ""), fn.get("arguments", "")))
    return calls


def ask(args, prompt: str, session: str | None = None) -> tuple[str, list[tuple[str, str]]]:
    """Send one prompt in a fresh session and return (reply, tool calls issued)."""
    session = session or create_session(args.host)
    start = len(read_mock_log(args.mock_log))
    send_text(args.host, session, prompt)
    reply = wait_reply(args.host, session, 0)
    return reply, issued_tool_calls(read_mock_log(args.mock_log)[start:])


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
    reply, calls = ask(args, "What is my hashrate and chip temperature?")
    print(f"   reply          : {reply}")
    print(f"   tool calls     : {[name for name, _ in calls]}")
    if not any(name == "miner_control" for name, _ in calls):
        raise SystemExit("FAIL: agent never called the miner capability")
    if not re.search(r"\d", reply):
        raise SystemExit("FAIL: reply carries no numeric miner data")

    print("3. asking the agent to pause mining for 20s")
    session = create_session(args.host)
    send_text(args.host, session, "Please pause mining for 20 seconds.")
    paused = wait_paused(args.host)
    reply2 = wait_reply(args.host, session, 0)
    calls2 = issued_tool_calls(read_mock_log(args.mock_log)[
        max(0, len(read_mock_log(args.mock_log)) - 6):])
    print(f"   reply          : {reply2}")
    print(f"   tool calls     : {[(n, a) for n, a in calls2 if n == 'miner_control']}")
    if not any(n == "miner_control" and "pause" in a for n, a in calls2):
        raise SystemExit("FAIL: no pause tool call was issued")
    if "pause" not in reply2.lower():
        raise SystemExit(f"FAIL: reply does not confirm the pause: {reply2!r}")

    print(f"   device paused  : {paused}")
    if not paused:
        raise SystemExit("FAIL: the device never reported miningPaused")

    if not args.keep_config:
        print("4. clearing the mock LLM settings")
        clear_llm(args.host)
        restart(args.host)

    print("PASS: agent -> cap_miner -> reply round-trip works")
    return 0


if __name__ == "__main__":
    sys.exit(main())
