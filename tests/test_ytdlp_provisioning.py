"""yt-dlp 컴포넌트 폴더 수급·검증 계약 (ADR-016) — 네트워크 없음.

[이 파일이 지킨 것]
`test_pylib_overlay.py`(9개)는 `.pylib` 오버레이를 테스트했는데, 그 폴더가
ADR-016에서 `yt-dlp/` 컴포넌트 폴더로 사라지면서 **계약으로서 무효**가
돼 삭제했다. 같은 계약을 새 경로에 다시 세운 것이 이 파일이다.

두 결함이 실제로 있었던 자리를 그대로 고정한다:
  ① executor가 whl을 **두 번** 해제했다 (단일 출처 위반)
  ② verifier가 sys.path에 없는 경로를 import해 **정상 설치를 실패**로 봤다
둘 다 "결과가 우연히 맞아서" 통과했고, 한쪽만 고쳐도 조용히 어긋나는 구조였다.
"""
import sys
import zipfile
from pathlib import Path

import pytest

from minint.foundation.config import yt_dlp_package_dir
from minint.infra.provisioning.resolver import MIRROR_REGISTRY, ComponentType


def _make_whl(path: Path, code_dir: str = "yt_dlp", version: str = "2026.8.19") -> Path:
    """실제와 같은 형태의 최소 whl: 코드 + dist-info/METADATA."""
    with zipfile.ZipFile(str(path), "w") as zf:
        zf.writestr(f"{code_dir}/__init__.py", f"__version__='{version}'\n")
        zf.writestr(
            f"{code_dir}-{version}.dist-info/METADATA",
            f"Metadata-Version: 2.1\nName: yt-dlp\nVersion: {version}\n",
        )
    return path


def _extract(whl: Path, dest: Path) -> None:
    from minint.infra.archiver import safe_extract_zip

    safe_extract_zip(whl, dest)


def _spec():
    from minint.infra.provisioning.resolver import ComponentSpec

    return ComponentSpec(
        name="yt-dlp", type=ComponentType.PYTHON_PKG, mirrors=(),
        verify_cmd=("yt-dlp", "--version"), install_rel_path="yt-dlp",
    )


class TestInstallPathContract:
    """설치 경로는 `yt_dlp_package_dir()` 하나에서 나온다."""

    def test_registry_path_is_component_folder(self):
        """registry의 정답은 `yt-dlp` — `.pylib`가 아니다."""
        spec = MIRROR_REGISTRY["ytdlp"]
        assert spec.install_rel_path == "yt-dlp", (
            f"ADR-016 계약 위반: {spec.install_rel_path} — yt-dlp 컴포넌트 폴더여야 한다"
        )
        assert ".pylib" not in spec.install_rel_path, (
            "`.pylib`은 죽었다 — 경로가 두 개가 되면 그것이 ADR-007의 3중 중복"
        )

    def test_type_is_python_pkg(self):
        """PYTHON_PKG여야 whl로 수급한다 (BINARY면 onefile을 다시 받는다)."""
        assert MIRROR_REGISTRY["ytdlp"].type is ComponentType.PYTHON_PKG, (
            "BINARY면 GitHub 릴리스 바이너리를 받아 onefile 11.7초가 돌아온다"
        )

    def test_package_dir_ends_with_yt_dlp(self):
        """패키지 디렉터리 SSOT는 컴포넌트 폴더를 가리킨다."""
        assert Path(yt_dlp_package_dir()).name == "yt-dlp"

    def test_package_dir_follows_platform_contract(self, monkeypatch, tmp_path):
        """frozen 여부와 무관하게 writable_base() 아래다 (ADR-011).

        [왜 이걸 지키나] dev에서 `<repo>/` 아래로 새면 사용자 기기의 실제
        설치 위치와 달라진다. 그 차이를 개발 중에 못 보면 **사용자 첫 기동에서만**
        터진다(ADR-011이 실제로 겪은 일).
        """
        from minint.foundation import config

        monkeypatch.setattr(config, "is_frozen", lambda: True)
        # [Windows] 하드코딩 POSIX 경로는 os.path.join과 어긋난다 —
        # 격리 디렉터리(tmp_path)로 OS 네이티브하게 단언한다.
        monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path))
        assert config.yt_dlp_package_dir() == str(tmp_path / "yt-dlp")

    def test_env_override_works(self, monkeypatch, tmp_path):
        """진단/CI용 환경변수 오버라이드 — 수급을 안 건드리고 시험할 수 있어야 한다."""
        from minint.foundation import config

        monkeypatch.setenv("MININT_YTDLP_DIR", str(tmp_path / "custom"))
        assert config.yt_dlp_package_dir() == str(tmp_path / "custom")


