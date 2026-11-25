# Bitaxe device report

Probed `192.168.0.189` at 2026-11-25 22:17:28 CET (read-only).

## Identity

| Item | Value |
|---|---|
| Model | Bitaxe Gamma 602 |
| Board version | 602 |
| ASIC | BM1370 |
| Hostname / IP | `bitaxe` / `192.168.0.189` |
| MAC | DC:B4:D9:22:A2:1C |
| Flash | 16 MB |
| PSRAM | 8 MB (octal) |
| Display | SSD1306 (128x32) |

## Firmware

| Item | Value |
|---|---|
| AxeOS / ESP-Miner | v2.12.2 |
| ESP-IDF | v5.5.1 |
| Running partition | factory |
| Uptime | 0.0 days |
| Reset reason | Reset due to power-on event |

## Memory

| Item | Value |
|---|---|
| PSRAM available | 1 |
| Free PSRAM | 7.76 MB |
| Free internal RAM | 103 KB |
| Internal RAM total | 7.83 MB heap visible |

## Mining snapshot

| Item | Value |
|---|---|
| Hashrate (now / 1m / 10m / 1h) | 1038.5 / 1070.0 / 1069.4 / 1069.4 GH/s |
| Error rate | 0.000 % |
| Shares | 27 accepted / 0 rejected |
| Best diff | 3639527153 |
| Frequency / voltage | 525 MHz / 1150 mV |
| Temp / VR temp | 59.125 C / 69 C |
| Power | 17.84 W |
| Fan | 4415 rpm (target 42.2 %) |
| Pool | eusolo.ckpool.org:3333 |
| Wi-Fi | LaowaiNet (-64 dBm) |

## ASIC presets

| Item | Value |
|---|---|
| Frequency options | [400, 490, 525, 550, 600, 625] |
| Voltage options | [1000, 1060, 1100, 1150, 1200, 1250] |
| Default freq / voltage | 525 MHz / 1150 mV |

## Integration constraints

* Firmware is on the ESP-IDF 5.5.x line, which matches esp-claw's recommended toolchain (v5.5.4).
* Only 102 KB internal RAM free: a second TLS/HTTP/Lua stack must live in PSRAM; treat this as the primary integration constraint.

## Raw `/api/system/info`

```json
{
  "power": 17.84021,
  "voltage": 5117.1875,
  "current": 11218.75,
  "temp": 59.125,
  "temp2": -1,
  "vrTemp": 69,
  "maxPower": 40,
  "nominalVoltage": 5,
  "hashRate": 1038.5230713,
  "hashRate_1m": 1070.0194092,
  "hashRate_10m": 1069.3990479,
  "hashRate_1h": 1069.3990479,
  "expectedHashrate": 1071,
  "errorPercentage": 0,
  "bestDiff": 3639527153,
  "bestSessionDiff": 121406,
  "poolDifficulty": 1000,
  "isUsingFallbackStratum": 0,
  "poolAddrFamily": 2,
  "isPSRAMAvailable": 1,
  "freeHeap": 8213880,
  "freeHeapInternal": 105019,
  "freeHeapSpiram": 8140832,
  "coreVoltage": 1150,
  "coreVoltageActual": 1144,
  "frequency": 525,
  "ssid": "LaowaiNet",
  "macAddr": "DC:B4:D9:22:A2:1C",
  "hostname": "bitaxe",
  "ipv4": "192.168.0.189",
  "ipv6": "FE80::DEB4:D9FF:FE22:A21C",
  "wifiStatus": "Connected!",
  "wifiRSSI": -64,
  "apEnabled": 0,
  "sharesAccepted": 27,
  "sharesRejected": 0,
  "sharesRejectedReasons": [],
  "uptimeSeconds": 146,
  "smallCoreCount": 2040,
  "ASICModel": "BM1370",
  "stratumURL": "eusolo.ckpool.org",
  "stratumPort": 3333,
  "stratumUser": "bc1qk582td2y5q796enw3aw5lejjlyt4s3fn3m6dxu.bitaxe",
  "stratumSuggestedDifficulty": 1000,
  "stratumExtranonceSubscribe": 0,
  "fallbackStratumURL": "solo.ckpool.org",
  "fallbackStratumPort": 3333,
  "fallbackStratumUser": "bc1qk582td2y5q796enw3aw5lejjlyt4s3fn3m6dxu.bitaxe",
  "fallbackStratumSuggestedDifficulty": 1000,
  "fallbackStratumExtranonceSubscribe": 0,
  "responseTime": 46.539,
  "version": "v2.12.2",
  "axeOSVersion": "v2.12.2",
  "idfVersion": "v5.5.1",
  "boardVersion": "602",
  "resetReason": "Reset due to power-on event",
  "runningPartition": "factory",
  "overheat_mode": 0,
  "overclockEnabled": 0,
  "display": "SSD1306 (128x32)",
  "rotation": 0,
  "invertscreen": 0,
  "displayTimeout": -1,
  "autofanspeed": 1,
  "fanspeed": 42.2191277,
  "manualFanSpeed": 100,
  "minFanSpeed": 25,
  "temptarget": 60,
  "fanrpm": 4415,
  "fan2rpm": 0,
  "statsFrequency": 0,
  "blockFound": 0,
  "blockHeight": 977573,
  "scriptsig": "..aP.k...P..ckpool.eu/solo.ckpool.org/",
  "networkDifficulty": 134823837323272,
  "hashrateMonitor": {
    "asics": [
      {
        "total": 1038.5230713,
        "domains": [
          261.9930115,
          266.2879639,
          264.5699768,
          244.8131409
        ],
        "errorCount": 873
      }
    ]
  }
}
```
