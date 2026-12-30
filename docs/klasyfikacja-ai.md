# Klasyfikacja AI (opcjonalna, darmowa)

[← README](../README.md)

Radar odróżnia **nowe wycieki** od **dalszego ciągu znanych spraw**. Każdy nowy news dostaje jedną ocenę:

| Kod | Znaczenie | Na stronie |
|---|---|---|
| WYCIEK | nowe zdarzenie, dane wyciekły albo mogły wyciec | na górze dnia |
| ATAK | nowe włamanie lub awaria, bez mowy o danych | na górze dnia |
| DALEJ | kolejny artykuł o znanej sprawie | w wątku tej sprawy, zwinięty |
| KARA | kara, wyrok, odszkodowanie | zwinięta część dnia |
| NIE | porady, statystyki, reklama, nie na temat | panel „pominięte wpisy” |

Kolejność, od najtańszej:

1. **Ręczna ocena** z [`radar/ratings.json`](../radar/ratings.json). Wygrywa ze wszystkim. Claude ocenił tak 2026-12-22 wszystkie
   wpisy ze strony i archiwum, więc AI dostaje tylko nowe. Pomyłkę AI poprawisz, dopisując tam wiersz (opis pól: `radar/ratings.py`).
2. **Ten sam tytuł** w innym źródle: ocena jest przepisywana.
3. **Reguły** (`radar/cases.py`): tytuł wymienia tylko znane, bieżące sprawy → DALEJ; oczywiste statystyki → NIE. Każda wątpliwość
   („kolejny atak”, obca nazwa w tytule, kara, nowy rodzaj danych) oddaje wpis AI.
4. **AI**: mały model na Cloudflare Workers AI (darmowe 10 000 neuronów dziennie, Cloudflare nie trenuje na tych danych),
   a gdy nie odpowie, Google Gemini.

**Pytanie do AI** (`radar/prompt.py`). Wejście jest tanie, wyjście drogie, więc pytanie ma dużo podpowiedzi, a odpowiedź to
jedna krótka linia na wpis. Zasady są wspólne, układ osobny dla Llamy (kroki i przykłady tekstem) i dla Gemini (znaczniki XML, dane
przed zadaniem):

```
ZNANE SPRAWY
S1 | KIR = Krajowa Izba Rozliczeniowa | od 22.12 | wyciek: pesel, dowod | 13 wpisów, ostatni 22.12
NOWE WPISY
W1 | 22.12 17:05 | CyberDefence24
T: tytuł
A: opis albo początek artykułu
Podobne: S1
```

Odpowiedź: `W1 | DALEJ | S1`, `W2 | WYCIEK | Firma | pesel, adres`, `W3 | NIE`.

**Kod nie ufa odpowiedzi** (`radar/ai.py` → `resolve`): liczy się tylko kod z listy i numer sprawy z tego pytania, a firma musi być we wpisie.
Wpis bez nazwy firmy dostaje znacznik „prawdopodobnie ta sprawa” i nie trafia na jej stronę. Gdy AI wskaże znaną sprawę, a w tytule stoi obca
nazwa, wpis zostaje osobno na wierzchu.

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
   wpisy powinny wyjść jako *wyciek*, *nie* i *nie*. W GitHub Actions w logu kroku
   „Zbierz źródła” szukaj linii `AI: oceniono N z M wpisów` i `AI: diagnostyka …`.

Bez sekretów albo przy awarii / wyczerpaniu limitu radar działa na samych regułach,
a nieocenione wpisy czekają na kolejny przebieg. Wynik modelu jest ściśle walidowany: firma musi
występować w tytule/opisie wpisu, a z odpowiedzi nie są brane żadne linki ani HTML.

**Branże firm.** Po ocenie radar pyta AI o branżę firm, których jeszcze nie ma w `data/firms.json`
(nazwa + do trzech tytułów). Każda firma jest sprawdzana raz, także gdy odpowiedź brzmi „nie wiem”;
usunięcie jej z pliku oznacza pytanie od nowa. Model nie szuka w internecie, więc przy małych firmach
może się mylić. Wyłączenie: `ai.sectors: false`.

