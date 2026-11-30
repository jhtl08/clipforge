#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VIDEO_DIR="$(pwd)"
HOST_DIR="$(cygpath -m "$VIDEO_DIR" 2>/dev/null || printf '%s' "$VIDEO_DIR")"
cd "$PROJECT_ROOT"
MSYS_NO_PATHCONV=1 exec docker compose run --rm \
  -v "$HOST_DIR:/studio" \
  -e "STUDIO_HOST_DIR=$HOST_DIR" \
  -w /studio \
  autoclipping studio "$@"
