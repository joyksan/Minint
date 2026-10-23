"""minint.control.startup_coordinator 단위 테스트 — 기동 시퀀스 게이트 로직."""
from typing import ClassVar
from unittest.mock import Mock

import pytest

from minint.control.startup_coordinator import StartupCoordinator
from minint.foundation.diagnostics.progress_bar import ProgressBar


@pytest.fixture
def coord():
    view = Mock()
    view.append_concise_log = Mock()
    view.add_concise_task_separator = Mock()
    view.update_ui_state = Mock()
    view._pot_provider_started = False
    view._prewarm_pending = False
    view._startup_completed = False
    return StartupCoordinator(view)


class TestReadyEmission:
    def test_ready_after_deps_and_pot(self, coord):
        """deps 정합 + POT prewarm + 수급 판정 종료로 READY 개방.

        [v4.0.0 Strict Serial Gateway] upgrade_done(수급 종료·대상 없음 확인)이
        게이트의 세 번째 입력이다 — 로컬 감사만으로는 열리지 않는다.
        """
        coord.report_deps(True, "deps ok")
        coord.report_upgrade(True, "")
        coord.report_pot(True, "ready")
        assert coord._ready_emitted is True

    def test_ready_not_emitted_before_pot(self, coord):
        """POT prewarm 전에는 READY 안 열림."""
        coord.report_deps(True, "deps ok")
        assert coord._ready_emitted is False

    def test_duplicate_pot_no_double_ready(self, coord):
        coord.report_deps(True, "deps ok")
        coord.report_pot(True, "ready")
        first = coord._ready_emitted
        coord.report_pot(True, "late")
        assert coord._ready_emitted == first  # 여전히 True, 중복 아님

    def test_ready_not_emitted_for_arbitrary_pot_success_message(self, coord):
        coord.report_deps(True, "deps ok")
        coord.report_pot(True, "prewarm staged")
        assert coord._ready_emitted is False

    def test_ready_after_prewarm_staged(self, coord):
        coord.report_deps(True, "deps ok")
        coord.report_upgrade(True, "")
        coord.report_pot(True, "ready")
        assert coord._ready_emitted is True

    def test_ready_after_pot_gate_ready_token(self, coord):
        # POTManager가 gate 완료 시 발행하는 "ready" 토큰으로 READY 개방
        coord.report_deps(True, "deps ok")
        coord.report_upgrade(True, "")
        coord.report_pot(True, "ready")
        assert coord._ready_emitted is True


