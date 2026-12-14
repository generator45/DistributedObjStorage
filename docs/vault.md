# Secrets in HashiCorp Vault

The pipeline's secrets are kept in **HashiCorp Vault**, not in Jenkins or the repository:

| Secret | Vault path | Used by |
|---|---|---|
| Docker Hub username + access token | `secret/cicd/dockerhub` (`username`, `token`) | Push to Docker Hub |
| minikube kubeconfig (cluster admin certificates) | `secret/cicd/minikube` (`kubeconfig`) | Deploy (Ansible → kubectl) |

Jenkins holds a single credential: the **AppRole** login for Vault (`vault-approle`: role_id and secret_id). Each build does the following:

1. **Secrets from Vault:** `ci/vault.sh login` exchanges the AppRole for a Vault token. The token is **read-only on `secret/cicd/*`** (policy [jenkins-cicd](../ansible/roles/vault_config/files/jenkins-cicd.hcl)) and **valid for 20 minutes**. The kubeconfig is written to the workspace (mode 0600).
2. **Push to Docker Hub:** `ci/vault.sh docker-login` pipes the token from Vault straight into `docker login --password-stdin`.
3. **Deploy:** Ansible's `kubectl` uses the kubeconfig from step 1.
4. **Always, at the end:** `ci/vault.sh revoke` revokes the token, then the workspace, including the fetched secrets, is deleted.

Secret values never appear in the build log. The script runs with `set +x`, values go directly from `vault` into `docker` or a file, and Jenkins masks the AppRole credential.

So rotating the Docker Hub token is one `vault kv put` with no Jenkins change. Even a leaked build token is short-lived and can only read those two secrets.

## Server

Vault is installed from HashiCorp's official apt repository and runs as the systemd service `vault`, configured by [vault/vault.hcl](../vault/vault.hcl):
- file storage in `/opt/vault/data`
- listens on `127.0.0.1:8200` only, so TLS is off, since nothing leaves this machine
- the UI at http://127.0.0.1:8200/ui

## Setup

### 1. Install and start Vault (once, needs sudo)

```sh
wget -O - https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(. /etc/os-release; echo $UBUNTU_CODENAME) main" \
  | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt update && sudo apt install -y vault

sudo cp vault/vault.hcl /etc/vault.d/vault.hcl
sudo systemctl enable --now vault
```

### 2. Initialise, unseal, configure, store the secrets

```sh
cd ansible && ansible-playbook vault.yml
```

It asks for a **Docker Hub access token** (input hidden). The `vault_config` role:
1. **On the first run only:** initialises Vault with one unseal key, a single-user lab setup. It saves the unseal key and root token to `~/.vault-init.json` (mode 0600). Keep that file safe and never commit it.
2. Unseals Vault, enables KV v2 at `secret/`, writes the `jenkins-cicd` policy and the `jenkins` AppRole.
3. Stores the Docker Hub token and the kubeconfig (from `~/jenkins-minikube.kubeconfig`).
4. **On the first run only:** issues a secret_id for Jenkins and saves role_id/secret_id to `~/.vault-jenkins-approle` (0600).
5. Checks that the AppRole can actually read both secrets.

All tasks that touch secrets use `no_log`, so nothing secret is printed. The playbook is safe to re-run. Press Enter at the prompt to keep the stored token.

### 3. Jenkins credential

Read the role_id and secret_id from the file:

```sh
cat ~/.vault-jenkins-approle
```

In Jenkins: **Manage Jenkins → Credentials → System → Global credentials → Add Credentials**
- Kind: *Username with password*
- Username: the `role_id`
- Password: the `secret_id`
- ID: `vault-approle`

Once a build has passed with Vault, delete the old `dockerhub` and `minikube-kubeconfig` credentials from Jenkins; they're no longer used.

## After a reboot

Vault starts **sealed**: it can't read its own data until it's unsealed. Builds then fail at "Secrets from Vault". Unseal it with:

```sh
cd ansible && ansible-playbook vault.yml     # press Enter at the token prompt
```

## Useful commands

```sh
export VAULT_ADDR=http://127.0.0.1:8200
vault status                                         # sealed? initialised?
export VAULT_TOKEN=$(python3 -c 'import json,os;print(json.load(open(os.path.expanduser("~/.vault-init.json")))["root_token"])')
vault kv get secret/cicd/dockerhub                   # (shows the token; root only)
vault kv put secret/cicd/dockerhub username=jayeshpandit token=-   # rotate: paste the new token, Ctrl-D
vault policy read jenkins-cicd
vault list auth/approle/role
```
