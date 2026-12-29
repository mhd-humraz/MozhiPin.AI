#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p private/media
if [[ ! -e .env ]]; then
  sed "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 32)/" .env.example > .env
fi
if ! grep -q '^REDIS_PASSWORD=.' .env; then
  sed -i '/^REDIS_PASSWORD=$/d' .env
  printf '\nREDIS_PASSWORD=%s\n' "$(openssl rand -hex 32)" >>.env
fi
chmod 600 .env
mkcert -install
mkcert -cert-file private/api.pem -key-file private/api-key.pem 127.0.0.1