class TestSingleExtractionPath:
    """[결함 ①] executor는 whl을 **한 번만** 해제한다."""

    def test_executor_does_not_double_extract(self, tmp_path, monkeypatch):
        """`safe_extract_zip`을 executor가 직접 부르면 중복 해제다.

        [재현 — 결함이 있던 코드]
            safe_extract_zip(archive, overlay_root)   # 1차
            _extract_pylib_whl(...)                  # 내부에서 다시 해제

        결과는 우연히 맞았지만 책임이 두 곳에 있었다. 한쪽만 고치면 다른 쪽이
        조용히 어긋난다(§12-48). 이 테스트는 **executor가 직접 해제하지 않는다**를
        고정한다.
        """
        import asyncio

        from minint.infra.provisioning import executor as ex_mod
        from minint.infra.provisioning.executor import Executor

        calls: list[Path] = []
        monkeypatch.setattr(
            ex_mod, "safe_extract_zip",
            lambda archive, dest, *a, **k: calls.append(Path(dest)),
        )
        monkeypatch.setattr(
            "minint.infra.updater._extract_pylib_whl",
            lambda whl, root, prefix: (calls.append(Path(root)), True)[1],
        )
        monkeypatch.setattr(
            "minint.foundation.config.yt_dlp_package_dir",
            lambda: str(tmp_path / "yt-dlp"),
        )

        plan = type("P", (), {
            "component": "ytdlp", "spec": _spec(), "mirror_name": "pypi",
            "version": "2026.8.19", "download_url": "https://x/y.whl",
            "expected_sha256": None, "archive_type": "whl",
            "install_path": Path("yt-dlp"), "is_update": True,
        })()

        dest = asyncio.run(
            Executor(tmp_path)._extract_and_install(plan, tmp_path / "y.whl")
        )

        # 해제 호출이 정확히 1회여야 한다 (직접 호출 + 위임 = 2회면 중복)
        assert len(calls) == 1, (
            f"해제가 {len(calls)}번 불렸다 — 단일 출처 위반(ADR-016). 경로: {calls}"
        )
        assert str(dest).endswith("yt-dlp")

    def test_executor_raises_when_extract_fails(self, tmp_path, monkeypatch):
        """해제 실패를 조용히 넘기지 않는다 — 실패한 채 '설치됨'이 된다."""
        import asyncio

        from minint.infra.provisioning.executor import Executor

        monkeypatch.setattr(
            "minint.infra.updater._extract_pylib_whl",
            lambda whl, root, prefix: False,
        )
        monkeypatch.setattr(
            "minint.foundation.config.yt_dlp_package_dir",
            lambda: str(tmp_path / "yt-dlp"),
        )
        plan = type("P", (), {
            "component": "ytdlp", "spec": _spec(), "mirror_name": "pypi",
            "version": "2026.8.19", "download_url": "https://x/y.whl",
            "expected_sha256": None, "archive_type": "whl",
            "install_path": Path("yt-dlp"), "is_update": True,
        })()

        with pytest.raises(RuntimeError, match="whl extract failed"):
            asyncio.run(
                Executor(tmp_path)._extract_and_install(plan, tmp_path / "y.whl")
            )


