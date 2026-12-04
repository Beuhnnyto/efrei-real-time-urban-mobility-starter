# Chaîne CI/CD (GitHub Actions)

Workflow : [`.github/workflows/ci-cd.yml`](../.github/workflows/ci-cd.yml). Il se déclenche à
chaque push sur `dev` ou `main`, sur les pull requests et à la demande (*Run workflow*).

> Choix assumé : le cahier des charges cite Jenkins ; la chaîne a été portée sur GitHub Actions
> (aucun serveur CI à maintenir, historique des exécutions public et horodaté). Les étapes
> exigées par le §5.5 sont toutes présentes, dans le même ordre.

## Étapes

```mermaid
flowchart LR
  A[Checkout] --> B[Lint + tests<br/>pytest ∥ vitest, couverture]
  B --> C[SonarQube éphémère] --> D{Quality Gate}
  D -- échec --> X[Workflow arrêté]
  D -- Passed --> E[Build images] --> F[Push Docker Hub<br/>version-commit + latest]
  F --> G[Déploiement K3s<br/>par SSH] --> H{Vérification}
  H -- échec --> R[rollout undo + échec]
  H -- OK --> I[✔ version en ligne]
```

| Étape du CdC (§5.5) | Job | Détail |
|---|---|---|
| Checkout | tous | `actions/checkout`, historique complet pour SonarQube |
| Préparation | `tests` | `uv sync --frozen` (lockfile), `npm ci` |
| Tests | `tests` | ruff, pytest (`coverage.xml`, JUnit), vitest (`lcov.info`, JUnit), rapports archivés en artefact |
| Analyse qualité | `qualite` | SonarQube Community lancé dans le job, Quality Gate `voltaire-gate` créée par [`ci/sonar-setup.sh`](../ci/sonar-setup.sh), scanner avec `sonar.qualitygate.wait=true` : le job échoue si la gate n'est pas *Passed*, ce qui bloque la suite ; tableau des conditions dans le résumé du run |
| Build Docker | `images` | `voltaire-api` et `voltaire-dashboard` (Buildx), labels OCI version/révision |
| Publication | `images` | push sur Docker Hub de `:<version>-<sha court>` et `:latest` (push uniquement, pas sur les PR) |
| Déploiement | `deploiement` | copie des manifests et scripts sur le VPS par SSH, `scripts/create-secrets.sh` puis `scripts/deploy.sh` exécutés **sur le VPS** avec le tag du commit |
| Vérification | `deploiement` | `scripts/verify.sh` sur le VPS (pods, services, PVC, `nodetool status`, `GET /api/health` qui doit renvoyer `"build":"<tag>"`) ; en cas d'échec, `scripts/rollback.sh` puis échec du job |

Le VPS n'expose que SSH : le runner GitHub ne parle jamais à l'API Kubernetes, il exécute
`kubectl` sur le VPS par SSH. Les images sont tirées depuis Docker Hub par K3s.

## Secrets du dépôt

*Settings → Secrets and variables → Actions → New repository secret* (aucune valeur dans Git) :

| Secret | Contenu |
|---|---|
| `DOCKERHUB_USERNAME` | ton identifiant Docker Hub |
| `DOCKERHUB_TOKEN` | un access token Docker Hub « Read & Write » |
| `VPS_HOST` | `147.79.21.105` |
| `VPS_SSH_KEY` | clé privée dédiée à la CI, autorisée pour l'utilisateur `deploy` |
| `VPS_KNOWN_HOSTS` | empreinte SSH du VPS (sortie de `ssh-keyscan -t ed25519 147.79.21.105`) |
| `POSTGRES_PASSWORD` | mot de passe PostgreSQL de production |
| `GRAFANA_ADMIN_PASSWORD` | mot de passe admin Grafana |

GitHub masque ces valeurs dans les logs ; les mots de passe sont transmis au VPS par l'entrée
standard de SSH, jamais par la ligne de commande. Le job de déploiement utilise l'environnement
`production`, sur lequel on peut ajouter une approbation manuelle.

## SonarQube local (facultatif)

Pour analyser hors CI : `docker compose -f ci/docker-compose.yml up -d` (SonarQube +
PostgreSQL), puis `SONAR_URL=http://localhost:9000 SONAR_TOKEN=<token> ci/sonar-setup.sh`.
