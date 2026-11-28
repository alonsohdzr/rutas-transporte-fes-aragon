"""Punto de entrada único: CLI con argparse y modo interactivo.

Ejemplos::

    python -m src.cli data/instances_manual/red_ejemplo_dirigida.json -o A -d D
    python -m src.cli red.csv --method floyd_warshall -o A            # origen -> todos
    python -m src.cli red.json -q A:D -q C:B --export-csv out.csv --image red.png
    python -m src.cli --interactive
"""

from __future__ import annotations

import argparse
import shlex
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from .algorithms import DijkstraSolver, FloydWarshallSolver, ShortestPathSolver
from .data_io import DataFormatError, load_network
from .exporter import export_csv, export_json, path_to_text
from .graph import GraphError, TransportGraph
from .models import Network, QueryResult, QueryStatus
from .visualizer import MAX_NODES, draw_network

SOLVERS: dict[str, Callable[[], ShortestPathSolver]] = {
    "dijkstra": DijkstraSolver,
    "floyd_warshall": FloydWarshallSolver,
}

EXPLANATIONS: dict[QueryStatus, str] = {
    QueryStatus.INALCANZABLE: (
        "INALCANZABLE: no existe ningún camino dirigido del origen al destino "
        "(nodo aislado o sentido de las aristas incompatible)."
    ),
    QueryStatus.COSTO_NO_ACOTADO: (
        "COSTO_NO_ACOTADO: el destino se alcanza pasando por un ciclo de costo total negativo; "
        "recorrerlo repetidamente reduce el costo sin límite (−∞), por lo que no hay mínimo finito."
    ),
    QueryStatus.ENFOQUE_INCOMPATIBLE: (
        "ENFOQUE_INCOMPATIBLE: Dijkstra solo es correcto con pesos no negativos y esta red "
        "tiene pesos negativos. Cambie a --method floyd_warshall."
    ),
}


# --------------------------------------------------------------------------- #
# Formato de salida
# --------------------------------------------------------------------------- #
def _cost(value: float | None, unit: str) -> str:
    return "—" if value is None else f"{value:g} {unit}"


def format_summary(network: Network, graph: TransportGraph) -> str:
    s = graph.summary()
    isolated = graph.isolated_nodes()
    lines = [
        f"Red: {network.name}",
        f"  Unidad de medida: {network.unit.value}",
        f"  Tipo: {'dirigida' if network.directed else 'no dirigida'}",
        f"  Nodos |V| = {s['nodes']}; aristas |E| = {s['edges']} (originales: {s['raw_edges']}, "
        f"duplicados simplificados: {s['duplicates_simplified']}, lazos: {s['self_loops']})",
        f"  Pesos negativos: {'sí' if s['has_negative_weights'] else 'no'}"
        + (f" (lazos negativos: {s['negative_self_loops']})" if s["negative_self_loops"] else ""),
        f"  Nodos aislados: {', '.join(isolated) if isolated else 'ninguno'}",
        "  Validación: OK (IDs únicos, aristas con nodos existentes, pesos finitos, unidad única)",
    ]
    return "\n".join(lines)


def format_result(res: QueryResult) -> str:
    unit = res.unit.value
    lines = [f"[{res.origin} -> {res.destination}] estado: {res.status.value}"]
    if res.status is QueryStatus.OPTIMA_FINITA:
        lines.append(f"  Ruta: {path_to_text(res.path)}")
        if res.legs:
            lines.append(
                "  Tramos: " + "; ".join(f"{l.origin} -> {l.destination} ({l.cost:g} {unit})" for l in res.legs)
            )
        else:
            lines.append("  Tramos: (ninguno; origen = destino)")
        lines.append(f"  Costo total: {_cost(res.total_cost, unit)}")
    else:
        lines.append(f"  Costo total: {_cost(res.total_cost, unit)}")
        lines.append(f"  Explicación: {EXPLANATIONS[res.status]}")
    lines.append(f"  Método: {res.method}")
    lines.append(
        f"  Tiempo de preparación: {res.prep_time_ms:.4f} ms (una sola vez) | "
        f"Tiempo de consulta: {res.query_time_ms:.4f} ms"
    )
    lines.append(
        f"  Operaciones: {res.operations} | Memoria auxiliar: {res.aux_memory_bytes} B | "
        f"Auditoría de ruta: {'válida' if res.is_valid else 'no aplica / inválida'}"
    )
    lines.append(f"  Mensaje: {res.message}")
    return "\n".join(lines)


