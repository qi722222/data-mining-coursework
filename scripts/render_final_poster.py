"""Draw the final poster as a print PDF and a native, editable PowerPoint page."""

import argparse
import csv
import gzip
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Mm, Pt
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from render_poster import (
    CHECKS, CLUSTER, FONTS, HEIGHT, INK, LINE, NAVY, RESULTS, RIBBON, ROOT,
    SUBTLE, WHITE, WIDTH, Poster, district_map_geometry, read_csv, tint,
)


UPDATED = ROOT / "experiments/2026-11-23"
TEAL, ORANGE, SOFT_BLUE = "#276E82", "#AA512C", "#C2D6DC"
PALE_TEAL, PALE_ORANGE = "#E9F2F1", "#F9EEE5"


def rgb(color):
    value = tint(color)
    return RGBColor(*(round(channel * 255) for channel in (value.red, value.green, value.blue)))


class EditablePoster(Poster):
    """Send the same drawing calls to PDF and native PowerPoint shapes."""

    def __init__(self, output):
        super().__init__(output)
        self.font_family = "Arial"
        font_dir = Path("/System/Library/Fonts/Supplemental")
        for face in FONTS:
            bold = face != "regular"
            name = "PosterArialBold" if bold else "PosterArial"
            font = font_dir / ("Arial Bold.ttf" if bold else "Arial.ttf")
            if font.is_file():
                pdfmetrics.registerFont(TTFont(name, str(font)))
                FONTS[face] = name
        self.deck = Presentation()
        self.deck.slide_width, self.deck.slide_height = Mm(WIDTH), Mm(HEIGHT)
        self.deck.core_properties.title = "Beyond Room Type"
        self.deck.core_properties.author = "Jiaqi Li and Jialin Chen"
        self.slide = self.deck.slides.add_slide(self.deck.slide_layouts[6])

    def text(self, x, y, value, size, face="regular", ink=INK, align="left"):
        value = str(value)
        super().text(x, y, value, size, face, ink, align)
        width = pdfmetrics.stringWidth(value, FONTS[face], size) + 4
        shift = {"left": 0, "center": width / 2, "right": width}[align]
        shape = self.slide.shapes.add_textbox(Mm(x - shift), Mm(y - 1.02 * size), Mm(width), Mm(size * 1.36))
        shape.name = value[:96]
        frame = shape.text_frame
        frame.margin_top = frame.margin_bottom = frame.margin_left = frame.margin_right = 0
        frame.word_wrap = False
        frame.vertical_anchor = MSO_ANCHOR.TOP
        paragraph = frame.paragraphs[0]
        paragraph.space_after = paragraph.space_before = Pt(0)
        paragraph.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[align]
        run = paragraph.add_run()
        run.text = value
        run.font.name, run.font.size, run.font.bold = self.font_family, Pt(size * mm), face != "regular"
        run.font.color.rgb = rgb(ink)

    def paint(self, shape, fill, stroke=None):
        for effect in shape._element.xpath("./p:style/a:effectRef"):
            effect.set("idx", "0")
        shape.fill.solid()
        shape.fill.fore_color.rgb = rgb(fill)
        if stroke:
            shape.line.color.rgb = rgb(stroke)
            shape.line.width = Pt(0.44 * mm)
        else:
            shape.line.fill.background()

    def rect(self, x, y, width, height, fill, stroke=None, radius=0):
        super().rect(x, y, width, height, fill, stroke, radius)
        style = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
        shape = self.slide.shapes.add_shape(style, Mm(x), Mm(y), Mm(width), Mm(height))
        if radius:
            shape.adjustments[0] = radius / min(width, height)
        self.paint(shape, fill, stroke)

    def line(self, x1, y1, x2, y2, color=LINE, weight=.55):
        super().line(x1, y1, x2, y2, color, weight)
        line = self.slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Mm(x1), Mm(y1), Mm(x2), Mm(y2))
        for effect in line._element.xpath("./p:style/a:effectRef"):
            effect.set("idx", "0")
        line.line.color.rgb, line.line.width = rgb(color), Pt(weight * mm)

    def dot(self, x, y, radius, fill, stroke=None):
        super().dot(x, y, radius, fill, stroke)
        shape = self.slide.shapes.add_shape(MSO_SHAPE.OVAL, Mm(x-radius), Mm(y-radius), Mm(2*radius), Mm(2*radius))
        self.paint(shape, fill, stroke)

    def freeform(self, paths, fill, stroke=None):
        def point(pair):
            return tuple(round(value * 1000) for value in pair)

        builder = self.slide.shapes.build_freeform(*point(paths[0][0]), scale=36)
        for i, points in enumerate(paths):
            if i:
                builder.move_to(*point(points[0]))
            builder.add_line_segments([point(pair) for pair in points[1:]], close=True)
        shape = builder.convert_to_shape()
        self.paint(shape, fill, stroke)
        return shape

    def ribbon(self, x_left, x_right, a, b, height, fill):
        super().ribbon(x_left, x_right, a, b, height, fill)
        middle = (x_left + x_right) / 2
        points = []
        for i in range(25):
            t = i / 24
            u = 1 - t
            x = u**3*x_left + 3*u*u*t*(middle-20) + 3*u*t*t*(middle+20) + t**3*x_right
            y = a + (b-a)*(3*t*t - 2*t**3)
            points.append((x, y))
        band = points + [(x, y+height) for x, y in reversed(points)]
        self.freeform([band], fill).name = "Listing flow ribbon"

    def polygon(self, rings, project, fill):
        super().polygon(rings, project, fill)
        self.freeform([[project(*pair[:2]) for pair in ring] for ring in rings], fill, WHITE).name = "District outline"

    def save(self, pptx):
        self.pdf.showPage()
        self.pdf.save()
        self.deck.save(pptx)


