"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { after, afterEach, before, test } = require("node:test");
const { renderSite, open, injected } = require("./helpers.cjs");

const EVIL = '"><img src=x onerror=alert(1)><script>alert(1)</script>';
let dir, w;
before(() => { dir = renderSite(); });
after(() => fs.rmSync(dir, { recursive: true, force: true }));
afterEach(() => { if (w) w.close(); w = null; });   // zatrzymuje zegary strony

const $ = (s) => w.document.querySelector(s);
const visible = () => [...w.document.querySelectorAll("#feed article")].filter((a) => !a.hidden);
const page = (opts) => { w = open(dir, "index.html", "app.js", opts); };
function cmd(line) {
  $("#bcmd").click();
  $("#pin").value = line;
  $("#pin").dispatchEvent(new w.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
}

test("wrogi feed nie wstrzykuje niczego do strony", () => {
  page();
  assert.equal(visible().length, 7);
  assert.deepEqual(injected(w), []);
});

test("„+N” działa z klawiatury: Enter i spacja zwyczajnie, Escape zamyka", () => {
  page({ body: (b) => b.insertAdjacentHTML("beforeend", '<span class="dm"><button class="plus">+2</button></span>') });
  const press = (key) => { const e = new w.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }); w.document.activeElement.dispatchEvent(e); return e.defaultPrevented; };
  $(".plus").focus();
  assert.equal(press("Enter"), false);
  assert.equal(press(" "), false);
  assert.equal(press("Escape"), true);
  assert.notEqual(w.document.activeElement, $(".plus"));
});

test("wrogi adres (#q, #src, #day…) nie wstrzykuje niczego", () => {
  const e = encodeURIComponent(EVIL);
  page({ hash: `#q=${e}&src=${e}&day=${e}&sector=${e}&attack=${e}&since=${e}&sev=${e}` });
  assert.ok($("#chips").textContent.includes(EVIL));      // widać jako zwykły tekst
  assert.deepEqual(injected(w), []);
});

test("paleta komend pokazuje wpisany tekst bez wykonywania HTML", () => {
  page();
  for (const c of ["", "src ", "since ", "sector ", "attack ", "theme ", "day ", "check ", "sev "]) {
    cmd(c + EVIL);
    assert.deepEqual(injected(w), [], c);
  }
});

test(":check z trafieniem we wrogim wpisie escapuje tytuł i źródło", () => {
  page();
  cmd("check zla.pl");
  assert.match($("#pout").textContent, /trafieni/);
  assert.ok($("#pout").textContent.includes("<img src=x"));
  assert.deepEqual(injected(w), []);
});

test("filtry z adresu: szukanie, źródło, czas, ransomware", () => {
  page({ hash: "#q=orlen" });
  assert.equal(visible().length, 2);
  w.close(); page({ hash: "#src=zts&since=7d" });
  assert.equal(visible().length, 1);
  w.close(); page({ hash: "#rw=1" });
  assert.deepEqual(visible().map((a) => a.dataset.kind), ["ransomware"]);
});

test("komendy zmieniają filtr i adres, :clear wszystko czyści", () => {
  page();
  cmd("grep orlen");
  assert.equal(visible().length, 2);
  assert.equal(w.location.hash, "#q=orlen");
  cmd("clear");
  assert.equal(visible().length, 7);
  assert.equal(w.location.hash, "");
});

test("znacznik nowych: pierwsze wejście nic, stare wejście oznacza świeże wpisy", () => {
  page();
  assert.equal(w.document.querySelectorAll(".is-new").length, 0);
  w.close();
  const hourAgo = Math.floor(Date.now() / 1000) - 3600;
  page({ storage: { "radar.seenGen": hourAgo, "radar.seenAt": hourAgo } });
  assert.equal(w.document.querySelectorAll(".is-new").length, 6);   // bez wpisu sprzed 200 h
  assert.match($("#seen").textContent, /5 nowych spraw/);            // dwa artykuły o Orlenie to jedna
  $("#world").click();
  assert.match($("#seen").textContent, /4 nowe sprawy/);             // „tylko Polska”: zagranica się nie liczy
});

