"""배포판 자가 증명 계약 — 매니페스트 발행과 검증.

[이 파일이 다루는 대상 — 앞선 검토의 정정]
P1에서 "되돌릴 파일이 없다"고 한 것은 **의존성**에 대한 판단이었다.
노드·ffmpeg·ytdlp·bgutil은 네트워크에서 받아오고 같은 디스크에 백업이
없으므로, 이력에 아무리 메타데이터를 남겨도 **파일이 없다**.

그런데 **앱 본체는 다르다.** onedir 빌드 산출물(ChzzkTube.exe, PYZ-00.pyz,
base_library.zip …)은 이 프로젝트가 직접 만든 것이라 배포판에 존재한다.
그래서 두 대상은 근본적으로 갈린다:

    의존성(외부)  → 네트워크로만 되살린다. 이력은 "어느 버전이었는가".
    앱 본체(자체) → 배포판에 있다. **손상 여부를 판정할 수 있다.**

[그래서 P3가 하고 / 안 하는 것 — 여기서 거짓말을 하지 않는다]
한다:
  - 빌드 시 매니페스트 발행(경로·크기·SHA-256) — 배포판이 자신을 증명
  - 기동 시 2단계 검증 — 손상을 **판정**
  - 불일치 시 명확한 안내 — "재배포가 필요합니다"
  - (P3-3) 의존성 이력 → 자동 다운그레이드 시도
안 한다:
  - **앱 본체를 스스로 복구/롤백하지 않는다.** exe를 앱이 자기 자신에게
    내려받는 것은 순환이고, 배포 채널·서명 검증 없이는 안전하지 않다.
    매니페스트는 **복구 메커니즘이 아니라 진단 + 안전장치**다.

즉 P3가 완성하는 것은 "롤백 실행"이 아니라 **"롤백이 필요하다는 것을
알아차릴 근거"**다. 그 구분을 테스트가 지킨다.
"""
import json
from pathlib import Path

import pytest

from chzzktube.infra import payload_manifest_model as pm


def _tree(root: Path, files: dict) -> Path:
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
    return root


class TestBuildManifest:
    """빌드 시 매니페스트를 만든다 — 배포판이 자기 자신을 증명한다."""

    def test_manifest_records_size_and_hash(self, tmp_path):
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA", "lib/x.pyc": b"BB"})

        m = pm.build_manifest(root, app_version="v3.13.0")

        assert set(m["files"]) == {"a.exe", "lib/x.pyc"}
        assert m["files"]["a.exe"]["size"] == 4
        assert m["files"]["lib/x.pyc"]["size"] == 2
        # SHA-256이 실제로 계산되어야 한다 — 빈 값이면 "증명"이 아니다
        import hashlib

        assert m["files"]["a.exe"]["sha256"] == hashlib.sha256(b"AAAA").hexdigest()

    def test_manifest_carries_app_version(self, tmp_path):
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA"})

        m = pm.build_manifest(root, app_version="v3.13.0")

        assert m["app_version"] == "v3.13.0"
        assert m["schema"] == 1

    def test_manifest_paths_are_relative_posix(self, tmp_path):
        """경로는 상대 + POSIX 구분자 — Windows 빌드를 macOS에서 읽어도 된다."""
        root = _tree(tmp_path / "dist", {"lib/sub/x.pyc": b"X"})

        m = pm.build_manifest(root, app_version="v1")

        key = next(iter(m["files"]))
        assert "\\" not in key and not key.startswith("/")
        assert key == "lib/sub/x.pyc"

    def test_manifest_self_is_excluded(self, tmp_path):
        """매니페스트 자체는 해시 대상에서 제외된다.

        자체 해시를 넣으면 발행 시점과 로드 시점의 내용이 달라져
        **자기 자신을 검증하는 순환**이 생긴다.
        """
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA"})

        m = pm.build_manifest(root, app_version="v1")
        pm.save_manifest(m, pm.manifest_path(root))

        m2 = pm.build_manifest(root, app_version="v1")

        assert pm.MANIFEST_FILENAME not in m2["files"]


