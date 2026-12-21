from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING = {"fbclid", "gclid", "mc_cid", "mc_eid"}


def normalize_url(url: str) -> str:
    """Usuwa parametry śledzące, fragment i końcowy slash — do deduplikacji."""
    p = urlsplit(url.strip())
    query = [
        (k, v)
        for k, v in parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING
    ]
    path = p.path.rstrip("/") or "/"
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), path, urlencode(query), ""))


@dataclass
class Item:
    source: str          # id źródła
    source_name: str
    title: str
    url: str
    published: str       # ISO 8601 UTC
    summary: str = ""
    kind: str = "news"   # news | ransomware
    extra: dict = field(default_factory=dict)
    id: str = ""
    first_seen: str = ""

    def __post_init__(self) -> None:
        self.url = safe_url(self.url)
        if not self.id:
            key = normalize_url(self.url) if self.url else f"{self.source}:{self.title}"
            self.id = hashlib.sha1(key.encode(), usedforsecurity=False).hexdigest()[:16]
        if not self.first_seen:
            self.first_seen = utcnow_iso()

    @property
    def published_dt(self) -> datetime:
        return parse_iso(self.published)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Item":
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


def is_onion(url: str) -> bool:
    """Adres w sieci Tor (.onion, dowolna wielkość liter, też z kropką na końcu) — nigdy go nie linkujemy."""
    try:
        host = (urlsplit((url or "").strip()).hostname or "").rstrip(".")
    except ValueError:
        return False
    return host == "onion" or host.endswith(".onion")


def safe_url(url: str) -> str:
    """Tylko http(s). Feed może podsunąć javascript:/data: — taki link wykonałby kod na naszej domenie.
    Adresy .onion odrzucamy w jednym miejscu, dla każdego źródła (RSS, API, zgłoszenia)."""
    url = (url or "").strip()
    if not re.match(r"^https?://[^\s\"'<>]+$", url, re.I) or is_onion(url):
        return ""
    return url


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_iso(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
