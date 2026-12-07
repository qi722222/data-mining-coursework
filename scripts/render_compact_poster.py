"""Render the concise Group 3 poster as a print PDF and editable PowerPoint."""

import argparse
from pathlib import Path

from reportlab.pdfbase import pdfmetrics

from render_final_poster import (
    CLUSTER, FONTS, INK, LINE, NAVY, ORANGE, PALE_ORANGE, PALE_TEAL, RIBBON,
    ROOT, SOFT_BLUE, SUBTLE, TEAL, WHITE, WIDTH, HEIGHT, EditablePoster,
    district_map_geometry, load_cluster_results, load_stay_scenarios, quantity, save_poster,
)


def header(p):
    p.rect(0, 0, WIDTH, HEIGHT, "#F5F2EB")
    p.rect(0, 0, WIDTH, 151, NAVY)
    p.rect(38, 26, 12, 3, "#F3AA79")
    p.text(58, 31, "AIAA3111  /  INTRODUCTION TO DATA MINING", 9.0, "bold", "#D8E8EC")
    p.text(762, 31, "GROUP 3", 10.2, "bold", "#F3AA79", "right")
    p.text(36, 90, "Beyond Room Type", 51, "heavy", WHITE)
    p.text(39, 118, "Who shapes the Hong Kong Airbnb shortlist?", 20.5, "bold", "#D8E8EC")
    p.text(39, 138, "Jiaqi Li  ·  Jialin Chen  /  HKUST (Guangzhou)", 10.1, "regular", "#D8E8EC")
    p.text(39, 177, "What changes when each host account gets one vote?", 17.5, "bold")
    p.text(39, 198, "K-Means (k = 3) uses room type, capacity, bedrooms, minimum stay and eight amenities.",
           11.1, "regular", SUBTLE)


def draw_clustering(p, flows, profiles, weighted, private, concentration):
    p.rect(28, 216, 744, 364, WHITE, LINE, radius=5)
    p.text(47, 253, "Host weights bring private rooms into one group", 23.5, "bold")
    total_listings = sum(sum(row.values()) for row in flows.values())
    p.text(47, 275, f"Same {total_listings:,} September listings. Ribbon widths show the number of listings.",
           11.2, "regular", SUBTLE)
    p.text(47, 306, "One vote per listing", 13.3, "bold")
    p.text(47, 325, "One host’s 100 listings get 100 votes", 10.3, "regular", SUBTLE)
    p.text(567, 306, "One vote per host account", 13.3, "bold")
    p.text(567, 325, "Those 100 listings share one vote", 10.3, "regular", SUBTLE)

    left_labels = {1: "Entire homes", 2: "Long-stay private rooms", 3: "Short-stay private rooms"}
    right_labels = {1: "Smaller entire homes", 3: "Larger entire homes", 2: "Private rooms"}
    left_counts = {i: sum(flows[i].values()) for i in left_labels}
    right_counts = {j: sum(row[j] for row in flows.values()) for j in right_labels}
    scale = 128 / total_listings
    ribbon_left, ribbon_right = 230, 551

    def tops(counts):
        next_y = 342
        positions = {}
        for cluster, count in counts.items():
            positions[cluster] = next_y
            next_y += count * scale + 7
        return positions

    left, right = tops(left_counts), tops(right_counts)
    offsets_left, offsets_right = left.copy(), right.copy()
    tags = []
    for i in left_labels:
        for j in right_labels:
            count = flows[i][j]
            if not count:
                continue
            a, b = offsets_left[i], offsets_right[j]
            height = count * scale
            p.ribbon(ribbon_left, ribbon_right, a, b, height, RIBBON[i])
            offsets_left[i] += height
            offsets_right[j] += height
            if count >= 750:
                tags.append(((a + b + height) / 2, f"{count:,}", CLUSTER[i]))
    for y, label, color in tags:
        x, size = (ribbon_left + ribbon_right) / 2, 9.2
        width = pdfmetrics.stringWidth(label, FONTS["bold"], size) + 9
        p.rect(x-width/2, y-6.5, width, 13, WHITE, radius=2.5)
        p.text(x, y+3.1, label, size, "bold", color, "center")

    for i, label in left_labels.items():
        height = left_counts[i] * scale
        mid = left[i] + height / 2
        p.rect(ribbon_left-7, left[i], 7, height, CLUSTER[i])
        p.text(47, mid-2, f"C{i}  {label}", 11.7, "bold", CLUSTER[i])
        nights = float(profiles[i]["Min. nights (median)"])
        p.text(47, mid+13, f"{quantity(nights, 'night')} minimum (median)", 9.5, "regular", SUBTLE)
    for j, label in right_labels.items():
        height = right_counts[j] * scale
        mid = right[j] + height / 2
        p.rect(ribbon_right, right[j], 7, height, NAVY)
        p.text(567, mid-1, label, 12.3, "bold")
        guests = float(weighted[j]["Guests (median)"])
        detail = f"{guests:g} guests (median capacity)" if j != 2 else f"{right_counts[j]:,} listings in one group"
        p.text(567, mid+13, detail, 9.5, "regular", SUBTLE)

    before = float(concentration["share_of_listing_weight_pct"])
    after = float(concentration["share_of_account_weight_pct"])
    top_ten = float(concentration["top_10_share_of_cluster_pct"])
    p.rect(46, 501, 708, 34, PALE_TEAL, radius=3)
    p.text(57, 524, f"{before:.1f}% → {after:.1f}%", 17.0, "bold", TEAL)
    p.text(225, 522, f"C2’s share of total weight falls. Ten accounts supply {top_ten:.0f}% of C2.",
           10.9, "bold")
    p.text(47, 560, "Median asking price per night for private rooms", 10.9, "regular", SUBTLE)
    for i, x in ((2, 370), (3, 525)):
        price = float(private[i]["median_hkd"])
        p.text(x, 560, f"C{i}  HK${price:,.0f}", 13.5, "bold", CLUSTER[i])


