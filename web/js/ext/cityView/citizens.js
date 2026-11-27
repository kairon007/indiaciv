// City View "Citizens" rows: the city's people as rows of small figures, drawn from the city's own census figures.
//
//   citizensHtml(m) → HTML      the rows (placeholders for the figure canvases)
//   mountCitizens(host, m)      paints the figures and wires the hover / focus read-out
//
// Each row: N figures (one per category, rounded with the largest-remainder method), a caption ("each figure ≈
// 12K workers"), a read-out line a hovered or focused figure fills ("3 in 10 workers here are cultivators"), and a
// legend with every category and its share. A row the census did not publish for this city is said so, never
// drawn as zeros.
import { esc, int, pct } from "../../format.js";
import { compact } from "./fmt.js";
import { figureCanvas, loadPainter } from "./figures.js";

// The legend colour of each category: the colour its figure is painted in, so the swatch and the figure agree.
// The art is [the art row, the art key the painter knows]: the census's categories do not match the game's, but the
// figures do.
const COLOUR = {
  workforce: { cultivators: "#6c9a3a", agricultural_labourers: "#d07a3a", household_workers: "#8a5bc4", other_workers: "#4a6a8a" },
  education: { literate: "#8a5bc4", not_literate: "#c9a23a" },
};
const ART = {
  workforce: {
    cultivators: ["workforce", "farmer"], agricultural_labourers: ["workforce", "builder"],
    household_workers: ["workforce", "service"], other_workers: ["workforce", "maker"],
  },
  education: { literate: ["workforce", "scholar"], not_literate: ["workforce", "clerk"] },
};

// [singular verb phrase, plural verb phrase] per category, for "1 in 7 workers in X is …" / "7 in 10 … are …".
const PHRASE = {
  workforce: {
    cultivators: ["is a cultivator", "are cultivators"],
    agricultural_labourers: ["is an agricultural labourer", "are agricultural labourers"],
    household_workers: ["works for a private household", "work for private households"],
    other_workers: ["works in industry, trade, transport or services", "work in industry, trade, transport or services"],
  },
  education: {
    literate: ["can read and write", "can read and write"],
    not_literate: ["cannot read and write", "cannot read and write"],
  },
};

