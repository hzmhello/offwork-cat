#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 macos/offwork_cat_mac.py "$@"
