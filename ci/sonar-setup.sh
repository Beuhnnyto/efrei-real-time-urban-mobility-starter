#!/usr/bin/env bash
# Configure SonarQube pour Voltaire via l'API Web (idempotent) :
# projet, Quality Gate "voltaire-gate" et webhook vers Jenkins.
#   SONAR_URL=http://localhost:9000 SONAR_TOKEN=<token admin> ci/sonar-setup.sh
set -euo pipefail
: "${SONAR_URL:?}" "${SONAR_TOKEN:?}"
JENKINS_WEBHOOK="${JENKINS_WEBHOOK:-http://jenkins:8080/sonarqube-webhook/}"
PROJECT=voltaire-urban-mobility
GATE=voltaire-gate

api() { curl -fsS -u "$SONAR_TOKEN:" -X POST "$SONAR_URL/api/$1" "${@:2}"; }

api projects/create -d "project=$PROJECT" -d "name=Voltaire" >/dev/null 2>&1 || echo "projet déjà présent"
api qualitygates/create -d "name=$GATE" >/dev/null 2>&1 || echo "gate déjà présente"

# Conditions sur le code GLOBAL (pas seulement le nouveau code) : visibles dans le rapport
add_condition() {
  api qualitygates/create_condition -d "gateName=$GATE" -d "metric=$1" -d "op=$2" -d "error=$3" >/dev/null 2>&1 \
    && echo "condition $1 $2 $3 ajoutée" || echo "condition $1 déjà présente"
}
add_condition coverage LT 80                  # couverture >= 80 %
add_condition duplicated_lines_density GT 3   # duplication <= 3 %
add_condition reliability_rating GT 1         # aucun bug (note A)
add_condition security_rating GT 1            # aucune vulnérabilité (note A)
add_condition sqale_rating GT 1               # maintenabilité A (dette maîtrisée)
add_condition security_hotspots_reviewed LT 100

api qualitygates/select -d "gateName=$GATE" -d "projectKey=$PROJECT"
api webhooks/create -d "name=jenkins" -d "url=$JENKINS_WEBHOOK" -d "project=$PROJECT" >/dev/null 2>&1 \
  || echo "webhook déjà présent"
echo "SonarQube prêt : gate $GATE associée à $PROJECT"
