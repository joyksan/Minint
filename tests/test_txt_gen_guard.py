"""A-1 TXT stale 세대 가드 — 늦은 1회차 인도가 신 결과 덮어씀 방지."""
from types import SimpleNamespace

import minint.ui.task_card_console as _tcc
from minint.ui import main_window as _mw


def _self_ns(gen, batch=None):
    return SimpleNamespace(
        _txt_gen={"b1": gen},
        _txt_after={},
        _txt_enrich_active=set(),
        console=None,
        task_manager=(SimpleNamespace(
            get_batch=lambda _bid: batch,
            batch_members=lambda _bid: []) if batch is not None else None),
        _batch_pick_open=lambda _bid: False,
    )


def test_fresh_gen_merges_and_refreshes(monkeypatch):
    calls = []
    monkeypatch.setattr(_mw, "refresh_batch_card",
                        lambda *a, **k: calls.append(a), raising=False)
    monkeypatch.setattr(_tcc, "refresh_batch_card",
                        lambda *a, **k: calls.append(a), raising=False)
    batch = SimpleNamespace(expanded={}, entries=[])
    _mw.MainWindow._on_txt_enrich_finished(
        _self_ns(2, batch), "b1", [], {"u1": {"title": "new"}}, 2)
    assert batch.expanded == {"u1": {"title": "new"}}
    assert len(calls) == 1


def test_stale_gen_dropped(monkeypatch):
    calls = []
    monkeypatch.setattr(_mw, "refresh_batch_card",
                        lambda *a, **k: calls.append(a), raising=False)
    monkeypatch.setattr(_tcc, "refresh_batch_card",
                        lambda *a, **k: calls.append(a), raising=False)
    batch = SimpleNamespace(expanded={"u1": {"title": "new"}}, entries=[])
    # 늦은 1회차 (gen 1 < 현행 2) — 병합·refresh 모두 없어야.
    _mw.MainWindow._on_txt_enrich_finished(
        _self_ns(2, batch), "b1", [], {"u1": {"title": "OLD"}}, 1)
    assert batch.expanded == {"u1": {"title": "new"}}
    assert calls == []
