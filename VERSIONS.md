# Pinned versions

| Component | Version | Commit | Why |
|---|---|---|---|
| [ESP-Miner](https://github.com/bitaxeorg/ESP-Miner) (host firmware) | `v2.14.2` | `64680f8a4da0b9a3b532051f0aa18429fcf04e82` | Last release on ESP-IDF 5.5.x — the toolchain esp-claw targets. v2.15.0+ moved to ESP-IDF 6.0.2 and embedded the WWW UI. |
| [esp-claw](https://github.com/espressif/esp-claw) (agent runtime, vendored as components) | `master` @ 2026-11-25 | `50072775cfa20d7ce25a9b27591d9d7c8b9dbab5` | Recommended toolchain ESP-IDF v5.5.4. |
| ESP-IDF (build toolchain) | `v5.5.4` | — | esp-claw's reference version (`application/edge_agent/README.md`); ESP-Miner v2.14.2 pins 5.5.1, patch-level compatible. |
| esptool | `>=4.9,<5` | — | ESP-Miner's flashing notes: `bitaxetool` breaks on esptool 5.x. |

Target hardware: **Bitaxe Gamma 602** (BM1370, 16 MB flash, 8 MB octal PSRAM, SSD1306 128×32),
running ESP-Miner v2.12.2 at `192.168.0.189` when this work started.

Local clones (not tracked by this repo):

```bash
src/esp-miner   # branch feat/esp-claw, based on tag v2.14.2
src/esp-claw    # detached at 50072775
```
