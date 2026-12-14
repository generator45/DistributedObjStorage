#!/usr/bin/env bash
# Build, and optionally push, the three images to Docker Hub.
#
#   scripts/images.sh build            # build <user>/dos-{controller,worker,client}:<tag>
#   scripts/images.sh push             # build, then push <tag> and :latest
#   SKIP_BUILD=1 scripts/images.sh push   # push images already built
#
# DOCKERHUB_USER (required for push) and IMAGE_TAG (default: short git SHA)
# come from the environment or, when not set there, from .env. Log in first with `docker login`; in CI
# the pipeline does the login with stored credentials.
set -euo pipefail

cd "$(dirname "$0")/.."
# .env only fills in what the environment (e.g. CI) has not already set.
env_user=${DOCKERHUB_USER:-} env_tag=${IMAGE_TAG:-}
if [[ -f .env ]]; then set -a; source .env; set +a; fi
DOCKERHUB_USER=${env_user:-${DOCKERHUB_USER:-}}
IMAGE_TAG=${env_tag:-${IMAGE_TAG:-}}

cmd=${1:-build}
user=${DOCKERHUB_USER:-local}
tag=${IMAGE_TAG:-}
if [[ -z "$tag" || "$tag" == latest ]]; then
  tag=$(git rev-parse --short HEAD 2>/dev/null || echo dev)
fi

if [[ "$cmd" == push && "$user" == local ]]; then
  echo "DOCKERHUB_USER is not set; set it in .env or the environment" >&2
  exit 1
fi

# name  context  dockerfile
images=(
  "dos-controller . controller/Dockerfile"
  "dos-worker . worker/Dockerfile"
  "dos-client client client/Dockerfile"
)

if [[ "${SKIP_BUILD:-}" != 1 ]]; then
  for spec in "${images[@]}"; do
    read -r name ctx file <<<"$spec"
    repo="$user/$name"
    echo "==> building $repo:$tag"
    docker build -f "$file" -t "$repo:$tag" -t "$repo:latest" "$ctx"
  done
fi

case "$cmd" in
  build) ;;
  push)
    for spec in "${images[@]}"; do
      read -r name _ <<<"$spec"
      repo="$user/$name"
      echo "==> pushing $repo:$tag and :latest"
      docker push "$repo:$tag"
      docker push "$repo:latest"
    done
    ;;
  *) echo "usage: $0 [build|push]" >&2; exit 2 ;;
esac

echo "done: $user/dos-{controller,worker,client}:$tag"
