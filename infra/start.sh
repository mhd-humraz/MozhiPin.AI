#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
./infra/db.sh up -d --wait
.venv/bin/alembic -c backend/alembic.ini upgrade head
exec .venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8443 --no-access-log --ssl-keyfile private/api-key.pem --ssl-certfile private/api.pem
