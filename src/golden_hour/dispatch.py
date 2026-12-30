"""Choose an ambulance and a hospital for one emergency."""

from __future__ import annotations

from dataclasses import dataclass, field

from .graph import RoadGraph, Route


@dataclass(frozen=True)
class Ambulance:
    id: str
    node: str
    advanced: bool = False  # carries advanced life support
    available: bool = True


@dataclass(frozen=True)
class Hospital:
    id: str
    node: str
    beds: int
    services: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class Emergency:
    node: str
    needs_advanced: bool = False
    service: str | None = None  # e.g. "trauma", "cardiac"


@dataclass(frozen=True)
class Assignment:
    ambulance: Ambulance
    hospital: Hospital
    to_patient: Route
    to_hospital: Route

    @property
    def travel_minutes(self) -> float:
        """Driving time only; time spent treating the patient on scene is not included."""
        return self.to_patient.minutes + self.to_hospital.minutes


class NoAssignmentError(Exception):
    """No suitable ambulance or hospital can serve the emergency."""


def assign(
    graph: RoadGraph,
    emergency: Emergency,
    ambulances: list[Ambulance],
    hospitals: list[Hospital],
) -> Assignment:
    """Pick the fastest suitable ambulance, then the fastest suitable hospital.

    The two legs share only the patient's location, so choosing each one
    separately also gives the lowest total travel time.
    """
    inbound = graph.minutes_to(emergency.node)
    crews = [
        a
        for a in ambulances
        if a.available and a.node in inbound and (a.advanced or not emergency.needs_advanced)
    ]
    if not crews:
        raise NoAssignmentError("no suitable ambulance can reach the patient")

    outbound = graph.minutes_from(emergency.node)
    options = [
        h
        for h in hospitals
        if h.beds > 0
        and h.node in outbound
        and (emergency.service is None or emergency.service in h.services)
    ]
    if not options:
        raise NoAssignmentError("no suitable hospital with a free bed is reachable")

    # On a tie, keep advanced crews free for patients who need them.
    crew = min(crews, key=lambda a: (inbound[a.node], a.advanced, a.id))
    hospital = min(options, key=lambda h: (outbound[h.node], h.id))
    return Assignment(
        crew,
        hospital,
        graph.route(crew.node, emergency.node),
        graph.route(emergency.node, hospital.node),
    )