test("domyślnie widać wszystko; „tylko Polska” chowa zagranicę i strona to pamięta", () => {
  page({ storage: { "radar.world": false } });      // wybór sprzed zmiany nie chowa zagranicy
  assert.equal(visible().length, 7);
  assert.match($("#scope").textContent, /1 wpis z zagranicy\. /);
  $("#world").click();
  assert.equal(visible().length, 6);
  assert.equal(w.location.hash, "#pl=1");
  assert.equal(w.localStorage.getItem("radar.onlypl"), "true");
  cmd("clear");
  assert.equal(visible().length, 6);
  $("#world").click();
  assert.equal(visible().length, 7);
  assert.equal(w.location.hash, "");
  w.close(); page({ storage: { "radar.onlypl": true } });
  assert.equal(visible().length, 6);
});

test("szukanie i źródło znajdują też wpisy ukryte przez „tylko Polska”; adres pl=1 i dawny world=1", () => {
  page({ hash: "#pl=1" });
  assert.equal(visible().length, 6);
  w.close(); page({ hash: "#q=szwajcarii&pl=1" });
  assert.equal(visible().length, 1);
  w.close(); page({ hash: "#src=sekurak&pl=1" });
  assert.equal(visible().length, 2);
  w.close(); page({ hash: "#world=1", storage: { "radar.onlypl": true } });
  assert.equal(visible().length, 7);
});

test("stare dane: ostrzeżenie zamiast zielonej aktualizacji", () => {
  page();
  assert.match($("#live").textContent, /^aktualizacja:/);
  assert.ok(!$("#live").classList.contains("old"));
  w.close();
  page({ body: (b) => { const r = JSON.parse(b.dataset.radar); r.generated -= 5 * 3600; b.dataset.radar = JSON.stringify(r); } });
  assert.match($("#live").textContent, /brak nowych danych od 5 godz/);
  assert.ok($("#live").classList.contains("old"));
  assert.equal($("#next").hidden, true);
});

test("„głośne sprawy” pomijają wiersz firmy z jednym artykułem (solo)", () => {
  page({ body: (b) => b.querySelector("#feed details.grp").classList.add("solo") });
  cmd("threads");
  assert.equal(visible().length, 0);
  w.close();
  page();
  cmd("threads");
  assert.equal(visible().length, 2);
});

test("dalszy ciąg spraw: zwinięty, otwiera się przy szukaniu, znika bez pasujących wpisów", () => {
  const fold = (b) => {
    const a = b.querySelector("#feed .dbody > article"), d = b.ownerDocument.createElement("details");
    d.className = "later"; d.innerHTML = '<summary class="nav"><span class="lcnt"></span></summary>';
    a.before(d); d.append(a);
  };
  page({ body: fold });
  const later = () => w.document.querySelector("#feed .later");
  assert.equal(later().open, false);
  assert.equal(later().querySelector(".lcnt").textContent, "(1)");
  cmd("src " + later().querySelector("article").dataset.src);
  assert.equal(later().open, true);
  cmd("grep nicpasujacego");
  assert.equal(later().hidden, true);
  cmd("clear");
  assert.equal(later().open, false);
});

test("znaczniki nowych, także na zwiniętej części, znikają po odświeżeniu", () => {
  const fold = (b) => {
    const a = b.querySelector("#feed details.grp"), d = b.ownerDocument.createElement("details");
    d.className = "later"; d.innerHTML = '<summary class="nav"><span class="lcnt"></span></summary>';
    a.before(d); d.append(a);
  };
  const hourAgo = Math.floor(Date.now() / 1000) - 3600;
  page({ body: fold, storage: { "radar.seenGen": hourAgo, "radar.seenAt": hourAgo } });
  assert.equal(w.document.querySelector(".later>summary .gnew").textContent, "2 nowe");
  const seen = JSON.parse(w.localStorage.getItem("radar.seenGen"));
  w.close();
  page({ body: fold, storage: { "radar.seenGen": seen, "radar.seenAt": seen } });       // F5
  assert.equal(w.document.querySelectorAll(".is-new, .gnew").length, 0);
});

