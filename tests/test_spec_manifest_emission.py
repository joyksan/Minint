"""spec 매니페스트 발행 시뮬레이션 — 실제 빌드 없이 경로를 확인한다.

[왜 이 파일이 필요한가]
`Minint.spec`는 PyInstaller가 `exec`하는 스크립트라 직접 호출할 수
없다. 그래서 스텁으로 실행하는 테스트가 필요한데, 거기서 `COLLECT`를
MagicMock으로 두면 `coll.name`이 MagicMock이 되어 **매니페스트 발행이
조용히 건너뛴다.** 그 상태로 "spec이 발행한다"는 테스트가 통과하면
실제 빌드에서 안 나올 수 있다.

이 파일은 `coll.name`에 **진짜 문자열**을 넣어 "실제 빌드와 같은 경로"를
통째로 확인한다. spec 본문을 그대로 exec하므로 테스트용 복제본이 없다.
"""
import json
from pathlib import Path
from unittest.mock import MagicMock

_REPO = Path(__file__).resolve().parent.parent
_SPEC = _REPO / "Minint.spec"


def _exec_spec_like_real_build(dist_dir: Path):
    """spec을 실행하되 COLLECT가 실제 산출물 이름을 갖게 한다."""
    app_dir = dist_dir / "Minint"
    (app_dir / "_internal").mkdir(parents=True, exist_ok=True)
    (app_dir / "Minint.exe").write_bytes(b"MZ" + b"x" * 2000)
    (app_dir / "_internal" / "base_library.zip").write_bytes(b"PK" + b"y" * 500)

    coll = MagicMock()
    coll.name = "Minint"  # ← 실제 빌드와 같은 문자열

    ns = {
        "SPECPATH": str(_REPO),
        "DISTPATH": str(dist_dir),
        "workpath": str(dist_dir / "_work"),
        "Analysis": MagicMock(),
        "PYZ": MagicMock(),
        "EXE": MagicMock(),
        "COLLECT": MagicMock(return_value=coll),
    }
    exec(compile(_SPEC.read_text(encoding="utf-8"), "Minint.spec", "exec"), ns)  # noqa: S102 — 배포 매니페스트 실행 검증
    return app_dir


class TestSpecEmitsManifest:
    def test_manifest_file_is_written_to_dist(self, tmp_path):
        app_dir = _exec_spec_like_real_build(tmp_path)

        manifest = app_dir / "payload.manifest.json"
        assert manifest.exists(), "spec이 매니페스트를 발행하지 않았다"

        data = json.loads(manifest.read_text(encoding="utf-8"))
        assert data["schema"] == 1
        assert data["files"], "발행된 매니페스트가 비어 있다"

    def test_manifest_covers_the_built_payload(self, tmp_path):
        app_dir = _exec_spec_like_real_build(tmp_path)

        data = json.loads((app_dir / "payload.manifest.json").read_text(encoding="utf-8"))

        assert "Minint.exe" in data["files"]
        assert "_internal/base_library.zip" in data["files"]
        # exe는 네이티브 → 2단계 대상
        assert data["files"]["Minint.exe"]["size"] == 2002

    def test_manifest_is_self_excluded(self, tmp_path):
        """매니페스트 자체는 해시 대상이 아니다 — 자기 검증 순환 방지."""
        app_dir = _exec_spec_like_real_build(tmp_path)

        data = json.loads((app_dir / "payload.manifest.json").read_text(encoding="utf-8"))

        assert "payload.manifest.json" not in data["files"]

    def test_manifest_carries_app_version(self, tmp_path):
        app_dir = _exec_spec_like_real_build(tmp_path)

        data = json.loads((app_dir / "payload.manifest.json").read_text(encoding="utf-8"))

        from minint.foundation.config import APP_VERSION

        assert data["app_version"] == APP_VERSION

    def test_emitted_manifest_verifies_clean(self, tmp_path):
        """발행 직후 검증은 깨끗해야 한다 — 아니면 매니페스트가 무의미."""
        app_dir = _exec_spec_like_real_build(tmp_path)

        from minint.infra import payload_manifest as pm

        report = pm.verify_manifest(
            pm.load_manifest(pm.manifest_path(app_dir)), app_dir
        )

        assert report.ok, f"발행 직후부터 깨져 있다: {report.summary()}"
        assert not report.unverified

    def test_missing_dist_does_not_crash_spec(self, tmp_path):
        """dist가 없으면 건너뛴다 — 빌드를 막지 않는다.

        [이유] 매니페스트는 **안전장치**이지 빌드 산출물이 아니다.
        이 단계에서 예외를 내면 배포판 자체가 안 나온다.
        """
        empty = tmp_path / "nodist"
        empty.mkdir()
        coll = MagicMock()
        coll.name = "Minint"
        ns = {
            "SPECPATH": str(_REPO),
            "DISTPATH": str(empty),
            "workpath": str(tmp_path / "_w"),
            "Analysis": MagicMock(),
            "PYZ": MagicMock(),
            "EXE": MagicMock(),
            "COLLECT": MagicMock(return_value=coll),
        }

        exec(compile(_SPEC.read_text(encoding="utf-8"), "Minint.spec", "exec"), ns)  # noqa: S102 — 배포 매니페스트 실행 검증

        assert not (empty / "Minint" / "payload.manifest.json").exists()
