// The advisors' data model: three "levels" (states, cities, districts) of rows with typed fields, plus the links
// between rows and the hex map (row → highlight, cell → row). Built once from app.data (districts.json optional).
//
//   level = {id, label, noun, rows: [row], fields: [field], field(key), value(row, key),
//            highlight(rows, opts) → app.state.highlight, rowAtCell(cell) → row | null, focus(row), byKey: Map}
//   row   = {key, name, sub, level, ref, v: {fieldKey: value}}
//   field = {key, label, format, unit, higher_is, source, description, lens?, group, derived?}
//
// India: money is rupees (MoSPI's state domestic product is in ₹ crore), people come from the Census of India 2011,
// and work comes from the census's main-worker categories and PLFS. There is no city-level output, no rent and no
// house value, so those fields do not exist here at all.
import { fin } from "./util.js";
import { frameBox } from "./frame.js";

const DISTRICT_LENS = {
  density: "density", literacy: "literacy", sex_ratio: "sex_ratio", urbanisation: "urbanisation",
  per_capita: "per_capita", poverty: "poverty", health: "health", electricity: "electricity",
  unemployment: "unemployment", faith: "faith", faith_tradition: "faith_tradition", disasters: "disasters",
  landcover: "landcover",
};
// The land-cover shares a state's row carries (the mean over its hexes).
const LAND_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"];
export const LAND_LABEL = {
  forest: "Forest", crop: "Cropland", pasture: "Pasture & hay", grass: "Grassland", shrub: "Scrub & desert", wetland: "Wetland", developed: "Built-up",
};
export const LAND_COLOR = {
  forest: "#3f7a3a", crop: "#d2c457", pasture: "#93b852", grass: "#b9b06a", shrub: "#c9a874", wetland: "#4f9a86", developed: "#9a8f9e",
};
export { LAND_KEYS };

