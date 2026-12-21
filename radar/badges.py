"""Żywe badge do README: małe pliki JSON w formacie „endpoint” z shields.io, publikowane razem ze stroną.

Trafiają tu tylko liczby policzone przez radar, nigdy tekst z feedów.
"""
from __future__ import annotations

import json
from pathlib import Path


def _badge(label: str, message: str, color: str) -> dict:
    return {"schemaVersion": 1, "label": label, "message": message, "color": color}


def sources_badge(status: dict, sources: list[dict]) -> dict:
    """Ile włączonych źródeł odpowiedziało w ostatnim przebiegu."""
    total = len(sources)
    ok = sum(1 for s in sources if status.get(s["id"], {}).get("ok"))
    if not total:
        return _badge("źródła", "brak danych", "lightgrey")
    color = "brightgreen" if ok == total else "yellow" if ok >= total * 0.8 else "red"
    return _badge("źródła", f"{ok}/{total} działa", color)


def write_badges(out_dir: Path, items_count: int, status: dict, sources: list[dict], days: int) -> None:
    d = out_dir / "badges"
    d.mkdir(parents=True, exist_ok=True)
    for name, data in {
        "sources": sources_badge(status, sources),
        "items": _badge(f"wpisy ({days} dni)", str(items_count), "blue"),
    }.items():
        (d / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
