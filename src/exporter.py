"""Exportación de resultados de consultas a CSV y JSON (una fila/objeto por consulta)."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from .models import QueryResult, RouteLeg

EXPORT_FIELDS: list[str] = [
    "origin", "destination", "status", "path", "legs_detail", "total_cost", "unit",
    "method", "prep_time_ms", "query_time_ms", "operations", "aux_memory_bytes",
    "is_valid", "message",
]

PATH_SEPARATOR = " -> "


def path_to_text(path: list[str] | None) -> str:
    """Ruta inequívoca ``"A -> C -> B -> D"``; cadena vacía si no hay ruta."""
    return PATH_SEPARATOR.join(path) if path else ""


def _num(value: float) -> str:
    return f"{value:g}"


def legs_to_text(legs: list[RouteLeg]) -> str:
    """Tramos ``"A->C:1 | C->B:2"``; cadena vacía si no hay tramos."""
    return " | ".join(f"{leg.origin}->{leg.destination}:{_num(leg.cost)}" for leg in legs)


def result_to_record(result: QueryResult) -> dict[str, Any]:
    """Convierte un ``QueryResult`` en un diccionario plano con los campos obligatorios."""
    return {
        "origin": result.origin,
        "destination": result.destination,
        "status": result.status.value,
        "path": path_to_text(result.path),
        "legs_detail": legs_to_text(result.legs),
        "total_cost": result.total_cost,
        "unit": result.unit.value,
        "method": result.method,
        "prep_time_ms": result.prep_time_ms,
        "query_time_ms": result.query_time_ms,
        "operations": result.operations,
        "aux_memory_bytes": result.aux_memory_bytes,
        "is_valid": result.is_valid,
        "message": result.message,
    }


def _normalize(results: QueryResult | Iterable[QueryResult] | Mapping[Any, QueryResult]) -> list[QueryResult]:
    if isinstance(results, QueryResult):
        return [results]
    if isinstance(results, Mapping):
        return list(results.values())
    return list(results)


def export_csv(
    results: QueryResult | Iterable[QueryResult] | Mapping[Any, QueryResult], path: str | Path
) -> Path:
    """Escribe un CSV con cabecera y exactamente una fila por consulta."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=EXPORT_FIELDS, lineterminator="\n")
        writer.writeheader()
        for res in _normalize(results):
            row = result_to_record(res)
            row["total_cost"] = "" if row["total_cost"] is None else repr(row["total_cost"])
            row["is_valid"] = str(row["is_valid"]).lower()
            writer.writerow(row)
    return path


def export_json(
    results: QueryResult | Iterable[QueryResult] | Mapping[Any, QueryResult], path: str | Path
) -> Path:
    """Escribe una lista JSON con un objeto por consulta (``total_cost`` nulo si no aplica)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    records = [result_to_record(res) for res in _normalize(results)]
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
