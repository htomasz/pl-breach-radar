# Zgłoś incydent

Dostałeś maila „wykryliśmy incydent bezpieczeństwa”, SMS od banku albo widzisz komunikat na stronie
firmy, a media jeszcze o tym nie piszą? Dodaj zgłoszenie — pojawi się na radarze z tagiem **✉ [ZGŁOSZONE]**.

**Najszybciej: [wypełnij formularz](https://htomasz.github.io/pl-breach-radar/zglos.html).** Otworzy na GitHubie gotowe zgłoszenie (issue), zostaje jeden przycisk. Bez forka i bez pull requesta.
Poniższe zasady obowiązują także w formularzu.

## Najpierw: co jest publiczne

Repo jest publiczne. **Zgłoszenie i pull request zawsze pokazują Twoje konto GitHub**, od razu po wysłaniu.
Commit w pull requeście pokazuje też adres e-mail ustawiony w gicie i zostaje w historii na zawsze.

| Chcesz… | Wybierz |
|---|---|
| podpisać się swoim kontem, nie przeszkadza Ci to | **formularz** albo **A — pull request** |
| żeby nikt publicznie nie wiedział, kto zgłosił | **B — przez opiekuna repo** |

Anonimowe jest tylko to, co zrobisz **w treści zgłoszenia** — i to jest obowiązkowe w każdym wariancie.

## Zasady treści (obowiązkowe)

Zgłoszenie opisuje **incydent firmy**, nie Ciebie. Nie wpisuj:

- ❌ swojego imienia, nazwiska, loginu, adresu e-mail, telefonu, numeru klienta/umowy
- ❌ danych innych osób (pracowników firmy, nadawcy maila, „Pani Anny z BOK”)
- ❌ fragmentów maila z powitaniem („Cześć Tomasz…”), nagłówkami (From/To) ani stopką
- ❌ zrzutów ekranu, załączników, linków z tokenami (`?token=`, `?email=`, linki „zmień hasło”)
- ❌ informacji, których nie da się zweryfikować („słyszałem, że…”) — `source` mówi, skąd wiesz

Wpisuj **fakty o incydencie**: kto (firma), kiedy, co wyciekło (**typy** danych: „email”, „hash hasła”,
„PESEL” — nie wartości!), co firma zaleca. Opisz własnymi słowami — nie wklejaj całego maila,
bo jego treść potrafi zawierać ukryte identyfikatory odbiorcy.

Automat sprawdza każdy plik i odrzuci m.in. adresy e-mail, numery telefonów, PESEL, numery kont i kart,
tokeny w linkach, nagłówki maili i powitania z imieniem. To siatka bezpieczeństwa, nie gwarancja —
**przeczytaj swoje zgłoszenie przed wysłaniem.**

## A — pull request

Dla osób, które znają git:

1. **Fork** repo (przycisk *Fork*).
2. Skopiuj wzór `reported/_WZOR.yaml` → `reported/RRRR-MM-DD-nazwa-firmy.yaml` i wypełnij.
   Przykład gotowego zgłoszenia: [`reported/2026-12-18-pepper-pl.yaml`](reported/2026-12-18-pepper-pl.yaml).
3. (zalecane) commituj z adresem **noreply**, żeby nie ujawniać prywatnego e-maila:
   GitHub → *Settings → Emails* → zaznacz *Keep my email addresses private*, potem
   ```bash
   git config user.email "ID+login@users.noreply.github.com"   # adres z tej samej strony
   ```
4. Commit i push do swojego forka:
   ```bash
   git add reported/RRRR-MM-DD-nazwa-firmy.yaml
   git commit -m "report: Nazwa firmy — co się stało"
   git push
   ```
5. Otwórz **Pull request**. Automat sprawdzi plik w ciągu minuty (✔ albo lista problemów).
6. Po akceptacji wpis pojawi się na stronie w ciągu kilku minut.

Z telefonu: w swoim forku *reported/ → Add file → Create new file* → potem *Contribute → Open pull request*.

PR ze zgłoszeniem może zmieniać **wyłącznie** pliki w `reported/` — inaczej automat go odrzuci.

## B — przez opiekuna repo

Wyślij opiekunowi repo prywatnie te same pola co we wzorze (bez Twoich danych). Opiekun sam doda plik
i commit — publicznie widać tylko jego konto. Zgłaszający jest znany wyłącznie opiekunowi.

## Co się dzieje dalej

- Zgłoszenie żyje 30 dni (jak reszta radaru), potem znika ze strony.
- Gdy media opiszą sprawę, artykuły trafią do tego samego wątku — dlatego **tytuł zaczynaj od nazwy firmy**.
- Opiekun może poprawić albo usunąć zgłoszenie, jeśli okaże się nieprawdziwe.
