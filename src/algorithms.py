"""Algoritmos de ruta de costo mínimo: Dijkstra y Floyd-Warshall (sin librerías de grafos)."""

from __future__ import annotations

import time
import tracemalloc
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from .graph import GraphError, TransportGraph
from .models import QueryResult, QueryStatus, RouteLeg, UnitType

INF: float = float("inf")
NEG_CYCLE_EPS: float = -1e-12
COST_TOL: float = 1e-9


# --------------------------------------------------------------------------- #
# Cola de prioridad propia
# --------------------------------------------------------------------------- #
class BinaryMinHeap:
    """Min-heap binario implementado desde cero. Desempata por orden de inserción."""

    def __init__(self) -> None:
        self._data: list[tuple[float, int, Any]] = []
        self._counter: int = 0
        self.operations: int = 0  # comparaciones + intercambios

    def __len__(self) -> int:
        return len(self._data)

    def is_empty(self) -> bool:
        return not self._data

    def push(self, priority: float, item: Any) -> None:
        self._data.append((priority, self._counter, item))
        self._counter += 1
        self._sift_up(len(self._data) - 1)

    def pop(self) -> tuple[float, Any]:
        """Extrae ``(prioridad, item)`` mínimo; lanza ``IndexError`` si está vacío."""
        if not self._data:
            raise IndexError("pop de un heap vacío")
        top = self._data[0]
        last = self._data.pop()
        if self._data:
            self._data[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def peek(self) -> tuple[float, Any]:
        if not self._data:
            raise IndexError("peek de un heap vacío")
        return self._data[0][0], self._data[0][2]

    def _less(self, i: int, j: int) -> bool:
        self.operations += 1
        a, b = self._data[i], self._data[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i: int, j: int) -> None:
        self.operations += 1
        self._data[i], self._data[j] = self._data[j], self._data[i]

    def _sift_up(self, i: int) -> None:
        while i > 0:
            parent = (i - 1) // 2
            if self._less(i, parent):
                self._swap(i, parent)
                i = parent
            else:
                break

    def _sift_down(self, i: int) -> None:
        n = len(self._data)
        while True:
            left, right, smallest = 2 * i + 1, 2 * i + 2, i
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == i:
                break
            self._swap(i, smallest)
            i = smallest


# --------------------------------------------------------------------------- #
# Medición y auditoría
# --------------------------------------------------------------------------- #
def _measure(fn: Callable[[], Any]) -> tuple[Any, float, int]:
    """Ejecuta ``fn`` midiendo ms y pico de memoria auxiliar (tracemalloc, solo esa fase)."""
    started_here = not tracemalloc.is_tracing()
    if started_here:
        tracemalloc.start()
    base, _ = tracemalloc.get_traced_memory()
    tracemalloc.reset_peak()
    t0 = time.perf_counter_ns()
    try:
        value = fn()
        elapsed_ms = (time.perf_counter_ns() - t0) / 1e6
        _, peak = tracemalloc.get_traced_memory()
    finally:
        if started_here:
            tracemalloc.stop()
    return value, elapsed_ms, max(0, peak - base)


def verify_route(graph: TransportGraph, result: QueryResult) -> bool:
    """Audita un resultado ``OPTIMA_FINITA`` y guarda el booleano en ``result.is_valid``.

    Valida: inicia en origin, termina en destination, cada tramo existe con su dirección y
    la suma de pesos coincide con ``total_cost`` (tolerancia 1e-9). Para otros estados
    no aplica y ``is_valid`` queda en ``False``.
    """
    ok = False
    if result.status is QueryStatus.OPTIMA_FINITA and result.path and result.total_cost is not None:
        path = result.path
        ok = path[0] == result.origin and path[-1] == result.destination
        total = 0.0
        if ok:
            for u, v in zip(path, path[1:]):
                w = graph.weight(u, v)
                if w is None:
                    ok = False
                    break
                total += w
        if ok:
            ok = abs(total - result.total_cost) <= COST_TOL
    result.is_valid = ok
    return ok


# --------------------------------------------------------------------------- #
# Interfaz base
# --------------------------------------------------------------------------- #
class ShortestPathSolver(ABC):
    """Separa ``prepare`` (preprocesamiento) de las consultas."""

    method: str = "base"

    def __init__(self) -> None:
        self.graph: TransportGraph | None = None
        self.prep_time_ms: float = 0.0
        self.prep_operations: int = 0
        self.prep_memory_bytes: int = 0

    def prepare(self, graph: TransportGraph) -> None:
        """Preprocesa el grafo midiendo tiempo, operaciones y memoria auxiliar."""
        self.graph = graph
        self._ops = 0
        _, self.prep_time_ms, self.prep_memory_bytes = _measure(lambda: self._prepare(graph))
        self.prep_operations = self._ops

    @abstractmethod
    def _prepare(self, graph: TransportGraph) -> None: ...

    @abstractmethod
    def query(self, origin: str, destination: str) -> QueryResult: ...

    @abstractmethod
    def query_from_origin(self, origin: str) -> dict[str, QueryResult]: ...

    def query_all_pairs(self) -> dict[tuple[str, str], QueryResult]:
        g = self._require_graph()
        out: dict[tuple[str, str], QueryResult] = {}
        for u in g.node_ids:
            for v, res in self.query_from_origin(u).items():
                out[(u, v)] = res
        return out

    # -- utilidades -------------------------------------------------------- #
    def _require_graph(self) -> TransportGraph:
        if self.graph is None:
            raise RuntimeError("Debe llamar a prepare(graph) antes de consultar.")
        return self.graph

    def _check_nodes(self, *ids: str) -> None:
        g = self._require_graph()
        for n in ids:
            if not g.has_node(n):
                raise GraphError(f"Nodo inexistente: {n!r}")

    def _make(
        self,
        origin: str,
        destination: str,
        status: QueryStatus,
        message: str,
        query_time_ms: float,
        operations: int,
        memory: int,
        path: list[str] | None = None,
        cost: float | None = None,
    ) -> QueryResult:
        g = self._require_graph()
        legs: list[RouteLeg] = []
        if status is QueryStatus.OPTIMA_FINITA and path is not None:
            legs = [RouteLeg(u, v, g.weight(u, v) or 0.0) for u, v in zip(path, path[1:])]
        else:
            path, cost = None, None
        res = QueryResult(
            origin=origin,
            destination=destination,
            status=status,
            path=path,  # type: ignore[arg-type]
            legs=legs,
            total_cost=cost,
            unit=g.unit if g.unit is not None else UnitType.KM,
            method=self.method,
            prep_time_ms=self.prep_time_ms,
            query_time_ms=query_time_ms,
            operations=operations,
            aux_memory_bytes=memory,
            is_valid=False,
            message=message,
        )
        if status is QueryStatus.OPTIMA_FINITA:
            verify_route(g, res)
        return res


# --------------------------------------------------------------------------- #
# Enfoque 1: Dijkstra
# --------------------------------------------------------------------------- #
class DijkstraSolver(ShortestPathSolver):
    """Dijkstra con ``BinaryMinHeap`` propio y caché opcional por origen."""

    method = "Dijkstra"

    def __init__(self, use_cache: bool = True) -> None:
        super().__init__()
        self.use_cache = use_cache
        self.cache_hits = 0
        self._cache: dict[str, tuple[dict[str, float], dict[str, str]]] = {}
        self._negative = False

    def _prepare(self, graph: TransportGraph) -> None:
        self._cache.clear()
        self.cache_hits = 0
        self._negative = graph.has_negative_weights  # incluye lazos negativos
        self._ops = graph.num_edges + len(graph.negative_self_loop_nodes)

    def _incompatible_message(self) -> str:
        return (
            "Dijkstra requiere pesos no negativos y la red contiene al menos un peso "
            "negativo (incluyendo lazos); su resultado no sería confiable. "
            "Use Floyd-Warshall."
        )

    def _run(
        self, origin: str, target: str | None
    ) -> tuple[dict[str, float], dict[str, str], int]:
        g = self._require_graph()
        dist: dict[str, float] = {origin: 0.0}
        pred: dict[str, str] = {}
        done: set[str] = set()
        heap = BinaryMinHeap()
        heap.push(0.0, origin)
        ops = 1
        while not heap.is_empty():
            d, u = heap.pop()
            ops += 1
            if u in done:
                continue
            done.add(u)
            if u == target:
                break
            for v, w in g.adjacency[u].items():
                ops += 1
                nd = d + w
                if nd < dist.get(v, INF):
                    dist[v] = nd
                    pred[v] = u
                    heap.push(nd, v)
                    ops += 1
        return dist, pred, ops + heap.operations

    @staticmethod
    def _path(pred: dict[str, str], origin: str, dest: str) -> list[str]:
        path = [dest]
        while path[-1] != origin:
            path.append(pred[path[-1]])
        path.reverse()
        return path

    def _build(
        self,
        origin: str,
        dest: str,
        dist: dict[str, float],
        pred: dict[str, str],
        t_ms: float,
        ops: int,
        mem: int,
    ) -> QueryResult:
        if dest not in dist:
            return self._make(
                origin, dest, QueryStatus.INALCANZABLE,
                "No existe ruta dirigida del origen al destino.", t_ms, ops, mem,
            )
        return self._make(
            origin, dest, QueryStatus.OPTIMA_FINITA, "Ruta de costo mínimo.", t_ms, ops, mem,
            path=self._path(pred, origin, dest), cost=dist[dest],
        )

    def _incompatible(self, origin: str, dest: str) -> QueryResult:
        return self._make(
            origin, dest, QueryStatus.ENFOQUE_INCOMPATIBLE, self._incompatible_message(), 0.0, 0, 0
        )

    def query(self, origin: str, destination: str) -> QueryResult:
        self._check_nodes(origin, destination)
        if self._negative:
            return self._incompatible(origin, destination)
        if self.use_cache and origin in self._cache:
            self.cache_hits += 1
            (dist, pred), t, m = self._cache[origin], 0.0, 0

            def lookup() -> QueryResult:
                return self._build(origin, destination, dist, pred, 0.0, 1, 0)

            res, t, m = _measure(lookup)
            res.query_time_ms, res.aux_memory_bytes = t, m
            res.message += " (desde caché)"
            return res
        target = None if self.use_cache else destination
        (dist, pred, ops), t, m = _measure(lambda: self._run(origin, target))
        if self.use_cache:
            self._cache[origin] = (dist, pred)
        return self._build(origin, destination, dist, pred, t, ops, m)

    def query_from_origin(self, origin: str) -> dict[str, QueryResult]:
        g = self._require_graph()
        self._check_nodes(origin)
        if self._negative:
            return {v: self._incompatible(origin, v) for v in g.node_ids}

        def work() -> tuple[dict[str, float], dict[str, str], int]:
            if self.use_cache and origin in self._cache:
                self.cache_hits += 1
                d, p = self._cache[origin]
                return d, p, 1
            d, p, o = self._run(origin, None)
            if self.use_cache:
                self._cache[origin] = (d, p)
            return d, p, o

        (dist, pred, ops), t, m = _measure(work)
        n = max(1, g.num_nodes)  # costo de la corrida compartido entre los n destinos
        return {v: self._build(origin, v, dist, pred, t / n, ops // n, m // n) for v in g.node_ids}


# --------------------------------------------------------------------------- #
# Enfoque 2: Floyd-Warshall
# --------------------------------------------------------------------------- #
class FloydWarshallSolver(ShortestPathSolver):
    """Floyd-Warshall con detección parcial exacta de ciclos negativos."""

    method = "Floyd-Warshall"

    def __init__(self) -> None:
        super().__init__()
        self.index: dict[str, int] = {}
        self.ids: list[str] = []
        self.dist: list[list[float]] = []
        self.next_node: list[list[int]] = []
        self.negative_nodes: list[int] = []
        self._reach_neg: list[int] = []  # máscara: nodos k negativos alcanzables desde u
        self._from_neg: list[int] = []  # máscara: nodos k negativos que alcanzan a v

    def _prepare(self, graph: TransportGraph) -> None:
        ids = graph.node_ids
        n = len(ids)
        self.ids, self.index = ids, {x: i for i, x in enumerate(ids)}
        dist = [[INF] * n for _ in range(n)]
        nxt = [[-1] * n for _ in range(n)]
        for i in range(n):
            dist[i][i] = 0.0
            nxt[i][i] = i
        for u, v, w in graph.edges():
            i, j = self.index[u], self.index[v]
            if w < dist[i][j]:
                dist[i][j], nxt[i][j] = w, j
        for u, w in graph.self_loops:  # lazo negativo = ciclo negativo inmediato
            i = self.index[u]
            if w < dist[i][i]:
                dist[i][i] = w
        ops = n * n + graph.num_edges
        for k in range(n):
            dk = dist[k]
            for i in range(n):
                dik = dist[i][k]
                if dik == INF:
                    ops += n
                    continue
                di, ni = dist[i], nxt[i]
                for j in range(n):
                    ops += 1
                    dkj = dk[j]
                    if dkj == INF:
                        continue
                    nd = dik + dkj
                    if nd < di[j]:
                        di[j] = nd
                        ni[j] = ni[k]
        self.dist, self.next_node = dist, nxt
        self.negative_nodes = [k for k in range(n) if dist[k][k] < NEG_CYCLE_EPS]
        neg_bit = {k: 1 << b for b, k in enumerate(self.negative_nodes)}
        self._reach_neg = [0] * n
        self._from_neg = [0] * n
        for k, bit in neg_bit.items():
            for x in range(n):
                if dist[x][k] < INF:
                    self._reach_neg[x] |= bit
                if dist[k][x] < INF:
                    self._from_neg[x] |= bit
        self._ops = ops

    def _unbounded(self, i: int, j: int) -> bool:
        """(u,v) afectado solo si u alcanza a un k negativo y ese k alcanza a v."""
        return (self._reach_neg[i] & self._from_neg[j]) != 0

    def _answer(self, origin: str, dest: str, t_ms: float, ops: int, mem: int) -> QueryResult:
        i, j = self.index[origin], self.index[dest]
        if self._unbounded(i, j):
            return self._make(
                origin, dest, QueryStatus.COSTO_NO_ACOTADO,
                "El destino es alcanzable a través de un ciclo negativo alcanzable desde "
                "el origen: el costo mínimo es −∞.", t_ms, ops, mem,
            )
        if self.dist[i][j] == INF:
            return self._make(
                origin, dest, QueryStatus.INALCANZABLE,
                "No existe ruta dirigida del origen al destino.", t_ms, ops, mem,
            )
        path = [i]
        while path[-1] != j:
            step = self.next_node[path[-1]][j]
            path.append(step)
            if step < 0 or len(path) > len(self.ids) + 1:
                raise RuntimeError("Reconstrucción inconsistente de la ruta (next_node).")
        return self._make(
            origin, dest, QueryStatus.OPTIMA_FINITA, "Ruta de costo mínimo.", t_ms, ops, mem,
            path=[self.ids[x] for x in path], cost=self.dist[i][j],
        )

    def query(self, origin: str, destination: str) -> QueryResult:
        self._check_nodes(origin, destination)
        res, t, m = _measure(lambda: self._answer(origin, destination, 0.0, 1, 0))
        res.query_time_ms, res.aux_memory_bytes = t, m
        res.operations += len(res.legs)
        return res

    def query_from_origin(self, origin: str) -> dict[str, QueryResult]:
        self._check_nodes(origin)
        g = self._require_graph()

        def work() -> dict[str, QueryResult]:
            return {v: self._answer(origin, v, 0.0, 1, 0) for v in g.node_ids}

        out, t, m = _measure(work)
        n = max(1, len(out))
        for res in out.values():
            res.query_time_ms, res.aux_memory_bytes = t / n, m // n
            res.operations += len(res.legs)
        return out
