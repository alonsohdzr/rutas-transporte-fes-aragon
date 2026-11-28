"""Carga, validación estricta y guardado de instancias en JSON y CSV.

Formato JSON::

    {"name": str, "unit": "km", "directed": true,
     "nodes": [{"id": "A", "name": "Alfa"}],
     "edges": [{"source": "A", "target": "B", "weight": 4, "bidirectional": false}],
     "metadata": {...}}              # opcional

Formato CSV (un solo archivo)::

    record,id,name,source,target,weight,bidirectional
    node,A,Alfa,,,,
    edge,,,A,B,4,false
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

from .graph import TransportGraph
from .models import Edge, Network, Node, UnitType

CSV_COLUMNS: list[str] = [
    "record", "id", "name", "source", "target", "weight", "bidirectional",
]


class DataFormatError(ValueError):
    """Error descriptivo de formato o contenido inválido en una instancia."""


def _parse_unit(raw: Any, origin: str) -> UnitType:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise DataFormatError(f"{origin}: falta la unidad ('unit') de la instancia")
    if not isinstance(raw, str):
        raise DataFormatError(f"{origin}: 'unit' debe ser texto, se recibió {raw!r}")
    try:
        return UnitType.parse(raw.strip())
    except ValueError as exc:
        raise DataFormatError(f"{origin}: {exc}") from None


def _parse_weight(raw: Any, where: str) -> float:
    if isinstance(raw, bool):
        raise DataFormatError(f"{where}: peso no numérico (booleano {raw!r})")
    if isinstance(raw, (int, float)):
        value = float(raw)
    elif isinstance(raw, str):
        try:
            value = float(raw.strip())
        except ValueError:
            raise DataFormatError(f"{where}: peso no numérico {raw!r}") from None
    else:
        raise DataFormatError(f"{where}: peso no numérico {raw!r}")
    if not math.isfinite(value):
        raise DataFormatError(f"{where}: peso no finito ({raw!r}); NaN/Inf no permitidos")
    return value


def _parse_bool(raw: Any, where: str, default: bool) -> bool:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str) and raw.strip().lower() in ("true", "false"):
        return raw.strip().lower() == "true"
    raise DataFormatError(f"{where}: se esperaba booleano (true/false), se recibió {raw!r}")


def _parse_id(raw: Any, where: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise DataFormatError(f"{where}: ID de nodo debe ser texto no vacío, se recibió {raw!r}")
    return raw.strip()


def validate_network(network: Network, origin: str = "instancia") -> None:
    """Valida IDs únicos, referencias de aristas y pesos finitos."""
    seen: set[str] = set()
    for node in network.nodes:
        if node.id in seen:
            raise DataFormatError(f"{origin}: ID de nodo duplicado {node.id!r}")
        seen.add(node.id)
    for index, edge in enumerate(network.edges):
        where = f"{origin}: arista #{index} ({edge.source!r}->{edge.target!r})"
        for endpoint in (edge.source, edge.target):
            if endpoint not in seen:
                raise DataFormatError(f"{where} referencia nodo inexistente {endpoint!r}")
        _parse_weight(edge.weight, where)


def load_json(path: str | Path) -> Network:
    """Carga y valida una instancia JSON."""
    path = Path(path)
    origin = path.name
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise DataFormatError(f"{origin}: JSON inválido ({exc})") from None
    if not isinstance(data, dict):
        raise DataFormatError(f"{origin}: la raíz debe ser un objeto JSON")

    unit = _parse_unit(data.get("unit"), origin)
    directed = _parse_bool(data.get("directed"), f"{origin}: 'directed'", True)
    raw_nodes = data.get("nodes")
    raw_edges = data.get("edges")
    if not isinstance(raw_nodes, list):
        raise DataFormatError(f"{origin}: falta la lista 'nodes'")
    if not isinstance(raw_edges, list):
        raise DataFormatError(f"{origin}: falta la lista 'edges'")

    nodes: list[Node] = []
    for i, item in enumerate(raw_nodes):
        where = f"{origin}: nodo #{i}"
        if not isinstance(item, dict):
            raise DataFormatError(f"{where} debe ser un objeto")
        node_id = _parse_id(item.get("id"), where)
        name = item.get("name", node_id)
        if not isinstance(name, str):
            raise DataFormatError(f"{where}: 'name' debe ser texto")
        nodes.append(Node(node_id, name))

    edges: list[Edge] = []
    for i, item in enumerate(raw_edges):
        where = f"{origin}: arista #{i}"
        if not isinstance(item, dict):
            raise DataFormatError(f"{where} debe ser un objeto")
        for key in ("source", "target", "weight"):
            if key not in item:
                raise DataFormatError(f"{where}: falta el campo {key!r}")
        if "unit" in item and item["unit"] != unit.value:
            raise DataFormatError(
                f"{where}: unidad {item['unit']!r} distinta de la unidad de la instancia "
                f"{unit.value!r}; no se permiten unidades mezcladas"
            )
        edges.append(
            Edge(
                _parse_id(item["source"], where),
                _parse_id(item["target"], where),
                _parse_weight(item["weight"], where),
                _parse_bool(item.get("bidirectional"), f"{where}: 'bidirectional'", False),
            )
        )

    metadata = data.get("metadata", {})
    if not isinstance(metadata, dict):
        raise DataFormatError(f"{origin}: 'metadata' debe ser un objeto")
    network = Network(str(data.get("name", path.stem)), unit, directed, nodes, edges, metadata)
    validate_network(network, origin)
    return network


def save_json(network: Network, path: str | Path) -> Path:
    """Guarda la instancia en JSON (UTF-8, indentado)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "name": network.name,
        "unit": network.unit.value,
        "directed": network.directed,
        "nodes": [{"id": n.id, "name": n.name} for n in network.nodes],
        "edges": [
            {"source": e.source, "target": e.target, "weight": e.weight,
             "bidirectional": e.bidirectional}
            for e in network.edges
        ],
        "metadata": network.metadata,
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load_csv(path: str | Path) -> Network:
    """Carga y valida una instancia CSV con cabecera de metadatos ``# clave: valor``."""
    path = Path(path)
    origin = path.name
    meta: dict[str, str] = {}
    body: list[str] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            key, sep, value = stripped[1:].partition(":")
            if sep:
                meta[key.strip().lower()] = value.strip()
            continue
        body.append(line)
    if not body:
        raise DataFormatError(f"{origin}: CSV sin cabecera ni filas")

    unit = _parse_unit(meta.get("unit"), origin)
    directed = _parse_bool(meta.get("directed"), f"{origin}: 'directed'", True)

    reader = csv.DictReader(body)
    missing = [c for c in CSV_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise DataFormatError(f"{origin}: faltan columnas {missing}")

    nodes: list[Node] = []
    edges: list[Edge] = []
    for row_no, row in enumerate(reader, start=2):
        where = f"{origin}: fila {row_no}"
        record = (row.get("record") or "").strip().lower()
        if record == "node":
            node_id = _parse_id(row.get("id"), where)
            nodes.append(Node(node_id, (row.get("name") or "").strip() or node_id))
        elif record == "edge":
            if not (row.get("weight") or "").strip():
                raise DataFormatError(f"{where}: peso faltante")
            edges.append(
                Edge(
                    _parse_id(row.get("source"), where),
                    _parse_id(row.get("target"), where),
                    _parse_weight(row["weight"], where),
                    _parse_bool(row.get("bidirectional"), f"{where}: 'bidirectional'", False),
                )
            )
        else:
            raise DataFormatError(f"{where}: 'record' debe ser 'node' o 'edge', no {record!r}")

    network = Network(meta.get("name", path.stem), unit, directed, nodes, edges)
    validate_network(network, origin)
    return network


def save_csv(network: Network, path: str | Path) -> Path:
    """Guarda la instancia en CSV con el formato descrito en el módulo."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write(f"# name: {network.name}\n")
        fh.write(f"# unit: {network.unit.value}\n")
        fh.write(f"# directed: {str(network.directed).lower()}\n")
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(CSV_COLUMNS)
        for n in network.nodes:
            writer.writerow(["node", n.id, n.name, "", "", "", ""])
        for e in network.edges:
            writer.writerow(
                ["edge", "", "", e.source, e.target, repr(e.weight), str(e.bidirectional).lower()]
            )
    return path


def load_network(path: str | Path) -> Network:
    """Carga una instancia según su extensión (``.json`` o ``.csv``)."""
    path = Path(path)
    if not path.is_file():
        raise DataFormatError(f"Archivo no encontrado: {path}")
    suffix = path.suffix.lower()
    if suffix == ".json":
        return load_json(path)
    if suffix == ".csv":
        return load_csv(path)
    raise DataFormatError(f"{path.name}: extensión no soportada {suffix!r} (use .json o .csv)")


def load_graph(path: str | Path) -> TransportGraph:
    """Carga un archivo y construye directamente el ``TransportGraph``."""
    return TransportGraph.from_network(load_network(path))
