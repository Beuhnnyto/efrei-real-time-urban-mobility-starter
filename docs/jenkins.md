# Chaîne CI/CD Jenkins

## Plateforme

[`ci/docker-compose.yml`](../ci/docker-compose.yml) lance Jenkins et SonarQube (+ sa base
PostgreSQL). L'image Jenkins ([`ci/jenkins/Dockerfile`](../ci/jenkins/Dockerfile)) embarque tout
l'outillage du pipeline aux versions figées et vérifiées par somme de contrôle : Docker CLI +
buildx (socket Docker de l'hôte), kubectl, uv, Node.js 24, sonar-scanner, client SSH, et les
plugins listés dans [`ci/jenkins/plugins.txt`](../ci/jenkins/plugins.txt).

```bash
sudo sysctl -w vm.max_map_count=524288        # prérequis SonarQube
cp ci/.env.example ci/.env                    # puis renseigner SONAR_DB_PASSWORD et DOCKER_GID
docker compose -f ci/docker-compose.yml up -d --build
# Jenkins : http://localhost:8088   SonarQube : http://localhost:9000 (admin/admin à changer)
```

> Monter le socket Docker donne à Jenkins des droits équivalents à root sur l'hôte : à réserver à
> une machine CI dédiée. Alternative plus stricte : agent Docker distant ou Kaniko.

## Configuration (une fois)

1. **SonarQube** : *My Account → Security* → générer un token, puis
   `SONAR_URL=http://localhost:9000 SONAR_TOKEN=<token> ci/sonar-setup.sh`
   (projet + Quality Gate `voltaire-gate` associée).
2. **Jenkins → Manage Jenkins → System**
   - *SonarQube servers* : nom `sonarqube`, URL `http://sonarqube:9000`, token (credential *Secret text*).
   - *Global properties* : `DOCKERHUB_USER=<votre compte>`, `VPS_HOST=<IP ou DNS du VPS>`.
3. **Credentials** (*Manage Jenkins → Credentials*), aucune valeur dans Git :

| ID | Type | Contenu |
|---|---|---|
| `dockerhub-creds` | Username with password | compte Docker Hub + **access token** (pas le mot de passe) |
| `vps-ssh` | SSH Username with private key | utilisateur de déploiement + clé privée dédiée |
| `vps-kubeconfig` | Secret file | kubeconfig K3s du VPS (`server: https://127.0.0.1:6443`) |
| `postgres-password` | Secret text | mot de passe PostgreSQL de production |
| `grafana-admin-password` | Secret text | mot de passe admin Grafana |
| `sonar-token` | Secret text | token SonarQube (référencé par le serveur `sonarqube`) |

4. **Job** : *New Item → Multibranch Pipeline* (ou *Pipeline from SCM*) sur votre fork GitHub,
   script `Jenkinsfile`. Déclencheurs : webhook GitHub (`githubPush`) si Jenkins est joignable
   depuis Internet, sinon scrutation `pollSCM` toutes les 2 minutes.

## Étapes du pipeline

```mermaid
flowchart LR
  A[Checkout<br/>tag = version-commit] --> B[Préparation<br/>uv sync ∥ npm ci]
  B --> C[Lint ruff] --> D[Tests<br/>pytest ∥ vitest + couverture]
  D --> E[Analyse SonarQube] --> F{Quality Gate<br/>attendue par le scanner}
  F -- échec --> X[Pipeline arrêté]
  F -- OK --> G[Build images ∥] --> H[Smoke test] --> I[Push Docker Hub]
  I --> J[Déploiement K3s<br/>tunnel SSH] --> K{Vérification}
  K -- échec --> R[rollout undo + échec]
  K -- OK --> L[✔ version en ligne]
```

| Étape | Détail |
|---|---|
| Checkout | `checkout scm` ; calcule `IMAGE_TAG = <version pyproject>-<sha court>` (ex. `1.0.0-a1b2c3d`) |
| Préparation | `uv sync --frozen` (lockfile respecté) en parallèle de `npm ci` |
| Lint | `ruff check` |
| Tests | pytest (`coverage.xml`, `junit-python.xml`) ∥ vitest (`lcov.info`, `junit-frontend.xml`), publiés dans Jenkins |
| Analyse SonarQube + Quality Gate | `sonar-scanner -Dsonar.projectVersion=$IMAGE_TAG -Dsonar.qualitygate.wait=true` dans `withSonarQubeEnv` : le scanner attend le verdict (10 min max) et échoue si la gate n'est pas *Passed* |
| Build Docker | `voltaire-api` et `voltaire-dashboard` en parallèle, labels OCI version/révision |
| Smoke test | les images démarrent (`voltaire --help`, `nginx -v`) |
| Publication | branches `dev`/`main` uniquement : push de `:$IMAGE_TAG` puis `:latest` |
| Déploiement | tunnel SSH vers `127.0.0.1:6443` du VPS, `scripts/create-secrets.sh` (depuis les credentials), `scripts/deploy.sh` (images figées sur `$IMAGE_TAG`, attente des rollouts) |
| Vérification | `scripts/verify.sh` : pods, services, endpoints, PVC, `nodetool status`, puis, via `kubectl port-forward` dans le tunnel, `GET /api/health` doit renvoyer `"build":"$IMAGE_TAG"` ; sinon `scripts/rollback.sh` puis échec du build |

Branches autres que `dev`/`main` : toutes les étapes jusqu'au smoke test (CI pure, rien n'est
publié ni déployé).

## Sécurité des secrets

- les credentials ne sont injectés que dans les étapes qui en ont besoin (`withCredentials`),
  Jenkins masque leurs valeurs dans les logs ;
- `docker login --password-stdin` (le token n'apparaît pas dans `ps`), `docker logout` en fin
  d'étape ; kubeconfig temporaire supprimé dans `post { always }` ;
- les Secrets Kubernetes sont créés via `kubectl create secret --dry-run=client | kubectl apply`
  depuis des variables d'environnement : aucun fichier de secret sur disque ;
- `.dockerignore` en liste blanche : aucun `.env` ni fichier local ne peut entrer dans une image.
