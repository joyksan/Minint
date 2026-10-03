"""pot_server._run_and_stream_log 타임아웃 계약 회귀 테스트 (v3.5.2 P3c).

[배경]
npm ci / tsc 러너에 상한이 없으면(무제한 communicate()) 무응답 시 프리웜 워커가
영구 점유되어 is_busy()가 고정되고, POT 게이트 다운로드가 큐에서 풀리지 않는다.
상한 초과 시 직접 자식만 강제 종료하고 -1로 실패 토큰 경로를 타야 한다.
"""
import subprocess

from minint.infra import pot_server_service as pot_server


class _TimeoutProc:
    """communicate가 TimeoutExpired를 던지는 가짜 프로세스."""

    def __init__(self):
        self.killed = 0

    def communicate(self, timeout=None):
        raise subprocess.TimeoutExpired(cmd="npm ci", timeout=timeout)

    def kill(self):
        self.killed += 1


class _OkProc:
    """정상 종료 + 원문 출력을 돌려주는 가짜 프로세스."""

    returncode = 0

    def __init__(self):
        self.killed = 0

    def communicate(self, timeout=None):
        return ("line1\n\n  line2  \n", None)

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
        timeout=pot_server._NPM_CI_TIMEOUT,
    )
    assert ret == -1
    assert proc.killed == 1
    assert any("timeout" in line for line in logs)


def test_success_streams_stripped_lines(monkeypatch):
    proc = _OkProc()
    monkeypatch.setattr(pot_server.subprocess, "Popen", lambda *a, **k: proc)
    logs = []
    ret = pot_server._run_and_stream_log(["x"], ".", logs.append, timeout=5)
    assert ret == 0
    assert logs == ["line1", "line2"]
    assert proc.killed == 0


def test_popen_error_returns_minus_one(monkeypatch):
    def _boom(*a, **k):
        raise OSError("no such tool")

    monkeypatch.setattr(pot_server.subprocess, "Popen", _boom)
    logs = []
    assert pot_server._run_and_stream_log(["x"], ".", logs.append) == -1
    assert any("Popen error" in line for line in logs)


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
        assert any("0바이트" in m and "blocked" in m for m in logs), "차단 로그가 기록되지 않음"