Tym samym pytaniem AI ustala **zasięg**: czy firma ma klientów w Polsce. Sprawy firm działających tylko za granicą
są domyślnie schowane pod „pokaż też zagranicę” (`radar/region.py`). Firma nieznana jest pokazywana. Finanse, handel i producentów odpowiedź AI nie chowa, bo często mają klientów w Polsce. Poprawka: `firm_region` w `config.yaml`.

**Jakie dane wyciekły.** Gdy tytuł i opis incydentu o tym nie mówią, radar raz otwiera artykuł, czyta jego początek
(do 2500 znaków) i pyta model o rodzaje danych (`radar/article.py`, `articles` w `config.yaml`). Zasady:
- tylko https i tylko serwisy z listy `articles.domains`, sprawdzane też po każdym przekierowaniu,
- `robots.txt` i zastrzeżenia „bez AI” (`Content-Signal: ai-input=no`, `noai`, `tdm-reservation`) są respektowane,
- zapisywany jest wyłącznie wynik (`extra.lead.data`, np. `["pesel", "adres"]`), nigdy tekst artykułu,
- liczą się tylko rodzaje z zamkniętej listy, wymienione w tekście; zdania „nie objęło haseł” i „zmień hasło” się nie liczą,
- linków z Google News radar nie otwiera (prowadzą przez nieudokumentowane API); taki wpis dostaje wynik artykułu o tym samym tytule.

**Zaległe wpisy.** Po zmianie wersji oceny (`VERSION` w `radar/ai.py`) wszystkie newsy ze strony i z archiwum
przechodzą przez model raz, po `ai.recheck_per_run` na przebieg, żeby nie wyczerpać dziennego limitu.
Do tego czasu obowiązuje poprzednia ocena. Postęp jest w logu: `AI: zaległe wpisy — zostało N z M`.

**Ten sam artykuł z dwóch źródeł** (serwis i Google News, identyczny tytuł, do 3 dni różnicy) jest oceniany raz,
na podstawie wersji z dłuższym opisem, a drugi wpis dostaje tę samą ocenę.

**Pomiar trafności.** `tests/ocena/wpisy.json` to prawdziwe wpisy z ręcznie ustaloną poprawną odpowiedzią.
Po zmianie promptu albo modelu uruchom **Actions → ocena AI → Run workflow** (można podać inny model)
albo lokalnie `python -m radar.evaluate`. Wynik: „nowe widoczne” (najważniejsze: ile nowych spraw zostało na wierzchu),
„powtórki zwinięte”, zgodność typu, firmy i danych oraz lista pomyłek. Mierzone jest samo AI, bez reguł.
Jeden pomiar zużywa zwykle ok. 1000–1500 neuronów (szacunek, poza dziennym bezpiecznikiem radaru), niczego nie zapisuje i nie zmienia strony. Gdy radar pomyli się na stronie,
dopisz ten wpis do wzorca.

**Dwa wzory pytania.** Radar działa na wzorze 2 (`radar/form.py`): AI wypełnia formularz (zdarzenie, kto, sprawa, dane, ile osób),
a resztę ustala kod. We wzorze 1 (`radar/prompt.py`) AI samo ocenia, czy to nowy wyciek, czy dalszy ciąg; powrót: `ai.pattern: 1`
w config.yaml. W „ocena AI” wybierz wzór 1, 2 albo oba; oba dostają te same wpisy, a tabela jest w podsumowaniu przebiegu.
`tests/ocena/opisy.json` to dodatek z osobnym wynikiem: nazwa ofiary dopiero w opisie i liczba osób.

**W razie wątpliwości wpis zostaje na liście.** NIE nie ukrywa wpisu, gdy tytuł mówi o ataku i wymienia znaną ofiarę albo coś, co się stało
(„wyciekły dane…”). Starsze oceny (przed wersją 5) mają własne kategorie: „inne”, które mówi wprost o ataku albo kradzieży danych
(np. narada rządu po cyberataku), nie jest ukrywane. „Poradnik” też nie, gdy jego tytuł mówi o ataku i wymienia znaną już ofiarę, pisze o czymś,
co się stało („wyciekły dane…”), albo gdy model sam podał przy nim rodzaj ataku. Pytania („skąd wiedzieć, że sklep został zhakowany?”)
i przeglądy („największe cyberataki w 2026 roku”) nie liczą się jako zdarzenie.

