import random

import pytest

from golden_hour.graph import NoRouteError, RoadGraph, haversine_km


def random_graph(seed: int, size: int = 40) -> RoadGraph:
    rng = random.Random(seed)
    g = RoadGraph()
    for i in range(size):
        g.add_node(str(i), 12.9 + rng.random() / 10, 77.5 + rng.random() / 10)
    for _ in range(size * 3):
        a, b = rng.sample(range(size), 2)
        g.add_road(str(a), str(b), rng.choice([20, 40, 60]), oneway=rng.random() < 0.3)
    return g


def test_haversine_one_degree_of_latitude():
    assert haversine_km((0, 0), (1, 0)) == pytest.approx(111.19, abs=0.01)


@pytest.mark.parametrize("seed", range(10))
def test_astar_and_sweeps_match_dijkstra(seed):
    g = random_graph(seed)
    to_goal, from_start = g.minutes_to("1"), g.minutes_from("0")
    if "1" not in from_start:
        with pytest.raises(NoRouteError):
            g.route("0", "1")
        return
    plain, star = g.route("0", "1", heuristic=False), g.route("0", "1")
    assert star.minutes == pytest.approx(plain.minutes)
    assert to_goal["0"] == pytest.approx(plain.minutes)
    assert from_start["1"] == pytest.approx(plain.minutes)


def test_one_way_road_blocks_the_return_trip():
    g = RoadGraph()
    g.add_node("a", 0, 0)
    g.add_node("b", 0, 0.01)
    g.add_road("a", "b", 30, oneway=True)
    assert g.route("a", "b").nodes == ("a", "b")
    with pytest.raises(NoRouteError):
        g.route("b", "a")


def test_rejects_road_shorter_than_straight_line():
    g = RoadGraph()
    g.add_node("a", 0, 0)
    g.add_node("b", 0, 1)
    with pytest.raises(ValueError, match="shorter"):
        g.add_road("a", "b", 30, km=5)


def test_same_start_and_goal():
    g = random_graph(0)
    assert g.route("3", "3").minutes == 0
