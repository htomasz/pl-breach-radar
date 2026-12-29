/* PL Breach Radar — podstrony: motyw i przycisk „Wyślij komuś tę stronę”. Nic nie wysyła i nic nie zapisuje. */
(() => {
  "use strict";
  try {
    const t = JSON.parse(localStorage.getItem("radar.theme"));
    if (["green", "amber", "blue"].includes(t)) document.documentElement.dataset.theme = t;
  } catch (e) { /* tryb prywatny */ }

  // oszustwa.html#od=… ze strony głównej: zaznacza ostrzeżenia, które doszły od poprzedniego wejścia. Po F5 znacznik gaśnie.
  const from = /^#od=(\d{9,11})$/.exec(location.hash);
  if (from) {
    history.replaceState(null, "", location.pathname + location.search);
    document.querySelectorAll("details.scam[data-fs]").forEach((d) => {
      if (+d.dataset.fs <= +from[1] || +d.dataset.ts <= +from[1] - 172800 || d.closest(".later")) return;      // 48 h jak w app.js
      const b = document.createElement("span"); b.className = "gnew"; b.textContent = "nowe";
      d.classList.add("is-new"); d.querySelector(".gname").after(b);
    });
  }

  // zaznaczanie myszką tekstu nagłówka nie rozwija ani nie zwija wiersza; dwuklik zaznacza słowo i zostawia wiersz, jak był
  document.addEventListener("click", (e) => {
    const s = e.target.closest("summary"), sel = getSelection();
    if (s && e.detail && e.detail !== 2 && sel && !sel.isCollapsed && (s.contains(sel.anchorNode) || s.contains(sel.focusNode))) e.preventDefault();
  });

  const btn = document.querySelector("#share"), msg = document.querySelector("#shared");
  if (!btn) return;
  const url = location.origin + location.pathname;
  btn.hidden = false;
  btn.addEventListener("click", async () => {
    try {
      if (navigator.share) { await navigator.share({ title: document.title, url }); return; }
      await navigator.clipboard.writeText(url);
      msg.textContent = "Link skopiowany.";
    } catch (e) {
      if (e && e.name === "AbortError") return;      // ktoś zamknął okno udostępniania
      msg.textContent = url;                          // bez dostępu do schowka: link do zaznaczenia
    }
  });
})();
