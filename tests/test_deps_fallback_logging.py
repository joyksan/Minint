"""deps 정합성 L0 Fast-Path 계약 — 엣지케이스 로깅 검증.

[목적] manifest miss / file gone / manifest hit 3분기를 실제로 태워서
       F12 전용 로그(log_f12_net)에 근거가 남는지 단언한다.

[계약]
- L0 hit   : manifest 레코드 + 파일 실존 → "L0 hit" 로그, subprocess 0회
- L0 miss  : manifest 미등록           → "no manifest record" 로그
- L0 miss  : manifest 있으나 파일 소실 → "file gone" 로그 (is_error=True)
- fallback : yt-dlp 실제 바이너리 탐색 → "fallback" 로그
"""
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def empty_base(tmp_path):
    """manifest가 비어 있는 writable_base (L0 miss 시나리오)."""
    return str(tmp_path / "chzzktube_empty")


@pytest.fixture
def spy_log_f12_net(monkeypatch):
    """log_f12_net 호출을 캡처하는 스파이 — (is_error, msg) 튜플 리스트 반환."""
    captured: list[tuple[bool, str]] = []

    def _spy(msg, is_error=False, **kwargs):
        captured.append((bool(is_error), str(msg)))

    import chzzktube.infra.updater as updater
    monkeypatch.setattr(updater, "log_f12_net", _spy)
    return captured


class TestL0FastPathLogging:
    """L0 Fast-Path 분기별 F12 로깅 계약."""

    def test_manifest_hit_is_silent(self, spy_log_f12_net, tmp_path, monkeypatch):
        """deps 정상 + 파일 실존 → OK 판정, 그리고 로그 없음 (조용해야 한다).

        [설계] 성공은 기본값이다. F12 로그는 diagnosing 용도이므로 비정상 경로에만
        남긴다. 정상 경로에 로그를 남기면 매 기동 60초마다 잡음만 늘어난다.

        [P3-16] 격리가 없었다. 실사용자 상태에 의존하다가
        `writable_base()`가 OS 표준으로 바뀌자 새 경로가 비어 있고
        `is_first_run()`이 True가 되어 **FETCH**가 반환되며 깨졌다.
        통과도 실패도 아닌 "자기 컴퓨터에 설치돼 있을 때만 검증" 상태였다.
        → 명시적으로 정상 상태를 만들어 검증한다.
        """
        import chzzktube.infra.paths as paths
        import chzzktube.infra.updater as updater
        from chzzktube.infra.provisioning.manifest import ComponentRecord
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        base = tmp_path / "state"
        rel = MIRROR_REGISTRY["ytdlp"].install_rel_path
        # [ADR-017] 산출물을 **registry 판정 표에서** 만든다.
        # 종전엔 `install_rel_path`를 파일로 만들어 파일 하나만 남겼다.
        # yt-dlp는 이제 디렉터리(패키지)라서, 옛 모양으로는
        # 정상인데 FAIL이 났다 — 배선 회귀가 아니라 fixture의 시대 잔재다.
        from chzzktube.infra.provisioning import manifest as _mf

        root = base / rel
        (root / "yt_dlp").mkdir(parents=True, exist_ok=True)
        for marker in _mf._MULTI_MARKER_PACKAGE.get("ytdlp", ()):
            p = root / marker
            if p.suffix:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("x")
            else:
                p.mkdir(parents=True, exist_ok=True)

        rec = ComponentRecord(
            name="ytdlp", version="2026.08.19", source="github",
            mirror="github_ytdl", install_path=rel,
            verified_at=1.0, verify_version="2026.08.19",
        )

        class _M:
            components = {"ytdlp": rec}

        monkeypatch.setattr(paths, "get_writable_base", lambda: str(base))
        from chzzktube.infra.provisioning import manifest as mf_mod
        monkeypatch.setattr(
            mf_mod.ProvisionManifest, "load", classmethod(lambda cls, b: _M())
        )

        results = updater._check_deps_uncached()
        status = {label: st for label, st, _, _ in results}

        assert status.get("ytdlp") == "OK", (
            f"정상 상태인데 OK가 아니다: {status.get('ytdlp')}"
        )

        # ytdlp가 정상 판정되었으면 ytdlp 관련 로그는 없어야 한다
        noise = [m for _, m in spy_log_f12_net if m.startswith("[ytdlp]")]
        assert not noise, f"정상 경로에 잡음이 남았다: {noise}"

    def test_manifest_miss_logs_no_record(self, empty_base, spy_log_f12_net, monkeypatch):
        """manifest 미등록 → 'no manifest record' 로그 (L0 miss)."""
        import chzzktube.infra.paths as paths
        import chzzktube.infra.updater as updater

        monkeypatch.setattr(paths, "get_writable_base", lambda: empty_base)

        updater._check_deps_uncached()

        miss = [m for _, m in spy_log_f12_net if "no manifest record" in m]
        assert miss, f"manifest miss 로그 누락. captured={spy_log_f12_net}"

    def test_file_gone_logs_as_error(self, tmp_path, spy_log_f12_net, monkeypatch):
        """manifest 레코드는 있으나 파일이 소실 → 'file gone' + is_error=True."""
        import chzzktube.infra.paths as paths
        import chzzktube.infra.updater as updater
        from chzzktube.infra.provisioning.manifest import ProvisionManifest

        base = tmp_path / "cz_gone"
        base.mkdir()
        # ytdlp 레코드를 심되 실제 파일은 만들지 않는다 → file gone 재현
        mf = ProvisionManifest.load(base)
        from chzzktube.infra.provisioning.manifest import ComponentRecord

        mf.components["ytdlp"] = ComponentRecord(
            name="ytdlp",
            version="0.0.0",
            source="github",
            mirror="github_ytdl",
            install_path="bin/yt-dlp-does-not-exist",
            verified_at=0.0,
            verify_version="0.0.0",
        )
        mf.save(base)

        monkeypatch.setattr(paths, "get_writable_base", lambda: str(base))

        updater._check_deps_uncached()

        gone = [(e, m) for e, m in spy_log_f12_net if "file gone" in m]
        assert gone, f"file gone 로그 누락. captured={spy_log_f12_net}"
        assert any(is_err for is_err, _ in gone), "file gone은 is_error=True여야 함"


