"""T-8 resolve 메모 — 세션 내 gate 반복 resolve 네트워크 중복 제거."""
import asyncio
from unittest.mock import AsyncMock, patch

import minint.infra.provisioning.planner as planner_mod
from minint.infra.provisioning.planner import Planner
from minint.infra.provisioning.resolver import ComponentSpec, ComponentType, Mirror


def _spec(name="t"):
    return ComponentSpec(
        name=name,
        type=ComponentType.BINARY,
        mirrors=(Mirror("m", "http://fake/m", priority=0),),
        verify_cmd=(),
        install_rel_path="x",
    )


def _planner():
    return Planner.__new__(Planner)


def _clear():
    planner_mod._RESOLVE_MEMO.clear()


def test_second_resolve_hits_memo():
    """2회차 resolve는 네트워크 0회 — 성공분만 TTL内 캐시."""
    _clear()
    try:
        good = ("1.0", "http://fake/pkg", None, "m", "zip")
        p = _planner()
        calls = []

        async def fake_fetch(spec):
            calls.append(1)
            return good

        async def run():
            with patch.object(Planner, "_fetch_latest",
                              AsyncMock(side_effect=fake_fetch)):
                r1 = await p._fetch_latest_memoized("t", _spec())
                r2 = await p._fetch_latest_memoized("t", _spec())
            return r1, r2

        r1, r2 = asyncio.run(run())
        assert r1 == r2 == good
        assert len(calls) == 1
    finally:
        _clear()


def test_failure_not_cached():
    """실패(None)는 캐시 안 함 — 회복 시 즉시 재시도."""
    _clear()
    try:
        p = _planner()
        calls = []

        async def fake_fetch(spec):
            calls.append(1)
            return (None,) * 5

        async def run():
            with patch.object(Planner, "_fetch_latest",
                              AsyncMock(side_effect=fake_fetch)):
                await p._fetch_latest_memoized("t", _spec())
                await p._fetch_latest_memoized("t", _spec())

        asyncio.run(run())
        assert len(calls) == 2
        assert planner_mod._RESOLVE_MEMO == {}
    finally:
        _clear()


def test_ttl_expiry_refetches(monkeypatch):
    """TTL 만료 시 재조회."""
    _clear()
    try:
        monkeypatch.setattr(planner_mod, "_RESOLVE_MEMO_TTL", 0.0)
        p = _planner()
        calls = []

        async def fake_fetch(spec):
            calls.append(1)
            return ("1.0", "http://fake/pkg", None, "m", "zip")

        async def run():
            with patch.object(Planner, "_fetch_latest",
                              AsyncMock(side_effect=fake_fetch)):
                await p._fetch_latest_memoized("t", _spec())
                await p._fetch_latest_memoized("t", _spec())

        asyncio.run(run())
        assert len(calls) == 2
    finally:
        _clear()


def test_channel_keys_separate(monkeypatch):
    """채널별 분리 — stable/nightly 혼용 오염 없음."""
    _clear()
    try:
        p = _planner()
        calls = []

        async def fake_fetch(spec):
            calls.append(getattr(spec, "channel", "stable"))
            return ("1.0", "http://fake/pkg", None, "m", "zip")

        async def run():
            with patch.object(Planner, "_fetch_latest",
                              AsyncMock(side_effect=fake_fetch)):
                s = _spec()
                await p._fetch_latest_memoized("t", s)

        # frozen dataclass 채널 변경 불가 — 키 분리만 직접 검증.
        planner_mod._RESOLVE_MEMO[("t", "nightly")] = (
            9999999999.0, ("9.9", "http://fake/n", None, "m", "zip"))
        asyncio.run(run())
        assert calls == ["stable"]
        assert planner_mod._RESOLVE_MEMO[("t", "stable")][1][0] == "1.0"
        assert planner_mod._RESOLVE_MEMO[("t", "nightly")][1][0] == "9.9"
    finally:
        _clear()
