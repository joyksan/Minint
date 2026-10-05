"""pot_server._run_and_stream_log 타임아웃 계약 회귀 테스트 (v3.5.2 P3c).

[배경]
npm ci / tsc 러너에 상한이 없으면(무제한 communicate()) 무응답 시 프리웜 워커가
영구 점유되어 is_busy()가 고정되고, POT 게이트 다운로드가 큐에서 풀리지 않는다.
상한 초과 시 직접 자식만 강제 종료하고 -1로 실패 토큰 경로를 타야 한다.
"""
from minint.infra import pot_server_service as pot_server


class _TimeoutProc:
    """readline 빈 줄 + poll None(실행 중) — deadline 초과로 킬 경로."""

    def __init__(self):
        self.killed = 0
        self.stdout = self

    def readline(self):
        return ""

    def poll(self):
        # kill 후에는 죽은 것으로 — finally 중복 킬 방지 (실제 프로세스와 동일)
        return 0 if self.killed else None

    def wait(self, timeout=None):
        return -1

    def kill(self):
        self.killed += 1


class _OkProc:
    """정상 종료 + 원문 출력을 돌려주는 가짜 프로세스."""

    returncode = 0

    def __init__(self, lines=("line1\n", "\n", "  line2  \n")):
        self._lines = list(lines)
        self.killed = 0
        self.stdout = self

    def readline(self):
        return self._lines.pop(0) if self._lines else ""

    def poll(self):
        return 0 if not self._lines else None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed += 1


def test_timeout_constants_defined():
    assert pot_server._NPM_CI_TIMEOUT > 0
    assert pot_server._TSC_TIMEOUT > 0


def test_timeout_kills_child_and_returns_minus_one(monkeypatch):
    proc = _TimeoutProc()
    monkeypatch.setattr(pot_server.subprocess, "Popen", lambda *a, **k: proc)
    logs = []
    ret = pot_server._run_and_stream_log(
        ["node", "npm-cli.js", "ci"], ".", logs.append,
        timeout=0,  # deadline 즉시 초과 — readline 루프 첫 바퀴에서 킬
    )
    assert ret == -1
    assert proc.killed == 1
    assert any("timeout" in line for line in logs)


def test_success_streams_stripped_lines(monkeypatch):
    """성공 시 자식 줄은 F12로만 간다 — `log_full`에는 내용물이 없다 (T26)."""
    proc = _OkProc()
    monkeypatch.setattr(pot_server.subprocess, "Popen", lambda *a, **k: proc)
    f12 = []
    monkeypatch.setattr(
        pot_server, "log_f12_cli", lambda *a, **k: f12.append((a, k)),
    )
    logs = []
    ret = pot_server._run_and_stream_log(["x"], ".", logs.append, timeout=5)
    assert ret == 0
    assert logs == [], f"이중 발행 잔존: {logs}"
    assert [c[0][1] for c in f12 if c[0][1]] == ["line1", "line2"]
    assert proc.killed == 0


def test_popen_error_returns_minus_one(monkeypatch):
    def _boom(*a, **k):
        raise OSError("no such tool")

    monkeypatch.setattr(pot_server.subprocess, "Popen", _boom)
    logs = []
    assert pot_server._run_and_stream_log(["x"], ".", logs.append) == -1
    assert any("Popen failed" in line for line in logs)


