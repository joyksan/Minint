"""P3-10 2단계 — 진행 하트비트 제자리 갱신 + 실패 시 100% 게이지 차단.

[1단계가 남긴 결함 — 실기동 캡처 2026-09-30 03:03 기준]

1단계는 `yt_logger_bridge._emit_progress`에 `is_progress=True`를 붙였다.
F12 범람은 막혔지만 **TUI 쪽 결함 셋이 그대로 남았다**:

```
[03:03:29] DL  RUN  YTDL  [download]  0.0% of 3.35MiB at Unknown B/s ETA Unknown
[03:03:30] MERG RUN  FFMP  merging
[03:03:30] DL  FAIL YT   ______ · 100% · batch done (success: 0, fail: 1)
```

**결함 A — 진행 틱이 히스토리에 append된다.**
`log_console.append`의 제자리 갱신 분기는 `component_id and is_progress`다.
`is_progress`만 세우고 `component_id`를 주지 않으면 그 분기를 타지 못한다.
`is_status=True`이므로 `_remove_status_blocks()`로 직전 줄을 지우긴 하는데,
그 사이에 다른 로그(MERG/OK)가 끼면 `last_log_was_status`가 False가 되어
**진행 틱이 새 줄로 남는다.**

**결함 B — 게이지가 후퇴한다.**
`ytdlp_runner.batch_percent()`가 1단계에서 만들어졌지만 **호출부가 없다.**
실제 경로인 `progress_emitter.emit_progress_tick`은 여전히 파일별로
`done/total`을 계산한다. yt-dlp이 401(679MiB)→251(9.73MiB)를 순차 받으면
두 번째 파일에서 0부터 다시 시작해 99% → 82%로 **후퇴**한다.
`batch_percent`만 단독 테스트를 통과하는 죽은 함수로 남아 있었다.

**결함 C — 실패한 배치가 100% 게이지를 찍는다.**
`finalizer.finalize`가 `pct=100, bar_frac=1.0`을 **무조건** 넣는다.
status가 FAIL/ABORT인데 게이지는 100%다. "다 끝났다"는 뜻이 아니라
"이 줄은 배치 마감이다"인데, 게이지가 있으면 사용자는 성공으로 읽는다.

**결함 D — `progress_tick` 하트비트가 F12에 쌓인다.**
`emit_progress_tick`이 `raw_log.raw("dl", "progress_tick", to_tui=False)`를
보내는데 이건 `is_progress` 플래그가 없다. `to_tui=False`는 TUI만 막고
**F12(`to_f12`)는 열어둔다.** `_dispatch`의 `to_f12 = not is_progress`는
기본 False이므로 그대로 F12 구독자·`_full_events` 링·`log_history`에 적재된다.

[해법 — 두 축]
- **제자리 갱신**: 진행 하트비트는 `component_id` + `is_progress=True`로 묶는다.
  TUI는 그 라인을 한 줄로 덮어쓰고, F12는 아예 받지 않는다
  (HANDOVER §47 "F12 = 원문 창고, 진행률 제외").
- **단조 증가**: `batch_percent()`를 **실제 호출부에 연결**한다. 이전 파일이
  있다는 건 그 파일이 끝났다는 증거이므로 done을 total로 정규화한다.
  여기에 마지막 값 클램프를 덧대 어떤 회로에서도 후퇴를 막는다.
- **실패 시 게이지 없음**: FAIL/ABORT/WARN 결론은 `pct=None, bar_frac=None`.
  [2026-10-07 사용자 결정] DONE 결론도 게이지 없음 — 결론 줄은 카운트 요약만.
"""
from types import SimpleNamespace

import pytest

from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.error_log_handler import AnalysisError, ErrorCode
from minint.foundation.diagnostics.log_event import LogEvent
from minint.pipeline import finalizer_handler as finalizer
from minint.pipeline import progress_emitter_service as pe


