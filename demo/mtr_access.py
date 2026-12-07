"""Compare Hong Kong listings by distance to the nearest mapped MTR entrance."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from build import AMENITIES
from sensitivity import SNAPSHOTS

ROOT = Path(__file__).resolve().parents[1]
ENTRANCE_SOURCE = (
    "https://open.hkmapservice.gov.hk/OpenData/directDownload"
    "?productName=iGeoCom&sheetName=iGeoCom&productFormat=GEOJSON"
)
DATASET_PAGE = "https://data.gov.hk/en-data/dataset/hk-landsd-openmap-development-hkms-digital-geocom"
DISTRICT = "neighbourhood_cleansed"
PRICE = "nightly_price_hkd"
BUDGET = 250
THRESHOLDS = (350, 500, 650)
DISTANCE_BANDS = ["0–500 m", "500–1,000 m", "Over 1,000 m"]


def sphere_points(coordinates):
    lon, lat = np.radians(coordinates).T
    return np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


def entrance_index(path):
    with ZipFile(path) as archive:
        data = json.loads(archive.read("iGeoCOM_POI.geojson"))
    entrances = [feature for feature in data["features"] if feature["properties"]["TYPE"] == "MTA"]
    if not entrances or any(feature["geometry"]["type"] != "Point" for feature in entrances):
        raise ValueError("Expected iGeoCom MTR access points (TYPE=MTA).")
    coords = np.array([feature["geometry"]["coordinates"][:2] for feature in entrances])
    if not ((113 < coords[:, 0]) & (coords[:, 0] < 115) & (22 < coords[:, 1]) & (coords[:, 1] < 23)).all():
        raise ValueError("Expected longitude and latitude in Hong Kong.")
    return cKDTree(sphere_points(coords)), len(entrances)


def load_listings(path, tree):
    columns = ["id", "host_id", DISTRICT, "room_type", "longitude", "latitude", "price",
               "accommodates", "bedrooms", "beds", "amenities", "minimum_nights", "maximum_nights"]
    frame = pd.read_csv(path, usecols=columns, dtype={"id": str, "host_id": str})
    if not frame["id"].is_unique or frame[["longitude", "latitude"]].isna().any().any():
        raise ValueError(f"Expected unique listings with coordinates in {path.name}.")
    chord, _ = tree.query(sphere_points(frame[["longitude", "latitude"]].to_numpy()))
    frame["distance_m"] = 2 * 6_371_008.8 * np.arcsin(chord / 2)
    frame["distance_band"] = pd.cut(frame["distance_m"], [-np.inf, 500, 1000, np.inf], labels=DISTANCE_BANDS)
    price = pd.to_numeric(frame["price"].str.replace(r"[$,]", "", regex=True), errors="coerce")
    frame[PRICE] = price.where(np.isfinite(price) & price.gt(0))
    tags = frame["amenities"].map(lambda value: {tag.strip().casefold() for tag in json.loads(value)})
    for label in ("Kitchen", "Washer"):
        frame[label.lower()] = tags.map(lambda values: bool(values & AMENITIES[label]))
    return frame


def distance_profiles(frame):
    rows = []
    for room_type, sample in [("All types", frame), *frame.groupby("room_type")]:
        for band, group in sample.groupby("distance_band", observed=True):
            bedrooms = group["bedrooms"].dropna()
            rows.append({
                "room_type": room_type, "distance_band": band, "listings": len(group),
                "host_accounts": group["host_id"].nunique(),
                "capacity_median": group["accommodates"].median(),
                "capacity_2_plus_pct": group["accommodates"].ge(2).mean() * 100,
                "capacity_4_plus_pct": group["accommodates"].ge(4).mean() * 100,
                "bedroom_records": len(bedrooms), "bedrooms_median": bedrooms.median(),
                "bedrooms_2_plus_pct": bedrooms.ge(2).mean() * 100,
                "bed_records": group["beds"].count(), "beds_median": group["beds"].median(),
                "kitchen_pct": group["kitchen"].mean() * 100, "washer_pct": group["washer"].mean() * 100,
                "price_records": group[PRICE].count(), "nightly_price_median_hkd": group[PRICE].median(),
            })
    return pd.DataFrame(rows)


def shortlist_tables(frame):
    eligible = frame.loc[
        frame["room_type"].eq("Private room") & frame["accommodates"].ge(1)
        & frame[PRICE].le(BUDGET) & frame["kitchen"] & frame["host_id"].notna()
        & frame["minimum_nights"].ge(1)
    ]
    cities, districts = [], []
    for nights in (28, 29):
        matches = eligible.loc[eligible["minimum_nights"].le(nights) & eligible["maximum_nights"].ge(nights)]
        for threshold in (*THRESHOLDS, None):
            subset = matches if threshold is None else matches.loc[matches["distance_m"].le(threshold)]
            scenario = {"nights": nights, "max_distance_m": threshold if threshold is not None else "Any"}
            cities.append({**scenario, "listings": len(subset), "host_accounts": subset["host_id"].nunique()})
            by_district = subset.groupby(DISTRICT)["host_id"].agg(listings="size", host_accounts="nunique")
            by_district = by_district.sort_values(["host_accounts", "listings"], ascending=False, kind="stable")
            districts.append(by_district.reset_index().assign(**scenario))
    return pd.DataFrame(cities), pd.concat(districts, ignore_index=True)


def main(entrances, output):
    tree, entrance_count = entrance_index(entrances)
    output.mkdir(parents=True, exist_ok=True)
    profiles, cities, districts, inputs = [], [], [], {}
    for date in SNAPSHOTS:
        path = ROOT / f"data/hong-kong-{date}-listings.csv.gz"
        frame = load_listings(path, tree)
        inputs[date] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "rows": len(frame)}
        profiles.append(distance_profiles(frame).assign(snapshot=date))
        city_counts, district_counts = shortlist_tables(frame)
        cities.append(city_counts.assign(snapshot=date))
        districts.append(district_counts.assign(snapshot=date))
    for name, tables in [("distance_profiles", profiles), ("city_shortlist", cities), ("district_shortlist", districts)]:
        pd.concat(tables, ignore_index=True).to_csv(output / f"{name}.csv", index=False, float_format="%.2f")
    metadata = {
        "snapshots": inputs,
        "entrances": {"url": ENTRANCE_SOURCE, "dataset_page": DATASET_PAGE, "type": "MTA",
                      "sha256": hashlib.sha256(entrances.read_bytes()).hexdigest(), "points": entrance_count},
        "distance": "Great-circle distance in metres from the public listing coordinate to the nearest MTA point",
        "distance_bands_m": [500, 1000],
        "shortlist": {"nights": [28, 29], "budget_hkd_per_night": BUDGET, "guests": 1,
                      "room_type": "Private room", "amenity": "Kitchen", "thresholds_m": THRESHOLDS},
    }
    (output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Analysed {entrance_count} entrance points and {sum(row['rows'] for row in inputs.values()):,} listings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrances", required=True, type=Path, help="iGeoCom GeoJSON ZIP from Lands Department")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    main(args.entrances, args.output)
