<div align="center">

<a href="https://htomasz.github.io/pl-breach-radar/">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/banner-dark.svg">
<img src="docs/banner-light.svg" alt="PL Breach Radar" width="720">
</picture>
</a>

**`> tail -f /var/log/incidents.pl`**

Agregator polskich doniesień o wyciekach danych, włamaniach i ofiarach ransomware.<br>
Zero serwerów. Zero baz danych. Tylko cron, Python i GitHub Pages.

[![live](https://img.shields.io/badge/live-htomasz.github.io-3ddc84?style=flat&logo=githubpages&logoColor=white)](https://htomasz.github.io/pl-breach-radar/)
[![rss](https://img.shields.io/badge/feed-RSS-ffb020?style=flat&logo=rss&logoColor=white)](https://htomasz.github.io/pl-breach-radar/feed.xml)
[![radar](https://img.shields.io/github/actions/workflow/status/htomasz/pl-breach-radar/radar.yml?branch=main&label=radar&style=flat&logo=githubactions&logoColor=white)](https://github.com/htomasz/pl-breach-radar/actions/workflows/radar.yml)
[![źródła](https://img.shields.io/endpoint?url=https%3A%2F%2Fhtomasz.github.io%2Fpl-breach-radar%2Fbadges%2Fsources.json&style=flat)](https://htomasz.github.io/pl-breach-radar/)
[![wpisy](https://img.shields.io/endpoint?url=https%3A%2F%2Fhtomasz.github.io%2Fpl-breach-radar%2Fbadges%2Fitems.json&style=flat)](https://htomasz.github.io/pl-breach-radar/)
[![testy](https://img.shields.io/github/actions/workflow/status/htomasz/pl-breach-radar/tests.yml?branch=main&label=testy&style=flat&logo=pytest&logoColor=white)](https://github.com/htomasz/pl-breach-radar/actions/workflows/tests.yml)
[![CodeQL](https://img.shields.io/github/actions/workflow/status/htomasz/pl-breach-radar/codeql.yml?branch=main&label=CodeQL&style=flat&logo=github&logoColor=white)](https://github.com/htomasz/pl-breach-radar/actions/workflows/codeql.yml)
[![Python security](https://img.shields.io/github/actions/workflow/status/htomasz/pl-breach-radar/python-security.yml?branch=main&label=Python%20security&style=flat&logo=python&logoColor=white)](https://github.com/htomasz/pl-breach-radar/actions/workflows/python-security.yml)
[![sekrety](https://img.shields.io/github/actions/workflow/status/htomasz/pl-breach-radar/gitleaks.yml?branch=main&label=sekrety&style=flat&logo=keycdn&logoColor=white)](https://github.com/htomasz/pl-breach-radar/actions/workflows/gitleaks.yml)
[![zizmor](https://img.shields.io/github/actions/workflow/status/htomasz/pl-breach-radar/zizmor.yml?branch=main&label=zizmor&style=flat&logo=githubactions&logoColor=white)](https://github.com/htomasz/pl-breach-radar/actions/workflows/zizmor.yml)
[![Docker](https://img.shields.io/github/actions/workflow/status/htomasz/pl-breach-radar/docker.yml?branch=main&label=Docker&style=flat&logo=docker&logoColor=white)](https://github.com/htomasz/pl-breach-radar/actions/workflows/docker.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/htomasz/pl-breach-radar/badge)](https://scorecard.dev/viewer/?uri=github.com/htomasz/pl-breach-radar)
[![licencja](https://img.shields.io/github/license/htomasz/pl-breach-radar?label=licencja&style=flat)](LICENSE)
[![python](https://img.shields.io/badge/python-3.12-2bb7da?style=flat&logo=python&logoColor=white)](requirements.txt)
[![refresh](https://img.shields.io/badge/refresh-%2F1h-ff4d5e?style=flat)](.github/workflows/radar.yml)
[![Postaw kawę](https://img.shields.io/badge/Postaw_kaw%C4%99-cuplink.to-FFDD00?style=flat&logo=buymeacoffee&logoColor=white)](https://cuplink.to/htomasz)

### [`[ ./open --live ]`](https://htomasz.github.io/pl-breach-radar/)

</div>

---

```console
radar@pl-breach:~$ ./radar --whoami
[+] 64 źródła           : polskie serwisy security, portale tech, Google News, zagraniczne media,
                         ransomware.live, HIBP, CISA KEV, CERT Polska
[+] deduplikacja       : po znormalizowanym URL (bez utm_*, fbclid, końcowych /); ten sam artykuł
                         z serwisu i z Google News = jeden wpis
[+] filtr              : słowa kluczowe w tytule + wykluczenia poradników i promocji
[+] grupowanie         : ORLEN / Orlenu / Orlenie → jeden wątek, zwijany (też artykuły EN)
[+] sektory            : #finanse #energetyka #zdrowie #administracja … → filtr :sector
[+] archiwum           : wszystkie wpisy na stałe → data/archive/, wyszukiwarka archive.html
[+] tydzień            : weekly.html + weekly.xml — podsumowanie każdego tygodnia
[+] alarm źródeł       : źródło padło 6 razy z rzędu → issue na GitHubie, zamyka się samo
[+] trwające oszustwa  : pod kogo podszywają się teraz oszuści, co wyłudzają i co zrobić → oszustwa.html
[+] tłumaczenie        : nagłówki EN → PL (Google bez klucza / DeepL / Anthropic)
[+] output             : index.html · feed.xml · items.json · weekly.xml · archive.html
[+] severity           : S1–S5 (ransomware, PESEL, infrastruktura krytyczna, liczba redakcji)
[+] vim-style UI       : j/k · o · x · h/l · gg/G · / · : paleta komend · ? pomoc
[+] status źródeł      : zielone/czerwone kropki, ostatni sukces, błędy — też `--status` w CLI
[+] powiadomienia      : ntfy · Telegram · webhook (np. Home Assistant)
[+] zgłoszenia        : reported/*.yaml → wpis [ZGŁOSZONE] po commicie (lokalny feeder)
[+] home assistant     : ha.json + gotowy REST sensor i karta Markdown → docs/home-assistant/
[*] status             : h4ppy hunt1ng_
```

<div align="center">
<img src="docs/screenshot.png" alt="PL Breach Radar: strona główna z najważniejszymi wyciekami i listą dzień po dniu" width="860">
<br><br>
<img src="docs/screenshot-oszustwa.png" alt="Podstrona „Trwające oszustwa”: pod kogo podszywają się teraz oszuści, co wyłudzają i co zrobić" width="860">
</div>

## `0x01` // szybki start

Własna kopia na GitHubie, bez serwera:

1. Zrób **fork** i włącz workflowy w zakładce *Actions*.
2. *Settings → Pages → Source*: **GitHub Actions**.
3. *Actions → radar → Run workflow*. Strona pojawi się pod `https://<login>.github.io/pl-breach-radar/`.

Albo u siebie, w Dockerze:

```bash
git clone https://github.com/htomasz/pl-breach-radar.git && cd pl-breach-radar
install -m 600 .env.example .env    # klucze i powiadomienia, wszystko opcjonalne
docker compose up -d --build        # http://<host>:8088
```

Własny cron, LXC i uruchamianie lokalne: **[docs/wdrozenie.md](docs/wdrozenie.md)**.

## `0x02` // jak to działa

```
 ┌──────────────┐   co 1 h       ┌──────────────────────────────────────────────┐
 │ cron serwera │ ─────────────▶ │  python -m radar                             │
 └──────────────┘                │                                              │
                                 │  fetch ──▶ filter ──▶ dedupe ──▶ translate   │
  RSS ──────────────────────────▶│              │          │           │        │
  ransomware.live API (PL) ─────▶│           keywords   items.json  tylko EN    │
  Have I Been Pwned API ────────▶│           exclude       │                    │
                                 │                         ▼                    │
                                 │   AI: nowy wyciek, dalszy ciąg, kara, nie    │
                                 │   (Cloudflare, zapas Gemini; opcjonalnie)    │
                                 │                         ▼                    │
                                 │       group (po sprawie albo regułami)       │
                                 │                         │                    │
                                 │       index.html · feed.xml · items.json     │
                                 └─────────────────────────┬────────────────────┘
                                                           │
                       ┌───────────────────────────────────┼─────────────────────┐
                       ▼                                   ▼                     ▼
                 GitHub Pages                        commit stanu         ntfy / Telegram
             (htomasz.github.io)                  (data/items.json)         / webhook
```

Źródła to polskie serwisy security i media, Google News, ransomware.live, Have I Been Pwned, CISA KEV
i CERT Polska. Pełna lista z filtrami: **[docs/zrodla.md](docs/zrodla.md)**.

> [!WARNING]
> Wpisy z **ransomware.live** to *deklaracje grup przestępczych* z ich leak site'ów, a nie potwierdzone incydenty.
> Pojawiają się z opóźnieniem (dni–tygodnie) albo wcale, np. gdy okup zapłacono lub sprawcą jest aktor państwowy.

## `0x03` // zgłoś incydent

Zgłoszenia od innych są mile widziane — **[CONTRIBUTING.md](CONTRIBUTING.md)** opisuje wszystko krok po kroku.
Najszybciej przez **[formularz](https://htomasz.github.io/pl-breach-radar/zglos.html)**, który otwiera na GitHubie gotowe zgłoszenie. Opiekun je czyta i dodaje etykietę „przyjęte”, a automat sprawdza treść i dodaje wpis.

> [!IMPORTANT]
> **Zgłoszenie nie jest anonimowe** — widać Twoje konto GitHub (i e-mail z commita, jeśli nie używasz adresu *noreply*).
> Anonimowa ma być **treść**: zero danych Twoich i innych osób. Automat odrzuci m.in. e-maile, telefony,
> PESEL, numery kont i kart, tokeny w linkach, nagłówki maili i powitania z imieniem, a także PR ze zgłoszeniem,
> który zmienia cokolwiek poza `reported/`. Chcesz zostać niewidoczny? Wyślij zgłoszenie opiekunowi prywatnie.

## `0x04` // dokumentacja

| | |
|---|---|
| [Część dla każdego](docs/dla-kazdego.md) | poradnik po wycieku, strony firm, rodzaje danych |
| [Obsługa strony](docs/obsluga.md) | skróty klawiszowe, filtry, archiwum, RSS |
| [Źródła](docs/zrodla.md) | co radar czyta i jak to filtruje |
| [Wdrożenie](docs/wdrozenie.md) | GitHub Actions, własny cron, Docker, LXC, lokalnie |
| [Konfiguracja](docs/konfiguracja.md) | `config.yaml`, sekrety, gdzie są dane |
| [Klasyfikacja AI](docs/klasyfikacja-ai.md) | Cloudflare krok po kroku, co trafia do modelu |
| [Home Assistant](docs/home-assistant/README.md) | gotowy sensor i karta |
| [Własne zgłoszenia](docs/zglaszanie.md) | pliki w `reported/` |
| [Kod i testy](docs/rozwoj.md) | struktura, testy, skany bezpieczeństwa |
| [Lista zmian](CHANGELOG.md) · [Bezpieczeństwo](SECURITY.md) | wydania · jak zgłosić lukę |

## `0x05` // licencja

Kod: [GPL-3.0-or-later](LICENSE). Możesz go używać, zmieniać i rozpowszechniać, ale zmienione wersje,
które udostępniasz innym, też muszą być na GPL i z kodem źródłowym.

Licencja nie obejmuje cudzych rzeczy: fonty Inter i JetBrains Mono mają własną licencję OFL
(`radar/static/fonts/OFL-*.txt`), a nagłówki i opisy artykułów w `data/` należą do ich wydawców.

---

<div align="center">

```
[ 0wn3d by n0b0dy · m4d3 w1th ☕ & cr0n · 1337 % uptime n0t guaranteed ]
```

<sub>Projekt informacyjny. Linkujemy do publicznych artykułów i stron ransomware.live; nie linkujemy do leak site'ów (.onion) ani nie hostujemy wykradzionych danych.</sub>

</div>