def _dl_ctx(**kw):
    """DownloadWorker 계약과 같은 최소 인터페이스 (finalizer/progress_emitter 공용)."""
    base = {
        "state": {"canceled": False, "skip": False},
        "live_partially_saved": False,
        "cfg": {"download_path": "/tmp"},
        "current_url": "https://youtu.be/abcDEFghijk",
        "current_item": None,
        "finished_all": SimpleNamespace(emit=lambda *a: None),
        "v_spec": {},
        "audio_desc": "",
        "current_file": None,
        "total_count": 1,
        "current_idx": 1,
        "_meta_logged": False,
        "_last_tick_t": 0.0,
        "_last_pct": 0.0,
        "_prev_bytes": (0.0, 0.0),
        "_prev_file": None,
        # 실제 SpeedWindow 계약: add(bytes)·speed()·reset(). 스트림 전환에
        # reset()가 호출되므로 스텁에도 존재해야 한다 (2026-10-08 A).
        "speed_win": SimpleNamespace(
            add=lambda n: None, speed=lambda: 0.0, reset=lambda: None),
    }
    base.update(kw)
    return SimpleNamespace(**base)


def _events(monkeypatch, module):
    """raw_log.raw를 가로채 발행된 LogEvent와 kwarg를 모은다."""
    seen = []
    monkeypatch.setattr(module.raw_log, "raw", lambda tag, ev, **kw: seen.append((ev, kw)))
    return seen


def _pcts(seen):
    """수치 게이지를 가진 LogEvent만 골라 pct를 뽑는다.

    `emit_progress_tick`은 하트비트("progress_tick" 문자열)와 게이지
    LogEvent를 **둘 다** 보낸다. 문자열 이벤트에 `.pct`를 요구하면
    AttributeError가 되므로 LogEvent만 거른다.
    """
    return [
        ev.pct for ev, _ in seen
        if getattr(ev, "pct", None) is not None
    ]


def _ticks(n):
    """emit_progress_tick은 0.5초 스로틀이 있어 시간원을 계속 공급해야 한다."""
    return iter(float(100 + i) for i in range(n))



# ── 결함 A: 진행 틱이 히스토리에 append된다 ─────────────────────────────────


class TestProgressTickUpdatesInPlace:
    """진행 하트비트는 `component_id`를 갖고 있어야 제자리 갱신된다.

    화면 계약: "한 행 = 한 정보". 진행 틱이 append되면 스크롤을 삼킨다.
    """

    def test_yt_bridge_does_not_emit_progress(self):
        """[ADR-018] yt-dlp 로거는 진행을 **발행하지 않는다** — 경합 제거.

        [왜 이게 계약인가]
        yt-dlp은 진행을 두 경로로 낸다:
            ① progress_hooks(dict)  → `emit_progress_tick` (유일한 SSOT)
            ② logger(문자열)        → `YtLoggerBridge`
        둘 다 같은 `component_id`로 진행을 내면 같은 틱이 두 번 도착하고
        어느 쪽이 완료인지 **문자열 모양**에 의존하게 된다.

        [pct=100이 완료가 아닌 실증]
            executor.py:510  다운로드 **실패** → pct=100
            executor.py:520  "extracting..."     → pct=100
        문자열의 100%만 보고 완료라 단정하면 실패를 성공으로 기록한다.
        그래서 진행·완료 판정은 전부 ①로 이관했다.
        """
        from minint.infra.ytdlp.logger_bridge import YtLoggerBridge

        bridge = YtLoggerBridge()
        for line in (
            "[download]  42.0% of 10.00MiB at 1.00MiB/s ETA 00:05",
            "[download] 100% of    10.00MiB in 00:00:10 at 1.00MiB/s",
            "[download] 100.0% of ~ 10.00MiB ETA 00:01 (frag 9/10)",
        ):
            assert bridge._is_progress(line) is False, (
                f"로거가 진행을 분류했다: {line!r} — 판정이 두 개가 된다"
            )

    def test_bridge_progress_emitter_is_dead(self):
        """진행 재발행 경로는 죽었다 — 있으면 경합이 되살아난다."""
        import pytest

        from minint.infra.ytdlp.logger_bridge import YtLoggerBridge

        with pytest.raises(NotImplementedError):
            YtLoggerBridge()._emit_progress("[download] 42%")

    def test_progress_hook_tick_carries_component_id(self, monkeypatch):
        """[결함 A] progress_hooks 경로도 같은 결함을 가진다."""
        clock = _ticks(4)
        monkeypatch.setattr(pe.time, "monotonic", lambda: next(clock))
        seen = _events(monkeypatch, pe)
        ctx = _dl_ctx()

        pe.emit_progress_tick(ctx, {"downloaded_bytes": 5, "total_bytes": 10})

        assert seen, "진행 틱이 발행되지 않았다"
        # [kw를 함께 보는 이유] progress_emitter는 하트비트(문자열)와 게이지
        # (LogEvent)를 둘 다 낸다. `seen[-1]`이 게이지라는 보장은 없다.
        # 게이지를 **값 필터로** 골라 내면 발행 순서와 무관하게 검증된다.
        gauges = [
            (ev, kw) for ev, kw in seen
            if getattr(ev, "pct", None) is not None
        ]
        assert gauges, "게이지 LogEvent가 발행되지 않았다"
        ev, kw = gauges[-1]
        cid = getattr(ev, "component_id", None) or kw.get("component_id")
        assert cid, "progress_hooks 진행 틱에도 component_id가 없다"
        assert getattr(ev, "is_progress", False) or kw.get("is_progress"), (
            "progress_hooks 진행 틱에 is_progress가 없다"
        )

    def test_tui_keeps_one_line_for_many_ticks(self):
        """[결함 A] 틱 4개 → TUI 버퍼에 진행 라인 1줄만 남는다."""
        from PySide6.QtWidgets import QTextEdit

        from minint.ui.log_console import ConciseLogConsole

        console = ConciseLogConsole(QTextEdit())
        for pct in (10, 40, 70, 99):
            console.append(
                f"DL RUN 42% · {pct}%",
                component_id="dl_progress",
                is_progress=True,
            )
        progress_entries = [e for e in console._buffer if e["is_progress"]]
        assert len(progress_entries) == 1, (
            f"진행 틱 4개가 {len(progress_entries)}줄로 남았다 — 제자리 갱신이 안 된다"
        )


