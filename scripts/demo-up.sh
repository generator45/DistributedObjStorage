#!/usr/bin/env bash
# Bring everything up for the demo, after a reboot or from scratch, in an
# order that keeps memory in check. Stops early (before starting anything
# heavy) if the machine doesn't have enough free memory.
#
#   scripts/demo-up.sh          # then follow docs/DEMO.md
#   scripts/demo-down.sh        # afterwards, to free ~6 GB
#
# Memory budget (hard limits): minikube container 4 GB, ELK 3.9 GB.
# Typical use during the demo: minikube ~1.5-2.5 GB, ELK ~2.5 GB.
set -euo pipefail
cd "$(dirname "$0")/.."
export VAULT_ADDR=http://127.0.0.1:8200
# minikube is in ~/.local/bin and kubectl in /snap/bin; a plain `bash` run
# (not your zsh) may not have them on PATH.
export PATH="$HOME/.local/bin:/snap/bin:/usr/local/bin:$PATH"

free_mb() { awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo; }
need() { # need <MB> <what>
  local avail; avail=$(free_mb)
  if (( avail < $1 )); then
    echo "!! Only ${avail} MB of memory available; $2 needs about $1 MB."
    echo "   Close browser tabs / other apps (or stop other projects' containers) and run this again."
    exit 1
  fi
  echo "   ${avail} MB available - ok for $2"
}
step() { printf '\n==> %s\n' "$1"; }

step "Docker, Jenkins and Vault services"
for s in docker jenkins vault; do
  systemctl is-active --quiet "$s" || { echo "!! $s is not running: sudo systemctl start $s"; exit 1; }
done
echo "   all running"

step "Kubernetes (minikube)"
if minikube status >/dev/null 2>&1; then
  echo "   already running"
else
  need 3000 "minikube (capped at 4 GB)"
  minikube start
fi
echo "   waiting for the application pods..."
for r in deployment/controller statefulset/worker deployment/client; do
  kubectl -n dos rollout status "$r" --timeout=300s
done
echo "   waiting for metrics-server (autoscaling needs it)..."
for _ in $(seq 1 60); do
  kubectl top nodes >/dev/null 2>&1 && { echo "   metrics-server ready"; break; }
  sleep 3
done

step "Vault (unseal after a reboot)"
if vault status >/dev/null 2>&1; then
  echo "   already unsealed"
else
  (cd ansible && ansible-playbook vault.yml -e dockerhub_token= | grep -E "^(TASK \[vault_config : Unseal|PLAY RECAP|localhost)" || true)
  vault status >/dev/null && echo "   unsealed"
fi

step "Logging (ELK + Filebeat)"
if ! docker ps --format '{{.Names}}' | grep -qx kibana; then
  need 2500 "ELK (capped at 3.9 GB)"
fi
(cd ansible && ansible-playbook logging.yml | grep -E "msg:|PLAY RECAP|localhost +:" || true)

step "GitHub webhook tunnel"
. scripts/tunnel-lib.sh
(cd jenkins && docker compose up -d >/dev/null 2>&1)
url=$(tunnel_url)
# A quick tunnel can expire while its container keeps running ("Tunnel not
# found"); then the URL leads nowhere. Test it, and start a fresh one if dead.
if ! tunnel_ok "$url"; then
  echo "   tunnel is dead or new; starting a fresh one..."
  (cd jenkins && docker compose up -d --force-recreate >/dev/null 2>&1)
  url=""
  for _ in $(seq 1 30); do
    url=$(tunnel_url)
    tunnel_ok "$url" && break
    sleep 3
  done
fi
if ! tunnel_ok "$url"; then
  echo "   ! Cloudflare's free tunnel isn't reachable yet (its DNS can lag or fail)."
  echo "     Pushes still build: Jenkins polls GitHub every minute. Re-run this script"
  echo "     later for instant webhook builds, then update the webhook URL."
fi
last_file=$HOME/.cache/dos-tunnel-url
mkdir -p "$(dirname "$last_file")"
if [[ "$url" != "$(cat "$last_file" 2>/dev/null)" ]]; then
  echo "   NEW tunnel URL. Update GitHub -> Settings -> Webhooks -> Payload URL to:"
else
  echo "   unchanged; the webhook should already point to:"
fi
echo "   $url/github-webhook/"
echo "$url" > "$last_file"

step "Final check"
scripts/demo-preflight.sh || true
echo
echo "Memory now: $(free_mb) MB available."
