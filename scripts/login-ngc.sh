#!/usr/bin/env bash
set -euo pipefail

echo "Logging into nvcr.io (NGC) ..."

# Check if NGC_API_KEY is already set
if [ -z "${NGC_API_KEY:-}" ]; then
  read -rp "Enter your NGC API key (it will not be echoed): " NGC_API_KEY
else
  echo "Using NGC_API_KEY from environment variable."
fi

echo "$NGC_API_KEY" | docker login nvcr.io \
  --username '$oauthtoken' \
  --password-stdin

echo "Login successful."