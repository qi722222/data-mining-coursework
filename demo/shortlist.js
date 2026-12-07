"use strict";

const StayShortlist = (() => {
  function quantile(sorted, proportion) {
    if (sorted.length === 0) return null;
    const index = (sorted.length - 1) * proportion;
    const lower = Math.floor(index);
    const upper = Math.ceil(index);
    return sorted[lower] + (sorted[upper] - sorted[lower]) * (index - lower);
  }

  function summarize(records, districts, filters) {
    const groups = districts.map(() => ({prices: [], hosts: new Map()}));
    const accounts = new Set();
    let listings = 0;
    for (const [district, host, room, minimum, maximum, capacity, price, amenities] of records) {
      if (filters.nights < minimum || filters.nights > maximum || capacity < filters.guests ||
          price > filters.budget || (filters.room >= 0 && room !== filters.room) ||
          (amenities & filters.amenities) !== filters.amenities) continue;
      const group = groups[district];
      group.prices.push(price);
      group.hosts.set(host, (group.hosts.get(host) ?? 0) + 1);
      accounts.add(host);
      listings++;
    }

    return {
      listings,
      accounts: accounts.size,
      districts: districts.map(({name}, index) => {
        const {prices, hosts} = groups[index];
        prices.sort((a, b) => a - b);
        return {
          index, name, listings: prices.length, accounts: hosts.size,
          median: quantile(prices, .5), q25: quantile(prices, .25), q75: quantile(prices, .75),
          largestAccountShare: prices.length ? Math.max(...hosts.values()) / prices.length : null,
        };
      }),
    };
  }

  function rankDistricts(rows, metric) {
    const tiebreak = metric === "listings" ? "accounts" : "listings";
    return [...rows].sort((a, b) =>
      b[metric] - a[metric] || b[tiebreak] - a[tiebreak] || a.name.localeCompare(b.name)
    );
  }

  return {summarize, rankDistricts};
})();
globalThis.StayShortlist = StayShortlist;
