# Shared by demo-up.sh and demo-preflight.sh (sourced, not run).
#
# tunnel_url:  the newest quick-tunnel URL in the tunnel container's log.
# tunnel_ok:   does that URL reach Jenkins from the internet? The name is
#              resolved through Google's public DNS and passed to curl, so a
#              stale "no such name" in this machine's DNS cache (common right
#              after a new tunnel starts) can't give a wrong answer.
tunnel_url() {
  docker logs jenkins-tunnel 2>&1 | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | tail -1 || true
}
tunnel_ok() {
  local url=$1 host ip
  [[ -n "$url" ]] || return 1
  host=${url#https://}
  ip=$(curl -s -m 8 -H 'accept: application/dns-json' "https://dns.google/resolve?name=$host&type=A" 2>/dev/null \
       | python3 -c 'import sys,json;a=[x["data"] for x in json.load(sys.stdin).get("Answer",[]) if x.get("type")==1];print(a[0] if a else "")' 2>/dev/null)
  [[ -n "$ip" ]] && curl -sf -m 10 -o /dev/null --resolve "$host:443:$ip" "$url/login"
}
