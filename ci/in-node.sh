#!/usr/bin/env bash
# Install and build the React client inside the node image (type-checks too).
#   ci/in-node.sh
set -euo pipefail
cd "$(dirname "$0")/.."
cache=${CACHE_DIR:-$HOME/.cache/dos}
mkdir -p "$cache/npm"
docker run --rm \
  -u "$(id -u):$(id -g)" \
  -e HOME=/tmp -e npm_config_cache=/cache/npm \
  -v "$PWD":/src -v "$cache":/cache \
  -w /src/client \
  "${NODE_IMAGE:-node:22-bookworm-slim}" \
  sh -c 'npm ci --no-audit --no-fund && npm run build'
