#!/usr/bin/env bash
# Vérifie l'état du déploiement et l'accessibilité publique.
#   APP_URL=http://<IP_VPS> EXPECTED_BUILD=<tag> scripts/verify.sh
set -euo pipefail
: "${APP_URL:?APP_URL manquant (ex. http://203.0.113.10)}"

echo ">> Workloads"
kubectl -n voltaire get pods,statefulsets,deployments,cronjobs -o wide
echo ">> Services, endpoints et volumes"
kubectl -n voltaire get svc,endpoints,pvc
kubectl -n voltaire-monitoring get pods,svc,pvc

echo ">> Topologie Cassandra"
kubectl -n voltaire exec cassandra-0 -- nodetool status

echo ">> Santé publique (${APP_URL}/api/health)"
for attempt in $(seq 1 20); do
  body=$(curl -fsS --max-time 5 "${APP_URL}/api/health" || true)
  if [[ -n "$body" ]]; then
    echo "$body"
    if [[ -n "${EXPECTED_BUILD:-}" && "$body" != *"\"build\":\"${EXPECTED_BUILD}\""* ]]; then
      echo "!! build déployé différent de ${EXPECTED_BUILD}" >&2
    else
      curl -fsS --max-time 5 -o /dev/null "${APP_URL}/" && echo ">> Dashboard accessible"
      exit 0
    fi
  fi
  sleep 6
done
echo "!! Application inaccessible ou mauvaise version" >&2
exit 1
