"""Fase 4 — Benchmark experimental de Dijkstra vs Floyd-Warshall.

Protocolo (ver SPEC.md §5, Fase 4):
  * 1 calentamiento + 5 repeticiones por (instancia, escenario, método).
  * Semillas aleatorias [42, 137, 2026]; los casos deterministas (bloque 4) usan 1 configuración.
  * Núcleo cronometrado = ``prepare`` + consultas (+ contadores de resumen). Lectura de archivo,
    generación, impresión y dibujo quedan fuera; ``total_time_ms`` los suma aparte.
  * Ejecuciones < 1 ms: lote controlado (``batch_size``); se registra el tiempo unitario.
  * Límite real por ejecución: cada tarea corre en un proceso hijo que se termina si una
    ejecución excede el límite -> filas ``TIMEOUT`` (sin tiempo 0 ni filas eliminadas).
  * Memoria auxiliar: ``tracemalloc`` solo durante una ejecución dedicada del núcleo
    (el tiempo se mide sin tracemalloc para no distorsionarlo).

Uso:  .\\.venv\\Scripts\\python.exe experiments\\benchmark.py
"""

from __future__ import annotations

import argparse
import csv
import gc
import json
import math
import multiprocessing as mp
import os
import platform
import random
import statistics
import sys
import time
import traceback
import tracemalloc
from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import algorithms  # noqa: E402
from src.algorithms import DijkstraSolver, FloydWarshallSolver  # noqa: E402
from src.data_io import load_graph, load_json, save_json  # noqa: E402
from src.generators import generate_negative_small, generate_nonnegative  # noqa: E402
from src.graph import TransportGraph  # noqa: E402

SEEDS: tuple[int, ...] = (42, 137, 2026)
WARMUP = 1
REPETITIONS = 5
TIMEOUT_S = 30.0
SUBMS_THRESHOLD_MS = 1.0
BATCH_TARGET_MS = 20.0
MAX_BATCH = 100_000
METHODS: tuple[str, ...] = ("Dijkstra", "Floyd-Warshall")

SIZES = (20, 50, 100)
DENSITIES = ("baja", "alta")
NEG_SIZES = (8, 12, 15)
B2_NODES = 50
B2_RANDOM_KS = (2, 5, 10, 20, 50, 100, 200, 500, 1000)

BLOCK1 = "tamano_conectividad"
BLOCK2 = "consultas_repetidas"
BLOCK3 = "costos_negativos"
BLOCK4 = "casos_especiales"
ALL_BLOCKS = (BLOCK1, BLOCK2, BLOCK3, BLOCK4)

STATUS_KEYS = ("OPTIMA_FINITA", "INALCANZABLE", "COSTO_NO_ACOTADO", "ENFOQUE_INCOMPATIBLE")

RAW_FIELDS = [
    "instance_id", "experiment_block", "scenario", "method", "num_nodes", "num_edges",
    "density", "density_label", "seed", "repetition", "is_warmup", "num_queries",
    "status", "is_valid", "outcome_correct",
    "core_time_ms", "prep_time_ms", "query_time_ms", "total_time_ms",
    "load_time_ms", "batch_size", "batch_time_ms",
    "operations", "aux_memory_kb",
    "n_optima_finita", "n_inalcanzable", "n_costo_no_acotado", "n_enfoque_incompatible",
    "n_invalid_routes", "cost_checksum", "message",
]
SUMMARY_FIELDS = [
    "aggregation", "instance_id", "experiment_block", "scenario", "method", "num_nodes",
    "num_edges", "density", "density_label", "seed", "num_queries", "status", "is_valid",
    "outcome_correct", "n_reps", "n_timeouts", "batch_size",
    "median_core_time_ms", "min_core_time_ms", "max_core_time_ms",
    "median_prep_time_ms", "median_query_time_ms", "median_total_time_ms",
    "median_operations", "min_operations", "max_operations",
    "median_aux_memory_kb", "min_aux_memory_kb", "max_aux_memory_kb",
]


