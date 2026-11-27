// Commerce advisor ("Master of Trade"): India's ports and airports, and the cargo they handle.
//
// India publishes no public origin–destination freight matrix, so there are no city-to-city trade arcs here:
// what a port handles is the trade India's own figures record.
import { esc, fin, el as mk } from "../core/util.js";
import { int, count3 } from "../core/fmt.js";
import { barList, stackedBars, swatchLegend, sizeLegend } from "../core/charts.js";
import { section, tiles, segmented, sourcesHtml } from "../core/view.js";
import { focusPoint } from "../core/frame.js";

const PORT_COLOR = "#4f9ad6", AIR_COLOR = "#e6cf86";

export async function mount(ctx) {
  const { app, el, link, data } = ctx;
  const [trade, infra] = await Promise.all([
    app.loadData("trade").catch(() => null),
    app.loadData("infrastructure").catch(() => null),
  ]);
  if (!trade && !infra) {
    el.innerHTML = `<p class="adv-empty pad">The ports, airports and trade files are not built in this build, so the Master of Trade has nothing to report yet. India's port traffic (Ministry of Ports, Shipping and Waterways) and airport traffic (Airports Authority of India) come with the next data drop.</p>`;
    return {};
  }
  const ports = (infra?.ports || []).map((p) => ({ ...p, key: `p${p.id ?? p.name}` }));
  const airports = (infra?.airports || []).map((a) => ({ ...a, key: `a${a.id ?? a.name}` }));
  const topPort = ports.slice().sort((a, b) => (b.tons || 0) - (a.tons || 0))[0];
  const topAir = airports.slice().sort((a, b) => (b.passengers ?? b.enplanements ?? 0) - (a.passengers ?? a.enplanements ?? 0))[0];
  // --- headline -------------------------------------------------------------------------------------------------
  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Busiest port", value: topPort ? `${count3(topPort.tons)} t` : "–", sub: topPort ? topPort.name : "" },
    { label: "Busiest airport", value: topAir ? count3(topAir.passengers ?? topAir.enplanements) : "–", sub: topAir ? topAir.name : "" },
    { label: "Ports mapped", value: int(ports.length), sub: "infrastructure.json" },
  ]) + `<p class="adv-callout">India publishes no public freight origin–destination matrix, so this advisor shows what its ports and airports handle rather than arcs between cities.</p>`);

  // --- ports ------------------------------------------------------------------------------------------------------
  let portBars = null, portBubbles = null;
  if (ports.length) {
    const pBody = section(el, {
      title: "Ports",
      note: "Major ports by cargo tonnage. Each bar splits a port's tonnage into domestic cargo, imports and exports.",
    });
    const PK = [{ key: "domestic", label: "Domestic", color: "#8fcbb8" }, { key: "imports", label: "Imports", color: "#4f9ad6" }, { key: "exports", label: "Exports", color: "#d9a457" }];
    const portHover = (p) => {
      link.hover(p ? { cells: new Set(p.cell != null ? [p.cell] : []), label: p.name } : null);
      portBubbles?.setHot(p ? p.key : null);
    };
    portBars = stackedBars(pBody, {
      rows: ports.slice(0, 15).map((p) => ({ key: p.key, label: p.name, sub: p.state, parts: { domestic: p.domestic, imports: p.imports, exports: p.exports }, total: p.tons, text: `${count3(p.tons)} t` })),
      keys: PK, fmt: (x) => `${count3(x)} t`, ariaLabel: "Busiest ports by tonnage",
      onHover: (x) => portHover(x ? ports.find((p) => p.key === x.row.key) : null),
      onClick: (x) => flyTo(ports.find((p) => p.key === x.row.key)),
    });
    pBody.insertAdjacentHTML("beforeend", swatchLegend(PK) + `<p class="adv-note">The ${int(ports.length)} principal ports in this build. Tonnage is what the port handled, not what the country produced.</p>`);
  }

  // --- airports ----------------------------------------------------------------------------------------------------
  let airBars = null, airBubbles = null;
  if (airports.length) {
    const aBody = section(el, { title: "Airports", note: "Major airports by passengers handled." });
    let aMode = "pax";
    const aHost = mk("div");
    segmented(aBody, { label: "Rank by", value: aMode, options: [{ value: "pax", label: "Passengers" }, { value: "cargo", label: "Cargo" }], onChange: (x) => { aMode = x; drawAir(); } });
    aBody.appendChild(aHost);
    const airHover = (a) => {
      link.hover(a ? { cells: new Set(a.cell != null ? [a.cell] : []), label: `${a.name}` } : null);
      airBubbles?.setHot(a ? a.key : null);
    };
    function drawAir() {
      aHost.innerHTML = "";
      const k = aMode === "pax" ? "passengers" : "cargo_tonnes";
      const list = airports.filter((a) => fin(a[k] ?? a.enplanements)).sort((a, b) => (b[k] ?? b.enplanements) - (a[k] ?? a.enplanements)).slice(0, 15);
      airBars = barList(aHost, {
        rank: true, ariaLabel: aMode === "pax" ? "Busiest airports by passengers" : "Busiest cargo airports",
        rows: list.map((a) => ({
          key: a.key, label: a.name, full: a.name, value: a[k] ?? a.enplanements,
          text: aMode === "pax" ? count3(a[k] ?? a.enplanements) : `${count3(a[k] ?? a.enplanements)} t`,
          sub: `${a.state || ""}`, color: AIR_COLOR,
        })),
        onHover: (r) => airHover(r ? airports.find((a) => a.key === r.key) : null),
        onClick: (r) => flyTo(airports.find((a) => a.key === r.key)),
      });
    }
    drawAir();
  }

  // --- the cargo ports handle ------------------------------------------------------------------------------------------
  if (trade?.flows?.length || trade?.routes?.length) {
    const flows = trade.flows || trade.routes || [];
    const tBody = section(el, { title: "What the cargo is", note: "The commodities the ports handle. India publishes no public origin–destination matrix, so this is what moves through the ports, not where it came from." });
    const host = mk("div");
    tBody.appendChild(host);
    const list = flows.slice().sort((a, b) => (b.value ?? 0) - (a.value ?? 0)).slice(0, 15);
    barList(host, {
      rank: true, ariaLabel: "Cargo by commodity",
      rows: list.map((f) => ({
        key: f.id ?? f.commodity ?? f.name, label: f.commodity ?? f.name, value: f.value ?? f.tonnes ?? null,
        text: count3(f.value ?? f.tonnes ?? 0),
      })),
      onHover: () => link.hover(null),
    });
  }

  // --- on the map -------------------------------------------------------------------------------------------------------
  const mBody = section(el, { title: "On the map" });
  let show = "both";
  segmented(mBody, {
    label: "Show", value: show,
    options: [{ value: "both", label: "Ports & airports" }, { value: "ports", label: "Ports" }, { value: "air", label: "Airports" }, { value: "none", label: "None" }],
    onChange: (x) => { show = x; drawSites(); },
  });
  const sizeBox = mk("div");
  mBody.appendChild(sizeBox);
  if (ports.length) {
    portBubbles = ctx.bubbles("ports", {
      rMax: 20, alpha: 0.5,
      tip: (b) => `<b>${esc(b.it.name)}</b><br>Port · <b>${count3(b.it.tons)} t</b>${b.it.year ? ` (${b.it.year})` : ""}`,
      onHover: (b) => portBars?.setHot(b ? b.key : null),
      onClick: (b) => { portBars?.setHot(b.key); flyTo(b.it); },
    });
  }
  if (airports.length) {
    airBubbles = ctx.bubbles("airports", {
      rMax: 16, alpha: 0.5,
      tip: (b) => `<b>${esc(b.it.name)}</b><br><b>${count3(b.it.passengers ?? b.it.enplanements)}</b> passengers`,
      onHover: (b) => airBars?.setHot(b ? b.key : null),
      onClick: (b) => { airBars?.setHot(b.key); flyTo(b.it); },
    });
  }
  function drawSites() {
    const pMax = Math.max(1, ...ports.map((p) => p.tons || 0));
    const aMax = Math.max(1, ...airports.map((a) => (a.passengers ?? a.enplanements) || 0));
    portBubbles?.set(show === "both" || show === "ports" ? ports.filter((p) => fin(p.tons)).map((p) => ({ key: p.key, x: p.x, y: p.y, value: p.tons, color: PORT_COLOR, it: p })) : [], { vMax: pMax });
    airBubbles?.set(show === "both" || show === "air" ? airports.filter((a) => fin(a.passengers ?? a.enplanements)).map((a) => ({ key: a.key, x: a.x, y: a.y, value: a.passengers ?? a.enplanements, color: AIR_COLOR, it: a })) : [], { vMax: aMax });
    sizeBox.innerHTML = (show === "both" || show === "ports" ? sizeLegend([10e6, 100e6], (x) => 20 * Math.sqrt(x / pMax), (x) => `${count3(x)} t`, "Ports (blue): tonnage") : "")
      + (show === "both" || show === "air" ? sizeLegend([1e6, 20e6], (x) => 16 * Math.sqrt(x / aMax), (x) => count3(x), "Airports (gold): passengers") : "");
  }
  drawSites();

  function flyTo(r) {
    if (!r) return;
    focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["osm_vector"], [
    "Tonnage and passenger figures are what the port or airport handled in the year the source publishes.",
    "India publishes no public freight origin–destination matrix, so this advisor shows port cargo flows, not city-to-city arcs.",
  ]));

  return {
    onMapHover(h) {
      void h;
    },
  };
}
