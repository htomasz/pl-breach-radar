from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml

from . import compare, country, form, judge, listed, ratings
from .ai import Hide, classify_items, hidden, needs, recheck_items, rejoin
from .archive import Archive
from .article import Reader, domains, openings, read_articles
from .budget import Budget
from .dedup import fresh, unique
from .firms import Firms
from .gemini import Gemini
from .group import assign_groups
from .journal import Journal
from .meta import Stats, Status, safe_error
from .notify import notify
from .render import render_all
from .scams import Scams
from .models import Item, parse_iso
from .sector import sector_names
from .sources import fetch_source, fetch_stat, load_reported, passes_filter, set_excludes
from .store import Store
from .translate import translate_items

log = logging.getLogger("radar")

RETIRED = {"kev"}       # rodzaje wpisów, których radar już nie zbiera (katalog CVE z CISA); zapisane czekają w data/rejected/


def cron_minutes(workflow: Path) -> list[int] | None:
    """Minuty z crona w workflow (np. "17,47 * * * *" → [17, 47]) — jedno źródło prawdy dla licznika."""
    import re
    try:
        text = workflow.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"cron:\s*[\"']([^\"']+)[\"']", text)
    if not m:
        return None
    minute, hour = m.group(1).split()[:2]
    if hour != "*":
        return None  # nietypowy harmonogram — licznik użyje config.yaml
    out = set()
    for part in minute.split(","):
        if part.startswith("*/") and part[2:].isdigit():
            out |= set(range(0, 60, int(part[2:])))
        elif "-" in part and "/" in part:
            rng, step = part.split("/"); a, b = map(int, rng.split("-")); out |= set(range(a, b + 1, int(step)))
        elif part.isdigit():
            out.add(int(part))
        else:
            return None
    return sorted(x for x in out if 0 <= x < 60) or None


