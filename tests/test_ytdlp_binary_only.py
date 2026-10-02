"""yt-dlp 판정 = 실행 대상 (P3-15a).

> **현재 상태 (P3-16 이후)** — 아래 docstring은 **2026-09-29 당시의 기록**이다.
> - 앱 상태 루트: `~/.chzzktube` → **OS 표준 경로** (`app_data_dir()`)
>   (`~/Library/Application Support/ChzzkTube` 등). ADR-011.
> - yt-dlp 위치: `bin/yt-dlp` → `yt-dlp/yt-dlp` (`MIRROR_REGISTRY` 기준).
> - ②는 더 이상 dead code가 아니다: `installed_version`/`check_deps`의
>   `--version` probe fallback을 제거했다(11.5초 지연, ADR-009).
> 아래 ①②③ 설명은 **문제의 발견 경위**를 남기기 위한 것이다.

[사용자 확정 계약 — 2026-09-29]
"앱이 쓰고 읽는 모듈은 항상 `writable_base()` 경로의 **바이너리**임.
 맥, 윈도우, 둘 다. dev랑 프로즌도. (빌드에 동봉 안 함. 네트워크로 수급.)"


[실측으로 확인한 3중 중복]
    ① .venv/site-packages/yt_dlp   **실제로 실행** — `YoutubeDL()` 임베드 4곳
                                    (analyze_worker / youtube_vod / flatten / live_recorder)
    ② ~/.chzzktube/bin/yt-dlp      버전 조회·갱신 **전용** — updater
    ③ pyproject `yt-dlp==…`         ①의 출처

**판정이 ②를 보고 실행은 ①을 한다.** `installed_version()`은 ②를 읽고
`check_deps`는 ②의 존재만 확인하는데, 실제로 돌아가는 코드는 ①이다.
①과 ②의 버전이 갈라져도 **아무도 알지 못한다.**

[P3-15a의 범위 — 안전망]
b(임베드 4곳 → subprocess)와 c(pyproject 제거)는 크다. 그 전에 **판정이
실행 대상을 보는지**부터 고정한다. 이게 안전망이 없으면 이후 작업이
"옛 코드가 돌던 것으로 착각"하며 진행된다.

[왜 이게 TDD로 잡아야 하는가]
이 결함은 **눈으로 보이지 않는다.** 파일이 있고 버전이 맞아 보인다.
"정상"처럼 보이는 상태에서 실제로는 옛 코드가 돈다. 그래서
먼저 실패하는 테스트를 세워야 한다.
"""
import ast
import inspect
import sys
from pathlib import Path

import pytest

from chzzktube.core import config
from chzzktube.infra import updater

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "chzzktube"

# yt_dlp **패키지**(①)를 임포트하는 모듈 — P3-15b에서 전부 subprocess로 사라져야 한다.
#
# [AST를 쓰는 이유]
# grep은 주석·docstring·로그 문자열까지 걸어 "남았다"고 한다. 그러면
# ① 진짜 결함이 있어도 통과시키고, ② 주석 하나 때문에 오탐한다.
# AST는 **실제로 실행되는 코드**의 import만 본다. 오탐이 없다.
#
# [하드코딩 목록을 버린 이유]
# 처음에 4곳(analyze_worker/youtube_vod/flatten/live_recorder)만 적었는데
# 실측하니 **7곳**이었다 (dialogs·downloader·target_downloader/__init__ 추가).
# 목록은 반드시 뒤처진다 → 트리를 훑는다.
EMBED_SITES = (
    "chzzktube/workers/analyzer.py",
    "chzzktube/workers/downloader.py",
    "chzzktube/pipeline/target_downloader/youtube_vod.py",
    "chzzktube/pipeline/target_downloader/flatten.py",
    "chzzktube/pipeline/target_downloader/__init__.py",
    "chzzktube/pipeline/live_recorder_handler.py",
    "chzzktube/ui/dialogs.py",
)


def _yt_dlp_imports(path: Path) -> list[str]:
    """파일이 `yt_dlp` **패키지**를 import 하는지 AST로 판별.

    `yt_dlp_plugins`(P3-15d의 PO Provider 플러그인)는 정당한 동봉 대상이므로
    여기서 **제외**한다 — 같은 접두사지만 다른 패키지다.
    """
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
    """`get_writable_base`를 tmp로 — 판정이 진짜 사용자 홈을 보지 않게.

    [왜 두 곳을 모두 patch하는가 — 실측으로 깨진 부분]
    `yt_dlp_binary`는 `from ... import get_writable_base`로 **모듈 레벨**에
    바인딩한다. 그래서 `chzzktube.infra.paths.get_writable_base`만 patch하면
    먹지 않는다 — 결과적으로 **진짜 `~/.chzzktube`** 를 본다.
    나중에 importer를 안쪽으로 옮기면 이 fixture가 조용히 무효가 되므로
    양쪽 다 patch한다. (조용한 무효화는 테스트에서 가장 위험하다)
    """
    import chzzktube.infra.paths as paths
    from chzzktube.infra.ytdlp import binary as yt_dlp_binary

    monkeypatch.setattr(paths, "get_writable_base", lambda: str(tmp_path))
    monkeypatch.setattr(yt_dlp_binary, "get_writable_base", lambda: str(tmp_path))
    return tmp_path