# --------------------------------------------------------------------------- #
# Definición de tareas
# --------------------------------------------------------------------------- #
@dataclass
class Task:
    """Una configuración medible: instancia + escenario de consultas + método."""

    instance_id: str
    path: str
    block: str
    scenario: str
    method: str
    seed: int | None
    density_label: str
    query_spec: dict[str, Any]
    num_nodes: int = 0
    num_edges: int = 0
    num_queries: int = 0
    family: str = ""


def _iter_queries(graph: TransportGraph, spec: dict[str, Any]) -> list[tuple[str, str]]:
    ids = graph.node_ids
    kind = spec["kind"]
    if kind == "all_pairs":
        return [(u, v) for u in ids for v in ids]
    if kind == "one_origin":
        return [(spec["origin"], v) for v in ids]
    if kind == "pairs":
        return [(o, d) for o, d in spec["pairs"]]
    raise ValueError(f"Tipo de consulta desconocido: {kind}")


def _random_pairs(ids: list[str], k: int, seed: int) -> list[list[str]]:
    rng = random.Random(seed * 1000 + k)
    distinct = [(u, v) for u in ids for v in ids if u != v]
    return [list(p) for p in rng.sample(distinct, k)]


def build_instances(data_dir: Path) -> dict[str, dict[str, Any]]:
    """Genera y guarda TODAS las instancias exactas en ``data_dir``. Devuelve metadatos."""
    data_dir.mkdir(parents=True, exist_ok=True)
    info: dict[str, dict[str, Any]] = {}

    def store(network: Any, label: str) -> None:
        path = save_json(network, data_dir / f"{network.name}.json")
        graph = TransportGraph.from_network(network)
        info[network.name] = {
            "path": path.as_posix(), "label": label, "num_nodes": graph.num_nodes,
            "num_edges": graph.num_edges, "raw_edges": graph.num_raw_edges,
            "seed": network.metadata.get("seed"),
            "has_negative_weights": graph.has_negative_weights,
            "negative_cycle": network.metadata.get("negative_cycle"),
        }

    for seed in SEEDS:
        for n in SIZES:
            for dens in DENSITIES:
                store(generate_nonnegative(n, dens, seed), dens)
        for n in NEG_SIZES:
            for cyc in (False, True):
                store(generate_negative_small(n, cyc, seed), "n/a")
    for manual in sorted((ROOT / "data" / "instances_manual").glob("*.json")):
        net = load_json(manual)
        net.name = f"manual_{manual.stem}"
        net.metadata = {**net.metadata, "kind": "manual", "seed": None}
        store(net, "n/a")
    return info


