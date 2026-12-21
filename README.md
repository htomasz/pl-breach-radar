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
[+] 55 źródeł           : polskie serwisy security, portale tech, Google News, zagraniczne media,
                         ransomware.live, HIBP, CISA KEV, CERT Polska
[+] deduplikacja       : po znormalizowanym URL (bez utm_*, fbclid, końcowych /)
[+] filtr              : słowa kluczowe w tytule + wykluczenia poradników i promocji
[+] grupowanie         : ORLEN / Orlenu / Orlenie → jeden wątek, zwijany (też artykuły EN)
[+] sektory            : #finanse #energetyka #zdrowie #administracja … → filtr :sector
[+] archiwum           : wszystkie wpisy na stałe → data/archive/, wyszukiwarka archive.html
[+] tydzień            : weekly.html + weekly.xml — podsumowanie każdego tygodnia
[+] alarm źródeł       : źródło padło 6 razy z rzędu → issue na GitHubie, zamyka się samo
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
<img src="docs/screenshot.png" alt="PL Breach Radar — podgląd" width="860">
</div>

## `0x01` // jak to działa

```
 ┌──────────────┐   co 1 h       ┌──────────────────────────────────────────────┐
 │ cron serwera │ ─────────────▶ │  python -m radar                             │
 └──────────────┘                │                                              │
                                 │  fetch ──▶ filter ──▶ dedupe ──▶ translate   │
  RSS × 14 ─────────────────────▶│              │          │           │        │
  ransomware.live API (PL) ─────▶│           keywords   items.json  tylko EN    │
  Have I Been Pwned API ────────▶│           exclude       │                    │
                                 │                         ▼                    │
                                 │   AI: incydent / poradnik / reklama + firma  │
                                 │   (Cloudflare, opcjonalnie; raz na wpis)     │
                                 │                         ▼                    │
                                 │       group (po firmie od AI albo regułami)  │
                                 │                         │                    │
                                 │       index.html · feed.xml · items.json     │
                                 └─────────────────────────┬────────────────────┘
                                                           │
                       ┌───────────────────────────────────┼─────────────────────┐
                       ▼                                   ▼                     ▼
                 GitHub Pages                        commit stanu         ntfy / Telegram
             (htomasz.github.io)                  (data/items.json)         / webhook
```

## `0x02` // źródła

| | Źródło | Typ | Filtr |
|:-:|---|---|---|
| 🇵🇱 | Zaufana Trzecia Strona | RSS | słowa w tytule |
| 🇵🇱 | Niebezpiecznik | RSS | słowa w tytule |
| 🇵🇱 | Sekurak | RSS | słowa w tytule |
| 🇵🇱 | CyberDefence24 | RSS | słowa w tytule |
| 🇵🇱 | Kapitan Hack · AVLab | RSS | słowa w tytule |
| ⚖️ | Bezprawnik (RODO, kary UODO) | RSS | słowa w tytule |
| 🇵🇱 | Dziennik Internautów | RSS | słowa w tytule |
| 🛡 | CERT Polska (publikacje) | RSS | incydenty i kampanie, bez komunikatów CVE |
| 🇵🇱 | Telepolis · Spider's Web · Antyweb · CHIP · ITwiz | RSS | słowa w tytule + wykluczenia |
| 🛡 | CERT Orange Polska | RSS | słowa w tytule |
| 🇵🇱 | Android.com.pl · Instalki.pl · Komputer Świat | RSS | wąskie słowa (`keywords_news`) |
| ⚡ | Energetyka24 · WNP.pl · Telko.in | RSS | wąskie słowa (`keywords_news`) — energetyka, przemysł, telekomy |
| 🇵🇱 | Brandsit · Geekweek (Interia) | RSS | słowa w tytule |
| 📰 | Business Insider · money.pl · Rzeczpospolita · Gazeta Prawna · TVN24 · RMF24 · Polsat News | RSS | wąskie słowa (`keywords_news`) |
| 🇬🇧 | Notes from Poland | RSS | słowa EN (cyberattack, data breach…) → tłumaczone |
| 🌍 | Infosecurity Magazine · The Cyber Express · Hackread · CyberScoop · Graham Cluley · Cybersecurity Dive · Computer Weekly | RSS | tylko o Polsce → tłumaczone |
| 💀 | ransomware.live | API `/v2/countryvictims/PL` | — |
| 🔓 | Have I Been Pwned | API `/v3/breaches` | nowe wycieki, globalnie |
| 🌍 | BleepingComputer · The Record · The Hacker News · SecurityWeek · Help Net Security · Security Affairs · Krebs on Security · Dark Reading · Cybernews · DataBreaches.net | RSS | tylko o Polsce → tłumaczone |
| 🟧 | Hacker News (hnrss) | RSS | ≥100 pkt + słowa EN → tłumaczone |
| 📰 | Google News (zapytanie PL) | RSS | słowa w tytule — money.pl, rp.pl, BI i inne bez RSS |
| 📰 | Google News (UODO) | RSS | kary i decyzje UODO za naruszenia danych |
| 💀 | ransomware.live (media) | API `/v2/countrycyberattacks/PL` | ataki opisane w prasie |
| ⛓ | CISA KEV | JSON | aktywnie wykorzystywane CVE, ostatnie 14 dni |
| 🎣 | CERT Polska — Lista Ostrzeżeń | TXT | tylko statystyka: liczba domen phishingowych + sparkline |