class TestProgressBarMsgStandard:
    """[진행 규격 SSOT] 수급·update·heal이 **같은 ProgressBar**를 쓴다.

    [배경 — 실측 결함 2026-10-01]
    최초 수급 4종은 전부 `ProgressBar`로 진행 바가 떴다. 그런데 heal(update)
    경로는 진행 바가 **0건**이었다. 원인은 규격이 둘이었고, 하나가 죽어 있었다:
      ① 최초 수급: `ProgressBar` → `pct`/`bar_frac` 필드로 **바가 그려짐**
      ② heal:      `emit_component`(텍스트) → 바가 안 그려짐
    게다가 ②의 헬퍼는 **호출부가 없어** 정의만 남아 있었다(죽은 코드).
    사용자가 그대로 지적: "재수급 progress bar 가 배선이 안된거같은데?"

    [계약]
    - 진행 바는 `ProgressBar`(ui/progress_bar.py)가 유일한 정본이다.
    - msg는 **상태 토큰**만 쓴다. 수치(%·MB·속도)는 필드가 담당한다.
      소비자가 표기로 추측하지 않게(§12-48).
    """

    # 최초 수급이 이미 쓰던 토큰 — 여기가 표준이다
    TOKENS: ClassVar[set[str]] = {"starting", "downloading...", "verifying", "completed", "failed"}

    def test_progress_tokens_are_the_standard(self):
        seen = []
        bar = ProgressBar(component="probe", log_func=seen.append)
        bar.start()
        bar.update(50, 100)
        bar.phase("verifying")
        bar.finish("completed")
        msgs = [str(e.msg) for e in seen]
        assert set(msgs) <= self.TOKENS, (
            f"표준 밖 토큰이 있다: {set(msgs) - self.TOKENS} (전체 {msgs})"
        )
        # 수치가 문구에 섞이면 안 된다 — 필드가 그린다
        for m in msgs:
            assert "%" not in m and "MB" not in m, (
                f"msg에 수치가 섞였다 (필드의 몫): {m!r}"
            )

    def test_phase_keeps_progress_and_bar_geometry(self):
        """`phase()`는 같은 바를 이어받는다 — 새 행이 아니다."""
        seen = []
        bar = ProgressBar(component="probe", log_func=seen.append)
        bar.start()
        bar.update(50, 100)
        seen.clear()
        bar.phase("verifying")
        assert len(seen) == 1
        ev = seen[0]
        assert str(ev.msg) == "verifying"
        # 진행률이 0으로 리셋되면 안 된다 (이전 단계의 값을 유지)
        assert ev.pct == 50, f"phase()가 진행률을 리셋했다: {ev.pct}"
        assert 0.4 < ev.bar_frac < 0.6, (
            f"bar_frac가 실제 비율이 아니다: {ev.bar_frac} (0.5여야 함)"
        )

    def test_finish_is_terminal(self):
        """완료 뒤에는 phase/update가 침묵한다 (100%에서 멈춘 채 흔들리지 않음)."""
        seen = []
        bar = ProgressBar(component="probe", log_func=seen.append)
        bar.start()
        bar.update(100, 100)
        bar.finish("completed")
        seen.clear()
        bar.phase("verifying")
        bar.update(10, 100)
        assert seen == [], f"완료된 바가 다시 발행된다: {seen}"

    def test_heal_uses_progress_bar_not_bare_text(self):
        """heal(ffmpeg 수급)은 `ProgressBar`를 써야 한다 — 별도 규격 금지."""
        from minint.infra import components_registry as components

        # 1. components_registry가 정본 ProgressBar를 사용하는지 런타임 객체 검증
        assert components.ProgressBar is ProgressBar

        # 2. 레거시 단독 진행 헬퍼가 모듈에 존재하지 않는지 런타임 속성 검증
        assert not hasattr(components, "_ffmpeg_progress_event"), (
            "heal 전용 진행 헬퍼가 다시 생겼다 — ProgressBar가 유일한 정본이다"
        )
        assert not hasattr(components, "_ffmpeg_done_event")

        # 3. ffmpeg 컴포넌트 실객체 생성 및 이벤트 규격 실질 검증 (§3-37)
        seen = []
        bar = ProgressBar(component="ffmpeg", log_func=seen.append)
        bar.start()
        bar.update(500, 1000)
        bar.phase("verifying")
        bar.finish("completed")

        assert len(seen) >= 3
        # 모든 이벤트의 컴포넌트/스코프가 FFMPEG 표준 준수
        for ev in seen:
            assert ev.scope == "FFMPEG"
            assert ev.stage == "DEPS"
            assert str(ev.msg) in self.TOKENS

        # 단계별 토큰 및 기하구조 검증
        tokens = [str(ev.msg) for ev in seen]
        assert "starting" in tokens
        assert "verifying" in tokens
        assert "completed" in tokens

        terminal_ev = seen[-1]
        assert terminal_ev.pct == 100
        assert terminal_ev.bar_frac == 1.0
        assert terminal_ev.is_status is False  # 완료 시 TUI 상태줄 덮어쓰기 방지 계약
    def test_download_reports_progress_bytes(self, tmp_path):
        """다운로드는 바이트 진행을 호출자에게 알린다 (무음 10초 금지)."""
        # 실행 기반 검증: 살아있는 수급 경로(ParallelDownloader)가
        # Content-Length를 읽고 progress_cb로 바이트 진행을 알리는지 실측.
        import asyncio
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        from minint.infra.provisioning.downloader import (
            DownloadTask,
            ParallelDownloader,
        )

        payload = b"x" * 65536

        class _H(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), _H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            seen = []
            dl = ParallelDownloader(
                progress_cb=lambda c, d, t, s, e: seen.append((d, t))
            )
            res = asyncio.run(
                dl.download_all([
                    DownloadTask(
                        component="t",
                        url=f"http://127.0.0.1:{srv.server_port}/f",
                        dest=tmp_path / "f.bin",
                    )
                ])
            )
        finally:
            srv.shutdown()
        assert res[0].success, f"다운로드 실패: {res[0]}"
        assert seen, "progress_cb가 한 번도 불리지 않았다 (무음 다운로드)"
        assert seen[-1][0] >= len(payload), f"바이트 미달: {seen[-1]}"


