# Konfiguracja

[← README](../README.md)

Wszystko siedzi w [`config.yaml`](../config.yaml):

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
    type: rss                   # rss | ransomware_live | ransomware_live_attacks | hibp | attacks_page | stat_lines
    url: https://example.pl/feed/
    filter: true                # tylko wpisy pasujące do keywords
    filter_on: title            # title (domyślnie) | all = tytuł + opis
    require_any: [poland]       # wpis musi zawierać jedno z tych słów
    keywords: [breach, hacked]  # własne słowa zamiast globalnych
    lang: en                    # tłumacz nagłówki na PL (auto = różne języki)
    exclude_title: ["webinar"]
    max_age_days: 14            # krótsza retencja dla tego źródła
  # Bluesky / Mastodon: każdy profil ma RSS, np.
  #   https://bsky.app/profile/HANDLE.bsky.social/rss · https://infosec.exchange/@USER.rss

severity:                       # puste = domyślne reguły z radar/severity.py
  critical_entities: [orlen, tauron, zus, nfz, szpital, bank, ...]
  sensitive_data: [pesel, dowod, paszport, medyczn, cvv, ...]

firm_region: {Rolex: polska}    # polska = widać od razu, zagranica = pod „pokaż też zagranicę”

articles:                       # rodzaje danych z początku artykułu (docs/klasyfikacja-ai.md)
  enabled: true
  max_per_run: 12
  domains: [sekurak.pl, ...]    # tylko te serwisy radar otwiera
```

Zmiana filtrów działa też wstecz: przy każdym przebiegu zapisane wpisy są filtrowane od nowa.

## Gdzie są dane

Raz zebrany wpis nie jest kasowany. Zanim zniknie z jednego pliku, musi być zapisany w następnym.

| Plik | Co zawiera | Gdzie widać |
|---|---|---|
| `data/items.json` | ostatnie 30 dni (`retention_days`), komplet pól | strona główna, RSS, JSON, CSV, tydzień, archiwum |
| `data/archive/RRRR-MM.json` | wszystko starsze, na stałe, komplet pól (ocena AI, tłumaczenie) | `archive.html`, `weekly.html` |
| `data/rejected/RRRR-MM.json` | wpisy odrzucone po zmianie słów kluczowych lub wykluczeń | nigdzie; wracają same, gdy filtr znów je przepuszcza |
| `data/ai-memory.json` | odciski znaczenia dla [pamięci podobnych spraw](klasyfikacja-ai.md#pamięć-podobnych-spraw), tylko gdy `ai.memory: true`; same liczby, można usunąć | nigdzie |
| `data/scams.json`, potem `data/scams/RRRR-MM.json` | ostrzeżenia przed oszustwami: 60 dni (`scams.keep_days`), starsze na stałe | `oszustwa.html` |

Uszkodzony plik miesiąca nie jest nadpisywany: wpisy czekają w `items.json`, a w logu jest błąd `archiwum: …`.
Wyjątek: usunięcie pliku z `reported/` usuwa zgłoszenie ze strony (treść zostaje w historii gita).

## Sekrety (wszystkie opcjonalne)

| Secret | Efekt |
|---|---|
| `RANSOMWARE_LIVE_API_KEY` | darmowy klucz PRO z my.ransomware.live (+ `url_auth` w config.yaml) — stabilniejsze niż publiczne API |
| `DEEPL_API_KEY` | tłumaczenie przez DeepL (Free: klucz kończy się `:fx`) |
| `ANTHROPIC_API_KEY` | tłumaczenie przez Claude (`TRANSLATE_MODEL`, domyślnie `claude-haiku-5-5`) |
| `CF_ACCOUNT_ID` · `CF_AI_TOKEN` | klasyfikacja AI przez Cloudflare Workers AI ([instrukcja](klasyfikacja-ai.md)) |
| `GEMINI_API_KEY` | zapas dla AI: Google Gemini, gdy Cloudflare nie odpowie ([instrukcja](klasyfikacja-ai.md#zapas-google-gemini)) |
| `NTFY_URL` · `NTFY_TOKEN` | push przez ntfy |
| `TELEGRAM_BOT_TOKEN` · `TELEGRAM_CHAT_ID` | wiadomości z bota |
| `WEBHOOK_URL` | `POST {"items": [...]}`, np. webhook Home Assistanta |

Bez kluczy tłumaczenie idzie przez darmowy, nieoficjalny endpoint Google. Variable `TRANSLATE_BACKEND=none|google` wymusza konkretny tryb.
Pierwszy przebieg nie wysyła powiadomień, żeby nie zalać Cię historią.
