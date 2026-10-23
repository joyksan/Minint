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

        async def fake_fetch(spec, channel="stable"):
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

        async def fake_fetch(spec, channel="stable"):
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

        async def fake_fetch(spec, channel="stable"):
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


def test_channel_keys_separate():
    """채널별 분리 — nightly 조회가 stable 캐시에 부딪히지 않는다.

    [T-C12] 종전 키는 `spec.channel`(항상 "stable")이라 nightly 요청도
    stable 캐시를 맞았다. 키는 **요청 채널**이어야 한다.
    """
    _clear()
    try:
        p = _planner()
        calls = []

        async def fake_fetch(spec, channel="stable"):
            calls.append(channel)
            ver = "9.9" if channel == "nightly" else "1.0"
            return (ver, f"http://fake/{channel}", None, "m", "zip")

        async def run():
            with patch.object(Planner, "_fetch_latest",
                              AsyncMock(side_effect=fake_fetch)):
                s = _spec()
                stable = await p._fetch_latest_memoized("t", s, "stable")
                nightly = await p._fetch_latest_memoized("t", s, "nightly")
                stable2 = await p._fetch_latest_memoized("t", s, "stable")
            return stable, nightly, stable2

        stable, nightly, stable2 = asyncio.run(run())
        assert calls == ["stable", "nightly"], "채널이 캐시로 새면 안 된다"
        assert stable[0] == "1.0" and nightly[0] == "9.9" and stable2 == stable
    finally:
        _clear()
