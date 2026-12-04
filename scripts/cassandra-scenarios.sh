#!/usr/bin/env bash
# Rejoue les 5 scénarios de réplication/cohérence sur le cluster Kubernetes courant
# et consigne commandes, état des nœuds et résultats dans un rapport Markdown.
#   scripts/cassandra-scenarios.sh [rapport.md]
# ⚠ Arrête volontairement des nœuds Cassandra : environnement de test uniquement.
set -euo pipefail
NS=voltaire
STAMP=$(date +%Y%m%d-%H%M)
OUT="${1:-docs/cassandra/resultats-$STAMP.md}"
RUN_ID="run$(date +%s)"
mkdir -p "$(dirname "$OUT")"
exec > >(tee "$OUT") 2>&1

k() { kubectl -n "$NS" "$@"; }
# Affiche la commande puis sa sortie dans un bloc de code
run() { echo '```console'; echo "\$ $*"; "$@" 2>&1 || echo "(code retour $?)"; echo '```'; echo; }
cql() { k exec "$1" -c cassandra -- cqlsh -e "$2"; }
lab() { k exec deploy/voltaire-api -c api -- voltaire lab --label "$1" --probe "$RUN_ID-$2"; }
down_count() { k exec cassandra-0 -c cassandra -- nodetool status 2>/dev/null | grep -c '^DN' || true; }
wait_down() {
  for _ in $(seq 1 40); do [[ "$(down_count)" == "$1" ]] && return 0; sleep 5; done
  echo "!! $1 nœud(s) DOWN attendu(s), état actuel : $(down_count)"; return 1
}
scale() {
  k scale statefulset/cassandra --replicas="$1" >/dev/null
  if [[ "$1" == 3 ]]; then
    k rollout status statefulset/cassandra --timeout=15m >/dev/null
    wait_down 0
    sleep 20  # laisse le driver de l'API redécouvrir les nœuds
  else
    k wait --for=delete pod/cassandra-2 --timeout=5m >/dev/null 2>&1 || true
    [[ "$1" == 1 ]] && { k wait --for=delete pod/cassandra-1 --timeout=5m >/dev/null 2>&1 || true; }
    wait_down $((3 - $1))
    sleep 15
  fi
}

echo "# Résultats des scénarios Cassandra — $STAMP"
echo
echo "- Contexte kubectl : \`$(kubectl config current-context)\`"
echo "- Image API : \`$(k get deploy voltaire-api -o jsonpath='{.spec.template.spec.containers[0].image}')\`"
echo "- Identifiant de campagne (préfixe des sondes) : \`$RUN_ID\`"
echo
echo "## Configuration"
echo
run cql cassandra-0 "DESCRIBE KEYSPACE voltaire" 
run k exec cassandra-0 -c cassandra -- nodetool describecluster
run k exec cassandra-0 -c cassandra -- nodetool getendpoints voltaire consistency_lab "$RUN_ID-s1"

echo "## Scénario 1 — cluster sain (3 nœuds UP)"
echo
run k exec cassandra-0 -c cassandra -- nodetool status voltaire
lab "Scénario 1 — cluster sain" s1
echo

echo "## Scénario 2 — un nœud indisponible"
echo
echo "Arrêt de cassandra-2 : \`kubectl -n $NS scale statefulset/cassandra --replicas=2\` (le PVC est conservé)."
echo
scale 2
run k exec cassandra-0 -c cassandra -- nodetool status voltaire
lab "Scénario 2 — 1 nœud DOWN" s2
echo

echo "## Scénario 3 — retour du nœud et convergence"
echo
echo "Redémarrage : \`kubectl -n $NS scale statefulset/cassandra --replicas=3\`."
echo
scale 3
run k exec cassandra-0 -c cassandra -- nodetool status voltaire
echo "Hints en attente de rejeu (écritures manquées par cassandra-2 pendant la panne) :"
echo
run k exec cassandra-0 -c cassandra -- nodetool listpendinghints
run k exec cassandra-2 -c cassandra -- nodetool repair -full voltaire consistency_lab
echo "Relecture en ALL (les 3 réplicas doivent répondre) des valeurs écrites pendant la panne :"
echo
run cql cassandra-2 "CONSISTENCY ALL; SELECT attempt, value, written_with FROM voltaire.consistency_lab WHERE probe = '$RUN_ID-s2';"

echo "## Scénario 4 — deux nœuds indisponibles"
echo
echo "Arrêt de cassandra-1 et cassandra-2 : \`kubectl -n $NS scale statefulset/cassandra --replicas=1\`."
echo
scale 1
run k exec cassandra-0 -c cassandra -- nodetool status voltaire
lab "Scénario 4 — 2 nœuds DOWN" s4
echo
scale 3
run k exec cassandra-0 -c cassandra -- nodetool status voltaire

echo "## Scénario 5 — cohérence : lecture périmée puis réparation"
echo
echo "Démonstration contrôlée : hinted handoff désactivé pour empêcher le rattrapage automatique."
echo
KEY="'$RUN_ID-s5'"
run cql cassandra-0 "CONSISTENCY ALL; INSERT INTO voltaire.consistency_lab (probe, attempt, value, written_with) VALUES ($KEY, 0, 'v1', 'ALL');"
for n in 0 1; do run k exec "cassandra-$n" -c cassandra -- nodetool disablehandoff; done
scale 2
run cql cassandra-0 "CONSISTENCY ONE; INSERT INTO voltaire.consistency_lab (probe, attempt, value, written_with) VALUES ($KEY, 0, 'v2', 'ONE');"
scale 3
for n in 0 1; do run k exec "cassandra-$n" -c cassandra -- nodetool enablehandoff; done
echo "Lecture en ONE avec cassandra-2 comme coordinateur (réplica qui a manqué v2) :"
echo
run cql cassandra-2 "CONSISTENCY ONE; SELECT value, writetime(value) FROM voltaire.consistency_lab WHERE probe = $KEY AND attempt = 0;"
echo "Lecture en QUORUM (2 réplicas comparés, le plus récent gagne, read repair) :"
echo
run cql cassandra-2 "CONSISTENCY QUORUM; SELECT value, writetime(value) FROM voltaire.consistency_lab WHERE probe = $KEY AND attempt = 0;"
echo "Nouvelle lecture en ONE après le read repair :"
echo
run cql cassandra-2 "CONSISTENCY ONE; SELECT value, writetime(value) FROM voltaire.consistency_lab WHERE probe = $KEY AND attempt = 0;"
lab "Scénario 5 — matrice W x R sur cluster rétabli" s5
echo
echo "_Fin de campagne : $(date '+%Y-%m-%d %H:%M:%S')_"
