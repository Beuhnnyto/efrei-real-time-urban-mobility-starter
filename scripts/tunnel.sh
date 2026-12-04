#!/usr/bin/env bash
# Accès aux interfaces du cluster sans aucun port public : tunnel SSH vers l'API
# Kubernetes du VPS, puis port-forward local des services.
#   VPS=deploy@203.0.113.10 scripts/tunnel.sh
#   -> dashboard http://localhost:8080 · Grafana http://localhost:3000 · Prometheus http://localhost:9090
# Ctrl-C ferme tout.
set -euo pipefail
: "${VPS:?VPS manquant (ex. deploy@203.0.113.10)}"
KUBE_PORT="${KUBE_PORT:-16443}"
CTL="${TMPDIR:-/tmp}/voltaire-tunnel-$$"

ssh -o ExitOnForwardFailure=yes -M -S "$CTL" -fN -L "$KUBE_PORT:127.0.0.1:6443" "$VPS"
kubeconfig=$(mktemp)
cleanup() { kill $(jobs -p) 2>/dev/null || true; ssh -S "$CTL" -O exit "$VPS" 2>/dev/null || true; rm -f "$kubeconfig"; }
trap cleanup EXIT
ssh "$VPS" 'cat ~/.kube/config' | sed "s#127.0.0.1:6443#127.0.0.1:$KUBE_PORT#" > "$kubeconfig"
export KUBECONFIG="$kubeconfig"

kubectl -n voltaire port-forward svc/voltaire-dashboard 8080:80 &
kubectl -n voltaire-monitoring port-forward svc/grafana 3000:3000 &
kubectl -n voltaire-monitoring port-forward svc/prometheus 9090:9090 &
echo "Dashboard http://localhost:8080 · Grafana http://localhost:3000 · Prometheus http://localhost:9090"
echo "kubectl : export KUBECONFIG=$kubeconfig (valable tant que ce script tourne)"
wait