**Dzienny bezpiecznik.** Radar liczy zużyte neurony (`data/ai-usage.json`, dni w UTC) i przerywa pytania po
`ai.daily_neurons` (8000 z darmowych 10 000). Zaległe oceny i porównanie modeli zostawiają z tego jeszcze
`ai.reserve_new` dla nowych wpisów. Po dojściu do limitu wpisy grupują reguły, a AI wraca następnego dnia.

**Porównanie modeli** dzieje się samo: gdy nie ma zaległych ocen i starcza limitu, radar sprawdza po jednym modelu
z `ai.compare` na przebieg, raz na wersję promptu. Wynik (trafność, odpowiedzi w złym formacie, tokeny, neurony i lista
pomyłek) jest w `data/ai-models.json`. Modelu radar sam nie zmienia: wpisz wybrany w `ai.model`. Zmiana modelu
nie uruchamia ponownej oceny starych wpisów. Model, który trzy razy zawiedzie, jest pomijany, ale odmowa z powodu limitu
się nie liczy: radar ponawia pytanie w następnym przebiegu. Porównania nie ma w dzienniku AI (`data/ai-log.json`), jest tylko w logu Actions.

Ustawienia: `ai:` w `config.yaml` (model, limit na przebieg, które kategorie ukrywać).

## Drugi model sprawdza wpisy do ukrycia

Najgorsza pomyłka to ukryty prawdziwy wyciek. Dlatego wpisy, które główny model ocenił jako NIE, dostaje jeszcze drugi model (`ai.second`, domyślnie Gemma 4 26B, około 4 razy tańsza od Llamy).

- Oba mówią NIE: wpis jest ukryty jak dotąd.
- Drugi widzi zdarzenie: wpis zostaje na stronie ze znacznikiem „niepewne”.
- Drugi nie odpowiada albo skończył się dzienny limit neuronów: zostaje ocena pierwszego, a radar działa dalej.

Pusta wartość `second: ""` wyłącza sprawdzanie. Actions → ocena AI z pustym polem „model” mierzy cały ten układ, a z wpisaną nazwą tylko podany model.

## Kontrola przed publikacją

Najwięcej pomyłek jest we wpisach bez nazwy firmy i „niepewnych” (25–27.12: 10 błędów na 18, a wśród osobnych wpisów z nazwą 0 na 7). `ai.judge: true` włącza dla nich jeszcze jedno pytanie, do Gemini ([`radar/judge.py`](../radar/judge.py)): czy coś się naprawdę stało i czy to nie znana sprawa. Przy każdej sprawie Gemini widzi też tytuły artykułów. Osobno pyta o znaną firmę po dwóch dniach ciszy: to samo zdarzenie czy nowe.

- Wpis znika tylko dwoma głosami na „nie”: Gemini i główny model, a gdy główny widział zdarzenie, Gemini i `ai.second`.
- Dołączenie do sprawy sprawdza jeszcze kod: obca nazwa, inne miejsce albo inny rodzaj ofiary je blokuje. Zawsze jest „prawdopodobnie”.
- Brak odpowiedzi albo „nie wiem”: wpis zostaje na stronie jako „niepewne”.
- Bez `GEMINI_API_KEY` albo z `judge: false` nic się nie zmienia. Zapytań jest kilka dziennie, w limicie `ai.fallback.max_requests_per_run`.

Wpis, przy którym choć jeden z trzech modeli nie widział zdarzenia, zostaje ze znacznikiem „niepewne”.

Wpis bez nazwy, który został osobno, Gemini sprawdza jeszcze raz (ostatni) po 6 godzinach, jeśli podobna sprawa dostała nowsze artykuły. Pyta też o firmę, o której ostatnio pisano ponad dwa tygodnie temu: do dawnej sprawy wpis trafia tylko wtedy, gdy Gemini wskaże dokładnie ją. Wpis, w którym główny model nie widzi zdarzenia, a drugi widzi, stoi w zwiniętym wierszu na końcu dnia.

**Po zmianie pytania albo modelu** zmierz ponownie: Actions → ocena AI → Run workflow → wzór „kontrola”. „Ukryte prawdziwe zdarzenia” ma być 0, a „błędy po” mniej niż „błędy przed”. W logu jest lista wszystkich wpisów z 27.12.

