# DevOps for a Distributed Object Store

**CSE 816: Software Production Engineering, final project**

**Jayesh Pandit** (IMT2023111) · **Sahas Sangal** (IMT2023556)

Repository: https://github.com/generator45/DistributedObjStorage · Images: https://hub.docker.com/u/jayeshpandit

## 1. Overview

The application is a **distributed object store**, a small cloud storage system in the style of S3/HDFS:

- A **controller** splits uploaded files into 1 MiB chunks and stores every chunk on **two different storage workers**. It keeps the metadata in SQLite and serves the API.
- **Workers** store the chunks on disk and send heartbeats to the controller.
- A **recovery job** detects dead workers and corrupted copies and re-creates the lost copies from the surviving ones.
- A **React GUI** (served by nginx) uploads, downloads and browses objects, and shows a live cluster dashboard.

The internals are described in [Report.md](Report.md). This report covers the DevOps framework built around the application: every `git push` is automatically tested, packaged, published, deployed to Kubernetes without downtime, verified, and observed. The domain (distributed storage, the basis of Big Data platforms) is what the guidelines call a domain-specific project rather than a generic web app. It also makes the DevOps work harder: the deployment has to keep two copies of every chunk available while pods are replaced or scaled.

## 2. Architecture

```
 developer ── git push ──► GitHub ── webhook ──► Cloudflare tunnel ──► Jenkins (localhost:8081)
                                                                         │
     ┌───────────────────────────────────────────────────────────────────┘
     │  Jenkinsfile
     │   1 Checkout (tag = short git SHA)
     │   2 Test ── controller │ worker │ client   (parallel, in golang/node containers)
     │   3 Build images (controller, worker, client)
     │   4 Secrets from Vault ◄──── AppRole login ────►  HashiCorp Vault (127.0.0.1:8200)
     │   5 Push to Docker Hub ───────────────────────►  docker.io/jayeshpandit/dos-*:<sha>
     │   6 Deploy (Ansible) ── roles: preflight → k8s_app → smoke_test
     ▼
 minikube (Kubernetes 1.37)                                     ELK (Docker, on the host)
 ┌───────────────────────────────────────────────┐              ┌──────────────────────────┐
 │ ns dos                                        │              │ Logstash :5044           │
 │  client  Deployment 2–5 (HPA)  NodePort 30080 │              │   parse JSON, routes     │
 │  controller  Deployment 1  + PVC (SQLite)     │              │ Elasticsearch :9200      │
 │  worker  StatefulSet 3–8 (HPA), PVC per pod   │              │ Kibana :5601 (dashboard) │
 │ ns logging                                    │   beats      └──────────────────────────┘
 │  filebeat DaemonSet ─── pod logs ─────────────┼─────────────►        ▲
 └───────────────────────────────────────────────┘                       │
        ▲ browser: http://<minikube ip>:30080                operator: Kibana dashboard
```

## 3. Tools

| Requirement | Tool | Where |
|---|---|---|
| Version control | Git, GitHub | this repository |
| CI/CD | Jenkins (declarative pipeline), GitHub webhook ("GitHub hook trigger for GITScm polling") | [Jenkinsfile](../Jenkinsfile), [ci-jenkins.md](ci-jenkins.md) |
| Containerization | Docker (multi-stage builds), Docker Compose | `controller/Dockerfile`, `worker/Dockerfile`, `client/Dockerfile`, [docker-compose.yml](../docker-compose.yml) |
| Registry | Docker Hub | [scripts/images.sh](../scripts/images.sh) |
| Configuration management | Ansible, 3 playbooks built from 7 roles | [ansible/](../ansible/), [ansible.md](ansible.md) |
| Orchestration and scaling | Kubernetes (minikube), Kustomize, HPA | [k8s/](../k8s/), [kubernetes.md](kubernetes.md) |
| Monitoring and logging | Filebeat, Logstash, Elasticsearch, Kibana 9.5.7 | [elk/](../elk/), [k8s/logging/](../k8s/logging/), [elk.md](elk.md) |
| Secrets | HashiCorp Vault 2.2.2 (KV v2, AppRole, policies) | [vault/](../vault/), [ci/vault.sh](../ci/vault.sh), [vault.md](vault.md) |

