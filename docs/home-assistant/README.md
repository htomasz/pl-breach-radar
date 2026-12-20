# PL Breach Radar w Home Assistant

Bez własnej integracji i bez HACS — tylko dwa wbudowane elementy HA:

| Co | Element HA | Po co |
|---|---|---|
| dane | integracja **RESTful** (`rest:`) | co 10 min pobiera [`ha.json`](https://htomasz.github.io/pl-breach-radar/ha.json) (~4 KB) |
| widok | karta **Markdown** (`type: markdown`) | wyświetla 10 ostatnich spraw z linkami |

<img src="card-preview.png" width="420" alt="Podgląd karty">

## Krok 1 — sensor (RESTful)

W `configuration.yaml` włącz pakiety (jeśli jeszcze nie masz):

```yaml
homeassistant:
  packages: !include_dir_named packages
```

Utwórz plik **`/config/packages/breach_radar.yaml`** z taką zawartością (to samo co [`breach_radar.yaml`](breach_radar.yaml)):

```yaml
rest:
  - resource: https://htomasz.github.io/pl-breach-radar/ha.json
    scan_interval: 600          # co 10 min (radar aktualizuje dane co ~30 min)
    timeout: 20
    sensor:
      - name: PL Breach Radar
        unique_id: pl_breach_radar
        icon: mdi:shield-alert
        unit_of_measurement: wpisów/24h
        value_template: "{{ value_json.count_24h | int(0) }}"
        json_attributes:
          - generated
          - max_severity_24h
          - rw_24h
          - rows

# Lista wpisów zmienia się co przebieg — nie ma sensu trzymać jej historii w bazie.
recorder:
  exclude:
    entities:
      - sensor.pl_breach_radar
```

Potem **Narzędzia deweloperskie → YAML → Sprawdź konfigurację** i **Uruchom ponownie**.
Sprawdzenie: **Narzędzia deweloperskie → Stany** → `sensor.pl_breach_radar` powinien mieć liczbę i atrybut `rows`.

> Bez pakietów? Wklej sekcje `rest:` i `recorder:` bezpośrednio do `configuration.yaml`
> (jeśli masz już `recorder:` — dopisz tylko `exclude`).

## Krok 2 — karta (Markdown)

1. Otwórz dashboard → ✏️ **Edytuj** (prawy górny róg).
2. **+ Dodaj kartę** → przewiń na dół → **Ręcznie** (*Manual*).
3. Usuń przykładową treść i wklej (to samo co [`card.yaml`](card.yaml)):

```yaml
type: markdown
title: 🛡️ PL Breach Radar
content: |
  {% set e = 'sensor.pl_breach_radar' %}
  {% set rows = state_attr(e, 'rows') or [] %}
  {% set icon = {5: '🟥', 4: '🟧', 3: '🟨'} %}
  {% if rows %}
  **{{ states(e) }}** wpisów / 24h · najwyższa waga **S{{ state_attr(e, 'max_severity_24h') }}**{% if state_attr(e, 'rw_24h') | int(0) > 0 %} · ransomware **{{ state_attr(e, 'rw_24h') }}**{% endif %}

  {% for r in rows %}
  {% set mins = ((now() - as_datetime(r.published)).total_seconds() / 60) | int %}
  {% set ago = (mins ~ ' min') if mins < 60 else ((mins // 60) ~ ' h') if mins < 1440 else ((mins // 1440) ~ ' d') %}
  {{ '💀' if r.kind == 'ransomware' else '⛓️' if r.kind == 'kev' else '✉️' if r.kind == 'reported' else icon.get(r.severity, '▫️') }} {% if r.group %}**{{ r.group }}** ×{{ r.count }} · {% endif %}{% if r.url %}[{{ r.title }}]({{ r.url }}){% else %}{{ r.title }}{% endif %}
  <br><small>{{ r.source }}{% if r.sources > 1 %} +{{ r.sources - 1 }}{% endif %} · {{ ago }} temu</small>

  {% endfor %}
  <small>[otwórz radar](https://htomasz.github.io/pl-breach-radar/) · dane z {{ as_timestamp(state_attr(e, 'generated')) | timestamp_custom('%H:%M') }}</small>
  {% else %}
  _brak danych — sprawdź sensor {{ e }}_
  {% endif %}
```

4. **Zapisz**.

Wskazówki:
- Karta jest wąska → dobrze wygląda w kolumnie; w widoku *Sections* ustaw jej szerokość na 2 kolumny.
- Chcesz mniej wierszy? W pierwszej pętli zamień `{% for r in rows %}` na `{% for r in rows[:5] %}`.
- Ikony wagi: 🟥 S5 · 🟧 S4 · 🟨 S3 · ▫️ niższe · 💀 ransomware · ⛓️ podatność CISA KEV · ✉️ Twoje zgłoszenie.

## Co dostajesz

`sensor.pl_breach_radar`

| | |
|---|---|
| stan | liczba wpisów z ostatnich 24 h |
| `rows` | 10 wierszy: `title`, `url`, `source`, `kind` (news/ransomware/kev), `severity` 1–5, `group`, `count`, `sources`, `published` |
| `max_severity_24h` · `rw_24h` · `generated` | do automatyzacji i kolorowania |

Przykładowy warunek do automatyzacji (np. powiadomienie przy poważnym incydencie):

```yaml
condition:
  - condition: template
    value_template: "{{ state_attr('sensor.pl_breach_radar', 'max_severity_24h') | int(0) >= 4 }}"
```

## Uwagi

- **Odświeżanie:** HA pyta co 10 min, ale radar na GitHub Pages aktualizuje dane co ~30 min (plus opóźnienia GitHuba).
- **Recorder:** pakiet wyklucza sensor z historii — lista wpisów co przebieg to bezużyteczne MB w bazie.
- **Bezpieczeństwo:** tytuły w `ha.json` mają wyescapowaną składnię Markdown/HTML (np. `![](piksel-śledzący)`), a linki to wyłącznie `https://`.
- **Format jest wersjonowany** (`"version": 1`) — zmiany w radarze nie zepsują karty.