## Pamięć podobnych spraw

Model AI nie pamięta poprzednich pytań. `ai.memory: true` włącza pamięć po stronie radaru ([`radar/memory.py`](../radar/memory.py)): przed pytaniem o nowy wpis radar sam znajduje to, co podobne, i dokłada do pytania. **Domyślnie jest wyłączona**, dopóki pomiar nie pokaże, że pomaga.

1. Darmowy model `@cf/baai/bge-m3` na tym samym koncie Cloudflare zamienia tytuł i opis na „odcisk znaczenia”: 1024 liczby, podobne dla tekstów o podobnym sensie.
2. Zwykły kod porównuje odcisk nowego wpisu z zapisanymi. AI nie bierze w tym udziału.
3. Do pytania trafiają sprawy z ostatnich 14 dni bliskie znaczeniem (w „Podobne”, na zmianę ze znalezionymi po słowach, razem najwyżej 3) i do 3 podobnych wpisów z ręczną oceną:

```
W1 | 30.12 16:42 | Google News
T: Wyciek danych z firmy pożyczkowej. Numery PESEL, dowodów i kont
Podobne: S1, S4
Wcześniej: „Wyciek danych w Vienna Life. Ujawniono numery PESEL” = ZDARZENIE
```

- **Ręczne oceny i reguły działają jak dotąd**, przed AI. Poprawka dopisana do `radar/ratings.json` od następnego przebiegu jest też podpowiedzią przy podobnych wpisach.
- **To tylko podpowiedź.** Odpowiedź sprawdza ten sam kod co bez pamięci: wpis bez nazwy firmy dostaje „prawdopodobnie”, a z obcą nazwą w tytule zostaje osobno.
- **Drugi model (`ai.second`) nie widzi „Wcześniej”**, więc mylący przykład sam nie ukryje prawdziwego wycieku. Kontrola przez Gemini (`ai.judge`) działa bez pamięci.
- **Awaria albo limit:** radar pyta AI dokładnie tak jak bez pamięci. Odciski uzupełnią się w następnym przebiegu.
- **Plik:** `data/ai-memory.json`, ok. 1,4 KB na wpis, razem ok. 1,2 MB: newsy z ostatnich 16 dni i ręcznie ocenione. Są w nim liczby i id, bez tytułów. Można go usunąć, powstanie od nowa.
- **Koszt** (szacunek): odciski ok. 70 neuronów raz na start i kilka dziennie, a dłuższe pytania do ok. 100–200 dziennie.

**Jak sprawdzić, czy pomaga:** Actions → ocena AI → Run workflow → wzór „pamiec”. Test (`radar/memory_check.py`) zadaje te same pytania bez pamięci i z nią: 90 wpisów z wzorca i 111 trudnych, bez nazwy ofiary w tytule, z 25–30.12.2026. Mierzonym wpisom nie pokazuje ręcznych ocen tej samej sprawy ani wpisów z 3 dni wokół nich, bo to byłaby gotowa odpowiedź. W podsumowaniu przebiegu jest tabela i wniosek:

- „Lepiej z pamięcią”: co najmniej 4 poprawne wpisy więcej i żadne prawdziwe zdarzenie więcej nie zniknęło. Wtedy ustaw `memory: true`.
- „Bez wyraźnej różnicy” albo „Nie włączać”: zostaw `false`.

Test zużywa ok. 5000 neuronów (szacunek) z dziennych 10 000, dlatego uruchom go rano. Gdy radar zużył już za dużo, test sam nie ruszy. Niczego nie zapisuje i niczego nie włącza. Radar nie wlicza tego zużycia do swojego bezpiecznika; gdyby Cloudflare potem odmówił, odpowiada zapas (Gemini).

## Łączenie bez pytania AI

