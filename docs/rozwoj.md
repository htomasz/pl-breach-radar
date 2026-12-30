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
│   ├── ai.py           # ocena wpisów: nowy wyciek, dalszy ciąg, kara, nie (Cloudflare), sprawdzanie odpowiedzi
│   ├── prompt.py       # pytanie do AI (układ dla Cloudflare i Gemini) i czytanie odpowiedzi
│   ├── cases.py        # lista znanych spraw, reguły bez AI, podpowiedzi „Podobne”
│   ├── judge.py        # kontrola przed publikacją: Gemini sprawdza wpisy bez nazwy firmy i „niepewne”
│   ├── replay.py       # pomiar tej kontroli na newsach z 25–27.12 (tests/ocena/kontrola.json)
│   ├── ratings.py      # ręczne oceny (ratings.json), wygrywają z AI
│   ├── gemini.py       # zapas dla AI, gdy Cloudflare nie odpowie (Google Gemini)
│   ├── journal.py      # dziennik wysyłki do AI (data/ai-log.json, podsumowanie w Actions)
│   ├── firms.py        # branża firmy od AI, raz na firmę (data/firms.json)
│   ├── country.py      # kraj ofiary do mapy: tytuł, potem AI raz na firmę
│   ├── attack_map.py   # mapa i wykres ataków: mapa.json i pasek na stronie głównej
│   ├── sector.py       # lista branż; słowa kluczowe, gdy firma nieznana
│   ├── scams.py        # trwające oszustwa: stan, pytanie do AI, łączenie w wiersze
│   ├── scam_rules.py   # reguły, zamknięte listy i gotowe zdania dla oszustw
│   ├── scam_page.py    # podstrona oszustwa.html
│   ├── archive.py      # trwałe pliki miesięczne: data/archive/, data/rejected/
│   ├── weekly.py       # tydzień w wyciekach (weekly.html / weekly.xml)
│   ├── alerts.py       # issue o padniętym źródle (tylko stdlib, osobny job)
│   ├── translate.py    # Google / DeepL / Anthropic
│   ├── render.py       # HTML, RSS 2.0 (+ per wątek/źródło), JSON, CSV
│   ├── severity.py     # S1–S5
│   ├── meta.py         # status źródeł + statystyki dzienne
│   ├── badges.py       # liczby do żywych badge w README
│   ├── store.py        # stan w JSON, deduplikacja, retencja
│   ├── notify.py       # ntfy / Telegram / webhook
│   └── static/         # app.js (klawiatura, paleta, filtry) · app.css (motywy) · mapa.js, mapa-kontury.json (mapa ataków)
├── tools/              # mapa-kontury.mjs: skąd się wzięły kontury krajów (radar tego nie uruchamia)
├── reported/           # Twoje zgłoszenia (*.yaml), wzór: _WZOR.yaml
├── config.yaml
├── data/               # items.json · status.json · stats.json · firms.json · ai-log.json · scams.json · scams/ · archive/ · rejected/ — commitowane przez bota
└── .github/workflows/radar.yml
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
