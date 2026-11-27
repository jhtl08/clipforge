#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
DATA_DIR="${FABLECUT_DATA_DIR:-$(pwd -W 2>/dev/null || pwd)/fablecut-data}"
export FABLECUT_DATA_DIR="$DATA_DIR"
exec npx -y fablecut "$@"
