# ⚡ Voltaire — Real-Time Urban Mobility Intelligence

> Projet individuel — EFREI M2 DE2, *Intégration continue et déploiement continu*.
> Construit à partir du [starter kit EFREI](https://github.com/Santoudllo/efrei-real-time-urban-mobility-starter)
> (clients GBFS/Open-Meteo repris, adaptés et réécrits : voir [Code réutilisé](#code-réutilisé)).

Voltaire supervise en temps réel la flotte de vélos électriques **Dott à Paris** : il collecte le
flux GBFS public toutes les 5 minutes (le `ttl` publié par l'opérateur), l'enrichit avec la météo
Open-Meteo, garde l'état courant dans **PostgreSQL** et l'historique dans un cluster **Cassandra
RF=3**, et l'expose dans un tableau de bord **React** qui répond à une question opérationnelle :
*quels vélos recharger, et dans quel ordre ?*

Toute la chaîne est industrialisée : un push sur `dev` déclenche **GitHub Actions** (lint, tests,
**SonarQube** + Quality Gate bloquant), construit et publie les images sur **Docker Hub**
(tag `<version>-<commit>`), les déploie sur **K3s** (VPS) puis vérifie le déploiement, avec retour
arrière automatique. **Prometheus/Grafana** supervisent le tout.

## Ce qui le rend particulier

- 🔋 **Tournée de recharge en plan de ligne** — la ville est découpée en cellules de ~550 m classées
  par `critiques + ½ faibles` ; les 10 zones prioritaires sont ordonnées (plus proche voisin + 2-opt)
  et dessinées comme une ligne de métro, avec distance et durée estimées.
- 🅿️ **Places libres et activité** — 13 200 places virtuelles rattachées aux vélos (« bornes libres »),
  départs/arrivées entre deux collectes, et « non publié » plutôt qu'un faux zéro pour les vélos
  désactivés/réservés que Dott ne publie pas.
- 🗺️ **Carte bornée** — fond clair épuré, limites strictes de la zone de service, zones interdites et
  limitées, marqueurs dont la forme encode l'état.
- 🌧️ **Disponibilité vs pluie** — l'historique Cassandra croise la flotte et la météo de chaque collecte.
- 🧪 **Rapport qualité par collecte** — chaque ingestion consigne les lignes rejetées par motif
  (coordonnées, statut, batterie hors bornes, date future…), visible via l'API et Grafana.
- 🕰️ **Historique par vélo** — clic sur un point de la carte ⇒ courbe de batterie sur 24 h (Cassandra).
- 🛟 **Pannes partielles assumées** — Cassandra ou la météo tombent ? la collecte passe en `partial`
  et le dashboard reste à jour ; le flux Dott tombe ? l'état précédent est conservé.
- 🔬 **Banc de cohérence intégré** — `voltaire lab` mesure ONE/QUORUM/ALL depuis l'intérieur du
  cluster ; un script rejoue les 5 scénarios de panne et génère le rapport, y compris une
  **lecture périmée provoquée puis réparée**.

## Architecture

```mermaid
flowchart LR
  DOTT[Dott GBFS] & METEO[Open-Meteo] --> COL[CronJob collecteur<br/>ETL pandas]
  COL --> PG[(PostgreSQL<br/>état courant)]
  COL --> CA[(Cassandra x3<br/>RF=3, historique)]
  PG & CA --> API[FastAPI x2] --> DASH[Dashboard React<br/>nginx x2]
  API -. /metrics .-> PROM[Prometheus] --> GRAF[Grafana]
```

Détails : [docs/architecture.md](docs/architecture.md).

| Domaine | Technologies |
|---|---|
| Collecte & ETL | Python 3.12, requests (relances), Pandas |
| Stockage | PostgreSQL 17, Cassandra 4.1 (StatefulSet 3 nœuds, `NetworkTopologyStrategy` RF=3) |
| Backend | FastAPI, prometheus-client |
| Dashboard | React 19, Recharts, React Leaflet (Vite, Vitest) |
| Qualité | pytest + coverage, Vitest, ruff, SonarQube (Quality Gate `voltaire-gate`) |
| CI/CD | GitHub Actions (`.github/workflows/ci-cd.yml`), Docker, Docker Hub |
| Déploiement | K3s sur VPS (aucun port public hors SSH), manifests Kustomize |
| Supervision | Prometheus, kube-state-metrics, cAdvisor, Grafana |

## Démarrage rapide (local)

Prérequis : Docker, [uv](https://docs.astral.sh/uv/), Node.js 24.

```bash
cp .env.example .env        # renseigner POSTGRES_PASSWORD
docker compose up --build   # PostgreSQL, Cassandra (1 nœud), init, API, collecteur, dashboard
```

- dashboard : http://localhost:8080 — API : http://localhost:8000/api/docs
- la première collecte a lieu dès que le schéma est créé (~1 min), puis toutes les 5 minutes.

Développement :

```bash
uv sync                                  # dépendances Python (lockfile)
uv run pytest --cov                      # tests backend + couverture (seuil 80 %)
uv run ruff check src tests              # lint
cd frontend && npm ci && npm run dev     # dashboard sur :5173, /api relayé vers :8000
npx vitest run --coverage                # tests frontend
```

## Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `POSTGRES_HOST` / `PORT` / `DB` / `USER` | `localhost` / `5432` / `voltaire` / `voltaire` | connexion PostgreSQL |
| `POSTGRES_PASSWORD` | **aucun** | secret (`.env` local, Secret K8s `voltaire-secrets`) |
| `CASSANDRA_HOSTS` | `localhost` | points de contact, séparés par des virgules |
| `CASSANDRA_DC` / `CASSANDRA_RF` | `dc1` / `3` | datacenter local et facteur de réplication du keyspace |
| `CASSANDRA_VEHICLE_TTL_DAYS` | `7` | rétention de l'historique par véhicule |
| `WEATHER_LATITUDE` / `LONGITUDE` | `48.8566` / `2.3522` | point météo |
| `STALE_AFTER_MINUTES` | `90` | âge au-delà duquel une remontée est « périmée » |
| `ZONE_CELL_DEG` | `0.005` | taille des cellules de zones de recharge |
| `LOG_LEVEL` | `INFO` | journalisation |

## API

Documentation interactive : `/api/docs`. Tous les endpoints de flotte acceptent les filtres
`battery_min`, `battery_max` (exclu), `range_min_km`, `availability` (`all`/`available`/`unavailable`),
`vehicle_type`. Erreurs homogènes : `{"error": {"code", "message", "details?"}}`.

| Endpoint | Source | Rôle |
|---|---|---|
| `GET /api/health`, `/api/health/live` | PG, Cassandra | readiness (503 si PG down) / liveness ; renvoie le tag de build |
| `GET /api/overview` | PG | KPI + distributions + statuts + zones en un appel (dashboard) |
| `GET /api/kpis`, `/api/stats/{battery,range,status}`, `/api/zones/recharge` | PG | indicateurs unitaires |
| `GET /api/vehicles`, `/api/vehicles/{id}` | PG | véhicules filtrés (batterie croissante), fiche |
| `GET /api/vehicles/{id}/history?hours=24` | Cassandra | historique d'un véhicule |
| `GET /api/timeseries/fleet?period=1h\|6h\|24h\|7d` | Cassandra | évolution flotte + météo |
| `GET /api/ingestion/latest`, `/api/ingestion/runs` | PG | dernière collecte, journal, rapport qualité |
| `GET /api/vehicle-types` | PG | référentiel |
| `GET /api/route` | PG | tournée ordonnée (plus proche voisin + 2-opt), distances et durée |
| `GET /api/geofencing` | PG | zones réglementées simplifiées et bornes de la zone de service |
| `GET /api/parking?south&west&north&east` | PG | places de stationnement d'une emprise, avec occupation |
| `GET /api/system` | PG | tarif publié par l'opérateur |
| `GET /metrics` | — | métriques Prometheus |

Cas d'usage « véhicules < 20 % » : bouton **Batterie < 20 %** du dashboard, ou
`GET /api/vehicles?battery_max=20`.

## Documentation

| Document | Contenu |
|---|---|
| [docs/architecture.md](docs/architecture.md) | composants, rôle de chaque base, organisation du dépôt, choix |
| [docs/etl.md](docs/etl.md) | structure réelle des sources, règles de nettoyage, résilience |
| [docs/qualite.md](docs/qualite.md) | tests, couverture, exclusions justifiées, Quality Gate |
| [docs/ci-cd.md](docs/ci-cd.md) | workflow GitHub Actions, secrets requis, étapes du pipeline |
| [docs/deploiement.md](docs/deploiement.md) | VPS K3s, déploiement, mise à jour, **rollback** |
| [docs/cassandra.md](docs/cassandra.md) | keyspace RF=3, topologie, RF vs CL, protocole et résultats des tests |
| [docs/monitoring.md](docs/monitoring.md) | métriques, dashboard Grafana, alertes |

## Livrables

| Livrable | Où |
|---|---|
| Images Docker Hub | `docker.io/<DOCKERHUB_USER>/voltaire-api`, `docker.io/<DOCKERHUB_USER>/voltaire-dashboard` (tags `<version>-<commit>` + `latest`) |
| Démo | VPS sans port public : `VPS=deploy@<IP> scripts/tunnel.sh` → dashboard http://localhost:8080 (`/api/docs`), Grafana http://localhost:3000 |
| Preuves | [`docs/captures/`](docs/captures/) (dashboard sur le VPS, OpenAPI, SonarQube Quality Gate, Prometheus, état K8s/Cassandra) et rapports `docs/cassandra/resultats-*.md` |

## Code réutilisé

- `src/voltaire/sources/` reprend la logique des clients `starter/api/dott_api.py` et
  `weather_api.py` du starter kit EFREI (découverte multilingue GBFS, paramètres Open-Meteo),
  réécrite en classes injectables avec relances HTTP, lecture du `ttl` et du référentiel
  `vehicle_types`.
- `data/sample.json` (données **fictives** du starter) sert uniquement de fixture de test.
- Fond de carte © contributeurs OpenStreetMap ; données Dott (GBFS) et Open-Meteo (CC BY 4.0).