class TestMissingWarnPropagation:
    """[누락 고지 — 상위 전파 2026-10-01]

    [사용자 지적] "의존성 모듈 누락 감지되면 warn 로그 한줄과 함께 문제의
    의존성 이름 missing 어쩌구 출력되었던거 같은데 회귀로 사라진듯? heal 의존성
    수급 전에 버전 헤드로그 아래 한줄 떠야됨" + "warn 경고 로그는 주황색이었음"

    [실측 회귀의 정체 — 두 가지가 겹쳐 있었다]
      ① 감지 지점이 표기를 직접 만들었다. `_note("ffmpeg missing — restoring",
         True)`는 `status="OK"`(stage=POT)라 **주황색이 아니었다**.
      ② 그 `_note`에는 `component_id`가 없어 `_note`의 TUI 게이트에 막혀
         **TUI에 아예 안 떴다**(캡처 실측: 헤드로그 다음이 곧 진행 바).

    [계약]
      - 감지 지점(워커)은 **이름만** 알린다(`missing` 리스트 / 시그널).
      - 표준 WARN 문구는 **StartupCoordinator 한 곳에서** 만든다.
        기동 신호(누락/READY/pot 상태)의 표기가 같은 계층에 모인다.
      - 순서: 헤드로그 → 누락 WARN → heal 진행 바 → READY.
        그래서 감지와 heal이 **분리**되어야 한다(같은 함수면 WARN이 바 뒤에 온다).
    """

    ORDER: ClassVar[list[str]] = ["header", "missing_warn", "heal_bar", "ready"]

    def _all_missing(self, monkeypatch):
        """네 의존성 전부 누락 + 방출 포획 — 감지 전용 픽스처."""
        from minint.control import pot_coordinator as pot
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        worker = pot._POTWorker(mode="prewarm")
        monkeypatch.setattr(
            "minint.infra.node_provider_service.node_exe", lambda *a, **k: None)
        monkeypatch.setattr(
            "minint.infra.ytdlp.inprocess.package_entry", lambda: None)
        monkeypatch.setattr(
            "minint.infra.components_registry.ffmpeg_exe", lambda: None)
        monkeypatch.setattr(
            "minint.infra.pot_server_service.built_server_js", lambda: None)
        monkeypatch.setattr(
            "minint.infra.pot_server_service.bgutil_source_present",
            lambda: False)
        seen = []
        monkeypatch.setattr(
            raw_log, "raw", lambda *a, **k: seen.append((a, k)))
        return worker, seen

    def test_worker_detects_but_does_not_warn(self, monkeypatch):
        """[행위] 워커는 감지만 한다 — WARN 문구를 직접 내면 안 된다."""
        worker, seen = self._all_missing(monkeypatch)
        worker._detect_missing()
        assert sorted(worker.missing) == ["bgutil", "ffmpeg", "node", "ytdlp"]
        assert seen == [], f"감지 지점이 문구를 만들었다: {seen!r}"

    def test_detect_runs_before_heal(self, monkeypatch):
        """[행위] 감지와 heal은 분리돼 순서대로 돈다 — WARN이 바보다 먼저."""
        from types import SimpleNamespace

        from minint.control import pot_coordinator as pot
        from minint.infra.provisioning import pot_provisioner as pot_prov

        worker = pot._POTWorker(mode="prewarm")
        order = []
        monkeypatch.setattr(
            worker, "_detect_missing", lambda: order.append("detect"))
        monkeypatch.setattr(
            worker, "_heal_missing", lambda: order.append("heal"))
        monkeypatch.setattr(
            worker, "_collect_env_summary", lambda: "stub")
        monkeypatch.setattr(
            "minint.infra.pot_server_service.probe_server",
            lambda *a, **k: SimpleNamespace(
                reachable=False, state=SimpleNamespace(value="down")))
        monkeypatch.setattr(
            "minint.infra.pot_server_service.latest_server_ver",
            lambda: "v9.9.9")
        monkeypatch.setattr(
            "minint.infra.pot_server_service.server_installed_ver",
            lambda: None)
        monkeypatch.setattr(
            "minint.infra.pot_server_service.built_server_js",
            lambda: "/tmp/x/main.js")
        monkeypatch.setattr(
            pot_prov, "POTProvisioner",
            lambda *a, **k: SimpleNamespace(
                ensure=lambda *a, **k: SimpleNamespace(
                    success=True, error=None)))
        worker.run()
        assert order == ["detect", "heal"], (
            f"감지와 heal이 한 함수다 — WARN이 진행 바 뒤에 온다: {order}"
        )

    def test_coordinator_owns_warn_text(self, monkeypatch):
        """[행위] 표준 WARN 문구는 StartupCoordinator가 낸다 (전 의존성)."""
        from unittest.mock import Mock

        import minint.control.startup_coordinator as sc

        for dep in StartupCoordinator._MISSING_LABEL:
            seen = []

            def _raw(tag, ev, _seen=seen, **kw):
                _seen.append((tag, ev, kw))

            monkeypatch.setattr(sc.raw_log, "raw", _raw)
            StartupCoordinator(Mock())._on_missing_detected([dep])
            assert seen, f"{dep}: 누락 WARN이 버스로 발행되지 않았다"
            _tag, ev, kw = seen[0]
            assert ev.status == "WARN", f"{dep}: 주황색 WARN이 아니다"
            assert dep in str(ev.msg), f"{dep}: 이름이 표기에 없다: {ev.msg!r}"
            assert kw.get("to_tui") is True, f"{dep}: TUI에서 숨겨진다"

    def test_missing_warn_reaches_tui_before_heal(self):
        """누락 WARN이 실제로 TUI로 나가며, heal보다 먼저 온다.

        [경로 주의] WARN은 `self._emit`이 아니라 **raw 버스**로 직접 나간다
        (표준 에러는 라벨링이 이미 끝난 LogEvent이므로 재포장하지 않는다).
        그래서 여기서는 버스 발행 인자를 관찰한다.
        """
        import minint.control.startup_coordinator as sc
        seen = []
        orig = sc.raw_log.raw
        sc.raw_log.raw = lambda tag, ev, **kw: seen.append((tag, ev, kw))
        try:
            coord = StartupCoordinator(Mock())
            coord._on_missing_detected(["ffmpeg"])
        finally:
            sc.raw_log.raw = orig
        assert seen, "누락 WARN이 버스로 발행되지 않았다"
        _tag, ev, kw = seen[0]
        assert ev.status == "WARN", f"주황색 WARN이 아니다: status={ev.status}"
        assert "ffmpeg" in str(ev.msg), f"의존성 이름이 표기에 없다: {ev.msg!r}"
        assert ev.component_id == "deps_ffmpeg", (
            f"WARN이 진행 슬롯과 다른 행이다 — §2.5 위반: {ev.component_id}"
        )
        assert kw.get("to_tui") is True, "누락 고지가 TUI에서 숨겨진다"

    def test_every_dependency_has_label(self):
        """의존성은 표가 없으면 임의 문구로 fell back 하지 않고, 표를 가져야 한다."""
        # 추가 의존성이 늘어도 표에 없으면 "xxx missing"으로 뭉개진다 —
        # 최소한 누락되지 않는다는 계약을 명시한다.
        for dep in ("ffmpeg", "node", "ytdlp", "bgutil"):
            assert dep in StartupCoordinator._MISSING_LABEL, f"{dep} 표기 없음"

    """[2026-10-01] 성공/실패 반환값은 **같은 종류**여야 한다.

    [배경 — 실측 결함]
    `ensure_ffmpeg()`가 성공 시 `None`을 돌려줬는데 두 heal 경로의 판정이
    서로 반대였다:
        prewarm: `if not ensure_ffmpeg(...)`  → `not None` == True → **실패로 오판**
        gate:    `if ensure_ffmpeg(...)`      → None은 falsy → 정상
    실측 로그에서 heal이 성공하고도 그 직후 `ffmpeg missing → check network`
    가 떴다. 사용자는 "복구가 실패했다"고 읽었다.

    [계약] 반환값은 항상 `FfmpegErr`. 소비자는 `is not FfmpegErr.OK`로만 분기한다.
    """

    def test_success_is_a_code_not_none(self):
        from minint.infra.components_registry import FfmpegErr
        assert FfmpegErr.OK is not None
        assert isinstance(FfmpegErr.OK, FfmpegErr)
        # OK는 truthy다 — falsy 판정(`if err:`)이 성공을 실패로 바꾸는 이유.
        assert bool(FfmpegErr.OK) is True

    def _heal_notes(self, monkeypatch, *, mode, missing):
        """heal 경로의 _note 기록을 돌려준다 — 성공 코드는 OK(truthy)."""
        from minint.control import pot_coordinator as pot
        from minint.infra import components_registry as components

        worker = pot._POTWorker(mode=mode)
        worker.missing = list(missing)
        notes = []
        monkeypatch.setattr(
            worker, "_note", lambda *a, **k: notes.append((a, k)))
        monkeypatch.setattr(
            pot, "_provision_ffmpeg_sync",
            lambda log_func: components.FfmpegErr.OK)
        return worker, notes

    @pytest.mark.parametrize("mode", ["prewarm", "gate"])
    def test_ok_is_read_as_success_on_both_heal_paths(
            self, monkeypatch, mode):
        """[행위] 성공 코드(OK, truthy)를 실패로 오판하지 않는다 (ADR-020).

        종전 `if not ensure_ffmpeg()`은 성공(None)을 실패로 읽어 heal 직후
        `ffmpeg missing → check network`를 띄웠다. 두 heal 경로(prewarm/
        gate)가 같은 계약을 공유해야 한다.
        """
        from types import SimpleNamespace

        worker, notes = self._heal_notes(
            monkeypatch, mode=mode, missing=["ffmpeg"])
        if mode == "gate":
            monkeypatch.setattr(worker, "_heal_missing", lambda: None)
            monkeypatch.setattr(
                "minint.infra.pot_server_service.probe_server",
                lambda *a, **k: SimpleNamespace(
                    reachable=False, state=SimpleNamespace(value="down")))
            monkeypatch.setattr(
                "minint.infra.pot_server_service.latest_server_ver",
                lambda: "v9.9.9")
            monkeypatch.setattr(
                "minint.infra.pot_server_service.server_installed_ver",
                lambda: None)
            monkeypatch.setattr(
                "minint.infra.pot_server_service.built_server_js",
                lambda: "/tmp/x/main.js")
            monkeypatch.setattr(
                "minint.infra.pot_server_service._spawn_existing",
                lambda *a, **k: object())
            worker._run()
        else:
            worker._heal_missing()

        events = [a[0] for a, _k in notes if a and hasattr(a[0], "msg")]
        assert not [e for e in events if getattr(e, "is_error", False)], (
            f"{mode}: OK를 실패로 읽었다: {[e.msg for e in events]}"
        )
        restored = [e for e in events if e.msg == "ffmpeg restored"]
        assert len(restored) == 1, (
            f"{mode}: 복구 마감이 없다: {[e.msg for e in events]}"
        )
        assert getattr(restored[0], "close_slot", False) is True
        assert all(len(a) <= 3 and not k.get("force_tui", False)
                   for a, k in notes), f"{mode}: 성공 문구가 force_tui를 탄다"