def section(p, x, y, width, label, accent=TEAL):
    p.line(x, y, x + width, y, accent, 0.85)
    p.text(x, y + 13, label, 7.9, "bold", accent)


def quantity(value, unit):
    return f"{value:g} {unit}" + ("" if value == 1 else "s")


def header(p):
    p.rect(0, 0, WIDTH, HEIGHT, WHITE)
    p.rect(0, 0, WIDTH, 9, NAVY)
    p.rect(32, 9, 48, 3.5, TEAL)
    p.text(32, 37, "HKUST (GUANGZHOU)  /  AIAA3111 INTRODUCTION TO DATA MINING", 8.2, "bold", SUBTLE)
    p.text(768, 37, "GROUP 3", 9.0, "bold", TEAL, "right")
    p.text(30, 88, "Beyond Room Type", 49, "heavy", NAVY)
    p.text(32, 113, "How host concentration and minimum stays shape Hong Kong Airbnb", 14.9, "regular")
    p.text(32, 132, "Jiaqi Li  ·  Jialin Chen", 9.1, "bold", SUBTLE)

    section(p, 32, 149, 355, "RESEARCH QUESTION")
    p.para(32, 183, "How does counting each host account once change the patterns we see in Hong Kong Airbnb listings?",
           348, 11.3, 14.6, "bold")
    section(p, 413, 149, 355, "DATA & METHOD")
    p.para(413, 179, "Four Inside Airbnb snapshots. Fit K-Means (k = 3) with room type, capacity, bedrooms, minimum stay and eight amenities. "
           "Compare equal listing weights with equal account weights. Compare prices after clustering.",
           352, 8.8, 11.0, ink=SUBTLE)


