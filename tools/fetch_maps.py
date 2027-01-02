"""Download roads and hospitals from Overture Maps and rebuild the bundled city maps.

    pip install -e ".[maps]"
    python tools/fetch_maps.py 2026-12-16.0 mumbai delhi

Reads only the small parts of the public files that overlap each city.
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq
import shapely
from pyarrow import fs

from golden_hour.citymap import average_speed
from golden_hour.mapimport import ROAD_CLASSES, build_map

OUT = Path(__file__).parent.parent / "src" / "golden_hour" / "maps"
SOURCE = (
    "Overture Maps {release}, © OpenStreetMap contributors. "
    "Available under the Open Database License."
)

# West, south, east, north, and the general hospitals to use as destinations. The hospitals
# were picked by hand by their OpenStreetMap names. Whether each one takes emergencies
# around the clock has not been checked.
CITIES = {
    "mumbai": ((72.80, 18.99, 72.92, 19.11), [
        "Sion Hospital", "Holy Family Hospital, Mumbai", "K B Bhabha Municipal General Hospital",
        "Lilavati Hospital", "V.N. Desai Hospital", "Hinduja Hospital",
        "K.J. Somaiya Hospital and Research Centre",
    ]),
    "delhi": ((77.15, 28.56, 77.27, 28.68), [
        "Safdarjung Hospital", "Dr. Ram Manohar Lohia Hospital", "Sir Ganga Ram Hospital",
        "Hindu Rao Hospital", "Saint Stephen's Hospital", "Moolchand Khairati Ram Hospital",
        "Doctor B.L. Kapoor Memorial Hospital",
    ]),
    "bengaluru": ((77.53, 12.91, 77.65, 13.03), [
        "Bowring and Lady Curzon Hospitals", "K C General Hospital", "St Marthas Hospital",
        "Jayanagar General Hospital", "Manipal Hospital", "St. Philomena's Hospital",
        "Sanjay Gandhi Accident and Trauma Hospital",
    ]),
    "london": ((-0.20, 51.46, -0.03, 51.56), [
        "Royal London Hospital", "King's College Hospital", "St Thomas' Hospital",
        "Homerton University Hospital", "Royal Free Hospital", "St Mary's Hospital",
        "University College Hospital",
    ]),
    "new-york": ((-74.02, 40.70, -73.90, 40.82), [
        "NYC Health + Hospitals/Bellevue", "NYC Health + Hospitals/Harlem",
        "NYC Health + Hospitals/Metropolitan", "NYC Health + Hospitals/Woodhull",
        "Lincoln Hospital", "The Mount Sinai Hospital", "Mount Sinai Queens",
    ]),
}


def read_area(s3: fs.S3FileSystem, folder: str, columns: list[str], boxes: dict) -> dict:
    """Rows of a dataset that overlap each box, found through the file statistics."""
    paths = [f.path for f in s3.get_file_info(fs.FileSelector(folder)) if f.is_file]

    def overlaps(box: tuple, low_x: float, low_y: float, high_x: float, high_y: float) -> bool:
        west, south, east, north = box
        return low_x <= east and high_x >= west and low_y <= north and high_y >= south

    def parts(path: str) -> list[tuple[str, int, list[str]]]:
        meta = pq.ParquetFile(s3.open_input_file(path)).metadata
        column = {meta.schema.column(i).path: i for i in range(len(meta.schema))}
        found = []
        for group in range(meta.num_row_groups):
            def stat(name: str, group: int = group):
                return meta.row_group(group).column(column[f"bbox.{name}"]).statistics

            extent = (stat("xmin").min, stat("ymin").min, stat("xmax").max, stat("ymax").max)
            cities = [city for city, box in boxes.items() if overlaps(box, *extent)]
            if cities:
                found.append((path, group, cities))
        return found

    def rows(part: tuple[str, int, list[str]]) -> list[tuple[str, dict]]:
        path, group, cities = part
        table = pq.ParquetFile(s3.open_input_file(path)).read_row_group(group, columns=columns)
        return [
            (city, row)
            for row in table.to_pylist()
            for city in cities
            if overlaps(boxes[city], *(row["bbox"][k] for k in ("xmin", "ymin", "xmax", "ymax")))
        ]

    result: dict = {city: [] for city in boxes}
    with ThreadPoolExecutor(8) as pool:
        wanted = [part for found in pool.map(parts, paths) for part in found]
        for batch in pool.map(rows, wanted):
            for city, row in batch:
                result[city].append(row)
    return result


def pick_hospitals(rows: list[dict], wanted: list[str]) -> list[dict]:
    """Centre of the largest site with each wanted name."""
    sites: dict[str, shapely.Geometry] = {}
    for row in rows:
        if row["class"] != "hospital" or not row["names"]:
            continue
        name = dict(row["names"]["common"] or []).get("en") or row["names"]["primary"]
        shape = shapely.from_wkb(row["geometry"])
        if name not in sites or shape.area > sites[name].area:
            sites[name] = shape
    missing = [name for name in wanted if name not in sites]
    if missing:
        raise SystemExit(f"not in this release: {', '.join(missing)}")
    return [
        {"name": n, "lat": sites[n].centroid.y, "lon": sites[n].centroid.x} for n in wanted
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("release", help="Overture release, such as 2026-12-16.0")
    parser.add_argument("cities", nargs="*", help="cities to rebuild (default: all)")
    args = parser.parse_args()
    chosen = args.cities or list(CITIES)
    boxes = {city: CITIES[city][0] for city in chosen}

    s3 = fs.S3FileSystem(
        anonymous=True, region="us-west-2", proxy_options=os.environ.get("HTTPS_PROXY")
    )
    root = f"overturemaps-us-west-2/release/{args.release}"
    roads = read_area(
        s3,
        f"{root}/theme=transportation/type=segment",
        ["subtype", "class", "connectors", "access_restrictions", "geometry", "bbox"],
        boxes,
    )
    land = read_area(
        s3, f"{root}/theme=base/type=land_use", ["class", "names", "geometry", "bbox"], boxes
    )
    for city in chosen:
        segments = [
            {**row, "coords": list(shapely.from_wkb(row["geometry"]).coords)}
            for row in roads[city]
            if row["subtype"] == "road" and row["class"] in ROAD_CLASSES
        ]
        data = build_map(segments, pick_hospitals(land[city], CITIES[city][1]), boxes[city])
        data["unit_kmh"] = round(average_speed(data, scale=1), 4)
        data["source"] = SOURCE.format(release=args.release)
        text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        (OUT / f"{city}.json").write_text(text + "\n", encoding="utf-8")
        print(f"{city}: {len(data['nodes'])} places, {len(data['roads'])} roads, "
              f"{len(data['hospitals'])} hospitals, {len(text) // 1000} kB")


if __name__ == "__main__":
    main()
