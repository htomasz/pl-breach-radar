"""Poradnik „Co zrobić, gdy wyciekły moje dane” i krótkie wskazówki na stronach firm.

Treść jest stała i pisana ręcznie (nic z feedów, nic od AI). Każdą zmianę faktów sprawdź w źródłach
z listy SOURCES i popraw datę CHECKED.
"""
from __future__ import annotations

from html import escape

from .leak import KINDS

MONTHS = ("stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września",
          "października", "listopada", "grudnia")

CHECKED = "21 grudnia 2026"
PUBLISHED = "2026-12-21"
TITLE = "Co zrobić, gdy wyciekły moje dane"
DESC = ("Krok po kroku: sprawdź się na bezpiecznedane.gov.pl, zastrzeż PESEL, zmień hasła, włącz 2FA, "
        "zgłoś fałszywy SMS na 8080. Bez rejestracji i bez podawania danych.")

CHECK_URL = "https://bezpiecznedane.gov.pl/"
PESEL_URL = "https://www.gov.pl/web/gov/zastrzez-swoj-numer-pesel-lub-cofnij-zastrzezenie"
ID_URL = ("https://www.gov.pl/web/gov/"
          "zglos-nieuprawnione-wykorzystanie-swoich-danych-osobowych-kradziez-tozsamosci--uniewaznij-dowod")
CERT_URL = "https://incydent.cert.pl/"
UODO_URL = "https://uodo.gov.pl/pl/138/155"

CERT_GUIDE_URL = "https://cert.pl/posts/2022/01/kompleksowo-o-haslach/"

SOURCES = [
    ("CERT Polska: kompleksowo o hasłach", CERT_GUIDE_URL),
    ("Gov.pl: zastrzeż swój numer PESEL", PESEL_URL),
    ("Gov.pl: kradzież tożsamości, unieważnij dowód", ID_URL),
    ("Gov.pl: jak zgłaszać fałszywe SMS-y",
     "https://www.gov.pl/web/baza-wiedzy/coraz-wiecej-prob-wyludzenia-przez-tzw-falszywe-sms-y-zachowaj-czujnosc"),
    ("Gov.pl: serwis Bezpieczne Dane", "https://www.gov.pl/web/baza-wiedzy/czy-twoje-dane-sa-bezpieczne-sprawdz"),
    ("Rzeczpospolita: jak działa Bezpieczne Dane (2026)",
     "https://www.rp.pl/dane-osobowe/art45070201-wyciek-danych-z-mydr-juz-mozna-sprawdzic-czy-nasz-pesel-jest-wsrod-nich"),
    ("UODO: prawo do skargi", UODO_URL),
    ("Rzecznik Praw Obywatelskich: co zrobić po wycieku",
     "https://bip.brpo.gov.pl/pl/content/wyciek-danych-alab-co-zrobic"),
    ("NBP: bezpieczne płatności (PDF)",
     "https://nbp.pl/wp-content/uploads/2025/03/Bezpieczne-platnosci-broszura-wersja_MJ-Inter.pdf"),
]


def checked_iso() -> str:
    """CHECKED jako RRRR-MM-DD: data zmiany poradnika dla Google i sitemap.xml."""
    day, month, year = CHECKED.split()
    return f"{year}-{MONTHS.index(month) + 1:02d}-{int(day):02d}"


def _a(url: str, text: str) -> str:
    return f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(text)}</a>'


