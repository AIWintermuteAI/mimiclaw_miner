# Flashing and recovery

## Before the first custom flash

```bash
# 1. identify the board over USB (expect 16MB flash, MAC matches AxeOS)
esptool.py --chip esp32s3 -p /dev/ttyACM0 flash_id

# 2. full recovery image of the stock firmware (config included)
esptool.py --chip esp32s3 -p /dev/ttyACM0 -b 921600 \
    read_flash 0 0x1000000 firmware/stock/bitaxe-gamma602-v2.12.2-full-16MB.bin
sha256sum firmware/stock/*.bin > firmware/stock/SHA256SUMS
```

The dump contains the bootloader, stock partition table, both stock app slots,
the AxeOS SPIFFS image **and the NVS settings** (pool, Wi-Fi), so restoring it
returns the miner to exactly its previous state.

## Flashing the combined firmware (USB, required once)

```bash
./tools/idf.sh set-target esp32s3     # once per checkout
./tools/idf.sh build
cd src/esp-miner/build
esptool.py --chip esp32s3 -p /dev/ttyACM0 -b 460800 write_flash @flash_args
```

`flash_args` covers bootloader, partition table, `ota_data_initial`, the app, the
AxeOS `www` image and both claw FAT images. **NVS is not touched**, so pool and
Wi-Fi settings survive.

App-only updates after that are fast — **write both OTA slots**, otherwise an
image left in the other slot keeps running after a reboot or OTA switch:

```bash
esptool.py --chip esp32s3 -p /dev/ttyACM0 -b 460800 \
    write_flash 0x20000 esp-miner.bin 0x420000 esp-miner.bin
```

Check which slot is live with `curl http://<bitaxe-ip>/api/system/info | grep runningPartition`.

## OTA updates (no cable)

The stock endpoints still work because the partition layout keeps two app slots
and the `www` label:

```bash
curl -X POST -H "Content-Type: application/octet-stream" \
     --data-binary @build/esp-miner.bin http://<bitaxe-ip>/api/system/OTA

curl -X POST -H "Content-Type: application/octet-stream" \
     --data-binary @build/www.bin http://<bitaxe-ip>/api/system/OTAWWW
```

## Recovery

| Symptom | Action |
|---|---|
| Boot loop / no Wi-Fi | USB flash only the app: `write_flash 0x20000 esp-miner.bin` |
| Partition table damaged | `write_flash 0x8000 partition_table/partition-table.bin 0x11000 ota_data_initial.bin` |
| Need the stock firmware back | restore the full dump: `write_flash 0x0 firmware/stock/bitaxe-gamma602-v2.12.2-full-16MB.bin` |
| AxeOS UI missing/broken | OTA `www.bin` or USB `write_flash 0x820000 www.bin` |

Restoring the full dump also reverts the partition layout to stock, which means
the agent FAT partitions disappear — that is expected.

## Console

The Bitaxe exposes the ESP32-S3 USB-JTAG console as a secondary console. Panic
backtraces appear there:

```bash
python -c "import serial,time;s=serial.Serial('/dev/ttyACM0',115200,timeout=1);\
print(s.read(65536).decode('utf8','replace'))"
```

A PSRAM-stack task that touches flash fails with
`assert failed: spi_flash_disable_interrupts_caches_and_other_cpu`; that is why
the claw boot task and all agent tasks use internal stacks in this firmware.

## Troubleshooting: "HTTP 404: Not Found" in chat

The LLM base URL must be the **API root**, not the chat endpoint — esp-claw
appends `/chat/completions` (OpenAI-compatible) or `/messages` (Anthropic-style)
itself. Pasting the full endpoint produces a doubled path and a 404:

| Wrong | Right |
|---|---|
| `https://openrouter.ai/api/v1/chat/completions` | `https://openrouter.ai/api/v1` |
| `https://api.deepseek.com/chat/completions` | `https://api.deepseek.com/v1` |

Check what the device actually stores:

```bash
curl -s 'http://<bitaxe-ip>:8080/api/config?groups=llm' | \
  python3 -c "import json,sys; d=json.load(sys.stdin); print(d['llm_base_url'], d['llm_model'])"
```

Fix it without touching the API key (partial write):

```bash
curl -X POST -H 'Content-Type: application/json' \
     -d '{"llm_base_url":"https://openrouter.ai/api/v1"}' \
     http://<bitaxe-ip>:8080/api/config
```

Then restart the device (`POST /api/system/restart` or the UI button) so the
agent picks up the new endpoint.

OpenRouter specifics: use backend type **OpenAI compatible**, model id from
`https://openrouter.ai/api/v1/models` (for example `openrouter/free`), auth type
`bearer`, and `max_tokens_field` = `max_completion_tokens`.

## Recovery: device silent after an interrupted flash

If a flash is aborted (cable bumped, port busy) the app can be left half-written:
the device is then unreachable on Wi-Fi, and the app console prints nothing even
though `esptool flash_id` still answers. Flash the **complete** image set:

```bash
cd src/esp-miner/build
esptool.py --chip esp32s3 -p /dev/ttyACM0 -b 460800 \
    --before default_reset --after hard_reset write_flash @flash_args
```

`flash_args` includes bootloader, partition table, `ota_data_initial`, the app,
AxeOS `www` and both claw FAT images; NVS (pool + Wi-Fi + agent settings) is
preserved.

## Crash diagnostics

Coredumps are written to the `coredump` partition on panic:

```bash
esptool.py --chip esp32s3 -p /dev/ttyACM0 read_flash 0xF20000 0x10000 /tmp/coredump.bin
python -m esp_coredump info_corefile --core /tmp/coredump.bin \
    --core-format elf --obj src/esp-miner/build/esp-miner.elf
```

Stack overflows and asserts also print to the USB-JTAG console; capture them
with a plain serial reader at 115200 baud (write chunks straight to disk, since
a panic resets the port).
