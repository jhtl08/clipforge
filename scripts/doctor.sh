#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
MSYS_NO_PATHCONV=1 exec docker compose run --rm autoclipping doctor "$@"
