/* PL Breach Radar — wyszukiwarka w archiwum (wszystkie miesiące + bieżące wpisy).
   Dane wstawiane tylko przez textContent; linki wyłącznie http(s). */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const q = $("#aq"), res = $("#ares"), info = $("#ainfo");
  const MAX = 300;
  let rows = [];
  try { const t = localStorage.getItem("radar.theme"); if (t) document.documentElement.dataset.theme = JSON.parse(t); } catch (e) { /* brak */ }

  const getJSON = (u) => fetch(u, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const safe = (u) => (/^https?:\/\//i.test(u || "") ? u : "");

  async function load() {
    const idx = (await getJSON("archive/index.json")) || { months: [] };
    const cur = await getJSON("items.json");
    const parts = await Promise.all(idx.months.map((m) => getJSON(`archive/${encodeURIComponent(m.month)}.json`)));
    const seen = new Set();
    for (const list of [cur ? cur.items : [], ...parts]) {
      for (const d of list || []) {
        if (!d || seen.has(d.id)) continue;
        seen.add(d.id);
        const ex = d.extra || {};
        rows.push({ d, ts: Date.parse(d.published) || 0,
          hay: [d.title, d.summary, d.source_name, ex.orig_title, ex.domain, d.group].filter(Boolean).join(" ").toLowerCase() });
      }
    }
    rows.sort((a, b) => b.ts - a.ts);
    const first = rows.length ? new Date(rows[rows.length - 1].ts).toLocaleDateString("pl-PL") : "—";
    info.textContent = `// ${rows.length} wpisów od ${first} · ${idx.months.length} mies. w archiwum`;
    const h = new URLSearchParams(location.hash.slice(1)).get("q");
    if (h) q.value = h;
    render();
  }

  function render() {
    const words = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const hits = words.length ? rows.filter((r) => words.every((w) => r.hay.includes(w))) : rows.slice(0, 50);
    res.textContent = "";
    for (const { d, ts } of hits.slice(0, MAX)) {
      const a = document.createElement("article");
      const t = document.createElement("div"); t.className = "t";
      t.textContent = ts ? new Date(ts).toLocaleDateString("pl-PL") : "";
      const c = document.createElement("div"); c.className = "c";
      const tag = document.createElement("span"); tag.className = "tag"; tag.textContent = `[${d.source_name || d.source}]`;
      const l = document.createElement("a"); l.textContent = d.title || "";
      const u = safe(d.url); if (u) { l.href = u; l.target = "_blank"; l.rel = "noopener noreferrer nofollow"; }
      c.append(tag, l);
      if (d.summary && !d.summary.startsWith("Article URL:")) {
        const s = document.createElement("div"); s.className = "sum"; s.textContent = d.summary; c.append(s);
      }
      a.append(t, c); res.append(a);
    }
    if (words.length) {
      const p = document.createElement("p"); p.className = "dim";
      p.textContent = hits.length > MAX ? `// ${hits.length} trafień, pokazuję ${MAX}` : `// ${hits.length} trafień`;
      res.prepend(p);
      history.replaceState(null, "", "#q=" + encodeURIComponent(q.value.trim()));
    }
  }

  let tmr = null;
  q.addEventListener("input", () => { clearTimeout(tmr); tmr = setTimeout(render, 120); });
  load();
})();
