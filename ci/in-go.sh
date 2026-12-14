#!/usr/bin/env bash
# Vet and test one Go module (controller or worker) inside the golang image.
# Runs as the calling user so the workspace never gets root-owned files.
#   ci/in-go.sh controller
set -euo pipefail
module=$1
cd "$(dirname "$0")/.."
cache=${CACHE_DIR:-$HOME/.cache/dos}
mkdir -p "$cache/go-build" "$cache/go-mod"
docker run --rm \
  -u "$(id -u):$(id -g)" \
  -e HOME=/tmp -e GOCACHE=/cache/go-build -e GOMODCACHE=/cache/go-mod -e GOFLAGS=-buildvcs=false \
  -v "$PWD":/src -v "$cache":/cache \
  -w "/src/$module" \
  "${GO_IMAGE:-golang:1.26-bookworm}" \
  sh -c 'go vet ./... && go test -race -count=1 ./...'
