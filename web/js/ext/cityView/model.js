// City View data model: everything the city screen and its map layer show, derived from cities.json,
// nation.json, states.json, lenses.json, world.json and resources.json. Pure functions over app.data / app.w (no DOM).

// The Census of India's main-worker categories: what a worker is, in the census's own words. Each carries the
// colour (the medallion behind its icon) and the icon id (icons.js i-<key>).
export const WORKER = {
  cultivators: { short: "Cultivators", color: "#6c9a3a", icon: "i-agriculture", note: "work on their own land" },
  agricultural_labourers: { short: "Agricultural labourers", color: "#4f7a2a", icon: "i-agriculture", note: "work on other people's land" },
  household_workers: { short: "Household workers", color: "#8a5bc4", icon: "i-other", note: "work for a private household" },
  other_workers: { short: "Other workers", color: "#9a5a22", icon: "i-manufacturing", note: "industry, trade, transport and services" },
};
export const industryIcon = (k) => `i-${k === "public_admin" ? "public_admin" : k}`;

// Land-use groups shown as a hex's "tile yield" (world.json pct keys → group). Cover ids give the map colour.
export const LAND = [
  { key: "built", label: "Built-up", icon: "l-developed", cover: 9, keys: ["developed"] },
  { key: "farm", label: "Farmland", icon: "l-farmland", cover: 7, keys: ["crop", "pasture"] },
  { key: "forest", label: "Forest", icon: "l-forest", cover: 3, keys: ["forest"] },
  { key: "open", label: "Open land", icon: null, cover: 4, keys: ["grass", "shrub", "wetland"] },
];

const sum = (o) => Object.values(o || {}).reduce((a, v) => a + (Number.isFinite(v) ? v : 0), 0);
const HEX_AREA = (R) => (3 * Math.sqrt(3) / 2) * R * R; // km² of one hex

/**
 * The city's workers, by the census's own main-worker categories, with each category's share of the city's
 * workers. A city the census did not publish workers for has no rows at all (never zeros).
 */
export function workerRows(city) {
  const jobs = city?.jobs || city?.workers || null;
  const total = city?.employed ?? (jobs ? sum(jobs) : 0);
  if (!jobs || !total) return [];
  return Object.entries(jobs)
    .filter(([, v]) => Number.isFinite(v) && v > 0)
    .map(([key, count]) => ({
      key, count, share: count / total,
      label: WORKER[key]?.note || key, short: WORKER[key]?.short || key,
      color: WORKER[key]?.color || "#3a4a5e", icon: WORKER[key]?.icon || "i-other",
    }))
    .sort((a, b) => b.count - a.count);
}

/**
 * The state's row for a city (its first state), and what the city shares of it and of the nation.
 * India publishes no city-level output, so the city's share of a state's GDP is null: the city's share of
 * the state's PEOPLE is what the screen shows.
 */
export function shares(city, states, nation) {
  const abbr = (city.states || [])[0] || null;
  const st = states?.find?.((s) => s.abbr === abbr) || null;
  const nPop = nation?.nation?.population ?? null;
  const cPop = city.population ?? null;
  return {
    abbr,
    state: st,
    ofState: st?.population ? cPop / st.population : null,
    ofNation: nPop ? cPop / nPop : null,
    // There is no official output for a city, so it has no share of the state's or the nation's GDP.
    gdpShare: null,
  };
}

/**
 * The nation's NIC-2008 divisions as rows: the share of usually working persons in each (PLFS). PLFS publishes
 * the distribution as percentages, so the share is turned back into a fraction for the formatters.
 */
export function nationDivisions(nation) {
  const industries = nation?.industries || {};
  const jobs = nation?.nation?.jobs || {};
  return Object.entries(industries)
    .map(([code, label]) => ({ code, label, share: jobs[code] != null ? jobs[code] / 100 : null }))
    .filter((d) => Number.isFinite(d.share));
}

function landOf(w, cell) {
  if (!w.pct) return null;
  let best = null, tot = 0;
  for (const g of LAND) {
    const v = g.keys.reduce((a, k) => a + (w.pct[k]?.[cell] || 0), 0);
    tot += v;
    if (!best || v > best.share) best = { ...g, share: v };
  }
  if (!best || tot <= 0) return null;
  return { ...best, share: best.share / 100 };
}

/**
 * Everything the City View shows for one city.
 * Per footprint hex: estimated residents (lens "density" value × hex area: an estimate, not a count) and the
 * dominant land-use group with its share of the hex's land.
 */
