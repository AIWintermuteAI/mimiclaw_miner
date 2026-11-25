#!/usr/bin/env python3
"""Read-only identification of a Bitaxe / AxeOS device.

Collects hardware and firmware facts through the public AxeOS HTTP API and
relates them to the constraints the esp-claw integration cares about.

    ./tools/bitaxe_probe.py --host 192.168.0.189 --out docs/device-report.md
"""

import argparse
import datetime as dt
import json
import pathlib
import sys
import urllib.error
import urllib.request

# Verified only for the hardware we have in hand; extend after checking
# https://github.com/bitaxeorg/bitaxe for other board revisions.
KNOWN_BOARDS = {
    "602": {
        "model": "Bitaxe Gamma 602",
        "asic": "BM1370",
        "flash": "16 MB",
        "psram": "8 MB (octal)",
        "display": "SSD1306 128x32",
    },
}

# ESP-Miner switched to ESP-IDF 6.0.2 in the v2.15.0 release and embedded the
# AxeOS web UI into esp-miner.bin. esp-claw targets ESP-IDF 5.5.x.
IDF6_FIRST_RELEASE = (2, 15, 0)


def fetch(host: str, path: str, timeout: float = 6.0):
    url = f"http://{host}{path}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def parse_version(raw: str):
    digits = raw.lstrip("vV").split("-")[0].split(".")
    try:
        return tuple(int(p) for p in digits[:3])
    except ValueError:
        return None


def analyse(info: dict, asic: dict) -> dict:
    board = info.get("boardVersion", "?")
    known = KNOWN_BOARDS.get(board, {})
    version = info.get("version", "?")
    parsed = parse_version(version)

    free_internal = info.get("freeHeapInternal", 0)
    free_spiram = info.get("freeHeapSpiram", 0)

    notes = []
    if parsed and parsed >= IDF6_FIRST_RELEASE:
        notes.append(
            "Firmware is on the ESP-IDF 6.0.x line (v2.15.0+). esp-claw targets "
            "ESP-IDF 5.5.x, so integration should base on v2.14.2 instead."
        )
    elif parsed:
        notes.append(
            "Firmware is on the ESP-IDF 5.5.x line, which matches esp-claw's "
            "recommended toolchain (v5.5.4)."
        )
    if free_internal and free_internal < 128 * 1024:
        notes.append(
            f"Only {free_internal // 1024} KB internal RAM free: a second TLS/HTTP/Lua stack "
            "must live in PSRAM; treat this as the primary integration constraint."
        )
    if not info.get("isPSRAMAvailable"):
        notes.append("PSRAM is NOT reported available - esp-claw cannot run here.")
    if not known:
        notes.append(f"Board version {board} is not in the verified table; confirm flash/PSRAM from bitaxe docs.")

    return {
        "board_version": board,
        "known": known,
        "version": version,
        "idf": info.get("idfVersion", "?"),
        "version_tuple": parsed,
        "free_internal_kb": free_internal / 1024 if free_internal else None,
        "free_psram_mb": free_spiram / 1048576 if free_spiram else None,
        "notes": notes,
        "asic_settings": asic,
    }


def render_markdown(host: str, info: dict, a: dict) -> str:
    known = a["known"]
    ts = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

    def row(k, v):
        return f"| {k} | {v} |\n"

    asic = a["asic_settings"]
    out = [
        "# Bitaxe device report\n\n",
        f"Probed `{host}` at {ts} (read-only).\n\n",
        "## Identity\n\n| Item | Value |\n|---|---|\n",
        row("Model", known.get("model", f"unknown (boardVersion {a['board_version']})")),
        row("Board version", a["board_version"]),
        row("ASIC", info.get("ASICModel", "?")),
        row("Hostname / IP", f"`{info.get('hostname')}` / `{info.get('ipv4')}`"),
        row("MAC", info.get("macAddr", "?")),
        row("Flash", known.get("flash", "verify")),
        row("PSRAM", known.get("psram", "verify")),
        row("Display", info.get("display", known.get("display", "?"))),
        f"\n## Firmware\n\n| Item | Value |\n|---|---|\n",
        row("AxeOS / ESP-Miner", a["version"]),
        row("ESP-IDF", a["idf"]),
        row("Running partition", info.get("runningPartition", "?")),
        row("Uptime", f"{info.get('uptimeSeconds', 0) / 86400:.1f} days"),
        row("Reset reason", info.get("resetReason", "?")),
        "\n## Memory\n\n| Item | Value |\n|---|---|\n",
        row("PSRAM available", info.get("isPSRAMAvailable")),
        row("Free PSRAM", f"{a['free_psram_mb']:.2f} MB" if a["free_psram_mb"] else "?"),
        row("Free internal RAM", f"{a['free_internal_kb']:.0f} KB" if a["free_internal_kb"] else "?"),
        row("Internal RAM total", f"{info.get('freeHeap', 0) / 1048576:.2f} MB heap visible"),
        "\n## Mining snapshot\n\n| Item | Value |\n|---|---|\n",
        row("Hashrate (now / 1m / 10m / 1h)",
            f"{info.get('hashRate', 0):.1f} / {info.get('hashRate_1m', 0):.1f} / "
            f"{info.get('hashRate_10m', 0):.1f} / {info.get('hashRate_1h', 0):.1f} GH/s"),
        row("Error rate", f"{info.get('errorPercentage', 0):.3f} %"),
        row("Shares", f"{info.get('sharesAccepted')} accepted / {info.get('sharesRejected')} rejected"),
        row("Best diff", info.get("bestDiff", "?")),
        row("Frequency / voltage", f"{info.get('frequency')} MHz / {info.get('coreVoltage')} mV"),
        row("Temp / VR temp", f"{info.get('temp')} C / {info.get('vrTemp')} C"),
        row("Power", f"{info.get('power', 0):.2f} W"),
        row("Fan", f"{info.get('fanrpm')} rpm (target {info.get('fanspeed', 0):.1f} %)"),
        row("Pool", f"{info.get('stratumURL')}:{info.get('stratumPort')}"),
        row("Wi-Fi", f"{info.get('ssid')} ({info.get('wifiRSSI')} dBm)"),
        "\n## ASIC presets\n\n| Item | Value |\n|---|---|\n",
        row("Frequency options", asic.get("frequencyOptions")),
        row("Voltage options", asic.get("voltageOptions")),
        row("Default freq / voltage", f"{asic.get('defaultFrequency')} MHz / {asic.get('defaultVoltage')} mV"),
        "\n## Integration constraints\n\n",
    ]
    out.extend(f"* {n}\n" for n in a["notes"])
    out.append("\n## Raw `/api/system/info`\n\n```json\n")
    out.append(json.dumps(info, indent=2))
    out.append("\n```\n")
    return "".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="bitaxe.local", help="device host or IP")
    ap.add_argument("--out", help="write a markdown report to this path")
    ap.add_argument("--json", help="write raw API responses to this path")
    args = ap.parse_args()

    try:
        info = fetch(args.host, "/api/system/info")
        asic = fetch(args.host, "/api/system/asic")
    except (urllib.error.URLError, OSError) as exc:
        print(f"error: cannot reach {args.host}: {exc}", file=sys.stderr)
        return 1

    analysis = analyse(info, asic)
    report = render_markdown(args.host, info, analysis)

    if args.out:
        pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(args.out).write_text(report)
        print(f"wrote {args.out}")
    else:
        print(report)
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps({"info": info, "asic": asic}, indent=2))
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