> [!WARNING]
> Wpisy z **ransomware.live** to *deklaracje grup przestępczych* z ich leak site'ów, a nie potwierdzone incydenty.
> Pojawiają się z opóźnieniem (dni–tygodnie) albo wcale, np. gdy okup zapłacono lub sprawcą jest aktor państwowy.

## `0x03` // obsługa

```text
 j / k        następny / poprzedni            :src sekurak       filtr źródła (Tab uzupełnia)
 o, Enter     otwórz link · rozwiń            :since 24h         okno czasu (h/d/w, all)
 x, Space     zwiń / rozwiń                   :sev 4             minimalna waga S1–S5
 h / l        poziom wyżej / wejdź            :rw · :threads     tylko ransomware · tylko wątki
 gg / G       początek / koniec               :day 2026-12-18    jeden dzień (albo klik w heatmapę)
 /            szukaj (słowa = AND)            :theme amber       green · amber · blue
 :            paleta komend (↑↓ historia)     :check domena.pl   czy domena jest w danych
 r · t        ransomware · motyw              :export csv        csv · json
 ?            pomoc        Esc  wyczyść       :status · :boot    panel źródeł · intro
                                              :new · :forget     tylko nowe · zapomnij
```

- **Nowe od poprzedniego wejścia** — wpisy, które doszły od poprzedniego załadowania strony, mają fioletowy pasek po lewej, wątek dostaje „+N”, a dni z nowymi są rozwinięte; pod paskiem: „od poprzedniego wejścia (5h temu): 7 nowych · pokaż tylko nowe” (`#new=1`, `:new`). Każde załadowanie (też F5) oznacza wszystko jako widziane — przy następnym zostają tylko świeże. W przeglądarce (localStorage) są tylko dwie liczby — wersja danych i czas wejścia; nic nie jest wysyłane, `:forget` je kasuje. Pierwsze wejście i tryb incognito niczego nie zaznaczają.
- **Filtry w URL** — `#q=tauron&src=sekurak&since=7d` otwiera dokładnie ten widok, można podesłać link.
- **Panele** — heatmapa aktywności z 30 dni, top grupy i sektory ransomware w PL, status każdego źródła z linkiem do jego RSS.
- **Feedy RSS per wątek i per źródło** — `feeds/group-orlen.xml`, `feeds/source-sekurak.xml`.
- **Branże i typ ataku** — znaczniki przy wpisach i na zwiniętych wątkach (`TAURON ×24 włamanie #energetyka`); klik filtruje, drugi klik wyłącza. To samo w panelach *sectors* i *attacks*, w palecie (`:sector zdrowie`, `:attack wyciek`) i w URL (`#sector=zdrowie&attack=wyciek`). Branżę firmy określa AI z zamkniętej listy, raz na firmę ([`data/firms.json`](data/firms.json)); gdy firma jest nieznana, decydują słowa kluczowe (`radar/sector.py`, zmiany w `config.yaml → sectors`). Pomyłkę poprawisz w `config.yaml → firm_sectors` — to wygrywa ze wszystkim.
- **Archiwum** — [`archive.html`](https://htomasz.github.io/pl-breach-radar/archive.html): wszystkie zebrane wpisy w drzewie rok → miesiąc → dzień; plik miesiąca pobiera się dopiero po rozwinięciu. Wyszukiwarka przeszukuje całość (słowa, domena, data `2026-12-05`).
- **Tydzień w wyciekach** — [`weekly.html`](https://htomasz.github.io/pl-breach-radar/weekly.html) i RSS [`weekly.xml`](https://htomasz.github.io/pl-breach-radar/weekly.xml): jeden wpis na zamknięty tydzień (pn–nd) z największymi sprawami, ransomware i sektorami.
- **Alarm o padniętym źródle** — gdy źródło nie odpowiada 6 przebiegów z rzędu (~3 h), workflow otwiera issue „[radar] Źródło nie działa: id” z ostatnim błędem; gdy wróci, issue zamyka się samo. Próg: `--fails` w `.github/workflows/radar.yml`.

## `0x04` // zgłoś incydent (lokalny feeder)

Dostałeś maila „wykryliśmy incydent”, zanim napisały o nim media? Dodaj go sam — jeden plik = jedno zgłoszenie.

```bash
cp reported/_WZOR.yaml reported/2026-12-18-firma.yaml   # wypełnij
git add reported/ && git commit -m "report: Firma — co się stało" && git push
```

```yaml
title: "Pepper.pl: nieuprawniony dostęp do bazy użytkowników"   # zacznij od nazwy firmy
date: 2026-12-18
time: "22:09"                       # opcjonalnie, czas polski
source: "mail do użytkowników Pepper.pl"
summary: "Atakujący dostał się przez narzędzie zewnętrznego dostawcy…"
data_leaked: [nazwa użytkownika, email, hash hasła]
domain: pepper.pl                   # → działa :check pepper.pl
severity:                           # 1–5, puste = automatycznie
```

- Push sam odpala workflow — wpis pojawia się z tagiem **✉ [ZGŁOSZONE]**, także w `ha.json` i RSS.
- Gdy media opiszą sprawę, artykuły trafią do **tego samego wątku** (dlatego tytuł od nazwy firmy).
- Edycja pliku = aktualizacja wpisu, usunięcie pliku = usunięcie wpisu. Pliki z `_` na początku to wzory.
- Z telefonu: GitHub → `reported/` → **Add file → Create new file**.
- Błędny plik (np. zła data) nie blokuje reszty — widać go na czerwono w panelu **sources**.
- Lokalnie sprawdzisz plik przed pushem: `python -m radar --validate`.

### Chcesz pomóc? Pull request

Zgłoszenia od innych są mile widziane — **[CONTRIBUTING.md](CONTRIBUTING.md)** opisuje wszystko krok po kroku.
W skrócie: fork → nowy plik w `reported/` → pull request → automat sprawdza → opiekun akceptuje.

> [!IMPORTANT]
> **PR nie jest anonimowy** — widać Twoje konto GitHub (i e-mail z commita, jeśli nie używasz adresu *noreply*).
> Anonimowa ma być **treść**: zero danych Twoich i innych osób. Automat odrzuci m.in. e-maile, telefony,
> PESEL, numery kont i kart, tokeny w linkach, nagłówki maili i powitania z imieniem, a także PR,
> który zmienia cokolwiek poza `reported/`. Chcesz zostać niewidoczny? Wyślij zgłoszenie opiekunowi prywatnie.

## `0x05` // home assistant

Dwa wbudowane elementy HA, zero własnego kodu:

1. **Sensor RESTful** — plik `/config/packages/breach_radar.yaml` pobiera co 10 min
   [`ha.json`](https://htomasz.github.io/pl-breach-radar/ha.json) → `sensor.pl_breach_radar`.
2. **Karta Markdown** — Dashboard → *Edytuj* → *Dodaj kartę* → *Ręcznie* → wklej YAML z `type: markdown`.

<img src="docs/home-assistant/card-preview.png" width="360" alt="Karta w HA">

Pełna konfiguracja do skopiowania (sensor + karta) i opis atrybutów: **[docs/home-assistant/README.md](docs/home-assistant/README.md)**.

## `0x06` // deploy

<details open>
<summary><b>☁️ GitHub Actions + Pages</b> — zalecane, zero infrastruktury</summary>

```bash
# 1. Settings → Pages → Source: GitHub Actions
# 2. Settings → Actions → General → Workflow permissions: Read and write
# 3. Actions → radar → Run workflow
```
Strona: `https://<login>.github.io/pl-breach-radar/`. Workflow odpala się co godzinę (crontab na Twoim serwerze → `workflow_dispatch`), po każdym pushu i awaryjnie co 3 h z crona GitHuba.

### Własny cron (serwer → GitHub Actions)

Cron GitHuba bywa opóźniony o kilkadziesiąt minut albo pomijany, więc przebieg wyzwala serwer:

1. **Token:** GitHub → Settings → Developer settings → *Fine-grained tokens* → dostęp tylko do `pl-breach-radar`, uprawnienie **Actions: Read and write** (nic więcej), z datą wygaśnięcia.
2. **Na serwerze** (token w pliku, nie w crontabie — inaczej widać go w `ps`):
   ```bash
   mkdir -p ~/.config/radar && chmod 700 ~/.config/radar
   printf 'Authorization: Bearer %s\n' 'github_pat_TWÓJ_TOKEN' > ~/.config/radar/auth && chmod 600 ~/.config/radar/auth
   ```
3. **`crontab -e`:**
   ```cron
   5 * * * * curl -fsS -m 30 -X POST -H @"$HOME/.config/radar/auth" -H "Accept: application/vnd.github+json" https://api.github.com/repos/htomasz/pl-breach-radar/actions/workflows/radar.yml/dispatches -d '{"ref":"main"}' >> "$HOME/.config/radar/cron.log" 2>&1
   ```
   Sukces = brak wpisu w `cron.log` (API odpowiada 204). Błąd 401/403 = zły albo wygasły token.
</details>

<details>
<summary><b>🐳 Docker</b> — homelab, regularny interwał</summary>

```bash
cp .env.example .env            # opcjonalnie: powiadomienia / klucze
chmod 600 .env                  # sekrety czyta tylko właściciel
nano .env                       # np. odkomentuj CF_ACCOUNT_ID= i CF_AI_TOKEN= (klasyfikacja AI)
docker compose up -d --build    # http://<host>:8088
docker compose logs -f radar | grep "AI:"   # czy AI działa
```
AI działa tak samo jak w Actions — kontener musi tylko mieć wyjście do `api.cloudflare.com:443`.
Po zmianie `.env`: `docker compose up -d` (restart wczytuje zmienne).
</details>

<details>
<summary><b>📦 LXC (np. Proxmox) bez Dockera</b> — systemd</summary>

```bash
apt install -y python3-venv git
useradd -r -m -d /opt/radar radar && cd /opt/radar
sudo -u radar git clone https://github.com/htomasz/pl-breach-radar.git app && cd app
sudo -u radar python3 -m venv .venv && sudo -u radar .venv/bin/pip install --require-hashes -r requirements.lock
install -m 600 -o radar -g radar .env.example /opt/radar/radar.env   # uzupełnij CF_* itd.
sudo -u radar bash -c 'set -a; . /opt/radar/radar.env; set +a; .venv/bin/python -m radar.ai'   # test AI
```

`/etc/systemd/system/pl-breach-radar.service`:
```ini
[Service]
User=radar
WorkingDirectory=/opt/radar/app
EnvironmentFile=/opt/radar/radar.env
ExecStart=/opt/radar/app/.venv/bin/python -m radar --loop 30
Restart=on-failure
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/opt/radar/app/data /opt/radar/app/public
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
```
```bash
systemctl daemon-reload && systemctl enable --now pl-breach-radar
journalctl -u pl-breach-radar -f | grep "AI:"
```
Stronę z `public/` wystaw np. przez Nginx (`nginx.conf` w repo). Sekrety leżą tylko w
`/opt/radar/radar.env` (prawa 600), poza katalogiem repo.
</details>

<details>
<summary><b>🐍 Lokalnie</b></summary>

```bash
pip install -r requirements.txt
python -m radar                 # jednorazowo
python -m radar --loop 15 -v    # daemon co 15 min
python -m radar --no-notify     # bez powiadomień

# z klasyfikacją AI (token wpisywany niewidocznie, nie trafia do historii powłoki):
read -rsp "CF token: " CF_AI_TOKEN; echo
read -rp "Account ID: " CF_ACCOUNT_ID
export CF_AI_TOKEN CF_ACCOUNT_ID
python -m radar.ai              # test połączenia
python -m radar
```
</details>

## `0x07` // sekrety (wszystkie opcjonalne)

| Secret | Efekt |
|---|---|
| `RANSOMWARE_LIVE_API_KEY` | darmowy klucz PRO z my.ransomware.live (+ `url_auth` w config.yaml) — stabilniejsze niż publiczne API |
| `DEEPL_API_KEY` | tłumaczenie przez DeepL (Free: klucz kończy się `:fx`) |
| `ANTHROPIC_API_KEY` | tłumaczenie przez Claude (`TRANSLATE_MODEL`, domyślnie `claude-haiku-5-5`) |
| `CF_ACCOUNT_ID` · `CF_AI_TOKEN` | klasyfikacja AI przez Cloudflare Workers AI (poniżej) |
| `NTFY_URL` · `NTFY_TOKEN` | push przez ntfy |
| `TELEGRAM_BOT_TOKEN` · `TELEGRAM_CHAT_ID` | wiadomości z bota |
| `WEBHOOK_URL` | `POST {"items": [...]}`, np. webhook Home Assistanta |

Bez kluczy tłumaczenie idzie przez darmowy, nieoficjalny endpoint Google. Variable `TRANSLATE_BACKEND=none|google` wymusza konkretny tryb.
Pierwszy przebieg nie wysyła powiadomień, żeby nie zalać Cię historią.

### Klasyfikacja AI (opcjonalna, darmowa)

Każdy nowy news trafia raz do małego modelu na Cloudflare Workers AI (darmowe 10 000 neuronów
dziennie, Cloudflare nie trenuje na tych danych). Model ocenia, czy to **incydent**, **poradnik**,
**reklama** czy **inne**, i podaje poszkodowaną firmę. Poradniki i reklamy znikają z listy, RSS
i powiadomień (do podejrzenia w panelu „odfiltrowane” pod listą), a wpisy o tej samej firmie
łączą się w jeden wątek, jeśli dzieli je najwyżej `grouping.window_days` dni.

**Konfiguracja Cloudflare krok po kroku** (ok. 5 minut, bez karty płatniczej):

1. Wejdź na **dash.cloudflare.com** → *Sign up* → potwierdź e-mail. Darmowy plan wystarcza, nie trzeba
   dodawać żadnej domeny.
2. W menu po lewej: **AI → Workers AI** (w nowszym panelu: *Build → AI → Workers AI*) → przycisk
   **Use REST API**.
3. Na tej stronie, w sekcji *Get Account ID*, skopiuj **Account ID** (32 znaki, 0-9 i a-f).
   To identyfikator, a nie hasło — sam w sobie nic nie daje.
4. Kliknij **Create a Workers AI API Token** → sprawdź, że w uprawnieniach są tylko
   *Account → Workers AI → Read* i *Account → Workers AI → Edit* (nic więcej nie dodawaj, żadnych
   uprawnień do stref/DNS) → **Create API Token** → **Copy API Token**.
   Token pokazuje się tylko raz; traktuj go jak hasło (nie wklejaj w czat, issue ani do repo).
   Wyciekł? *My Profile → API Tokens → Roll / Delete* i wpisz nowy wszędzie, gdzie go używasz.
5. Gdzie go wpisać — zależy, gdzie działa radar:
   - **GitHub Actions**: repo → **Settings → Secrets and variables → Actions → New repository secret**:
     `CF_AI_TOKEN` = token, `CF_ACCOUNT_ID` = Account ID. Workflow sam je podaje (tylko krokowi
     „Zbierz źródła”).
   - **Docker / LXC / lokalnie**: zmienne środowiskowe `CF_AI_TOKEN` i `CF_ACCOUNT_ID` — szczegóły
     w sekcji `0x06` // deploy. Plik `.env` jest w `.gitignore`, więc nie trafi do repo.
6. Sprawdź połączenie (lokalnie, z ustawionymi zmiennymi): `python -m radar.ai` → trzy przykładowe
   wpisy powinny wyjść jako *incydent*, *poradnik* i *reklama*. W GitHub Actions w logu kroku
   „Zbierz źródła” szukaj linii `AI: sklasyfikowano N z M wpisów` i `AI: diagnostyka …`.

Bez sekretów albo przy awarii / wyczerpaniu limitu radar działa jak dotąd (grupowanie regułami),
a niesklasyfikowane wpisy czekają na kolejny przebieg. Wynik modelu jest ściśle walidowany: firma musi
występować w tytule/opisie wpisu, a z odpowiedzi nie są brane żadne linki ani HTML.

**Branże firm.** Po klasyfikacji radar pyta AI o branżę firm, których jeszcze nie ma w `data/firms.json`
(nazwa + jeden przykładowy tytuł). Każda firma jest sprawdzana raz, także gdy odpowiedź brzmi „nie wiem”;
usunięcie jej z pliku oznacza pytanie od nowa. Model nie szuka w internecie, więc przy małych firmach
może się mylić. Wyłączenie: `ai.sectors: false`.

**Zaległe wpisy.** Po zmianie wersji oceny (`VERSION` w `radar/ai.py`) wszystkie newsy ze strony i z archiwum
przechodzą przez model raz, po `ai.recheck_per_run` na przebieg, żeby nie wyczerpać dziennego limitu.
Do tego czasu obowiązuje poprzednia ocena. Postęp jest w logu: `AI: zaległe wpisy — zostało N z M`.

Ustawienia: `ai:` w `config.yaml` (model, limit na przebieg, które kategorie ukrywać).

Co trafia do AI, a co nie:
- **trafia**: tylko publiczne nagłówki i początek opisu (do 300 znaków) newsów z feedów — te same,
  które są na stronie; prompt i format: [`radar/ai.py`](radar/ai.py) (`SYSTEM`),
- **nie trafia**: wpisy z leak site'ów ransomware, CISA KEV i Twoje zgłoszenia z `reported/`,
  żadne sekrety ani dane z repo,
- strona mówi o tym wprost: gdy AI cokolwiek oceniło, w nagłówku jest informacja z linkiem do panelu
  „odfiltrowane”; w `items.json` każdy oceniony wpis ma pole `extra.ai` (kategoria, firma, data, typ ataku).
- test połączenia z własnym tokenem: `python -m radar.ai` (3 przykładowe wpisy, wynik na ekranie).

## `0x08` // konfiguracja

Wszystko siedzi w [`config.yaml`](config.yaml):

```yaml
keywords: [wyciek, włam, ransomware, cyberatak, pesel, okup, ...]

exclude:                        # poradniki, rankingi, promocje
  title: ["jak zastrzec", "poradnik", "ranking", ...]
  url:   ["/poradnik", "/promocje", ...]

grouping:
  min_items: 2
  stopwords: [Gawkowski]        # nie twórz wątku z tej nazwy
  aliases: {vienna: Vienna Life}

sources:
  - id: moje-zrodlo
    name: Moje źródło
    type: rss                   # rss | ransomware_live | ransomware_live_attacks | hibp | cisa_kev | stat_lines
    url: https://example.pl/feed/
    filter: true                # tylko wpisy pasujące do keywords
    filter_on: title            # title (domyślnie) | all = tytuł + opis
    require_any: [poland]       # wpis musi zawierać jedno z tych słów
    keywords: [breach, hacked]  # własne słowa zamiast globalnych
    lang: en                    # tłumacz nagłówki na PL
    exclude_title: ["webinar"]
    max_age_days: 14            # krótsza retencja dla tego źródła
  # Bluesky / Mastodon: każdy profil ma RSS, np.
  #   https://bsky.app/profile/HANDLE.bsky.social/rss · https://infosec.exchange/@USER.rss

severity:                       # puste = domyślne reguły z radar/severity.py
  critical_entities: [orlen, tauron, zus, nfz, szpital, bank, ...]
  sensitive_data: [pesel, dowod, paszport, medyczn, cvv, ...]
```

Zmiana filtrów działa też wstecz: przy każdym przebiegu zapisane wpisy są filtrowane od nowa.

### Gdzie są dane

Raz zebrany wpis nie jest kasowany. Zanim zniknie z jednego pliku, musi być zapisany w następnym.

| Plik | Co zawiera | Gdzie widać |
|---|---|---|
| `data/items.json` | ostatnie 30 dni (`retention_days`), komplet pól | strona główna, RSS, JSON, CSV, tydzień, archiwum |
| `data/archive/RRRR-MM.json` | wszystko starsze, na stałe, komplet pól (ocena AI, tłumaczenie) | `archive.html`, `weekly.html` |
| `data/rejected/RRRR-MM.json` | wpisy odrzucone po zmianie słów kluczowych lub wykluczeń | nigdzie; wracają same, gdy filtr znów je przepuszcza |

Uszkodzony plik miesiąca nie jest nadpisywany: wpisy czekają w `items.json`, a w logu jest błąd `archiwum: …`.
Wyjątek: usunięcie pliku z `reported/` usuwa zgłoszenie ze strony (treść zostaje w historii gita).

## `0x09` // struktura

```
.
├── radar/
│   ├── __main__.py     # pętla: fetch → filter → translate → ai → group → render → notify
│   ├── sources.py      # parsery RSS / ransomware.live / HIBP, filtry, wykluczenia
│   ├── group.py        # wątki: po firmie od AI (okno czasowe) albo po nazwach własnych
│   ├── ai.py           # klasyfikacja AI: incydent/poradnik/reklama + firma (Cloudflare)
│   ├── firms.py        # branża firmy od AI, raz na firmę (data/firms.json)
│   ├── sector.py       # lista branż; słowa kluczowe, gdy firma nieznana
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
│   └── static/         # app.js (klawiatura, paleta, filtry) · app.css (motywy)
├── reported/           # Twoje zgłoszenia (*.yaml), wzór: _WZOR.yaml
├── config.yaml
├── data/               # items.json · status.json · stats.json · firms.json · archive/ · rejected/ — commitowane przez bota
└── .github/workflows/radar.yml
```

## `0x0A` // testy

```bash
pip install --require-hashes -r requirements.lock -r .github/requirements/tests.txt
python -m pytest -q --cov                             # radar; pokrycie poniżej 85% = błąd
npm ci --ignore-scripts --prefix tests/js             # raz, potrzebny Node 22+
npm test --prefix tests/js                            # strona w jsdom: XSS, filtry, archiwum
```

Po każdym pushu i w każdym PR testy i skany uruchamia GitHub Actions, a wynik widać w badge na górze:

| Workflow | Co sprawdza |
|---|---|
| `tests.yml` | testy Pythona (3.12 i 3.13), testy strony, pliki w `reported/` |
| `codeql.yml` | CodeQL: Python, JavaScript i same workflowy |
| `python-security.yml` | Ruff, Bandit i pip-audit (znane CVE w `requirements.lock`), także co tydzień |
| `gitleaks.yml` | sekrety w nowych commitach, co tydzień w całej historii gita |
| `zizmor.yml` | bezpieczeństwo GitHub Actions |
| `docker.yml` | Hadolint, build obrazu i start z ograniczeniami z `docker-compose.yml` |
| `scorecard.yml` | ocena repo według OpenSSF |

Badge „źródła” i „wpisy” czytają `badges/*.json`, które radar publikuje przy każdym przebiegu.
Lukę bezpieczeństwa zgłoś prywatnie: [SECURITY.md](SECURITY.md).

## `0x0B` // licencja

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