def draw_main(p, flows, profiles, weighted, concentration):
    section(p, 32, 225, 736, "CLUSTERING RESULTS")
    p.text(32, 262, "Counting host accounts changes which rooms get split", 20.5, "bold")
    p.text(32, 279, "Same 6,614 September listings and features. Ribbon widths count listings.", 9.3, "regular", SUBTLE)
    p.text(32, 301, "One vote per listing", 11.1, "bold")
    p.text(32, 313, "A host with 100 listings gets 100 votes", 7.7, "regular", SUBTLE)
    p.text(586, 301, "One vote per host account", 11.1, "bold")
    p.text(586, 313, "Those same 100 listings share one vote", 7.7, "regular", SUBTLE)
    target_order = (1, 3, 2)
    totals = {i: sum(flows[i].values()) for i in (1, 2, 3)}
    target_totals = {j: sum(row[j] for row in flows.values()) for j in target_order}
    factor = 112 / sum(totals.values())

    def stack(order, counts):
        y = 323
        starts = {}
        for i in order:
            starts[i] = y
            y += counts[i] * factor + 5
        return starts

    starts = stack((1, 2, 3), totals)
    targets = stack(target_order, target_totals)
    first, second = starts.copy(), targets.copy()
    tags = []
    for i, row in flows.items():
        for j in target_order:
            count = row[j]
            if not count:
                continue
            thickness = count * factor
            p.ribbon(217, 572, first[i], second[j], thickness, RIBBON[i])
            if count >= 750:
                tags.append(((first[i] + second[j] + thickness) / 2 + 2.5, count, CLUSTER[i]))
            first[i] += thickness
            second[j] += thickness
    for y, count, color in tags:
        p.center_tag(395, y, f"{count:,}", color)

    labels = {1: "Entire homes", 2: "Long-stay private rooms", 3: "Short-stay private rooms"}
    for i in (1, 2, 3):
        height = totals[i] * factor
        mid = starts[i] + height / 2
        p.rect(210, starts[i], 7, height, CLUSTER[i])
        p.text(32, mid-2, f"C{i}  {labels[i]}", 9.4, "bold", CLUSTER[i])
        nights = float(profiles[i]["Min. nights (median)"])
        p.text(32, mid+10, f"Median minimum {quantity(nights, 'night')}  ·  {totals[i]:,}", 8.0, "regular", SUBTLE)
    for i, title in ((1, "Smaller entire homes"), (3, "Larger entire homes"), (2, "Private rooms")):
        height = target_totals[i] * factor
        mid = targets[i] + height / 2
        p.rect(572, targets[i], 7, height, NAVY)
        p.text(586, mid-1, title, 9.7, "bold")
        guests = float(weighted[i]["Guests (median)"])
        detail = (f"Median capacity {guests:g} guests  ·  {target_totals[i]:,}" if i != 2
                  else f"{target_totals[i]:,} listings in one cluster")
        p.text(586, mid+10, detail, 8.0, "regular", SUBTLE)
    before = float(concentration["share_of_listing_weight_pct"])
    after = float(concentration["share_of_account_weight_pct"])
    top_ten = float(concentration["top_10_share_of_cluster_pct"])
    p.rect(32, 456, 736, 26, PALE_TEAL)
    p.text(41, 472, f"{before:.1f}% → {after:.1f}%", 12.6, "bold", TEAL)
    p.text(152, 472, f"C2’s share of total weight falls when hosts count equally. Ten accounts supply {top_ten:.0f}% of C2.",
           8.7, "bold")


def draw_replication(p, snapshot_profiles, march_total, march_max, ablation):
    x = 413
    section(p, x, 500, 355, "ROBUSTNESS")
    p.text(x, 533, "The shift recurs in 3 of 4 snapshots", 14.4, "bold")
    date_labels = {"2025-12-27": "Dec 2025", "2026-06-27": "Jun 2026", "2026-09-20": "Sep 2026"}
    for dx, (release, label) in zip((0, 117, 234), date_labels.items()):
        sample = snapshot_profiles[release]
        listings = sum(int(row["listings"]) for row in sample if row["weighting"] == "By listing")
        p.text(x+dx, 552, label, 9.4, "bold", TEAL)
        p.text(x+dx, 565, f"{listings:,} listings", 8.4, "regular", SUBTLE)
    p.para(x, 583, f"March 2026 was the exception. Both weights split entire homes. Among "
           f"{march_total:,} private rooms, the highest minimum stay was {march_max} nights.",
           351, 8.8, 11.0, ink=SUBTLE)
    counts = [int(i) for i in ablation["private_rooms_by_cluster"].split("/")]
    p.para(x, 622, f"Without minimum stay, {max(counts):,} of {sum(counts):,} private rooms fall into one listing-weighted cluster in September.",
           355, 8.8, 11.0, "bold")


def draw_profile(p, profiles, private):
    section(p, 32, 500, 355, "CLUSTER PROFILES")
    p.text(32, 533, "Two groups of private rooms", 14.4, "bold")
    p.rect(32, 543, 355, 15, PALE_TEAL)
    for x, label in ((212, "Min. stay"), (288, "Capacity"), (359, "Kitchen")):
        p.text(x, 554, label, 8.0, "bold", SUBTLE, "center")
    for i in (1, 2, 3):
        y = 556+i*13.6
        row = profiles[i]
        p.dot(36, y-2.8, 2.2, CLUSTER[i])
        p.text(43, y, f"C{i}  " + ("Entire homes" if i == 1 else "Private rooms"), 8.7, "bold", CLUSTER[i])
        p.text(212, y, quantity(float(row['Min. nights (median)']), 'night'), 8.7, "regular", INK, "center")
        p.text(288, y, quantity(float(row['Guests (median)']), 'guest'), 8.7, "regular", INK, "center")
        p.text(359, y, f"{float(row['Kitchen (%)']):.0f}%", 8.7, "regular", INK, "center")
    p.text(32, 611, "Stay and capacity are medians. Labels show the dominant room type.", 7.5, "regular", SUBTLE)
    p.text(32, 626, "Median nightly price within private rooms", 8.8, "bold")
    for i, x in ((2, 32), (3, 212)):
        item = private[i]
        p.text(x, 643, f"C{i}  HK${float(item['median_hkd']):,.0f}", 11.9, "bold", CLUSTER[i])
        p.text(x, 655, f"{int(item['priced']):,} of {int(item['listings']):,} priced", 7.9, "regular", SUBTLE)


