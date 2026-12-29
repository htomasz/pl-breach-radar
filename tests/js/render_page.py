"""Renderuje stronę z wrogimi i zwykłymi wpisami dla testów JS: python render_page.py KATALOG"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from radar.group import assign_groups  # noqa: E402
from radar.models import Item  # noqa: E402
from radar.render import render_all  # noqa: E402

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
    item(7, "kev", "CVE-2026-1 — Foo Bar", kind="kev"),
    item(8, "sekurak", "Cyberatak na szpital w Szwajcarii", hours=3),
]
if "starsze" in sys.argv:      # sześć kolejnych dni: pełne są trzy, reszta w starsze.html
    items = [item(20 + n, "zts", f"Wyciek numer {n} {EVIL}", hours=24 * n, summary=EVIL) for n in range(6)]
    items += [item(30, "sekurak", "Wyciek w szpitalu w Szwajcarii", hours=24 * 5)]
sources = [{"id": s, "name": s, "type": "rss"} for s in ("sekurak", "zts", "rw", "zly")]
render_all(items, Path(sys.argv[1]), groups=assign_groups(items, {}),
           ctx={"sources": sources, "status": {"zly": {"ok": False, "error": EVIL}},
                "filtered": [item(40, "zly", f"Reklama {EVIL}", summary=EVIL)] if "starsze" in sys.argv else []})
