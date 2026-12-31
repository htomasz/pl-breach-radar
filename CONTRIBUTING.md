# Zgłoś incydent

Dostałeś maila „wykryliśmy incydent bezpieczeństwa”, SMS od banku albo widzisz komunikat na stronie
firmy, a na radarze tego nie ma? Zgłoś to:

### [➜ Wypełnij formularz](https://htomasz.github.io/pl-breach-radar/zglos.html)

1. Odpowiedz na kilka pytań. Zajmie to około minuty.
2. Formularz otworzy GitHuba z gotowym zgłoszeniem (issue). Potrzebne jest darmowe konto.
3. Kliknij zielony przycisk **Create** na dole strony. Niczego więcej nie zmieniaj.

Zgłoszenia przyjmujemy tylko w ten sposób, przez issue. Pull requesta nie trzeba.

## Co jest publiczne

Repo jest publiczne. **Zgłoszenie nie jest anonimowe:** od razu po wysłaniu każdy widzi jego treść i Twoją nazwę z GitHuba.
Jeśli nie chcesz, żeby było wiadomo, kto zgłosił, nie wysyłaj zgłoszenia.

Na stronie radaru Twojej nazwy nie ma, jest tylko treść. Dlatego nie może w niej być żadnych danych osobowych.

## Zasady treści (obowiązkowe)

Zgłoszenie opisuje **incydent firmy**, nie Ciebie. Nie wpisuj:

- ❌ swojego imienia, nazwiska, loginu, adresu e-mail, telefonu, numeru klienta/umowy
- ❌ danych innych osób (pracowników firmy, nadawcy maila, „Pani Anny z BOK”)
- ❌ fragmentów maila z powitaniem („Cześć, [imię]…”), nagłówkami (From/To) ani stopką
- ❌ zrzutów ekranu, załączników, linków z tokenami (`?token=`, `?email=`, linki „zmień hasło”)
- ❌ informacji, których nie da się zweryfikować („słyszałem, że…”) — w formularzu wybierasz, skąd wiesz

Wpisuj **fakty o incydencie**: kto (firma), kiedy, co wyciekło (**typy** danych: „email”, „hash hasła”,
„PESEL” — nie wartości!), co firma zaleca. Opisz własnymi słowami — nie wklejaj całego maila,
bo jego treść potrafi zawierać ukryte identyfikatory odbiorcy.

Automat sprawdza każde zgłoszenie i odrzuci m.in. adresy e-mail, numery telefonów, PESEL, numery kont i kart,
tokeny w linkach, nagłówki maili i powitania z imieniem. To siatka bezpieczeństwa, nie gwarancja —
**przeczytaj swoje zgłoszenie przed wysłaniem.**

## Co się dzieje dalej

1. Zgłoszenie czyta człowiek, opiekun radaru. Dopóki go nie przyjmie, nic nie trafia na stronę.
2. Po przyjęciu automat sprawdza treść, dodaje wpis ze źródłem **Zgłoszone**, dziękuje w issue i je zamyka. Wpis jest na stronie po kilku minutach.
3. Gdy automat coś odrzuci, napisze w issue, co jest nie tak.

- **Nie zmieniaj treści po wysłaniu.** Poprawione zgłoszenie automat odrzuca, dopóki opiekun nie przeczyta go jeszcze raz.
- Wpis jest na stronie głównej 30 dni, licząc od daty w zgłoszeniu. Potem na stałe przechodzi do [archiwum](https://htomasz.github.io/pl-breach-radar/archive.html), z całym opisem.
- Issue i plik w `reported/` też zostają w publicznym repo.
- Gdy media opiszą sprawę, artykuły trafią do tego samego wątku.
- Opiekun może poprawić albo usunąć zgłoszenie, jeśli okaże się nieprawdziwe.
- Coś na stronie jest nieprawdziwe? Napisz przez [Błąd](https://github.com/htomasz/pl-breach-radar/issues/new?template=blad.yml).

## Formularz nie działa?

Wymaga JavaScriptu. Bez niego otwórz [puste zgłoszenie](https://github.com/htomasz/pl-breach-radar/issues/new?template=zgloszenie.yml),
wklej poniższy tekst i zmień wartości. Cudzysłowy muszą zostać, a czego nie wiesz, zostaw puste (`""` albo `[]`).

```yaml
title: "Nazwa firmy: wyciek danych klientów"
date: 2026-12-31
source: "e-mail od firmy"
url: ""
summary: "Jedno do trzech zdań własnymi słowami."
data_leaked: ["e-mail", "hash hasła"]
```

`date` to dzień, w którym się o tym dowiedziałeś, najwyżej 30 dni temu.
