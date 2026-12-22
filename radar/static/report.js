/* PL Breach Radar — formularz „Zgłoś wyciek”: układa plik do reported/ i otwiera go na GitHubie.
   Sam niczego nie wysyła ani nie zapisuje. Wszystko z formularza trafia na stronę tylko przez textContent. */
(() => {
  "use strict";
  try {
    const t = JSON.parse(localStorage.getItem("radar.theme"));
    if (["green", "amber", "blue"].includes(t)) document.documentElement.dataset.theme = t;
  } catch (e) { /* tryb prywatny */ }

  const $ = (s) => document.querySelector(s);
  const form = $("#report");
  if (!form) return;
  const firm = $("#r-firm"), what = $("#r-what"), src = $("#r-src"), date = $("#r-date"), url = $("#r-url"),
    more = $("#r-more"), err = $("#r-err"), done = $("#r-done");
  const PII = JSON.parse(form.dataset.pii).map(([name, rx, flags]) => [name, new RegExp(rx, flags)]);

  const warsaw = (d) => {                               // ["RRRR-MM-DD", "GG:MM"] w czasie polskim
    const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Warsaw", hourCycle: "h23",
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })
      .formatToParts(d).map((x) => [x.type, x.value]));
    return [`${p.year}-${p.month}-${p.day}`, `${p.hour}:${p.minute}`];
  };
  date.max = date.value = warsaw(new Date())[0];
  date.min = warsaw(new Date(Date.now() - 29 * 864e5))[0];     // starszych radar i tak nie pokazuje (30 dni)
  form.hidden = false;

  // jedna linia, bez znaków sterujących i zmieniających kierunek pisma
  const line = (s) => s.replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g, " ")
    .replace(/[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "").replace(/\s+/g, " ").trim();
  const slug = (s) => s.toLowerCase().replace(/ł/g, "l").normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-").slice(0, 40).replace(/^-+|-+$/g, "") || "firma";
  const personal = (s) => (PII.find(([, rx]) => rx.test(s)) || [])[0];

  function link(s) {                                    // poprawny adres https, "" albo null (zły adres)
    if (!s) return "";
    try {
      const u = new URL(/^[a-z][a-z0-9+.-]*:/i.test(s) ? s : "https://" + s);
      if (u.protocol !== "https:" || u.username || u.password || !u.hostname.includes(".")
        || /\.onion\.?$/i.test(u.hostname)) return null;
      return u.href.replace(/'/g, "%27");
    } catch (e) { return null; }
  }
  function fail(el, text) { err.textContent = text; err.hidden = false; el.focus(); }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    err.hidden = true; done.hidden = true;
    const name = line(firm.value), extra = line(more.value), addr = link(line(url.value));
    if (!/[\p{L}\p{N}]/u.test(name)) return fail(firm, "Wpisz nazwę firmy.");
    if (addr === null) return fail(url, "Ten link nie wygląda na zwykły adres strony. Powinien zaczynać się od https://. Możesz też zostawić to pole puste.");
    for (const [el, text] of [[firm, name], [url, addr], [more, extra]]) {
      const p = personal(text);
      if (p) return fail(el, `To wygląda na dane osobowe (${p}). Usuń je, bo zgłoszenie jest publiczne.`);
    }
    const [today, now] = warsaw(new Date());
    const title = `${name}: ${what.value}`;
    const data = [...form.querySelectorAll("[name=data]:checked")].map((c) => c.value);
    // JSON.stringify daje poprawny napis YAML w cudzysłowie, więc wpisany tekst nie doda własnych pól
    const q = JSON.stringify;
    const text = [
      `title: ${q(title)}`,
      `date: ${date.value}`,
      ...(date.value === today ? [`time: ${q(now)}`] : []),
      `source: ${q(src.value)}`,
      `url: ${q(addr)}`,
      `summary: ${q(extra)}`,
      `data_leaked: [${data.map(q).join(", ")}]`, ""].join("\n");
    const to = new URL(form.dataset.new);
    // encodeURIComponent zamiast searchParams: spacja jako %20, nie „+”
    to.search = Object.entries({ filename: `${date.value}-${slug(name)}.yaml`, value: text, message: `report: ${title}` })
      .map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
    $("#r-link").href = to.href;
    $("#r-text").textContent = text;
    done.hidden = false;
    done.focus();
    window.open(to.href, "_blank", "noopener,noreferrer");
  });
})();
