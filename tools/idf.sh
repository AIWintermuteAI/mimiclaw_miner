#!/usr/bin/env bash
# Run idf.py against the integrated ESP-Miner tree with the pinned toolchain.
#   ./tools/idf.sh build
#   ./tools/idf.sh -p /dev/ttyACM0 flash monitor
set -euo pipefail

IDF_PATH="${IDF_PATH:-$HOME/esp/esp-idf}"
if [[ ! -f "$IDF_PATH/export.sh" ]]; then
    echo "ESP-IDF not found at $IDF_PATH (set IDF_PATH)" >&2
    exit 1
fi
# shellcheck disable=SC1090
. "$IDF_PATH/export.sh" >/dev/null

cd "$(dirname "$0")/../src/esp-miner"
exec idf.py "$@"