def draw_threshold(p, scenarios):
    section(p, 32, 675, 438, "APPLICATION  /  STAY LENGTH", ORANGE)
    p.text(32, 708, "About 10× as many listings match at 29 nights", 15.4, "bold")
    p.text(32, 723, "1 guest  ·  Private room with kitchen  ·  Up to HK$250 per night", 8.9, "regular", SUBTLE)
    p.text(141, 743, "Matching listings", 8.7, "bold")
    p.text(470, 743, "Host accounts", 8.7, "bold", INK, "right")
    max_listings = max(int(row["listings"]) for row in scenarios.values())
    for j, (date, month) in enumerate((("2026-06-27", "Jun 2026"), ("2026-09-20", "Sep 2026"))):
        top = 753+j*33
        p.text(32, top+7, month, 8.8, "bold")
        for i, (night, fill, color) in enumerate(((28, SOFT_BLUE, SUBTLE), (29, "#E6A37B", ORANGE))):
            y = top+i*13
            item = scenarios[date, night]
            width = int(item["listings"]) * 236 / max_listings
            p.text(132, y+7, f"{night} nights", 8.1, "regular", color, "right")
            p.rect(141, y, width, 9.3, fill)
            p.text(146+width, y+7, f"{int(item['listings']):,}", 9.0, "bold", color)
            p.text(470, y+7, item["accounts"], 9.0, "bold", color, "right")
    p.rect(32, 816, 438, 29, PALE_ORANGE)
    p.text(39, 828, "+8 distinct host accounts in each snapshot", 9.6, "bold", ORANGE)
    p.text(39, 839, "Nine accounts supplied new matches. The jump also occurs at HK$200 and HK$300.",
           7.9, "regular", SUBTLE)


def draw_shortlist_map(p, scenarios):
    x = 494
    section(p, x, 675, 274, "APPLICATION  /  DISTRICT RANKING")
    p.text(x, 707, "The top district depends on what you count", 12.4, "bold")
    p.text(x, 722, "September 2026  ·  29 nights  ·  Same filters", 8.4, "regular", SUBTLE)
    latest = scenarios["2026-09-20", 29]
    most_listings = latest["top3_listings"].split(" | ")[0]
    most_hosts = latest["top3_accounts"].split(" | ")[0]
    shapes, projection = district_map_geometry()
    project = projection(561, 735, 133, 104)
    hues = {most_listings: ORANGE, most_hosts: TEAL}
    for district, polygons in shapes.items():
        for rings in polygons:
            p.polygon(rings, project, hues.get(district, "#DCE5E7"))
    for y, category, district, hue in ((752, "Most matching listings", most_listings, ORANGE),
                                       (790, "Most host accounts", most_hosts, TEAL)):
        p.dot(638, y-2.9, 2.6, hue)
        p.text(645, y, category, 8.1, "bold", SUBTLE)
        p.text(645, y+14, district, 11.1, "bold", hue)
    p.text(x, 843, "In the demo, change stay length and switch the ranking.", 8.1, "regular", SUBTLE)


def draw_calendar(p, history):
    section(p, 32, 865, 736, "BOOKING CALENDAR")
    p.text(32, 898, "The same stay, checked closer to arrival", 14.0, "bold")
    size = int(history[0]["cohort_listings"])
    p.text(32, 915, f"Oct 1–30, 2026  ·  1 guest  ·  Same {size:,} private rooms", 9.1, "regular", INK)
    p.para(32, 933, "Calendar and stay-length filters only. Matches approximate bookability at each observation.",
           344, 8.3, 10.8, ink=SUBTLE)
    p.text(425, 892, "Rooms that meet calendar and stay-length filters", 8.5, "bold")
    left, right, bottom, top = 427, 733, 938, 902
    for count in (0, 800, 1600):
        y = bottom - count / 1600 * (bottom-top)
        p.line(left, y, right, y, LINE)
        p.text(left-6, y+2.4, f"{count:,}", 6.9, "regular", SUBTLE, "right")
    for row in history:
        days = round(float(row["median_days_before_check_in"]))
        count = int(row["matching_listings"])
        x = left + (300-days) / 300 * (right-left)
        y = bottom - count / 1600 * (bottom-top)
        p.line(x, y, x, bottom, "#91B5B6", 1.1)
        p.dot(x, y, 2.9, TEAL, WHITE)
        p.text(x, y-5.5, f"{count:,}", 8.5, "bold", TEAL, "center")
        p.text(x, 950, f"{days} days", 7.6, "bold", INK, "center")
    p.text(579, 961, "Median time before check-in", 7.6, "regular", SUBTLE, "center")


