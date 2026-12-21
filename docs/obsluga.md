# Obsługa strony

[← README](../README.md)

```text
 j / k        następny / poprzedni            :src sekurak       filtr źródła (Tab uzupełnia)
 o, Enter     otwórz link · rozwiń            :since 24h         okno czasu (h/d/w, all)
 x, Space     zwiń / rozwiń                   :sev 4             minimalna waga S1–S5
 h / l        poziom wyżej / wejdź            :rw · :threads     tylko ransomware · tylko wątki
 gg / G       początek / koniec               :day 2026-12-18    jeden dzień (albo klik w heatmapę)
 /            szukaj (słowa = AND)            :theme amber       green · amber · blue
 :            paleta komend (↑↓ historia)     :check domena.pl   czy domena jest w danych
 r · t        ransomware · motyw              :export csv        csv · json
 ?            pomoc        Esc  wyczyść       :status · :boot    panel źródeł · intro
                                              :new · :forget     tylko nowe · zapomnij
```

- **Nowe od poprzedniego wejścia** — wpisy, które doszły od poprzedniego załadowania strony, mają fioletowy pasek po lewej, wątek dostaje „+N”, a dni z nowymi są rozwinięte; pod paskiem: „od poprzedniego wejścia (5h temu): 7 nowych · pokaż tylko nowe” (`#new=1`, `:new`). Każde załadowanie (też F5) oznacza wszystko jako widziane — przy następnym zostają tylko świeże. W przeglądarce (localStorage) są tylko dwie liczby — wersja danych i czas wejścia; nic nie jest wysyłane, `:forget` je kasuje. Pierwsze wejście i tryb incognito niczego nie zaznaczają.
- **Filtry w URL** — `#q=tauron&src=sekurak&since=7d` otwiera dokładnie ten widok, można podesłać link.
- **Panele** — heatmapa aktywności z 30 dni, top grupy i sektory ransomware w PL, status każdego źródła z linkiem do jego RSS.
- **Feedy RSS per wątek i per źródło** — `feeds/group-orlen.xml`, `feeds/source-sekurak.xml`.
- **Branże i typ ataku** — znaczniki przy wpisach i na zwiniętych wątkach (`TAURON ×24 włamanie #energetyka`); klik filtruje, drugi klik wyłącza. To samo w panelach *sectors* i *attacks*, w palecie (`:sector zdrowie`, `:attack wyciek`) i w URL (`#sector=zdrowie&attack=wyciek`). Branżę firmy określa AI z zamkniętej listy, raz na firmę ([`data/firms.json`](../data/firms.json)); gdy firma jest nieznana, decydują słowa kluczowe (`radar/sector.py`, zmiany w `config.yaml → sectors`). Pomyłkę poprawisz w `config.yaml → firm_sectors` — to wygrywa ze wszystkim.
- **Archiwum** — [`archive.html`](https://htomasz.github.io/pl-breach-radar/archive.html): wszystkie zebrane wpisy w drzewie rok → miesiąc → dzień; plik miesiąca pobiera się dopiero po rozwinięciu. Wyszukiwarka przeszukuje całość (słowa, domena, data `2026-12-05`).
- **Tydzień w wyciekach** — [`weekly.html`](https://htomasz.github.io/pl-breach-radar/weekly.html) i RSS [`weekly.xml`](https://htomasz.github.io/pl-breach-radar/weekly.xml): jeden wpis na zamknięty tydzień (pn–nd) z największymi sprawami, ransomware i sektorami.
- **Alarm o padniętym źródle** — gdy źródło nie odpowiada 6 przebiegów z rzędu (ok. 6 h), workflow otwiera issue „[radar] Źródło nie działa: id” z ostatnim błędem; gdy wróci, issue zamyka się samo. Próg: `--fails` w `.github/workflows/radar.yml`.
