// People advisor: India's people — where they live, how crowded it is, what they do, and the labour market.
import { esc, colorScale, RAMPS } from "../core/util.js";
import { pct, int, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram } from "../core/charts.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";

// The Census of India's main-worker categories: what a "worker" is, in the census's own words.
const WORKER_KINDS = [
  { key: "cultivators", label: "Cultivators", note: "work on their own land" },
  { key: "agricultural_labourers", label: "Agricultural labourers", note: "work on other people's land" },
  { key: "other_workers", label: "Other workers", note: "industry, trade, transport and services" },
];

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const { states, cities, districts } = data.levels;

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Residents", value: count3(n.population), sub: data.vintage },
    { label: "Unemployment", value: pct(n.unemployment), sub: "PLFS 2023-24" },
    { label: "Cities", value: int(cities.rows.length), sub: districts ? `urban agglomerations · ${int(districts.rows.length)} districts` : "urban agglomerations" },
  ]));

  // --- the map: density by default, the measure India publishes for every district -------------------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const picker = mapPicker(ctx, mapRow, {
    value: "density",
    options: [
      { value: "density", label: "Density", lens: () => "density" },
      { value: "literacy", label: "Literacy", lens: () => (app.lensById?.has("literacy") ? "literacy" : null) },
      { value: "terrain", label: "Terrain", lens: () => null },
    ],
  });

  // --- how crowded --------------------------------------------------------------------------------------------------
  const dBody = section(el, {
    title: "How crowded",
    note: "Districts by residents per km² (log scale), from the Census of India 2011. Switch to <i>people</i> to weight each district by its population: most Indians live in the crowded plains, not in the empty north.",
  });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let weighted = false, pinnedBin = null;
  segmented(dCtl, { label: "Count", value: "districts", options: [{ value: "districts", label: "Districts" }, { value: "people", label: "People" }], onChange: (v) => { weighted = v === "people"; drawHist(); } });
  const dLens = document.createElement("button");
  dLens.type = "button";
  dLens.className = "adv-mini";
  dLens.textContent = "Colour the map by density";
  dLens.addEventListener("click", () => picker.set("density"));
  dCtl.appendChild(dLens);
  const histHost = document.createElement("div");
  dBody.appendChild(histHost);
  const binInfo = document.createElement("div");
  binInfo.className = "adv-brushinfo";
  dBody.appendChild(binInfo);
  let hist = null;
  const densRamp = RAMPS.heat;
  const cByKey = districts ? districts.byKey : new Map();
  function drawHist() {
    if (!districts) return;
    histHost.innerHTML = "";
    const vals = districts.rows.map((r) => ({ key: r.key, v: r.v.density, w: r.v.population }));
    hist = histogram(histHost, {
      values: vals, log: true, bins: 30, domain: [1, 3000], weighted, height: 130,
      fmt: (v) => fmtShort("float", v), unitLabel: "districts", weightFmt: (w) => `${count3(w)} people`,
      label: "Histogram of district population density",
      colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: densRamp })(t),
      onHover: (bin) => link.hover(bin ? rowsHighlight(districts, bin.keys.map((k) => cByKey.get(k)), { dim: true }) : null),
      onClick: (bin) => {
        pinnedBin = pinnedBin === bin.i ? null : bin.i;
        const rows = pinnedBin != null ? bin.keys.map((k) => cByKey.get(k)) : [];
        link.base(rows.length ? rowsHighlight(districts, rows, { dim: true }) : null, { frame: rows.length > 1 });
        binInfo.innerHTML = rows.length ? `<b>${int(rows.length)}</b> districts of ${fmtShort("float", bin.x0)}–${fmtShort("float", bin.x1)} people/km² · ${count3(rows.reduce((a, r) => a + (r.v.population || 0), 0))} people ${frameBtn()}<button type="button" class="adv-mini" data-clear>Clear</button>` : "";
      },
    });
  }
  binInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { pinnedBin = null; link.base(null); binInfo.innerHTML = ""; } });
  if (districts) drawHist();

  // --- the states' populations -----------------------------------------------------------------------------------------
  const sBody = section(el, { title: "Where the people are", note: "Each state and union territory's population, as the Census of India 2011 counted it. Hover to outline a state; click to open it." });
  barList(sBody, {
    rank: true, ariaLabel: "Population by state",
    rows: states.rows.map((r) => ({
      key: r.key, label: r.name, sub: `${fmtShort("float", r.v.density)} people per km²`,
      value: r.v.population, text: count3(r.v.population), row: r,
    })),
    onHover: (r) => link.hover(r ? rowsHighlight(states, [r.row]) : null),
    onClick: (r) => states.focus(r.row),
  });

  // --- what people do -------------------------------------------------------------------------------------------------
  const wBody = section(el, {
    title: "Who works, and at what",
    note: "The Census of India's own main-worker categories: cultivators, agricultural labourers and other workers. A main worker is someone who worked for most of the year; a marginal worker worked for less. The census is from 2011.",
  });
  const natJobs = n.jobs || {};
  const natWorkers = WORKER_KINDS.reduce((a, k) => a + (natJobs[k.key] || 0), 0);
  const wHost = document.createElement("div");
  let wLevel = "states";
  segmented(wBody, { label: "Areas", value: wLevel, options: [{ value: "states", label: "States" }, { value: "cities", label: "Cities" }], onChange: (v) => { wLevel = v; drawWorkers(); } });
  wBody.appendChild(wHost);
  function drawWorkers() {
    wHost.innerHTML = "";
    const lv = data.levels[wLevel];
    const rows = WORKER_KINDS.map((k) => ({
      key: k.key, label: k.label, sub: k.note,
      value: lv.rows.reduce((a, r) => a + (r.v.jobs?.[k.key] || 0), 0),
    }));
    if (!rows.some((r) => r.value)) {
      wHost.innerHTML = `<p class="muted adv-note">The census does not publish its main-worker categories for ${wLevel === "cities" ? "urban agglomerations" : "states"} in this build.</p>`;
      return;
    }
    barList(wHost, {
      rank: true, ariaLabel: "Workers by census category",
      rows,
      onHover: () => link.hover(null),
    });
    wHost.insertAdjacentHTML("beforeend", `<p class="adv-note">${natWorkers ? `${count3(natWorkers)} main workers in India in 2011.` : ""} Main workers only: the census counted marginal workers separately.</p>`);
  }
  drawWorkers();

  // --- the labour market -------------------------------------------------------------------------------------------------
  const uBody = section(el, {
    title: "Work and unemployment",
    note: "The Periodic Labour Force Survey publishes the unemployment rate for India as a whole. This build carries no state-wise series, so nothing is shown for a state rather than a borrowed national figure.",
  });
  const uHost = document.createElement("div");
  uBody.appendChild(uHost);
  uHost.innerHTML = `<div class="adv-tiles"><div class="adv-tile"><span class="k">Unemployment</span><b>${pct(n.unemployment)}</b><span class="s">PLFS 2023-24 · usual status</span></div>
    <div class="adv-tile"><span class="k">Working persons</span><b>${count3(n.employed)}</b><span class="s">${esc(data.vintage)}</span></div></div>
    <p class="adv-note">PLFS publishes the percentage distribution of usually working persons by NIC-2008 division; it publishes no worker count for a division, so the divisions appear as shares, not counts.</p>`;

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["census_pca", "census_pca_sub", "plfs", "india_districts"], [
    "Every demographic figure here is the Census of India 2011: there is no census after it, so no population in this build is a current one.",
    "District populations are reconstructed from the 2011 basic population figures for the tehsils today's district contains; two districts in the far north could not be enumerated and carry no population.",
    "Density is population ÷ area, and the areas come from the 2011 district polygons.",
    ...(data.districtsOffMap ? [`${int(data.districtsOffMap)} of the smallest districts are smaller than one hex, so selecting them outlines nothing on the map.`] : []),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? districts?.rowAtCell(h.cell) : null;
      hist?.setHot(r ? hist.binOf(r.v.density)?.i ?? null : null);
    },
    onEscape() {
      if (pinnedBin != null) {
        pinnedBin = null; link.base(null); binInfo.innerHTML = ""; hist?.setHot(null);
        return true;
      }
      return false;
    },
  };
}