# ── 결함 B: 게이지가 후퇴한다 ─────────────────────────────────────────────


class TestGaugeNeverGoesBackwards:
    """[사용자 지적 2] 99%에서 82%로 되돌아가지 않는다.

    [근본] yt-dlp이 401(영상) + 251(오디오)을 **순차** 받는다. 파일마다
    total이 달라(679.44MiB vs 9.73MiB) 파일별 `done/total`은 두 번째
    파일에서 0부터 다시 시작한다. 실제로 줄지 않았는데 **표현**이 틀렸다.

    [해법] `batch_percent()` — 이전 파일이 있다는 건 그 파일이 끝났다는
    증거이므로 prev_done을 prev_total로 정규화한다. 99.0% → 99.7%.
    """

    def test_second_stream_does_not_reset_the_gauge(self, monkeypatch):
        """실제 호출부(`emit_progress_tick`)가 단조 증가를 보장한다."""
        clock = _ticks(4)
        monkeypatch.setattr(pe.time, "monotonic", lambda: next(clock))
        seen = _events(monkeypatch, pe)
        ctx = _dl_ctx()

        # f401(영상) 완료 직전
        pe.emit_progress_tick(ctx, {
            "filename": "/tmp/a.f401.mp4",
            "downloaded_bytes": 674, "total_bytes": 679.44,
        })
        # f251(오디오)로 전환 — 9.73MiB 중 8.0 received
        pe.emit_progress_tick(ctx, {
            "filename": "/tmp/a.f251.webm",
            "downloaded_bytes": 8.0, "total_bytes": 9.73,
        })

        pcts = _pcts(seen)
        assert len(pcts) == 2, f"진행 틱 2개를 기대했으나 {len(pcts)}개: {pcts}"
        assert pcts[0] == pytest.approx(99.2, abs=0.5), (
            f"첫 파일 진행률이 이상하다: {pcts[0]:.1f}% (99.2% 기대)"
        )
        assert pcts[1] == pytest.approx(99.7, abs=0.5), (
            f"두 번째 파일 정규화가 안 됐다: {pcts[1]:.1f}% (99.7% 기대)"
        )

    def test_normalizer_itself_uses_previous_file(self):
        """[상호 마스킹 차단] 정규화 단위를 **직접** 검증한다.

        [왜 이 테스트가 반드시 필요한가 — 실측]
        `emit_progress_tick` 경유 테스트만으로는 두 해법을 구분할 수 없다.
        정규화(`batch_percent(prev=…)`)를 죽이고 **클램프**(`max(…, _last_pct)`)
        만 남겨도 후퇴는 막힌다 — 게이지가 99.2에서 멈출 뿐이라
        "후퇴하지 않는다"는 단언은 그대로 통과한다.
        즉 두 해법이 **상호 가리고** 있어서 각각의 회귀를 못 잡는다.

        그래서 여기서는 클램프가 **없는** `_normalized_pct`를 직접 호출해
        "정규화만으로" 단조 증가가 성립하는지 본다.
        `_last_pct`는 0(시작값)이므로 클램프는 개입하지 않는다.
        """
        ctx = _dl_ctx(_prev_file="/tmp/a.f401.mp4", _prev_bytes=(674.0, 679.44))

        # 파일 전환 → prev를 누적 분모에 넣어야 99.7%가 된다.
        pct = pe._normalized_pct(ctx, 8.0, 9.73, "/tmp/a.f251.webm")
        assert pct == pytest.approx(99.7, abs=0.5), (
            f"파일 전환 정규화가 동작하지 않는다: {pct:.1f}% (99.7% 기대). "
            "prev를 무시하면 82.2%다 — 클램프가 가려서 경로 테스트는 통과한다."
        )

    def test_same_file_does_not_double_count(self):
        """[경계] 같은 파일이면 prev를 넣지 않는다 — 이중 계상 방지.

        파일이 안 바뀌었는데 prev까지 더하면 분모가 679.44+679.44로 늘어나
        게이지가 실제보다 **높게** 표시된다(99.2% → 99.6%). 오버리포트는
        후퇴보다 조용히 나쁘다 — 사용자는 100%에 가까워졌다고 오해한다.

        [허용 오차를 좁게 둔다] 99.2 ± 0.5면 이중 계상값 99.6이 **통과**해 버린다
        (99.2+0.5 = 99.7 > 99.6). 그래서 ±0.1로 조인다. 순수 계산값이 99.2 근처에
        안착하므로 99.1~99.3 범위가 된다.
        """
        ctx = _dl_ctx(_prev_file="/tmp/a.f401.mp4", _prev_bytes=(674.0, 679.44))

        pct = pe._normalized_pct(ctx, 674.0, 679.44, "/tmp/a.f401.mp4")
        assert pct == pytest.approx(99.2, abs=0.1), (
            f"같은 파일에 prev가 누적됐다: {pct:.1f}% (99.2% 기대) — 이중 계상"
        )

    def test_denominator_accumulates_across_ticks(self):
        """[P7 개정] 타겟 내 스트림 전환은 합산 + 비행 중 99.9 상한.

        100은 finished 확정 틱이 찍는다. 타겟 전환 리셋은 별도 테스트.
        """
        ctx = _dl_ctx()
        got = []
        for done, total, fn in [
            (50.0, 100.0, "/tmp/a.f401.mp4"),
            (100.0, 100.0, "/tmp/a.f401.mp4"),
            (0.0, 200.0, "/tmp/a.f251.webm"),
            (100.0, 200.0, "/tmp/a.f251.webm"),
            (200.0, 200.0, "/tmp/a.f251.webm"),
        ]:
            got.append(pe._normalized_pct(ctx, done, total, fn))
            ctx._last_pct = got[-1]
        assert got[0] == 50.0
        assert got[1] == 99.9
        assert got[2] == 99.9
        assert got[4] == 99.9
        assert all(b >= a for a, b in zip(got, got[1:]))

    def test_never_decreases_even_with_inconsistent_totals(self, monkeypatch):
        """[방어 + E-2] total이 흔들려도 마지막 값보다 낮아지지 않는다.

        yt-dlp이 `total_bytes` → `total_bytes_estimate`로 넘어가면 분모가
        갑자기 바뀐다. 순수 계산만으로는 이 경우를 못 막는다.
        [E-2] 정규화 결과가 표시와 동일하면(80% → 80%) 두 번째 틱은
        발행되지 않고 1회로 합쳐진다 — 후퇴 관측 자체가 없다.
        정규화 수학 자체는 `test_normalizer_itself_uses_previous_file`이 직접 커버.
        """
        clock = _ticks(4)
        monkeypatch.setattr(pe.time, "monotonic", lambda: next(clock))
        seen = _events(monkeypatch, pe)
        ctx = _dl_ctx()

        # 분모가 100 → 900으로 늘어나면 done은 그대로인데 %는 급락한다.
        pe.emit_progress_tick(ctx, {
            "filename": "/tmp/a.f401.mp4",
            "downloaded_bytes": 80, "total_bytes": 100,
        })
        pe.emit_progress_tick(ctx, {
            "filename": "/tmp/a.f401.mp4",
            "downloaded_bytes": 80, "total_bytes": 900,
        })

        pcts = _pcts(seen)
        assert pcts == [80.0], f"동내용 합침 실패: {pcts}"

    def test_no_previous_file_keeps_single_file_math(self, monkeypatch):
        """[무회귀] 파일 1개면 순수 done/total — 게이지가 억지로 올라가지 않는다."""
        clock = _ticks(2)
        monkeypatch.setattr(pe.time, "monotonic", lambda: next(clock))
        seen = _events(monkeypatch, pe)
        ctx = _dl_ctx()

        pe.emit_progress_tick(ctx, {
            "filename": "/tmp/only.mp4",
            "downloaded_bytes": 50, "total_bytes": 100,
        })

        pcts = _pcts(seen)
        assert pcts == [50.0], f"단일 파일 진행률이 바뀌었다: {pcts}"