class TestResolverReturnContract:
    """resolver 3종은 Path | None 을 반환해야 한다 (.exists() 호출 계약)."""

    def test_yt_dlp_path_returns_path(self, tmp_path, monkeypatch):
        """`yt_dlp_path()`는 `Path | None`을 반환한다 (.exists() 호출 계약).

        [P3-15a] 격리 없이 실 `~/.chzzktube`를 보고 있었다.
        경로가 `bin/` → `yt-dlp/`로 바뀌자 조용히 **skip**되기 시작했다
        ("yt-dlp 미설치"). 통과가 아니라 **아무것도 안 한 것**이었다 —
        이 테스트는 자기 컴퓨터에 yt-dlp이 있을 때만 검증한다.
        그래서 fixture로 경로를 만든 뒤 판정한다.
        """
        from chzzktube.infra.ytdlp import binary as yt_dlp_binary
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        monkeypatch.setattr(
            yt_dlp_binary, "get_writable_base", lambda: str(tmp_path)
        )
        rel = MIRROR_REGISTRY["ytdlp"].install_rel_path
        fake = tmp_path / rel
        fake.parent.mkdir(parents=True, exist_ok=True)
        fake.write_text("x")
        fake.chmod(0o755)

        exe = yt_dlp_binary.yt_dlp_path()
        assert isinstance(exe, Path), f"yt_dlp_path() must return Path, got {type(exe)}"
        assert exe.exists()

    def test_ffmpeg_exe_returns_path(self):
        from chzzktube.infra.components_registry import ffmpeg_exe

        exe = ffmpeg_exe()
        if exe is None:
            pytest.skip("ffmpeg 미설치")
        assert isinstance(exe, Path), f"ffmpeg_exe() must return Path, got {type(exe)}"
        assert exe.exists()

    def test_node_exe_returns_path(self):
        from chzzktube.infra.node_provider_service import node_exe

        exe = node_exe()
        if exe is None:
            pytest.skip("node 미설치")
        assert isinstance(exe, Path), f"node_exe() must return Path, got {type(exe)}"
        assert exe.exists()


class TestCheckDepsNoSubprocessOnHit:
    """manifest hit 시 subprocess 0회 (L0 Fast-Path 성능 계약).

    [리뷰 지적 반영] 이전 버전은 ytdlp 하나만 검사해 node의 subprocess 2회를
    놓쳤다. 이제 '컴포넌트 1개라도 subprocess를 띄우면 실패'로 강화한다.
    """

    def test_check_deps_spawns_no_subprocess_on_valid_manifest(self):
        """정상 manifest에서 check_deps()가 어떤 컴포넌트도 subprocess를 띄우지 않는다."""
        import chzzktube.infra.updater as updater
        import chzzktube.infra.node_provider_service as nodep

        # [v3.12.7] 60초 캐시는 제거되었다. first-run 고정값만 리셋한다.
        updater._FIRST_RUN = None
        nodep._node_ver_cache.clear()

        base = {lbl: st for lbl, st, _, _ in updater.check_deps()}
        if base.get("ytdlp") != "OK" or base.get("ffmpeg") != "OK" or base.get("node") != "OK":
            pytest.skip(f"정상 3종 미비 — 검증 불가: {base}")

        calls: list = []

        def _spy_run(cmd, *a, **k):
            calls.append([str(c) for c in cmd])
            raise AssertionError(f"L0 hit인데 subprocess 호출됨: {cmd}")

        with patch("subprocess.run", side_effect=_spy_run):
            updater._FIRST_RUN = None
            nodep._node_ver_cache.clear()
            results = updater.check_deps()

        assert results, "check_deps 결과가 비었다"
        assert not calls, f"정상 경로에서 subprocess 호출 발생: {calls}"

    def test_node_exe_l0_path_avoids_probe(self):
        """node_exe(probe_version=False)는 node --version을 띄우지 않는다."""
        import chzzktube.infra.node_provider_service as nodep

        nodep._node_ver_cache.clear()
        calls: list = []

        def _spy_run(cmd, *a, **k):
            calls.append([str(c) for c in cmd])
            raise AssertionError(f"L0 경로인데 subprocess 호출됨: {cmd}")

        with patch("subprocess.run", side_effect=_spy_run):
            exe = nodep.node_exe(probe_version=False)

        assert not calls, f"probe_version=False인데 subprocess 호출됨: {calls}"
        if exe is not None:
            assert isinstance(exe, Path)
            assert exe.exists()
