# CI/CD with Jenkins

Every `git push` to GitHub triggers Jenkins through a webhook. The pipeline ([Jenkinsfile](../Jenkinsfile)) then:

1. **Checkout** the pushed commit. The image tag is the short git SHA.
2. **Test**, in parallel: `go vet` + `go test -race` for the controller and the worker, `npm ci && npm run build` for the client. Each runs in a throwaway `golang` / `node` container (`ci/in-go.sh`, `ci/in-node.sh`), so the Jenkins machine needs only Docker.
3. **Build images**: `scripts/images.sh build` → `jayeshpandit/dos-{controller,worker,client}:<sha>` and `:latest`.
4. **Push to Docker Hub**: logs in with the `dockerhub` Jenkins credential, then pushes both tags.
5. **Deploy**: `docker compose pull && docker compose up -d` on this host, using the pushed images. (Interim target; Ansible + Kubernetes replace it in later steps.)
6. **Smoke test**: waits until `/healthz` answers through the client's nginx.

```
git push ──► GitHub ──webhook──► tunnel ──► Jenkins ──► test ──► build ──► Docker Hub ──► deploy ──► smoke test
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

### 1. Docker Hub credential

1. On Docker Hub: **Account settings → Personal access tokens → Generate** (Read & Write).
2. In Jenkins (http://localhost:8081): **Manage Jenkins → Credentials → System → Global credentials → Add Credentials**
   - Kind: *Username with password*
   - Username: `jayeshpandit`
   - Password: the access token
   - ID: `dockerhub` (must match `DOCKERHUB_CREDENTIALS` in the Jenkinsfile)

### 2. Pipeline job

**New Item → name `DistributedObjStorage` → Pipeline → OK**, then:

- **Triggers**: tick **GitHub hook trigger for GITScm polling**
- **Pipeline → Definition**: *Pipeline script from SCM*
  - SCM: Git
  - Repository URL: `https://github.com/generator45/DistributedObjStorage.git` (public, so no credentials)
  - Branch: `*/main`
  - Script Path: `Jenkinsfile`
- **Save**, then **Build Now** once. The first run also registers the trigger from the Jenkinsfile.

### 3. GitHub webhook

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
4. When it's green, refresh http://localhost:3000. The change is there, and Docker Hub has a new `<sha>` tag.

## Troubleshooting

- **`permission denied ... docker.sock`**: the `jenkins` user isn't in the `docker` group. Run `sudo usermod -aG docker jenkins && sudo systemctl restart jenkins`.
- **Push stage: `unauthorized`**: the `dockerhub` credential is wrong, or the token lacks write access.
- **Webhook shows an error / no build**: the tunnel URL changed, or the trailing `/github-webhook/` is missing.
- **Ports**: Jenkins 8081, controller 8080, GUI 3000, workers 18081–18099.
