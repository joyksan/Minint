"""ADR-020 배선 계약 — heal 트리거와 재시도 상한 (youtube_vod).

[왜 별도 파일인가]
`dep_fault_signal`은 **판정**만 검증한다. 판정이 아무리 정확해도
그 결과가 heal로 이어지지 않으면 프로덕션은 그대로 죽는다. 이 파일은
**배선**을 검증한다 — 예외 → 분석 → heal → 1회 재시도.

[이 테스트가 막는 사고]
1. heal 없이 예외만 올린다 (분석기 미연결 — 실제로 겪은 상태)
2. 재시도가 무한루프가 된다 (사용자가 진행되는 줄 알고 기다림)
3. 비즈니스 에러에 heal이 붙는다 (수십 MB 낭비)
"""

from __future__ import annotations

import errno
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from minint.pipeline.target_downloader import youtube_vod as yv


def _ctx():
    return types.SimpleNamespace(
        logger=None,
        current_url="u",
        cfg=types.SimpleNamespace(get=lambda k, d=None: d),
        current_item=types.SimpleNamespace(),
    )


@pytest.fixture
def wired(monkeypatch):
    """다운로드 실행부만 스텁으로 격리한다.

    [왜 heal 판정기는 스텁하지 않는가]
    heal 여부를 스텁하면 "배선이 분석기를 consult하는지"를 검증하지
    못한다 — 스텁이 언제나 True를 반환하면 오탐 방지가 증명되지 않는다.
    그래서 판정은 **진짜 `analyze()`**에 맡기고, 실행(다운로드)만 막는다.
    """
    monkeypatch.setattr(
        yv, "_make_ytdl_opts", lambda ctx, a, url, inject_pot=False: {}
    )
    return yv


class _Counter:
    def __init__(self):
        self.n = 0


class TestProvisionSyncContract:
    """`_provision_sync`의 호출 계약과 이벤트 발행.

    [왜 이 테스트가 필요한가]
    heal 실행은 `bridge`에 위임한다. 그래서 여기서 검증할 것은 두 가지다:
      ① `bridge`를 **올바른 인자로** 부르는가 (잠금·이벤트 경로 보존)
      ② heal 상황이 TUI/F12에 **이벤트로 남는가** (HANDOVER §5-21)
    ②가 없으면 heal은 사용자에게 "왜 다시 받았어요"를 설명할 수 없다.
    """

    @pytest.fixture
    def captured(self, monkeypatch):
        """raw_log.raw를 가로채 발행된 이벤트를 모은다.

        [시그니처 주의] `raw_log.raw(tag, msg, …)`는 위치 인자 2개를 받는다.
        `log_f12_net`이 `raw(tag, msg)` 형태로 호출하므로, 1인자짜리
        람다로 스텁하면 F12 로그를 남기는 순간 `TypeError`가 난다.
        그래서 `*args`로 실제 계약 그대로 받는다.
        """
        evs = []

        def _raw(*args, **kw):
            evt = args[0] if args else kw.get("msg", "")
            evs.append(
                (getattr(evt, "status", None), getattr(evt, "scope", None),
                 getattr(evt, "msg", evt))
            )

        monkeypatch.setattr(yv.raw_log, "raw", _raw)
        return evs

    def test_single_component_uses_force_and_log_func(self, monkeypatch, captured):
        calls = {}

        def _fake(component, log_func=None, channel="stable", force=False):
            calls.update(component=component, force=force, log_func=log_func)
            return types.SimpleNamespace(success=True, component=component, error=None)

        monkeypatch.setattr(
            "minint.infra.provisioning.bridge.provision_component_sync", _fake
        )
        assert yv._provision_sync("ffmpeg", "ffmpeg") is True
        # force=True가 아니면 0바이트 ffmpeg은 "설치됨"으로 보고 스킵된다.
        assert calls["force"] is True, "결함 확인 후인데 force를 안 줬다"
        assert callable(calls["log_func"]), "log_func 없이 호출 — 진행률이 버려진다"

    def test_none_result_means_recovered(self, monkeypatch, captured):
        """`None`(이미 최신)은 결함이 사라졌다는 뜻이므로 heal 성공이다."""
        monkeypatch.setattr(
            "minint.infra.provisioning.bridge.provision_component_sync",
            lambda component, log_func=None, channel="stable", force=False: None,
        )
        assert yv._provision_sync("ffmpeg", "ffmpeg") is True
        assert captured, "이벤트가 하나도 안 발행됐다 — heal이 보이지 않는다"

    def test_failure_result_returns_false(self, monkeypatch, captured):
        monkeypatch.setattr(
            "minint.infra.provisioning.bridge.provision_component_sync",
            lambda component, log_func=None, channel="stable", force=False:
                types.SimpleNamespace(success=False, component=component, error="boom"),
        )
        assert yv._provision_sync("ffmpeg", "ffmpeg") is False
        assert any(e[0] == "FAIL" for e in captured), "실패 이벤트가 없다"

    def test_exception_is_contained(self, monkeypatch, captured):
        """heil 예외가 전파되면 원래 결함 예외가 가려진다."""
        def _raise(component, log_func=None, channel="stable", force=False):
            raise RuntimeError("network down")

        monkeypatch.setattr(
            "minint.infra.provisioning.bridge.provision_component_sync", _raise
        )
        assert yv._provision_sync("ffmpeg", "ffmpeg") is False
        assert any(e[0] == "FAIL" for e in captured)

    def test_whole_heal_when_component_unknown(self, monkeypatch, captured):
        """컴포넌트를 특정 못 하면 전체를 한 번 돌린다."""
        calls = {}

        def _fake_all(log_func=None, channel="stable", stale_only=True):
            calls.update(stale_only=stale_only, log_func=log_func)
            return [
                types.SimpleNamespace(success=True, component="ffmpeg", error=None)
            ]

        monkeypatch.setattr(
            "minint.infra.provisioning.bridge.provision_all_sync", _fake_all
        )
        assert yv._provision_sync("전체", None) is True
        assert calls["stale_only"] is True, "전체 heal이 정상 컴포넌트까지 재수급한다"
        assert callable(calls["log_func"])

    def test_provision_log_func_preserves_progress_fields(self, monkeypatch):
        """`is_progress`/`component_id`를 보존해야 TUI가 덮어쓴다.

        [왜 이게 핵심인가] 진행 플래그가 떨어지면 heal 중 진행률 바가
        사라진다. 사용자는 멈춘 줄 알고 downloads를 확인한다.
        """
        seen = {}

        def _raw(*args, **kw):
            evt = args[0] if args else kw.get("msg", "")
            seen.update(evt=evt, **kw)

        monkeypatch.setattr(yv.raw_log, "raw", _raw)
        evt = types.SimpleNamespace(
            is_status=True, is_error=False, component_id="ffmpeg", is_progress=True
        )
        yv._provision_log_func()(evt)
        assert seen["is_progress"] is True, "is_progress가 버려졌다"
        assert seen["component_id"] == "ffmpeg", "component_id가 버려졌다"
        # [A9] to_tui 강제 금지 — dispatcher 자동 판정에 맡긴다.
        # 종전 `is True` 단언은 강제 자체를 계약으로 고정해 원칙과 충돌했다.
        # TUI 표시는 dispatcher가 evt 속성으로 판정한다 (mock 단위 아님).
        assert seen.get("to_tui", None) is None, "to_tui 강제 잔류"


