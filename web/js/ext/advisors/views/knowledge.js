// Knowledge advisor: India's higher education (AISHE) and the people behind it (the census's literacy figures).
import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { pct, int, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, mapPicker, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { lensByDistrict } from "../core/lenses.js";

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const nation = app.data.nation;
  const { states, cities, districts } = data.levels;
  const sci = nation.yields?.find((y) => y.key === "science");
  const institutions = sci ? n.yields?.science : null;

  const litLens = app.lensById?.get("literacy");
  const litByDistrict = lensByDistrict(litLens, districts);
  const literacyRows = districts ? districts.rows.filter((r) => fin(litByDistrict.get(r.key))) : [];

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Higher-education institutions", value: count3(institutions), sub: "AISHE 2023-24", color: sci?.color },
    { label: "Districts with a literacy figure", value: litLens ? int(literacyRows.length) : "–", sub: litLens ? "Census of India 2011" : "not in this build" },
    { label: "Cities on the map", value: int(cities.rows.length), sub: "urban agglomerations & metropolitan regions" },
  ]));

  // --- the map ------------------------------------------------------------------------------------------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const picker = mapPicker(ctx, mapRow, {
    value: litLens ? "literacy" : "terrain",
    options: [
      ...(litLens ? [{ value: "literacy", label: "Literacy", lens: () => "literacy" }] : []),
      { value: "terrain", label: "Terrain", lens: () => null },
    ],
  });

  // --- the higher-education yield -----------------------------------------------------------------------------------
  const sBody = section(el, {
    title: "Higher education",
    kicker: "AISHE 2023-24",
    note: `${esc(sci?.description || "India's higher-education institutions (AISHE).")} AISHE counts institutions, not research spending and not graduates: a university and a district institute each count once.`,
  });
  sBody.insertAdjacentHTML("beforeend", `<div class="adv-tiles"><div class="adv-tile"${sci?.color ? ` style="--tc:${esc(sci.color)}"` : ""}>
    <span class="k">Institutions</span><b>${count3(institutions)}</b><span class="s">AISHE 2023-24</span></div></div>`);
  sBody.insertAdjacentHTML("beforeend", `<p class="adv-note">AISHE publishes the institutions state by state and district by district, but this build carries only the national total, so no state is ranked here. Per-state counts arrive with the next data drop.</p>`);

  // --- literacy --------------------------------------------------------------------------------------------------------
  if (!districts) {
    el.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">districts.json is not built, so the district charts are missing.</p>`);
    el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["aishe", "census_pca"], []));
    return {};
  }
  if (!litLens || !literacyRows.length) {
    const pBody = section(el, { title: "Literacy", note: "The Census of India's literacy figures (share of residents aged 7 and over who can read and write) are not in this build's lens set yet." });
    pBody.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">No literacy lens in this build.</p>`);
    el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["aishe", "census_pca"], [
      "Literacy comes from the Census of India 2011: the number of people who can read and write, among residents aged 7 and over.",
    ]));
    return {};
  }

  const lBody = section(el, {
    title: "How many can read and write",
    note: "Districts by the share of residents aged 7 and over who can read and write (Census of India 2011). Hover a bar to outline those districts; click to keep them lit.",
  });
  const histHost = document.createElement("div");
  lBody.appendChild(histHost);
  const dom = robustDomain(literacyRows.map((r) => litByDistrict.get(r.key)), 0.02) || [0, 1];
  const color = colorScale({ type: "seq", domain: dom, ramp: RAMPS.seq });
  const hist = histogram(histHost, {
    values: literacyRows.map((r) => ({ key: r.key, v: litByDistrict.get(r.key), w: r.v.population })), bins: 30, domain: [0, 1], height: 130,
    fmt: (v) => fmtShort("pct", v), unitLabel: "districts", weightFmt: (w) => `${count3(w)} people`,
    label: "Histogram of district literacy",
    colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.seq })(t),
    onHover: (bin) => link.hover(bin ? rowsHighlight(districts, bin.keys.map((k) => districts.byKey.get(k)), { dim: true }) : null),
  });
  lBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: dom, fmt: (v) => fmtShort("pct", v), label: "Literacy" }));
  createTable(lBody, {
    caption: "Districts by literacy", rank: true, maxHeight: 240, search: "Search districts",
    rows: literacyRows,
    columns: [
      { key: "name", label: "District", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "population", label: "People", value: (r) => r.v.population, text: (r) => count3(r.v.population) },
      { key: "literacy", label: "Literacy", value: (r) => litByDistrict.get(r.key), text: (r) => pct(litByDistrict.get(r.key)), bar: { max: 1, color: "rgba(74,134,214,.4)" } },
    ],
    sort: { key: "literacy", dir: "desc" },
    onHover: (r) => link.hover(r ? rowsHighlight(districts, [r]) : null),
    onClick: (r) => districts.focus(r),
  });

  // --- where the universities are ----------------------------------------------------------------------------------------
  const uBody = section(el, { title: "Where the institutions are", note: "India's universities and colleges by state, as AISHE counts them. This build carries the national total only." });
  const uHost = document.createElement("div");
  uBody.appendChild(uHost);
  const stList = topBy(states.rows, (r) => r.v.y_science, { n: 10 });
  if (stList.length) {
    barList(uHost, {
      rank: true, ariaLabel: "Higher-education institutions by state",
      rows: stList.map((x) => ({ key: x.r.key, label: x.r.name, value: x.v, text: count3(x.v), color: sci?.color, row: x.r })),
      onHover: (r) => link.hover(r ? rowsHighlight(states, [r.row]) : null),
      onClick: (r) => states.focus(r.row),
    });
  } else {
    uHost.innerHTML = `<p class="adv-empty pad">AISHE's state-wise counts are not in this build: only the national total is.</p>`;
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["aishe", "census_pca", "census_pca_sub"], [
    "Higher education counts institutions (AISHE), not research spending and not graduates: the label says so wherever the number appears.",
    "Literacy is the Census of India 2011: residents aged 7 and over who can read and write, as a share of that age group.",
    "The census is 2011 and there is no census after it, so no figure here describes a current year.",
    ...(data.districtsOffMap ? [`${int(data.districtsOffMap)} of the smallest districts are smaller than one hex, so selecting them outlines nothing on the map.`] : []),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? districts.rowAtCell(h.cell) : null;
      hist?.setHot(r ? hist.binOf(litByDistrict.get(r.key))?.i ?? null : null);
    },
    onEscape() {
      return false;
    },
  };
}
