#!/usr/bin/env bash
# Print the URL to put in GitHub -> Settings -> Webhooks -> Payload URL, and
# whether it currently reaches Jenkins from the internet.
#   scripts/webhook-url.sh
set -uo pipefail
cd "$(dirname "$0")/.."
. scripts/tunnel-lib.sh
url=$(tunnel_url)
if [[ -z "$url" ]]; then
  echo "No tunnel running. Start one with: cd jenkins && docker compose up -d"
  exit 1
fi
echo "$url/github-webhook/"
if tunnel_ok "$url"; then
  echo "status: reachable from the internet (GitHub can deliver to it)"
else
  echo "status: NOT reachable yet. Start a fresh tunnel with: scripts/demo-up.sh"
  echo "        (pushes still build within ~1 min through Jenkins polling)"
  exit 1
fi
