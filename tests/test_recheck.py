"""Jednorazowe przejście wszystkich dotychczasowych wpisów przez AI; potem tylko nowe."""
import json
from datetime import datetime, timedelta, timezone

import radar.__main__ as M
from radar import ai, firms
from radar.archive import Archive
from radar.firms import Firms
from radar.models import Item
from radar.sector import sector_names

NOW = datetime.now(timezone.utc).replace(microsecond=0)


def _i(title, days=0, kind="news", v=None, firm=None, cat="incydent"):
    it = Item("s", "S", title, f"https://x.pl/{abs(hash(title))}", (NOW - timedelta(days=days)).isoformat(), kind=kind)
    if v:
        it.extra["ai"] = {"v": v, "cat": cat, "firm": firm, "date": None, "attack": "inne"}
    return it


class Model:
    """Udaje Cloudflare: zapisuje pytania o wpisy i o firmy."""
    def __init__(self):
        self.titles, self.firms, self.fail = [], [], False

    def __call__(self, system, rows, js, max_tokens):
        if self.fail:
            raise RuntimeError("HTTP 429")
        if not isinstance(rows, str):
            self.firms += [r["firma"] for r in rows]
            return {"wyniki": [{"id": r["id"], "branza": "energetyka"} for r in rows]}
        titles = [r[3:] for r in rows.splitlines() if r.startswith("T: ")]
        self.titles += titles
        return "\n".join(f"W{n} | WYCIEK | {'Orlen' if 'Orlen' in t else '-'}" for n, t in enumerate(titles, 1))


def _run(tmp_path, monkeypatch, model, feed=(), **cfg):
    monkeypatch.setattr(M, "fetch_source", lambda *a: [Item(**i.to_dict()) for i in feed])
    monkeypatch.setattr(M, "translate_items", lambda *a, **k: 0)
    monkeypatch.setattr(M, "notify", lambda *a: None)
    monkeypatch.setattr(ai, "connect", lambda *a: model)
    monkeypatch.setattr(firms, "connect", lambda *a: model)
    M.run_once({"sources": [{"id": "s", "name": "S", "type": "rss", "url": "https://x"}], "keywords": [],
                "ai": {"enabled": True, "recheck_per_run": 2, **cfg}}, tmp_path / "items.json", tmp_path / "out", False)


def _state(tmp_path):
    return {d["title"]: d["extra"].get("ai") for d in json.loads((tmp_path / "items.json").read_text())}


def test_everything_goes_through_ai_once_then_only_new(tmp_path, monkeypatch):
    old = [_i(f"Wpis {n}", n, v=1, firm="Tauron" if n == 0 else None) for n in range(3)]
    (tmp_path / "items.json").write_text(json.dumps([i.to_dict() for i in old]))
    Archive(tmp_path / "archive").add([_i("Archiwalny Orlen", 60), _i("Ofiara — lockbit", 60, "ransomware")])
    m = Model()
    _run(tmp_path, monkeypatch, m, [_i("Nowy A"), _i("Nowy B"), _i("Nowy C")])
    assert sorted(m.titles[:3]) == ["Nowy A", "Nowy B", "Nowy C"]             # nowe pierwsze, poza limitem zaległych
    assert m.titles[3:] == ["Wpis 1", "Wpis 0"]     # dwa najnowsze, w kolejności zdarzeń
    st = _state(tmp_path)
    assert st["Wpis 0"]["firm"] == "Tauron" and st["Wpis 0"]["attack"] == "wyciek"   # nowa ocena, firma zostaje
    assert st["Wpis 2"]["v"] == 1                                              # czeka ze starą oceną
    _run(tmp_path, monkeypatch, m)
    assert m.titles[5:] == ["Archiwalny Orlen", "Wpis 2"]
    arch = {i.title: i.extra.get("ai") for i in Archive(tmp_path / "archive").items()}
    assert arch["Archiwalny Orlen"]["firm"] == "Orlen" and arch["Ofiara — lockbit"] is None
    assert m.firms == ["Tauron", "Orlen"]
    _run(tmp_path, monkeypatch, m)
    assert len(m.titles) == 7 and len(m.firms) == 2                            # wszystko sprawdzone — cisza
    _run(tmp_path, monkeypatch, m, [_i("Nowy D")])
    assert m.titles[7:] == ["Nowy D"]


def test_limit_exhausted_keeps_old_answers(tmp_path, monkeypatch):
    (tmp_path / "items.json").write_text(json.dumps([_i("Wpis", 1, v=1, firm="Tauron").to_dict()]))
    m = Model()
    m.fail = True
    _run(tmp_path, monkeypatch, m)
    assert _state(tmp_path)["Wpis"] == {"v": 1, "cat": "incydent", "firm": "Tauron", "date": None, "attack": "inne"}
    m.fail = False
    _run(tmp_path, monkeypatch, m)
    assert _state(tmp_path)["Wpis"]["v"] == ai.VERSION


def test_seeded_firms_are_verified_once_config_wins():
    f = Firms(None, {"Rolex": "handel"})
    f.firms = {"tauron": {"name": "Tauron", "sector": "handel"}, "alab": {"name": "ALAB", "sector": "zdrowie"},
               "rolex": {"name": "Rolex", "sector": "produkcja"}}
    items = [_i("a", v=2, firm="Tauron"), _i("b", v=2, firm="ALAB"), _i("c", v=2, firm="Rolex"), _i("d", v=2, firm="Nowa")]
    asked = []

    def call(system, rows, js, mt):
        asked.extend(r["firma"] for r in rows)
        return {"wyniki": [{"id": r["id"], "branza": "energetyka" if r["firma"] == "Tauron" else "nie_wiem"} for r in rows]}
    assert f.classify(items, {"enabled": True}, sector_names(), None, call) == 4
    assert asked == ["Nowa", "Tauron", "ALAB", "Rolex"]       # Rolex: branża z config.yaml, ale zasięg jeszcze nieznany
    assert f.lookup("Tauron") == ["energetyka"] and f.lookup("ALAB") == ["zdrowie"]   # „nie wiem” nie kasuje
    assert f.lookup("Rolex") == ["handel"] and not f.pending(items)
