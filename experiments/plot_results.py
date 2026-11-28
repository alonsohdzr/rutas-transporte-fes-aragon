"""Fase 4 — Regenera las gráficas a partir ÚNICAMENTE de results/summary_measurements.csv.

Uso:  .\\.venv\\Scripts\\python.exe experiments\\plot_results.py
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
SUMMARY = RESULTS / "summary_measurements.csv"

BLOCK1 = "tamano_conectividad"
BLOCK2 = "consultas_repetidas"
AGG = "todas_las_semillas"
COLORS = {"Dijkstra": "tab:blue", "Floyd-Warshall": "tab:red"}
STYLES = {"baja": "-", "alta": "--"}
MARKERS = {"baja": "o", "alta": "s"}


def _f(value: str) -> float | None:
    return float(value) if value not in ("", None) else None


def load_summary() -> list[dict[str, Any]]:
    if not SUMMARY.exists():
        raise SystemExit(f"No existe {SUMMARY}; ejecute primero experiments/benchmark.py")
    with SUMMARY.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise SystemExit("summary_measurements.csv está vacío.")
    return [r for r in rows if r["aggregation"] == AGG]


def _require(points: list[Any], what: str) -> None:
    if not points:
        raise SystemExit(f"Sin datos reales para la gráfica: {what}")


def _style(ax: Any, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True, which="both", linestyle=":", alpha=0.6)
    ax.legend(loc="best")


def plot_size_connectivity(rows: list[dict[str, Any]]) -> Path:
    data = [r for r in rows if r["experiment_block"] == BLOCK1 and r["status"] != "TIMEOUT"]
    _require(data, BLOCK1)
    fig, ax = plt.subplots(figsize=(8, 5.5))
    for method in ("Dijkstra", "Floyd-Warshall"):
        for dens in ("baja", "alta"):
            pts = sorted(
                (int(r["num_nodes"]), _f(r["median_core_time_ms"]), _f(r["min_core_time_ms"]),
                 _f(r["max_core_time_ms"]))
                for r in data if r["method"] == method and r["density_label"] == dens
            )
            if not pts:
                continue
            x = [p[0] for p in pts]
            med = [p[1] for p in pts]
            lo = [p[1] - p[2] for p in pts]
            hi = [p[3] - p[1] for p in pts]
            ax.errorbar(x, med, yerr=[lo, hi], color=COLORS[method], linestyle=STYLES[dens],
                        marker=MARKERS[dens], capsize=4,
                        label=f"{method} — densidad {dens}")
    ax.set_xscale("log")
    ax.set_yscale("log")
    sizes = sorted({int(r["num_nodes"]) for r in data})
    ax.set_xticks(sizes)
    ax.set_xticklabels([str(s) for s in sizes])
    _style(ax, "Tiempo de cómputo vs tamaño de red (todos los pares; mediana y rango mín–máx)",
           "Tamaño de la red |V| (nodos)", "Tiempo del núcleo (ms, escala log)")
    ax.title.set_fontsize(10)
    path = RESULTS / "grafica_tamano_conectividad.png"
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _crossover(xs: list[float], d_vals: list[float], f_vals: list[float]) -> float | None:
    """Primer cruce (interpolación log-log) donde Dijkstra pasa de ser más rápido a más lento
    que Floyd-Warshall (o viceversa). Devuelve el número de consultas o ``None``."""
    diff = [math.log(d) - math.log(f) for d, f in zip(d_vals, f_vals)]
    for i in range(len(xs) - 1):
        if diff[i] == 0:
            return xs[i]
        if diff[i] * diff[i + 1] < 0:
            t = diff[i] / (diff[i] - diff[i + 1])
            return math.exp(math.log(xs[i]) + t * (math.log(xs[i + 1]) - math.log(xs[i])))
    return None


def plot_repeated_queries(rows: list[dict[str, Any]]) -> tuple[Path, dict[str, float | None]]:
    data = [r for r in rows if r["experiment_block"] == BLOCK2 and r["status"] != "TIMEOUT"]
    _require(data, BLOCK2)
    densities = [d for d in ("baja", "alta") if any(r["density_label"] == d for r in data)]
    fig, axes = plt.subplots(1, len(densities), figsize=(7 * len(densities), 5.5), squeeze=False)
    crossings: dict[str, float | None] = {}
    for ax, dens in zip(axes[0], densities):
        series: dict[str, dict[float, float]] = {}
        origin_pts: dict[str, tuple[float, float]] = {}
        for r in data:
            if r["density_label"] != dens:
                continue
            q, t = float(r["num_queries"]), _f(r["median_core_time_ms"])
            if t is None:
                continue
            if r["scenario"] == "un_origen_todos":
                origin_pts[r["method"]] = (q, t)
            else:
                series.setdefault(r["method"], {})[q] = t
        common = sorted(set.intersection(*(set(s) for s in series.values()))) if series else []
        _require(common, f"{BLOCK2} ({dens})")
        for method, s in series.items():
            ax.plot(common, [s[q] for q in common], color=COLORS[method], marker="o",
                    label=f"{method} (prep. + consultas)")
            if method in origin_pts:
                ax.scatter(*origin_pts[method], color=COLORS[method], marker="*", s=140,
                           edgecolor="black", zorder=5, label=f"{method}: 1 origen → todos")
        cross = None
        if len(series) == 2:
            cross = _crossover(common, [series["Dijkstra"][q] for q in common],
                               [series["Floyd-Warshall"][q] for q in common])
        crossings[dens] = cross
        if cross is not None:
            yc = None
            for q0, q1 in zip(common, common[1:]):
                if q0 <= cross <= q1:
                    t = (math.log(cross) - math.log(q0)) / (math.log(q1) - math.log(q0))
                    yc = math.exp(math.log(series["Dijkstra"][q0]) * (1 - t)
                                  + math.log(series["Dijkstra"][q1]) * t)
            ax.axvline(cross, color="gray", linestyle="-.", linewidth=1)
            if yc is not None:
                ax.scatter([cross], [yc], color="black", zorder=6, s=60,
                           label=f"Cruce ≈ {cross:.0f} consultas")
        else:
            ax.plot([], [], " ", label="Sin cruce en el rango medido")
        ax.set_xscale("log")
        ax.set_yscale("log")
        nodes = int(next(r["num_nodes"] for r in data if r["density_label"] == dens))
        _style(ax, f"Tiempo acumulado vs consultas — |V|={nodes}, densidad {dens}",
               "Número de consultas (escala log)",
               "Tiempo acumulado: preparación + consultas (ms, escala log)")
        ax.title.set_fontsize(10)
    path = RESULTS / "grafica_consultas_repetidas.png"
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path, crossings


def plot_memory(rows: list[dict[str, Any]]) -> Path:
    data = [r for r in rows if r["experiment_block"] == BLOCK1 and r["status"] != "TIMEOUT"
            and r["median_aux_memory_kb"] not in ("", None)]
    _require(data, "memoria auxiliar")
    fig, ax = plt.subplots(figsize=(8, 5.5))
    for method in ("Dijkstra", "Floyd-Warshall"):
        for dens in ("baja", "alta"):
            pts = sorted(
                (int(r["num_nodes"]), _f(r["median_aux_memory_kb"]), _f(r["min_aux_memory_kb"]),
                 _f(r["max_aux_memory_kb"]))
                for r in data if r["method"] == method and r["density_label"] == dens
            )
            if not pts:
                continue
            x = [p[0] for p in pts]
            ax.errorbar(x, [p[1] for p in pts],
                        yerr=[[p[1] - p[2] for p in pts], [p[3] - p[1] for p in pts]],
                        color=COLORS[method], linestyle=STYLES[dens], marker=MARKERS[dens],
                        capsize=4, label=f"{method} — densidad {dens}")
    ax.set_xscale("log")
    ax.set_yscale("log")
    sizes = sorted({int(r["num_nodes"]) for r in data})
    ax.set_xticks(sizes)
    ax.set_xticklabels([str(s) for s in sizes])
    _style(ax, "Memoria auxiliar vs tamaño de red (tracemalloc, todos los pares)",
           "Tamaño de la red |V| (nodos)", "Memoria auxiliar pico (KB, escala log)")
    path = RESULTS / "grafica_memoria_auxiliar.png"
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def main() -> int:
    rows = load_summary()
    paths = [plot_size_connectivity(rows)]
    p2, crossings = plot_repeated_queries(rows)
    paths += [p2, plot_memory(rows)]
    for p in paths:
        print(f"OK {p} ({p.stat().st_size} bytes)")
    for dens, c in crossings.items():
        print(f"Cruce Dijkstra/Floyd-Warshall densidad {dens}: "
              f"{'≈ %.1f consultas' % c if c is not None else 'sin cruce en el rango'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
