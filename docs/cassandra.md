# Cassandra : réplication RF=3 et niveaux de cohérence

## Déploiement

[`k8s/base/cassandra.yaml`](../k8s/base/cassandra.yaml) :

- **StatefulSet `cassandra`, 3 réplicas** ⇒ 3 nœuds Cassandra distincts (`cassandra-0..2`), chacun
  avec **son propre PVC** de 5 Gi (`volumeClaimTemplates`, classe `local-path` de K3s) ;
- **Service headless** `cassandra` (`clusterIP: None`) : chaque nœud est adressable par
  `cassandra-N.cassandra.voltaire.svc.cluster.local` ; `publishNotReadyAddresses: true` pour que
  le seed (`cassandra-0`) soit résoluble avant d'être « prêt » ;
- `podManagementPolicy: OrderedReady` : les nœuds rejoignent l'anneau l'un après l'autre (Cassandra
  refuse les bootstraps simultanés) ;
- readiness = « ce nœud se voit `UN` (Up/Normal) dans `nodetool status` » ; `preStop: nodetool drain`
  pour un arrêt propre ; PodDisruptionBudget `maxUnavailable: 1` (QUORUM préservé lors d'une
  maintenance) ; anti-affinité préférentielle par hôte pour un cluster multi-machines ;
- snitch `GossipingPropertyFileSnitch`, datacenter `dc1`, rack `rack1`, heap 512 Mo par nœud ;
- NetworkPolicy : seuls l'API, le collecteur (9042) et les autres nœuds (7000) peuvent joindre
  Cassandra.

Sur un VPS unique, les trois nœuds tournent sur la même machine : la réplication est réelle (3
processus, 3 volumes, 3 copies de chaque donnée) mais ne protège pas d'une panne de la machine
elle-même. Sur un cluster de 3 VPS, l'anti-affinité répartit les nœuds automatiquement.

## Keyspace

Créé par `voltaire init-db` (initContainer de l'API, idempotent) :

```sql
CREATE KEYSPACE IF NOT EXISTS voltaire
  WITH replication = {'class': 'NetworkTopologyStrategy', 'dc1': 3};
```

`NetworkTopologyStrategy` plutôt que `SimpleStrategy` : c'est la stratégie recommandée en
production, elle place les réplicas en tenant compte des racks/datacenters et permet d'ajouter un
second datacenter sans migration.

| Table | Clé de partition | Clustering | Usage |
|---|---|---|---|
| `fleet_snapshots_by_day` | `day` | `captured_at DESC` | séries temporelles du dashboard (~288 lignes/jour) |
| `vehicle_snapshots_by_day` | `(vehicle_id, day)` | `captured_at DESC` | historique d'un vélo (popup carte), TTL 7 j |
| `consistency_lab` | `probe` | `attempt` | banc d'essai des niveaux de cohérence |

Partitionner par jour borne la taille des partitions (pas de partition « infinie ») ; les
lectures sur une période interrogent une partition par jour (`days_between`).

## RF ≠ CL

- **Facteur de réplication (RF)** — propriété du **keyspace** : *combien de copies* de chaque
  donnée existent dans le cluster. RF=3 ⇒ chaque ligne vit sur 3 nœuds.
- **Niveau de cohérence (CL)** — propriété de **chaque requête** : *combien de réplicas doivent
  répondre* pour que le coordinateur considère la lecture/écriture réussie.

| CL (RF=3) | Réplicas requis | Tolère | Commentaire |
|---|---|---|---|
| `ONE` | 1 | 2 nœuds perdus | rapide, peut lire une valeur périmée |
| `QUORUM` | ⌊3/2⌋+1 = 2 | 1 nœud perdu | `W + R = 4 > RF` ⇒ toute lecture QUORUM voit la dernière écriture QUORUM |
| `ALL` | 3 | aucun | cohérence maximale, disponibilité minimale |

Une écriture à `ONE` est quand même envoyée aux 3 réplicas : le CL ne dit que combien
d'acquittements on attend. Les réplicas absents sont rattrapés par le **hinted handoff** (le
coordinateur garde un « hint » et le rejoue au retour du nœud), le **read repair** et
`nodetool repair`.

