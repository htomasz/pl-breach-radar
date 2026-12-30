"""Poradnik „Co zrobić, jak żyć, gdy wyciekło?” i krótkie wskazówki na stronach firm.

Treść jest stała i pisana ręcznie (nic z feedów, nic od AI). Każdą zmianę faktów sprawdź w źródłach
z listy SOURCES i popraw datę CHECKED. Pisz „możesz”, a nie „musisz”, gdy prawo niczego nie nakazuje,
i nie strasz: czyta to ktoś, komu właśnie wyciekły dane.
"""
from __future__ import annotations

from html import escape

from .leak import KINDS

MONTHS = ("stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września",
          "października", "listopada", "grudnia")

CHECKED = "26 grudnia 2026"
PUBLISHED = "2026-12-21"
TITLE = "Co zrobić, jak żyć, gdy wyciekło?"
DESC = ("Wyciekły Twoje dane? Krok po kroku: sprawdź się w rządowym serwisie, zastrzeż PESEL, zmień hasła, włącz 2FA. "
        "Także gdzie zadzwonić po pomoc.")

CHECK_URL = "https://bezpiecznedane.gov.pl/"
PESEL_URL = "https://www.gov.pl/web/gov/zastrzez-swoj-numer-pesel-lub-cofnij-zastrzezenie"
ID_URL = ("https://www.gov.pl/web/gov/"
          "zglos-nieuprawnione-wykorzystanie-swoich-danych-osobowych-kradziez-tozsamosci--uniewaznij-dowod")
CERT_URL = "https://incydent.cert.pl/"
UODO_URL = "https://uodo.gov.pl/pl/138/155"

CERT_GUIDE_URL = "https://cert.pl/posts/2022/01/kompleksowo-o-haslach/"

PASSPORT_URL = "https://eli.gov.pl/api/acts/DU/2022/350/text.html"
LOAN_URL = "https://arslege.pl/weryfikacja-numeru-pesel-konsumenta-w-rejestrze-zastrzezen-numerow-pesel/k592/a147232/"
BANK_PESEL_URL = "https://eli.gov.pl/api/acts/DU/2023/1394/text.html"
OC_LAW_URL = ("https://www.inforlex.pl/dok/tresc,DZU.2025.238.0001176,USTAWA-z-dnia-5-sierpnia-2025-r-o-zmianie-ustawy-"
              "o-ubezpieczeniach-obowiazkowych-Ubezpieczeniowym-Funduszu-Gwarancyjnym-i-Polskim-Biurze.html")
UFG_URL = "https://www.ufg.pl/"
BANK_URL = "https://arslege.pl/ustawa-o-uslugach-platniczych/k751/a56363/"
RF_URL = "https://rf.gov.pl/"
NPP_URL = "https://www.gov.pl/web/nieodplatna-pomoc/npp"

