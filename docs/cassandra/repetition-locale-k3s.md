# Résultats des scénarios Cassandra — 20261204-1030

- Contexte kubectl : `default`
- Image API : `local/voltaire-api:1.0.0-2797e08`
- Identifiant de campagne (préfixe des sondes) : `run1796376654`

## Configuration

```console
$ cql cassandra-0 DESCRIBE KEYSPACE voltaire

CREATE KEYSPACE voltaire WITH replication = {'class': 'NetworkTopologyStrategy', 'dc1': '3'}  AND durable_writes = true;

CREATE TABLE voltaire.consistency_lab (
    probe text,
    attempt int,
    value text,
    written_at timestamp,
    written_with text,
    PRIMARY KEY (probe, attempt)
) WITH CLUSTERING ORDER BY (attempt ASC)
    AND additional_write_policy = '99p'
    AND bloom_filter_fp_chance = 0.01
    AND caching = {'keys': 'ALL', 'rows_per_partition': 'NONE'}
    AND cdc = false
    AND comment = ''
    AND compaction = {'class': 'org.apache.cassandra.db.compaction.SizeTieredCompactionStrategy', 'max_threshold': '32', 'min_threshold': '4'}
    AND compression = {'chunk_length_in_kb': '16', 'class': 'org.apache.cassandra.io.compress.LZ4Compressor'}
    AND memtable = 'default'
    AND crc_check_chance = 1.0
    AND default_time_to_live = 0
    AND extensions = {}
    AND gc_grace_seconds = 864000
    AND max_index_interval = 2048
    AND memtable_flush_period_in_ms = 0
    AND min_index_interval = 128
    AND read_repair = 'BLOCKING'
    AND speculative_retry = '99p';

CREATE TABLE voltaire.fleet_snapshots_by_day (
    day date,
    captured_at timestamp,
    available int,
    avg_battery_pct float,
    avg_range_km float,
    critical int,
    disabled int,
    humidity_pct float,
    precipitation_mm float,
    reserved int,
    run_id bigint,
    stale int,
    temperature_c float,
    total int,
    wind_kmh float,
    PRIMARY KEY (day, captured_at)
) WITH CLUSTERING ORDER BY (captured_at DESC)
    AND additional_write_policy = '99p'
    AND bloom_filter_fp_chance = 0.01
    AND caching = {'keys': 'ALL', 'rows_per_partition': 'NONE'}
    AND cdc = false
    AND comment = ''
    AND compaction = {'class': 'org.apache.cassandra.db.compaction.SizeTieredCompactionStrategy', 'max_threshold': '32', 'min_threshold': '4'}
    AND compression = {'chunk_length_in_kb': '16', 'class': 'org.apache.cassandra.io.compress.LZ4Compressor'}
    AND memtable = 'default'
    AND crc_check_chance = 1.0
    AND default_time_to_live = 0
    AND extensions = {}
    AND gc_grace_seconds = 864000
    AND max_index_interval = 2048
    AND memtable_flush_period_in_ms = 0
    AND min_index_interval = 128
    AND read_repair = 'BLOCKING'
    AND speculative_retry = '99p';

CREATE TABLE voltaire.vehicle_snapshots_by_day (
    vehicle_id text,
    day date,
    captured_at timestamp,
    battery_pct float,
    lat double,
    lon double,
    range_km float,
    status text,
    PRIMARY KEY ((vehicle_id, day), captured_at)
) WITH CLUSTERING ORDER BY (captured_at DESC)
    AND additional_write_policy = '99p'
    AND bloom_filter_fp_chance = 0.01
    AND caching = {'keys': 'ALL', 'rows_per_partition': 'NONE'}
    AND cdc = false
    AND comment = ''
    AND compaction = {'class': 'org.apache.cassandra.db.compaction.SizeTieredCompactionStrategy', 'max_threshold': '32', 'min_threshold': '4'}
    AND compression = {'chunk_length_in_kb': '16', 'class': 'org.apache.cassandra.io.compress.LZ4Compressor'}
    AND memtable = 'default'
    AND crc_check_chance = 1.0
    AND default_time_to_live = 0
    AND extensions = {}
    AND gc_grace_seconds = 864000
    AND max_index_interval = 2048
    AND memtable_flush_period_in_ms = 0
    AND min_index_interval = 128
    AND read_repair = 'BLOCKING'
    AND speculative_retry = '99p';
```

