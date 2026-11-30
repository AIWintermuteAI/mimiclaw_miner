# mimiclaw_miner — an esp-claw agent running beside Bitaxe mining firmware

Adds a lightweight [esp-claw](https://github.com/espressif/esp-claw) agent to a
[Bitaxe](https://github.com/bitaxeorg/bitaxe) miner running
[ESP-Miner](https://github.com/bitaxeorg/ESP-Miner), **without reducing hashrate**.

Verified on a **Bitaxe Gamma 602** (BM1370, 16 MB flash, 8 MB octal PSRAM):

| Metric | Stock v2.12.2 | This firmware (agent running) |
|---|---|---|
| Hashrate (device 1 h rolling) | 1071.1 GH/s | **1072.8 GH/s (100.15 %)** |
| Error rate | 0.037 % | 0.017 % |
| Peak chip temp | 60.4 °C | 60.4 °C |
| Free internal RAM | 102 KB | 14–33 KB (flat, no leak) |
| Stability | — | 0 resets, 0 stales over the test windows |

## What the agent can do

| Surface | Where |
|---|---|
| Web chat | `http://<bitaxe-ip>:8080` (AxeOS keeps `:80`) |
| Telegram | bot token in the claw web UI → *IM* |
| Miner tools | `miner_control`: `status`, `limits`, `pause` (bounded, auto-resumes), `resume`, `set_frequency` (preset only) |
| Events | block found, overheat enter/clear, hardware fault, pause/resume |

Deliberately **not** reachable by the agent: core-voltage writes, ASIC UART,
I2C/PSU, fan PWM, GPIO. Those stay owned by ESP-Miner.

## How it works

```
ESP-Miner v2.14.2 (host app, owns ASIC/Wi-Fi/LVGL/PSU)
├── components/miner_bridge      host ↔ agent seam (ops table)
├── components/cap_miner         claw capability "miner_control" + event monitor
├── main/miner_facade.c          bridge implementation over GLOBAL_STATE + NVS
├── main/claw_boot.c             starts esp-claw after the first accepted share
└── main/app_fs.c                FAT mounts /system (ro) + /fatfs (rw)

esp-claw (vendored, pinned) — only web chat, Telegram and miner control compiled in
```

Design rules that keep mining intact:

* The agent starts **only after the first accepted share**, so it never competes
  with ASIC self-test or the thermal ramp.
* All agent tasks are pinned to core 0 at priority ≤ 4; mining keeps core 1.
* Agent task stacks live in **internal RAM** because ESP-IDF aborts when a task
  with a PSRAM stack disables the cache for flash I/O. Pure-network tasks
  (`tg_poll`) are the documented exception.
* Every agent action on the miner goes through `miner_bridge`; nothing else
  touches ASIC, power or fan code.

Full design: [docs/integration-design.md](docs/integration-design.md) ·
Layout: [docs/partitions.md](docs/partitions.md) ·
Measurements: [docs/verification.md](docs/verification.md) ·
Flashing/recovery: [docs/flashing.md](docs/flashing.md)

## Build

```bash
# 1. toolchain: ESP-IDF v5.5.4 at ~/esp/esp-idf
./tools/idf.sh set-target esp32s3
./tools/idf.sh build
./tools/idf.sh -p /dev/ttyACM0 flash
```

Sources are not vendored here. Recreate them, then apply both patch series:

```bash
mkdir -p src && cd src
git clone -b v2.14.2 https://github.com/bitaxeorg/ESP-Miner.git esp-miner
git clone https://github.com/espressif/esp-claw.git esp-claw

cd esp-miner && git switch -c feat/esp-claw
git am ../../patches/esp-miner/*.patch

cd ../esp-claw && git apply ../../patches/esp-claw/*.patch
```

Both series are verified to apply to fresh upstream clones at the pinned
versions. Pins and rationale: [VERSIONS.md](VERSIONS.md).

The first flash must be over USB (the partition table changes). Later updates can
use the stock OTA API. `docs/flashing.md` also covers recovery from a
half-written flash and how to read coredumps.

## Tools

| Tool | Purpose |
|---|---|
| `tools/bitaxe_probe.py` | read-only device identification + constraint report |
| `tools/hashrate_sampler.py` | measure against a baseline using the miner's own rolling averages; `--compare` applies the acceptance gates |
| `tools/post_flash_check.py` | post-flash health check (mining, agent, claw UI, log markers) |
| `tools/mock_llm.py` | local OpenAI-compatible endpoint for credential-free testing |
| `tools/agent_e2e.py` | drives a real chat turn and asserts the agent called `miner_control` |
| `tools/idf.sh` | wrapper that runs `idf.py` with the pinned toolchain |

## Licensing

* `patches/esp-miner/*` modify ESP-Miner, which is **GPL-3.0**; they are
  distributed under the same license.
* `patches/esp-claw/*` modify esp-claw, which is **Apache-2.0**; they are
  distributed under the same license.
* Everything else (docs, tools) is provided under GPL-3.0 to match the firmware
  it builds.

No warranties. Flashing firmware can brick hardware; a full flash dump is step
one in `docs/flashing.md` for a reason.
