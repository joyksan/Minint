"""Bug 2 계약의 이관 — HLS 프래그먼트 진행을 완료로 오인하지 않는다.

[ADR-018 — 판정 수단을 바꿨다, 의도는 그대로]
Bug 2의 진짜 문제는 **"100%인데 완료가 아닌 라인이 존재한다"**는 것이었다.
    [download] 100.0% of ~ 1.91GiB ... ETA 00:01 (frag 1157/1158)
이 라인은 바가 가득 찼지만 미완이다. 종전 해법은 문자열 정규식
(`_DONE_RE`)에 `frag` 부정을 넣는 것이었다.

[왜 정규식을 버렸나]
문자열 모양은 yt-dlp의 **출력 형식**에 묶인다. 형식이 바뀌면 판정이 조용히
틀리고(또는 과잉으로 잡고) 아무도 모른다. 게다가 같은 정보를 두 경로가
흐르게 되어 판정이 두 개가 된다(ADR-013 §12-48).

[새 해법 — yt-dlp 신호]
완료 여부를 문자열에서 읽지 않고 **yt-dlp가 준 `d["status"]`**로 읽는다.
    "downloading" → 진행 (frag 1157/1158이어도 진행이다)
    "finished"    → 완료
HLS 프래그먼트 라인은 yt-dlp가 `downloading`으로 준다. 문자열이 100%여도
상관없다. **문자열과 무관하게 정확하다** — 이것이 이 테스트가 지금 지키는 것.
"""
from minint.pipeline.progress_emitter_service import hook


class _Ctx:
    """`hook`이 요구하는 최소 인터페이스."""

    def __init__(self):
        self.current_file = ""
        self._last_pct = 0.0
        self._prev_file = None
        self._prev_bytes = (0.0, 0.0)
        self._last_tick_t = 0.0
        self._pp_last_file = None
        self.speed_win = None


class TestYtdlpSignalIsTheOnlyJudge:
    """완료 판정은 yt-dlp의 `status`다 — 문자열이 아니다."""

    def test_downloading_is_progress_even_at_100_percent(self):
        """HLS 프래그먼트: 바는 100%지만 yt-dlp는 downloading이라 진행이다.

        [Bug 2의 원래 재현] 이 라인이 완료로 분류됐다. 정규식이 아니라
        **신호**로 판정하므로 문자열 모양과 무관하게 정확하다.
        """
        captured = []
        ctx = _Ctx()
        ctx.speed_win = type("SW", (), {"add": lambda s, v: None,
                                        "speed": lambda s: 0.0,
                                        "reset": lambda s: None})()

        import minint.foundation.diagnostics.raw_log_handler as raw_log

        orig = raw_log.raw
        raw_log.raw = lambda *a, **k: captured.append(k)
        try:
            hook(ctx, {
                "status": "downloading",
                "downloaded_bytes": 1157,
                "total_bytes": 1158,
                "filename": "video.mp4",
            })
        finally:
            raw_log.raw = orig

        # 진행으로 발행됐어야 한다 (is_progress=True)
        assert any(k.get("is_progress") for k in captured), (
            "downloading이 진행으로 발행되지 않았다 — 바이트 수와 무관해야 한다"
        )

    def test_finished_hundred_tick_targets_bar_slot(self):
        """[P7 개정] finished 확정 100 틱은 바 슬롯으로 — 완료 기록은 별도 F12줄."""
        from minint.pipeline import progress_emitter_service as pe_mod

        captured = []
        ctx = _Ctx()
        ctx.speed_win = type("SW", (), {"add": lambda s, v: None,
                                        "speed": lambda s: 0.0,
                                        "reset": lambda s: None})()

        import minint.foundation.diagnostics.raw_log_handler as raw_log

        orig = raw_log.raw
        raw_log.raw = lambda *a, **k: captured.append(k)
        try:
            hook(ctx, {
                "status": "finished",
                "downloaded_bytes": 1158,
                "total_bytes": 1158,
                "filename": "video.mp4",
            })
        finally:
            raw_log.raw = orig

        ticks = [k for k in captured if k.get("component_id") == pe_mod._DL_PROGRESS_ID]
        assert ticks, "100 확정 틱이 바 슬롯에 없음"
        # 완료 기록(F12)은 진행 플래그 없이 별도 발행된다
        assert any(not k.get("is_progress") for k in captured), (
            "완료 기록이 F12에서 사라졌다"
        )

    def test_byte_count_does_not_affect_verdict(self):
        """바이트 수가 100%여도 판정은 `status`만 따른다.

        [핵심] pct·바이트는 **표시값**이고 판정 근거가 아니다.
        `pct=100`이 실패에도 붙는다는 사실(ADR-018)이 이 계약을 증명한다.
        """
        for downloaded, total in ((1157, 1158), (1158, 1158)):
            captured = []
            ctx = _Ctx()
            ctx.speed_win = type("SW", (), {"add": lambda s, v: None,
                                            "speed": lambda s: 0.0,
                                            "reset": lambda s: None})()
            import minint.foundation.diagnostics.raw_log_handler as raw_log

            orig = raw_log.raw
            raw_log.raw = lambda *a, _cap=captured, **k: _cap.append(k)
            try:
                hook(ctx, {
                    "status": "downloading",
                    "downloaded_bytes": downloaded,
                    "total_bytes": total,
                    "filename": "v.mp4",
                })
            finally:
                raw_log.raw = orig

            assert any(k.get("is_progress") for k in captured), (
                f"{downloaded}/{total} — 바이트 수에 따라 판정이 바뀌었다"
            )


class TestLoggerIsNotAVerdictSource:
    """로거(문자열) 경로는 더 이상 판정하지 않는다 — 경합 제거."""

    def test_logger_never_classifies_progress(self):
        """`_is_progress`는 항상 False — 진행 판정을 하지 않는다."""
        from minint.infra.ytdlp.logger_bridge import YtLoggerBridge

        for line in (
            "[download]  42.0% of 1.91GiB at 10MiB/s",
            "[download] 100% of    1.91GiB in 00:01:43 at 18.82MiB/s",
            "[download] 100.0% of ~ 1.91GiB ETA 00:01 (frag 1157/1158)",
        ):
            assert YtLoggerBridge._is_progress(line) is False, (
                f"로거가 진행을 판정했다: {line!r} — 판정이 두 개가 된다"
            )

    def test_emit_progress_is_dead(self):
        """진행 재발행은 죽었다 — progress_hooks만 한다."""
        from minint.infra.ytdlp.logger_bridge import YtLoggerBridge

        bridge = YtLoggerBridge()
        try:
            bridge._emit_progress("[download] 42%")
        except NotImplementedError:
            return
        raise AssertionError(
            "_emit_progress가 살아있다 — 진행이 두 경로로 흐를 수 있다"
        )
