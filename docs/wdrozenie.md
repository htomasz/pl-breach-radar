# Wdrożenie

[← README](../README.md)

## GitHub Actions + Pages — zalecane, zero infrastruktury

```bash
# 1. Settings → Pages → Source: GitHub Actions
# 2. Settings → Actions → General → Workflow permissions: Read repository contents (joby same proszą o to, czego potrzebują)
# 3. Actions → radar → Run workflow
```
Strona: `https://<login>.github.io/pl-breach-radar/`. Workflow odpala się co godzinę (crontab na Twoim serwerze → `workflow_dispatch`), po każdym pushu i awaryjnie co 3 h z crona GitHuba.

### Publikacja dopiero po testach

Każdy przebieg `radar.yml` zaczyna od testów z `tests.yml`. Gdy któryś padnie, radar nic nie zbiera i nie publikuje,
a strona zostaje w ostatniej dobrej wersji, dopóki testy nie będą zielone. Błędny plik w `reported/` nie zatrzymuje strony.

Zbieranie ma limit 20 minut. Przerwany przebieg nie zapisuje wyników, nadrabia je następny.

### Własny cron (serwer → GitHub Actions)

Cron GitHuba bywa opóźniony o kilkadziesiąt minut albo pomijany, więc przebieg wyzwala serwer:

1. **Token:** GitHub → Settings → Developer settings → *Fine-grained tokens* → dostęp tylko do `pl-breach-radar`, uprawnienie **Actions: Read and write** (nic więcej), z datą wygaśnięcia.
2. **Na serwerze** (token w pliku, a nie w crontabie, bo wtedy widać go w `ps`; wpisywany niewidocznie, więc nie trafia do historii powłoki):
   ```bash
   mkdir -p ~/.config/radar && chmod 700 ~/.config/radar
   read -rsp "Token GitHub: " T; echo
   (umask 077; printf 'Authorization: Bearer %s\n' "$T" > ~/.config/radar/auth); unset T
   ```
3. **`crontab -e`:**
   ```cron
   5 * * * * curl -fsS -m 30 -X POST -H @"$HOME/.config/radar/auth" -H "Accept: application/vnd.github+json" https://api.github.com/repos/htomasz/pl-breach-radar/actions/workflows/radar.yml/dispatches -d '{"ref":"main"}' >> "$HOME/.config/radar/cron.log" 2>&1
   ```
   Sukces = brak wpisu w `cron.log` (API odpowiada 204). Błąd 401/403 = zły albo wygasły token.

Co grozi, gdy ktoś ukradnie ten token: może uruchamiać, przerywać i wyłączać workflowy oraz zatwierdzać przebiegi
z cudzych PR, ale nie zmieni kodu ani strony i nie odczyta sekretów. Usuń go wtedy w *Settings → Developer settings*
i utwórz nowy.

## Docker — homelab, regularny interwał

```bash
cp .env.example .env            # opcjonalnie: powiadomienia / klucze
chmod 600 .env                  # sekrety czyta tylko właściciel
nano .env                       # np. odkomentuj CF_ACCOUNT_ID= i CF_AI_TOKEN= (klasyfikacja AI)
docker compose up -d --build    # http://<host>:8088
docker compose logs -f radar | grep "AI:"   # czy AI działa
```
AI działa tak samo jak w Actions — kontener musi tylko mieć wyjście do `api.cloudflare.com:443` (z zapasem też do `generativelanguage.googleapis.com:443`).
Po zmianie `.env`: `docker compose up -d` (restart wczytuje zmienne).

## LXC (np. Proxmox) bez Dockera — systemd

```bash
apt install -y python3-venv git
useradd -r -m -d /opt/radar radar && cd /opt/radar
sudo -u radar git clone https://github.com/htomasz/pl-breach-radar.git app && cd app
sudo -u radar python3 -m venv .venv && sudo -u radar .venv/bin/pip install --require-hashes -r requirements.lock
install -m 600 -o radar -g radar .env.example /opt/radar/radar.env   # uzupełnij CF_* itd.
sudo -u radar bash -c 'set -a; . /opt/radar/radar.env; set +a; .venv/bin/python -m radar.ai'   # test AI
```

`/etc/systemd/system/pl-breach-radar.service`:
```ini
[Service]
User=radar
WorkingDirectory=/opt/radar/app
EnvironmentFile=/opt/radar/radar.env
ExecStart=/opt/radar/app/.venv/bin/python -m radar --loop 30
Restart=on-failure
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/opt/radar/app/data /opt/radar/app/public
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
```
```bash
systemctl daemon-reload && systemctl enable --now pl-breach-radar
journalctl -u pl-breach-radar -f | grep "AI:"
```
Stronę z `public/` wystaw np. przez Nginx (`nginx.conf` w repo). Sekrety leżą tylko w
`/opt/radar/radar.env` (prawa 600), poza katalogiem repo.

## Lokalnie

```bash
pip install --require-hashes -r requirements.lock
python -m radar                 # jednorazowo
python -m radar --loop 15 -v    # daemon co 15 min
python -m radar --no-notify     # bez powiadomień

# z klasyfikacją AI (token wpisywany niewidocznie, nie trafia do historii powłoki):
read -rsp "CF token: " CF_AI_TOKEN; echo
read -rp "Account ID: " CF_ACCOUNT_ID
export CF_AI_TOKEN CF_ACCOUNT_ID
python -m radar.ai              # test połączenia
python -m radar
```


Klucze i powiadomienia: [konfiguracja.md](konfiguracja.md). Klasyfikacja AI: [klasyfikacja-ai.md](klasyfikacja-ai.md).
