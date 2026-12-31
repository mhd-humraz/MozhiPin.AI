#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
curl --fail --silent --show-error --max-time 5 https://127.0.0.1:8443/api/v1/health
printf '\n'
./infra/db.sh ps
