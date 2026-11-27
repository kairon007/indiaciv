// Culture advisor ("Keeper of Wonders"): India's religious composition (Census 2011, table C-01), the wonders of the
// land (UNESCO, national parks, protected monuments) and the disasters places endure.
import { esc, fin, el as mk, colorScale } from "../core/util.js";
import { int, count3 } from "../core/fmt.js";
import { barList, shareBar, histogram } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, segmented, mapPicker, sourcesHtml } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { lensByDistrict } from "../core/lenses.js";
import { frameBox, focusPoint } from "../core/frame.js";

const KIND = {
  natural: { label: "Natural", color: "#6aa84f" },
  cultural: { label: "Cultural", color: "#e0b54c" },
  university: { label: "Universities", color: "#4a86d6" },
  landmark: { label: "Landmarks", color: "#c46a4f" },
};
const RULE_TITLE = {
  world_heritage: "World Heritage sites", national_park: "National parks", sanctuary: "Sanctuaries",
  monument: "Protected monuments", university: "Universities", landmark: "Landmarks",
};
const DIS_COLOR = { flood: "#4f9ad6", cyclone: "#2fa4b8", drought: "#e8774a", earthquake: "#9a7bc9", heatwave: "#c9dcef", other: "#9a9aa8" };

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  const disastersP = app.loadData("disasters").catch(() => null); // lazy: only this advisor needs it
  const won = await app.loadData("wonders").catch(() => null);
  const { states: stLevel, districts } = data.levels;
  const lensFaith = app.lensById?.get("faith"), lensTrad = app.lensById?.get("faith_tradition");
  const lensDis = app.lensById?.get("disasters");

  // --- headline -------------------------------------------------------------------------------------------------
  const wonders = (won?.wonders || []).map((w) => ({ ...w, key: w.id }));
  const byKind = (k) => wonders.filter((w) => w.kind === k).length;
  const faithByDistrict = lensByDistrict(lensFaith, districts);
  const tradByDistrict = lensByDistrict(lensTrad, districts);
  const tileEl = mk("div");
  el.appendChild(tileEl);
  const drawTiles = (dis) => {
    tileEl.innerHTML = tiles([
      { label: "Wonders", value: won ? int(wonders.length) : "–", sub: won ? (() => { const byRule = (...ids) => wonders.filter((w) => ids.includes(w.rule)).length; return `${byRule("national_park", "sanctuary")} parks · ${byRule("monument")} monuments`; })() : "not in this build" },
      { label: "Faith lens", value: lensFaith ? "in build" : "not in build", sub: lensFaith ? "Census 2011, table C-01" : "the religion table arrives with the next drop" },
      dis?.national
        ? { label: "Disasters", value: int(dis.national.events), sub: dis.years?.join("–") || "" }
        : { label: "Districts with a faith figure", value: lensFaith ? int(faithByDistrict.size) : "–", sub: lensFaith ? "Census 2011" : "" },
    ]);
  };
  drawTiles(null);

  // --- map colour -----------------------------------------------------------------------------------------------
  const mapRow = mk("div", "adv-sec adv-mapsec");
  el.appendChild(mapRow);
  const picker = mapPicker(ctx, mapRow, {
    value: "terrain",
    options: [
      { value: "terrain", label: "Terrain", lens: () => null },
      ...(lensFaith ? [{ value: "faith", label: "Faith", lens: () => "faith" }] : []),
      ...(lensTrad ? [{ value: "trad", label: "Tradition", lens: () => "faith_tradition" }] : []),
      ...(lensDis ? [{ value: "dis", label: "Disasters", lens: () => "disasters" }] : []),
    ],
  });

  // --- wonders --------------------------------------------------------------------------------------------------
  let wonderBars = [];
  const bubbles = ctx.bubbles("wonders", {
    rMax: 9, minR: 9, alpha: 0.28,
    tip: (b) => `<b>${esc(b.it.name)}</b><br>${esc(RULE_TITLE[b.it.rule] || b.it.kind)} #${b.it.rank}`,
    onHover: (b) => { for (const w of wonderBars) w.setHot(b ? b.key : null); },
    onClick: (b) => flyTo(b.it),
  });
  if (won && wonders.length) {
    const wBody = section(el, {
      title: "Wonders",
      kicker: "Each chosen by a published rule",
      note: "Hover a wonder to find it on the map; click to fly there. Every UNESCO World Heritage property, every national park with a published boundary and the largest clusters of protected monuments.",
    });
    let kind = "all";
    segmented(wBody, {
      label: "Kind", value: kind,
      options: [{ value: "all", label: "All" }, ...Object.entries(KIND).filter(([k]) => byKind(k)).map(([k, v]) => ({ value: k, label: v.label }))],
      onChange: (v) => { kind = v; drawWonders(); },
    });
    const wHost = mk("div");
    wBody.appendChild(wHost);
    function drawWonders() {
      wHost.innerHTML = "";
      wonderBars = [];
      const vis = wonders.filter((w) => kind === "all" || w.kind === kind);
      for (const rule of won.rules || []) {
        const list = vis.filter((w) => w.rule === rule.id);
        if (!list.length) continue;
        wHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(RULE_TITLE[rule.id] || rule.id)}</h4><p class="adv-note adv-rule">${esc(rule.text)}</p>`);
        const host = mk("div");
        wHost.appendChild(host);
        const val = (w) => (w.kind === "university" ? w.metrics?.enrollment : w.kind === "natural" ? w.metrics?.visits : null);
        wonderBars.push(barList(host, {
          rank: !rule.curated, compact: true, ariaLabel: RULE_TITLE[rule.id] || rule.id,
          rows: list.map((w) => ({ key: w.key, label: w.short || w.name, full: w.name, sub: w.state, value: val(w), text: metricText(w), color: KIND[w.kind]?.color })),
          onHover: (r) => {
            const w = r ? wonders.find((x) => x.key === r.key) : null;
            link.hover(w ? { cells: new Set(w.cells && w.cells.length ? w.cells : w.cell != null ? [w.cell] : []), label: w.short || w.name } : null);
            bubbles.setHot(w ? w.key : null);
          },
          onClick: (r) => flyTo(wonders.find((x) => x.key === r.key)),
        }));
      }
      bubbles.set(vis.filter((w) => fin(w.x) && fin(w.y)).map((w) => ({ key: w.key, x: w.x, y: w.y, value: 1, color: KIND[w.kind]?.color || "#ccc", it: w })), { vMax: 1 });
    }
    drawWonders();
  } else {
    el.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">The wonders file is not built in this build: India's UNESCO World Heritage sites, national parks and protected monuments come with the next data drop.</p>`);
  }
  function flyTo(w) {
    if (!w) return;
    if (w.cells && w.cells.length > 2) {
      const b = app.highlightBounds({ cells: new Set(w.cells) });
      if (b) return frameBox(app, b, { pad: 60, maxScale: 3 });
    }
    focusPoint(app, w.x, w.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }

  // --- faith ----------------------------------------------------------------------------------------------------
  let faithStates = null;
  if (districts && lensTrad) {
    const fBody = section(el, { title: "Faith", kicker: "Census of India 2011, table C-01" });
    fBody.insertAdjacentHTML("beforeend", `<p class="adv-callout adv-caveat">${esc(lensTrad.note || lensFaith?.note || "")}</p>`);
    const cats = lensTrad.categories || [];
    const catByName = new Map(cats.map((c) => [c.name, c]));
    const popBy = new Map();
    for (const r of districts.rows) {
      const c = catByName.get(r.v.faith_tradition);
      if (c && fin(r.v.population)) popBy.set(c.id, (popBy.get(c.id) || 0) + r.v.population);
    }
    fBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Residents of districts where each community is the largest</h4>`);
    const tradRows = (id) => districts.rows.filter((r) => catByName.get(r.v.faith_tradition)?.id === id);
    shareBar(fBody, {
      parts: cats.map((c) => ({ key: c.id, label: c.name, value: popBy.get(c.id) || 0, color: c.color, text: `${count3(popBy.get(c.id) || 0)} people` })),
      onHover: (p) => link.hover(p ? rowsHighlight(districts, tradRows(p.key), { dim: true, label: p.label }) : null),
      onClick: () => picker.set("trad"),
    });
    fBody.insertAdjacentHTML("beforeend", `<p class="adv-note">"Largest" can be a plurality of a small share of residents. Click to colour the map by community.</p>`);
    let order = "most";
    const sRow = mk("div", "adv-row");
    fBody.appendChild(sRow);
    sRow.insertAdjacentHTML("beforeend", `<span class="adv-note" style="margin:0">Districts by adherents per 100 residents</span>`);
    segmented(sRow, { label: "Order", value: order, options: [{ value: "most", label: "Most" }, { value: "fewest", label: "Fewest" }], onChange: (v) => { order = v; drawFaith(); } });
    const sHost = mk("div");
    fBody.appendChild(sHost);
    const fColor = colorScale({ type: "seq", domain: [0, 100], ramp: lensFaith?.ramp });
    function drawFaith() {
      sHost.innerHTML = "";
      const list = districts.rows.filter((r) => fin(faithByDistrict.get(r.key)))
        .sort((a, b) => (order === "most" ? faithByDistrict.get(b.key) - faithByDistrict.get(a.key) : faithByDistrict.get(a.key) - faithByDistrict.get(b.key)))
        .slice(0, 10);
      faithStates = barList(sHost, {
        rank: true, compact: true, max: 100, ariaLabel: "Districts by adherents per 100 residents",
        rows: list.map((r) => ({ key: r.key, label: r.name, sub: r.sub, value: Math.min(100, faithByDistrict.get(r.key)), text: faithByDistrict.get(r.key).toFixed(0), color: fColor(faithByDistrict.get(r.key)) })),
        onHover: (x) => link.hover(x ? rowsHighlight(districts, [districts.byKey.get(x.key)], { dim: true }) : null),
        onClick: (x) => { picker.set("faith"); districts.focus(districts.byKey.get(x.key)); },
      });
    }
    drawFaith();
    fBody.insertAdjacentHTML("beforeend", `<p class="adv-note">The Census counts adherents by religious community, 2011: it counts who belongs to a community, not who attends a place of worship.</p>`);
  } else if (districts && lensFaith) {
    const fBody = section(el, { title: "Faith", kicker: "Census of India 2011, table C-01" });
    const rows = districts.rows.filter((r) => fin(faithByDistrict.get(r.key)));
    if (rows.length) {
      const hist = histogram(fBody, {
        values: rows.map((r) => ({ key: r.key, v: faithByDistrict.get(r.key) })), bins: 30, domain: [0, 100], height: 120,
        fmt: (v) => v.toFixed(0), unitLabel: "districts", label: "Histogram of district adherents per 100 residents",
        colorOf: (v) => colorScale({ type: "seq", domain: [0, 100], ramp: lensFaith.ramp })(v),
        onHover: (bin) => link.hover(bin ? rowsHighlight(districts, bin.keys.map((k) => districts.byKey.get(k)), { dim: true }) : null),
      });
      void hist;
    } else {
      fBody.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">No district carries a faith figure in this build.</p>`);
    }
  }

  // --- disasters (lazy) -----------------------------------------------------------------------------------------
  const dSec = section(el, { title: "Disasters", kicker: "NDMA and state declarations" });
  dSec.innerHTML = `<p class="adv-loading">Reading the disaster records…</p>`;
  const srcEl = mk("div");
  el.appendChild(srcEl);
  const drawSources = (dis) => {
    srcEl.innerHTML = sourcesHtml(data, [...(won?.sources || []), ...(dis?.sources || [])], [
      `Faith: ${esc(lensFaith?.note || "the Census counts adherents by religious community, 2011, not attendance.")}`,
      "A disaster declaration is an administrative act that unlocks relief, not a measure of damage.",
      "Park visits are counted differently by unit type, so parks are ranked only within their own rule.",
    ]);
  };
  drawSources(null);
  let dState = null, dDistrict = null;
  // The disaster records arrive after the rest of the dashboard is up (the view may be gone by then).
  disastersP.then((dis) => {
    if (!active()) return;
    if (!dis) dSec.innerHTML = `<p class="adv-empty">The disasters file is not built in this build: India's district and state disaster declarations come with the next data drop.</p>`;
    else drawDisasters(dis);
    drawTiles(dis);
    drawSources(dis);
  });

  function drawDisasters(D) {
    dSec.innerHTML = "";
    const types = D.types || [];
    const rows = (D.rows || []).map((r) => ({ ...r }));
    dSec.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(D.rule || "")}</p>`);
    if (types.length) {
      const tot = new Map();
      for (const r of rows) tot.set(r.type, (tot.get(r.type) || 0) + (r.count || 0));
      dSec.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Declarations by type</h4>`);
      shareBar(dSec, {
        parts: types.map((t) => ({ key: t.id, label: t.name, value: tot.get(t.id) || 0, color: DIS_COLOR[t.id] || "#999", text: int(tot.get(t.id) || 0) })),
        onHover: () => link.hover(null),
      });
    }
    if (!rows.length) {
      dSec.insertAdjacentHTML("beforeend", `<p class="adv-empty">No declarations in this build's file.</p>`);
      return;
    }
    dSec.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">By state</h4>`);
    dState = createTable(dSec, {
      caption: "Disasters by state", rank: true, maxHeight: 240, search: "Search states",
      rows: rows.map((r) => ({ ...r, row: stLevel.byKey.get(r.state) })),
      columns: [
        { key: "name", label: "State", align: "l", width: "minmax(0,1.4fr)", value: (r) => r.row?.name || r.state, html: (r) => `${esc(r.row?.name || r.state)}${r.row ? "" : ` <span class="sub">off map</span>`}` },
        { key: "count", label: "Declarations", value: (r) => r.count, text: (r) => int(r.count) },
      ],
      sort: { key: "count", dir: "desc" },
      onHover: (r) => link.hover(r?.row ? rowsHighlight(stLevel, [r.row], { dim: true }) : null),
      onClick: (r) => { if (r.row) stLevel.focus(r.row); },
    });
    if (districts) {
      dSec.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Most-declared districts</h4>`);
      dDistrict = createTable(dSec, {
        caption: "Districts by disaster declarations", rank: true, maxHeight: 240, search: "Search districts",
        rows: districts.rows.filter((r) => fin(r.v.disasters)),
        columns: [
          { key: "name", label: "District", align: "l", width: "minmax(0,1.6fr)", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
          { key: "disasters", label: "Declared", value: (r) => r.v.disasters, text: (r) => int(r.v.disasters) },
        ],
        sort: { key: "disasters", dir: "desc" },
        onHover: (r) => link.hover(r ? rowsHighlight(districts, [r]) : null),
        onClick: (r) => districts.focus(r),
      });
    }
  }

  return {
    onMapHover(h) {
      const c = h.cell >= 0 ? districts?.rowAtCell(h.cell) : null;
      dDistrict?.setHot(c ? c.key : null, false);
      void faithStates;
    },
    onEscape() {
      return false;
    },
  };
}

function metricText(w) {
  const mt = w.metrics || {};
  if (mt.enrollment != null) return `${int(mt.enrollment)} students`;
  if (mt.visits != null) return `${count3(mt.visits)} visits`;
  if (mt.area_km2 != null) return `${int(mt.area_km2)} km²`;
  return `rank #${w.rank}`;
}