### Containers

All three images are **multi-stage builds**. The Go services are compiled with `CGO_ENABLED=0` into static binaries on an Alpine base of about 8 MB. The GUI is built with Node, then served by `nginx:alpine`. The Go images run as a non-root `app` user, and every image has a `HEALTHCHECK`.

The nginx config proxies `/api`, `/dashboard` and `/healthz` to the controller, so the browser sees a single origin. It resolves the controller's address **per request**, not once at startup. That way the GUI starts before cluster DNS is ready, and it follows a recreated controller to its new IP. `index.html` is served with `Cache-Control: no-cache` and the hashed assets as immutable, so **a refresh after a deploy always loads the new version.**

Images are tagged with the **short git SHA** plus `latest`, so every deployment maps to exactly one commit.

## 4. CI/CD pipeline

Trigger: a push to `main` → GitHub webhook → Jenkins. Jenkins runs on a laptop, so a Cloudflare quick tunnel gives GitHub an HTTPS URL for it.

| # | Stage | What happens | Typical time |
|---|---|---|---|
| 1 | Checkout | `IMAGE_TAG` = short SHA; build name `#N <sha>` | 1 s |
| 2 | Test (parallel) | controller and worker: `go vet` + `go test -race`; client: `npm ci && npm run build` (TypeScript check). Each runs in a throwaway `golang` / `node` container ([ci/in-go.sh](../ci/in-go.sh), [ci/in-node.sh](../ci/in-node.sh)), so the Jenkins host needs only Docker. Go and npm caches persist between builds. | 5–6 s |
| 3 | Build images | `scripts/images.sh build`, using Docker layer caching | 4–8 s |
| 4 | Secrets from Vault | AppRole login → 20-minute read-only token; fetch the kubeconfig | <1 s |
| 5 | Push to Docker Hub | Docker Hub login with the token from Vault; push `<sha>` and `latest` | ~30 s |
| 6 | Deploy (Ansible) | `ansible-playbook deploy.yml -e image_tag=<sha>`; see §5 | ~70 s |
| post | always | revoke the Vault token, wipe the workspace | |

A full run takes about **2 minutes** from push to verified deployment. The pipeline uses `disableConcurrentBuilds`, a 30-minute timeout, timestamps, and keeps the last 20 builds. **Build with Parameters** offers `DEPLOY_TARGET` = `k8s` (default) or `compose`.

Every build uses its own `DOCKER_CONFIG` in the workspace. Image pulls are therefore anonymous and can't be broken by a stale login on the Jenkins host, which happened in build #1. The registry token also never outlives the build.

## 5. Deployment: Kubernetes and Ansible

### Kubernetes design ([k8s/](../k8s/))

| Component | Kind | Why |
|---|---|---|
| controller | Deployment, 1 replica, PVC, `Recreate` | SQLite on a ReadWriteOnce volume means one writer |
| worker | **StatefulSet**, one PVC per pod (`data-worker-N`), headless Service | A restarted worker keeps its chunks; it re-registers and the controller re-attaches them |
| client | Deployment, `RollingUpdate` with `maxUnavailable: 0`, NodePort 30080 | Stateless; a new pod must be ready before an old one goes |

Every container has readiness and liveness probes and CPU/memory requests and limits.

**Zero-downtime updates (live patching).** Workers roll one at a time with `minReadySeconds: 15`, so each new worker registers before the next one is replaced. Because every chunk has 2 copies, one is always reachable.

Measured with continuous downloads and page loads during a rolling restart of all workers and the GUI:
- **Without** `minReadySeconds`: 2 failures in 182 requests. The next worker was replaced before the previous one had re-registered.
- **With** it: **0 failures in 155 requests.**

