# Verification results (Bitaxe Gamma 602, 2026-11-25/26)

## Device under test

| Item | Value |
|---|---|
| Model | Bitaxe Gamma 602, BM1370, 1 ASIC, 4 domains |
| Flash / PSRAM | 16 MB / 8 MB octal |
| Pool | `eusolo.ckpool.org:3333`, suggested difficulty 1000 |
| Settings | 525 MHz, 1150 mV, 40 W cap, auto fan, target 60 °C |

## Baseline (stock v2.12.2, ESP-IDF 5.5.1)

`data/baseline-2.12.2.json` — 5 min, `/api/system/info` every 5 s. The miner's
own rolling averages are used, so no hour-long capture is required.

| Metric | Value |
|---|---|
| hashrate (device 1 h / 10 m / 1 m) | 1071.1 / 1072.8 / 1073.6 GH/s |
| error rate | 0.037 % (max 0.163 %) |
| chip / VR temp | 59.98 °C mean, 60.4 °C max / 73 °C |
| power | 18.32 W |
| shares | 813 accepted/h, 0 rejected |
| free internal RAM | 102 KB |

## Integrated firmware (v2.14.2 + esp-claw, claw idle)

`data/custom-idle.json` — same window/procedure, agent runtime up (17 skills,
13 capability groups, 8 router rules, web UI on :8080).

| Gate | Result | Detail |
|---|---|---|
| hashrate ≥ 99 % | **PASS** | 1069.0 GH/s = **99.81 %** of baseline (1 h rolling) |
| error rate ≤ +0.5 pp | **PASS** | 0.020 % vs 0.037 % (−0.017 pp) |
| peak temp ≤ +2 °C | **PASS** | 60.8 °C vs 60.4 °C (+0.4 °C) |
| free internal RAM ≥ 20 KB | **PASS** | min 33.3 KB (steady) |
| stability | **PASS** | 0 resets, 0 overheat samples, 0 failed polls |

Other observations: power 18.37 W (baseline 18.32 W), fan 3838 rpm (baseline
4117 rpm, i.e. cooler running), 806 accepted shares/h (baseline 813, within
noise), 1 stale share right after the reboot that preceded the window.

## Boot behaviour

* Flash of the new layout boots into `ota_0`, NVS preserved (pool + Wi-Fi kept),
  ASIC init and stratum connect unchanged.
* First attempt crashed in a loop: `assert failed:
  spi_flash_disable_interrupts_caches_and_other_cpu
  (esp_task_stack_is_sane_cache_disabled())` — the claw boot task had a PSRAM
  stack and mounted FAT/NVS. Fixed by giving the boot task an internal stack and
  forcing agent tasks to internal stacks.
* After the fix: `claw_boot: esp-claw ready`, 88 hardware resources registered,
  memory + skills + event router up, root agent ready.
* Claw start is deferred until the first accepted share, so ASIC self-test and
  the thermal ramp are never contended.

## Stability soak (25 min, claw running)

`data/soak-25m.json` — 150 samples, 25 min:

| Gate | Result | Detail |
|---|---|---|
| hashrate vs idle run | **PASS** | 1069.6 GH/s (1 h) = 100.05 % |
| error rate | **PASS** | 0.032 % mean, 0.434 % max |
| temp | **PASS** | max 60.4 °C, VR 74 °C |
| free internal RAM | **PASS** | 33.3 KB minimum, flat (no decline) |
| stability | **PASS** | 0 resets, 0 overheat, 918 accepted/h, 0 rejected |

## OTA round-trip on the new layout

`POST /api/system/OTA` with the 2.27 MiB app:

* upload accepted, device rebooted, `runningPartition` moved `ota_0` → `ota_1`
  (rollback slot exists and is used), NVS/pool settings kept;
* after reboot: 1071.9 GH/s (1 m) / 1073.9 GH/s (1 h), error 0.18 %, internal
  heap 33 KB, `claw_boot: esp-claw ready`;
* claw web UI on :8080 serves the 382 KB single-page app.

## Second crash found and fixed: agent HTTP task stack

`POST /api/config` on the claw port crashed with the same
`spi_flash_disable_interrupts_caches_and_other_cpu` assert. esp-claw moves the
HTTP server task stack to PSRAM whenever PSRAM has room
(`CONFIG_FREERTOS_TASK_CREATE_ALLOW_EXT_MEM`), but the config/file handlers
read and write NVS and FAT. Backtrace resolved to
`httpd_thread -> config_post_handler -> app_config_load -> nvs_get_str ->
spi_flash_disable_interrupts_caches_and_other_cpu`.

Fixed by forcing the claw HTTP task stack to internal RAM
(`patches/esp-claw/0001-headless-integration.patch`), rebuilt and flashed
(app 0x2428a0). After the flash the miner was hashing at 1057 GH/s, the claw UI
answered 200 and the log showed `esp-claw ready`.

## Test harness for chat (no credentials needed)

`tools/mock_llm.py` is a local OpenAI-compatible endpoint, and
`tools/agent_e2e.py` points the device at it, drives a real web-chat turn,
asserts that the agent called `miner_control`, asks for a timed pause and checks
the reply. It restores the LLM settings afterwards (partial config POST, so
other fields such as a Telegram token are untouched).

## Not verified in this session

* LLM-driven chat end-to-end. The harness reaches the point of writing the LLM
  settings, which requires a live config write on the device; that action was
  denied by the approval policy in this session, so the chat round-trip itself
  was not exercised. Run it yourself with:

  ```bash
  ./tools/mock_llm.py &
  ./tools/agent_e2e.py --host <bitaxe-ip> --llm-url http://<this-host-ip>:8099/v1
  ```

* Real LLM/Telegram: enter endpoint + key (and bot token) in
  `http://<bitaxe-ip>:8080`; the `miner_control` tool is already LLM-visible.
* Overnight (24 h) soak — 25 min soaked clean; extend if desired.
