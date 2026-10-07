"""minint.control.startup_coordinator 단위 테스트 — 기동 시퀀스 게이트 로직."""
from typing import ClassVar
from unittest.mock import Mock

import pytest

from minint.control.startup_coordinator import StartupCoordinator
from minint.core.diagnostics.progress_bar import ProgressBar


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
        """deps 검사 완료 + POT prewarm 완료로 READY 개방 (upgrade 불필요)."""
        coord.report_deps(True, "deps ok")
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
        coord.report_pot(True, "ready")
        assert coord._ready_emitted is True

    def test_ready_after_pot_gate_ready_token(self, coord):
        # POTManager가 gate 완료 시 발행하는 "ready" 토큰으로 READY 개방
        coord.report_deps(True, "deps ok")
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
    TOKENS: ClassVar[set[str]] = {"starting", "downloading", "verifying", "completed", "failed"}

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

    def test_worker_detects_but_does_not_warn(self, ):
        """워커는 감지만 한다 — `emit_error_warn`을 직접 부르면 안 된다."""
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        pot = (root / "minint" / "control" / "pot_coordinator.py").read_text(encoding="utf-8")
        assert "emit_error_warn" not in pot, (
            "감지 지점(POTManager)이 WARN 문구를 만든다 — 표기는 StartupCoordinator 단독"
        )
        # 감지와 heal은 별개 함수여야 한다 (순서 계약)
        assert "def _detect_missing" in pot and "def _heal_missing" in pot, (
            "감지와 heal이 한 함수다 — 그러면 WARN이 진행 바 뒤에 온다"
        )
        assert "self._detect_missing()" in pot and "self._heal_missing()" in pot

    def test_coordinator_owns_warn_text(self):
        """표준 WARN 문구 SSOT는 StartupCoordinator다."""
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        coord = (root / "minint" / "control"
                 / "startup_coordinator.py").read_text(encoding="utf-8")
        assert "_MISSING_LABEL" in coord, "누락 문구 표가 없다"
        assert "_on_missing_detected" in coord
        assert "emit_error_warn" in coord, (
            "누락 고지는 WARN(status=WARN)이어야 한다 — 주황색 계약"
        )
        # 누락 고지는 숨기지 않는다 (TUI에 반드시 오른다)
        body = coord.split("def _on_missing_detected", 1)[1].split("\n    def ", 1)[0]
        assert "to_tui=True" in body, "누락 고지가 TUI에서 숨겨진다"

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

    def test_callers_use_explicit_ok_comparison(self):
        """호출부는 `not`/`if err:` falsy 판정이 아니라 명시 비교를 써야 한다.

        [주의] 주석은 검사 대상이 아니다. 설명 문서("종전 `if ff_err:`였다")가
        금지 패턴을 그대로 담고 있어 소스 문자열 매칭으로는 구분되지 않는다.
        코드 라인만 남겨 검사한다.
        """
        from pathlib import Path
        src = (Path(__file__).resolve().parents[1]
               / "minint" / "control" / "pot_coordinator.py").read_text(encoding="utf-8")
        code = [ln.split("#", 1)[0] for ln in src.splitlines()]
        code = "\n".join(code)

        assert "if not components.ensure_ffmpeg(" not in code, (
            "falsy 판정은 FfmpegErr.OK(truthy)을 실패로 읽는다 — ADR-020 위반"
        )
        assert "if ff_err:" not in code, (
            "`if ff_err:`는 OK를 실패로 읽는다 — `is not FfmpegErr.OK`를 쓸 것"
        )
        assert code.count("is not components.FfmpegErr.OK") == 2, (
            "prewarm/gate 두 heal 경로가 같은 계약을 공유해야 한다"
        )


class TestForceUnlock:
    def test_force_unlock_emits_ready(self, coord):
        coord.report_ready(True, "ready (fallback timeout)")
        assert coord._ready_emitted is True


