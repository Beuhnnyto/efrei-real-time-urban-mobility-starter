#!/usr/bin/env bash
# Configure Jenkins pour le pipeline Voltaire en une commande (à lancer par TOI :
# il manipule tes secrets). Prérequis : Jenkins initialisé (compte admin créé).
#
#   JENKINS_USER=admin JENKINS_PASSWORD='...' DOCKERHUB_USER=monlogin \
#   DOCKERHUB_TOKEN='dckr_pat_...' ci/jenkins-setup.sh
#
# Le script :
#  - crée la clé SSH ~/.ssh/jenkins_vps si absente et l'autorise sur le VPS ;
#  - lit les mots de passe dans .env.vps et le kubeconfig du VPS ;
#  - crée un token SonarQube (mot de passe admin lu dans ci/.env) ;
#  - pousse dans Jenkins les credentials, le serveur SonarQube, les variables
#    globales et le job « voltaire » (Pipeline from SCM sur ton fork, branche dev).
set -euo pipefail
cd "$(dirname "$0")/.."

: "${JENKINS_USER:?}" "${JENKINS_PASSWORD:?}" "${DOCKERHUB_USER:?}" "${DOCKERHUB_TOKEN:?}"
JENKINS_URL="${JENKINS_URL:-http://localhost:8088}"
SONAR_URL="${SONAR_URL:-http://localhost:9000}"
VPS="${VPS:-147.79.21.105}"
REPO="${REPO:-https://github.com/Beuhnnyto/efrei-real-time-urban-mobility-starter.git}"

set -a; . ./.env.vps; set +a
SONAR_ADMIN_PASSWORD=$(grep SONAR_ADMIN_PASSWORD ci/.env | cut -d= -f2)

[ -f ~/.ssh/jenkins_vps ] || ssh-keygen -q -t ed25519 -f ~/.ssh/jenkins_vps -N "" -C jenkins-voltaire
ssh-copy-id -i ~/.ssh/jenkins_vps.pub "deploy@$VPS" >/dev/null 2>&1 || true
KUBECONFIG_CONTENT=$(ssh "deploy@$VPS" 'cat ~/.kube/config')

SONAR_TOKEN=$(curl -fsS -u "admin:$SONAR_ADMIN_PASSWORD" -X POST "$SONAR_URL/api/user_tokens/generate" \
  -d "name=jenkins-$(date +%s)" -d type=GLOBAL_ANALYSIS_TOKEN | python3 -c 'import json,sys;print(json.load(sys.stdin)["token"])')

# Les secrets sont injectés DANS le script Groovy, transmis par l'entrée standard :
# jamais dans la ligne de commande, l'environnement du conteneur ni les logs.
groovy_str() { python3 -c 'import sys; v=sys.stdin.read(); print("\x27" + v.replace("\\", "\\\\").replace("\x27", "\\\x27").replace("\n", "\\n") + "\x27")'; }
HEADER="def env = [
  DOCKERHUB_USER: $(printf %s "$DOCKERHUB_USER" | groovy_str),
  DOCKERHUB_TOKEN: $(printf %s "$DOCKERHUB_TOKEN" | groovy_str),
  SSH_KEY: $(groovy_str < ~/.ssh/jenkins_vps),
  KUBECONFIG_CONTENT: $(printf %s "$KUBECONFIG_CONTENT" | groovy_str),
  POSTGRES_PASSWORD: $(printf %s "$POSTGRES_PASSWORD" | groovy_str),
  GRAFANA_ADMIN_PASSWORD: $(printf %s "$GRAFANA_ADMIN_PASSWORD" | groovy_str),
  SONAR_TOKEN: $(printf %s "$SONAR_TOKEN" | groovy_str),
  VPS: $(printf %s "$VPS" | groovy_str),
  REPO: $(printf %s "$REPO" | groovy_str),
]"
GROOVY=$(cat <<'GROOVY'
import jenkins.model.*
import com.cloudbees.plugins.credentials.*
import com.cloudbees.plugins.credentials.domains.*
import com.cloudbees.plugins.credentials.impl.*
import com.cloudbees.jenkins.plugins.sshcredentials.impl.*
import org.jenkinsci.plugins.plaincredentials.impl.*
import org.jenkinsci.plugins.workflow.job.*
import org.jenkinsci.plugins.workflow.cps.*
import hudson.plugins.git.*
import hudson.util.Secret
import hudson.slaves.EnvironmentVariablesNodeProperty
import hudson.plugins.sonar.*
import hudson.plugins.sonar.model.*

def j = Jenkins.get()
def store = SystemCredentialsProvider.getInstance().getStore()
def put = { c ->
  store.getCredentials(Domain.global()).findAll { it.id == c.id }.each { store.removeCredentials(Domain.global(), it) }
  store.addCredentials(Domain.global(), c)
}
put(new UsernamePasswordCredentialsImpl(CredentialsScope.GLOBAL, "dockerhub-creds", "Docker Hub", env.DOCKERHUB_USER, env.DOCKERHUB_TOKEN))
put(new BasicSSHUserPrivateKey(CredentialsScope.GLOBAL, "vps-ssh", "deploy",
    new BasicSSHUserPrivateKey.DirectEntryPrivateKeySource(env.SSH_KEY), null, "VPS"))
put(new FileCredentialsImpl(CredentialsScope.GLOBAL, "vps-kubeconfig", "kubeconfig K3s", "kubeconfig",
    SecretBytes.fromBytes(env.KUBECONFIG_CONTENT.getBytes("UTF-8"))))
put(new StringCredentialsImpl(CredentialsScope.GLOBAL, "postgres-password", "PostgreSQL", Secret.fromString(env.POSTGRES_PASSWORD)))
put(new StringCredentialsImpl(CredentialsScope.GLOBAL, "grafana-admin-password", "Grafana", Secret.fromString(env.GRAFANA_ADMIN_PASSWORD)))
put(new StringCredentialsImpl(CredentialsScope.GLOBAL, "sonar-token", "SonarQube", Secret.fromString(env.SONAR_TOKEN)))

def sonar = j.getDescriptorByType(SonarGlobalConfiguration)
sonar.setInstallations(new SonarInstallation("sonarqube", "http://sonarqube:9000", "sonar-token",
    null, null, null, null, null, null))
sonar.save()

def props = j.getGlobalNodeProperties()
def envProp = props.get(EnvironmentVariablesNodeProperty) ?: new EnvironmentVariablesNodeProperty()
if (!props.get(EnvironmentVariablesNodeProperty)) props.add(envProp)
envProp.getEnvVars().put("DOCKERHUB_USER", env.DOCKERHUB_USER)
envProp.getEnvVars().put("VPS_HOST", env.VPS)

def job = j.getItem("voltaire") ?: j.createProject(WorkflowJob, "voltaire")
def scm = new GitSCM(GitSCM.createRepoList(env.REPO, null), [new BranchSpec("*/dev")], null, null, [])
job.setDefinition(new CpsScmFlowDefinition(scm, "Jenkinsfile"))
job.save()
j.save()
println "Jenkins configuré : credentials, SonarQube, variables globales, job voltaire"
GROOVY
)

printf '%s\n%s\n' "$HEADER" "$GROOVY" | docker exec -i voltaire-ci-jenkins-1 sh -c \
  'java -jar /var/jenkins_home/war/WEB-INF/lib/cli-*.jar -s http://localhost:8080 -auth "@/dev/fd/3" groovy = 3<<EOF
'"$JENKINS_USER:$JENKINS_PASSWORD"'
EOF'

echo "Lance le build : $JENKINS_URL/job/voltaire/ → « Build Now »"
