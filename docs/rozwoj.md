# Kod i testy

[← README](../README.md)

## Struktura

```
.
├── radar/
│   ├── __main__.py     # pętla: fetch → filter → translate → ai → dedup → group → render → notify
│   ├── sources.py      # parsery RSS / ransomware.live / HIBP, filtry, wykluczenia
│   ├── group.py        # wątki: po sprawie, po firmie od AI (okno czasowe) albo po nazwach własnych
│   ├── dedup.py        # ten sam artykuł z serwisu i z Google News = jeden wpis na stronie
│   ├── article.py      # jakie dane wyciekły: początek artykułu z dozwolonych serwisów
│   ├── listed.py       # lista incydentów z ZabezpieczSie.pl (strona HTML zamiast RSS)
│   ├── robots.py       # czytanie robots.txt
│   ├── ai.py           # ocena wpisów: nowy wyciek, dalszy ciąg, kara, nie (Cloudflare), sprawdzanie odpowiedzi
│   ├── form.py         # pytanie do AI, wzór 2 (używany): AI przepisuje fakty, decyduje kod
│   ├── prompt.py       # wspólne zasady i układ pytania, wzór 1 (poprzedni)
│   ├── cases.py        # lista znanych spraw, reguły bez AI, podpowiedzi „Podobne”
│   ├── traits.py       # miejsce, urząd, liczby i rodzaj ofiary: łączenie wpisów bez nazwy firmy
│   ├── people.py       # ilu osób dotyczy wyciek
│   ├── leak.py         # rodzaje danych (zamknięta lista)
│   ├── judge.py        # kontrola przed publikacją: Gemini sprawdza wpisy bez nazwy firmy i „niepewne”
│   ├── evaluate.py     # pomiar trafności AI na tests/ocena/ (Actions → ocena AI)
│   ├── compare.py      # samoczynne porównanie modeli (data/ai-models.json)
│   ├── budget.py       # dzienny bezpiecznik neuronów (data/ai-usage.json)
│   ├── replay.py       # pomiar tej kontroli na newsach z 25–27.12 (tests/ocena/kontrola.json)
│   ├── ratings.py      # ręczne oceny (ratings.json), wygrywają z AI
│   ├── gemini.py       # zapas dla AI, gdy Cloudflare nie odpowie (Google Gemini)
│   ├── journal.py      # dziennik wysyłki do AI (data/ai-log.json, podsumowanie w Actions)
│   ├── firms.py        # branża firmy od AI, raz na firmę (data/firms.json)
│   ├── region.py       # czy sprawa może dotyczyć Polski (przycisk „tylko Polska”)
│   ├── country.py      # kraj ofiary do mapy: tytuł, potem AI raz na firmę
│   ├── attack_map.py   # mapa i wykres ataków: mapa.json i pasek na stronie głównej
│   ├── sector.py       # lista branż; słowa kluczowe, gdy firma nieznana
│   ├── scams.py        # trwające oszustwa: stan, pytanie do AI, łączenie w wiersze
│   ├── scam_rules.py   # reguły, zamknięte listy i gotowe zdania dla oszustw
│   ├── scam_page.py    # podstrona oszustwa.html
│   ├── companies.py    # wpisy jednej firmy pod stałym adresem (data/companies.json)
│   ├── pages.py        # start strony głównej, strony firm, spis firm, sitemap
│   ├── page.py         # wspólny szkielet podstron
│   ├── guide.py        # poradnik co-zrobic.html
│   ├── report.py       # formularz zglos.html
│   ├── intake.py       # przyjęte zgłoszenie (issue) → plik w reported/
│   ├── archive.py      # trwałe pliki miesięczne: data/archive/, data/rejected/
│   ├── weekly.py       # tydzień w wyciekach (weekly.html / weekly.xml)
│   ├── alerts.py       # issue o padniętym źródle (tylko stdlib, osobny job)
│   ├── translate.py    # Google / DeepL / Anthropic
│   ├── render.py       # HTML, RSS 2.0 (+ per wątek/źródło), JSON, CSV
│   ├── severity.py     # S1–S5
│   ├── meta.py         # status źródeł + statystyki dzienne
│   ├── badges.py       # liczby do żywych badge w README
│   ├── models.py       # wpis i czyszczenie tekstu, dat i linków
│   ├── store.py        # stan w JSON, deduplikacja, retencja
│   ├── notify.py       # ntfy / Telegram / webhook
│   └── static/         # app.js (klawiatura, paleta, filtry) · app.css (motywy) · archive.js, page.js, report.js (podstrony) · mapa.js, mapa-kontury.json (mapa ataków)
├── tools/              # mapa-kontury.mjs: skąd się wzięły kontury krajów (radar tego nie uruchamia)
├── reported/           # zgłoszenia (*.yaml), z formularza i własne; wzór: _WZOR.yaml
├── config.yaml
├── data/               # items.json · status.json · stats.json · firms.json · companies.json · ai-log.json · ai-usage.json · ai-models.json · scams.json · scams/ · archive/ · rejected/ — commitowane przez bota
└── .github/workflows/  # radar.yml zbiera i publikuje; reszta w tabeli niżej
```

## Testy

```bash
pip install --require-hashes -r requirements.lock -r .github/requirements/tests.txt
python -m pytest -q --cov                             # radar; pokrycie poniżej 85% = błąd
npm ci --ignore-scripts --prefix tests/js             # raz, potrzebny Node 22+
npm test --prefix tests/js                            # strona w jsdom: XSS, filtry, archiwum
```

Po każdym pushu i w każdym PR testy i skany uruchamia GitHub Actions, a wynik widać w badge na górze:

| Workflow | Co sprawdza |
|---|---|
| `zgloszenie.yml` | issue z formularza po etykiecie „przyjęte”: kontrola treści i plik w `reported/` |
| `validate-report.yml` | PR, który zmienia `reported/`: tylko pliki zgłoszeń, format i dane osobowe |
| `tests.yml` | testy Pythona (3.12 i 3.13), testy strony, pliki w `reported/` |
| `codeql.yml` | CodeQL: Python, JavaScript i same workflowy |
| `python-security.yml` | Ruff, Bandit i pip-audit (znane CVE w `requirements.lock`), także co tydzień |
| `gitleaks.yml` | sekrety w nowych commitach, co tydzień w całej historii gita |
| `zizmor.yml` | bezpieczeństwo GitHub Actions |
| `docker.yml` | Hadolint, build obrazu i start z ograniczeniami z `docker-compose.yml` |
| `scorecard.yml` | ocena repo według OpenSSF |
| `ocena-ai.yml` | ręczny pomiar trafności AI na `tests/ocena/wpisy.json` |

Badge „źródła” i „wpisy” czytają `badges/*.json`, które radar publikuje przy każdym przebiegu.
Lukę bezpieczeństwa zgłoś prywatnie: [SECURITY.md](../SECURITY.md).