```console
$ k exec cassandra-0 -c cassandra -- nodetool describecluster
Cluster Information:
	Name: voltaire
	Snitch: org.apache.cassandra.locator.GossipingPropertyFileSnitch
	DynamicEndPointSnitch: enabled
	Partitioner: org.apache.cassandra.dht.Murmur3Partitioner
	Schema versions:
		2f712ecd-0929-338f-8e8d-6c512519d177: [10.42.0.20, 10.42.0.37, 10.42.0.40]

Stats for all nodes:
	Live: 3
	Joining: 0
	Moving: 0
	Leaving: 0
	Unreachable: 0

Data Centers: 
	dc1 #Nodes: 3 #Down: 0

Database versions:
	4.1.10: [10.42.0.20:7000, 10.42.0.37:7000, 10.42.0.40:7000]

Keyspaces:
	system_traces -> Replication class: SimpleStrategy {replication_factor=2}
	system_distributed -> Replication class: SimpleStrategy {replication_factor=3}
	system_auth -> Replication class: SimpleStrategy {replication_factor=1}
	voltaire -> Replication class: NetworkTopologyStrategy {dc1=3}
	system_schema -> Replication class: LocalStrategy {}
	system -> Replication class: LocalStrategy {}
```

```console
$ k exec cassandra-0 -c cassandra -- nodetool getendpoints voltaire consistency_lab run1796376654-s1
10.42.0.20
10.42.0.37
10.42.0.40
```

## Scénario 1 — cluster sain (3 nœuds UP)

```console
$ k exec cassandra-0 -c cassandra -- nodetool status voltaire
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
UN  10.42.0.40  1.52 MiB    16      100.0%            62e6e4f3-cd4a-4953-87aa-678c6f94c10a  rack1
UN  10.42.0.37  783.57 KiB  16      100.0%            e6957698-bdf2-42e4-98ad-a7eed0a1b84c  rack1
UN  10.42.0.20  117.69 KiB  16      100.0%            748ca3e6-9fa4-4b0c-8cc1-bc7d2bceea30  rack1

```

### Scénario 1 — cluster sain

_Exécuté le 2026-12-04 09:30:58 UTC — nœuds vus UP par le driver : 3/3 (10.42.0.20 UP, 10.42.0.37 UP, 10.42.0.40 UP)_

| Opération | W | R | Résultat | Latence (ms) | Valeur fraîche ? | Erreur |
|---|---|---|---|---|---|---|
| write | ONE | — | ✅ OK | 1.8 | — |  |
| read | ONE | ONE | ✅ OK | 2.7 | oui |  |
| read | ONE | QUORUM | ✅ OK | 2.8 | oui |  |
| read | ONE | ALL | ✅ OK | 2.8 | oui |  |
| write | QUORUM | — | ✅ OK | 2.3 | — |  |
| read | QUORUM | ONE | ✅ OK | 2.5 | oui |  |
| read | QUORUM | QUORUM | ✅ OK | 2.4 | oui |  |
| read | QUORUM | ALL | ✅ OK | 3.1 | oui |  |
| write | ALL | — | ✅ OK | 1.9 | — |  |
| read | ALL | ONE | ✅ OK | 1.6 | oui |  |
| read | ALL | QUORUM | ✅ OK | 2.3 | oui |  |
| read | ALL | ALL | ✅ OK | 2.5 | oui |  |


## Scénario 2 — un nœud indisponible

Arrêt de cassandra-2 : `kubectl -n voltaire scale statefulset/cassandra --replicas=2` (le PVC est conservé).

```console
$ k exec cassandra-0 -c cassandra -- nodetool status voltaire
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
DN  10.42.0.40  1.52 MiB    16      100.0%            62e6e4f3-cd4a-4953-87aa-678c6f94c10a  rack1
UN  10.42.0.37  783.57 KiB  16      100.0%            e6957698-bdf2-42e4-98ad-a7eed0a1b84c  rack1
UN  10.42.0.20  117.69 KiB  16      100.0%            748ca3e6-9fa4-4b0c-8cc1-bc7d2bceea30  rack1

```