class TestVerifyTwoStage:
    """2단계 검증 — 정상 경로는 stat만, 의심될 때만 해시.

    [사용자가 제안한 2단계 필터링이 여기서 실제로 성립한다]
    앞선 검토에서 "2단계 필터링은 이 프로젝트에 불필요"라 말했는데 그건
    **의존성 47파일**을 전전한 판정이었다. 앱 본체는 16파일 38.8MB이고
    실측 1단계(stat) 0.03ms · 2단계(전수 해시) 56.3ms다. 즉 **정상 기동
    경로를 0.03ms로 유지**하려면 2단계가 실질적이다 — 이것이 P1에서
    얻은 실측이 P3에 가져다 온 값이다.
    """

    def test_intact_payload_passes(self, tmp_path):
        """정상 경로 — 손상 없음. 단 네이티브는 해시를 돌린다.

        [2단계는 '의심될 때만'이 아니라 '네이티브는 항상'이다]
        첫 구현은 "크기가 다를 때만 해시"였는데, 그러면 동일 크기 비트
        변조를 **정상으로 통과시킨다.** 그래서 대상을 네이티브로 넓혔다.
        실측(19.3ms / import의 3.2%)이 비용을 정당화한다.
        """
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA", "b.dat": b"BB"})
        m = pm.build_manifest(root, app_version="v1")

        report = pm.verify_manifest(m, root)

        assert report.ok
        # 네이티브(a.exe)만 해시, 데이터(b.dat)는 1단계로 통과
        assert report.hashed == 1, "네이티브는 크기가 같아도 해시해야 한다"

    def test_data_only_payload_never_hashes(self, tmp_path):
        """네이티브가 하나도 없으면 해시를 아예 돌리지 않는다 — 1단계 0.03ms."""
        root = _tree(tmp_path / "dist", {"a.dat": b"AA", "b.dat": b"BB"})
        m = pm.build_manifest(root, app_version="v1")

        report = pm.verify_manifest(m, root)

        assert report.ok
        assert report.hashed == 0, "1단계만으로 통과 — 비용 0.03ms"

    def test_missing_file_is_detected(self, tmp_path):
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA", "b.pyc": b"BB"})
        m = pm.build_manifest(root, app_version="v1")
        (root / "b.pyc").unlink()

        report = pm.verify_manifest(m, root)

        assert not report.ok
        assert "b.pyc" in report.missing

    def test_size_mismatch_triggers_hash(self, tmp_path):
        """크기가 다르면 해시를 돌려 **진짜 손상인지** 확정한다."""
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA"})
        m = pm.build_manifest(root, app_version="v1")
        (root / "a.exe").write_bytes(b"AAAAX")  # 5바이트로 변조

        report = pm.verify_manifest(m, root)

        assert not report.ok
        assert report.hashed == 1, "크기 불일치면 해시로 확정해야 한다"
        assert "a.exe" in report.hash_mismatch

    def test_same_size_corruption_is_caught_by_hash(self, tmp_path):
        """크기가 같은 변조는 1단계에서 못 잡는다 — 이게 2단계의 존재 이유.

        비트가 뒤집히면 크기는 그대로지만 실행은 깨진다. stat만 보는
        검증은 이걸 **정상으로 통과시킨다.** 그래서 1단계만으로는
        무결성 검증이 성립하지 않는다.
        """
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA"})
        m = pm.build_manifest(root, app_version="v1")
        (root / "a.exe").write_bytes(b"AAAB")  # 크기 동일, 내용 변조

        report = pm.verify_manifest(m, root)

        assert not report.ok, "크기만 보는 검증은 이걸 정상으로 통과시킨다"
        assert "a.exe" in report.hash_mismatch


class TestDevModeSkips:
    """dev에서는 검증을 건너뛴다 — 없으면 매 기동이 실패한다.

    `is_portable()`이 False면 번들 매니페스트가 존재하지 않는다(실측).
    "매니페스트가 없으니 앱이 깨졌다"고 보고하면 **개발 중 매 기동이
    경고로 가득 찬다.** 없는 것은 '미검증'이지 '손상' 아니다.
    """

    def test_no_manifest_means_unverified_not_broken(self, tmp_path):
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA"})

        report = pm.verify_manifest(None, root)

        assert report.ok, "매니페스트 없음은 손상이 아니다"
        assert report.unverified, "왜 검증 안 했는지 구분돼야 한다"
        assert not report.missing and not report.hash_mismatch


class TestPersistence:
    def test_save_load_roundtrip(self, tmp_path):
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA"})
        m = pm.build_manifest(root, app_version="v3.13.0")

        path = pm.save_manifest(m, pm.manifest_path(root))
        loaded = pm.load_manifest(path)

        assert loaded["app_version"] == "v3.13.0"
        assert loaded["files"]["a.exe"]["size"] == 4

    def test_corrupt_manifest_loads_as_none(self, tmp_path):
        """손상된 매니페스트는 예외가 아니라 '없음'이다.

        매니페스트가 손상돼서 앱이 **부팅 실패**하면 안 된다. 검증
        계층은 자기 자신이 앱보다 더 신뢰받는 구조가 되면 안 된다.
        """
        path = tmp_path / pm.MANIFEST_FILENAME
        path.write_text("{ not json", encoding="utf-8")

        assert pm.load_manifest(path) is None

    def test_manifest_is_json_utf8(self, tmp_path):
        root = _tree(tmp_path / "dist", {"a.exe": b"A"})
        m = pm.build_manifest(root, app_version="v1")

        path = pm.save_manifest(m, pm.manifest_path(root))

        raw = path.read_text(encoding="utf-8")
        assert json.loads(raw)["schema"] == 1


