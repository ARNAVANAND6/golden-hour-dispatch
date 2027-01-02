"""Directed road network and shortest-time routing."""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from math import asin, cos, inf, radians, sin, sqrt

EARTH_RADIUS_KM = 6371.0


class NoRouteError(Exception):
    """No road path connects the two places."""


@dataclass(frozen=True)
class Route:
    nodes: tuple[str, ...]
    minutes: float
    expanded: int  # nodes settled during the search, used to compare algorithms


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(min(1.0, sqrt(h)))


class RoadGraph:
    def __init__(self) -> None:
        self._pos: dict[str, tuple[float, float]] = {}
        self._out: dict[str, dict[str, float]] = {}
        self._in: dict[str, dict[str, float]] = {}
        self._max_kmh = 0.0

    def __contains__(self, node: str) -> bool:
        return node in self._pos

    @property
    def nodes(self) -> list[str]:
        return list(self._pos)

    def add_node(self, node: str, lat: float, lon: float) -> None:
        if node in self._pos:
            raise ValueError(f"duplicate node {node!r}")
        self._pos[node] = (lat, lon)
        self._out[node] = {}
        self._in[node] = {}

    def add_road(
        self, a: str, b: str, kmh: float, km: float | None = None, oneway: bool = False
    ) -> None:
        """Add a road. Length defaults to the straight-line distance."""
        self._require(a)
        self._require(b)
        if kmh <= 0:
            raise ValueError("speed must be positive")
        straight = haversine_km(self._pos[a], self._pos[b])
        if km is None:
            km = straight
        elif km < straight * 0.999:
            # A shorter road would make the A* estimate too high and its routes wrong.
            raise ValueError(f"road {a}-{b} is shorter than the straight line between them")
        minutes = km / kmh * 60
        for src, dst in [(a, b)] if oneway else [(a, b), (b, a)]:
            best = min(minutes, self._out[src].get(dst, inf))
            self._out[src][dst] = best
            self._in[dst][src] = best
        # Effective speed covers the rounding allowance above.
        self._max_kmh = max(self._max_kmh, kmh * max(1.0, straight / km if km else 1.0))

    def route(self, start: str, goal: str, heuristic: bool = True) -> Route:
        """Fastest route by A*, or by plain Dijkstra when heuristic is False."""
        self._require(start)
        self._require(goal)
        dist = {start: 0.0}
        came: dict[str, str] = {}
        done: set[str] = set()
        heap = [(0.0, start)]
        while heap:
            _, node = heapq.heappop(heap)
            if node in done:
                continue
            done.add(node)
            if node == goal:
                path = [node]
                while path[-1] != start:
                    path.append(came[path[-1]])
                return Route(tuple(reversed(path)), dist[node], len(done))
            for nxt, cost in self._out[node].items():
                new = dist[node] + cost
                if new < dist.get(nxt, inf):
                    dist[nxt] = new
                    came[nxt] = node
                    estimate = self._lower_bound(nxt, goal) if heuristic else 0.0
                    heapq.heappush(heap, (new + estimate, nxt))
        raise NoRouteError(f"no route from {start!r} to {goal!r}")

    def minutes_to(self, goal: str) -> dict[str, float]:
        """Travel time from every node that can reach goal, in one reverse search."""
        return self._sweep(goal, self._in)

    def minutes_from(self, start: str) -> dict[str, float]:
        """Travel time from start to every node it can reach."""
        return self._sweep(start, self._out)

    def _sweep(self, origin: str, edges: dict[str, dict[str, float]]) -> dict[str, float]:
        self._require(origin)
        dist = {origin: 0.0}
        done: set[str] = set()
        heap = [(0.0, origin)]
        while heap:
            d, node = heapq.heappop(heap)
            if node in done:
                continue
            done.add(node)
            for nxt, cost in edges[node].items():
                if d + cost < dist.get(nxt, inf):
                    dist[nxt] = d + cost
                    heapq.heappush(heap, (d + cost, nxt))
        return dist

    def _lower_bound(self, a: str, b: str) -> float:
        # Never above the true time: straight line at the fastest speed in the network.
        return haversine_km(self._pos[a], self._pos[b]) / self._max_kmh * 60

    def _require(self, node: str) -> None:
        if node not in self._pos:
            raise KeyError(f"unknown node {node!r}")
