"""Orchestration d'une collecte : Extract (Dott + météo) -> Transform -> Load (PG + Cassandra).

Stratégie d'alimentation :
1. PostgreSQL d'abord : l'état courant est remplacé dans une transaction, le
   dashboard reste donc cohérent même si Cassandra est indisponible ;
2. Cassandra ensuite : un agrégat flotte + un point d'historique par véhicule.
   Un échec Cassandra rend la collecte ``partial`` sans perdre l'état courant.
Une météo indisponible rend aussi la collecte ``partial`` (enrichissement optionnel).

Indicateurs dérivés à chaque collecte (le flux public ne publie que les vélos louables) :
- **départs / arrivées** : identifiants disparus / apparus depuis la collecte
  précédente (< 15 min). Les identifiants GBFS changeant après chaque trajet, un
  départ est une location ou un ramassage estimé, une arrivée un retour ou un dépôt ;
- **places de stationnement** : rattachement de chaque vélo à la place virtuelle
  la plus proche (< 25 m) et calcul des places libres.
Un flux Dott indisponible ou sans aucun véhicule valide rend la collecte
``failed`` et **ne touche pas** à l'état courant (pas d'écran vide).
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any

from voltaire.analytics import compute_kpis
from voltaire.config import Settings
from voltaire.etl import geofencing, places
from voltaire.etl.transform import clean_vehicles
from voltaire.sources.gbfs import GbfsClient, GBFSError
from voltaire.sources.weather import WeatherAPIError, WeatherClient

log = logging.getLogger("voltaire.pipeline")

MIN_INTERVAL_S = 60
ACTIVITY_MAX_GAP = timedelta(minutes=15)


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        gbfs: GbfsClient,
        weather: WeatherClient,
        postgres: Any,
        cassandra: Any,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.settings = settings
        self.gbfs = gbfs
        self.weather = weather
        self.postgres = postgres
        self.cassandra = cassandra
        self.clock = clock

    def run_once(self) -> dict[str, Any]:
        captured_at = self.clock()
        run_id = self.postgres.start_run()
        warnings: list[str] = []

        try:
            snapshot = self.gbfs.fetch_snapshot()
        except GBFSError as exc:
            log.error("Collecte %s en échec : %s", run_id, exc)
            self.postgres.finish_run(run_id, status="failed", error=str(exc))
            return {"run_id": run_id, "status": "failed", "error": str(exc), "ttl": 300}

        try:
            weather = asdict(self.weather.current())
        except WeatherAPIError as exc:
            warnings.append(f"météo indisponible : {exc}")
            weather = None

        df, report = clean_vehicles(
            snapshot.vehicles,
            snapshot.vehicle_types,
            now=captured_at,
            stale_after_minutes=self.settings.stale_after_minutes,
            zone_cell_deg=self.settings.zone_cell_deg,
        )
        quality = report.as_dict()
        source_ts = (datetime.fromtimestamp(snapshot.last_updated, UTC)
                     if snapshot.last_updated else None)

        if report.valid_count == 0:
            error = "aucun véhicule valide dans le flux"
            self.postgres.finish_run(run_id, status="failed", quality=quality, weather=weather,
                                     source_last_updated=source_ts, feed_ttl=snapshot.ttl,
                                     error=error)
            return {"run_id": run_id, "status": "failed", "error": error, "ttl": snapshot.ttl}

        vehicles = df.to_dict("records")
        spots = places.valid_spots(snapshot.stations, self.settings.zone_cell_deg)
        assignment = places.assign_vehicles(vehicles, spots) if spots else {}
        for vehicle in vehicles:
            vehicle["spot_id"] = assignment.get(vehicle["vehicle_id"])
        spot_rows = places.occupancy(spots, assignment)

        kpis = compute_kpis(vehicles)
        kpis["activity"] = self._activity(vehicles, captured_at)
        kpis["parking"] = places.summarize(spot_rows, assignment) if spots else None
        if not spots:
            warnings.append("places de stationnement indisponibles")

        self.postgres.upsert_vehicle_types(snapshot.vehicle_types)
        self.postgres.replace_current_vehicles(run_id, vehicles)
        if spot_rows:
            self.postgres.replace_parking_spots(run_id, spot_rows)
        if snapshot.geofencing:
            self.postgres.save_reference("geofencing", geofencing.simplify(snapshot.geofencing))
        if snapshot.pricing:
            self.postgres.save_reference("pricing", snapshot.pricing)

        try:
            activity, parking = kpis["activity"] or {}, kpis["parking"] or {}
            fleet = {**kpis, **{k: v for k, v in (weather or {}).items() if k != "observed_at"},
                     "departed": activity.get("departed"), "arrived": activity.get("arrived"),
                     "parking_free": parking.get("free")}
            self.cassandra.write_fleet_snapshot(captured_at, run_id, fleet)
            written = self.cassandra.write_vehicle_snapshots(captured_at, vehicles)
            if written < len(vehicles):
                warnings.append(f"cassandra : {len(vehicles) - written} écritures véhicule perdues")
        except Exception as exc:  # noqa: BLE001 - toute panne Cassandra => collecte partielle
            log.warning("Historisation Cassandra impossible : %s", exc)
            warnings.append(f"cassandra indisponible : {exc}")

        status = "partial" if warnings else "success"
        self.postgres.finish_run(
            run_id, status=status, quality=quality, weather=weather, kpis=kpis,
            source_last_updated=source_ts, feed_ttl=snapshot.ttl,
            error="; ".join(warnings) or None,
        )
        log.info("Collecte %s %s : %s véhicules valides / %s bruts", run_id, status,
                 report.valid_count, report.raw_count)
        return {"run_id": run_id, "status": status, "kpis": kpis, "quality": quality,
                "warnings": warnings, "ttl": snapshot.ttl}

    def _activity(self, vehicles: list[dict[str, Any]], captured_at: datetime) -> dict | None:
        """Départs / arrivées depuis la collecte précédente, si elle est assez récente."""
        previous_run = self.postgres.latest_run()
        finished = (previous_run or {}).get("finished_at")
        if not finished or captured_at - finished > ACTIVITY_MAX_GAP:
            return None
        previous = self.postgres.current_vehicle_ids()
        if not previous:
            return None
        current = {v["vehicle_id"] for v in vehicles}
        return {
            "departed": len(previous - current),
            "arrived": len(current - previous),
            "stayed": len(previous & current),
            "interval_min": round((captured_at - finished).total_seconds() / 60, 1),
        }

    def loop(self, iterations: int | None = None,
             sleep: Callable[[float], None] = time.sleep) -> None:
        """Collecte en continu en respectant le ``ttl`` publié par le flux."""
        done = 0
        while iterations is None or done < iterations:
            try:
                ttl = self.run_once().get("ttl", 300)
            except Exception:  # noqa: BLE001 - la boucle ne doit jamais mourir
                log.exception("Erreur inattendue pendant la collecte")
                ttl = 300
            done += 1
            if iterations is None or done < iterations:
                sleep(max(MIN_INTERVAL_S, ttl))
