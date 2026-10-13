"""의존성 판정 단일 출처 — 같은 컴포넌트를 두 곳이 다르게 판정하지 않는다 (P3-8).

[실측으로 확정된 분열 — 2026-09-29]
`ffmpeg/bin/ffprobe`만 지우고 두 판정을 실행했다:
    is_stale (manifest SSOT)    : True   ← ffprobe 없음 → 재수급
    check_deps (updater, exists): OK     ← 디렉터리 존재 → "정상"
**같은 파일 상태에 대해 한쪽은 깨졌다고 하고 다른 쪽은 멀쩡하다고 한다.**
화면에서는 "정상"인데 계속 재수급을 시도하거나, 그 반대다.

[왜 생겼나 — 내가 만든 것]
P3-3에서 `updater._resolve_component(intact=…)`에 `intact=None`을 **명시적으로**
넘겼다. 주석 근거는 "ffmpeg은 정적 링크라 companion 라이브러리가 없다"였는데
**이건 틀렸다** — ffmpeg/ffprobe는 쌍이라 하나만 지워도 깨진다.
그리고 P3-4에서 `_RUNTIME_INTACT`에 ffprobe를 넣어둔 것은 인정했는데
**그 표를 소비하는 쪽을 고치지 않았다.**

P3-3 docstring에 스스로 적어둔 경고가 그대로 실현됐다:
"한 줄을 고쳤다고 판정이 고쳐진 줄 알았다."
이 테스트는 그걸 구조적으로 막는다.

[해법]
판정 기준은 `manifest._RUNTIME_INTACT` **한 곳**이고, 모든 소비자가 그걸 부른다.
`intact=` 인자를 **삭제**한다 — 인자가 남아 있으면 또 다른 기준이 끼어들 수 있다.
"""
import json
from pathlib import Path

from minint.infra.provisioning import manifest as mf
from minint.infra.provisioning.manifest import ProvisionManifest


def _state(tmp_path: Path, component: str, install_path: str, version: str, files: dict) -> Path:
    """manifest에 기록된 컴포넌트 + 실제 파일 트리를 만든다."""
    for rel in files:
        p = tmp_path / install_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    rec = mf.ComponentRecord(
        name=component, version=version, source="t", mirror="t",
        install_path=install_path, verified_at=1.0, verify_version=version,
    )
    (tmp_path / "manifest.json").write_text(
        json.dumps({"schema_version": 1, "components": {component: mf.asdict(rec)}}),
        encoding="utf-8",
    )
    return tmp_path


class TestRuntimeIntactIsTheSingleTable:
    """판정 기준표는 manifest 하나에만 있다."""

    def test_table_covers_all_directory_components(self):
        for name in ("node", "bgutil", "bgutil-ytdlp-pot-provider"):
            assert name in mf._COMPONENT_INTEGRITY, f"{name} 판정 기준이 없다"
        for name in ("ffmpeg",):
            assert name in mf._SIBLING_PACKAGE, f"{name} 패키지 기준이 없다"

    def test_ffmpeg_requires_ffprobe(self):
        """[P3-3에서 틀린 전제 교정] ffmpeg/ffprobe는 한 묶음이다.

        `intact=None`을 넘긴 근거는 "정적 링크라 companion 라이브러리가 없다"
        였는데, ffmpeg은 **ffprobe와 짝**이라 하나만 없어도 병합·변환이 깨진다.
        """
        assert "ffprobe" in mf._SIBLING_PACKAGE["ffmpeg"]

    def test_node_requires_npm_not_just_binary(self):
        """node 바이너리만으로는 부족 — npm이 있어야 POT 빌드가 돈다."""
        assert "npm/package.json" in mf._COMPONENT_INTEGRITY["node"]


