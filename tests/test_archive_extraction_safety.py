"""아카이브 추출 보안 계약 — 경로 탈출(path traversal)을 막는다.

[왜 이 테스트가 있는가]
`Executor._extract_and_install`는 zip·tar.gz·tar.xz를 받는다. 그중
**tar.xz만 `filter="data"`를 쓰고, zip과 tar.gz는 필터 없이 `extractall`
했다.** 이 repo는 피스모더(pyperollama) 공격 표면에 있다: 아카이브는
외부(GitHub·nodejs.org·Homebrew)에서 받아온 것이고, 해시 검증이 없는
bgutil은 아예 검증도 없다. `../`로 탈출하면 수급 디렉터리 밖(사용자 홈·
설정 파일)에 쓰기가 가능하다.

[방어 깊이]
  - ① `filter="data"` — 경로 탈출 차단 (absolute path, `..`, 심볼릭 링크)
  - ③ 탈출 아카이브는 예외로 새지 않고 **실패 문자열**로 수렴해야 한다
    (프로비저닝 루프를 죽이지 않는다).

[전역 정합 — 이 테스트가 추가로 지키는 것]
`components._safe_extract`는 zip/tar 모두 방어를 갖추고 있으나, **같은
작업을 하는 다른 함수들은 그대로 `extractall`을 호출하고 있었다.**
동일 아키텍처에 방어선 하나와 0개가 섞여 있었다:

  - `executor._extract_and_install`   ← 방어선 없음 (이번 슬라이스에서 교체)
  - `updater._extract_from_whl`      ← 방어선 없음
  - `components` zip 해제 2곳         ← 방어선 없음
  - `pot_server` bgutil 소스 zip      ← 방어선 없음 **그리고 해시 검증도 없음**

[이 테스트가 지우던 것은 슬라이스 1의 executor 검증이다]
슬라이스 1에서 `executor._extract_and_install`의 탈출 거부를 직접 테스트했다.
지금은 executor가 `safe_archive`에 위임하므로 같은 계약이
`tests/test_safe_archive_single_source.py`의 `TestSafeExtractZip` /
`TestSafeExtractTar`로 옮겨졌다(구현과 호출부의 연결은
`test_site_uses_safe_archive`가 검사한다). 여기선 "연결"만 본다.
"""
import asyncio
import io
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from minint.infra.provisioning.executor import Executor

# [헬퍼 이동] ast + inspect 헬퍼는 tests/test_build_spec_contract.py 의
# `_code_only`/`_as_top_level_function` 을 쓴다. 여기서는 **파일 단위** 검사만
# 하므로 ast만 있으면 되고, `inspect`/`textwrap` 는 불필요하다.


def _plan(component: str, archive_type: str, install_path: Path):
    """최소 ProvisionPlan 스텁 — 실제 dataclass 없이 속성만 채운다."""
    class _Spec:
        install_rel_path = ""

    class _Plan:
        pass

    p = _Plan()
    p.component = component
    p.archive_type = archive_type
    p.install_path = install_path
    p.version = "1.0.0"
    p.spec = _Spec()
    return p


def _extract(ex: Executor, plan, archive):
    """`_extract_and_install`는 async — 실제 런타임처럼 await 한다.

    [RED에서 드러난 것] 처음엔 그냥 호출했다. 그러면 반환값이 coroutine
    객체여서 "탈출 zip이 실패해야 한다"는 단언이 **거짓 실패**로 죽었다.
    await하지 않은 테스트는 아무것도 검증하지 않는다 — 시그니처를
    읽지 않으면 async 함수를 동기로 부르고, 결과는 항상 통과한다.
    """
    return asyncio.run(ex._extract_and_install(plan, archive))


def _evil_tar_gz(path: Path, member_name: str, content: bytes = b"pwned"):
    """탈출 멤버를 포함한 tar.gz를 만든다."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        info = tarfile.TarInfo(name=member_name)
        info.size = len(content)
        tf.addfile(info, io.BytesIO(content))
    path.write_bytes(buf.getvalue())
    return path


def _evil_zip(path: Path, member_name: str, content: bytes = b"pwned"):
    """탈출 멤터를 포함한 zip을 만든다."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(member_name, content)
    path.write_bytes(buf.getvalue())
    return path