Wpis bez nazwy ofiary trafia do znanej sprawy, gdy w ciągu 3 dni łączy je urząd tego samego miasta, dwie wspólne cechy (miejsce, liczba, nazwa usługi), opis tej samej ofiary („parafie”, „szpital w Siedlcach”), ten sam artykuł w serwisie i w Google News (ta sama redakcja i minuta), marka z tytułu („właściciel Przelewy24”, „co z klientami Przelewy24?”), branża ze skrótem („gigant płatności” i CVV), charakterystyczne słowo nazwy („Murowaniec”) albo rzadki zwrot z tytułu, który nie padł w żadnej innej sprawie. Zawsze ze znacznikiem „prawdopodobnie ta sprawa”. Po każdym pobraniu radar sprawdza tak też wcześniejsze wpisy bez nazwy (`ai.rejoin`), bo nazwa często pojawia się dopiero w kolejnych artykułach. Przenosi też sprawę założoną na markę, gdy ofiarą był jej właściciel; „Cyberatak na Przelewy24” zostaje osobno. Ocen z `radar/ratings.json` nie zmienia.

Tak samo łączą się: „polski instytut” z jedyną bieżącą sprawą instytutu, właściciel marki, od którego zaczyna się opis artykułu o „właścicielu X”, kara o tej samej kwocie oraz opis z co najmniej pięcioma wspólnymi niecodziennymi słowami i tym samym miejscem.

Tego nie da się ustalić automatycznie: tytuł typu „Popularna sieć handlowa ostrzega klientów”, bez opisu i bez charakterystycznego szczegółu. Taki wpis stoi osobno, z napisem „nazwa firmy: nie podano”.

## Trwające oszustwa

Osobne pytanie (`radar/scams.py`) dla podstrony `oszustwa.html`, zadawane po ocenie wycieków i z zostawieniem im rezerwy `ai.reserve_new`. AI odpowiada kodami z zamkniętych list: czy oszustwo trwa i dotyczy ludzi w Polsce, pod kogo podszywają się oszuści, jaką drogą, czym wabią, co wyłudzają i czy to oszustwo już znane.

- Nazwa, droga, przynęta i łup liczą się tylko wtedy, gdy potwierdzają je słowa z artykułu. Krótki opis w wierszu może mieć wyłącznie słowa z artykułu, bez adresów i numerów. Inaczej wchodzi gotowa nazwa z listy.
- „Jak działa” i „Co zrobić” to gotowe zdania z `radar/scam_rules.py`, a nie tekst od AI.
- Jeden wiersz to ta sama nazwa i ta sama droga. Teksty bez podanej drogi dołączają do najbliższego w czasie.
- Tytuł powtórzony w Google News ma jedno pytanie, a oceniony wpis nie jest wysyłany drugi raz.
- Bez odpowiedzi AI widać tylko wpisy, które wprost mówią „podszywają się pod” i podają znaną nazwę. Pytanie wraca w następnym przebiegu.
- Pytania nie zmierzono jeszcze na żywych modelach.

## Zapas: Google Gemini

Gdy Cloudflare nie odpowie (np. wyczerpany przydział, kod `4006`, awaria) albo zadziała dzienny bezpiecznik neuronów,
radar zadaje to samo pytanie modelowi Gemini 3.5 Flash-Lite. Bez sekretu `GEMINI_API_KEY` ta część nie działa i nic się nie zmienia.

