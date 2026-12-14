#!/usr/bin/env bash
# Install HashiCorp Vault from HashiCorp's apt repository and start it as the
# systemd service "vault" with this project's config (vault/vault.hcl).
# Needs sudo. Afterwards: cd ansible && ansible-playbook vault.yml
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v vault >/dev/null; then
  echo "==> adding HashiCorp's apt repository"
  wget -qO - https://apt.releases.hashicorp.com/gpg \
    | sudo gpg --dearmor --yes -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
  codename=$(. /etc/os-release; echo "$UBUNTU_CODENAME")
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $codename main" \
    | sudo tee /etc/apt/sources.list.d/hashicorp.list >/dev/null
  echo "==> installing vault"
  sudo apt-get update -qq
  sudo apt-get install -y vault
fi

echo "==> configuring and starting the vault service"
sudo cp vault/vault.hcl /etc/vault.d/vault.hcl
sudo systemctl enable --now vault
sudo systemctl restart vault
sleep 2
VAULT_ADDR=http://127.0.0.1:8200 vault status || true   # exit 2 = sealed, expected before setup
echo "==> vault installed: $(vault version)"