class TestBuildArtifactStatPreSpawnContract:
    """main.js 0바이트 손상 및 빌드 산출물 사전 stat 검사 계약 (ADR-020, verify_mainjs_zero 승격)."""

    def test_artifact_missing_when_none(self, monkeypatch):
        """[C6 방어 가드] built_server_js()가 None일 때 TypeError 없이 False 및 ARTIFACT_MISSING 반환."""
        monkeypatch.setattr(pot_server, "built_server_js", lambda: None)
        ok, why = pot_server.build_artifact_intact()
        assert ok is False
        assert "ARTIFACT_MISSING" in why

    def test_artifact_intact_with_positive_size(self, tmp_path, monkeypatch):
        """[정상 상태] main.js 파일이 존재하고 크기가 >0이면 intact True 반환."""
        dummy_js = tmp_path / "main.js"
        dummy_js.write_text("console.log('pot server');", encoding="utf-8")
        monkeypatch.setattr(pot_server, "built_server_js", lambda: str(dummy_js))

        ok, why = pot_server.build_artifact_intact()
        assert ok is True
        assert f"{len(dummy_js.read_bytes()):,}B" in why

    def test_zero_byte_artifact_blocked_with_artifact_missing(self, tmp_path, monkeypatch):
        """[0바이트 조기 차단] main.js가 0바이트이면 stat 1회로 ARTIFACT_MISSING 반환."""
        zero_js = tmp_path / "main.js"
        zero_js.write_bytes(b"")
        monkeypatch.setattr(pot_server, "built_server_js", lambda: str(zero_js))

        ok, why = pot_server.build_artifact_intact()
        assert ok is False
        assert "0바이트" in why
        assert "ARTIFACT_MISSING" in why

    def test_spawn_blocks_immediately_on_zero_byte(self, tmp_path, monkeypatch):
        """[스폰 즉시 거부] main.js가 0바이트일 때 _spawn_node_server는 Popen/폴링 없이 즉시 None 반환."""
        import time

        zero_js = tmp_path / "main.js"
        zero_js.write_bytes(b"")
        monkeypatch.setattr(pot_server, "built_server_js", lambda: str(zero_js))

        logs = []
        t0 = time.monotonic()
        proc = pot_server._spawn_node_server(log_full_func=logs.append)
        elapsed = time.monotonic() - t0

        assert proc is None, "0바이트 파일에 대해 스폰이 차단되지 않았다"
        assert elapsed < 1.0, f"스폰 조기 차단이 1초를 초과함: {elapsed:.2f}s"
        assert any("spawn aborted" in m and "ARTIFACT_MISSING" in m for m in logs), \
            "차단 원인 로그가 기록되지 않음"


class TestPotServerLogAppendModeContract:
    """bgutil_server.log O_APPEND 보존 및 비파괴 로깅 계약 (ADR-020, verify_log_append 승격)."""

    def test_spawn_opens_log_in_append_mode_preserving_existing_content(self, tmp_path, monkeypatch):
        """[ADR-020 계약] _spawn_node_server는 로그 파일을 'a'(append)로 열어 기존 로그를 truncate하지 않는다."""
        log_file = tmp_path / "bgutil_server.log"
        initial_content = "=== 2026-10-04 00:00:00 PREEXISTING SERVER LOG LINE ===\n"
        log_file.write_text(initial_content, encoding="utf-8")

        monkeypatch.setattr(pot_server, "server_log_path", lambda: str(log_file))
        monkeypatch.setattr(pot_server, "build_artifact_intact", lambda: (True, "intact"))
        monkeypatch.setattr(pot_server, "built_server_js", lambda: str(tmp_path / "main.js"))
        monkeypatch.setattr("minint.infra.node_provider_service.node_exe", lambda: str(tmp_path / "node"))

        captured_handles = []

        class _MockProc:
            pid = 12345

        def _mock_popen(*args, **kwargs):
            # stdout/stderr로 전달된 파일 핸들을 캡처
            stdout_handle = kwargs.get("stdout")
            if stdout_handle and hasattr(stdout_handle, "mode"):
                captured_handles.append(stdout_handle)
                # 시뮬레이션: 자식 프로세스가 로그를 쓴다
                stdout_handle.write("Child process output line 1\n")
                stdout_handle.flush()
            return _MockProc()

        monkeypatch.setattr(pot_server.subprocess, "Popen", _mock_popen)
        monkeypatch.setattr(pot_server, "assign_to_job_object", lambda p: None)
        monkeypatch.setattr(pot_server, "_wait_port", lambda *a, **k: True)

        proc = pot_server._spawn_node_server()
        assert proc is not None, "스폰이 성공해야 함"
        assert len(captured_handles) == 1, "로그 파일 핸들이 Popen에 전달되어야 함"

        handle = captured_handles[0]
        try:
            assert "a" in handle.mode, f"로그 파일이 append 모드로 열리지 않음: {handle.mode}"
        finally:
            handle.close()

        # 실제 파일 I/O로 기존 로그 내용이 지워지지 않고 보존되었는지 검증 (Anti-Sham)
        current_content = log_file.read_text(encoding="utf-8")
        assert initial_content in current_content, "스폰 시 기존 로그 라인이 truncate되어 소실됨"
        assert "Child process output line 1\n" in current_content, "신규 로그 라인이 정상 덧붙여지지 않음"

    def test_read_server_log_tail_preserves_appended_history(self, tmp_path, monkeypatch):
        """[꼬리 읽기 계약] read_server_log_tail이 누적된 append 로그의 마지막 라인들을 올바르게 읽는다."""
        log_file = tmp_path / "bgutil_server.log"
        lines = [f"log line {i}\n" for i in range(20)]
        log_file.write_text("".join(lines), encoding="utf-8")

        monkeypatch.setattr(pot_server, "server_log_path", lambda: str(log_file))

        tail = pot_server.read_server_log_tail(n=5)
        expected_tail = "".join(lines[-5:])
        assert tail == expected_tail, f"로그 꼬리 읽기 불일치: {tail!r} != {expected_tail!r}"


