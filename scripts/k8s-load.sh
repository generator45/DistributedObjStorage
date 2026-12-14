#!/usr/bin/env bash
# Generate download load inside the cluster to demo the HPA.
#
#   scripts/k8s-load.sh start [parallel=8]   # upload a 20 MiB object, then download it in a loop
#   scripts/k8s-load.sh stop
#   kubectl -n dos get hpa -w                # watch it scale (in another terminal)
set -euo pipefail
ns=dos
case "${1:-start}" in
  start)
    par=${2:-8}
    kubectl -n "$ns" delete pod loadgen --ignore-not-found >/dev/null
    kubectl -n "$ns" run loadgen --image=curlimages/curl --restart=Never --command -- sh -c "
      head -c 20971520 /dev/urandom > /tmp/f
      id=\$(curl -s -F file=@/tmp/f http://client/api/v1/objects | grep -o '\"object_id\":\"[a-f0-9]*\"' | cut -d'\"' -f4)
      echo \"object \$id; $par parallel download loops\"
      for i in \$(seq $par); do
        (while true; do curl -s -o /dev/null http://client/api/v1/objects/\$id; done) &
      done
      wait"
    echo "load started ($par loops); stop with: $0 stop"
    ;;
  stop)
    kubectl -n "$ns" delete pod loadgen --ignore-not-found --now
    ;;
  *) echo "usage: $0 start [parallel] | stop" >&2; exit 2 ;;
esac