export function buildData(app) {
  const { cities = [], states = [], nation = {}, districts, resources, sources = [] } = app.data;
  const w = app.w;
  const grid = w.grid;
  const owner = w.raw.owner;
  const districtOf = w.raw.district || [];
  const n = grid.size;

  // --- cell indexes ---------------------------------------------------------------------------------------------
  const stateCells = new Map();
  const districtCells = new Map();
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (!(o >= 0)) continue;
    if (!stateCells.has(o)) stateCells.set(o, []);
    stateCells.get(o).push(i);
    const d = districtOf[i];
    if (d >= 0) {
      if (!districtCells.has(d)) districtCells.set(d, []);
      districtCells.get(d).push(i);
    }
  }
  // cell → city: footprints, smaller cities first so a bigger city's majority wins; then every city's own cell.
  const cellCity = new Map();
  for (let k = cities.length - 1; k >= 0; k--) for (const cell of cities[k].footprint || []) cellCity.set(cell, cities[k]);
  for (const c of cities) if (c.cell != null) cellCity.set(c.cell, c);

  const srcTitle = new Map(sources.map((s) => [s.id, s]));
  const nat = nation.nation || {};
  const vintage = nation.vintage || "2011 census";
  const districtVintage = districts?.vintage || "2011 census";
  const gdpVintage = nation.gdp_vintage || "MoSPI SDP 2025";

  // --- fields ---------------------------------------------------------------------------------------------------
  const F = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || "Economy", derived: !!o.derived });
  // The figures every area can carry. src = the source id of the census table behind the people figures.
  const econFields = (src) => [
    F("population", "Population", "int", { unit: "people", source: src, group: "People", description: `Residents (${vintage}).`, lens: "density" }),
    F("employed", "Workers", "int", { unit: "workers", source: src, group: "People", description: `Workers, as the census counted them (${vintage}).` }),
    F("gdp", "GSDP", "inr", { unit: "₹ crore per year", source: "mospi_gsdp", description: `Gross state domestic product at current prices (${gdpVintage}), in ₹ crore.` }),
    F("per_capita", "GSDP per person", "inr", { unit: "₹ per resident", higher_is: "good", source: "mospi_gsdp", description: `GSDP ÷ residents, in rupees (${gdpVintage} against the ${vintage} population).` }),
    F("growth", "Growth", "signed", { unit: "population change", higher_is: "neutral", source: src, group: "People", description: "Population change over a published window. India has no census after 2011, so this is empty unless a series is published." }),
    F("unemployment", "Unemployment", "pct", { unit: "unemployed ÷ labour force", higher_is: "bad", source: "plfs", group: "Prosperity", description: "Unemployed ÷ labour force, as the Periodic Labour Force Survey publishes it.", lens: "unemployment" }),
    F("literacy", "Literacy", "pct", { unit: "% of residents aged 7 and over", higher_is: "good", source: src, group: "People", description: "Share of residents aged 7 and over who can read and write (Census of India 2011).", lens: "literacy" }),
    F("sex_ratio", "Sex ratio", "float", { unit: "females per 1,000 males", higher_is: "good", source: src, group: "People", description: "Females per 1,000 males (Census of India 2011).", lens: "sex_ratio" }),
    ...(nation.yields || []).filter((y) => y.unit !== "inr").map((y) => F(`y_${y.key}`, y.label === "Gold" ? "GSDP" : y.label, y.unit === "institutions" || y.unit === "people" ? "int" : "int", { unit: y.unit, source: y.source, group: "Yields", description: y.description })),
  ];

  // --- roll-ups from districts -------------------------------------------------------------------------------------
  // Districts carry people and area; everything else they carry is rolled up as a population-weighted mean.
  const roll = { states: new Map(), cities: new Map() };
  const dRows = [];
  if (districts) {
    const col = Object.fromEntries(districts.columns.map((k, j) => [k, j]));
    districts.rows.forEach((r, i) => dRows.push({ r, i }));
    const add = (map, key, r) => {
      if (key == null) return;
      let a = map.get(key);
      if (!a) map.set(key, (a = { pop: 0, land: 0 }));
      const pop = r[col.population];
      if (fin(pop)) a.pop += pop;
      if (fin(r[col.land_km2])) a.land += r[col.land_km2];
    };
    for (const { r } of dRows) {
      add(roll.states, r[col.state], r);
      add(roll.cities, r[col.mr], r);
    }
  }
  const rolled = (map, key) => {
    const a = map.get(key);
    const out = {};
    if (!a) return out;
    out.density = a.land > 0 ? a.pop / a.land : null;
    out.land_km2 = a.land || null;
    return out;
  };

  // The shared figures of a row: what the file gives, and the roll-up of its districts underneath.
  const econValues = (o) => ({
    population: o.population ?? null,
    employed: o.employed ?? null,
    jobs: o.jobs ?? null,
    gdp: o.gdp ?? o.gsdp ?? o.yields?.gold ?? null,
    per_capita: o.per_capita ?? null,
    growth: o.growth ?? null,
    unemployment: o.unemployment ?? null,
    literacy: o.literacy ?? null,
    sex_ratio: o.sex_ratio ?? null,
    ...Object.fromEntries((nation.yields || []).filter((y) => y.unit !== "inr").map((y) => [`y_${y.key}`, o.yields?.[y.key] ?? null])),
  });

  // --- resources by place ---------------------------------------------------------------------------------------
  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((t) => [t.id, t]));
  const mwByCity = new Map();
  items.forEach((it) => {
    if (typeById.get(it.type)?.unit !== "MW" || !fin(it.value) || !it.mr) return;
    mwByCity.set(it.mr, (mwByCity.get(it.mr) || 0) + it.value);
  });

  // --- states ---------------------------------------------------------------------------------------------------
  const stateRows = (Array.isArray(states) ? states : []).map((s, idx) => ({
    key: s.abbr, name: s.name, sub: s.abbr, level: "states", ref: idx,
    v: {
      name: s.name, abbr: s.abbr, ...econValues(s), ...rolled(roll.states, s.abbr),
      ...Object.fromEntries(LAND_KEYS.map((k) => [`land_${k}`, s.land?.[k] ?? null])),
      energy_mw: s.energy ? s.energy.total : null,
    },
  }));
  const landFields = LAND_KEYS.map((k) => F(`land_${k}`, LAND_LABEL[k], "pct", { unit: "share of land", source: "worldcover", group: "Land", description: `Share of the land in ${LAND_LABEL[k].toLowerCase()} (ESA WorldCover, mean over the area's hexes).`, lens: k === "forest" ? "forest" : k === "developed" ? "developed" : null }));
  const energyField = F("energy_mw", "Mapped power", "mw", { unit: "MW of mapped sites", source: "osm_vector", group: "Energy", description: "Capacity of the power sites mapped as resources (each type above its size threshold): not the total generating capacity." });
  const states_ = makeLevel({
    id: "states", label: "States", noun: "state",
    rows: stateRows,
    fields: [F("name", "State", "text", { group: "Name" }), ...econFields("census_pca"), F("land_km2", "Land area", "km2", { unit: "km²", source: "india_districts", group: "Land", derived: true }), ...landFields, energyField],
    highlight: (rows) => ({ states: new Set(rows.map((r) => r.ref)) }),
    rowAtCell: (cell, byKey) => (owner[cell] >= 0 ? stateRows[owner[cell]] || null : null),
    focus: (row) => app.selectState(row.ref, { fly: true }),
    cellsOf: (row) => stateCells.get(row.ref) || [],
  });

  // --- cities (urban agglomerations and metropolitan regions) ---------------------------------------------------
  const cityRows = cities.map((c) => ({
    key: c.id, name: c.name, sub: (c.states || []).join("–"), level: "cities", ref: c,
    v: {
      name: c.name, states: (c.states || []).join("–"),
      kind: c.mr && c.mr === c.id ? "Metropolitan Region" : "Urban agglomeration",
      ...econValues(c), ...rolled(roll.cities, c.id), energy_mw: mwByCity.get(c.id) ?? null,
    },
  }));
  const cityByRow = new Map(cityRows.map((r) => [r.ref, r]));
  const citiesLevel = makeLevel({
    id: "cities", label: "Cities", noun: "city",
    rows: cityRows,
    fields: [
      F("name", "City", "text", { group: "Name" }),
      F("states", "States", "text", { group: "Name" }),
      F("kind", "Kind", "text", { group: "Name", description: "An urban agglomeration (the Census 2011's own unit) or a metropolitan region (a published crosswalk of agglomerations)." }),
      ...econFields("census_pca"),
      F("land_km2", "Land area", "km2", { unit: "km²", source: "india_districts", group: "Land", derived: true }), energyField,
    ],
    highlight: (rows, o = {}) => {
      const cells = new Set();
      for (const r of rows) for (const c of r.ref.footprint || [r.ref.cell]) cells.add(c);
      return { cells, cities: rows.length <= (o.ringMax ?? 30) ? new Set(rows.map((r) => r.key)) : undefined };
    },
    rowAtCell: (cell) => { const c = cellCity.get(cell); return c ? cityByRow.get(c) : null; },
    focus: (row) => app.selectCity(row.ref, { fly: true }),
    cellsOf: (row) => row.ref.footprint || [row.ref.cell],
  });

  // --- districts ---------------------------------------------------------------------------------------------------
  let districtsLevel = null;
  if (districts) {
    const cols = districts.columns;
    const cityName = new Map(cities.map((c) => [c.id, c.name]));
    // districts.json carries the faith_tradition category id; tables and filters read better with its name.
    const tradName = new Map((app.lensById?.get("faith_tradition")?.categories || []).map((c) => [c.id, c.name]));
    const dRows2 = dRows.map(({ r, i }) => {
      const v = {};
      cols.forEach((k, j) => (v[k] = r[j]));
      v.city = v.mr ? cityName.get(v.mr) || null : null;
      if (v.faith_tradition != null) v.faith_tradition = tradName.get(v.faith_tradition) || v.faith_tradition;
      return { key: v.district_code, name: shortDistrict(v.name), full: v.name, sub: v.state, level: "districts", ref: i, v };
    });
    // districts.json rows follow world.json districts; map by district_code anyway in case they ever diverge.
    const worldIdx = new Map((w.raw.districts || []).map((c, k) => [c.district_code, k]));
    for (const row of dRows2) row.ref = worldIdx.get(row.key) ?? row.ref;
    const rowByWorld = new Map(dRows2.map((r) => [r.ref, r]));
    // Districts smaller than a hex own no cell: districts.json `cell` (the hex nearest the district's centre) stands in.
    const cellsOfRow = (r) => districtCells.get(r.ref) || (Number.isInteger(r.v.cell) ? [r.v.cell] : []);
    const fields = districts.fields.filter((f) => f.key !== "mr" && f.key !== "district_code" && f.key !== "cell").map((f) => ({
      ...F(f.key, f.key === "name" ? "District" : f.label, f.format, { unit: f.unit, higher_is: f.higher_is, source: f.source, description: f.description, lens: DISTRICT_LENS[f.key], group: groupOf(f.key) }),
    }));
    fields.splice(2, 0, F("city", "City", "text", { group: "Name", description: "The urban agglomeration or metropolitan region the district belongs to, if it is on the map." }));
    districtsLevel = makeLevel({
      id: "districts", label: "Districts", noun: "district",
      rows: dRows2, fields,
      highlight: (rows) => {
        const cells = new Set();
        for (const r of rows) for (const c of cellsOfRow(r)) cells.add(c);
        return { cells };
      },
      rowAtCell: (cell) => (districtOf[cell] >= 0 ? rowByWorld.get(districtOf[cell]) || null : null),
      focus: (row) => {
        let cells = cellsOfRow(row);
        // A district smaller than a hex owns no cell: frame its city instead, or open its state.
        if (!cells.length && row.v.mr) cells = cities.find((c) => c.id === row.v.mr)?.footprint || [];
        if (!cells.length) return app.selectState(row.v.state, { fly: true });
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const c of cells) {
          const x = grid.cx(c), y = grid.cy(c);
          x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        }
        const R = grid.R * 6;
        frameBox(app, { x0: x0 - R, y0: y0 - R, x1: x1 + R, y1: y1 + R }, { pad: 24, maxScale: 2.4 });
      },
      cellsOf: (row) => cellsOfRow(row),
    });
  }

  const districtsOffMap = districtsLevel ? districtsLevel.rows.filter((r) => !districtsLevel.cellsOf(r).length).length : 0; // no hex, not even a stand-in
  return {
    app, nation, nat, vintage, districtVintage, gdpVintage, districtsOffMap,
    levels: { states: states_, cities: citiesLevel, districts: districtsLevel },
    stateCells, districtCells, cellCity, cityByRow,
    items, typeById,
    source: (id) => srcTitle.get(id) || null,
  };
}

