"use strict";

const snapshot = JSON.parse(document.querySelector("#snapshot").textContent);
const {summarize, rankDistricts} = StayShortlist;
const ui = Object.fromEntries([
  "stay-form", "nights", "budget", "guests", "room", "amenities", "input-error", "reset",
  "map-area", "district-map", "map-tooltip", "map-label", "scale-max", "district-detail",
  "total-listings", "total-accounts", "rank-metric", "district-list", "rank-note", "records-note",
].map(id => [id, document.getElementById(id)]));

const state = {sort: "listings", results: null, selected: null, max: 0, hitAreas: []};
const number = new Intl.NumberFormat("en-HK", {maximumFractionDigits: 0});
const hk = value => "HK$" + number.format(value);
const count = value => number.format(value);
const ctx = ui["district-map"].getContext("2d");
const labels = {
  "Islands": [113.96, 22.285, "Islands"],
  "Tuen Mun": [113.981, 22.406, "Tuen Mun"],
  "Yuen Long": [114.031, 22.467, "Yuen Long"],
  "North": [114.211, 22.503, "North"],
  "Tai Po": [114.257, 22.443, "Tai Po"],
  "Sha Tin": [114.196, 22.385, "Sha Tin"],
  "Sai Kung": [114.306, 22.360, "Sai Kung"],
  "Southern": [114.210, 22.218, "Southern"],
};
const longRoomNames = {"Entire home/apt": "Entire home"};
const rings = snapshot.districts.flatMap(area => area.polygons).flat();
const bounds = rings.flat().reduce(
  ([west, east, south, north], [lon, lat]) =>
    [Math.min(west, lon), Math.max(east, lon), Math.min(south, lat), Math.max(north, lat)],
  [Infinity, -Infinity, Infinity, -Infinity]
);

function create(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

snapshot.rooms.forEach((name, i) => {
  const option = create("option", longRoomNames[name] ?? name);
  option.value = i;
  ui.room.append(option);
});

snapshot.amenities.forEach((label, i) => {
  const chip = create("label", undefined, "amenity");
  const checkbox = create("input");
  checkbox.type = "checkbox";
  checkbox.value = 1 << i;
  checkbox.dataset.amenity = label;
  chip.append(checkbox, create("span", label));
  ui.amenities.append(chip);
});

ui["records-note"].textContent =
  `${count(snapshot.records.length)} of ${count(snapshot.rawCount)} records have the fields needed for filtering`;

function filters() {
  return {
    nights: ui.nights.valueAsNumber,
    budget: ui.budget.valueAsNumber,
    guests: ui.guests.valueAsNumber,
    room: Number(ui.room.value),
    amenities: [...ui.amenities.querySelectorAll("input:checked")].reduce((mask, input) => mask | Number(input.value), 0),
  };
}

function refresh(chooseTop = false) {
  if (!ui["stay-form"].checkValidity()) {
    ui["input-error"].hidden = false;
    return;
  }
  ui["input-error"].hidden = true;
  const request = filters();
  document.querySelector("h1").textContent = `Where would you stay for ${count(request.nights)} ${request.nights === 1 ? "night" : "nights"}?`;
  state.results = summarize(snapshot.records, snapshot.districts, request);
  const ranked = rankDistricts(state.results.districts, state.sort);
  state.max = ranked[0][state.sort];
  if (chooseTop || !state.results.districts[state.selected]?.listings) {
    state.selected = ranked[0].listings ? ranked[0].index : null;
  }
  ui["total-listings"].textContent = count(state.results.listings);
  ui["total-accounts"].textContent = count(state.results.accounts);
  ui["map-label"].textContent = state.sort === "listings" ? "Matching listings" : "Distinct host accounts";
  ui["scale-max"].textContent = count(state.max);
  ui["rank-metric"].textContent = state.sort === "listings" ? "Listings" : "Accounts";
  ui["map-tooltip"].hidden = true;
  const withMatches = ranked.filter(row => row.listings);
  ui["rank-note"].textContent = withMatches.length ? `${withMatches.length} of ${ranked.length} districts have matches` : "";
  ui["district-list"].replaceChildren();
  if (chooseTop) ui["district-list"].scrollTop = 0;
  if (withMatches.length === 0) {
    ui["district-list"].append(create("p", "No matching districts. Try raising the budget or removing an amenity.", "empty"));
  }

  for (const row of withMatches) {
    const button = create("button", undefined, "rank-row");
    button.type = "button";
    button.dataset.district = row.index;
    const description = create("span", row.name);
    const secondary = state.sort === "listings"
      ? `${count(row.accounts)} ${row.accounts === 1 ? "account" : "accounts"}`
      : `${count(row.listings)} ${row.listings === 1 ? "listing" : "listings"}`;
    description.append(create("small", secondary));
    button.append(description, create("strong", count(row[state.sort])));
    button.addEventListener("click", () => select(row.index));
    ui["district-list"].append(button);
  }
  select(state.selected);
}

function select(index) {
  state.selected = index;
  for (const row of ui["district-list"].querySelectorAll(".rank-row")) {
    row.setAttribute("aria-pressed", String(Number(row.dataset.district) === index));
  }
  const detail = ui["district-detail"];
  detail.replaceChildren();
  const current = state.results.districts[index];
  if (!current) {
    detail.append(create("h3", "Change a filter to explore districts"),
                  create("p", "District results include listings with a recorded price and stay rules."));
  } else {
    detail.append(create("h3", current.name));
    if (current.listings === 0) {
      detail.append(create("p", "This district has no listings matching the current filters."));
    } else {
      const stats = create("div", undefined, "detail-stats");
      for (const [value, label] of [[count(current.listings), " matching listings"],
                                   [count(current.accounts), " distinct accounts"], [hk(current.median), " median / night"]]) {
        const item = create("span");
        item.append(create("strong", value), label);
        stats.append(item);
      }
      detail.append(stats, create("p", `Middle 50% of asking prices: ${hk(current.q25)}–${hk(current.q75)}/night.`));
      if (current.largestAccountShare >= .10) {
        detail.append(create("p", `Largest account supplies ${count(100 * current.largestAccountShare)}% of these matches.`));
      }
    }
  }
  draw();
}

function shade(value) {
  if (!value || !state.max) return "#e0e8e2";
  const intensity = Math.sqrt(value / state.max);
  const low = [213, 233, 225], high = [18, 114, 109];
  return `rgb(${low.map((channel, i) => Math.round(channel + (high[i]-channel)*intensity)).join(",")})`;
}

function draw() {
  if (!state.results) return;
  const canvas = ui["district-map"];
  const width = canvas.clientWidth, height = canvas.clientHeight, pixelRatio = window.devicePixelRatio || 1;
  if (!width || !height) return;
  canvas.width = Math.round(width * pixelRatio);
  canvas.height = Math.round(height * pixelRatio);
  ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);

  ctx.fillStyle = "#eaf2f3";
  ctx.fillRect(0, 0, width, height);
  ctx.strokeStyle = "#dce8eb";
  ctx.lineWidth = .7;
  ctx.beginPath();
  for (let x = 16; x < width; x += 38) { ctx.moveTo(x, 0); ctx.lineTo(x, height); }
  for (let y = 18; y < height; y += 38) { ctx.moveTo(0, y); ctx.lineTo(width, y); }
  ctx.stroke();

  const [west, east, south, north] = bounds;
  const ratio = Math.cos((south+north)*Math.PI/360);
  const scale = Math.min((width-26)/((east-west)*ratio), (height-26)/(north-south));
  const left = (width - (east-west)*ratio*scale)/2;
  const top = (height - (north-south)*scale)/2;
  const project = (lon, lat) => [left+(lon-west)*ratio*scale, top+(north-lat)*scale];

  state.hitAreas = snapshot.districts.map(({polygons, name}, index) => {
    const outline = new Path2D();
    for (const polygon of polygons) {
      for (const ring of polygon) {
        outline.moveTo(...project(...ring[0]));
        for (const vertex of ring.slice(1)) outline.lineTo(...project(...vertex));
        outline.closePath();
      }
    }
    const row = state.results.districts[index];
    ctx.fillStyle = shade(row[state.sort]);
    ctx.strokeStyle = "#f9fcfa";
    ctx.lineWidth = 1.2;
    ctx.fill(outline, "evenodd");
    ctx.stroke(outline);
    return {outline, index, name};
  });

  const active = state.hitAreas[state.selected];
  if (active) {
    ctx.strokeStyle = "#b95429";
    ctx.lineWidth = 3;
    ctx.lineJoin = "round";
    ctx.stroke(active.outline);
  }

  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.font = `650 ${width < 440 ? 10 : 12}px system-ui`;
  ctx.strokeStyle = "#eaf4f2";
  ctx.fillStyle = "#264d52";
  ctx.lineWidth = 2.8;
  for (const [lon, lat, label] of Object.values(labels)) {
    if (width < 440 && ["Tuen Mun", "Sha Tin", "Tai Po"].includes(label)) continue;
    const [x, y] = project(lon, lat);
    ctx.strokeText(label, x, y);
    ctx.fillText(label, x, y);
  }
}

