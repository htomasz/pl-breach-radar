# Polityka bezpieczeństwa

Wspierana jest tylko najnowsza wersja z gałęzi `main` (to ona działa na stronie).

## Znalazłeś lukę?

1. **Nie zakładaj publicznego issue.**
2. Zgłoś ją prywatnie: **[Security → Report a vulnerability](https://github.com/htomasz/pl-breach-radar/security/advisories/new)**.
   Zgłoszenie widzi tylko opiekun repo.
3. Napisz, czego dotyczy, jak to odtworzyć i jaki może mieć skutek.

Szczególnie interesują nas: XSS przez treść z feedu, ominięcie blokady adresów wewnętrznych (SSRF)
lub `.onion`, wyciek sekretów z GitHub Actions i ominięcie kontroli danych osobowych w `reported/`.

To nie jest miejsce na zgłaszanie wycieków w firmach. Od tego jest [CONTRIBUTING.md](CONTRIBUTING.md).

## Jak chronimy projekt

- Treść z feedów jest traktowana jako wroga: escapowanie w HTML, linki tylko `http(s)`, CSP bez skryptów inline.
  Pilnują tego testy z wrogimi danymi w `tests/` i `tests/js/`.
- Paczki Pythona i narzędzia CI są instalowane z hashami, a akcje GitHub przypięte do pełnego SHA.
- Każdy job w Actions dostaje tylko potrzebne uprawnienia. Kod z PR nie ma dostępu do sekretów.
- Automatyczne skany: CodeQL, Bandit, Ruff, pip-audit, Gitleaks, zizmor, OpenSSF Scorecard.
