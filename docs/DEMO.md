# Live demo script (~15 minutes)

A walk-through that shows every evaluation point live: a git push triggers Jenkins, which tests, builds, pushes to Docker Hub and deploys with zero downtime, and the change appears on refresh. Logs reach ELK, plus Vault, Ansible roles, HPA, and failure recovery.

Keep five windows open:

| Window | What |
|---|---|
| Browser tab 1 | GUI: http://192.168.49.2:30080 (`minikube ip`, port 30080) |
| Browser tab 2 | Jenkins: http://localhost:8081/job/DistributedObjStorage/ |
| Browser tab 3 | Kibana: http://localhost:5601/app/dashboards#/view/dos-dashboard |
| Browser tab 4 | Docker Hub: https://hub.docker.com/r/jayeshpandit/dos-client/tags |
| Terminal | in the repo root, plus a second terminal for `watch` commands |

## 0. Before the demo (about 5 min before)

After a reboot, minikube is stopped, Vault is sealed, ELK is off (on purpose, to save memory), and the webhook tunnel has a new URL. One command fixes all of it:

```sh
scripts/demo-up.sh
```

It does the following, in a memory-safe order:
1. Starts minikube and waits for the app's pods.
2. Unseals Vault.
3. Starts ELK and Filebeat.
4. Starts the tunnel and prints the webhook URL. If it says **NEW tunnel URL**, paste it into GitHub → Settings → Webhooks → Payload URL.
   To see the current URL and whether it works at any time: `scripts/webhook-url.sh`.
   If the free tunnel is down or the URL is stale, pushes **still build**: Jenkins also polls GitHub every minute. The webhook only makes the build start instantly instead of within about a minute.
5. Runs `scripts/demo-preflight.sh`. Everything must show ✓.

It stops before starting minikube or ELK if the machine doesn't have enough free memory. If that happens, close browser tabs or other apps and run it again.

Also upload one file in the GUI, so there's an object to show.

**Memory.** Everything has a hard limit, so the demo can't use up the machine's RAM:
- minikube: 4 GB cap. All app pods, the load test and autoscaling happen inside it.
- ELK: 3.9 GB cap.
- In practice about 1.7 GB + 2.5 GB; measured: 7.6 GB still free with everything up.

Close tabs you don't need, since the browser is the other big user.

**After the demo:** `scripts/demo-down.sh` stops minikube, ELK and the tunnel, freeing about 5–6 GB. No data is lost.

## 1. The system (1 min)

> "A distributed object store: a controller and storage workers. Files are split into 1 MiB chunks; each chunk is stored on 2 different workers. If a worker dies, a recovery job re-creates the lost copies. It's written in Go, with a React GUI."

Show the GUI. Upload a file and download it. Open the Dashboard tab with the live workers.

> "The DevOps part automates its whole lifecycle."