def run_once(cfg: dict, state: Path, out: Path, do_notify: bool) -> int:
    session = requests.Session()
    session.headers["User-Agent"] = cfg.get("user_agent", "pl-breach-radar/1.1")
    set_excludes(cfg)
    store = Store(state)
    scams = Scams(state.parent, cfg.get("scams"))        # trwające oszustwa: osobny stan i osobna podstrona
    status = Status(state.parent / "status.json")
    stats = Stats(state.parent / "stats.json")
    first_run = not store.items
    new_total, errors = [], 0
    active, seen_ids = [], set()
    for s in cfg["sources"]:
        if not s.get("enabled", True):
            continue
        if s["id"] in seen_ids:
            log.warning("%-20s zdublowane id w config.yaml — pomijam drugi wpis", s["id"])
            continue
        seen_ids.add(s["id"]); active.append(s)

    now_ts = datetime.now(timezone.utc)
    for src in active:
        if mi := src.get("min_interval_minutes"):
            last = status.data.get(src["id"], {}).get("last_ok")
            if last and (now_ts - parse_iso(last)).total_seconds() < mi * 60:
                log.info("%-20s pomijam (min_interval %d min, ostatnio ok %s)", src["id"], mi, last[11:16])
                continue
        try:
            if src["type"] == "local_reported":
                root = Path(cfg.get("_root", "."))
                every, errs = load_reported(src, {**cfg, "retention_days": 100_000}, root)
                cutoff = now_ts - timedelta(days=cfg.get("retention_days", 30))
                items = [i for i in every if i.published_dt >= cutoff]
                if (root / src.get("path", "reported")).is_dir():       # Docker bez reported/ nie czyści archiwum
                    Archive(state.parent / "archive").mirror(
                        src["id"], [i for i in every if i.published_dt < cutoff], {k: v.first_seen for k, v in store.items.items()})
                new = store.upsert(items)
                ids = {i.id for i in items}
                store.retain(lambda i: i.source != src["id"] or i.id in ids)   # usunięty plik = usunięty wpis
                new_total += new
                if errs:
                    status.fail(src, RuntimeError("; ".join(errs)))
                    log.error("%-20s błędne pliki: %s", src["id"], "; ".join(errs))
                else:
                    status.ok(src, len(items), len(new))
                log.info("%-20s zgłoszeń %3d, nowych %3d", src["id"], len(items), len(new))
                continue
            if src["type"].startswith("stat_"):
                value = fetch_stat(src, cfg, session)
                stats.record(src["id"], value)
                status.ok(src, 0, 0, value)
                log.info("%-20s wartość %d", src["id"], value)
                continue
            items = fetch_source(src, cfg, session)
            new = store.add(items)
            if src["type"] == "attacks_page":
                listed.refresh(store.items, items)
                if not status.data.get(src["id"], {}).get("last_ok"):       # pierwsze pobranie to cała lista z 30 dni, a nie nowości
                    for i in new:
                        i.first_seen = i.published
                    new = []
            new_total += new
            warned = src.pop("_scams", [])
            n_warned = scams.add(warned)
            if src.get("scams") == "only":      # panel źródeł pokazuje to, po co jest to źródło
                status.ok(src, len(warned), n_warned, feed=src.pop("_feed", None))
                log.info("%-20s ostrzeżeń %3d, nowych %3d", src["id"], len(warned), n_warned)
                continue
            status.ok(src, len(items), len(new), feed=src.pop("_feed", None))
            log.info("%-20s pobrano %3d, nowych %3d", src["id"], len(items), len(new))
        except Exception as e:  # jedno padnięte źródło nie blokuje reszty
            errors += 1
            status.fail(src, e)
            log.error("%-20s BŁĄD: %s", src["id"], safe_error(e))
    status.prune({s["id"] for s in active})

    # ponowne przefiltrowanie zapisanych wpisów — zmiana keywords/filter_on działa też wstecz
    srcs = {s["id"]: s for s in cfg["sources"]}
    kw = cfg.get("keywords", [])

    def rejected_now(i: Item) -> bool:
        return i.kind in RETIRED or (i.kind == "news" and i.source in srcs
                                       and not passes_filter(i.extra.get("orig_title", i.title),
                                                             i.extra.get("orig_summary", i.summary), srcs[i.source], kw, i.url))

    # nic nie przepada: ze stanu usuwamy tylko to, co jest już zapisane w data/rejected/ albo data/archive/
    rejected = Archive(state.parent / "rejected")
    archive = Archive(state.parent / "archive")
    back = [i for i in rejected.items() if i.source in srcs and not rejected_now(i)]   # filtr poluzowany
    store.add(back)
    refiltered = store.remove(rejected.add([i for i in store.items.values() if rejected_now(i)]))
    # wycofany rodzaj znika też z archiwum na stronie: najpierw zapis w rejected/, dopiero potem usunięcie z archive/
    if retired := [i for i in archive.items() if i.kind in RETIRED]:
        archive.drop(rejected.add(retired))
    # krótsza retencja dla wybranych źródeł i ogólna retencja → archiwum
    now = datetime.now(timezone.utc)
    max_age = {s["id"]: s["max_age_days"] for s in cfg["sources"] if s.get("max_age_days")}
    old = {i.id: i for i in store.expired(cfg.get("retention_days", 30))}
    old |= {i.id: i for i in store.items.values()
            if i.source in max_age and (now - parse_iso(i.published)).days >= max_age[i.source]}
    archived = store.remove(archive.add(list(old.values())))
    # stare artykuły, które feed wciąż podaje, idą prosto do archiwum — to nie są nowe wpisy
    new_total = [i for i in new_total if i.id in store.items]
    # tłumaczenie wpisów ze źródeł z lang != pl (tylko nieprzetłumaczonych, wynik zostaje w stanie)
    langs = {s["id"]: s.get("lang", "pl") for s in cfg["sources"]}
    translate_items(store.sorted(), langs, session)
    # AI (Cloudflare Workers AI): nowy wyciek, dalszy ciąg znanej sprawy, kara czy nic z tego — tylko nowe wpisy, wynik w stanie
    ai_cfg = dict(cfg.get("ai") or {})
    ai_cfg["_form"] = form if str(ai_cfg.get("pattern", 1)) == "2" else None      # wzór pytania, radar/form.py
    ai_cfg["_budget"] = budget = Budget(state.parent / "ai-usage.json", ai_cfg)
    ai_cfg["_backup"] = backup = Gemini.build(ai_cfg.get("fallback"))     # None bez GEMINI_API_KEY
    ai_cfg["_journal"] = journal = Journal(state.parent / "ai-log.json")
    ai_cfg["_leads"] = openings(cfg.get("articles"), reader := Reader(domains(cfg.get("articles"))))
    archived_news = [i for i in archive.items() if i.kind == "news"]
    archived_news.sort(key=lambda i: i.published_dt, reverse=True)
    if ai_cfg.get("enabled"):       # ręczne oceny (radar/ratings.json) wygrywają z AI, także w archiwum
        archive.add([i for i in ratings.apply(store.sorted() + archived_news) if i.id not in store.items])
        # wpisy z gotowej listy incydentów (type: attacks_page) mają fakty w polach, więc ocenia je kod
        listed.rate(store.sorted(), archived_news)
    # rated: bliźniaki i lista znanych spraw (sprawa może zaczynać się w archiwum)
    classify_items([i for i in store.sorted() if not i.extra.get("ai")], ai_cfg, session,
                   rated=[i for i in store.sorted() + archived_news if i.extra.get("ai")])
    # jednorazowo: wpisy ze starszą oceną, potem archiwum; po przejściu całości nic już tu nie trafia
    checked = recheck_items([i for i in store.sorted() if i.extra.get("ai")] + archived_news, ai_cfg, session)
    archive.add([i for i in checked if i.id not in store.items])
    if ai_cfg.get("enabled"):
        past = [i for i in archived_news if i.extra.get("ai")]
        rejoin(store.sorted(), past)
        listed.rate(store.sorted(), past)       # drugi raz, bo artykuł o tej samej sprawie mógł przyjść właśnie teraz
        try:
            judge.check(store.sorted(), past, ai_cfg, session)
        except Exception as e:      # dodatek: nie może zatrzymać radaru
            log.warning("AI: kontrola przed publikacją przerwana (%s)", type(e).__name__)
    hide = Hide.build(ai_cfg.get("hide", ["poradnik", "reklama"]) if ai_cfg.get("enabled") else [], store.sorted())
    # jakie dane wyciekły: początek artykułu z dozwolonych serwisów; zostaje tylko lista rodzajów, nigdy tekst
    try:
        read_articles(store.sorted(), cfg.get("articles"), ai_cfg, session, hide, reader=reader)
    except Exception as e:          # dodatek — nie może zatrzymać radaru
        log.warning("rodzaje danych z artykułów: %s", type(e).__name__)
    # branża: AI pytane raz o każdą nową firmę, wynik w data/firms.json
    firms = Firms(state.parent / "firms.json", cfg.get("firm_sectors"), cfg.get("firm_region"), cfg.get("firm_country"))
    firms.apply_fixes(store.sorted())
    firms.classify([i for i in store.sorted() + archived_news if not hidden(i, hide)], ai_cfg,
                   sector_names(cfg.get("sectors")), session)
    firms.save()
    cfg["_firms"] = firms
    # kraje firm do mapy: tylko z ostatnich 30 dni, bo mapa nie sięga archiwum
    for step in (lambda: country.ask(firms, [i for i in store.sorted() if not hidden(i, hide)], ai_cfg, session), firms.save,
                 lambda: scams.ask(ai_cfg, session, reader), scams.save):
        try:
            step()
        except Exception as e:      # dodatek: nie może zatrzymać radaru
            log.warning("kraje firm albo trwające oszustwa: %s", type(e).__name__)
    store.save()
    rejected.drop({i.id for i in back})     # dopiero po zapisaniu stanu
    status.save()
    stats.save()
    # strona pokazuje cały stan (retention_days); max_items to tylko bezpiecznik rozmiaru
    state_all = store.sorted()
    recent = state_all[: cfg.get("max_items", 2000)]
    # ten sam artykuł z serwisu i z Google News to na stronie jeden wpis; w stanie zostają oba
    visible = [i for i in recent if not hidden(i, hide)]
    shown = unique(visible)
    filtered = unique([i for i in recent if hidden(i, hide)])
    # wątki liczone razem z powtórkami: sprawa z jednym artykułem podanym dwa razy zachowuje wiersz i kanał RSS
    groups = assign_groups(visible, {**(cfg.get("grouping") or {}), "_keywords": kw}, single=True).only(shown)
    render_all(shown, out, os.getenv("SITE_URL", ""), groups,
               ctx={"status": status.data, "stats": stats.data, "filtered": filtered,
                    "ai_waiting": sum(needs(i) and not i.extra.get("ai") and not i.extra.get("ai_fail") for i in recent) if ai_cfg.get("enabled") else 0,
                    "ai_backup": backup is not None, "severity": cfg.get("severity") or {}, "sources": active,
                    "retention": cfg.get("retention_days", 30), "state": state_all, "hide": hide,
                    "sectors": cfg.get("sectors"), "firms": firms, "cfg": cfg, "archive": archive,
                    "companies_path": state.parent / "companies.json", "scams": scams,
                    "schedule": {**(cfg.get("schedule") or {}),
                                 **({"minutes": mins} if (mins := cron_minutes(
                                     Path(__file__).resolve().parent.parent / ".github/workflows/radar.yml")) else {})}})
    log.info("nowych: %d, do archiwum: %d, odrzuconych filtrem: %d (przywróconych: %d), na stronie: %d z %d "
             "(powtórek: %d), błędów źródeł: %d", len(new_total), archived, refiltered, len(back), len(shown),
             len(state_all), len(visible) - len(shown), errors)

    # przy pierwszym uruchomieniu nie spamujemy całą historią
    if do_notify and not first_run:
        new_total = [i for i in new_total if not hidden(i, hide)]   # bez poradników i reklam
        new_total = fresh(new_total, [i for i in state_all if not hidden(i, hide)])     # i bez powtórek
        new_total.sort(key=lambda i: i.published_dt, reverse=True)
        notify(new_total, session)
    # na końcu, gdy strona jest gotowa: porównanie modeli, tylko bez zaległości i w granicach bezpiecznika
    waiting = sum(needs(i) for i in store.sorted() + archived_news)
    compare.run(ai_cfg, budget, state.parent / "ai-models.json", session, backlog=waiting)
    budget.save()
    if ai_cfg.get("enabled"):
        journal.save(waiting)
    return 1 if errors and errors == len(active) else 0