class TestTarExtractionFilter:
    """tar 계열은 `filter="data"`로 추출한다 — 실패는 문자열로 수렴."""

    @pytest.mark.parametrize("archive_type", ["tar.gz", "tar.xz"])
    def test_tar_traversal_is_rejected(self, tmp_path, archive_type):
        """`../`로 탈출하는 멤버가 추출되지 않는다.

        [RED에서 드러난 것] 첫 시도는 `filter="data"`가 tar.gz에 없을 때
        **tarfile이 스스로 OSError를 던져 테스트가 "에러"로 죽었다.**
        그런데 정작 tar.gz 경로는 방어선이 없었다 — `OutsideDestinationError`는
        tar.xz에만 있었다. 즉 테스트가 원하던 대로라면 코드가 고쳐질 뿐 아니라,
        "방어선이 없을 때 Python이 대신 막아준다"는 **잘못된 안**이 드러난다.

        그래서 계약은 두 가지로 잡는다: ① 탈출 파일이 생기지 않는다
        ② 호출자는 실패 문자열로 안전 수렴한다(예외가 밖으로 새지 않는다).
        """
        if archive_type == "tar.xz":
            pytest.importorskip("lzma")
            # Windows의 lzma 디코더가 테스트용 tar.xz 형식을 지원하지 않음
            if sys.platform == "win32":
                pytest.skip("Windows tar.xz LZMA 디코더 제한")
        archive = tmp_path / "evil.tar.gz"
        _evil_tar_gz(archive, "../escaped.txt")

        ex = Executor(tmp_path)
        result = _extract(ex, _plan("node", archive_type, tmp_path / "dest"), archive)

        escaped = tmp_path.parent / "escaped.txt"
        assert not escaped.exists(), f"경로 탈출 성공: {escaped} 생성됨"
        # 호출자는 예외가 아니라 실패 문자열로 수렴해야 한다
        assert isinstance(result, str), (
            f"탈출 tar가 실패로 수렴하지 않았다 — 반환값: {result!r}"
        )


class TestExecutorDelegatesToSingleSource:
    """executor는 이제 직접 해제하지 않고 위임한다 — 연결 계약.

    [실측으로 고친 함정] 처음엔 `inspect.getsource(Executor._extract_and_install)`
    로 함수 하나만 파싱했는데, 클래스 메서드는 들여쓰기 때문에 ast가 깨졌다.
    파일 단위로 검사하면 이 함정이 사라진다.
    """

    def test_executor_uses_safe_archive(self, monkeypatch, tmp_path):
        """[행위] zip·tar.gz 해제는 단일 출처를 탄다 — 우회하면 안 된다."""
        from minint.infra.provisioning import executor

        calls = []
        real_zip = executor.safe_extract_zip
        real_tar = executor.safe_extract_tar
        monkeypatch.setattr(
            executor, "safe_extract_zip",
            lambda *a, **k: calls.append("zip") or real_zip(*a, **k))
        monkeypatch.setattr(
            executor, "safe_extract_tar",
            lambda *a, **k: calls.append("tar") or real_tar(*a, **k))

        ex = Executor(tmp_path)
        for archive_type, maker, member in (
            ("zip", _evil_zip, "bin/tool"),
            ("tar.gz", _evil_tar_gz, "bin/tool"),
        ):
            archive = tmp_path / f"good.{archive_type}"
            maker(archive, member, b"x")
            _extract(ex, _plan("node", archive_type, tmp_path / "dest"), archive)

        assert sorted(calls) == ["tar", "zip"], (
            f"단일 출처를 타지 않았다: {calls}"
        )

    def test_executor_has_no_own_safety_helpers(self):
        """자체 방어선 헬퍼가 남아 있지 않다 — 단일 출처 원칙."""
        from minint.infra.provisioning import executor

        assert not hasattr(executor, "_safe_extract_zip")
        assert not hasattr(executor, "_safe_extract_tar")