def format_all(results: list[QueryResult]) -> str:
    if not results:
        return "(sin resultados)"
    first = results[0]
    lines = [
        f"Origen {first.origin} -> todos | método {first.method} | "
        f"preparación {first.prep_time_ms:.4f} ms (una vez)"
    ]
    seen: set[QueryStatus] = set()
    for r in results:
        if r.status is QueryStatus.OPTIMA_FINITA:
            legs = "; ".join(f"{l.origin}->{l.destination} ({l.cost:g})" for l in r.legs) or "origen = destino"
            lines.append(
                f"  {r.origin} -> {r.destination}: {_cost(r.total_cost, r.unit.value)} | "
                f"{path_to_text(r.path)} | tramos: {legs} | consulta {r.query_time_ms:.4f} ms"
            )
        else:
            lines.append(f"  {r.origin} -> {r.destination}: {r.status.value}")
            seen.add(r.status)
    for status in QueryStatus:
        if status in seen:
            lines.append(f"  * {EXPLANATIONS[status]}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Sesión (red cargada una vez, múltiples consultas)
# --------------------------------------------------------------------------- #
class Session:
    """Mantiene red, grafo, método y último lote de resultados sin recargar el archivo."""

    def __init__(self, method: str = "dijkstra") -> None:
        self.network: Network | None = None
        self.graph: TransportGraph | None = None
        self.solver: ShortestPathSolver | None = None
        self.method = method
        self.results: list[QueryResult] = []

    def load(self, path: str | Path) -> str:
        network = load_network(path)
        self.network = network
        self.graph = TransportGraph.from_network(network)
        self.results = []
        self._prepare()
        return format_summary(network, self.graph)

    def set_method(self, method: str) -> str:
        method = method.strip().lower().replace("-", "_")
        if method not in SOLVERS:
            raise ValueError(f"Método desconocido {method!r}. Opciones: {', '.join(SOLVERS)}")
        self.method = method
        if self.graph is not None:
            self._prepare()
        return f"Método seleccionado: {method}" + self._prep_note()

    def _prepare(self) -> None:
        assert self.graph is not None
        self.solver = SOLVERS[self.method]()
        self.solver.prepare(self.graph)

    def _prep_note(self) -> str:
        if self.solver is None:
            return ""
        return f" (preparación: {self.solver.prep_time_ms:.4f} ms)"

    def _need_solver(self) -> ShortestPathSolver:
        if self.solver is None:
            raise ValueError("No hay red cargada. Cargue un archivo CSV o JSON primero.")
        return self.solver

    def query(self, origin: str, destination: str) -> QueryResult:
        res = self._need_solver().query(origin, destination)
        self.results = [res]
        return res

    def query_all(self, origin: str) -> list[QueryResult]:
        out = list(self._need_solver().query_from_origin(origin).values())
        self.results = out
        return out

    def query_many(self, pairs: Sequence[tuple[str, str]]) -> list[QueryResult]:
        solver = self._need_solver()
        out = [solver.query(o, d) for o, d in pairs]
        self.results = out
        return out

    def export(self, kind: str, path: str | Path) -> Path:
        if not self.results:
            raise ValueError("No hay resultados que exportar; ejecute una consulta primero.")
        return export_csv(self.results, path) if kind == "csv" else export_json(self.results, path)

    def image(self, path: str | Path) -> Path:
        if self.graph is None:
            raise ValueError("No hay red cargada.")
        chosen = next((r for r in reversed(self.results) if r.status is QueryStatus.OPTIMA_FINITA and r.path), None)
        if chosen is None and self.results:
            chosen = self.results[-1]
        return draw_network(self.graph, path, chosen)


def parse_pair(text: str) -> tuple[str, str]:
    """Interpreta ``'A:D'``, ``'A->D'`` o ``'A,D'``."""
    for sep in ("->", ":", ","):
        if sep in text:
            o, d = text.split(sep, 1)
            if o.strip() and d.strip():
                return o.strip(), d.strip()
    raise ValueError(f"Consulta inválida {text!r}; use ORIGEN:DESTINO (p. ej. A:D)")


def _print_results(results: list[QueryResult], all_mode: bool = False) -> None:
    if all_mode:
        print(format_all(results))
    else:
        for res in results:
            print(format_result(res))


# --------------------------------------------------------------------------- #
# Modo interactivo
# --------------------------------------------------------------------------- #
HELP = """Comandos:
  cargar <archivo.csv|json>    carga y valida una red
  metodo <dijkstra|floyd_warshall>
  resumen                      muestra el resumen de validación
  consulta <origen> <destino>
  todos <origen>               origen -> todos los nodos
  multiple A:D C:B ...         varias consultas sobre la misma red
  exportar <csv|json> <ruta>   exporta el último lote de resultados
  imagen <ruta.png>            dibuja la red (<= 20 nodos) resaltando la última ruta
  ayuda | salir"""


def _split(line: str) -> list[str]:
    return [t.strip("'\"") for t in shlex.split(line, posix=False)]


def interactive_loop(session: Session, input_fn: Callable[[str], str] = input) -> None:
    print("Modo interactivo. Escriba 'ayuda' para ver los comandos.")
    while True:
        try:
            line = input_fn("> ")
        except EOFError:
            print()
            return
        try:
            parts = _split(line)
        except ValueError as exc:
            print(f"Error: {exc}")
            continue
        if not parts:
            continue
        cmd, args = parts[0].lower(), parts[1:]
        try:
            if cmd in ("salir", "exit", "quit"):
                return
            elif cmd in ("ayuda", "help"):
                print(HELP)
            elif cmd == "cargar" and len(args) == 1:
                print(session.load(args[0]))
                print(f"Método actual: {session.method}{session._prep_note()}")
            elif cmd == "metodo" and len(args) == 1:
                print(session.set_method(args[0]))
            elif cmd == "resumen":
                if session.network is None or session.graph is None:
                    raise ValueError("No hay red cargada.")
                print(format_summary(session.network, session.graph))
            elif cmd == "consulta" and len(args) == 2:
                _print_results([session.query(args[0], args[1])])
            elif cmd == "todos" and len(args) == 1:
                _print_results(session.query_all(args[0]), all_mode=True)
            elif cmd == "multiple" and args:
                _print_results(session.query_many([parse_pair(a) for a in args]))
            elif cmd == "exportar" and len(args) == 2 and args[0].lower() in ("csv", "json"):
                print(f"Exportado: {session.export(args[0].lower(), args[1])}")
            elif cmd == "imagen" and len(args) == 1:
                print(f"Imagen generada: {session.image(args[0])}")
            else:
                print("Comando no reconocido o argumentos incorrectos. Use 'ayuda'.")
        except (DataFormatError, GraphError, ValueError) as exc:
            print(f"Error: {exc}")


# --------------------------------------------------------------------------- #
# Argumentos y main
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Rutas de costo mínimo en una red de transporte (Dijkstra / Floyd-Warshall).",
    )
    p.add_argument("file", nargs="?", help="red en .csv o .json")
    p.add_argument("-m", "--method", default="dijkstra", choices=sorted(SOLVERS), help="algoritmo (por defecto dijkstra)")
    p.add_argument("-o", "--origin", help="nodo origen")
    p.add_argument("-d", "--destination", help="nodo destino (si se omite con -o: origen -> todos)")
    p.add_argument("-q", "--query", action="append", default=[], metavar="O:D",
                   help="consulta ORIGEN:DESTINO; repetible sobre la misma red")
    p.add_argument("--export-csv", metavar="RUTA", help="exporta los resultados a CSV")
    p.add_argument("--export-json", metavar="RUTA", help="exporta los resultados a JSON")
    p.add_argument("--image", metavar="RUTA.png", help="genera la imagen de la red (<= 20 nodos)")
    p.add_argument("-i", "--interactive", action="store_true", help="modo interactivo")
    return p


