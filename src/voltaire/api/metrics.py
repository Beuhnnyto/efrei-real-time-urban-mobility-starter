"""Métriques Prometheus exposées sur /metrics.

- trafic HTTP (compteur + histogramme de latence par route et code) ;
- fraîcheur et qualité de la dernière ingestion, lues dans PostgreSQL à chaque scrape ;
- état de chaque nœud Cassandra tel que vu par le driver.
"""
from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from prometheus_client import CollectorRegistry, Counter, Histogram
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request


class DataCollector(Collector):
    def __init__(self, store: Any, history: Any) -> None:
        self.store = store
        self.history = history

    def collect(self) -> Iterator[GaugeMetricFamily]:
        pg_up = GaugeMetricFamily("voltaire_postgres_up", "PostgreSQL joignable (1/0)")
        pg_up.add_metric([], 1.0 if self.store.ping() else 0.0)
        yield pg_up

        age = GaugeMetricFamily("voltaire_last_ingestion_age_seconds",
                                "Secondes écoulées depuis la dernière collecte réussie")
        valid = GaugeMetricFamily("voltaire_last_ingestion_vehicles",
                                  "Véhicules de la dernière collecte", labels=["kind"])
        critical = GaugeMetricFamily("voltaire_fleet_critical_vehicles",
                                     "Véhicules à batterie critique (< 20 %)")
        try:
            run = self.store.latest_run()
        except Exception:  # noqa: BLE001 - un scrape ne doit jamais échouer
            run = None
        if run and run.get("finished_at"):
            age.add_metric([], (datetime.now(UTC) - run["finished_at"]).total_seconds())
            valid.add_metric(["valid"], float(run.get("valid_count") or 0))
            valid.add_metric(["rejected"], float(run.get("rejected_count") or 0))
            critical.add_metric([], float((run.get("kpis") or {}).get("critical") or 0))
        yield age
        yield valid
        yield critical

        nodes = GaugeMetricFamily("voltaire_cassandra_node_up",
                                  "Nœud Cassandra vu UP par le driver", labels=["address", "dc"])
        try:
            for node in self.history.node_states():
                nodes.add_metric([node["address"], node["datacenter"] or ""],
                                 1.0 if node["up"] else 0.0)
        except Exception:  # noqa: BLE001, S110 - cluster injoignable => série absente
            pass
        yield nodes


class HttpMetrics:
    def __init__(self, registry: CollectorRegistry) -> None:
        self.requests = Counter("voltaire_http_requests_total", "Requêtes HTTP",
                                ["method", "route", "status"], registry=registry)
        self.latency = Histogram("voltaire_http_request_duration_seconds",
                                 "Latence des requêtes HTTP", ["method", "route"],
                                 registry=registry,
                                 buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5))


class MetricsMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Any, metrics: HttpMetrics) -> None:
        super().__init__(app)
        self.metrics = metrics

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            # Gabarit de route (ex. /api/vehicles/{vehicle_id}) : cardinalité bornée
            path = getattr(route, "path", "unmatched")
            if path != "/metrics":
                self.metrics.requests.labels(request.method, path, str(status)).inc()
                self.metrics.latency.labels(request.method, path).observe(
                    time.perf_counter() - start
                )
