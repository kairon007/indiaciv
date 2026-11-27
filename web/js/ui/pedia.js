// The Almanac: what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { energy: "Energy", mineral: "Minerals", agri: "Agriculture" };

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  // nation.json may not be in this data build yet; the pages that need it say so instead of showing nothing.
  const nation = data.nation || null;
  const vintage = nation?.vintage || "";
  const gdpVintage = nation?.gdp_vintage || "";
  // Plan 1 ships the map only: no cities.json, no lenses.json, no states.json. The pages below say what the build
  // has, and the lines that need a file this build lacks are dropped rather than described. Plan 2, when the data
  // lands, gets the full wording back on its own.
  const lenses = data.lenses?.lenses || [];
  const hasCities = !!(data.w?.cityByCell?.size);
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;

  const pages = {
    "About this map": () => `
      ${h2("pedia", "📖", "About this map")}
      <p>This is the real India, drawn like a strategy game. Nothing is invented: every tile and
      number comes from public data, listed under <i>Sources</i>.</p>
      <h4>How it's built</h4>
      <p>India is projected (Albers equal-area) and cut into ${data.world.grid.cols}×${data.world.grid.rows}
      hexes, each ${data.world.grid.radius * 2} km corner to corner. Each hex belongs to the state or union
      territory and the district under its centre. Terrain comes from elevation samples inside each hex.
      A hex of this size cannot resolve a district smaller than itself, so the hexes' land is measured against the
      Census's district areas in total, not district by district.</p>
      ${hasCities ? "" : `<p class="muted">This data build has no city data, so none are drawn on the map.</p>`}
      ${hasCities ? `<p>The ${(data.cities || []).length} cities are the Census of India's own <b>Class-I</b> urban entities: the
      urban agglomerations and towns of 100,000 people and above that could be placed. Between them they hold
      seven in ten of the people the census counted as urban. There is no metro layer — the census publishes no
      metropolitan-region table — so a city's region is left empty rather than invented.</p>` : ""}
      <h4>Controls</h4>
      <p>Drag or arrow keys / WASD to pan · scroll, +/– or double-click to zoom · click a state to open it ·
      / or ⌘K to search · ? for all shortcuts · Esc to close.</p>
      <p>The address bar always holds a link to what you're looking at (${lenses.length ? "lens, " : ""}selection and view); use <i>Share</i> to copy it
      or to download a picture.</p>`,
    Yields: () => {
      // Without nation.json there are no yields to define: the page says so instead of describing
      // measures this build cannot show.
      if (!nation) return `${h2("y-production", "⚙️", "Yields")}<p class="muted">This data build has no nation.json, so the national yields are not listed.</p>`;
      return `
      ${h2("y-production", "⚙️", "Yields")}
      <p>Civilization's yields mapped onto India's own measures. The worker-based yields count <i>residents</i> in the
      census's own worker categories — where the workers live, not where they work — and every one of them is the
      <b>2011 census</b>. <b>Gold is GDP</b>: a year's output, in rupees crore.</p>
      <table>${nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}${y.key === "gold" ? " (GDP)" : ""}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      <h4>What the money is</h4>
      <p><b>GSDP</b> is the gross state domestic product: MoSPI's state-wise figure at current prices, in rupees crore.
      The country's total is the sum of the states' figures — MoSPI's table publishes no national row of its own, so
      there is no independent national total to check that sum against — and the union territories that publish no SDP
      of their own are left out of it. <b>Per-capita income</b> is the same year's output divided by the people — and the people are
      the <b>2011 census</b>'s, because India has published no census since. <b>Unemployment</b> is the share of the
      labour force that is out of work, from the Periodic Labour Force Survey.</p>
      <h4>Workers, literacy and the sector mix</h4>
      <p>The census counts workers in its own categories — <b>cultivators</b>, <b>agricultural labourers</b>,
      <b>household workers</b> and <b>other workers</b>, each of them either a main worker or a marginal one.
      <b>Literacy</b> is the census's own rate, the share of the people aged seven and over who can read and write a
      simple sentence. The <b>sector mix</b> is the Periodic Labour Force Survey's share of usually working persons in
      each NIC-2008 division: how India's work is spread, not how its output is split.</p>
      <p class="muted">Three things this build does not have, so it does not pretend to: there is no district GDP
      (India publishes no district-level domestic product, so a district's gold is empty rather than an estimate);
      there is no Military advisor (India publishes no public file of military installations to draw from, and an
      empty defence layer would show the data rather than the country); and there is no census after 2011, so every
      population figure here is the Census of India's 2011 count.</p>`;
    },
    States: () => `
      ${h2("terrain", "🗺️", "States")}
      <p>Click any land hex${hasCities ? " without a city" : ""} to open its state.</p>
      ${data.states ? `
      <p>A state's numbers are the state's own totals${vintage ? ` (${esc(vintage)}${gdpVintage ? `; GDP from ${esc(gdpVintage)}` : ""})` : ""},
      not the sum of its cities, so rural areas count too.</p>
      <p><b>GSDP</b> is MoSPI's state-wise domestic product at current prices, in rupees crore, and
      <b>per-capita income</b> is the same year's output per person. <b>Workers</b> are the census's own categories.
      There is no <b>sector mix</b> for a state: MoSPI publishes the state domestic product as one total, so the split
      by industry is not published and is left empty.</p>
      <p><b>Ranks</b> ("#3 of ${data.states.length}") compare the ${data.states.length} states and union territories; 1 is the largest.</p>
      <p>There is no <b>population growth</b> to rank: India has published one census, and the census's own 2001–2011
      decade has no published rate, so every state's growth is empty rather than zero.</p>
      <p>Urban regions that cross state lines are listed under every state they touch, with their
      whole-region numbers.</p>`
        : `<p class="muted">This data build has no states.json, so state panels show the state's name and code only.</p>`}`,
    Terrain: () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", "Terrain")}
      <p>Each hex averages the ETOPO1 elevation samples inside it. Relief comes from the mean elevation and roughness
      (standard deviation) of those samples; shading comes from elevation differences with neighbouring hexes, lit from the
      north-west.</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} Land cover</h4>
      ${hasCover
        ? `<p>The base colour of each hex is its dominant land-cover group: the largest group among the land samples inside it.
           Small symbols show the mix: trees scale with the forest share, and fields, reeds, shrubs and grass tufts mark farmland,
           wetland, scrub and grassland.</p>
           <table>${t.cover.filter((x) => x.id > 0).map(row).join("")}</table>`
        : `<p class="muted">This data build has no land-cover layer yet; land is coloured by elevation.</p>`}
      <h4>Relief</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} Water</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <p class="muted">There is no lake to see: Natural Earth 1:50m holds no Indian lake at this scale — all 18
      of the lakes in the map window are in Tibet and Ladakh — so the one hex classed <i>Lake</i> is Nam Co, outside
      the border. The water on this map is the sea and the ${data.world.rivers?.length ?? 0} rivers.</p>
      <h4>Beyond the borders</h4>
      <p class="muted">Foreign land (Pakistan, China, Nepal, Bhutan, Bangladesh, Myanmar and Sri Lanka) is drawn under a light fog:
      it is shown for context and not mapped in detail.</p>`;
    },
    Lenses: () => {
      // Without lenses.json there is nothing to recolour the map by, so the page does not describe the
      // mechanism (or the legend that comes with it).
      if (!lenses.length) return `${h2("layers", "▤", "Lenses")}<p class="muted">This data build has no lenses, so the map cannot be recoloured by one measure.</p>`;
      return `
      ${h2("layers", "▤", "Lenses")}
      <p>Lenses recolour the map by one measure, built from district data (${esc(data.lenses.vintage)}). Each hex is sampled
      at 7 points. A district covering some of them is assumed to cover that share of the hex. Small dense districts that no
      sample hits are added to the hex containing their centre. A measure published per district is averaged over the
      districts in a hex, weighted by population.</p>
      <p>The legend shows how many hexes fall at each value. Hover or drag on it to show only that range on the map.</p>
      <h4>Some lenses stop at the state</h4>
      <p>NITI's SDG India Index and its multidimensional poverty index are published for the 36 states and union
      territories and not for districts, and no district per-capita income file is published at all. Under such a lens a
      district reads empty — it is never given its state's figure.</p>
      <p class="muted">Some measures have no Indian equivalent at the same granularity, so their lenses were dropped
      rather than relabelled: there is no register of veterans, no amenity index, and no count of degrees — the
      literacy lens covers the education the census counted. What stands in their place is India's own: the
      per-capita income lens (a different definition, and a different name, from the income lens it replaces), the
      multidimensional poverty index and the health lens.</p>
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((g) => {
        const ls = data.lenses.lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.name ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(g.name)}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${esc(l.description)}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
          <span class="muted">Scale: ${esc(l.scale)}, ${l.domain[0].toLocaleString()}–${l.domain[1].toLocaleString()} ${esc(l.unit)}${
            l.higher_is === "good" ? " · higher is better" : l.higher_is === "bad" ? " · higher is worse" : ""}${l.source ? " · " + esc(srcName(l.source)) : ""}</span></p></div></div>`).join("")}`;
      }).join("")}`;
    },
    Resources: () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", "Resources")}<p class="muted">This data build has no resources layer.</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((t) => t.category || "other"))];
      return `
      ${h2("resources", "⛏️", "Resources")}
      <p>Resources mark the country's biggest power plants, mines and oil &amp; gas fields on the tiles where they are.
      Only meaningful sites are shown: each type's threshold is in its description. When zoomed out, a hex shows its
      highest-ranked resource; zoom in to see more. Press <b>R</b> to show or hide them.</p>
      ${cats.map((c) => `<h4>${esc(CATEGORY[c] || c)}</h4><table class="res-table">
        <tr><th></th><th>Type</th><th>What counts</th><th>Sites</th></tr>
        ${r.types.filter((t) => (t.category || "other") === c).map((t) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(t.color || "#24384f")};color:${inkOn(t.color)}">${glyph(t, 20)}</span></td>
          <td class="nm"><b>${esc(t.name)}</b>${t.unit ? `<br><span class="muted">value in ${esc(t.unit)}</span>` : ""}</td>
          <td>${esc(t.description || "")}<br><span class="muted">Source: ${esc(srcName(t.source))}</span></td>
          <td class="num">${count.get(t.id) || 0}</td></tr>`).join("")}</table>`).join("")}`;
    },
    Advisors: () => `
      ${h2("g-people", "👥", "Advisors")}
      <p>The <b>Advisors</b> button in the top bar opens a council of dashboards, each on one part of the real
      country. Hover anything to see it on the map; hover the map to find it in the charts; click to drill in.</p>
      <table>
        <thead><tr><th>Advisor</th><th>What it shows</th></tr></thead>
        <tbody>
          <tr><td><b>Economy</b></td><td>Gross state domestic product, per-capita income, and the NIC-2008 divisions India works in.</td></tr>
          <tr><td><b>People</b></td><td>Where people live, how crowded it is, the census's worker categories, and the labour market.</td></tr>
          <tr><td><b>Energy &amp; Resources</b></td><td>The country's power stations, mines and oil &amp; gas plays, by fuel and by state.</td></tr>
          <tr><td><b>Knowledge</b></td><td>Higher education (AISHE) and the census's literacy figures.</td></tr>
          <tr><td><b>Land</b></td><td>What covers the country, the states' make-up, and the rivers.</td></tr>
          <tr><td><b>Commerce</b></td><td>The ports and airports that carry India's trade, and the cargo they handle.</td></tr>
          <tr><td><b>Culture</b></td><td>Religious composition (Census 2011), the wonders of the land, and the disasters places endure.</td></tr>
          <tr><td><b>Explorer</b></td><td>Slice and dice every number: any level, any columns, any chart.</td></tr>
        </tbody>
      </table>
      <h4>The Military advisor is absent</h4>
      <p>There is no Military advisor here, and there will not be one. India publishes no public file of military
      installations that a map could draw from, and no register of troops by state or of defence spending by state.
      An empty defence layer, or one scraped from OpenStreetMap's partial coverage, would show a map of the data
      rather than of the country, so the advisor is left out and this note says why.</p>
      <h4>There is no Housing advisor either</h4>
      <p>India publishes no housing-cost or property-price figure at the district or city level, and
      the lenses that carried them were dropped rather than relabelled. The measures that do exist — per-capita
      income, the multidimensional poverty index, unemployment — are shown in the Economy and People advisors.</p>
      <h4>What is missing, and why</h4>
      <p>Two panels say "not published" rather than showing a borrowed number: a city's own output (India publishes
      output for states, not for cities or districts) and the sector mix of a state's domestic product. The census
      is 2011 and there is no census after it, so every population figure here is labelled 2011.</p>`,
    Sources: () => `
      ${h2("pedia", "📖", "Sources")}
      ${data.sources.map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${esc(s.publisher)} · ${esc(s.license)}${s.vintage ? " · " + esc(s.vintage) : ""} ·
        <a href="${esc(s.homepage)}" target="_blank" rel="noopener">homepage</a></span></p>
        <table>
          <thead><tr><th>URL</th><th>Retrieved · Size</th><th>SHA-256</th></tr></thead>
          <tbody>${(s.files || []).map((f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${((f.bytes || 0) / 1e6).toFixed(1)} MB</td><td><code>${esc(f.sha256 || "")}</code></td></tr>`).join("")}</tbody>
        </table>`).join("")}`,
  };

  const show = (name) => {
    if (!pages[name]) name = "About this map";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">Almanac</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(p)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "About this map") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