class TestVerifierDoesNotImport:
    """[결함 ②] verifier는 import 하지 않는다 — sys.path는 bootstrap의 몫이다."""

    def test_verifier_passes_when_disk_is_complete(self, tmp_path):
        """정상 해제면 성공 — import 없이 판정한다.

        [재현 — 결함이 있던 증상]
            재수급은 성공했는데 verify가
            `import failed: No module named 'yt_dlp'`로 실패했다.
        원인은 verifier가 **sys.path에 없는 경로**를 import했기 때문이다.
        """
        from minint.infra.provisioning.verifier import Verifier

        root = tmp_path / "yt-dlp"
        _make_whl(tmp_path / "y.whl")
        _extract(tmp_path / "y.whl", root)

        r = Verifier.verify_python_pkg(_spec(), root)
        assert r.success is True, (
            f"정상 해제인데 실패로 판정했다: {r.error} — "
            "verifier가 sys.path에 없는 경로를 import하고 있다(ADR-016)"
        )
        assert r.version == "2026.8.19"

    def test_verifier_catches_partial_extract(self, tmp_path):
        """dist-info는 있는데 코드가 없으면 **실패**여야 한다.

        [왜 이게 필요한가] import 검증을 지우면 "해제 성공"의 기준이
        느슨해진다. 그대로 두면 `yt_dlp/` 디렉터리 하나만 있으면 통과한다.
        코드 디렉터리까지 봐야 부분 해제를 잡는다.
        """
        from minint.infra.provisioning.verifier import Verifier

        root = tmp_path / "yt-dlp"
        (root / "yt_dlp-2026.8.19.dist-info").mkdir(parents=True)
        (root / "yt_dlp-2026.8.19.dist-info" / "METADATA").write_text(
            "Metadata-Version: 2.1\nVersion: 2026.8.19\n", encoding="utf-8"
        )
        # yt_dlp/ 코드 디렉터리는 만들지 않는다

        r = Verifier.verify_python_pkg(_spec(), root)
        assert r.success is False, "부분 해제를 통과했다 — 코드가 없는데 OK"
        assert "code missing" in (r.error or ""), f"사유가 진단 불가: {r.error}"

    def test_verifier_reports_missing_dist_info(self, tmp_path):
        """아무것도 없으면 실패 — 사유가 말해야 한다."""
        from minint.infra.provisioning.verifier import Verifier

        r = Verifier.verify_python_pkg(_spec(), tmp_path / "yt-dlp")
        assert r.success is False
        assert "dist-info" in (r.error or "")

    def test_verifier_never_touches_sys_path(self, tmp_path):
        """**핵심 계약** verifier는 sys.path를 바꾸지 않는다.

        [왜 이것이 SSOT 계약인가] sys.path 주입은
        `infra/ytdlp_inprocess.bootstrap()` **한 곳**의 책임이다(ADR-016).
        verifier가 여기서도 조작하면 주입 지점이 둘이 되고, ADR-007이
        없애려던 3중 중복이 돌아온다.

        [검증법] 정상 해제 경로를 태운 뒤 sys.path가 그대로인지 본다.
        """

        _root = tmp_path / "yt-dlp"
        _make_whl(tmp_path / "y.whl")
        _extract(tmp_path / "y.whl", _root)

        from minint.infra.provisioning.verifier import Verifier

        before = list(sys.path)
        Verifier.verify_python_pkg(_spec(), _root)

        assert sys.path == before, (
            "verifier가 sys.path를 조작했다 — 주입 지점이 둘이 된다 (ADR-016: "
            "bootstrap() 한 곳만 sys.path를 만진다)"
        )