/** Largest-remainder rounding of counts into n figures (the pipeline's method, for rows without figures). */
export function largestRemainder(counts, keys, n) {
  const tot = keys.reduce((a, k) => a + (counts[k] || 0), 0);
  if (!(tot > 0)) return null;
  const raw = keys.map((k) => ((counts[k] || 0) / tot) * n);
  const out = raw.map(Math.floor);
  let left = n - out.reduce((a, v) => a + v, 0);
  const order = raw.map((v, j) => [v - Math.floor(v), j]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (let k = 0; k < left; k++) out[order[k][1]]++;
  return Object.fromEntries(keys.map((k, j) => [k, out[j]]));
}

/** "1 in 7", "3 in 10", "fewer than 1 in 1,000". */
export function oneIn(share) {
  if (share == null || !Number.isFinite(share)) return null;
  if (share <= 0) return { text: "none", plural: true };
  if (share < 0.001) return { text: "fewer than 1 in 1,000", plural: false };
  if (share >= 0.3) {
    const k = Math.round(share * 10);
    return k >= 10 ? { text: "nearly all", plural: true } : { text: `${k} in 10`, plural: k !== 1 };
  }
  const n = Math.round(1 / share);
  return { text: `1 in ${int(n)}`, plural: false };
}

function sentence(rowId, key, share, cityName, noun) {
  const a = oneIn(share);
  if (!a) return "";
  const ph = PHRASE[rowId]?.[key] || ["is in this group", "are in this group"];
  const lead = a.text.charAt(0).toUpperCase() + a.text.slice(1);
  return `${lead} ${noun[1]} in ${cityName} ${a.plural ? ph[1] : ph[0]}`;
}

/** The rows the city has figures for: the census's workers, and its literacy if it published one. */
export function cityRows(m) {
  const rows = [];
  if (m.workers?.length) {
    const counts = Object.fromEntries(m.workers.map((w) => [w.key, w.count]));
    const keys = m.workers.map((w) => w.key);
    rows.push({
      id: "workforce", title: "Workers", sub: "the census's main workers", noun: ["worker", "workers"],
      total: m.workers.reduce((a, w) => a + w.count, 0),
      shares: Object.fromEntries(m.workers.map((w) => [w.key, w.share])),
      counts, keys, n: 20,
      labels: Object.fromEntries(m.workers.map((w) => [w.key, w.short])),
      note: Object.fromEntries(m.workers.map((w) => [w.key, w.label])),
    });
  }
  const lit = m.city.literacy;
  if (Number.isFinite(lit)) {
    const total = m.city.population || 0;
    const literate = Math.round((lit / 100) * total);
    const not = total - literate;
    const counts = { literate, not_literate: not };
    const keys = ["literate", "not_literate"];
    rows.push({
      id: "education", title: "Education", sub: "literacy, residents aged 7 and over", noun: ["resident", "residents"],
      total, shares: { literate: literate / total, not_literate: not / total }, counts, keys, n: 10,
      labels: { literate: "Can read and write", not_literate: "Cannot read and write" },
      note: { literate: "the census counts them as literate", not_literate: "the census counts them as not literate" },
    });
  }
  return rows;
}

/** The Citizens rows. */
export function citizensHtml(m) {
  const c = m.city;
  const rows = cityRows(m);
  if (!rows.length) {
    return `<p class="muted cv-note">The Census of India published no worker or literacy figures for ${esc(c.name)}, so there are no citizen figures here.</p>`;
  }
  const body = rows.map((row) => {
    const head = `<div class="cv-cz-h"><b>${esc(row.title)}</b><span>${esc(row.sub)}</span></div>`;
    const figs = largestRemainder(row.counts, row.keys, row.n) || {};
    const per = row.total / row.n;
    const cells = [];
    for (const k of row.keys) {
      for (let j = 0; j < (figs[k] || 0); j++) {
        cells.push(`<span class="cv-fig" tabindex="${j ? -1 : 0}" role="img" data-k="${esc(k)}" aria-label="${esc(row.labels[k] || k)}"></span>`);
      }
    }
    // Legend: every category with its share. Categories that round to no figure are still listed (greyed), so
    // nothing silently disappears.
    const legend = row.keys.map((k) => {
      const sh = row.shares[k];
      return `<span class="cv-cz-k${figs[k] ? "" : " zero"}" data-k="${esc(k)}" title="${esc(row.labels[k] || k)}: ${sh != null ? pct(sh, 1) : "–"}${figs[k] ? "" : ". Rounds to no figure."}"><i style="background:${esc(COLOUR[row.id]?.[k] || "#888")}"></i>${esc(row.labels[k] || k)} <small>${sh != null ? pct(sh, 0) : "–"}</small></span>`;
    }).join("");
    const cap = `Each figure ≈ ${compact(per)} ${row.noun[1]} · ${compact(row.total)} in all`;
    return `<div class="cv-cz-row" data-row="${row.id}" style="--n:${row.n}">${head}
      <div class="cv-figs" role="group" aria-label="${esc(row.title)}: ${row.keys.filter((k) => figs[k]).map((k) => `${figs[k]} of ${row.n} ${row.labels[k] || k}`).join(", ")}">${cells.join("")}</div>
      <div class="cv-cz-out" aria-live="polite" data-default="${esc(cap)}">${esc(cap)}</div>
      <div class="cv-cz-legend">${legend}</div>
    </div>`;
  }).join("");
  return `<div class="cv-cz">${body}</div>
    <p class="cv-note">Census of India 2011. Figures are rounded (largest remainder) so each row adds up; hover or tap a figure for its share. Main workers are those who worked for most of the year; marginal workers are counted separately and are not in these rows.</p>`;
}

/** Paint the figure canvases and wire the read-outs. */
export function mountCitizens(host, m) {
  if (!host) return;
  const rows = cityRows(m);
  if (!rows.length) return;
  const dpr = Math.min(3, Math.max(1, Math.round((devicePixelRatio || 1) * 2) / 2));
  const paintAll = () => {
    host.querySelectorAll(".cv-cz-row[data-row]").forEach((rowEl) => {
      const rid = rowEl.dataset.row;
      const row = rows.find((r) => r.id === rid);
      rowEl.querySelectorAll(".cv-fig").forEach((el) => {
        const [artRow, artKey] = ART[rid]?.[el.dataset.k] || ["workforce", "maker"];
        const src = figureCanvas(artRow, artKey, 36, dpr);
        const cv = document.createElement("canvas");
        cv.width = src.width;
        cv.height = src.height;
        cv.getContext("2d").drawImage(src, 0, 0);
        el.replaceChildren(cv);
      });
    });
  };
  paintAll();
  // Once the citizen painter (render/art/people.js) loads, repaint the figures.
  loadPainter().then(() => { if (host.isConnected) paintAll(); });

  host.querySelectorAll(".cv-cz-row[data-row]").forEach((rowEl) => {
    const rid = rowEl.dataset.row;
    const row = rows.find((r) => r.id === rid);
    const out = rowEl.querySelector(".cv-cz-out");
    if (!row || !out) return;
    const show = (k) => {
      rowEl.querySelectorAll("[data-k]").forEach((el) => el.classList.toggle("lit", el.dataset.k === k));
      rowEl.classList.toggle("focus", !!k);
      if (!k) {
        out.textContent = out.dataset.default;
        out.classList.remove("on");
        return;
      }
      const sh = row.shares[k];
      out.innerHTML = `${esc(sentence(rid, k, sh, m.city.name, row.noun))}<small>${sh != null ? pct(sh, 1) : "–"} here${row.counts?.[k] != null ? ` · ≈${compact(row.counts[k])} people` : ""}</small>`;
      out.classList.add("on");
    };
    let pinned = null;
    rowEl.addEventListener("pointerover", (e) => {
      const el = e.target.closest("[data-k]");
      if (el && rowEl.contains(el)) show(el.dataset.k);
    });
    rowEl.addEventListener("pointerleave", () => show(pinned));
    rowEl.addEventListener("focusin", (e) => {
      const el = e.target.closest("[data-k]");
      if (el) show(el.dataset.k);
    });
    rowEl.addEventListener("focusout", () => show(pinned));
    // A tap pins the category (phones have no hover); another tap on it lets go.
    rowEl.addEventListener("click", (e) => {
      const el = e.target.closest("[data-k]");
      if (!el) return;
      pinned = pinned === el.dataset.k ? null : el.dataset.k;
      show(pinned);
    });
  });
}
