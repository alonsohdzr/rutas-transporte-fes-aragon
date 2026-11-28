"""Dibujo de redes pequeñas (<= 20 nodos) con matplotlib puro, exportado a PNG."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyArrowPatch  # noqa: E402

from .graph import TransportGraph  # noqa: E402
from .models import QueryResult, QueryStatus  # noqa: E402

MAX_NODES = 20
CURVE_RAD = 0.28
COLOR_EDGE = "#7f8c8d"
COLOR_PATH = "#d62728"
COLOR_NODE = "#aed6f1"
COLOR_PATH_NODE = "#f5b7b1"
COLOR_ISOLATED = "#e5e7e9"


def _positions(ids: list[str]) -> dict[str, tuple[float, float]]:
    n = len(ids)
    if n == 1:
        return {ids[0]: (0.0, 0.0)}
    return {
        node: (math.cos(math.pi / 2 - 2 * math.pi * i / n), math.sin(math.pi / 2 - 2 * math.pi * i / n))
        for i, node in enumerate(ids)
    }


def _fmt(value: float) -> str:
    return f"{value:g}"


def _title(graph: TransportGraph, result: QueryResult | None) -> str:
    unit = graph.unit.value if graph.unit else ""
    base = graph.name or "Red"
    if result is None:
        return f"{base} ({graph.num_nodes} nodos, unidad: {unit})"
    if result.status is QueryStatus.OPTIMA_FINITA and result.total_cost is not None:
        return (
            f"Ruta óptima {result.origin} → {result.destination} | "
            f"costo = {_fmt(result.total_cost)} {result.unit.value} | {result.method}"
        )
    return (
        f"Sin ruta óptima {result.origin} → {result.destination} | "
        f"estado: {result.status.value} | unidad: {result.unit.value}"
    )


def draw_network(
    graph: TransportGraph,
    output_path: str | Path,
    result: QueryResult | None = None,
) -> Path:
    """Dibuja ``graph`` y resalta la ruta de ``result`` (si es ``OPTIMA_FINITA``). Guarda PNG."""
    ids = graph.node_ids
    if not ids:
        raise ValueError("La red no tiene nodos que dibujar.")
    if len(ids) > MAX_NODES:
        raise ValueError(
            f"La red tiene {len(ids)} nodos; el visualizador solo admite hasta {MAX_NODES}."
        )
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    pos = _positions(ids)
    isolated = set(graph.isolated_nodes())
    path_nodes: set[str] = set()
    path_edges: set[tuple[str, str]] = set()
    if result is not None and result.status is QueryStatus.OPTIMA_FINITA and result.path:
        path_nodes = set(result.path)
        path_edges = set(zip(result.path, result.path[1:]))

    fig, ax = plt.subplots(figsize=(8.5, 8))
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-1.45, 1.45)
    ax.set_ylim(-1.45, 1.45)

    edges = list(graph.edges())
    present = {(u, v) for u, v, _ in edges}
    ordered = [e for e in edges if (e[0], e[1]) not in path_edges] + [
        e for e in edges if (e[0], e[1]) in path_edges
    ]
    for u, v, w in ordered:
        highlighted = (u, v) in path_edges
        two_way = (v, u) in present
        rad = CURVE_RAD if two_way else 0.0
        (x1, y1), (x2, y2) = pos[u], pos[v]
        arrow = FancyArrowPatch(
            (x1, y1), (x2, y2),
            arrowstyle="-|>", mutation_scale=18,
            connectionstyle=f"arc3,rad={rad}",
            color=COLOR_PATH if highlighted else COLOR_EDGE,
            linewidth=3.2 if highlighted else 1.3,
            shrinkA=16, shrinkB=16,
            zorder=3 if highlighted else 2,
        )
        ax.add_patch(arrow)
        # Punto medio de la curva cuadrática de arc3: mid + 0.5 * rad * (dy, -dx)
        dx, dy = x2 - x1, y2 - y1
        lx = (x1 + x2) / 2 + 0.5 * rad * dy
        ly = (y1 + y2) / 2 - 0.5 * rad * dx
        ax.text(
            lx, ly, _fmt(w), ha="center", va="center", fontsize=9, zorder=5,
            color=COLOR_PATH if highlighted else "#2c3e50",
            fontweight="bold" if highlighted else "normal",
            bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.9},
        )

    for node in ids:
        x, y = pos[node]
        if node in isolated:
            face, edge, style = COLOR_ISOLATED, "#566573", "--"
        elif node in path_nodes:
            face, edge, style = COLOR_PATH_NODE, COLOR_PATH, "-"
        else:
            face, edge, style = COLOR_NODE, "#1b4f72", "-"
        ax.scatter(
            [x], [y], s=900, c=face, edgecolors=edge, linewidths=2,
            linestyle=style, zorder=4,
        )
        ax.text(x, y, node, ha="center", va="center", fontsize=11, fontweight="bold", zorder=6)

    handles = [
        Line2D([0], [0], color=COLOR_EDGE, lw=1.5, label="Arista"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor=COLOR_NODE,
               markeredgecolor="#1b4f72", markersize=12, label="Nodo"),
    ]
    if path_edges:
        handles.append(Line2D([0], [0], color=COLOR_PATH, lw=3.2, label="Ruta óptima"))
    if isolated:
        handles.append(
            Line2D([0], [0], marker="o", color="w", markerfacecolor=COLOR_ISOLATED,
                   markeredgecolor="#566573", markersize=12, label="Nodo aislado")
        )
    ax.legend(handles=handles, loc="lower left", fontsize=8, frameon=True)
    ax.set_title(_title(graph, result), fontsize=11)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return output_path
