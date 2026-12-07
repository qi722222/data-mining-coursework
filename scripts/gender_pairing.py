"""Re-express published historical Airbnb pairing shares within each guest label."""

import argparse
import csv
import gzip
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/hong_kong_gender_pairings_2019.csv"
HK_SNAPSHOTS = ("2026-06-27", "2026-09-20")


def summarize(source=SOURCE):
    pairs = pd.read_csv(source)
    by_guest = ["property_scope", "guest_gender_label"]
    if "city" in pairs:
        by_guest.insert(0, "city")
    observed = pairs["observed_pair_pct"]
    pairs["rewired_midpoint_pct"] = (pairs["rewired_low_pct"] + pairs["rewired_high_pct"]) / 2
    pairs["observed_host_pct_within_guest_label"] = (
        100 * observed / pairs.groupby(by_guest)["observed_pair_pct"].transform("sum")
    )
    pairs["rewired_midpoint_host_pct_within_guest_label"] = (
        100 * pairs["rewired_midpoint_pct"] / pairs.groupby(by_guest)["rewired_midpoint_pct"].transform("sum")
    )
    pairs["observed_minus_rewired_midpoint_pp"] = (
        pairs["observed_host_pct_within_guest_label"] - pairs["rewired_midpoint_host_pct_within_guest_label"]
    )
    return pairs


def audit_hong_kong_reviews():
    rows = []
    for date in HK_SNAPSHOTS:
        listings = ROOT / f"data/hong-kong-{date}-listings.csv.gz"
        reviews = ROOT / f"data/hong-kong-{date}-reviews.csv.gz"
        with gzip.open(listings, "rt", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            listing_fields = reader.fieldnames
            listing_ids = {row["id"] for row in reader}
        with gzip.open(reviews, "rt", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            review_fields = reader.fieldnames
            count = matched = 0
            for review in reader:
                count += 1
                matched += review["listing_id"] in listing_ids
        rows.append({
            "snapshot": date, "review_rows": count, "reviews_linked_to_snapshot_listing": matched,
            "review_columns": " | ".join(review_fields),
            "review_gender_columns": " | ".join(field for field in review_fields if "gender" in field.lower()),
            "listing_gender_columns": " | ".join(field for field in listing_fields if "gender" in field.lower()),
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=SOURCE)
    parser.add_argument("--review-audit", type=Path, help="Write a Hong Kong review schema and join audit")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    summarize(args.input).to_csv(args.output, index=False, float_format="%.3f")
    if args.review_audit:
        args.review_audit.parent.mkdir(parents=True, exist_ok=True)
        audit_hong_kong_reviews().to_csv(args.review_audit, index=False)