def run(args: argparse.Namespace, input_fn: Callable[[str], str] = input) -> int:
    session = Session(args.method)
    if args.file:
        print(session.load(args.file))
        print(f"Método: {session.method} | preparación: {session.solver.prep_time_ms:.4f} ms")  # type: ignore[union-attr]
    elif not args.interactive:
        raise ValueError("Indique un archivo de red o use --interactive.")

    if args.destination and not args.origin:
        raise ValueError("--destination requiere --origin.")
    if args.file:
        if args.origin and args.destination:
            _print_results([session.query(args.origin, args.destination)])
        elif args.origin:
            _print_results(session.query_all(args.origin), all_mode=True)
        if args.query:
            batch = [parse_pair(q) for q in args.query]
            prior = list(session.results)
            _print_results(session.query_many(batch))
            session.results = prior + session.results
    if args.interactive:
        interactive_loop(session, input_fn)
    if args.export_csv:
        print(f"Exportado: {session.export('csv', args.export_csv)}")
    if args.export_json:
        print(f"Exportado: {session.export('json', args.export_json)}")
    if args.image:
        if session.graph is not None and session.graph.num_nodes > MAX_NODES:
            print(f"Aviso: la red tiene más de {MAX_NODES} nodos; no se genera imagen.", file=sys.stderr)
        else:
            print(f"Imagen generada: {session.image(args.image)}")
    return 0


def main(argv: Sequence[str] | None = None, input_fn: Callable[[str], str] = input) -> int:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        return run(args, input_fn)
    except (DataFormatError, GraphError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
