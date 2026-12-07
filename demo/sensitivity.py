"""Compare shortlist rankings over stay length, budget and two Hong Kong snapshots."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from build import AMENITIES, ROOM_TYPES, district_shapes, snapshot

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ("2026-06-27", "2026-09-20")
BUDGETS = (200, 250, 300)
NIGHTS = range(21, 61)


def top_districts(records, names, metric):
    counts = Counter(row[0] for row in records)
    accounts = defaultdict(set)
    for district, host, *_ in records:
        accounts[district].add(host)
    scores = [(names[district], size, len(accounts[district])) for district, size in counts.items()]
    key = (lambda row: (-row[1], -row[2], row[0])) if metric == "listings" else (
        lambda row: (-row[2], -row[1], row[0])
    )
    return " | ".join(row[0] for row in sorted(scores, key=key)[:3])


def compute(pack, date):
    names = [area["name"] for area in pack["districts"]]
    kitchen = 1 << list(AMENITIES).index("Kitchen")
    room = ROOM_TYPES.index("Private room")
    for budget in BUDGETS:
        eligible = [
            row for row in pack["records"]
            if row[2] == room and row[5] >= 1 and row[6] <= budget and row[7] & kitchen
        ]
        for nights in NIGHTS:
            matches = [row for row in eligible if row[3] <= nights <= row[4]]
            hosts = Counter(row[1] for row in matches)
            largest_size = max(hosts.values(), default=0)
            largest = min((host for host, size in hosts.items() if size == largest_size), default=None)
            reduced = [row for row in matches if row[1] != largest]
            entering = [row for row in matches if row[3] == nights]
            entering_hosts = Counter(row[1] for row in entering)
            yield {
                "snapshot": date, "budget_hkd_night": budget, "nights": nights,
                "listings": len(matches), "accounts": len(hosts),
                "entering_at_this_night": len(entering),
                "exiting_after_previous_night": sum(row[4] == nights - 1 for row in eligible),
                "entering_accounts": len(entering_hosts),
                "largest_entering_account_listings": max(entering_hosts.values(), default=0),
                "largest_matching_account_listings": largest_size,
                "accounts_tied_for_largest": sum(size == largest_size for size in hosts.values()),
                "listings_without_largest": len(reduced),
                "accounts_without_largest": len({row[1] for row in reduced}),
                **{f"top3_{metric}{suffix}": top_districts(sample, names, metric)
                   for metric in ("listings", "accounts")
                   for suffix, sample in (("", matches), ("_without_largest", reduced))},
            }


def plot(rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 3, sharex=True, sharey="row", figsize=(12.8, 5.8), layout="constrained")
    palette = {"2026-06-27": ("#506FAD", "June snapshot"), "2026-09-20": ("#AD542F", "September snapshot")}
    for column, budget in enumerate(BUDGETS):
        axes[0, column].set_title(f"HK${budget} / night", loc="left", fontweight="bold")
        for i, metric in enumerate(("listings", "accounts")):
            ax = axes[i, column]
            for date, (color, label) in palette.items():
                selected = [row for row in rows if row["snapshot"] == date and row["budget_hkd_night"] == budget]
                ax.plot([row["nights"] for row in selected], [row[metric] for row in selected],
                        color=color, lw=2, label=label)
            ax.axvspan(28, 29, color="#DDD6C7", alpha=.55, linewidth=0)
            ax.grid(axis="y", alpha=.22)
            ax.spines[["top", "right", "left"]].set_visible(False)
            ax.tick_params(axis="y", length=0)
            if column == 0:
                ax.set_ylabel("Matching listings" if i == 0 else "Distinct host accounts")
            if i == 1:
                ax.set_xlabel("Stay length (nights)")
                ax.set_xticks([21, 28, 35, 45, 60])
    fig.suptitle("More listing matches appear around the 29-night mark", fontweight="bold", fontsize=17, x=.055, ha="left")
    axes[0, 0].legend(loc="lower right", frameon=False, fontsize=8)
    fig.set_facecolor("white")
    fig.savefig(path, dpi=180)
    plt.close(fig)


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    districts = district_shapes(ROOT / "data/hong-kong-2026-09-20-neighbourhoods.geojson")
    rows, sources = [], {}
    for date in SNAPSHOTS:
        path = ROOT / f"data/hong-kong-{date}-listings.csv.gz"
        data = snapshot(path, districts)
        rows.extend(compute(data, date))
        sources[date] = {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "rows": data["rawCount"],
            "filterable_rows": len(data["records"]),
        }
    with (output / "scenarios.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    config = {"snapshots": sources, "nights": list(NIGHTS), "budgets_hkd_night": BUDGETS,
              "guests": 1, "room": "Private room", "required_amenity": "Kitchen",
              "holdout": "Remove all matching rows from one globally largest matching host in each scenario; ties break by input index."}
    (output / "run.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    plot(rows, output / "shortlist_sensitivity.png")
    print(f"Wrote {len(rows)} scenarios across {len(districts)} districts to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "experiments/2026-11-23")
    run(parser.parse_args().output)
