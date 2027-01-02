"""Turn Overture Maps road segments into a compact, routable city map.

Overture's transportation data is built from OpenStreetMap. This module only needs plain
dictionaries, so it can be tested without a network. tools/fetch_maps.py does the download.
"""

from __future__ import annotations

import itertools
from bisect import bisect_left
from dataclasses import dataclass
from math import cos, hypot, radians

from .graph import haversine_km

# Roads an ambulance would use to cross a city. Residential lanes are left out to keep the
# maps small, so trips start and end at the nearest larger road.
ROAD_CLASSES = ("motorway", "trunk", "primary", "secondary", "tertiary")
MOTOR_MODES = {"vehicle", "motor_vehicle", "car"}
CONDITIONAL = ("during", "using", "recognized", "vehicle")

Point = tuple[float, float]  # latitude, longitude


@dataclass
class Link:
    a: str
    b: str
    km: float
    road_class: str
    oneway: bool
    shape: list[Point]

    def reversed(self) -> Link:
        return Link(self.b, self.a, self.km, self.road_class, self.oneway, self.shape[::-1])


def open_directions(restrictions: list[dict] | None, at: float = 0.5) -> tuple[bool, bool]:
    """Whether a car may drive (forward, backward) at a position along the segment.

    Rules that depend on time, permits or vehicle size are ignored.
    """
    closed = False
    closed_heading = {"forward": False, "backward": False}
    for rule in restrictions or []:
        when = rule.get("when") or {}
        between = rule.get("between")
        if any(when.get(key) for key in CONDITIONAL):
            continue
        if when.get("mode") and not MOTOR_MODES & set(when["mode"]):
            continue
        if between and not (between[0] or 0) <= at <= (1 if between[1] is None else between[1]):
            continue
        denied = rule["access_type"] == "denied"
        if when.get("heading"):
            closed_heading[when["heading"]] = denied
        else:
            # A general "allowed" reopens a closed road but does not undo a one-way rule.
            closed = denied
    return not closed and not closed_heading["forward"], not (
        closed or closed_heading["backward"]
    )


def split_segment(segment: dict) -> list[Link]:
    """Cut a segment at its connectors, the points where it meets other roads."""
    coords = [(lat, lon) for lon, lat in segment["coords"]]
    along = [0.0]
    for p, q in itertools.pairwise(coords):
        along.append(along[-1] + haversine_km(p, q))
    total = along[-1]
    if total == 0:
        return []

    def point_at(km: float) -> Point:
        i = min(max(bisect_left(along, km), 1), len(along) - 1)
        span = along[i] - along[i - 1]
        f = (km - along[i - 1]) / span if span else 0
        (lat1, lon1), (lat2, lon2) = coords[i - 1], coords[i]
        return lat1 + f * (lat2 - lat1), lon1 + f * (lon2 - lon1)

    links = []
    stops = sorted(segment["connectors"], key=lambda c: c["at"])
    for start, end in itertools.pairwise(stops):
        km1, km2 = start["at"] * total, end["at"] * total
        if km2 <= km1:
            continue
        forward, backward = open_directions(
            segment.get("access_restrictions"), (start["at"] + end["at"]) / 2
        )
        if not (forward or backward):
            continue
        inner = [p for p, km in zip(coords, along, strict=True) if km1 < km < km2]
        link = Link(
            start["connector_id"],
            end["connector_id"],
            km2 - km1,
            segment["class"],
            not (forward and backward),
            [point_at(km1), *inner, point_at(km2)],
        )
        links.append(link if forward else link.reversed())
    return links


def largest_connected(links: list[Link]) -> list[Link]:
    """Keep the biggest set of places that can all reach each other, respecting one-ways."""
    ahead: dict[str, set[str]] = {}
    behind: dict[str, set[str]] = {}
    for link in links:
        for src, dst in [(link.a, link.b)] + ([] if link.oneway else [(link.b, link.a)]):
            ahead.setdefault(src, set()).add(dst)
            behind.setdefault(dst, set()).add(src)
            ahead.setdefault(dst, set())
            behind.setdefault(src, set())

    def reach(start: str, edges: dict[str, set[str]]) -> set[str]:
        seen, stack = {start}, [start]
        while stack:
            for nxt in edges[stack.pop()] - seen:
                seen.add(nxt)
                stack.append(nxt)
        return seen

    best: set[str] = set()
    left = set(ahead)
    while len(left) > len(best):
        start = min(left)
        group = reach(start, ahead) & reach(start, behind)
        left -= group
        best = max(best, group, key=len)
    return [link for link in links if link.a in best and link.b in best]