Show the architecture diagram in [DevOps-Report.md](DevOps-Report.md#2-architecture).

## 2. Push a change (1 min)

```sh
sed -i 's|<span>Distributed Object Store</span>|<span>Distributed Object Store v2</span>|' client/src/App.tsx
git commit -am "Demo: new title" && git push
```

> "That's all I do. The push goes to GitHub, and GitHub's webhook notifies Jenkins."

## 3. The pipeline runs by itself (2–3 min)

Switch to Jenkins. A new build has started (Stage View shows "1 commit"). Walk through the stages as they turn green:

| Stage | Say |
|---|---|
| Checkout | "The image tag is the git commit ID, so every build is traceable." |
| Test (controller / worker / client in parallel) | "Go unit tests with the race detector, plus the React type-check and build. They run in throwaway golang/node containers, so Jenkins needs nothing but Docker." |
| Build images | "Three images: controller, worker, and the GUI (nginx)." |
| Secrets from Vault | "Jenkins holds no Docker Hub password. It logs in to Vault with an AppRole and gets a 20-minute, read-only token." |
| Push to Docker Hub | Show tab 4: the new tag appears. |
| Deploy (Ansible) | "Ansible roles apply the Kubernetes manifests with the new tag, wait for each rollout, then smoke-test: upload, download, compare." |

## 4. Zero-downtime rollout (during the Deploy stage)

In the second terminal:

```sh
kubectl -n dos get pods -w
```

> "Workers are replaced one at a time, with a 15-second pause each, so the second copy of every chunk is always online. The GUI has 2 replicas and keeps an old pod until its new one is ready."

Meanwhile, keep refreshing the GUI and downloading the file: it keeps working.

## 5. The change is live (30 s)

When the build is green, refresh the GUI. The header says **"Distributed Object Store v2"**.

> "Push to live in about 2 minutes, no manual step, no downtime."

Optionally show the end of the Jenkins console: `Build <sha> is live at … (health, GUI, upload/download/delete OK)`.

## 6. Logs in ELK (2 min)

Open the Kibana dashboard (tab 3), last 15 minutes:

- **Log lines by component:** controller, workers and GUI.
- **Cluster events:** the rollout just now shows as "worker registered" / "worker ready" events from the new pods.
- **Requests by route:** upload and download timings, chunk PUT/GET latency, bytes.
- **Warnings and errors:** individual lines with their pod name.

> "Filebeat runs on the cluster node and ships every pod's logs. Logstash parses the JSON logs, drops health-probe noise and groups requests by route. Elasticsearch stores them and Kibana visualises them."

In **Discover**, search for `app.object_id : "<id of the uploaded file>"` to show everything that happened to one object.

## 7. Failure and self-healing (2 min)

```sh
kubectl -n dos delete pod worker-1
```

- The GUI keeps working, and the download still succeeds from the other copy.
- Kubernetes restarts the pod (StatefulSet, same volume).
- After about 30 s, Kibana shows **"worker missed its heartbeats; declared dead"**, then the new pod registering. The dashboard refreshes every 30 s.

## 8. Autoscaling (2–3 min)

Terminal 2: `kubectl -n dos get hpa -w`

```sh
scripts/k8s-load.sh start 16
```

Within about 2 minutes, the workers scale 3 → up to 8 and the GUI 2 → up to 5.

> "The HPA scales on CPU. Scaling down is deliberately slow, one worker every 90 s, so the recovery job can re-create a removed worker's copies before the next one goes."

```sh
scripts/k8s-load.sh stop
```

(Scale-down takes about 8 minutes; no need to wait for it.)

## 9. Vault and Ansible (1–2 min)

Open the **Vault UI**, http://127.0.0.1:8200/ui. Log in with the root token from `~/.vault-init.json`; don't show the token on screen. Show:
- the secrets `secret/cicd/dockerhub` and `secret/cicd/minikube`
- the policy `jenkins-cicd`: read-only on `secret/cicd/*`
- the AppRole `jenkins`

> "Rotating the Docker Hub token is one `vault kv put`; Jenkins doesn't change."

Then show the Ansible roles:

```sh
tree ansible -L 3
```

> "Three playbooks built from seven roles: `deploy.yml` runs on every build, `logging.yml` and `vault.yml` set up the infrastructure once. Each role does one job."

## 10. Wrap-up (30 s)

> "Every push goes from git to a tested, versioned, zero-downtime deployment on Kubernetes, with secrets from Vault, logs in ELK, autoscaling with an HPA, and modular Ansible roles."

### After the demo

Revert the title so the repo is clean:

```sh
git revert --no-edit HEAD && git push
```

That push is itself another automatic deploy.

## Likely questions

| Question | Answer |
|---|---|
| Why is the controller a single replica? | Its metadata is in SQLite (one writer). Scaling it needs a replicated store (e.g. etcd or Postgres); see Report §8. It restarts in a few seconds, and only control traffic is affected. |
| Why don't new workers get load immediately? | New workers take new uploads; existing chunks aren't rebalanced yet (a planned phase). |
| Why is ELK outside Kubernetes? | It needs 3–4 GB; the minikube VM has 4 GB, mostly used by the app. Filebeat inside the cluster ships to it. |
| How does Jenkins reach Kubernetes? | With a kubeconfig stored in Vault, fetched per build, deleted afterwards. |
| What if a deploy is broken? | The Ansible smoke test fails the build. Roll back with Build with Parameters, or `ansible-playbook deploy.yml -e image_tag=<previous sha>`. |
| Why a tunnel? | GitHub must reach Jenkins on this laptop for the webhook. A Cloudflare quick tunnel gives a public HTTPS URL without opening router ports. |
| Is security on everywhere? | Not everywhere: this is a single-machine setup. See the security notes in [DevOps-Report.md](DevOps-Report.md#8-security-notes-and-production-differences). |
