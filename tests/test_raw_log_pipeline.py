"""raw 버스 계약 — 배선 + 정보 손실 없음 (ADR-018).

[ADR-018이 확정한 것]
버스는 **판정하지 않는다.** 진행/완료의 유일한 SSOT는 yt-dlp의 신호다:
    progress_hooks     : d["status"] == "downloading" | "finished"
    postprocessor_hooks: d["status"] == "finished" (병합 완료)
`progress_emitter.hook`이 그것을 그대로 `is_progress`에 세운다. 버스는
`not event.is_progress`만 보고 F12 전달 여부를 정한다 — 전달일 뿐 판단이 아니다.

[왜 버스가 판정하면 안 되는가 — 실측]
`pct=100`은 완료가 아니다:
    executor.py:510  다운로드 **실패** → pct=100
    executor.py:520  "extracting..."     → pct=100
바이트·백분율은 **표시값**이고 성공/실패/다음단계를 구분하지 않는다.
버스가 "이게 완료인가"를 추측하면 실패를 성공으로 기록하게 된다.

[이 파일이 지키는 것]
    - 모든 동작이 버스를 지난다 (단일 진입)
    - is_progress=True는 F12를 적채우지 않는다 (yt-dlp이 준 플래그 그대로)
    - CLI/Network 원문은 판정 없이 F12에 남는다 (component_id 없음)
    - 버스/구독자 예외는 **증거를 남긴다** — 삼키되 버리지 않는다
"""
from chzzktube.core import raw_log_handler as raw_log
from chzzktube.core.log_event import LogEvent


class TestPipelineNeverLosesInfo:
    """F12는 최소 가공 — 정보 손실 없음."""

    def test_progress_excluded_from_f12(self, tmp_path, monkeypatch):
        """진행 하트비트는 F12를 적채우지 않는다 (기존 계약 유지)."""
        d = raw_log._RawDispatcher()
        got_full = []
        d.subscribe_full(lambda e: got_full.append(e))

        ev = LogEvent(stage="D", status="RUN", scope="F", msg="47%")
        ev.is_progress = True
        d._dispatch(ev, to_tui=True)

        assert got_full == [], "진행 하트비트가 F12에 들어갔다"

    def test_completion_after_progress_is_recorded(self, tmp_path, monkeypatch):
        """[핵심] 진행 → 완료 흐름에서 **결과가 F12에 남는다.**

        [왜 이게 제일 어려운가] 같은 component_id로
            "47.6/47.6 MB"(진행) → "ytdlp installed"(완료)
        가 오는 게 정상인데, 트래커는 "같은 대상의 재발"로 보고 완료 라인을
        갱신형으로 삼킬 수 있다. 그러면 F12에 **결과가 없다** —
        사고 났을 때 "무엇을 받았나"보다 "잘 끝났나"가 결정적이다.
        """
        d = raw_log._RawDispatcher()
        got_full = []
        d.subscribe_full(lambda e: got_full.append(e))

        prog = LogEvent(stage="D", status="RUN", scope="D", msg="47.6/47.6 MB")
        prog.component_id = "deps_node"
        prog.is_progress = True
        d._dispatch(prog, to_tui=True)

        done = LogEvent(stage="D", status="OK", scope="D", msg="ytdlp installed")
        done.component_id = "deps_node"
        d._dispatch(done, to_tui=True)

        assert len(got_full) == 1, f"완료 라인이 F12에서 사라졌다: {len(got_full)}건"
        assert got_full[0].msg == "ytdlp installed"

    def test_cli_output_never_downgraded(self, tmp_path, monkeypatch):
        """CLI 원문은 갱신형으로 삼혀지지 않는다 — component_id가 없다.

        [실측으로 잡은 사고] 종전에 tag·scope로 키를 대체했다가
        `$ 명령`과 `출력 6줄`이 같은 키로 나와 출력이 F12에서 사라졌다
        (test_v38_contracts가 실제로 깨졌다).
        """
        d = raw_log._RawDispatcher()
        got_full = []
        d.subscribe_full(lambda e: got_full.append(e))

        for line in ("$ yt-dlp --version", "2026.8.19", "line2", "line3"):
            ev = LogEvent(stage="DEPS", status="RUN", scope="CLI", msg=line)
            d._dispatch(ev, to_tui=False)  # component_id 없음

        assert len(got_full) == 4, (
            f"CLI 원문 {len(got_full)}/4건만 남았다 — 갱신형으로 잘못 삼켜졌다"
        )


class TestFailuresLeaveEvidence:
    """예외를 삼키되 **증거는 남긴다** — 진단 불능 금지."""

    def test_dispatch_failure_is_recorded(self, tmp_path, monkeypatch):
        """디스패치가 죽으면 파일에 남는다 (ADR-018의 핵심)."""
        from chzzktube.core import log_history_model as log_history

        recorded = []
        monkeypatch.setattr(
            log_history, "log",
            lambda body, level="INFO", **k: recorded.append((body, level)),
        )

        ev = LogEvent(stage="D", status="RUN", scope="F", msg="boom")
        raw_log._log_dispatch_failure(ev, RuntimeError("kaboom"))

        assert recorded, "디스패치 실패가 기록되지 않았다 — 그게 진단 불능"
        body, level = recorded[0]
        assert "DISPATCH FAILED" in body
        assert "kaboom" in body
        assert "boom" in body, "실패한 이벤트가 없다 (무엇이 죽었는지 모름)"

    def test_subscriber_failure_is_recorded(self, tmp_path, monkeypatch):
        """구독자 버그도 기록된다."""
        from chzzktube.core import log_history_model as log_history

        recorded = []
        monkeypatch.setattr(
            log_history, "log",
            lambda body, level="INFO", **k: recorded.append((body, level)),
        )
        raw_log._log_subscriber_failure("full subscriber", ValueError("bad"))

        assert recorded, "구독자 실패가 기록되지 않았다"
        assert "bad" in recorded[0][0]

    def test_one_bad_subscriber_does_not_block_others(self, tmp_path, monkeypatch):
        """구독자 하나가 죽어도 나머지는 받는다 (파이프라인 사양)."""
        from chzzktube.core import log_history_model as log_history

        monkeypatch.setattr(log_history, "log", lambda *a, **k: None)
        d = raw_log._RawDispatcher()
        good = []

        def bad(_e):
            raise RuntimeError("bad")

        d.subscribe_full(bad)
        d.subscribe_full(lambda e: good.append(e))
        d._dispatch(LogEvent(stage="S", status="OK", scope="X", msg="m"), to_tui=True)

        assert len(good) == 1, "한 구독자의 실패가 다른 구독자를 막았다"


class TestF12HoldsRawText:
    """F12는 원문을 보존한다 — 가공은 TUI만."""

    def test_detail_is_appended_to_file_log(self, tmp_path, monkeypatch):
        """detail(예외 원문)이 F12 파일에 붙는다 (P3-17 계약)."""
        from chzzktube.core import log_history_model as log_history

        written = []
        monkeypatch.setattr(
            log_history, "log", lambda body, level="INFO", **k: written.append(body)
        )

        ev = LogEvent(stage="A", status="FAIL", scope="YT", msg="download failed")
        ev.detail = "ERROR: unable to write metadata: [Errno 22]"

        raw_log._RawDispatcher()._dispatch(ev, to_tui=False)

        assert written, "F12 파일에 아무것도 안 남았다"
        assert "Errno 22" in written[0], (
            "예외 원문 detail이 F12에서 사라졌다 — 진단 불가"
        )