class TestBothVerdictsAgree:
    """[핵심] **두 판정은 다른 질문에 답한다** — 충돌이 아니라 역할 분리.

    [실측으로 드러난 비대칭]
    두 소비자가 서로 다른 것을 준다:
      - `is_stale`            : manifest의 `install_path` = **디렉터리**
      - `_resolve_component`  : resolver의 실제 **파일 경로**

    그래서 처음엔 "ffprobe만 없으면 양쪽 다 재수급이라 해야 한다"는
    단언을 짰는데, **그건 `is_stale`을 무결성 판정으로 만드는 것**이다.
    그러면 Cellar 배치(`ffmpeg/Cellar/ffmpeg/9.0.2/bin/`)에서 표가
    `bin/`을 못 찾아 **매 기동 20MB를 다시 받는 무한 재수급**이 된다.

    [분업 — 최종]
        is_stale          "셋을까?"        → 느슨하게(루트 디렉터리만)
        component_intact  "쓸 수 있는가?"   → 정확하게(구성원까지)
    느슨함은 heal이 메운다: 무결성 판정 실패 → deps FAIL → 재수급.
    "이미 설치된 걸 다시 받지 않는다"는 `is_stale`의 **올바른** 역할이다.
    """

    def test_is_stale_does_not_rejudge_package_integrity(self, tmp_path):
        """[의도된 비대칭] is_stale은 ffprobe 부재를 재수급 사유로 들지 않는다.

        Cellar 배치에서 무한 재수급을 막기 위한 선택이다. 실제 무결성
        판정은 `component_intact`(아래 테스트)가 수행한다.
        """
        _state(tmp_path, "ffmpeg", "ffmpeg", "9.0.2", {"bin/ffmpeg": ""})
        m = ProvisionManifest.load(tmp_path)

        assert not m.is_stale("ffmpeg", "9.0.2", base_dir=tmp_path), (
            "is_stale이 ffprobe까지 보면 Cellar 배치에서 무한 재수급이 된다"
        )

    def test_component_intact_catches_ffprobe_absence(self, tmp_path):
        """무결성 판정은 ffprobe 부재를 잡는다 — resolver 경로(파일) 기준."""
        _state(tmp_path, "ffmpeg", "ffmpeg", "9.0.2", {"bin/ffmpeg": ""})
        exe = tmp_path / "ffmpeg" / "bin" / "ffmpeg"

        assert not mf.component_intact("ffmpeg", exe), (
            "ffprobe가 없는데 '쓸 수 있다'고 한다 — heal이 트리거되지 않는다"
        )

    def test_node_npm_missing_is_caught_by_component_intact(self, tmp_path):
        """bin/node는 있으나 같은 배포물의 npm 서브트리가 없으면 잡힌다."""
        _state(tmp_path, "node", "node", "v22.23.3", {"bin/node": ""})
        exe = tmp_path / "node" / "bin" / "node"

        assert not mf.component_intact("node", exe)

    def test_healthy_component_passes_both(self, tmp_path):
        _state(tmp_path, "ffmpeg", "ffmpeg", "9.0.2",
               {"bin/ffmpeg": "", "bin/ffprobe": ""})
        m = ProvisionManifest.load(tmp_path)
        exe = tmp_path / "ffmpeg" / "bin" / "ffmpeg"

        assert mf.component_intact("ffmpeg", exe)
        assert not m.is_stale("ffmpeg", "9.0.2", base_dir=tmp_path)