### Scénario 2 — 1 nœud DOWN

_Exécuté le 2026-12-04 09:31:25 UTC — nœuds vus UP par le driver : 3/3 (10.42.0.20 UP, 10.42.0.37 UP, 10.42.0.40 UP)_

| Opération | W | R | Résultat | Latence (ms) | Valeur fraîche ? | Erreur |
|---|---|---|---|---|---|---|
| write | ONE | — | ✅ OK | 1.5 | — |  |
| read | ONE | ONE | ✅ OK | 4.1 | oui |  |
| read | ONE | QUORUM | ✅ OK | 2.0 | oui |  |
| read | ONE | ALL | ❌ échec | 5.2 | — | Unavailable (requis 3, vivants 2) |
| write | QUORUM | — | ✅ OK | 1.6 | — |  |
| read | QUORUM | ONE | ✅ OK | 1.3 | oui |  |
| read | QUORUM | QUORUM | ✅ OK | 1.9 | oui |  |
| read | QUORUM | ALL | ❌ échec | 1.8 | — | Unavailable (requis 3, vivants 2) |
| write | ALL | — | ❌ échec | 1.7 | — | Unavailable (requis 3, vivants 2) |
| read | ALL | ONE | ✅ OK | 1.9 | **non** |  |
| read | ALL | QUORUM | ✅ OK | 1.4 | **non** |  |
| read | ALL | ALL | ❌ échec | 1.6 | — | Unavailable (requis 3, vivants 2) |


## Scénario 3 — retour du nœud et convergence

Redémarrage : `kubectl -n voltaire scale statefulset/cassandra --replicas=3`.

```console
$ k exec cassandra-0 -c cassandra -- nodetool status voltaire
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
UN  10.42.0.46  2 MiB       16      100.0%            62e6e4f3-cd4a-4953-87aa-678c6f94c10a  rack1
UN  10.42.0.37  761.56 KiB  16      100.0%            e6957698-bdf2-42e4-98ad-a7eed0a1b84c  rack1
UN  10.42.0.20  128.5 KiB   16      100.0%            748ca3e6-9fa4-4b0c-8cc1-bc7d2bceea30  rack1

```

Hints en attente de rejeu (écritures manquées par cassandra-2 pendant la panne) :

```console
$ k exec cassandra-0 -c cassandra -- nodetool listpendinghints
This node does not have any pending hints
```

```console
$ k exec cassandra-2 -c cassandra -- nodetool repair -full voltaire consistency_lab
[2026-12-04 09:33:01,672] Starting repair command #1 (b30b1600-efc5-11f1-a449-d9f313b475bc), repairing keyspace voltaire with repair options (parallelism: parallel, primary range: false, incremental: false, job threads: 1, ColumnFamilies: [consistency_lab], dataCenters: [], hosts: [], previewKind: NONE, # of ranges: 48, pull repair: false, force repair: false, optimise streams: false, ignore unreplicated keyspaces: false, repairPaxos: true, paxosOnly: false)
[2026-12-04 09:33:02,006] Repair session b3117ea0-efc5-11f1-a449-d9f313b475bc for range [(8190589994757318075,8555183153729467957], (-3387554857905550788,-2934035273467718054], (-5777311463333285402,-5445804119710334106], (408569869899656392,713159637823532935], (7810908233197942825,8190589994757318075], (-503209567152540993,-22756054887360705], (-5445804119710334106,-4950465006595172131], (-4285956304417914056,-4005535889807750866], (-4005535889807750866,-3623824798115672820], (713159637823532935,1122865334297317385], (-8477519778128646412,-8077306462703466113], (1373854762360445034,1792532445271134593], (6155164664903786946,6552487517252499737], (7577292297335979293,7810908233197942825], (8555183153729467957,8845208879873347192], (-1098511936112940244,-503209567152540993], (8845208879873347192,-9175248692555075033], (4943484318231805801,5311827509858581119], (7212444542241203999,7577292297335979293], (-2934035273467718054,-2561472398445321281], (5311827509858581119,5593421246544160702], (-6767670349051438932,-6290180767201495863], (-6290180767201495863,-5777311463333285402], (6552487517252499737,6944308473862845170], (-8744237211624406949,-8477519778128646412], (-4950465006595172131,-4645975449049203822], (-4645975449049203822,-4285956304417914056], (4003416694030262064,4527846658660165921], (-3623824798115672820,-3387554857905550788], (-7019749778013417554,-6767670349051438932], (1122865334297317385,1373854762360445034], (2542809685539459413,3036052450951726565], (4527846658660165921,4943484318231805801], (5593421246544160702,6155164664903786946], (-2323213868132487392,-1916183868725291038], (-22756054887360705,408569869899656392], (3591933485868650501,4003416694030262064], (-2561472398445321281,-2323213868132487392], (2240103785169014979,2542809685539459413], (-9175248692555075033,-8744237211624406949], (-1423345859055426289,-1098511936112940244], (1792532445271134593,2240103785169014979], (-8077306462703466113,-7825046865980397149], (3036052450951726565,3591933485868650501], (-7825046865980397149,-7381477877893708123], (-1916183868725291038,-1423345859055426289], (6944308473862845170,7212444542241203999], (-7381477877893708123,-7019749778013417554]] finished (progress: 57%)
[2026-12-04 09:33:02,008] Repair completed successfully
[2026-12-04 09:33:02,012] Repair command #1 finished in 0 seconds
[2026-12-04 09:33:02,018] condition satisfied queried for parent session status and discovered repair completed.
[2026-12-04 09:33:02,018] Repair completed successfully
```