**Horizontal Pod Autoscaling** ([k8s/hpa.yaml](../k8s/hpa.yaml)): workers scale 3–8 at 60% CPU, and the GUI 2–5 at 70%. Worker scale-down is limited to **one pod every 90 s**, after a 120 s stabilization window. A removed worker is declared dead after 30 s, and recovery re-creates its copies before the next one goes.

Measured with [scripts/k8s-load.sh](../scripts/k8s-load.sh) (16 download loops):
- Workers scaled **3 → 8** and the GUI **2 → 5** within about 2.5 minutes.
- After the load stopped, workers went back 8 → 3 one at a time over about 8 minutes. A reference object downloaded byte-for-byte every 30 s throughout.

### Ansible ([ansible/](../ansible/))

| Playbook | When | Roles |
|---|---|---|
| `deploy.yml` | every build (Jenkins) | `preflight` → `k8s_app` (or `compose_app`) → `smoke_test` |
| `logging.yml` | once | `preflight` → `elk` → `log_shipping` |
| `vault.yml` | once, and after each reboot (unseal) | `vault_config` |

What the roles do:
- **`k8s_app`** writes a Kustomize overlay that pins all images to the build's tag. It then applies it, waits for every rollout, and asserts that all three components run that tag.
- **`smoke_test`** goes through the GUI, like a browser: health, the GUI page, then upload, download, compare and delete a test object. Any failure fails the build.

The roles use only Ansible built-in modules (`command`, `template`, `uri`, `assert`), and all are idempotent: re-running `logging.yml` reports `changed=0`. **Rollback** is deploying an older tag.

## 6. Monitoring and logging (ELK)

**Filebeat** runs as a DaemonSet with Kubernetes **autodiscover**. It starts an input for each container in namespace `dos` once the pod is known, so every line carries pod metadata. It ships to **Logstash**, which:
- parses the Go services' JSON logs (`log/slog`) into `app.*` fields
- drops probe and `/healthz` noise (about 90% of all lines)
- adds `component` (controller / worker / client)
- turns `/api/v1/objects/<id>` into the route `/api/v1/objects/{id}`, and adds `status_class`

**Elasticsearch** stores daily `dos-logs-*` indices, with an index template that makes fields aggregatable.

The **Kibana dashboard** is generated as code ([elk/kibana/build_dashboard.py](../elk/kibana/build_dashboard.py)) and imported by Ansible. It shows:
- API requests, 5xx count, ERROR count, and average latency
- log lines by component over time
- requests by status
- cluster events: worker registered, declared dead, recovery restored a copy, orphan cleanup
- log levels
- a per-route table with count, average and p95 latency, and bytes
- a list of warnings and errors

A worker failure is visible on the dashboard within one refresh: the "declared dead" event, then recovery, then the new pod registering.

ELK runs in Docker next to minikube, because the minikube VM (4 GB) can't hold it alongside the app. Each ELK container has a hard memory limit (3.9 GB in total, about 2.5 GB used), and ELK is started for demos by `scripts/demo-up.sh`, not at boot.

## 7. Secrets management (Vault)

Vault is installed from HashiCorp's apt repository and runs as a systemd service on `127.0.0.1:8200`. It holds the **Docker Hub token** and the **minikube kubeconfig** under `secret/cicd/*`. Jenkins holds only an **AppRole** credential (role_id / secret_id). Each build:

1. Logs in and gets a token with the `jenkins-cicd` policy: **read-only on `secret/cicd/*`**, valid for **20 minutes**. Writing secrets or reading Vault's admin area is denied (verified).
2. Pipes the Docker Hub token straight into `docker login --password-stdin`, and writes the kubeconfig to a 0600 file.
3. Revokes the token at the end, and the workspace, including the fetched secrets, is deleted.

No secret appears in the repository or the build logs. Rotating the Docker Hub token is one `vault kv put`. The whole Vault setup (init, unseal, KV engine, policy, AppRole, storing the secrets, checking the AppRole) is the `vault_config` Ansible role.

## 8. Security notes and production differences

This is a single-machine setup for demonstration. The following are deliberate simplifications, each with the production alternative:

