"""Made-up calls, fleets and street grids for experiments. Nothing here is real-world data."""

from __future__ import annotations

import random
from collections.abc import Sequence

from .dispatch import Ambulance, Emergency, Hospital
from .graph import RoadGraph
from .profiles import BENGALURU, CityProfile
from .simulate import Call

# Relative call volume for each hour from midnight: quiet nights, busy evenings.
# These weights are an assumption, not a measurement.
HOURLY_WEIGHTS = (
    [0.5] * 6 + [0.9, 1.1, 1.3, 1.2, 1.1, 1.1] + [1.1, 1.1, 1.1, 1.2, 1.3, 1.5]
    + [1.6, 1.5, 1.3, 1.1, 0.8, 0.6]
)


# Assumed share of calls at each priority, and how often each needs an advanced crew.
PRIORITY_SHARES = {1: 0.25, 2: 0.5, 3: 0.25}
NEEDS_ADVANCED = {1: 0.5, 2: 0.1, 3: 0.0}


def grid_city(
    size: int = 10, spacing_km: float = 0.8, profile: CityProfile = BENGALURU
) -> RoadGraph:
    """Square street grid where every third street is a faster main road."""
    if size < 2:
        raise ValueError("size must be at least 2")
    graph = RoadGraph()
    # Trips mix both kinds of street, and with this split they average out at the city's speed.
    main, side = profile.average_kmh * 1.2, profile.average_kmh * 0.78
    step = spacing_km / 111.195  # degrees; close enough to square near the equator
    for r in range(size):
        for c in range(size):
            graph.add_node(f"{r},{c}", r * step, c * step)
    for r in range(size):
        for c in range(size):
            if c + 1 < size:
                graph.add_road(f"{r},{c}", f"{r},{c + 1}", main if r % 3 == 0 else side)
            if r + 1 < size:
                graph.add_road(f"{r},{c}", f"{r + 1},{c}", main if c % 3 == 0 else side)
    return graph


def place_fleet(
    nodes: Sequence[str], ambulances: int, rng: random.Random, advanced_share: float = BENGALURU.advanced_share
) -> list[Ambulance]:
    """Random bases. At least one crew is advanced so every call can be served."""
    advanced = max(1, round(ambulances * advanced_share))
    return [
        Ambulance(f"A{i + 1}", rng.choice(nodes), i < advanced)
        for i in range(ambulances)
    ]


def place_hospitals(size: int) -> list[Hospital]:
    near, far = size // 4, size - 1 - size // 4
    return [
        Hospital("Central", f"{size // 2},{size // 2}", 40, frozenset({"trauma", "cardiac"})),
        Hospital("North", f"{far},{near}", 25, frozenset({"cardiac"})),
        Hospital("South", f"{near},{far}", 25, frozenset({"trauma"})),
    ]


def daily_calls(
    nodes: Sequence[str],
    per_day: float,
    rng: random.Random,
    days: int = 1,
    services: bool = True,
) -> list[Call]:
    """Random arrivals whose rate follows HOURLY_WEIGHTS (a non-homogeneous Poisson process).

    With services off, every patient can go to any hospital.
    """
    if per_day <= 0:
        raise ValueError("per_day must be positive")
    peak = max(HOURLY_WEIGHTS)
    peak_per_minute = per_day * peak / sum(HOURLY_WEIGHTS) / 60
    calls = []
    minute = 0.0
    while True:
        # Thinning: draw at the peak rate, then keep each arrival in proportion to its hour.
        minute += rng.expovariate(peak_per_minute)
        if minute >= days * 1440:
            return calls
        if rng.random() * peak < HOURLY_WEIGHTS[int(minute // 60) % 24]:
            node = rng.choice(nodes)
            service = None
            if services:
                service = rng.choices([None, "trauma", "cardiac"], [6, 2, 2])[0]
            priority = rng.choices([*PRIORITY_SHARES], [*PRIORITY_SHARES.values()])[0]
            advanced = rng.random() < NEEDS_ADVANCED[priority]
            calls.append(Call(minute, Emergency(node, priority, advanced, service)))
