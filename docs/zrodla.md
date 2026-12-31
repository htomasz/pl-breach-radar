# Źródła

[← README](../README.md)

Aktualna lista z adresami i filtrami jest zawsze w [`config.yaml`](../config.yaml) (`sources:`).

| | Źródło | Typ | Filtr |
|:-:|---|---|---|
| 🇵🇱 | Zaufana Trzecia Strona | RSS | słowa w tytule i opisie (`filter_on: all`) |
| 🇵🇱 | Niebezpiecznik | RSS | słowa w tytule |
| 🇵🇱 | Sekurak | RSS | słowa w tytule |
| 🇵🇱 | CyberDefence24 | RSS | słowa w tytule |
| 🇵🇱 | [ZabezpieczSie.pl](https://www.zabezpieczsie.pl/cyberataki/) (Kamil Porembiński) | strona HTML | bez „niepotwierdzonych”; sama firma, data, rodzaj ataku i rodzaje danych |
| 🇵🇱 | Kapitan Hack · AVLab | RSS | słowa w tytule |
| ⚖️ | Bezprawnik (RODO, kary UODO) | RSS | słowa w tytule |
| 🇵🇱 | Dziennik Internautów | RSS | słowa w tytule |
| 🛡 | CERT Polska (publikacje) | RSS | incydenty i kampanie, bez komunikatów CVE |
| 🇵🇱 | Telepolis · Spider's Web · Antyweb · CHIP · ITwiz | RSS | słowa w tytule + wykluczenia |
| 🛡 | CERT Orange Polska | RSS | słowa w tytule |
| 🇵🇱 | Android.com.pl · Instalki.pl · Komputer Świat | RSS | wąskie słowa (`keywords_news`) |
| ⚡ | Energetyka24 · WNP.pl · Telko.in | RSS | wąskie słowa (`keywords_news`) — energetyka, przemysł, telekomy |
| 🇵🇱 | Brandsit · Geekweek (Interia) | RSS | słowa w tytule |
| 📰 | Business Insider · money.pl · Rzeczpospolita · Gazeta Prawna · TVN24 · RMF24 · Polsat News | RSS | wąskie słowa (`keywords_news`) |
| 📰 | Interia Biznes · Next Gazeta.pl · MANAGER+ · Fakt · Onet · Newsmax Polska · ITHardware · Zero.pl · XYZ | RSS | wąskie słowa (`keywords_news`) |
| 🇬🇧 | Notes from Poland | RSS | słowa EN (cyberattack, data breach…) → tłumaczone |
| 🌍 | Infosecurity Magazine · The Cyber Express · Hackread · CyberScoop · Graham Cluley · Cybersecurity Dive · Computer Weekly | RSS | tylko o Polsce → tłumaczone |
| 💀 | ransomware.live | API `/v2/countryvictims/PL` | — |
| 🔓 | Have I Been Pwned | API `/v3/breaches` | nowe wycieki, globalnie |
| 🌍 | BleepingComputer · The Record · The Hacker News · SecurityWeek · Help Net Security · Security Affairs · Krebs on Security · Dark Reading · DataBreaches.net | RSS | tylko o Polsce → tłumaczone |
| 🟧 | Hacker News (hnrss) | RSS | ≥100 pkt + słowa EN → tłumaczone |
| 🎣 | Google News (oszustwa): „podszywają się”, „fałszywe SMS”, „fałszywe maile”, phishing | RSS | tylko na podstronę „Trwające oszustwa” (`scams: only`) |
| 📰 | Google News (zapytanie PL) | RSS | słowa w tytule — wydawcy, których radar nie czyta wprost, np. prasa lokalna |
| 📰 | Google News (UODO) | RSS | kary i decyzje UODO za naruszenia danych |
| 💀 | ransomware.live (media) | API `/v2/countrycyberattacks/PL` | ataki opisane w prasie |
| 🎣 | CERT Polska — Lista Ostrzeżeń | TXT | tylko statystyka: liczba domen phishingowych + sparkline |

Cybernews jest w `config.yaml`, ale wyłączone: odrzuca połączenia z GitHub Actions (403).

> [!WARNING]
> Wpisy z **ransomware.live** to *deklaracje grup przestępczych* z ich leak site'ów, a nie potwierdzone incydenty.
> Pojawiają się z opóźnieniem (dni–tygodnie) albo wcale, np. gdy okup zapłacono lub sprawcą jest aktor państwowy.

## Ostrzeżenia przed oszustwami

Każde polskie źródło RSS daje też ostrzeżenia na podstronę `oszustwa.html`, bez dodatkowego pobierania: radar wybiera je z tego samego kanału, zanim zadziałają słowa kluczowe. Wzorce są w `radar/scam_rules.py`. `scams: false` przy źródle je wyłącza, a `scams: only` oznacza źródło tylko do tej podstrony.