class TestForceUnlock:
    def test_force_unlock_emits_ready(self, coord):
        coord.report_ready(True, "ready (fallback timeout)")
        assert coord._ready_emitted is True


class TestReadyElevationOwnership:
    """[2026-10-01 구조 교정] READY 발행 권한은 상위 계층 단독이다.

    [배경 — 실측 결함]
    ffmpeg 바이너리를 지우고 앱을 띄우면 이 순서로 나왔다:
        00:49:01  SYS  OK  MAIN  environment ready     ← heal **전**
        00:49:0x  DEPS FFMP ffmpeg missing — restoring  ← heal **중**
        00:49:0x  DEPS FFMP ffmpeg restored            ← heal **후**
    "준비됐다"가 "복구 중"보다 앞에 있었다. 더 나쁜 것은 F12 요약이
    `ffmpeg not installed`를 고백하는데 TUI는 준비 완료를 알렸다는 점이다
    (표시와 근거가 서로 모순).

    [해법]
    하위 UpdateWorker는 deps 검사 **근거**(요약 문자열)만 보고하고,
    READY는 deps 시그널과 pot(prewarm=heal 포함) 시그널을 **둘 다** 받은
    StartupCoordinator가 단독으로 낸다.
    """

    def test_update_worker_does_not_emit_environment_ready(
            self, monkeypatch):
        """[행위] 하위 워커는 READY를 내지 않는다 — 근거만 올린다 (권한 단독)."""
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.infra import updater as infra_updater
        from minint.infra.provisioning.verdict import Gate
        from minint.workers.updater import UpdateWorker

        seen = []
        monkeypatch.setattr(
            raw_log, "raw", lambda tag, ev, **kw: seen.append((tag, ev)))
        rows = [(lbl, "OK", "v1", Gate.OK, "1")
                for lbl in ("ytdlp", "ffmpeg", "node", "bgutil", "pot")]
        monkeypatch.setattr(
            infra_updater, "check_deps", lambda log_func=None: list(rows))
        monkeypatch.setattr(infra_updater, "is_first_run", lambda: False)
        worker = UpdateWorker(check_updates=False)
        worker._do_check()
        texts = [str(getattr(ev, "msg", ev)) for _tag, ev in seen]
        assert "environment ready" not in texts, (
            f"UpdateWorker가 READY를 직접 발행한다: {texts}"
        )
        assert worker.env_summary, "판정 근거(summary)를 상위로 넘겨야 한다"

    def test_ready_waits_for_pot_signal(self, coord):
        """deps만 도착하고 heal(prewarm) 신호가 없으면 READY가 나오지 않는다."""
        coord.report_deps(True, "deps ok", summary="ffmpeg 7.1")
        coord.report_upgrade(True, "")
        assert coord._ready_emitted is False, (
            "heal 신호 없이 READY가 났다 — deps 검사는 heal 이전이다"
        )

        # heal 완료(prewarm staged) 신호가 도착하면 그제서야 READY
        coord.report_pot(True, "staged")
        assert coord._ready_emitted is True

    def test_ready_waits_even_when_pot_arrives_first(self, coord):
        """heal이 deps보다 먼저 끝나도 deps 없이는 READY가 없다."""
        coord.report_pot(True, "staged")
        assert coord._ready_emitted is False
        coord.report_deps(True, "deps ok")
        assert coord._ready_emitted is False, "수급 판정 전에 READY가 났다"
        coord.report_upgrade(True, "")
        assert coord._ready_emitted is True

    def test_recheck_runs_in_worker(self, monkeypatch):
        """[행위] heal 후 근거는 워커가 모은다 — subprocess는 백그라운드 몫."""
        from minint.control import pot_coordinator as pot
        from minint.infra import updater as infra_updater
        from minint.infra.provisioning.verdict import Gate

        calls = []
        monkeypatch.setattr(
            infra_updater, "check_deps",
            lambda log_func=None: calls.append(True) or [
                ("ytdlp", "OK", "v2026.8", Gate.OK, "2026.8")])
        worker = pot._POTWorker(mode="prewarm")
        monkeypatch.setattr(worker, "_dbg", lambda *a: None)
        summary = worker._collect_env_summary()
        assert calls == [True] and "ytdlp" in summary, (
            f"워커가 근거를 모으지 못했다: {summary!r}"
        )

    def _run_with_outcome(self, monkeypatch, ok):
        """outcome이 ok인 run() 한 회 — (재검사 호출, finished 신호)을 돌려준다."""
        from minint.control import pot_coordinator as pot

        worker = pot._POTWorker(mode="prewarm")
        calls = []
        monkeypatch.setattr(worker, "_detect_missing", lambda: None)
        monkeypatch.setattr(worker, "_heal_missing", lambda: None)
        monkeypatch.setattr(
            worker, "_run",
            lambda: setattr(worker, "outcome", (ok, "m")))
        monkeypatch.setattr(
            worker, "_collect_env_summary",
            lambda: calls.append(True) or "rechecked")
        got = []
        worker.finished_signal.connect(lambda o, m, e: got.append((o, m, e)))
        worker.run()
        return calls, got

    def test_worker_run_rechecks_only_after_success(self, monkeypatch):
        """[행위] run()은 성공 때만 재검사하고 근거를 신호에 실어 보낸다."""
        calls, got = self._run_with_outcome(monkeypatch, True)
        assert calls == [True], "성공했는데 재검사를 안 했다"
        assert got == [(True, "m", "rechecked")], f"근거 전달이 틀렸다: {got}"
        calls, got = self._run_with_outcome(monkeypatch, False)
        assert calls == [], "실패했는데 재검사를 했다"
        assert got == [(False, "m", "")], f"근거 전달이 틀렸다: {got}"

    def test_coordinator_does_not_reinspect(self, monkeypatch, coord):
        """[행위] Coordinator는 재검사하지 않는다 — 슬롯이면 창이 멈춘다."""
        from minint.infra import updater as infra_updater

        def _boom(log_func=None):
            raise AssertionError("GUI 슬롯에서 check_deps 호출 — 창 프리즈")

        monkeypatch.setattr(infra_updater, "check_deps", _boom)
        coord.report_deps(True, "deps ok", summary="ytdlp 2026.8")
        coord.report_upgrade(True, "")
        coord.report_pot(True, "staged", env_summary="ytdlp 2026.8 · ffmpeg 9.0.2")
        assert coord._ready_emitted is True
        assert coord._env_summary == "ytdlp 2026.8 · ffmpeg 9.0.2"

    def test_recheck_reflects_healed_state(self, coord):
        """워커가 실어 준 heal 후 근거가 READY **근거**로 채택된다."""
        coord.report_deps(True, "deps ok", summary="ytdlp 2026.8 · ffmpeg not installed · node v22")
        # heal 완료 — 워커가 deps를 재검사해 보낸 값
        coord.report_pot(True, "staged",
                         env_summary="ytdlp 2026.8 · ffmpeg 9.0.2 · node v22 · pot active")
        assert coord._env_summary == "ytdlp 2026.8 · ffmpeg 9.0.2 · node v22 · pot active", (
            f"heal 후 근거로 갱신되지 않았다: {coord._env_summary}"
        )

    def test_empty_recheck_keeps_previous_evidence(self, coord):
        """재검사 실패(빈 문자열)는 옛 근거를 **망가뜨리지 않는다**."""
        coord.report_deps(True, "deps ok", summary="ytdlp 2026.8 · node v22")
        coord.report_upgrade(True, "")
        coord.report_pot(True, "staged", env_summary="")
        assert coord._env_summary == "ytdlp 2026.8 · node v22"
        assert coord._ready_emitted is True

    def test_ready_is_bare_line_without_module_summary(self):
        """[표기 계약] TUI READY는 `environment ready` **한 줄만**.

        [2026-10-01 표기 회귀] heal 직후 deps를 재검사해 요약을 READY에
        동봉했더니 TUI가 이렇게 됐다(사용자 지적):
            SYS READY MAIN environment ready  (ytdlp 2026.8.19 · ffmpeg 9.0.2 · ...)
        v3.13.0 계약은 "버전 요약은 정보 밀도를 해쳐 TUI를 오염시키므로
        F12 전용"이다. deps 요약은 **값으로만** 받고 표기는 고정한다.
        """
        coord = StartupCoordinator(Mock())
        captured = []
        coord._emit = lambda stage, status, msg, **kw: captured.append(msg)
        coord.report_deps(True, "deps ok", summary="ytdlp 2026.8 · ffmpeg not installed")
        coord.report_upgrade(True, "")
        coord.report_pot(True, "staged")
        assert captured == ["environment ready"], (
            f"READY 표기에 요약이 섞였다 (표기 회귀): {captured}"
        )
        coord.report_pot(True, "staged")
        assert captured == ["environment ready"], (
            f"READY 표기에 요약이 섞였다 (표기 회귀): {captured}"
        )

    def test_offline_ready_is_one_line_and_degraded(self):
        """[T-C11] 최신 버전 조회 실패 — READY는 열되 조용히 넘어가지 않는다.

        판정 불가(오프라인)는 판정 실패가 아니므로 게이트는 열린다. 그러나
        "최신 확인 완료"라고 말할 근거도 없다 — 한 줄에 사유를 붙이고 주황으로
        고지한다. 새 표기 기제를 만들지 않고 기존 degraded 플래그를 쓴다.
        """
        from unittest.mock import Mock

        coord = StartupCoordinator(Mock())
        captured = []
        coord._emit = lambda stage, status, msg, **kw: captured.append((msg, kw))
        coord._state.set_freshness("unknown")
        coord.report_deps(True, "deps ok")
        coord.report_upgrade(True, "")
        coord.report_pot(True, "staged")

        assert coord._state.ready_emitted is True, "판정 불가는 게이트를 닫지 않는다"
        assert len(captured) == 1, f"READY는 한 줄이다: {captured}"
        msg, kw = captured[0]
        assert msg == "environment ready (update check unavailable)"
        assert kw.get("degraded") is True, "고지 없는 통과는 금지 — 주황이어야 한다"

    def test_host_promotion_path_stays_in_f12(self, monkeypatch, tmp_path):
        """[행위] 호스트 승격(절대경로)은 F12로만 — TUI에 오르면 안 된다."""
        from pathlib import Path

        from minint.infra import components_registry as components

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return '{"bottle": {"stable": {"files": {}}}}'

        monkeypatch.setattr(
            "urllib.request.urlopen", lambda *a, **k: _Resp())
        real_is_file = Path.is_file
        hosts = ("/opt/homebrew/bin/ffmpeg", "/opt/homebrew/bin/ffprobe")
        monkeypatch.setattr(
            Path, "is_file",
            lambda self: str(self) in hosts or real_is_file(self))
        monkeypatch.setattr(
            components, "_verify_ffmpeg", lambda *a, **k: True)
        monkeypatch.setattr(components, "_ffmpeg_root", lambda: tmp_path)
        monkeypatch.setattr(
            components, "_wire_ffmpeg_path", lambda *a, **k: None)
        monkeypatch.setattr(
            "shutil.copy2", lambda src, dst: Path(dst).write_bytes(b"x"))
        tui, f12 = [], []
        monkeypatch.setattr(
            components, "log_f12_net",
            lambda *a, **k: f12.append(str(a[0])))

        res = components._ensure_ffmpeg_macos(tui.append, False)

        assert res is components.FfmpegErr.OK
        assert any("bootstrapped from host (/opt/homebrew/bin)" in m
                   for m in f12), f12
        tui_text = " ".join(str(getattr(e, "msg", e)) for e in tui)
        assert "bootstrapped from host" not in tui_text, tui_text
        assert "/opt/homebrew" not in tui_text, tui_text


    def test_heal_failure_blocks_ready(self, coord):
        """heal 실패 시 READY가 열려선 안 된다 — 미복구 상태로 입력을 받는 건 결함."""
        coord.report_deps(True, "deps ok")
        coord.report_pot(False, "failed")
        assert coord._ready_emitted is False

    def test_ready_event_carries_ready_flag(self):
        """LogEvent.ready 계약 — 'environment ready'는 이 플래그에서만 나온다."""
        coord = StartupCoordinator(Mock())
        seen = []
        coord._emit = lambda stage, status, msg, **kw: seen.append(kw)
        coord.report_deps(True, "deps ok")
        coord.report_upgrade(True, "")
        coord.report_pot(True, "staged")
        assert any(kw.get("ready") for kw in seen), (
            "READY 이벤트가 LogEvent.ready 플래그를 세우지 않는다 (표기가 판정식이 됨)"
        )

    def test_force_unlock_idempotent(self, coord):
        coord.report_ready(True, "first")
        coord.report_ready(True, "second")
        # 두 번째 호출은 무시
        assert coord._ready_emitted is True


