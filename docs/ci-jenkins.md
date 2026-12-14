# CI/CD with Jenkins

Every `git push` to GitHub triggers Jenkins through a webhook. The pipeline ([Jenkinsfile](../Jenkinsfile)) then:

1. **Checkout** the pushed commit. The image tag is the short git SHA.
2. **Test**, in parallel: `go vet` + `go test -race` for the controller and the worker, `npm ci && npm run build` for the client. Each runs in a throwaway `golang` / `node` container (`ci/in-go.sh`, `ci/in-node.sh`), so the Jenkins machine needs only Docker.
3. **Build images**: `scripts/images.sh build` → `jayeshpandit/dos-{controller,worker,client}:<sha>` and `:latest`.
4. **Secrets from Vault**: AppRole login (credential `vault-approle`), giving a 20-minute read-only token; fetches the kubeconfig. See [vault.md](vault.md).
5. **Push to Docker Hub**: logs in with the token from Vault, then pushes both tags.
6. **Deploy (Ansible)**: `ansible-playbook ansible/deploy.yml -e image_tag=<sha>` deploys the build to Kubernetes (minikube), waits for the rollouts, and smoke-tests it (health, GUI, upload/download/delete). See [ansible.md](ansible.md). **Build with Parameters** can pick `DEPLOY_TARGET=compose` instead.

```
git push ──► GitHub ──webhook──► tunnel ──► Jenkins ──► test ──► build ──► Docker Hub ──► Ansible ──► Kubernetes ──► smoke test
```

## Files

| File | Purpose |
|---|---|
| `Jenkinsfile` | The pipeline |
| `ci/in-go.sh`, `ci/in-node.sh` | Run the Go tests / client build inside toolchain containers |
| `scripts/images.sh` | Builds and pushes the three images (used by both Jenkins and you) |
| `jenkins/docker-compose.yml` | Cloudflare tunnel that gives GitHub a public URL for the webhook |

Jenkins is the system service already installed on this machine, at **http://localhost:8081**. Its `jenkins` user is in the `docker` group, so the images it builds and the containers it deploys use this machine's Docker engine. Needed plugins (all already installed): Pipeline, Git, GitHub, Credentials Binding, Pipeline Stage View, Timestamper, Workspace Cleanup.

## One-time setup

### 1. Secrets (Vault)

The Docker Hub token and the minikube kubeconfig are kept in HashiCorp Vault, not in Jenkins. Set Vault up first: see [vault.md](vault.md) (`scripts/install-vault.sh`, then `ansible-playbook vault.yml`). Then add the one credential Jenkins needs, the AppRole login for Vault, from `~/.vault-jenkins-approle`:

In Jenkins (http://localhost:8081): **Manage Jenkins → Credentials → System → Global credentials → Add Credentials**
- Kind: *Username with password*
- Username: the `role_id`
- Password: the `secret_id`
- ID: `vault-approle` (must match `VAULT_APPROLE_CREDENTIALS` in the Jenkinsfile)

### 2. Pipeline job

**New Item → name `DistributedObjStorage` → Pipeline → OK**, then:

- **Triggers**: tick **GitHub hook trigger for GITScm polling**
- **Pipeline → Definition**: *Pipeline script from SCM*
  - SCM: Git
  - Repository URL: `https://github.com/generator45/DistributedObjStorage.git` (public, so no credentials)
  - Branch: `*/main`
  - Script Path: `Jenkinsfile`
- **Save**, then **Build Now** once. The first run also registers the trigger from the Jenkinsfile.

### 3. Kubernetes access for the deploy

The Deploy stage gets a kubeconfig for minikube from Vault (`secret/cicd/minikube`, stored by `vault.yml` from `~/jenkins-minikube.kubeconfig`). Create that file once:

```sh
(umask 077; kubectl config view --flatten --minify --context minikube > ~/jenkins-minikube.kubeconfig)
```

kubectl on this machine is a snap. If the Deploy stage fails with an error about home directories outside `/home` (Jenkins' home is `/var/lib/jenkins`), run once: `sudo snap set system homedirs=/var/lib`.

### 4. GitHub webhook

GitHub needs a public URL to reach Jenkins. Start the tunnel and read its URL:

```sh
cd jenkins
docker compose up -d
docker compose logs tunnel | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com'
```

On GitHub (repo **Settings → Webhooks → Add webhook**):

- Payload URL: `https://<tunnel-url>/github-webhook/` (keep the trailing slash)
- Content type: `application/json`
- Events: *Just the push event*

GitHub sends a ping. It should show a green tick under **Recent Deliveries**.

The quick-tunnel URL changes whenever the tunnel container restarts. When that happens, edit the webhook's Payload URL. The tunnel makes the Jenkins login page reachable from the internet, so make sure Jenkins has a strong admin password, and stop the tunnel (`cd jenkins && docker compose down`) when you're not demoing.

## Demo

1. Change something visible, e.g. the title in `client/index.html`.
2. `git commit -am "..." && git push`
3. Jenkins starts a build within seconds (Stage View shows each stage).
4. When it's green, refresh the GUI at http://192.168.49.2:30080 (`minikube ip`, port 30080). The change is there, and Docker Hub has a new `<sha>` tag. The GUI's pods were replaced one by one, so the page never went down.

## Troubleshooting

- **`permission denied ... docker.sock`**: the `jenkins` user isn't in the `docker` group. Run `sudo usermod -aG docker jenkins && sudo systemctl restart jenkins`.
- **Secrets from Vault fails**: Vault is sealed (after a reboot). Run `cd ansible && ansible-playbook vault.yml`.
- **Push stage: `unauthorized`**: the Docker Hub token in Vault is wrong or lacks write access. Rotate it: re-run `vault.yml` and paste a new token.
- **Webhook shows an error / no build**: the tunnel URL changed, or the trailing `/github-webhook/` is missing.
- **Ports**: Jenkins 8081, controller 8080, GUI 3000, workers 18081–18099.
