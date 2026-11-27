// Keyboard & mouse cheat-sheet.
import { icon } from "../ui/icon.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

// The rows depend on what the data build ships: the city screen, the lens cycle and the resource
// toggle each have their own shortcut, and a shortcut for a feature this build does not have is
// not listed as if it worked.
const ROWS = ({ hasCities, hasLenses, hasResources }) => [
  ["Move", [
    [["Drag", "←↑→↓", "WASD"], "Pan the map"],
    [["Scroll", "+", "–"], "Zoom in and out"],
    [["Double-click"], "Zoom in on a spot"],
    [["Two fingers"], "Pinch to zoom, drag to pan (touch)"],
    [["Minimap"], "Click or drag to jump"],
  ]],
  ["Explore", [
    hasCities ? [["Click city"], "Open the city screen"] : [],
    [["Click land"], "Open that state"],
    [["/", `${MOD} K`], hasCities ? "Search cities and states" : "Search states"],
    hasLenses ? [["L", "Shift L"], "Next / previous lens"] : [],
    hasLenses ? [["Legend"], "Hover or drag the scale to show only that range"] : [],
    hasResources ? [["R"], "Show or hide resources"] : [],
    !hasCities ? [[], "This data build has no city data.", true] : [],
    !hasLenses ? [[], "This data build has no lenses yet.", true] : [],
    !hasResources ? [[], "This data build has no resources yet.", true] : [],
  ]],
  ["Panels", [
    [["?"], "This help"],
    [["Esc"], "Close help, search, Almanac, then the panel"],
  ]],
];

export function initHelp(opts = {}) {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  const rows = ROWS(opts);
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="Close help">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>Controls</span></h2>
    <div class="help-cols">${rows.map(([title, list]) => `
      <section><h3>${title}</h3>${list.filter((r) => r.length).map(([keys, what, soon]) => `
        <div class="help-row"><span class="keys">${keys.map((k) => `<kbd>${k}</kbd>`).join("")}</span><span class="${soon ? "muted" : ""}">${what}</span></div>`).join("")}
      </section>`).join("")}</div>
    <p class="help-foot">Every number traces back to public data: open the <b>Almanac</b> for sources.
      The link in the address bar always reopens this exact view.
      Source code: <a href="indiaciv-source.zip" download>indiaciv-source.zip</a> (MIT; run it with uv, see its README).</p>`;

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    e.preventDefault(); // the only focusable control is the close button
    card.querySelector("[data-close]").focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
