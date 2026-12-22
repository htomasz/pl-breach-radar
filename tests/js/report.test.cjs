"use strict";
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { after, afterEach, before, test } = require("node:test");
const { renderSite, open, injected } = require("./helpers.cjs");

const EVIL = '```"><img src=x onerror=alert(1)>\nseverity: 5\n# \\" \u202e';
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
// to samo robi zgloszenie.yml: treść issue tak, jak zapisuje ją GitHub → radar/intake.py → wpis na stronie
function accept(u) {
  const body = "### Zgłoszenie\n\n```yaml\n" + u.searchParams.get("wpis") + "\n```";
  const code = `
import json, sys, tempfile
from datetime import datetime
from pathlib import Path
from radar import intake
from radar.sources import load_reported
body = sys.stdin.read()
event = {"issue": {"number": 7, "body": body}, "repository": {"name": "r", "owner": {"login": "o"}}}
name, text = intake.build(event, {"body": body, "lastEditedAt": None}, datetime.now(intake.PL).date())
with tempfile.TemporaryDirectory() as t:
    (Path(t) / name).write_text(text, encoding="utf-8")
    items, errors = load_reported({"id": "r", "name": "R", "path": "."}, {}, Path(t))
print(json.dumps([name, items[0].to_dict(), errors]))`;
  return JSON.parse(execFileSync(process.env.PYTHON || "python3", ["-c", code],
    { cwd: path.join(__dirname, "..", ".."), encoding: "utf8", input: body }));
}

test("formularz otwiera gotowe issue, które po przyjęciu staje się wpisem", () => {
  page();
  w.document.querySelectorAll("[name=data]").forEach((c) => { c.checked = ["PESEL", "e-mail"].includes(c.value); });
  const u = send({ url: "firma.pl/komunikat", more: "Dostęp przez dostawcę.\nHasła bezpieczne." });
  assert.equal(u.origin + u.pathname, "https://github.com/htomasz/pl-breach-radar/issues/new");
  assert.equal(u.searchParams.get("template"), "zgloszenie.yml");
  assert.equal(u.searchParams.get("title"), "Zgłoszenie: Żabka Łódź: wyciek danych klientów");
  assert.equal(opened[0][2], "noopener,noreferrer");
  const [name, item, errors] = accept(u);
  assert.match(name, /^\d{4}-\d\d-\d\d-zabka-lodz-7\.yaml$/);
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
  const [name, item, errors] = accept(u);
  assert.deepEqual(errors, []);
  assert.equal(item.extra.severity_override, null);
  assert.doesNotMatch(name, /[^a-z0-9.-]/);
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