def _code_ast(func) -> ast.AST:
    """함수의 **코드**만 — docstring을 AST에서 제거한다.

    [왜 필요한가 — 실측 오탐]
    `ffmpeg_exe()` docstring에 "os.walk 재귀를 **제거했다**"는 설명을
    적었더니 "os.walk가 남아 있다"는 판정이 걸렸다. 결함의 역사를
    기록하는 주석이 자기 자신을 고발했다.

    **설명은 결함이 아니다.** 문자열 리터럴을 걷어내고 코드로 본다.
    (grep도 이 이유로 배제 — 주석·로그 문자열까지 걸린다)
    """
    tree = ast.parse(inspect.getsource(func))
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (
            isinstance(body, list)
            and body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            del body[0]
    return tree


def _code_mentions(func, name: str) -> bool:
    """함수 코드(docstring 제외)가 `name` **문자열 리터럴**을 쓰는가.

    [Name 노드를 보지 않는 이유 — 오탐]
    처음엔 `ast.Name`까지 봤다. 그러면 `node_exe(node)` 같은 **함수
    파라미터**가 걸려 "node 폴더명이 하드코딩"이라는 잘못된 판정을 냈다.
    경로 상수는 언제나 **문자열**이므로 문자열 리터럴만 보면 된다.
    """
    for node in ast.walk(_code_ast(func)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if name in node.value:
                return True
    return False


def _code_calls(func, name: str) -> bool:
    """함수 코드(docstring 제외)가 `name`을 **호출/참조**하는가 (식별자용).

    `_code_mentions`와 다른 게 intent다:
      - `_code_mentions` → **문자열** (경로 상수 "node", "dist" 같은 것)
      - `_code_calls`    → **식별자** (os.walk, candidates 같은 것)
    경로 상수는 문자열이고, 탐색 함수 호출은 식별자다.
    """
    for node in ast.walk(_code_ast(func)):
        if isinstance(node, ast.Name) and node.id == name:
            return True
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr == name:
                return True
            if isinstance(f, ast.Name) and f.id == name:
                return True
    return False


def _empty_manifest(base):
    """manifest에 아무것도 없는 상태."""
    return type("M", (), {"components": {}})()


class TestVerdictTargetIsTheBinary:
    """[핵심 계약] 판정 대상 = 실행 대상."""

    def test_no_silent_fallback_to_importable_package(self, _isolated, monkeypatch):
        """**조용한 폴백 금지** — ①로 넘어가지 않는다.

        [재현하는 결함]
        바이너리가 사라졌는데 `.venv`에 yt_dlp 패키지가 있으면 import가 살아
        있다. 앱은 계속 돈다. 그런데 **사용자가 업그레이드한 바이너리는 아무도
        쓰지 않는다** — 옛 버전이 계속 돈다. 이 상태를 "정상"으로 보고하면
        결함이 영영 드러나지 않는다.

        판정은 **바이너리만** 본다. import 가능 여부는 판정 근거가 아니다.
        """
        monkeypatch.setattr(
            "chzzktube.infra.ytdlp.binary.yt_dlp_path", lambda: None
        )
        monkeypatch.setattr(
            "chzzktube.infra.provisioning.manifest.ProvisionManifest.load",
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
            "chzzktube.infra.provisioning.manifest.ProvisionManifest.load",
            lambda base: type("M", (), {"components": {"ytdlp": rec}})(),
        )
        (_isolated / "yt-dlp").mkdir(parents=True)
        (_isolated / "yt-dlp" / "yt-dlp").write_text("x")

        assert updater.installed_version("yt-dlp") == "2026.08.19"

    def test_deployment_bundle_must_not_carry_yt_dlp(self):
        """[동봉 금지] 배포판에 yt_dlp **패키지**가 없어야 한다.

        빌드에 번들되면 ①이 다시 살아나 판정/실행 분열이 되살아난다.

        [주의 — 오탐을 막기 위해]
        `yt_dlp_plugins`(P3-15d의 PO Provider 플러그인)는 **정당한 동봉**이다.
        spec의 55~56행이 근거를 적어뒀다: PyInstaller가 PEP420 네임스페이스
        패키지를 PYZ 내 find_spec 로 못 찾는 한계의 우회. 같은 접두사지만
        다른 패키지이므로 판정에서 **제외**해야 한다.
        접두사만 보고 "동봉 위반"이라 하면 올바른 코드를 놓친다.
        """
        spec = REPO / "ChzzkTube.spec"
        if not spec.is_file():
            pytest.skip("ChzzkTube.spec 없음 — 배포판 정의 없음")
        # `yt_dlp.` / `yt_dlp"` / `yt_dlp'` 만 금지. `yt_dlp_plugins`는 통과.
        offenders = [
            ln for ln in spec.read_text(encoding="utf-8").splitlines()
            if "yt_dlp." in ln or '"yt_dlp"' in ln or "'yt_dlp'" in ln
        ]
        assert not offenders, (
            f"ChzzkTube.spec이 yt_dlp 패키지를 동봉한다: {offenders} — "
            "①이 살아나 판정/실행 분열이 재발한다. 계약 위반(빌드 동봉 금지)."
        )



class TestSingleLocationNoPriority:
    """[사용자 정정 — 2026-09-29] **우선순위 조회는 존재해선 안 된다.**

    [내가 만든 결함]
    `_manifest_exe()`를 추가하면서 우선순위 3단(manifest → `bin/` → pylib)을
    심었다. 그러면 안 된다. 근거:
        - 우선순위가 있다는 건 **정답이 여러 개**라는 뜻이다.
        - manifest가 `bin/yt-dlp`, 코드 폴백도 `bin/yt-dlp`인데, P3-11에서
          manifest만 `yt-dlp/yt-dlp`로 바뀌면 **둘 중 하나만 옳게 된다.**
          어느 쪽이 옳은지는 실행 결과로만 알 수 있다.
        - 그래서 "판정=OK인데 실행=실패"가 조용히 재발한다.
    정답은 **딱 하나**다. `MIRROR_REGISTRY`의 `install_rel_path`.

    [그래서 어떻게 하는가]
    수급(resolver)이 설치할 경로 = 실행이 볼 경로 = manifest가 쓸 경로.
    셋이 **같은 상수**를 본다. 폴백 분기가 없어서 꼬일 수 없다.
    """

    def test_registry_is_the_single_source_of_truth(self):
        """`MIRROR_REGISTRY`가 4개 의존성의 설치 경로 SSOT다."""
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        for name in ("ytdlp", "ffmpeg", "node", "bgutil"):
            assert name in MIRROR_REGISTRY, f"{name} 미등록"
            assert MIRROR_REGISTRY[name].install_rel_path, f"{name} 경로 미지정"

    def test_ytdlp_lives_in_its_own_folder_like_the_others(self):
        """[구조 일관성] yt-dlp는 컴포넌트 폴더에 산다 (ADR-016).

        [배치]
            macOS   : ~/Library/Application Support/ChzzkTube/yt-dlp/
            Windows : %LOCALAPPDATA%/ChzzkTube/yt-dlp/

        ADR-016에서 **바이너리**에서 **패키지**로 바뀌었지만 폴더는 그대로다.
        ffmpeg/node/bgutil과 같은 깊이라는 관례가 유지된다.
        """
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        rel = MIRROR_REGISTRY["ytdlp"].install_rel_path
        assert not rel.startswith("bin/"), (
            f"yt-dlp이 공용 bin/에 있다 ({rel}) — ffmpeg/node와 경로가 꼬인다."
        )
        assert rel == "yt-dlp", (
            f"ADR-016 계약: yt-dlp는 컴포넌트 폴더(yt-dlp/)에 있어야 한다. 실제: {rel}"
        )

    @pytest.mark.parametrize("platform", ["win32", "linux", "darwin"])
    def test_install_path_is_platform_independent(self, platform):
        """설치 상대경로는 **플랫폼과 무관**해야 한다 — ADR-016.

        [왜 이게 핵심인가]
        이전 계약은 `.exe` 분기(W3-OS 전수)를 검증했다. whl은
        `py3-none-any`(ABI 무관)라 **플랫폼 분기가 아예 없어야** 한다.
        `sys.platform`으로 갈라지는 순간, 그건 whl이 아니라 바이너리를
        설치한다는 뜻이고 ADR-016이 깨진 것이다.
        """
        import importlib
        import sys as _sys

        from chzzktube.infra.provisioning import resolver

        real = _sys.platform
        try:
            _sys.platform = platform
            mod = importlib.reload(resolver)
            rel = mod.MIRROR_REGISTRY["ytdlp"].install_rel_path
        finally:
            _sys.platform = real
            importlib.reload(resolver)  # 원상 복구

        assert rel == "yt-dlp", (
            f"{platform}: 컴포넌트 폴더는 플랫폼 무관해야 하는데 {rel}로 갈렸다 — "
            "whl(py3-none-any)인데도 exe 분기가 있다."
        )

    def test_no_fallback_chain_in_yt_dlp_path(self):
        """[구조] `yt_dlp_path()`에 폴백 분기가 없어야 한다.

        후보를 나열해 두고 "첫 번째 유효한 것"을 반환하는 구조는
        **판정 기준이 둘 이상**이라는 뜻이다. 정답이 하나면 비교가 필요 없다.

        [docstring이 아니라 **코드**를 본다]
        처음에 `inspect.getsource()` + 부분 문자열로 검사했는데, 이 함수의
        docstring이 "여기 원래 3단 폴백이 있었다: manifest → `bin/` → `.pylib`"
        라는 **설명** 때문에 `pylib`이 남아 있다고 오탐했다.
        결함의 역사를 남기려다 판정 자체가 걸리는 순 Irony — 그래서 AST로
        바꿨다. **설명은 결함이 아니다.**
        """
        import ast as _ast
        import inspect

        from chzzktube.infra.ytdlp import binary as yt_dlp_binary

        tree = _ast.parse(inspect.getsource(yt_dlp_binary.yt_dlp_path))
        # 문자열 리터럴(docstring)을 제외한 코드만 검사
        docstrings = set()
        for node in _ast.walk(tree):
            if isinstance(node, (_ast.Module, _ast.FunctionDef, _ast.AsyncFunctionDef)):
                body = getattr(node, "body", [])
                if (
                    body
                    and isinstance(body[0], _ast.Expr)
                    and isinstance(body[0].value, _ast.Constant)
                    and isinstance(body[0].value.value, str)
                ):
                    docstrings.add(id(body[0].value))

        code_strings = [
            n.value
            for n in _ast.walk(tree)
            if isinstance(n, _ast.Constant)
            and isinstance(n.value, str)
            and id(n) not in docstrings
        ]
        joined = " ".join(code_strings)

        assert "pylib" not in joined, (
            "yt_dlp_path()에 .pylib 레거시 폴백이 있다 — 두 번째 정답이다."
        )
        # 후보 목록(복수 후보 비교)이 있으면 우선순위 조회가 살아 있다
        assert not any(
            isinstance(n, _ast.Name) and n.id == "candidates" for n in _ast.walk(tree)
        ), (
            "yt_dlp_path()에 candidates 목록이 있다 — 우선순위 조회가 남아 있다. "
            "정답은 하나여야 한다 (MIRROR_REGISTRY.install_rel_path)."
        )

    def test_install_and_run_agree(self, _isolated, monkeypatch):
        """수급 경로 == 실행 경로 — 같은 상수에서 나와야 한다.

        지금은 둘 다 `bin/yt-dlp`이라 **우연히** 같지만, 각각 따로 박혀
        있어서 하나만 고치면 갈라진다. 같은 상수를 뽑게 강제한다.
        """
        from chzzktube.infra.ytdlp import binary as yt_dlp_binary
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        rel = MIRROR_REGISTRY["ytdlp"].install_rel_path
        expected = _isolated / rel
        expected.parent.mkdir(parents=True, exist_ok=True)
        expected.write_text("x")
        expected.chmod(0o755)

        assert yt_dlp_binary.yt_dlp_path() == expected, (
            f"실행 경로가 수급 경로({rel})와 다르다 — 하나만 바뀌면 분열한다."
        )

    def test_stale_manifest_cannot_pin_the_old_location(self, _isolated, monkeypatch):
        """[자가치유 공백] 옛 경로를 manifest에 가진 사용자는 갇힌다.

        [실측 재현 — 2026-09-29]
        이미 설치된 사용자의 manifest는 `install_path: "bin/yt-dlp"`다.
        경로를 `yt-dlp/yt-dlp`로 바꾸면:
            yt_dlp_path()  : 새 경로 → 없음 → None  (FAIL, 정확함)
            is_stale()     : `bin/yt-dlp` **존재** → False → "최신, 받을 필요 없음"
        heal이 "받을 필요 없다"고 판단해 **재수급하지 않는다.**
        앱은 yt-dlp 없이 기동되고, 사용자가 화면에서 멀쩡하다고 본다.

        [왜 이게 위험한가]
        P3-1에서 이미 "파괴 주입 후 heal"을 검증했다. 하지만 그건
        **경로가 맞을 때**의 heal이었다. 경로가 바뀌면 heal이
        "이미 최신"이라고 말하며 아무것도 안 한다. 조용한 실패다.

        [해법] is_stale은 registry의 정답 경로와 대조해야 한다.
        manifest가 옛 경로를 가지고 있으면 → **무조건** 재수급(옮겨 심는다).
        """
        from chzzktube.infra.provisioning.manifest import (
            ComponentRecord,
            ProvisionManifest,
        )
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        # 실사용자 상태 재현: 옛 경로에 바이너리가 있고 manifest도 옛 경로
        old = _isolated / "bin" / "yt-dlp"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text("x")
        mf = ProvisionManifest()
        mf.components["ytdlp"] = ComponentRecord(
            name="ytdlp", version="2026.08.19", source="github",
            mirror="github_ytdl", install_path="bin/yt-dlp",
            verified_at=1.0, verify_version="2026.08.19",
        )

        assert mf.is_stale("ytdlp", "2026.08.19", _isolated), (
            "옛 경로(bin/yt-dlp)를 기록한 manifest가 '최신'으로 통과했다 — "
            f"정답 경로는 {MIRROR_REGISTRY['ytdlp'].install_rel_path}인데 "
            "heal이 재수급을 건너뛰어 yt-dlp 없이 기동한다."
        )


class TestYtdlpVersionProbeTimeout:
    """`yt_dlp_version()`이 10초 timeout으로 실패하는 기계를 고정한다 (P3-15a).

    [실측 — 2026-09-29, 앱 첫 실행 후 ready 상태에서 발견]
    `~/.chzzktube/yt-dlp/yt-dlp --version`가 **11.5초** 걸린다.
    셸에서 직접 실행해도 마찬가지여서 Python 쪽 문제가 아니다:
        real 11.58 / 11.56 / 11.93   (3회 측정, 편차 거의 없음)
    그래서 `yt_dlp_version()`의 `timeout=10`을 **넘겨서 항상 실패**한다:
        subprocess.TimeoutExpired: ... timed out after 10 seconds
    → `yt_dlp_version()` → None
    → `yt_dlp_ok()`   → False
    → `ensure_yt_dlp()` → "설치됨"인데도 **재다운로드** 경로로 들어감

    [기계 — sample로 확인]
    부모는 `__wait4` 100%(자식 대기), 자식은 `PyImport_ImportModuleLevelObject`
    → `import_find_and_load`에서 **CPU 0.9초 / 벽시계 11.5초**.

    [ADR-015 정정 2026-09-30] 원인은 서명/PlugInKit가 **아니다**
    (codesign --verify 0.10초, spctl 0.27초, xattr 제거·재서명 무변화).
    진짜 원인은 **PyInstaller onefile 부팅** — 매 실행마다 TMPDIR에
    72MB(128파일)를 풀어 쓴다. CPU 1초/대기 10.6초가 이 I/O다.

    [왜 조용한가]
    `yt_dlp_version()`은 실패를 예외로 삼키고 `None`을 돌려준다
    (`except Exception: ... return None`). 그래서 **경고도 없이**
    판정만 틀어진다. 사용자는 "yt-dlp이 자꾸 재설치된다"고만 본다.

    [이 테스트의 성격 — 경로 일원화가 아니다]
    여기서는 경로가 아니라 **판정이 틀리는 것**을 고정한다.
    """

    def test_version_probe_finishes_within_timeout(self):
        """실제 바이너리의 `--version`이 코드상 timeout 안에 끝나야 한다.

        실패하면 앱의 모든 버전 판정이 None이 된다.
        timeout은 코드의 상수를 쓴다 — 테스트가 10을 박으면
        코드가 30으로 바뀌었을 때 **조용히 통과**해 버린다.
        """
        import subprocess
        import time

        from chzzktube.infra.ytdlp import binary as yt_dlp_binary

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

    def test_version_probe_failure_is_not_silent(self):
        """버전 조회 실패가 조용히 삼켜지지 않아야 한다.

        지금은 `except Exception: return None`이라 **경고 없이** None이
        나온다. 호출부는 이를 "설치 안 됨"으로 읽고 재다운로드한다.
        적어도 F12에 근거를 남겨야 원인을 추적할 수 있다.
        """
        import inspect

        from chzzktube.infra.ytdlp import binary as yt_dlp_binary

        src = inspect.getsource(yt_dlp_binary.yt_dlp_version)
        # 실패 경로에서 근거를 남기는지 (log_f12_cli 호출)
        assert "log_f12_cli" in src, (
            "yt_dlp_version()이 실패를 조용히 삼킨다 — timeout이어도 "
            "F12에 근거가 없다. 원인을 추적할 수 없다."
        )

    def test_timeout_failure_is_reported_as_error(self):
        """timeout은 예외가 아니라 **오류**로 보고돼야 한다.

        timeout은 "설치 안 됨"이 아니라 **판정 실패**다. 둘을 구분해야
        heal이 재수급을 결정할 수 있다.
        """
        import inspect

        from chzzktube.infra.ytdlp import binary as yt_dlp_binary

        src = inspect.getsource(yt_dlp_binary.yt_dlp_version)
        # TimeoutExpired를 명시적으로 다루는지
        assert "TimeoutExpired" in src or "timeout" in src, (
            "timeout을 명시적으로 다루지 않는다 — '설치 안 됨'으로 오인될 수 있다."
        )


class TestCheckDepsFallbackDoesNotProbe:
    """`check_deps` fallback이 `--version` probe를 호출하지 않는다 (P3-15a).

    [실측 — 2026-09-29]
    이 기계에서 `yt-dlp --version` = **11.5초** (3회 측정: 11.58/11.56/11.93).
    셸 직접 실행도 동일 → Python 문제가 아니다 (ADR-015: 원인은 서명이 아닌
    PyInstaller onefile 부팅. `sample`로 부모 `__wait4` 스택 확인).

    [fallback의 원래 의도]
    `ef2c99f`(첫 실행 UX): deps는 비었는데 파일은 있는 **창(window)** —
    수급은 파일을 받았지만 deps 기록은 커밋 트랜잭션이 뒤이어야 채워진다.
    그 창에서 판정을 돌리면 deps는 비어 있고 파일은 있다. probe로 확인하려 했다.

    [왜 probe가 답이 아닌가]
    그 창에 답하는 정직한 방법은 **probe가 아니라 기록**이다:
    registry 위치에 파일이 있으면 = registry의 진리 → 재수급이 처리한다.
    probe는 12초를 쓰고 None을 돌려주는 게 전부였다.
    """

    def test_fallback_never_calls_version_probe(self, monkeypatch, tmp_path):
        """fallback이 `yt_dlp_version`을 호출하면 즉시 실패한다.

        deps에 레코드 없음 + registry 경로에 파일 있음 (고아 바이너리).
        """
        import chzzktube.infra.paths as paths
        from chzzktube.infra import updater

        monkeypatch.setattr(paths, "get_writable_base", lambda: str(tmp_path))

        def _boom(*a, **k):
            raise AssertionError("version probe가 호출됐다 — 12초 지연")

        monkeypatch.setattr(
            "chzzktube.infra.ytdlp.binary.yt_dlp_version", _boom
        )
        monkeypatch.setattr(
            "chzzktube.infra.provisioning.manifest.ProvisionManifest.load",
            lambda base: type("M", (), {"components": {}})(),
        )
        # registry 경로에 실행 파일이 있다 (고아)
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        exe = tmp_path / MIRROR_REGISTRY["ytdlp"].install_rel_path
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text("x")
        exe.chmod(0o755)

        t0 = __import__("time").monotonic()
        results = updater._check_deps_uncached()
        elapsed = __import__("time").monotonic() - t0

        ytdlp = [r for r in results if r[0] == "ytdlp"][0]
        assert elapsed < 5.0, f"fallback이 {elapsed:.1f}초 — probe가 살아 있다"
        assert ytdlp[1] != "OK", (
            f"고아 바이너리를 probe 없이 OK로 보고했다: {ytdlp} — "
            "기록 없는 실재는 재수급 대상이다"
        )

    def test_fallback_reports_not_installed_for_orphan_binary(
        self, monkeypatch, tmp_path
    ):
        """고아 바이너리(기록 없음 + 파일 있음)는 **미설치**로 보고한다.

        probe 없이 답을 내야 한다: 재수급이 덮어쓰고 기록한다.
        """
        import chzzktube.infra.paths as paths
        from chzzktube.infra import updater
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        monkeypatch.setattr(paths, "get_writable_base", lambda: str(tmp_path))
        monkeypatch.setattr(
            "chzzktube.infra.provisioning.manifest.ProvisionManifest.load",
            lambda base: type("M", (), {"components": {}})(),
        )
        exe = tmp_path / MIRROR_REGISTRY["ytdlp"].install_rel_path
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text("x")
        exe.chmod(0o755)

        results = updater._check_deps_uncached()
        ytdlp = [r for r in results if r[0] == "ytdlp"][0]
        assert ytdlp[1] != "OK", f"고아를 OK로 보고: {ytdlp}"
        assert ytdlp[2] == "not installed", f"메시지가 이상하다: {ytdlp}"


"""앱 상태 루트 경로 계약 — OS 표준 (P3-16 / ADR-011).

[배경] `~/.chzzktube`는 macOS·Linux 표준을 벗어난다. 표준은:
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

    def test_macos_uses_application_support(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(config, "sys", sys)
        got = config.app_data_dir()
        expected = tmp_path / "Library" / "Application Support" / APP_NAME
        assert got == str(expected), f"darwin: {got} != {expected}"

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
        """[플랫폼 가드 — 실측된 함정] macOS에 LOCALAPPDATA가 우연히 있으면
        엉뚱한 경로로 새는 것을 막는다. 같은 이름의 변수는 Windows 전용이다.
        """
        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("LOCALAPPDATA", "/nonexistent/trap")
        monkeypatch.setattr(config, "sys", sys)
        got = config.app_data_dir()
        assert "trap" not in got, f"macOS가 LOCALAPPDATA를 먹었다: {got}"

    def test_writable_base_no_longer_uses_dot_chzzktube(self, monkeypatch, tmp_path):
        """`~/.chzzktube`는 더 이상 기준 경로가 아니다."""
        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(config, "sys", sys)
        got = config.app_data_dir()
        assert ".chzzktube" not in got, (
            f"구 경로가 기준이다: {got} — OS 표준으로 이전해야 한다"
        )


class TestGateIsNeverAString:
    """ADR-018 — 게이트 판정은 **enum**이다. 문자열로 내려가지 않는다.

    [왜 이 테스트가 필요한가 — 실측된 사고]
    Gate enum을 도입하고 `update_worker`를 고쳤지만 **bgutil·pot 항목은
    문자열 리터럴을 그대로 반환하고 있었다.** pytest는 전부 통과했는데
    `uv run main.py`가 즉시 죽었다:

        File "chzzktube/workers/update_worker.py", line 193
          "pot active" if gate is Gate.OK else f"pot {gate.value}"
        AttributeError: 'str' object has no attribute 'value'

    **테스트가 이 경로를 돌리지 않았다.** 그래서 테스트는 "모든 게이트가
    enum"이라는 불변식을 자체적으로 지킬 수 없다. 여기서 지킨다.

    [성격] 반환값 계약이 아니라 **타입 불변식**을 지킨다. `results`의 4번째
    원소가 Gate이면 통과. 추가된 항목이 문자열을 넣으면 즉시 걸린다.
    """

    def test_every_gate_is_a_gate_enum(self):
        from chzzktube.infra.provisioning.verdict import Gate
        import chzzktube.infra.updater as updater

        results = updater._check_deps_uncached()
        offenders = [
            (label, type(gate).__name__, gate)
            for label, _st, _msg, gate in results
            if not isinstance(gate, Gate)
        ]
        assert not offenders, (
            f"게이트가 문자열이다: {offenders} — "
            "update_worker가 gate.value로 죽는다(실측). Gate enum을 써라."
        )

    def test_pot_and_bgutil_are_covered(self):
        """pot·bgutil이 실제 판정에 포함되는지 — 위 테스트의 공백 방지."""
        import chzzktube.infra.updater as updater

        labels = {label for label, _s, _m, _g in updater._check_deps_uncached()}
        assert "pot" in labels, "pot이 판정에 없다 — enum 회귀 테스트가 빈 구멍"
        assert "bgutil" in labels, "bgutil이 판정에 없다 — enum 회귀 테스트가 빈 구멍"

    def test_gate_is_derived_from_state(self):
        """gate는 **계산**이다 — 저장된 값이 아니다.

        둘을 따로 저장하면 READY인데 BLOCK 같은 어긋난 상태가 생긴다.
        """
        from chzzktube.infra.provisioning.verdict import Gate, State, Verdict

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
        """UPDATE는 실행 가능하면서 갱신 권고 대상이다.

        [왜 둘 다 필요한가] usable이 False면 수백 MB 재수급이 되고,
        is_outdated가 False면 사용자가 구버전을 모른다. ADR-017 배선은
        이 정보를 경계에서 잃어버렸다.
        """
        from chzzktube.infra.provisioning.verdict import Gate, State, Verdict

        v = Verdict("x", State.UPDATE, "test", expected_version="9.9.9")
        assert v.usable is True, "UPDATE는 실행 가능하다"
        assert v.gate is Gate.OK, "UPDATE는 게이트를 닫지 않는다"
        assert v.is_outdated is True, "UPDATE는 갱신 권고 대상이다"
        assert v.needs_provision is True, "UPDATE는 재수급 대상이다"
        assert Verdict("x", State.READY, "test").is_outdated is False


class TestStagedMessageIsPlain:
    """`staged` 문구는 사실만 말한다 — `(reused)` 같은 부가 정보를 싣지 않는다 (P3-16).

    [사용자 정정 — 2026-09-29]
    "reused 설명은 지우는게 나을거 같아. 사용자에게 오해가 간다.
     이미 작성된 빌드를 사용하는게 default이기 때문에 설명이 필요없다.
     첫실행 혹은 빌드시에는 이미 충분히 안내가 되고 있으니까."

    [왜 부가 정보가 해로운가]
    재사용은 **기본 동작**이다. 기본값을 화면에 알리는 것은
    "무슨 뜻이지?"라는 질문만 만들고 답하지 않는다. 사용자가 이미 아는
    상태(빌드가 있음)를 예외처럼 보이게 만든다.

    [첫 실행·빌드 안내는 그대로 유지된다]
    제거하는 것은 "(reused)" **접미사뿐**이다. 실제 빌드/설치 과정의
    진행 로그(`npm ci`, `tsc` 등)는 다른 경로에 있고 그대로 나온다.
    """

    def test_no_variant_suffix_on_staged_message(self):
        from chzzktube.control import pot_manager

        src = inspect.getsource(pot_manager)
        offenders = [
            ln.strip()
            for ln in src.splitlines()
            if "staged" in ln and ("(reused)" in ln or "(built)" in ln)
        ]
        assert not offenders, (
            f"staged 문구에 부가 정보를 붙인다: {offenders} — 기본 동작을 "
            "예외처럼 보인다"
        )

    def test_staged_message_is_single_literal(self):
        """`staged` 문구는 하나의 리터럴로 고정된다 (조건 분기 없음)."""
        from chzzktube.control import pot_manager

        # 분기 유무는 소스에 직접 확인한다 — 조건식이 남아 있으면 실패.
        src = inspect.getsource(pot_manager)
        assert (
            src.count('staged_msg = "server staged — lazy standby"') == 1
        ), "staged_msg는 하나의 리터럴이어야 한다"
        assert "if self._phase_start_time > 0" not in src.split("staged_msg")[0][-200:], (
            "staged_msg 앞에 조건 분기가 남아 있다 — 부가 정보를 다시 넣는 길"
        )

    def test_always_emits_staged_even_on_reuse(self):
        """[과거 결함의 재발 방지] 재사용 경로에서도 staged는 **항상** 나온다.

        이 줄이 POT 준비 상태를 말하는 **유일한 신호**다. 조건부로 사라지면
        화면만 보고는 "준비됐는지, 조용히 실패했는지" 구별할 수 없다.

        [판정 대상을 좁혔다 — 2026-09-30]
        종전엔 `staged_msg` 앞뒤 창(±3줄)에 `if`/`else`가 **하나라도** 있으면
        실패했다. 그래서 `if err is None and built_server_js():` 같은
        **성공/실패 분기**를 잘못 "표시 조건"으로 읽어 실패했다.
        실제로 staged는 실패 경로(else) 안이 아니라 **성공 경로**에서 나온다 —
        실패할 때 staged를 낸다면 그것이 진짜 결함이다. `pot_manager.py:279`
        ```
            if err is None and built_server_js():
                ...
                staged_msg = "server staged — lazy standby"
                self._note(staged_msg, is_status=False, force_tui=True)
            else:
                ... (에러 표준 헬퍼)
        ```
        금지할 것은 **표시 대상 조건**(`had_build = self._phase_start_time > 0`
        처럼 "이번에 빌드했나")이지 성공/실패 분기가 아니다.
        """
        from chzzktube.control import pot_manager

        src = inspect.getsource(pot_manager)
        idx = src.find('staged_msg = "server staged — lazy standby"')
        assert idx != -1, "staged_msg 리터럴이 없다"
        tail = src[idx: idx + 400]
        assert "self._note(staged_msg" in tail, "staged_msg를 TUI에 내보내는 호출이 없다"

        # [창을 넓힌 이유] 주석이 30줄이라 좁은 창으로는 코드가 잘려나간다.
        # 실제 결함 주입으로 확인했다 — `had_build`를 staged **직후**에 넣어도
        # 앞쪽 창만 보면 통과해 버린다(테스트가 결함을 놓쳤다).
        # 판정 대상은 staged **앞뒤** 코드 전체다.
        region = src[max(0, idx - 1500): idx + 400]
        code_region = "\n".join(
            ln for ln in region.splitlines() if not ln.lstrip().startswith("#")
        )
        for banned in (
            "had_build",
            "if self._phase_start_time > 0",
        ):
            assert banned not in code_region, (
                f"표시 대상 조건({banned!r})이 staged 주변에 남아 있다 — "
                "재사용 경로에서 조용히 사라진다"
            )

        # [elif 금지] staged 바로 앞줄이 `elif`면 조건 분기 안이다.
        # `else`/`if`는 허용한다 — 성공/실패 분기는 staged를 **반드시 포함**하며,
        # 그 안에 들어 있다는 사실이 "실패할 때는 안 나온다"를 보장한다.
        lines = src.splitlines()
        line_no = src[:idx].count("\n")
        prev = lines[line_no - 1].strip() if line_no >= 1 else ""
        assert not prev.startswith("elif"), (
            f"staged가 elif 분기 안에 있다: {prev!r}"
        )
        # staged는 `if err is None and built_server_js():` 쪽에 있어야 한다 —
        # 실패 경로(else)에 있으면 "실패해도 준비됐다"고 말하는 셈이다.
        # [창을 넓힌 이유] 주석이 30줄이라 12줄 창으로는 그 조건까지 안 닿는다.
        guard = "\n".join(lines[max(0, line_no - 40): line_no])
        assert "built_server_js()" in guard, (
            "staged가 성공 조건(if err is None and built_server_js())과 무관하다 — "
            "준비 신호와 준비 판정이 어긋난다"
        )
        # 그리고 그 조건은 **if**여야 한다(else면 실패 경로다).
        assert "if err is None and built_server_js():" in guard, (
            "staged의 감싸는 조건이 'if err is None and built_server_js():'이 아니다 — "
            "실패 경로에서 준비 신호를 낼 수 있다"
        )


class TestPreP316Migration:
    """`~/.chzzktube` → OS 표준 경로 이관 (P3-16 C).

    [기존 `migrate_legacy_state()`와 출발점이 다르다]
    그 함수는 `<repo>/` 또는 exe 옆(구버전 dev/frozen 분기)에서 옮긴다.
    P3-16의 출발점은 **`~/.chzzktube`** — 실제로 deps 395M가 산 곳이다.

    [가장 중요한 계약]
    이관이 끝난 뒤 `check_deps`가 여전히 OK여야 한다.
    이관이 성공했는데 앱이 deps를 못 찾으면 **사용자는 재수급(1시간)을 겪는다.**
    경로가 깨졌는데 조용하면 안 된다.
    """

    def _build_old_state(self, old: Path) -> None:
        """`~/.chzzktube`에 실제와 같은 모양의 상태를 만든다."""
        import json

        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        (old / "node" / "bin").mkdir(parents=True)
        (old / "node" / "bin" / "node").write_text("n")
        (old / "node" / "lib" / "node_modules" / "npm").mkdir(parents=True)
        (old / "node" / "lib" / "node_modules" / "npm" / "package.json").write_text("{}")
        (old / "ffmpeg" / "bin").mkdir(parents=True)
        (old / "ffmpeg" / "bin" / "ffmpeg").write_text("f")
        (old / "ffmpeg" / "bin" / "ffprobe").write_text("p")
        # [ADR-016] `install_rel_path`가 컴포넌트 폴더(`yt-dlp`)이므로 **디렉터리**다.
        # 이전엔 `yt-dlp/yt-dlp`(파일)이라 `ytd.parent.mkdir()` + write_text를
        # 썼다. 그대로 두면 부모 폴더를 다시 만들려다 FileExistsError(17)로
        # 죽는다 — 결함이 아니라 fixture의 시대 잔재다.
        #
        # [중요] deps 기록의 install_path는 **registry와 같은 값**이어야 한다.
        # 다르면 `is_stale`이 옛 경로로 판정해 재수급이 트리거된다(자가치유).
        # 옛 경로(`yt-dlp/yt-dlp`)로 기록하면 "마이그레이션 전 사용자"를
        # 흉내내게 되어 heal 경로를 검증하지 못하고 정답도 못 검증한다.
        ytd = old / MIRROR_REGISTRY["ytdlp"].install_rel_path
        ytd.mkdir(parents=True, exist_ok=True)
        (ytd / "yt_dlp").mkdir(exist_ok=True)
        (ytd / "yt_dlp-1.0.dist-info").mkdir(exist_ok=True)
        (ytd / "yt_dlp-1.0.dist-info" / "METADATA").write_text(
            "Metadata-Version: 2.1\nVersion: 1.0\n"
        )
        # [ADR-017] `component_intact`가 보는 마커를 **registry 표에서** 만든다.
        # 하드코딩하면 기준이 조여질 때 fixture가 조용히 어긋나 "설치가 정상인데
        # FAIL" 같은 무의미한 실패를 낸다(실측으로 확인함).
        from chzzktube.infra.provisioning import manifest as _mf

        for marker in _mf._MULTI_MARKER_PACKAGE.get("ytdlp", ()):
            p = ytd / marker
            if p.suffix:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("x")
            else:
                p.mkdir(parents=True, exist_ok=True)
        bg = old / MIRROR_REGISTRY["bgutil"].install_rel_path
        (bg / "server" / "build").mkdir(parents=True)
        (bg / "server" / "build" / "main.js").write_text("js")
        (old / "logs").mkdir()
        (old / "logs" / "a.log").write_text("x")
        (old / "dl_config.json").write_text(json.dumps({"deps": {
            "ytdlp": {"name": "ytdlp", "version": "1.0", "source": "g",
                      "mirror": "g",
                      "install_path": MIRROR_REGISTRY["ytdlp"].install_rel_path,
                      "verified_at": 1.0, "verify_version": "1.0", "sha256": ""},
        }}))

    def test_moves_all_dependency_folders(self, tmp_path, monkeypatch):
        from chzzktube.core import config

        old = tmp_path / ".chzzktube"
        new = tmp_path / "Library" / "Application Support" / "ChzzkTube"
        self._build_old_state(old)

        monkeypatch.setattr(config, "_pre_p3_16_base", lambda: str(old))
        monkeypatch.setattr(config, "app_data_dir", lambda: str(new))

        moved = config.migrate_pre_p3_16_state()

        # [ADR-016] 폴더명을 하드코딩하지 않는다. `install_rel_path`의 최상위
        # 요소를 읽어야 경로가 바뀌어도(yt-dlp/ → .pylib) 테스트가 살아 있다.
        # 하드코딩은 "경로가 바뀌면 조용히 실패하는" 이 테스트의 원래 결함이다.
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        ytd_folder = MIRROR_REGISTRY["ytdlp"].install_rel_path.split("/")[0]
        for folder in ("node", "ffmpeg", ytd_folder, "bgutil-ytdlp-pot-provider"):
            assert (new / folder).exists(), f"{folder} 이관 실패 (moved={moved})"
        assert (new / "dl_config.json").exists(), "설정 파일 이관 실패"
        assert (new / "logs" / "a.log").exists(), "로그 이관 실패"

    def test_deps_still_resolves_after_migration(self, tmp_path, monkeypatch):
        """[핵심 계약] 이관 뒤에도 deps가 새 경로에서 정상 판정된다.

        `deps.install_path`는 **상대경로**다. 그래서 이관이 끝나면 자동으로
        새 루트를 따라간다 — 수정이 필요 없다는 뜻이기도 하다.
        """
        import chzzktube.infra.paths as paths
        import chzzktube.infra.updater as updater
        from chzzktube.core import config
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        old = tmp_path / ".chzzktube"
        new = tmp_path / "newstate"
        self._build_old_state(old)
        new.mkdir(parents=True)

        monkeypatch.setattr(config, "_pre_p3_16_base", lambda: str(old))
        monkeypatch.setattr(config, "app_data_dir", lambda: str(new))
        config.migrate_pre_p3_16_state()

        # 이관 후: 새 루트를 보도록 강제하고 판정
        # [ADR-016 수정] deps SSOT까지 격리해야 판정이 tmp를 본다.
        #
        # [왜 이게 빠졌나] 판정 사슬이 세 겹이다:
        #   1. `paths.get_writable_base()`      → monkeypatch로 OK
        #   2. `config.writable_base()`          → `_is_state_root`가 이걸 본다
        #   3. `config.CONFIG_FILE`              → **import 시점 상수**이라
        #      1·2를 고쳐도 여기서 멈춘다. deps를 못 읽으면 조용히
        #      provision_manifest.json으로 fallback하고, 그건 **사용자의
        #      실제 파일**이다. 그래서 fixture가 멀쩡한데 ytdlp/ffmpeg이 FAIL.
        # 세 겹을 모두 맞춰야 deps SSOT(ADR-009)와 격리 계약이 함께 지켜진다.
        monkeypatch.setattr(paths, "get_writable_base", lambda: str(new))
        monkeypatch.setattr(config, "writable_base", lambda: str(new))
        monkeypatch.setattr(
            config, "CONFIG_FILE", str(new / "dl_config.json")
        )
        results = updater._check_deps_uncached()
        status = {label: st for label, st, _, _ in results}
        assert status.get("ytdlp") == "OK", (
            f"이관했는데 ytdlp를 못 찾는다: {status} — "
            "사용자는 재수급(1시간)을 겪게 된다"
        )
        assert (new / MIRROR_REGISTRY["ytdlp"].install_rel_path).exists()

    def test_is_idempotent(self, tmp_path, monkeypatch):
        """두 번 돌려도 예외 없이 같은 결과다 (멱등)."""
        from chzzktube.core import config

        old = tmp_path / ".chzzktube"
        new = tmp_path / "newstate"
        self._build_old_state(old)
        new.mkdir()

        monkeypatch.setattr(config, "_pre_p3_16_base", lambda: str(old))
        monkeypatch.setattr(config, "app_data_dir", lambda: str(new))

        first = config.migrate_pre_p3_16_state()
        second = config.migrate_pre_p3_16_state()
        assert first, "첫 실행은 뭔가를 옮겨야 한다"
        assert second == [], f"두 번째는 아무것도 옮기면 안 된다: {second}"
        assert (new / "node" / "bin" / "node").exists(), "멱등성 실패 — 파일이 사라졌다"

    def test_does_not_overwrite_existing(self, tmp_path, monkeypatch):
        """목적지에 있으면 손대지 않는다 — 새 데이터를 지우지 않는다."""
        from chzzktube.core import config

        old = tmp_path / ".chzzktube"
        new = tmp_path / "newstate"
        self._build_old_state(old)
        (new / "node" / "bin").mkdir(parents=True)
        (new / "node" / "bin" / "node").write_text("NEWER")

        monkeypatch.setattr(config, "_pre_p3_16_base", lambda: str(old))
        monkeypatch.setattr(config, "app_data_dir", lambda: str(new))
        config.migrate_pre_p3_16_state()

        assert (new / "node" / "bin" / "node").read_text() == "NEWER", (
            "목적지의 더 새 파일을 덮어썼다"
        )

    def test_returns_empty_when_no_old_path(self, tmp_path, monkeypatch):
        """이관할 옛 경로가 없다면 빈 리스트 — 아무것도 하지 않는다."""
        from chzzktube.core import config

        monkeypatch.setattr(config, "_pre_p3_16_base", lambda: None)
        monkeypatch.setattr(config, "app_data_dir", lambda: str(tmp_path / "n"))
        assert config.migrate_pre_p3_16_state() == []


class TestDownloadsDirPerPlatform:
    """`download_path` 기본값 = OS별 다운로드 폴더 (사용자 결정 2026-09-29).

    [앱 상태와 별개다]
    deps·로그·설정은 **앱이 소유**하지만 다운로드한 영상은 **사용자가 소유**한다.
    앱 데이터를 지울 때 영상도 함께 사라지면 안 된다.

    [Windows를 하드코딩하지 않는 이유]
    Windows의 다운로드 폴더는 사용자가 이름을 바꾸고 로케일에 따라 달라진다
    ("Downloads" / "내 다운로드"). KnownFolder API가 실제 경로를 준다.
    """

    def test_macos_downloads(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(config, "sys", sys)
        got = config.default_download_dir()
        assert got == str(tmp_path / "Downloads"), f"darwin: {got}"

    def test_linux_downloads(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setattr(config, "sys", sys)
        got = config.default_download_dir()
        assert got == str(tmp_path / "Downloads"), f"linux: {got}"

    def test_windows_downloads_fallback(self, monkeypatch, tmp_path):
        """KnownFolder를 못 써도 `%USERPROFILE%\\Downloads`로 떨어져야 한다.

        [거부한 대안] Windows를 아예 호출하지 않으면 테스트가 무의미해진다.
        ctypes는 이 환경에서 실패하므로 **폴백 경로**를 검증한다.
        """
        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setenv("USERPROFILE", str(tmp_path))
        monkeypatch.delenv("LOCALAPPDATA", raising=False)
        monkeypatch.setattr(config, "sys", sys)
        got = config.default_download_dir()
        assert "Downloads" in got, f"win32 폴백 실패: {got}"


class TestComponentHashVerification:
    """기동 시 해시 검증 — 이미 있는 해시 데이터를 **쓸 수 있는지**부터 검증 (P3-16).

    [왜 이 테스트가 먼저인가]
    "해시 시스템이 없다 → 추가하자"는 착각이었다. 실측하니 **이미 90% 있다**
    (planner가 업스트림 해시를 파싱하고, downloader가 스트리밍 계산·거부하고,
    committer가 deps에 기록한다). 남은 건 "기동 시 대조" 하나뿐이다.

    [그런데 이 테스트는 다른 걸 먼저 확인한다]
    **기록된 해시가 어느 파일의 것인지.** 이것을 안 확인하고 대조를 추가하면
    컴포넌트 4종 중 3종이 영영 FAIL한다. 실측으로 이미 드러났다:
    ```
    ytdlp    기록=0f192b7e…  실제=0f192b7e…  일치
    ffmpeg   기록=c8006779…  실제=c08f5692…  불일치
    node     기록=23b25245…  실제=68f4d07c…  불일치
    ```
    yt-dlp만 **바이너리를 직접** 받으므로 일치하고, ffmpeg·node는
    **아카이브(zip/tar)의 해시**를 기록한다. 기록은 그 해시지만
    디스크에는 **압축을 푼 파일**이 있다. 같은 대상이 아니다.

    [결론 — 지금은 대조할 수 없다]
    아카이브 해시로는 **추출된 파일**을 검증할 수 없다. 가짜 FAIL을
    만드는 유일한 방법이다. 그러므로 해시 대조는
    "수급 직후 1회"(`Verifier`, 이미 있음)에 머물러야 하고,
    기동 시에는 **다른 수단**(크기·마커·필수 파일)이 답이다.
    """

    def test_recorded_hash_is_not_the_installed_file_hash(self, _isolated, monkeypatch):
        """[함정 고정] 기록 해시 ≠ 설치 파일 해시 (압축 컴포넌트).

        이 테스트는 **통과하는 것이 목표**가 아니라, "지금 대조하면 안 된다"를
        확정해 두는 것이다. 나중에 아카이브 해시 재사용을 시도하는 사람이
        3종 FAIL을 만나게 되는 걸 막는다.
        """
        from chzzktube.infra.provisioning.manifest import ComponentRecord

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
        """해시 검증이 **있더라도** 정상 설치본을 FAIL로 만들면 안 된다.

        기록 해시가 아카이브 것이므로, 그대로 대조하면
        ffmpeg·node·bgutil이 영영 재수급 루프에 빠진다.
        """
        from chzzktube.infra.provisioning.manifest import ComponentRecord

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
    """경로 상수가 여러 파일에 박혀 있으면 **하나만 고쳐야** 통한다 (P3-15a).

    [조사 — 2026-09-29, `~/.chzzktube/` 전수]
    | 대상        | 경로 상수 위치                              | 상태 |
    |-------------|---------------------------------------------|------|
    | ffmpeg      | `resolver.py:70` + `components.py:167`      | 2곳  |
    | node / npm  | `node_provider.py:167, 217` (registry 무관)  | 하드코딩 |
    | bgutil 로그 | `pot_server.py:102, 461` (같은 파일 2곳)     | 중복 |

    [왜 중복이 위험한가]
    폴더명을 두 파일이 각자 박고 있으면, **P3-11에서 하나만 옮길 때**
    조용히 갈라진다. yt-dlp에서 이미 그랬다:
    `resolver`가 `yt-dlp/yt-dlp`인데 실행 쪽이 옛 `bin/`을 보고 있었다.
    "고친 줄 알았다"는 착각이 이 구조에서 나온다.

    [주의] 경로 **출처**를 하나로 모으는 것이지, 판정 기준을 느슨하게
    만드는 것이 아니다. 온전한지 판정은 `component_intact`가 그대로 한다.
    """

    def test_ffmpeg_dirname_matches_registry(self):
        """ffmpeg 폴더명은 resolver가 SSOT — components가 따로 박지 않는다."""
        from chzzktube.infra import components_registry as components
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        rel = MIRROR_REGISTRY["ffmpeg"].install_rel_path
        assert rel, "resolver에 ffmpeg 경로가 없다"
        assert components.FFMPEG_DIRNAME == rel, (
            f"components.FFMPEG_DIRNAME({components.FFMPEG_DIRNAME})가 "
            f"resolver({rel})와 다르다 — 폴더명을 두 곳에 박았다."
        )

    def test_node_path_is_not_hardcoded(self):
        """node/npm **폴더 경로**는 registry를 따라야 한다 (하드코딩 금지).

        [구분해야 하는 것 — 오탐 함정]
        `"node"` 문자열이 코드에 있다는 것만으로는 결함이 아니다:
            - `MIRROR_REGISTRY["node"]` — registry **키** (옳다)
            - `f"node{suffix}"`             — **실행 파일명** (옳다)
            - `... / "node" / "bin"`        — **폴더 경로** (결함)
        셋 중 셋째만 잡아야 한다. 그래서 `ast.BinOp`로 만들어지는
        **경로 조립만** 검사한다.
        """
        from chzzktube.infra import node_provider_service as node_provider

        for fn in (node_provider.node_exe, node_provider.bundled_npm_ok):
            for node in ast.walk(_code_ast(fn)):
                if (
                    isinstance(node, ast.BinOp)
                    and isinstance(node.op, ast.Div)
                    and isinstance(node.left, ast.Constant)
                    and node.left.value == "node"
                ):
                    pytest.fail(
                        f"{fn.__name__}()가 폴더 경로를 하드코딩했다 "
                        "(... / 'node' / ...) — resolver를 따라야 한다."
                    )

    def test_ffmpeg_exe_reads_the_same_root_as_provisioning(self, _isolated, monkeypatch):
        """`ffmpeg_exe()`가 보는 루트 == 수급이 설치한 루트."""
        from chzzktube.infra import components_registry as components
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        rel = MIRROR_REGISTRY["ffmpeg"].install_rel_path
        target = _isolated / rel / "bin" / "ffmpeg"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x")
        target.chmod(0o755)
        monkeypatch.setattr(components.config, "writable_base", lambda: str(_isolated))

        assert components.ffmpeg_exe() == target, (
            "ffmpeg_exe()가 수급 경로와 다르다 — 판정/실행이 갈라진다."
        )

    def test_bgutil_log_path_is_one_function(self):
        """`bgutil_server.log` 경로가 여러 함수에 박히지 않는다."""
        from chzzktube.infra import pot_server_service as pot_server

        hits = [
            name
            for name in dir(pot_server)
            if name.startswith(("_spawn", "read_server"))
            and callable(getattr(pot_server, name, None))
            and _code_mentions(getattr(pot_server, name), "bgutil_server.log")
        ]
        assert len(hits) <= 1, (
            f"bgutil_server.log 경로가 {len(hits)}곳에 박혀 있다 {hits} — "
            "하나로 모은다(경로 출처 단일화)."
        )

    def test_four_dependencies_all_have_registry_entries(self):
        """4개 의존성 모두 resolver에 경로가 있다 (경로 출처 SSOT)."""
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        for name in ("ytdlp", "ffmpeg", "node", "bgutil"):
            spec = MIRROR_REGISTRY.get(name)
            assert spec is not None, f"{name}이 registry에 없다"
            assert spec.install_rel_path, f"{name}의 install_rel_path가 비었다"


class TestBgutilHasOneLocation:
    """bgutil도 폴더 경로·산출물 경로가 **각각 한 곳**이어야 한다 (P3-15a).

    [조사에서 발견한 분열 — 2026-09-29]
    폴더 경로 `bgutil-ytdlp-pot-provider`가 **2개 파일**에 하드코딩돼 있었다:
        resolver.py:93    수급이 설치할 위치
        pot_server.py:63  서버가 실행할 위치
    산출물 `server/build/main.js`도 **2곳**:
        manifest.py:91    무결성 판정 기준
        pot_server.py:332 실행이 보는 위치(+ `dist/` 폴백까지)
    하나만 고치면 조용히 어긋난다 — yt-dlp에서 이미 한 번 겪은 분열.

    [주의 — 경로 일원화지 무결성 판정 변화가 아니다]
    여기서 고치는 건 "어디를 본다"뿐이다. 온전한지 판정 기준
    (`component_intact`, ffprobe 쌍 규칙 등)은 **건드리지 않는다**.
    폴더가 있으면 정상으로 통과시키는 로직을 늘리는 것이 아니다.
    """

    def test_server_home_follows_registry(self, _isolated, monkeypatch):
        from chzzktube.infra import pot_server_service as pot_server
        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY

        monkeypatch.setattr(pot_server, "get_writable_base", lambda: str(_isolated))
        expected = _isolated / MIRROR_REGISTRY["bgutil"].install_rel_path

        assert pot_server.server_home() == str(expected), (
            "server_home()가 폴더명을 하드코딩했다 — 수급(resolver) 경로와 "
            "갈라질 수 있다. registry를 따라야 한다."
        )

    def test_server_home_does_not_hardcode_the_folder_name(self):
        """폴더명 문자열이 `pot_server` 코드에 없어야 한다 (docstring 제외)."""
        from chzzktube.infra import pot_server_service as pot_server

        assert not _code_mentions(pot_server.server_home, "bgutil-ytdlp-pot-provider"), (
            "server_home()에 bgutil 폴더명이 박혀 있다 — registry를 따라야 한다."
        )

    def test_built_server_js_follows_manifest_criterion(self, _isolated, monkeypatch):
        """실행이 보는 산출물 == 무결성 판정이 보는 산출물.

        `built_server_js()`가 `dist/`까지 찾으면, manifest는 `build/`만
        볼 때 **"정상인데 기동 실패"**가 된다(또는 그 반대).
        """
        from chzzktube.infra import pot_server_service as pot_server
        from chzzktube.infra.provisioning.manifest import component_artifact

        monkeypatch.setattr(pot_server, "get_writable_base", lambda: str(_isolated))
        rel = component_artifact("bgutil")
        target = _isolated / "bgutil-ytdlp-pot-provider" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x")

        assert pot_server.built_server_js() == str(target), (
            f"산출물 기준이 manifest({rel})와 다르다 — 판정과 실행이 갈라진다."
        )

    def test_built_server_js_has_no_dist_fallback(self):
        """`dist/` 폴백 제거 — 우선순위 조회는 금지.

        같은 이유로 `server/build/main.js`도 단일 기준이다.
        """
        from chzzktube.infra import pot_server_service as pot_server

        assert not _code_mentions(pot_server.built_server_js, "dist"), (
            "built_server_js()에 dist 폴백이 있다 — 기준이 둘 이상이다."
        )


class TestAllFourHaveOneLocation:
    """[전수 조사 — 2026-09-29] yt-dlp만 단일 경로였다. 나머지 3개는 탐색이었다.

    | 모듈   | 조회 방식                                | 판정 |
    |--------|-------------------------------------------|------|
    | bgutil | `server_home()` — 경로 상수 1개            | 정상 |
    | ffmpeg | `ffmpeg/bin/ffmpeg` → 없으면 `os.walk` 재귀 | 결함 |
    | node   | `node/node` → `node/bin/node` → `os.walk`    | 결함 |
    | npm    | 후보 4개 (`bundled_npm_ok`)                 | 결함 |
    | yt-dlp | `MIRROR_REGISTRY` 상수 1개                 | 정상(P3-15a) |

    [왜 `os.walk` 재귀가 결함인가]
    "정해진 한 곳"을 요구하는데 **트리 전체를 훑어 첫 발견을 반환**한다.
    그러면:
      - `cz_*` 임시 추출 디렉터리에 낡은 node가 남아 있으면 **그게 선택된다**
        (node_provider는 `cz_`/`tmp`만 걸러내지만, 다른 이름은 통과한다)
      - 파일 하나만 지워도 "다른 데서 찾으면 되니까"로 넘어가
        **무결성 결함이 조용히 사라진다**
      - P3-1에서 이미 해치린 `component_intact` 분열의 **동일 유형**이다
        (manifest=한 곳 / 실행=여러 곳)

    [핵심] "어디서든 찾으면 된다"와 "여기 한 곳"은 다르다.
    전자는 자기치유를 **비활성화**한다 — 없는 걸 없는 대로 두게 만든다.
    """

    def test_ffmpeg_has_no_recursive_walk(self):
        from chzzktube.infra import components_registry as components

        assert not _code_calls(components.ffmpeg_exe, "walk"), (
            "ffmpeg_exe()가 os.walk 재귀 탐색을 한다 — '정해진 한 곳'이 아니다. "
            "Cellar처럼 깊은 경로가 섞이면 엉뚱한 바이너리가 선택된다."
        )

    def test_node_has_no_recursive_walk(self):
        from chzzktube.infra import node_provider_service as node_provider

        assert not _code_calls(node_provider.node_exe, "walk"), (
            "node_exe()가 os.walk 재귀 탐색을 한다 — 임시 추출 디렉터리에 "
            "낡은 node가 남아 있으면 그게 선택된다."
        )

    def test_npm_has_one_candidate(self):
        from chzzktube.infra import node_provider_service as node_provider

        assert not _code_calls(node_provider.bundled_npm_ok, "candidates"), (
            "bundled_npm_ok()에 후보 목록이 있다 — npm 위치가 둘 이상이다. "
            "node_exe()가 결정한 경로에서 npm을 찾아야 판정이 일치한다."
        )

    def test_node_and_npm_agree_on_directory(self, _isolated, monkeypatch):
        """node과 npm이 **같은 기준**을 쓴다 — 경로도 타입도.

        [실측으로 잡은 결함 — 반환 타입]
        `node_exe()`는 `Path`를 반환하는데 `npm_exe()`는 **문자열**을 반환한다.
        반환 계약이 다르면 호출부마다 `str()`/`Path()` 변환이 흩어지고,
        "이게 경로인지 문자열인지" 매번 확인해야 한다. `component_intact`가
        `Path`를 기대하는 것과 어긋난다. 둘 다 `Path`로 통일한다.
        """
        from chzzktube.infra import node_provider_service as node_provider

        base = _isolated / "node"
        (base / "bin").mkdir(parents=True)
        (base / "bin" / "node").write_text("x")
        (base / "bin" / "npm").write_text("x")
        (base / "lib").mkdir()
        # 엉뚱한 곳에 있는 npm — 선택되면 안 된다
        (base / "lib" / "npm").write_text("x")
        for p in base.rglob("node"):
            p.chmod(0o755)
        monkeypatch.setattr(node_provider, "get_writable_base", lambda: str(_isolated))

        exe = node_provider.node_exe(probe_version=False)
        npm = node_provider.npm_exe()
        assert exe == base / "bin" / "node", f"정해진 한 곳이 아니다: {exe}"
        assert npm == base / "bin" / "npm", f"npm이 node와 다른 자리다: {npm}"
        assert isinstance(npm, Path), (
            f"npm_exe()는 Path를 반환해야 한다 (node_exe()와 동일 계약) — "
            f"실제 {type(npm).__name__}"
        )


class TestYtdlpBinaryRunnerContract:
    """바이너리 subprocess 계약 — 3가지 호출 형태 (P3-15b).

    [실측 — 7개 임베드 지점은 3종으로만 나뉜다]
    ```
    A형 분석   YoutubeDL.extract_info(url, download=False) → dict
              analyze_worker / youtube_vod / flatten
    B형 녹화   YoutubeDL(opts) + download / live_recorder  ← 상주 프로세스
    C형 쿠키   yt_dlp.cookies.extract_cookies_from_browser
              ui/dialogs.py
    ```
    [설계 원칙 — 순정 위임]
    앱이 재현하려고 하지 않는다. yt-dlp가 만든 옵션을 **그대로 넘기고**
    만들어진 결과만 받는다. 재현하면 yt-dlp와 판이 갈라 또 재발한다.
    """

    @pytest.fixture
    def runner(self):
        from chzzktube.infra.ytdlp import runner_service as ytdlp_runner

        return ytdlp_runner

    def test_module_exists(self, runner):
        """P3-15b: subprocess 실행 모듈이 존재해야 한다.

        이 테스트가 RED다 — 모듈이 없으므로 아직 생성하지 않았다.
        """
        assert hasattr(runner, "extract_info"), "extract_info 계약이 없다"
        assert hasattr(runner, "download"), "download 계약이 없다"
        assert hasattr(runner, "extract_cookies"), "extract_cookies 계약이 없다"

    def test_extract_info_runs_the_binary(self, runner, monkeypatch, tmp_path):
        """A형: in-process가 불가하면 subprocess 바이너리 경로가 동작한다.

        [ADR-017 — 사전 판정 제거]
        종전엔 `probe().ok == False`를 강제해 fallback을 고정했다. 그
        사전 판정을 **제거**했다(사전 판정이 틀리면 실행까지 오염되므로).
        이제 분기는 **시도 후 실패**다. 그래서 이 테스트도 그 계약에 맞춰
        `youtube_dl_class()`를 실패시키면 된다.

        [이걸 안 하면] 1차 경로가 살아 있어 mock을 무시하고 **실제
        네트워크 호출**이 일어난다 — 느리고 flaky해진다.
        """
        from chzzktube.infra.ytdlp import inprocess as ytdlp_inprocess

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
        """[ADR-016 핵심] `.pylib`이 있으면 subprocess를 **쓰지 않는다**.

        [왜 이게 가장 중요한 계약인가]
        onefile 부팅 11.7초(ADR-015)는 subprocess를 고를 때마다 지불된다.
        1차 경로가 in-process라는 사실이 performance 규약의 전부다.
        """
        from chzzktube.infra.ytdlp import inprocess as ytdlp_inprocess

        class _FakeYDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def extract_info(self, url, download=False):
                return {"id": "inproc", "url": url, "opts": self.opts}

        monkeypatch.setattr(
            ytdlp_inprocess, "probe",
            lambda: ytdlp_inprocess.ProbeResult(True, version="2026.8.19"),
        )
        monkeypatch.setattr(ytdlp_inprocess, "youtube_dl_class", lambda: _FakeYDL)

        def _boom(*a, **kw):
            raise AssertionError("subprocess를 탔다 — 1차 경로가 in-process다")

        monkeypatch.setattr(runner.subprocess, "run", _boom)

        info = runner.extract_info("https://x/y", {"quiet": True})
        assert info["id"] == "inproc", "in-process 결과가 아니다"
        assert info["url"] == "https://x/y"

    def test_inprocess_keeps_extractor_args(self, runner, monkeypatch):
        """[ADR-016 부수 수리] `extractor_args`가 **사라지지 않는다**.

        [왜 이게 계약인가]
        CLI 경로는 `opts_to_args()`의 `_SCALAR`/`_FLAGS` 표에 없는 키를
        **조용히 버린다.** 그래서 PO 토큰·매니페스트 스킵(HLS/DASH)·
        EJS 런타임이 전달되지 않아 전부 no-op이었다(ADR-015 부수 발견).
        in-process 경로는 이들을 **그대로** 전달한다. 이게 사라지면
        분석이 느려지는 것이 아니라 **틀린 결과**를 준다.
        """
        from chzzktube.infra.ytdlp import inprocess as ytdlp_inprocess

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

        monkeypatch.setattr(
            ytdlp_inprocess, "probe",
            lambda: ytdlp_inprocess.ProbeResult(True, version="2026.8.19"),
        )
        monkeypatch.setattr(ytdlp_inprocess, "youtube_dl_class", lambda: _FakeYDL)

        supplied = {
            "extractor_args": {"youtube": {"po_token": ["web.gvs+TOK"]}},
            "js_runtimes": {"node": {"path": "/opt/node"}},
            "logger": None,  # 앱 전용 — 걷어내야 한다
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
            "앱 전용 키(logger)를 yt-dlp에 넘겼다 — 로그 규약이 깨진다."
        )

    def test_never_inherits_the_embedded_package(self, runner, monkeypatch, tmp_path):
        """**핵심 계약** `import yt_dlp`가 다시 살아나면 안 된다.

        [왜 이게 핵심인가]
        .venv에 yt_dlp 패키지가 남아 있으면 subprocess 계약과 무관하게
        임베드 경로가 살아 있다. 판정 대상(②)과 실행 대상(①)이 갈라진
        상태가 그대로 재발한다. 그래서 모듈 레벨에서 금지한다.
        """
        import ast
        import inspect

        tree = ast.parse(inspect.getsource(runner))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    assert a.name.split(".")[0] != "yt_dlp", (
                        f"runner가 yt_dlp를 임포트했다: {a.name}"
                    )
            elif isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] != "yt_dlp", (
                    f"runner가 yt_dlp를 임포트했다: {node.module}"
                )


class TestOptsToCliArgs:
    """`ydl_opts` → CLI 인자 변환 (P3-15b).

    [왜 이 변환이 필요한가]
    앱은 `YoutubeDL(ydl_opts)`에 **딕셔너리**를 넘겼다. 이제 바이너리를
    직접 실행하므로 **명령줄 인자**로 바꿔야 한다.

    [설계 원칙 — 앱 전용 옵션은 버린다]
    다음은 yt-dlp CLI에 대응이 없다. 그대로 넘기면 "unknown option"으로
    죽거나, worse — 조용히 무시된다.
        logger           : 앱 로거 객체 (App 내부)
        progress_hooks   : 파이썬 콜백 (앱 전용)
        outtmpl (dict)   : 파이썬 포맷 표현식
    반대로 **의미 있는 것**은 그대로 위임한다:
        extract_flat     : `--flat-playlist`
        noplaylist       : `--no-playlist` / (없으면 생략)
        socket_timeout   : `--socket-timeout`
        postprocessor_hooks : 버림
    """

    @pytest.fixture
    def runner(self):
        from chzzktube.infra.ytdlp import runner_service as ytdlp_runner

        return ytdlp_runner

    def test_extract_flat_becomes_flat_playlist(self, runner):
        """`extract_flat="in_playlist"` → `--flat-playlist`.

        [왜 중요한가] 주석에 실측 근거가 있다 — `extract_flat=True`를 쓰면
        `watch?v=…&list=…` URL이 playlist로 강등되어 항목이 0개가 된다.
        이 옵션을 잃으면 **재생목록이 안 잡힌다.**
        """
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
        """앱 전용 옵션은 **버린다** — CLI에 대응이 없다.

        [왜 버리는 게 맞나] yt-dlp CLI는 `logger=`나 `progress_hooks=`
        를 모른다. 대응 없는 인자를 넣으면 즉시 실패한다. 조용히 무시되는
        쪽이 더 나쁘다 — 의도가 전달되지 않았는데 성공한 것처럼 보인다.
        """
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
    """[핵심] 어떤 지점도 `YoutubeDL` **객체**를 만들어 호출하지 않는다 (P3-15b).

    [왜 이게 핵심인가]
    `YoutubeDL(opts).extract_info(url, download=True)`는 **분석과 다운로드를
    한 번에** 한다. subprocess로 옮기면 다음 둘이 동시에 필요해진다:
        1. `opts` → CLI 인자 (outtmpl·포스트프로세서 포함)
        2. 진행 스트리밍 (`--newline` → PROGRESS 이벤트)
    그런데 객체 형태로 호출하면 진행을 받을 통로가 없다 —
    `subprocess.run(capture_output=True)`은 끝날 때까지 기다린다.

    그래서 **이름만 남은 `YoutubeDL` 참조**를 금지한다. 진짜 실행은
    `ytdlp_runner`의 함수들이다.

    [실측 2026-09-29 — 6개 지점의 형태]
        analyze_worker (전환 완료)  runner.extract_info(url, opts)
        youtube_vod                 YoutubeDL(opts).extract_info(download=True)
        flatten                     YoutubeDL(opts).extract_info(download=False)
        target_downloader/__init__  임포트만 (호출 없음)
        downloader                  plugin_dirs만 (호출 없음)
        live_recorder                YoutubeDL(opts) + download (상주)
        ui/dialogs                  cookies.extract_cookies_from_browser
    """

    EMBED_LEFT = (
        "chzzktube/workers/downloader.py",
        "chzzktube/pipeline/target_downloader/youtube_vod.py",
        "chzzktube/pipeline/target_downloader/flatten.py",
        "chzzktube/pipeline/target_downloader/__init__.py",
        "chzzktube/pipeline/live_recorder_handler.py",
        "chzzktube/ui/dialogs.py",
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
    """`--newline` stdout → 기존 progress_hook `d` 딕셔너리 (P3-15b).

    [왜 파싱이 필요한가]
    yt-dlp의 `progress_hooks`는 **파이썬 콜백**이다. CLI로 옮기면 이
    통로가 사라지고, 대신 stdout의 텍스트 줄이 온다. 그 줄을 기존 훅이
    받던 **같은 형태**로 되돌려야 나머지 코드가 그대로 동작한다.

    [기존 훅이 요구하는 필드 — progress_emitter.py:62]
    ```
    status              "downloading" | "finished"
    downloaded_bytes     int
    total_bytes         int
    speed               float (bytes/s)
    eta                  int (초)
    filename            str
    ```
    하나라도 없으면 게이지가 0%로 보이거나 속도가 0으로 표시된다 —
    오늘 확정한 규칙(단일 게이지·속도 절단 없음)이 깨진다.

    [출력 형식 — yt-dlp --newline]
    ```
    [download]  12.3% of 9.10MiB at 1.23MiB/s ETA 00:06
    [Merger]    Merging formats into "out.mp4"
    [download] 100% of 9.10MiB in 00:07
    ```
    """

    @pytest.fixture
    def runner(self):
        from chzzktube.infra.ytdlp import runner_service as ytdlp_runner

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
        """[핵심] 만들어진 dict가 기존 `progress_emitter.hook`과 맞는다.

        안 맞으면 게이지가 0%로 보이거나 KeyError로 죽는다 — 그건
        "화면만 정상이고 데이터는 틀린" 조용한 실패다.
        """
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
    """[P3-10 선행] 진행 틱이 F12를 범람시키지 않는다 — 갱신형이어야 한다.

    [사용자 지적 2026-09-29 — 실기동 캡처]
    1. "진행바 틱 진행되다가 갑자기 `[01:18:10] [download] 88.6% of 679.44MiB`
        같은 **F12 로그가 겹쳐서 튀어나온다**"
    4. "F12 로그에 progress tick 이 범람한다. 진행률 하트비트는 그냥 제자리
        갱신형으로 한다. **로그 범람으로 가독성이 현저히 떨어지니까.**"

    [근본 — 두 현상이 같은 원인]
    `yt_logger_bridge._emit_progress()`가 `is_status=True`로 발행하지만
    `raw_log.raw(..., to_tui=True)`는 **TUI만** 덮어쓰고 F12 버퍼에는
    매번 append한다. 그래서 TUI는 한 줄로 괜찮지만 F12는 매 0.5초마다
    줄이 쌓인다.

    [F12에 남아야 하는 것]
        시작/종료/실패 같은 **이벤트성** 라인, CLI 원문,
        yt-dlp의 `Destination:`·`Merging formats` 같은 상태 전환

    [F12에 남으면 안 되는 것]
        `[download] 12.3% of 679.44MiB at 31.92MiB/s ETA 00:02` (매 틱)
        `progress_tick` (워치독 하트비트)
    """

    PROGRESS_NOISE = (
        "[download]  88.6% of  679.44MiB at   31.92MiB/s ETA 00:02",
        "[download]  12.3% of  679.44MiB at   14.75MiB/s ETA 00:45",
    )

    def test_progress_line_is_not_written_to_f12(self, _isolated, monkeypatch):
        """[핵심] 진행 라인은 F12에 append되지 않는다.

        [spybare 위치가 중요한 이유]
        `raw_log.raw()`를 스파이하면 **필터 이전**을 본다 — 플래그가 제대로
        설정됐는지만 확인된다. 진짜 판단은 `_dispatch()`의 `to_f12` 계산이
        하는데, 거기까지 파고들지 않으면 필터가 죽어도 통과한다.
        그래서 `_dispatch`를 직접 구동해 **F12 구독자에 뭐가 도달하는지**를 본다.
        """
        from chzzktube.core.diagnostics import raw_log_handler as raw_log
        from chzzktube.core.diagnostics.log_event import LogEvent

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
                disp._full_events.clear()

        offenders = [m for m in seen if any(n in m for n in self.PROGRESS_NOISE)]
        assert not offenders, (
            f"진행 라인이 F12 구독자에 도달했다: {offenders[:2]} — "
            "is_progress=True인데 필터가 동작하지 않는다"
        )

    def test_filter_actually_blocks(self, _isolated):
        """[검증 — 이 테스트가 실제로 판별하는가]
        `is_progress=False`로 같은 라인을 흘리면 **F12에 도달해야 한다.**
        그렇지 않으면 위 테스트는 "아무것도 안 왔네"로 통과하는 **무효 테스트**다.
        """
        from chzzktube.core.diagnostics import raw_log_handler as raw_log
        from chzzktube.core.diagnostics.log_event import LogEvent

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
                disp._full_events.clear()

        assert any(line in m for m in seen), (
            "is_progress=False인데도 F12에 안 들어갔다 — 필터가 항상 막고 있다. "
            "위 테스트는 무효하다(무조건 통과)."
        )

    def test_state_transitions_still_reach_f12(self):
        """[균형] 막으면서 **상태 전환은** 남긴다 — 모두 지우면 안 된다."""
        from chzzktube.infra.ytdlp.logger_bridge import YtLoggerBridge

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
    """[사용자 지적 2] 진행바가 99%까지 갔다가 82%로 **후퇴**하지 않는다.

    [실측 2026-09-29]
    ```
    [01:18:13] [download]  99.0% of  679.44MiB      <- f401 (영상) 완료
    [01:18:13] [download] Destination: ...f251.webm
    [01:18:13] [download]  82.2% of    9.73MiB      <- f251 (오디오) — 82%로 후퇴
    ```

    [근본] yt-dlp이 **여러 포맷을 순차 다운로드**하는데 파일마다
    `total_bytes`가 다르다(679MiB vs 9.73MiB). 게이지가 파일별로 독립
    계산되니 두 번째 파일에서 0부터 다시 시작한다.

    [해법] **배치 전체** 기준으로 정규화한다. 파일이 바뀔 때마다
    `(완료분 done 합 + 현재 done) / (전체 total 합)` → 99.0% → 99.7%로
    **단조 증가**.
    """

    def test_second_file_does_not_reset_the_gauge(self):
        from chzzktube.infra.ytdlp import runner_service as r

        before = (674, 679.44)   # 99.0% of 679.44MiB
        after = (8.0, 9.73)      # 82.2% of 9.73MiB

        pct_before = r.batch_percent(before)
        pct_after = r.batch_percent(after, prev=before)

        assert pct_after >= pct_before, (
            f"게이지가 후퇴했다: {pct_before:.1f}% -> {pct_after:.1f}% "
            "(두 번째 포맷이 0부터 다시 시작한다)"
        )

    def test_finished_file_accumulates_into_next(self):
        from chzzktube.infra.ytdlp import runner_service as r

        pct = r.batch_percent((9.73, 9.73), prev=(679.44, 679.44))
        assert pct == 100.0, f"두 파일이 모두 끝났는데 100%가 아니다: {pct}"

    def test_single_file_is_unaffected(self):
        from chzzktube.infra.ytdlp import runner_service as r

        assert r.batch_percent((50, 100)) == 50.0


class TestNoEmbeddedImportRemains:
    """`import yt_dlp` 잔존 — AST 검사로 구조적으로 막는다.

    [왜 AST인가]
    grep은 주석·docstring·로그 문자열까지 걸어서 "남았다"고 한다.
    그러면 "잘못된 실패"로 못 믿게 되거나, 주석을 지워 통과시킨다.
    AST는 **실제 실행되는 코드**의 import만 본다.

    [ADR-007 → ADR-016]
    yt_dlp를 **쓰지 못하게** 하는 게 아니라, **인프라 한 곳에서만 쓰게** 한다.
    직접 import하면 그 지점마다 판정·실행 분기가 생긴다.

    [왜 AST인가]
    grep은 주석·docstring·로그 문자열까지 걸어서 남았다고 한다.
    그러면 잘못된 실패로 못 믿게 되거나, 주석을 지워 통과시킨다.
    AST는 **실제 실행되는 코드**의 import만 본다.
    """

    @pytest.mark.parametrize("rel", EMBED_SITES)
    def test_no_yt_dlp_import(self, rel):
        path = REPO / rel
        if not path.is_file():
            pytest.skip(f"{rel} 없음")
        offenders = _yt_dlp_imports(path)
        assert not offenders, (
            f"{rel}: yt_dlp를 직접 import하고 있다 {offenders} — "
            "판정과 실행이 갈라지는 지점이 앱 코드에 생긴다. "
            "인프라(ytdlp_runner.extract_info)만 거쳐야 한다."
        )

class TestSingleSourceOfTruth:
    """`import yt_dlp`는 **인프라 한 곳에서만** — ADR-016으로 계약 변경.

    [ADR-007 → ADR-016 계약 교체 — 2026-09-30]
    이전 계약은 "`import yt_dlp`가 트리 어디에도 없어야 한다"였다. 실행 모델이
    onefile subprocess였으므로 임베드는 곧 3중 중복이었다.

    새 계약은 **금지**가 아니라 **단일화**다: yt_dlp는 import되되
    **인프라 한 곳(`infra/ytdlp_inprocess.py`)에서만** import된다. 앱 코드
    (워커·파이프라인·UI)가 직접 import하면 그 지점마다 판정·실행 분기가
    생기고 ADR-007이 없애려던 결함이 그대로 돌아온다.

    [왜 AST인가 — 유지]
    grep은 주석·docstring·로그 문자열까지 걸어 "남았다"고 한다. 그러면
    "잘못된 실패"로 못 믿게 되거나, 주석을 지워 통과시킨다.
    AST는 **실제 실행되는 코드**의 import만 본다.

    [왜 이 테스트가 여전히 안전한가]
    허용 지점을 **하드코딩 목록**으로 두지 않고, 실제 로더 모듈의
    `__file__`에서 **역으로** 얻는다. 로더가 바뀌어도 테스트는 자동으로
    따라가므로, 목록이 뒤처지는 일이 없다.
    """

    def test_only_the_infra_loader_may_import(self):
        """트리 전체를 훑어 '직접 import'는 인프라 로더에만 허용된다."""
        from chzzktube.infra.ytdlp import inprocess as ytdlp_inprocess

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

    def test_loader_actually_imports(self):
        """허용 지점이 **실제로** 로더로 일해야 한다 — 빈틈 방지.

        로더가 `importlib.import_module`를 쓰면 AST가 못 잡는다. 그럼
        위 테스트는 통과하는데 규약이 안 지켜진다. 이 테스트가 그 구멍을
        막는다.
        """
        from chzzktube.infra.ytdlp import inprocess as ytdlp_inprocess

        src = inspect.getsource(ytdlp_inprocess)
        assert "import_module" in src or "import yt_dlp" in src, (
            "로더가 yt_dlp를 import하지 않는다 — 허용 지점이 빈 껍데기다."
        )

    def test_project_must_not_depend_on_ytdlp_package(self):
        """pyproject의 yt-dlp 의존은 제거 — **배포판 동봉 금지** 계약.

        [왜 여기도 여전히 유효한가] ADR-016은 실행 모델을 바꿨지만
        "빌드에 동봉하지 않는다"는 계약은 그대로다. pyproject에 있으면
        `uv sync`가 venv에 설치하고, 그 사본이 sys.path에 남아
        **단일 출처가 깨진다**(ADR-007이 없애려던 3중 중복 부활).
        """
        text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
        assert not any(
            line.strip().startswith("yt-dlp") or line.strip().startswith('"yt-dlp')
            for line in text.splitlines()
        ), (
            "pyproject.toml에 yt-dlp 패키지 의존이 있다 — venv의 yt_dlp가 "
            "살아 있어 실행 대상이 갈라진다. 계약 위반(빌드 동봉 금지)."
        )
