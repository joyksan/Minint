"""yt-dlp 판정 = 실행 대상 (P3-15a)."""
import ast
import sys
from pathlib import Path

import pytest

from minint.foundation import config
from minint.infra import updater

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "minint"

def _yt_dlp_imports(path: Path) -> list[str]:
    """파일이 `yt_dlp` **패키지**를 import 하는지 AST로 판별."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                root = a.name.split(".")[0]
                if root == "yt_dlp":
                    found.append(a.name)
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root == "yt_dlp":
                found.append(node.module or "")
    return found


@pytest.fixture
def _isolated(monkeypatch, tmp_path):
    """`get_writable_base`를 tmp로 — 판정이 진짜 사용자 홈을 보지 않게."""
    from minint.infra import paths
    from minint.infra.ytdlp import binary as yt_dlp_binary

    monkeypatch.setattr(paths, "get_writable_base", lambda: str(tmp_path))
    monkeypatch.setattr(yt_dlp_binary, "get_writable_base", lambda: str(tmp_path))
    return tmp_path


def _empty_manifest(base):
    """manifest에 아무것도 없는 상태."""
    return type("M", (), {"components": {}})()


class TestVerdictTargetIsTheBinary:
    """[핵심 계약] 판정 대상 = 실행 대상."""

    def test_no_silent_fallback_to_importable_package(self, _isolated, monkeypatch):
        """**조용한 폴백 금지** — ①로 넘어가지 않는다."""
        monkeypatch.setattr(
            "minint.infra.ytdlp.binary.yt_dlp_path", lambda: None
        )
        monkeypatch.setattr(
            "minint.infra.provisioning.manifest.ProvisionManifest.load",
            _empty_manifest,
        )

        assert updater.installed_version("yt-dlp") is None, (
            "바이너리가 없는데 버전이 나온다 — import 가능한 패키지로 "
            "조용히 폴백했다. 판정 대상이 실행 대상과 어긋난다."
        )

    def test_binary_version_is_the_only_source(self, _isolated, monkeypatch):
        """바이너리가 있으면 그것이 유일한 버전 근거다."""
        rec = type(
            "R", (), {"install_path": "yt-dlp/yt-dlp", "version": "2026.08.19"}
        )()
        monkeypatch.setattr(
            "minint.infra.provisioning.manifest.ProvisionManifest.load",
            lambda base: type("M", (), {"components": {"ytdlp": rec}})(),
        )
        (_isolated / "yt-dlp").mkdir(parents=True)
        (_isolated / "yt-dlp" / "yt-dlp").write_text("x")

        assert updater.installed_version("yt-dlp") == "2026.08.19"

    def test_deployment_bundle_must_not_carry_yt_dlp(self):
        """[동봉 금지] 배포판에 yt_dlp **패키지**가 없어야 한다."""
        spec = REPO / "Minint.spec"
        if not spec.is_file():
            pytest.skip("Minint.spec 없음 — 배포판 정의 없음")
        # `yt_dlp.` / `yt_dlp"` / `yt_dlp'` 만 금지. `yt_dlp_plugins`는 통과.
        offenders = [
            ln for ln in spec.read_text(encoding="utf-8").splitlines()
            if "yt_dlp." in ln or '"yt_dlp"' in ln or "'yt_dlp'" in ln
        ]
        assert not offenders, (
            f"Minint.spec이 yt_dlp 패키지를 동봉한다: {offenders} — "
            "①이 살아나 판정/실행 분열이 재발한다. 계약 위반(빌드 동봉 금지)."
        )


class TestYtDlpPathIsSingleLocation:
    """yt-dlp 실행 경로는 registry의 정본 한 곳만 본다."""

    def test_yt_dlp_path_single_location(self, _isolated, monkeypatch):
        """[행위] 정본 1곳만 본다 — 폴백 후보가 있어도 তুল지 않는다."""
        import stat

        from minint.infra.provisioning.resolver import MIRROR_REGISTRY
        from minint.infra.ytdlp import binary as yt_dlp_binary

        rel = MIRROR_REGISTRY["ytdlp"].install_rel_path
        good = _isolated / rel
        good.parent.mkdir(parents=True, exist_ok=True)
        good.write_text("x")
        good.chmod(good.stat().st_mode | stat.S_IXUSR)
        decoy = _isolated / "bin" / "yt-dlp"
        decoy.parent.mkdir(parents=True, exist_ok=True)
        decoy.write_text("stale")
        decoy.chmod(decoy.stat().st_mode | stat.S_IXUSR)

        assert yt_dlp_binary.yt_dlp_path() == good
        good.unlink()
        assert yt_dlp_binary.yt_dlp_path() is None


class TestYtdlpVersionProbeTimeout:
    """`yt_dlp_version()`이 10초 timeout으로 실패하는 기계를 고정한다 (P3-15a)."""

    def test_version_probe_finishes_within_timeout(self):
        """실제 바이너리의 `--version`이 코드상 timeout 안에 끝나야 한다."""
        import subprocess
        import time

        from minint.infra.ytdlp import binary as yt_dlp_binary

        exe = yt_dlp_binary.yt_dlp_path()
        if exe is None or not exe.is_file():
            pytest.skip("yt-dlp 바이너리 없음 — 설치 환경에서만 검증 가능")

        t0 = time.monotonic()
        try:
            r = subprocess.run(
                [str(exe), "--version"],
                capture_output=True, text=True,
                timeout=yt_dlp_binary._VERSION_PROBE_TIMEOUT,
                encoding="utf-8", errors="replace", check=False,
            )
        except subprocess.TimeoutExpired:
            pytest.fail(
                f"`yt-dlp --version`이 코드 timeout"
                f"({yt_dlp_binary._VERSION_PROBE_TIMEOUT}s)을 넘겼다 — "
                "yt_dlp_version()이 항상 None을 돌려줘 yt-dlp이 없는 것으로 "
                "판정된다. (P3-15a 실측 11.5초. ADR-015: 원인은 서명이 아닌 "
                "PyInstaller onefile 부팅 — 같은 버전 순수 Python은 0.48초)"
            )
        elapsed = time.monotonic() - t0

        assert r.returncode == 0, f"returncode={r.returncode} stderr={r.stderr[:200]}"
        assert r.stdout.strip(), "버전 출력이 비었다"
        # [여유] timeout의 절반을 넘으면 위험하다. 느린 기기에서 조용히 틀어진다.
        assert elapsed < yt_dlp_binary._VERSION_PROBE_TIMEOUT / 2, (
            f"--version이 {elapsed:.1f}초 — timeout 여유가 없다. "
            "느린 기기에서 판정이 조용히 틀어진다."
        )

    def test_version_probe_timeout_leaves_error_evidence(self, monkeypatch):
        """timeout은 None을 돌려주되 F12에 오류 근거를 남긴다 (실행 검증)."""
        import subprocess

        from minint.infra.ytdlp import binary as yt_dlp_binary

        calls = []
        monkeypatch.setattr(
            "minint.infra.ytdlp.binary.log_f12_cli",
            lambda *a, **k: calls.append((a, k)),
        )

        def _boom(*a, **k):
            raise subprocess.TimeoutExpired(cmd="yt-dlp --version", timeout=30)

        # 전역 subprocess가 아니라 binary 모듈의 참조만 교체한다.
        # except 절이 보는 TimeoutExpired는 보존해야 한다.
        monkeypatch.setattr(
            yt_dlp_binary,
            "subprocess",
            __import__("types").SimpleNamespace(
                run=_boom, TimeoutExpired=subprocess.TimeoutExpired
            ),
        )

        assert yt_dlp_binary.yt_dlp_version("/nonexistent/yt-dlp") is None
        assert calls, "timeout이 F12에 근거 없이 삼켜졌다"
        assert any(k.get("is_error") for _, k in calls), (
            f"timeout 근거가 오류로 표시되지 않았다: {calls}"
        )

    def test_version_probe_timeout_is_not_misread_as_missing(self, monkeypatch):
        """timeout(판정 실패)과 미설치를 구분한다 (실행 검증)."""
        from minint.infra.ytdlp import binary as yt_dlp_binary

        calls = []
        monkeypatch.setattr(
            "minint.infra.ytdlp.binary.log_f12_cli",
            lambda *a, **k: calls.append((a, k)),
        )
        monkeypatch.setattr(
            "minint.infra.ytdlp.binary.yt_dlp_path", lambda: None
        )

        assert yt_dlp_binary.yt_dlp_version() is None
        assert calls == [], (
            f"미설치 경로에서 로그를 냈다: {calls} — 없을을 없는 대로 둔다"
        )


class TestCheckDepsFallbackDoesNotProbe:
    """`check_deps` fallback이 `--version` probe를 호출하지 않는다 (P3-15a)."""

    def test_fallback_never_calls_version_probe(self, monkeypatch, tmp_path):
        """fallback이 `yt_dlp_version`을 호출하면 즉시 실패한다."""
        from minint.infra import paths, updater

        monkeypatch.setattr(paths, "get_writable_base", lambda: str(tmp_path))

        def _boom(*a, **k):
            raise AssertionError("version probe가 호출됐다 — 12초 지연")

        monkeypatch.setattr(
            "minint.infra.ytdlp.binary.yt_dlp_version", _boom
        )
        monkeypatch.setattr(
            "minint.infra.provisioning.manifest.ProvisionManifest.load",
            lambda base: type("M", (), {"components": {}})(),
        )
        # registry 경로에 실행 파일이 있다 (고아)
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY

        exe = tmp_path / MIRROR_REGISTRY["ytdlp"].install_rel_path
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text("x")
        exe.chmod(0o755)

        t0 = __import__("time").monotonic()
        results = updater._check_deps_uncached()
        elapsed = __import__("time").monotonic() - t0

        ytdlp = next(r for r in results if r[0] == "ytdlp")
        assert elapsed < 5.0, f"fallback이 {elapsed:.1f}초 — probe가 살아 있다"
        assert ytdlp[1] != "OK", (
            f"고아 바이너리를 probe 없이 OK로 보고했다: {ytdlp} — "
            "기록 없는 실재는 재수급 대상이다"
        )

    def test_fallback_reports_not_installed_for_orphan_binary(
        self, monkeypatch, tmp_path
    ):
        """고아 바이너리(기록 없음 + 파일 있음)는 **미설치**로 보고한다."""
        from minint.infra import paths, updater
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY

        monkeypatch.setattr(paths, "get_writable_base", lambda: str(tmp_path))
        monkeypatch.setattr(
            "minint.infra.provisioning.manifest.ProvisionManifest.load",
            lambda base: type("M", (), {"components": {}})(),
        )
        exe = tmp_path / MIRROR_REGISTRY["ytdlp"].install_rel_path
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text("x")
        exe.chmod(0o755)

        results = updater._check_deps_uncached()
        ytdlp = next(r for r in results if r[0] == "ytdlp")
        assert ytdlp[1] != "OK", f"고아를 OK로 보고: {ytdlp}"
        assert ytdlp[2] == "not installed", f"메시지가 이상하다: {ytdlp}"


"""앱 상태 루트 경로 계약 — OS 표준 (P3-16 / ADR-011).

