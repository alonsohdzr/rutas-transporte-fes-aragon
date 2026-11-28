"""Matriz mínima de aceptación + origen==destino, exportación, imagen y CLI."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from src.algorithms import DijkstraSolver, FloydWarshallSolver, ShortestPathSolver
from src.cli import main
from src.data_io import load_graph
from src.exporter import EXPORT_FIELDS, export_csv, export_json
from src.graph import TransportGraph
from src.models import QueryStatus
from src.visualizer import MAX_NODES, draw_network

MANUAL = Path(__file__).resolve().parent.parent / "data" / "instances_manual"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def solvers(name: str) -> list[ShortestPathSolver]:
    graph = load_graph(MANUAL / name)
    out: list[ShortestPathSolver] = [DijkstraSolver(), FloydWarshallSolver()]
    for s in out:
        s.prepare(graph)
    return out


# 1. Mínimo conocido
@pytest.mark.parametrize("solver", solvers("red_ejemplo_dirigida.json"), ids=lambda s: s.method)
def test_known_minimum(solver: ShortestPathSolver) -> None:
    r = solver.query("A", "D")
    assert r.status is QueryStatus.OPTIMA_FINITA
    assert r.path == ["A", "C", "B", "D"]
    assert r.total_cost == 4.0
    assert r.unit.value == "km"
    assert [(l.origin, l.destination, l.cost) for l in r.legs] == [("A", "C", 1.0), ("C", "B", 2.0), ("B", "D", 1.0)]
    assert r.is_valid


# 2. Nodo aislado
@pytest.mark.parametrize("solver", solvers("red_ejemplo_dirigida.json"), ids=lambda s: s.method)
def test_isolated_node(solver: ShortestPathSolver) -> None:
    for a, b in (("A", "Z"), ("Z", "A")):
        r = solver.query(a, b)
        assert r.status is QueryStatus.INALCANZABLE
        assert r.path in ([], None) and r.legs == [] and r.total_cost is None
    assert solver.graph is not None and solver.graph.isolated_nodes() == ["Z"]


# 3. Empate
@pytest.mark.parametrize("solver", solvers("red_empates.json"), ids=lambda s: s.method)
def test_tie(solver: ShortestPathSolver) -> None:
    r = solver.query("A", "D")
    assert r.status is QueryStatus.OPTIMA_FINITA and r.total_cost == 5.0 and r.is_valid
    assert r.path in (["A", "B", "D"], ["A", "C", "D"])
    assert solver.query("A", "E").total_cost == 6.0


# 4. Conexión unidireccional directa/inversa
@pytest.mark.parametrize("solver", solvers("red_unidireccional.json"), ids=lambda s: s.method)
def test_unidirectional(solver: ShortestPathSolver) -> None:
    assert solver.query("P", "R").total_cost == 5.0
    assert solver.query("Q", "P").status is QueryStatus.INALCANZABLE
    assert solver.query("R", "T").total_cost == 1.0 and solver.query("T", "R").total_cost == 1.0


# 5. Ciclo negativo aislado: afectados y no afectados
def test_isolated_negative_cycle() -> None:
    fw = solvers("red_ciclo_negativo_aislado.json")[1]
    for dest in ("N1", "N2", "N3", "T"):
        r = fw.query("S", dest)
        assert r.status is QueryStatus.COSTO_NO_ACOTADO
        assert r.path in ([], None) and r.total_cost is None
    assert fw.query("N1", "N1").status is QueryStatus.COSTO_NO_ACOTADO
    unaffected = fw.query("A", "D")
    assert unaffected.status is QueryStatus.OPTIMA_FINITA
    assert unaffected.total_cost == 4.0 and unaffected.path == ["A", "C", "B", "D"] and unaffected.is_valid
    assert fw.query("A", "N1").status is QueryStatus.INALCANZABLE
    assert fw.query("S", "S").status is QueryStatus.OPTIMA_FINITA


# 6. Dijkstra rechaza pesos negativos
def test_dijkstra_rejects_negative_weights() -> None:
    dj, fw = solvers("red_negativa_valida.json")
    r = dj.query("A", "D")
    assert r.status is QueryStatus.ENFOQUE_INCOMPATIBLE
    assert r.total_cost is None and r.legs == [] and not r.is_valid
    assert fw.query("A", "D").total_cost == 1.0 and fw.query("A", "E").total_cost == 0.0


@pytest.mark.parametrize("solver", solvers("red_ejemplo_dirigida.json"), ids=lambda s: s.method)
def test_origin_equals_destination(solver: ShortestPathSolver) -> None:
    r = solver.query("B", "B")
    assert r.status is QueryStatus.OPTIMA_FINITA
    assert r.path == ["B"] and r.legs == [] and r.total_cost == 0.0 and r.is_valid


# ----- Exportación ----- #
def test_export_csv_and_json_one_row_per_query(tmp_path: Path) -> None:
    dj = solvers("red_ejemplo_dirigida.json")[0]
    results = [dj.query("A", "D"), dj.query("A", "Z"), dj.query("C", "B")]
    csv_path = export_csv(results, tmp_path / "r.csv")
    json_path = export_json(results, tmp_path / "r.json")

    with csv_path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        assert reader.fieldnames == EXPORT_FIELDS
    assert len(rows) == 3
    assert rows[0]["path"] == "A -> C -> B -> D" and rows[0]["total_cost"] == "4.0"
    assert rows[0]["legs_detail"] == "A->C:1 | C->B:2 | B->D:1"
    assert rows[0]["unit"] == "km" and rows[0]["is_valid"] == "true"
    assert rows[1]["status"] == "INALCANZABLE" and rows[1]["path"] == "" and rows[1]["total_cost"] == ""

    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert len(data) == 3 and all(list(d) == EXPORT_FIELDS for d in data)
    assert data[0]["path"] == "A -> C -> B -> D" and data[0]["total_cost"] == 4.0
    assert data[1]["total_cost"] is None and data[1]["path"] == ""


def test_export_single_and_mapping(tmp_path: Path) -> None:
    fw = solvers("red_ejemplo_dirigida.json")[1]
    single = json.loads(export_json(fw.query("A", "D"), tmp_path / "s.json").read_text(encoding="utf-8"))
    assert len(single) == 1
    everything = fw.query_from_origin("A")
    with export_csv(everything, tmp_path / "m.csv").open(encoding="utf-8", newline="") as fh:
        assert len(list(csv.DictReader(fh))) == len(everything) == 5


# ----- Imagen ----- #
def test_image_generation(tmp_path: Path) -> None:
    graph = load_graph(MANUAL / "red_ejemplo_dirigida.json")
    dj = DijkstraSolver()
    dj.prepare(graph)
    out = draw_network(graph, tmp_path / "sub" / "ruta.png", dj.query("A", "D"))
    assert out.is_file() and out.read_bytes()[:8] == PNG_MAGIC and out.stat().st_size > 5000
    plain = draw_network(graph, tmp_path / "plain.png")
    assert plain.is_file()


def test_image_rejects_large_network(tmp_path: Path) -> None:
    graph = TransportGraph()
    for i in range(MAX_NODES + 1):
        graph.add_node(f"n{i}")
    with pytest.raises(ValueError, match="hasta"):
        draw_network(graph, tmp_path / "big.png")


# ----- CLI ----- #
def test_cli_single_query_export_and_image(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    net = str(MANUAL / "red_ejemplo_dirigida.json")
    code = main([net, "-m", "floyd_warshall", "-o", "A", "-d", "D",
                 "--export-csv", str(tmp_path / "o.csv"), "--export-json", str(tmp_path / "o.json"),
                 "--image", str(tmp_path / "o.png")])
    out = capsys.readouterr().out
    assert code == 0
    assert "A -> C -> B -> D" in out and "4 km" in out and "OPTIMA_FINITA" in out
    assert "Tiempo de preparación" in out and "Tiempo de consulta" in out
    assert (tmp_path / "o.csv").is_file() and (tmp_path / "o.json").is_file() and (tmp_path / "o.png").is_file()


def test_cli_all_and_multiple_queries(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    net = str(MANUAL / "red_ejemplo_dirigida.json")
    assert main([net, "-o", "A", "-q", "C:B", "-q", "A:Z", "--export-csv", str(tmp_path / "x.csv")]) == 0
    out = capsys.readouterr().out
    assert "A -> Z: INALCANZABLE" in out and "INALCANZABLE: no existe" in out
    with (tmp_path / "x.csv").open(encoding="utf-8", newline="") as fh:
        assert len(list(csv.DictReader(fh))) == 5 + 2


def test_cli_explanations(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(MANUAL / "red_negativa_valida.json"), "-o", "A", "-d", "D"]) == 0
    assert "ENFOQUE_INCOMPATIBLE" in capsys.readouterr().out
    assert main([str(MANUAL / "red_ciclo_negativo_aislado.json"), "-m", "floyd_warshall", "-o", "S", "-d", "T"]) == 0
    assert "ciclo de costo total negativo" in capsys.readouterr().out


def test_cli_errors(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert main([str(tmp_path / "no.json")]) == 2
    assert main([str(MANUAL / "red_ejemplo_dirigida.json"), "-o", "A", "-d", "QQ"]) == 2
    assert "Error" in capsys.readouterr().err


def test_cli_interactive(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    commands = iter([
        f'cargar "{MANUAL / "red_ejemplo_dirigida.json"}"',
        "consulta A D",
        "metodo floyd_warshall",
        "multiple A:D C:B",
        "consulta A XX",
        f'exportar json "{tmp_path / "i.json"}"',
        f'imagen "{tmp_path / "i.png"}"',
        "salir",
    ])
    assert main(["--interactive"], input_fn=lambda _p: next(commands)) == 0
    out = capsys.readouterr().out
    assert "Unidad de medida: km" in out and "Método seleccionado: floyd_warshall" in out
    assert "Error: Nodo inexistente" in out
    assert len(json.loads((tmp_path / "i.json").read_text(encoding="utf-8"))) == 2
    assert (tmp_path / "i.png").is_file()