class TestNoFalsePromise:
    """P3가 약속하지 않은 것을 테스트가 지킨다 — 거짓말 방지."""

    def test_module_offers_no_self_healing(self, tmp_path):
        """매니페스트는 자신을 고치지 않는다.

        [왜 이 테스트가 있는가] P3를 "배포판 자가치유"로 부르면 오해다.
        앱이 exe를 자기 자신에게 내려받는 건 순환이고, 배포 채널·서명
        검증 없이는 안전하지 않다. 이 테스트는 그러한 API가 **나중에
        조용히 추가되는 것**을 막는다. 추가하려면 테스트를 함께 지운다.
        """
        for forbidden in ("download", "fetch", "repair", "restore", "heal", "reinstall"):
            assert not hasattr(pm, forbidden), (
                f"payload_manifest.{forbidden}이 생겼다 — "
                "복구는 배포판 재배포이며 앱의 몫이 아니다"
            )

    def test_report_distinguishes_unverified_from_ok(self, tmp_path):
        """'검증 안 함'과 '검증했고 정상이다'는 다른 상태다.

        둘을 합치면 "검증 시스템이 있어도 아무것도 안 했다"를
        "전부 정상"이라고 보고하게 된다 — 무결성 기능의 존재 이유가
        사라진다.
        """
        root = _tree(tmp_path / "dist", {"a.exe": b"A"})
        verified = pm.verify_manifest(pm.build_manifest(root, "v1"), root)
        unverified = pm.verify_manifest(None, root)

        assert verified.ok and not verified.unverified
        assert unverified.ok and unverified.unverified

    def test_missing_manifest_is_not_reported_as_ok_only(self, tmp_path):
        """'검증 안 함'은 ok=True지만 unverified=True로 **구분되어야 한다.**

        둘을 합치면 "검증 시스템이 있어도 아무것도 하지 않았다"를
        "전부 정상"이라고 보고하게 되어 무결성 기능의 존재 이유가
        사라진다. summary()도 같은 정보를 내보내야 한다.
        """
        root = _tree(tmp_path / "dist", {"a.exe": b"A"})
        unverified = pm.verify_manifest(None, root)

        assert "unverified" in unverified.summary()
        assert "ok" not in unverified.summary().replace("unverified", "")

    def test_corrupt_payload_summary_names_the_problem(self, tmp_path):
        """손상 요약은 사람이 읽을 수 있어야 한다 — 복구 안내가 여기서 나온다."""
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA"})
        m = pm.build_manifest(root, app_version="v1")
        (root / "a.exe").unlink()

        report = pm.verify_manifest(m, root)

        assert "missing" in report.summary()

    def test_critical_subset_is_always_hashed(self, tmp_path):
        """크기가 같아도 네이티브 바이너리는 해시를 돌린다.

        이것이 "2단계 = 선택적"이 아니라 **필수**인 지점이다. 크기
        비교만으로는 비트 변조를 못 잡는다.
        """
        root = _tree(tmp_path / "dist", {"app.exe": b"AAAA"})
        m = pm.build_manifest(root, app_version="v1")

        report = pm.verify_manifest(m, root)

        assert report.hashed == 1, (
            "크기가 안 변해도 네이티브 바이너리는 해시해야 한다 — "
            "이게 2단계 필터링의 존재 이유"
        )

    def test_data_file_same_size_corruption_is_deferred(self, tmp_path):
        """네이티브가 아닌 데이터 파일은 크기 같으면 넘어간다 — 정직한 절충.

        전수를 해시하면 56ms(import의 9%)다. 그 비용을 내고 싶은
        상황이 아니라면 **안 잡는 것을 코드와 테스트로 분명히 해야 한다.**
        "전부 검증한다"고 말하면 거짓말이고, 모르게 하면 사고다.
        """
        root = _tree(tmp_path / "dist", {"assets/data.bin": b"AAAA"})
        m = pm.build_manifest(root, app_version="v1")
        (root / "assets/data.bin").write_bytes(b"AAAB")

        report = pm.verify_manifest(m, root)

        assert report.hashed == 0
        assert report.ok, "데이터 파일은 1단계(크기)만 본다 — 이게 절충"

    def test_size_mismatch_always_triggers_hash(self, tmp_path):
        """크기가 다르면 종류와 무관하게 해시로 확정한다."""
        root = _tree(tmp_path / "dist", {"assets/data.bin": b"AAAA"})
        m = pm.build_manifest(root, app_version="v1")
        (root / "assets/data.bin").write_bytes(b"AAAAA")

        report = pm.verify_manifest(m, root)

        assert report.hashed == 1
        assert not report.ok

    def test_extra_file_is_reported_separately(self, tmp_path):
        """매니페스트에 없는 파일은 '손상'이 아니라 '불명'이다.

        사용자가 플러그인을 넣거나 로그를 남긴 것을 **손상으로 단정하면
        거짓말**이다. 두 상태를 구분해야 운영자가 원인을 안다.
        """
        root = _tree(tmp_path / "dist", {"a.exe": b"AAAA"})
        m = pm.build_manifest(root, app_version="v1")
        (root / "user_added.dll").write_bytes(b"X")

        report = pm.verify_manifest(m, root)

        assert report.ok, "불명 파일만으로 손상으로 단정하면 안 된다"
        assert "user_added.dll" in report.unlisted
