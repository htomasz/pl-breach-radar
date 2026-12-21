# Część dla każdego

Strona ma odpowiadać na dwa pytania: „czy to dotyczy mnie?” i „co mam zrobić?”. Widok terminalowy jest pod spodem, bez zmian.

| Co | Gdzie | Skąd dane |
|---|---|---|
| Wyszukiwarka firm i sprawy z ostatnich 7 dni | początek `index.html` | `firmy.json`, liczone przy każdym przebiegu |
| Poradnik | `co-zrobic.html` | `radar/guide.py`, tekst pisany ręcznie |
| Strona firmy | `firma/<nazwa>.html` | bieżące wpisy i całe archiwum |
| Spis firm | `firmy.html` | jak wyżej |
| Rodzaje danych (PESEL, hasło…) | przy wpisach, wątkach i firmach | `radar/leak.py` |

## Zasady

- **Prywatność.** Strona nie zbiera niczego o odwiedzających. Szukanie działa w przeglądarce, a pole odrzuca PESEL, telefon i e-mail.
- **Rodzaje danych.** AI wskazuje je z zamkniętej listy, a znacznik powstaje tylko wtedy, gdy ten rodzaj jest wymieniony w tytule lub opisie. Artykuł o kilku firmach nie przypisuje danych żadnej z nich.
- **Deklaracje przestępców.** Firma znana tylko z leak site'u ma ostrzeżenie, nie trafia do „najważniejszych”, a jej strona ma `noindex` i nie ma jej w `sitemap.xml`.
- **Stałe adresy.** Adres firmy powstaje raz i zostaje w `data/companies.json`. Gdy dwie nazwy okażą się jedną firmą, stary adres przekierowuje.

## Poprawki

- Coś nie jest poszkodowaną firmą: dopisz nazwę do `companies.exclude` w `config.yaml`.
- Zła firma lub zły rodzaj danych: popraw `extra.ai` wpisu w `data/items.json` albo `data/archive/`.
- Zmiana faktów w poradniku: sprawdź źródła z listy `SOURCES` i popraw datę `CHECKED` w `radar/guide.py`.

## Google

`sitemap.xml` powstaje, gdy ustawione jest `SITE_URL` (w Actions zawsze). Zgłoś go w
[Google Search Console](https://search.google.com/search-console), inaczej strony firm mogą długo czekać na zindeksowanie.
