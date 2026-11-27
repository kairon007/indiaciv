// Economy advisor: India's state domestic product, what the country works on, and the cities that lead it.
import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { crore, rupee, pct, int, count3 } from "../core/fmt.js";
import { barList, rampLegend, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, selectBox, sourcesHtml, frameBtn } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";

const short = (s) => String(s || "").replace(/\s*\(.*\)\s*$/, "");
const METRO_MIN = 250000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const nation = app.data.nation;
  const n = nation.nation || {};
  const cities = data.levels.cities;
  const rows = cities.rows;
  const states = app.data.states || [];
  const stateByAbbr = new Map(states.map((s) => [s.abbr, s]));

  // The NIC-2008 divisions PLFS publishes: the share of usually working persons in each. PLFS publishes the
  // distribution as percentages, so the share is turned back into a fraction for the formatters.
  const divisions = Object.entries(nation.industries || {})
    .map(([code, label]) => ({ code, label, share: n.jobs?.[code] != null ? n.jobs[code] / 100 : null }))
    .filter((d) => fin(d.share));
  const topDiv = divisions.slice().sort((a, b) => b.share - a.share)[0];

  // --- headline -------------------------------------------------------------------------------------------------
  // MoSPI publishes the domestic product in ₹ crore; the per-person figure is that in rupees (a crore is ten
  // million rupees), so the division has to carry the factor.
  const perPerson = n.per_capita ?? (fin(n.gdp) && n.population ? (n.gdp * 1e7) / n.population : null);
  el.insertAdjacentHTML("beforeend", tiles([
    { label: "GSDP", value: crore(n.gdp), sub: esc(nation.gdp_vintage || "MoSPI SDP 2025") },
    { label: "Per person", value: rupee(perPerson), sub: "GSDP ÷ residents" },
    { label: "Largest share of work", value: topDiv ? short(topDiv.label) : "–", sub: topDiv ? `${pct(topDiv.share)} of working persons` : "" },
  ]));

  // --- the states' domestic product --------------------------------------------------------------------------------
  const stRows = data.levels.states.rows.filter((r) => fin(r.v.gdp));
  const gMax = Math.max(1, ...stRows.map((r) => r.v.gdp));
  const sBody = section(el, {
    title: "State domestic product",
    note: "Each state's gross state domestic product at current prices, in ₹ crore (MoSPI). The states' figures add up to the national GDP. Hover a state to outline it; click to open it.",
  });
  barList(sBody, {
    rank: true, max: gMax, ariaLabel: "Gross state domestic product",
    rows: stRows.map((r) => ({
      key: r.key, label: r.name, sub: `${int(r.v.population)} people · ${rupee(r.v.per_capita)} a head`,
      value: r.v.gdp, text: crore(r.v.gdp), row: r,
    })),
    onHover: (r) => link.hover(r ? rowsHighlight(data.levels.states, [r.row]) : null),
    onClick: (r) => data.levels.states.focus(r.row),
  });
  sBody.insertAdjacentHTML("beforeend", `<p class="adv-note">India publishes no official district output and no state-wise split of output by industry, so the sectors below are the <i>work</i> the census and PLFS count, not the value added.</p>`);

  // --- what the country works on ------------------------------------------------------------------------------------
  const wBody = section(el, {
    title: "What India works on",
    kicker: "PLFS · NIC-2008 divisions",
    note: "The share of usually working persons in each two-digit NIC-2008 division, as the Periodic Labour Force Survey publishes it. These are shares of workers, not counts: PLFS publishes no worker count per division.",
  });
  const dBars = barList(wBody, {
    rank: true, ariaLabel: "Workers by NIC-2008 division",
    rows: divisions.slice().sort((a, b) => b.share - a.share).map((d) => ({
      key: d.code, label: `${d.code} · ${short(d.label)}`, value: d.share, text: pct(d.share),
    })),
    onHover: () => link.hover(null),
  });
  wBody.insertAdjacentHTML("beforeend", `<p class="adv-note">A division with no sample in the survey year is left empty, never counted as zero.</p>`);
  void dBars;

  // --- the cities on the map ------------------------------------------------------------------------------------------
  const mapBody = section(el, {
    title: "Cities on the map",
    note: "Each circle is an urban agglomeration or a metropolitan region: its area is the city's people, its colour the per-capita income of the state it sits in. Hover a circle for numbers; click to open the city.",
  });
  const pcDom = robustDomain(stRows.map((r) => r.v.per_capita), 0.03, true) || [50000, 400000];
  const pcColor = colorScale({ type: "seq", domain: pcDom, ramp: RAMPS.gold });
  const popMax = Math.max(1, ...rows.map((r) => r.v.population || 0));
  const bubbles = ctx.bubbles("population", {
    rMax: 30, minR: 1.5, alpha: 0.6,
    tip: (b) => `<b>${esc(b.row.name)}</b> <span class="sub">${esc(b.row.sub)}</span><br><b>${int(b.row.v.population)}</b> people (Census 2011)${
      b.row.v.energy_mw ? `<br>${count3(b.row.v.energy_mw)} MW of mapped power` : ""}`,
    onHover: (b) => { table.setHot(b ? b.key : null); scatter.setHot(b ? b.key : null); link.hover(b ? rowsHighlight(cities, [b.row]) : null); },
    onClick: (b) => app.selectCity(b.row.ref),
  });
  const bubbleItems = rows.filter((r) => fin(r.v.population)).map((r) => {
    const st = stateByAbbr.get((r.v.states || "").split("–")[0]);
    return { key: r.key, x: app.w.grid.cx(r.ref.cell), y: app.w.grid.cy(r.ref.cell), value: r.v.population, color: pcColor(st?.per_capita ?? null), row: r };
  });
  bubbles.set(bubbleItems, { vMax: popMax });
  const showBubbles = document.createElement("label");
  showBubbles.className = "adv-check";
  showBubbles.innerHTML = `<input type="checkbox" checked> Show city circles`;
  showBubbles.querySelector("input").addEventListener("change", (e) => bubbles.set(e.target.checked ? bubbleItems : [], { vMax: popMax }));
  mapBody.appendChild(showBubbles);
  mapBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.gold, domain: pcDom, fmt: rupee, label: "GSDP per person of the state (₹ per person)" })
    + sizeLegend([1e6, 1e7, 1e8].filter((v) => v <= popMax), (v) => 30 * Math.sqrt(v / popMax), count3, "Circle area = population (Census 2011)"));

  // --- leading cities --------------------------------------------------------------------------------------------------
  const lBody = section(el, { title: "Leading cities", note: "The cities by people, with the workers the census counted and the state each city sits in. There is no city-level output: India publishes none." });
  const big = rows.filter((r) => (r.v.population || 0) >= METRO_MIN);
  segmented(lBody, {
    label: "Rank by", value: "population",
    options: [{ value: "population", label: "Most people" }, { value: "employed", label: "Most workers" }, { value: "food", label: "Most food workers" }],
    onChange: (v) => { table.setRows(v === "population" ? rows : big); table.setColumns(cols, { key: v, dir: "desc" }); },
  });
  const cols = [
    { key: "name", label: "City", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
    { key: "population", label: "People", value: (r) => r.v.population, text: (r) => int(r.v.population) },
    { key: "employed", label: "Workers", value: (r) => r.v.employed, text: (r) => count3(r.v.employed) },
    { key: "food", label: "Food workers", value: (r) => r.v.y_food, text: (r) => count3(r.v.y_food) },
  ];
  const table = createTable(lBody, {
    caption: "Cities by population", columns: cols, rows, sort: { key: "population", dir: "desc" }, rank: true, maxHeight: 280,
    search: "Search cities",
    onHover: (r) => { link.hover(r ? rowsHighlight(cities, [r]) : null); bubbles.setHot(r ? r.key : null); scatter.setHot(r ? r.key : null); },
    onClick: (r) => app.selectCity(r.ref),
  });

  // --- output against people ------------------------------------------------------------------------------------------------
  const scBody = section(el, {
    title: "Output and people",
    note: "Each dot is a state: GSDP per person across, people up, size = gross state domestic product. Drag a rectangle to select states and outline them on the map.",
  });
  const scCtl = document.createElement("div");
  scCtl.className = "adv-row";
  scBody.appendChild(scCtl);
  // Only the colours the states actually carry: a legend over an empty column would be a scale of nothing.
  const colourKeys = ["unemployment", "literacy"].filter((k) => stRows.some((r) => fin(r.v[k])));
  let colorBy = colourKeys[0] || "none";
  selectBox(scCtl, {
    label: "Colour", value: colorBy,
    options: [...colourKeys.map((k) => ({ value: k, label: k === "unemployment" ? "Unemployment" : "Literacy" })), { value: "none", label: "None" }],
    onChange: (v) => { colorBy = v; drawScatter(); },
  });
  const legendEl = document.createElement("div");
  const scatter = createScatter(scBody, {
    points: [], height: 300,
    x: { label: "GSDP per person", fmt: (v) => rupee(v), log: true },
    y: { label: "People", fmt: (v) => count3(v) },
    size: { label: "GSDP", fmt: (v) => crore(v), max: 15, min: 2 },
    onHover: (p) => { link.hover(p ? rowsHighlight(data.levels.states, [p.row]) : null); table.setHot(p ? p.key : null, false); },
    onClick: (p) => data.levels.states.focus(p.row),
    onBrush: (set) => {
      const sel = set ? stRows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(data.levels.states, sel, { dim: true }) : null, { frame: sel.length > 1 });
      brushInfo.innerHTML = sel.length ? brushSummary(sel) : "";
    },
  });
  scBody.appendChild(legendEl);
  const brushInfo = document.createElement("div");
  brushInfo.className = "adv-brushinfo";
  scBody.appendChild(brushInfo);
  function brushSummary(sel) {
    const pop = sel.reduce((a, r) => a + (r.v.population || 0), 0);
    const gdp = sel.reduce((a, r) => a + (r.v.gdp || 0), 0);
    return `<b>${sel.length}</b> states selected · ${count3(pop)} people · ${crore(gdp)} of domestic product (${pct(gdp / n.gdp)} of India's) ${frameBtn()}<button type="button" class="adv-mini" data-clear>Clear</button>`;
  }
  brushInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(null); brushInfo.innerHTML = ""; } });

  function drawScatter() {
    const list = stRows;
    const cv = (r) => (colorBy === "none" ? null : r.v[colorBy]);
    let color = null, legend = "";
    if (colorBy !== "none") {
      const dom = robustDomain(list.map(cv), 0.03) || [0, 1];
      const spec = { type: "seq", domain: dom, ramp: colorBy === "unemployment" ? RAMPS.heat : RAMPS.seq };
      const cs = colorScale(spec);
      color = (c) => cs(c);
      const f = (v) => pct(v);
      legend = rampLegend({ ramp: spec.ramp, domain: spec.domain, fmt: f, label: colorBy === "unemployment" ? "Unemployment" : "Literacy" });
    }
    scatter.update({
      points: list.filter((r) => fin(r.v.per_capita) && fin(r.v.population)).map((r) => ({ key: r.key, x: r.v.per_capita, y: r.v.population, s: r.v.gdp, c: cv(r), label: r.name, sub: r.sub, row: r })),
      color, labels: [], colorLabel: colorBy === "none" ? null : colorBy === "unemployment" ? "Unemployment" : "Literacy",
      colorFmt: (v) => pct(v),
    });
    legendEl.innerHTML = legend;
  }
  drawScatter();

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["mospi_gsdp", "census_pca", "plfs"], [
    "State domestic product is at current prices (MoSPI) while the people are the Census of India 2011: per-person figures divide numbers years apart.",
    "The 36 states' figures add up to the national GDP; two union territories publish no figure and are left out, never counted as zero.",
    "There is no official district output in India. A city's own output is therefore never shown; the state's figure is shown instead.",
    "PLFS publishes the percentage distribution of working persons by division, not a count of workers in each.",
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? cities.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      table.setHot(r ? r.key : null);
    },
    onEscape() {
      if (scatter.selected) { scatter.setSelected(null); link.base(null); brushInfo.innerHTML = ""; return true; }
      return false;
    },
  };
}
