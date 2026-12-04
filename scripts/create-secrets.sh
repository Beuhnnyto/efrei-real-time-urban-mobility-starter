#!/usr/bin/env bash
# Crée/met à jour les Secrets Kubernetes à partir de variables d'environnement.
# Aucune valeur n'est écrite sur disque ni dans Git.
#   POSTGRES_PASSWORD=... GRAFANA_ADMIN_PASSWORD=... scripts/create-secrets.sh
set -euo pipefail
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD manquant}"
: "${GRAFANA_ADMIN_PASSWORD:?GRAFANA_ADMIN_PASSWORD manquant}"

for ns in voltaire voltaire-monitoring; do
  kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
done

kubectl -n voltaire create secret generic voltaire-secrets \
  --from-literal=POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl -n voltaire-monitoring create secret generic grafana-admin \
  --from-literal=GF_SECURITY_ADMIN_PASSWORD="$GRAFANA_ADMIN_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -
