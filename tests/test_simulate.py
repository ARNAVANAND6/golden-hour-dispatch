import itertools
import random

import pytest

from golden_hour.dispatch import Ambulance, Emergency, Hospital, assign
from golden_hour.graph import NoRouteError, RoadGraph
from golden_hour.profiles import PROFILES
from golden_hour.simulate import NEAREST, PRIORITY, Call, Timings, simulate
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


def test_priority_policy_serves_the_life_threatening_call_first(road):
    calls = [Call(0, Emergency("patient")), Call(1, Emergency("patient", priority=3)),
             Call(2, Emergency("patient", priority=1))]

    def order(policy):
        report = simulate(road, calls, [Ambulance("a", "base")],
                          [Hospital("h", "hospital", 9)], TIMES, policy)
        return [t.call.emergency.priority for t in report.trips]

    assert order(NEAREST) == [2, 3, 1]
    assert order(PRIORITY) == [2, 1, 3]


def test_report_for_one_priority(road):
    calls = [Call(0, Emergency("patient", priority=1)),
             Call(1, Emergency("patient", priority=1, service="burns")),
             Call(2, Emergency("patient", priority=3))]
    report = simulate(road, calls, [Ambulance("a", "base")], [Hospital("h", "hospital", 9)], TIMES)
    urgent = report.for_priority(1)
    assert (len(urgent.trips), len(urgent.unserved)) == (1, 1)


def test_rejects_duplicate_ids(road):
    with pytest.raises(ValueError, match="unique"):
        simulate(road, [], [Ambulance("a", "base")] * 2, [])


def test_crews_and_beds_are_never_double_booked():
    rng = random.Random(7)
    hospitals = [Hospital("h", "3,3", 4, frozenset({"trauma", "cardiac"}))]
    city = grid_city(6)
    calls, fleet = daily_calls(city.nodes, 80, rng), place_fleet(city.nodes, 4, rng)
    report = simulate(city, calls, fleet, hospitals)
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
        city = grid_city(8)
        fleet, calls = place_fleet(city.nodes, 5, rng), daily_calls(city.nodes, 60, rng)
        return simulate(city, calls, fleet, place_hospitals(8))

    assert run(1) == run(1)
    assert run(1) != run(2)


def test_call_volume_and_daily_shape():
    calls = daily_calls(["a", "b"], 100, random.Random(0), days=200)
    assert len(calls) / 200 == pytest.approx(100, rel=0.03)
    evening = sum(18 <= c.minute / 60 % 24 < 19 for c in calls) / len(calls)
    assert evening == pytest.approx(HOURLY_WEIGHTS[18] / sum(HOURLY_WEIGHTS), rel=0.1)


@pytest.mark.parametrize("profile", PROFILES.values(), ids=PROFILES)
def test_profile_grid_speed_is_near_the_published_average(profile):
    g = grid_city(10, profile=profile)
    rng = random.Random(0)
    minutes = km = 0.0
    for _ in range(200):
        a, b = ((rng.randrange(10), rng.randrange(10)) for _ in range(2))
        minutes += g.route(f"{a[0]},{a[1]}", f"{b[0]},{b[1]}").minutes
        km += 0.8 * (abs(a[0] - b[0]) + abs(a[1] - b[1]))
    assert km / minutes * 60 == pytest.approx(profile.average_kmh, rel=0.1)


def test_first_trip_matches_a_single_dispatch_plan():
    """The simulation looks travel times up in advance; they must equal the planned routes."""
    rng = random.Random(3)
    city = grid_city(7)
    fleet = place_fleet(city.nodes, 5, rng)
    hospitals = place_hospitals(7)
    for call in daily_calls(city.nodes, 20, rng):
        plan = assign(city, call.emergency, fleet, hospitals)
        (trip,) = simulate(city, [call], fleet, hospitals, TIMES).trips
        assert (trip.ambulance_id, trip.hospital_id) == (plan.ambulance.id, plan.hospital.id)
        assert trip.response_minutes == pytest.approx(plan.to_patient.minutes)
        assert trip.reached_hospital - trip.reached_patient == pytest.approx(
            plan.to_hospital.minutes + TIMES.on_scene
        )


def test_rejects_hospital_crews_cannot_return_from():
    g = RoadGraph()
    g.add_node("base", 0, 0)
    g.add_node("hospital", 0, 0.01)
    g.add_road("base", "hospital", 30, oneway=True)
    with pytest.raises(NoRouteError, match="return"):
        simulate(g, [], [Ambulance("a", "base")], [Hospital("h", "hospital", 1)])