# ── 결함 C: 실패한 배치가 100% 게이지를 찍는다 ───────────────────────────


class TestFailedBatchHasNoGauge:
    """[사용자 지적 3] FAIL인데 100% 바가 나가지 않는다.

    [왜] 100% 게이지는 "이 배치는 끝까지 성공했다"의 증거다. FAIL/ABORT
    행에 붙으면 사용자는 성공으로 읽는다. 결론 라인은 `batch done
    (success: 0, fail: 1)` 자체로 충분하다.
    """

    @pytest.mark.parametrize("kind,total,failed,ok,canceled", [
        ("fail", 1, [("https://x", AnalysisError(ErrorCode.DOWNLOAD_FAILED, "boom"))], 0, False),
        ("abort", 1, [], 0, True),
        ("warn", 2, [("https://x", AnalysisError(ErrorCode.DOWNLOAD_FAILED, "boom"))], 1, False),
    ])
    def test_non_success_terminal_state_has_no_gauge(
        self, monkeypatch, kind, total, failed, ok, canceled,
    ):
        seen = []
        monkeypatch.setattr(raw_log, "raw", lambda tag, ev, **kw: seen.append(ev))
        ctx = _dl_ctx(state={"canceled": canceled, "skip": False})

        finalizer.finalize(ctx, total, failed, ok)

        terminal = [e for e in seen if "batch done" in (e.msg or "")]
        assert terminal, "결론 라인이 없다"
        line = terminal[-1]
        assert line.pct is None, (
            f"{kind} 배치가 pct={line.pct}을 찍었다 — 실패인데 100% 게이지가 보인다"
        )
        assert line.bar_frac is None, (
            f"{kind} 배치가 bar_frac={line.bar_frac}을 찍었다 — 실패인데 바가 채워진다"
        )

    def test_successful_batch_has_no_gauge(self, monkeypatch):
        """[2026-10-07 사용자 결정] 결론 줄은 카운트만 — DONE도 게이지 없음.
        진행 바는 진행 슬롯(HUD)의 것이지 결론 행의 것이 아니다."""
        seen = []
        monkeypatch.setattr(raw_log, "raw", lambda tag, ev, **kw: seen.append(ev))
        ctx = _dl_ctx()

        finalizer.finalize(ctx, 2, [], 2)

        line = [e for e in seen if "batch done" in (e.msg or "")][-1]
        assert line.status == "DONE"
        assert line.pct is None
        assert line.bar_frac is None

    def test_failure_keeps_summary_text(self, monkeypatch):
        """게이지를 지워도 카운트 요약은 남는다 — 정보 손실이 아니다."""
        seen = []
        monkeypatch.setattr(raw_log, "raw", lambda tag, ev, **kw: seen.append(ev))
        ctx = _dl_ctx()

        finalizer.finalize(ctx, 1, [("https://x", AnalysisError(ErrorCode.DOWNLOAD_FAILED, "boom"))], 0)

        line = [e for e in seen if "batch done" in (e.msg or "")][-1]
        assert line.msg == "[abcDEFghijk] batch done (success: 0, fail: 1)"
        assert line.is_error is True


