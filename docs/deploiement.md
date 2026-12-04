# Déploiement sur VPS (K3s)

## Prérequis

- VPS Ubuntu 24.04 / Debian 12, **8 Go de RAM et 4 vCPU minimum** (3 JVM Cassandra à 512 Mo de
  heap + Prometheus), 40 Go de disque, IP publique, accès SSH root ;
- comptes Docker Hub et GitHub ; Jenkins configuré (voir [jenkins.md](jenkins.md)).

Budget mémoire (requests) : Cassandra 3 × 1 Gi, PostgreSQL 256 Mi, API 2 × 256 Mi, dashboard
2 × 32 Mi, collecteur 384 Mi (toutes les 5 min), Prometheus 256 Mi, Grafana 128 Mi,
kube-state-metrics 64 Mi ⇒ ≈ 4,7 Gi.

## 1. Préparer le serveur

```bash
scp scripts/vps-bootstrap.sh root@<IP>:
ssh root@<IP> 'bash vps-bootstrap.sh deploy'
```

Le script installe K3s `v1.36.7+k3s1` (Traefik comme Ingress, `local-path` pour les PVC), active le
pare-feu (22/80/443 seulement — **l'API Kubernetes 6443 n'est pas exposée**), crée l'utilisateur
`deploy` et son kubeconfig. Ajoutez ensuite la clé publique Jenkins dans
`/home/deploy/.ssh/authorized_keys` et enregistrez `/home/deploy/.kube/config` comme credential
Jenkins `vps-kubeconfig`.

Depuis votre poste, accès au cluster par tunnel :

```bash
ssh -fN -L 16443:127.0.0.1:6443 deploy@<IP>
scp deploy@<IP>:.kube/config ~/.kube/voltaire-vps
sed -i 's#127.0.0.1:6443#127.0.0.1:16443#' ~/.kube/voltaire-vps
export KUBECONFIG=~/.kube/voltaire-vps
kubectl get nodes
```

## 2. Premier déploiement

Automatique au premier push sur `dev` (Jenkins). À la main, avec les mêmes scripts :

```bash
POSTGRES_PASSWORD='…' GRAFANA_ADMIN_PASSWORD='…' scripts/create-secrets.sh
IMAGE_REPO=docker.io/<user> TAG=1.0.0-a1b2c3d scripts/deploy.sh
APP_URL=http://<IP> EXPECTED_BUILD=1.0.0-a1b2c3d scripts/verify.sh
```

Le premier démarrage prend ~8 min : les 3 nœuds Cassandra rejoignent l'anneau l'un après l'autre,
l'initContainer `init-db` de l'API attend Cassandra puis crée le schéma, le CronJob lance la
première collecte au multiple de 5 minutes suivant.

| URL | Contenu |
|---|---|
| `http://<IP>/` | dashboard métier |
| `http://<IP>/api/docs` | documentation OpenAPI de l'API |
| `http://<IP>/api/health` | santé + tag de build déployé |
| `http://<IP>/grafana/` | supervision technique (admin / secret `grafana-admin`) |
| Prometheus | non exposé : `kubectl -n voltaire-monitoring port-forward svc/prometheus 9090` |

## 3. Ce qui est déployé

| Objet | Type | Stockage | Probes | Ressources (req / limit mémoire) |
|---|---|---|---|---|
| `cassandra` | StatefulSet ×3 + Service headless + PDB | PVC 5 Gi / nœud | readiness `nodetool status` = UN, liveness TCP 7000 | 1 Gi / 1,5 Gi |
| `postgres` | StatefulSet ×1 + Service headless | PVC 2 Gi | `pg_isready` | 256 Mi / 512 Mi |
| `voltaire-api` | Deployment ×2 + Service | — | startup/liveness `/api/health/live`, readiness `/api/health` | 256 Mi / 512 Mi |
| `voltaire-collector` | CronJob `*/5` | — | `activeDeadlineSeconds: 240` | 384 Mi / 768 Mi |
| `voltaire-dashboard` | Deployment ×2 + Service + Ingress | — | `/healthz` | 32 Mi / 96 Mi |
| `prometheus`, `grafana`, `kube-state-metrics` | Deployments (ns `voltaire-monitoring`) | PVC 5 Gi / 1 Gi | HTTP | voir manifests |

Configuration : ConfigMap `voltaire-config` (versionnée, non sensible) et Secrets
`voltaire-secrets` / `grafana-admin` (créés hors Git). Conteneurs non root, `seccomp
RuntimeDefault`, capabilities supprimées, système de fichiers en lecture seule pour l'API et le
collecteur ; NetworkPolicies sur PostgreSQL, Cassandra et l'API.

Vérification manuelle :

```bash
kubectl -n voltaire get pods,svc,endpoints,pvc
kubectl -n voltaire exec cassandra-0 -- nodetool status
kubectl -n voltaire get jobs   # dernières collectes
kubectl -n voltaire logs job/$(kubectl -n voltaire get jobs -o name | tail -1 | cut -d/ -f2)
```

## 4. Mise à jour

Chaque commit validé sur `dev` produit des images `<version>-<commit>` et Jenkins exécute
`scripts/deploy.sh` avec ce tag : `RollingUpdate` avec `maxUnavailable: 0` (zéro interruption pour
l'API et le dashboard), le CronJob prend la nouvelle image à la collecte suivante.

Pour une nouvelle version fonctionnelle : incrémenter `version` dans `pyproject.toml` (et
`frontend/package.json`), commit, push.

## 5. Retour arrière

Deux mécanismes complémentaires :

1. **Déclaratif (recommandé)** — redéployer le tag précédent, connu dans Docker Hub et dans
   l'historique Jenkins :

   ```bash
   IMAGE_REPO=docker.io/<user> TAG=<tag précédent> scripts/deploy.sh
   ```

   Couvre tout (API, dashboard **et** CronJob). Dans Jenkins : *Replay* / *Rebuild* du build
   correspondant.

2. **Rapide** — `scripts/rollback.sh` (`kubectl rollout undo` sur l'API et le dashboard, ou
   `REVISION=n scripts/rollback.sh`). C'est ce que fait Jenkins automatiquement si la
   vérification post-déploiement échoue. `revisionHistoryLimit: 5` conserve 5 révisions.

Les données (PVC PostgreSQL/Cassandra) ne sont jamais touchées par un rollback applicatif : le
schéma est créé de façon additive (`CREATE … IF NOT EXISTS`).
