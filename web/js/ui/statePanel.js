import { css } from "../color.js";
import { esc, popShort } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, amenities, industries, gdpRow, popLine, growthSpan, showPanel } from "./infoPanel.js";

/**
 * Opens the panel for state `idx` (index into world.json states / states.json).
 * ctx: {w, nation, states (states.json or null), cities, onClose, onPedia, onCity(city)}
 */
export function openStatePanel(idx, ctx) {
  const { w, nation } = ctx;
  const n = nation?.nation || {};
  const geo = w.raw.states[idx] || {};
  // states.json is in the same order as world.json states; fall back to matching by code.
  let st = ctx.states?.[idx];
  if (st && geo.code && st.code && st.code !== geo.code) st = ctx.states.find((s) => s.code === geo.code);
  st = st || { ...geo };
  const name = st.name || geo.name || "State";
  // The short code is the ISO 3166-2:IN subdivision code (Mizoram "MZ", Uttarakhand "UK", Dadra and
  // Nagar Haveli and Daman and Diu "DH"). The publisher's own shapeISO in geo.code is a different
  // scheme (Mizoram "IN-MA"), so it is never shown here under an ISO label.
  const abbr = st.abbr || geo.abbr || "";
  const count = ctx.states?.length || w.raw.states.length;

  const cities = (ctx.cities || []).filter((c) => (c.states || []).includes(abbr)).slice(0, 8);
  const cityRows = cities.length
    ? `<div class="city-list">${cities
        .map((c) => {
          const multi = (c.states || []).length > 1 ? `<span class="muted"> · ${esc(c.states.join("–"))}</span>` : "";
          return `<button class="city-row" data-city="${esc(c.id)}" title="${esc(c.full || c.name)}">
            <span class="cr-name">${isCapital(c) ? "★ " : ""}${esc(c.name)}${multi}</span>
            <span class="cr-pop">${popShort(c.population)}</span><span class="cr-go" aria-hidden="true">›</span></button>`;
        })
        .join("")}</div>`
    : `<p class="muted">This data build has no cities yet, so none are listed here.</p>`;

  const hasEcon = st.population != null || st.yields;
  // The ranks come from states.json, and a rank is only shown where a yield tile carries one. Without them there
  // is no ranking on the panel, so the foot must not promise one.
  const hasRanks = !!(st.yields && st.ranks && Object.keys(st.ranks).length);
  // The source line needs nation.json (the vintage); without it there is no source to cite.
  const source = nation ? `Source: ${esc(nation.vintage || "")}${nation.gdp_vintage ? `; GDP: ${esc(nation.gdp_vintage)}` : ""}. ` : "";
  showPanel({
    kind: "state",
    stripe: css(w.stateColor[idx] || [190, 190, 190]),
    title: name,
    sub: `${esc(abbr)} · ISO 3166-2:IN`,
    headExtra: hasEcon ? popLine(st, growthSpan(st, n)) : "",
    sections: [
      st.yields && { title: "Yields · rank among states", html: `<div class="yield-grid">${yieldGrid(nation, st.yields, st.ranks, count)}</div>` },
      hasEcon && { title: "Amenities &amp; Housing", html: amenities(st, n) + gdpRow(st) },
      st.jobs && { title: "Top industries · where people work", html: industries(st, nation, 8) },
      { title: cities.length ? "Biggest cities" : "Cities", html: cityRows },
      !hasEcon && { title: "Data", html: `<p class="muted">State statistics are not in this data build (states.json is missing).</p>` },
    ],
    foot: `${source}${hasRanks ? `Ranks are among the ${count} mapped states and union territories (1 = largest).` : ""}`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-city]").forEach((b) => {
        b.onclick = () => {
          const c = ctx.cities.find((x) => x.id === b.dataset.city);
          if (c) ctx.onCity(c);
        };
      });
    },
  });
}
