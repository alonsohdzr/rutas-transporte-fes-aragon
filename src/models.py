"""Modelos de dominio: enums y dataclasses compartidos por todo el proyecto."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class QueryStatus(str, Enum):
    """Estados obligatorios del resultado de una consulta."""

    OPTIMA_FINITA = "OPTIMA_FINITA"
    INALCANZABLE = "INALCANZABLE"
    COSTO_NO_ACOTADO = "COSTO_NO_ACOTADO"
    ENFOQUE_INCOMPATIBLE = "ENFOQUE_INCOMPATIBLE"


class UnitType(str, Enum):
    """Unidad única de costo permitida a nivel de instancia."""

    KM = "km"
    MIN = "min"
    HORAS = "h"
    MXN = "MXN"
    USD = "USD"

    @classmethod
    def parse(cls, value: str) -> "UnitType":
        """Convierte texto a ``UnitType`` o lanza ``ValueError`` descriptivo."""
        for unit in cls:
            if unit.value == value:
                return unit
        valid = ", ".join(u.value for u in cls)
        raise ValueError(f"Unidad desconocida {value!r}. Valores válidos: {valid}")


@dataclass(frozen=True)
class Node:
    """Nodo de la red; puede estar aislado."""

    id: str
    name: str


@dataclass(frozen=True)
class Edge:
    """Arista tal como aparece en el archivo de entrada."""

    source: str
    target: str
    weight: float
    bidirectional: bool = False


@dataclass
class Network:
    """Instancia completa leída o generada (antes de construir el grafo)."""

    name: str
    unit: UnitType
    directed: bool
    nodes: list[Node]
    edges: list[Edge]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RouteLeg:
    """Tramo de una ruta: ``origin -> destination`` con su costo."""

    origin: str
    destination: str
    cost: float


@dataclass
class QueryResult:
    """Contrato de salida de cualquier consulta de ruta (ver SPEC.md)."""

    origin: str
    destination: str
    status: QueryStatus
    path: list[str] | None
    legs: list[RouteLeg]
    total_cost: float | None
    unit: UnitType
    method: str
    prep_time_ms: float
    query_time_ms: float
    operations: int
    aux_memory_bytes: int
    is_valid: bool
    message: str
