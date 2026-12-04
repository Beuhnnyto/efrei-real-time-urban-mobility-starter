# Supervision technique (Prometheus / Grafana)

## Dashboard métier ≠ supervision technique

| | Dashboard métier (React) | Supervision (Grafana) |
|---|---|---|
| Public | opérateurs de flotte | équipe technique / astreinte |
| Question | « où sont les vélos à recharger ? » | « la plateforme fonctionne-t-elle ? » |
| Données | véhicules, batteries, météo (PG + Cassandra via l'API) | métriques des composants (Prometheus) |
| Exemple | 480 vélos < 20 %, zone n°1 à Monceau | API p95 = 40 ms, cassandra-2 DOWN, collecte vieille de 12 min |

## Collecte des métriques

[`k8s/monitoring/prometheus.yml`](../k8s/monitoring/prometheus.yml) :

| Job | Source | Métriques clés |
|---|---|---|
| `kubernetes-pods` | pods annotés `prometheus.io/scrape` (API) | `voltaire_http_requests_total{route,status}`, `voltaire_http_request_duration_seconds`, `voltaire_last_ingestion_age_seconds`, `voltaire_last_ingestion_vehicles{kind}`, `voltaire_fleet_critical_vehicles`, `voltaire_postgres_up`, `voltaire_cassandra_node_up{address}` |
| `kube-state-metrics` | état des objets Kubernetes | `kube_pod_status_ready`, `kube_statefulset_status_replicas_ready`, `kube_pod_container_status_restarts_total`, `kube_pod_container_resource_limits` |
| `kubernetes-cadvisor` | kubelet via l'API server | `container_memory_working_set_bytes`, `container_cpu_usage_seconds_total` |

Les métriques métier de collecte sont calculées par l'API à chaque scrape à partir de
`ingestion_runs` : le CronJob, éphémère, n'a pas besoin d'être scrapé. L'état de chaque nœud
Cassandra vient du driver de l'API (métadonnées gossip), complété par la readiness des pods
Cassandra (`nodetool status`) via kube-state-metrics.

## Dashboard Grafana « Voltaire — supervision technique »

Provisionné automatiquement (datasource + dashboard en ConfigMap,
[`k8s/monitoring/dashboards/voltaire-supervision.json`](../k8s/monitoring/dashboards/voltaire-supervision.json)) :

- **bandeau d'état** : instances API UP, âge de la dernière collecte (orange > 10 min, rouge
  > 15 min), nœuds Cassandra UP vus par le driver, réplicas Cassandra prêts, pods non prêts,
  PostgreSQL UP/DOWN ;
- **trafic** : requêtes/s par route, latence p95 par route, taux de 5xx ;
- **Cassandra** : frise d'état UP/DOWN par nœud (on y voit les scénarios de panne) ;
- **collecte** : véhicules valides/rejetés et véhicules critiques par collecte ;
- **ressources** : mémoire et CPU par pod, redémarrages sur 1 h.

## Alertes

[`k8s/monitoring/alerts.yml`](../k8s/monitoring/alerts.yml) (visibles dans Prometheus → *Alerts*) :

| Alerte | Déclencheur | Identifie |
|---|---|---|
| `VoltaireApiDown` | aucune instance API scrapée depuis 2 min | API indisponible |
| `VoltaireIngestionStale` | dernière collecte réussie > 15 min | pipeline bloqué / source en panne |
| `VoltaireHighErrorRate` | > 5 % de 5xx sur 5 min | dégradation (souvent une base) |
| `CassandraNodeDown` | un nœud vu DOWN par le driver depuis 1 min | **instance Cassandra non joignable** |
| `CassandraReplicasNotReady` | < 3 réplicas prêts depuis 2 min | nœud absent du StatefulSet |
| `PodNotReady` | un pod non prêt depuis 5 min | **pod indisponible** |
| `ContainerMemoryNearLimit` | > 90 % de la limite mémoire 10 min | **dégradation des ressources** / OOM imminent |

## Accès

- Grafana : `VPS=deploy@<IP> scripts/tunnel.sh` puis http://localhost:3000 (utilisateur `admin`, mot de passe du secret `grafana-admin`) ;
- Prometheus : `kubectl -n voltaire-monitoring port-forward svc/prometheus 9090` puis
  `http://localhost:9090` (non exposé publiquement).
