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
    priority: int = 2  # 1 life-threatening, 2 urgent, 3 can safely wait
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
    advanced_penalty: float = 0,
) -> Assignment:
    """Pick the fastest suitable ambulance, then the fastest suitable hospital.

    The two legs share only the patient's location, so choosing each one
    separately also gives the lowest total travel time.

    advanced_penalty is how many minutes longer a patient who does not need an advanced crew
    may wait for a basic one, so that the advanced crew stays free.
    """
    suitable = [
        a for a in ambulances if a.available and (a.advanced or not emergency.needs_advanced)
    ]
    if not suitable:
        raise NoAssignmentError("no suitable ambulance is free")
    inbound = graph.minutes_to(emergency.node)
    crews = [a for a in suitable if a.node in inbound]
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

    def crew_cost(a: Ambulance) -> tuple[float, bool, str]:
        wasted = a.advanced and not emergency.needs_advanced
        # On a tie, still keep advanced crews free for patients who need them.
        return inbound[a.node] + (advanced_penalty if wasted else 0), a.advanced, a.id

    crew = min(crews, key=crew_cost)
    hospital = min(options, key=lambda h: (outbound[h.node], h.id))
    return Assignment(
        crew,
        hospital,
        graph.route(crew.node, emergency.node),
        graph.route(emergency.node, hospital.node),
    )
