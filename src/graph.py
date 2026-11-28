"""Grafo de transporte con preservación de aristas originales y simplificación."""

from __future__ import annotations

import math
from collections.abc import Iterator

from .models import Edge, Network, Node, UnitType


class GraphError(ValueError):
    """Error de construcción del grafo (nodo inexistente, peso inválido, etc.)."""


class TransportGraph:
    """Grafo ponderado con lista de adyacencia simplificada.

    - ``raw_edges``: todas las aristas originales, sin modificar.
    - ``adjacency``: ``u -> {v: peso}`` tras expandir ``bidirectional`` (o todas si el
      grafo es no dirigido), descartar lazos y conservar el menor peso entre duplicados.
    - Lazos ``u -> u``: peso >= 0 nunca mejora un camino simple y se ignora en la
      adyacencia; peso < 0 es un ciclo negativo inmediato (``negative_self_loop_nodes``).
    """

    def __init__(
        self,
        directed: bool = True,
        unit: UnitType | None = None,
        name: str = "",
    ) -> None:
        self.directed: bool = directed
        self.unit: UnitType | None = unit
        self.name: str = name
        self._nodes: dict[str, Node] = {}
        self.raw_edges: list[Edge] = []
        self.adjacency: dict[str, dict[str, float]] = {}
        self.self_loops: list[tuple[str, float]] = []
        self.negative_self_loop_nodes: set[str] = set()
        self.expanded_edge_count: int = 0
        self.duplicates_simplified: int = 0

    @classmethod
    def from_network(cls, network: Network) -> "TransportGraph":
        """Construye el grafo a partir de una ``Network`` ya validada."""
        graph = cls(directed=network.directed, unit=network.unit, name=network.name)
        for node in network.nodes:
            graph.add_node(node.id, node.name)
        for edge in network.edges:
            graph.add_edge(edge.source, edge.target, edge.weight, edge.bidirectional)
        return graph

    def add_node(self, node_id: str, name: str | None = None) -> None:
        """Agrega un nodo (puede quedar aislado). IDs duplicados lanzan error."""
        if node_id in self._nodes:
            raise GraphError(f"ID de nodo duplicado: {node_id!r}")
        self._nodes[node_id] = Node(node_id, name if name is not None else node_id)
        self.adjacency[node_id] = {}

    def add_edge(
        self, source: str, target: str, weight: float, bidirectional: bool = False
    ) -> None:
        """Agrega una arista, preservándola en ``raw_edges`` y expandiéndola."""
        for endpoint in (source, target):
            if endpoint not in self._nodes:
                raise GraphError(
                    f"Arista {source!r}->{target!r} referencia nodo inexistente {endpoint!r}"
                )
        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            raise GraphError(f"Peso no numérico en {source!r}->{target!r}: {weight!r}")
        if not math.isfinite(weight):
            raise GraphError(f"Peso no finito en {source!r}->{target!r}: {weight!r}")

        w = float(weight)
        self.raw_edges.append(Edge(source, target, w, bidirectional))
        self._insert(source, target, w)
        if (bidirectional or not self.directed) and source != target:
            self._insert(target, source, w)

    def _insert(self, u: str, v: str, w: float) -> None:
        self.expanded_edge_count += 1
        if u == v:
            self.self_loops.append((u, w))
            if w < 0:
                self.negative_self_loop_nodes.add(u)
            return
        current = self.adjacency[u].get(v)
        if current is None:
            self.adjacency[u][v] = w
            return
        self.duplicates_simplified += 1
        if w < current:
            self.adjacency[u][v] = w

    @property
    def nodes(self) -> dict[str, Node]:
        return self._nodes

    @property
    def node_ids(self) -> list[str]:
        return list(self._nodes)

    @property
    def num_nodes(self) -> int:
        """|V| real."""
        return len(self._nodes)

    @property
    def num_edges(self) -> int:
        """|E| real tras simplificar (sin lazos ni duplicados)."""
        return sum(len(targets) for targets in self.adjacency.values())

    @property
    def num_raw_edges(self) -> int:
        return len(self.raw_edges)

    @property
    def has_negative_weights(self) -> bool:
        if self.negative_self_loop_nodes:
            return True
        return any(w < 0 for targets in self.adjacency.values() for w in targets.values())

    def has_node(self, node_id: str) -> bool:
        return node_id in self._nodes

    def neighbors(self, node_id: str) -> dict[str, float]:
        """Vecinos salientes ``{destino: peso}`` de ``node_id``."""
        try:
            return self.adjacency[node_id]
        except KeyError:
            raise GraphError(f"Nodo inexistente: {node_id!r}") from None

    def weight(self, u: str, v: str) -> float | None:
        """Peso simplificado de ``u -> v`` o ``None`` si no existe."""
        return self.adjacency.get(u, {}).get(v)

    def edges(self) -> Iterator[tuple[str, str, float]]:
        """Itera las aristas simplificadas ``(u, v, peso)``."""
        for u, targets in self.adjacency.items():
            for v, w in targets.items():
                yield u, v, w

    def isolated_nodes(self) -> list[str]:
        """Nodos sin aristas entrantes ni salientes (ignorando lazos)."""
        has_incoming = {v for targets in self.adjacency.values() for v in targets}
        return [
            n for n, targets in self.adjacency.items() if not targets and n not in has_incoming
        ]

    def summary(self) -> dict[str, int | bool]:
        """Resumen numérico del grafo (|V|, |E|, duplicados, lazos...)."""
        return {
            "nodes": self.num_nodes,
            "edges": self.num_edges,
            "raw_edges": self.num_raw_edges,
            "duplicates_simplified": self.duplicates_simplified,
            "self_loops": len(self.self_loops),
            "negative_self_loops": len(self.negative_self_loop_nodes),
            "has_negative_weights": self.has_negative_weights,
        }