1. [Google AI Studio → API keys](https://aistudio.google.com/apikey) → utwórz klucz. Nie podpinaj płatności: wtedy
   po przekroczeniu limitu Google odmawia, zamiast naliczać opłaty.
2. Repo → **Settings → Secrets and variables → Actions → New repository secret**: `GEMINI_API_KEY` = klucz.
   Nie wklejaj go w czat, issue ani do repo.
3. Trafność zmierzysz w **Actions → ocena AI → Run workflow**, model `gemini-3.5-flash-lite`.

- Po odmowie Cloudflare radar nie pyta go już do końca przebiegu. W następnym przebiegu zaczyna znów od Cloudflare.
- Bezpiecznik: `ai.fallback.max_requests_per_run` (15) i `per_minute` (8). Limity darmowego planu Google pokazuje
  w AI Studio; w listopadzie 2026 było to ok. 500 zapytań na dobę (liczba z forum Google, a nie z dokumentacji).
- Gemini dostaje dokładnie to samo co Cloudflare (lista niżej), a jego odpowiedź przechodzi tę samą walidację.
  W darmowym planie Google może używać przesłanych treści do ulepszania swoich produktów; to publiczne nagłówki i początki artykułów.
- Kto odpowiadał, widać w dzienniku wysyłki, w kolumnie „AI”: `Cloudflare → Gemini`.

## Co trafia do AI

Co trafia do AI, a co nie:
- **trafia**: tylko publiczne nagłówki, data i początek opisu (do 300 znaków) newsów z feedów oraz lista znanych
  spraw (nazwa, data, rodzaje danych), czyli to, co jest na stronie; prompt i format: [`radar/prompt.py`](../radar/prompt.py),
- **trafia** też początek publicznego artykułu z serwisu z listy `articles.domains`, gdy wpis nie ma opisu (do 300 znaków)
  albo nie wiadomo, jakie dane wyciekły,
- **trafia**, gdy `ai.memory: true`: te same tytuły i opisy do modelu odcisków na Cloudflare, a do pytania tytuły podobnych wpisów z ręczną oceną,
- **nie trafia**: wpisy z leak site'ów ransomware i Twoje zgłoszenia z `reported/`,
  żadne sekrety ani dane z repo,
- strona mówi o tym wprost: gdy AI cokolwiek oceniło, w nagłówku jest informacja z linkiem do panelu
  „pominięte wpisy”; w `items.json` każdy oceniony wpis ma pole `extra.ai` (typ, sprawa, firma, dane, typ ataku).
- test połączenia z własnym tokenem: `python -m radar.ai` (3 przykładowe wpisy, wynik na ekranie).

## Dziennik AI

`data/ai-log.json`: jedna linia na przebieg, od najnowszego, ostatnie 7 dni, czas polski.

```json
{"data": "2026-12-22 18:23", "cloudflare": 0, "gemini": 1}
```

- `1`: AI dało w tym przebiegu przynajmniej jeden poprawny wynik (część zapytań mogła się nie udać),
- `0`: było pytane i nie dało żadnego,
- `null`: nie było pytane, np. Gemini, gdy Cloudflare działa i kontrola przed publikacją nie miała czego sprawdzać, albo nie było nic do wysłania.

Ta sama tabela jest na GitHubie: Actions → radar → wybrany przebieg → *Summary*. Pod nią, w „Szczegóły tego przebiegu”,
jest wynik każdej paczki z powodem niepowodzenia i lista tytułów (✓ przetworzone, ✗ nieprzetworzone):

| Wynik | Znaczenie |
|---|---|
| przetworzone | zapytanie wyszło i każda pozycja dostała poprawny wynik |
| częściowo | zapytanie wyszło, ale model nie oddał poprawnego wyniku dla części pozycji |
| nieprzetworzone | zapytanie wyszło, a wyniku nie ma: błąd Cloudflare (i zapasu), brak odpowiedzi albo zły format |
| niewysłane | radar nie wysłał zapytania: bezpiecznik neuronów, brak sekretów albo czasu |

„Czeka” to newsy bez aktualnej oceny. Po odrzuconym zapytaniu etap się kończy, więc reszta wpisów nie jest wysyłana.
Wpis z tym samym tytułem co już oceniony dostaje jego ocenę bez pytania AI, więc nie ma go w dzienniku.
Są tu tylko publiczne tytuły, liczby i powody; nigdy token, ID konta ani treść odpowiedzi.

## Gdy AI nie odpowiada

Radar zbiera wpisy dalej, a ocena czeka: gdy AI wróci, zaległe wpisy ocenią się same (najpierw nowe, do 60 na przebieg).
Do tego czasu lista pokazuje je bez oceny, z wyjątkiem oczywistych rzeczy nie na temat (statystyki zgłoszeń do UODO,
przecieki o sprzęcie), które reguła odkłada do panelu „pominięte wpisy”. Strona mówi wtedy, że ocena AI ma przerwę.

Powód jest w logu: Actions → radar → job `run` → „Zbierz źródła” → linia `AI: zapytanie nieudane (HTTP 429, kod …)`.
Kody `4006` i `3036` to wyczerpany dzienny przydział, a `3040` to chwilowy brak mocy po stronie Cloudflare. Gdy panel
Cloudflare pokazuje wolny przydział, a kod to nadal `4006`, licznik po stronie Cloudflare się nie wyzerował.