def build_tasks(
    info: dict[str, dict[str, Any]], data_dir: Path, blocks: tuple[str, ...]
) -> list[Task]:
    tasks: list[Task] = []

    def add(inst: str, block: str, scenario: str, spec: dict[str, Any], seed: int | None) -> None:
        meta = info[inst]
        for method in METHODS:
            tasks.append(Task(
                instance_id=inst, path=meta["path"], block=block, scenario=scenario,
                method=method, seed=seed, density_label=meta["label"], query_spec=spec,
                num_nodes=meta["num_nodes"], num_edges=meta["num_edges"],
                family=inst.rsplit("_s", 1)[0] if seed is not None else inst,
            ))

    if BLOCK1 in blocks:
        for seed in SEEDS:
            for n in SIZES:
                for dens in DENSITIES:
                    add(f"nonneg_n{n}_{dens}_s{seed}", BLOCK1, "todos_los_pares",
                        {"kind": "all_pairs"}, seed)

    if BLOCK2 in blocks:
        for seed in SEEDS:
            for dens in DENSITIES:
                inst = f"nonneg_n{B2_NODES}_{dens}_s{seed}"
                graph = load_graph(info[inst]["path"])
                ids = graph.node_ids
                sets: dict[str, Any] = {}
                scenarios: list[tuple[str, dict[str, Any]]] = []
                one = _random_pairs(ids, 1, seed)
                scenarios.append(("una_consulta", {"kind": "pairs", "pairs": one}))
                sets["una_consulta"] = one
                for k in B2_RANDOM_KS:
                    pairs = _random_pairs(ids, k, seed)
                    scenarios.append((f"k_aleatorias_{k}", {"kind": "pairs", "pairs": pairs}))
                    sets[f"k_aleatorias_{k}"] = pairs
                origin = random.Random(seed).choice(ids)
                scenarios.append(("un_origen_todos", {"kind": "one_origin", "origin": origin}))
                sets["un_origen_todos"] = {"origin": origin}
                scenarios.append(("todos_los_pares", {"kind": "all_pairs"}))
                (data_dir / f"queries_{inst}.json").write_text(
                    json.dumps(sets, indent=2) + "\n", encoding="utf-8")
                for name, spec in scenarios:
                    add(inst, BLOCK2, name, spec, seed)

    if BLOCK3 in blocks:
        for seed in SEEDS:
            for n in NEG_SIZES:
                for tag in ("sinciclo", "ciclo"):
                    add(f"neg_n{n}_{tag}_s{seed}", BLOCK3, "todos_los_pares",
                        {"kind": "all_pairs"}, seed)

    if BLOCK4 in blocks:
        def pair(a: str, b: str) -> dict[str, Any]:
            return {"kind": "pairs", "pairs": [[a, b]]}

        special: list[tuple[str, str, dict[str, Any]]] = [
            ("red_ejemplo_dirigida", "todos_los_pares", {"kind": "all_pairs"}),
            ("red_ejemplo_dirigida", "origen_igual_destino", pair("A", "A")),
            ("red_ejemplo_dirigida", "desconexion", pair("A", "Z")),
            ("red_ejemplo_dirigida", "ruta_normal", pair("A", "D")),
            ("red_empates", "todos_los_pares", {"kind": "all_pairs"}),
            ("red_empates", "empate", pair("A", "D")),
            ("red_empates", "origen_igual_destino", pair("D", "D")),
            ("red_unidireccional", "todos_los_pares", {"kind": "all_pairs"}),
            ("red_unidireccional", "desconexion", pair("Q", "P")),
            ("red_casos_especiales", "todos_los_pares", {"kind": "all_pairs"}),
            ("red_casos_especiales", "costo_cero", pair("A", "C")),
            ("red_casos_especiales", "origen_igual_destino", pair("C", "C")),
            ("red_casos_especiales", "ciclo_negativo_en_lazo", pair("L", "L")),
            ("red_casos_especiales", "duplicados_minimo", pair("A", "D")),
            ("red_ciclo_negativo_aislado", "todos_los_pares", {"kind": "all_pairs"}),
            ("red_ciclo_negativo_aislado", "costo_no_acotado", pair("S", "T")),
            ("red_ciclo_negativo_aislado", "region_independiente", pair("A", "D")),
        ]
        for stem, scenario, spec in special:
            add(f"manual_{stem}", BLOCK4, scenario, spec, None)

    return tasks


# --------------------------------------------------------------------------- #
# Núcleo medido (se ejecuta en el proceso hijo)
# --------------------------------------------------------------------------- #
def _new_tally() -> dict[str, Any]:
    return {**{k: 0 for k in STATUS_KEYS}, "invalid": 0, "checksum": 0.0, "ops": 0, "prep_ns": 0}


def _count(tally: dict[str, Any], res: Any) -> None:
    tally[res.status.value] += 1
    tally["ops"] += res.operations
    if res.status.value == "OPTIMA_FINITA":
        tally["checksum"] += res.total_cost
        if not res.is_valid:
            tally["invalid"] += 1


def _core(graph: TransportGraph, method: str, spec: dict[str, Any]) -> dict[str, Any]:
    """prepare + consultas. Los resultados se cuentan y se descartan (no se retienen)."""
    solver = DijkstraSolver() if method == "Dijkstra" else FloydWarshallSolver()
    t0 = time.perf_counter_ns()
    solver.prepare(graph)
    prep_ns = time.perf_counter_ns() - t0
    tally = _new_tally()
    tally["prep_ns"] = prep_ns
    tally["ops"] = solver.prep_operations
    kind = spec["kind"]
    if kind == "pairs":
        for o, d in spec["pairs"]:
            _count(tally, solver.query(o, d))
    elif kind == "one_origin":
        for res in solver.query_from_origin(spec["origin"]).values():
            _count(tally, res)
    else:
        for u in graph.node_ids:
            for res in solver.query_from_origin(u).values():
                _count(tally, res)
    return tally


