# Architecture

## Vue d'ensemble

```mermaid
flowchart LR
  subgraph Sources ouvertes
    DOTT[Dott GBFS 2.3<br/>free_bike_status + vehicle_types]
    METEO[Open-Meteo<br/>current]
  end

  subgraph "Cluster K3s (VPS) — namespace voltaire"
    CRON[CronJob voltaire-collector<br/>*/5 min = ttl du flux]
    PG[(PostgreSQL<br/>StatefulSet x1)]
    subgraph CASS[Cassandra — StatefulSet x3, RF=3]
      C0[(cassandra-0)]
      C1[(cassandra-1)]
      C2[(cassandra-2)]
    end
    API[voltaire-api<br/>FastAPI x2]
    DASH[voltaire-dashboard<br/>React + nginx x2]
    ING[Tunnel SSH + port-forward<br/>aucun port public]
  end

  subgraph "namespace voltaire-monitoring"
    PROM[Prometheus] --> GRAF[Grafana]
    KSM[kube-state-metrics] --> PROM
  end

  DOTT --> CRON
  METEO --> CRON
  CRON -- état courant + journal --> PG
  CRON -- snapshots --> CASS
  PG --> API
  CASS --> API
  ING --> DASH -- /api --> API
  ING --> GRAF
  API -- /metrics --> PROM
```

| Composant | Image | Rôle |
|---|---|---|
| Collecteur | `voltaire-api` (`voltaire collect`) | ETL : extraction, nettoyage pandas, chargement PG puis Cassandra |
| API | `voltaire-api` (`voltaire api`) | REST FastAPI (OpenAPI sur `/api/docs`), métriques `/metrics` |
| Dashboard | `voltaire-dashboard` | SPA React servie par nginx non root, relaie `/api` |
| PostgreSQL | `postgres:17.12-alpine` | état courant, référentiel des types, journal d'ingestion |
| Cassandra | `cassandra:4.1.10` | historique : séries flotte et historique par véhicule |

Une seule image Python porte quatre sous-commandes (`api`, `collect`, `init-db`, `lab`) : un seul
artefact à tester, scanner, versionner et déployer pour tout le backend.

## Pourquoi deux bases ?

| Besoin | Base | Modèle |
|---|---|---|
| « Montre-moi les vélos < 20 % disponibles **maintenant** » (filtres combinés) | PostgreSQL | une ligne par véhicule (`vehicles_current`), remplacée à chaque collecte dans une transaction |
| Journal et qualité de chaque collecte | PostgreSQL | `ingestion_runs` (JSONB : rapport qualité, météo, KPI) |
| « Comment la batterie moyenne a-t-elle évolué sur 24 h ? » | Cassandra | `fleet_snapshots_by_day`, partition = jour |
| « Historique de ce vélo » (popup carte) | Cassandra | `vehicle_snapshots_by_day`, partition = (véhicule, jour), TTL 7 j |

Il n'y a **pas** de réplication native PG → Cassandra : c'est le pipeline qui alimente les deux,
dans cet ordre (PG d'abord pour que le dashboard reste cohérent si Cassandra est en panne). Voir
[etl.md](etl.md).

## Organisation du dépôt

```text
src/voltaire/
  sources/        clients GBFS et Open-Meteo (session HTTP avec relances)
  etl/            règles métier + nettoyage/normalisation pandas
  storage/        PostgresStore (état courant) et CassandraHistory (historique)
  analytics.py    KPI, distributions, zones de recharge (fonctions pures)
  pipeline.py     orchestration d'une collecte, boucle respectant le ttl
  api/            FastAPI + métriques Prometheus
  lab/            banc d'essai des niveaux de cohérence Cassandra
  cli.py          point d'entrée `voltaire`
tests/            pytest (unitaires + API via TestClient, sans base requise)
frontend/         dashboard React (Vite, Recharts, React Leaflet, Vitest)
k8s/base          manifests applicatifs ; k8s/monitoring ; k8s/overlays/vps
ci/               SonarQube local (docker compose) et configuration de la Quality Gate
.github/workflows CI/CD GitHub Actions
scripts/          bootstrap VPS, secrets, déploiement, vérification, rollback, scénarios Cassandra
```

## Choix techniques notables

- **Collecte calée sur le `ttl` du flux** (300 s) plutôt qu'une fréquence arbitraire : on respecte
  les conditions de l'opérateur et on n'historise pas de doublons.
- **CronJob plutôt que boucle infinie** en production : un pod qui crashe ne bloque pas la collecte
  suivante, `concurrencyPolicy: Forbid` empêche les chevauchements. Les métriques de collecte sont
  exposées par l'API (lues dans PG) : pas besoin de Pushgateway.
- **Échec partiel assumé** : météo ou Cassandra indisponibles ⇒ collecte `partial`, l'état courant
  est quand même mis à jour. Flux Dott vide ou injoignable ⇒ `failed` et l'état courant précédent
  est conservé (le dashboard n'affiche jamais une flotte vide par erreur).
- **Zones de recharge** : la flotte est découpée en cellules de ~550 m ; chaque cellule reçoit un
  score `critiques + ½ faibles`. Le top 10 dessine une tournée de recharge sur la carte : c'est le
  cas d'usage « véhicules < 20 % » transformé en action opérationnelle.
- **React** pour le dashboard (option B du sujet) : la carte de ~5 000 points est rendue en canvas
  (`preferCanvas`) pour rester fluide.