SOURCES = [
    ("Gov.pl: zastrzeż swój numer PESEL", PESEL_URL),
    ("Ustawa o kredycie konsumenckim, art. 9b: pożyczka mimo zastrzeżonego numeru PESEL", LOAN_URL),
    ("Ustawa z 7 lipca 2023 r. (Dz.U. poz. 1394): art. 105d Prawa bankowego, banki i SKOK-i", BANK_PESEL_URL),
    ("Prawo o notariacie, art. 85a: zastrzeżony PESEL u notariusza", "https://arslege.pl/prawo-o-notariacie/k45/a147226/"),
    ("Prawo komunikacji elektronicznej, art. 297: duplikat karty SIM",
     "https://arslege.pl/prawo-komunikacji-elektronicznej/k2200/a152198/"),
    ("Ustawa z 5 sierpnia 2025 r. (Dz.U. poz. 1176): ubezpieczyciel może sprawdzić PESEL przed umową OC", OC_LAW_URL),
    ("Ubezpieczeniowy Fundusz Gwarancyjny: powiadomienia o polisach na Twoje dane",
     "https://pap-mediaroom.pl/biznes-i-finanse/ktos-podszywa-sie-pod-ciebie-i-kupuje-ubezpieczenie-oc-posiadacza-pojazdu-na-twoje"),
    ("Bezprawnik: 11 samochodów ubezpieczonych na zastrzeżony PESEL", "https://bezprawnik.pl/zastrzezenie-pesel-nie-chroni/"),
    ("Gov.pl: kradzież tożsamości, unieważnij dowód", ID_URL),
    ("Ustawa o dokumentach paszportowych, art. 68", PASSPORT_URL),
    ("Ustawa o usługach płatniczych, art. 46: zwrot za cudze transakcje", BANK_URL),
    ("Rzecznik Finansowy: transakcje nieautoryzowane (PDF)",
     "https://rf.gov.pl/wp-content/uploads/2024/04/Transakcje-nieautoryzowane-7_12-2023.pdf"),
    ("NBP: bezpieczne płatności (PDF)",
     "https://nbp.pl/wp-content/uploads/2025/03/Bezpieczne-platnosci-broszura-wersja_MJ-Inter.pdf"),
    ("Kodeks karny, art. 190a: podszywanie się pod inną osobę", "https://arslege.pl/kodeks-karny/k1/a39333/"),
    ("Kodeks postępowania karnego, art. 304b: potwierdzenie zawiadomienia",
     "https://arslege.pl/kodeks-postepowania-karnego/k13/a90637/"),
    ("Komendant Główny Policji: wytyczne nr 3, przyjmowanie zawiadomień (PDF)",
     "https://policja.pl/download/1/451317/WYTYCZNENR3KOMENDANTAGLOWNEGOPOLICJIWSPRAWIEWYKONYWANIANIEKTORYCHCZYNNOSCIDOCHOD.pdf"),
    ("Policja: co zrobić w przypadku kradzieży tożsamości",
     "https://mazowiecka.policja.gov.pl/wwy/aktualnosci/50393,Co-zrobic-w-przypadku-kradziezy-tozsamosci.html"),
    ("UODO: prawo do skargi", UODO_URL),
    ("UODO: infolinia", "https://uodo.gov.pl/pl/138/3863"),
    ("RODO, art. 82: odszkodowanie", "https://gdpr-text.com/pl/read/article-82/"),
    ("Rzecznik Praw Obywatelskich: co zrobić po wycieku",
     "https://bip.brpo.gov.pl/pl/content/wyciek-danych-alab-co-zrobic"),
    ("Ministerstwo Sprawiedliwości: nieodpłatna pomoc prawna", NPP_URL),
    ("Gov.pl: telefon wsparcia 116 123",
     "https://www.gov.pl/web/cyfryzacja/infolinia-116-123--pierwsza-pomoc-psychologiczna-w-zasiegu-telefonu-i-internetu2"),
    ("Rzecznik Praw Pacjenta: infolinia",
     "https://www.gov.pl/web/rpp/pacjencie-pacjentko-nie-daj-sie-oszukac-cyberprzestepcy"),
    ("CERT Polska: kompleksowo o hasłach", CERT_GUIDE_URL),
    ("Gov.pl: jak zgłaszać fałszywe SMS-y",
     "https://www.gov.pl/web/baza-wiedzy/coraz-wiecej-prob-wyludzenia-przez-tzw-falszywe-sms-y-zachowaj-czujnosc"),
    ("Gov.pl: serwis Bezpieczne Dane", "https://www.gov.pl/web/baza-wiedzy/czy-twoje-dane-sa-bezpieczne-sprawdz"),
    ("Rzeczpospolita: jak działa Bezpieczne Dane (2026)",
     "https://www.rp.pl/dane-osobowe/art45070201-wyciek-danych-z-mydr-juz-mozna-sprawdzic-czy-nasz-pesel-jest-wsrod-nich"),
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
     "lub e-dowodem. To bezpłatny rządowy serwis, który pokazuje znane wycieki z Twoim numerem PESEL. "
     "W profilu możesz dodać też adres e-mail.</p>"
     "<p>Brak wyniku nie daje pewności: serwis zna tylko te bazy, które do niego trafiły.</p>"
     "<p>Nie masz takiego logowania? Pomiń ten krok. Możesz zapytać firmę, "
     "<a href=\"#prawa\">które Twoje dane wyciekły</a>.</p>"),
    ("pesel", "Zastrzeż PESEL",
     f"<p>Zrobisz to {_a(PESEL_URL, 'przez internet')}, w aplikacji mObywatel albo w dowolnym urzędzie gminy. "
     "Jest bezpłatne i działa od razu. Do urzędu weź dowód, wniosek wydrukuje urzędnik. "
     "Pomoc telefoniczna: <b>422 535 460</b>.</p>"
     "<p>Od 1 czerwca 2024 r. banki, SKOK-i i firmy pożyczkowe muszą sprawdzić zastrzeżenie, zanim podpiszą umowę kredytu "
     "lub pożyczki. Jeśli podpiszą ją mimo zastrzeżenia, co do zasady nie mogą żądać od Ciebie spłaty ani sprzedać tego długu. "
     "Są wyjątki, np. awaria rejestru i niektóre płatności odroczone. Ta zasada chroni konsumentów, a nie kredyt na firmę.</p>"
     "<p>Przy zastrzeżonym numerze operator nie wyda też duplikatu karty SIM, a notariusz odmówi sprzedaży mieszkania lub działki.</p>"
     "<p><b>Zastrzeżenie nie blokuje wszystkiego.</b> Nie działa wstecz i nie obejmuje np. zakupów w sklepie internetowym. "
     "Ubezpieczyciel może sprawdzić zastrzeżenie, zanim sprzeda OC samochodu, ale nie musi. Ktoś może więc kupić polisę na Twoje dane, "
     f"a wezwanie do zapłaty przyjdzie do Ciebie. Na {_a(UFG_URL, 'ufg.pl')} (Ubezpieczeniowy Fundusz Gwarancyjny) możesz po zalogowaniu bezpłatnie "
     "włączyć powiadomienia SMS lub e-mail o każdej nowej polisie OC i AC na Twoje dane. "
     "<a href=\"#oc\">Co zrobić z obcą polisą</a>.</p>"
     "<p>Mimo tych luk warto zastrzec PESEL: to nadal najlepsza ochrona przed cudzym kredytem na Twoje nazwisko.</p>"
     "<p>Z zastrzeżonym numerem nadal pójdziesz do lekarza, zrealizujesz receptę, zrobisz przelew i wypłacisz "
     "pieniądze z bankomatu. Dużą wypłatę w okienku (ponad trzykrotność minimalnej pensji w ciągu dnia) bank wstrzyma na 12 godzin. Gdy bierzesz kredyt, "
     "cofasz zastrzeżenie, także na wybrany czas.</p>"),
    ("haslo", "Zmień hasło, wszędzie gdzie było takie samo",
     "<p>Zacznij od serwisu, z którego wyciekło, i od skrzynki e-mail. Potem zmień je na każdej stronie, na której "
     "było takie samo lub podobne. Każde konto musi mieć inne hasło.</p>"
     f"<p>Tylu haseł nikt nie zapamięta, dlatego użyj menedżera haseł: sam je wymyśla, zapisuje i wpisuje. Może to być ten wbudowany w przeglądarkę. "
     f"Hasło główne ułóż z całego zdania i zrób kopię zapasową bazy, żeby nie stracić dostępu razem z telefonem. "
     f"{_a(CERT_GUIDE_URL, 'Więcej radzi CERT Polska')}.</p>"
     "<p>Na stronę logowania wejdź przez aplikację albo własną zakładkę. Nie klikaj w link do „zmiany hasła” z wiadomości i nie kopiuj go.</p>"),
    ("2fa", "Włącz logowanie dwuetapowe",
     "<p>W ustawieniach konta szukaj „weryfikacja dwuetapowa” lub „2FA”. Samo hasło przestaje wtedy wystarczać. "
     "Zacznij od poczty, banku i mediów społecznościowych, a potem włącz je wszędzie, gdzie się da.</p>"
     "<p>Nie potrzebujesz smartfona: w wielu serwisach kod przyjdzie SMS-em na zwykły telefon. "
     "Kodu nie podawaj nikomu, także „pracownikowi banku”.</p>"),
    ("oszusci", "Uważaj na wiadomości i telefony",
     "<p>Po wycieku oszuści mogą znać Twoje prawdziwe dane i brzmieć wiarygodnie. Gdy ktoś dzwoni „z banku” albo "
     "„z firmy, z której wyciekło”, możesz się po prostu rozłączyć. Potem zadzwoń na numer z oficjalnej strony, umowy lub karty.</p>"
     f"<p>Podejrzany SMS prześlij w całości na numer <b>8080</b> (w Polsce bezpłatnie). E-mail lub stronę zgłoś na "
     f"{_a(CERT_URL, 'incydent.cert.pl')}.</p>"),
]