def main() -> None:
    p = argparse.ArgumentParser(prog="radar", description="PL Breach Radar")
    p.add_argument("-c", "--config", default="config.yaml")
    p.add_argument("--state", default="data/items.json")
    p.add_argument("--out", default="public")
    p.add_argument("--no-notify", action="store_true")
    p.add_argument("--loop", type=int, metavar="MIN", help="uruchamiaj co MIN minut (tryb daemon)")
    p.add_argument("--status", action="store_true", help="pokaż stan źródeł z ostatniego przebiegu")
    p.add_argument("--validate", action="store_true", help="sprawdź pliki reported/*.yaml (format + dane osobowe)")
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args()
    if a.status:
        print(Status(Path(a.state).parent / "status.json").table())
        return
    if a.validate:
        root = Path(a.config).resolve().parent
        src = {"id": "reported", "name": "Zgłoszone", "path": "reported"}
        items, errs = load_reported(src, {"retention_days": 100_000}, root)
        for i in items:
            print(f"✔ {i.extra['file']}: {i.title}")
        for e in errs:
            print(f"✖ {e}")
        sys.exit(1 if errs else 0)

    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    cfg["_root"] = str(Path(a.config).resolve().parent)

    if not a.loop:
        sys.exit(run_once(cfg, Path(a.state), Path(a.out), not a.no_notify))
    while True:
        run_once(cfg, Path(a.state), Path(a.out), not a.no_notify)
        time.sleep(a.loop * 60)


if __name__ == "__main__":
    main()
