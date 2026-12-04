# Tests, couverture et Quality Gate

## Tests automatisés

| Suite | Outil | Contenu | Commande |
|---|---|---|---|
| Backend | pytest + pytest-cov | règles métier, nettoyage pandas (rejets par motif, doublons, échelles), clients HTTP (erreurs réseau, JSON invalide, structure inattendue), SQL paramétré, stockage PG/Cassandra (doubles de test), pipeline (succès, `partial`, `failed`, boucle ttl), tous les endpoints API (filtres, 400/404/422/503, métriques), CLI, banc de cohérence | `uv run pytest --cov` |
| Frontend | Vitest + Testing Library | formatage et seuils, client API (erreurs structurées, historique optionnel), hook d'actualisation, composants (KPI, filtres dont le raccourci < 20 %, zones, tableau), assemblage `App` | `cd frontend && npx vitest run --coverage` |

Aucune base n'est nécessaire pour les tests : le stockage est injecté (`PostgresStore(connect)`,
`CassandraHistory(session_factory)`, `create_app(store, history)`), ce qui permet de simuler les
pannes (PostgreSQL ou Cassandra down ⇒ 503 structuré) de façon déterministe. Le comportement réel
est vérifié par la collecte live (docker compose) et sur le cluster.

## Couverture (périmètre retenu)

Mesurée localement au moment du rendu :

| Périmètre | Lignes | Branches |
|---|---|---|
| `src/voltaire` (Python) | 99 % | 97 % |
| `frontend/src` (hors exclusions) | 100 % | 93 % |

Analyse SonarQube de référence (Community Build 26.11, version `1.0.0-2797e08` + correctif) :
**Quality Gate Passed** — couverture globale 98,9 % (lignes 99,7 %), duplication 0,0 %, 0 bug,
0 vulnérabilité, 0 code smell, ~2 200 lignes de code. La première analyse avait été **bloquée**
par la gate (note sécurité B : règle `python:S5332`, adaptateur de relances monté aussi sur
`http://`) ; corrigé en limitant la session HTTP à HTTPS.

Seuils bloquants : `fail_under = 80` dans `pyproject.toml` (pytest échoue sous 80 %) et condition
`coverage < 80` du Quality Gate SonarQube.

### Exclusions et justification

Exclus **de la couverture uniquement** (le code reste analysé pour bugs, vulnérabilités, code smells
et duplications) :

| Fichier / bloc | Raison |
|---|---|
| `frontend/src/components/FleetMap.jsx` | Leaflet dessine sur un canvas et mesure le DOM : jsdom n'a ni canvas ni layout, un test unitaire n'y vérifierait rien de réel. Vérifié manuellement (carte, couleurs, popup + historique). |
| `frontend/src/components/Charts.jsx` | Recharts (`ResponsiveContainer`) ne rend rien sans dimensions réelles. Les données des graphiques sont calculées et testées côté API (`analytics.py`). |
| `frontend/src/main.jsx` | point d'entrée de 5 lignes (montage React). |
| Python `# pragma: no cover` : `build_default_app`, `build_pipeline`, `cmd_api`, `cmd_lab`, `cassandra_executor` | câblage d'exécution vers uvicorn et les vrais drivers ; exercé par le démarrage des conteneurs et le script de scénarios Cassandra. |

## SonarQube

Configuration : [`sonar-project.properties`](../sonar-project.properties). Rapports consommés :
`coverage.xml` (Cobertura, chemins relatifs), `junit-python.xml`, `frontend/coverage/lcov.info`
(chemins réécrits en `frontend/src/...` par le Jenkinsfile).

Quality Gate `voltaire-gate`, créée par [`ci/sonar-setup.sh`](../ci/sonar-setup.sh) sur le code
**global** (et pas seulement le nouveau code, pour que le seuil de 80 % soit visible) :

| Métrique | Condition d'échec |
|---|---|
| Couverture | < 80 % |
| Lignes dupliquées | > 3 % |
| Fiabilité (bugs) | note > A |
| Sécurité (vulnérabilités) | note > A |
| Maintenabilité (dette) | note > A |
| Security hotspots revus | < 100 % |

Dans Jenkins, le scanner est lancé avec `sonar.qualitygate.wait=true` : il attend le calcul de la
gate et sort en erreur si elle n'est pas *Passed*, ce qui arrête le pipeline (pas de build, de
publication ni de déploiement). Cette méthode évite un webhook SonarQube → Jenkins, que SonarQube
refuse par défaut vers une adresse privée (protection SSRF). L'analyse porte le tag
`<version>-<commit>` comme `sonar.projectVersion`, ce qui relie le rapport à la version exacte
construite.

> Variante possible : étape `waitForQualityGate abortPipeline: true` + webhook vers
> `http://jenkins:8080/sonarqube-webhook/`. Sur un réseau CI privé, cela impose de désactiver la
> validation des webhooks locaux dans SonarQube (*Administration → Security*) : décision à prendre
> en connaissance de cause, non nécessaire ici.

## Lint

`ruff` (pyflakes, pycodestyle, isort, bugbear, pyupgrade, bandit `S`, simplify) bloque le pipeline
avant les tests. Les rares `noqa` sont commentés (requêtes SQL/CQL construites à partir de noms de
colonnes constants, jamais de valeurs utilisateur).