def _timing_only_measure(fn: Any) -> tuple[Any, float, int]:
    """Sustituye ``algorithms._measure`` en el benchmark: sin tracemalloc interno.

    El benchmark mide tiempo (perf_counter) y memoria (tracemalloc) en ejecuciones separadas.
    """
    return fn(), 0.0, 0


def _worker(conn: Any, task: Task, reps: int) -> None:
    try:
        algorithms._measure = _timing_only_measure  # type: ignore[assignment]
        spec = task.query_spec
        batch = 1
        for rep in range(0, reps + 1):  # rep 0 = calentamiento
            gc.collect()
            t0 = time.perf_counter_ns()
            graph = load_graph(task.path)
            load_ms = (time.perf_counter_ns() - t0) / 1e6
            gc.disable()
            try:
                t0 = time.perf_counter_ns()
                tally = _core(graph, task.method, spec)
                for _ in range(batch - 1):
                    tally = _core(graph, task.method, spec)
                batch_ns = time.perf_counter_ns() - t0
            finally:
                gc.enable()
            t1 = time.perf_counter_ns()
            payload = dict(tally)
            post_ms = (time.perf_counter_ns() - t1) / 1e6
            batch_ms = batch_ns / 1e6
            core_ms = batch_ms / batch
            payload.update(
                rep=rep, batch_size=batch, batch_time_ms=batch_ms, core_ms=core_ms,
                prep_ms=tally["prep_ns"] / 1e6, load_ms=load_ms,
                total_ms=load_ms + core_ms + post_ms,
            )
            conn.send(("rep", payload))
            if rep == 0 and core_ms < SUBMS_THRESHOLD_MS:
                batch = min(MAX_BATCH, max(2, math.ceil(BATCH_TARGET_MS / max(core_ms, 1e-4))))
        # Ejecución dedicada de memoria (tracemalloc solo durante el núcleo).
        graph = load_graph(task.path)
        gc.collect()
        tracemalloc.start()
        try:
            base, _ = tracemalloc.get_traced_memory()
            tracemalloc.reset_peak()
            _core(graph, task.method, spec)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        conn.send(("mem", max(0, peak - base)))
        conn.send(("done", None))
    except Exception:  # noqa: BLE001 - se informa explícitamente al padre
        conn.send(("error", traceback.format_exc()))
    finally:
        conn.close()


@dataclass
class TaskOutcome:
    reps: list[dict[str, Any]] = field(default_factory=list)  # incluye rep 0
    memory_bytes: int | None = None
    timeout_at: int | None = None  # repetición donde ocurrió el timeout
    memory_timeout: bool = False
    error: str | None = None


def run_task(task: Task, timeout_s: float, reps: int) -> TaskOutcome:
    """Ejecuta una tarea en un proceso hijo imponiendo ``timeout_s`` a CADA ejecución."""
    ctx = mp.get_context("spawn")
    parent, child = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_worker, args=(child, task, reps), daemon=True)
    proc.start()
    child.close()
    out = TaskOutcome()
    try:
        while True:
            if not parent.poll(timeout_s):
                if len(out.reps) <= reps:
                    out.timeout_at = len(out.reps)
                else:
                    out.memory_timeout = True
                break
            try:
                kind, payload = parent.recv()
            except EOFError:
                out.error = "El proceso hijo terminó inesperadamente."
                break
            if kind == "rep":
                out.reps.append(payload)
            elif kind == "mem":
                out.memory_bytes = payload
            elif kind == "error":
                out.error = payload
                break
            elif kind == "done":
                break
    finally:
        if proc.is_alive():
            proc.terminate()
        proc.join(5)
        parent.close()
    return out


