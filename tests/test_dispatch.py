import pytest

from golden_hour.dispatch import Ambulance, Emergency, Hospital, NoAssignmentError, assign
from golden_hour.graph import RoadGraph


@pytest.fixture
def line() -> RoadGraph:
    """Five places in a row, a to e, joined by equal two-way roads."""
    g = RoadGraph()
    for i, name in enumerate("abcde"):
        g.add_node(name, 0, i / 100)
    for a, b in zip("abcd", "bcde"):
        g.add_road(a, b, 40)
    return g


HOSPITALS = [Hospital("near", "d", 2), Hospital("trauma", "e", 1, frozenset({"trauma"}))]


def test_picks_nearest_crew_and_hospital(line):
    got = assign(line, Emergency("c"), [Ambulance("far", "a"), Ambulance("close", "b")], HOSPITALS)
    assert (got.ambulance.id, got.hospital.id) == ("close", "near")
    assert got.travel_minutes == pytest.approx(2 * line.route("a", "b").minutes)


def test_respects_patient_needs(line):
    crews = [Ambulance("basic", "b"), Ambulance("als", "a", advanced=True)]
    got = assign(line, Emergency("c", needs_advanced=True, service="trauma"), crews, HOSPITALS)
    assert (got.ambulance.id, got.hospital.id) == ("als", "trauma")


def test_tie_keeps_advanced_crew_free(line):
    crews = [Ambulance("als", "b", advanced=True), Ambulance("basic", "d")]
    assert assign(line, Emergency("c"), crews, HOSPITALS).ambulance.id == "basic"


def test_skips_busy_crews_and_full_hospitals(line):
    with pytest.raises(NoAssignmentError, match="ambulance"):
        assign(line, Emergency("c"), [Ambulance("x", "b", available=False)], HOSPITALS)
    with pytest.raises(NoAssignmentError, match="hospital"):
        assign(line, Emergency("c"), [Ambulance("x", "b")], [Hospital("full", "d", 0)])


def test_direction_matters_on_one_way_roads():
    g = RoadGraph()
    for name, lon in [("crew", 0), ("patient", 0.01), ("other", 0.03)]:
        g.add_node(name, 0, lon)
    g.add_road("patient", "crew", 40, oneway=True)
    g.add_road("other", "patient", 40)
    crews = [Ambulance("wrong-way", "crew"), Ambulance("ok", "other")]
    got = assign(g, Emergency("patient"), crews, [Hospital("h", "other", 1)])
    assert got.ambulance.id == "ok"


def test_penalty_sends_a_basic_crew_unless_it_is_much_further(line):
    crews = [Ambulance("als", "b", advanced=True), Ambulance("basic", "a")]
    step = line.route("a", "b").minutes

    def chosen(penalty, **needs):
        return assign(line, Emergency("c", **needs), crews, HOSPITALS, penalty).ambulance.id

    assert chosen(0) == "als"
    assert chosen(step * 1.1) == "basic"
    assert chosen(step * 0.9) == "als"
    assert chosen(step * 1.1, needs_advanced=True) == "als"
