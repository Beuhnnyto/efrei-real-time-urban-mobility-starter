# Pipeline ETL

Code : [`src/voltaire/pipeline.py`](../src/voltaire/pipeline.py),
[`src/voltaire/etl/transform.py`](../src/voltaire/etl/transform.py),
[`src/voltaire/etl/rules.py`](../src/voltaire/etl/rules.py).

## Structure réelle des sources (vérifiée le 04/12/2026)

**Dott GBFS 2.3** — `gbfs.json` est multilingue (`data.en.feeds[]`). Flux utilisés :

| Flux | Champs exploités |
|---|---|
| `free_bike_status` (`ttl: 300`) | `bike_id`, `vehicle_type_id`, `lat`, `lon`, `current_fuel_percent` (fraction 0–1), `current_range_meters`, `is_disabled`, `is_reserved`, `last_reported` (epoch s) |
| `vehicle_types` | `form_factor` (`bicycle`), `propulsion_type`, `max_range_meters` (100 000) |

Observation au moment du développement : ~4 850 vélos, un seul type (`dott_bicycle`), aucun
véhicule désactivé ni réservé publié (Dott retire probablement ces véhicules du flux public). Les
identifiants GBFS 2.x peuvent être **rotatifs** (protection de la vie privée) : l'historique par
véhicule est donc indicatif sur de longues périodes.

`station_information` / `station_status` décrivent des points virtuels, pas des stations
physiques : ils ne sont pas utilisés.

**Open-Meteo** — `current` : `temperature_2m`, `relative_humidity_2m`, `precipitation`,
`wind_speed_10m` pour le centre de Paris (48.8566, 2.3522).

## Étapes

1. **Extract** — session HTTP avec 3 relances exponentielles sur erreurs réseau et 429/5xx,
   timeout 20 s, respect de `Retry-After`. Le référentiel `vehicle_types` est optionnel.
2. **Transform** — `clean_vehicles()` (pandas), règles ci-dessous, rapport qualité.
3. **Load** — PostgreSQL (transaction : `DELETE` + `COPY` de l'état courant, journal du run),
   puis Cassandra (1 ligne agrégat flotte + 1 ligne par véhicule, écritures concurrentes).

## Règles de nettoyage et de normalisation

| Contrôle | Règle | Motif de rejet |
|---|---|---|
| Objet | chaque élément de `bikes` doit être un objet JSON | `not_an_object` |
| Identifiant | `bike_id` non vide | `missing_id` |
| Coordonnées | numériques | `invalid_coordinates` |
| Emprise | lat ∈ [48.75 ; 48.95], lon ∈ [2.15 ; 2.55] (Paris + petite couronne desservie) | `outside_service_area` |
| Statuts | `is_disabled`/`is_reserved` convertibles en booléen (`true`, `1`, `"false"`…) | `invalid_status` |
| Batterie | **échelle détectée par lot** : si toutes les valeurs ≤ 1 → fraction, ×100 ; sinon déjà en % | `battery_out_of_range` si < 0 ou > 100 |
| Autonomie | mètres → km (2 décimales) | `negative_range` |
| Date | epoch s → UTC ; absente → heure de collecte ; > maintenant + 5 min | `future_timestamp` |
| Fraîcheur | remontée plus vieille que 90 min → `is_stale = true` (conservée, signalée) | — |
| Doublons | même `bike_id` : on garde la remontée la plus récente | compté dans `duplicates` |

Valeurs manquantes conservées (`NULL`) : batterie ou autonomie absentes → classe `unknown`, exclues
des moyennes. Le rapport qualité (`raw_count`, `valid_count`, `rejected{motif: n}`, `duplicates`,
`battery_scale`) est stocké dans `ingestion_runs.quality` et exposé par `/api/ingestion/latest`
et par Prometheus.

> Pourquoi détecter l'échelle par lot et non par ligne ? Une valeur `1` est ambiguë (100 % en
> fraction, 1 % en pourcentage). Sur un lot de milliers de véhicules, la présence d'une seule
> valeur > 1 tranche sans ambiguïté.

## Règles métier

| Règle | Définition |
|---|---|
| Classe batterie | critique < 20 % ≤ faible < 40 % ≤ correct |
| **Disponibilité estimée** | `not is_disabled and not is_reserved` |
| Statut unique | `disabled` prime sur `reserved`, sinon `available` |
| Zone | cellule de grille de 0,005° (~550 m × 370 m) |

La disponibilité est une **estimation** à partir des indicateurs publiés : elle ne garantit pas
qu'un vélo soit louable (zone interdite, défaut non signalé, remontée périmée…). Le dashboard le
rappelle en pied de page.

## Résilience

| Situation | Résultat de la collecte | Effet |
|---|---|---|
| Dott injoignable / JSON invalide / `data.bikes` absent | `failed` | état courant précédent conservé |
| Aucun véhicule valide | `failed` | idem (évite un écran vide) |
| Open-Meteo indisponible | `partial` | véhicules chargés, météo `NULL` |
| Cassandra indisponible | `partial` | PG à jour, historique manquant pour ce créneau |
| Écritures véhicule perdues (timeouts) | `partial` | nombre perdu journalisé |

## Fréquence

- Kubernetes : CronJob `*/5 * * * *`, `concurrencyPolicy: Forbid`, `activeDeadlineSeconds: 240`.
- docker compose : `voltaire collect --loop`, qui attend `max(60 s, ttl du flux)` entre deux
  collectes et ne s'arrête jamais sur une erreur.
