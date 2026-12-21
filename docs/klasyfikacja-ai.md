# Klasyfikacja AI (opcjonalna, darmowa)

[← README](../README.md)

Każdy nowy news trafia raz do małego modelu na Cloudflare Workers AI (darmowe 10 000 neuronów
dziennie, Cloudflare nie trenuje na tych danych). Model ocenia, czy to **incydent**, **poradnik**,
**reklama** czy **inne**, i podaje poszkodowaną firmę. Poradniki, reklamy i „inne” (premiery gier, polityka) znikają z listy, RSS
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
     w [wdrozenie.md](wdrozenie.md). Plik `.env` jest w `.gitignore`, więc nie trafi do repo.
6. Sprawdź połączenie (lokalnie, z ustawionymi zmiennymi): `python -m radar.ai` → trzy przykładowe
   wpisy powinny wyjść jako *incydent*, *poradnik* i *reklama*. W GitHub Actions w logu kroku
   „Zbierz źródła” szukaj linii `AI: sklasyfikowano N z M wpisów` i `AI: diagnostyka …`.

Bez sekretów albo przy awarii / wyczerpaniu limitu radar działa jak dotąd (grupowanie regułami),
a niesklasyfikowane wpisy czekają na kolejny przebieg. Wynik modelu jest ściśle walidowany: firma musi
występować w tytule/opisie wpisu, a z odpowiedzi nie są brane żadne linki ani HTML.

**Branże firm.** Po klasyfikacji radar pyta AI o branżę firm, których jeszcze nie ma w `data/firms.json`
(nazwa + do trzech tytułów). Każda firma jest sprawdzana raz, także gdy odpowiedź brzmi „nie wiem”;
usunięcie jej z pliku oznacza pytanie od nowa. Model nie szuka w internecie, więc przy małych firmach
może się mylić. Wyłączenie: `ai.sectors: false`.

**Zaległe wpisy.** Po zmianie wersji oceny (`VERSION` w `radar/ai.py`) wszystkie newsy ze strony i z archiwum
przechodzą przez model raz, po `ai.recheck_per_run` na przebieg, żeby nie wyczerpać dziennego limitu.
Do tego czasu obowiązuje poprzednia ocena. Postęp jest w logu: `AI: zaległe wpisy — zostało N z M`.

**Ten sam artykuł z dwóch źródeł** (serwis i Google News, identyczny tytuł, do 3 dni różnicy) jest oceniany raz,
na podstawie wersji z dłuższym opisem, a drugi wpis dostaje tę samą ocenę.

**Pomiar trafności.** `tests/ocena/wpisy.json` to prawdziwe wpisy z ręcznie ustaloną poprawną odpowiedzią.
Po zmianie promptu albo modelu uruchom **Actions → ocena AI → Run workflow** (można podać inny model)
albo lokalnie `python -m radar.evaluate`. Wynik: ile kategorii, firm i typów ataku się zgadza oraz lista pomyłek.
Jeden pomiar zużywa zwykle ok. 1000–1500 neuronów (szacunek, poza dziennym bezpiecznikiem radaru), niczego nie zapisuje i nie zmienia strony. Gdy radar pomyli się na stronie,
dopisz ten wpis do wzorca.

**W razie wątpliwości wpis zostaje na liście.** „Inne”, które mówi wprost o ataku albo kradzieży danych
(np. narada rządu po cyberataku), nie jest ukrywane. „Poradnik” też nie, gdy jego tytuł mówi o ataku i wymienia znaną już ofiarę, pisze o czymś,
co się stało („wyciekły dane…”), albo gdy model sam podał przy nim rodzaj ataku.

**Dzienny bezpiecznik.** Radar liczy zużyte neurony (`data/ai-usage.json`, dni w UTC) i przerywa pytania po
`ai.daily_neurons` (8000 z darmowych 10 000). Zaległe oceny i porównanie modeli zostawiają z tego jeszcze
`ai.reserve_new` dla nowych wpisów. Po dojściu do limitu wpisy grupują reguły, a AI wraca następnego dnia.

**Porównanie modeli** dzieje się samo: gdy nie ma zaległych ocen i starcza limitu, radar sprawdza po jednym modelu
z `ai.compare` na przebieg, raz na wersję promptu. Wynik (trafność, odpowiedzi w złym formacie, tokeny, neurony i lista
pomyłek) jest w `data/ai-models.json`. Modelu radar sam nie zmienia: wpisz wybrany w `ai.model`. Zmiana modelu
nie uruchamia ponownej oceny starych wpisów.

Ustawienia: `ai:` w `config.yaml` (model, limit na przebieg, które kategorie ukrywać).

Co trafia do AI, a co nie:
- **trafia**: tylko publiczne nagłówki, data i początek opisu (do 300 znaków) newsów z feedów — te same,
  które są na stronie; prompt i format: [`radar/ai.py`](../radar/ai.py) (`SYSTEM`),
- **nie trafia**: wpisy z leak site'ów ransomware, CISA KEV i Twoje zgłoszenia z `reported/`,
  żadne sekrety ani dane z repo,
- strona mówi o tym wprost: gdy AI cokolwiek oceniło, w nagłówku jest informacja z linkiem do panelu
  „odfiltrowane”; w `items.json` każdy oceniony wpis ma pole `extra.ai` (kategoria, firma, data, typ ataku).
- test połączenia z własnym tokenem: `python -m radar.ai` (3 przykładowe wpisy, wynik na ekranie).
