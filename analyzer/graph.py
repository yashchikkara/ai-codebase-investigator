from __future__ import annotations

from collections import defaultdict
from typing import DefaultDict, Dict, Iterable, List, Set

import networkx as nx

from .models import Dependency, DependencyGraph


class RepositoryGraph:
    def __init__(self) -> None:
        self.graph = nx.DiGraph()

    def add_dependency(self, dependency: Dependency) -> None:
        self.graph.add_node(dependency.source)
        self.graph.add_node(dependency.target)
        self.graph.add_edge(
            dependency.source,
            dependency.target,
            name=dependency.name,
            kind=dependency.kind,
            is_internal=dependency.is_internal,
            is_external=dependency.is_external,
            resolved=dependency.resolved,
        )

    def add_dependencies(self, dependencies: Iterable[Dependency]) -> None:
        for dep in dependencies:
            self.add_dependency(dep)

    def build(self, dependencies: Iterable[Dependency]) -> DependencyGraph:
        self.graph.clear()
        self.add_dependencies(dependencies)
        nodes = list(self.graph.nodes())
        edges = [
            Dependency(
                source=u,
                target=v,
                name=data.get("name", ""),
                kind=data.get("kind", "import"),
                is_internal=bool(data.get("is_internal", False)),
                is_external=bool(data.get("is_external", False)),
                resolved=bool(data.get("resolved", False)),
            )
            for u, v, data in self.graph.edges(data=True)
        ]
        return DependencyGraph(nodes=nodes, edges=edges)

    @property
    def node_count(self) -> int:
        return self.graph.number_of_nodes()

    @property
    def edge_count(self) -> int:
        return self.graph.number_of_edges()

    def dependents(self, node: str) -> List[str]:
        return sorted(self.graph.predecessors(node))

    def dependencies_for(self, node: str) -> List[str]:
        return sorted(self.graph.successors(node))

    def centrality_summary(self) -> Dict[str, float]:
        if self.graph.number_of_nodes() == 0:
            return {}
        return {
            "degree_centrality": nx.degree_centrality(self.graph),
            "betweenness_centrality": nx.betweenness_centrality(self.graph, weight=None),
        }

    def serialize(self) -> Dict[str, object]:
        return {
            "nodes": list(self.graph.nodes()),
            "edges": [list(edge) for edge in self.graph.edges()],
            "node_count": self.node_count,
            "edge_count": self.edge_count,
        }
