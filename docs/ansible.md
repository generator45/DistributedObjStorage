# Deployment with Ansible

Jenkins' Deploy stage runs one Ansible playbook, [ansible/deploy.yml](../ansible/deploy.yml). It deploys a given build (image tag) and then proves it works. The playbook is made of roles, so each concern lives in its own folder and can be reused.

```
ansible/
├── ansible.cfg                 inventory, roles path, YAML output
├── inventory.ini               [deploy] localhost (runs where Jenkins runs)
├── group_vars/all.yml          deploy_target, dockerhub_user, image_tag, kubectl
├── deploy.yml                  every build: preflight → k8s_app | compose_app → smoke_test
├── logging.yml                 once: preflight → elk → log_shipping (see elk.md)
├── vault.yml                   once / after reboot: vault_config (see vault.md)
└── roles/
    ├── preflight/              kubectl works and reaches the cluster; metrics-server present
    ├── k8s_app/                pin image tags, kubectl apply -k, wait for rollouts, verify tags
    │   ├── defaults/main.yml   namespace, rollout timeout, NodePort, component list
    │   └── templates/kustomization.yaml.j2   overlay that sets the build's image tags
    ├── compose_app/            alternative target: docker compose pull + up
    ├── smoke_test/             /healthz, GUI page, upload → download → compare → delete
    ├── elk/                    ELK containers, index template, Kibana dashboard import
    ├── log_shipping/           Filebeat DaemonSet, check that logs reach Elasticsearch
    └── vault_config/           init/unseal Vault, KV + policy + AppRole for Jenkins, store CI/CD secrets
```

## What a deploy does

1. **preflight:** checks that `kubectl` runs and can list the cluster's nodes, and warns if metrics-server (needed by the HPAs) is missing.
2. **k8s_app:**
   - Writes `.deploy/k8s/kustomization.yaml`, an overlay on [k8s/](../k8s/) that sets all three images to `image_tag`. The folder is git-ignored.
   - Runs `kubectl apply -k` and waits for each rollout. Workers roll one at a time, and the GUI rolls with zero downtime.
   - Asserts that every component now runs that tag.
3. **smoke_test:** through the GUI's nginx (the same path a browser uses), it:
   - waits for `/healthz`
   - checks that the GUI page is served
   - uploads a small object, downloads it, compares the bytes, and deletes it

   Any failure fails the Jenkins build.

The roles use only Ansible built-in modules (`command`, `template`, `uri`, `assert`), so nothing beyond `ansible` and `kubectl` has to be installed for the `jenkins` user.

## Running it by hand

```sh
cd ansible
ansible-playbook deploy.yml -e image_tag=60b8a17                          # Kubernetes (default)
ansible-playbook deploy.yml -e image_tag=60b8a17 -e deploy_target=compose # Docker Compose on this host
ansible-playbook deploy.yml --syntax-check
```

Rolling back is just deploying an older tag (`-e image_tag=<old sha>`). In Jenkins: **Build with Parameters** offers `DEPLOY_TARGET` (k8s or compose). Builds started by the webhook use `k8s`.

## Jenkins access to the cluster

The `jenkins` user can't read your `~/.kube`, so Jenkins gets its own self-contained kubeconfig (certificates embedded). It's stored in Vault (`secret/cicd/minikube`, see [vault.md](vault.md)), and the pipeline fetches it for each build. Create the file with:

```sh
(umask 077; kubectl config view --flatten --minify --context minikube > ~/jenkins-minikube.kubeconfig)
```

`ansible-playbook vault.yml` stores it in Vault. If minikube is ever deleted and recreated, its certificates change: create the file again and re-run `vault.yml`.
