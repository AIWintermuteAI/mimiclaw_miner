# Flash layout (16 MB, Bitaxe Gamma 602)

The stock ESP-Miner layout leaves no room for an agent filesystem, so the
combined firmware repartitions once. This is a USB flash; afterwards OTA keeps
working because two 4 MB app slots remain.

| Partition | Type | Offset | Size | Purpose |
|---|---|---|---|---|
| `nvs` | data/nvs | `0x9000` | 32 K | ESP-Miner settings + esp-claw settings (two namespaces, 24 K → 32 K) |
| `otadata` | data/ota | `0x11000` | 8 K | OTA slot selection |
| `phy_init` | data/phy | `0x13000` | 4 K | RF calibration |
| `ota_0` | app/ota_0 | `0x20000` | 4 M | app (combined image 2.26 MiB, 43% free) |
| `ota_1` | app/ota_1 | `0x420000` | 4 M | app (rollback slot) |
| `www` | data/spiffs | `0x820000` | 3 M | AxeOS web UI (unchanged, `/api/system/OTAWWW` still works) |
| `system` | data/fat | `0xB20000` | 2560 K | read-only esp-claw assets: skills, Lua scripts, docs (mounted `/system`) |
| `storage` | data/fat | `0xDA0000` | 1536 K | wear-levelled agent state: memory, sessions, config (mounted `/fatfs`) |
| `coredump` | data/coredump | `0xF20000` | 64 K | crash dumps |

Notes:

* There is no `factory` slot. ESP-Miner's OTA code uses
  `esp_ota_get_next_update_partition()`, and the `www` label is looked up by name
  in both the asset server and the OTAWWW handler, so nothing depends on
  `factory`.
* The stock v2.12.2 firmware (`firmware/stock/`) expects `nvs` at `0x9000` with
  a smaller size and no FAT partitions; restoring the full 16 MB dump returns
  the original layout exactly.
* Both FAT images are generated at build time (`system.bin`, `storage.bin`) —
  the `system` image is re-seeded from read-only flash whenever `storage` is
  reformatted at runtime, so skills survive a corrupt writable partition.