class TestPotStatusBusWiring:
    """[회귀 v3.4.0] pot_status_changed → raw 버스 배선 검증.

    기존엔 Coordinator가 Signal만 포워드하고 아무도 로그로 남기지 않아
    POT 시동→가동→lazy 전환 토글이 메인/풀 로그에 전부 누락됐다
    (앱 동작 전량 기록 원칙 위반). 이제는 raw 버스에 반드시 기록된다.
    """

    def test_pot_status_wired_to_raw_bus(self):
        import time

        from minint.foundation.diagnostics import raw_log_handler as raw_log

        events = []
        raw_log.subscribe_concise(
            lambda ev, is_status, is_error: events.append(ev)
        )
        raw_log.subscribe_full(
            lambda ev: events.append(ev)
        )
        coord = StartupCoordinator(Mock())
        coord._on_pot_status("staged")

        deadline = time.time() + 2.0
        while time.time() < deadline and not events:
            time.sleep(0.005)
        assert events, "POT 상태 변경이 raw 버스에 기록되지 않음"
        ev = events[-1]
        assert ev.stage == "POT"
        assert ev.status == "OK"
        assert "lazy" in ev.msg

    def test_pot_failed_maps_to_fail_status(self):
        import time

        from minint.foundation.diagnostics import raw_log_handler as raw_log

        events = []
        raw_log.subscribe_concise(
            lambda ev, is_status, is_error: events.append(ev)
        )
        coord = StartupCoordinator(Mock())
        coord._on_pot_status("failed")

        deadline = time.time() + 2.0
        while time.time() < deadline and not events:
            time.sleep(0.005)
        ev = [e for e in events if getattr(e, "stage", "") == "POT"][-1]
        assert ev.status == "FAIL"
        assert ev.is_error is True