test("przy dniu liczba spraw, czyli wierszy, a nie artykułów; filtr ją zmienia", () => {
  page();
  const day = () => [...w.document.querySelectorAll("#feed details.dayg")].find((d) => !d.hidden && d.querySelector("details.grp"));
  const rows = () => day().querySelectorAll(":scope>.dbody>article:not([hidden]),:scope>.dbody>details.grp:not([hidden])").length;
  assert.match(day().querySelector(".dcnt").textContent, new RegExp(`^${rows()} spraw`));
  assert.ok(rows() < day().querySelectorAll("article:not([hidden])").length);
  cmd("grep orlen");
  assert.equal(day().querySelector(".dcnt").textContent, "1 sprawa");
});

test("same wcześniejsze sprawy: dzień to mówi, a nie pokazuje zera", () => {
  page({ body: (b) => b.querySelectorAll("#feed .dbody").forEach((box) => {
    const d = b.ownerDocument.createElement("details");
    d.className = "later"; d.innerHTML = '<summary class="nav"><span class="lcnt"></span></summary>';
    d.append(...box.childNodes); box.append(d);
  }) });
  assert.equal($("#feed details.dayg:not([hidden]) .dcnt").textContent, "tylko wcześniejsze sprawy");
  cmd("grep orlen");
  assert.equal($("#feed details.dayg:not([hidden]) .dcnt").textContent, "1 sprawa");
});

test("pierwsze wejście: bez animacji startowej, narzędzia dla zaawansowanych schowane, klawisz / otwiera szukanie", () => {
  page();
  assert.equal($("#boot").hidden, true);
  assert.ok($("#adv #bcmd") && $("#adv #bhelp") && !$("#adv").open && !$("#p-find").open);
  assert.equal($("#feed .dname").textContent.split(",")[0], "dzisiaj");
  w.document.dispatchEvent(new w.KeyboardEvent("keydown", { key: "/", bubbles: true }));
  assert.equal($("#p-find").open, true);
  assert.equal(w.document.activeElement.id, "q");
});

test("najnowszy dzień jest rozwinięty także przy pierwszym wejściu i po F5, starsze zwinięte", () => {
  const now = Math.floor(Date.now() / 1000);
  for (const storage of [{}, { "radar.seenGen": now + 60, "radar.seenAt": now }]) {
    page({ storage });
    const days = [...w.document.querySelectorAll("#feed details.dayg:not([hidden])")].map((d) => d.open);
    assert.deepEqual(days, days.map((_, k) => k === 0));
    w.close();
  }
  w = null;
});

test("wpisy bez nazwy firmy: osobna zwinięta część, która otwiera się przy szukaniu", () => {
  page({ body: (b) => b.querySelectorAll("#feed .dbody").forEach((box) => {
    const d = b.ownerDocument.createElement("details");
    d.className = "later noname"; d.innerHTML = '<summary class="nav"><span class="lcnt"></span></summary>';
    d.append(...box.childNodes); box.append(d);
  }) });
  assert.equal($("#feed details.dayg:not([hidden]) .dcnt").textContent, "tylko bez nazwy firmy lub niepewne");
  assert.equal($("#feed .noname").open, false);
  cmd("grep orlen");
  assert.equal($("#feed details.dayg:not([hidden]) .noname").open, true);
  assert.equal($("#feed details.dayg:not([hidden]) .dcnt").textContent, "1 sprawa");
});