class TestPackageIntegrityIsLayoutAgnostic:
    """[핵심] 판정이 **배치 모양에 의존하지 않는다**.

    [왜 이게 핵심인가 — 실측]
    판정표가 `bin/ffmpeg`처럼 경로를 하드코딩하면 두 가지가 어긋난다:
      ① `ffmpeg_exe()`는 Homebrew bottle의 Cellar 깊은 곳을 `os.walk`로
         찾는데, 표는 `bin/`만 본다 → **resolver는 찾고 판정은 실패한다**(역전).
      ② macOS 승격은 ffprobe 복사를 조건부로 한다. 호스트에 ffmpeg만
         있으면 표가 영구 실패 → **매 기동 재수급**이다.
    경로 모양은 설치 방법마다 다르다. 판정은 **같은 패키지의 구성원 관계**로
    해야 모양과 무관하게 성립한다.
    """

    def test_ffmpeg_intact_when_siblings_in_bin(self, tmp_path):
        pkg = tmp_path / "ffmpeg" / "bin"
        pkg.mkdir(parents=True)
        (pkg / "ffmpeg").write_text("x")
        (pkg / "ffprobe").write_text("x")
        assert mf.component_intact("ffmpeg", pkg)

    def test_ffmpeg_intact_when_siblings_in_cellar(self, tmp_path):
        """Cellar 깊은 곳 — `os.walk`로 찾은 레이아웃에서도 통과해야 한다."""
        pkg = tmp_path / "Cellar" / "ffmpeg" / "9.0.2" / "bin"
        pkg.mkdir(parents=True)
        (pkg / "ffmpeg").write_text("x")
        (pkg / "ffprobe").write_text("x")
        assert mf.component_intact("ffmpeg", pkg), (
            "Cellar 레이아웃에서 정합성 판정이 실패한다 — "
            "ffmpeg_exe()는 여기를 찾는데 판정은 반대다"
        )

    def test_ffmpeg_incomplete_without_ffprobe(self, tmp_path):
        pkg = tmp_path / "ffmpeg" / "bin"
        pkg.mkdir(parents=True)
        (pkg / "ffmpeg").write_text("x")  # ffprobe 없음
        assert not mf.component_intact("ffmpeg", pkg)

    def test_file_path_input_resolves_sibling(self, tmp_path):
        """resolver가 주는 값은 **파일** 경로다 — 여기도 판정돼야 한다."""
        pkg = tmp_path / "ffmpeg" / "bin"
        pkg.mkdir(parents=True)
        exe = pkg / "ffmpeg"
        exe.write_text("x")
        (pkg / "ffprobe").write_text("x")
        assert mf.component_intact("ffmpeg", exe), (
            "파일 경로로 판정하지 못한다 — resolver는 파일 경로를 준다"
        )

    def test_ffmpeg_sibling_missing_detected_from_file_path(self, tmp_path):
        pkg = tmp_path / "ffmpeg" / "bin"
        pkg.mkdir(parents=True)
        exe = pkg / "ffmpeg"
        exe.write_text("x")
        assert not mf.component_intact("ffmpeg", exe)


class TestPackageMembers:
    """패키지 구성원은 빠짐없이 표에 있다."""

    def test_ffmpeg_requires_ffprobe(self):
        """ffmpeg/ffprobe는 한 묶음 — 하나만 있으면 병합·변환이 깨진다.

        [P3-3에서 틀린 전선의 교정] 그때 `intact=None`을 넘긴 근거는
        "ffmpeg은 정적 링크라 companion 라이브러리가 없다"였는데
        **틀렸다.** 지금은 패키지 구성원으로 명시한다.
        """
        assert mf._SIBLING_PACKAGE["ffmpeg"] == ("ffmpeg", "ffprobe")

    def test_node_requires_npm_not_just_binary(self):
        assert mf._COMPONENT_INTEGRITY["node"].endswith("npm/package.json")

    def test_bgutil_requires_build_artifact(self):
        assert "build" in mf._COMPONENT_INTEGRITY["bgutil"]


class TestNoSecondTable:
    """[재발 방지] 두 번째 판정 기준이 끼어들 수 없다 — 결과로 본다."""

    def test_ffprobe_absence_is_fail_not_ok(self, monkeypatch, tmp_path):
        """[행위] ffprobe만 지우면 updater 판정은 FAIL이다 (P3-8 실측 재현).

        종전엔 `_resolve_component(intact=None)`이 디렉터리 존재만 보고
        OK를 냈다 — manifest SSOT(재수급)와 갈라졌다. 두 번째 기준이
        부활하면 이 테스트가 실패한다.
        """
        import stat

        from minint.infra import paths, updater
        from minint.infra.provisioning.verdict import Gate

        _state(tmp_path, "ffmpeg", "ffmpeg", "9.0.2", {"bin/ffmpeg": ""})
        exe = tmp_path / "ffmpeg" / "bin" / "ffmpeg"
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        monkeypatch.setattr(paths, "get_writable_base", lambda: str(tmp_path))
        monkeypatch.setattr(
            "minint.infra.pot_provider_service.node_exe",
            lambda *a, **k: None)
        monkeypatch.setattr(
            "minint.infra.po_client.server_ping", lambda *a, **k: False)
        monkeypatch.setattr(
            "minint.infra.pot_server_service.pot_readiness",
            lambda *a, **k: (False, "not built"))

        rows = {label: (status, msg, gate)
                for label, status, msg, gate, _ver in updater.check_deps()}
        status, msg, gate = rows["ffmpeg"]
        assert status == "FAIL" and gate is Gate.BLOCK, (
            f"ffprobe 부재를 OK로 뭉갰다: {status}/{msg}"
        )
        assert "ffprobe" in msg, f"결손 구성원이 표기에 없다: {msg}"