Relecture en ALL (les 3 réplicas doivent répondre) des valeurs écrites pendant la panne :

```console
$ cql cassandra-2 CONSISTENCY ALL; SELECT attempt, value, written_with FROM voltaire.consistency_lab WHERE probe = 'run1796376654-s2';
Consistency level set to ALL.

 attempt | value         | written_with
---------+---------------+--------------
       0 |    ONE-cfaf51 |          ONE
       1 | QUORUM-1339e0 |       QUORUM

(2 rows)
```

## Scénario 4 — deux nœuds indisponibles

Arrêt de cassandra-1 et cassandra-2 : `kubectl -n voltaire scale statefulset/cassandra --replicas=1`.

```console
$ k exec cassandra-0 -c cassandra -- nodetool status voltaire
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
DN  10.42.0.46  2 MiB       16      100.0%            62e6e4f3-cd4a-4953-87aa-678c6f94c10a  rack1
DN  10.42.0.37  761.56 KiB  16      100.0%            e6957698-bdf2-42e4-98ad-a7eed0a1b84c  rack1
UN  10.42.0.20  133.91 KiB  16      100.0%            748ca3e6-9fa4-4b0c-8cc1-bc7d2bceea30  rack1

```

### Scénario 4 — 2 nœuds DOWN

_Exécuté le 2026-12-04 09:33:47 UTC — nœuds vus UP par le driver : 1/3 (10.42.0.20 UP, 10.42.0.37 DOWN, 10.42.0.46 DOWN)_

| Opération | W | R | Résultat | Latence (ms) | Valeur fraîche ? | Erreur |
|---|---|---|---|---|---|---|
| write | ONE | — | ✅ OK | 1.3 | — |  |
| read | ONE | ONE | ✅ OK | 1.5 | oui |  |
| read | ONE | QUORUM | ❌ échec | 0.9 | — | NoHostAvailable ← Unavailable (requis 2, vivants 1) |
| read | ONE | ALL | ❌ échec | 0.6 | — | NoHostAvailable ← Unavailable (requis 3, vivants 1) |
| write | QUORUM | — | ❌ échec | 0.6 | — | NoHostAvailable ← Unavailable (requis 2, vivants 1) |
| read | QUORUM | ONE | ✅ OK | 0.8 | **non** |  |
| read | QUORUM | QUORUM | ❌ échec | 0.6 | — | NoHostAvailable ← Unavailable (requis 2, vivants 1) |
| read | QUORUM | ALL | ❌ échec | 0.6 | — | NoHostAvailable ← Unavailable (requis 3, vivants 1) |
| write | ALL | — | ❌ échec | 0.6 | — | NoHostAvailable ← Unavailable (requis 3, vivants 1) |
| read | ALL | ONE | ✅ OK | 0.9 | **non** |  |
| read | ALL | QUORUM | ❌ échec | 0.7 | — | NoHostAvailable ← Unavailable (requis 2, vivants 1) |
| read | ALL | ALL | ❌ échec | 0.7 | — | NoHostAvailable ← Unavailable (requis 3, vivants 1) |


