// Robi radar/static/mapa-kontury.json: gotowe kontury krajów w dwóch rzutach (świat, Europa). Radar tego nie uruchamia.
// Dane: Natural Earth (domena publiczna) z paczki world-atlas. Potrzebne tylko przy zmianie wyglądu mapy, w pustym katalogu:
//   npm i --ignore-scripts d3-geo@3.1.2 topojson-client@3.1.0 world-atlas@2.0.2 i18n-iso-countries@7.14.0
//   cp …/tools/mapa-kontury.mjs . && node mapa-kontury.mjs …/radar/static/mapa-kontury.json
import fs from "node:fs";
import { createRequire } from "node:module";
import * as d3 from "d3-geo";
import * as topo from "topojson-client";

const require = createRequire(import.meta.url);
const iso = require("i18n-iso-countries");
const KRYM = (p) => { const [x, y] = p; return x > 32 && x < 37 && y > 44 && y < 46.3; };

function load(scale) {
  const t = JSON.parse(fs.readFileSync(require.resolve(`world-atlas/countries-${scale}.json`), "utf8"));
  const all = t.objects.countries.geometries, polys = (g) => (g.type === "Polygon" ? [g.arcs] : g.arcs);
  const ru = all.find((g) => +g.id === 643), ua = all.find((g) => +g.id === 804);
  // Natural Earth rysuje Krym przy Rosji (stan faktyczny); według prawa międzynarodowego i Polski to Ukraina
  const krym = polys(ru).filter((arcs) => KRYM(d3.geoCentroid(topo.feature(t, { type: "Polygon", arcs }))));
  if (krym.length !== 1) throw new Error("Krym: sprawdź dane");
  ru.type = "MultiPolygon"; ru.arcs = polys(ru).filter((p) => !krym.includes(p));
  Object.assign(ua, topo.mergeArcs(t, [ua, { type: "MultiPolygon", arcs: krym }]));
  return topo.feature(t, t.objects.countries).features.filter((f) => +f.id !== 10);
}

const points = (coordinates) => ({ type: "Feature", geometry: { type: "MultiPoint", coordinates } });
const W = 1060, WH = 520, EH = 690;
const world = d3.geoNaturalEarth1().fitExtent([[8, 14], [W - 8, WH - 10]], points([[-165, 60], [178, 65], [-70, -55], [20, 80], [-155, 20], [178, -38]]));
const europe = d3.geoConicConformal().rotate([-12, 0]).parallels([40, 60])
  .fitExtent([[10, 10], [W - 10, EH - 10]], points([[-19, 66.3], [35, 66], [-10, 36], [14.4, 34.3], [37, 33.2]])).clipExtent([[-5, -5], [W + 5, EH + 5]]);

// „M10.2,5L11,6…Z” → liczby z jedną cyfrą po przecinku, przesunięcia względne; wysepki poniżej pół piksela znikają
function path(proj, f, min) {
  const d = d3.geoPath(proj)(f);
  if (!d) return "";
  const rings = d.split("M").filter(Boolean).map((r) => r.replace(/Z$/, "").split("L").map((p) => p.split(",").map((v) => Math.round(v * 10))));
  const area = (r) => Math.abs(r.reduce((a, [x, y], n) => { const [u, v] = r[(n + 1) % r.length]; return a + x * v - u * y; }, 0)) / 200;
  const big = Math.max(...rings.map(area)), s = (n) => String(n / 10).replace(/^(-?)0\./, "$1.");
  return rings.filter((r) => area(r) >= Math.min(min, big)).map((r) => {
    let [x, y] = r[0], out = `M${s(x)},${s(y)}l`;
    const steps = [];
    for (const [a, b] of r.slice(1)) if (a !== x || b !== y) { steps.push(`${s(a - x)},${s(b - y)}`); x = a; y = b; }
    return steps.length > 1 ? out + steps.join(" ").replace(/ -/g, "-").replace(/,-/g, "-") + "z" : "";
  }).join("");
}

// środek największego kawałka kraju, a gdzie to za mało (USA z Alaską, Rosja w Europie), punkt ręczny
const LABEL = { US: [-98, 39.5], CA: [-105, 58], FR: [2.4, 46.9], NO: [9, 61.3], SE: [15, 60.5], GB: [-1.6, 53], CN: [103, 35], IT: [12.4, 42.9], FI: [26, 62.3], TR: [34, 39], GR: [22, 39.4], HR: [16.4, 45.4] };
const LABEL_EU = { RU: [36, 56] };
const NAMES = { US: "USA", KR: "Korea Płd.", KP: "Korea Płn.", GB: "W. Brytania", AE: "Emiraty", CD: "Kongo (DRK)", BA: "Bośnia", HK: "Hongkong", MO: "Makau" };
const EUROPE = "AL AD AT BY BE BA BG HR CY CZ DK EE FO FI FR DE GI GR GG VA HU IS IE IM IT JE XK LV LI LT LU MT MD MC ME NL MK NO PL PT RO RU SM RS SK SI ES SE CH TR UA GB".split(" ");
const title = new Intl.DisplayNames(["pl"], { type: "region" });
const main = (f) => f.geometry.type === "Polygon" ? f : { ...f, geometry: { type: "Polygon",
  coordinates: f.geometry.coordinates.reduce((a, b) => (d3.geoArea({ type: "Polygon", coordinates: a }) > d3.geoArea({ type: "Polygon", coordinates: b }) ? a : b)) } };
const at = (proj, p, w, h) => { const [x, y] = proj(p), fit = (v, max) => Math.round(Math.max(0, Math.min(max, v))); return [fit(x, w), fit(y, h)]; };
const PART_OF = { "N. Cyprus": "CY", Somaliland: "SO" };       // bez własnego kodu ISO, uznawane za część tych krajów

const low = new Map(load("110m").map((f) => [f.properties.name, f])), out = {}, parts = [];
for (const f of load("50m")) {
  if (PART_OF[f.properties.name]) { parts.push(f); continue; }
  const id = f.id ? iso.numericToAlpha2(f.id) : f.properties.name === "Kosovo" ? "XK" : null;
  if (!id || !/^[A-Z]{2}$/.test(id) || out[id]) { console.error("bez kodu:", f.properties.name); continue; }
  const p = LABEL[id] || d3.geoCentroid(main(f)), eu = EUROPE.includes(id);
  const e = { n: NAMES[id] || title.of(id), w: at(world, p, W, WH), wd: path(world, low.get(f.properties.name) || f, 0.5) };
  if (eu) { e.eu = 1; e.e = at(europe, LABEL_EU[id] || p, W, EH); }
  const ed = path(europe, f, 0.5);
  if (ed) e.ed = ed;
  out[id] = e;
}
for (const f of parts) {
  const e = out[PART_OF[f.properties.name]];
  e.wd += path(world, f, 0.5);
  if (e.ed) e.ed += path(europe, f, 0.5);
}
fs.writeFileSync(process.argv[2], JSON.stringify({ world: [W, WH], europe: [W, EH], c: Object.fromEntries(Object.entries(out).sort()) }));
