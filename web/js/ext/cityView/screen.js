// The city screen: a docked dashboard (a bottom sheet on phones) with the header (and its city-type badge),
// People (the census's figures for the city), Districts (the city's member districts), Economy, Workforce,
// Resources and Compare. Plain HTML strings + inline SVG charts; render(el, model, handlers) fills `el`.
import { esc, int, pct } from "../../format.js";
import { compact, crore, rupee, popShort, yieldValue } from "./fmt.js";
import { icon, glyph } from "../../ui/icon.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { sparkline, meter, bar } from "./charts.js";
import { popSeries, rankCount, resourceValue, LAND } from "./model.js";
import { citizensHtml, mountCitizens } from "./citizens.js";

const TABS = [
  ["citizens", "People", "pop"],
  ["districts", "Districts", "l-developed"],
  ["economy", "Economy", "y-gold"],
  ["workforce", "Workforce", "y-production"],
  ["resources", "Resources", "resources"],
  ["compare", "Compare", "layers"],
];

const signed = (g, d = 1) => (g == null ? "–" : `${g >= 0 ? "+" : "−"}${Math.abs(g * 100).toFixed(d)}%`);
const rankCache = new WeakMap();
function countOf(cities, key) {
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  if (!m.has(key)) m.set(key, rankCount(cities, key));
  return m.get(key);
}

function rankBadge(rank, of, label, tip) {
  if (rank == null) return "";
  const tier = rank <= 10 ? "gold" : rank <= 50 ? "silver" : "bronze";
  return `<div class="cv-rank ${tier}" title="${esc(tip || `${label}: #${rank} of ${of} cities (1 = highest)`)}">
    <span class="cv-medal">#${rank}</span><span class="cv-rank-l">${esc(label)}</span></div>`;
}

function medallion(id, fallback, bg, size = 18) {
  return `<span class="cv-med" style="--bg:${esc(bg)}">${icon(id, fallback, { size })}</span>`;
}

