"""Formularz „Zgłoś wyciek” (zglos.html): z odpowiedzi układa treść i otwiera na GitHubie gotowe zgłoszenie (issue).

Radar niczego nie odbiera: treść składa przeglądarka (static/report.js), a wysyła ją sam zgłaszający ze swojego
konta GitHub. Wzorce danych osobowych są te same, którymi sprawdza je potem automat
(sources._PII). Na stronę wpis trafia dopiero po etykiecie „przyjęte” od właściciela repo (intake.py).
"""
from __future__ import annotations

import json
import re
from html import escape

from .leak import KINDS
from .sources import _PII

NEW_ISSUE = "https://github.com/htomasz/pl-breach-radar/issues/new?template=zgloszenie.yml"
TITLE = "Zgłoś wyciek"
CHANGED = "2026-12-22"      # data zmiany formularza dla sitemap.xml
DESC = "Firma napisała Ci, że wyciekły dane? Wypełnij krótki formularz, a my przygotujemy gotowe zgłoszenie do radaru."

WHAT = ("wyciek danych klientów", "włamanie do systemów", "atak ransomware", "strona lub usługa nie działa po ataku",
        "ktoś podszywa się pod firmę")
SOURCE = ("e-mail od firmy", "SMS od firmy", "list od firmy", "komunikat na stronie firmy", "artykuł w mediach")
LABELS = {"hash": "zaszyfrowane hasło (hash)"}      # w pliku zostaje nazwa z KINDS


def pii_json() -> str:
    """Wzorce dla przeglądarki: [nazwa, wyrażenie, flagi JS]."""
    return json.dumps([[name, rx.pattern, "u" + ("i" if rx.flags & re.I else "") + ("m" if rx.flags & re.M else "")]
                       for name, rx in _PII], ensure_ascii=False)


def _options(values: tuple[str, ...]) -> str:
    return '<option value="">Wybierz…</option>' + "".join(f"<option>{escape(v)}</option>" for v in values)


def body() -> str:
    data = "".join(f'<label><input type="checkbox" name="data" value="{escape(name)}"> {escape(LABELS.get(k, name))}</label>'
                   for k, name in KINDS.items())
    return f"""<div class="prose"><p class="lead">Firma napisała Ci, że wyciekły dane, a na radarze tego nie ma? Wypełnij formularz. Zajmie to około minuty.</p>
<noscript><p class="warn">Formularz wymaga włączonego JavaScriptu. Bez niego skorzystaj z
<a href="https://github.com/htomasz/pl-breach-radar/blob/main/CONTRIBUTING.md">instrukcji krok po kroku</a>.</p></noscript>
<form id="report" class="rform" autocomplete="off" data-new="{NEW_ISSUE}" data-pii="{escape(pii_json())}" hidden>
<p><label for="r-firm">Nazwa firmy, sklepu lub urzędu</label><input id="r-firm" type="text" maxlength="80" required placeholder="np. Pepper.pl"></p>
<p><label for="r-what">Co się stało?</label><select id="r-what" required>{_options(WHAT)}</select></p>
<p><label for="r-src">Skąd to wiesz?</label><select id="r-src" required>{_options(SOURCE)}</select></p>
<p><label for="r-date">Kiedy się o tym dowiedziałeś lub dowiedziałaś?</label><input id="r-date" type="date" required></p>
<fieldset><legend>Jakie dane wyciekły? <small>Zaznacz tylko te, które wymienia firma. Nie wiesz? Pomiń.</small></legend>{data}</fieldset>
<p><label for="r-url">Link do komunikatu lub artykułu <small>jeśli jest</small></label><input id="r-url" type="text" inputmode="url" maxlength="500" spellcheck="false" placeholder="https://"></p>
<p><label for="r-more">Coś jeszcze? <small>1–3 zdania własnymi słowami, bez wklejania całej wiadomości</small></label><textarea id="r-more" rows="3" maxlength="400"></textarea></p>
<p class="rok"><label><input id="r-ok" type="checkbox" required> Nie ma tu danych moich ani innych osób: imion, adresów e-mail, telefonów, numerów klienta.</label></p>
<p class="warn" id="r-err" role="alert" hidden></p>
<section class="week"><h2>Zgłoszenie wyślesz przez GitHub</h2>
<p>Potrzebne jest darmowe konto. <b>Zgłoszenie nie jest anonimowe:</b> od razu po wysłaniu każdy zobaczy jego treść i Twoją nazwę z GitHuba.</p>
<p>GitHub jest po angielsku, ale wszystko będzie już wypełnione. Zaloguj się i kliknij zielony przycisk <b>Create</b> na dole strony.</p>
<p><button class="btn" type="submit">Przejdź do GitHuba z gotowym zgłoszeniem</button></p></section>
</form>
<section class="week" id="r-done" role="status" tabindex="-1" hidden><h2>Dokończ zgłoszenie na GitHubie</h2>
<p>Nic się nie otworzyło? <a id="r-link" target="_blank" rel="noopener noreferrer">Otwórz GitHuba</a>. Zgłoszenie trafi do nas dopiero, gdy klikniesz tam zielony przycisk <b>Create</b>.
Potem przeczyta je człowiek i jeśli wszystko się zgadza, doda na stronę.</p>
<details><summary>Pole na GitHubie jest puste?</summary><p>Wklej tam ten tekst:</p><pre id="r-text"></pre></details></section>
<p class="note">Tego, co tu wpiszesz, radar nigdzie nie zapisuje. Trafia do GitHuba dopiero po kliknięciu przycisku.</p></div>"""