class TestSingleTargetConclusionShownOnTui:
    """[P6 개정] 개별 제목줄이 F12로 내려가 결론이 유일한 마감 줄이다.

    구 규칙(단일 결론 F12)의 전제(개별줄 존재)가 사라졌으므로 뒤집는다.
    F12·파일 기록은 유지.
    """

    def _conclusion_kw(self, monkeypatch, total, failed, ok, canceled=False):
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        calls = []
        monkeypatch.setattr(
            raw_log, "raw", lambda tag, ev, **kw: calls.append((ev, kw)))
        ctx = _dl_ctx(state={"canceled": canceled, "skip": False})
        finalizer.finalize(ctx, total, failed, ok)
        line = [(e, kw) for e, kw in calls if "batch done" in (e.msg or "")]
        assert line, "결론 이벤트 자체가 사라졌다 (F12 기록 유지 위반)"
        return line[-1]

    def test_single_fail_goes_to_tui(self, monkeypatch):
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        _, kw = self._conclusion_kw(
            monkeypatch, 1,
            [("https://x", AnalysisError(ErrorCode.DOWNLOAD_FAILED, "boom"))], 0)
        assert kw.get("to_tui") is True

    def test_single_success_goes_to_f12_only(self, monkeypatch):
        _, kw = self._conclusion_kw(monkeypatch, 1, [], 1)
        assert kw.get("to_tui") is True

    def test_multi_target_stays_on_tui(self, monkeypatch):
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )

        _, kw = self._conclusion_kw(
            monkeypatch, 2,
            [("https://x", AnalysisError(ErrorCode.DOWNLOAD_FAILED, "boom"))], 1)
        assert kw.get("to_tui") is True

    def test_abort_stays_on_tui(self, monkeypatch):
        """단일 취소 결론도 TUI — 개별줄 강등 후 유일 마감줄이다."""
        _, kw = self._conclusion_kw(monkeypatch, 1, [], 0, canceled=True)
        assert kw.get("to_tui") is True


