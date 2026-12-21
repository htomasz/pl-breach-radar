"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { after, afterEach, before, test } = require("node:test");
const { renderSite, open, injected } = require("./helpers.cjs");

const EVIL = '"><img src=x onerror=alert(1)>';
let dir, w, calls;
before(() => { dir = renderSite(); });
after(() => fs.rmSync(dir, { recursive: true, force: true }));
afterEach(() => { if (w) w.close(); w = null; });

const $ = (s) => w.document.querySelector(s);
const tick = () => new Promise((r) => setTimeout(r, 10));
function page(data) {
  calls = [];
  w = open(dir, "index.html", "app.js", { fetch: (u) => {
    calls.push(u);
    return data ? Promise.resolve({ ok: true, json: async () => data }) : Promise.reject(new Error("offline"));
  } });
}
async function find(text) { $("#fq").value = text; $("#fq").dispatchEvent(new w.Event("input")); await tick(); return $("#fres"); }

test("wyszukiwarka: prawdziwy firmy.json, odmiana i brak wyniku", async () => {
  page(JSON.parse(fs.readFileSync(path.join(dir, "firmy.json"), "utf8")));
  assert.equal((await find("testowa")).querySelector("a").getAttribute("href"), "firma/firma-testowa.html");
  assert.ok((await find("testową")).querySelector(".fhits"));
  const none = await find("nieznana");
  assert.match(none.textContent, /nie znaczy, że nic nie wyciekło/);
  assert.deepEqual(calls.filter((u) => u !== "firmy.json"), []);       // wpisany tekst nigdzie nie idzie
});

test("PESEL, telefon i e-mail znikają z pola", async () => {
  for (const s of ["44051401359", "440514 01359", "600-700-800", "jan@example.pl"]) {
    page([]);
    assert.match((await find(s)).textContent, /Nie wpisuj tu swoich danych/);
    assert.equal($("#fq").value, "");
    assert.deepEqual(calls, []);
    w.close();
  }
});

test("wroga lista firm i wrogi tekst nie wstrzykują niczego", async () => {
  page([{ n: `Zła ${EVIL}`, s: "zla", c: 1, d: EVIL, k: "zla" }, { n: "Zła", s: "javascript:alert(1)", c: 1, d: "", k: "zla" },
    { n: "Zła", s: "../../x", c: 1, d: "", k: "zla" }, null]);
  assert.equal((await find("zla")).querySelectorAll("a").length, 1);
  assert.deepEqual(injected(w), []);
  await find(`brak ${EVIL}`);
  assert.deepEqual(injected(w), []);
});

test("brak sieci: komunikat i link do spisu", async () => {
  page(null);
  assert.equal((await find("tauron")).querySelector("a").getAttribute("href"), "firmy.html");
});
