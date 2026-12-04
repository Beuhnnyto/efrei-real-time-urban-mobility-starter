"""Banc d'essai des niveaux de cohérence Cassandra (ONE / QUORUM / ALL).

Exécuté *dans* le cluster (``kubectl exec deploy/voltaire-api -- voltaire lab ...``)
pendant les scénarios de panne pilotés par ``scripts/cassandra-scenarios.sh``.
Chaque essai consigne : niveau, opération, succès/échec, type d'erreur, latence,
valeur relue — puis l'ensemble est rendu en tableau Markdown pour le rapport.
"""
from __future__ import annotations

import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

LEVELS = ("ONE", "QUORUM", "ALL")

# Exécute (cql, params, niveau) et renvoie les lignes lues (liste éventuellement vide)
Executor = Callable[[str, tuple, str], list[Any]]

WRITE_CQL = ("INSERT INTO consistency_lab (probe, attempt, value, written_at, written_with) "
             "VALUES (%s, %s, %s, %s, %s)")
READ_CQL = "SELECT value FROM consistency_lab WHERE probe = %s AND attempt = %s"


@dataclass
class Trial:
    operation: str
    write_level: str
    read_level: str | None
    ok: bool
    latency_ms: float
    expected: str | None = None
    observed: str | None = None
    error: str | None = None

    @property
    def fresh(self) -> bool | None:
        """La lecture a-t-elle renvoyé la valeur qui venait d'être écrite ?"""
        if self.operation != "read" or not self.ok:
            return None
        return self.observed == self.expected


def _timed(fn: Callable[[], list[Any]]) -> tuple[list[Any] | None, float, str | None]:
    start = time.perf_counter()
    try:
        rows = fn()
        return rows, (time.perf_counter() - start) * 1000, None
    except Exception as exc:  # noqa: BLE001 - l'échec EST le résultat observé
        return None, (time.perf_counter() - start) * 1000, describe_error(exc)


def describe_error(exc: Exception) -> str:
    """Résumé lisible : ``Unavailable (requis 3, vivants 2)`` plutôt que le message brut."""
    inner = getattr(exc, "errors", None)
    if isinstance(inner, dict) and inner:
        # NoHostAvailable enveloppe l'erreur réelle renvoyée par chaque coordinateur essayé
        return f"{type(exc).__name__} ← {describe_error(next(iter(inner.values())))}"
    name = type(exc).__name__
    required = getattr(exc, "required_replicas", None)
    alive = getattr(exc, "alive_replicas", None)
    if required is not None and alive is not None:
        return f"{name} (requis {required}, vivants {alive})"
    expected = getattr(exc, "required_responses", None)
    received = getattr(exc, "received_responses", None)
    if expected is not None and received is not None:
        return f"{name} (requis {expected}, réponses {received})"
    return f"{name}: {exc}"[:120]


def run_matrix(
    execute: Executor,
    write_levels: Sequence[str] = LEVELS,
    read_levels: Sequence[str] = LEVELS,
    probe: str | None = None,
) -> list[Trial]:
    """Pour chaque niveau d'écriture W : écrit une valeur unique, puis la relit avec chaque R."""
    probe = probe or f"probe-{uuid.uuid4().hex[:8]}"
    trials: list[Trial] = []
    for attempt, write_level in enumerate(write_levels):
        value = f"{write_level}-{uuid.uuid4().hex[:6]}"
        params = (probe, attempt, value, datetime.now(UTC), write_level)
        _, latency, error = _timed(lambda p=params, w=write_level: execute(WRITE_CQL, p, w))
        trials.append(Trial("write", write_level, None, error is None, latency, value,
                            error=error))
        for read_level in read_levels:
            rows, latency, error = _timed(
                lambda a=attempt, r=read_level: execute(READ_CQL, (probe, a), r)
            )
            observed = getattr(rows[0], "value", None) if rows else None
            trials.append(Trial("read", write_level, read_level, error is None, latency,
                                value, observed, error))
    return trials


def to_markdown(trials: list[Trial], label: str, nodes: list[dict[str, Any]]) -> str:
    up = sum(1 for n in nodes if n["up"])
    lines = [
        f"### {label}",
        "",
        f"_Exécuté le {datetime.now(UTC):%Y-%m-%d %H:%M:%S} UTC — nœuds vus UP par le driver : "
        f"{up}/{len(nodes)} ({', '.join(n['address'] + (' UP' if n['up'] else ' DOWN') for n in nodes)})_",
        "",
        "| Opération | W | R | Résultat | Latence (ms) | Valeur fraîche ? | Erreur |",
        "|---|---|---|---|---|---|---|",
    ]
    for t in trials:
        fresh = {True: "oui", False: "**non**", None: "—"}[t.fresh]
        lines.append(
            f"| {t.operation} | {t.write_level} | {t.read_level or '—'} | "
            f"{'✅ OK' if t.ok else '❌ échec'} | {t.latency_ms:.1f} | {fresh} | "
            f"{(t.error or '').replace('|', '/')} |"
        )
    return "\n".join(lines) + "\n"


def cassandra_executor(session: Any) -> Executor:  # pragma: no cover - nécessite un cluster
    from cassandra import ConsistencyLevel
    from cassandra.query import SimpleStatement

    def execute(cql: str, params: tuple, level: str) -> list[Any]:
        statement = SimpleStatement(cql, consistency_level=getattr(ConsistencyLevel, level))
        return list(session.execute(statement, params, timeout=5))

    return execute