export function buildModel(app, city) {
  const { w } = app;
  const { nation, cities, resources, lenses } = app.data;
  const grid = w.grid;
  const N = cities.length;
  const owner = w.raw.owner;
  const stateIdx = city.cell != null ? owner[city.cell] : -1;
  const stateRGB = w.stateColor[stateIdx] || [201, 164, 92];

  const footprint = (Array.isArray(city.footprint) && city.footprint.length ? city.footprint : [city.cell])
    .filter((c) => c != null && c >= 0);
  const mask = new Set(footprint);

  // Resource sites of the metro (resources.json items tagged with this mr), biggest first per type.
  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((t) => [t.id, t]));
  const sites = [];
  items.forEach((it, index) => {
    if (it.mr === city.id) sites.push({ item: it, index, type: typeById.get(it.type) || null });
  });
  const catRank = { energy: 0, mineral: 1, agri: 2 };
  sites.sort((a, b) => (catRank[a.type?.category] ?? 3) - (catRank[b.type?.category] ?? 3)
    || (b.item.value ?? 0) - (a.item.value ?? 0));
  const siteCells = new Map(); // cell -> [site]
  for (const s of sites) {
    if (s.item.cell == null) continue;
    if (!siteCells.has(s.item.cell)) siteCells.set(s.item.cell, []);
    siteCells.get(s.item.cell).push(s);
  }

  // Per-hex tile yields.
  const density = lenses?.lenses?.find((l) => l.id === "density");
  const area = HEX_AREA(grid.R);
  const tiles = footprint.map((cell) => {
    const d = density?.values?.[cell];
    return {
      cell, x: grid.cx(cell), y: grid.cy(cell),
      residents: Number.isFinite(d) ? d * area : null,
      land: landOf(w, cell),
      isCity: cell === city.cell,
    };
  });

  // The city's people: the census's workers, its share of the state and of the nation, and the divisions the
  // nation works in. There is no city-level output: India publishes none.
  const workers = workerRows(city);
  const share = shares(city, app.data.states, nation);
  const divisions = nationDivisions(nation);

  // Bounding box of the footprint (km).
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const c of footprint) {
    const x = grid.cx(c), y = grid.cy(c);
    x0 = Math.min(x0, x - grid.R); x1 = Math.max(x1, x + grid.R);
    y0 = Math.min(y0, y - grid.R); y1 = Math.max(y1, y + grid.R);
  }

  const peers = (city.peers || []).map((id) => app.cityById.get(id)).filter(Boolean);
  const states = (city.states || []).map((abbr) => {
    const i = w.raw.states.findIndex((s) => s.abbr === abbr);
    return { abbr, index: i, name: i >= 0 ? (app.data.states?.[i]?.name || w.raw.states[i].name) : abbr };
  });
  const residentsSum = tiles.reduce((a, t) => a + (t.residents || 0), 0);

  return {
    city, N, nation, stateIdx, hexArea: area, stateRGB, states, footprint, mask, tiles, residentsSum,
    sites, siteCells, workers, share, divisions, free: [],
    bbox: Number.isFinite(x0) ? { x0, y0, x1, y1 } : null,
    peers,
  };
}

/** Population series [{year, value}] from pop_series (null years dropped). */
export function popSeries(city) {
  const s = city.pop_series;
  if (!s || typeof s !== "object") return [];
  return Object.entries(s)
    .filter(([, v]) => Number.isFinite(v))
    .map(([y, v]) => ({ year: +y, value: v }))
    .sort((a, b) => a.year - b.year);
}

/** How many cities have a non-null rank for this key (the "of N"). */
export function rankCount(cities, key) {
  let n = 0;
  for (const c of cities) if (c.ranks?.[key] != null) n++;
  return n;
}

/** A resource value with its unit, short ("3.9 GW", "878 workers"). */
export function resourceValue(item, type, compact) {
  const v = item.value;
  if (!Number.isFinite(v)) return "";
  const u = type?.unit || "";
  if (u === "MW") return v >= 1000 ? `${(v / 1000).toFixed(v >= 10000 ? 0 : 1)} GW` : `${Math.round(v)} MW`;
  if (u === "employees") return `${compact(v)} workers`;
  if (/tons/.test(u)) return `${compact(v)} t/yr`;
  if (/km²/.test(u)) return `${compact(v)} km² play`;
  return `${compact(v)} ${u}`.trim();
}
