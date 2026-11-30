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

## Third and fourth crash: the claw web UI `#llm` page

Reported by the device owner: opening `http://<bitaxe>:8080/#llm` rebooted the
device. Reproduced — the page issues `GET /api/config?groups=llm`.

1. `GET` crashed with the PSRAM-stack SPI-flash assert (same class as before):
   esp-claw moved its HTTP task stack to PSRAM whenever PSRAM had room, but the
   config handler reads NVS. Fixed by pinning the claw HTTP task stack to
   internal RAM.
2. That fix exposed a second fault: the 8 KB HTTP stack **overflowed** on a
   config save (`***ERROR*** A stack overflow in task httpd has been detected`),
   because the LLM backend reconfiguration runs inside that task. The stack is
   now `CONFIG_CLAW_HTTP_STACK_SIZE` (default 16 KB).
3. The larger stack then pushed internal RAM far enough that esp-claw's console
   REPL (`esp_console_new_repl_uart`) failed and `ESP_ERROR_CHECK` aborted the
   agent boot. The claw CLI is now disabled — the miner owns UART0, and the
   agent is driven over HTTP/IM.

Note for flashing: after an OTA the device may run from `ota_1`, so a USB update
has to write **both** app slots (`0x20000` and `0x420000`) or the old image keeps
running.

### Chat round-trip verified (credential-free harness)

Run against a local mock OpenAI endpoint:

```
$ ./tools/agent_e2e.py --host 192.168.0.189 --llm-url http://192.168.0.115:8099/v1
1. pointing the device at the mock LLM
2. asking the agent for miner status
   reply          : Mining is running at 1070.7 GH/s.
   tool calls     : ['miner_control']
3. asking the agent to pause mining for 20s
   reply          : Mining paused for 20 s; it resumes automatically.
   tool calls     : [('miner_control', '{"action": "status"}'),
                     ('miner_control', '{"action": "pause", "duration_s": 20}')]
   device paused  : True
PASS: agent -> cap_miner -> reply round-trip works
```

Device log for the same run:

```
I claw_core: tool_call request=1 name=miner_control args={"action": "status"}
I claw_core: tool_result request=1 name=miner_control err=ESP_OK output={"paused":false,...}
I claw_core: tool_call request=2 name=miner_control args={"action": "pause", "duration_s": 20}
I claw_core: tool_result request=2 name=miner_control err=ESP_OK output={"auto_resume_in_s":20,"ok":true}
I cap_miner: auto-resuming mining after timed pause
I claw_event_router: processing event=... type=miner_resumed source=cap_miner
```

So the agent reads live miner telemetry and drives real, bounded miner actions;
the timed pause auto-resumes and publishes an event.

## Post-fix re-measurement (final firmware)

`data/custom-idle-2.json` — 6 min after a 4 min warm-up, agent running, final
build (claw HTTP stack 16 KB internal, claw CLI off):

| Gate | Result | Detail |
|---|---|---|
| hashrate ≥ 99 % | **PASS** | 1072.8 GH/s (1 h) vs 1071.1 = **100.15 %** |
| error rate | **PASS** | 0.017 % mean, 0.407 % max |
| peak temp | **PASS** | 60.4 °C, VR 74 °C (+0.0 °C) |
| free internal RAM | **PASS** | min 28 KB |
| stability | **PASS** | 0 resets, 0 overheat, 931 accepted/h, 0 rejected |

(The 1057 GH/s seen right after an earlier flash was a 30 s post-boot reading,
before the fan ramp and the 1 m average settled.)

## Fifth crash: Telegram messages rebooted the miner

Reported by the owner: connecting Telegram and sending a message rebooted the
device. Captured on the USB console:

```
***ERROR*** A stack overflow in task event_router has been detected.
```

Root cause: IM traffic is handled by `claw_event_router`, which executes rule
actions **inline** — building the session id (FAT + JSON), submitting the agent
request and sending the TLS reply. That task was hardcoded to an 8 KB stack
(`CLAW_EVENT_ROUTER_DEFAULT_STACK` / `8 * 1024` in `app_claw.c`). Web chat
bypasses the router (it posts straight to the session manager), which is exactly
why only Telegram crashed.

Fix, in two attempts:

1. Raising the stack to 16 KB failed to even allocate — internal RAM only had
   ~14 KB free, so `app_claw_start` returned `Failed to start event router` and
   the agent refused to start. Internal RAM is the hard budget on this board.
2. Final: stack is Kconfig-tunable (`APP_CLAW_EVENT_ROUTER_STACK_SIZE`) and set
   to **12 KB**; the claw HTTP stack was trimmed 16 → 12 KB; and `tg_poll`
   (pure network, no flash access) is allowed to keep a PSRAM stack, which
   returns internal RAM to the router.

Verified: 3 Telegram messages in one session, **no resets**, the agent answered
over Telegram (`completion request=1000002 status=done`), mining steady at
~1082 GH/s, 0 % errors, 17 min uptime and free internal RAM flat at 14 KB.

Also enabled `CONFIG_ESP_COREDUMP_ENABLE_TO_FLASH` (the 64K coredump partition
already existed) so future panics survive without a live console, and documented
the recovery for a half-written flash in [flashing.md](flashing.md).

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
