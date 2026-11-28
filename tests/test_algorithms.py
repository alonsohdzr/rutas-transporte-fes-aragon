"""Equivalencia Dijkstra vs Floyd-Warshall y auditoría ``is_valid``."""

from __future__ import annotations

import dataclasses
import random

import pytest

from src.algorithms import DijkstraSolver, FloydWarshallSolver, verify_route
from src.graph import TransportGraph
from src.models import QueryStatus, UnitType


def random_graph(seed: int) -> TransportGraph:
    rng = random.Random(seed)
    n = rng.randint(2, 14)
    g = TransportGraph(directed=rng.random() < 0.8, unit=UnitType.KM, name=f"r{seed}")
    ids = [f"n{i}" for i in range(n)]
    for i in ids:
        g.add_node(i)
    for _ in range(rng.randint(0, 4 * n)):  # incluye duplicados, lazos, ceros y bidireccionales
        g.add_edge(rng.choice(ids), rng.choice(ids), float(rng.randint(0, 20)), rng.random() < 0.2)
    return g


@pytest.mark.parametrize("seed", range(60))
def test_dijkstra_equals_floyd_warshall(seed: int) -> None:
    g = random_graph(seed)
    dj, fw = DijkstraSolver(), FloydWarshallSolver()
    dj.prepare(g)
    fw.prepare(g)
    for u in g.node_ids:
        from_dj = dj.query_from_origin(u)
        from_fw = fw.query_from_origin(u)
        for v in g.node_ids:
            a, b = dj.query(u, v), fw.query(u, v)
            for x in (a, from_dj[v]):
                assert (x.status, x.total_cost) == (b.status, b.total_cost), (seed, u, v)
            assert from_fw[v].status == b.status and from_fw[v].total_cost == b.total_cost
            assert a.status in (QueryStatus.OPTIMA_FINITA, QueryStatus.INALCANZABLE)
            if a.status is QueryStatus.OPTIMA_FINITA:
                assert a.is_valid and b.is_valid and from_dj[v].is_valid and from_fw[v].is_valid
                assert a.path[0] == u and a.path[-1] == v and b.path[0] == u and b.path[-1] == v
                assert sum(l.cost for l in a.legs) == a.total_cost == sum(l.cost for l in b.legs)
            else:
                assert not a.is_valid and not b.is_valid


def test_dijkstra_cache_consistency() -> None:
    g = random_graph(7)
    cached, plain = DijkstraSolver(use_cache=True), DijkstraSolver(use_cache=False)
    cached.prepare(g)
    plain.prepare(g)
    for _ in range(2):
        for u in g.node_ids:
            for v in g.node_ids:
                a, b = cached.query(u, v), plain.query(u, v)
                assert (a.status, a.total_cost) == (b.status, b.total_cost)
    assert cached.cache_hits > 0


def _optimal_pair(g: TransportGraph) -> tuple[FloydWarshallSolver, str, str]:
    fw = FloydWarshallSolver()
    fw.prepare(g)
    for u in g.node_ids:
        for v in g.node_ids:
            if u != v and fw.query(u, v).status is QueryStatus.OPTIMA_FINITA:
                return fw, u, v
    raise AssertionError("instancia sin pares alcanzables")


def test_audit_detects_tampering() -> None:
    g = TransportGraph(unit=UnitType.KM)
    for i in "ABC":
        g.add_node(i)
    g.add_edge("A", "B", 2)
    g.add_edge("B", "C", 3)
    fw, u, v = _optimal_pair(g)
    good = fw.query("A", "C")
    assert good.is_valid and verify_route(g, good)

    wrong_cost = dataclasses.replace(good, total_cost=4.0)
    assert not verify_route(g, wrong_cost) and not wrong_cost.is_valid

    fake_edge = dataclasses.replace(good, path=["A", "C"])
    assert not verify_route(g, fake_edge)

    wrong_end = dataclasses.replace(good, path=["A", "B"], total_cost=2.0)
    assert not verify_route(g, wrong_end)

    not_optimal_status = dataclasses.replace(good, status=QueryStatus.INALCANZABLE)
    assert not verify_route(g, not_optimal_status)
