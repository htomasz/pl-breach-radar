# Część dla każdego

Strona ma odpowiadać na dwa pytania: „czy to dotyczy mnie?” i „co mam zrobić?”. Skróty klawiszowe, komendy i pliki z danymi są na dole, pod „Dla zaawansowanych”.

| Co | Gdzie | Skąd dane |
|---|---|---|
| Wyszukiwarka firm i sprawy z ostatnich 7 dni | początek `index.html` | `firmy.json`, liczone przy każdym przebiegu |
| Mapa i wykres ataków | zwinięty pasek na `index.html` | `radar/attack_map.py`, `radar/country.py`; sprawy z ostatnich 30 dni |
| Trwające oszustwa | `oszustwa.html` | `radar/scams.py`, ostrzeżenia z polskich źródeł i Google News |
| Poradnik | `co-zrobic.html` | `radar/guide.py`, tekst pisany ręcznie |
| Strona firmy | `firma/<nazwa>.html` | bieżące wpisy i całe archiwum |
| Formularz „Zgłoś wyciek” | `zglos.html` | `radar/report.py`; otwiera na GitHubie gotowe zgłoszenie (issue) |
| Spis firm | `firmy.html` | jak wyżej |
| Rodzaje danych (PESEL, hasło…) | przy wpisach, wątkach i firmach | `radar/leak.py` |

## Zasady

- **Prywatność.** Strona nie zbiera niczego o odwiedzających (adresy IP zapisuje tylko hosting, czyli GitHub Pages). Szukanie działa w przeglądarce, a pole odrzuca PESEL, telefon i e-mail.
- **Rodzaje danych.** AI wskazuje je z zamkniętej listy, a znacznik powstaje tylko wtedy, gdy ten rodzaj jest wymieniony w tytule lub opisie. Artykuł o kilku firmach nie przypisuje danych żadnej z nich.
- **Deklaracje przestępców.** Firma znana tylko z leak site'u ma ostrzeżenie, nie trafia do „najważniejszych”, a jej strona ma `noindex` i nie ma jej w `sitemap.xml`.
- **Stałe adresy.** Adres firmy powstaje raz i zostaje w `data/companies.json`. Gdy dwie nazwy okażą się jedną firmą, stary adres przekierowuje.

## Poprawki

- Coś nie jest poszkodowaną firmą: dopisz nazwę do `companies.exclude` w `config.yaml`.
- Zła firma lub zły rodzaj danych: popraw `extra.ai` wpisu w `data/items.json` albo `data/archive/`.
- Zmiana faktów w poradniku: sprawdź źródła z listy `SOURCES` i popraw datę `CHECKED` w `radar/guide.py`.

## Google

Każda strona ma własny tytuł, opis, adres kanoniczny, obrazek do udostępniania i dane strukturalne (`radar/page.py`).
`sitemap.xml` i adresy kanoniczne powstają, gdy ustawione jest `SITE_URL` (w Actions zawsze).

Żeby Google szybciej znalazło strony firm:

1. W [Google Search Console](https://search.google.com/search-console) dodaj usługę typu „Prefiks adresu URL” z adresem radaru.
2. Wybierz metodę „tag HTML” i wklej samą wartość `content` do `seo.google` w `config.yaml`. Ten kod jest publiczny.
3. Po następnym przebiegu kliknij „Zweryfikuj”, a potem w „Mapy witryn” zgłoś `sitemap.xml`.

**Nie zmieniaj:** strony firm znanych tylko z deklaracji przestępców mają `noindex`, nie mają danych strukturalnych
i nie ma ich w `sitemap.xml`. Narzędzia SEO mogą to wytknąć, ale to celowe.

**Ograniczenia adresu `github.io/pl-breach-radar/`:** `robots.txt` działa tylko w katalogu głównym domeny (repo `htomasz.github.io`),
a Google pokazuje [jedną ikonę na całą domenę](https://developers.google.com/search/docs/appearance/favicon-in-search), czyli tę ze strony głównej `htomasz.github.io`.

**Czego audyty SEO nie zaliczą na github.io:** subdomena zamiast własnej domeny, przekierowanie `www`, mało linków z innych stron.
Dużo linków zewnętrznych jest celowe: każdy wpis prowadzi do źródła.

**Lekka strona główna:** `FULL_DAYS` w `radar/render.py` mówi, ile dni jest od razu w `index.html`.
Reszta jest w `starsze.html` (`noindex`), skąd bierze ją `app.js`.
