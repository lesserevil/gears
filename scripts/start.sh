#!/usr/bin/env bash
set -euo pipefail

# Optional: ensure we are in repo root
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$REPO_ROOT"

docker compose pull
docker compose up -d

echo "DGX Spark 3 gears are starting up."
echo "Proxy will be available on http://<spark-host>:8888"
echo "Use model names: gear-fast, gear-balanced, gear-max in the proxy API."