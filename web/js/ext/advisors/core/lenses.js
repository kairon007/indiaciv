// Map colourings the advisors add beside the built-in lenses (lenses.json has no per-city measure of its own).
// Each is an ordinary lens object ({id, name, ramp, domain, scale, format, values: per cell}) that app.setLens()
// accepts; they are built once per data model and cached, so the lens dock's histogram cache stays valid.
import { fin, quantile } from "./util.js";

// Diverging: shrinking (brick) ← no change (parchment) → growing (teal). Dark ends so the extremes read on the map.
const GROWTH_RAMP = ["#7a1f2b", "#c2463d", "#e8a07a", "#efe6d2", "#8fcbb8", "#2e9c8a", "#0f5e57"];
const SCIENCE_RAMP = ["#0a1a33", "#173a6b", "#2f63a8", "#4f93d6", "#8cc2ee", "#e4f3ff"];

const cache = new WeakMap();

function memo(data, key, make) {
  let m = cache.get(data);
  if (!m) cache.set(data, (m = new Map()));
  if (!m.has(key)) m.set(key, make());
  return m.get(key);
}

const robust = (vals, q = 0.02) => {
  const s = vals.filter(fin).sort((a, b) => a - b);
  if (!s.length) return [0, 1];
  const lo = quantile(s, q), hi = quantile(s, 1 - q);
  return hi > lo ? [lo, hi] : [s[0], s[s.length - 1] || 1];
};

/**
 * A lens carries one value per hex. A district's own figure is the value at the hex its centre falls in,
 * which is exactly how the lens was built (the census figure of the district at that hex).
 */
export function lensByDistrict(lens, districts) {
  const out = new Map();
  if (!lens?.values || !districts) return out;
  for (const r of districts.rows) {
    const cell = districts.cellsOf(r)[0];
    if (cell == null) continue;
    const v = lens.values[cell];
    if (fin(v)) out.set(r.key, v);
  }
  return out;
}

/**
 * A district column as a map lens (each hex takes the value of the district at its centre). For districts.json columns
 * that have no lens in lenses.json. opts: {name, ramp, format, unit, description, source,
 * emoji, icon, group, domain?}
 */
export function districtLens(data, key, opts = {}) {
  return memo(data, `district-${key}`, () => {
    const lv = data.levels.districts;
    const n = data.app.w.grid.size;
    const values = new Array(n).fill(null);
    if (lv) for (let i = 0; i < n; i++) { const r = lv.rowAtCell(i); const v = r ? r.v[key] : null; if (fin(v)) values[i] = v; }
    const f = lv?.field(key);
    return {
      id: `adv-district-${key}`, group: opts.group || "people", name: opts.name || f?.label || key,
      icon: opts.icon || "layers", emoji: opts.emoji || "🗺️", unit: opts.unit || f?.unit || "", format: opts.format || f?.format || "float",
      scale: "linear", domain: opts.domain || robust(lv ? lv.rows.map((r) => r.v[key]) : []), ramp: opts.ramp || SCIENCE_RAMP,
      higher_is: f?.higher_is || "neutral", source: opts.source || f?.source || "", description: opts.description || f?.description || "",
      ...(opts.note ? { note: opts.note } : {}),
      values,
    };
  });
}

/** A per-state value as a map lens. valueOf(abbr) → number | null. opts as districtLens plus id. */
export function stateLens(data, id, valueOf, opts = {}) {
  return memo(data, `state-${id}`, () => {
    const app = data.app;
    const n = app.w.grid.size, owner = app.w.raw.owner;
    const rows = data.levels.states.rows;
    const byIdx = rows.map((r) => valueOf(r.key));
    const values = new Array(n).fill(null);
    for (let i = 0; i < n; i++) if (owner[i] >= 0 && fin(byIdx[owner[i]])) values[i] = byIdx[owner[i]];
    return {
      id: `adv-state-${id}`, group: opts.group || "people", name: opts.name || id, icon: opts.icon || "layers", emoji: opts.emoji || "🗺️",
      unit: opts.unit || "", format: opts.format || "float", scale: "linear", domain: opts.domain || robust(byIdx, 0),
      ramp: opts.ramp || SCIENCE_RAMP, higher_is: opts.higher_is || "neutral", source: opts.source || "", description: opts.description || "",
      ...(opts.note ? { note: opts.note } : {}),
      values,
    };
  });
}

export { GROWTH_RAMP, SCIENCE_RAMP };
