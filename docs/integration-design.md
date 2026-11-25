# Integration design: esp-claw on a Bitaxe Gamma (ESP-Miner v2.14.2)

Goal: keep the miner bit-identical in behaviour while an agent runtime runs beside it.

## Principles

1. **One owner per resource.** ESP-Miner keeps the ASIC UART, I2C bus, PSU/fan control, Wi-Fi,
   NimBLE provisioning and LVGL display. The agent never initialises any of them.
2. **Agent is a guest.** It starts after the mining path is live, runs on the core and priority
   band that cannot preempt stratum/ASIC work, and every task stack lives in PSRAM.
3. **Control through one seam.** All agent access to mining state/control goes through
   `miner_bridge` (an ops table) implemented by `main/miner_facade.c` over `GLOBAL_STATE`.
4. **Trimmable by Kconfig.** Unused esp-claw capabilities/drivers are compiled out rather than
   disabled at runtime.

## Layers

```
ESP-Miner v2.14.2 (host)
├── main/main.c                 boot order (unchanged mining path)
│   ├── miner_facade_init()     installs miner_bridge ops after device_config_init()
│   ├── start_rest_server()     AxeOS on :80 (unchanged)
│   └── claw_start_task()       waits for first accepted share → claw_boot_start()
├── main/claw_boot.c            esp-claw bring-up (subset of edge_agent main)
├── main/app_fs.c               FAT mounts /system (ro) and /fatfs (rw) [copied from esp-claw]
├── components/miner_bridge     host↔agent seam (ops table)
├── components/cap_miner        claw capability "miner_control" + monitor/event task
└── components/{asic,connect,stratum,...}   untouched

esp-claw (vendored, pinned)
├── app_claw                    agent runtime; external cap group hook used for cap_miner
├── app_config                  NVS-backed settings (LLM key, Telegram token, caps whitelist)
├── http_server                 web chat UI, embedded frontend, now on :8080
└── claw_* modules/caps         only the groups enabled in sdkconfig

Network side (unchanged): pool stratum, AxeOS :80
                             └── claw web UI :8080 (chat + config)
```

## Boot order guarantees

| Step | Why it is ordered this way |
|---|---|
| ASIC reset low → NVS → device_config → **bridge install** | bridge needs ASIC presets (`frequencyOptions`, `voltageOptions`) |
| self test / Wi-Fi / power management / fan / AxeOS | unchanged stock flow |
| stratum connect → ASIC init → mining tasks | the miner must be hashing before the guest starts |
| deferred claw start (first accepted share) | avoids contending with ASIC self-test, thermal ramp and boot-time TLS/Power spikes |
| `app_fs_init` → claw paths → claw HTTP → cap group → `app_claw_start` | claw HTTP must be up before webim binding |

## Agent surface

`cap_miner` / `miner_control` (LLM callable, event source):

| Action | Behaviour |
|---|---|
| `status` | hashrate (now/1m/10m/1h), error %, temps (chip/VR), power, fan, frequency, configured+actual core voltage, shares, best diff, pool, Wi-Fi, paused/overheat/fault/self-test flags, uptime |
| `limits` | supported frequency presets; core voltage is reported read-only |
| `pause` | stops hashing for `duration_s` (5..3600, default 600) and **auto-resumes** |
| `resume` | restarts hashing immediately, clears the auto-resume timer |
| `set_frequency` | live change, restricted to an ASIC preset; refused during self test or latched hardware fault |

Events published to `claw_event_router` (10 s monitor): `miner_block_found`, `miner_overheat_enter|clear`,
`miner_hardware_fault`, `miner_paused|miner_resumed` with a JSON payload of current metrics.

Deliberately **not** exposed: core voltage writes (AxeOS-only, restart required), ASIC UART, fan PWM,
I2C/PSU, GPIO, and any Lua driver that could touch them.

## Compiled-out / trimmed

* Capabilities: QQ, Feishu, WeChat, MCP client/server, web search, board-hardware skill.
* Subsystems: audio hub (decoders/players), system UI/LVGL for claw, camera, video, display service.
* Lua: every hardware driver (adc/gpio/i2c/mcpwm/pcnt/rmt/touch/uart/ledc) and every display, audio,
  camera, vision, IMU, magnetometer, fuel-gauge, IR, knob, LED-strip, MQTT module.
  Kept: `capability`, `delay`, `event_publisher`, `json`, `storage`, `system`, `thread`.
* `wifi_manager`, `captive_dns`, `cmd_wifi`: not needed, ESP-Miner owns the network and the claw HTTP
  server receives its Wi-Fi status through a callback.

## Patches required

ESP-Miner (branch `feat/esp-claw`):
* root `CMakeLists.txt` — include esp-claw's `esp_idf_patch.cmake` (adds
  `esp_http_client_set_event_handler`, required by `http_reuse` used by Telegram/HTTP caps).
* `main/idf_component.yml` — adds esp_board_manager, ramfs and local-path deps for
  app_claw/app_config/http_server/http_reuse/settings/claw_hw_registry.
* `main/CMakeLists.txt`, `main/main.c` — facade install + deferred claw boot.
* `main/Kconfig.projbuild` — `APP_WIFI_*`/`APP_SEARCH_HTTP_ALLOWLIST` defaults used by app_config.
* `sdkconfig.defaults` — PSRAM/task-stack/mbedtls settings plus the claw capability whitelist.

esp-claw (tracked in `patches/esp-claw/`):
* `cap_system.c` — use `configRUN_TIME_COUNTER_TYPE` (ESP-Miner builds FreeRTOS runtime stats as u64).
* `app_claw/idf_component.yml` + `CMakeLists.txt` — make `esp_board_manager` an explicit dependency
  (configure-time target inspection otherwise races) and make `audio_hub`/`cap_boards` optional.
* `http_server` — `CLAW_HTTP_SERVER_PORT` (default 8080) instead of hard-coded port 80.

## Build

```bash
./tools/idf.sh set-target esp32s3   # once
./tools/idf.sh build
```

Note: the esp-claw patch step writes into `$IDF_PATH` (`esp_http_client.c/h`, plus two unrelated
files) exactly like upstream esp-claw does. It is idempotent and reported during configure.
