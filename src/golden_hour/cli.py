"""Command line entry point: plan a dispatch from a scenario file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .dispatch import Ambulance, Emergency, Hospital, NoAssignmentError, assign
from .graph import RoadGraph


def load(path: Path) -> tuple[RoadGraph, Emergency, list[Ambulance], list[Hospital]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    graph = RoadGraph()
    for node, (lat, lon) in data["nodes"].items():
        graph.add_node(node, lat, lon)
    for road in data["roads"]:
        graph.add_road(**road)
    hospitals = [
        Hospital(**{**h, "services": frozenset(h.get("services", []))}) for h in data["hospitals"]
    ]
    ambulances = [Ambulance(**a) for a in data["ambulances"]]
    for item in [*hospitals, *ambulances]:
        if item.node not in graph:
            raise ValueError(f"{item.id} is at unknown node {item.node!r}")
    return graph, Emergency(**data["emergency"]), ambulances, hospitals


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="golden-hour", description=__doc__)
    parser.add_argument("scenario", type=Path, help="scenario JSON file")
    args = parser.parse_args(argv)
    try:
        result = assign(*load(args.scenario))
    except (OSError, ValueError, KeyError, TypeError, NoAssignmentError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for label, who, leg in [
        ("Ambulance", result.ambulance.id, result.to_patient),
        ("Hospital", result.hospital.id, result.to_hospital),
    ]:
        print(f"{label}: {who} ({leg.minutes:.1f} min) via {' > '.join(leg.nodes)}")
    print(f"Total driving time: {result.travel_minutes:.1f} min")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
