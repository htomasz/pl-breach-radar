"""robots.txt według RFC 9309: grupa dla naszego bota albo „*”, najdłuższa pasująca reguła, przy remisie Allow.

Własny odczyt, bo urllib.robotparser nie zna gwiazdek („Disallow: /*” niczego by nie blokowało)."""
from __future__ import annotations

import re
from urllib.parse import quote, unquote, urlsplit

MAX_RULES = 2000


def _norm(path: str) -> str:
    return quote(unquote(path), safe="/*$?&=:;,+@!~'()%")


def _match(pattern: str, path: str) -> bool:
    """„*” = cokolwiek, „$” na końcu = koniec adresu. Bez wyrażeń regularnych: wrogi wzorzec nie zablokuje procesora."""
    end = pattern.endswith("$")
    parts = (pattern[:-1] if end else pattern).split("*")
    if not path.startswith(parts[0]):
        return False
    pos = len(parts[0])
    for k, part in enumerate(parts[1:], 1):
        if end and k == len(parts) - 1:
            return len(path) - len(part) >= pos and path.endswith(part)
        hit = path.find(part, pos)
        if hit < 0:
            return False
        pos = hit + len(part)
    return not end or pos == len(path)


class Robots:
    def __init__(self, text: str, bot: str):
        groups: dict[str, list[tuple[bool, str]]] = {}
        signals: dict[str, bool] = {}
        agents: list[str] = []
        open_group = False               # kolejne linie User-agent należą do jednej grupy
        for line in text.splitlines():
            key, sep, value = line.split("#", 1)[0].partition(":")
            key, value = key.strip().lower(), value.strip()
            if not sep:
                continue
            if key == "user-agent":
                if not open_group:
                    agents = []
                agents.append(value.lower())
                groups.setdefault(value.lower(), [])
                open_group = True
            elif key in ("allow", "disallow"):
                open_group = False
                for a in agents:
                    if value and len(groups[a]) < MAX_RULES:
                        groups[a].append((key == "allow", _norm(value)))
            elif key == "content-signal":
                open_group = False
                if re.search(r"\bai-input\s*=\s*no\b", value, re.I):
                    signals.update(dict.fromkeys(agents or ["*"], True))
        me = bot.lower() if bot.lower() in groups else "*"
        self.rules = groups.get(me, [])
        self.no_ai = signals.get(me, False)

    def allows(self, url: str) -> bool:
        if self.no_ai:
            return False
        p = urlsplit(url)
        path = _norm((p.path or "/") + (f"?{p.query}" if p.query else ""))
        hits = [(len(pat), ok) for ok, pat in self.rules if _match(pat, path)]
        return max(hits)[1] if hits else True
