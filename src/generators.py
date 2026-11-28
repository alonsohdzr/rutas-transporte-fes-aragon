"""Generadores deterministas de instancias (``random.Random(seed)``) guardadas en disco."""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path

from .data_io import save_json
from .graph import TransportGraph
from .models import Edge, Network, Node, UnitType

DEFAULT_SEEDS: tuple[int, ...] = (1, 2, 3)
NONNEG_SIZES: tuple[int, ...] = (20, 50, 100)
NEGATIVE_SIZES: tuple[int, ...] = (8, 12, 15)
HIGH_DENSITY_RATIO = 0.4
LOW_DENSITY_FACTOR = 3


@dataclass(frozen=True)
class InstanceRecord:
    """Registro de una instancia generada con |V| y |E| reales."""

    name: str
    kind: str
    seed: int
    nodes: int
    edges: int
    raw_edges: int
    has_negative_weights: bool
    has_negative_cycle: bool
    path: str


def _make_nodes(n: int) -> list[Node]:
    width = len(str(n))
    return [Node(f"N{i:0{width}d}", f"Nodo {i}") for i in range(1, n + 1)]


def has_negative_cycle(graph: TransportGraph) -> bool:
    """Verificación independiente (Bellman-Ford con fuente virtual) para los generadores."""
    if graph.negative_self_loop_nodes:
        return True
    dist = {n: 0.0 for n in graph.node_ids}
    edges = list(graph.edges())
    for _ in range(graph.num_nodes):
        changed = False
        for u, v, w in edges:
            if dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
                changed = True
        if not changed:
            return False
    return True


def generate_nonnegative(
    n: int, density: str, seed: int, unit: UnitType = UnitType.KM
) -> Network:
    """Red dirigida de ``n`` nodos, pesos enteros en [1, 100], densidad 'baja' o 'alta'.

    Incluye un anillo que garantiza conectividad fuerte; el resto de aristas se
    muestrea sin repetición.
    """
    if density not in ("baja", "alta"):
        raise ValueError("density debe ser 'baja' o 'alta'")
    if n < 3:
        raise ValueError("n debe ser >= 3")
    rng = random.Random(seed)
    nodes = _make_nodes(n)
    ids = [node.id for node in nodes]

    order = ids[:]
    rng.shuffle(order)
    pairs: set[tuple[str, str]] = {(order[i], order[(i + 1) % n]) for i in range(n)}

    max_edges = n * (n - 1)
    target = LOW_DENSITY_FACTOR * n if density == "baja" else int(HIGH_DENSITY_RATIO * max_edges)
    target = min(target, max_edges)
    candidates = [(u, v) for u in ids for v in ids if u != v and (u, v) not in pairs]
    pairs.update(rng.sample(candidates, target - len(pairs)))

    edges = [Edge(u, v, float(rng.randint(1, 100))) for u, v in sorted(pairs)]
    return Network(
        name=f"nonneg_n{n}_{density}_s{seed}",
        unit=unit,
        directed=True,
        nodes=nodes,
        edges=edges,
        metadata={"kind": "nonnegative", "seed": seed, "density": density},
    )


def generate_negative_small(
    n: int, with_negative_cycle: bool, seed: int, unit: UnitType = UnitType.MIN
) -> Network:
    """Red pequeña (8–15 nodos) con pesos negativos controlados.

    Sin ciclo negativo: ``w(u,v) = base + p(u) - p(v)`` con ``base > 0`` (técnica de
    potenciales), por lo que todo ciclo suma ``sum(base) > 0``. Con ciclo: se
    sobrescribe un ciclo de 3–4 nodos con suma total negativa.
    """
    if not 8 <= n <= 15:
        raise ValueError("n debe estar entre 8 y 15")
    rng = random.Random(seed)
    nodes = _make_nodes(n)
    ids = [node.id for node in nodes]

    all_pairs = [(u, v) for u in ids for v in ids if u != v]
    while True:
        chosen = sorted(rng.sample(all_pairs, 3 * n))
        potential = {i: rng.randint(0, 15) for i in ids}
        weights = {(u, v): float(rng.randint(1, 6) + potential[u] - potential[v])
                   for u, v in chosen}
        if sum(1 for w in weights.values() if w < 0) >= 3:
            break

    cycle_nodes: list[str] = []
    if with_negative_cycle:
        k = rng.randint(3, 4)
        cycle_nodes = rng.sample(ids, k)
        positives = [float(rng.randint(1, 5)) for _ in range(k - 1)]
        closing = -(sum(positives) + rng.randint(1, 3))
        cycle_weights = positives + [closing]
        for i in range(k):
            weights[(cycle_nodes[i], cycle_nodes[(i + 1) % k])] = cycle_weights[i]

    edges = [Edge(u, v, w) for (u, v), w in sorted(weights.items())]
    tag = "ciclo" if with_negative_cycle else "sinciclo"
    network = Network(
        name=f"neg_n{n}_{tag}_s{seed}",
        unit=unit,
        directed=True,
        nodes=nodes,
        edges=edges,
        metadata={
            "kind": "negative_small",
            "seed": seed,
            "negative_cycle": with_negative_cycle,
            "cycle_nodes": cycle_nodes,
        },
    )
    if has_negative_cycle(TransportGraph.from_network(network)) != with_negative_cycle:
        raise RuntimeError(f"Generador inconsistente para {network.name}")
    return network


def _record(network: Network, path: Path) -> InstanceRecord:
    graph = TransportGraph.from_network(network)
    return InstanceRecord(
        name=network.name,
        kind=str(network.metadata["kind"]),
        seed=int(network.metadata["seed"]),
        nodes=graph.num_nodes,
        edges=graph.num_edges,
        raw_edges=graph.num_raw_edges,
        has_negative_weights=graph.has_negative_weights,
        has_negative_cycle=has_negative_cycle(graph),
        path=path.as_posix(),
    )


def generate_suite(
    output_dir: str | Path, seeds: tuple[int, ...] = DEFAULT_SEEDS
) -> list[InstanceRecord]:
    """Genera y guarda todas las instancias y un ``manifest.json`` con |V| y |E| reales."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    records: list[InstanceRecord] = []
    for seed in seeds:
        networks: list[Network] = []
        for n in NONNEG_SIZES:
            for density in ("baja", "alta"):
                networks.append(generate_nonnegative(n, density, seed))
        for n in NEGATIVE_SIZES:
            for cyc in (False, True):
                networks.append(generate_negative_small(n, cyc, seed))
        for network in networks:
            path = save_json(network, out / f"{network.name}.json")
            records.append(_record(network, path))
    manifest = out / "manifest.json"
    manifest.write_text(
        json.dumps([asdict(r) for r in records], indent=2) + "\n", encoding="utf-8"
    )
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera instancias deterministas.")
    parser.add_argument("--output", default="data/instances_generated")
    parser.add_argument("--seeds", type=int, nargs="+", default=list(DEFAULT_SEEDS))
    args = parser.parse_args()
    records = generate_suite(args.output, tuple(args.seeds))
    for r in records:
        print(f"{r.name}: |V|={r.nodes} |E|={r.edges} (crudas={r.raw_edges})")
    print(f"{len(records)} instancias guardadas en {args.output}")


if __name__ == "__main__":
    main()