STEPS = [
    ("sprawdz", "Sprawdź, czy jesteś w wycieku",
     f"<p>Zaloguj się na {_a(CHECK_URL, 'bezpiecznedane.gov.pl')} aplikacją mObywatel, przez bank, Profilem Zaufanym "
     "lub e-dowodem. To rządowy serwis, który pokazuje znane wycieki z Twoim numerem PESEL. "
     "W profilu możesz dodać też adres e-mail.</p>"
     "<p>Brak wyniku nie daje pewności: serwis zna tylko te bazy, które do niego trafiły.</p>"),
    ("pesel", "Zastrzeż PESEL",
     f"<p>Zrobisz to {_a(PESEL_URL, 'przez internet')}, w aplikacji mObywatel albo w dowolnym urzędzie gminy. "
     "Jest bezpłatne i działa od razu. Od 1 czerwca 2024 r. banki i inne instytucje finansowe muszą sprawdzić, "
     "czy numer jest zastrzeżony, zanim podpiszą umowę kredytu lub pożyczki.</p>"
     "<p>Z zastrzeżonym numerem nadal pójdziesz do lekarza, zrealizujesz receptę, zrobisz przelew i wypłacisz "
     "pieniądze z bankomatu. Gdy sam bierzesz kredyt, cofasz zastrzeżenie na wybrany czas.</p>"),
    ("haslo", "Zmień hasło, wszędzie gdzie było takie samo",
     "<p>Zacznij od serwisu, z którego wyciekło, i od skrzynki e-mail. Potem zmień je na każdej stronie, na której "
     "było takie samo lub podobne. Każde konto musi mieć inne hasło.</p>"
     f"<p>Tylu haseł nikt nie zapamięta, dlatego użyj menedżera haseł: sam je wymyśla, zapisuje i wpisuje. "
     f"Hasło główne ułóż z całego zdania i zrób kopię zapasową bazy, żeby nie stracić dostępu razem z telefonem. "
     f"{_a(CERT_GUIDE_URL, 'Więcej radzi CERT Polska')}.</p>"
     "<p>Na stronę logowania wejdź samodzielnie. Nie klikaj w link do „zmiany hasła” z wiadomości.</p>"),
    ("2fa", "Włącz logowanie dwuetapowe",
     "<p>W ustawieniach konta szukaj „weryfikacja dwuetapowa” lub „2FA”. Samo hasło przestaje wtedy wystarczać. "
     "Zacznij od poczty, banku i mediów społecznościowych, a potem włącz je wszędzie, gdzie się da. Kodu nie podawaj nikomu, także „pracownikowi banku”.</p>"),
    ("oszusci", "Uważaj na wiadomości i telefony",
     "<p>Po wycieku oszuści znają Twoje prawdziwe dane, więc brzmią wiarygodnie. Gdy ktoś dzwoni „z banku” albo "
     "„z firmy, z której wyciekło”, rozłącz się i zadzwoń na numer z oficjalnej strony.</p>"
     f"<p>Podejrzany SMS prześlij w całości na numer <b>8080</b> (w Polsce bezpłatnie). E-mail lub stronę zgłoś na "
     f"{_a(CERT_URL, 'incydent.cert.pl')}.</p>"),
]

# rodzaj danych (radar/leak.py) → co zrobić; pierwsze zdanie trafia też na strony firm
BY_KIND: dict[str, tuple[str, str]] = {
    "pesel": ("Zastrzeż PESEL. To chroni przed kredytem lub pożyczką na Twoje nazwisko.",
              f"Bezpłatnie {_a(PESEL_URL, 'na gov.pl')}, w aplikacji mObywatel albo w urzędzie gminy."),
    "dowod": ("Zastrzeż PESEL, a gdy ktoś mógł już użyć danych z dowodu, unieważnij dowód.",
              f"Zgłoszenie {_a(ID_URL, 'na gov.pl')} albo w dowolnym urzędzie gminy, bezpłatnie. Przyda się pismo lub e-mail "
              "od firmy o wycieku. Potem trzeba złożyć wniosek o nowy dowód. Jeśli wyciekł paszport, zapytaj "
              "w punkcie paszportowym o jego wymianę."),
    "zdrowie": ("Zapytaj placówkę, jakie dokładnie dane wyciekły, i nie ulegaj szantażowi.",
                "Placówka ma miesiąc na odpowiedź. Gdy ktoś grozi ujawnieniem wyników lub żąda pieniędzy, "
                "nie płać, zachowaj wiadomości i zgłoś to na policję."),
    "karta": ("Zastrzeż kartę w aplikacji banku albo na jego infolinii.",
              "Nie pamiętasz numeru banku? Zadzwoń pod 828 828 828, to wspólny numer do zastrzegania kart. "
              "Sprawdź historię transakcji i zareklamuj w banku te, których nie znasz."),
    "haslo": ("Zmień hasło w tym serwisie i wszędzie, gdzie było takie samo.",
              "Nie czekaj na wiadomość od firmy. "
              "Potem włącz logowanie dwuetapowe."),
    "hash": ("Zmień hasło w tym serwisie i wszędzie, gdzie było takie samo, choć wyciekł tylko jego hash.",
             "Hash to zakodowana postać hasła: nie widać z niego hasła wprost, ale krótkie i popularne hasła da się odgadnąć. "
             "Potem włącz logowanie dwuetapowe."),
    "konto": ("Obserwuj historię konta i nie ufaj telefonom „z banku”.",
              "Sam numer konta nie wystarczy do zalogowania się ani zlecenia przelewu, ale uwiarygodnia oszusta. "
              "Włącz w banku powiadomienia o każdej operacji."),
    "adres": ("Uważaj na fałszywe dopłaty do paczek i listy z wezwaniem do zapłaty.",
              "Numer konta i kwotę z listu sprawdź u nadawcy, dzwoniąc na numer z jego oficjalnej strony."),
    "telefon": ("Spodziewaj się fałszywych SMS-ów i telefonów.",
                "Podejrzany SMS prześlij na 8080. Numer, który się wyświetla, da się podrobić, więc nie jest dowodem, kto dzwoni."),
    "email": ("Uważaj na fałszywe e-maile i zabezpiecz skrzynkę.",
              "Do skrzynki przychodzą linki do zmiany haseł w innych serwisach, dlatego powinna mieć własne hasło i 2FA."),
    "nazwisko": ("To, że ktoś zna Twoje imię i nazwisko, nie znaczy, że jest z banku lub urzędu.",
                 "Takie dane służą do tego, żeby wiadomość wyglądała na prawdziwą."),
    "urodzenie": ("Nie używaj daty urodzenia jako hasła, PIN-u ani odpowiedzi na pytanie pomocnicze.",
                  "Jeśli jej tak używasz, zmień to teraz."),
    "zakupy": ("Uważaj na wiadomości o „problemie z zamówieniem”.",
               "Oszust może podać prawdziwy produkt i datę. Status zamówienia sprawdzaj po zalogowaniu się do sklepu."),
}