class TestHealTriggeredOnDependencyFault:
    """의존성 결함이면 heal → 딱 1회 재시도."""

    def test_enoexec_heals_and_retries_once(self, wired, monkeypatch):
        c = _Counter()

        def _dl(url, opts):
            c.n += 1
            if c.n == 1:
                raise OSError(errno.ENOEXEC, "Exec format error")
            return {"title": "ok", "formats": []}

        healed = []
        monkeypatch.setattr(yv, "_yt_download", _dl)
        monkeypatch.setattr(
            yv, "_heal_dependency",
            lambda ex, _ctx=None: healed.append(ex) or True,
        )

        ok, _info = wired._try_download(_ctx(), "u", False)
        assert ok is True
        assert c.n == 2, f"다운로드 {c.n}회 — heal 후 재시도 1회가 아니다"
        assert len(healed) == 1, f"heal {len(healed)}회 발동"

    def test_heal_failure_does_not_retry(self, wired, monkeypatch):
        """heal이 실패했으면 재시도는 같은 실패의 반복이다."""
        c = _Counter()

        def _dl(url, opts):
            c.n += 1
            raise OSError(errno.ENOEXEC, "Exec format error")

        monkeypatch.setattr(yv, "_yt_download", _dl)
        monkeypatch.setattr(yv, "_heal_dependency", lambda ex, _ctx=None: False)

        ok, _err = wired._try_download(_ctx(), "u", False)
        assert ok is False
        assert c.n == 1, f"heal 실패 후에도 재시도했다 ({c.n}회)"

    def test_retry_is_capped_at_one(self, wired, monkeypatch):
        """재시도 1회 상한 — 무한루프가 되면 사용자가 멈춘 줄 안다."""
        c = _Counter()

        def _dl(url, opts):
            c.n += 1
            raise OSError(errno.ENOEXEC, "still broken")

        monkeypatch.setattr(yv, "_yt_download", _dl)
        monkeypatch.setattr(yv, "_heal_dependency", lambda ex, _ctx=None: True)

        ok, _err = wired._try_download(_ctx(), "u", False)
        assert ok is False
        assert c.n == 2, f"다운로드 {c.n}회 — 상한 1회를 넘었다"


class TestBusinessErrorNeverHeals:
    """비즈니스 에러는 heal 대상이 아니다 — 오탐은 수십 MB다."""

    @pytest.mark.parametrize(
        "msg",
        [
            "Video unavailable for legal reasons",
            "이 영상에 ffmpeg 워터마크가 있다",
            "Unsupported URL: https://example.com",
            "ffmpeg 관련 FAQ 문서를 읽으세요",
        ],
    )
    def test_no_heal_and_no_retry(self, wired, monkeypatch, msg):
        c = _Counter()

        def _dl(url, opts):
            c.n += 1
            raise RuntimeError(msg)

        healed = []

        def _decide(ex, _ctx=None):
            # [순서가 중요] 판정을 **먼저** 하고, heal이 실제로 걸릴 때만
            # 기록한다. `healed.append(ex) or analyze(ex).is_dep_fault`로 쓰면
            # 판정 결과와 무관하게 항상 기록돼 "heal이 붙었다"는 단언이
            # 검증할 수 없게 된다 — 그래서 이 테스트가 첫 실행에 실패했다.
            verdict = _real_analyze(ex).is_dep_fault
            if verdict:
                healed.append(ex)
            return verdict

        monkeypatch.setattr(yv, "_yt_download", _dl)
        monkeypatch.setattr(yv, "_heal_dependency", _decide)

        ok, _err = wired._try_download(_ctx(), "u", False)
        assert ok is False
        assert c.n == 1, f"비즈니스 에러에 재시도했다 ({c.n}회)"
        assert healed == [], f"비즈니스 에러에 heal이 붙었다: {msg}"


def _real_analyze(ex):
    from minint.infra.dep_fault_signal import analyze

    return analyze(ex)
