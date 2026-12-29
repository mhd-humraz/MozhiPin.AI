#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export PYTHONPATH=backend
exec .venv/bin/celery -A app.worker:celery worker --pool=solo --concurrency=1 --loglevel=WARNING --without-gossip --without-mingle
