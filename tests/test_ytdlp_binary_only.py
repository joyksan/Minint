"""yt-dlp 판정 = 실행 대상 (P3-15a).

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
from pathlib import Path

import pytest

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
    "chzzktube/workers/analyze_worker.py",
    "chzzktube/workers/downloader.py",
    "chzzktube/pipeline/target_downloader/youtube_vod.py",
    "chzzktube/pipeline/target_downloader/flatten.py",
    "chzzktube/pipeline/target_downloader/__init__.py",
    "chzzktube/pipeline/live_recorder.py",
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
    from chzzktube.infra import yt_dlp_binary

    monkeypatch.setattr(paths, "get_writable_base", lambda: str(tmp_path))
    monkeypatch.setattr(yt_dlp_binary, "get_writable_base", lambda: str(tmp_path))
    return tmp_path


def _empty_manifest(base):
    """manifest에 아무것도 없는 상태."""
    return type("M", (), {"components": {}})()


class TestVerdictTargetIsTheBinary:
    """[핵심 계약] 판정 대상 = 실행 대상."""

    def test_manifest_path_wins_over_hardcoded_bin_dir(self, _isolated, monkeypatch):
        """[실제 분열] manifest 경로와 하드코딩 경로가 갈라진다.

        [재현 경로 — 실측 2026-09-29]
        지금은 manifest가 `bin/yt-dlp`, `yt_dlp_path()`도 `bin/yt-dlp`로
        **우연히** 일치한다. 그런데 P3-11에서 최종 구조로 옮기면
        manifest는 `yt-dlp/yt-dlp`가 되는데 `yt_dlp_path()`는 여전히
        `bin/yt-dlp`를 본다.

        그때의 참사:
            check_deps : manifest(yt-dlp/yt-dlp) 있음 → "OK"
            yt_dlp_path(): bin/yt-dlp 없음 → None
            실행        : None → 실패
        **"정상"이라 화면에 뜨는데 실행은 죽는다.** 그리고 이건
        폴더를 옮긴 그날이 아니라 **한참 뒤**에 드러난다.

        해법: manifest가 기록한 **설치 경로가 유일한 진리원**이다.
        `bin/` 하드코딩은 폴백일 뿐이다.
        """
        from chzzktube.infra import yt_dlp_binary

        moved = _isolated / "yt-dlp" / "yt-dlp"  # P3-11 이후 위치
        moved.parent.mkdir(parents=True)
        moved.write_text("x")
        rec = type(
            "R", (), {"install_path": "yt-dlp/yt-dlp", "version": "2026.08.19"}
        )()
        monkeypatch.setattr(
            "chzzktube.infra.provisioning.manifest.ProvisionManifest.load",
            lambda base: type("M", (), {"components": {"ytdlp": rec}})(),
        )

        assert yt_dlp_binary.yt_dlp_path() == moved, (
            "yt_dlp_path()가 manifest의 설치 경로를 무시하고 bin/만 본다 — "
            "판정(manifest)과 실행(하드코딩)이 갈라진다."
        )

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
            "chzzktube.infra.yt_dlp_binary.yt_dlp_path", lambda: None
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



class TestNoEmbeddedImportRemains:
    """`import yt_dlp` 잔존 — AST 검사로 구조적으로 막는다.

    [왜 AST인가]
    grep은 주석·docstring·로그 문자열까지 걸어서 "남았다"고 한다.
    그러면 "잘못된 실패"로 못 믿게 되거나, 주석을 지워 통과시킨다.
    AST는 **실제 실행되는 코드**의 import만 본다.

    [상태 — RED, P3-15b/c 미완료]
    아래 테스트는 **의도적으로 지금 실패한다.** 2026-09-29 실측:
        yt_dlp 임포트 7개 파일 (analyze_worker, downloader, youtube_vod,
        flatten, target_downloader/__init__, live_recorder, ui/dialogs)
        pyproject.toml 의존 1건 (`yt-dlp==2026.8.19`)
    이 실패가 P3-15b(임베드 → subprocess)와 P3-15c(의존 제거)의
    **완료 신호**다. 통과해 버리면(테스트를 느슨하게 고쳐서) 계약 위반이
    영영 드러나지 않으므로, **xfail로 바꾸지 않는다** — 진짜 실패로 둔다.
    """

    @pytest.mark.parametrize("rel", EMBED_SITES)
    def test_no_yt_dlp_import(self, rel):
        path = REPO / rel
        if not path.is_file():
            pytest.skip(f"{rel} 없음")
        offenders = _yt_dlp_imports(path)
        assert not offenders, (
            f"{rel}: yt_dlp 임포트가 남아 있다 {offenders} — "
            "바이너리(subprocess)가 아니라 빌드에 동봉된 패키지를 실행한다. "
            "판정 대상 ≠ 실행 대상 (P3-15b 미완료)"
        )

    def test_source_tree_has_no_yt_dlp_import_anywhere(self):
        """[전수] 목록이 아니라 트리 전체 — 새 임포트를 즉시 잡는다.

        [왜 이것이 진짜 안전망인가]
        P3-15b에서 subprocess로 바꿀 때 **새로 작성하는 파일**에
        `import yt_dlp`가 다시 들어갈 수 있다. 목록은 그걸 못 본다.
        """
        offenders: dict[str, list[str]] = {}
        for path in SRC.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            found = _yt_dlp_imports(path)
            if found:
                offenders[str(path.relative_to(REPO))] = found
        assert not offenders, (
            f"yt_dlp 패키지 임포트가 {len(offenders)}개 파일에 남아 있다: "
            f"{offenders} — ①(패키지)이 실행된다. 계약 위반."
        )


    def test_project_must_not_depend_on_ytdlp_package(self):
        """pyproject에서 yt-dlp 패키지 의존 제거 (P3-15c)."""
        text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
        assert not any(
            line.strip().startswith("yt-dlp") or line.strip().startswith('"yt-dlp')
            for line in text.splitlines()
        ), (
            "pyproject.toml에 yt-dlp 패키지 의존이 있다 — `.venv`의 yt_dlp가 "
            "살아 있어 ①(패키지)이 계속 실행된다. 계약 위반(빌드 동봉 금지)."
        )
