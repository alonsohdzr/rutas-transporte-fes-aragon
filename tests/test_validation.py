"""Validación estricta de entrada y estructura del grafo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.algorithms import DijkstraSolver, FloydWarshallSolver
from src.data_io import DataFormatError, load_csv, load_json, load_network
from src.graph import GraphError, TransportGraph
from src.models import QueryStatus

MANUAL = Path(__file__).resolve().parent.parent / "data" / "instances_manual"


def write(tmp_path: Path, payload: dict | str, name: str = "net.json") -> Path:
    path = tmp_path / name
    path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
    return path


def base(**overrides: object) -> dict:
    data: dict = {
        "name": "t", "unit": "km", "directed": True,
        "nodes": [{"id": "A", "name": "A"}, {"id": "B", "name": "B"}],
        "edges": [{"source": "A", "target": "B", "weight": 1}],
    }
    data.update(overrides)
    return data


def test_nonexistent_node_in_edge(tmp_path: Path) -> None:
    path = write(tmp_path, base(edges=[{"source": "A", "target": "X", "weight": 1}]))
    with pytest.raises(DataFormatError, match="inexistente"):
        load_json(path)


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_weight_json_literals(tmp_path: Path, bad: str) -> None:
    text = json.dumps(base()).replace('"weight": 1', f'"weight": {bad}')
    with pytest.raises(DataFormatError, match="no finito"):
        load_json(write(tmp_path, text))


@pytest.mark.parametrize("bad", ["NaN", "Inf", "-inf", "nan"])
def test_non_finite_weight_strings(tmp_path: Path, bad: str) -> None:
    path = write(tmp_path, base(edges=[{"source": "A", "target": "B", "weight": bad}]))
    with pytest.raises(DataFormatError, match="no finito"):
        load_json(path)


def test_non_numeric_weight(tmp_path: Path) -> None:
    path = write(tmp_path, base(edges=[{"source": "A", "target": "B", "weight": "abc"}]))
    with pytest.raises(DataFormatError, match="no numérico"):
        load_json(path)


def test_missing_unit_json(tmp_path: Path) -> None:
    data = base()
    del data["unit"]
    with pytest.raises(DataFormatError, match="unidad"):
        load_json(write(tmp_path, data))


def test_unknown_and_mixed_units(tmp_path: Path) -> None:
    with pytest.raises(DataFormatError, match="Unidad desconocida"):
        load_json(write(tmp_path, base(unit="parsecs")))
    mixed = base(edges=[{"source": "A", "target": "B", "weight": 1, "unit": "min"}])
    with pytest.raises(DataFormatError, match="mezcladas"):
        load_json(write(tmp_path, mixed, "mixed.json"))


def test_missing_unit_csv(tmp_path: Path) -> None:
    text = "# name: x\nrecord,id,name,source,target,weight,bidirectional\nnode,A,A,,,,\n"
    path = write(tmp_path, text, "net.csv")
    with pytest.raises(DataFormatError, match="unidad"):
        load_csv(path)


def test_csv_nan_weight_and_missing_node(tmp_path: Path) -> None:
    head = "# unit: km\nrecord,id,name,source,target,weight,bidirectional\nnode,A,A,,,,\nnode,B,B,,,,\n"
    with pytest.raises(DataFormatError, match="no finito"):
        load_csv(write(tmp_path, head + "edge,,,A,B,NaN,false\n", "a.csv"))
    with pytest.raises(DataFormatError, match="inexistente"):
        load_csv(write(tmp_path, head + "edge,,,A,Q,1,false\n", "b.csv"))


def test_duplicate_node_ids(tmp_path: Path) -> None:
    data = base(nodes=[{"id": "A", "name": "x"}, {"id": "A", "name": "y"}], edges=[])
    with pytest.raises(DataFormatError, match="duplicado"):
        load_json(write(tmp_path, data))


def test_load_network_rejects_missing_and_unknown_extension(tmp_path: Path) -> None:
    with pytest.raises(DataFormatError, match="no encontrado"):
        load_network(tmp_path / "nope.json")
    with pytest.raises(DataFormatError, match="extensión"):
        load_network(write(tmp_path, "x", "net.txt"))


def test_graph_rejects_nonexistent_node_and_nan() -> None:
    g = TransportGraph()
    g.add_node("A")
    with pytest.raises(GraphError):
        g.add_edge("A", "B", 1)
    g.add_node("B")
    with pytest.raises(GraphError):
        g.add_edge("A", "B", float("nan"))
    with pytest.raises(GraphError):
        g.add_edge("A", "B", float("inf"))


def test_raw_edges_preserved_with_duplicates() -> None:
    network = load_network(MANUAL / "red_casos_especiales.json")
    graph = TransportGraph.from_network(network)
    assert len(graph.raw_edges) == len(network.edges)
    assert graph.raw_edges == network.edges
    duplicated = sorted(e.weight for e in graph.raw_edges if (e.source, e.target) == ("A", "D"))
    assert duplicated == [4.0, 6.0, 7.0]
    assert graph.weight("A", "D") == 4.0
    assert graph.duplicates_simplified == 2
    assert graph.num_raw_edges > graph.num_edges


def test_self_loops_handled() -> None:
    graph = TransportGraph.from_network(load_network(MANUAL / "red_casos_especiales.json"))
    assert ("C", 2.0) in graph.self_loops
    assert "C" not in graph.adjacency["C"]
    assert graph.negative_self_loop_nodes == {"L"}
    assert graph.has_negative_weights
    fw = FloydWarshallSolver()
    fw.prepare(graph)
    assert fw.query("L", "L").status is QueryStatus.COSTO_NO_ACOTADO
    assert fw.query("A", "C").total_cost == 0.0  # lazo positivo ignorado
    dj = DijkstraSolver()
    dj.prepare(graph)
    assert dj.query("A", "C").status is QueryStatus.ENFOQUE_INCOMPATIBLE
