// Hover tooltips for the map-art layers (HTML strings; every data value is escaped). Each says where the number comes
// from and the caveat that matters for it (the trade arc is a drawing aid; curated landmarks are an editorial pick).
import { esc, compact, int } from "../../format.js";
import { WONDER_KINDS } from "../../render/art/sites.js";
import { MODE_STYLE } from "../../render/art/improvements.js";

const muted = (s) => `<span class="muted">${s}</span>`;
const num = (n, d = 1) => (n == null || !Number.isFinite(n) ? "–" : compact(n));
const sign = (x) => (x > 0 ? "+" : x < 0 ? "−" : "±");

// Rupees, in the units India counts in.
function rupees(n) {
  if (n == null || !Number.isFinite(n)) return "–";
  const a = Math.abs(n);
  if (a >= 1e7) return `₹${(n / 1e7).toFixed(2)} crore`;
  if (a >= 1e5) return `₹${(n / 1e5).toFixed(2)} lakh crore`;
  if (a >= 1e4) return `₹${(n / 1e4).toFixed(1)} thousand`;
  return `₹${int(n)}`;
}

const HUB_NAME = { L: "Large hub", M: "Medium hub", S: "Small hub", N: "Nonhub primary airport" };
const PORT_TYPE = { coastal: "Coastal port", river: "Inland river port", minor: "Minor port" };

export const tips = {
  port(p, m) {
    const yr = p.year ?? "";
    const lines = [
      `<b>${esc(p.name)}</b> ${muted(`${esc(PORT_TYPE[p.type] || "Port")}, ${esc(p.state || "")}`)}`,
      `#${esc(p.rank)} by tonnage · <b>${num(p.tons)}</b> tonnes${yr ? ` (${esc(yr)})` : ""}`,
    ];
    if (p.foreign != null || p.domestic != null) lines.push(`Foreign ${num(p.foreign)} · domestic ${num(p.domestic)}`);
    if (p.imports != null || p.exports != null) lines.push(`Imports ${num(p.imports)} · exports ${num(p.exports)}`);
    lines.push(muted("Ministry of Ports, Shipping and Waterways port traffic; placed at the port area's centre."));
    return lines.join("<br>");
  },
  airport(a) {
    const lines = [`<b>${esc(a.name || a.id)}</b> ${muted(esc([a.city, a.state].filter(Boolean).join(", ")))}`];
    lines.push(a.hub ? esc(HUB_NAME[a.hub] || a.hub) : "All-cargo airport");
    const pax = a.passengers ?? a.enplanements;
    if (pax != null) {
      let ch = "";
      const prev = a.passengers_prev ?? a.enplanements_prev;
      if (prev > 0) {
        const r = pax / prev - 1;
        ch = ` (${sign(r)}${Math.abs(r * 100).toFixed(1)}% on ${a.year - 1})`;
      }
      lines.push(`<b>${num(pax)}</b> passengers${a.year ? ` (${esc(a.year)})` : ""}${ch}`);
    }
    if (a.cargo_tonnes != null) lines.push(`All-cargo landed weight ${num(a.cargo_tonnes)} t`);
    lines.push(muted("Airports Authority of India traffic."));
    return lines.join("<br>");
  },
  wonder(x, m) {
    const k = WONDER_KINDS[x.kind]?.name || "Wonder";
    const rule = m.data.wonders?.rules?.find((r) => r.id === x.rule);
    const mt = x.metrics || {};
    const lines = [`<b>${esc(x.name)}</b> ${muted(esc([x.state].filter(Boolean).join("")))}`];
    if (x.kind === "university") {
      lines.push(`${esc(k)} · #${esc(x.rank)} by enrolment`);
      if (mt.enrollment != null) lines.push(`${int(mt.enrollment)} students${mt.enrollment_year ? ` (${esc(mt.enrollment_year)})` : ""}`);
    } else if (x.curated) {
      lines.push(`${esc(k)} · hand-picked (curated, not ranked by data)`);
      if (mt.visits != null) lines.push(`${num(mt.visits)} recreation visits${mt.year ? ` (${esc(mt.year)})` : ""}`);
      if (mt.area_km2 != null) lines.push(`${int(mt.area_km2)} km²`);
    } else {
      lines.push(`${esc(k)} · #${esc(x.rank)} by visits${mt.unit_type ? ` among ${esc(mt.unit_type === "National Park" ? "National Parks" : "other park units")}` : ""}`);
      if (mt.visits != null) lines.push(`<b>${num(mt.visits)}</b> recreation visits${mt.year ? ` (${esc(mt.year)})` : ""}`);
      if (mt.area_km2 != null) lines.push(`${int(mt.area_km2)} km²`);
    }
    if (rule?.text) lines.push(muted(esc(rule.text)));
    return lines.join("<br>");
  },
  route(rt, m) {
    const r = rt.route;
    const t = m.data.trade || {};
    const a = rt.a?.short || rt.a?.name || r.a, b = rt.b?.short || rt.b?.name || r.b;
    const modes = Object.entries(r.modes || {}).filter(([, v]) => v >= 0.05).sort((p, q) => q[1] - p[1])
      .map(([k, v]) => `${esc(MODE_STYLE[k]?.label || k)} ${Math.round(v * 100)}%`).join(" · ");
    const com = t.commodities?.[r.top_commodity];
    const lines = [
      `<b>${esc(a)} ⇄ ${esc(b)}</b> ${muted(`cargo flow #${esc(r.rank)}`)}`,
      `<b>${rupees((r.value ?? 0) * 1e7)}</b> of cargo a year, ${num(r.tonnes ?? r.tons)} tonnes${t.year ? ` (${esc(t.year)})` : ""}`,
    ];
    if (modes) lines.push(modes);
    if (com) lines.push(`Top commodity: ${esc(com)}`);
    lines.push(muted("India publishes no public origin–destination matrix: this is what the ports handle, not where the goods came from."));
    return lines.join("<br>");
  },
};