def draw_stay(p, scenarios):
    p.rect(28, 600, 457, 304, WHITE, LINE, radius=5)
    p.text(47, 628, "STAY LENGTH", 10.2, "bold", ORANGE)
    p.text(47, 658, "One more night, ~10× the matches", 20.2, "bold")
    p.text(47, 680, "1 guest  ·  Private room with kitchen  ·  ≤ HK$250/night", 10.2, "regular", SUBTLE)
    p.text(164, 714, "Matching listings", 10.5, "bold")
    p.text(467, 714, "Host accounts", 10.5, "bold", INK, "right")
    max_listings = max(int(r["listings"]) for r in scenarios.values())
    for index, (date, month) in enumerate((("2026-06-27", "June"), ("2026-09-20", "September"))):
        top = 727 + index*62
        p.text(47, top+10, month, 10.4, "bold")
        for offset, nights, fill, ink in ((0, 28, SOFT_BLUE, SUBTLE), (23, 29, "#E7A67D", ORANGE)):
            y = top + offset
            row = scenarios[date, nights]
            width = int(row["listings"]) * 202 / max_listings
            p.text(154, y+10, f"{nights} nights", 8.9, "bold", ink, "right")
            p.rect(164, y, width, 13, fill, radius=2)
            p.text(170+width, y+10, f"{int(row['listings']):,}", 11.3, "bold", ink)
            p.text(466, y+10, row["accounts"], 11.3, "bold", ink, "right")
    p.rect(47, 850, 420, 36, PALE_ORANGE, radius=3)
    increments = {int(scenarios[date, 29]["accounts"]) - int(scenarios[date, 28]["accounts"])
                  for date in ("2026-06-27", "2026-09-20")}
    assert len(increments) == 1
    p.text(58, 873, f"Only +{increments.pop()} distinct host accounts in each snapshot", 11.2, "bold", ORANGE)


def draw_map(p, scenarios):
    p.rect(499, 600, 273, 304, WHITE, LINE, radius=5)
    p.text(517, 628, "DISTRICT RANKING", 10.2, "bold", TEAL)
    p.text(517, 658, "Where should you look?", 19.5, "bold")
    p.text(517, 680, "September  ·  29 nights  ·  Same filters", 10.0, "regular", SUBTLE)
    row = scenarios["2026-09-20", 29]
    listings_district = row["top3_listings"].split(" | ")[0]
    accounts_district = row["top3_accounts"].split(" | ")[0]
    shapes, projection = district_map_geometry()
    project = projection(635, 693, 221, 131)
    colors = {listings_district: ORANGE, accounts_district: TEAL}
    for district, polygons in shapes.items():
        for rings in polygons:
            p.polygon(rings, project, colors.get(district, "#DCE6E8"))
    for y, label, district in ((841, "Most listings", listings_district), (870, "Most host accounts", accounts_district)):
        color = colors[district]
        p.dot(521, y-3.3, 3.0, color)
        p.text(531, y, label, 9.3, "regular", SUBTLE)
        p.text(753, y, district, 11.8, "bold", color, "right")


def footer(p):
    p.rect(0, 924, WIDTH, 76, NAVY)
    p.text(39, 948, "Try it in Hong Kong Stay Finder", 14.5, "bold", WHITE)
    p.text(39, 965, "Change 28 to 29 nights, then switch the map between listings and host accounts.",
           10.4, "regular", "#DBE8EC")
    p.text(39, 985, "Inside Airbnb Hong Kong, June and September 2026  ·  CC BY 4.0",
           8.8, "regular", "#BFD2DC")
    p.text(761, 985, "Matches use listed prices and stay rules.", 8.8, "regular", "#BFD2DC", "right")


def build(pdf, pptx, preview):
    p = EditablePoster(pdf)
    scenarios = load_stay_scenarios()
    header(p)
    draw_clustering(p, *load_cluster_results())
    draw_stay(p, scenarios)
    draw_map(p, scenarios)
    footer(p)
    save_poster(p, pdf, pptx, preview)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "poster")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    build(*(args.output / f"Group3_Poster_Compact.{kind}" for kind in ("pdf", "pptx", "png")))