# rodzaj danych (radar/leak.py) → co zrobić; pierwsze zdanie trafia też na strony firm
BY_KIND: dict[str, tuple[str, str]] = {
    "pesel": ("Zastrzeż PESEL. To utrudnia wzięcie kredytu lub pożyczki na Twoje nazwisko.",
              f"Bezpłatnie {_a(PESEL_URL, 'na gov.pl')}, w aplikacji mObywatel albo w dowolnym urzędzie gminy. "
              "<a href=\"#krok-pesel\">Co to daje, a czego nie</a>."),
    "dowod": ("Zastrzeż PESEL. Jeśli podejrzewasz, że ktoś używa Twoich danych z dowodu, możesz ten dowód unieważnić.",
              "Zgłosisz to bezpłatnie w dowolnym urzędzie gminy. Weź dowód i coś, co uprawdopodobni sprawę, np. pismo lub e-mail "
              f"od firmy o wycieku. Przez internet potrzebna jest skrzynka e-Doręczeń ({_a(ID_URL, 'instrukcja na gov.pl')}). "
              "Dowód przestaje być ważny od razu, więc zaraz złóż wniosek o nowy. Paszport unieważnisz osobiście w punkcie "
              "paszportowym. Nie da się tego cofnąć, a nowy paszport jest płatny."),
    "zdrowie": ("Możesz zapytać placówkę, jakie dokładnie Twoje dane wyciekły.",
                "Ma co do zasady miesiąc na odpowiedź. Gdy ktoś grozi ujawnieniem wyników lub żąda pieniędzy, "
                "to on łamie prawo, nie Ty. Lepiej nie płacić, bo zapłata nie gwarantuje, że dane znikną. Zachowaj wiadomości "
                "i zgłoś to na policję. O prawa pacjenta zapytasz bezpłatnie Rzecznika Praw Pacjenta: <b>800 190 590</b>."),
    "karta": ("Zastrzeż kartę w aplikacji banku, na jego infolinii albo w oddziale.",
              "Nie pamiętasz numeru banku? Zadzwoń pod <b>828 828 828</b>, to wspólny numer do zastrzegania kart. "
              "Sprawdź historię transakcji. Te, których nie rozpoznajesz, "
              "<a href=\"#uzyte\">zgłoś bankowi jak najszybciej</a>."),
    "haslo": ("Zmień hasło w tym serwisie i wszędzie, gdzie było takie samo.",
              "Nie musisz czekać na wiadomość od firmy. "
              "Potem włącz logowanie dwuetapowe."),
    "hash": ("Zmień hasło w tym serwisie i wszędzie, gdzie było takie samo, choć wyciekł tylko jego hash.",
             "Hash to zakodowana postać hasła: nie widać z niego hasła wprost, ale krótkie i popularne hasła da się odgadnąć. "
             "Potem włącz logowanie dwuetapowe."),
    "konto": ("Obserwuj historię konta i nie ufaj telefonom „z banku”.",
              "Sam numer konta zwykle nie wystarcza, żeby zabrać z niego pieniądze, ale oszust może nim uwiarygodnić rozmowę. "
              "Włącz w banku powiadomienia o każdej operacji."),
    "adres": ("Uważaj na fałszywe dopłaty do paczek i listy z wezwaniem do zapłaty.",
              "Numer konta i kwotę z listu sprawdź u nadawcy, dzwoniąc na numer z jego oficjalnej strony. Prawdziwych pism z sądu lub urzędu nie zostawiaj bez odpowiedzi."),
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


# zasady na zawsze, nie tylko po wycieku: strony firm i początek poradnika
RULES = [
    ("Włącz 2FA. Wszędzie.", "Samo wykradzione hasło nie wystarczy wtedy, żeby wejść na Twoje konto."),
    ("Nigdy nie używaj tego samego hasła dwa razy. Nigdzie.", "Inaczej jeden wyciek otwiera wszystkie Twoje konta."),
    ("Używaj menedżera haseł.", "Wymyśli i zapamięta je za Ciebie. Ty pamiętasz jedno, długie: co najmniej 14 znaków."),
]


def rules(root: str = "", more: bool = True) -> str:
    rows = "".join(f"<li><b>{t}</b> <span>{d}</span></li>" for t, d in RULES)
    link = f'<p><a href="{root}co-zrobic.html#krok-haslo">Jak to zrobić?</a></p>' if more else ""
    return f'<section class="rules"><h2>Trzy zasady bez wyjątków</h2><ol>{rows}</ol>{link}</section>'


def lawyer_note(root: str = "") -> str:
    return (f'<p class="note law">Nie jestem prawnikiem. Tyle wiem na podstawie przepisów i oficjalnych źródeł, stan na {CHECKED}. '
            'To ogólne informacje, a nie porada prawna w Twojej sprawie, której nie znam. '
            'Przed ważną decyzją zapytaj prawnika, bank lub urząd albo skorzystaj z '
            f'<a href="{root}co-zrobic.html#pomoc">nieodpłatnej pomocy prawnej</a>.</p>')


def short_tips(kinds: list[str], root: str = "") -> str:
    """Krótka lista „co zrobić” na stronę firmy. Bez znanych rodzajów danych: kroki dla każdego."""
    note = lawyer_note(root)
    if kinds:
        tips = list(dict.fromkeys(BY_KIND[k][0] for k in kinds if k in BY_KIND))[:5]
        rows = "".join(f"<li>{t}</li>" for t in tips)
    else:
        rows = "".join(f"<li>{t}.</li>" for _, t, _ in STEPS[1:])
    return (f'<ul class="tips"><li>Sprawdź się na {_a(CHECK_URL, "bezpiecznedane.gov.pl")}.</li>{rows}</ul>'
            f'<p><a class="btn" href="{root}co-zrobic.html">Pełny poradnik krok po kroku</a></p>{note}')


def body() -> str:
    steps = "".join(f'<li id="krok-{sid}"><h2>{title}</h2>{text}</li>' for sid, title, text in STEPS)
    kinds = "".join(f'<div class="kind" id="{k}"><h3>{escape(KINDS[k])}</h3><p><b>{BY_KIND[k][0]}</b> {BY_KIND[k][1]}</p></div>'
                    for k in KINDS)
    toc = " ".join(f'<a class="dt" href="#{k}">{escape(name)}</a>' for k, name in KINDS.items())
    src = "".join(f"<li>{_a(u, t)}</li>" for t, u in SOURCES)
    return f"""<div class="prose">
{rules(more=False)}
<h2>Po wycieku, krok po kroku</h2>
<p class="lead">Spokojnie, po kolei. Wyciek to nie Twoja wina i nie znaczy, że ktoś już użył Twoich danych. Te pięć kroków
zmniejsza ryzyko, a zrobienie ich nic nie kosztuje.</p>
<p>Nie musisz robić wszystkiego dziś ani w pojedynkę. Poproś o pomoc kogoś zaufanego, ale haseł i kodów nie dyktuj przez telefon.
<a href="#pomoc">Gdzie zadzwonić lub pójść po pomoc</a>.</p>
{lawyer_note()}
<ol class="steps">{steps}</ol>
<h2 id="rodzaje">Co wyciekło? Wybierz</h2>
<p>{toc}</p>{kinds}
<h2 id="uzyte">Ktoś już użył moich danych</h2>
<ul><li><b>Zniknęły pieniądze albo widzisz obcą transakcję.</b> Od razu zadzwoń do banku, zablokuj kartę i dostęp do konta, zgłoś
transakcję. Bank co do zasady oddaje pieniądze do końca następnego dnia roboczego. Może odmówić, gdy zgłosisz to po 13 miesiącach
albo gdy ma uzasadnione podejrzenie oszustwa ze strony klienta i zawiadomi o tym organy ścigania. Może też potem żądać zwrotu, jeśli wykaże
Ci umyślność lub rażące niedbalstwo. Jeśli przelew wyszedł od Ciebie, bo ktoś Cię oszukał, zwrot nie jest pewny, ale też zgłoś to od razu. Gdy bank odmówi, bezpłatnie doradzi Ci {_a(RF_URL, "Rzecznik Finansowy")}: <b>22 333 73 25</b>.</li>
<li><b>Ktoś wziął kredyt lub podpisał umowę na Twoje dane.</b> Napisz do tej firmy, że to nie Ty, i zgłoś sprawę na policję.
Jeśli PESEL był już wtedy zastrzeżony, napisz o tym.</li>
<li id="oc"><b>Ktoś ubezpieczył samochód na Twoje dane</b> albo dostajesz wezwanie do zapłaty za auto, którego nie masz.
Nie wyrzucaj pisma i odpowiedz w terminie. Zgłoś sprawę na policję i weź potwierdzenie. Wyślij je do ubezpieczyciela
i do {_a(UFG_URL, "Ubezpieczeniowego Funduszu Gwarancyjnego")} z wyjaśnieniem, że to nie Twój samochód i nie Twoja umowa.
Dane kontaktowe weź z ich oficjalnych stron, a nie z pisma, bo ono też może być fałszywe.</li>
<li><b>Na policji.</b> Zgłoszenie powinna przyjąć każda jednostka, nie tylko najbliższa. Podszywanie się pod kogoś, żeby mu zaszkodzić, jest ścigane na wniosek
pokrzywdzonego, więc powiedz, że składasz też wniosek o ściganie. Na Twoją prośbę policja ma obowiązek wydać
potwierdzenie zgłoszenia. Jest bezpłatne.</li>
<li><b>Dowód osobisty.</b> Możesz zgłosić {_a(ID_URL, "nieuprawnione wykorzystanie danych")}. Urząd od razu unieważni dowód, a jeśli
masz co najmniej 18 lat, zastrzeże też PESEL.</li>
<li><b>Przyszło pismo z sądu lub od komornika.</b> Nie odkładaj go, nawet jeśli to nie Twój dług. Czas na odpowiedź jest krótki
i podany w piśmie. Idź z nim od razu po <a href="#pomoc">bezpłatną pomoc prawną</a>.</li>
<li>Zachowaj wiadomości, zrzuty ekranu i pisma. Przydadzą się policji i bankowi.</li></ul>
<h2 id="prawa">Czego możesz żądać od firmy</h2>
<ul><li>Możesz zapytać firmę lub jej inspektora ochrony danych, które Twoje dane wyciekły, i poprosić o ich kopię. Pierwsza kopia
jest bezpłatna. Firma ma miesiąc na odpowiedź, a w trudnych sprawach może go przedłużyć o dwa kolejne, ale musi Cię o tym uprzedzić.</li>
<li>Gdy wyciek oznacza wysokie ryzyko dla ludzi, firma ma obowiązek ich zawiadomić bez zbędnej zwłoki. Brak wiadomości nie daje
jednak pewności, że Twoich danych tam nie było.</li>
<li>Gdy firma nie odpowie w terminie albo odpowiedź Cię nie zadowala, możesz złożyć {_a(UODO_URL, "skargę do Prezesa UODO")}: listem, osobiście
albo przez e-Doręczenia. Zwykły e-mail nie wystarczy.</li>
<li>O odszkodowaniu decyduje sąd, nie UODO. Sam wyciek go nie gwarantuje: trzeba wykazać szkodę, także niemajątkową,
a firma może się bronić, że nie ponosi winy. Przed pozwem porozmawiaj z prawnikiem.</li>
<li>To samo prawo do kopii danych masz wobec Biura Informacji Kredytowej. Zobaczysz w niej, czy ktoś nie wziął kredytu na Twoje dane.
Płatny raport i alerty BIK są dobrowolne.</li></ul>
<h2 id="pomoc">Gdzie po bezpłatną pomoc</h2>
<ul><li><b>Urząd gminy, dowolny:</b> zastrzeżenie numeru PESEL i unieważnienie dowodu bez internetu.</li>
<li><b>Infolinia PESEL, 422 535 460:</b> pomoc w zastrzeżeniu numeru.</li>
<li><b>Infolinia UODO, 606 950 000:</b> pytania o dane osobowe, dni robocze 10:00–14:00.</li>
<li><b>Rzecznik Finansowy, 22 333 73 25:</b> spór z bankiem lub firmą pożyczkową.</li>
<li><b>{_a(NPP_URL, "Nieodpłatna pomoc prawna")}:</b> w każdym powiecie, dla osób, których nie stać na płatną poradę. Wystarczy oświadczenie,
bez zaświadczeń o dochodach. Zapisy telefonicznie lub w starostwie. Możliwa jest też porada przez telefon.</li>
<li><b>Telefon wsparcia dla dorosłych, 116 123:</b> bezpłatnie, całą dobę, gdy sytuacja Cię przytłacza.</li></ul>
<p>Koszt połączenia z numerem bez dopisku „bezpłatnie” zależy od Twojego operatora.</p>
<h2 id="zrodla">Źródła</h2>
<p>Sprawdzone {CHECKED}. Przepisy mogą się zmienić, więc przed ważnym krokiem zajrzyj do źródła. Widzisz błąd? <a href="https://github.com/htomasz/pl-breach-radar/issues/new/choose" target="_blank" rel="noopener noreferrer">Zgłoś go</a>.</p><ul>{src}</ul>
<p class="dim">Ta strona o nic nie pyta, nie ma reklam ani statystyk odwiedzin. Działa na serwerach GitHub, a GitHub zapisuje adresy IP
odwiedzających ze względów bezpieczeństwa.</p>
</div>"""
