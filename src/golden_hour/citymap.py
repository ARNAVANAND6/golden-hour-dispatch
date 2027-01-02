"""Load the bundled city maps as routable graphs."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from importlib.resources import files

from .dispatch import Hospital
from .graph import RoadGraph
from .profiles import CityProfile

# Speed of each road class relative to the others. An assumption: only the average over
# whole trips is matched to published data.
CLASS_WEIGHTS = {
    "motorway": 2.0,
    "trunk": 1.5,
    "primary": 1.2,
    "secondary": 1.0,
    "tertiary": 0.85,
}
# Beds free for emergencies at each hospital. An assumption, the same everywhere.
BEDS = 20


@dataclass(frozen=True)
class CityMap:
    graph: RoadGraph
    nodes: tuple[str, ...]
    hospitals: tuple[Hospital, ...]
    source: str


def build_graph(data: dict, scale: float) -> RoadGraph:
    graph = RoadGraph()
    for i, (lat, lon) in enumerate(data["nodes"]):
        graph.add_node(str(i), lat, lon)
    for a, b, km, road_class, oneway, *_ in data["roads"]:
        kmh = CLASS_WEIGHTS[data["classes"][road_class]] * scale
        graph.add_road(str(a), str(b), kmh, km, bool(oneway))
    return graph


def average_speed(data: dict, scale: float, trips: int = 200, seed: int = 0) -> float:
    """Distance over time in km/h, across the fastest routes between random places."""
    graph = build_graph(data, scale)
    length = {}
    for a, b, km, road_class, oneway, *_ in data["roads"]:
        # Between the same two places, the graph uses the quickest road.
        cost = km / CLASS_WEIGHTS[data["classes"][road_class]]
        for pair in [(str(a), str(b))] + ([] if oneway else [(str(b), str(a))]):
            length[pair] = min(length.get(pair, (cost, km)), (cost, km))
    rng = random.Random(seed)
    km = minutes = 0.0
    for _ in range(trips):
        a, b = rng.sample(range(len(data["nodes"])), 2)
        route = graph.route(str(a), str(b))
        minutes += route.minutes
        km += sum(length[pair][1] for pair in zip(route.nodes, route.nodes[1:], strict=False))
    return km / minutes * 60


def load_map(profile: CityProfile) -> CityMap:
    """Real roads and hospital locations, at the city's published average speed."""
    path = files("golden_hour") / "maps" / f"{profile.name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    # Scaling every road equally changes no route, so one measurement at build time is enough.
    graph = build_graph(data, profile.average_kmh / data["unit_kmh"])
    hospitals = tuple(
        Hospital(name, str(node), BEDS) for name, node, _lat, _lon in data["hospitals"]
    )
    nodes = tuple(str(i) for i in range(len(data["nodes"])))
    return CityMap(graph, nodes, hospitals, data["source"])
