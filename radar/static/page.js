/* PL Breach Radar — podstrony: motyw i przycisk „Wyślij komuś tę stronę”. Nic nie wysyła i nic nie zapisuje. */
(() => {
  "use strict";
  try {
    const t = JSON.parse(localStorage.getItem("radar.theme"));
    if (["green", "amber", "blue"].includes(t)) document.documentElement.dataset.theme = t;
  } catch (e) { /* tryb prywatny */ }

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
