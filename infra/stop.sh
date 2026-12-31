#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "Stop the API and worker using Ctrl+C in their terminals before stopping dependencies."
./infra/db.sh stop
echo "PostgreSQL and Redis volumes were preserved."