# --------------------------------------------------------------------------- #
# Referencia independiente (Bellman-Ford) para verificar corrección en redes pequeñas
# --------------------------------------------------------------------------- #
def bellman_ford_reference(graph: TransportGraph) -> dict[tuple[str, str], tuple[str, float]]:
    ids = graph.node_ids
    edges = list(graph.edges())
    neg_loops = set(graph.negative_self_loop_nodes)
    table: dict[tuple[str, str], tuple[str, float]] = {}
    for s in ids:
        dist: dict[str, float] = {s: 0.0}
        affected: set[str] = set()
        for rnd in range(len(ids)):
            changed = False
            for u, v, w in edges:
                if u in dist and dist[u] + w < dist.get(v, math.inf) - 1e-12:
                    dist[v] = dist[u] + w
                    changed = True
                    if rnd == len(ids) - 1:
                        affected.add(v)
            if not changed:
                break
        affected |= {x for x in neg_loops if x in dist}
        stack = list(affected)
        while stack:
            u = stack.pop()
            for v in graph.adjacency[u]:
                if v not in affected:
                    affected.add(v)
                    stack.append(v)
        for t in ids:
            if t in affected:
                table[(s, t)] = ("unb", 0.0)
            elif t in dist:
                table[(s, t)] = ("fin", dist[t])
            else:
                table[(s, t)] = ("unr", 0.0)
    return table


def expected_tally(graph: TransportGraph, spec: dict[str, Any]) -> dict[str, Any]:
    ref = bellman_ford_reference(graph)
    exp = {k: 0 for k in STATUS_KEYS}
    exp["checksum"] = 0.0
    for q in _iter_queries(graph, spec):
        kind, cost = ref[q]
        if kind == "fin":
            exp["OPTIMA_FINITA"] += 1
            exp["checksum"] += cost
        elif kind == "unb":
            exp["COSTO_NO_ACOTADO"] += 1
        else:
            exp["INALCANZABLE"] += 1
    return exp