# zasady na zawsze, nie tylko po wycieku: strona główna, strony firm i początek poradnika
RULES = [
    ("Włącz 2FA. Wszędzie.", "Samo wykradzione hasło nie wystarczy wtedy, żeby wejść na Twoje konto."),
    ("Nigdy nie używaj tego samego hasła dwa razy. Nigdzie.", "Inaczej jeden wyciek otwiera wszystkie Twoje konta."),
    ("Używaj menedżera haseł.", "Wymyśli i zapamięta je za Ciebie. Ty pamiętasz jedno, długie: co najmniej 14 znaków."),
]


def rules(root: str = "", more: bool = True) -> str:
    rows = "".join(f"<li><b>{t}</b> <span>{d}</span></li>" for t, d in RULES)
    link = f'<p><a href="{root}co-zrobic.html#krok-haslo">Jak to zrobić?</a></p>' if more else ""
    return f'<section class="rules"><h2>Trzy zasady bez wyjątków</h2><ol>{rows}</ol>{link}</section>'


def short_tips(kinds: list[str], root: str = "") -> str:
    """Krótka lista „co zrobić” na stronę firmy. Bez znanych rodzajów danych: kroki dla każdego."""
    if kinds:
        tips = list(dict.fromkeys(BY_KIND[k][0] for k in kinds if k in BY_KIND))[:5]
        rows = "".join(f"<li>{t}</li>" for t in tips)
    else:
        rows = "".join(f'<li>{t}.</li>' for _, t, _ in STEPS[1:])
    return (f'<ul class="tips"><li>Sprawdź się na {_a(CHECK_URL, "bezpiecznedane.gov.pl")}.</li>{rows}</ul>'
            f'<p><a class="btn" href="{root}co-zrobic.html">Pełny poradnik krok po kroku</a></p>')


def body() -> str:
    steps = "".join(f'<li id="krok-{sid}"><h2>{title}</h2>{text}</li>' for sid, title, text in STEPS)
    kinds = "".join(f'<div class="kind" id="{k}"><h3>{escape(KINDS[k])}</h3><p><b>{BY_KIND[k][0]}</b> {BY_KIND[k][1]}</p></div>'
                    for k in KINDS)
    toc = " ".join(f'<a class="dt" href="#{k}">{escape(name)}</a>' for k, name in KINDS.items())
    src = "".join(f"<li>{_a(u, t)}</li>" for t, u in SOURCES)
    return f"""<div class="prose">
{rules(more=False)}
<h2>Po wycieku, krok po kroku</h2>
<p class="lead">Zrób te pięć rzeczy po kolei. Większość zajmuje kilka minut i nic nie kosztuje.</p>
<ol class="steps">{steps}</ol>
<h2 id="rodzaje">Co wyciekło? Wybierz</h2>
<p>{toc}</p>{kinds}
<h2 id="uzyte">Ktoś już użył moich danych</h2>
<ul><li>Gdy znikają pieniądze: od razu zadzwoń do banku i zastrzeż kartę oraz dostęp do konta.</li>
<li>Gdy ktoś wziął kredyt lub podpisał umowę: zgłoś to na policję i napisz do tej firmy, że to nie Ty.</li>
<li>Zgłoś {_a(ID_URL, "nieuprawnione wykorzystanie danych")}. Urząd unieważni dowód, a jeśli masz co najmniej 18 lat, zastrzeże też PESEL.</li>
<li>Zachowaj wiadomości, zrzuty ekranu i pisma. Przydadzą się policji i bankowi.</li></ul>
<h2 id="prawa">Czego możesz żądać od firmy</h2>
<ul><li>Zapytaj inspektora ochrony danych, które Twoje dane wyciekły. Firma ma miesiąc na odpowiedź, a w trudnych sprawach
może ten termin przedłużyć o dwa kolejne.</li>
<li>Gdy nie odpowie, możesz złożyć {_a(UODO_URL, "skargę do Prezesa UODO")}. O odszkodowaniu decyduje sąd, nie UODO.</li></ul>
<h2 id="zrodla">Źródła</h2>
<p>Sprawdzone {CHECKED}. To informacje ogólne, a nie porada prawna.</p><ul>{src}</ul>
<p class="dim">Ta strona o nic nie pyta i niczego o Tobie nie zapisuje.</p>
</div>"""
