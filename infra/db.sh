#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
runtime=(docker)
if ! docker info >/dev/null 2>&1; then runtime=(sudo docker); fi
"${runtime[@]}" compose --env-file .env -f infra/compose.yaml "$@"
