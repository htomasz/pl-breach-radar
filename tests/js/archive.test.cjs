"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { after, afterEach, before, test } = require("node:test");
const { renderSite, open, injected } = require("./helpers.cjs");

const EVIL = '"><img src=x onerror=alert(1)><script>alert(1)</script>';
const ROWS = [
  { title: `Wyciek ${EVIL}`, summary: EVIL, source_name: EVIL, url: "javascript:alert(1)", published: "2026-12-05T10:00:00+00:00" },
  { title: "Atak na Orlen", source_name: "ZTS", url: "https://example.pl/1", published: "2026-12-04T10:00:00+00:00" },
];
let dir, w, asked;
before(() => { dir = renderSite(); });
after(() => fs.rmSync(dir, { recursive: true, force: true }));
afterEach(() => { if (w) w.close(); w = null; });

const json = (d) => Promise.resolve({ ok: true, json: () => Promise.resolve(d) });
function page(hash = "", fail = false) {
  asked = [];
  w = open(dir, "archive.html", "archive.js", {
    hash,
    fetch: (u) => {
      asked.push(u);
      if (u === "archive/index.json") return json({ months: [{ month: "2026-12", count: 2 }] });
      return fail ? Promise.resolve({ ok: false, status: 503 }) : json(ROWS);
    },
  });
}
async function until(cond) {
  for (let i = 0; i < 200 && !cond(); i++) await new Promise((r) => setTimeout(r, 10));
  assert.ok(cond(), "nie doczekano się zmiany na stronie");
}
const results = () => w.document.querySelectorAll("#ares article");

test("miesiąc pobiera się dopiero przy szukaniu, a wrogie dane zostają tekstem", async () => {
  page("#q=wyciek");
  await until(() => results().length === 1);
  assert.deepEqual(asked, ["archive/index.json", "archive/2026-12.json"]);
  assert.ok(results()[0].textContent.includes(EVIL));
  assert.equal(results()[0].querySelector("a").hasAttribute("href"), false);   // javascript: odrzucone
  assert.deepEqual(injected(w), []);
});

test("bez szukania pobierany jest tylko spis miesięcy", async () => {
  page();
  await until(() => w.document.querySelector("#atree details"));
  assert.deepEqual(asked, ["archive/index.json"]);
  assert.match(w.document.querySelector("#ainfo").textContent, /2 wpisy od grudnia 2026/);
});

test("błąd serwera daje komunikat zamiast pustej strony", async () => {
  page("#q=orlen", true);
  await until(() => /nie udało się/i.test(w.document.querySelector("#ares").textContent));
});

test("dzień i godzina w czasie polskim, szukanie także po polskiej dacie", async () => {
  ROWS.push({ title: "Późny wyciek", source_name: "ZTS", url: "https://example.pl/3", published: "2026-12-09T23:30:00+00:00" });
  try {
    page("#q=" + encodeURIComponent("10 grudnia 2026"));
    await until(() => results().length === 1);
    assert.equal(results()[0].querySelector(".t").textContent, "10 grudnia 2026");
  } finally { ROWS.pop(); }
});

test("zgłoszenie z linkami: nazwa zostaje tekstem, zły adres odpada, a po nazwie linku da się szukać", async () => {
  ROWS.push({ title: "Stan", kind: "reported", source_name: "Zgłoszone", url: "", summary: "Opis", published: "2026-12-08T10:00:00+00:00",
    extra: { links: [{ name: `Wirginia ${EVIL}`, url: "https://example.pl/w" }, { name: "zły", url: "javascript:alert(1)" }] } });
  try {
    page("#q=wirginia");
    await until(() => results().length === 1);
    const a = [...results()[0].querySelectorAll(".links a")];
    assert.deepEqual(a.map((x) => x.getAttribute("href")), ["https://example.pl/w"]);
    assert.ok(a[0].textContent.includes(EVIL) && a[0].rel.includes("noopener"));
    assert.deepEqual(injected(w), []);
  } finally { ROWS.pop(); }
});
