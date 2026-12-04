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

`station_information` / `station_status` décrivent ~13 200 **places de stationnement virtuelles**
(capacité le plus souvent 3) : Paris impose de garer les vélos en libre-service sur ces places.
`geofencing_zones` publie ~580 zones (zone de service, zones interdites, zones à vitesse limitée)
et `system_pricing_plans` le tarif (1 € + 0,35 €/min). Ces flux sont facultatifs : leur absence
rend la collecte `partial` sans la bloquer.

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

## Indicateurs dérivés (ce que le flux ne publie pas directement)

| Indicateur | Méthode | Limite |
|---|---|---|
| Désactivés / réservés | **non publiés** : Dott retire ces vélos du flux public ; l'interface affiche « non publié » au lieu d'un faux 0 | — |
| Départs / arrivées | identifiants présents à la collecte précédente et absents maintenant (départs), et l'inverse (arrivées), si la collecte précédente date de moins de 15 min | les identifiants GBFS changent après chaque trajet : un départ est une location **ou** un ramassage estimé |
| Places libres | chaque vélo est rattaché à la place la plus proche à moins de 25 m (grille ~55 m, 0,05 s pour 5 000 vélos) ; occupation plafonnée à la capacité | 89 % des vélos rattachés (mesuré) ; les autres sont « hors place » |
| Zones réglementées | la plus grande zone = zone de service (bornes strictes de la carte) ; `ride_allowed=false` = interdite ; vitesse < 20 km/h = limitée ; coordonnées arrondies à 1 m | — |
| Tournée de recharge | zones prioritaires ordonnées au plus proche voisin depuis la plus prioritaire, puis 2-opt ; distance à vol d'oiseau × 1,3 ; durée = trajet à 15 km/h + 1,5 min par batterie critique | estimation, pas un calcul d'itinéraire routier |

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
