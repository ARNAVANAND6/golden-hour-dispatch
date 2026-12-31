import itertools
import random

import pytest

from golden_hour.dispatch import Ambulance, Emergency, Hospital
from golden_hour.graph import RoadGraph
from golden_hour.simulate import Call, Timings, simulate
from golden_hour.synthetic import (
    HOURLY_WEIGHTS,
    daily_calls,
    grid_city,
    place_fleet,
    place_hospitals,
)

TIMES = Timings(on_scene=10, handover=5, bed_stay=100)


@pytest.fixture
def road() -> RoadGraph:
    """base, patient and hospital in a row, ten minutes apart."""
    g = RoadGraph()
    for i, name in enumerate(["base", "patient", "hospital"]):
        g.add_node(name, 0, i / 100)
    g.add_road("base", "patient", 60, km=10)
    g.add_road("patient", "hospital", 60, km=10)
    return g


def test_timeline_of_one_trip(road):
    report = simulate(
        road, [Call(3, Emergency("patient"))], [Ambulance("a", "base")],
        [Hospital("h", "hospital", 1)], TIMES,
    )
    (trip,) = report.trips
    assert (trip.dispatched, trip.reached_patient, trip.reached_hospital) == pytest.approx((3, 13, 33))
    assert trip.crew_free == pytest.approx(33 + 5 + 20)
    assert trip.response_minutes == pytest.approx(10)


def test_second_call_waits_for_the_only_crew(road):
    calls = [Call(0, Emergency("patient")), Call(1, Emergency("patient"))]
    report = simulate(
        road, calls, [Ambulance("a", "base")], [Hospital("h", "hospital", 5)], TIMES
    )
    first, second = report.trips
    assert second.dispatched == first.crew_free
    assert second.response_minutes == pytest.approx(55 - 1 + 10)


def test_waits_for_a_bed_to_free_up(road):
    calls = [Call(0, Emergency("patient")), Call(1, Emergency("patient"))]
    crews = [Ambulance("a", "base"), Ambulance("b", "base")]
    report = simulate(road, calls, crews, [Hospital("h", "hospital", 1)], TIMES)
    assert report.trips[1].dispatched == pytest.approx(30 + 100)


def test_impossible_call_is_unserved_and_does_not_block_others(road):
    calls = [Call(0, Emergency("patient", service="burns")), Call(1, Emergency("patient"))]
    report = simulate(
        road, calls, [Ambulance("a", "base")], [Hospital("h", "hospital", 1)], TIMES
    )
    assert report.unserved == (calls[0],)
    assert len(report.trips) == 1
    assert report.share_within(10) == 0.5


def test_metrics(road):
    calls = [Call(i * 200, Emergency("patient")) for i in range(4)]
    calls.append(Call(601, Emergency("patient")))
    report = simulate(road, calls, [Ambulance("a", "base")], [Hospital("h", "hospital", 9)], TIMES)
    assert report.percentile_response(50) == pytest.approx(10)
    assert report.percentile_response(100) == pytest.approx(64)
    assert report.mean_response() == pytest.approx((4 * 10 + 64) / 5)


def test_rejects_duplicate_ids(road):
    with pytest.raises(ValueError, match="unique"):
        simulate(road, [], [Ambulance("a", "base")] * 2, [])


def test_crews_and_beds_are_never_double_booked():
    rng = random.Random(7)
    hospitals = [Hospital("h", "3,3", 4, frozenset({"trauma", "cardiac"}))]
    report = simulate(grid_city(6), daily_calls(6, 80, rng), place_fleet(6, 4, rng), hospitals)
    assert not report.unserved
    by_crew: dict[str, list] = {}
    for t in report.trips:
        by_crew.setdefault(t.ambulance_id, []).append(t)
    for trips in by_crew.values():
        for a, b in itertools.pairwise(trips):
            assert b.dispatched >= a.crew_free
    stay = Timings().bed_stay
    for t in report.trips:
        held = sum(o.dispatched <= t.dispatched < o.reached_hospital + stay for o in report.trips)
        assert held <= 4


def test_same_seed_gives_same_day():
    def run(seed):
        rng = random.Random(seed)
        fleet, calls = place_fleet(8, 5, rng), daily_calls(8, 60, rng)
        return simulate(grid_city(8), calls, fleet, place_hospitals(8))

    assert run(1) == run(1)
    assert run(1) != run(2)


def test_call_volume_and_daily_shape():
    calls = daily_calls(10, 100, random.Random(0), days=200)
    assert len(calls) / 200 == pytest.approx(100, rel=0.03)
    evening = sum(18 <= c.minute / 60 % 24 < 19 for c in calls) / len(calls)
    assert evening == pytest.approx(HOURLY_WEIGHTS[18] / sum(HOURLY_WEIGHTS), rel=0.1)
