"""API REST Voltaire (documentation OpenAPI sur /api/docs)."""
from __future__ import annotations

import logging
import os
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest
from starlette.exceptions import HTTPException as StarletteHTTPException

from voltaire import __version__, analytics
from voltaire.api.metrics import DataCollector, HttpMetrics, MetricsMiddleware
from voltaire.config import Settings
from voltaire.etl.route import plan_route
from voltaire.storage import Availability, VehicleFilters

log = logging.getLogger("voltaire.api")

PERIODS = {"1h": timedelta(hours=1), "6h": timedelta(hours=6),
           "24h": timedelta(hours=24), "7d": timedelta(days=7)}


class StorageUnavailable(RuntimeError):
    def __init__(self, backend: str) -> None:
        super().__init__(f"{backend} indisponible")
        self.backend = backend


def _error(status: int, code: str, message: str, details: Any = None) -> JSONResponse:
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return JSONResponse(status_code=status, content=body)


def vehicle_filters(
    battery_min: Annotated[float | None, Query(ge=0, le=100, description="Batterie min (%)")] = None,
    battery_max: Annotated[float | None, Query(ge=0, le=100,
                                               description="Batterie max exclue (%)")] = None,
    range_min_km: Annotated[float | None, Query(ge=0, description="Autonomie min (km)")] = None,
    availability: Annotated[Availability, Query(description="Disponibilité estimée")] = "all",
    vehicle_type: Annotated[str | None, Query(max_length=64)] = None,
) -> VehicleFilters:
    if battery_min is not None and battery_max is not None and battery_min > battery_max:
        raise HTTPException(status_code=400, detail="battery_min doit être <= battery_max")
    return VehicleFilters(battery_min, battery_max, range_min_km, availability, vehicle_type)


Filters = Annotated[VehicleFilters, Depends(vehicle_filters)]


