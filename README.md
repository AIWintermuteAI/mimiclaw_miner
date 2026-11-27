# mimiclaw_miner — a Bitaxe that mines *and* thinks

Runs [esp-claw](https://github.com/espressif/esp-claw) (agent runtime) beside
[ESP-Miner](https://github.com/bitaxeorg/ESP-Miner) (Bitaxe firmware) so a
Bitaxe Gamma keeps 100% of its hashrate while also answering chat, reporting
mining telemetry and performing bounded, safety-clamped mining actions.

Target device: **Bitaxe Gamma 602** — BM1370, 16 MB flash, 8 MB octal PSRAM,
SSD1306, running at ~1071 GH/s (525 MHz / 1150 mV).

Verified on hardware: **1072.8 GH/s with the agent running = 100.15 % of the
stock baseline**, error rate 0.017 %, peak chip temperature +0.0 °C, 28 KB free
internal RAM, no resets over a 25 min soak, OTA round-trip working
(`ota_0` → `ota_1`), and a full chat round-trip: the agent read live telemetry
(`miner_control` → 1070.7 GH/s) and executed a 20 s pause that auto-resumed.
See [docs/verification.md](docs/verification.md).

## Layout

```
docs/    device report, integration design, partition map
tools/   bitaxe_probe.py, hashrate_sampler.py, idf.sh
patches/ esp-claw changes applied on top of the pinned checkout
src/esp-miner  ESP-Miner v2.14.2 + branch feat/esp-claw (the firmware)
src/esp-claw   espressif/esp-claw pinned checkout (vendored components)
firmware/      device dumps and build outputs (binaries not tracked)
```

## Build & flash

```bash
# toolchain: ESP-IDF v5.5.4 at ~/esp/esp-idf
./tools/idf.sh set-target esp32s3
./tools/idf.sh build
./tools/idf.sh -p /dev/ttyACM0 flash
```

First flash must be over USB because the partition table changes; later updates
can use the stock OTA API (`/api/system/OTA`).

## What the agent can do

| Surface | Where |
|---|---|
| Web chat | `http://<bitaxe-ip>:8080` (AxeOS stays on :80) |
| Telegram | bot token configured in the claw web UI |
| Miner tools | `miner_control`: status, limits, bounded pause with auto-resume, resume, live frequency preset |
| Chat without credentials | `tools/mock_llm.py` + `tools/agent_e2e.py` exercise the full chat → tool → miner loop |
| Events | block found, overheat enter/clear, hardware fault, pause/resume |

Core voltage writes, ASIC UART, I2C/PSU and GPIO are deliberately out of reach.

See [docs/integration-design.md](docs/integration-design.md) for the design and
[docs/device-report.md](docs/device-report.md) for the captured hardware facts.
