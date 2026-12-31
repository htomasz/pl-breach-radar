/* PL Breach Radar — archiwum: drzewo rok → miesiąc → dzień i wyszukiwarka po całości.
   Plik miesiąca pobierany jest dopiero po rozwinięciu miesiąca, a wszystkie — dopiero przy szukaniu.
   Dane wstawiane tylko przez textContent; linki wyłącznie http(s). */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const q = $("#aq"), res = $("#ares"), tree = $("#atree"), info = $("#ainfo");
  const MAX = 300;
  const MONTHS = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień",
    "wrzesień", "październik", "listopad", "grudzień"];
  try { const t = localStorage.getItem("radar.theme"); if (t) document.documentElement.dataset.theme = JSON.parse(t); } catch (e) { /* brak */ }

  const getJSON = (u) => fetch(u, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
  const safe = (u) => (/^https?:\/\//i.test(u || "") ? u : "");
  const plural = (n) => n === 1 ? "wpis" : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14)) ? "wpisy" : "wpisów";
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  // dzień i godzina w czasie polskim, jak na stronie głównej („2026-12-05 11:00”)
  const warsaw = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  const stamp = (d) => { const ts = Date.parse(d.published); return ts ? warsaw.format(ts) : ""; };
  const dayOf = (d) => stamp(d).slice(0, 10);
  const GEN = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia",
    "września", "października", "listopada", "grudnia"];
  const dayName = (k, year) => { const [y, m, n] = k.split("-"); return GEN[+m - 1] ? `${+n} ${GEN[+m - 1]}${year ? " " + y : ""}` : k; };

  let months = [];                    // [{month: "2026-12", count}] od najnowszego
  const cache = new Map();            // miesiąc → Promise z wpisami
  function loadMonth(m) {
    if (!cache.has(m)) {
      const p = getJSON(`archive/${encodeURIComponent(m)}.json`);
      p.catch(() => cache.delete(m));  // błąd sieci: kolejne rozwinięcie spróbuje jeszcze raz
      cache.set(m, p);
    }
    return cache.get(m);
  }

  function row(d, withDate) {
    const a = el("article"), c = el("div", "c");
    const ts = Date.parse(d.published) || 0;
    const t = el("div", "t", !ts ? "" : withDate ? dayName(dayOf(d), true) : stamp(d).slice(11, 16));
    if (ts) t.title = new Date(ts).toLocaleString("pl-PL");
    c.append(el("span", "tag", `${d.source_name || d.source}${d.cat ? " · " + d.cat : ""}`));
    const l = el("a", "", d.title || "");
    const u = safe(d.url); if (u) { l.href = u; l.target = "_blank"; l.rel = "noopener noreferrer nofollow"; }
    c.append(l);
    if (d.summary && !d.summary.startsWith("Article URL:")) c.append(el("div", "sum", d.summary));
    const links = ((d.extra || {}).links || []).filter((x) => safe(x.url));
    if (links.length) {                 // zgłoszenie z kilkoma linkami
      const ul = el("ul", "links");
      for (const x of links) {
        const li = el("li"), k = el("a", "", x.name || x.url);
        k.href = x.url; k.target = "_blank"; k.rel = "noopener noreferrer nofollow";
        li.append(k); ul.append(li);
      }
      c.append(ul);
    }
    a.append(t, c);
    if (d.kind === "reported") a.className = "reported";
    if (d.kind === "ransomware") a.className = "rw";
    return a;
  }

  /* ── drzewo ─────────────────────────────────────────── */
  function branch(cls, label, count, fill) {
    const d = el("details", "dayg " + cls), s = el("summary", "day");
    s.append(el("span", "dchev", "▶"), label, el("span", "dcnt", `${count} ${plural(count)}`));
    const body = el("div", "dbody"); d.append(s, body);
    let done = false;
    d.addEventListener("toggle", async () => {
      if (!d.open || done) return;
      done = true;
      try { await fill(body); } catch (e) { done = false; body.textContent = ""; body.append(el("p", "dim", "Nie udało się wczytać. Zwiń i rozwiń jeszcze raz.")); }
    });
    return d;
  }

  async function fillMonth(body, m) {
    body.textContent = ""; body.append(el("p", "dim", "Wczytuję…"));
    const rows = await loadMonth(m);
    const days = new Map();
    for (const d of rows) { const k = dayOf(d); if (!days.has(k)) days.set(k, []); days.get(k).push(d); }
    body.textContent = "";
    for (const k of [...days.keys()].sort().reverse()) {
      const list = days.get(k);
      body.append(branch("ad", dayName(k), list.length, (b) => { b.textContent = ""; b.append(...list.map((d) => row(d, false))); }));
    }
  }

  function buildTree() {
    const years = new Map();
    for (const m of months) { const y = m.month.slice(0, 4); if (!years.has(y)) years.set(y, []); years.get(y).push(m); }
    let first = true;
    for (const [y, ms] of years) {
      const d = branch("ay", y, ms.reduce((s, m) => s + m.count, 0), (body) => {
        body.append(...ms.map((m) => branch("am", MONTHS[+m.month.slice(5, 7) - 1] || m.month, m.count, (b) => fillMonth(b, m.month))));
      });
      tree.append(d);
      if (first) { d.open = true; first = false; }      // najnowszy rok od razu rozwinięty
    }
  }

  /* ── wyszukiwarka po całości ─────────────────────────── */
  let all = null;
  async function everything() {
    if (all) return all;
    const parts = await Promise.all(months.map((m) => loadMonth(m.month)));
    const rows = parts.flat().map((d) => { const ex = d.extra || {};
      return { d, hay: [d.title, d.summary, d.source_name, ex.orig_title, ex.domain, d.cat, ...(ex.links || []).map((x) => x.name), dayOf(d), dayName(dayOf(d), true)].filter(Boolean).join(" ").toLowerCase() }; });
    rows.sort((a, b) => (Date.parse(b.d.published) || 0) - (Date.parse(a.d.published) || 0));
    all = rows;
    return all;
  }

  let run = 0;
  async function render() {
    const text = q.value.trim(), words = text.toLowerCase().split(/\s+/).filter(Boolean), my = ++run;
    history.replaceState(null, "", words.length ? "#q=" + encodeURIComponent(text) : location.pathname + location.search);
    tree.hidden = !!words.length;
    res.textContent = "";
    if (!words.length) return;
    res.append(el("p", "dim", "Szukam…"));
    let rows;
    try { rows = await everything(); } catch (e) {
      if (my === run) { res.textContent = ""; res.append(el("p", "dim", "Nie udało się wczytać całego archiwum. Spróbuj ponownie.")); }
      return;
    }
    if (my !== run) return;                               // w międzyczasie wpisano coś innego
    const hits = rows.filter((r) => words.every((w) => r.hay.includes(w)));
    res.textContent = "";
    res.append(el("p", "dim", `Znaleziono: ${hits.length}${hits.length > MAX ? `, pokazujemy ${MAX} najnowszych` : ""}`),
      ...hits.slice(0, MAX).map((r) => row(r.d, true)));
  }

  async function start() {
    try { months = (await getJSON("archive/index.json")).months || []; } catch (e) { info.textContent = "Nie udało się wczytać archiwum. Odśwież stronę."; return; }
    const n = months.reduce((s, m) => s + m.count, 0);
    info.textContent = months.length ? `Razem ${n} ${plural(n)} od ${dayName(months[months.length - 1].month + "-01", true).replace("1 ", "")}.` : "Archiwum jest puste.";
    buildTree();
    const h = new URLSearchParams(location.hash.slice(1)).get("q");
    if (h) { q.value = h; render(); }
  }

  let tmr = null;
  q.addEventListener("input", () => { clearTimeout(tmr); tmr = setTimeout(render, 150); });
  start();
})();