class TestSelfHealCycle:
    """삭제 → 재수급 → 검증 → deps 갱신이 끊기지 않는다 (종단 계약)."""

    def _manifest(self, install_path="yt-dlp"):
        from minint.infra.provisioning.manifest import (
            ComponentRecord,
            ProvisionManifest,
        )

        return ProvisionManifest(schema_version=1, components={
            "ytdlp": ComponentRecord(
                name="ytdlp", version="2026.8.19", source="pypi", mirror="pypi",
                install_path=install_path, verified_at=1.0,
                verify_version="2026.8.19", sha256="",
            )
        })

    def test_missing_dir_is_stale(self, tmp_path):
        """폴더가 없으면 재수급이 필요하다."""
        import shutil

        (tmp_path / "yt-dlp").mkdir()
        m = self._manifest()
        shutil.rmtree(tmp_path / "yt-dlp")
        assert m.is_stale("ytdlp", "2026.8.19", tmp_path) is True, (
            "폴더가 없는데 재수급이 안 걸린다 — 사용자는 yt-dlp 없이 기동한다"
        )

    def test_present_dir_is_not_stale(self, tmp_path):
        """온전하면 재수급이 불필요하다 (무한 재수급 방지)."""
        root = tmp_path / "yt-dlp"
        _make_whl(tmp_path / "y.whl")
        _extract(tmp_path / "y.whl", root)
        assert self._manifest().is_stale("ytdlp", "2026.8.19", tmp_path) is False

    def test_stale_path_triggers_reprovision(self, tmp_path):
        """옛 경로(`yt-dlp/yt-dlp`)로 기록돼 있으면 재수급한다 — 자가치유."""
        (tmp_path / "yt-dlp").mkdir()
        m = self._manifest(install_path="yt-dlp/yt-dlp")
        assert m.is_stale("ytdlp", "2026.8.19", tmp_path) is True, (
            "옛 경로 기록인데 재수급이 안 걸린다 — 갇힌다"
        )

    def test_pypi_mirror_is_primary(self):
        """pypi가 최우선 — whl + sha256을 함께 주는 미러다."""
        spec = MIRROR_REGISTRY["ytdlp"]
        assert spec.mirrors, "미러가 없다"
        assert spec.mirrors[0].name == "pypi", (
            f"최우선 미러가 {spec.mirrors[0].name} — whl+sha256를 주는 pypi여야 한다"
        )


class TestPylibIsGone:
    """`.pylib`은 죽었다 — resurrect되지 않는다."""

    def test_no_pylib_module(self):
        """부트스트랩 모듈이 다시 생기면 안 된다."""
        import importlib.util

        assert importlib.util.find_spec("minint.infra.pylib_bootstrap") is None, (
            "pylib_bootstrap이 살아있다 — `.pylib` 경로가 되살아난다"
        )

    def test_config_has_no_pylib_paths(self):
        """경로 SSOT에 `.pylib` 함수가 남아있으면 안 된다."""
        from minint.foundation import config

        for name in ("pylib_overlay_path", "_pylib_root"):
            assert not hasattr(config, name), (
                f"config.{name}이 남아있다 — 죽은 경로가 두 번째 진실이 된다"
            )

    def test_main_entrypoint_has_no_pylib_import(self):
        """main.py가 죽은 모듈을 import하면 **앱이 아예 기동하지 못한다**.

        [실측 사고] `pylib_bootstrap`을 지우면서 main.py import를 안 지워서
        ModuleNotFoundError로 앱이 뜨지 않았다. TUI에는 `DEPS FAIL SETUP
        components missing — ytdlp`로만 보였다.
        """
        from tests.source_ast import imported_modules, parse_path

        tree = parse_path("main.py")
        modules = imported_modules(tree)
        assert not any("pylib_bootstrap" in name for name in modules), (
            "main.py가 삭제된 pylib_bootstrap을 import한다 — 앱 기동이 죽는다"
        )
        assert "minint.infra.ytdlp.inprocess" in modules, (
            "main.py가 yt-dlp 패키지 경로를 주입하지 않는다"
        )


