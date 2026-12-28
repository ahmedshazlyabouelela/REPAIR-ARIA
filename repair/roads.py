"""Public road graph and Dijkstra shortest paths."""
from __future__ import annotations

import heapq
import math


class RoadMap:
    def __init__(self, edges):
        self.graph: dict[str, dict[str, int]] = {}
        for a, b, cost in edges:
            if not isinstance(cost, int) or isinstance(cost, bool) or cost <= 0:
                raise ValueError('road costs must be positive integer ticks')
            self.graph.setdefault(a, {})[b] = cost
            self.graph.setdefault(b, {})[a] = cost

    def route(self, start: str, end: str) -> tuple[int, list[str]]:
        if start not in self.graph or end not in self.graph:
            return math.inf, []
        queue = [(0, (start,), start)]
        best = {start: 0}
        while queue:
            cost, path, node = heapq.heappop(queue)
            if cost != best[node]:
                continue
            if node == end:
                return cost, list(path)
            for nxt, edge in sorted(self.graph[node].items()):
                new_cost = cost + edge
                if new_cost < best.get(nxt, math.inf):
                    best[nxt] = new_cost
                    heapq.heappush(queue, (new_cost, path + (nxt,), nxt))
        return math.inf, []
