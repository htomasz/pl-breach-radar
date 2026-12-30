/* PL Breach Radar — mapa ataków. Wczytywana dopiero po rozwinięciu panelu #p-map (app.js).
   Dane (mapa.json) mają nazwy z internetu, więc trafiają na stronę wyłącznie przez textContent i setAttribute. */
(() => {
  "use strict";
  const box = document.getElementById("p-map"), root = document.getElementById("map"), list = document.getElementById("maplist");
  if (!box || !root || root.dataset.on) return;
  root.dataset.on = "1";
  const NS = "http://www.w3.org/2000/svg";
  let R = {};
  try { R = JSON.parse(document.body.dataset.radar || "{}"); } catch (e) { /* bez nazw branż */ }
  const SECT = R.sectors && typeof R.sectors === "object" ? R.sectors : {};
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const svg = (tag, attrs = {}, text) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const cases = (n) => n + " " + (n === 1 ? "sprawa" : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? "sprawy" : "spraw");

  // ikonki branż: 24×24, same kreski; branża dopisana w config.yaml dostaje kropkę
  const ICONS = {
    handel: "M3 4h2.4l2.2 10.5h10.2L20 7.5H6.2M7.5 19a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0M15 19a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0",
    finanse: "M3 9.5 12 4l9 5.5zM5.5 9.5V17M10 9.5V17M14 9.5V17M18.5 9.5V17M3 20h18",
    it: "M3.5 4h17v6.5h-17zM3.5 13.5h17V20h-17zM7 7.3h.01M7 16.8h.01M11 7.3h6M11 16.8h6",
    administracja: "M12 6.5V3h4v2.2h-4M5 11a7 4.5 0 0 1 14 0zM5.5 11v7M9.8 11v7M14.2 11v7M18.5 11v7M3 20.5h18",
    uslugi: "M4 17h16a8 8 0 0 0-16 0zM2.5 20h19M12 9V6.5M10.3 6.3h3.4",
    transport: "M2.5 6h11v11h-11zM13.5 10h4.3l3.7 3.7V17h-8zM5 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0M15 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
    produkcja: "M3 20V10l5.5 3.5V10l5.5 3.5V4h4l1.5 16zM7 17h2M12.5 17h2",
    media: "M3 7h18v12.5H3zM8 3l4 4 4-4M10.3 10.5v5.5l4.7-2.750z",
    energetyka: "M13.5 2.5 5 13.5h6l-1 8 8.5-11.5h-6z",
    zdrowie: "M9 3.5h6V9h5.5v6H15v5.5H9V15H3.5V9H9z",
    edukacja: "M12 5 1.5 10 12 15l10.5-5zM6 12.3V17c3 2.6 9 2.6 12 0v-4.7M22.5 10v6",
    telekom: "M12 12v9M8.5 21h7M8.5 15.3a5 5 0 1 1 7 0M5.6 18a9 9 0 1 1 12.8 0M10.7 11.5a1.3 1.3 0 1 0 2.6 0a1.3 1.3 0 1 0-2.6 0",
  };
  const DOT = "M8 12a4 4 0 1 0 8 0a4 4 0 1 0-8 0";
  const icon = (id) => svg("path", { d: has(ICONS, id) ? ICONS[id] : DOT, class: "mi" });

  const load = (url) => fetch(url).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
  const start = () => {
    root.replaceChildren(el("p", "dim", "Wczytuję mapę…"));
    // dane bez cache: strona i mapa mają pokazywać ten sam przebieg radaru
    Promise.all([load(box.dataset.shapes), load(box.dataset.cases + "?v=" + (+R.generated || 0))]).then(([s, d]) => draw(s, d)).catch(() => {
      const again = el("button", "seenbtn", "Spróbuj jeszcze raz");
      again.type = "button"; again.onclick = start;
      const p = el("p", "dim", "Nie udało się wczytać mapy. "); p.append(again);
      root.replaceChildren(p);
    });
  };

  function draw(shapes, data) {
    const C = shapes.c, DAY = 86400000, narrow = matchMedia("(max-width:640px)").matches, K = narrow ? 1.35 : 1;      // na telefonie mapa jest mniejsza, więc napisy większe
    const t0 = Date.parse(data.days[0]), N = Math.min(366, Math.max(1, Math.round((Date.parse(data.days[1]) - t0) / DAY) + 1));
    const text = (n) => new Date(t0 + (n - 1) * DAY).toLocaleDateString("pl-PL", { day: "numeric", month: "long", timeZone: "UTC" });
    // day: 1…N; 0 = sprawa sprzed tego okresu, o której nadal się pisze: jest na mapie, nie ma jej na wykresie
    const all = data.cases.filter((c) => c && has(C, c.c)).map((c) => ({ c: c.c, n: String(c.n || ""), s: (Array.isArray(c.s) ? c.s : []).filter((x) => has(SECT, x)),
      day: Math.min(N, Math.max(0, Math.round((Date.parse(c.d) - t0) / DAY) + 1)) || 0 }));
    const st = { view: narrow ? "europe" : "world", line: false, day: N, sector: "" };
    let timer = null;

    /* ── przyciski, wykres, suwak ── */
    const pick = (label, options, get, set) => {
      const g = el("div", "mtg"); g.setAttribute("role", "group"); g.setAttribute("aria-label", label);
      const bs = options.map(([id, name]) => { const b = el("button", "", name); b.type = "button"; b.onclick = () => { set(id); update(); }; g.append(b); return [id, b]; });
      return [g, () => bs.forEach(([id, b]) => b.setAttribute("aria-pressed", String(get() === id)))];
    };
    const [mode, showMode] = pick("Co pokazać", [[false, "Wszystkie"], [true, "Linia czasu"]], () => st.line, (v) => { stop(); st.line = v; });
    const [view, showView] = pick("Obszar mapy", [["world", "Świat"], ["europe", "Europa"]], () => st.view, (v) => { st.view = v; });
    const play = el("button", "mplay"); play.type = "button";
    const stop = () => { clearInterval(timer); timer = null; };
    play.onclick = () => {
      if (timer) { stop(); update(); return; }
      if (st.day >= N) st.day = 1;
      timer = setInterval(() => { if (!box.open || st.day >= N) stop(); else st.day++; update(); }, 700);
      update();
    };
    const row = el("div", "mrow"); row.append(mode, play, view);

    const chips = el("div", "mchips"); chips.setAttribute("role", "group"); chips.setAttribute("aria-label", "Branża");
    const size = new Map(); all.forEach((c) => c.s.forEach((x) => size.set(x, (size.get(x) || 0) + 1)));
    const chip = [["", "wszystkie branże", all.length], ...[...size].sort((a, b) => b[1] - a[1]).map(([id, n]) => [id, String(SECT[id]), n])].map(([id, name, n]) => {
      const b = el("button"); b.type = "button";
      if (id) { const i = svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }); i.append(icon(id)); b.append(i); }
      b.append(name + " ", el("b", "", n)); b.onclick = () => { st.sector = st.sector === id ? "" : id; update(); };
      chips.append(b); return [id, b];
    });

    const head = el("p", "mhead"), chart = el("div", "mbars"); chart.setAttribute("aria-hidden", "true");      // to samo mówi suwak i tekst
    const bars = Array.from({ length: N }, (_, n) => {
      const b = el("span"), num = el("small"), fill = el("i"); b.append(num, fill);
      b.onclick = () => { stop(); st.line = true; st.day = n + 1; update(); }; chart.append(b); return [b, num, fill];
    });
    const range = el("input"); range.type = "range"; range.min = 1; range.max = N; range.step = 1; range.setAttribute("aria-label", "Dzień");
    range.oninput = () => { stop(); st.day = +range.value; update(); };
    const ends = el("div", "mends"); ends.append(el("span", "", text(1)), el("span", "", text(N)));
    const now = el("p", "mnow");

    /* ── mapa ── */
    const wrap = el("div", "mwrap"), pan = el("div", "mpan"), out = el("button", "mout"); out.type = "button"; out.onclick = () => { st.view = "world"; update(); };
    const drawn = {};
    const base = (v) => {
      if (drawn[v]) return drawn[v];
      const [w, h] = shapes[v], s = svg("svg", { viewBox: `0 0 ${w} ${h}`, role: "img" }), land = svg("g"), pins = svg("g"), paths = {};
      for (const [cc, c] of Object.entries(C)) { const d = v === "world" ? c.wd : c.ed; if (d) land.append(paths[cc] = svg("path", { d })); }
      s.append(land, pins);
      return (drawn[v] = { s, w, h, pins, paths });
    };
    const label = (p) => {      // kapsułka: ikonka branży, liczba, nazwa kraju, „+2” nowych
      const big = p.big, fs = big ? 20 : 14, num = String(p.n), w = num.length * fs * 0.62 + (p.icon === null ? 18 : fs + 22), h = big ? 32 : 23;
      const g = svg("g", { class: "pin" + (big ? " big" : "") + (p.fresh ? " fresh" : ""), transform: `translate(${p.x.toFixed(1)},${p.y.toFixed(1)}) scale(${K})` });
      g.append(svg("title", {}, p.tip), svg("rect", { x: -w / 2, y: -h / 2, width: w, height: h, rx: h / 2 }));
      if (p.icon !== null) { const i = svg("g", { transform: `translate(${-w / 2 + 7},${-fs / 2 - 0.5}) scale(${(fs + 1) / 24})` }); i.append(icon(p.icon)); g.append(i); }
      g.append(svg("text", { x: p.icon === null ? 0 : w / 2 - 8, y: fs * 0.36, "font-size": fs, "text-anchor": p.icon === null ? "middle" : "end", class: "num" }, num),
        svg("text", { y: h / 2 + 12, "font-size": 11, "text-anchor": "middle", class: "nm" }, p.name));
      if (p.fresh) {
        const t = "+" + p.fresh, bw = t.length * 7.5 + 10;
        g.append(svg("rect", { x: w / 2 - 8, y: -h / 2 - 11, width: bw, height: 17, rx: 8.5, class: "plus1" }),
          svg("text", { x: w / 2 - 8 + bw / 2, y: -h / 2 + 1.5, "font-size": 12, "text-anchor": "middle", class: "plus1t" }, t));
      }
      if (p.go) { g.classList.add("go"); g.addEventListener("click", () => { st.view = p.go; update(); }); }
      return g;
    };
    const apart = (ps, w, h) => {      // sąsiednie kraje: rozsuwa kapsułki, aż przestaną na siebie nachodzić
      ps.forEach((p) => { p.hw = K * (Math.max(20, String(p.n).length * 5 + 16, p.name.length * 2.9) + (p.big ? 6 : 1)); p.hh = K * (p.big ? 27 : 20); });
      for (let k = 0; k < 60; k++) {
        let moved = false;
        for (let i = 0; i < ps.length; i++) for (let j = i + 1; j < ps.length; j++) {
          const a = ps[i], b = ps[j], dx = b.x - a.x, dy = b.y - a.y, ox = a.hw + b.hw - Math.abs(dx), oy = a.hh + b.hh - Math.abs(dy);
          if (ox <= 0 || oy <= 0) continue;
          moved = true;
          const s = (v) => (v < 0 ? -1 : 1), step = (Math.min(ox, oy) + 0.5) / 2, ka = a.big ? 0 : b.big ? 2 : 1, kb = 2 - ka;
          if (ox < oy) { a.x -= s(dx) * step * ka; b.x += s(dx) * step * kb; } else { a.y -= s(dy) * step * ka; b.y += s(dy) * step * kb; }
        }
        ps.forEach((p) => { p.x = Math.max(p.hw, Math.min(w - p.hw, p.x)); p.y = Math.max(24, Math.min(h - 26, p.y)); });
        if (!moved) break;
      }
      return ps;
    };
    const names = (cs, max) => {
      const got = [...new Set(cs.map((c) => c.n).filter(Boolean))], rest = cs.length - Math.min(got.length, max);
      return got.slice(0, max).join(", ") + (got.length && rest > 0 ? ` i jeszcze ${rest}` : "");
    };

    function update() {
      const mine = all.filter((c) => !st.sector || c.s.includes(st.sector));
      const seen = st.line ? mine.filter((c) => c.day <= st.day) : mine;
      const fresh = st.line ? mine.filter((c) => c.day === st.day) : [];
      showMode(); showView();
      chip.forEach(([id, b]) => b.setAttribute("aria-pressed", String(id === st.sector)));
      play.hidden = !st.line; play.textContent = timer ? "❚❚ Zatrzymaj" : "▶ Odtwórz";

      /* wykres: każda sprawa raz, w dniu pierwszego wpisu */
      const per = Array(N + 1).fill(0); mine.forEach((c) => per[c.day]++);
      const top = Math.max(1, ...per.slice(1));
      head.textContent = `Nowe sprawy dzień po dniu${st.sector ? ": " + SECT[st.sector] : ""}. Każda liczy się raz, w dniu pierwszego wpisu.`;
      bars.forEach(([b, num, fill], n) => {
        const v = per[n + 1];
        b.className = st.line && n + 1 === st.day ? "on" : st.line && n + 1 > st.day ? "off" : "";
        b.title = `${text(n + 1)}: ${v ? cases(v) : "nic nowego"}`; num.textContent = v || ""; fill.style.height = (v / top) * 44 + "px";
      });
      range.hidden = !st.line; range.value = st.day; range.setAttribute("aria-valuetext", `${text(st.day)}, nowe: ${fresh.length}, razem: ${seen.length}`);
      now.hidden = !st.line;
      const who = names(fresh, narrow ? 4 : 8);
      now.replaceChildren(el("b", "", `${text(st.day)}, nowe: ${fresh.length}.`), ` ${who ? who + ". " : ""}Razem: ${seen.length}.`);

      /* kraje */
      const by = new Map();
      seen.forEach((c) => { const e = by.get(c.c) || { n: 0, fresh: 0, s: new Map(), cs: [] }; e.n++; e.cs.push(c); if (c.s[0]) e.s.set(c.s[0], (e.s.get(c.s[0]) || 0) + 1); by.set(c.c, e); });
      fresh.forEach((c) => by.get(c.c).fresh++);
      const m = base(st.view), eu = st.view === "europe", ps = [], far = { n: 0, fresh: 0 }, near = { n: 0, fresh: 0 };
      Object.entries(m.paths).forEach(([cc, p]) => { const e = by.get(cc); p.setAttribute("class", !e ? "" : e.fresh ? "fresh" : e.n >= 10 ? "l4" : e.n >= 4 ? "l3" : e.n >= 2 ? "l2" : "l1"); });
      by.forEach((e, cc) => {
        const c = C[cc], side = c.eu ? near : far; side.n += e.n; side.fresh += e.fresh;
        if (eu ? !c.eu : c.eu) return;
        const [x, y] = eu ? c.e : c.w;
        const icon = st.sector || ([...e.s].sort((a, b) => b[1] - a[1])[0] || [""])[0];
        ps.push({ x, y, n: e.n, fresh: e.fresh, icon, name: c.n, big: eu && cc === "PL", tip: `${c.n}: ${cases(e.n)}. ${names(e.cs, 12)}` });
      });
      if (!eu && near.n) ps.push({ x: C.PL.w[0] - 6, y: C.PL.w[1] + 14, n: near.n, fresh: near.fresh, icon: null, name: "Europa", big: true, go: "europe", tip: "Pokaż Europę z bliska" });
      m.pins.replaceChildren(...apart(ps, m.w, m.h).map(label));
      m.s.setAttribute("aria-label", `Mapa: ${eu ? "Europa" : "świat"}, ${cases(seen.length)}. Liczby według krajów są w tekście pod mapą.`);
      if (pan.firstChild !== m.s) {
        pan.replaceChildren(m.s);
        if (narrow) pan.scrollLeft = (eu ? C.PL.e[0] : C.PL.w[0]) / m.w * pan.scrollWidth - pan.clientWidth / 2;      // Polska na środku
      }
      out.hidden = !eu || !far.n; out.textContent = `poza Europą: ${far.n}${far.fresh ? ` (+${far.fresh})` : ""}`;

      const order = [...by].sort((a, b) => b[1].n - a[1].n || C[a[0]].n.localeCompare(C[b[0]].n, "pl"));
      const none = !st.sector && !st.line && data.unknown > 0 ? ` Bez ustalonego kraju: ${+data.unknown}.` : "";
      list.textContent = (order.length ? `${cases(seen.length)} według kraju ofiary: ${order.map(([cc, e]) => `${C[cc].n} ${e.n}`).join(", ")}.` : "Brak spraw.") + none;
    }

    wrap.append(pan, out);
    root.replaceChildren(row, chips, head, chart, range, ends, now, wrap);
    update();
    box.addEventListener("toggle", () => { if (!box.open && timer) { stop(); update(); } });
  }
  start();
})();