```console
$ k exec cassandra-0 -c cassandra -- nodetool status voltaire
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
UN  10.42.0.48  2.08 MiB    16      100.0%            62e6e4f3-cd4a-4953-87aa-678c6f94c10a  rack1
UN  10.42.0.47  1.57 MiB    16      100.0%            e6957698-bdf2-42e4-98ad-a7eed0a1b84c  rack1
UN  10.42.0.20  123.09 KiB  16      100.0%            748ca3e6-9fa4-4b0c-8cc1-bc7d2bceea30  rack1

```

## Scénario 5 — cohérence : lecture périmée puis read repair

_Rejoué seul (`SCENARIOS=5`, campagne 20261204-1041) après correction d'une collision de clé dans le script : la matrice finale réutilisait la clé de la démonstration._

Démonstration contrôlée en 3 temps sur la sonde `run1796377261-s5` :
1. v1 écrit en ALL ; cassandra-2 arrêté ; v2 écrit en ONE avec hinted handoff désactivé
   (cassandra-2 ne recevra jamais v2 par rattrapage automatique) ;
2. cassandra-2 revient ; ses pairs sont isolés (`nodetool disablegossip`) pour qu'il ne
   puisse lire QUE sa propre copie ;
3. lecture QUORUM (cluster complet) puis nouvelle lecture isolée.

```console
$ cql cassandra-0 CONSISTENCY ALL; INSERT INTO voltaire.consistency_lab (probe, attempt, value, written_with) VALUES ('run1796377261-s5', 0, 'v1', 'ALL');
Consistency level set to ALL.
```

```console
$ k exec cassandra-0 -c cassandra -- nodetool disablehandoff
```

```console
$ k exec cassandra-1 -c cassandra -- nodetool disablehandoff
```

```console
$ cql cassandra-0 CONSISTENCY ONE; INSERT INTO voltaire.consistency_lab (probe, attempt, value, written_with) VALUES ('run1796377261-s5', 0, 'v2', 'ONE');
Consistency level set to ONE.
```

```console
$ cql cassandra-0 CONSISTENCY ONE; SELECT value, writetime(value) FROM voltaire.consistency_lab WHERE probe = 'run1796377261-s5' AND attempt = 0;
Consistency level set to ONE.

 value | writetime(value)
-------+------------------
    v2 | 1796377291590567

(1 rows)
```

```console
$ k exec cassandra-0 -c cassandra -- nodetool enablehandoff
```

```console
$ k exec cassandra-1 -c cassandra -- nodetool enablehandoff
```

**a) cassandra-2 isolé, lecture ONE** (seule sa copie est lisible) :

```console
$ k exec cassandra-2 -c cassandra -- nodetool status voltaire
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
UN  10.42.0.52  1.71 MiB    16      100.0%            62e6e4f3-cd4a-4953-87aa-678c6f94c10a  rack1
DN  10.42.0.47  1.56 MiB    16      100.0%            e6957698-bdf2-42e4-98ad-a7eed0a1b84c  rack1
DN  10.42.0.20  150.86 KiB  16      100.0%            748ca3e6-9fa4-4b0c-8cc1-bc7d2bceea30  rack1

```

```console
$ cql cassandra-2 CONSISTENCY ONE; SELECT value, writetime(value) FROM voltaire.consistency_lab WHERE probe = 'run1796377261-s5' AND attempt = 0;
Consistency level set to ONE.

 value | writetime(value)
-------+------------------
    v1 | 1796377264579515

(1 rows)
```

**b) cluster complet, lecture QUORUM coordonnée par cassandra-2** (2 réplicas comparés, le plus récent gagne, read repair) :

```console
$ cql cassandra-2 CONSISTENCY QUORUM; SELECT value, writetime(value) FROM voltaire.consistency_lab WHERE probe = 'run1796377261-s5' AND attempt = 0;
Consistency level set to QUORUM.

 value | writetime(value)
-------+------------------
    v2 | 1796377291590567

(1 rows)
```