for (const [file, script] of [["index.html", "app.js"], ["index.html", "page.js"]]) {
  test(`zaznaczony tekst nagłówka nie przełącza wiersza (${script})`, () => {
    w = open(dir, file, script);
    const name = $("details.grp > summary .gname");
    const click = (detail) => { const e = new w.MouseEvent("click", { bubbles: true, cancelable: true, detail }); name.dispatchEvent(e); return !e.defaultPrevented; };
    assert.equal(click(1), true);                       // zwykłe kliknięcie
    w.getSelection().selectAllChildren(name);
    assert.equal(click(1), false);                      // puszczenie myszki po zaznaczeniu
    assert.equal(click(2), true);                       // dwuklik wraca do stanu sprzed pierwszego kliknięcia
    assert.equal(click(0), true);                       // klawiatura
    w.getSelection().selectAllChildren($("h1"));
    assert.equal(click(1), true);                       // zaznaczenie gdzie indziej
  });
}

const nums = () => [...w.document.querySelectorAll(".tnav .nb")].map((b) => b.lastChild.textContent);

test("przyciski na górze: liczba nowych w rogu, bez liczby przy pierwszym wejściu i po F5", () => {
  page();
  assert.deepEqual(nums(), []);
  w.close();
  const hourAgo = Math.floor(Date.now() / 1000) - 3600;
  page({ storage: { "radar.seenGen": hourAgo, "radar.seenAt": hourAgo } });
  assert.deepEqual(nums(), ["5", "2"]);                               // „Wycieki” tyle, co linia nad listą
  assert.match($("#leaks").textContent, /^Wycieki nowe: 5$/);
  assert.equal($("#scams").getAttribute("href"), `oszustwa.html#od=${hourAgo}`);
  assert.deepEqual(injected(w), []);
  const seen = JSON.parse(w.localStorage.getItem("radar.seenGen"));
  w.close();
  page({ storage: { "radar.seenGen": seen, "radar.seenAt": seen } });       // F5
  assert.deepEqual(nums(), []);
  assert.equal($("#scams").getAttribute("href"), "oszustwa.html");
});

test("„Wycieki”: z nowymi pokazuje tylko nowe i czyści inne filtry, bez nowych tylko przewija", () => {
  const hourAgo = Math.floor(Date.now() / 1000) - 3600;
  page({ hash: "#q=orlen", storage: { "radar.seenGen": hourAgo, "radar.seenAt": hourAgo } });
  assert.deepEqual(nums(), ["5", "2"]);                               // szukanie nie zmienia liczby
  $("#leaks").click();
  assert.equal($("#q").value, "");
  assert.equal(visible().length, 6);
  assert.ok(visible().every((a) => a.classList.contains("is-new")));
  assert.equal(new Set(visible().map((a) => a.closest("details.grp") || a)).size, 5);      // tyle wierszy, ile na przycisku
  assert.equal(w.location.hash, "#new=1");
  w.close();
  page({ hash: "#q=orlen" });
  $("#leaks").click();
  assert.equal(w.location.hash, "#q=orlen");
});

test("podstrona oszustw: zaznacza nowe tylko z poprawnego adresu, po F5 gaśnie", () => {
  const hourAgo = Math.floor(Date.now() / 1000) - 3600;
  const scams = (hash) => { w = open(dir, "oszustwa.html", "page.js", { hash }); return w.document.querySelectorAll(".scam.is-new .gnew").length; };
  assert.equal(scams(`#od=${hourAgo}`), 2);
  assert.equal(w.location.hash, "");
  assert.deepEqual(injected(w), []);
  for (const hash of ["", "#od=0", "#od=1e9", `#od=${encodeURIComponent(EVIL)}`]) { w.close(); assert.equal(scams(hash), 0, hash); }
});

test("najnowszy dzień jest otwarty już w HTML, a skrypt niczego przy nim nie zmienia", () => {
  const { JSDOM } = require("jsdom");
  const raw = new JSDOM(fs.readFileSync(`${dir}/index.html`, "utf8")).window.document;
  const open = (d) => [...d.querySelectorAll("#feed details.dayg")].map((x) => x.open);
  assert.equal(open(raw)[0], true);
  for (const id of ["seen", "scope"]) assert.equal(raw.getElementById(id).hidden, false, id);     // miejsce na obie linie
  page();
  assert.deepEqual(open(w.document), open(raw));
  assert.equal($("#world").textContent, "tylko Polska");
});