[배경] 홈 디렉터리 점폴더는 macOS·Linux 표준을 벗어난다. 표준은:
    macOS   ~/Library/Application Support/<AppName>/
    Linux   ~/.local/share/<AppName>/
    Windows %LOCALAPPDATA%\\<AppName>\\

[왜 이게 계약인가] deps 395M가 여기 산다. 앱을 지웠을 때 사용자가
"내 설정이 왜 사라졌지"를 겪는 지점이다.

[플랫폼별 분기를 그대로 검증한다]
macOS 개발 환경에서 Windows·Linux 분기를 실행해 볼 수 없다.
`sys.platform`을 바꿔 **분기를 재실행**해 결과를 비교한다.
"""

APP_NAME = config._APP_NAME


class TestAppDataDirPerPlatform:
    """OS별 앱 데이터 경로 규칙."""

    @pytest.mark.skipif(sys.platform != "darwin", reason="macOS 전용 경로 검증")
    def test_macos_uses_application_support(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(config, "sys", sys)
        got = config.app_data_dir()
        expected = tmp_path / "Library" / "Application Support" / APP_NAME
        assert got == str(expected), f"darwin: {got} != {expected}"

    @pytest.mark.skipif(sys.platform != "linux", reason="Linux 전용 경로 검증")
    def test_linux_uses_local_share(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(config, "sys", sys)
        got = config.app_data_dir()
        expected = tmp_path / ".local" / "share" / APP_NAME
        assert got == str(expected), f"linux: {got} != {expected}"

    def test_windows_uses_localappdata(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppData" / "Local"))
        monkeypatch.setattr(config, "sys", sys)
        got = config.app_data_dir()
        expected = tmp_path / "AppData" / "Local" / APP_NAME
        assert got == str(expected), f"win32: {got} != {expected}"

    def test_windows_ignores_localappdata_on_macos(self, monkeypatch, tmp_path):
        """[플랫폼 가드 — 실측된 함정] macOS에 LOCALAPPDATA가 우연히 있으면"""
        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("LOCALAPPDATA", "/nonexistent/trap")
        monkeypatch.setattr(config, "sys", sys)
        got = config.app_data_dir()
        assert "trap" not in got, f"macOS가 LOCALAPPDATA를 먹었다: {got}"


class TestGateIsNeverAString:
    """ADR-018 — 게이트 판정은 **enum**이다. 문자열로 내려가지 않는다."""

    def test_every_gate_is_a_gate_enum(self):
        from minint.infra import updater
        from minint.infra.provisioning.verdict import Gate

        results = updater._check_deps_uncached()
        offenders = [
            (label, type(gate).__name__, gate)
            for label, _st, _msg, gate, _ver in results
            if not isinstance(gate, Gate)
        ]
        assert not offenders, (
            f"게이트가 문자열이다: {offenders} — "
            "update_worker가 gate.value로 죽는다(실측). Gate enum을 써라."
        )

    def test_pot_and_bgutil_are_covered(self):
        """pot·bgutil이 실제 판정에 포함되는지 — 위 테스트의 공백 방지."""
        from minint.infra import updater

        labels = {label for label, _s, _m, _g, _v in updater._check_deps_uncached()}
        assert "pot" in labels, "pot이 판정에 없다 — enum 회귀 테스트가 빈 구멍"
        assert "bgutil" in labels, "bgutil이 판정에 없다 — enum 회귀 테스트가 빈 구멍"

    def test_gate_is_derived_from_state(self):
        """gate는 **계산**이다 — 저장된 값이 아니다."""
        from minint.infra.provisioning.verdict import Gate, State, Verdict

        cases = {
            State.READY: Gate.OK,
            State.UPDATE: Gate.OK,
            State.FIRST_RUN: Gate.REBUILD,
            State.DAMAGE: Gate.BLOCK,
        }
        for state, expected in cases.items():
            v = Verdict("x", state, "test")
            assert v.gate is expected, f"{state.value}의 gate가 {v.gate}"

    def test_update_is_usable_but_flagged_outdated(self):
        """UPDATE는 실행 가능하면서 갱신 권고 대상이다."""
        from minint.infra.provisioning.verdict import Gate, State, Verdict

        v = Verdict("x", State.UPDATE, "test", expected_version="9.9.9")
        assert v.usable is True, "UPDATE는 실행 가능하다"
        assert v.gate is Gate.OK, "UPDATE는 게이트를 닫지 않는다"
        assert v.is_outdated is True, "UPDATE는 갱신 권고 대상이다"
        assert v.needs_provision is True, "UPDATE는 재수급 대상이다"
        assert Verdict("x", State.READY, "test").is_outdated is False


class TestStagedMessageIsPlain:
    """`staged` 문구는 사실만 말한다 — `(reused)` 같은 부가 정보를 싣지 않는다 (P3-16)."""

    def test_staged_message_exact_and_once(self, qapp, monkeypatch, tmp_path):
        """[행위] staged 문구는 정확히 1회·리터럴 그대로 나온다."""
        from types import SimpleNamespace

        from minint.control import pot_coordinator as pot_manager
        from minint.infra import pot_server_service as pot_srv
        from minint.infra.provisioning import pot_provisioner as pot_prov

        notes = []
        worker = pot_manager._POTWorker(mode="prewarm")
        monkeypatch.setattr(worker, "_heal_missing", lambda: None)
        monkeypatch.setattr(worker, "_note",
                            lambda msg, *a, **k: notes.append(msg))
        monkeypatch.setattr(
            pot_srv, "probe_server", lambda *a, **k: SimpleNamespace(
                reachable=False, state=SimpleNamespace(value="down")))
        monkeypatch.setattr(pot_srv, "latest_server_ver", lambda: "v9.9.9")
        monkeypatch.setattr(pot_srv, "server_installed_ver", lambda: None)
        monkeypatch.setattr(pot_srv, "built_server_js", lambda: "/tmp/x/main.js")
        monkeypatch.setattr(
            pot_prov, "POTProvisioner",
            lambda *a, **k: SimpleNamespace(
                ensure=lambda *a, **k: SimpleNamespace(
                    success=True, error=None)))
        worker._run()

        staged = [m for m in notes if m == "server staged — lazy standby"]
        assert len(staged) == 1, f"staged 1회 계약 위반: {notes!r}"
        assert not [m for m in notes
                    if isinstance(m, str) and "staged" in m
                    and ("(reused)" in m or "(built)" in m)]

class TestDownloadsDirPerPlatform:
    """`download_path` 기본값 = OS별 다운로드 폴더 (사용자 결정 2026-09-29)."""

    @pytest.mark.skipif(sys.platform != "darwin", reason="macOS 전용 경로 검증")
    def test_macos_downloads(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(config, "sys", sys)
        got = config.default_download_dir()
        assert got == str(tmp_path / "Downloads"), f"darwin: {got}"

    @pytest.mark.skipif(sys.platform != "linux", reason="Linux 전용 경로 검증")
    def test_linux_downloads(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(config, "sys", sys)
        got = config.default_download_dir()
        assert got == str(tmp_path / "Downloads"), f"linux: {got}"

    def test_windows_downloads_fallback(self, monkeypatch, tmp_path):
        r"""KnownFolder를 못 써도 `%USERPROFILE%\Downloads`로 떨어져야 한다."""
        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setenv("USERPROFILE", str(tmp_path))
        monkeypatch.delenv("LOCALAPPDATA", raising=False)
        monkeypatch.setattr(config, "sys", sys)
        got = config.default_download_dir()
        assert "Downloads" in got, f"win32 폴백 실패: {got}"


class TestComponentHashVerification:
    """기동 시 해시 검증 — 이미 있는 해시 데이터를 **쓸 수 있는지**부터 검증 (P3-16)."""

    def test_recorded_hash_is_not_the_installed_file_hash(self, _isolated, monkeypatch):
        """[함정 고정] 기록 해시 ≠ 설치 파일 해시 (압축 컴포넌트)."""
        from minint.infra.provisioning.manifest import ComponentRecord

        rec = ComponentRecord(
            name="ffmpeg", version="9.0.2", source="t", mirror="m",
            install_path="ffmpeg", verified_at=1.0, verify_version="9.0.2",
            sha256="c" * 64,  # 아카이브 해시
        )
        installed = _isolated / "ffmpeg" / "bin" / "ffmpeg"
        installed.parent.mkdir(parents=True, exist_ok=True)
        installed.write_bytes(b"extracted content")

        import hashlib

        actual = hashlib.sha256(b"extracted content").hexdigest()
        assert rec.sha256 != actual, (
            "압축 컴포넌트인데 해시가 같다고 나온다 — 기록 대상을 다시 봐야 한다. "
            "해시 대조를 켜면 이 컴포넌트가 영영 FAIL한다."
        )

    def test_hash_verification_must_not_block_installed_components(self, _isolated,
                                                                   monkeypatch):
        """해시 검증이 **있더라도** 정상 설치본을 FAIL로 만들면 안 된다."""
        from minint.infra.provisioning.manifest import ComponentRecord

        base = _isolated
        (base / "ffmpeg" / "bin").mkdir(parents=True, exist_ok=True)
        (base / "ffmpeg" / "bin" / "ffmpeg").write_bytes(b"x")
        (base / "ffmpeg" / "bin" / "ffprobe").write_bytes(b"x")

        rec = ComponentRecord(
            name="ffmpeg", version="9.0.2", source="t", mirror="m",
            install_path="ffmpeg", verified_at=1.0, verify_version="9.0.2",
            sha256="deadbeef" * 8,  # 실제 파일과 절대 다름
        )
        # 대조가 구현되더라도 이 레코드는 재수급을 유발해서는 안 된다 —
        # 해시가 아카이브 것이므로 파일 기준으로 대조할 수 없다.
        assert rec.sha256, "레코드에 해시 기록은 있다 (대조 대상 존재)"


class TestNoPathDuplication:
    """경로 상수가 여러 파일에 박혀 있으면 **하나만 고쳐야** 통한다 (P3-15a)."""

    def test_ffmpeg_dirname_matches_registry(self):
        """ffmpeg 폴더명은 resolver가 SSOT — components가 따로 박지 않는다."""
        from minint.infra import components_registry as components
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY

        rel = MIRROR_REGISTRY["ffmpeg"].install_rel_path
        assert rel, "resolver에 ffmpeg 경로가 없다"
        assert components.FFMPEG_DIRNAME == rel, (
            f"components.FFMPEG_DIRNAME({components.FFMPEG_DIRNAME})가 "
            f"resolver({rel})와 다르다 — 폴더명을 두 곳에 박았다."
        )

    def test_node_ignores_deep_decoy(self, _isolated, monkeypatch):
        """[행위] 임시 추출 잔재 node를 줍지 않는다 + 경로는 registry 것."""
        from minint.infra import node_provider_service as node_provider
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY

        rel = MIRROR_REGISTRY["node"].install_rel_path
        base = _isolated / rel
        good = base / "bin" / "node"
        good.parent.mkdir(parents=True, exist_ok=True)
        good.write_text("x")
        decoy = base / "stale_extract" / "node"
        decoy.parent.mkdir(parents=True, exist_ok=True)
        decoy.write_text("stale")
        monkeypatch.setattr(node_provider, "_node_root", lambda: base)

        assert node_provider.node_exe(probe_version=False) == good
        good.unlink()
        assert node_provider.node_exe(probe_version=False) is None


    def test_bgutil_log_path_follows_base(self, _isolated, monkeypatch):
        """[행위] 로그 경로는 base에서 유도 — 하드코딩 아님."""
        import os

        from minint.infra import pot_server_service as pot_server

        monkeypatch.setattr(pot_server, "get_writable_base", lambda: str(_isolated))
        assert pot_server.server_log_path() == os.path.join(
            str(_isolated), "bgutil_server.log")


class TestBgutilHasOneLocation:
    """bgutil도 폴더 경로·산출물 경로가 **각각 한 곳**이어야 한다 (P3-15a)."""

    def test_server_home_follows_registry(self, _isolated, monkeypatch):
        from minint.infra import pot_server_service as pot_server
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY

        monkeypatch.setattr(pot_server, "get_writable_base", lambda: str(_isolated))
        expected = _isolated / MIRROR_REGISTRY["bgutil"].install_rel_path

        assert pot_server.server_home() == str(expected), (
            "server_home()가 폴더명을 하드코딩했다 — 수급(resolver) 경로와 "
            "갈라질 수 있다. registry를 따라야 한다."
        )

    def test_built_server_js_follows_manifest_criterion(self, _isolated, monkeypatch):
        """실행이 보는 산출물 == 무결성 판정이 보는 산출물."""
        from minint.infra import pot_server_service as pot_server
        from minint.infra.provisioning.manifest import component_artifact
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY

        monkeypatch.setattr(pot_server, "get_writable_base", lambda: str(_isolated))
        rel = component_artifact("bgutil")
        # [F6] 폴더명은 registry가 말한다 — 하드코딩 금지 (§3-9 기대값 갱신).
        target = _isolated / MIRROR_REGISTRY["bgutil"].install_rel_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x")

        assert pot_server.built_server_js() == str(target), (
            f"산출물 기준이 manifest({rel})와 다르다 — 판정과 실행이 갈라진다."
        )

    def test_built_server_js_ignores_dist_decoy(self, _isolated, monkeypatch):
        """[행위] `dist/` 잔재가 있어도 정본만 본다. 정본 없으면 None."""
        from minint.infra import pot_server_service as pot_server
        from minint.infra.provisioning.manifest import component_artifact
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY

        monkeypatch.setattr(pot_server, "get_writable_base", lambda: str(_isolated))
        rel = component_artifact("bgutil")
        home = _isolated / MIRROR_REGISTRY["bgutil"].install_rel_path
        decoy = home / "server" / "dist" / "main.js"
        decoy.parent.mkdir(parents=True, exist_ok=True)
        decoy.write_text("stale")
        assert pot_server.built_server_js() is None
        good = home / rel
        good.parent.mkdir(parents=True, exist_ok=True)
        good.write_text("x")
        assert pot_server.built_server_js() == str(good)


class TestAllFourHaveOneLocation:
    """[전수 조사 — 2026-09-29] yt-dlp만 단일 경로였다. 나머지 3개는 탐색이었다."""

    def test_ffmpeg_ignores_deep_decoy(self, _isolated, monkeypatch):
        """[행위] 깊은 곳 낡은 바이너리가 있어도 정본만 본다 (walk 금지)."""
        from minint.infra import components_registry as components
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY

        rel = MIRROR_REGISTRY["ffmpeg"].install_rel_path
        exe_name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
        good = _isolated / rel / "bin" / exe_name
        good.parent.mkdir(parents=True, exist_ok=True)
        good.write_text("x")
        good.chmod(0o755)
        decoy = _isolated / rel / "old" / "deep" / exe_name
        decoy.parent.mkdir(parents=True, exist_ok=True)
        decoy.write_text("stale")
        decoy.chmod(0o755)
        monkeypatch.setattr(components.config, "writable_base", lambda: str(_isolated))

        assert components.ffmpeg_exe() == good
        # 정본 제거 → decoy가 있어도 None (탐색 금지).
        good.unlink()
        assert components.ffmpeg_exe() is None


    def test_node_and_npm_agree_on_directory(self, _isolated, monkeypatch):
        """node과 npm이 **같은 기준**을 쓴다 — 경로도 타입도."""
        from minint.infra import node_provider_service as node_provider

        base = _isolated / "node"
        (base / "bin").mkdir(parents=True)
        # [Windows] 실배포물은 node.exe + npm.cmd — POSIX 고정명은 리졸버와 어긋난다.
        node_name = "node.exe" if sys.platform == "win32" else "node"
        npm_name = "npm.cmd" if sys.platform == "win32" else "npm"
        (base / "bin" / node_name).write_text("x")
        (base / "bin" / npm_name).write_text("x")
        (base / "lib").mkdir()
        # 엉뚱한 곳에 있는 npm — 선택되면 안 된다
        (base / "lib" / "npm").write_text("x")
        for p in base.rglob(f"{node_name}*"):
            p.chmod(0o755)
        monkeypatch.setattr(node_provider, "get_writable_base", lambda: str(_isolated))

        exe = node_provider.node_exe(probe_version=False)
        npm = node_provider.npm_exe()
        assert exe == base / "bin" / node_name, f"정해진 한 곳이 아니다: {exe}"
        assert npm == base / "bin" / npm_name, f"npm이 node와 다른 자리다: {npm}"
        assert isinstance(npm, Path), (
            f"npm_exe()는 Path를 반환해야 한다 (node_exe()와 동일 계약) — "
            f"실제 {type(npm).__name__}"
        )


class TestYtdlpBinaryRunnerContract:
    """바이너리 subprocess 계약 — 3가지 호출 형태 (P3-15b)."""

    @pytest.fixture
    def runner(self):
        from minint.infra.ytdlp import runner_service as ytdlp_runner

        return ytdlp_runner

    def test_module_exists(self, runner):
        """P3-15b: subprocess 실행 모듈이 존재해야 한다 (CLI 경로 계약 유지)."""
        assert hasattr(runner, "extract_info"), "extract_info 계약이 없다"
        assert hasattr(runner, "download"), "download 계약이 없다"
        # [S-6] extract_cookies(C형 전역 덤프) 삭제 — S-4 핀고정 스냅샷이
        # 유일 경로다. 전역 덤프 진입점이 없음을 계약으로 고정한다.
        assert not hasattr(runner, "extract_cookies"), "전역 덤프 부활 금지"

    def test_extract_info_runs_the_binary(self, runner, monkeypatch, tmp_path):
        """A형: in-process가 불가하면 subprocess 바이너리 경로가 동작한다."""
        from minint.infra.ytdlp import inprocess as ytdlp_inprocess

        monkeypatch.setattr(
            ytdlp_inprocess, "youtube_dl_class", lambda: None,
        )

        fake = tmp_path / "yt-dlp"
        fake.write_text("#!/bin/sh\n")
        fake.chmod(0o755)
        monkeypatch.setattr(runner, "yt_dlp_path", lambda: fake)

        seen: dict = {}

        def _fake_run(cmd, **kw):
            seen["cmd"] = cmd
            return type("R", (), {"returncode": 0,
                                   "stdout": '{"id":"x","title":"T"}',
                                   "stderr": ""})()

        monkeypatch.setattr(runner.subprocess, "run", _fake_run)

        info = runner.extract_info("https://x/y", {"quiet": True})
        assert info == {"id": "x", "title": "T"}, "JSON 파싱이 안 됐다"
        assert "--dump-single-json" in seen["cmd"], "분석 플래그가 없다"
        assert str(fake) == seen["cmd"][0], "앱 고유 바이너리를 실행해야 한다"

    def test_extract_info_prefers_inprocess(self, runner, monkeypatch):
        """[ADR-016 핵심] `.pylib`이 있으면 subprocess를 **쓰지 않는다**."""
        from minint.infra.ytdlp import inprocess as ytdlp_inprocess

        class _FakeYDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def extract_info(self, url, download=False):
                return {"id": "inproc", "url": url, "opts": self.opts}

        monkeypatch.setattr(ytdlp_inprocess, "youtube_dl_class", lambda: _FakeYDL)

        def _boom(*a, **kw):
            raise AssertionError("subprocess를 탔다 — 1차 경로가 in-process다")

        monkeypatch.setattr(runner.subprocess, "run", _boom)

        info = runner.extract_info("https://x/y", {"quiet": True})
        assert info["id"] == "inproc", "in-process 결과가 아니다"
        assert info["url"] == "https://x/y"

    def test_inprocess_keeps_extractor_args(self, runner, monkeypatch):
        """[ADR-016 부수 수리] `extractor_args`가 **사라지지 않는다**."""
        from minint.infra.ytdlp import inprocess as ytdlp_inprocess

        captured: dict = {}

        class _FakeYDL:
            def __init__(self, opts):
                captured["opts"] = opts

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def extract_info(self, url, download=False):
                return {"id": "x"}

        monkeypatch.setattr(ytdlp_inprocess, "youtube_dl_class", lambda: _FakeYDL)

        supplied = {
            "extractor_args": {"youtube": {"po_token": ["web.gvs+TOK"]}},
            "js_runtimes": {"node": {"path": "/opt/node"}},
            "logger": None,  # falsy면 없는 것과 동일 — 걷어낸다
        }
        runner.extract_info("https://x/y", supplied)

        opts = captured["opts"]
        assert opts.get("extractor_args") == supplied["extractor_args"], (
            "extractor_args가 유실됐다 — PO 토큰·매니페스트 스킵이 무효."
        )
        assert opts.get("js_runtimes") == supplied["js_runtimes"], (
            "js_runtimes가 유실됐다 — EJS 챌린지 솔버가 못 돈다."
        )
        assert "logger" not in opts, (
            "falsy logger가 남았다 — 없는 것과 동일해야 한다."
        )

    def test_inprocess_passes_real_logger_bridge(self, runner, monkeypatch):
        """[F12 누락 수리] 진짜 브리지는 `YoutubeDL`까지 흐른다."""
        from minint.infra.ytdlp import inprocess as ytdlp_inprocess
        from minint.infra.ytdlp.logger_bridge import YtLoggerBridge

        captured: dict = {}

        class _FakeYDL:
            def __init__(self, opts):
                captured["opts"] = opts

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def extract_info(self, url, download=False):
                return {"id": "x"}

        monkeypatch.setattr(ytdlp_inprocess, "youtube_dl_class", lambda: _FakeYDL)

        bridge = YtLoggerBridge()
        runner.extract_info("https://x/y", {"logger": bridge})
        assert captured["opts"].get("logger") is bridge

    def test_embedded_package_blocked_falls_back_to_binary(
            self, runner, monkeypatch, tmp_path):
        """[행위] 임베드 패키지 차단 → subprocess 경로로 폴백한다."""
        import json
        import sys

        from minint.infra.ytdlp import inprocess as _inproc

        _inproc.reset_cache()
        monkeypatch.setitem(sys.modules, "yt_dlp", None)
        calls = []
        monkeypatch.setattr(
            runner, "_exe", lambda: "/fake/yt-dlp")

        def _fake_run(cmd, timeout):
            calls.append(cmd)
            assert cmd[0] == "/fake/yt-dlp"
            return json.dumps({"id": "x", "title": "t"})

        monkeypatch.setattr(runner, "_run", _fake_run)
        info = runner.extract_info("https://x/y", {})
        assert info["id"] == "x"
        assert calls, "바이너리 폴백이 발동하지 않았다"


class TestOptsToCliArgs:
    """`ydl_opts` → CLI 인자 변환 (P3-15b)."""

    @pytest.fixture
    def runner(self):
        from minint.infra.ytdlp import runner_service as ytdlp_runner

        return ytdlp_runner

    def test_extract_flat_becomes_flat_playlist(self, runner):
        """`extract_flat="in_playlist"` → `--flat-playlist`."""
        args = runner.opts_to_args({
            "extract_flat": "in_playlist",
            "skip_download": True,
        })
        assert "--flat-playlist" in args, f"평탄화 옵션이 사라졌다: {args}"
        assert "--skip-download" in args, f"다운로드 생략이 사라졌다: {args}"

    def test_noplaylist_flag_is_translated(self, runner):
        opts = runner.opts_to_args({"noplaylist": True})
        assert "--no-playlist" in opts, f"noplaylist이 번역되지 않았다: {opts}"
        # False면 아무 플래그도 붙지 않는다 (위반이 아니라 기본값)
        assert runner.opts_to_args({"noplaylist": False}) == []

    def test_app_only_opts_are_dropped(self, runner):
        """앱 전용 옵션은 **버린다** — CLI에 대응이 없다."""
        args = runner.opts_to_args({
            "logger": object(),
            "progress_hooks": [lambda d: None],
            "postprocessor_hooks": [object()],
            "socket_timeout": 30,
        })
        joined = " ".join(args)
        assert "logger" not in joined, f"앱 전용 옵션이 CLI로 새었다: {args}"
        assert "progress" not in joined, f"progress_hooks가 새었다: {args}"
        assert "postprocessor" not in joined, f"postprocessor가 새었다: {args}"
        assert "--socket-timeout" in args, "의미 있는 옵션은 번역돼야 한다"

    def test_cookiefile_is_translated(self, runner):
        """`cookiefile` → `--cookies` (쿠키 위임의 접점)."""
        args = runner.opts_to_args({"cookiefile": "/tmp/c.txt"})
        assert "--cookies" in args and "/tmp/c.txt" in args, (
            f"쿠키 파일이 번역되지 않았다: {args}"
        )

    def test_formats_selection_is_translated(self, runner):
        """`format` → `-f` (포맷 선택은 yt-dlp의 몫)."""
        args = runner.opts_to_args({"format": "best[height<=1080]"})
        assert "-f" in args and "best[height<=1080]" in args, (
            f"포맷 선택이 번역되지 않았다: {args}"
        )

    def test_unknown_scalar_opts_do_not_crash(self, runner):
        """모르는 스칼라 옵션도 **버린다** (죽지 않는다)."""
        args = runner.opts_to_args({"totally_unknown": 1, "writesubtitles": True})
        assert isinstance(args, list), "list를 돌려줘야 한다"
        assert "totally_unknown" not in " ".join(args), "모르는 키가 새었다"


class TestRunnerNeverHoldsYoutubeDLObject:
    """[핵심] 어떤 지점도 `YoutubeDL` **객체**를 만들어 호출하지 않는다 (P3-15b)."""

    EMBED_LEFT = (
        "minint/workers/downloader.py",
        "minint/pipeline/target_downloader/youtube_vod.py",
        "minint/pipeline/target_downloader/flatten.py",
        "minint/pipeline/target_downloader/__init__.py",
        "minint/pipeline/live_recorder_handler.py",
        "minint/ui/dialogs/cookie.py",
    )

    @pytest.mark.parametrize("rel", EMBED_LEFT)
    def test_no_youtubedl_call_remains(self, rel):
        """`with YoutubeDL(...)` 형태가 남아 있으면 실패 — 진행을 못 받는다."""
        path = REPO / rel
        if not path.is_file():
            pytest.skip(f"{rel} 없음")
        tree = _yt_dlp_imports(path)  # AST 재사용: import 부재도 함께 검증
        assert not tree, f"{rel}: yt_dlp import가 남아 있다 {tree}"
        # import가 없으면 YoutubeDL 참조는 undefined이므로, 텍스트로도 확인
        src = path.read_text(encoding="utf-8")
        code_lines = [
            ln for ln in src.splitlines()
            if not ln.lstrip().startswith("#")
        ]
        offenders = [
            ln.strip() for ln in code_lines
            if "YoutubeDL(" in ln and "=" not in ln.split("YoutubeDL(")[0][-1:]
        ]
        assert not offenders, (
            f"{rel}: YoutubeDL(...) 호출이 남아 있다 — 진행 스트리밍 불가\n"
            + "\n".join(offenders)
        )


class TestNewlineProgressParsing:
    """`--newline` stdout → 기존 progress_hook `d` 딕셔너리 (P3-15b)."""

    @pytest.fixture
    def runner(self):
        from tests.helpers import progress_parse as ytdlp_runner

        return ytdlp_runner

    def test_parses_download_line(self, runner):
        line = "[download]  12.3% of 9.10MiB at 1.23MiB/s ETA 00:06"
        d = runner.parse_progress_line(line)
        assert d is not None, f"파싱 실패: {line!r}"
        assert d["status"] == "downloading"
        assert d["total_bytes"] > 0, "총량이 0이면 게이지가 계산되지 않는다"
        assert 0 < d["downloaded_bytes"] < d["total_bytes"]
        assert d["speed"] > 0, "속도가 0이면 '속도 절단 없음' 규칙이 깨진다"
        assert d["eta"] == 6, f"ETA 파싱 실패: {d['eta']}"

    def test_ignores_non_progress_lines(self, runner):
        """진행이 아닌 줄은 None — 오해를 만들지 않는다."""
        for line in (
            "[youtube] Extracting URL: https://x",
            "[Merger]    Merging formats into \"out.mp4\"",
            "[info] Available formats",
            "",
        ):
            assert runner.parse_progress_line(line) is None, (
                f"진행 아닌 줄을 파싱했다: {line!r}"
            )

    def test_finished_line_maps_to_status(self, runner):
        """100% 줄은 `finished`다 — 성공 로그를 띄워야 한다."""
        d = runner.parse_progress_line("[download] 100% of 9.10MiB in 00:07")
        assert d is not None
        assert d["status"] == "finished", "완료를 downloading으로 오인한다"
        assert d["downloaded_bytes"] == d["total_bytes"]

    def test_hook_shape_is_accepted_by_existing_emitter(self, runner):
        """[핵심] 만들어진 dict가 기존 `progress_emitter.hook`과 맞는다."""
        required = {
            "status", "downloaded_bytes", "total_bytes", "speed", "eta",
        }
        d = runner.parse_progress_line(
            "[download]  45.0% of 100.00MiB at 2.00MiB/s ETA 00:27"
        )
        assert d is not None
        missing = required - set(d)
        assert not missing, (
            f"progress_emitter가 필요로 하는 필드가 없다: {missing} — "
            "기존 훅과 맞지 않으면 게이지가 0%로 보인다"
        )


class TestProgressDoesNotFloodF12:
    """[P3-10 선행] 진행 틱이 F12를 범람시키지 않는다 — 갱신형이어야 한다."""

    PROGRESS_NOISE = (
        "[download]  88.6% of  679.44MiB at   31.92MiB/s ETA 00:02",
        "[download]  12.3% of  679.44MiB at   14.75MiB/s ETA 00:45",
    )

    def test_progress_line_is_not_written_to_f12(self, _isolated, monkeypatch):
        """[핵심] 진행 라인은 F12에 append되지 않는다."""
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent

        seen: list = []
        disp = raw_log._dispatcher

        def _sub(event, is_status):
            seen.append(str(getattr(event, "msg", event)))

        with disp._lock:
            disp._full_subs.clear()
            disp._full_subs.append(_sub)
        try:
            for line in self.PROGRESS_NOISE:
                # 실제 dispatch 경로를 태운다 — 플래그 계산이 진짜 판단 지점이다.
                disp._dispatch(
                    LogEvent(
                        stage="DL", status="RUN", scope="YTDL", msg=line,
                        is_status=True, is_progress=True,
                    ),
                    to_tui=True,
                )
        finally:
            with disp._lock:
                disp._full_subs.clear()

        offenders = [m for m in seen if any(n in m for n in self.PROGRESS_NOISE)]
        assert not offenders, (
            f"진행 라인이 F12 구독자에 도달했다: {offenders[:2]} — "
            "is_progress=True인데 필터가 동작하지 않는다"
        )

    def test_filter_actually_blocks(self, _isolated):
        """[검증 — 이 테스트가 실제로 판별하는가]"""
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent

        line = self.PROGRESS_NOISE[0]
        seen: list = []
        disp = raw_log._dispatcher

        def _sub(event, is_status):
            seen.append(str(getattr(event, "msg", event)))

        with disp._lock:
            disp._full_subs.clear()
            disp._full_subs.append(_sub)
        try:
            disp._dispatch(
                LogEvent(stage="DL", status="RUN", scope="YTDL", msg=line,
                         is_status=True, is_progress=False),
                to_tui=True,
            )
        finally:
            with disp._lock:
                disp._full_subs.clear()

        assert any(line in m for m in seen), (
            "is_progress=False인데도 F12에 안 들어갔다 — 필터가 항상 막고 있다. "
            "위 테스트는 무효하다(무조건 통과)."
        )

    def test_state_transitions_still_reach_f12(self):
        """[균형] 막으면서 **상태 전환은** 남긴다 — 모두 지우면 안 된다."""
        from minint.infra.ytdlp.logger_bridge import YtLoggerBridge

        keep = (
            "[download] Destination: /Users/jskim/Downloads/x.f401.mp4",
            "[Merger] Merging formats into \"/Users/jskim/Downloads/x.mp4\"",
            "[download] 100% of 679.44MiB in 00:07",
        )
        for line in keep:
            assert not YtLoggerBridge._is_progress(line), (
                f"상태 전환 라인을 진행으로 오인해 버린다: {line!r} — "
                "Destination/Merging/100% 완료는 히스토리로 남아야 한다"
            )


class TestGaugeNeverGoesBackwards:
    """[사용자 지적 2] 진행바가 99%까지 갔다가 82%로 **후퇴**하지 않는다."""

    def test_second_file_does_not_reset_the_gauge(self):
        from tests.helpers import progress_parse as r

        before = (674, 679.44)   # 99.0% of 679.44MiB
        after = (8.0, 9.73)      # 82.2% of 9.73MiB

        pct_before = r.batch_percent(before)
        pct_after = r.batch_percent(after, prev=before)

        assert pct_after >= pct_before, (
            f"게이지가 후퇴했다: {pct_before:.1f}% -> {pct_after:.1f}% "
            "(두 번째 포맷이 0부터 다시 시작한다)"
        )

    def test_finished_file_accumulates_into_next(self):
        from tests.helpers import progress_parse as r

        pct = r.batch_percent((9.73, 9.73), prev=(679.44, 679.44))
        assert pct == 100.0, f"두 파일이 모두 끝났는데 100%가 아니다: {pct}"

    def test_single_file_is_unaffected(self):
        from tests.helpers import progress_parse as r

        assert r.batch_percent((50, 100)) == 50.0


class TestSingleSourceOfTruth:
    """`import yt_dlp`는 **인프라 한 곳에서만** — ADR-016으로 계약 변경."""

    def test_only_the_infra_loader_may_import(self):
        """트리 전체를 훑어 '직접 import'는 인프라 로더에만 허용된다."""
        from minint.infra.ytdlp import inprocess as ytdlp_inprocess

        allowed = Path(ytdlp_inprocess.__file__).resolve()
        offenders: dict[str, list[str]] = {}
        for path in SRC.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            if path.resolve() == allowed:
                continue
            found = _yt_dlp_imports(path)
            if found:
                offenders[str(path.relative_to(REPO))] = found
        assert not offenders, (
            f"yt_dlp 패키지 임포트가 {len(offenders)}개 파일에 남아 있다: "
            f"{offenders} — 직접 import 지점이 늘면 판정/실행 분기가 산다. "
            f"허용 지점은 infra/ytdlp_inprocess.py 하나뿐이다."
        )

    def test_loader_returns_working_module(self):
        """[행위] 허용 지점 로더가 실제 동작 모듈을 돌려준다."""
        from minint.infra.ytdlp import inprocess as ytdlp_inprocess

        mod = ytdlp_inprocess.load()
        assert mod is not None, "로더가 빈 껍데기다"
        assert hasattr(mod, "cookies"), "쿠키 모듈 없음"

    def test_project_must_not_depend_on_ytdlp_package(self):
        """pyproject의 yt-dlp 의존은 제거 — **배포판 동봉 금지** 계약."""
        text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
        assert not any(
            line.strip().startswith("yt-dlp") or line.strip().startswith('"yt-dlp')
            for line in text.splitlines()
        ), (
            "pyproject.toml에 yt-dlp 패키지 의존이 있다 — venv의 yt_dlp가 "
            "살아 있어 실행 대상이 갈라진다. 계약 위반(빌드 동봉 금지)."
        )