def merge_chains(links: list[Link]) -> list[Link]:
    """Remove places that only join two pieces of the same road."""
    at: dict[str, list[Link]] = {}
    for link in links:
        for node in {link.a, link.b}:
            at.setdefault(node, []).append(link)

    def join(first: Link, second: Link, node: str) -> Link | None:
        """first then second, if traffic can pass through node in that order."""
        if first.b != node and not first.oneway:
            first = first.reversed()
        if second.a != node and not second.oneway:
            second = second.reversed()
        # Equal ends would turn a loop into a road from a place to itself.
        if first.b != node or second.a != node or first.a in (second.b, node):
            return None
        return Link(
            first.a,
            second.b,
            first.km + second.km,
            first.road_class,
            first.oneway,
            first.shape + second.shape[1:],
        )

    for node in sorted(at):
        if len(at[node]) != 2:
            continue
        p, q = at[node]
        if (p.road_class, p.oneway) != (q.road_class, q.oneway):
            continue
        merged = join(p, q, node) or join(q, p, node)
        if merged is None:
            continue
        del at[node]
        for end in (merged.a, merged.b):
            at[end] = [x for x in at[end] if x is not p and x is not q] + [merged]
    return list({id(link): link for group in at.values() for link in group}.values())


def simplify(shape: list[Point], tolerance_km: float = 0.01) -> list[Point]:
    """Drop bends smaller than the tolerance (Douglas-Peucker). Used only for drawing."""
    if len(shape) < 3:
        return shape
    scale = cos(radians(shape[0][0])) * 111.2
    xy = [(lon * scale, lat * 111.2) for lat, lon in shape]
    (x1, y1), (x2, y2) = xy[0], xy[-1]
    length = hypot(x2 - x1, y2 - y1)

    def offset(x: float, y: float) -> float:
        if length == 0:
            return hypot(x - x1, y - y1)
        return abs((x2 - x1) * (y1 - y) - (x1 - x) * (y2 - y1)) / length

    worst = max(range(1, len(xy) - 1), key=lambda i: offset(*xy[i]))
    if offset(*xy[worst]) <= tolerance_km:
        return [shape[0], shape[-1]]
    return simplify(shape[: worst + 1], tolerance_km)[:-1] + simplify(
        shape[worst:], tolerance_km
    )


def build_map(
    segments: list[dict],
    hospitals: list[dict],
    bbox: tuple[float, float, float, float],
    max_snap_km: float = 0.5,
) -> dict:
    """Compact city map, ready to save as JSON.

    bbox is west, south, east, north. Hospitals are dicts with name, lat and lon.
    """
    west, south, east, north = bbox
    links = [
        link
        for segment in segments
        if segment["class"] in ROAD_CLASSES
        for link in split_segment(segment)
        if link.a != link.b
        and all(south <= lat <= north and west <= lon <= east
                for lat, lon in (link.shape[0], link.shape[-1]))
    ]
    links = merge_chains(largest_connected(links))
    links.sort(key=lambda k: (k.a, k.b, k.road_class, k.km))

    place: dict[str, Point] = {}
    for link in links:
        place.setdefault(link.a, link.shape[0])
        place.setdefault(link.b, link.shape[-1])
    number = {node: i for i, node in enumerate(sorted(place))}
    nodes = [[round(x, 5) for x in place[node]] for node in number]
    roads = []
    for link in links:
        bends = [[round(x, 5) for x in p] for p in simplify(link.shape)[1:-1]]
        a, b = number[link.a], number[link.b]
        # Rounding positions can make a short road look shorter than a straight line.
        km = max(round(link.km, 4), haversine_km(tuple(nodes[a]), tuple(nodes[b])))
        roads.append(
            [a, b, round(km + 5e-5, 4), ROAD_CLASSES.index(link.road_class), int(link.oneway)]
            + ([bends] if bends else [])
        )

    found = []
    for h in hospitals:
        here = (h["lat"], h["lon"])
        km, nearest = min((haversine_km(here, tuple(p)), i) for i, p in enumerate(nodes))
        if km <= max_snap_km:
            found.append([h["name"], nearest, round(here[0], 5), round(here[1], 5)])
    return {"classes": ROAD_CLASSES, "nodes": nodes, "roads": roads, "hospitals": found}