def _same_tally(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return all(a[k] == b[k] for k in STATUS_KEYS) and abs(a["checksum"] - b["checksum"]) <= 1e-6


# --------------------------------------------------------------------------- #
# Construcción de filas
# --------------------------------------------------------------------------- #
def aggregate_status(p: dict[str, Any]) -> str:
    if p["ENFOQUE_INCOMPATIBLE"]:
        return "ENFOQUE_INCOMPATIBLE"
    if p["COSTO_NO_ACOTADO"]:
        return "COSTO_NO_ACOTADO"
    if p["OPTIMA_FINITA"]:
        return "OPTIMA_FINITA"
    return "INALCANZABLE"


def _msg_for(p: dict[str, Any]) -> str:
    return ";".join(f"{k}={p[k]}" for k in STATUS_KEYS)


def make_rows(task: Task, out: TaskOutcome, reps: int) -> list[dict[str, Any]]:
    n = task.num_nodes
    base = {
        "instance_id": task.instance_id, "experiment_block": task.block,
        "scenario": task.scenario, "method": task.method, "num_nodes": n,
        "num_edges": task.num_edges, "density": task.num_edges / (n * (n - 1)),
        "density_label": task.density_label, "seed": task.seed,
        "num_queries": task.num_queries,
    }
    rows: list[dict[str, Any]] = []
    mem_kb = None if out.memory_bytes is None else out.memory_bytes / 1024.0
    for rep in range(0, reps + 1):
        row = {k: None for k in RAW_FIELDS}
        row.update(base)
        row["repetition"] = rep
        row["is_warmup"] = rep == 0
        data = out.reps[rep] if rep < len(out.reps) else None
        if data is None:
            if out.error is not None:
                row["status"], row["message"] = "ERROR", out.error.strip().splitlines()[-1]
            else:
                row["status"] = "TIMEOUT"
                row["message"] = f"Ejecución > {TIMEOUT_S_ACTIVE:g} s; abortada."
            row["is_valid"] = None
            rows.append(row)
            continue
        row.update(
            status=aggregate_status(data),
            is_valid=data["invalid"] == 0 and data["ENFOQUE_INCOMPATIBLE"] == 0,
            core_time_ms=data["core_ms"], prep_time_ms=data["prep_ms"],
            query_time_ms=max(0.0, data["core_ms"] - data["prep_ms"]),
            total_time_ms=data["total_ms"], load_time_ms=data["load_ms"],
            batch_size=data["batch_size"], batch_time_ms=data["batch_time_ms"],
            operations=data["ops"], aux_memory_kb=mem_kb,
            n_optima_finita=data["OPTIMA_FINITA"], n_inalcanzable=data["INALCANZABLE"],
            n_costo_no_acotado=data["COSTO_NO_ACOTADO"],
            n_enfoque_incompatible=data["ENFOQUE_INCOMPATIBLE"],
            n_invalid_routes=data["invalid"], cost_checksum=data["checksum"],
            message=_msg_for(data),
        )
        rows.append(row)
    return rows


TIMEOUT_S_ACTIVE = TIMEOUT_S


def annotate_correctness(tasks: list[Task], rows_by_task: list[list[dict[str, Any]]]) -> None:
    """Rellena ``outcome_correct`` (fuera de la medición)."""
    groups: dict[tuple[str, str, str], dict[str, tuple[Task, list[dict[str, Any]]]]] = {}
    for task, rows in zip(tasks, rows_by_task):
        groups.setdefault((task.block, task.instance_id, task.scenario), {})[task.method] = (task, rows)
    graphs: dict[str, TransportGraph] = {}
    for (_, inst, _sc), methods in groups.items():
        task0 = next(iter(methods.values()))[0]
        graph = graphs.setdefault(inst, load_graph(task0.path))
        small = graph.num_nodes <= 15
        exp = expected_tally(graph, task0.query_spec) if small else None
        nq = len(_iter_queries(graph, task0.query_spec))
        measured: dict[str, dict[str, Any] | None] = {}
        for m, (_, rows) in methods.items():
            ok_rows = [r for r in rows if r["status"] not in ("TIMEOUT", "ERROR")]
            measured[m] = (
                {**{k: ok_rows[-1][f] for k, f in zip(
                    STATUS_KEYS, ("n_optima_finita", "n_inalcanzable",
                                  "n_costo_no_acotado", "n_enfoque_incompatible"))},
                 "checksum": ok_rows[-1]["cost_checksum"]} if ok_rows else None
            )
        for m, (task, rows) in methods.items():
            task.num_queries = nq
            tl = measured[m]
            fw = measured.get("Floyd-Warshall")
            dj = measured.get("Dijkstra")
            if tl is None:
                correct: bool | None = None
            elif m == "Dijkstra" and graph.has_negative_weights:
                correct = tl["ENFOQUE_INCOMPATIBLE"] == nq
            elif exp is not None:
                correct = _same_tally(tl, exp)
            elif fw is not None and dj is not None:
                correct = _same_tally(fw, dj)
            else:
                correct = None
            for r in rows:
                r["num_queries"] = nq
                if r["status"] not in ("TIMEOUT", "ERROR"):
                    r["outcome_correct"] = correct


# --------------------------------------------------------------------------- #
# Resumen
# --------------------------------------------------------------------------- #
def _stats(values: list[float]) -> tuple[float | None, float | None, float | None]:
    vals = [v for v in values if v is not None]
    if not vals:
        return None, None, None
    return statistics.median(vals), min(vals), max(vals)


def _summary_row(group: list[dict[str, Any]], aggregation: str, instance_id: str) -> dict[str, Any]:
    timed = [r for r in group if not r["is_warmup"]]
    ok = [r for r in timed if r["status"] not in ("TIMEOUT", "ERROR")]
    n_to = sum(1 for r in timed if r["status"] == "TIMEOUT")
    n_err = sum(1 for r in timed if r["status"] == "ERROR")
    first = group[0]
    if n_err:
        status = "ERROR"
    elif n_to:
        status = "TIMEOUT"
    else:
        status = sorted({r["status"] for r in ok})[0] if len({r["status"] for r in ok}) == 1 \
            else "MIXTO(" + "|".join(sorted({r["status"] for r in ok})) + ")"
    row: dict[str, Any] = {k: None for k in SUMMARY_FIELDS}
    row.update(
        aggregation=aggregation, instance_id=instance_id,
        experiment_block=first["experiment_block"], scenario=first["scenario"],
        method=first["method"], num_nodes=first["num_nodes"], num_edges=first["num_edges"],
        density=first["density"], density_label=first["density_label"],
        seed=first["seed"] if aggregation == "instancia" else "todas",
        num_queries=first["num_queries"], status=status,
        is_valid=(all(r["is_valid"] for r in ok) and not n_to and not n_err) if ok else None,
        outcome_correct=(all(r["outcome_correct"] for r in ok)
                         if ok and all(r["outcome_correct"] is not None for r in ok) else None),
        n_reps=len(timed), n_timeouts=n_to,
        batch_size=statistics.median([r["batch_size"] for r in ok]) if ok else None,
    )
    for src, prefix in (("core_time_ms", "core_time_ms"), ("operations", "operations"),
                        ("aux_memory_kb", "aux_memory_kb")):
        med, lo, hi = _stats([r[src] for r in ok])
        row[f"median_{prefix}"], row[f"min_{prefix}"], row[f"max_{prefix}"] = med, lo, hi
    row["median_prep_time_ms"] = _stats([r["prep_time_ms"] for r in ok])[0]
    row["median_query_time_ms"] = _stats([r["query_time_ms"] for r in ok])[0]
    row["median_total_time_ms"] = _stats([r["total_time_ms"] for r in ok])[0]
    return row


def build_summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_inst: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    by_cfg: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for r in rows:
        by_inst.setdefault(
            (r["instance_id"], r["experiment_block"], r["scenario"], r["method"]), []).append(r)
        if r["seed"] is not None:
            fam = str(r["instance_id"]).rsplit("_s", 1)[0]
            by_cfg.setdefault((fam, r["experiment_block"], r["scenario"], r["method"]), []).append(r)
    out = [_summary_row(g, "instancia", k[0]) for k, g in by_inst.items()]
    out += [_summary_row(g, "todas_las_semillas", k[0]) for k, g in by_cfg.items()]
    return out


def write_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    def fmt(v: Any) -> Any:
        if v is None:
            return ""
        if isinstance(v, bool):
            return "True" if v else "False"
        if isinstance(v, float):
            return repr(v)
        return v

    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: fmt(r.get(k)) for k in fields})


