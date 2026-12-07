"""Compare the same Hong Kong private rooms over multiple calendar releases."""

import argparse
import csv
from datetime import date, timedelta
from pathlib import Path
from statistics import median

from calendar_availability import CHECK_INS, ROOT, classify_window, load_calendar, load_listings


PRIMARY = ("2025-12-27", "2026-06-27", "2026-09-20")
ALL_RELEASES = (PRIMARY[0], "2026-03-29", *PRIMARY[1:])


def stable_listings(releases, listings):
    candidates = [
        {key for key, listing in listings[release].items()
         if listing.fits_search and not listing.previous_scrape}
        for release in releases
    ]
    return set.intersection(*candidates)


def summarize_cohort(releases, listings, calendars, check_ins, nights, guests):
    candidates = stable_listings(releases, listings)
    rows = []
    for check_in in check_ins:
        days = [check_in + timedelta(days=offset) for offset in range(nights)]
        observed = {}
        for key in candidates:
            states = [classify_window(listings[release][key], calendars[release].get(key, {}), days,
                                      exclude_previous=True) for release in releases]
            if None not in states:
                observed[key] = states
        for index, release in enumerate(releases):
            matching = [key for key, states in observed.items() if states[index]]
            lead_times = [(check_in - listings[release][key].scraped_on).days for key in observed]
            rows.append({
                "cohort_releases": ";".join(releases), "snapshot": release,
                "check_in": check_in.isoformat(),
                "check_out": (check_in + timedelta(days=nights)).isoformat(),
                "nights": nights, "guests": guests, "cohort_listings": len(observed),
                "median_days_before_check_in": median(lead_times) if lead_times else None,
                "min_days_before_check_in": min(lead_times) if lead_times else None,
                "max_days_before_check_in": max(lead_times) if lead_times else None,
                "matching_listings": len(matching),
                "matching_share_pct": round(100 * len(matching) / len(observed), 2) if observed else None,
                "matching_hosts": len({listings[release][key].host for key in matching} - {""}),
            })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--check-in", nargs="+", type=date.fromisoformat, default=CHECK_INS)
    parser.add_argument("--nights", type=int, default=29)
    parser.add_argument("--guests", type=int, default=1)
    args = parser.parse_args()
    if args.nights < 1 or args.guests < 1:
        parser.error("Specify positive values for nights and guests.")
    check_ins = sorted(set(args.check_in))
    listings = {s: load_listings(ROOT / f"data/hong-kong-{s}-listings.csv.gz", args.guests)
                for s in ALL_RELEASES}
    # The four-release cohort is a subset of the three-release cohort.
    ids = stable_listings(PRIMARY, listings)
    last_night = check_ins[-1] + timedelta(days=args.nights - 1)
    calendars = {s: load_calendar(ROOT / f"data/hong-kong-{s}-calendar.csv.gz", ids,
                                 check_ins[0], last_night) for s in ALL_RELEASES}
    rows = [row for releases in (PRIMARY, ALL_RELEASES)
            for row in summarize_cohort(releases, listings, calendars, check_ins, args.nights, args.guests)]
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "availability_history.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