def create_app(store: Any, history: Any, settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(
        title="Voltaire API",
        version=__version__,
        description="Supervision temps réel de la flotte Dott à Paris : état courant "
                    "(PostgreSQL), historique (Cassandra), indicateurs et zones de recharge.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    registry = CollectorRegistry()
    registry.register(DataCollector(store, history))
    app.add_middleware(MetricsMiddleware, metrics=HttpMetrics(registry))

    # ---------- gestion d'erreurs homogène ----------
    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {400: "bad_request", 404: "not_found"}.get(exc.status_code, "http_error")
        return _error(exc.status_code, code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]}
                   for e in exc.errors()]
        return _error(422, "invalid_parameters", "Paramètres invalides", details)

    @app.exception_handler(StorageUnavailable)
    async def storage_error(_: Request, exc: StorageUnavailable) -> JSONResponse:
        return _error(503, f"{exc.backend}_unavailable", str(exc))

    def vehicles_or_503(filters: VehicleFilters) -> list[dict[str, Any]]:
        try:
            return store.fetch_vehicles(filters)
        except Exception as exc:
            log.warning("Lecture PostgreSQL impossible : %s", exc)
            raise StorageUnavailable("postgres") from exc

    def history_or_503(fn: Any, *args: Any) -> Any:
        try:
            return fn(*args)
        except Exception as exc:
            log.warning("Lecture Cassandra impossible : %s", exc)
            raise StorageUnavailable("cassandra") from exc

    # ---------- santé et métriques ----------
    @app.get("/api/health/live", tags=["santé"], summary="Liveness : le processus répond")
    def live() -> dict[str, str]:
        return {"status": "alive"}

    @app.get("/api/health", tags=["santé"], summary="Readiness : dépendances et fraîcheur")
    def health() -> JSONResponse:
        postgres_ok = store.ping()
        cassandra_ok = history.ping()
        last = None
        if postgres_ok:
            run = store.latest_run()
            last = run["finished_at"].isoformat() if run and run.get("finished_at") else None
        body = {
            "status": "ok" if postgres_ok and cassandra_ok else "degraded" if postgres_ok
            else "down",
            "version": __version__,
            # Tag de l'image (version-commit), injecté au build : sert à vérifier le déploiement
            "build": os.environ.get("VOLTAIRE_VERSION", "dev"),
            "checks": {"postgres": postgres_ok, "cassandra": cassandra_ok},
            "last_ingestion_at": last,
        }
        # Sans PostgreSQL l'API ne peut rien servir : le pod sort du Service
        return JSONResponse(status_code=200 if postgres_ok else 503, content=body)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    # ---------- état courant (PostgreSQL) ----------
    @app.get("/api/kpis", tags=["flotte"], summary="Indicateurs clés sur la sélection")
    def kpis(filters: Filters) -> dict[str, Any]:
        return analytics.compute_kpis(vehicles_or_503(filters))

    def zones_with_parking(vehicles: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
        zones = analytics.recharge_zones(vehicles, settings.zone_cell_deg, limit)
        try:
            parking = store.parking_by_zone()
        except Exception:  # noqa: BLE001 - enrichissement facultatif
            parking = {}
        for zone in zones:
            zone["parking"] = parking.get(zone["zone_id"])
        return zones

    @app.get("/api/overview", tags=["flotte"],
             summary="KPI, distributions, activité, stationnement et tournée en un appel")
    def overview(filters: Filters,
                 zones_limit: Annotated[int, Query(ge=1, le=50)] = 10) -> dict[str, Any]:
        vehicles = vehicles_or_503(filters)
        zones = zones_with_parking(vehicles, zones_limit)
        latest = (store.latest_run() or {}).get("kpis") or {}
        return {
            "kpis": analytics.compute_kpis(vehicles),
            "battery_distribution": analytics.battery_distribution(vehicles),
            "range_distribution": analytics.range_distribution(vehicles),
            "status_breakdown": analytics.status_breakdown(vehicles),
            "recharge_zones": zones,
            "route": plan_route(zones),
            # Indicateurs de flotte (non filtrables) issus de la dernière collecte
            "activity": latest.get("activity"),
            "parking": latest.get("parking"),
        }

    @app.get("/api/vehicles", tags=["flotte"], summary="Véhicules filtrés (batterie croissante)")
    def vehicles(filters: Filters,
                 limit: Annotated[int, Query(ge=1, le=10000)] = 5000) -> dict[str, Any]:
        items = vehicles_or_503(filters)
        return {"count": len(items), "items": items[:limit]}

    @app.get("/api/vehicles/{vehicle_id}", tags=["flotte"], summary="Fiche d'un véhicule")
    def vehicle(vehicle_id: str) -> dict[str, Any]:
        try:
            item = store.fetch_vehicle(vehicle_id)
        except Exception as exc:
            raise StorageUnavailable("postgres") from exc
        if item is None:
            raise HTTPException(status_code=404, detail=f"Véhicule {vehicle_id} introuvable")
        return item

    @app.get("/api/stats/battery", tags=["statistiques"])
    def stats_battery(filters: Filters) -> list[dict[str, Any]]:
        return analytics.battery_distribution(vehicles_or_503(filters))

    @app.get("/api/stats/range", tags=["statistiques"])
    def stats_range(filters: Filters) -> list[dict[str, Any]]:
        return analytics.range_distribution(vehicles_or_503(filters))

    @app.get("/api/stats/status", tags=["statistiques"])
    def stats_status(filters: Filters) -> list[dict[str, Any]]:
        return analytics.status_breakdown(vehicles_or_503(filters))

    @app.get("/api/zones/recharge", tags=["statistiques"],
             summary="Cellules prioritaires pour une tournée de recharge")
    def zones(filters: Filters,
              limit: Annotated[int, Query(ge=1, le=50)] = 10) -> list[dict[str, Any]]:
        return analytics.recharge_zones(vehicles_or_503(filters), settings.zone_cell_deg, limit)

    @app.get("/api/route", tags=["statistiques"],
             summary="Tournée de recharge ordonnée (plus proche voisin + 2-opt)")
    def route(filters: Filters,
              limit: Annotated[int, Query(ge=2, le=20)] = 10) -> dict[str, Any]:
        return plan_route(zones_with_parking(vehicles_or_503(filters), limit))

    @app.get("/api/geofencing", tags=["référentiel"],
             summary="Zones réglementées simplifiées (service, interdites, vitesse limitée)")
    def geofencing_zones() -> dict[str, Any]:
        try:
            payload = store.reference("geofencing")
        except Exception as exc:
            raise StorageUnavailable("postgres") from exc
        if payload is None:
            raise HTTPException(status_code=404, detail="Zones réglementées pas encore collectées")
        return payload

    @app.get("/api/parking", tags=["référentiel"],
             summary="Places de stationnement virtuelles dans une emprise (lat/lon)")
    def parking(
        south: Annotated[float, Query(ge=48.7, le=49.0)],
        west: Annotated[float, Query(ge=2.1, le=2.6)],
        north: Annotated[float, Query(ge=48.7, le=49.0)],
        east: Annotated[float, Query(ge=2.1, le=2.6)],
        limit: Annotated[int, Query(ge=1, le=5000)] = 3000,
    ) -> dict[str, Any]:
        if south >= north or west >= east:
            raise HTTPException(status_code=400, detail="Emprise invalide (sud < nord, ouest < est)")
        try:
            spots = store.parking_spots_in_bbox(south, west, north, east, limit)
        except Exception as exc:
            raise StorageUnavailable("postgres") from exc
        return {"count": len(spots), "items": spots}

    @app.get("/api/system", tags=["référentiel"], summary="Tarif publié par l'opérateur")
    def system() -> dict[str, Any]:
        try:
            pricing = store.reference("pricing")
        except Exception as exc:
            raise StorageUnavailable("postgres") from exc
        return {"operator": "Dott", "city": "Paris", "pricing": pricing or []}

    @app.get("/api/vehicle-types", tags=["référentiel"])
    def vehicle_types() -> list[dict[str, Any]]:
        try:
            return store.vehicle_types()
        except Exception as exc:
            raise StorageUnavailable("postgres") from exc

    # ---------- ingestion ----------
    @app.get("/api/ingestion/latest", tags=["ingestion"],
             summary="Dernière collecte réussie (date, qualité, météo)")
    def ingestion_latest() -> dict[str, Any]:
        try:
            run = store.latest_run()
        except Exception as exc:
            raise StorageUnavailable("postgres") from exc
        if run is None:
            raise HTTPException(status_code=404, detail="Aucune collecte réussie pour l'instant")
        return run

    @app.get("/api/ingestion/runs", tags=["ingestion"], summary="Journal des collectes")
    def ingestion_runs(limit: Annotated[int, Query(ge=1, le=200)] = 20) -> list[dict[str, Any]]:
        try:
            return store.recent_runs(limit)
        except Exception as exc:
            raise StorageUnavailable("postgres") from exc

    # ---------- historique (Cassandra) ----------
    @app.get("/api/timeseries/fleet", tags=["historique"],
             summary="Évolution de la flotte et de la météo sur la période")
    def fleet_timeseries(
        period: Annotated[Literal["1h", "6h", "24h", "7d"], Query()] = "24h",
    ) -> dict[str, Any]:
        since = datetime.now(UTC) - PERIODS[period]
        points = history_or_503(history.fleet_timeseries, since)
        return {"period": period, "points": points}

    @app.get("/api/vehicles/{vehicle_id}/history", tags=["historique"],
             summary="Historique batterie/autonomie d'un véhicule")
    def vehicle_history(vehicle_id: str,
                        hours: Annotated[int, Query(ge=1, le=168)] = 24) -> dict[str, Any]:
        points = history_or_503(history.vehicle_history, vehicle_id, hours)
        return {"vehicle_id": vehicle_id, "hours": hours, "points": points}

    return app


def build_default_app() -> FastAPI:  # pragma: no cover - câblage d'exécution
    from voltaire.storage.cassandra import CassandraHistory
    from voltaire.storage.postgres import PostgresStore

    settings = Settings.from_env()
    return create_app(
        PostgresStore.from_dsn(settings.postgres_dsn),
        CassandraHistory.from_settings(settings),
        settings,
    )
