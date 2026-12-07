"""Track Hong Kong private rooms for identical stays across Inside Airbnb snapshots."""

import argparse
import csv
import gzip
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ("2026-06-27", "2026-09-20")
CHECK_INS = tuple(date(2026, 10, day) for day in (1, 8, 15, 22))
FRESH = "Exclude previous scrape"
ALL = "Include previous scrape"


@dataclass(frozen=True)
class Listing:
    district: str
    host: str
    fits_search: bool
    previous_scrape: bool
    scraped_on: date


def load_listings(path, guests):
    with gzip.open(path, "rt", newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    listings = {
        row["id"]: Listing(
            row["neighbourhood_cleansed"] or "Unknown district",
            row["host_id"],
            row["room_type"] == "Private room" and int(row["accommodates"] or 0) >= guests,
            row["source"] == "previous scrape",
            date.fromisoformat(row["last_scraped"]),
        )
        for row in rows
    }
    if len(listings) != len(rows) or "" in listings:
        raise ValueError(f"Listing IDs must be present and unique in {path}.")
    return listings


def load_calendar(path, listing_ids, start, end):
    calendars = defaultdict(dict)
    start, end = start.isoformat(), end.isoformat()
    with gzip.open(path, "rt", newline="", encoding="utf-8-sig") as stream:
        rows = csv.DictReader(stream)
        for row in rows:
            key, day = row["listing_id"], row["date"]
            if key not in listing_ids or not start <= day <= end:
                continue
            if row["available"] not in ("t", "f"):
                continue
            day = date.fromisoformat(day)
            values = (row["available"] == "t", int(row["minimum_nights"] or 0),
                      int(row["maximum_nights"] or 0))
            if day in calendars[key] and calendars[key][day] != values:
                raise ValueError(f"Conflicting calendar rows in {path}: {key} on {day}")
            calendars[key][day] = values
    return calendars


def classify_window(listing, calendar, days, exclude_previous):
    """Return True for calendar matches, False for observed mismatches, and None for unknowns."""
    if listing is None or (exclude_previous and listing.previous_scrape):
        return None
    if days[0] < listing.scraped_on:
        return None
    if not listing.fits_search:
        return False
    nights = [calendar.get(day) for day in days]
    arrival = nights[0]
    if None in nights or not arrival[1] or not arrival[2]:
        return None
    return all(night[0] for night in nights) and arrival[1] <= len(days) <= arrival[2]


def summarize(ids, first, second, early_listings, late_listings):
    early_matches = {key for key in ids if first.get(key) is True}
    late_matches = {key for key in ids if second.get(key) is True}
    kept = early_matches & late_matches
    lost = early_matches - kept
    gained = late_matches - kept
    count_lost = sum(second.get(key) is False for key in lost)
    count_gained = sum(first.get(key) is False for key in gained)
    early_hosts = {early_listings[key].host for key in early_matches} - {""}
    late_hosts = {late_listings[key].host for key in late_matches} - {""}
    return {
        "early_listings": len(early_matches),
        "late_listings": len(late_matches),
        "retained_listings": len(kept),
        "lost_eligible": count_lost,
        "unobserved_late": len(lost) - count_lost,
        "gained_eligible": count_gained,
        "unobserved_early": len(gained) - count_gained,
        "early_hosts": len(early_hosts),
        "late_hosts": len(late_hosts),
        "retained_hosts": len(early_hosts & late_hosts),
    }


def compare(snapshots, check_ins, nights, guests):
    listing_sets = [load_listings(ROOT / f"data/hong-kong-{day}-listings.csv.gz", guests)
                    for day in snapshots]
    relevant = {key for listings in listing_sets for key, entry in listings.items() if entry.fits_search}
    end = max(check_ins) + timedelta(days=nights - 1)
    calendars = [load_calendar(ROOT / f"data/hong-kong-{day}-calendar.csv.gz", relevant,
                               min(check_ins), end) for day in snapshots]
    early, late = listing_sets
    # Use a fixed district per listing so a boundary correction is not treated as market turnover.
    districts = defaultdict(set)
    for key in relevant:
        districts[(late.get(key) or early[key]).district].add(key)
    observed_dates = [sorted({row.scraped_on.isoformat() for row in listings.values()
                              if row.fits_search and not row.previous_scrape})
                      for listings in listing_sets]
    rows = []
    for check_in in check_ins:
        days = [check_in + timedelta(days=i) for i in range(nights)]
        for sample in (FRESH, ALL):
            first, second = [
                {key: classify_window(listings.get(key), calendar.get(key, {}), days, sample == FRESH)
                 for key in relevant}
                for listings, calendar in zip(listing_sets, calendars)
            ]
            for district, ids in [("Hong Kong", relevant), *sorted(districts.items())]:
                rows.append({
                    "sample": sample, "check_in": check_in.isoformat(),
                    "check_out": (check_in + timedelta(days=nights)).isoformat(),
                    "district": district, **summarize(ids, first, second, early, late),
                })
    return rows, observed_dates


def draw(rows, output, snapshots, nights, guests):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    ink, slate, first_color, second_color, drop_color = (
        "#142532", "#425768", "#5479A2", "#207878", "#9A4B35",
    )
    focus = next(row for row in rows if row["sample"] == FRESH and row["district"] == "Hong Kong")
    districts = sorted(
        (row for row in rows if row["sample"] == FRESH and row["check_in"] == focus["check_in"]
         and row["district"] != "Hong Kong"),
        key=lambda row: row["early_listings"], reverse=True,
    )[:5]
    early, late = [date.fromisoformat(day).strftime("%B") for day in snapshots]
    check_in, check_out = [date.fromisoformat(focus[key]) for key in ("check_in", "check_out")]
    stay = f"{check_in:%b} {check_in.day} to {check_out:%b} {check_out.day}, {check_in:%Y}"
    guests_label = f"{guests} guest" + ("" if guests == 1 else "s")
    first_only = focus["lost_eligible"] + focus["unobserved_late"]
    second_only = focus["gained_eligible"] + focus["unobserved_early"]

    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": ink,
                         "axes.labelcolor": slate, "xtick.color": slate, "ytick.color": ink})
    fig = plt.figure(figsize=(10.65, 7.3))
    fig.text(.06, .928, "How many rooms were still an option?", fontsize=25, fontweight="bold")
    fig.text(.06, .884, f"{stay}  |  {nights} nights  |  {guests_label}  |  Hong Kong private rooms",
             fontsize=11, color=slate)

    flow = fig.add_axes([.06, .48, .88, .33])
    flow.set_axis_off()
    flow.text(0, .98, "Same stay, checked twice", fontsize=15, fontweight="bold")
    for x, key, label in (
        (.12, "early_listings", f"Matched in {early}"),
        (.50, "retained_listings", "Matched both times"),
        (.88, "late_listings", f"Matched in {late}"),
    ):
        flow.text(x, .69, label, ha="center", fontsize=11, color=slate)
        flow.text(x, .49, f"{focus[key]:,}", ha="center", fontsize=28, fontweight="bold")
    for x, change, color in ((.31, f"−{first_only:,}", drop_color), (.69, f"+{second_only:,}", second_color)):
        flow.annotate("", xy=(x+.068, .53), xytext=(x-.068, .53),
                      arrowprops={"arrowstyle": "->", "color": color, "lw": 1.4})
        flow.text(x, .60, change, ha="center", fontsize=13, color=color, fontweight="bold")
    flow.text(.02, .31, f"{first_only:,} from {early} missing from the {late} list",
              fontsize=10.5, fontweight="bold", color=drop_color)
    flow.text(.02, .15, f"{focus['lost_eligible']:,} no longer met the criteria in {late}\n"
                        f"{focus['unobserved_late']:,} had no usable {late} record",
              fontsize=10.5, va="center", linespacing=1.5)
    flow.text(.53, .31, f"Of the {second_only:,} added to the {late} list",
              fontsize=10.5, fontweight="bold", color=second_color)
    flow.text(.53, .15, f"{focus['gained_eligible']:,} met the criteria in {late} only\n"
                        f"{focus['unobserved_early']:,} had no usable {early} record",
              fontsize=10.5, va="center", linespacing=1.5)

    fig.text(.06, .416, "How many host accounts were there to choose from?",
             fontsize=15, fontweight="bold")
    fig.text(.06, .385, f"Each account with a matching room counts once per district. "
                        f"Shown are the five districts with the most {early} matches.", fontsize=10, color=slate)
    hosts = fig.add_axes([.245, .114, .675, .245])
    for y, row in enumerate(districts):
        for offset, label, key, color in (
            (-.15, early[:3], "early_hosts", first_color), (.15, late[:3], "late_hosts", second_color),
        ):
            count = row[key]
            hosts.barh(y + offset, count, height=.24, color=color)
            hosts.annotate(f"{label} {count:,}", (count, y + offset), xytext=(5, 0),
                           textcoords="offset points", va="center", fontsize=9)
    hosts.set_yticks(range(len(districts)), [row["district"] for row in districts])
    hosts.invert_yaxis()
    largest_host_count = max((max(row["early_hosts"], row["late_hosts"]) for row in districts), default=0)
    hosts.set_xlim(0, max(1, largest_host_count) * 1.2)
    hosts.xaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
    hosts.set_xlabel("Host accounts")
    hosts.spines[["top", "right", "left"]].set_visible(False)
    hosts.spines["bottom"].set_color("#CFDBDE")
    hosts.tick_params(length=0)
    hosts.xaxis.grid(True, color="#E7EDF0")
    hosts.set_axisbelow(True)
    fig.text(.06, .028, "Source: Inside Airbnb. Calendar matches are approximate. "
                         "Rows tagged ‘previous scrape’ excluded.", fontsize=8.5, color=slate)
    fig.savefig(output, dpi=180, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--snapshots", nargs=2, metavar=("EARLY", "LATE"), default=SNAPSHOTS)
    parser.add_argument("--check-in", nargs="+", type=date.fromisoformat, default=CHECK_INS)
    parser.add_argument("--nights", type=int, default=29)
    parser.add_argument("--guests", type=int, default=1)
    args = parser.parse_args()
    if args.nights < 1 or args.guests < 1 or args.snapshots[0] >= args.snapshots[1]:
        parser.error("Specify positive nights and guests and two snapshots in chronological order.")
    check_ins = sorted(set(args.check_in))
    rows, observed_dates = compare(args.snapshots, check_ins, args.nights, args.guests)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "availability_by_district.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    metadata = {
        "source": "https://insideairbnb.com/get-the-data/",
        "snapshot_filenames": list(args.snapshots),
        "fresh_listing_scrape_dates": dict(zip(args.snapshots, observed_dates)),
        "check_ins": [day.isoformat() for day in check_ins],
        "nights": args.nights, "guests": args.guests, "room_type": "Private room",
        "district_assignment": "Later snapshot district when present, otherwise earlier snapshot district",
        "availability_rule": "All occupied nights marked available, and check-in-day min/max permit the stay",
        "unobserved": "Missing listing or calendar coverage, pre-scrape stay, or previous-scrape tag in the primary sample",
        "limitations": "Calendar availability does not identify bookings versus host blocks, and does not verify checkout eligibility or price.",
    }
    (args.output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    draw(rows, args.output / "calendar_availability.png", args.snapshots, args.nights, args.guests)
    for row in rows:
        if row["district"] == "Hong Kong" and row["sample"] == FRESH:
            print(row)


if __name__ == "__main__":
    main()
