"""Plan single dispatches and simulate days of ambulance calls."""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from .citymap import CityMap, load_map
from .dispatch import Ambulance, Emergency, Hospital, NoAssignmentError, assign
from .graph import RoadGraph
from .profiles import PROFILES
from .simulate import POLICIES, Policy, Report, simulate
from .synthetic import daily_calls, grid_city, place_fleet, place_hospitals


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


def plan(args: argparse.Namespace) -> None:
    result = assign(*load(args.scenario))
    for label, who, leg in [
        ("Ambulance", result.ambulance.id, result.to_patient),
        ("Hospital", result.hospital.id, result.to_hospital),
    ]:
        print(f"{label}: {who} ({leg.minutes:.1f} min) via {' > '.join(leg.nodes)}")
    print(f"Total driving time: {result.travel_minutes:.1f} min")


def choose_area(args: argparse.Namespace) -> CityMap:
    city = PROFILES[args.city]
    if args.map == "real":
        return load_map(city)
    graph = grid_city(args.size, profile=city)
    return CityMap(graph, tuple(graph.nodes), tuple(place_hospitals(args.size)), "Made-up grid")


def one_run(args: argparse.Namespace, area: CityMap, policy: Policy, seed: int) -> Report:
    city = PROFILES[args.city]
    # Separate generators, so changing the fleet size leaves the calls the same.
    calls = daily_calls(
        area.nodes, args.calls, random.Random(seed), args.days, services=args.map == "grid"
    )
    fleet = place_fleet(
        area.nodes, args.ambulances, random.Random(f"fleet-{seed}"), city.advanced_share
    )
    return simulate(area.graph, calls, fleet, list(area.hospitals), policy=policy)


def run_simulation(args: argparse.Namespace) -> None:
    city = PROFILES[args.city]
    target = city.target_minutes if args.target is None else args.target
    area = choose_area(args)
    report = one_run(args, area, POLICIES[args.policy], args.seed)
    total = len(report.trips) + len(report.unserved)
    print(f"City: {city.name}, {city.country}")
    print(f"Map: {area.source}")
    print(f"Calls: {total} over {args.days} day(s), {len(report.unserved)} unserved")
    if not report.trips:
        return
    print(f"Mean response: {report.mean_response():.1f} min")
    print(f"Median response: {report.percentile_response(50):.1f} min")
    print(f"90th percentile response: {report.percentile_response(90):.1f} min")
    print(f"Reached within {target:g} min: {report.share_within(target):.1%}")


def compare(args: argparse.Namespace) -> None:
    """Run every policy on the same seeds, so they face identical calls and fleets."""
    city = PROFILES[args.city]
    target = city.target_minutes if args.target is None else args.target
    area = choose_area(args)
    print(f"{args.runs} runs of {args.days} day(s), {args.ambulances} ambulances, {city.name}")
    print("Priority 1 is life-threatening. Times in minutes.")
    print(f"{'policy':<10}{'P1 mean':>9}{'P1 p90':>9}{f'P1 in {target:g}':>10}{'all mean':>10}"
          f"{'P3 mean':>9}")
    for policy in POLICIES.values():
        runs = [one_run(args, area, policy, args.seed + i) for i in range(args.runs)]
        pooled = Report(
            tuple(t for r in runs for t in r.trips), tuple(c for r in runs for c in r.unserved)
        )
        first, last = pooled.for_priority(1), pooled.for_priority(3)
        if not first.trips or not last.trips:
            raise ValueError("too few calls to compare; raise --calls, --days or --runs")
        print(
            f"{policy.name:<10}{first.mean_response():>9.1f}{first.percentile_response(90):>9.1f}"
            f"{first.share_within(target):>10.1%}{pooled.mean_response():>10.1f}"
            f"{last.mean_response():>9.1f}"
        )


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="golden-hour", description=__doc__)
    commands = parser.add_subparsers(required=True)

    one = commands.add_parser("plan", help="plan one dispatch from a scenario file")
    one.add_argument("scenario", type=Path, help="scenario JSON file")
    one.set_defaults(run=plan)

    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--city", choices=PROFILES, default="bengaluru")
    shared.add_argument("--ambulances", type=positive_int, default=20)
    shared.add_argument("--calls", type=float, default=80, help="average calls per day")
    shared.add_argument("--days", type=positive_int, default=7)
    shared.add_argument("--map", choices=["real", "grid"], default="real")
    shared.add_argument("--size", type=positive_int, default=10, help="grid streets per side")
    shared.add_argument("--target", type=float, help="response target in minutes")
    shared.add_argument("--seed", type=int, default=0)

    sim = commands.add_parser("simulate", parents=[shared], help="simulate days of calls")
    sim.add_argument("--policy", choices=POLICIES, default="nearest")
    sim.set_defaults(run=run_simulation)

    versus = commands.add_parser("compare", parents=[shared], help="compare dispatch policies")
    versus.add_argument("--runs", type=positive_int, default=20, help="random seeds to pool")
    versus.set_defaults(run=compare)

    args = parser.parse_args(argv)
    try:
        args.run(args)
    except (OSError, ValueError, KeyError, TypeError, NoAssignmentError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
