#!/usr/bin/env python3
"""Hashrate sampler and acceptance-gate comparator for a Bitaxe.

Sampling (60 min baseline, default 5 s interval):

    ./tools/hashrate_sampler.py --host 192.168.0.189 --minutes 60 \
        --out data/baseline-2.14.2.json --label "stock v2.14.2"

Applying the integration acceptance gates against a baseline:

    ./tools/hashrate_sampler.py --compare data/baseline-2.14.2.json data/custom-idle.json

Exit code is 0 when every gate passes, 2 otherwise, so it can gate CI/manual runs.
"""

import argparse
import json
import pathlib
import statistics
import sys
import time
import urllib.request

GATES = {
    # fraction of baseline 1h hashrate that must be retained
    "hashrate_1h_ratio": 0.99,
    # percentage points of error rate allowed above baseline
    "error_pp_delta": 0.5,
    # degrees C allowed above baseline peak
    "temp_delta": 2.0,
    # minimum free internal RAM in KB
    "min_free_internal_kb": 20.0,
}


def fetch_info(host: str, timeout: float = 6.0) -> dict:
    with urllib.request.urlopen(f"http://{host}/api/system/info", timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def sample(host: str, minutes: float, interval: float, label: str) -> dict:
    deadline = time.monotonic() + minutes * 60
    series = []
    failures = 0
    while time.monotonic() < deadline:
        try:
            info = fetch_info(host)
        except OSError as exc:
            failures += 1
            print(f"warn: sample failed: {exc}", file=sys.stderr)
        else:
            series.append({
                "t": time.time(),
                "hashRate": info.get("hashRate"),
                "hashRate_1m": info.get("hashRate_1m"),
                "hashRate_10m": info.get("hashRate_10m"),
                "hashRate_1h": info.get("hashRate_1h"),
                "errorPercentage": info.get("errorPercentage"),
                "temp": info.get("temp"),
                "vrTemp": info.get("vrTemp"),
                "power": info.get("power"),
                "fanrpm": info.get("fanrpm"),
                "frequency": info.get("frequency"),
                "coreVoltage": info.get("coreVoltage"),
                "sharesAccepted": info.get("sharesAccepted"),
                "sharesRejected": info.get("sharesRejected"),
                "freeHeapInternal": info.get("freeHeapInternal"),
                "freeHeapSpiram": info.get("freeHeapSpiram"),
                "version": info.get("version"),
                "uptimeSeconds": info.get("uptimeSeconds"),
                "overheat_mode": info.get("overheat_mode"),
            })
        if len(series) % 12 == 0 and series:
            print(f"  {len(series)} samples", flush=True)
        time.sleep(interval)

    if not series:
        raise SystemExit("no samples collected")

    def col(name):
        return [s[name] for s in series if s.get(name) is not None]

    h1 = col("hashRate_1h")
    first, last = series[0], series[-1]
    elapsed_h = (last["t"] - first["t"]) / 3600 or 1e-9
    accepted_rate = (last["sharesAccepted"] - first["sharesAccepted"]) / elapsed_h
    rejected_rate = (last["sharesRejected"] - first["sharesRejected"]) / elapsed_h

    summary = {
        "label": label,
        "host": host,
        "started": first["t"],
        "finished": last["t"],
        "duration_h": elapsed_h,
        "samples": len(series),
        "failed_samples": failures,
        "version": last.get("version"),
        "hashrate_1h_mean": statistics.fmean(h1) if h1 else None,
        "hashrate_1m_mean": _mean(col("hashRate_1m")),
        "hashrate_1m_min": min(col("hashRate_1m")) if col("hashRate_1m") else None,
        "error_mean": _mean(col("errorPercentage")),
        "error_max": max(col("errorPercentage")) if col("errorPercentage") else None,
        "temp_mean": _mean(col("temp")),
        "temp_max": max(col("temp")) if col("temp") else None,
        "vrTemp_max": max(col("vrTemp")) if col("vrTemp") else None,
        "power_mean": _mean(col("power")),
        "fanrpm_mean": _mean(col("fanrpm")),
        "accepted_per_h": accepted_rate,
        "rejected_per_h": rejected_rate,
        "free_internal_kb_min": min(col("freeHeapInternal")) / 1024 if col("freeHeapInternal") else None,
        "overheat_events": sum(1 for s in series if s.get("overheat_mode")),
        "uptime_resets": sum(1 for a, b in zip(series, series[1:]) if b["uptimeSeconds"] < a["uptimeSeconds"]),
    }
    return {"summary": summary, "series": series}


def _mean(values):
    return statistics.fmean(values) if values else None


def compare(base: dict, cand: dict) -> list[tuple[str, bool, str]]:
    b, c = base["summary"], cand["summary"]
    checks = []

    b_hash, c_hash = b["hashrate_1h_mean"], c["hashrate_1h_mean"]
    if b_hash and c_hash:
        ratio = c_hash / b_hash
        ok = ratio >= GATES["hashrate_1h_ratio"]
        checks.append(("hashrate_1h", ok,
                       f"{c_hash:.1f} vs {b_hash:.1f} GH/s = {ratio * 100:.2f}% "
                       f"(gate >= {GATES['hashrate_1h_ratio'] * 100:.0f}%)"))
    else:
        checks.append(("hashrate_1h", False, "missing hashrate samples"))

    if b["error_mean"] is not None and c["error_mean"] is not None:
        delta_pp = c["error_mean"] - b["error_mean"]
        ok = delta_pp <= GATES["error_pp_delta"]
        checks.append(("error_rate", ok,
                       f"{c['error_mean']:.3f}% vs {b['error_mean']:.3f}% "
                       f"({delta_pp:+.3f} pp, gate <= {GATES['error_pp_delta']} pp)"))

    if b["temp_max"] is not None and c["temp_max"] is not None:
        delta_t = c["temp_max"] - b["temp_max"]
        ok = delta_t <= GATES["temp_delta"]
        checks.append(("temp_peak", ok,
                       f"{c['temp_max']:.1f} C vs {b['temp_max']:.1f} C "
                       f"({delta_t:+.1f} C, gate <= {GATES['temp_delta']} C)"))

    if c["free_internal_kb_min"] is not None:
        ok = c["free_internal_kb_min"] >= GATES["min_free_internal_kb"]
        checks.append(("free_internal_ram", ok,
                       f"min {c['free_internal_kb_min']:.0f} KB "
                       f"(gate >= {GATES['min_free_internal_kb']:.0f} KB)"))

    checks.append(("stability", c["uptime_resets"] == 0 and c["overheat_events"] == 0,
                   f"{c['uptime_resets']} uptime resets, {c['overheat_events']} overheat samples"))
    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="bitaxe.local")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--interval", type=float, default=5)
    ap.add_argument("--label", default="")
    ap.add_argument("--out", help="write samples + summary JSON here")
    ap.add_argument("--compare", nargs=2, metavar=("BASELINE", "CANDIDATE"),
                    help="apply acceptance gates instead of sampling")
    args = ap.parse_args()

    if args.compare:
        base = json.loads(pathlib.Path(args.compare[0]).read_text())
        cand = json.loads(pathlib.Path(args.compare[1]).read_text())
        checks = compare(base, cand)
        print(f"{'gate':<20} {'result':<6} detail")
        for name, ok, detail in checks:
            print(f"{name:<20} {'PASS' if ok else 'FAIL':<6} {detail}")
        return 0 if all(ok for _, ok, _ in checks) else 2

    result = sample(args.host, args.minutes, args.interval, args.label)
    s = result["summary"]
    print(json.dumps(s, indent=2, default=str))
    if args.out:
        pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(args.out).write_text(json.dumps(result, default=str))
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
