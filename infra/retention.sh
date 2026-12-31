#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export PYTHONPATH=backend
exec .venv/bin/python -m app.retention
