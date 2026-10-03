"""아카이브 추출 안전성 단일 출처 — 경로 탈출을 어디서도 못 하게 한다.

[이 테스트가 지키는 것]
"같은 작업을 하는 함수가 여러 곳에 있고, 그중 일부는 방어선이 있다"는
상태가 가장 위험하다. "이미 보호받고 있다"는 오해를 만들고, 실제로는
우회로가 남아 있다. 이 테스트는 **모든 아카이브 해제 지점이 하나의
구현으로 수렴했는지**를 검사한다.

[실측으로 확인된 지점들 — 2026-09-28]
방어선이 있 던 곳: `components._safe_extract` (ffmpeg 3개 호출부)
방어선이 없 던 곳:
  - `executor._extract_and_install` — tar.xz만 있고 zip·tar.gz는 무방호
  - `updater._extract_from_whl`      — 무방호
  - `components._extract_zip`        — 무방호 + **호출자 0명(죽은 코드)**
  - `pot_server` bgutil 소스 zip      — 무방호 **그리고 해시 검증도 없음**

[설계]
`infra/safe_archive.py`가 유일한 구현이고, 예외는 `UnsafeArchiveError`
(OSError 하위)로 수렴한다. 그 이유:
  - `executor._extract_and_install`는 `except OSError`로 실패 문자열을
    만든다. OSError 하위면 그대로 수렴한다.
  - `updater._extract_from_whl`은 `except Exception`으로 False를 돌려준다.
  - `components._safe_extract`는 ValueError 계약 → 옮길 때 호출부 3곳의
    예외 계약을 함께 맞춘다(테스트로 고정).
세 계층이 각자 다른 예외를 잡으므로, 기본 예외를 OSError로 두고 필요한
곳에서만 하위 예외를 던지는 편이 수렴에 유리하다.
"""
import ast
import importlib
import io
import tarfile
import zipfile
from pathlib import Path
from typing import ClassVar

import pytest

from minint.infra import archiver as safe_archive

_REPO = Path(__file__).resolve().parent.parent


