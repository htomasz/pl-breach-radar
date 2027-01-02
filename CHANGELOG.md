# Lista zmian

Numery wersji według [SemVer](https://semver.org/lang/pl/). Automatyczne commity `data: …` nie są tu wymieniane.

## [Niewydane]

- „Zhakowano rządowy portal na Litwie” (CyberDefence24) trafia do sprawy wycieku z litewskiej Elektronicznej Bramy Rządowej. Wpisy bez nazwy ofiary o rządowych systemach tego samego kraju z tych samych trzech dni to jedna sprawa; inny kraj, „kolejny atak”, sklep albo szpital dalej zostają osobno.
- Wyciek danych klientów Desigual: dwa wpisy „znana marka” z DlaHandlu.pl to ten sam artykuł, więc na stronie zostaje jeden, z nazwą firmy i rodzajami danych (imię i nazwisko, adres, historia zakupów).
- Artykuł, który Google News podało dwa razy pod różnymi tytułami, widać raz: ta sama redakcja, ta sama minuta, tak samo opisana ofiara i te same nazwy i liczby w tytule. Dwa różne artykuły opublikowane naraz zostają osobno. W danych są dalej oba wpisy.
- Rodzaje danych wpisane ręcznie w `radar/ratings.json` widać także wtedy, gdy tytuł i opis o nich milczą (Google News nie podaje opisu).
- Zgłoszenie o ataku na Circle Health Group (szpitale w Wielkiej Brytanii); artykuł Onetu bez nazwy firmy w tytule jest w tej samej sprawie. Wycieku nie potwierdzono, więc wpis ma „włamanie”, bez znacznika „dane medyczne”.
- Ręczna ocena w `radar/ratings.json` może podać rodzaje danych (`dane`); pusta lista znaczy, że wycieku nie potwierdzono.
- Zgłoszenie o Zapier według komunikatu firmy: co wyciekło, od kiedy do kiedy i co wymienić. Artykuły z mediów dołączają do tej samej sprawy.
- Numer artykułu w linku do pomocy firmy (`/hc/en-us/articles/…`) nie jest już brany za numer karty w plikach `reported/`. Numer, który ma sumę kontrolną karty, i każdy inny długi numer dalej są odrzucane.
- Wpis bez godziny w źródle (ZabezpieczSie.pl podaje sam dzień) pokazuje, kiedy znalazł go radar, razem z „ile temu”; mówi o tym podpowiedź po najechaniu. Znaleziony innego dnia, niż podaje źródło, ma przy godzinie datę. Wpisy z pierwszego pobrania listy, przy których tej godziny nie znamy, mają 00:00. Wcześniej miejsce na godzinę było puste.
- Zgłoszenie po 30 dniach przechodzi do archiwum, z całym opisem i linkami. Wcześniej znikało ze strony, a zostawał tylko plik w `reported/`. Poprawka albo usunięcie pliku działa też na wpis w archiwum.
- Wycieki zgłasza się tylko przez formularz i issue. Z instrukcji zniknęły drogi przez pull request i „przez opiekuna repo”; jest za to opis, co się dzieje po wysłaniu. PR, który zmienia `reported/`, automat dalej sprawdza.
- Przegląd dokumentacji: poprawione nieaktualne miejsca (odświeżanie co godzinę w Home Assistant, pytanie do AI według wzoru 2, ile tekstu trafia do AI, lista źródeł, pliki w `radar/`, zrzut strony głównej).
- Strona główna pokazuje od razu wszystko, także zagranicę. Przycisk „tylko Polska” ją chowa, a strona pamięta wybór. „Najważniejsze w ostatnich 7 dniach” dalej dotyczy tylko Polski.
- Zgłoszenie z `reported/` może mieć `region: zagranica`. Wpis o stanie wyjątkowym w stanach USA ma to ustawione, więc znika po kliknięciu „tylko Polska”. Tak samo artykuły, które w tytule mają sam stan USA („Stan wyjątkowy w Wyoming”).
- Zgłoszenie z `reported/` może mieć kilka linków (`links`), widocznych jako lista pod opisem. Pierwszy taki wpis: stan wyjątkowy z powodu cyberataków w pięciu stanach USA.
- „Zhakowano platformę dla dorosłych” (Libertic) to osobna sprawa, a nie dalszy ciąg „Zhakowano platformę dla szkół językowych”. Sam początek tytułu „zhakowano…” albo „zaatakowano…” nie łączy już wpisów o różnych ofiarach.
- Przegląd wpisów osieroconych i pominiętych z 22–30 grudnia: 13 ręcznych ocen. Wpisy bez nazwy trafiają do swoich spraw (Tauron, Vienna Life, IKEA, Lasy Państwowe) albo dostają nazwę ofiary (Agencia Tributaria, Kutxabank, Forgejo).
- Stary artykuł, który Google News podało z opóźnieniem, dołącza do sprawy tej samej firmy (Ryanair). „Hakerzy grożą publikacją kolejnych” to dalszy ciąg tej samej sprawy, a nie nowy wyciek (Deloitte).
- „Łukasz Gibała obwinił państwowe instytucje po cyberataku w Krakowie. NASK i policja reagują” trafia do sprawy krakowskiego urzędu. Nazwisko prezydenta miasta, burmistrza albo wójta znane z artykułów sprawy nie jest już brane za nazwę innej ofiary, a policja, która reaguje albo prowadzi śledztwo, nie jest brana za ofiarę. Nieznane nazwisko, „kolejny atak” i atak na samą policję dalej zostają osobno.

## [1.3.0] – 2026-12-30

- Mapa i wykres ataków: zwinięty pasek pod polem „Sprawdź firmę”. Po rozwinięciu widać mapę świata albo Europy z liczbą spraw w każdym kraju i ikonką najczęstszej branży, a nad nią wykres nowych spraw dzień po dniu. „Linia czasu” włącza suwak i odtwarzanie, a wybór branży zmienia mapę i wykres.
- Na wykresie każda sprawa liczy się raz, w dniu najstarszego wpisu: Tauron opisywany przez trzy dni to jeden słupek pierwszego dnia. Sprawa zaczęta wcześniej niż 30 dni temu jest na mapie, ale nie na wykresie. Kary i niepotwierdzone wpisy przestępców się nie liczą.
- Kraj bierze się z tytułu, a gdy tytuł milczy, AI raz podaje kraj siedziby firmy (`data/firms.json`). Czego nie wiadomo, jest policzone osobno. Poprawka ręczna: `firm_country` w `config.yaml`.
- Mapa nie spowalnia strony: skrypt, kontury i dane (`mapa.js`, `mapa-kontury.json`, `mapa.json`) pobierają się dopiero po rozwinięciu, z tego samego serwera co strona. Bez zewnętrznych map i bibliotek.

## [1.2.0] – 2026-12-30

- Nowe źródło: ZabezpieczSie.pl, ręcznie prowadzona lista incydentów w Polsce, także z małych firm. Nie ma RSS, więc radar czyta samą stronę (`type: attacks_page`, `radar/listed.py`): firmę, datę, rodzaj ataku i rodzaje danych, a po opis odsyła do autora. Wpis o znanej sprawie dołącza do niej bez pytania AI (po artykule źródłowym albo po nazwie i dacie). Wiele ofiar jednego ataku, np. parafie, to jeden wpis. Pierwsze pobranie nie zaznacza starych spraw jako nowych i nie wysyła powiadomień. Deklaracje przestępców z tej strony są pomijane. Gdy strona zmieni układ, błąd widać w panelu źródeł, a reszta radaru działa.
- Zamiast zdania „Sprawdź, czyje dane ostatnio wyciekły w Polsce” na górze strony jest przycisk „Wycieki”. „Wycieki” i „Trwające oszustwa” mają w rogu liczbę nowych od poprzedniego wejścia. Po F5 liczba gaśnie, a gdy nic nie doszło, jej nie ma. Nowe oszustwa są też zaznaczone na podstronie.
- Koniec z numerami CVE: źródło CISA KEV (sam katalog luk w programach) jest usunięte, a jego wpisy znikają ze strony, RSS, JSON, CSV i archiwum. Zapisane wcześniej zostają w `data/rejected/`. Suchy komunikat o luce z innego źródła („CVE-… w routerach X”, „Krytyczna podatność w Y”) idzie do pominiętych bez pytania AI. Włamanie albo wyciek przez lukę zostaje na liście.
- Strona główna nie skacze przy otwieraniu: najnowszy dzień jest otwarty od razu, a nie dopiero po uruchomieniu skryptu.
- Liczba na „Wycieki” i linia nad listą liczą sprawy, a nie artykuły, więc zgadzają się z tym, co widać po kliknięciu.
- Przycisk do spraw z zagranicy nazywa się „pokaż też zagranicę”. Na telefonie góra strony jest krótsza.
- „Wyciek danych z firmy pożyczkowej” trafia do sprawy Prometeusz Finanse (Profimo): gdy tytuł podaje samą branżę, a w tych dniach pisze się tak tylko o jednej znanej firmie, radar łączy wpis jako „prawdopodobnie”. Branże atakowane co kilka dni (energetyka, ubezpieczyciele, kurierzy) i „kolejna firma pożyczkowa” zostają osobno.
- Atak na władze stanu USA to jedna sprawa pod nazwą „Władze stanu Wyoming”, a nie osobne wiersze z uciętym tytułem. Radar zna nazwy stanów, więc Missouri nie trafi do sprawy Wyoming. Z dwóch spraw bez nazwy młodsza dołącza do starszej.
- „Trwające oszustwa” po pierwszym przebiegu: pokazują się też fałszywe SMS-y po ataku na Kraków i fałszywi kontrolerzy fotowoltaiki (AI nie podała nazwy, więc radar bierze ją z tytułu), a „Oszuści podszywają się pod PZU” nie znika, gdy AI widziała sam tytuł. Zapisane ostrzeżenia AI oceni jeszcze raz.
- Nagłówek sprawy i wiersz na podstronie oszustw da się zaznaczyć myszką i skopiować. Zaznaczanie nie rozwija ani nie zwija wiersza, zwykłe kliknięcie działa jak dotąd.
- Schemat „jak to działa” w README jest w Mermaid zamiast ASCII i pokazuje też ZabezpieczSie.pl, zgłoszenia i trwające oszustwa.

## [1.1.0] – 2026-12-29

- Nowa podstrona „Trwające oszustwa” (`oszustwa.html`, pomarańczowy przycisk na górze strony głównej): pod jakie firmy i urzędy podszywają się teraz oszuści, jaką drogą, co wyłudzają, co zrobić i kto ostrzega. Ostrzeżenia pochodzą z polskich źródeł radaru i z nowego zapytania Google News. AI odsiewa porady, statystyki, rozbite gangi i sprawy z innych krajów, a teksty kilku redakcji o tym samym oszustwie są w jednym wierszu. Ta sama firma z oszustwem przez e-mail i przez telefon to dwa wiersze. Po 14 dniach bez nowego ostrzeżenia wiersz przechodzi do „wcześniejszych”. Gdy AI nie odpowiada, strona pokazuje to, co wynika wprost z tytułu.
- Nowe zrzuty ekranu w README.
- Komunikat na stronie samej ofiary, podany przez Hacker News, trafia do jej sprawy: „Nieautoryzowana eksfiltracja ze środowiska testowego” z blog.google to sprawa Google. Zawsze „prawdopodobnie”, a strony, na których pisze każdy (GitHub, Medium), się nie liczą. Adresy z opisów Hacker News nie psują już rozpoznawania nazw, więc druga sprawa Google też dołącza do pierwszej.
- W pominiętych, a nie na liście, są też: usługi wyłączone tylko zapobiegawczo (banki w Holandii i Belgii), rozbicie gangu oszustów bez włamania i wycieku (Kijów) oraz „cyberataki na sektor…” bez konkretnej ofiary (Nowa Zelandia). Gdy tekst mówi o włamaniu, wycieku albo ataku na kogoś, wpis zostaje i ocenia go AI.
- „Kraków przywraca kolejne usługi po cyberataku” nie zakłada już drugiej sprawy: „kolejne usługi”, „kolejne szczegóły” czy „strona znów działa” to dalszy ciąg, a nie kolejny atak. Sprawa założona po raz drugi dla tej samej firmy dołącza sama do wcześniejszej. „Kolejny atak”, kradzież pieniędzy i ręczne oceny dalej zostają osobno.
- Strona główna waży trzy razy mniej: trzy najnowsze dni są w niej od razu, a wpisy ze starszych dochodzą przy pierwszym ruchu, szukaniu lub filtrze (`starsze.html`). Pominięte wpisy wczytują się po rozwinięciu panelu (`pominiete.html`). Nadal jest pełne 30 dni.
- Nagłówkiem dla Google i czytników ekranu jest nazwa sprawy, a nie każdy artykuł w środku. Nazwa strony w nagłówku to zwykłe „PL Breach Radar”.
- Poprawki po pomiarze obu AI z 29.12: „Krajowa Izba Rozliczeniowa” od AI pasuje do wpisu, w którym stoi tylko „KIR”; wyciek gazu lub ropy i przegląd największych wycieków roku odpadają bez pytania AI; dokument tożsamości wymieniony obok numeru PESEL nie ginie. Pomiar „kontrola” liczy KFC Japan tak, jak robi to radar.
- Mniej błędnych wpisów i trafniejsze łączenie spraw (przegląd 625 newsów z 15–29.12):
  - dobra odpowiedź AI nie przepada przez zwykłe słowo na początku zdania („Chyba największy cyberatak na Kraków”, „Drugie co do wielkości miasto…”),
  - bez pytania AI łączą się: instytut bez nazwy z jego sprawą, właściciel z marką (Salling Group i Netto), dostawca z klientem (Yotpo i IKEA), kara z nazwą ukaranego po kwocie oraz ten sam opis innymi słowami w tym samym miejscu,
  - osobno zostają: zagraniczna spółka marki (KFC Japan) i „Po Orlenie inny gigant”,
  - samo „Instytut” ani INCIBE nie są już nazwą ofiary,
  - AI widzi przy podobnych sprawach ich ostatnie tytuły, a pytanie wprost mówi, że skutki dawnych wycieków, apele urzędów i analizy przyczyn to nie zdarzenia,
  - Gemini wybiera z 8, a nie 5 podobnych spraw, limit nie obcina wpisów z końca paczki, wpis bez nazwy sprawdza drugi raz, gdy sprawa dostała nowsze artykuły, i rozpoznaje powrót do sprawy sprzed ponad dwóch tygodni,
  - wpis, co do którego modele się nie zgadzają, jest w zwiniętym wierszu „bez nazwy firmy lub niepewne” na końcu dnia. Nic nie znika.
- „+2” przy rodzajach danych pokazuje, co się pod nim kryje: po najechaniu myszą, dotknięciu albo z klawiatury. Każdy rodzaj prowadzi do swojej porady.
- Wpis ze skróconą nazwą firmy trafia do jej sprawy: „Schronisko Murowaniec” to „Schronisko PTTK Murowaniec”. Inne schronisko PTTK, „Hotel Murowaniec” i „kolejny wyciek” po kilku dniach zostają osobno. „Załoga schroniska apeluje” nie jest już brana za nazwę obcej firmy. Zapisane wpisy przechodzą same.
- Wpis z Google News bez nazwy firmy i bez znanej sprawy (sam tytuł) nie stoi już jako osobny nowy wyciek: jest w zwiniętym wierszu „bez nazwy firmy” na końcu swojego dnia, a nie w wyróżnionych wpisach tygodnia. Gdy radar rozpozna firmę albo sprawę, wpis wraca na swoje miejsce. Szukanie i filtry nadal go znajdują.
- Poradnik i przegląd największych ataków, które AI oceniła na „nie”, nie wracają na stronę przez słowa z tytułu („skąd masz wiedzieć, że Twój sklep został zhakowany?”). „Wyciekły dane klientów. Jak sprawdzić, czy moje?” dalej zostaje.
- „Wyciekły kody CVV. Co z klientami Przelewy24?” trafia do sprawy Nexi, gdy jej artykuły mówią, że Nexi jest właścicielem tej marki. Podobnie „gigant płatności”, gdy skrót z tytułu (CVV) i branża pasują tylko do jednej głośnej sprawy. Radar przenosi tak też sprawę założoną wcześniej na markę, razem z jej wpisami. „Cyberatak na Przelewy24” zostaje osobno.
- Kontrola przed publikacją (`ai.judge`, `radar/judge.py`): Gemini sprawdza świeże wpisy bez nazwy firmy i „niepewne”: czy to konkretne zdarzenie i czy nie znana sprawa. Wpis znika dopiero po dwóch głosach na „nie”, a bez odpowiedzi zostaje jako „niepewne”. Actions → ocena AI → „kontrola” mierzy to na 85 newsach z 25–27.12.
- Ten sam artykuł pod innym tytułem w serwisie i w Google News (ta sama redakcja i minuta) trafia do jednej sprawy (Vodafone, Rogers), a „właściciel Przelewy24” do sprawy Nexi, gdy ta marka padła w jej tytułach. Bez pytania AI, zawsze „prawdopodobnie”.
- „Ponad 1500 zgłoszeń wycieku danych” to statystyka, a nie wyciek.
- Nowe zdarzenie znanej firmy nie chowa się pod starą sprawą, gdy po wycieku danych ktoś ukradł jej pieniądze albo kryptowaluty (Coinbase). Kradzież pieniędzy nie jest już opisywana jako wyciek danych.
- Rzadki zwrot z tytułu nie łączy wpisów o różnych miejscach („w Chinach” i Włochy).
- Poradnik mówi, czego nie blokuje zastrzeżenie PESEL: ubezpieczyciel OC może je sprawdzić, ale nie musi. Doszło, jak włączyć powiadomienia UFG o polisach na swoje dane i co zrobić z obcą polisą.
- Tekst o lukach w zastrzeżeniu PESEL („Zastrzegł PESEL, a oszuści i tak…”) nie jest już wyciekiem. „Firma radzi zastrzec PESEL” dalej ocenia AI.
- „W Wigilię”, „w Boże Narodzenie” w tytule to data, a nie obca nazwa, więc taki wpis dołącza do swojej sprawy.
- Wpis bez nazwy ofiary dołącza do sprawy (jako „prawdopodobnie”) także po opisie ofiary: „parafie”, „księża i wierni” to jedna sprawa, „szpital w Siedlcach” to Mazowiecki Szpital Wojewódzki, a „Komunikat z Krakowa. Urząd sprawdza…” to Urząd Miasta Krakowa. W dużych miastach sam „szpital w…” nie wystarcza.
- Radar nie odrzuca już dobrej odpowiedzi AI z powodu nazwy miasta albo zwykłego słowa na początku zdania („Niepokojący komunikat z Krakowa”). Odrzuca za to wskazanie sprawy o ofierze innego rodzaju (sklep, a nie restauracja).
- Wpis bez nazwy, który dołącza do sprawy później, zabiera ze sobą wpisy już do niego dołączone. Gdy pasuje sprawa z nazwą i osobny wpis bez nazwy, wygrywa ta z nazwą.
- Ręczna ocena nie kasuje już liczby osób. Radar rozpoznaje też „860 tys. podróżnych”, mieszkańców, turystów i studentów.
- Wpis bez nazwy ofiary dołącza do znanej sprawy (jako „prawdopodobnie”) także wtedy, gdy łączy je rzadki zwrot z tytułu, który padł tylko w tej sprawie („zapisy rozmów”).
- Radar w każdym przebiegu wraca do wpisów bez nazwy z ostatnich 6 dni i dołącza je do sprawy, gdy szczegóły pojawiły się dopiero w późniejszych artykułach. Bez pytania AI. Ręcznych ocen nie zmienia.
- Drugi model AI (`ai.second`, Gemma) sprawdza wpisy, które pierwszy chce ukryć. Gdy widzi w nich zdarzenie, wpis zostaje na stronie ze znacznikiem „niepewne”.
- Przy wycieku, w którym nikt nie podał nazwy, jest „nazwa firmy: nie podano”.
- Wpis bez nazwy ofiary trafia do znanej sprawy (jako „prawdopodobnie”), gdy w ciągu 3 dni mowa o urzędzie tego samego miasta („krakowski magistrat” = Urząd Miasta Krakowa) albo zgadzają się co najmniej dwie cechy: miejsce, charakterystyczna liczba, nazwa usługi. Samo miasto nie wystarcza. Słownik miejsc: `radar/traits.py`.
- Sprawy o wspólnych cechach są pierwsze w podpowiedziach dla AI.
- Zgłoszenie z `reported/` ma nagłówek z nazwą (pole `domain`, a bez niego początek tytułu przed dwukropkiem) i trafia do jednej sprawy z newsami o tej samej firmie z tych samych dni.
- Radar rozpoznaje nazwy urzędów w odmianie („w Urzędzie Miasta Krakowa”).
- „Trwa sprawdzanie, czy doszło do wycieku” to atak, a nie potwierdzony wyciek.
- Nowa sprawa, która zaczęła się od wpisu z Google News, nie trafia już do „wcześniejszych spraw”, gdy ten sam artykuł przyjdzie też prosto z serwisu.
- 9 nowych źródeł RSS (Interia Biznes, Next Gazeta.pl, MANAGER+, Fakt, Onet, Newsmax Polska, ITHardware, Zero.pl, XYZ). Do tej pory ich teksty przychodziły tylko z Google News, bez opisu.
- Wpis bez nazwy firmy trafia do znanej sprawy, gdy w ciągu 5 dni łączy je ta sama charakterystyczna liczba („1700 restauracji”). Okrągłe liczby i kwoty się nie liczą.
- Nowy wzór pytania do AI (`radar/form.py`): AI tylko przepisuje fakty z tekstu, a o tym, czy to nowa sprawa, decyduje kod. Poprzedni wzór wraca po ustawieniu `ai.pattern: 1`. Actions → ocena AI mierzy wybrany wzór albo oba na tych samych wpisach.
- Przy każdym wycieku w tej samej kolejności: rodzaje danych i ilu osób dotyczą. Czego nie ma w artykułach, to „nie podano”.
- Radar rozpoznaje firmę także pod krótszą lub dłuższą nazwą (ALAB, „ALAB Laboratoria”).
- Statystyki („Liczba cyberataków na systemy AI wzrosła”) nie trafiają już na listę spraw.
- „Ocena AI” nie kończy się już błędem, gdy wszystkie wpisy są ocenione: liczy też te, które przepisały ocenę bliźniaka.
- Nowe zdarzenie, które AI uznało za nieistotne, zostaje na liście, gdy tytuł mówi, że ktoś przejął dane albo że stronę zhakowano. Zły numer sprawy od AI poprawia nazwa znanej firmy w tytule, a karę bez nazwy łączy ze sprawą ta sama kwota.
- Nazwa firmy jako nagłówek także wtedy, gdy o sprawie jest dopiero jeden wpis (Coop, Flexispot).
- AI szuka nazwy firmy w całym opisie i na początku artykułu, a nie tylko w tytule, i dopisuje ją do sprawy, która była bez nazwy (TableOnline).
- Porównanie modeli AI nie traci prób, gdy Cloudflare odmówi z powodu limitu, i rusza od nowa. Dziennik AI pokazuje tylko pytania o artykuły i firmy.
- „Skąd to wiemy?” to trzy krótkie kolumny zamiast bloku tekstu.
- Gładkie tło bez poziomych pasków.
- Formularz „Zgłoś wyciek” (`zglos.html`): guzik na górnym pasku, kilka pól i gotowe zgłoszenie (issue) na GitHubie, bez forka i pull requesta. Po etykiecie „przyjęte” od właściciela repo automat sprawdza treść, dodaje wpis i od razu publikuje stronę. Dane osobowe wychwytuje jeszcze przed wysłaniem.
- Strona dla kogoś, kto nie zna się na IT: zwykłe słowa zamiast żargonu, polski czas, na górze tylko wyszukiwarka firm i ostatnie sprawy, wykresy pod listą, a komendy, skróty klawiszowe i pliki pod „Dla zaawansowanych”. Najnowszy dzień jest od razu rozwinięty.
- Przy dniu jest liczba spraw, a nie wszystkich artykułów z tych spraw.
- Nowe wycieki osobno od dalszego ciągu znanych spraw. W każdym dniu na górze są nowe sprawy, a kolejne artykuły o znanych sprawach i kary są zwinięte pod spodem. „Nowe” oznacza tylko to, co doszło od poprzedniego wejścia, i znika po odświeżeniu strony.
- Wszystkie dotychczasowe newsy ocenione ręcznie (`radar/ratings.json`); AI dostaje tylko nowe, a część z nich rozstrzygają reguły bez pytania AI.
- Nowe prompty, osobno ułożone dla Cloudflare i Gemini: lista znanych spraw, podpowiedzi, krótka odpowiedź w jednej linii na wpis (`radar/prompt.py`).
- Kod sprawdza odpowiedź AI: nowa sprawa z obcą nazwą w tytule nie zniknie pod cudzą. Druga wpadka tej samej firmy to osobny wątek.
- Zapas dla AI: gdy Cloudflare nie odpowie, radar pyta Google Gemini (sekret `GEMINI_API_KEY`; bez niego nic się nie zmienia). Dziennik wysyłki pokazuje, kto odpowiadał.
- Dziennik AI: `data/ai-log.json` mówi jedną linią na przebieg, czy odpowiedziały Cloudflare i Gemini (1, 0 albo null, gdy nie były pytane). Szczegóły i powody w podsumowaniu przebiegu w Actions.
- Ten sam artykuł podany dwa razy (z serwisu i przez Google News) to jeden wpis na stronie, w licznikach, RSS i powiadomieniach. W danych i w archiwum zostają oba. Sprawa z jednym takim artykułem zachowuje wiersz firmy i kanał RSS, z licznikiem ×1.
- Zagraniczne marki z klientami w Polsce (eToro, Nestlé, Rolex, 1Password) nie są chowane pod „pokaż wszystko”.
- Rodzaje danych, które wyciekły, także z początku artykułu (tylko zaufane serwisy, zapisywany jest sam wynik).
- Strona główna pokazuje najpierw sprawy, które mogą dotyczyć ludzi w Polsce; zagranica i luki CISA KEV pod „pokaż wszystko”.
- Ostrzeżenie „brak nowych danych”, gdy radar stoi, i godzina aktualizacji w czasie czytelnika zamiast „LIVE”.
- Puste i od dawna milczące źródła widać w panelu, a po dobie pustego kanału powstaje issue.
- Artykuł o kilku firmach (Orlen i Tauron) jest w wątku każdej z nich, a na górze strony każda ma własny tytuł.
- Tytuły z ransomware.live (media) tłumaczone z dowolnego języka.
- Zrozumiałe napisy zamiast `grep -i`, `--source=all`, `activity`.
- Google i komunikatory: opis, adres kanoniczny i obrazek na każdej stronie, dane strukturalne schema.org, `404.html`, daty w `sitemap.xml`, miejsce na kody Search Console i Bing (`seo` w `config.yaml`).
- Radar z banera jako ikona strony, także na ekranie głównym telefonu.
- Czytelniejsze szare teksty (kontrast WCAG AA we wszystkich motywach), poprawny HTML, szybsze wczytywanie.
- Początek strony dla każdego: wyszukiwarka firm i najważniejsze sprawy z ostatnich 7 dni.
- Poradnik „Co zrobić, jak żyć, gdy wyciekło?” (`co-zrobic.html`).
- Porady sprawdzone z polskimi przepisami i oficjalnymi źródłami, z notką „nie jestem prawnikiem” i listą bezpłatnej pomocy.
- Trzy zasady bez wyjątków (2FA, każde hasło inne, menedżer haseł) na stronach firm i w poradniku.
- Znaczniki rodzajów danych (PESEL, hasło, karta…) przy wpisach, wątkach i firmach, także w `items.json` i `items.csv`.
- Stały adres dla każdej firmy (`firma/<nazwa>.html`), spis firm i `sitemap.xml`.
- Bezpieczeństwo: jeden złośliwy lub zepsuty wpis nie zatrzyma już radaru, klucz API nie idzie za przekierowaniem
  na inny serwer, sekrety są wycinane z komunikatów błędów, a job czytający internet nie ma prawa zapisu do repo.

- AI myli się rzadziej: jaśniejszy prompt z przykładami, UODO i inne urzędy nie są brane za ofiarę, data tylko gdy jest we wpisie,
  nazwy firm rozpoznawane w odmianie (Żabce, Thermomiksa), jedna ocena dla tego samego artykułu z dwóch źródeł.
- Wpisy nie na temat (premiery gier i telefonów, polityka) trafiają do panelu „odfiltrowane”.
- Poprawione branże (ALAB to zdrowie, nie IT) i waga („piloci” to nie LOT, „oszustwo” to nie ZUS).
- Dzienny bezpiecznik zużycia AI (8000 z 10 000 darmowych neuronów, część zarezerwowana dla nowych wpisów).
- Samoczynne porównanie trzech modeli Workers AI, wynik w `data/ai-models.json`.
- Pomiar trafności AI na ręcznie ocenionych wpisach (`python -m radar.evaluate`, Actions → ocena AI).

## [1.0.0] – 2026-12-21

Pierwsze oznaczone wydanie.

### Radar
- Ponad 50 źródeł: polskie serwisy security i media, Google News, ransomware.live, Have I Been Pwned, CISA KEV, CERT Polska.
- Filtr słów kluczowych w tytule i wykluczenia poradników oraz promocji.
- Wpisy o tej samej firmie w jednym rozwijanym wątku, z uwzględnieniem polskiej odmiany.
- Opcjonalna klasyfikacja AI (Cloudflare Workers AI): incydent, poradnik, reklama, firma, branża i typ ataku.
- Tłumaczenie zagranicznych nagłówków, waga S1–S5, powiadomienia przez ntfy, Telegram i webhook.

### Strona
- Obsługa z klawiatury, paleta komend, filtry w adresie, oznaczenie nowych wpisów od poprzedniego wejścia.
- Pełne 30 dni na stronie głównej i trwałe archiwum rok → miesiąc → dzień.
- Podsumowania tygodnia, RSS (także dla wątku i źródła), JSON, CSV i dane dla Home Assistanta.

### Bezpieczeństwo i jakość
- Publikacja dopiero po zielonych testach.
- Akcje GitHub przypięte do SHA, paczki Pythona do hashy, obrazy Dockera do skrótów.
- Testy z wrogimi danymi (XSS, SSRF, `.onion`) oraz skany CodeQL, Bandit, pip-audit, Gitleaks, zizmor i OpenSSF Scorecard.
- Licencja GPL-3.0-or-later.

[1.2.0]: https://github.com/htomasz/pl-breach-radar/releases/tag/v1.2.0
[1.1.0]: https://github.com/htomasz/pl-breach-radar/compare/v1.0.0...01425f6
[1.0.0]: https://github.com/htomasz/pl-breach-radar/releases/tag/v1.0.0
