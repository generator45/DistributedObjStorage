#!/usr/bin/env bash
# Check that everything the demo needs is up, and say how to fix what isn't.
# Run before presenting (and after any reboot):   scripts/demo-preflight.sh
set -uo pipefail
cd "$(dirname "$0")/.."
export VAULT_ADDR=http://127.0.0.1:8200
# minikube is in ~/.local/bin and kubectl in /snap/bin; a plain `bash` run
# (not your zsh) may not have them on PATH.
export PATH="$HOME/.local/bin:/snap/bin:/usr/local/bin:$PATH"

ok=0; bad=0
pass() { printf '  \033[32m✓\033[0m %s\n' "$1"; ok=$((ok+1)); }
fail() { printf '  \033[31m✗\033[0m %s\n      fix: %s\n' "$1" "$2"; bad=$((bad+1)); }
check() { if eval "$2" >/dev/null 2>&1; then pass "$1"; else fail "$1" "$3"; fi; }

echo "CI/CD"
check "Docker engine" "docker info" "sudo systemctl start docker"
check "Jenkins at http://localhost:8081" "curl -sf -o /dev/null http://localhost:8081/login" "sudo systemctl start jenkins"
check "Vault running" "systemctl is-active --quiet vault" "sudo systemctl start vault"
check "Vault unsealed" "vault status" "cd ansible && ansible-playbook vault.yml   (press Enter at the token prompt)"

. scripts/tunnel-lib.sh
url=$(tunnel_url)
if tunnel_ok "$url"; then
  pass "Webhook tunnel: $url"
  echo "      GitHub webhook Payload URL must be: $url/github-webhook/"
else
  # Not counted as a failure: Jenkins also polls GitHub every minute.
  printf '  \033[33m!\033[0m %s\n      %s\n' "Webhook tunnel unreachable: pushes still build, via Jenkins polling (within ~1 min)" \
    "to get instant builds back: scripts/demo-up.sh (starts a fresh tunnel), then update the GitHub webhook URL"
fi

echo "Kubernetes"
check "minikube running" "minikube status" "minikube start"
check "kubectl reaches the cluster" "kubectl get nodes" "minikube start"
check "metrics-server (HPA)" "kubectl top nodes" "minikube addons enable metrics-server"
for r in deployment/controller statefulset/worker deployment/client; do
  check "$r ready" "kubectl -n dos rollout status $r --timeout=5s" "kubectl -n dos get pods; redeploy: cd ansible && ansible-playbook deploy.yml -e image_tag=<tag>"
done
gui="http://$(minikube ip 2>/dev/null):30080"
check "GUI healthy at $gui" "curl -sf $gui/healthz" "kubectl -n dos get pods"

echo "Logging"
for c in elasticsearch kibana; do
  check "$c healthy" "[ \"\$(docker inspect -f '{{.State.Health.Status}}' $c)\" = healthy ]" "cd ansible && ansible-playbook logging.yml"
done
check "logstash running" "[ \"\$(docker inspect -f '{{.State.Running}}' logstash)\" = true ]" "cd ansible && ansible-playbook logging.yml"
check "Filebeat in the cluster" "kubectl -n logging rollout status ds/filebeat --timeout=5s" "kubectl apply -k k8s/logging/"
count=$(curl -s -H 'Content-Type: application/json' 'localhost:9200/dos-logs-*/_count' \
  -d '{"query":{"range":{"@timestamp":{"gte":"now-15m"}}}}' 2>/dev/null | python3 -c 'import sys,json;print(json.load(sys.stdin)["count"])' 2>/dev/null)
if [[ "${count:-0}" -gt 0 ]]; then pass "logs arriving ($count lines in the last 15 min)"; else fail "logs arriving" "generate traffic (open the GUI) or: cd ansible && ansible-playbook logging.yml"; fi

echo
echo "Open:  GUI $gui   Jenkins http://localhost:8081   Kibana http://localhost:5601/app/dashboards#/view/dos-dashboard   Vault http://127.0.0.1:8200/ui"
echo "Result: $ok ok, $bad to fix"
[[ $bad -eq 0 ]]