// --- header --------------------------------------------------------------------------------------------------------
function header(m) {
  const c = m.city, n = m.nation?.nation || {};
  const cities = m.cityList;
  const col = css(m.stateRGB);
  const chips = m.states.map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="Open ${esc(s.name)}">${esc(s.abbr)}</button>`
    : `<span class="chip">${esc(s.abbr)}</span>`)).join("");
  const st = m.share?.state || null;
  const g = Number.isFinite(c.growth) ? c.growth : null;
  const yrs = Array.isArray(c.growth_years) ? c.growth_years : null;
  const growth = g == null ? "" : `<span class="cv-growth ${g >= 0 ? "good" : "bad"}" title="Population change ${yrs ? `${yrs[0]}–${yrs[1]}` : ""}, Census of India. India: ${signed(n.growth)}">${g >= 0 ? "▲" : "▼"} ${Math.abs(g * 100).toFixed(1)}%${yrs ? ` <small>since ${yrs[0]}</small>` : ""}</span>`;
  const r = c.ranks || {};
  const N = (k) => countOf(cities, k);
  const kind = c.mr && c.mr === c.id ? "Metropolitan region" : "Urban agglomeration";
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="Close the City View (Esc)" title="Back to the map (Esc)">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">City View · ${kind}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true"><span>${esc(popShort(c.population))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="National capital">★</span> ` : ""}${esc(c.name)}</h2>
        <div class="cv-full">${esc(c.full || "")}</div>
        <div class="cv-typeslot" data-ctype></div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"><span class="lbl">${icon("pop", "👥", { size: 13 })} Population · 2011</span><b>${int(c.population)}</b>${growth}</div>
      <div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} ${st ? `${esc(st.name)} GSDP` : "State GSDP"}</span><b>${crore(st?.gdp)}</b>${
        st?.per_capita != null ? `<span class="cv-sub">${rupee(st.per_capita)} a head</span>` : ""}</div>
    </div>
    <div class="cv-ranks" aria-label="Ranks among ${cities.length} cities">
      ${rankBadge(r.population, N("population"), "Population")}
      ${rankBadge(r.food, N("food"), "Food workers")}
      ${rankBadge(r.production, N("production"), "Other workers")}
    </div>
  </header>
  <nav class="cv-tabs" aria-label="City View sections">
    ${TABS.map(([id, label, ic]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${label}</span></button>`).join("")}
  </nav>`;
}

// --- people ------------------------------------------------------------------------------------------------------
function citizens(m) {
  const c = m.city, n = m.nation?.nation || {};
  const series = popSeries(c);
  const ch = series.length >= 2 ? series.at(-1).value / series[0].value - 1 : null;
  const multi = m.tiles.length > 1;
  const tilesNote = multi
    ? `On the map each metro hex shows <b>≈ residents</b> (district population density × hex area, an estimate) and its
       <b>main land use</b> (share of the hex's land)${m.residentsSum > 0
        ? `. Together the ${m.tiles.length} hexes hold about ${compact(m.residentsSum)} people by that estimate` : ""}.`
    : `This metro fits inside one map hex (about ${compact(m.hexArea)} km²), shown with its city.`;
  const workers = m.workers || [];
  const empShare = c.employed != null && c.population > 0 ? c.employed / c.population : null;
  return `
  <section class="cv-sec" id="cv-citizens" data-sec="citizens" aria-labelledby="cv-h-citizens">
    <h3 id="cv-h-citizens">${icon("pop", "👥", { size: 15 })}People</h3>
    <div class="cv-citizens" data-citizens>${citizensHtml(m)}</div>
    <h4 class="cv-h4">Population</h4>
    <div class="cv-card">
      <div class="cv-card-h"><span>Population${series.length ? ` ${series[0].year}–${series.at(-1).year}` : " · Census 2011"}</span>${
        ch != null ? `<span class="${ch >= 0 ? "good" : "bad"}">${signed(ch)}</span>` : ""}</div>
      ${series.length >= 2
        ? sparkline(series, { fmt: (v) => popShort(v), title: `Population of ${c.name} by year` })
        : `<p class="muted cv-note">The Census of India counts people once, in 2011. There is no second year, so no trend can be drawn.</p>`}
      <p class="cv-note">Census of India 2011: the urban agglomeration's population on its own borders.</p>
    </div>
    <div class="cv-stats">
      <div class="cv-stat">
        <div class="cv-stat-top"><span class="sl">${icon("y-production", "⚙️", { size: 14 })}Workers</span>
          <span class="sv"><b>${c.employed != null ? int(c.employed) : "–"}</b><small>${empShare != null ? `${pct(empShare)} of residents` : "not published for this city"}</small></span></div>
        ${meter(c.employed, null, c.population, null)}
      </div>
      <div class="cv-stat">
        <div class="cv-stat-top"><span class="sl">${icon("pop", "👥", { size: 14 })}Share of ${esc(m.share?.abbr || "the state")}</span>
          <span class="sv"><b>${m.share?.ofState != null ? pct(m.share.ofState, 2) : "–"}</b><small>of the state's people</small></span></div>
        ${meter(m.share?.ofState ?? null, null, 1, null)}
      </div>
      <div class="cv-stat">
        <div class="cv-stat-top"><span class="sl">${icon("pop", "👥", { size: 14 })}Share of India</span>
          <span class="sv"><b>${m.share?.ofNation != null ? pct(m.share.ofNation, 2) : "–"}</b><small>of the country's people</small></span></div>
        ${meter(m.share?.ofNation ?? null, null, 1, null)}
      </div>
      <div class="cv-stat">
        <div class="cv-stat-top"><span class="sl">${icon("unemployment", "😐", { size: 14 })}Unemployment</span>
          <span class="sv"><b>${n.unemployment != null ? pct(n.unemployment) : "–"}</b><small>India, PLFS 2023-24</small></span></div>
        ${meter(n.unemployment ?? null, null, 0.2, "low")}
      </div>
    </div>
    <div class="cv-legend-tiles">${tileLegend(m)}<p>${tilesNote}</p></div>
  </section>`;
}

function tileLegend(m) {
  const counts = new Map();
  for (const t of m.tiles) if (t.land) counts.set(t.land.key, (counts.get(t.land.key) || 0) + 1);
  return `<div class="cv-tl">${LAND.filter((g) => counts.has(g.key)).map((g) =>
    `<span class="cv-tl-i"><i style="background:${esc(m.landColor(g.key))}"></i>${esc(g.label)} <small>${counts.get(g.key)}</small></span>`).join("")}</div>`;
}

/** The city's member districts: the administrative districts the census's urban agglomeration is built from. */
export function districtsTable(m, data) {
  const c = m.city;
  const want = new Set(c.districts || []);
  if (!data || !Array.isArray(data.rows)) return `<p class="muted cv-note">The district table is not available.</p>`;
  if (!want.size) return `<p class="muted cv-note">This city has no member districts on the map.</p>`;
  const col = Object.fromEntries(data.columns.map((k, j) => [k, j]));
  const rows = data.rows.filter((r) => want.has(r[col.district_code])).sort((a, b) => (b[col.population] || 0) - (a[col.population] || 0));
  if (!rows.length) return `<p class="muted cv-note">No district rows for this city.</p>`;
  const maxPop = rows[0][col.population] || 1;
  const show = rows.slice(0, 8);
  const vint = data.vintage ? esc(data.vintage) : "Census of India 2011";
  return `<div class="cv-ctable" role="table" aria-label="Member districts">
    <div class="cv-cr cv-cr-h" role="row"><span role="columnheader">District</span><span role="columnheader">People</span><span role="columnheader">/km²</span></div>
    ${show.map((r) => `<div class="cv-cr" role="row">
      <span role="cell" class="cv-cn">${esc(r[col.name])} <small>${esc(r[col.state])}</small>${bar(r[col.population] / maxPop, "var(--sc, #c9a45c)")}</span>
      <span role="cell">${compact(r[col.population])}</span><span role="cell">${r[col.density] != null ? int(r[col.density]) : "–"}</span></div>`).join("")}
    ${rows.length > show.length ? `<p class="muted cv-note">and ${rows.length - show.length} more.</p>` : ""}
    <p class="cv-note">${esc(vint || "Census of India 2011")}.</p>
  </div>`;
}

// --- districts -----------------------------------------------------------------------------------------------------
function districts(m) {
  return `
  <section class="cv-sec" id="cv-districts" data-sec="districts" aria-labelledby="cv-h-districts">
    <h3 id="cv-h-districts">${icon("l-developed", "🏙", { size: 15 })}Districts</h3>
    <div class="cv-card">
      <div class="cv-card-h"><span>Member districts</span></div>
      <div class="cv-member-districts" data-member-districts><p class="muted cv-note">Loading districts…</p></div>
    </div>
    <p class="muted cv-note">The census's own administrative districts, with their 2011 population and density. India publishes no equivalent of the industry districts an American city screen draws from employment counts, so this city has no specialisation districts to show.</p>
  </section>`;
}

// --- economy -------------------------------------------------------------------------------------------------------
function economy(m) {
  const c = m.city, nat = m.nation || {}, n = nat.nation || {};
  const st = m.share?.state || null;
  const r = c.ranks || {};
  const cities = m.cityList;
  const perCap = st?.per_capita ?? null;
  const yields = (nat.yields || []).map((y) => {
    const v = c.yields?.[y.key];
    const rk = r[y.key];
    return `<div class="cv-yield" style="--yc:${esc(y.color)}" title="${esc(y.label)}: ${esc(y.description || "")}">
      <div class="ico">${glyph(y, 20)}</div><div class="val">${yieldValue(y, v)}</div>
      <div class="lbl">${esc(y.key === "gold" ? "GSDP" : y.label)}</div>
      ${rk != null ? `<div class="rk">#${rk} <small>of ${countOf(cities, y.key)}</small></div>` : ""}</div>`;
  }).join("");
  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-gold", "💰", { size: 15 })}Economy</h3>
    <div class="cv-gdp">
      <div><span class="lbl">${esc(st?.name || "State")} GSDP</span><b>${crore(st?.gdp)}</b>${st?.gsdp_financial_year ? `<small>${esc(st.gsdp_financial_year)}</small>` : ""}</div>
      <div><span class="lbl">Per person</span><b>${rupee(perCap)}</b>${
        n.per_capita != null ? `<small class="${perCap >= n.per_capita ? "good" : "bad"}">India ${rupee(n.per_capita)}</small>` : ""}</div>
      <div><span class="lbl">Share of state GDP</span><b>–</b><small>no city-level output is published</small></div>
    </div>
    <div class="cv-gdp">
      <div><span class="lbl">Share of national GDP</span><b>–</b><small>no city-level output is published</small></div>
      <div><span class="lbl">Share of state people</span><b>${m.share?.ofState != null ? pct(m.share.ofState, 2) : "–"}</b><small>${esc(m.share?.abbr || "")}</small></div>
      <div><span class="lbl">Share of India's people</span><b>${m.share?.ofNation != null ? pct(m.share.ofNation, 2) : "–"}</b><small>Census 2011</small></div>
    </div>
    <h4 class="cv-h4">Yields <span class="muted">rank among the cities</span></h4>
    <div class="cv-yields">${yields}</div>
    <p class="cv-note">India publishes no output figure for a city and no split of a state's output by industry, so the state's own domestic product is shown and the city's share of it is left empty rather than guessed. The yields are the census's and MoSPI's own measures: cultivators and agricultural labourers (Food), other workers (Production), state domestic product (Gold), higher-education institutions (Science).</p>
  </section>`;
}

// --- workforce -----------------------------------------------------------------------------------------------------
function workforce(m) {
  const rows = m.workers || [];
  const cards = rows.map((d) => `
      <div class="cv-bld" title="${esc(d.label)}: ${int(d.count)} workers (${pct(d.share)} of the city's main workers)">
      ${medallion(d.icon, "•", d.color, 17)}
      <div class="cv-bld-t"><span class="cv-bld-n">${esc(d.short)}</span>
        <span class="cv-bld-v">${compact(d.count)} <small>${pct(d.share, 1)}</small></span></div>
    </div>`).join("");
  const divs = (m.divisions || []).slice().sort((a, b) => b.share - a.share);
  const divRows = divs.map((d) => `
      <div class="cv-bld" title="${esc(d.label)}: ${pct(d.share)} of India's usually working persons">
      <div class="cv-bld-t"><span class="cv-bld-n">${esc(d.code)} · ${esc(d.label)}</span>
        <span class="cv-bld-v">${pct(d.share, 1)}</span></div>
    </div>`).join("");
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${icon("y-production", "⚙️", { size: 15 })}Workforce</h3>
    ${rows.length
      ? `<p class="cv-lead">The census's main workers in ${esc(m.city.name)}, by its own categories. A main worker worked for most of the year; marginal workers are counted separately and are not in these rows.</p>
    <div class="cv-blds">${cards}</div>`
      : `<p class="muted cv-note">The Census of India published no main-worker figures for ${esc(m.city.name)}, so there is no workforce breakdown to show.</p>`}
    <h4 class="cv-h4">What India works on</h4>
    <p class="cv-lead">The share of usually working persons in each NIC-2008 division, for India as a whole (PLFS 2023-24). PLFS publishes no urban-agglomeration breakdown, so this is the country's mix and never the city's.</p>
    <div class="cv-blds">${divRows}</div>
    <p class="cv-note">Census of India 2011 for the city's workers; Periodic Labour Force Survey 2023-24 for the national divisions. A division with no sample in the survey year is left empty, never counted as zero.</p>
  </section>`;
}

// --- resources -----------------------------------------------------------------------------------------------------
function resources(m) {
  const list = m.sites.map((s, k) => {
    const t = s.type;
    const val = resourceValue(s.item, t, compact);
    return `<button type="button" class="cv-site" data-site="${k}" title="Fly to ${esc(s.item.name)}">
      <span class="cv-med" style="--bg:${esc(t?.color || "#3a4a5e")}">${glyph(t, 16)}</span>
      <span class="cv-site-t"><b>${esc(s.item.name)}</b><small>${esc(t?.name || s.item.type)}${s.item.state ? ` · ${esc(s.item.state)}` : ""}</small>
        ${s.item.detail ? `<small class="cv-site-d">${esc(s.item.detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const mw = m.sites.filter((s) => s.type?.unit === "MW").reduce((a, s) => a + (s.item.value || 0), 0);
  const summary = m.sites.length
    ? `<p class="cv-lead">${m.sites.length} mapped site${m.sites.length === 1 ? "" : "s"}${
      mw ? ` · ${mw >= 1000 ? `${(mw / 1000).toFixed(1)} GW` : `${Math.round(mw)} MW`} of mapped generating capacity` : ""}. Click one to fly there.</p>`
    : `<p class="muted cv-note">No mapped resource sites in this metro. Only large sites are mapped (each type has a size threshold).</p>`;
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${icon("resources", "⛏️", { size: 15 })}Resources</h3>
    ${summary}
    <div class="cv-sites">${list}</div>
    ${m.sites.length ? `<p class="cv-note">Sites whose hex centre lies in one of the metro's districts. Mapped sites only, not the metro's full capacity.</p>` : ""}
  </section>`;
}

// --- compare -------------------------------------------------------------------------------------------------------
const COMPARE = {
  size: [
    ["Population", (c) => c.population, (v) => popShort(v)],
    ["Workers", (c) => c.employed, (v) => compact(v)],
    ["Food workers", (c) => c.yields?.food, (v) => compact(v)],
    ["Other workers", (c) => c.yields?.production, (v) => compact(v)],
  ],
  work: [
    ["Literacy", (c) => c.literacy, (v) => pct(v)],
    ["Workers", (c) => c.employed, (v) => compact(v)],
    ["People", (c) => c.population, (v) => popShort(v)],
  ],
};

export function compareTable(m, set = "size") {
  const rows = [m.city, ...m.peers];
  const cols = COMPARE[set] || COMPARE.size;
  const max = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0))) || 1);
  return `<div class="cv-cmp" role="table" aria-label="${esc(m.city.name)} and its peers">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">City</span>${cols.map(([l]) => `<span role="columnheader">${esc(l)}</span>`).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0 ? `<b class="cv-cmp-n">${esc(c.name)}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="Open ${esc(c.full || c.name)} in the City View">${esc(c.name)}</button>`}<small>${esc((c.states || []).join("–"))}</small></span>
      ${cols.map(([, f, fmt], j) => {
        const v = f(c);
        const col = v != null && v < 0 ? "#f08a6a" : k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"><em>${v == null ? "–" : esc(fmt(v))}</em>${bar(v == null ? 0 : Math.abs(v) / max[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div>`;
}

function compare(m) {
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}Compare</h3>
    <p class="cv-lead">The ${m.peers.length} cities closest in population. Click one to open it.</p>
    <div class="cv-seg" role="group" aria-label="Metrics">
      <button type="button" data-set="size" aria-pressed="true">People &amp; work</button>
      <button type="button" data-set="work" aria-pressed="false">Literacy</button>
    </div>
    <div data-compare>${compareTable(m, "size")}</div>
  </section>`;
}

function footer(m) {
  const nat = m.nation || {};
  return `<div class="cv-foot">Sources: ${esc(nat.vintage || "2011 census")}${nat.gdp_vintage ? `; GSDP: ${esc(nat.gdp_vintage)}` : ""}; the Census of India 2011 for people and workers; MoSPI's state domestic product; the Periodic Labour Force Survey. Ranks are among all ${m.cityList.length} cities on the map.
    <a href="#" data-pedia>Almanac ›</a></div>`;
}

/**
 * Fill the dock. handlers: {onClose, onState(idx), onPeer(id), onSite(site), onSiteHover(site|null), onPedia,
 * loadDistricts() → Promise<districts.json|null>, loadData(name) → Promise<data|null>}.
 */
/**
 * Scrolls the dock to a section (its tab id, e.g. "districts"). The member districts arrive later and change the
 * heights above, so the section is re-aligned as they do, for up to 4 s or until the user scrolls themselves.
 */
export function goToSection(el, id) {
  const sec = el?.querySelector(`[data-sec="${id}"]`);
  if (!sec) return false;
  const align = () => {
    const nav = el.querySelector(".cv-tabs");
    el.scrollTop = Math.max(0, sec.offsetTop - (nav?.offsetHeight || 0) - 4);
    el.onscroll?.(); // the tab spy (a scroll event is not always sent for a programmatic jump)
  };
  align();
  let ro = null;
  const stop = () => {
    ro?.disconnect();
    ro = null;
    for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(t, stop);
  };
  for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(t, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  setTimeout(stop, 4000);
  return true;
}

export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + citizens(m) + districts(m) + economy(m) + workforce(m) + resources(m) + compare(m) + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  // Sites: hover lights the hex on the map, click flies there.
  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  // Compare: metric sets and peer links (delegated, the table is re-rendered).
  const cmp = el.querySelector("[data-compare]");
  el.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
    el.querySelectorAll("[data-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    cmp.innerHTML = compareTable(m, b.dataset.set);
  }));
  cmp.addEventListener("click", (e) => {
    const b = e.target.closest("[data-peer]");
    if (b) h.onPeer(b.dataset.peer);
  });

  // Tabs scroll to their section; the active tab follows the scroll position.
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secs = tabs.map((t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`));
  tabs.forEach((t, k) => (t.onclick = () => {
    const top = secs[k].offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    secs.forEach((s, j) => { if (s.offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = secs.length - 1;
    tabs.forEach((t, j) => t.classList.toggle("on", j === k));
  };
  el.onscroll = spy;
  spy();

  // The citizen figures: painted from the model's own census figures.
  const czHost = el.querySelector("[data-citizens]");
  mountCitizens(czHost, m);

  // Member districts arrive with districts.json (loaded once, on demand).
  const host = el.querySelector("[data-member-districts]");
  Promise.resolve(h.loadDistricts()).then((data) => {
    if (host.isConnected) host.innerHTML = districtsTable(m, data);
  }, () => { if (host.isConnected) host.innerHTML = `<p class="muted cv-note">The district table is not available.</p>`; });
}
