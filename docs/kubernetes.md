# Kubernetes deployment

The stack runs on the local **minikube** cluster (Docker driver), namespace `dos`. The manifests are in [k8s/](../k8s/) and are applied with Kustomize, which is built into kubectl.

| Component | Kind | Replicas | Storage | Update strategy |
|---|---|---|---|---|
| controller | Deployment + ClusterIP Service `controller:8080` | 1 | PVC `controller-data` (1 Gi), SQLite metadata | `Recreate` (SQLite on a ReadWriteOnce volume, so one writer) |
| worker | StatefulSet + headless Service `worker` | 4 | one PVC per pod: `data-worker-0..3` (2 Gi each) | `RollingUpdate`, one pod at a time, `minReadySeconds: 15` |
| client (GUI, nginx) | Deployment + NodePort Service `30080` | 2 | none | `RollingUpdate`, `maxUnavailable: 0` |

Why these choices:

- **Workers are a StatefulSet** so each worker keeps its own volume across restarts and reschedules. A restarted worker re-registers with the controller (with a new ID and pod IP), reports the chunks on its volume, and the controller re-attaches them to it. Compose instead shares one volume, with a `slot-<n>` directory per worker; in Kubernetes each pod gets its own volume (`DATA_DIR`).
- **Zero-downtime updates.** Every chunk has 2 copies on different workers. Workers are replaced one at a time, and each new pod must stay ready for 15 s, long enough to register, before the next one goes. So at most one copy of any chunk is unreachable, and downloads read the other copy. The GUI keeps 2 replicas and only removes an old pod after a new one is ready. Tested with continuous downloads and page loads during `kubectl rollout restart` of all workers and the GUI: 155 requests, 0 failures.
- **The controller is the one component that restarts with a short gap** (a few seconds), because its SQLite database can only have one writer. Making it highly available would need a replicated metadata store; that's out of scope.
- Every container has readiness and liveness probes on `/healthz` (the GUI on `/`) and CPU/memory requests. The requests are also what HPA scales on.

## Commands

```sh
minikube start                       # the cluster already exists; this just starts it
kubectl apply -k k8s/                # create/update everything
kubectl -n dos get pods,pvc,svc
kubectl -n dos rollout status sts/worker

minikube ip                          # GUI at http://<ip>:30080 (e.g. http://192.168.49.2:30080)
curl http://$(minikube ip):30080/healthz

# Deploy a specific build (what CI does): change the tag of each image.
kubectl -n dos set image deploy/controller controller=jayeshpandit/dos-controller:<tag>
kubectl -n dos set image sts/worker worker=jayeshpandit/dos-worker:<tag>
kubectl -n dos set image deploy/client client=jayeshpandit/dos-client:<tag>

# Rolling restart / zero-downtime demo, while downloading in another terminal
kubectl -n dos rollout restart sts/worker deploy/client

kubectl -n dos logs deploy/controller -f
kubectl delete namespace dos         # remove everything, including the volumes
```

The tags in `k8s/kustomization.yaml` are the baseline. The Jenkins deploy stage sets the tag of the build it just pushed.

## Scaling workers

```sh
kubectl -n dos scale sts/worker --replicas=6
```

New workers register on their own and take new chunks. Scaling down removes the highest-numbered workers. The controller declares them dead after 30 s, and the recovery job re-creates their copies on the remaining workers. Their volumes stay (`data-worker-N`), so a later scale-up brings that data back.