/** "Kupwara" → "Kupwara"; a long district name is shortened for tables and chart labels. */
export function shortDistrict(name) {
  const s = String(name || "");
  return s.length > 22 ? `${s.slice(0, 21)}…` : s;
}

function groupOf(k) {
  if (["population", "density", "sex_ratio", "growth", "literacy", "employed"].includes(k)) return "People";
  if (["per_capita", "poverty", "unemployment"].includes(k)) return "Prosperity";
  if (["faith", "faith_tradition"].includes(k)) return "Faith";
  if (["amenities", "mhlth", "loneliness", "health"].includes(k)) return "Wellbeing";
  if (["disasters"].includes(k)) return "Hazards";
  if (["forest", "crop", "pasture", "developed", "land_km2"].includes(k)) return "Land";
  if (["name", "state", "city", "kind"].includes(k)) return "Name";
  return "Other";
}

function makeLevel(def) {
  const fieldByKey = new Map(def.fields.map((f) => [f.key, f]));
  const byKey = new Map(def.rows.map((r) => [r.key, r]));
  return {
    ...def,
    byKey,
    field: (k) => fieldByKey.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    numericFields: () => def.fields.filter((f) => f.format !== "text"),
    /** Add fields after the fact (optional files that load on demand); a key already present is skipped. */
    addFields(list) {
      for (const f of list) {
        if (fieldByKey.has(f.key)) continue;
        def.fields.push(f);
        fieldByKey.set(f.key, f);
      }
    },
  };
}

/** The highlight for a set of rows of one level, with defaults (gold outline, other land dimmed when asked). */
export function rowsHighlight(level, rows, opts = {}) {
  if (!level || !rows || !rows.length) return null;
  const one = rows.length === 1 ? rows[0] : null;
  const label = opts.label ?? (one ? (one.level === "states" ? one.name : `${one.full || one.name}${one.sub ? `, ${one.sub}` : ""}`) : "");
  return { ...level.highlight(rows, opts), dimOthers: !!opts.dim, color: opts.color, label };
}