# ── 결함 D: progress_tick 하트비트가 F12에 쌓인다 ─────────────────────────


class TestProgressHeartbeatStaysOutOfF12:
    """`to_tui=False`는 TUI만 막는다. F12 필터는 `is_progress`다.

    HANDOVER §47: "`is_progress=True` 이벤트는 F12 구독자·`full_events`
    링·`log_history` 어디에도 적재하지 않는다."

    `emit_progress_tick`의 하트비트는 이 플래그를 세우지 않아 `_dispatch`의
    `to_f12 = not is_progress`가 True가 되고 그대로 F12에 쌓였다.
    """

    def test_heartbeat_is_excluded_from_f12(self, monkeypatch):
        disp = raw_log._dispatcher
        seen: list = []
        with disp._lock:
            disp._full_subs.clear()
            disp._full_subs.append(lambda ev, is_status: seen.append(ev))
        try:
            pe.emit_progress_tick(
                _dl_ctx(), {"downloaded_bytes": 5, "total_bytes": 10},
            )
            raw_log.flush(timeout=1.0)
        finally:
            with disp._lock:
                disp._full_subs.clear()
                disp._full_events.clear()

        assert not any(
            str(getattr(e, "msg", "")) == "progress_tick" for e in seen
        ), (
            "progress_tick 하트비트가 F12에 도달했다 — is_progress 플래그가 없다"
        )