# --------------------------------------------------------------------------- #
# Metadatos del entorno
# --------------------------------------------------------------------------- #
def _cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as key:
                return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    return platform.processor() or platform.machine()


def environment_metadata(timeout_s: float, blocks: tuple[str, ...]) -> dict[str, Any]:
    deps = {}
    for dist in importlib_metadata.distributions():
        name = dist.metadata["Name"]
        if name:
            deps[name] = dist.version
    clock = time.get_clock_info("perf_counter")
    return {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": sys.version,
        "python_executable": sys.executable,
        "implementation": platform.python_implementation(),
        "os": platform.platform(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "cpu": _cpu_name(),
        "cpu_logical_cores": os.cpu_count(),
        "dependencies": dict(sorted(deps.items(), key=lambda kv: kv[0].lower())),
        "seeds": list(SEEDS),
        "timeout_seconds": timeout_s,
        "warmup_runs": WARMUP,
        "repetitions": REPETITIONS,
        "blocks": list(blocks),
        "methods": list(METHODS),
        "timing": {
            "clock": "time.perf_counter_ns", "clock_resolution_s": clock.resolution,
            "garbage_collector": "gc.collect() antes y gc deshabilitado durante el núcleo",
            "core": "prepare + consultas + contadores de resumen (resultados no retenidos)",
            "excluded_from_core": ["lectura de archivo", "generación de instancias",
                                   "impresión", "dibujo"],
            "total_time_ms": "lectura de archivo + núcleo (unitario) + resumen de resultados",
            "submillisecond_batching": {
                "threshold_ms": SUBMS_THRESHOLD_MS, "target_batch_ms": BATCH_TARGET_MS,
                "max_batch_size": MAX_BATCH,
                "rule": "si el calentamiento dura < 1 ms, batch_size = ceil(20 ms / t_calentamiento)",
            },
        },
        "memory": {
            "tool": "tracemalloc",
            "scope": "una ejecución dedicada del núcleo por configuración (sin cronometrar); "
                     "pico - base; incluye matrices/cachés del algoritmo y contadores",
        },
        "timeout_enforcement": "proceso hijo (spawn) por configuración; si una ejecución excede "
                               "el límite se termina el proceso y las ejecuciones pendientes se "
                               "registran con status TIMEOUT sin tiempo",
        "random_vs_deterministic": "bloques 1-3 con 3 semillas; bloque 4 (manual) 1 configuración",
        "correctness_check": "Bloques 3-4: referencia Bellman-Ford independiente; bloques 1-2: "
                             "acuerdo Dijkstra vs Floyd-Warshall",
    }


# --------------------------------------------------------------------------- #
def main() -> int:
    global TIMEOUT_S_ACTIVE
    parser = argparse.ArgumentParser(description="Benchmark Dijkstra vs Floyd-Warshall (Fase 4).")
    parser.add_argument("--timeout", type=float, default=TIMEOUT_S, help="límite por ejecución (s)")
    parser.add_argument("--blocks", nargs="+", default=list(ALL_BLOCKS), choices=ALL_BLOCKS)
    parser.add_argument("--results-dir", default=str(ROOT / "results"))
    parser.add_argument("--data-dir", default=str(ROOT / "data" / "instances_exp"))
    args = parser.parse_args()
    TIMEOUT_S_ACTIVE = args.timeout
    blocks = tuple(args.blocks)
    results_dir, data_dir = Path(args.results_dir), Path(args.data_dir)
    results_dir.mkdir(parents=True, exist_ok=True)

    meta = environment_metadata(args.timeout, blocks)
    meta_path = results_dir / "experiment_metadata.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    info = build_instances(data_dir)
    (data_dir / "manifest.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tasks = build_tasks(info, data_dir, blocks)
    print(f"{len(info)} instancias guardadas en {data_dir}; {len(tasks)} configuraciones.")

    start = time.perf_counter()
    outcomes: list[TaskOutcome] = []
    for i, task in enumerate(tasks, 1):
        out = run_task(task, args.timeout, REPETITIONS)
        outcomes.append(out)
        flag = "TIMEOUT" if out.timeout_at is not None else ("ERROR" if out.error else "ok")
        print(f"[{i}/{len(tasks)}] {task.block}/{task.instance_id}/{task.scenario}/"
              f"{task.method}: {flag}", flush=True)
        if out.error:
            print(out.error, file=sys.stderr)

    rows_by_task: list[list[dict[str, Any]]] = []
    for task, out in zip(tasks, outcomes):
        rows_by_task.append(make_rows(task, out, REPETITIONS))
    annotate_correctness(tasks, rows_by_task)
    rows = [r for group in rows_by_task for r in group]

    write_csv(results_dir / "raw_measurements.csv", RAW_FIELDS, rows)
    summary = build_summary(rows)
    write_csv(results_dir / "summary_measurements.csv", SUMMARY_FIELDS, summary)

    meta["finished_utc"] = datetime.now(timezone.utc).isoformat()
    meta["wall_time_seconds"] = time.perf_counter() - start
    meta["num_instances"] = len(info)
    meta["num_configurations"] = len(tasks)
    meta["num_raw_rows"] = len(rows)
    meta["num_timeouts"] = sum(1 for r in rows if r["status"] == "TIMEOUT")
    meta["num_errors"] = sum(1 for r in rows if r["status"] == "ERROR")
    meta["memory_run_timeouts"] = sum(1 for o in outcomes if o.memory_timeout)
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"raw_measurements.csv: {len(rows)} filas | summary_measurements.csv: "
          f"{len(summary)} filas | TIMEOUT={meta['num_timeouts']} ERROR={meta['num_errors']}")
    return 1 if meta["num_errors"] else 0


if __name__ == "__main__":
    mp.freeze_support()
    sys.exit(main())

