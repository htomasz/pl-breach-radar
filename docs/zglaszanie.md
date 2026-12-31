# Własne zgłoszenia

[← README](../README.md)

Zgłaszasz jako osoba z zewnątrz? Jedyna droga to [formularz](https://htomasz.github.io/pl-breach-radar/zglos.html) (`radar/report.py`, `radar/static/report.js`); zasady są w [CONTRIBUTING.md](../CONTRIBUTING.md). Poniżej: dodawanie wpisów we własnym repo.

## Zgłoszenia od innych

Formularz tworzy issue. Dopóki nic z nim nie zrobisz, nie trafi na stronę.

1. Przeczytaj treść i sprawdź, czy to prawda (link, komunikat firmy).
2. W porządku: po prawej **Labels** → **przyjęte**. Za pierwszym razem wpisz tę nazwę i wybierz „Create new label”.
3. Automat sprawdzi treść, doda plik do `reported/`, podziękuje i zamknie issue. Radar rusza od razu, więc wpis jest na stronie po kilku minutach.
4. Nie w porządku: zamknij issue. Jeśli są w nim dane osobowe, usuń je całkiem (**Delete issue**), bo po edycji stara treść zostaje w historii.

Etykieta działa tylko z konta właściciela repo. Jeśli autor zmienił treść po wysłaniu, automat ją odrzuci i napisze, co zrobić. Kod: `.github/workflows/zgloszenie.yml` i `radar/intake.py`.

## Własny plik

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
links:                              # opcjonalnie: więcej linków, najwyżej 12, tylko https://
  - {name: "Komunikat firmy", url: "https://…"}
domain: pepper.pl                   # → nagłówek sprawy na stronie i :check pepper.pl
region: zagranica                   # opcjonalnie: znika po kliknięciu „tylko Polska”; bez tego pola: polska
severity:                           # 1–5, puste = automatycznie
```

- Push sam odpala workflow — wpis pojawia się ze źródłem **Zgłoszone**, także w `ha.json` i RSS (tam tytuł zaczyna się od `[zgłoszone]`).
- Gdy media opiszą sprawę, artykuły trafią do **tego samego wątku** (dlatego tytuł od nazwy firmy).
- Po 30 dniach wpis przechodzi ze strony głównej do archiwum, z całym opisem i linkami.
- Edycja pliku = aktualizacja wpisu, usunięcie pliku = usunięcie wpisu, także w archiwum. Pliki z `_` na początku to wzory.
- Z telefonu: GitHub → `reported/` → **Add file → Create new file**.
- Błędny plik (np. zła data) nie blokuje reszty — widać go na czerwono w panelu **źródła**.
- Lokalnie sprawdzisz plik przed pushem: `python -m radar --validate`.