class TestRefreshOverlayContract:
    """`Committer._refresh_overlay`는 실제로 실행되어야 한다.

    [이 테스트가 지킨 결함 — 실측 2026-09-30]
    `.pylib` → `ytdlp_inprocess` 치환 때 호출부만 바꾸고 인자를 남겼다:
        ytdlp_inprocess.bootstrap(clear_caches=True)   # 새 함수엔 없는 인자
    → TypeError가 `except`에 삼켜져 WARN만 남고 **sys.path는 갱신되지 않은
    채 앱이 계속 돈다.** 조용한 실패 — 표시되지만 아무것도 고쳐지지 않는다.

    [왜 아무도 못 봤나] 이 경로는 **의존성 수급이 돌아갈 때만** 실행된다.
    정상 상태에서는 한 번도 불리지 않으므로 (1) 887개 테스트가 전부 통과했고
    (2) 앱 기동도 성공했다. **`node` 폴더를 지워서** 처음 드러났다.
    """

    def test_refresh_overlay_runs_without_error(self, tmp_path, monkeypatch):
        """수급 후 자기 경로가 sys.path 선두에 올라간다 — 실패 없어야 한다.

        [ADR-018] 갱신이 `self.overlay_root`(자기 값)를 쓴다. 실행 계층
        (`ytdlp_inprocess`)을 몰라도 경로는 정확하다 — 계층 역참조가 없다.

        [채널 주의] `_emit`는 `log_func`가 아니라 **raw_log 버스**로 보낸다.
        `log_func`를 스파이하면 아무 것도도 안 잡힌다(내가 처음 그랬다).
        """
        import sys as _sys

        from minint.infra.provisioning import committer as c_mod
        from minint.infra.provisioning.committer import Committer

        pkg = tmp_path / "yt-dlp"
        (pkg / "yt_dlp").mkdir(parents=True)
        (pkg / "yt_dlp" / "__init__.py").write_text("x", encoding="utf-8")
        (pkg / "yt_dlp-1.0.dist-info").mkdir()
        (pkg / "yt_dlp-1.0.dist-info" / "METADATA").write_text(
            "Version: 1.0\n", encoding="utf-8"
        )
        # __init__가 경로를 읽으므로 **인스턴스화 전에** 값을 바꿔야 한다.
        # str을 돌려주는 이유는 monkeypatch 계약(경로 함수는 str을 준다)이며,
        # Committer.__init__가 Path()로 감싼다 — 그 계약을 함께 검증한다.
        monkeypatch.setattr(
            "minint.foundation.config.yt_dlp_package_dir", lambda: str(pkg)
        )

        seen: list[str] = []
        monkeypatch.setattr(
            c_mod, "raw_log",
            type("RL", (), {"raw": staticmethod(
                lambda bus, evt, **k: seen.append(getattr(evt, "msg", str(evt)))
            )})(),
        )

        before = list(_sys.path)
        Committer(tmp_path)._refresh_overlay()

        joined = " | ".join(seen)
        assert "overlay refresh failed" not in joined, (
            f"overlay 갱신이 실패했다: {joined} — except가 삼키므로 "
            "표시는 되지만 아무것도 고쳐지지 않는다."
        )
        assert any("overlay refreshed" in m for m in seen), (
            f"성공 이벤트가 없다: {joined}"
        )
        assert _sys.path[0] == str(pkg), (
            f"자기 경로가 sys.path 선두가 아니다: {_sys.path[0]}"
        )
        _sys.path[:] = before  # 전역 오염 방지

    def test_overlay_refresh_drops_loaded_module_cache(self, tmp_path, monkeypatch):
        """[F-04] 수급 후 **같은 세션**에서 새 산출물을 import해야 한다.

        sys.path만 갱신하면 `sys.modules`와 in-process 모듈 캐시가 옛
        `yt_dlp`를 계속 돌려준다 — 갱신이 끝나도 재시작 전까지 구버전이 실행된다.
        """
        import sys as _sys
        import types

        from minint.infra.provisioning.committer import Committer
        from minint.infra.ytdlp import inprocess

        pkg = tmp_path / "yt-dlp"
        (pkg / "yt_dlp").mkdir(parents=True)
        monkeypatch.setattr(
            "minint.foundation.config.yt_dlp_package_dir", lambda: str(pkg)
        )

        stale = types.ModuleType("yt_dlp")
        monkeypatch.setitem(_sys.modules, "yt_dlp", stale)
        monkeypatch.setitem(_sys.modules, "yt_dlp.extractor", types.ModuleType("yt_dlp.extractor"))
        monkeypatch.setattr(inprocess, "_MODULE", stale)
        monkeypatch.setattr(inprocess, "_LOADED", True)

        before = list(_sys.path)
        Committer(tmp_path)._refresh_overlay()
        _sys.path[:] = before  # 전역 오염 방지

        assert inprocess._LOADED is False, "캐시 플래그가 살아 있다 — 재import가 일어나지 않는다"
        assert inprocess._MODULE is None
        assert "yt_dlp" not in _sys.modules, "sys.modules에 옛 모듈이 남아 재import가 막힌다"
        assert "yt_dlp.extractor" not in _sys.modules, "하위 모듈도 함께 비워야 한다"

    def test_bootstrap_takes_no_arguments(self):
        """bootstrap() 시그니처는 인자 없다 — 호출부가 계약에 맞춰야 한다.

        [왜 이걸 고정하나] 인자를 **넣는 쪽**이 바뀌면(치환·리팩터) 호출부는
        조용히 깨진다. 호출부도 함께 바뀌어야 하는데, 그걸 테스트로 못 잡는다.
        그래서 시그니처 자체를 계약으로 박는다.
        """
        import inspect

        from minint.infra.ytdlp import inprocess as ytdlp_inprocess

        params = inspect.signature(ytdlp_inprocess.bootstrap).parameters
        assert not params, (
            f"bootstrap()에 인자가 생겼다: {list(params)} — "
            "호출부(ytdlp_runner·committer)가 깨진다. 인자를 넣을 거면 "
            "호출부를 전부 함께 고쳐야 한다."
        )