class TestDepsGateSemantics:
    """[P1 회귀] deps 게이트의 의미는 "검사 단계 완료" — stale 존재가 READY를 잠그지 않는다.

    종전 배선은 `report_deps(not bool(stale), ...)`였다 → 업데이트가 감지되는 모든
    기동에서 deps_ok=False로 고정되어 정상 READY가 영원히 열리지 않고, 15초 폴백
    문구("ready — input unlocked (fallback timeout)")로만 입력이 풀렸다.
    """

    def test_stale_does_not_block_ready(self, coord):
        coord.report_deps(True, "update")  # stale 감지된 기동
        coord.report_upgrade(True, "yt-dlp updated")
        coord.report_pot(True, "ready")
        assert coord._ready_emitted is True

    def test_ready_when_stale_and_pot_update(self, coord):
        """stale 있고 pot UPDATE일 때 upgrade_done+prewarm 후 READY."""
        coord.report_deps(True, "update")  # stale 있음
        coord.report_upgrade(True, "1 ok")  # upgrade 완료
        coord.report_pot(True, "staged")  # prewarm 완료
        assert coord._ready_emitted is True

    def test_ready_offline_pot_ok_no_stale(self, coord):
        """오프라인: pot OK, stale 없음 → 즉시 READY."""
        coord.report_deps(True, "deps ok")
        coord.report_upgrade(True, "")
        coord.report_pot(True, "staged")
        assert coord._ready_emitted is True

    def test_upgrade_double_report_emits_once(self):
        """[이중 보고 방지] Qt Signal + EventBus 중복 보고는 TUI 1줄만."""
        from unittest.mock import Mock

        coord = StartupCoordinator(Mock())
        captured = []
        coord._emit = lambda stage, status, msg, **kw: captured.append((stage, status, msg))
        coord.report_deps(True, "deps ok")
        coord.report_upgrade(True, "1 components provisioned", changed=1)
        coord.report_upgrade(True, "1 components provisioned", changed=1)  # EventBus 재보고
        coord.report_pot(True, "staged")
        assert captured == [("SYS", "READY", "environment ready")], (
            f"중복 보고가 TUI를 늘렸다: {captured}"
        )

    def test_ready_synthesizes_only_heal(self):
        """[T-C11] READY 합성은 heal 한정 — update는 스탬프가 이미 말했다."""
        from unittest.mock import Mock

        coord = StartupCoordinator(Mock())
        captured = []
        coord._emit = lambda stage, status, msg, **kw: captured.append(msg)
        coord.report_deps(True, "deps ok", summary="ytdlp 2026.8 · ffmpeg not installed")
        coord.report_upgrade(True, "1 components provisioned", kind="heal", changed=1)
        coord.report_pot(True, "staged")
        assert captured == ["heal 1 components provisioned, ready"], (
            f"heal 내역은 READY에 붙어야 한다: {captured}"
        )