**c) cassandra-2 de nouveau isolé, lecture ONE** (sa copie a-t-elle été réparée ?) :

```console
$ cql cassandra-2 CONSISTENCY ONE; SELECT value, writetime(value) FROM voltaire.consistency_lab WHERE probe = 'run1796377261-s5' AND attempt = 0;
Consistency level set to ONE.

 value | writetime(value)
-------+------------------
    v1 | 1796377264579515

(1 rows)
```

**d) anti-entropie : `nodetool repair` puis lecture isolée** (convergence garantie) :

```console
$ k exec cassandra-2 -c cassandra -- nodetool repair -full voltaire consistency_lab
[2026-12-04 09:44:24,938] Starting repair command #1 (4a4d3420-efc7-11f1-8906-d32f71c8dbbc), repairing keyspace voltaire with repair options (parallelism: parallel, primary range: false, incremental: false, job threads: 1, ColumnFamilies: [consistency_lab], dataCenters: [], hosts: [], previewKind: NONE, # of ranges: 48, pull repair: false, force repair: false, optimise streams: false, ignore unreplicated keyspaces: false, repairPaxos: true, paxosOnly: false)
[2026-12-04 09:44:25,556] Repair session 4a559890-efc7-11f1-8906-d32f71c8dbbc for range [(8190589994757318075,8555183153729467957], (-3387554857905550788,-2934035273467718054], (-5777311463333285402,-5445804119710334106], (408569869899656392,713159637823532935], (7810908233197942825,8190589994757318075], (-503209567152540993,-22756054887360705], (-5445804119710334106,-4950465006595172131], (-4285956304417914056,-4005535889807750866], (-4005535889807750866,-3623824798115672820], (713159637823532935,1122865334297317385], (-8477519778128646412,-8077306462703466113], (1373854762360445034,1792532445271134593], (6155164664903786946,6552487517252499737], (7577292297335979293,7810908233197942825], (8555183153729467957,8845208879873347192], (-1098511936112940244,-503209567152540993], (8845208879873347192,-9175248692555075033], (4943484318231805801,5311827509858581119], (7212444542241203999,7577292297335979293], (-2934035273467718054,-2561472398445321281], (5311827509858581119,5593421246544160702], (-6767670349051438932,-6290180767201495863], (-6290180767201495863,-5777311463333285402], (6552487517252499737,6944308473862845170], (-8744237211624406949,-8477519778128646412], (-4950465006595172131,-4645975449049203822], (-4645975449049203822,-4285956304417914056], (4003416694030262064,4527846658660165921], (-3623824798115672820,-3387554857905550788], (-7019749778013417554,-6767670349051438932], (1122865334297317385,1373854762360445034], (2542809685539459413,3036052450951726565], (4527846658660165921,4943484318231805801], (5593421246544160702,6155164664903786946], (-2323213868132487392,-1916183868725291038], (-22756054887360705,408569869899656392], (3591933485868650501,4003416694030262064], (-2561472398445321281,-2323213868132487392], (2240103785169014979,2542809685539459413], (-9175248692555075033,-8744237211624406949], (-1423345859055426289,-1098511936112940244], (1792532445271134593,2240103785169014979], (-8077306462703466113,-7825046865980397149], (3036052450951726565,3591933485868650501], (-7825046865980397149,-7381477877893708123], (-1916183868725291038,-1423345859055426289], (6944308473862845170,7212444542241203999], (-7381477877893708123,-7019749778013417554]] finished (progress: 57%)
[2026-12-04 09:44:25,558] Repair completed successfully
[2026-12-04 09:44:25,562] Repair command #1 finished in 0 seconds
[2026-12-04 09:44:25,567] condition satisfied queried for parent session status and discovered repair completed.
[2026-12-04 09:44:25,568] Repair completed successfully
```

```console
$ cql cassandra-2 CONSISTENCY ONE; SELECT value, writetime(value) FROM voltaire.consistency_lab WHERE probe = 'run1796377261-s5' AND attempt = 0;
Consistency level set to ONE.

 value | writetime(value)
-------+------------------
    v2 | 1796377291590567

(1 rows)
```

### Scénario 5 — matrice W x R sur cluster rétabli

