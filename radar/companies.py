"""Strony firm: wszystkie doniesienia o jednej firmie lub instytucji pod jednym, stałym adresem.

Firma pochodzi z oceny AI (tylko wpisy „incydent”), z tytułu własnego zgłoszenia („Firma: co się stało”)
albo z nazwy ofiary na ransomware.live. Odmiany i zapisy (Tauronu, TAURON S.A.) łączy radar/group.py.

Adres strony (slug) powstaje raz i zostaje w data/companies.json, żeby wysłany komuś link nie przestał działać,
gdy zmieni się najczęstszy zapis nazwy. Gdy dwie firmy okażą się jedną, stary adres przekierowuje na nowy.
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .firms import split_firms
from .group import GENERIC, best_form, canon_keys, firm_key, fold, split_by_gap, stem
from .leak import KINDS, leaked, union
from .models import Item
from .severity import group_severity

log = logging.getLogger(__name__)

CASE_GAP = timedelta(days=45)      # dłuższa cisza = osobna sprawa na stronie firmy
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# organy i miejsca, które AI podaje czasem jako „firmę”, choć to nie one straciły dane
NOT_VICTIMS = ("UODO", "UOKiK", "CERT Polska", "CBZC", "NASK", "Prokuratura", "FBI", "FSB", "Europol", "BreachForums",
               "Have I Been Pwned", "CISA")


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.replace("ł", "l").replace("Ł", "L"))
    s = s.encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "x"


@dataclass
class Company:
    key: tuple[str, ...]
    name: str
    slug: str
    items: list[Item] = field(default_factory=list)      # od najnowszych
    own: set[str] = field(default_factory=set)           # id wpisów tylko o tej firmie
    forms: set[str] = field(default_factory=set)         # zapisy nazwy — do wyszukiwarki
    official: dict[str, list[str]] = field(default_factory=dict)   # id wpisu → dane z naszego zgłoszenia

    @property
    def claims_only(self) -> bool:
        """Wiemy o sprawie wyłącznie od przestępców (leak site)."""
        return all(i.kind == "ransomware" for i in self.items)

    def data(self, items: list[Item] | None = None) -> dict[str, int]:
        """Rodzaje danych — bez wpisów o kilku firmach naraz, bo nie wiadomo, czyich danych dotyczą."""
        return union([i for i in (self.items if items is None else items) if i.id in self.own], self.kinds_of)

    def kinds_of(self, i: Item) -> list[str]:
        """Rodzaje danych wpisu. Gdy sprawę opisuje zgłoszenie z reported/, liczy się tylko jego lista."""
        kinds, facts = leaked(i), self.official.get(i.id)
        if facts is None:
            return kinds
        if "haslo" in kinds and "hash" in facts and "haslo" not in facts:
            kinds = [*kinds, "hash"]               # artykuł pisze ogólnie „hasła”
        return [k for k in KINDS if k in kinds and k in facts]

    def settle(self) -> None:
        for case in self.cases():
            facts = {k for i in case if i.kind == "reported" for k in leaked(i)}
            if facts:
                self.official.update({i.id: [k for k in KINDS if k in facts] for i in case if i.id in self.own})

    def cases(self) -> list[list[Item]]:
        """Osobne sprawy (przerwa > CASE_GAP), najnowsza pierwsza."""
        return [list(reversed(c)) for c in reversed(split_by_gap(self.items, CASE_GAP))]


_LEGAL = re.compile(r"[\s,]+(sp\.?\s*z\s*o\.?\s*o\.?|spółka z ograniczoną odpowiedzialnością|s\.\s?a\.?|sa|inc\.?|ltd\.?|gmbh)\s*$", re.I)


def tidy(name: str) -> str:
    """Nazwa na stronę i do adresu: bez „www.” i formy prawnej (Fiege Sp. z o.o. → Fiege)."""
    return _LEGAL.sub("", re.sub(r"^www\.", "", name, flags=re.I)).strip() or name


def names_of(i: Item) -> list[str]:
    if i.kind == "ransomware":
        return [i.title.split(" — ")[0].strip()]
    if i.kind == "reported":
        m = re.match(r"\s*([^:]{2,60}):\s", i.title)
        return [m.group(1).strip()] if m else []
    a = i.extra.get("ai") or {}
    return split_firms(a.get("firm")) if i.kind == "news" and a.get("cat") == "incydent" else []


def _is_name(name: str, key: tuple[str, ...], banned: set[tuple[str, ...]]) -> bool:
    if not key or key in banned or (len(key) == 1 and key[0] in GENERIC):
        return False
    # „polskie spółki energetyczne”, „urząd skarbowy” to opis, a nie nazwa (nazwa małymi: tylko domena)
    return any(c.isupper() or c.isdigit() for c in name) or "." in name


class Companies:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else None
        self.slugs: dict[str, str] = {}
        self._dirty = False
        if self.path and self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.slugs = {k: v for k, v in data.items()
                              if isinstance(k, str) and isinstance(v, str) and len(v) <= 80 and _SLUG.match(v)}
            except (ValueError, AttributeError) as e:
                log.warning("companies.json: %s — zaczynam od pustej listy", type(e).__name__)
        self.list: list[Company] = []
        self.redirects: dict[str, str] = {}
        self._of: dict[str, list[Company]] = {}

    def _slug(self, key: tuple[str, ...], name: str) -> str:
        k = " ".join(key)
        if k not in self.slugs:
            base, taken, n = slug(name)[:60].strip("-"), set(self.slugs.values()), 2
            s = base
            while s in taken:
                s, n = f"{base}-{n}", n + 1
            self.slugs[k] = s
            self._dirty = True
        return self.slugs[k]

    def build(self, items: list[Item], cfg: dict | None = None) -> "Companies":
        cfg = cfg or {}
        exclude = [*NOT_VICTIMS, *((cfg.get("companies") or {}).get("exclude") or [])]
        banned = {firm_key(str(n)) for n in exclude}
        aliases = {stem(fold(k)): v for k, v in ((cfg.get("grouping") or {}).get("aliases") or {}).items()}
        found = [(i, [(n, firm_key(n)) for n in names_of(i)]) for i in items]
        found = [(i, [(n, k) for n, k in ns if _is_name(n, k, banned)]) for i, ns in found]
        canon = canon_keys({k for _, ns in found for _, k in ns})
        forms: dict[tuple, Counter] = {}
        members: dict[tuple, dict[str, Item]] = {}
        own: dict[tuple, set[str]] = {}
        for i, ns in found:
            keys = {canon[k] for _, k in ns}
            for n, k in ns:
                forms.setdefault(canon[k], Counter())[n] += 1
            for k in keys:
                members.setdefault(k, {})[i.id] = i
                if len(keys) == 1:
                    own.setdefault(k, set()).add(i.id)
        self.list, self._of = [], {}
        for key in sorted(members, key=lambda k: (min(i.first_seen for i in members[k].values()), k)):
            name = (aliases.get(key[0]) if len(key) == 1 else None) or tidy(best_form(forms[key], key))
            if name.isupper() and len(name) > 4 and " " not in name:
                name = name.capitalize()          # TAURON → Tauron, jak w wątkach
            c = Company(key, name, self._slug(key, name),
                        sorted(members[key].values(), key=lambda i: i.published_dt, reverse=True),
                        own.get(key, set()), set(forms[key]))
            c.settle()
            self.list.append(c)
            for i in c.items:
                self._of.setdefault(i.id, []).append(c)
        self.list.sort(key=lambda c: (fold(c.name), c.slug))
        live = {" ".join(c.key): c.slug for c in self.list}
        self.redirects = {}
        for k, s in self.slugs.items():
            target = canon.get(tuple(k.split()))
            if k not in live and target and (new := live.get(" ".join(target))) and new != s:
                self.redirects[s] = new
        return self

    def of_item(self, i: Item) -> Company | None:
        """Strona dla wpisu — tylko gdy dotyczy jednej firmy."""
        hit = self._of.get(i.id) or []
        return hit[0] if len(hit) == 1 else None

    def kinds_of(self, i: Item) -> list[str]:
        c = self.of_item(i)
        return c.kinds_of(i) if c else leaked(i)

    def of_group(self, items: list[Item]) -> Company | None:
        """Strona dla wątku: firma, której dotyczy większość wpisów."""
        cnt = Counter(c.slug for i in items for c in self._of.get(i.id, []))
        if not cnt:
            return None
        (best, n), *rest = cnt.most_common(2)
        if rest and rest[0][1] == n:              # „Deichmann, JYSK, Douglas”: żadna nie jest główna
            return None
        return next(c for c in self.list if c.slug == best) if n * 2 > len(items) else None

    def top(self, now: datetime, sev_cfg: dict | None = None, days: int = 7, n: int = 5) -> list[tuple[Company, list[Item]]]:
        """Najważniejsze sprawy ostatnich dni: liczba redakcji, waga i wrażliwość danych.
        Same deklaracje przestępców tu nie trafiają."""
        out = []
        for c in self.list:
            its = [i for i in c.items if now - i.published_dt <= timedelta(days=days) and i.kind != "ransomware"]
            if not its:
                continue
            sensitive = {"pesel", "dowod", "zdrowie", "karta", "haslo"} & set(c.data(its))
            score = 2 * min(len({i.source_name for i in its}), 6) + group_severity(its, sev_cfg) + len(sensitive)
            out.append((score, its[0].published_dt, c, its))
        out.sort(key=lambda t: (-t[0], -t[1].timestamp(), t[2].slug))
        return [(c, its) for _, _, c, its in out[:n]]

    def save(self) -> None:
        if not self.path or not self._dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(self.slugs.items())), f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, self.path)
        self._dirty = False
