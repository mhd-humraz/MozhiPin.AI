#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p private/media
if [[ ! -e .env ]]; then
  sed "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 32)/" .env.example > .env
fi
mkcert -install
mkcert -cert-file private/api.pem -key-file private/api-key.pem 127.0.0.1
