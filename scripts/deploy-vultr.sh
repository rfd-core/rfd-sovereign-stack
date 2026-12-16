#!/usr/bin/env bash
set -euo pipefail

# Run on alibamu-prod-01 (64.177.56.24) inside /opt/sovereign-stack
mkdir -p /opt/sovereign-stack/{sebek,caddy,game/public,tehuti,command-api-data,vault_sync}

if [ ! -f /opt/sovereign-stack/.env ]; then
  cp /opt/sovereign-stack/.env.example /opt/sovereign-stack/.env
  echo "Created .env from .env.example — edit secrets in /opt/sovereign-stack/.env before running compose!"
  exit 1
fi

for vol in caddy_data caddy_config open_webui ollama_data chroma_data; do
  docker volume create "$vol" >/dev/null
done

if [ -d /opt/redfeatherdynasty/tehuti ]; then
  cp /opt/redfeatherdynasty/tehuti/* /opt/sovereign-stack/tehuti/
fi

cd /opt/sovereign-stack
docker compose up -d

docker exec sebek_engine ollama pull llama3
docker exec sebek_engine ollama pull phi3:mini
docker exec sebek_engine ollama pull nomic-embed-text

docker exec sebek-api python ingest_vault.py || true
echo "Sovereign Stack deployed and models pulled!"