class TestMainEntrypointRuns:
    """`main.py`가 **실행** 시킨다 — import 성공은 기동 성공이 아니다.

    [실측 사고 — 이 파일이 지킨 결함]
    `main.py`는 Qt GUI를 띄운다. 그래서 앱이 죽어도:
        - import는 성공한다 (모듈 로드만)
        - stderr가 비어 있다 (PySide6가 예외 후 프로세스를 정리하며 삼킨다)
        - TUI엔 `DEPS FAIL SETUP components missing — ytdlp`로만 보인다
    `.pylib` 제거 중 `sed`로 코드 블록을 지울 때 `win = MainWindow()`까지
    함께 지워 NameError가 났고, **아무 메시지 없이 exit 1**로 죽었다.

    [왜 지금 추가하나] 그때는 "앱이 20초 살아있으면 성공"으로 판단했는데,
    지금은 프로세스 상태로 확인한다. 로그가 비어 있어도 **살아 있으면 성공**이고,
    죽으면 exit code가 남는다.
    """

    def _run_and_classify(self, timeout: float = 12.0):
        """앱을 띄웠는지 판정 — (살아있음, exit_code, 로그)."""
        import subprocess
        import time

        proc = subprocess.Popen(
            [sys.executable, "main.py"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            cwd=str(Path(__file__).resolve().parent.parent),
        )
        deadline = time.time() + timeout
        while time.time() < deadline:
            if proc.poll() is not None:
                out = proc.stdout.read().decode("utf-8", "replace")
                return False, proc.returncode, out
            time.sleep(0.3)
        alive = proc.poll() is None
        proc.kill()
        proc.wait()
        return alive, None, ""

    def test_app_stays_alive(self):
        """12초 안에 죽지 않는다 — NameError/ImportError가 없다는 증거.

        [offscreen] CI/헤드리스에서 창을 띄우지 않고 Qt를 초기화한다.
        """
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        alive, code, out = self._run_and_classify()
        assert alive, (
            f"앱이 {code}로 죽었다. 로그(비어 있을 수 있음):\n{out}\n"
            "— GUI 진입부 코드를 확인하라. import 성공 ≠ 기동 성공."
        )

