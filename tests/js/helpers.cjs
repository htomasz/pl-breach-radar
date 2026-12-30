"use strict";
// Prawdziwa strona wygenerowana przez radar, uruchomiona w jsdom razem z jej skryptem.
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { JSDOM } = require("jsdom");

function renderSite(...args) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "radar-"));
  execFileSync(process.env.PYTHON || "python3", [path.join(__dirname, "render_page.py"), dir, ...args], { stdio: "inherit" });
  return dir;
}

function open(dir, page, script, { hash = "", fetch, storage = {}, body } = {}) {
  const dom = new JSDOM(fs.readFileSync(path.join(dir, page), "utf8"), {
    url: `https://radar.example/${page}${hash}`, runScripts: "outside-only", pretendToBeVisual: true,
  });
  const w = dom.window;
  if (body) body(w.document.body);
  // tego jsdom nie ma
  w.matchMedia = () => ({ matches: true });
  w.Element.prototype.scrollIntoView = () => {};
  w.fetch = fetch || (() => Promise.reject(new Error("offline")));
  for (const [k, v] of Object.entries(storage)) w.localStorage.setItem(k, JSON.stringify(v));
  w.eval(fs.readFileSync(path.join(dir, script), "utf8"));
  return w;
}

// Ślady wstrzyknięcia: obce znaczniki, atrybuty on*, niebezpieczne linki.
function injected(w) {
  const bad = [];
  for (const el of w.document.querySelectorAll("*")) {
    if (el.tagName === "SCRIPT" && !/^(app|archive|mapa|page|report)\.js\?v=/.test(el.getAttribute("src") || "")) bad.push(el.outerHTML);
    if (el.tagName === "IMG" && el.getAttribute("src") === "x") bad.push(el.outerHTML);
    for (const a of el.attributes) {
      if (/^on/i.test(a.name)) bad.push(`${el.tagName} ${a.name}`);
      if (a.name === "href" && el.rel !== "icon" && /^\s*(javascript|data|vbscript):/i.test(a.value)) bad.push(`${el.tagName} ${a.value}`);
    }
  }
  return bad;
}

module.exports = { renderSite, open, injected };