class TestForceUnlockRemoved:
    """[v3.8.1] force_unlock 제거 검증 — 폴백 제거로 READY는 deps 성공 시에만."""

    def test_no_force_unlock_method(self):
        """force_unlock 메서드가 없음 — 폴백 제거."""
        pot = Mock()
        coord = StartupCoordinator(pot)
        assert not hasattr(coord, "force_unlock")

    def test_ready_blocked_by_deps_error(self):
        """deps 에러 시 READY 차단."""
        pot = Mock()
        coord = StartupCoordinator(pot)
        coord.report_deps(False, "ffmpeg: not found")
        # READY 발산 시도 시 차단되어야 함
        coord._try_emit_ready()
        assert coord._ready_emitted is False

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            ("fetch", "environment ready"),
            ("heal", "heal 4 components provisioned, ready"),
            ("update", "environment ready"),
            (None, "environment ready"),
        ],
    )
    def test_ready_names_the_provision_kind(self, coord, kind, expected):
        """[T-C11] 수급 내역은 컴포넌트 스탬프가 말한다 — READY는 heal만 합성한다.

        fetch/update는 executor가 `old → new` 스탬프를 컴포넌트당 1줄 남긴다.
        READY가 "update 4 components provisioned"를 또 말하면 같은 사실이 두 번
        나오고, 정책(스탬프 아래 ready)과 어긋난다. heal은 버전 전이가 없어
        스탬프가 없으므로 READY가 유일한 기록이다.
        """
        captured = []
        coord._emit = lambda stage, status, msg, **kw: captured.append((stage, status, msg))
        coord.report_deps(True, "deps ok")
        if kind is None:
            coord.report_upgrade(True, "4 components provisioned", changed=4)
        else:
            coord.report_upgrade(True, "4 components provisioned", kind=kind, changed=4)
        coord.report_pot(True, "staged")
        assert captured == [("SYS", "READY", expected)], f"표기가 틀렸다: {captured}"


