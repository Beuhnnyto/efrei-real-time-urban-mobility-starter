#!/usr/bin/env bash
# Retour arrière rapide des workloads sans état sur la révision précédente
# (ou sur REVISION=n). Pour un retour complet et déclaratif (CronJob compris),
# préférer : IMAGE_REPO=... TAG=<tag précédent> scripts/deploy.sh
set -euo pipefail
args=()
[[ -n "${REVISION:-}" ]] && args+=(--to-revision="$REVISION")
for d in voltaire-api voltaire-dashboard; do
  kubectl -n voltaire rollout history "deployment/$d" | tail -5
  kubectl -n voltaire rollout undo "deployment/$d" "${args[@]}"
  kubectl -n voltaire rollout status "deployment/$d" --timeout=5m
done
