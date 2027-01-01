/* PL Breach Radar — klawiatura, paleta komend, filtry, motywy */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  let R = {};
  try { R = JSON.parse(document.body.dataset.radar || "{}"); } catch (e) { /* brak danych */ }
  const LS = {
    get(k, d) { try { const v = localStorage.getItem("radar." + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem("radar." + k, JSON.stringify(v)); } catch (e) { /* tryb prywatny */ } },
  };
  const SECT = R.sectors && typeof R.sectors === "object" ? R.sectors : {};
  const ATK = R.attacks && typeof R.attacks === "object" ? R.attacks : {};
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const NOW = Date.now() / 1000;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ── motywy ─────────────────────────────────────────── */
  const THEMES = ["green", "amber", "blue"];
  const setTheme = (t) => { if (!THEMES.includes(t)) return false; document.documentElement.dataset.theme = t; LS.set("theme", t); return true; };
  setTheme(LS.get("theme", "green"));

  /* ── czas względny ───────────────────────────────────── */
  const rel = (ts) => {
    const d = NOW - ts;
    if (d < 0) return "za chwilę";
    if (d < 60) return "przed chwilą";
    if (d < 3600) return Math.floor(d / 60) + " min temu";
    if (d < 86400) return Math.floor(d / 3600) + " godz. temu";
    const n = Math.floor(d / 86400);
    return n === 1 ? "1 dzień temu" : n + " dni temu";
  };
  const fullDate = new Intl.DateTimeFormat("pl-PL", { dateStyle: "short", timeStyle: "medium" });   // jeden na stronę: tworzenie jest drogie
  const times = (root) => $$(".t[data-ts]", root).forEach((el) => {
    const ts = +el.dataset.ts;
    if (!el.title) el.title = fullDate.format(ts * 1000);      // własny opis: godzina znalezienia, a nie publikacji
    if (NOW - ts < 7 * 86400 && !el.closest("table")) {
      const r = document.createElement("span"); r.className = "rel"; r.textContent = rel(ts); el.appendChild(r);
    }
  });
  times(document);
  // „dzisiaj” i „wczoraj” zamiast dnia tygodnia; dni liczymy w czasie polskim, jak serwer
  const isoDay = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit" });
  const today = isoDay.format(NOW * 1000), yesterday = new Date(Date.parse(today) - 86400000).toISOString().slice(0, 10);
  $$(".dname[data-day]").forEach((el) => {
    const word = el.dataset.day === today ? "dzisiaj" : el.dataset.day === yesterday ? "wczoraj" : "";
    if (word) el.textContent = el.textContent.replace(/^[^,]+/, word);
  });
  $$("table .t[data-ts]").forEach((el) => { el.textContent = rel(+el.dataset.ts); });

  // sprzątanie po starej, usuniętej wersji „nowe od wizyty” (18.12)
  ["lastVisit", "visitBase", "visitFirst"].forEach((k) => { try { localStorage.removeItem("radar." + k); } catch (e) { /* tryb prywatny */ } });

  /* ── nowe od Twojego poprzedniego wejścia ─────────────────
     W przeglądarce (localStorage) są tylko dwie liczby: seenGen = wersja danych (R.generated),
     którą ostatnio widziałeś, i seenAt = kiedy. Nic nie wychodzi poza przeglądarkę.
     Każde załadowanie strony (też F5) to „widziane”: następne pokaże tylko to, co doszło
     od tamtej wersji danych. Wiele kart dzieli stan.
     Nowy = radar zobaczył go po seenGen i jest opublikowany najwyżej 48 h przed nią
     (stare artykuły z nowo dodanego źródła nie udają nowych). */
  const FRESH = 172800;
  const num = (k) => { const v = LS.get(k, 0); return typeof v === "number" && Number.isFinite(v) && v > 0 && v <= NOW + 86400 ? v : 0; };
  const GEN = Number.isFinite(+R.generated) && +R.generated > 0 ? +R.generated : Math.floor(NOW);
  // migracja z wersji „sesja 30 min”: ostatnia aktywność służy za punkt odniesienia raz
  const legacy = num("seenActive");
  ["seenBase", "seenActive"].forEach((k) => { try { localStorage.removeItem("radar." + k); } catch (e) { /* tryb prywatny */ } });
  const seenBase = num("seenGen") || legacy;
  const seenAt = num("seenAt") || legacy;
  LS.set("seenGen", Math.max(seenBase, GEN)); LS.set("seenAt", Math.floor(NOW));
  const forgetSeen = () => {
    ["seenGen", "seenAt"].forEach((k) => { try { localStorage.removeItem("radar." + k); } catch (e) { /* tryb prywatny */ } });
  };
  const isFresh = (fs, ts) => !!seenBase && +fs > seenBase && +ts > seenBase - FRESH;
  const isNew = (a) => isFresh(a.dataset.fs, a.dataset.ts);
  const nowe = (n) => n === 1 ? "nowy wpis" : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14)) ? "nowe wpisy" : "nowych wpisów";
  let world = LS.get("onlypl", false) !== true;     // domyślnie widać wszystko; „tylko Polska” zostaje w przeglądarce
  let newTotal = 0;
  const markNew = (root) => {
   $$("article", root).forEach((a) => { if (isNew(a)) { a.classList.add("is-new"); newTotal++; } });
   $$("details.grp, details.later", root).forEach((g) => {
    // część zwinięta: artykuł o dwóch firmach raz, a przy „tylko Polska” bez zagranicy
    const later = g.classList.contains("later");
    const n = $$("article.is-new", g).filter((a) => !later || (!a.hasAttribute("data-dup") && (world || a.dataset.region === "pl"))).length;
    if (!n) return;
    const b = document.createElement("span"); b.className = "gnew"; b.textContent = nowe(n).split(" ")[0]; b.prepend(n + " ");
    b.title = n + " od Twojej poprzedniej wizyty"; const gn = $(later ? ".lcnt" : ".gname", g); if (gn) gn.after(b);
   });
  };
  markNew($("#feed"));

  /* ── stan filtrów (↔ URL hash) ───────────────────────── */
  const q = $("#q"), sel = $("#s");
  const st = { q: "", src: "", since: 0, rw: false, sev: 0, day: "", threads: false, sector: "", attack: "", fresh: false };
  const fmtSince = (s) => s % 604800 === 0 ? s / 604800 + "w" : s % 86400 === 0 ? s / 86400 + "d" : s / 3600 + "h";
  const parseSince = (a) => { const m = /^(\d+)\s*([hdw])$/i.exec(a || ""); return m ? +m[1] * { h: 3600, d: 86400, w: 604800 }[m[2].toLowerCase()] : null; };
  const isActive = () => !!(st.q || st.src || st.since || st.rw || st.sev || st.day || st.threads || st.sector || st.attack || st.fresh);

  // „Tylko Polska”: sprawy, które mogą dotyczyć ludzi w Polsce. Kto szuka, wybiera źródło albo dzień, widzi wszystko.
  const inScope = (a) => world || !a.dataset.region || a.dataset.region === "pl" || !!(st.q || st.src || st.day);
  // sprawy (wiersze listy) z czymś nowym: pięć nowych artykułów o jednej firmie to jedna sprawa
  const rowsOf = (list) => new Set(list.map((a) => a.closest("details.grp") || a)).size;
  const freshCount = () => rowsOf($$("#feed article.is-new").filter(inScope));

  /* ── starsze dni ──────────────────────────────────────
     W index.html są trzy najnowsze dni, a ze starszych same nagłówki. Ich wpisy dochodzą z starsze.html (nasza strona,
     te same wiersze) przy pierwszym ruchu na stronie albo od razu, gdy są potrzebne: filtr, „tylko Polska” (liczby przy dniach), nowe wpisy. */
  const oldNew = !!seenBase && +R.older > seenBase;
  let older = $$("#feed details.dayg[data-lazy]").length ? "wait" : "done";      // wait → load → done albo error
  let olderJob = null;
  const getRows = (url) => fetch(url + "?v=" + GEN).then((r) => { if (!r.ok) throw new Error(r.status); return r.text(); })
    .then((t) => { const box = new DOMParser().parseFromString(t, "text/html").getElementById("rows"); if (!box) throw new Error("brak wpisów"); return box; });
  function loadOlder() {
    if (older === "done") return Promise.resolve();
    if (older === "load") return olderJob;
    older = "load"; olderLine();
    olderJob = getRows("starsze.html").then((box) => {
      const got = new Map($$(".dayg", box).map((d) => [$(".dname", d).dataset.day, d]));
      const added = [];
      $$("#feed details.dayg[data-lazy]").forEach((d) => {
        const src = got.get($(".dname", d).dataset.day);
        if (!src) { d.remove(); return; }                  // strona w pamięci przeglądarki starsza niż starsze.html
        // wymieniamy tylko zawartość: kursor, fokus i to, czy dzień jest otwarty, zostają
        $(".dbody", d).replaceChildren(...[...$(".dbody", src).childNodes].map((n) => document.importNode(n, true)));
        delete d.dataset.lazy; times($(".dbody", d)); markNew(d); added.push(d);
      });
      older = "done"; apply(added); olderLine();
    }).catch(() => { older = "error"; olderLine(); });
    return olderJob;
  }
  function olderLine() {
    const p = $("#older"); if (!p) return;
    p.textContent = older === "load" && isActive() ? "Szukam też w starszych dniach…" : "";
    if (older === "error") {
      const b = document.createElement("button"); b.type = "button"; b.className = "seenbtn"; b.textContent = "Spróbuj jeszcze raz";
      b.onclick = () => loadOlder(); p.append("Nie udało się wczytać starszych dni. ", b);
    }
    p.hidden = !p.textContent;
  }

  function readHash() {
    const h = new URLSearchParams(location.hash.slice(1));
    if (h.get("world") === "1") world = true; else if (h.get("pl") === "1") world = false;      // world=1: linki sprzed zmiany
    st.q = h.get("q") || ""; st.src = h.get("src") || ""; st.since = parseSince(h.get("since")) || 0;
    st.rw = h.get("rw") === "1"; st.sev = +(h.get("sev") || 0); st.day = h.get("day") || ""; st.threads = h.get("threads") === "1";
    st.sector = Object.prototype.hasOwnProperty.call(SECT, h.get("sector") || "") ? h.get("sector") : "";
    st.attack = Object.prototype.hasOwnProperty.call(ATK, h.get("attack") || "") ? h.get("attack") : "";
    st.fresh = h.get("new") === "1" && (newTotal > 0 || oldNew);
    q.value = st.q; sel.value = st.src;
  }
  function writeHash() {
    const h = new URLSearchParams();
    if (st.q) h.set("q", st.q); if (st.src) h.set("src", st.src); if (st.since) h.set("since", fmtSince(st.since));
    if (st.rw) h.set("rw", "1"); if (st.sev) h.set("sev", st.sev); if (st.day) h.set("day", st.day); if (st.threads) h.set("threads", "1"); if (st.sector) h.set("sector", st.sector); if (st.attack) h.set("attack", st.attack); if (st.fresh) h.set("new", "1"); if (!world) h.set("pl", "1");
    const s = h.toString();
    history.replaceState(null, "", s ? "#" + s : location.pathname + location.search);
  }

  function match(a) {
    if (!inScope(a)) return false;
    if (st.q) {
      const g = a.closest("details.grp");
      const txt = (a.textContent + " " + (g ? g.dataset.name : "") + " " + (a.dataset.domain || "")).toLowerCase();
      if (!st.q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => txt.includes(w))) return false;
    }
    if (st.src && a.dataset.src !== st.src) return false;
    if (st.since && NOW - +a.dataset.ts > st.since) return false;
    if (st.rw && a.dataset.kind !== "ransomware") return false;
    if (st.sev && +a.dataset.sev < st.sev) return false;
    if (st.day && a.dataset.day !== st.day) return false;
    if (st.threads && !a.closest("details.grp:not(.solo)")) return false;     // solo: jeden artykuł, bez powtórek
    if (st.sector && !(a.dataset.sector || "").split(" ").includes(st.sector)) return false;
    if (st.attack && a.dataset.attack !== st.attack) return false;
    if (st.fresh && !a.classList.contains("is-new")) return false;
    return true;
  }

  const cases = (n) => n === 1 ? "sprawa" : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14)) ? "sprawy" : "spraw";
  const plural = (n) => n === 1 ? "wpis" : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14)) ? "wpisy" : "wpisów";

  // added: dni, które właśnie doszły. Wtedy nie zwijamy ani nie rozwijamy niczego, co było na stronie wcześniej.
  function apply(added) {
    const act = isActive(), mine = (d) => !added || added.some((x) => x.contains(d));
    if (older === "wait" && (act || !world || oldNew)) loadOlder();
    let any = 0;
    $$("#feed article").forEach((a) => { a.hidden = !match(a); if (!a.hidden && !a.closest("details.grp")) any++; });
    $$("#feed details.grp").forEach((d) => {
      const vis = $$("article:not([hidden])", d).length;
      d.hidden = !vis; if (vis) any++;
      $(".cnt", d).textContent = vis + " " + plural(vis);
      if (act && vis && (st.q || st.day) && mine(d)) d.open = true;   // w trybie "tylko wątki" zostają zwinięte — lista spraw
    });
    // dalszy ciąg znanych spraw: zwinięty, chyba że ktoś czegoś szuka (sam zakres czasu to za mało)
    const looking = !!(st.q || st.src || st.sev || st.rw || st.threads || st.sector || st.attack || st.fresh);
    $$("#feed details.later").forEach((d) => {
      const vis = $$(":scope>article:not([hidden]),:scope>details.grp:not([hidden])", d).length;
      d.hidden = !vis; if (mine(d)) d.open = looking && !!vis;
      $(".lcnt", d).textContent = "(" + vis + ")";
    });
    $$("#feed details.dayg").forEach((d) => {
      if (d.dataset.lazy !== undefined) { d.hidden = act; return; }      // jeszcze bez wpisów
      const shown = $$("article:not([hidden])", d);
      d.hidden = !shown.length;
      d.classList.toggle("has-new", shown.some((a) => a.classList.contains("is-new")));
      // sprawy, czyli wiersze widoczne pod dniem; zwinięta część ma własną liczbę i dolicza się dopiero otwarta przez filtr
      const rows = ":scope>.dbody>article:not([hidden]),:scope>.dbody>details.grp:not([hidden])";
      const n = $$(looking ? rows + ",:scope>.dbody>.later>article:not([hidden]),:scope>.dbody>.later>details.grp:not([hidden])" : rows, d).length;
      $(".dcnt", d).textContent = n ? n + " " + cases(n) : $(":scope>.dbody>.later:not(.noname):not([hidden])", d) ? "tylko wcześniejsze sprawy" : "tylko bez nazwy firmy lub niepewne";
      // bez filtrów: rozwinięty jest najnowszy dzień i dni z nowymi od poprzedniego wejścia, reszta zwinięta
      if (!mine(d)) return;
      if (act) { if (shown.length) d.open = true; } else if (added) { if (d.classList.contains("has-new")) d.open = true; } else { d.open = d.classList.contains("has-new") || d === $("#feed details.dayg:not([hidden])"); $$("details.grp", d).forEach((g) => (g.open = false)); }
    });
    $$(".hm[data-day]").forEach((c) => c.classList.toggle("sel", c.dataset.day === st.day));
    $$(".sb[data-sector], .sect[data-sector]").forEach((c) => c.classList.toggle("sel", c.dataset.sector === st.sector));
    $$(".sb[data-attack], .sect[data-attack]").forEach((c) => c.classList.toggle("sel", c.dataset.attack === st.attack));
    const ar = $("#arch"); if (ar) ar.href = "archive.html" + (st.q ? "#q=" + encodeURIComponent(st.q) : "");
    const on = { all: !act, "24h": st.since === 86400, threads: st.threads, rw: st.rw };
    $$(".tile[data-act]").forEach((t) => t.classList.toggle("on", !!on[t.dataset.act]));
    $("#nores").hidden = !!any || !$("#feed article") || older === "load";
    chips(); scopeLine(); seenLine(); olderLine(); writeHash(); fixCursor();
  }

  function chips() {
    const box = $("#chips"); const out = [];
    const add = (label, clear) => out.push([label, clear]);
    if (st.q) add(`szukaj: ${st.q}`, () => { st.q = ""; q.value = ""; });
    if (st.src) add(`źródło: ${sel.options[sel.selectedIndex]?.text || st.src}`, () => { st.src = ""; sel.value = ""; });
    if (st.since) add(st.since === 86400 ? "ostatnia doba" : `ostatnie ${st.since % 86400 ? st.since / 3600 + " godz." : st.since / 86400 + " dni"}`, () => (st.since = 0));
    if (st.rw) add("niepotwierdzone, od przestępców", () => (st.rw = false));
    if (st.sev) add(`waga od ${st.sev}`, () => (st.sev = 0));
    if (st.day) add(`dzień: ${/^\d{4}-\d{2}-\d{2}$/.test(st.day) ? st.day.split("-").reverse().join(".") : st.day}`, () => (st.day = ""));
    if (st.threads) add("tylko głośne sprawy", () => (st.threads = false));
    if (st.sector) add(`branża: ${SECT[st.sector] || st.sector}`, () => (st.sector = ""));
    if (st.attack) add(`rodzaj ataku: ${ATK[st.attack] || st.attack}`, () => (st.attack = ""));
    if (st.fresh) add("tylko nowe", () => (st.fresh = false));
    box.innerHTML = "";
    out.forEach(([label, clear]) => {
      const c = document.createElement("span"); c.className = "chip"; c.textContent = label;
      const b = document.createElement("button"); b.textContent = "×"; b.title = "usuń filtr";
      b.onclick = () => { clear(); apply(); }; c.appendChild(b); box.appendChild(c);
    });
  }

  // linia pod paskiem: co jest schowane i przycisk, żeby to pokazać
  function scopeLine() {
    const p = $("#scope"), n = +R.world || 0; if (!p) return;
    p.textContent = ""; p.hidden = !n || (!world && !!(st.q || st.src || st.day));
    if (p.hidden) return;
    const what = `${n} ${plural(n)} z zagranicy`;
    p.append(world ? `Widać wszystko, także ${what}. ` : `Pokazujemy sprawy ważne dla Polski. Ukryte: ${what}. `);
    const btn = document.createElement("button"); btn.type = "button"; btn.className = "seenbtn"; btn.id = "world";
    btn.textContent = world ? "tylko Polska" : "pokaż też zagranicę";
    btn.onclick = () => { setWorld(!world); $("#world")?.focus(); };
    p.append(btn);
  }
  function setWorld(on) { world = on; LS.set("onlypl", !on); apply(); }

  /* ── liczba nowych w rogu przycisku na górze ─────────
     Ta sama reguła co wyżej: doszło od poprzedniego wejścia, po F5 gaśnie. Zero = bez liczby. */
  function badge(a, n) {
    if (!a) return;
    $$(".nb", a).forEach((b) => b.remove());
    if (!n) { a.removeAttribute("title"); return; }
    a.title = n + " od Twojej poprzedniej wizyty";
    const b = document.createElement("span"); b.className = "nb"; b.textContent = n > 99 ? "99+" : n;
    const v = document.createElement("span"); v.className = "vh"; v.textContent = " nowe: ";      // dla czytnika ekranu
    b.prepend(v); a.append(b);
  }
  const leaks = $("#leaks"), scams = $("#scams");
  const leakCount = () => rowsOf($$("#feed article.is-new").filter((a) => world || !a.dataset.region || a.dataset.region === "pl"));
  const newScams = (Array.isArray(R.scams) ? R.scams : []).filter((s) => Array.isArray(s) && isFresh(s[0], s[1])).length;
  badge(scams, newScams);
  // podstrona nie ma własnej pamięci: dostaje w adresie, od kiedy zaznaczać nowe
  if (scams && newScams) scams.href = "oszustwa.html#od=" + Math.floor(seenBase);
  // „Wycieki”: gdy są nowe, pokazuje tylko nowe; do listy przewija wspólna obsługa linków do miejsc na stronie
  if (leaks) leaks.addEventListener("click", (e) => {
    if (!(e.ctrlKey || e.metaKey || e.shiftKey) && leakCount()) clearAll(true);
  });

  // linia pod paskiem: ile doszło od Twojej wizyty (tylko textContent — bez HTML z danych)
  function seenLine() {
    badge(leaks, leakCount());
    const p = $("#seen"); if (!p) return;
    p.textContent = ""; p.hidden = false;
    if (!seenBase) { p.textContent = "Przy następnej wizycie zaznaczymy, co doszło."; return; }
    const ago = rel(seenAt || seenBase);
    const n = freshCount();
    if (!n) { p.textContent = `Od Twojej poprzedniej wizyty (${ago}) nie doszło nic nowego.`; return; }
    p.append(`Od Twojej poprzedniej wizyty (${ago}): `);
    const b = document.createElement("b"); b.textContent = `${n} ${n === 1 ? "nowa" : cases(n) === "sprawy" ? "nowe" : "nowych"} ${cases(n)}`; p.append(b, ". ");
    const btn = document.createElement("button"); btn.type = "button"; btn.className = "seenbtn";
    btn.textContent = st.fresh ? "pokaż wszystko" : "pokaż tylko nowe";
    btn.onclick = () => { st.fresh = !st.fresh; apply(); };
    p.append(btn);
  }

  function clearAll(fresh = false) { Object.assign(st, { q: "", src: "", since: 0, rw: false, sev: 0, day: "", threads: false, sector: "", attack: "", fresh }); q.value = ""; sel.value = ""; apply(); }

  // pierwszy ruch na stronie: starsze dni dochodzą, zanim ktoś do nich dojdzie (także przed Ctrl+F)
  const GO = ["scroll", "pointerdown", "keydown", "focusin"];
  const wake = () => { GO.forEach((t) => window.removeEventListener(t, wake)); if (older === "wait") loadOlder(); };
  if (older === "wait") GO.forEach((t) => window.addEventListener(t, wake, { passive: true }));
  $$("#feed details.dayg[data-lazy]").forEach((d) => d.addEventListener("toggle", () => { if (d.open && older !== "done") loadOlder(); }));
  // pominięte wpisy: wiersze dochodzą po rozwinięciu panelu; bez skryptu zostaje link do tej samej strony
  const skipped = $("#p-ai"), rows = $("#p-ai .rows[data-from]");
  if (rows) skipped.addEventListener("toggle", () => {
    if (!skipped.open || rows.dataset.done) return;
    rows.dataset.done = "1";
    getRows("pominiete.html").then((box) => { rows.replaceChildren(...[...box.childNodes].map((n) => document.importNode(n, true))); times(rows); })
      .catch(() => { delete rows.dataset.done; });       // zostaje link
  });

  // mapa ataków: skrypt, kontury i dane dopiero po rozwinięciu; adresy są w naszym HTML
  const map = $("#p-map");
  if (map) map.addEventListener("toggle", () => {
    if (!map.open || $("script[data-map]")) return;
    const s = document.createElement("script"); s.src = map.dataset.js; s.dataset.map = "1";
    s.onerror = () => { s.remove(); $("#map").textContent = "Nie udało się wczytać mapy. Zwiń i rozwiń ten pasek, żeby spróbować jeszcze raz."; };
    document.body.append(s);
  });

  q.addEventListener("input", () => { st.q = q.value.trim(); apply(); });
  sel.addEventListener("change", () => { st.src = sel.value; apply(); });
  $("#xa").onclick = () => $$("details.dayg:not([hidden])").forEach((d) => (d.open = true));
  $("#xc").onclick = () => $$("#feed details").forEach((d) => (d.open = false));
  $("#clr").onclick = (e) => { e.preventDefault(); clearAll(); };
  $$(".hm[data-day]").forEach((c) => (c.onclick = () => { st.day = st.day === c.dataset.day ? "" : c.dataset.day; apply(); toFeed(); }));
  // wykresy są pod listą: po kliknięciu wracamy do niej, żeby było widać wynik
  const toFeed = () => $("#feed").scrollIntoView({ block: "start", behavior: reduced ? "auto" : "smooth" });
  // znaczniki przy wpisach i wiersze w panelach: klik = filtr, drugi klik = wyłącz
  document.addEventListener("click", (e) => {
    const c = e.target.closest(".sb[data-sector], .sect[data-sector], .sb[data-attack], .sect[data-attack]"); if (!c) return;
    e.preventDefault();                               // znacznik w nagłówku wątku go nie rozwija
    const k = c.dataset.attack ? "attack" : "sector";
    st[k] = st[k] === c.dataset[k] ? "" : c.dataset[k]; apply();
    if (c.classList.contains("sb")) toFeed();
  });
  // zaznaczanie myszką tekstu nagłówka nie rozwija ani nie zwija wiersza; dwuklik zaznacza słowo i zostawia wiersz, jak był
  document.addEventListener("click", (e) => {
    const s = e.target.closest("summary"), sel = getSelection();
    if (s && e.detail && e.detail !== 2 && sel && !sel.isCollapsed && (s.contains(sel.anchorNode) || s.contains(sel.focusNode))) e.preventDefault();
  });
  /* linki do miejsc na tej stronie (#p-ai, #about): rozwijają zwinięty panel i do niego przewijają.
     Adres po # należy do filtrów, dlatego takie kliknięcie go nie zmienia i nie czyści filtrów. */
  const spot = (hash) => (/^#[a-z][a-z-]*$/.test(hash) && $(`a[href="${hash}"]`) ? document.getElementById(hash.slice(1)) : null);
  function goTo(el, now) {
    for (let d = el.closest("details"); d; d = d.parentElement.closest("details")) d.open = true;
    const f = $(":scope>summary", el) || el;
    if (f === el) el.tabIndex = -1;
    f.focus({ preventScroll: true });              // klawiatura i czytnik ekranu idą dalej od tego miejsca
    el.scrollIntoView({ block: "start", behavior: reduced || now ? "auto" : "smooth" });
  }
  document.addEventListener("click", (e) => {
    const a = e.target.closest('a[href^="#"]'), el = a && !(e.ctrlKey || e.metaKey || e.shiftKey) && spot(a.getAttribute("href"));
    if (el) { e.preventDefault(); goTo(el); }
  });
  addEventListener("hashchange", () => { const el = spot(location.hash); if (el) { writeHash(); goTo(el); } else { readHash(); apply(); } });

  /* ── wyszukiwarka firm na starcie ─────────────────────
     firmy.json pobierany raz, przy pierwszym użyciu pola. Wpisany tekst nie opuszcza przeglądarki,
     a wyniki powstają tylko przez textContent; adres strony firmy musi pasować do SLUG. */
  const fq = $("#fq"), fres = $("#fres");
  const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
  const foldTxt = (s) => String(s).toLowerCase().replace(/ł/g, "l").normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
  let firmsP = null;
  const loadFirms = () => {
    if (!firmsP) {
      firmsP = fetch("firmy.json", { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
      firmsP.catch(() => { firmsP = null; });          // błąd sieci: następna litera spróbuje jeszcze raz
    }
    return firmsP;
  };
  const mk = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const mkLink = (href, text, ext) => { const a = mk("a", "", text); a.href = href; if (ext) { a.target = "_blank"; a.rel = "noopener noreferrer"; } return a; };
  const GOV = "https://bezpiecznedane.gov.pl/";
  // PESEL, telefon, numer karty albo e-mail: to nie miejsce na takie dane
  const personal = (s) => /@/.test(s) || /\d{9,}/.test(s.replace(/[\s-]/g, ""));
  function firmHits(list, text) {
    const words = foldTxt(text).split(/[^a-z0-9]+/).filter(Boolean);
    if (!words.length) return [];
    return list.filter((f) => f && SLUG.test(f.s)).filter((f) => {
      const toks = foldTxt(f.k + " " + f.n).split(/[^a-z0-9]+/).filter(Boolean);
      // „tauronu” też trafia w „tauron”
      return words.every((w) => toks.some((t) => t.startsWith(w) || (t.length >= 4 && w.length - t.length <= 3 && w.startsWith(t))));
    }).sort((a, b) => b.c - a.c);
  }
  let frun = 0;
  async function findFirm() {
    const text = fq.value.trim(), my = ++frun;
    fres.textContent = "";
    if (personal(text)) {
      fq.value = "";
      const p = mk("p", "warn", "Nie wpisuj tu swoich danych, wystarczy nazwa firmy. Czy Twój PESEL lub e-mail jest w wycieku, sprawdzisz na ");
      p.append(mkLink(GOV, "bezpiecznedane.gov.pl", true), "."); fres.append(p); return;
    }
    if (text.length < 2) return;
    let list;
    try { list = await loadFirms(); } catch (e) {
      if (my === frun) { const p = mk("p", "", "Nie udało się wczytać listy. Zobacz "); p.append(mkLink("firmy.html", "wszystkie firmy"), "."); fres.append(p); }
      return;
    }
    if (my !== frun) return;                           // w międzyczasie wpisano coś innego
    const hits = firmHits(Array.isArray(list) ? list : [], text);
    if (!hits.length) {
      const p = mk("p", "", `Nie mamy doniesień o „${text}”. To nie znaczy, że nic nie wyciekło. `);
      p.append(mkLink("archive.html#q=" + encodeURIComponent(text), "Szukaj w artykułach"), " albo ", mkLink(GOV, "sprawdź swoje dane na bezpiecznedane.gov.pl", true),
        ". Firma napisała Ci o wycieku? ", mkLink("zglos.html", "Zgłoś to"), ".");
      fres.append(p); return;
    }
    const ul = mk("ul", "fhits");
    hits.slice(0, 6).forEach((f) => {
      const li = mk("li"); li.append(mkLink(`firma/${f.s}.html`, f.n), mk("span", "cmeta", `${f.c} ${plural(f.c)} · ostatni ${f.d}${f.u ? " · niepotwierdzone" : ""}`));
      ul.append(li);
    });
    fres.append(ul);
  }
  if (fq) {
    fq.addEventListener("focus", () => { loadFirms().catch(() => { /* komunikat pokaże findFirm */ }); }, { once: true });
    fq.addEventListener("input", findFirm);
    fq.addEventListener("keydown", (e) => { const a = $("#fres .fhits a"); if (e.key === "Enter" && a) location.href = a.href; });
  }

  /* ── klikane kafelki statystyk ───────────────────────── */
  const TILE = {
    all: () => clearAll(),
    "24h": () => { st.since = st.since === 86400 ? 0 : 86400; apply(); },
    threads: () => { st.threads = !st.threads; apply(); },
    rw: () => { st.rw = !st.rw; apply(); },
  };
  $$(".tile[data-act]").forEach((t) => t.addEventListener("click", () => TILE[t.dataset.act] && TILE[t.dataset.act]()));

  /* ── kursor j/k ──────────────────────────────────────── */
  let cur = null;
  function visibleNav() {
    return $$(".nav").filter((el) => {
      if (el.closest("[hidden]")) return false;
      for (let p = el.parentElement; p; p = p.parentElement) {
        if (p.tagName === "DETAILS" && !p.open && !(el.tagName === "SUMMARY" && el.parentElement === p)) return false;
      }
      return true;
    });
  }
  function setCur(el) {
    if (cur) cur.classList.remove("cursor");
    cur = el || null;
    if (cur) { cur.classList.add("cursor"); cur.scrollIntoView({ block: "nearest", behavior: reduced ? "auto" : "smooth" }); }
  }
  function move(d) {
    const t = visibleNav(); if (!t.length) return;
    let i = t.indexOf(cur);
    i = i < 0 ? (d > 0 ? 0 : t.length - 1) : Math.min(t.length - 1, Math.max(0, i + d));
    setCur(t[i]);
  }
  function fixCursor() { if (cur && !visibleNav().includes(cur)) setCur(null); }
  const detailsOf = (el) => el.tagName === "SUMMARY" ? el.parentElement : el.closest("details");
  function activate() {
    if (!cur) return;
    if (cur.tagName === "SUMMARY") { const d = cur.parentElement; d.open = !d.open; }
    else { const a = $("a[href]", cur); if (a && /^https?:/i.test(a.href)) window.open(a.href, "_blank", "noopener,noreferrer"); }
  }
  function toggle() { if (!cur) return; const d = detailsOf(cur); if (d) { d.open = !d.open; if (!d.open) setCur($(":scope>summary", d)); } }
  function goOut() {
    if (!cur) return;
    const d = cur.tagName === "SUMMARY" ? cur.parentElement.parentElement.closest("details") : cur.closest("details");
    if (d) { d.open = false; setCur($(":scope>summary", d)); }
  }
  function goIn() {
    if (!cur || cur.tagName !== "SUMMARY") return;
    const d = cur.parentElement; d.open = true;
    const first = visibleNav().find((el) => d.contains(el) && el !== cur); if (first) setCur(first);
  }
  document.addEventListener("click", (e) => { const n = e.target.closest(".nav"); if (n) setCur(n); });

  /* ── paleta komend ───────────────────────────────────── */
  const pal = $("#palette"), pin = $("#pin"), pout = $("#pout");
  const hist = LS.get("hist", []); let hi = -1; let closeTimer = null;
  const say = (html, stay) => { pout.innerHTML = html; clearTimeout(closeTimer); if (!stay) closeTimer = setTimeout(closePal, 900); };
  const ok = (m) => say(`<span class="ok">✔</span> ${esc(m)}`);
  const err = (m) => say(`<span class="bad">✖</span> ${esc(m)}`, true);
  function openPal(pre = "") { pal.hidden = false; pin.value = pre; pout.innerHTML = ""; hi = -1; pin.focus(); }
  function closePal() { pal.hidden = true; clearTimeout(closeTimer); if (document.activeElement === pin) pin.blur(); }

  const HELP = [
    ["src <id|all>", "filtr źródła"], ["since 24h|7d|2w|all", "okno czasu"], ["sev 1-5", "minimalna waga"],
    ["rw", "tylko deklaracje przestępców"], ["day YYYY-MM-DD", "jeden dzień"], ["sector <nazwa|all>", "branża: " + Object.values(SECT).join(", ")], ["attack <typ|all>", "typ ataku: " + Object.values(ATK).join(", ")],
    ["grep <tekst>", "szukaj"], ["theme green|amber|blue", "motyw"], ["check <domena>", "czy domena jest w danych"],
    ["open · close", "rozwiń / zwiń"], ["export csv|json", "pobierz dane"], ["status", "panel źródeł"],
    ["world", "pokaż / ukryj zagranicę"], ["threads", "tylko sprawy z wielu artykułów"], ["new", "tylko nowe od poprzedniego wejścia"], ["forget", "zapomnij, co widziałeś (localStorage)"],
    ["clear", "wyczyść filtry"], ["boot", "intro jeszcze raz"],
  ];
  const CMDS = {
    help: () => say(HELP.map(([c, d]) => `<span class="ok">:${esc(c.padEnd(24))}</span>${esc(d)}`).join("\n"), true),
    src: (a) => {
      if (!a || a === "all") st.src = "";
      else {
        const opt = [...sel.options].find((o) => o.value && (o.value === a || o.text.toLowerCase().startsWith(a.toLowerCase())));
        if (!opt) return err(`nieznane źródło: ${a} — dostępne: ${[...sel.options].slice(1).map((o) => o.value).join(", ")}`);
        st.src = opt.value;
      }
      sel.value = st.src; apply(); ok("source=" + (st.src || "all"));
    },
    since: (a) => {
      if (!a || a === "all") st.since = 0;
      else { const s = parseSince(a); if (!s) return err("użycie: :since 24h | 7d | 2w | all"); st.since = s; }
      apply(); ok("since=" + (st.since ? fmtSince(st.since) : "all"));
    },
    sev: (a) => { const n = +a; if (!a || !(n >= 0 && n <= 5)) return err("użycie: :sev 0-5"); st.sev = n; apply(); ok(n ? `sev ≥ ${n}` : "sev: off"); },
    rw: () => { st.rw = !st.rw; apply(); ok("ransomware only: " + (st.rw ? "on" : "off")); },
    world: () => { setWorld(!world); ok(world ? "widać wszystko" : "tylko Polska"); },
    threads: () => { st.threads = !st.threads; apply(); ok("tylko sprawy z wielu artykułów: " + (st.threads ? "on" : "off")); },
    new: () => {
      if (!freshCount()) return err(seenBase ? "nic nowego od poprzedniego wejścia" : "pierwsze wejście — nowe zaznaczymy następnym razem");
      st.fresh = !st.fresh; apply(); ok("tylko nowe: " + (st.fresh ? "on" : "off"));
    },
    forget: () => { forgetSeen(); ok("zapomniano — następne wejście jak pierwsze"); },
    day: (a) => { if (a && !/^\d{4}-\d{2}-\d{2}$/.test(a)) return err("użycie: :day 2026-12-18"); st.day = a || ""; apply(); ok("day=" + (st.day || "all")); },
    sector: (a) => {
      if (!a || a === "all") st.sector = "";
      else {
        const k = a.toLowerCase();
        const id = Object.keys(SECT).find((s) => s === k || SECT[s].toLowerCase().startsWith(k));
        if (!id) return err(`nieznany sektor: ${a} — dostępne: ${Object.values(SECT).join(", ")}`);
        st.sector = id;
      }
      apply(); ok("sector=" + (st.sector ? SECT[st.sector] : "all"));
    },
    attack: (a) => {
      if (!a || a === "all") st.attack = "";
      else {
        const k = a.toLowerCase();
        const id = Object.keys(ATK).find((s) => s === k || ATK[s].toLowerCase() === k);
        if (!id) return err(`nieznany typ ataku: ${a} — dostępne: ${Object.values(ATK).join(", ")}`);
        st.attack = id;
      }
      apply(); ok("attack=" + (st.attack ? ATK[st.attack] : "all"));
    },
    grep: (a) => { st.q = a || ""; q.value = st.q; apply(); ok(st.q ? `grep "${st.q}"` : "grep: off"); },
    theme: (a) => {
      const t = a || THEMES[(THEMES.indexOf(document.documentElement.dataset.theme) + 1) % THEMES.length];
      if (!setTheme(t)) return err("motywy: " + THEMES.join(", ")); ok("theme=" + t);
    },
    check: (a) => checkDomain(a),
    open: () => { $$("#feed details.dayg:not([hidden])").forEach((d) => (d.open = true)); ok("rozwinięto"); },
    close: () => { $$("#feed details").forEach((d) => (d.open = false)); ok("zwinięto"); },
    clear: () => { clearAll(); ok("filtry wyczyszczone"); },
    export: (a) => { const f = a === "json" ? "items.json" : "items.csv"; location.href = f; ok("pobieram " + f); },
    status: () => { const p = $("#p-status"); p.open = true; closePal(); p.scrollIntoView({ behavior: reduced ? "auto" : "smooth" }); },
    boot: () => { closePal(); boot(); },
  };
  CMDS.g = CMDS.grep; CMDS.s = CMDS.src; CMDS.h = CMDS.help; CMDS["?"] = CMDS.help;

  function run(line) {
    line = line.trim().replace(/^:/, "");
    if (!line) return closePal();
    hist.unshift(line); LS.set("hist", [...new Set(hist)].slice(0, 30));
    const [c, ...rest] = line.split(/\s+/);
    const fn = CMDS[c.toLowerCase()];
    if (!fn) return err(`${c}: command not found — wpisz :help`);
    fn(rest.join(" "));
  }

  async function checkDomain(raw) {
    const d = (raw || "").trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0];
    if (!/^[a-z0-9.-]+\.[a-z]{2,}$/.test(d)) return err("użycie: :check domena.pl");
    if (older !== "done") { say("sprawdzam…"); await loadOlder(); if (older !== "done") return err("nie udało się wczytać starszych dni, spróbuj jeszcze raz"); }
    const hits = $$("#feed article").filter((a) => {
      const dom = (a.dataset.domain || "").replace(/^www\./, "");
      return (dom && (dom === d || dom.endsWith("." + d))) || a.textContent.toLowerCase().includes(d);
    });
    const win = R.retention || 30;
    if (!hits.length) {
      return say(`<span class="ok">✔</span> ${esc(d)}: brak trafień (ransomware.live, HIBP, newsy — ostatnie ${win} dni) · <a href="archive.html#q=${encodeURIComponent(d)}">szukaj w archiwum</a>\n` +
        `<span class="dim">// to nie gwarancja: sprawdź też <a href="https://haveibeenpwned.com/DomainSearch" target="_blank" rel="noopener">HIBP Domain Search</a></span>`, true);
    }
    say(`<span class="bad">✖</span> ${esc(d)}: ${hits.length} ${hits.length === 1 ? "trafienie" : "trafień"}\n` +
      hits.slice(0, 8).map((a) => { const l = $("a", a); const href = l && /^https?:/i.test(l.href) ? l.href : "#";
        return `  → [${esc(a.dataset.srcname)}] <a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(l ? l.textContent : "")}</a>`; }).join("\n"), true);
    st.q = d; q.value = d; apply();
  }

  pin.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); run(pin.value); }
    else if (e.key === "Escape") { e.preventDefault(); closePal(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); if (hi < hist.length - 1) pin.value = hist[++hi]; }
    else if (e.key === "ArrowDown") { e.preventDefault(); hi = Math.max(-1, hi - 1); pin.value = hi < 0 ? "" : hist[hi]; }
    else if (e.key === "Tab") {
      e.preventDefault();
      const w = pin.value.replace(/^:/, "");
      if (!w.includes(" ")) {
        const m = Object.keys(CMDS).filter((k) => k.length > 1 && k.startsWith(w));
        if (m.length === 1) pin.value = m[0] + " "; else if (m.length) say(esc(m.map((k) => ":" + k).join("  ")), true);
      } else if (/^s(rc)?\s/.test(w)) {
        const part = w.split(/\s+/)[1] || "";
        const m = [...sel.options].map((o) => o.value).filter((v) => v && v.startsWith(part));
        if (m.length === 1) pin.value = "src " + m[0]; else if (m.length) say(esc(m.join("  ")), true);
      }
    }
  });
  pal.addEventListener("click", (e) => { if (e.target === pal) closePal(); });
  $("#bcmd").onclick = () => openPal();

  /* ── pomoc ───────────────────────────────────────────── */
  const help = $("#help");
  const showHelp = (on) => { help.hidden = !on; };
  $("#bhelp").onclick = () => showHelp(true);
  help.addEventListener("click", (e) => { if (e.target === help) showHelp(false); });

  /* ── klawiatura ──────────────────────────────────────── */
  let gPending = false;
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const tag = (document.activeElement || {}).tagName;
    const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
    if (!$("#boot").hidden) { skipBoot(); e.preventDefault(); return; }
    if (!pal.hidden) return;                        // obsługa w pin keydown
    if (!help.hidden) { if (e.key === "Escape" || e.key === "?") { showHelp(false); e.preventDefault(); } return; }
    if (typing) {
      if (e.key === "Escape") { document.activeElement.blur(); e.preventDefault(); }
      if (e.key === "Enter" && document.activeElement === q) { q.blur(); move(1); }
      return;
    }
    const k = e.key;
    if ((k === "Enter" || k === " ") && document.activeElement && document.activeElement.closest("#map")) return;      // przyciski mapy działają zwyczajnie
    if (document.activeElement && document.activeElement.closest(".dm")) {      // „+2” i jego dymek: Enter i spacja działają zwyczajnie
      if (k === "Escape") { document.activeElement.blur(); e.preventDefault(); return; }
      if (k === "Enter" || k === " ") return;
    }
    if (k === "g") { if (gPending) { setCur(visibleNav()[0]); window.scrollTo({ top: 0 }); gPending = false; } else { gPending = true; setTimeout(() => (gPending = false), 600); } return; }
    gPending = false;
    const act = {
      j: () => move(1), ArrowDown: () => move(1), k: () => move(-1), ArrowUp: () => move(-1),
      o: activate, Enter: activate, x: toggle, " ": toggle, h: goOut, ArrowLeft: goOut, l: goIn, ArrowRight: goIn,
      G: () => { const t = visibleNav(); setCur(t[t.length - 1]); },
      "/": () => { $("#p-find").open = true; q.focus(); }, ":": () => openPal(), "?": () => showHelp(true),
      r: () => CMDS.rw(), t: () => CMDS.theme(),
      Escape: () => { if (isActive()) clearAll(); else setCur(null); },
    }[k];
    if (act) { e.preventDefault(); act(); }
  });

  /* ── boot ────────────────────────────────────────────── */
  const bootEl = $("#boot"), bootLog = $("#bootlog");
  let bootTimers = [];
  function skipBoot() {
    bootTimers.forEach(clearTimeout); bootTimers = [];
    bootEl.classList.add("out"); setTimeout(() => { bootEl.hidden = true; bootEl.classList.remove("out"); }, reduced ? 0 : 350);
  }
  function boot() {      // tylko na życzenie, komendą :boot
    const lines = [
      ["ok", "[  OK  ]", "mounting /dev/feeds"],
      ["ok", "[  OK  ]", `probing ${R.sources || "?"} sources … ${R.ok ?? "?"} up`],
      ["ok", "[  OK  ]", `dedupe + filter … ${R.items ?? "?"} items`],
      ["ok", "[  OK  ]", `grouping … ${R.threads ?? "?"} threads`],
      ["w", "[ WARN ]", `ransomware claims: ${R.rw ?? "?"} (unverified, leak sites)`],
      ["ok", "[  OK  ]", "translating headlines EN → PL"],
      ["hi", "", "radar ready. press ? for help_"],
    ];
    bootLog.innerHTML = ""; bootEl.hidden = false;
    lines.forEach(([c, tag, txt], i) => {
      bootTimers.push(setTimeout(() => {
        const row = document.createElement("div");
        row.innerHTML = (tag ? `<span class="${c}">${tag}</span> ` : `<span class="${c}">`) + esc(txt) + (tag ? "" : "</span>");
        bootLog.appendChild(row);
      }, 110 * i));
    });
    bootTimers.push(setTimeout(skipBoot, 110 * lines.length + 650));
  }
  bootEl.addEventListener("click", skipBoot);

  /* ── licznik następnej aktualizacji ────────────────── */
  const nextEl = $("#next");
  const sched = R.schedule || {};
  const mins = (sched.minutes && sched.minutes.length ? sched.minutes : [17, 47]).slice().sort((a, b) => a - b);
  const grace = (sched.delay_minutes ?? 20) * 60;
  let fresh = false;
  /* Data aktualizacji w czasie czytelnika. Po STALE godzinach bez nowych danych strona mówi o tym wprost,
     zamiast udawać, że jest na bieżąco (np. gdy stanie serwer z cronem). */
  const liveEl = $("#live"), STALE = (sched.stale_hours > 0 ? +sched.stale_hours : 4) * 3600;
  const stamp = new Intl.DateTimeFormat("pl-PL", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
  let old = false;
  function checkAge() {
    if (!liveEl || !R.generated) return;
    const age = Date.now() / 1000 - R.generated;
    old = !fresh && age > STALE;
    liveEl.classList.toggle("old", old);
    const h = Math.floor(age / 3600), since = h < 48 ? `${h} godz.` : `${Math.floor(h / 24)} dni`;
    const text = old ? `⚠ brak nowych danych od ${since} (ostatnia aktualizacja: ${stamp.format(R.generated * 1000)})` : `aktualizacja: ${stamp.format(R.generated * 1000)}`;
    if (liveEl.textContent !== text) liveEl.textContent = text;
    if (old && nextEl) nextEl.hidden = true;
  }
  // najbliższy slot crona (UTC) po czasie wygenerowania strony
  function slotAfter(ts) {
    const d = new Date(ts * 1000); d.setUTCSeconds(0, 0);
    for (let h = 0; h < 26; h++) {
      for (const m of mins) {
        const c = new Date(d); c.setUTCMinutes(0); c.setUTCHours(d.getUTCHours() + h); c.setUTCMinutes(m);
        if (c.getTime() / 1000 > ts + 60) return c.getTime() / 1000;
      }
    }
    return ts + 1800;
  }
  const hhmm = (ts) => new Date(ts * 1000).toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" });
  function tick() {
    checkAge();
    if (!nextEl || !R.generated || fresh || old) return;
    const now = Date.now() / 1000;
    let slot = slotAfter(R.generated);
    // jeśli strona długo otwarta, a GitHub nic nie wypuścił, licz od kolejnych slotów
    while (now > slot + grace) slot = slotAfter(slot);
    nextEl.hidden = false;
    if (now < slot) {
      nextEl.className = "next"; nextEl.title = "Kiedy radar znowu sprawdzi źródła";
      nextEl.innerHTML = `następna o <b>${esc(hhmm(slot))}</b>`;
    } else {
      nextEl.className = "next q"; nextEl.title = "Aktualizacja bywa opóźniona o kilka–kilkanaście minut";
      nextEl.innerHTML = "następna <b>lada chwila</b>";
    }
  }
  // co 60 s sprawdzamy malutki meta.json — gdy są nowsze dane, proponujemy odświeżenie
  async function poll() {
    if (fresh || document.hidden) return;
    const now = Date.now() / 1000;
    if (now < slotAfter(R.generated) - 30) return;   // przed slotem nie ma sensu pytać
    try {
      const r = await fetch("meta.json?t=" + Math.floor(now), { cache: "no-store" });
      const m = await r.json();
      if (m.generated > R.generated) {
        fresh = true; checkAge();
        nextEl.hidden = false; nextEl.className = "next";
        nextEl.innerHTML = `<b>są nowe wpisy</b><button type="button" id="reload">pokaż</button>`;
        $("#reload").onclick = () => location.reload();
      }
    } catch (e) { /* offline / plik jeszcze nie istnieje */ }
  }
  tick(); setInterval(tick, 1000);
  setInterval(poll, 60000); setTimeout(poll, 3000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });

  /* ── start ───────────────────────────────────────────── */
  const target = spot(location.hash);
  readHash();
  apply();       // też bez filtrów: przy „tylko Polska” chowa zagranicę, rozwija dni z nowymi
  document.body.classList.add("on");      // od teraz o tym, co widać, decyduje skrypt, a nie app.css
  if (target) goTo(target, true);      // adres z #p-ai albo #about
})();
