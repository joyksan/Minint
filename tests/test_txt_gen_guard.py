"""A-1 TXT stale 세대 가드 — 늦은 1회차 인도가 신 결과 덮어씀 방지."""
from types import SimpleNamespace

import minint.ui.task_card_console as _tcc
from minint.ui import main_window as _mw


def _self_ns(gen, batch=None):
    from minint.ui.enrich_controller import EnrichController
    ns = SimpleNamespace(
        _txt_gen={"b1": gen},
        _txt_after={},
        _txt_enrich_active=set(),
        console=None,
        task_manager=(SimpleNamespace(
            get_batch=lambda _bid: batch,
            batch_members=lambda _bid: []) if batch is not None else None),
        _batch_pick_open=lambda _bid: False,
    )
    ns._pick_ctrl = SimpleNamespace(_batch_pick_open=lambda _bid: False)
    ns._enrich_ctrl = EnrichController(ns)
    return ns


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


class _FakeTxtWorker:
    """종료 대기용 가짜 워커 — stop/isRunning/wait 기록."""

    def __init__(self, hangs=False):
        self.hangs = hangs
        self.stopped = False
        self.waited = []

    def stop(self):
        self.stopped = True

    def isRunning(self):
        return self.hangs

    def wait(self, ms):
        self.waited.append(ms)
        return not self.hangs


def test_stop_all_stashes_for_bounded_wait():
    from minint.ui import main_window as _mw

    w = _FakeTxtWorker()
    from minint.ui.enrich_controller import EnrichController
    _self = SimpleNamespace(
        _txt_enrichers={"b1": w},
        _txt_after={},
        _txt_enrich_active=set(),
        _txt_gen={},
    )
    _self._enrich_ctrl = EnrichController(_self)
    def _fake_stop(_bid):
        _w = _self._txt_enrichers.pop(_bid, None)
        if _w is not None:
            _w.stop()

    _self._stop_txt_enrich = _fake_stop
    _mw.MainWindow._stop_all_txt_enrich(_self)
    assert w.stopped is True
    assert _self._txt_stopping == [w]


def test_wait_txt_stopping_waits_and_warns_on_hang(monkeypatch):
    from minint.ui import main_window as _mw

    done = _FakeTxtWorker(hangs=False)
    stuck = _FakeTxtWorker(hangs=True)
    warns = []
    monkeypatch.setattr(_mw.raw_log, "raw",
                        lambda *a, **k: warns.append(a), raising=False)
    from minint.ui.enrich_controller import EnrichController
    _self = SimpleNamespace(_txt_stopping=[done, stuck])
    _self._enrich_ctrl = EnrichController(_self)
    _mw.MainWindow._wait_txt_stopping(_self, 1500)
    assert done.waited == []  # 이미 끝남 — 대기 불필요
    assert stuck.waited == [1500]
    assert len(warns) == 1  # 매달린 워커 WARN 1줄
    assert _self._txt_stopping == []  # 소비됨
