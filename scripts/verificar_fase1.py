"""Verifica la Fase 1: instancias manuales, generadores y validaciones de error."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.data_io import DataFormatError, load_graph, load_network  # noqa: E402
from src.generators import generate_suite  # noqa: E402


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> None:
    manual = ROOT / "data" / "instances_manual"
    for path in sorted(manual.iterdir()):
        g = load_graph(path)
        print(f"OK {path.name}: {g.summary()} aisladas={g.isolated_nodes()}")

    gj = load_graph(manual / "red_ejemplo_dirigida.json")
    gc = load_graph(manual / "red_ejemplo_dirigida.csv")
    check(list(gj.edges()) == list(gc.edges()), "JSON y CSV difieren")
    check(gj.isolated_nodes() == ["Z"], "Z debe estar aislado")

    esp = load_graph(manual / "red_casos_especiales.json")
    check(esp.num_raw_edges == 10 and esp.duplicates_simplified == 2, "duplicados")
    check(esp.weight("A", "D") == 4.0, "se conserva el menor peso")
    check(esp.negative_self_loop_nodes == {"L"}, "lazo negativo en L")
    check(len(esp.self_loops) == 2, "dos lazos")
    uni = load_graph(manual / "red_unidireccional.json")
    check(uni.weight("P", "Q") == 3.0 and uni.weight("Q", "P") is None, "unidireccional")
    check(uni.weight("R", "T") == 1.0 and uni.weight("T", "R") == 1.0, "bidireccional")

    with tempfile.TemporaryDirectory() as tmp:
        a = generate_suite(Path(tmp) / "a", (1,))
        b = generate_suite(Path(tmp) / "b", (1,))
        check([(r.name, r.nodes, r.edges) for r in a] == [(r.name, r.nodes, r.edges) for r in b],
              "generadores no deterministas")
        for r in a:
            load_network(r.path)
            if r.kind == "negative_small":
                check(r.has_negative_weights, f"{r.name} sin pesos negativos")
                check(r.has_negative_cycle == ("_ciclo_" in r.name),
                      f"{r.name} ciclo incorrecto")
        print(f"OK generadores deterministas ({len(a)} instancias)")

    base = {"unit": "km", "directed": True,
            "nodes": [{"id": "A", "name": "A"}, {"id": "B", "name": "B"}],
            "edges": [{"source": "A", "target": "B", "weight": 1}]}
    casos = {
        "nodo inexistente": {**base, "edges": [{"source": "A", "target": "X", "weight": 1}]},
        "ID duplicado": {**base, "nodes": base["nodes"] + [{"id": "A", "name": "otro"}]},
        "unidad faltante": {k: v for k, v in base.items() if k != "unit"},
        "peso texto": {**base, "edges": [{"source": "A", "target": "B", "weight": "abc"}]},
        "peso NaN": {**base, "edges": [{"source": "A", "target": "B", "weight": float("nan")}]},
        "peso Inf": {**base, "edges": [{"source": "A", "target": "B", "weight": float("inf")}]},
        "peso -Inf": {**base, "edges": [{"source": "A", "target": "B", "weight": float("-inf")}]},
        "unidades mezcladas": {**base, "edges": [
            {"source": "A", "target": "B", "weight": 1, "unit": "min"}]},
    }
    with tempfile.TemporaryDirectory() as tmp:
        for nombre, data in casos.items():
            p = Path(tmp) / "x.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            try:
                load_network(p)
            except DataFormatError as exc:
                print(f"OK error '{nombre}': {exc}")
            else:
                raise AssertionError(f"no falló: {nombre}")
    print("FASE 1 VERIFICADA")


if __name__ == "__main__":
    main()