class TestFilterActuallyBlocks:
    """[무효 테스트 방지] 필터가 **항상** 막고 있으면 위 테스트는 무조건 통과한다.

    1단계에서 이 반증이 누락돼 필터가 죽은 채 테스트만 green이었다.
    """

    def test_non_progress_reaches_f12(self):
        disp = raw_log._dispatcher
        seen: list = []
        with disp._lock:
            disp._full_subs.clear()
            disp._full_subs.append(lambda ev, is_status: seen.append(ev))
        try:
            disp._dispatch(
                LogEvent(stage="DL", status="FAIL", scope="YTDL",
                         msg="download failed", is_progress=False),
                to_tui=True,
            )
        finally:
            with disp._lock:
                disp._full_subs.clear()
                disp._full_events.clear()

        assert any("download failed" in str(e.msg) for e in seen), (
            "is_progress=False인데도 F12에 안 들어갔다 — 필터가 항상 막고 있다. "
            "위 테스트는 무효하다(무조건 통과)."
        )


# ── S1: 틱은 1블록만 고친다 ──────────────────────────────────────────────


def _s_console(n=50):
    from minint.ui.log_console import ConciseLogConsole

    con = ConciseLogConsole()
    for i in range(n):
        con.append(f"line {i:03d}", False, False, None, True)
    return con


def _s_tick(con, cid, msg):
    con.append(msg, False, False, None, True,
               component_id=cid, is_progress=True)


def _doc_text(con):
    return "\n".join(con.text_lines())


def test_surgical_matches_reflow():
    """S1 — 틱 경로 결정적 — 동일 입력은 동일 행 (단일 렌더 출처)."""
    a, b = _s_console(), _s_console()
    for pct in ("10%", "42%", "99%", "done"):
        _s_tick(a, "bar", f"DL bar {pct}")
        _s_tick(b, "bar", f"DL bar {pct}")
    assert _doc_text(a) == _doc_text(b)
    assert a.view.model().rowCount() == b.view.model().rowCount()
    assert _doc_text(a).count("DL bar done") == 1


def test_newline_msg_falls_back_to_reflow(monkeypatch):
    """S1 — 개행 msg는 행 교체 (블록 경계 보존)."""
    con = _s_console()
    _s_tick(con, "bar", "DL bar ok")
    n0 = con.view.model().rowCount()
    _s_tick(con, "bar", "DL bar ok2")
    assert con.view.model().rowCount() == n0, "두 번째 틱은 제자리여야 한다"
    con.append("a\nb", False, False, None, True,
               component_id="bar", is_progress=True)
    from minint.ui.log_row_view import ROW_ROLE

    m = con.view.model()
    bar_rows = [m.data(m.index(i, 0), ROW_ROLE).text
                for i in range(m.rowCount())
                if m.data(m.index(i, 0), ROW_ROLE).component_id == "bar"]
    assert bar_rows == ["a", "b"]


def test_eviction_repairs_progress_index():
    """S1 — maxlen 추방 때 인덱스 동반 이동 (장시간 세션 덮쓰기 방지)."""
    from collections import deque

    con = _s_console(0)
    con._buffer = deque(maxlen=8)
    for i in range(8):
        con.append(f"line {i}", False, False, None, True)
    _s_tick(con, "bar", "DL bar v1")
    _s_tick(con, "bar", "DL bar v2")
    con.reflow()  # 버퍼 진실과 화면 대조 — 어긋나면 여기서 드러난다
    text = _doc_text(con)
    assert text.count("DL bar v2") == 1
    assert "DL bar v1" not in text
    assert "line 7" not in text or text.count("line 7") == 1


def test_close_repairs_other_component():
    """S1 — 슬롯 제거 후 남은 컴포넌트 틱이 제자리를 맞춘다."""
    con = _s_console()
    _s_tick(con, "bar", "DL bar 10%")
    _s_tick(con, "batch", "batch 1/3")
    assert con.clear_component("bar") is True
    _s_tick(con, "batch", "batch 2/3")
    con.reflow()
    text = _doc_text(con)
    assert "batch 2/3" in text and "batch 1/3" not in text
    assert "DL bar" not in text


def test_tick_cost_bounded_at_4000():
    """S1 — 4000줄 버퍼 틱 100ms 상한 (reflow 실측 242ms 대비)."""
    import time

    con = _s_console(4000)
    _s_tick(con, "bar", "DL bar 1%")
    t0 = time.perf_counter()
    for _ in range(5):
        _s_tick(con, "bar", "DL bar 2%")
    dt = (time.perf_counter() - t0) / 5 * 1000
    assert dt < 100, f"틱 {dt:.1f}ms — surgical이 안 탔다"
