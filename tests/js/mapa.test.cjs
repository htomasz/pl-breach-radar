"use strict";
// Mapa i wykres ataków: skrypt dochodzi po rozwinięciu paska, dane z internetu nie stają się HTML-em.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { after, afterEach, before, test } = require("node:test");
const { renderSite, open, injected } = require("./helpers.cjs");

const EVIL = '"><img src=x onerror=alert(1)>';
const DATA = { days: ["2026-12-01", "2026-12-30"], unknown: 2, cases: [
  { c: "PL", d: "2026-11-10", s: ["energetyka"], n: "Dawna" }, { c: "PL", d: "2026-12-23", s: ["energetyka"], n: "Tauron" },
  { c: "FR", d: "2026-12-23", s: ["finanse"], n: EVIL }, { c: "US", d: "2026-12-30", s: ["finanse", EVIL], n: "Bank" },
  { c: "__proto__", d: "2026-12-30", s: "finanse", n: "x" }, { c: EVIL, d: "2026-12-30", s: [], n: "x" }] };
let dir, w;
before(() => { dir = renderSite("mapa"); });
after(() => fs.rmSync(dir, { recursive: true, force: true }));
afterEach(() => { if (w) w.close(); w = null; });
const $ = (s) => w.document.querySelector(s), all = (s) => [...w.document.querySelectorAll(s)];
const until = async (ok) => { for (let n = 0; n < 500 && !ok(); n++) await new Promise((r) => setTimeout(r, 10)); assert.ok(ok(), "nie doczekałem się: " + ok); };
const press = (text) => all("#map button").find((b) => b.textContent.startsWith(text)).click();
const show = async (narrow = false, fail = false) => {
  w = open(dir, "index.html", "app.js");
  w.matchMedia = () => ({ matches: narrow });
  w.fetch = (u) => fail ? Promise.reject(new Error("offline")) : Promise.resolve({ ok: true, json: async () => u.startsWith("mapa.json") ? DATA : JSON.parse(fs.readFileSync(path.join(dir, "mapa-kontury.json"), "utf8")) });
  $("#p-map").open = true;
  w.eval(fs.readFileSync(path.join(dir, "mapa.js"), "utf8"));
  if (!fail) await until(() => $("#map svg .pin"));
};

test("przed rozwinięciem nie ma skryptu mapy, po rozwinięciu jest jeden, z naszego adresu", async () => {
  w = open(dir, "index.html", "app.js");
  assert.equal($("script[data-map]"), null);
  for (const o of [true, false, true]) { $("#p-map").open = o; await new Promise((r) => setTimeout(r, 20)); }
  assert.equal(all("script[data-map]").length, 1);
  assert.match($("script[data-map]").getAttribute("src"), /^mapa\.js\?v=[0-9a-f]+$/);
});

test("wrogie nazwy zostają tekstem, a obce kody krajów i branż odpadają", async () => {
  await show();
  assert.deepEqual(injected(w), []);
  assert.match($("#maplist").textContent, /^4 sprawy według kraju ofiary: Polska 2, Francja 1, USA 1\. Bez ustalonego kraju: 2\.$/);
  press("Europa");
  assert.ok(all(".pin title").some((t) => t.textContent.includes(EVIL)));
  assert.deepEqual(injected(w), []);
});

test("wykres liczy sprawę raz, w pierwszym dniu, i słucha wyboru branży", async () => {
  await show();
  const bars = () => all(".mbars small").map((b) => b.textContent).map(Number);
  assert.equal(bars().length, 30);
  assert.deepEqual([bars()[22], bars()[29], bars().reduce((a, b) => a + b)], [2, 1, 3]);     // „Dawna” zaczęła się wcześniej
  press("finanse");
  assert.deepEqual([bars()[22], bars()[29]], [1, 1]);
  assert.match($("#maplist").textContent, /^2 sprawy/);
  press("finanse");
  assert.match($("#maplist").textContent, /^4 sprawy/);
});

test("linia czasu: suwak, klik w słupek i odtwarzanie", async () => {
  await show(true);                      // telefon: od razu Europa
  assert.equal($('[aria-label="Obszar mapy"] [aria-pressed=true]').textContent, "Europa");
  assert.equal($("#map input").hidden, true);
  all(".mbars span")[22].click();
  assert.match($(".mnow").textContent, /^23 grudnia, nowe: 2\. .*Tauron.* Razem: 3\.$/);
  assert.equal(all(".pin.fresh").length, 2);
  const r = $("#map input"); r.value = "30"; r.dispatchEvent(new w.Event("input"));
  assert.match($(".mout").textContent, /poza Europą: 1 \(\+1\)/);
  press("▶"); assert.match($(".mnow").textContent, /^1 grudnia, nowe: 0\. Razem: 1\.$/);
  press("❚❚"); assert.match($(".mplay").textContent, /Odtwórz/);
});

test("bez sieci jest komunikat i ponowienie", async () => {
  await show(false, true);
  await until(() => $("#map .seenbtn"));
  assert.match($("#map").textContent, /Nie udało się wczytać mapy/);
});
