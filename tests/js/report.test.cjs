"use strict";
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { after, afterEach, before, test } = require("node:test");
const { renderSite, open, injected } = require("./helpers.cjs");

const EVIL = '"><img src=x onerror=alert(1)>\nseverity: 5\n# \\" \u202e';
let dir, w, opened;
before(() => { dir = renderSite(); });
after(() => fs.rmSync(dir, { recursive: true, force: true }));
afterEach(() => { if (w) w.close(); w = null; });

const $ = (s) => w.document.querySelector(s);
function page() {
  w = open(dir, "zglos.html", "report.js");
  opened = [];
  w.open = (...a) => { opened.push(a); return null; };
}
function send(v = {}) {
  const f = { firm: "Żabka Łódź", more: "", url: "", ...v };
  $("#r-firm").value = f.firm; $("#r-more").value = f.more; $("#r-url").value = f.url;
  $("#r-what").selectedIndex = 1; $("#r-src").selectedIndex = 1; $("#r-ok").checked = f.ok !== false;
  if (f.date) $("#r-date").value = f.date;
  $("#report").requestSubmit();
  return opened.length ? new URL(opened.at(-1)[0]) : null;
}
// ten sam odczyt i kontrola co w Actions: python -m radar --validate
function validate(u) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "zgl-"));
  try {
    fs.mkdirSync(path.join(root, "reported"));
    fs.writeFileSync(path.join(root, "reported", u.searchParams.get("filename")), u.searchParams.get("value"));
    const code = "import json,sys;from pathlib import Path;from radar.sources import load_reported as l;" +
      "i,e=l({'id':'r','name':'R','path':'reported'},{'retention_days':99999},Path(sys.argv[1]));" +
      "print(json.dumps([[x.to_dict() for x in i],e]))";
    return JSON.parse(execFileSync(process.env.PYTHON || "python3", ["-c", code, root],
      { cwd: path.join(__dirname, "..", ".."), encoding: "utf8" }));
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
}

test("formularz otwiera GitHuba z gotowym plikiem, który przechodzi kontrolę", () => {
  page();
  w.document.querySelectorAll("[name=data]").forEach((c) => { c.checked = ["PESEL", "e-mail"].includes(c.value); });
  const u = send({ url: "firma.pl/komunikat", more: "Dostęp przez dostawcę.\nHasła bezpieczne." });
  assert.equal(u.origin + u.pathname, "https://github.com/htomasz/pl-breach-radar/new/main/reported");
  assert.match(u.searchParams.get("filename"), /^\d{4}-\d\d-\d\d-zabka-lodz\.yaml$/);
  assert.equal(u.searchParams.get("message"), "report: Żabka Łódź: wyciek danych klientów");
  assert.equal(opened[0][2], "noopener,noreferrer");
  const [[item], errors] = validate(u);
  assert.deepEqual(errors, []);
  assert.equal(item.title, "Żabka Łódź: wyciek danych klientów");
  assert.equal(item.url, "https://firma.pl/komunikat");
  assert.deepEqual(item.extra.data_leaked, ["PESEL", "e-mail"]);
  assert.ok(new Date(item.published) <= new Date());
  assert.equal($("#r-link").href, u.href);
  assert.equal($("#r-done").hidden, false);
});

test("wrogi tekst nie dodaje pól do pliku ani znaczników do strony", () => {
  page();
  const u = send({ firm: `Zła ${EVIL}`, more: EVIL });
  const [[item], errors] = validate(u);
  assert.deepEqual(errors, []);
  assert.equal(item.extra.severity_override, null);
  assert.doesNotMatch(u.searchParams.get("filename"), /[^a-z0-9.-]/);
  assert.deepEqual(injected(w), []);
});

test("dane osobowe i złe linki zatrzymują zgłoszenie", () => {
  for (const bad of [{ more: "pisz na jan@example.pl" }, { more: "tel. 600 700 800" }, { more: "PESEL 44051401359" },
    { more: "Dzień dobry Tomasz" }, { more: "PL 61 1090 1014 0000 0712 1981 2874" }, { firm: "jan@example.pl" },
    { url: "https://firma.pl/?token=abc" }, { url: "http://firma.pl" }, { url: "javascript:alert(1)" },
    { url: "https://abc.onion/x" }, { url: "https://a:b@firma.pl" }, { firm: "..." }, { ok: false }, { date: "2020-01-01" }]) {
    page();
    assert.equal(send(bad), null, JSON.stringify(bad));
    if (bad.ok !== false && !bad.date) assert.equal($("#r-err").hidden, false);
    w.close();
  }
  w = null;
});

test("najdłuższe zgłoszenie mieści się w adresie", () => {
  page();
  w.document.querySelectorAll("[name=data]").forEach((c) => { c.checked = true; });
  assert.ok(send({ firm: "ż".repeat(80), more: "ż".repeat(400), url: "https://firma.pl/" + "a".repeat(480) }).href.length < 8000);
});