class TestStreamedOutputIsolation:
    """출력 스트리밍 격리 — 자식 출력은 F12 CLI 로그로만 간다.

    TUI 진행 표시는 `_PulseBarUpdater`(펄스 바 + 페이즈 타이머) 단일 경로가
    담당한다. 스트리밍 함수는 원문을 F12/백그라운드로만 흘린다.
    """

    @staticmethod
    def _proc_with_lines(lines):
        proc = _OkProc()
        proc._lines = list(lines)
        return proc

    def test_child_output_goes_to_f12_only(self, monkeypatch):
        """자식 1줄 = F12 1회. `log_full`에는 내용물이 가지 않는다 (T26).

        종전엔 `log_full_func(stripped)`까지 불러 같은 줄이 2회 적재됐다.
        `log_full`은 timeout/Popen-failed 메타 전용이다.
        """
        proc = self._proc_with_lines(["added 1 package in 1s\n", ""])
        monkeypatch.setattr(pot_server.subprocess, "Popen", lambda *a, **k: proc)
        full = []
        f12 = []
        monkeypatch.setattr(
            pot_server, "log_f12_cli",
            lambda *a, **k: f12.append((a, k)),
        )
        ret = pot_server._run_and_stream_log(
            ["x"], ".", full.append, timeout=5,
        )

        assert ret == 0
        assert full == [], f"이중 발행 잔존 (log_full 유출): {full}"
        content = [c for c in f12 if c[0][1] == "added 1 package in 1s"]
        assert len(content) == 1, f"F12 발행 {len(content)}건: {f12}"


class TestPulseBarUpdater:
    """펄스 바 계약 — 수치 없는 정직한 진행 표시.

    [설계] npm/tsc 출력에 %가 없으므로 게이지를 날조하지 않는다.
    대신 바운스 글리프 + 페이즈 토큰 + 경과초를 한 슬롯에 0.1초로 갱신한다.
    `pct/bar_frac=None`이라 렌더러 자동 게이지가 붙지 않는다.
    게이지는 마감 이벤트(`npm complete`/`build complete`)가 싣는다.
    """

    def test_ticks_carry_no_fabricated_numbers(self):
        import time

        events = []
        updater = pot_server._PulseBarUpdater(
            log_func=events.append, slot="deps_bgutil_npm", interval=0.05,
        )
        updater.start()
        updater.set_phase("npm install")
        try:
            deadline = time.monotonic() + 5.0
            while len(events) < 2 and time.monotonic() < deadline:
                time.sleep(0.02)
        finally:
            updater.stop()

        assert len(events) >= 2, "펄스 틱 없음"
        assert not updater.is_alive(), "스레드 미종료"
        for ev in events:
            assert ev.is_progress is True, "F12 제외 + 제자리 갱신"
            assert ev.component_id == "deps_bgutil_npm"
            assert ev.pct is None and ev.bar_frac is None, "날조 수치 금지"
            assert "npm install" in ev.msg

    def test_set_phase_switches_token_and_resets_timer(self):
        events = []
        updater = pot_server._PulseBarUpdater(
            log_func=events.append, slot="deps_bgutil_build", interval=60,
        )
        updater.start()
        updater.set_phase("npm install")
        updater.set_phase("tsc compiling")
        updater.stop()

        assert len(events) == 2, f"페이즈 전환 틱 수 불일치: {len(events)}"
        assert "npm install" in events[0].msg
        assert "tsc compiling" in events[1].msg
        assert "(0s)" in events[1].msg, "페이즈 전환 시 타이머 리셋"