_Exécuté le 2026-12-04 09:45:09 UTC — nœuds vus UP par le driver : 3/3 (10.42.0.20 UP, 10.42.0.47 UP, 10.42.0.52 UP)_

| Opération | W | R | Résultat | Latence (ms) | Valeur fraîche ? | Erreur |
|---|---|---|---|---|---|---|
| write | ONE | — | ✅ OK | 1.3 | — |  |
| read | ONE | ONE | ✅ OK | 6.4 | oui |  |
| read | ONE | QUORUM | ✅ OK | 2.2 | oui |  |
| read | ONE | ALL | ✅ OK | 2.7 | oui |  |
| write | QUORUM | — | ✅ OK | 2.0 | — |  |
| read | QUORUM | ONE | ✅ OK | 1.7 | oui |  |
| read | QUORUM | QUORUM | ✅ OK | 2.6 | oui |  |
| read | QUORUM | ALL | ✅ OK | 2.7 | oui |  |
| write | ALL | — | ✅ OK | 1.5 | — |  |
| read | ALL | ONE | ✅ OK | 2.2 | oui |  |
| read | ALL | QUORUM | ✅ OK | 2.5 | oui |  |
| read | ALL | ALL | ✅ OK | 2.6 | oui |  |


_Fin de campagne : 2026-12-04 10:45:09_

## Interprétation

> Répétition sur un K3s local (K3s v1.36.7 dans Docker, 3 nœuds Cassandra 4.1.10 sur une même
> machine). **À rejouer sur le cluster VPS** pour le rendu : `scripts/cassandra-scenarios.sh`.

| Scénario | Nœuds UP | Observé | Explication |
|---|---|---|---|
| 1 | 3/3 | 12/12 opérations OK, toutes les lectures fraîches | tous les réplicas répondent, quel que soit le niveau |
| 2 | 2/3 | ONE et QUORUM OK ; toute opération en ALL échoue en `Unavailable (requis 3, vivants 2)` | le coordinateur sait *avant* d'exécuter qu'il ne peut pas réunir 3 réplicas : il refuse (pas de timeout, rien n'est écrit) |
| 3 | 3/3 | `repair` OK, relecture **en ALL** des valeurs écrites pendant la panne réussie | le nœud revenu a été resynchronisé (hints rejoués au retour, puis repair) : les 3 réplicas sont d'accord |
| 4 | 1/3 | seul ONE fonctionne ; QUORUM/ALL : `Unavailable (requis 2/3, vivants 1)` | un seul réplica vivant. Le driver essaie les autres coordinateurs (d'où l'enveloppe `NoHostAvailable`) |
| 5a | cassandra-2 isolé | lecture ONE = **v1** (périmée) | v2 a été écrit en ONE pendant l'absence de cassandra-2, sans hinted handoff : sa copie est restée en v1 |
| 5b | 3/3 | lecture QUORUM = **v2** | 2 réplicas comparés, horodatage le plus récent gagnant : R + W ≥ RF + 1 dès qu'un des deux réplicas lus a v2 |
| 5c | cassandra-2 isolé | toujours **v1** | le read repair ne corrige que les réplicas *consultés* ; la lecture QUORUM a interrogé les deux réplicas à jour, qui concordaient |
| 5d | cassandra-2 isolé | **v2** après `nodetool repair` | l'anti-entropie (arbres de Merkle) compare tous les réplicas : convergence garantie |

Enseignements :

- **RF fixe le nombre de copies, CL le nombre de réponses attendues.** Avec RF=3, QUORUM tolère
  une panne en lecture comme en écriture, ALL n'en tolère aucune, ONE en tolère deux mais peut
  lire une valeur périmée.
- **Une écriture ONE n'est pas « fausse » mais faiblement durable** : elle n'existe que sur les
  réplicas joignables ; la cohérence n'est rétablie que par le hinted handoff, le read repair
  (partiel) ou `repair` (complet), ce qui justifie un `nodetool repair` régulier en exploitation.
- Voltaire écrit les agrégats en `LOCAL_QUORUM` et les relit en `LOCAL_QUORUM` (W + R = 4 > 3) :
  les graphiques restent justes et disponibles avec un nœud perdu, ce que confirme le scénario 2.
