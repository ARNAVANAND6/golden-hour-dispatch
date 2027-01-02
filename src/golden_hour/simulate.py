"""Discrete-event simulation of ambulances serving a stream of emergency calls."""

from __future__ import annotations

import heapq
from dataclasses import dataclass, replace
from itertools import count
from math import ceil
from statistics import fmean

from .dispatch import Ambulance, Emergency, Hospital, NoAssignmentError, choose
from .graph import NoRouteError, RoadGraph


@dataclass(frozen=True)
class Call:
    minute: float
    emergency: Emergency


@dataclass(frozen=True)
class Timings:
    """Fixed durations in minutes."""

    on_scene: float = 15
    handover: float = 20
    bed_stay: float = 240


@dataclass(frozen=True)
class Policy:
    """Rules for who is served next and by which crew."""

    name: str
    priority_queue: bool = False  # serve waiting calls by priority instead of arrival
    advanced_penalty: float = 0  # see dispatch.choose


NEAREST = Policy("nearest")
PRIORITY = Policy("priority", priority_queue=True)
RESERVE = Policy("reserve", priority_queue=True, advanced_penalty=10)
POLICIES = {p.name: p for p in (NEAREST, PRIORITY, RESERVE)}


@dataclass(frozen=True)
class Trip:
    call: Call
    ambulance_id: str
    hospital_id: str
    dispatched: float
    reached_patient: float
    reached_hospital: float
    crew_free: float

    @property
    def response_minutes(self) -> float:
        """From the call to a crew reaching the patient, including any wait for a crew."""
        return self.reached_patient - self.call.minute


@dataclass(frozen=True)
class Report:
    trips: tuple[Trip, ...]
    unserved: tuple[Call, ...]

    def for_priority(self, priority: int) -> Report:
        return Report(
            tuple(t for t in self.trips if t.call.emergency.priority == priority),
            tuple(c for c in self.unserved if c.emergency.priority == priority),
        )

    def mean_response(self) -> float:
        return fmean(t.response_minutes for t in self.trips)

    def percentile_response(self, percent: float) -> float:
        """Nearest-rank percentile, so the answer is always a response that happened."""
        if not 0 < percent <= 100:
            raise ValueError("percent must be above 0 and at most 100")
        times = sorted(t.response_minutes for t in self.trips)
        if not times:
            raise ValueError("no trips to measure")
        return times[ceil(percent / 100 * len(times)) - 1]

    def share_within(self, minutes: float) -> float:
        """Share of all calls reached in time. Unserved calls count as missed."""
        total = len(self.trips) + len(self.unserved)
        if not total:
            raise ValueError("no calls to measure")
        return sum(t.response_minutes <= minutes for t in self.trips) / total


def simulate(
    graph: RoadGraph,
    calls: list[Call],
    ambulances: list[Ambulance],
    hospitals: list[Hospital],
    timings: Timings = Timings(),
    policy: Policy = NEAREST,
) -> Report:
    """Serve every call, making callers wait when nothing suitable is free.

    A crew drives to the patient, treats them, drives to hospital, hands over, and returns to
    its base before taking another call. A hospital bed is held from the moment of dispatch.
    """
    for kind, items in [("ambulance", ambulances), ("hospital", hospitals)]:
        if len({i.id for i in items}) != len(items):
            raise ValueError(f"{kind} ids must be unique")

    crews = {a.id: a for a in ambulances}
    beds = {h.id: h for h in hospitals}
    # Every drive starts or ends at a base or a hospital, so a few searches up front cover them
    # all, however many calls there are.
    from_base = {node: graph.minutes_from(node) for node in {a.node for a in ambulances}}
    to_hospital = {node: graph.minutes_to(node) for node in {h.node for h in hospitals}}
    from_hospital = {node: graph.minutes_from(node) for node in to_hospital}
    for start, times in from_hospital.items():
        for base in from_base:
            if base not in times:
                raise NoRouteError(f"crews cannot return from {start!r} to {base!r}")

    waiting: list[Call] = []
    trips: list[Trip] = []

    # Events at the same minute run releases (0) before calls (1), then in insertion order.
    order = count()
    events: list[tuple[float, int, int, str, object]] = []

    def schedule(minute: float, priority: int, kind: str, payload: object) -> None:
        heapq.heappush(events, (minute, priority, next(order), kind, payload))

    for call in calls:
        schedule(call.minute, 1, "call", call)

    def dispatch(call: Call, now: float) -> bool:
        patient = call.emergency.node
        inbound = {base: t[patient] for base, t in from_base.items() if patient in t}
        outbound = {node: t[patient] for node, t in to_hospital.items() if patient in t}
        try:
            crew, hospital = choose(
                call.emergency, crews.values(), beds.values(), inbound, outbound,
                policy.advanced_penalty,
            )
        except NoAssignmentError:
            return False
        reached_patient = now + inbound[crew.node]
        reached_hospital = reached_patient + timings.on_scene + outbound[hospital.node]
        crew_free = reached_hospital + timings.handover + from_hospital[hospital.node][crew.node]
        crews[crew.id] = replace(crew, available=False)
        beds[hospital.id] = replace(hospital, beds=hospital.beds - 1)
        schedule(crew_free, 0, "crew", crew.id)
        schedule(reached_hospital + timings.bed_stay, 0, "bed", hospital.id)
        trips.append(
            Trip(call, crew.id, hospital.id, now, reached_patient, reached_hospital, crew_free)
        )
        return True

    while events:
        now, _, _, kind, payload = heapq.heappop(events)
        if kind == "call":
            waiting.append(payload)
        elif kind == "crew":
            crews[payload] = replace(crews[payload], available=True)
        else:
            beds[payload] = replace(beds[payload], beds=beds[payload].beds + 1)
        # Calls are added in arrival order and sorting is stable, so equals stay oldest first.
        if policy.priority_queue:
            waiting.sort(key=lambda c: c.emergency.priority)
        # A call that still cannot be served does not block the ones behind it.
        waiting = [call for call in waiting if not dispatch(call, now)]

    return Report(tuple(trips), tuple(waiting))
