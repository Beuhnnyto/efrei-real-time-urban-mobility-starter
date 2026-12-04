#!/usr/bin/env bash
# Déploie (ou met à jour / revient à) une version précise de Voltaire sur le cluster courant.
#   IMAGE_REPO=docker.io/<user> TAG=<version>-<commit> scripts/deploy.sh
# Retour arrière : relancer avec le TAG précédent (voir docs/deploiement.md).
set -euo pipefail
: "${IMAGE_REPO:?IMAGE_REPO manquant (ex. docker.io/monuser)}"
: "${TAG:?TAG manquant (ex. 1.0.0-a1b2c3d)}"
ROLLOUT_TIMEOUT="${ROLLOUT_TIMEOUT:-10m}"

cd "$(dirname "$0")/.."
mkdir -p .deploy
cat > .deploy/kustomization.yaml <<YAML
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../k8s/overlays/vps
images:
  - name: voltaire-api
    newName: ${IMAGE_REPO}/voltaire-api
    newTag: "${TAG}"
  - name: voltaire-dashboard
    newName: ${IMAGE_REPO}/voltaire-dashboard
    newTag: "${TAG}"
YAML

echo ">> Application des manifests (images ${IMAGE_REPO}/voltaire-*:${TAG})"
kubectl apply -k .deploy

echo ">> Attente des workloads"
kubectl -n voltaire rollout status statefulset/postgres --timeout="$ROLLOUT_TIMEOUT"
# Premier déploiement : 3 nœuds Cassandra démarrés l'un après l'autre (~2 min chacun)
kubectl -n voltaire rollout status statefulset/cassandra --timeout=20m
kubectl -n voltaire rollout status deployment/voltaire-api --timeout="$ROLLOUT_TIMEOUT"
kubectl -n voltaire rollout status deployment/voltaire-dashboard --timeout="$ROLLOUT_TIMEOUT"
for d in prometheus grafana kube-state-metrics; do
  kubectl -n voltaire-monitoring rollout status "deployment/$d" --timeout="$ROLLOUT_TIMEOUT"
done
echo ">> Déploiement ${TAG} terminé"
