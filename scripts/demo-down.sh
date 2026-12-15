#!/usr/bin/env bash
# Stop the heavy parts after the demo to free memory (~5-6 GB).
# Data is kept: the cluster's volumes, Elasticsearch's indices, Vault's data.
# Start again with scripts/demo-up.sh.
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:/snap/bin:/usr/local/bin:$PATH"
echo "==> stopping ELK";     (cd elk && docker compose stop)
echo "==> stopping minikube"; minikube stop
echo "==> stopping the webhook tunnel"; (cd jenkins && docker compose stop)
echo "Jenkins and Vault (small) keep running. Memory available now: $(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo) MB"