| Here | Why it's acceptable here | In production |
|---|---|---|
| Vault without TLS, on 127.0.0.1 | traffic never leaves the machine | TLS listener, CA-signed certificates |
| Vault: 1 unseal key, file storage, root token kept in `~/.vault-init.json` | single user | Shamir 3-of-5 or cloud auto-unseal, Raft storage, root token revoked after setup |
| Elasticsearch/Kibana security off | they listen only on localhost; Logstash only on the minikube network | xpack security with TLS and users, API keys for Logstash |
| Cloudflare quick tunnel (random URL, may expire) | free, no account, no router ports | named tunnel or a static ngrok domain, or a reachable CI server |
| Jenkins in the `docker` group (root-equivalent on the host) | common in labs | dedicated build agents, rootless Docker or Kaniko |
| Single controller (SQLite) | the application's design | replicated metadata store (etcd or Postgres) |
| No log retention policy | short demo | ILM policy deleting indices after N days |

## 9. Problems solved along the way

Real issues found while building the pipeline, and how each was fixed:

1. **A stale Docker Hub login on the Jenkins host made public image pulls fail with 401.** Fix: a separate Docker config for each build.
2. **nginx looked up the controller's address once at startup.** The GUI pods crashed while cluster DNS was starting, and nginx would have kept a stale IP after the controller was recreated. Fix: resolve per request with the container's own resolver, and use the full service name in Kubernetes.
3. **Rolling updates briefly lost both copies of a chunk** (2 of 182 requests failed). Kubernetes replaced the next worker before the previous one had re-registered. Fix: `minReadySeconds: 15` on the StatefulSet. Result: 0 of 155.
4. **Autoscaling down could remove both copies of a chunk.** Fix: scale down by one pod every 90 s, longer than failure detection plus recovery.
5. **Filebeat's startup backlog arrived without pod metadata.** Fix: autodiscover, which starts reading only for pods already known.
6. **Kibana 9.5 rejected generated saved objects.** Fix: stamp the current migration versions and use the per-tab format for Discover sessions.
7. **Removing `replicas` from the manifests for the HPA would have reset the running workers to 1.** Fix: update the last-applied annotation first, then apply.
8. **kubectl 1.35 against a 1.37 cluster** was outside Kubernetes' supported version range. Updated to 1.36.

## 10. Evaluation checklist

| Requirement | Done | Evidence |
|---|---|---|
| Push triggers Jenkins (webhook) | ✅ | Builds since #6 start on push (Stage View: "1 commit") |
| Jenkins builds and runs tests | ✅ | Test stage: Go race tests and client build |
| Images pushed to Docker Hub | ✅ | `jayeshpandit/dos-{controller,worker,client}:<sha>` |
| Deployed to a target system | ✅ | Ansible → Kubernetes, verified by the smoke test |
| Changes visible on refresh | ✅ | no-cache `index.html`; demo step 5 |
| Logs in ELK with a Kibana dashboard | ✅ | §6 |
| Vault | ✅ | §7 |
| Ansible roles | ✅ | 7 roles, 3 playbooks |
| Kubernetes HPA | ✅ | §5, measured 3→8 / 2→5 |
| Live patching without downtime | ✅ | rolling updates, 0/155 failures |
| Domain-specific | ✅ | distributed storage system |

## 11. Reproducing the setup

On a machine with Docker, Jenkins, minikube, kubectl and Ansible:

```sh
minikube start && minikube addons enable metrics-server
scripts/install-vault.sh && (cd ansible && ansible-playbook vault.yml)   # secrets
(cd ansible && ansible-playbook logging.yml)                             # ELK + Filebeat
(cd jenkins && docker compose up -d)                                     # webhook tunnel
# Jenkins: Pipeline job from SCM (Jenkinsfile), credential "vault-approle",
#          GitHub webhook → <tunnel URL>/github-webhook/   (see ci-jenkins.md)
git push                                                                 # first deploy
scripts/demo-preflight.sh                                                # everything ✓
```

The live demo is in [DEMO.md](DEMO.md).