function areaAt(x, y) {
  ctx.save();
  ctx.resetTransform();
  const region = state.hitAreas.findLast(area => ctx.isPointInPath(area.outline, x, y, "evenodd"));
  ctx.restore();
  return region;
}

ui["district-map"].addEventListener("pointermove", event => {
  const region = areaAt(event.offsetX, event.offsetY);
  const tip = ui["map-tooltip"];
  tip.hidden = !region;
  ui["district-map"].style.cursor = region ? "pointer" : "";
  if (region) {
    const row = state.results.districts[region.index];
    tip.textContent = `${row.name} · ${count(row.listings)} listings · ${count(row.accounts)} accounts`;
    tip.style.left = `${Math.max(4, Math.min(event.offsetX + 10, ui["map-area"].clientWidth - tip.offsetWidth - 4))}px`;
    tip.style.top = `${Math.max(4, event.offsetY - tip.offsetHeight - 9)}px`;
  }
});
ui["district-map"].addEventListener("pointerleave", () => { ui["map-tooltip"].hidden = true; });
ui["district-map"].addEventListener("click", event => {
  const region = areaAt(event.offsetX, event.offsetY);
  if (region) select(region.index);
});
new ResizeObserver(draw).observe(ui["map-area"]);

ui["stay-form"].addEventListener("input", () => refresh());
ui["stay-form"].addEventListener("submit", event => { event.preventDefault(); refresh(); });
const sortButtons = [...document.querySelectorAll("[data-sort]")];
function setSort(metric) {
  state.sort = metric;
  for (const button of sortButtons) button.setAttribute("aria-pressed", String(button.dataset.sort === metric));
}
for (const button of sortButtons) {
  button.addEventListener("click", () => { setSort(button.dataset.sort); refresh(true); });
}

function reset() {
  ui.nights.value = 45;
  ui.budget.value = 250;
  ui.guests.value = 1;
  ui.room.value = snapshot.rooms.indexOf("Private room");
  for (const box of ui.amenities.querySelectorAll("input")) box.checked = box.dataset.amenity === "Kitchen";
  setSort("listings");
  refresh(true);
}
ui.reset.addEventListener("click", reset);
reset();
