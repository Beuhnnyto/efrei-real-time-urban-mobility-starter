#!/usr/bin/env bash
# Rejoue les 5 scénarios de réplication/cohérence sur le cluster Kubernetes courant
# et consigne commandes, état des nœuds et résultats dans un rapport Markdown.
#   scripts/cassandra-scenarios.sh [rapport.md]
#   SCENARIOS="2 3" scripts/cassandra-scenarios.sh   # rejouer certains scénarios seulement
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
# Les journaux du driver (stderr) restent hors du rapport
lab() { k exec deploy/voltaire-api -c api -- env LOG_LEVEL=ERROR voltaire lab --label "$1" --probe "$RUN_ID-$2" 2>/dev/null; }
down_count() { k exec "${2:-cassandra-0}" -c cassandra -- nodetool status 2>/dev/null | grep -c '^DN' || true; }
wait_down() {
  for _ in $(seq 1 40); do [[ "$(down_count "$1" "${2:-cassandra-0}")" == "$1" ]] && return 0; sleep 5; done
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

isolate() {   # isole cassandra-0 et cassandra-1 du point de vue de cassandra-2
  for n in 0 1; do k exec "cassandra-$n" -c cassandra -- nodetool disablegossip; done
  wait_down 2 cassandra-2
}
rejoin() {
  for n in 0 1; do k exec "cassandra-$n" -c cassandra -- nodetool enablegossip; done
  wait_down 0 cassandra-2
  sleep 10
}

scenario_1() {
  echo "## Scénario 1 — cluster sain (3 nœuds UP)"
  echo
  run k exec cassandra-0 -c cassandra -- nodetool status voltaire
  lab "Scénario 1 — cluster sain" s1
  echo
}

scenario_2() {
  echo "## Scénario 2 — un nœud indisponible"
  echo
  echo "Arrêt de cassandra-2 : \`kubectl -n $NS scale statefulset/cassandra --replicas=2\` (le PVC est conservé)."
  echo
  scale 2
  run k exec cassandra-0 -c cassandra -- nodetool status voltaire
  lab "Scénario 2 — 1 nœud DOWN" s2
  echo
}

scenario_3() {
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
}

scenario_4() {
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
}

scenario_5() {
  echo "## Scénario 5 — cohérence : lecture périmée puis read repair"
  echo
  echo "Démonstration contrôlée en 3 temps sur la sonde \`$RUN_ID-s5\` :"
  echo "1. v1 écrit en ALL ; cassandra-2 arrêté ; v2 écrit en ONE avec hinted handoff désactivé"
  echo "   (cassandra-2 ne recevra jamais v2 par rattrapage automatique) ;"
  echo "2. cassandra-2 revient ; ses pairs sont isolés (\`nodetool disablegossip\`) pour qu'il ne"
  echo "   puisse lire QUE sa propre copie ;"
  echo "3. lecture QUORUM (cluster complet) puis nouvelle lecture isolée."
  echo
  KEY="'$RUN_ID-s5'"
  SELECT="SELECT value, writetime(value) FROM voltaire.consistency_lab WHERE probe = $KEY AND attempt = 0;"
  run cql cassandra-0 "CONSISTENCY ALL; INSERT INTO voltaire.consistency_lab (probe, attempt, value, written_with) VALUES ($KEY, 0, 'v1', 'ALL');"
  for n in 0 1; do run k exec "cassandra-$n" -c cassandra -- nodetool disablehandoff; done
  scale 2
  run cql cassandra-0 "CONSISTENCY ONE; INSERT INTO voltaire.consistency_lab (probe, attempt, value, written_with) VALUES ($KEY, 0, 'v2', 'ONE');"
  run cql cassandra-0 "CONSISTENCY ONE; $SELECT"
  scale 3
  for n in 0 1; do run k exec "cassandra-$n" -c cassandra -- nodetool enablehandoff; done

  echo "**a) cassandra-2 isolé, lecture ONE** (seule sa copie est lisible) :"
  echo
  isolate
  run k exec cassandra-2 -c cassandra -- nodetool status voltaire
  run cql cassandra-2 "CONSISTENCY ONE; $SELECT"
  rejoin

  echo "**b) cluster complet, lecture QUORUM coordonnée par cassandra-2** (2 réplicas comparés, le plus récent gagne, read repair) :"
  echo
  run cql cassandra-2 "CONSISTENCY QUORUM; $SELECT"

  echo "**c) cassandra-2 de nouveau isolé, lecture ONE** (sa copie a-t-elle été réparée ?) :"
  echo
  isolate
  run cql cassandra-2 "CONSISTENCY ONE; $SELECT"
  rejoin

  echo "**d) anti-entropie : \`nodetool repair\` puis lecture isolée** (convergence garantie) :"
  echo
  run k exec cassandra-2 -c cassandra -- nodetool repair -full voltaire consistency_lab
  isolate
  run cql cassandra-2 "CONSISTENCY ONE; $SELECT"
  rejoin

  lab "Scénario 5 — matrice W x R sur cluster rétabli" s5-matrice
  echo
}

for n in ${SCENARIOS:-1 2 3 4 5}; do "scenario_$n"; done
echo "_Fin de campagne : $(date '+%Y-%m-%d %H:%M:%S')_"
