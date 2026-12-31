# Polityka bezpieczeństwa

Wspierana jest tylko najnowsza wersja z gałęzi `main` (to ona działa na stronie).

## Znalazłeś lukę?

1. **Nie zakładaj publicznego issue.**
2. Zgłoś ją prywatnie: **[Security → Report a vulnerability](https://github.com/htomasz/pl-breach-radar/security/advisories/new)**.
   Zgłoszenie widzi tylko opiekun repo.
3. Napisz, czego dotyczy, jak to odtworzyć i jaki może mieć skutek.

Szczególnie interesują nas: XSS przez treść z feedu, ominięcie blokady adresów wewnętrznych (SSRF)
lub `.onion`, wyciek sekretów z GitHub Actions i ominięcie kontroli danych osobowych w `reported/`.

To nie jest miejsce na zgłaszanie wycieków w firmach. Od tego jest [formularz](https://htomasz.github.io/pl-breach-radar/zglos.html).

## Jak chronimy projekt

- Treść z feedów jest traktowana jako wroga: escapowanie w HTML, linki tylko `http(s)`, CSP bez skryptów inline.
  Pilnują tego testy z wrogimi danymi w `tests/` i `tests/js/`.
- Paczki Pythona i narzędzia CI są instalowane z hashami, a akcje GitHub przypięte do pełnego SHA.
- Wrogi wpis nie zatrzyma radaru: znaki sterujące, niemożliwe daty i zepsute linki są czyszczone, a każde źródło ma
  limit czasu, rozmiaru i liczby wpisów (`tests/test_hostile.py`).
- Kod, który czyta obce serwery i ma sekrety, nie ma prawa zapisu do repo. Dane zapisuje osobny job bez sekretów.
- Wpis wyglądający na polecenie dla AI jest oceniany osobno, więc nie wpływa na ocenę innych.
- Radar otwiera artykuły tylko z listy domen w `config.yaml`: https, sprawdzany każdy adres po przekierowaniu i jego IP,
  bez ciasteczek i kluczy, z limitem rozmiaru i czasu. Tekst artykułu nie jest nigdzie zapisywany (`tests/test_article.py`).
- Każdy job w Actions dostaje tylko potrzebne uprawnienia. Kod z PR nie ma dostępu do sekretów.
- Automatyczne skany: CodeQL, Bandit, Ruff, pip-audit, Gitleaks, zizmor, OpenSSF Scorecard.
