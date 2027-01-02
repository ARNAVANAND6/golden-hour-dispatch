import pytest

from golden_hour.citymap import average_speed, load_map
from golden_hour.graph import haversine_km
from golden_hour.mapimport import (
    Link,
    build_map,
    largest_connected,
    merge_chains,
    open_directions,
    simplify,
    split_segment,
)
from golden_hour.profiles import PROFILES

ONE_WAY = [{"access_type": "denied", "when": {"heading": "backward"}}]


def segment(*stops, coords, road_class="primary", rules=None):
    return {
        "class": road_class,
        "coords": coords,
        "connectors": [{"connector_id": c, "at": at} for c, at in stops],
        "access_restrictions": rules,
    }


def link(a, b, oneway=False, road_class="primary"):
    return Link(a, b, 1.0, road_class, oneway, [(0, ord(a) / 100), (0, ord(b) / 100)])


@pytest.mark.parametrize(
    "rules, expected",
    [
        (None, (True, True)),
        (ONE_WAY, (True, False)),
        ([{"access_type": "denied", "when": None}], (False, False)),
        # Cars are let back in, but the one-way rule still holds.
        ([{"access_type": "denied", "when": None}, *ONE_WAY,
          {"access_type": "allowed", "when": {"mode": ["motor_vehicle"]}}], (True, False)),
        # Rules for bicycles, or for certain hours, do not close the road to an ambulance.
        ([{"access_type": "denied", "when": {"mode": ["bicycle"]}}], (True, True)),
        ([{"access_type": "denied", "when": {"during": "Mo-Fr 08:00-10:00"}}], (True, True)),
        ([{"access_type": "denied", "when": None, "between": [0.6, None]}], (True, True)),
    ],
)
def test_open_directions(rules, expected):
    assert open_directions(rules) == expected


def test_split_segment_at_connectors():
    road = segment(("a", 0), ("b", 0.25), ("c", 1), coords=[(0, 0), (0.02, 0), (0.04, 0)])
    first, second = split_segment(road)
    total = haversine_km((0, 0), (0, 0.04))
    assert (first.a, first.b, second.a, second.b) == ("a", "b", "b", "c")
    assert first.km == pytest.approx(total / 4)
    assert second.km == pytest.approx(total * 3 / 4)
    assert second.shape == [pytest.approx((0, 0.01)), (0, 0.02), pytest.approx((0, 0.04))]


def test_road_open_only_backward_is_turned_around():
    rules = [{"access_type": "denied", "when": {"heading": "forward"}}]
    (road,) = split_segment(segment(("a", 0), ("b", 1), coords=[(0, 0), (1, 0)], rules=rules))
    assert (road.a, road.b, road.oneway) == ("b", "a", True)
    assert road.shape[0] == pytest.approx((0, 1))


def test_largest_connected_drops_one_way_traps():
    links = [link("a", "b"), link("b", "c"), link("c", "d", oneway=True), link("x", "y")]
    assert {(k.a, k.b) for k in largest_connected(links)} == {("a", "b"), ("b", "c")}


def test_merge_chains_keeps_length_and_direction():
    # One link points the other way, which makes no difference on a two-way road.
    (road,) = merge_chains([link("a", "b"), link("c", "b"), link("c", "d")])
    assert {road.a, road.b} == {"a", "d"}
    assert road.km == 3
    assert len(road.shape) == 4

    (one_way,) = merge_chains([link("b", "c", oneway=True), link("a", "b", oneway=True)])
    assert (one_way.a, one_way.b) == ("a", "c")


def test_merge_chains_stops_where_roads_differ():
    assert len(merge_chains([link("a", "b"), link("b", "c", road_class="trunk")])) == 2
    # Two one-way roads that meet head-on cannot be driven through.
    assert len(merge_chains([link("a", "b", oneway=True), link("c", "b", oneway=True)])) == 2


def test_merge_chains_leaves_a_ring_usable():
    ring = merge_chains([link("a", "b"), link("b", "c"), link("c", "a")])
    assert all(k.a != k.b for k in ring)
    assert sum(k.km for k in ring) == 3


def test_simplify_keeps_real_bends_only():
    assert simplify([(0, 0), (0.00001, 0.01), (0, 0.02)]) == [(0, 0), (0, 0.02)]
    bend = [(0, 0), (0.01, 0.01), (0, 0.02)]
    assert simplify(bend) == bend


def test_build_map_snaps_hospitals_and_ignores_small_streets():
    data = build_map(
        [
            segment(("a", 0), ("b", 1), coords=[(0.01, 0.01), (0.03, 0.01)]),
            segment(("b", 0), ("c", 1), coords=[(0.03, 0.01), (0.03, 0.03)], road_class="service"),
            segment(("b", 0), ("z", 1), coords=[(0.03, 0.01), (0.9, 0.01)]),
        ],
        [{"name": "Near", "lat": 0.011, "lon": 0.029}, {"name": "Far", "lat": 0.04, "lon": 0.04}],
        (0, 0, 0.05, 0.05),
    )
    assert data["nodes"] == [[0.01, 0.01], [0.01, 0.03]]
    assert len(data["roads"]) == 1
    assert [h[:2] for h in data["hospitals"]] == [["Near", 1]]


@pytest.mark.parametrize("profile", PROFILES.values(), ids=PROFILES)
def test_bundled_map_is_fully_connected_with_hospitals(profile):
    city = load_map(profile)
    assert len(city.graph.minutes_to("0")) == len(city.nodes)
    assert len(city.graph.minutes_from("0")) == len(city.nodes)
    assert len(city.hospitals) == 7
    assert "OpenStreetMap contributors" in city.source


def test_average_speed_scales_with_the_roads():
    data = {
        "classes": ["primary", "tertiary"],
        "nodes": [[0, 0], [0, 0.01], [0, 0.02]],
        "roads": [[0, 1, 1.2, 0, 0], [1, 2, 1.2, 0, 0]],
    }
    assert average_speed(data, 1, trips=5) == pytest.approx(1.2)
    assert average_speed(data, 15, trips=5) == pytest.approx(18)
