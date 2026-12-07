"""Compare Hong Kong nightly quotes for the same listing and exact dates."""

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ("2026-06-27", "2026-09-20")
DISTRICT = "neighbourhood_cleansed"
CHECK_IN = "price_quote_checkin_date"
CHECK_OUT = "price_quote_checkout_date"
PER_NIGHT = "price_quote_price_per_night"
KEYS = ["id", "host_id", DISTRICT, "room_type", CHECK_IN, CHECK_OUT]


def load_quotes(path):
    columns = [*KEYS, "last_scraped", PER_NIGHT, "source"]
    frame = pd.read_csv(path, usecols=columns, dtype={"id": str, "host_id": str})
    for field in [CHECK_IN, CHECK_OUT, "last_scraped"]:
        frame[field] = pd.to_datetime(frame[field], format="%Y-%m-%d")
    frame["lead_days"] = (frame[CHECK_IN] - frame["last_scraped"]).dt.days
    frame["stay_nights"] = (frame[CHECK_OUT] - frame[CHECK_IN]).dt.days
    valid = (
        frame[KEYS].notna().all(axis=1) & frame["lead_days"].ge(0)
        & frame["stay_nights"].gt(0) & np.isfinite(frame[PER_NIGHT]) & frame[PER_NIGHT].gt(0)
    )
    return frame.loc[valid].copy(), len(frame)


def match_quotes(earlier, later):
    pairs = earlier.merge(later, on=KEYS, suffixes=("_earlier", "_later"), validate="one_to_one")
    pairs = pairs.loc[pairs["lead_days_earlier"].gt(pairs["lead_days_later"])].copy()
    pairs["change_pct"] = 100 * (pairs[f"{PER_NIGHT}_later"] / pairs[f"{PER_NIGHT}_earlier"] - 1)
    pairs["no_previous_scrape_flag"] = (
        ~pairs["source_earlier"].eq("previous scrape") & ~pairs["source_later"].eq("previous scrape")
    )
    return pairs


def summarize_pairs(frame, stay_scope):
    summary = []
    for scope, sample in [("All pairs", frame), ("Excluding previous scrape", frame[frame["no_previous_scrape_flag"]])]:
        for room, group in [("All types", sample), *sample.groupby("room_type")]:
            for district, pairs in [("Hong Kong", group), *group.groupby(DISTRICT)]:
                change = pairs["change_pct"]
                host_medians = pairs.groupby("host_id")["change_pct"].median()
                summary.append({
                    "stay_scope": stay_scope, "sample": scope, "room_type": room, "district": district,
                    "quote_pairs": len(pairs), "host_accounts": len(host_medians),
                    "earlier_lead_days_median": pairs["lead_days_earlier"].median(),
                    "later_lead_days_median": pairs["lead_days_later"].median(),
                    "later_change_pct_median": change.median(),
                    "later_change_pct_q25": change.quantile(.25),
                    "later_change_pct_q75": change.quantile(.75),
                    "equal_host_later_change_pct_median": host_medians.median(),
                    "later_cheaper_pct": 100 * change.lt(0).mean(),
                    "same_price_pct": 100 * change.eq(0).mean(),
                    "later_more_expensive_pct": 100 * change.gt(0).mean(),
                    "later_lead_0_to_14_days": pairs["lead_days_later"].le(14).sum(),
                })
    return pd.DataFrame(summary)


def local_price_profiles(quotes):
    private = quotes.loc[quotes["room_type"].eq("Private room") & quotes["lead_days"].between(0, 7)].copy()
    private["stay_band"] = pd.cut(private["stay_nights"], [0, 7, 27, 31, np.inf],
                                 labels=["1–7 nights", "8–27 nights", "28–31 nights", "32+ nights"])
    profiles = private.groupby(["stay_band", DISTRICT], observed=True).agg(
        quotes=("id", "size"), host_accounts=("host_id", "nunique"),
        median_hkd_per_night=(PER_NIGHT, "median"),
    )
    return profiles.reset_index().rename(columns={DISTRICT: "district"})


def audit_price_coverage(snapshots):
    rows = []
    for date in sorted(set(snapshots)):
        path = ROOT / f"data/hong-kong-{date}-listings.csv.gz"
        frame = pd.read_csv(path, usecols=lambda name: name in {"price", CHECK_IN, CHECK_OUT, PER_NIGHT})
        nightly_price = pd.to_numeric(frame["price"].astype("string").str.replace(r"[$,]", "", regex=True),
                                      errors="coerce")
        dated_fields = {CHECK_IN, CHECK_OUT, PER_NIGHT}.issubset(frame.columns)
        calendar = ROOT / f"data/hong-kong-{date}-calendar.csv.gz"
        calendar_has_price = None
        if calendar.is_file():
            with gzip.open(calendar, "rt", encoding="utf-8-sig") as stream:
                columns = next(csv.reader(stream))
            calendar_has_price = bool({"price", "adjusted_price"}.intersection(columns))
        rows.append({
            "snapshot": date, "listing_rows": len(frame),
            "positive_listing_prices": int((np.isfinite(nightly_price) & nightly_price.gt(0)).sum()),
            "dated_quote_columns_present": dated_fields,
            "valid_dated_quotes": len(load_quotes(path)[0]) if dated_fields else 0,
            "calendar_has_price": calendar_has_price,
            "listing_download": (
                f"https://data.insideairbnb.com/china/hk/hong-kong/{date}/data/listings.csv.gz"
            ),
        })
    return pd.DataFrame(rows)


def main(output, audit_snapshots=SNAPSHOTS):
    quotes, profiles, inputs = [], [], {}
    for date in SNAPSHOTS:
        path = ROOT / f"data/hong-kong-{date}-listings.csv.gz"
        frame, count = load_quotes(path)
        quotes.append(frame)
        profiles.append(local_price_profiles(frame).assign(snapshot=date))
        inputs[date] = {"listing_rows": count, "valid_quotes": len(frame),
                        "listings_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        calendar = ROOT / f"data/hong-kong-{date}-calendar.csv.gz"
        if calendar.exists():
            with gzip.open(calendar, "rt", encoding="utf-8-sig") as stream:
                inputs[date]["calendar_columns"] = next(csv.reader(stream))
    pairs = match_quotes(*quotes)
    longer_stays = pairs.loc[pairs["stay_nights_earlier"].between(28, 31)]
    pair_summary = pd.concat([
        summarize_pairs(pairs, "All lengths"),
        summarize_pairs(longer_stays, "28–31 nights"),
    ], ignore_index=True)
    output.mkdir(parents=True, exist_ok=True)
    for filename, frame in [
        ("snapshot_price_coverage.csv", audit_price_coverage(audit_snapshots)),
        ("matched_quote_timing.csv", pair_summary),
        ("district_price_snapshots.csv", pd.concat(profiles, ignore_index=True)),
    ]:
        frame.to_csv(output / filename, index=False, float_format="%.3f")
    (output / "run.json").write_text(json.dumps({"snapshots": inputs, "quote_pair_keys": KEYS,
                                                "profile_lead_days": [0, 7]}, indent=2) + "\n")
    print(f"Matched {len(pairs)} exact-date quote pairs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--audit-snapshots", nargs="+", default=SNAPSHOTS, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    main(args.output, args.audit_snapshots)
