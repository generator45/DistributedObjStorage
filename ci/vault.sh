#!/usr/bin/env bash
# Fetch CI/CD secrets from Vault for the Jenkins pipeline.
#
#   ci/vault.sh login               # AppRole login (VAULT_ROLE_ID/VAULT_SECRET_ID) -> token file
#   ci/vault.sh docker-login        # docker login to Docker Hub with the token from Vault
#   ci/vault.sh kubeconfig <file>   # write the minikube kubeconfig from Vault (0600)
#   ci/vault.sh revoke              # revoke the token, delete the token file
#
# Secret values never reach stdout or the build log: `set +x`, and they go
# straight from vault into docker/files. Jenkins masks the AppRole credential.
set +x
set -euo pipefail

export VAULT_ADDR=${VAULT_ADDR:-http://127.0.0.1:8200}
dir=${VAULT_SECRETS_DIR:-${WORKSPACE:-$PWD}/.vault}
token_file=$dir/token

use_token() {
  [[ -s $token_file ]] || { echo "not logged in to Vault (run: $0 login)" >&2; exit 1; }
  VAULT_TOKEN=$(<"$token_file"); export VAULT_TOKEN
}

case "${1:-}" in
  login)
    : "${VAULT_ROLE_ID:?}" "${VAULT_SECRET_ID:?}"
    mkdir -p "$dir"; chmod 700 "$dir"
    (umask 077; vault write -field=token auth/approle/login \
        role_id="$VAULT_ROLE_ID" secret_id="$VAULT_SECRET_ID" >"$token_file")
    echo "Vault: logged in with AppRole 'jenkins' (token valid 20 min, read-only on secret/cicd/*)"
    ;;
  docker-login)
    use_token
    user=$(vault kv get -field=username secret/cicd/dockerhub)
    vault kv get -field=token secret/cicd/dockerhub | docker login -u "$user" --password-stdin
    ;;
  kubeconfig)
    use_token
    out=${2:?usage: $0 kubeconfig <file>}
    (umask 077; vault kv get -field=kubeconfig secret/cicd/minikube >"$out")
    echo "Vault: kubeconfig written to $out"
    ;;
  revoke)
    if [[ -s $token_file ]]; then
      use_token
      vault token revoke -self >/dev/null || true
    fi
    rm -rf "$dir"
    ;;
  *) echo "usage: $0 login|docker-login|kubeconfig <file>|revoke" >&2; exit 2 ;;
esac
