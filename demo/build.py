"""Package the offline demo from the fixed Inside Airbnb snapshot."""

import argparse
import csv
import gzip
import json
import math
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
ROOM_TYPES = ("Private room", "Entire home/apt", "Shared room", "Hotel room")
AMENITIES = {
    "Kitchen": {"kitchen"},
    "Washer": {"washer"},
    "Wi-Fi": {"wifi"},
    "Air conditioning": {"air conditioning"},
    "Elevator": {"elevator"},
    "Workspace": {"dedicated workspace"},
    "Refrigerator": {"refrigerator"},
    "Self check-in": {"self check-in", "lockbox", "keypad", "smart lock"},
}


def district_shapes(path):
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    areas = []
    for feature in sorted(features, key=lambda row: row["properties"]["neighbourhood"]):
        name = feature["properties"]["neighbourhood"]
        geometry = feature["geometry"]
        rings = geometry["coordinates"]
        polygons = [rings] if geometry["type"] == "Polygon" else rings
        areas.append({"name": name, "polygons": [
            [[[round(x, 5), round(y, 5)] for x, y in ring] for ring in polygon]
            for polygon in polygons
        ]})
    return areas


def snapshot(path, districts):
    host_indices = {}
    district_indices = {district["name"]: index for index, district in enumerate(districts)}
    records, dates = [], set()
    raw_count = 0
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            raw_count += 1
            dates.add(row["last_scraped"])
            if not all(row[key] for key in ("price", "minimum_nights", "maximum_nights", "accommodates", "host_id")):
                continue
            price = float(row["price"].replace("$", "").replace(",", ""))
            minimum = int(row["minimum_nights"])
            maximum = int(row["maximum_nights"])
            capacity = int(float(row["accommodates"]))
            if not math.isfinite(price) or price <= 0 or not (1 <= minimum <= maximum and capacity >= 1):
                continue
            tags = {tag.strip().casefold() for tag in json.loads(row["amenities"])}
            bitmask = sum(1 << i for i, aliases in enumerate(AMENITIES.values()) if tags & aliases)
            records.append([
                district_indices[row["neighbourhood_cleansed"]],
                host_indices.setdefault(row["host_id"], len(host_indices)),
                ROOM_TYPES.index(row["room_type"]), minimum, maximum, capacity, price, bitmask,
            ])
    return {"districts": districts, "amenities": list(AMENITIES), "rooms": ROOM_TYPES,
            "records": records, "rawCount": raw_count, "scrapeDates": sorted(dates)}


def build(listings, geojson, output):
    pack = snapshot(listings, district_shapes(geojson))
    data = json.dumps(pack, separators=(",", ":"), ensure_ascii=True).replace("<", "\\u003c")
    html = (SOURCE / "index.template.html").read_text(encoding="utf-8")
    for token, content in {
        "/* CSS */": (SOURCE / "styles.css").read_text(encoding="utf-8"),
        "/* SNAPSHOT */": data,
        "/* FILTERS */": (SOURCE / "shortlist.js").read_text(encoding="utf-8"),
        "/* APP */": (SOURCE / "app.js").read_text(encoding="utf-8"),
    }.items():
        html = html.replace(token, content, 1)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    print(f"{len(pack['records']):,}/{pack['rawCount']:,} listings loaded across {len(pack['districts'])} districts")
    print(output.resolve())


if __name__ == "__main__":
    root = SOURCE.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listings", type=Path, default=root / "data/hong-kong-2026-09-20-listings.csv.gz")
    parser.add_argument("--geojson", type=Path, default=root / "data/hong-kong-2026-09-20-neighbourhoods.geojson")
    parser.add_argument("--output", type=Path, default=SOURCE / "dist/index.html")
    args = parser.parse_args()
    build(args.listings, args.geojson, args.output)
