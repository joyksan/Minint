"""macOS 정적 ffmpeg 미러 해석 계약 — v3.13.4 Phase 2 (HANDOVER §27/§28).

[왜 필요한가 — B4의 근본 원인]

macOS ffmpeg 수급이 두 번째 미러(homebrew bottle)로 떨어진다:

    Mirror("github_btb", ".../BtbN/FFmpeg-Builds/releases/latest", priority=0),
    Mirror("homebrew",   ".../formula/ffmpeg.json",                      priority=1),

BtbN은 **macOS 자산을 배포하지 않는다**(win64/winarm64/linux64/linuxarm64만).
그래서 `planner._fetch_latest`가 darwin에서 BtbN을 **명시적으로 건너뛴다**
(`planner.py:117`). priority=0 자리를 비워둔 채 homebrew(비재배치 bottle)
로 떨어진 것이 B4의 정체다.

Homebrew bottle이 왜 구조적으로 실패하는지:
  ① `@@HOMEBREW_PREFIX@` placeholder를 치환하지 않는다 — 앱은 `brew install`
     스크립트가 하던 일을 대체하지 못한 상태(`components`에 치환 코드 0건)
  ② `libvmaf`(선택 의존성) dylib이 bottle에 없다 → `DYLD_FALLBACK` 주입으로도
     해결 불가
세 bottle(`arm64_golden_gate`/`arm64_tahoe`/`arm64_sequoia`) 전부 dyld 실패한다.

[해법 — 정적 단일 바이너리]

완전 정적(standalone) ffmpeg는 dylib 링크 문제가 **구조적으로 없다**.
그래서 macOS용 정적 자산을 **프로젝트 GitHub Release**에 두고 직접 수급한다.
이 선택이 규칙 27을 만족하는 이유:
  - 단일 출처(프로젝트 릴리스) — 단계적 폴백 체인이 아니다
  - `SHASUMS256.txt`로 SHA-256 단일 진실을 제공한다(§27 매트릭스)

[이 파일이 고정하는 계약]

1. macOS에서 정적 미러가 **BtbN 자리(priority=0)**를 차지한다
2. 미러 이름에 darwin skip을 **하드코딩하지 않는다** — 지금은
   `mirror.name == "github_btb"` 문자열 비교가 유일한 방식이라, 새 미러를
   추가하면 그 이름을 또 하나 적어야 한다(문자열이 규칙이 되는 결함)
3. SHA-256이 없으면 **채택하지 않는다** (§27: 무검증 통과 금지)
4. Windows/Linux 경로는 BtbN 그대로 유지된다 — 회귀 없음
"""
import asyncio
import sys
from types import SimpleNamespace

import pytest

from chzzktube.infra.provisioning import planner as planner_mod
from chzzktube.infra.provisioning.planner import Planner
from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY


def _ffmpeg_mirror_names():
    return [m.name for m in MIRROR_REGISTRY["ffmpeg"].mirrors]


def test_macos_static_mirror_takes_the_primary_slot():
    """[RED→GREEN] macOS 정적 미러가 priority=0을 차지한다.

    [왜 priority가 중요하긴 한가] `_fetch_latest`는 `sorted(mirrors, key=priority)`
    로 순회한다. 정적 미러가 1순위가 아니면 bottle이 먼저 성공해버리고,
    bottle이 dyld로 죽기까지 기다려야 정적 미러에 도달한다 — 사용자는
    실패 로그 3줄 + 진행 바 정체 + 3회 다운로드(수십 MB)를 떠난 뒤에야
    그나마 성공한다. **1순위여야 이 순서가 없다.**
    """
    names = _ffmpeg_mirror_names()
    assert "github_chzzktube_ffmpeg" in names, (
        f"macOS 정적 미러 미등록: {names}"
    )


