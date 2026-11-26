// Map-art extension: tile improvements (roads, railways, ports, airports), wonders and protected land,
// and freight trade routes, each as a static layer drawn into the cached map (nothing animates; an idle map
// draws no frames), with a switch in the "Map" menu.
//
// Data: infrastructure.json (roads, rail, ports, airports), wonders.json (sites and protected land) and
// trade.json (freight routes), loaded eagerly by main.js right after the first frame (app.loadData returns
// the same promise). A switch is registered only once the file behind it has loaded, so the Map menu never
// offers a layer that cannot appear, and a data build with none of those files does not install this
// extension at all — the same pattern the advisors use for nation.json.
//
// There is no military layer: there is no public Indian equivalent of the US MIRTA installation file, and
// an empty defence layer would misrepresent the data.
//
// Plan 3 brings the Indian roads, rail, ports, airports and wonders: the same code then installs itself
// and shows them, with the sources named in the tooltips below.
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips } from "./tips.js";

// The data file each switch draws from. A switch appears only when that file is in the data build.
const TOGGLES = [
  { id: "roads", data: "infrastructure", label: "Roads", icon: "t-road", def: true,
    title: "National highways and state highways (OpenStreetMap, as map art)", layers: ["roads"] },
  { id: "rail", data: "infrastructure", label: "Railroads", icon: "t-rail", def: true,
    title: "Main and secondary rail lines (OpenStreetMap, as map art)", layers: ["rail"] },
  { id: "hubs", data: "infrastructure", label: "Ports & airports", icon: "d-harbor", def: true,
    title: "Major ports by cargo tonnage, airports by passenger traffic", layers: ["hubs"] },
  { id: "wonders", data: "wonders", label: "Wonders", icon: "w-landmark", def: true,
    title: "World Heritage sites, national parks and protected monuments", layers: ["wonders", "protected", "plates"] },
  { id: "trade", data: "trade", label: "Trade routes", icon: "t-trade", def: false,
    title: "Freight flows between cities — India publishes port cargo flows instead, so this layer is off", layers: ["trade"] },
];

// The files the extension draws from, in load order.
const DATA = ["infrastructure", "wonders", "trade"];

export async function install(app) {
  // Load the optional map-layer files first: what the Map menu may offer depends on what arrived.
  const data = {};
  await Promise.all(DATA.map((name) => app.loadData(name).then(
    (d) => { data[name] = d ?? null; },
    (err) => { console.warn(`map layers: ${name} failed to load`, err); data[name] = null; })));

  const present = new Set(DATA.filter((name) => data[name]));
  if (!present.size) {
    console.info("map layers: no infrastructure/wonders/trade in this data build; not installed");
    return false;
  }

  const model = createModel(app.w);
  const shown = TOGGLES.filter((t) => present.has(t.data));
  const on = Object.fromEntries(shown.map((t) => [t.id, t.def]));
  const layers = makeLayers(model, on, { tips, app });
  for (const l of layers) app.registerStaticLayer(l);

  for (const t of shown) {
    app.ui.addMapToggle({
      id: t.id, label: t.label, icon: t.icon, title: t.title, default: t.def,
      get: () => on[t.id],
      set: (v) => {
        on[t.id] = !!v;
        app.requestDraw();
      },
    });
  }

  for (const name of present) {
    model.setData(name, data[name]);
    app.requestDraw();
  }

  // For debugging and the gallery: the model and switches.
  app.mapArt = { model, on, layers };
}
