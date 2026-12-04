"""Point d'entrée unique de l'image : ``voltaire {api,collect,init-db,lab}``."""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from collections.abc import Callable, Sequence

from voltaire.config import Settings

log = logging.getLogger("voltaire")


def retry(action: Callable[[], None], what: str, attempts: int, delay: float,
          sleep: Callable[[float], None] = time.sleep) -> None:
    """Relance ``action`` (utile au démarrage : Cassandra met ~1 min à accepter le CQL)."""
    for attempt in range(1, attempts + 1):
        try:
            action()
            log.info("%s : OK", what)
            return
        except Exception as exc:
            if attempt == attempts:
                raise
            log.warning("%s : tentative %s/%s échouée (%s)", what, attempt, attempts, exc)
            sleep(delay)


def cmd_init_db(settings: Settings, args: argparse.Namespace) -> int:
    from voltaire.storage.cassandra import CassandraHistory
    from voltaire.storage.postgres import PostgresStore

    store = PostgresStore.from_dsn(settings.postgres_dsn)
    retry(store.init_schema, "schéma PostgreSQL", args.retries, args.delay)
    if args.skip_cassandra:
        return 0

    def init_cassandra() -> None:
        CassandraHistory.from_settings(settings, with_keyspace=False).init_schema()

    try:
        retry(init_cassandra, "keyspace Cassandra", args.retries, args.delay)
    except Exception:
        if not args.cassandra_optional:
            raise
        # L'API sert l'état courant sans Cassandra : on démarre en mode dégradé
        log.warning("Cassandra indisponible : démarrage sans historique (mode dégradé)")
    return 0


def build_pipeline(settings: Settings):  # pragma: no cover - câblage d'exécution
    from voltaire.pipeline import Pipeline
    from voltaire.sources.gbfs import GbfsClient
    from voltaire.sources.weather import WeatherClient
    from voltaire.storage.cassandra import CassandraHistory
    from voltaire.storage.postgres import PostgresStore

    return Pipeline(
        settings,
        GbfsClient(settings.gbfs_discovery_url, timeout=settings.http_timeout),
        WeatherClient(settings.weather_url, settings.weather_latitude,
                      settings.weather_longitude, timeout=settings.http_timeout),
        PostgresStore.from_dsn(settings.postgres_dsn),
        CassandraHistory.from_settings(settings),
    )


def cmd_collect(settings: Settings, args: argparse.Namespace) -> int:
    pipeline = build_pipeline(settings)
    if args.loop:
        pipeline.loop()
        return 0  # pragma: no cover
    result = pipeline.run_once()
    print(f"collecte {result['run_id']} : {result['status']}")
    return 0 if result["status"] != "failed" else 1


def cmd_api(settings: Settings, args: argparse.Namespace) -> int:  # pragma: no cover
    import uvicorn

    uvicorn.run("voltaire.api.app:build_default_app", factory=True, host=args.host,
                port=args.port, proxy_headers=True, access_log=False)
    return 0


def cmd_lab(settings: Settings, args: argparse.Namespace) -> int:  # pragma: no cover
    from voltaire.lab.consistency import cassandra_executor, run_matrix, to_markdown
    from voltaire.storage.cassandra import CassandraHistory

    history = CassandraHistory.from_settings(settings)
    levels = [lvl.strip().upper() for lvl in args.levels.split(",")]
    trials = run_matrix(cassandra_executor(history.session), levels, levels, probe=args.probe)
    print(to_markdown(trials, args.label, history.node_states()))
    return 0


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="voltaire", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    api = sub.add_parser("api", help="lance l'API FastAPI")
    api.add_argument("--host", default="0.0.0.0")  # noqa: S104 - écoute dans le conteneur
    api.add_argument("--port", type=int, default=8000)

    collect = sub.add_parser("collect", help="exécute une collecte ETL")
    collect.add_argument("--loop", action="store_true", help="collecte continue (respecte le ttl)")

    init = sub.add_parser("init-db", help="crée les schémas PostgreSQL et Cassandra")
    init.add_argument("--retries", type=int, default=30)
    init.add_argument("--delay", type=float, default=10.0)
    init.add_argument("--skip-cassandra", action="store_true")
    init.add_argument("--cassandra-optional", action="store_true",
                      help="ne pas échouer si Cassandra reste injoignable")

    lab = sub.add_parser("lab", help="teste les niveaux de cohérence Cassandra")
    lab.add_argument("--label", default="Essai de cohérence")
    lab.add_argument("--levels", default="ONE,QUORUM,ALL")
    lab.add_argument("--probe", help="clé de partition des essais (relecture ultérieure)")
    return parser.parse_args(argv)


COMMANDS = {"api": cmd_api, "collect": cmd_collect, "init-db": cmd_init_db, "lab": cmd_lab}


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    args = parse_args(argv)
    return COMMANDS[args.command](Settings.from_env(), args)


if __name__ == "__main__":
    sys.exit(main())