Choix applicatifs de Voltaire : agrégats flotte en `LOCAL_QUORUM` (écriture et lecture : les
graphiques restent justes avec un nœud perdu) ; historique véhicule en `LOCAL_ONE` (gros volume,
perte d'un point tolérable). Les niveaux de cohérence ne remplacent pas une stratégie de gestion
des conflits : Cassandra applique « la dernière écriture gagne » (horodatage), ce qui convient ici
car chaque collecte écrit des lignes nouvelles (pas de mises à jour concurrentes d'une même
cellule).

## Protocole de test

Le script [`scripts/cassandra-scenarios.sh`](../scripts/cassandra-scenarios.sh) rejoue les 5
scénarios et écrit un rapport Markdown horodaté dans `docs/cassandra/` (commande exécutée, état des
nœuds, niveau, résultat). Les essais sont faits par `voltaire lab` (dans le pod API, via le driver
Python) : pour chaque W ∈ {ONE, QUORUM, ALL}, il écrit une valeur unique puis la relit avec
chaque R ∈ {ONE, QUORUM, ALL}, en notant succès/échec, type d'erreur, latence et fraîcheur.

```bash
export KUBECONFIG=~/.kube/voltaire-vps   # ou tunnel SSH, cf. deploiement.md
scripts/cassandra-scenarios.sh            # les 5 scénarios (~20 min)
SCENARIOS="5" scripts/cassandra-scenarios.sh docs/cassandra/s5.md   # un seul scénario
```

| # | Mise en situation | Commande |
|---|---|---|
| 1 | cluster sain | — |
| 2 | 1 nœud indisponible | `kubectl -n voltaire scale sts/cassandra --replicas=2` (arrêt de cassandra-2, PVC conservé) |
| 3 | retour du nœud | `scale --replicas=3`, `nodetool listpendinghints`, `nodetool repair -full`, relecture en ALL |
| 4 | 2 nœuds indisponibles | `scale --replicas=1` (seul cassandra-0 reste) |
| 5 | cohérence | lecture périmée provoquée (hinted handoff désactivé, pairs isolés par `nodetool disablegossip`), lecture QUORUM, puis `nodetool repair` |

Réduire le StatefulSet arrête réellement les processus Cassandra des nœuds supérieurs sans les
retirer de l'anneau (ils apparaissent `DN`), exactement comme une panne ; le PVC conservé permet
au nœud de revenir avec ses données.

## Résultats attendus et interprétation

| Scénario | Écriture ONE | Écriture QUORUM | Écriture ALL | Lecture ONE | Lecture QUORUM | Lecture ALL |
|---|---|---|---|---|---|---|
| 1 — 3/3 UP | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 2 — 2/3 UP | ✅ | ✅ | ❌ `Unavailable` | ✅ | ✅ | ❌ |
| 4 — 1/3 UP | ✅ | ❌ | ❌ | ✅ | ❌ | ❌ |

- **Scénario 2** : il reste 2 réplicas ⇒ ONE et QUORUM sont satisfaits, ALL ne peut pas l'être et
  le coordinateur refuse *avant* d'écrire (`Unavailable`, pas `Timeout`). C'est le compromis
  disponibilité/cohérence : QUORUM est le meilleur réglage pour un cluster RF=3.
- **Scénario 3** : au retour, les hints accumulés sont rejoués ; après `repair`, une lecture en ALL
  réussit et renvoie les valeurs écrites pendant la panne : les réplicas ont convergé.
- **Scénario 4** : un seul réplica ⇒ seul ONE fonctionne. Les écritures acceptées en ONE ne sont
  durables que sur un nœud jusqu'au retour des autres.
- **Scénario 5** : sans hinted handoff, cassandra-2 revient avec l'ancienne valeur `v1`. Isolé de
  ses pairs, il lit `v1` en ONE (**lecture périmée**). Une lecture QUORUM renvoie `v2` (horodatage
  le plus récent). Le read repair ne corrige que les réplicas consultés : si la lecture QUORUM a
  interrogé les deux réplicas à jour, cassandra-2 garde `v1` ; seul `nodetool repair`
  (anti-entropie) garantit la convergence, après quoi cassandra-2 lit `v2`. On voit concrètement
  pourquoi `R + W > RF` est la condition d'une cohérence forte, et pourquoi on planifie des repairs.

Les rapports de campagne sont rangés dans [`docs/cassandra/`](cassandra/) :

- **[`resultats-vps-20261204-1130.md`](cassandra/resultats-vps-20261204-1130.md)** : campagne de référence, exécutée sur le cluster K3s du VPS,
  avec interprétation ;
- [`repetition-locale-k3s.md`](cassandra/repetition-locale-k3s.md) : répétition préalable sur un
  K3s local. Elle illustre un cas que le VPS n'a pas reproduit : un read repair qui ne corrige pas
  le réplica périmé, faute de l'avoir consulté.
