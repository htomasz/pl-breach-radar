"use strict";
// Starsze dni i pominięte wpisy dochodzą z osobnych stron; reszta ma działać tak, jakby były na miejscu.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { after, afterEach, before, test } = require("node:test");
const { renderSite, open, injected } = require("./helpers.cjs");

let dir, w, asked;
before(() => { dir = renderSite("starsze"); });
after(() => fs.rmSync(dir, { recursive: true, force: true }));
afterEach(() => { if (w) w.close(); w = null; });

const $ = (s) => w.document.querySelector(s);
const all = (s) => [...w.document.querySelectorAll(s)];
const visible = () => all("#feed article").filter((a) => !a.hidden);
const lazy = () => all("#feed .dayg[data-lazy]").length;
const file = (u) => Promise.resolve({ ok: true, text: async () => fs.readFileSync(path.join(dir, u.split("?")[0]), "utf8") });
// czeka na warunek, a nie na zegar: na zajętej maszynie sztywne 60 ms to za mało
const until = async (ok) => { for (let n = 0; n < 500 && !ok(); n++) await new Promise((r) => setTimeout(r, 10)); assert.ok(ok(), "nie doczekałem się: " + ok); };
const page = (opts = {}) => { asked = []; w = open(dir, "index.html", "app.js", { fetch: (u) => { asked.push(u.split("?")[0]); return file(u); }, ...opts }); };
const key = (k) => w.document.body.dispatchEvent(new w.KeyboardEvent("keydown", { key: k, bubbles: true }));

test("na starcie trzy dni i nagłówki pozostałych; pierwszy ruch dobiera wpisy raz i niczego nie przestawia", async () => {
  page();
  assert.deepEqual([visible().length, lazy(), asked.length], [3, 3, 0]);
  const counts = () => all("#feed .dayg").map((d) => `${d.hidden} ${d.open} ${d.querySelector(".dcnt").textContent}`);
  const before = counts();
  $("#feed .dayg").open = false; before[0] = before[0].replace("true", "false");      // zamknięty ręcznie ma zostać zamknięty
  key("Shift"); key("Shift");
  await until(() => !lazy());
  assert.deepEqual([visible().length, lazy(), asked], [7, 0, ["starsze.html"]]);
  assert.deepEqual(counts(), before);
  assert.deepEqual(injected(w), []);
});

test("filtr z adresu i szukanie sięgają starszych dni, także ukrytych wpisów z zagranicy", async () => {
  page({ hash: "#q=szósty" });
  assert.match($("#older").textContent, /starszych dniach/);
  assert.equal($("#nores").hidden, true);             // jeszcze nie wiadomo
  await until(() => !lazy());
  assert.equal(visible().length, 1);
  assert.equal($("#older").hidden, true);
  assert.equal(visible()[0].closest(".dayg").open, true);
  $("#q").value = "szwajcarii"; $("#q").dispatchEvent(new w.Event("input"));
  assert.equal(visible().length, 1);
  $("#q").value = "nic takiego"; $("#q").dispatchEvent(new w.Event("input"));
  assert.equal($("#nores").hidden, false);
});

test("„tylko Polska” dobiera starsze dni i liczy je bez zagranicy", async () => {
  page();
  $("#world").click();
  await until(() => !lazy());
  assert.equal(visible().length, 6);
  assert.ok(visible().every((a) => a.dataset.region === "pl"));
});

test("otwarcie starszego dnia wczytuje go bez zamykania", async () => {
  page();
  const d = all("#feed .dayg")[4];
  d.open = true;
  await until(() => !lazy());
  assert.equal(d.open, true);
  assert.equal(d.querySelectorAll("article").length, 1);
});

test("nowe wpisy w starszych dniach są oznaczone od razu", async () => {
  const day = 86400, seen = Math.floor(Date.now() / 1000) - 5 * day;
  page({ storage: { "radar.seenGen": seen, "radar.seenAt": seen } });
  await until(() => !lazy());
  assert.equal(lazy(), 0);
  assert.ok(all(".dayg.has-new").length > 3);
});

test("bez sieci: komunikat i ponowna próba", async () => {
  let ok = false;
  page({ hash: "#q=wyciek", fetch: (u) => (ok ? file(u) : Promise.reject(new Error("offline"))) });
  await until(() => $("#older button"));
  assert.match($("#older").textContent, /Nie udało się/);
  assert.equal(visible().length, 3);
  ok = true; $("#older button").click();
  await until(() => !lazy());
  assert.equal(visible().length, 7);
});

test("link „pominięte wpisy” rozwija panel, a filtr i adres zostają", async () => {
  page({ hash: "#q=wyciek" });
  const link = $('#about a[href="#p-ai"]');
  link.click();
  await until(() => $("#p-ai article"));
  assert.equal($("#p-ai").open, true);
  assert.equal(w.document.activeElement, $("#p-ai>summary"));
  assert.equal(w.location.hash, "#q=wyciek");
  $("#p-ai").open = false; link.click();             // drugi raz też działa
  assert.equal($("#p-ai").open, true);
});

test("adres z #p-ai otwiera panel od razu; #about nie rusza paneli, a obcy # nic nie robi", async () => {
  page({ hash: "#p-ai" });
  await until(() => $("#p-ai article"));
  assert.equal($("#p-ai").open, true);
  w.close(); page({ hash: "#about" });
  assert.equal(w.document.activeElement.id, "about");
  w.close(); page({ hash: "#p-status" });            // nie ma do niego linku na stronie
  assert.equal($("#p-status").open, false);
  assert.deepEqual(injected(w), []);
});

test("pominięte wpisy dochodzą po rozwinięciu panelu, bez wstrzyknięć", async () => {
  page();
  assert.equal($("#p-ai article"), null);
  $("#p-ai").open = true;
  await until(() => $("#p-ai article"));
  assert.equal(all("#p-ai article").length, 1);
  assert.deepEqual(injected(w), []);
});
