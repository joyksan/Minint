"""Task 17 — 신규 provisioning 경로의 macOS DYLD 주입 (실측·실행 검증).

구 경로(`components_registry` bottle 검증)는 추출 단계에서 bottle 내
`lib/`를 `DYLD_FALLBACK_LIBRARY_PATH`로 주입했다. 신규 경로
(`promote` → `Verifier.verify_binary`)엔 그 처리가 없어, brew 없는
기계에서 절대 Cellar 경로가 dangling인 bottle이 dyld 실패한다.

이 테스트는 인형극이 아니다: `clang`으로 진짜 dylib + 실행 파일을
빌드해 진짜 dyld로 돌린다. rpath는 일부러 존재하지 않는 경로라,
주입 없으면 죽고(`T17` 이전 동작) 주입 있으면 산다.
`clang` 없거나 비-macOS면 skip (TESTING_GUIDE 플랫폼 규칙).
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "darwin" or shutil.which("clang") is None,
    reason="macOS + clang 실기계에서만 dyld 실행 검증 가능",
)

LIB_SRC = 'const char *t17_msg(void) { return "t17"; }\n'
MAIN_SRC = (
    '#include <stdio.h>\n'
    'extern const char *t17_msg(void);\n'
    'int main(void) { printf("t17 1.0 %s\\n", t17_msg()); return 0; }\n'
)


def _build_rpath_fixture(root: Path) -> Path:
    """bin/hello + lib/libhello.dylib — rpath는 고의로 dangling."""
    (root / "src").mkdir(parents=True)
    (root / "src" / "libhello.c").write_text(LIB_SRC)
    (root / "src" / "main.c").write_text(MAIN_SRC)
    lib = root / "lib"
    bin_ = root / "bin"
    lib.mkdir()
    bin_.mkdir()
    subprocess.run(
        ["clang", "-dynamiclib", "-o", str(lib / "libhello.dylib"),
         str(root / "src" / "libhello.c"),
         "-install_name", "@rpath/libhello.dylib"],
        check=True, capture_output=True,
    )
    subprocess.run(
        ["clang", "-o", str(bin_ / "hello"), str(root / "src" / "main.c"),
         f"-L{lib}", "-lhello", "-rpath", "/nonexistent-t17-rpath"],
        check=True, capture_output=True,
    )
    return bin_ / "hello"


def _spec():
    from minint.infra.provisioning.resolver import ComponentSpec, ComponentType

    return ComponentSpec(
        name="t17", type=ComponentType.BINARY, mirrors=(),
        verify_cmd=("t17", "--version"), install_rel_path="t17/bin/t17",
    )


def test_dangling_rpath_dies_without_fallback(tmp_path):
    """주입 없으면 dyld가 죽는다 — 문제 정의의 실측 (대조군)."""
    exe = _build_rpath_fixture(tmp_path / "bare")
    proc = subprocess.run([str(exe)], capture_output=True, text=True, check=False)
    assert proc.returncode != 0, "rpath가 살아 있으면 테스트 전제가 깨진다"
    assert "dyld" in (proc.stderr or "").lower(), f"dyld 실패가 아니다: {proc.stderr!r}"


def test_verifier_injects_bundled_lib_and_runs(tmp_path):
    """`Verifier.verify_binary`가 동봉 lib/를 주입해 실행한다 (Task 17)."""
    from minint.infra.provisioning.verifier import Verifier

    exe = _build_rpath_fixture(tmp_path / "withlib")
    res = Verifier.verify_binary(_spec(), exe)
    assert res.success, f"DYLD 주입 실패: {res.error!r}"
    assert res.version.startswith("t17 1.0"), f"버전 파싱 실패: {res.version!r}"


def test_promote_preserves_bundled_dylibs(tmp_path, monkeypatch):
    """`_promote`가 staging `lib/*.dylib`를 target `lib/`로 데려온다."""
    from minint.infra.provisioning import executor as executor_mod
    from minint.infra.provisioning.executor import _promote_extracted_binaries

    # brew 없는 기계 시뮬레이션 — 호스트 승격이 아니라 아카이브 산출물 경로.
    # 이 경로에서 lib/가 떨어지면 verifier 주입이 가리킬 곳이 없다.
    monkeypatch.setattr(executor_mod, "_HOST_FFMPEG_CANDIDATES", ())

    exe = _build_rpath_fixture(tmp_path / "staging" / "pkg-1.0")
    (tmp_path / "staging" / "pkg-1.0" / "bin" / "ffmpeg").write_bytes(exe.read_bytes())
    target = tmp_path / "ffmpeg"
    _promote_extracted_binaries(str(tmp_path / "staging"), target, "ffmpeg")
    kept = target / "lib" / "libhello.dylib"
    assert kept.is_file(), "동봉 dylib 소실 — verifier 주입이 가리킬 곳이 없다"