class TestStrictSerialGateway:
    """[v4.0.0] "모든 의존성이 최신·정합일 때만 ready" — 게이트 3입력 계약.

    deps 정합(로컬 감사)만으로는 열리지 않는다. 수급 판정(갱신 대조)이
    끝나 수급할 것이 없거나 수급이 종료되어야 READY가 나간다.
    """

    def test_gate_stays_closed_until_provisioning_settles(self, coord):
        coord.report_deps(True, "deps ok")
        coord.report_pot(True, "staged")
        assert coord._ready_emitted is False, "수급 판정 전에 READY가 나갔다"

        coord.report_upgrade(True, "")
        assert coord._ready_emitted is True

    def test_update_failure_keeps_gate_closed(self, coord):
        coord.report_deps(True, "deps ok")
        coord.report_pot(True, "staged")
        coord.report_upgrade(False, "update failed: ytdlp")
        assert coord._ready_emitted is False
        assert coord._state.deps_error_msg, "실패는 FAIL 잔류로 입력을 잠근다"

    def test_settled_failure_reports_keep_gate_closed(self, coord):
        """수리 실패 보고(ok=False)는 잠금을 유지한다 — 폴백 없음."""
        coord.report_deps(False, "deps fail: ffmpeg")
        coord.report_pot(True, "staged")
        coord.report_upgrade(False, "heal failed: ffmpeg")
        assert coord._ready_emitted is False
        assert coord._state.deps_error_msg
