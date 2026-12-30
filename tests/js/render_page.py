"""Renderuje stronę z wrogimi i zwykłymi wpisami dla testów JS: python render_page.py KATALOG"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from radar.group import assign_groups  # noqa: E402
from radar.models import Item  # noqa: E402
from radar.render import render_all  # noqa: E402
from radar.scams import VERSION, merge  # noqa: E402

EVIL = '"><img src=x onerror=alert(1)><script>alert(1)</script>'


# Domyślnie „teraz”, a nie godzinę temu: tuż po północy wpis sprzed godziny jest z wczoraj, a test chce „dzisiaj”.
def item(n: int, src: str, title: str, hours: int = 0, **kw) -> Item:
    when = (datetime.now(timezone.utc) - timedelta(hours=hours)).replace(microsecond=0).isoformat()
    return Item(src, kw.pop("name", src.upper()), title, kw.pop("url", f"https://example.pl/{n}"), when, **kw)


items = [
    item(1, "sekurak", "Wyciek danych w Orlenie"),
    item(2, "zts", "Atak na Orlen, firma potwierdza", hours=2),
    item(3, "zts", "Ransomware w szpitalu w Łodzi", hours=200),
    item(4, "rw", "Firma Testowa", kind="ransomware", extra={"domain": "firma-testowa.pl", "group": "akira"}),
    item(5, "zly", f"Wyciek w zla.pl {EVIL}", name=f"Zły {EVIL}", summary=EVIL, extra={"domain": f"zla.pl{EVIL}"}),
    item(6, "zly", "Wyciek z linkiem js", name=f"Zły {EVIL}", url="javascript:alert(1)"),
    item(8, "sekurak", "Cyberatak na szpital w Szwajcarii", hours=3),
]
if "starsze" in sys.argv:      # sześć kolejnych dni: pełne są trzy, reszta w starsze.html
    # Słowa zamiast cyfr: szukanie widzi też godzinę wpisu, więc „5” pasowało do każdego wpisu z 13:05.
    # Starsze dni w południe: zawsze sześć różnych dni, także przy zmianie czasu.
    noon = datetime.now(ZoneInfo("Europe/Warsaw")).replace(hour=12, minute=0, second=0, microsecond=0)
    items = [item(20 + n, "zts", f"Wyciek {word} {EVIL}", summary=EVIL)
             for n, word in enumerate(("pierwszy", "drugi", "trzeci", "czwarty", "piąty", "szósty"))]
    items.append(item(30, "sekurak", "Wyciek w szpitalu w Szwajcarii"))
    for i, n in zip(items, (0, 1, 2, 3, 4, 5, 5)):
        if n:
            i.published = (noon - timedelta(days=n)).astimezone(timezone.utc).isoformat()
if "mapa" in sys.argv:         # pasek mapy jest tylko wtedy, gdy AI oceniła choć jeden incydent
    items[0].extra["ai"] = {"v": 5, "typ": "wyciek", "cat": "incydent", "firm": "Orlen", "attack": "wyciek", "cases": [items[0].id]}
    items[0].title = "Wyciek danych w polskiej firmie Orlen"


def scam(n: int, who: str, seen: int, **kw) -> Item:
    """Ostrzeżenie, które radar pierwszy raz zobaczył `seen` godzin temu."""
    i = item(n, "zts", f"Oszuści podszywają się pod {who}", **kw, extra={"scam": {
        "v": VERSION, "yes": True, "who": [who], "way": ["MAIL"], "lure": "INNE", "loot": [], "hook": EVIL, "page": False}})
    i.first_seen = (datetime.now(timezone.utc) - timedelta(hours=seen)).replace(microsecond=0).isoformat()
    return i


class Box:      # nowe: PGE i wrogi; stare: ZUS (znany od 5 h, mimo świeżego artykułu) i KRUS (dopiero dodany artykuł sprzed 10 dni)
    active = 14

    def scams(self):
        return merge([scam(50, "PGE", 0), scam(51, EVIL[:40], 0), scam(52, "ZUS", 5, hours=6), scam(53, "ZUS", 0), scam(54, "KRUS", 0, hours=240)])


sources = [{"id": s, "name": s, "type": "rss"} for s in ("sekurak", "zts", "rw", "zly")]
render_all(items, Path(sys.argv[1]), groups=assign_groups(items, {}),
           ctx={"sources": sources, "scams": Box(), "status": {"zly": {"ok": False, "error": EVIL}},
                "filtered": [item(40, "zly", f"Reklama {EVIL}", summary=EVIL)] if "starsze" in sys.argv else []})