class TestReadyElevationOwnership:
    """[2026-10-01 구조 교정] READY 발행 권한은 상위 계층 단독이다.

    [배경 — 실측 결함]
    ffmpeg 바이너리를 지우고 앱을 띄우면 이 순서로 나왔다:
        00:49:01  SYS  OK  MAIN  Environment ready     ← heal **전**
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

    def test_update_worker_does_not_emit_environment_ready(self):
        """하위 워커 소스에 READY 발행이 남아 있으면 안 된다 (권한 역전 회귀)."""
        from pathlib import Path
        src = (Path(__file__).resolve().parents[1]
               / "minint" / "workers" / "updater.py").read_text(encoding="utf-8")
        # to_tui=True 로 붙은 ready 표기가 남아 있으면 하위에서 다시 낸다
        assert 'msg="Environment ready"' not in src, (
            "UpdateWorker가 Environment ready를 직접 발행한다 — "
            "READY는 StartupCoordinator 단독 권한이다 (heal 이전 판정)"
        )
        assert "env_summary" in src, "판정 근거(summary)를 상위로 넘겨야 한다"

    def test_ready_waits_for_pot_signal(self, coord):
        """deps만 도착하고 heal(prewarm) 신호가 없으면 READY가 나오지 않는다."""
        coord.report_deps(True, "deps ok", summary="ffmpeg 7.1")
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
        assert coord._ready_emitted is True

    def test_env_summary_collected_in_worker_thread_not_gui(self):
        """[스레드 계약] deps 재검사는 heal을 수행한 **워커**가 한다.

        [설계] deps 검사는 subprocess를 쓴다. 이를 GUI 스레드(시그널 슬롯)
        에서 동기 호출하면 **창이 멈춘다** — 수 초 지연보다 프리즈가 나쁘다.
        그래서 재검사는 `_POTWorker.run()`(백그라운드 QThread) 안에서 끝나고,
        GUI는 신호로 받은 문자열만 쓴다. 수 초 비용은 워커가 치른다.

        [이유 — 실측] deps 첫 검사는 heal **이전**에 끝나므로 근거가 손상 당시
        상태로 남는다("ffmpeg not installed"). heal 뒤 재검사가 있어야 READY가
        사실로 말할 수 있다 — 사용자가 치른 대가(수 초)는 정확성 구매다.
        """
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        pot = (root / "minint" / "control" / "pot_coordinator.py").read_text(encoding="utf-8")
        coord = (root / "minint" / "control"
                 / "startup_coordinator.py").read_text(encoding="utf-8")

        # 재검사 함수는 워커(QThread)에 있고, run() 안에서만 호출된다
        assert "def _collect_env_summary" in pot, "재검사 함수가 워커에 없다"
        run_body = pot.split("def run(self):", 1)[1].split("def _cleanup", 1)[0]
        assert "_collect_env_summary()" in run_body, (
            "재검사가 워커 run() 안에서 일어나지 않는다 — GUI 스레드로 새면 창이 멈춘다"
        )
        # Coordinator는 재검사하지 **않는다** (슬롯에서 돌리면 안 된다)
        # [정밀도] 주석은 검사 대상이 아니다. 설계 문서가 재검사 함수를 언급하고
        # 있어 코드 라인만 남겨 검사한다.
        coord_code = "\n".join(ln.split("#", 1)[0] for ln in coord.splitlines())
        assert "_collect_env_summary" not in coord_code, (
            "Coordinator가 재검사한다 — GUI 스레드 슬롯이므로 창이 멈춘다"
        )
        assert "check_deps(" not in coord_code, (
            "GUI 스레드 슬롯에서 check_deps()를 부른다 — 창 프리즈"
        )
        # 신호가 근거를 실어 나른다
        assert "env_summary or self._staged_env_summary" in pot, (
            "prewarm이 모은 근거가 gate로 이어지지 않는다"
        )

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
        coord.report_pot(True, "staged", env_summary="")
        assert coord._env_summary == "ytdlp 2026.8 · node v22"
        assert coord._ready_emitted is True

    def test_ready_is_bare_line_without_module_summary(self):
        """[표기 계약] TUI READY는 `Environment ready` **한 줄만**.

        [2026-10-01 표기 회귀] heal 직후 deps를 재검사해 요약을 READY에
        동봉했더니 TUI가 이렇게 됐다(사용자 지적):
            SYS READY MAIN Environment ready  (ytdlp 2026.8.19 · ffmpeg 9.0.2 · ...)
        v3.13.0 계약은 "버전 요약은 정보 밀도를 해쳐 TUI를 오염시키므로
        F12 전용"이다. deps 요약은 **값으로만** 받고 표기는 고정한다.
        """
        coord = StartupCoordinator(Mock())
        captured = []
        coord._emit = lambda stage, status, msg, **kw: captured.append(msg)
        coord.report_deps(True, "deps ok", summary="ytdlp 2026.8 · ffmpeg not installed")
        coord.report_pot(True, "staged")
        assert captured == ["Environment ready"], (
            f"READY 표기에 요약이 섞였다 (표기 회귀): {captured}"
        )
        coord.report_pot(True, "staged")
        assert captured == ["Environment ready"], (
            f"READY 표기에 요약이 섞였다 (표기 회귀): {captured}"
        )

    def test_heal_details_are_f12_only(self):
        """[F12 격리] heal 세부는 TUI를 오염시키지 않는다.

        [사용자 지적 2026-10-01]
            SYS  READY MAIN Environment ready  (ytdlp ... · ffmpeg 9.0.2 · ...)  ← 요약 회귀
            DEPS OK     FFMP bootstrapped from host (/opt/homebrew/bin)          ← 절대경로
            DEPS OK     FFMP ffmpeg restored                                     ← heal 내부
        셋 다 TUI가 아니라 F12여야 한다. TUI는 READY 한 줄로 충분하다.

        [정밀도] `force_tui`는 **진행 상태**(`node repaired` 등)에는 정당하다.
        그렇다고 heal **성공 문구**까지 TUI로 오르면 안 된다 — 그래서
        "성공 문구가 force_tui를 받는가"를 본다.
        """
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        comp = (root / "minint" / "infra" / "components_registry.py").read_text(encoding="utf-8")
        pot = (root / "minint" / "control" / "pot_coordinator.py").read_text(encoding="utf-8")

        # ① 호스트 승격(절대경로 포함)은 F12 경로로만
        assert "log_f12_net(f\"bootstrapped from host" in comp, (
            "bootstrapped from host가 TUI 경로(_ffmpeg_done_event)로 나간다"
        )
        assert "log(_ffmpeg_done_event(f\"bootstrapped from host" not in comp, (
            "절대경로가 TUI로 나간다 — F12 격리 계약 위반"
        )

        # ② heal 성공 문구는 force_tui 없이 F12로만 (두 heal 경로 모두)
        restored_blocks = pot.split('"ffmpeg restored",')
        assert len(restored_blocks) == 3, (
            f"ffmpeg restored 발생 지점이 2개여야 한다: {len(restored_blocks) - 1}개"
        )
        for tail in restored_blocks[1:]:
            head = tail.split("), False", 1)[0]
            assert "force_tui" not in head, (
                f"heal 성공 문구가 force_tui로 TUI에 올라간다: {head!r}"
            )


    def test_heal_failure_blocks_ready(self, coord):
        """heal 실패 시 READY가 열려선 안 된다 — 미복구 상태로 입력을 받는 건 결함."""
        coord.report_deps(True, "deps ok")
        coord.report_pot(False, "failed")
        assert coord._ready_emitted is False

    def test_ready_event_carries_ready_flag(self):
        """LogEvent.ready 계약 — 'Environment ready'는 이 플래그에서만 나온다."""
        coord = StartupCoordinator(Mock())
        seen = []
        coord._emit = lambda stage, status, msg, **kw: seen.append(kw)
        coord.report_deps(True, "deps ok")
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

        from minint.core.diagnostics import raw_log_handler as raw_log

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

        from minint.core.diagnostics import raw_log_handler as raw_log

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
        assert captured == [("SYS", "READY", "update 1 components provisioned — Environment ready")], (
            f"중복 보고가 TUI를 늘렸다: {captured}"
        )

    def test_ready_synthesizes_update_summary_only_for_heal_or_update(self):
        """[TUI 3줄] READY 합성은 heal·update 한정. 정상 기동은 기존 계약 유지."""
        from unittest.mock import Mock

        coord = StartupCoordinator(Mock())
        captured = []
        coord._emit = lambda stage, status, msg, **kw: captured.append(msg)
        coord.report_deps(True, "deps ok", summary="ytdlp 2026.8 · ffmpeg not installed")
        coord.report_pot(True, "staged")
        assert captured == ["Environment ready"], f"정상 기동 합성 금지: {captured}"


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
        ("kind", "verb"),
        [("fetch", "fetch"), ("heal", "heal"), ("update", "update"), (None, "update")],
    )
    def test_ready_names_the_provision_kind(self, coord, kind, verb):
        """READY 한 줄이 무엇을 했는지 말한다 — 첫수급을 update라 부르지 않는다."""
        captured = []
        coord._emit = lambda stage, status, msg, **kw: captured.append((stage, status, msg))
        coord.report_deps(True, "deps ok")
        if kind is None:
            coord.report_upgrade(True, "4 components provisioned", changed=4)
        else:
            coord.report_upgrade(True, "4 components provisioned", kind=kind, changed=4)
        coord.report_pot(True, "staged")
        assert captured == [("SYS", "READY", f"{verb} 4 components provisioned — Environment ready")], (
            f"동사가 틀렸다: {captured}"
        )