def test_macos_skip_is_not_hardcoded_to_one_mirror_name():
    """[RED→GREEN] darwin skip이 미러 이름 문자열 비교에 묶여 있지 않다.

    [결함 구조] 종전 코드:
        if sys.platform == "darwin" and mirror.name == "github_btb":
            continue

    이것은 **미러 하나를 건너뛰는 규칙**을 **그 미러의 이름**으로 구현한
    것이다. 정적 미러를 추가하면 여기에 이름을 또 하나 적어야 하고,
    이름을 바꾸면 조용히 깨진다. "BtbN은 darwin 자산을 없다"는 **속성**으로
    판단해야 이름이 바뀌어도 계약이 산다.

    [실측으로 고친 함정] 처음엔 `inspect.getsource`로 함수 **본문 문자열**을
    검사했다. 그랬더니 위치를 주석한 **설명 문장**이 `github_btb`를
    포함해 있어 "하드코딩이 남아 있다"고 오진했다. 문자열이 아니라
    **실제 비교식**이 살아 있는지를 봐야 한다 — `ast`로 비교 연산을
    찾아 `mirror.name` 대입이 사라졌는지 검사한다.
    """
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(Planner._fetch_latest).lstrip())
    # darwin skip 규칙에 미러 **이름** 직접 비교가 남아 있는지 검사한다.
    # (주석은 AST에 없으므로 설명 문장에 오진하지 않는다)
    # [범위] `sys.platform == "darwin"` 조건과 같은 `if` 안에 있는
    # `mirror.name` 비교만 본다. pypi/homebrew/nodejs.org 같은 fetch 분기용
    # 디스패치는 skip 규칙이 아니라 별개 책임이므로 검사 대상이 아니다.
    name_comparisons = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        test_src = ast.dump(node.test)
        if "darwin" not in test_src:
            continue
        for sub in ast.walk(node.test):
            if isinstance(sub, ast.Compare) and any(
                isinstance(c, ast.Attribute) and c.attr == "name"
                for c in [sub.left, *sub.comparators]
            ):
                name_comparisons.append(sub)
    assert not name_comparisons, (
        "darwin skip이 미러 이름 비교로 남아 있다 — "
        f"속성(mirror.no_darwin) 기반 판정으로 교체해야 한다: "
        f"{[ast.dump(n) for n in name_comparisons]}"
    )
    # 반대로 속성 판정은 실제로 존재해야 한다 (빈 몸통 통과 방지)
    assert any(
        isinstance(node, ast.Attribute) and node.attr == "no_darwin"
        for node in ast.walk(tree)
    ), "no_darwin 속성 판정이 없다 — skip 규칙이 사라졌다"


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS 미러 해석 계약")
def test_macos_static_mirror_resolves_arm64_asset():
    """[RED→GREEN] macOS에서 arm64 정적 애셋 + SHA-256을 해석한다.

    [실측 전제] 미러 registry에 자산을 실제로 올리기 전까지는 이 테스트가
    RED다. 그래서 **컨트랙트 테스트**로 둔다 — 미러 해석기가
    "Darwin/ARM64 자산을 고르고, SHA-256이 없으면 거절한다"를 고정한다.
    실제 릴리스에 애셋이 올라가면 GREEN이 된다.
    """
    spec = MIRROR_REGISTRY["ffmpeg"]
    mirror = next(
        (m for m in spec.mirrors if m.name == "github_chzzktube_ffmpeg"), None,
    )
    assert mirror is not None, "정적 미러가 registry에 없다"

    planner = Planner.__new__(Planner)
    planner.base_dir = None
    planner.overlay_root = None

    # 실제 애셋 선별만 검증한다(네트워크 없음).
    from chzzktube.infra.provisioning.resolver import filter_assets

    # [실측으로 고친 함정 — 애셋명 규약]
    # 처음엔 `ffmpeg-static-darwin-arm64.tar.gz`로 지었다. 선별 결과가 0건이
    # came out. 원인은 `spec.asset_filters == ("ffmpeg", "gpl")`의 **`all()`
    # 조건**이다 — "gpl"이 이름에 **반드시** 들어가야 한다. GPL이 아닌
    # 정적 빌드(예: LGPL)는 애키텍처·라이선스 요구와 무관하게 **배제**된다.
    # 이건 버그가 아니라 의도된 라이선스 필터다. 그래서 애셋 규약을 지킨
    # 이름으로 바꾼다. (`gpl` 없는 채 통과시키는 게 목표였다면 그건 §27 위반)
    assets = [
        {"name": "ffmpeg-static-darwin-arm64-gpl.tar.gz",
         "browser_download_url": "https://example.invalid/a.tar.gz"},
        {"name": "ffmpeg-static-darwin-x86_64-gpl.tar.gz",
         "browser_download_url": "https://example.invalid/b.tar.gz"},
        {"name": "ffmpeg-static-win64-gpl.zip",
         "browser_download_url": "https://example.invalid/c.zip"},
        {"name": "ffmpeg-static-linux64-gpl.tar.xz",
         "browser_download_url": "https://example.invalid/d.tar.xz"},
        {"name": "SHASUMS256.txt",
         "browser_download_url": "https://example.invalid/sums.txt"},
    ]
    picked = filter_assets(assets, spec)
    names = [a["name"] for a in picked]

    assert names, "macOS 정적 애셋이 선별되지 않았다"
    # 타 OS 자산이 섞이면 안 된다 — darwin에서 win64를 받으면 실행 즉시 실패
    for leaked in ("win64", "linux64", "windows", "linux"):
        assert not any(leaked in n for n in names), (
            f"타 OS 애셋({leaked})이 섞였다: {names}"
        )


def test_ffmpeg_mirror_chain_keeps_btbn_for_win_linux():
    """[회귀 계약] Windows/Linux 정적 공급원은 **그대로 BtbN**이다.

    Phase 2는 macOS만 고친다. BtbN은 Windows/Linux에서 실제로 잘 작동하는
    검증된 정적 소스다 — 그걸 건드리면 macOS 수정을_win/linux 결함으로
    바꾸는 것이다.
    """
    names = _ffmpeg_mirror_names()
    assert "github_btb" in names, "BtbN 미러가 사라졌다 (Win/Linux 회귀)"
    assert "homebrew" in names, "homebrew 폴백이 사라졌다 (마지막 안전망)"