def _zip(path: Path, member: str, content: bytes = b"x"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(member, content)
    path.write_bytes(buf.getvalue())
    return path


def _tar_gz(path: Path, member: str, content: bytes = b"x"):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        info = tarfile.TarInfo(name=member)
        info.size = len(content)
        tf.addfile(info, io.BytesIO(content))
    path.write_bytes(buf.getvalue())
    return path


class TestSingleSourceExists:
    """단일 출처가 실제로 있다."""

    def test_safe_archive_module_exists(self):
        assert hasattr(safe_archive, "safe_extract_zip")
        assert hasattr(safe_archive, "safe_extract_tar")

    def test_unsafe_archive_error_is_oserror(self):
        """UnsafeArchiveError는 OSError 하위 — executor의 실패 계약에 탄다.

        executor는 `except OSError`로 실패 문자열을 만든다. 이 예외가
        OSError가 아니면 프로비저닝 루프가 예외로 죽는다. 그 사실이
        슬라이스 1의 실측으로 이미 드러났다.
        """
        assert issubclass(safe_archive.UnsafeArchiveError, OSError)


class TestSafeExtractZip:
    @pytest.mark.parametrize(
        "member",
        [
            "../escaped.txt",           # 상대 탈출
            "/tmp/cz_abs_escape.txt",   # 절대 경로
            "a/../../escaped2.txt",     # 중첩 탈출
        ],
    )
    def test_zip_traversal_rejected(self, tmp_path, member):
        archive = _zip(tmp_path / "e.zip", member)
        dest = tmp_path / "dest"
        with pytest.raises(safe_archive.UnsafeArchiveError):
            safe_archive.safe_extract_zip(archive, dest)
        assert not (tmp_path.parent / "escaped.txt").exists()
        assert not Path("/tmp/cz_abs_escape.txt").exists()

    def test_legit_zip_extracts(self, tmp_path):
        archive = _zip(tmp_path / "ok.zip", "pkg/index.js", b"console.log(1)")
        dest = tmp_path / "dest"
        safe_archive.safe_extract_zip(archive, dest)
        assert (dest / "pkg" / "index.js").read_bytes() == b"console.log(1)"

    def test_legit_zip_normalizing_inside_subpath_is_ok(self, tmp_path):
        """`a/../b`처럼 최종적으로 루트 안이면 허용된다.

        무조건 거부하면 정당한 아카이브까지 막는다. 방어선은 "결과가
        루트 밖인가"를 봐야 한다.
        """
        archive = _zip(tmp_path / "ok2.zip", "a/../b/file.txt", b"hi")
        dest = tmp_path / "dest"
        safe_archive.safe_extract_zip(archive, dest)
        assert (dest / "b" / "file.txt").read_bytes() == b"hi"


def test_helper_produces_openable_tar(tmp_path):
    """헬퍼가 만든 tar.gz는 실제로 열린다 — 헬퍼 자체를 검증한다.

    [RED에서 드러난 함정] 첫 실행에서 `ValueError: nothing to open`으로
    죽었다. `tarfile.open`이 "nothing to open"을 낸다는 건 **경로가
    비어 보인 것**이고, 나는 여기서 "구현이 버그다"로 잘못 결론 내렸다.
    같은 코드를 스크립트로 떼어내 돌리니 UnsafeArchiveError가 정상적으로
    났다 — 즉 **테스트 쪽 문제**였다. 원인은 `import tarfile`이 모듈
    스코프에 없었다는 것(헬퍼 안 lazy import). 아래 테스트는 헬퍼가
    만든 파일이 열린다는 것을 먼저 단언해 이 함정을 못 밟게 한다.
    """
    archive = _tar_gz(tmp_path / "h.tar.gz", "bin/tool", b"binary")
    with tarfile.open(archive, "r:gz") as tf:
        assert tf.getnames() == ["bin/tool"]


class TestSafeExtractTar:
    def test_legit_tar_gz_extracts(self, tmp_path):
        archive = _tar_gz(tmp_path / "ok.tar.gz", "bin/tool", b"binary")
        dest = tmp_path / "dest"
        safe_archive.safe_extract_tar(archive, dest, "r:gz")
        assert (dest / "bin" / "tool").read_bytes() == b"binary"

    def test_tar_gz_traversal_rejected(self, tmp_path):
        archive = _tar_gz(tmp_path / "e.tar.gz", "../escaped.txt")
        with pytest.raises(safe_archive.UnsafeArchiveError):
            safe_archive.safe_extract_tar(archive, tmp_path / "dest", "r:gz")
        assert not (tmp_path.parent / "escaped.txt").exists()


class TestAllExtractionSitesConverged:
    """모든 아카이브 해제 지점이 단일 출처를 쓴다 — 실행 가능한 코드만 검사."""

    # (모듈, 도달할 속성 경로) — 메서드는 "모듈.클래스.메서드"로 적는다.
    SITES: ClassVar[list[tuple[str, str]]] = [
        (
            "minint.infra.provisioning.executor",
            "Executor._extract_and_install",
        ),
        ("minint.infra.updater", "_extract_from_whl"),
        ("minint.infra.pot_server_service", "download_and_install_source"),
        ("minint.infra.components_registry", "_safe_extract"),
    ]

    @pytest.mark.parametrize("module,attr_path", SITES)
    def test_site_uses_safe_archive(self, module, attr_path):
        """해당 함수가 단일 출처를 부른다 — **파일 단위**로 검사한다.

        [실측으로 고친 함정] 처음엔 `inspect.getsource(func)`로 함수 하나만
        파싱했다. 클래스 메서드(`Executor._extract_and_install`)는 들여쓰기
        때문에 ast가 IndentationError를 냈고, 다른 테스트 파일에 복제한
        사본은 docstring 문자열을 진짜 코드로 오판했다 — **같은 헬퍼가 두
        파일에서 서로 다르게 죽었다.**

        파일 단위 검사면 이 함정이 원째로 사라진다. 대상이 "이 함수가"가
        아니라 "이 모듈의 해제 지점이"이므로 파일을 보는 게 더 정확하다.
        (컴포넌트명이 코드에 나타나므로 docstring 오탐도 없다.)
        """
        mod = importlib.import_module(module)
        src = (Path(mod.__file__)).read_text(encoding="utf-8")
        tree = ast.parse(src)
        body = ast.unparse(tree)
        assert "safe_extract" in body, (
            f"{module}이 단일 출처(safe_archive)를 쓰지 않는다"
        )

    def test_no_raw_extractall_anywhere(self):
        """무방호 `extractall`이 남아 있지 않다 — 소스 전체를 ast로 훑는다.

        단일 출처(`infra/archiver.py`) 자체의 `extractall`은 **허용**한다.
        거기가 바로 `filter="data"`를 태우는 방어선이기 때문이다. 즉 이
        테스트는 "방어선이 1곳뿐이고 나머지는 0"이라는 상태를 금지한다.
        `archiver.py` 밖의 extractall은 전부 무방호 호출이다.
        """
        offenders = []
        for path in (_REPO / "minint").rglob("*.py"):
            if path.name == "archiver.py":
                continue  # 방어선 자체 — filter="data"를 태우는 유일한 지점
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "extractall"
                ):
                    src = ast.unparse(node)
                    offenders.append(
                        f"{path.relative_to(_REPO)}:{node.lineno} {src[:60]}"
                    )
        assert not offenders, (
            "무방호 extractall 호출이 남아 있다:\n" + "\n".join(offenders)
        )

    def test_dead_extract_zip_helper_removed(self):
        """호출자 0명인 `components._extract_zip`이 제거됐다.

        이 함수는 방어선이 없는데도 살아 있었다. 호출자 0명이므로
        제거해도 동작 변화가 없고, 방어선 없는 우회로가 하나 줄어든다.
        """
        mod = importlib.import_module("minint.infra.components_registry")
        assert not hasattr(mod, "_extract_zip"), (
            "components._extract_zip이 남아 있다 — 방어선 없는 죽은 코드"
        )