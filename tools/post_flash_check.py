#!/usr/bin/env python3
"""Post-flash sanity check for the combined miner + agent firmware.

    ./tools/post_flash_check.py --host 192.168.0.189

Verifies that mining came back, that the agent runtime started, and that the
claw web UI answers on its own port. Read-only apart from nothing at all - it
never writes to the device.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

CLAW_PORT = 8080


def get(url: str, timeout: float = 6.0) -> tuple[int, bytes]:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.status, resp.read()


def wait_for_device(host: str, timeout_s: float = 120) -> dict:
    deadline = time.monotonic() + timeout_s
    last_error = None
    while time.monotonic() < deadline:
        try:
            _, body = get(f"http://{host}/api/system/info")
            return json.loads(body)
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
            last_error = exc
            time.sleep(3)
    raise SystemExit(f"device did not come back within {timeout_s:.0f}s: {last_error}")


def logs(host: str) -> str:
    try:
        _, body = get(f"http://{host}/api/system/logs", timeout=15)
        return body.decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as exc:
        return f"(log download failed: {exc})"


def check_claw_ui(host: str) -> tuple[bool, str]:
    url = f"http://{host}:{CLAW_PORT}/"
    try:
        with urllib.request.urlopen(url, timeout=6) as resp:
            status = resp.status
            body = resp.read()
            encoding = resp.headers.get("Content-Encoding", "")
    except (urllib.error.URLError, OSError) as exc:
        return False, f"claw UI unreachable on :{CLAW_PORT}: {exc}"

    # The bundled frontend ships as a gzipped single page.
    if encoding == "gzip" or body[:2] == b"\x1f\x8b":
        import gzip
        try:
            body = gzip.decompress(body)
        except OSError:
            pass
    has_html = b"<html" in body.lower() or b"<!doctype" in body.lower()
    return status == 200 and has_html, f"HTTP {status}, {len(body)} bytes decoded, html={has_html}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="bitaxe.local")
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--fail-if-claw-down", action="store_true")
    args = ap.parse_args()

    info = wait_for_device(args.host, args.timeout)
    print("firmware   : {} ({} / {})".format(
        info.get("version"), info.get("axeOSVersion"), info.get("idfVersion")))
    print(f"board      : {info.get('boardVersion')} {info.get('ASICModel')}")
    print(f"hashrate   : {info.get('hashRate_1m', 0):.1f} GH/s (1m), "
          f"{info.get('hashRate_1h', 0):.1f} GH/s (1h)")
    print(f"error      : {info.get('errorPercentage')}%")
    print(f"temps      : chip {info.get('temp')}C, vr {info.get('vrTemp')}C, "
          f"power {info.get('power', 0):.2f}W")
    print(f"frequency  : {info.get('frequency')} MHz @ {info.get('coreVoltage')} mV")
    print(f"partition  : {info.get('runningPartition')}")
    print(f"free heap  : internal {info.get('freeHeapInternal', 0) // 1024} KB, "
          f"psram {info.get('freeHeapSpiram', 0) // 1048576:.2f} MB")

    ui_ok, ui_detail = check_claw_ui(args.host)
    print(f"claw UI    : {'OK' if ui_ok else 'NOT OK'} - {ui_detail}")

    text = logs(args.host)
    for needle in ("miner bridge installed", "esp-claw ready", "esp-claw did not start",
                   "claw storage not mounted"):
        for line in text.splitlines():
            if needle in line:
                print(f"log        : {line.strip()[:160]}")

    hashing = info.get("hashRate_1m", 0) > 0
    if not hashing:
        print("mining     : NOT HASHING", file=sys.stderr)
        return 2
    if args.fail_if_claw_down and not ui_ok:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