def footer(p):
    p.line(32, 975, 768, 975, NAVY, 0.85)
    p.text(32, 988, "Source  ·  Inside Airbnb, Hong Kong  ·  Dec 2025 and Mar, Jun, Sep 2026  ·  CC BY 4.0",
           7.8, "regular", SUBTLE)
    p.text(768, 988, "insideairbnb.com/get-the-data", 7.8, "regular", SUBTLE, "right")


def load_cluster_results():
    flows = {int(r["cluster"]): {i: int(r[str(i)]) for i in (1, 2, 3)}
             for r in read_csv(CHECKS / "host_weight_transitions.csv")}
    profiles = {int(r["cluster"]): r for r in read_csv(RESULTS / "cluster_profiles_all_k.csv") if r["k"] == "3"}
    weighted = {int(r["cluster"]): r for r in read_csv(CHECKS / "host_weighted_profiles.csv")}
    private = {int(r["cluster"]): r for r in read_csv(CHECKS / "prices_within_room_type.csv") if r["room_type"] == "Private room"}
    concentration = next(r for r in read_csv(UPDATED / "weighting_history/cluster_concentration.csv")
                         if "2026-09-20" in r["source"] and r["listing_cluster"] == "2")
    return flows, profiles, weighted, private, concentration


def load_stay_scenarios():
    return {(r["snapshot"], int(r["nights"])): r for r in read_csv(UPDATED / "scenarios.csv")
            if r["budget_hkd_night"] == "250" and r["nights"] in ("28", "29")}


def save_poster(p, pdf, pptx, preview):
    p.save(pptx)
    if preview:
        import pypdfium2
        with pypdfium2.PdfDocument(pdf) as document:
            page = document[0]
            page.render(scale=1600/page.get_width()).to_pil().save(preview)


def build(pdf, pptx, preview):
    data = read_csv(UPDATED / "weighting_history/cluster_profiles.csv")
    profiles_by_release = {d: [row for row in data if d in row["source"]]
                           for d in ("2025-12-27", "2026-03-29", "2026-06-27", "2026-09-20")}
    for release, rows in profiles_by_release.items():
        shifts = sum(r["dominant_room_type"] == "Private room" for r in rows if r["weighting"] == "By listing") == 2
        assert shifts == (release != "2026-03-29")
        assert sum(r["dominant_room_type"] == "Entire home/apt" for r in rows if r["weighting"] == "By account") == 2
    scenarios = load_stay_scenarios()
    flows, profiles, weighted, private, concentration = load_cluster_results()
    ablation = next(r for r in read_csv(ROOT / "experiments/2026-11-21/stay_ablation_summary.csv")
                    if r["k"] == "3" and r["fit_weighting"] == "listing" and r["features"] == "without_minimum_nights")
    with gzip.open(ROOT / "data/hong-kong-2026-03-29-listings.csv.gz", "rt", newline="") as source:
        march = [int(r["minimum_nights"]) for r in csv.DictReader(source) if r["room_type"] == "Private room"]
    history = [r for r in read_csv(UPDATED / "calendar_availability/availability_history.csv")
               if r["check_in"] == "2026-10-01" and r["cohort_releases"].count(";") == 2]
    assert len(history) == 3 and len({r["cohort_listings"] for r in history}) == 1
    p = EditablePoster(pdf)
    header(p)
    draw_main(p, flows, profiles, weighted, concentration)
    draw_profile(p, profiles, private)
    draw_replication(p, profiles_by_release, len(march), max(march), ablation)
    draw_threshold(p, scenarios)
    draw_shortlist_map(p, scenarios)
    draw_calendar(p, history)
    footer(p)
    save_poster(p, pdf, pptx, preview)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "poster")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    build(*(args.output / f"Group3_Poster_Academic.{kind}" for kind in ("pdf", "pptx", "png")))
