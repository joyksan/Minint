"""ffmpeg 미러 체인 계약 — Task 16 정정 이후 (2026-10-06).

[Task 16 — 개인 계정 미러 제거]
v3.13.4 Phase 2는 "macOS 정적 단일 바이너리를 프로젝트 릴리스에 둔다"는
전제로 `github_minint_ffmpeg`(joyksan/Minint) 미러를 1순위에 두었다.
그러나 그 릴리스에는 ffmpeg 에셋이 없고 releases 페이지 자체가 없어
매 기동 404를 냈다. Minint는 ffmpeg를 *소비*하는 앱이지 공급하는 앱이
아니므로 자기 릴리스를 공급원으로 삼는 것은 순환이다 — 미러를 제거했다.

[현재 체인]
    Windows/Linux → BtbN (priority=1)
    macOS         → BtbN skip(no_darwin 속성) → homebrew (priority=2)

[이 파일이 고정하는 계약]

1. 개인 계정 미러가 registry에 없다 (404 재발 방지)
2. darwin skip이 미러 이름 문자열 비교에 묶여 있지 않다 — 지금은
   `no_darwin` 속성이 유일한 방식이라, 새 미러를 추가해도 이름을
   적을 필요가 없다(문자열이 규칙이 되는 결함 해소)
3. Windows/Linux 정적 공급원은 그대로 BtbN이다 — 회귀 없음
"""
from minint.infra.provisioning.planner import Planner
from minint.infra.provisioning.resolver import MIRROR_REGISTRY


def _ffmpeg_mirror_names():
    return [m.name for m in MIRROR_REGISTRY["ffmpeg"].mirrors]


def test_no_personal_account_mirror():
    """[Task 16] 개인 계정 미러가 registry에 없다 (404 재발 방지).

    `github_minint_ffmpeg`(joyksan/Minint 릴리스)는 releases 페이지 자체가
    없어 매 기동 404를 냈다. 제거 후 1순위는 BtbN(Windows/Linux),
    macOS는 BtbN skip → homebrew다.
    """
    names = _ffmpeg_mirror_names()
    assert "github_minint_ffmpeg" not in names, (
        f"죽은 개인 계정 미러 부활: {names}"
    )
    urls = [m.url_template for m in MIRROR_REGISTRY["ffmpeg"].mirrors]
    assert not any("joyksan" in u for u in urls), f"개인 계정 URL 잔존: {urls}"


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


def test_ffmpeg_mirror_chain_keeps_btbn_for_win_linux():
    """[회귀 계약] Windows/Linux 정적 공급원은 **그대로 BtbN**이다.

    Phase 2는 macOS만 고친다. BtbN은 Windows/Linux에서 실제로 잘 작동하는
    검증된 정적 소스다 — 그걸 건드리면 macOS 수정을_win/linux 결함으로
    바꾸는 것이다.
    """
    names = _ffmpeg_mirror_names()
    assert "github_btb" in names, "BtbN 미러가 사라졌다 (Win/Linux 회귀)"
    assert "homebrew" in names, "homebrew 폴백이 사라졌다 (마지막 안전망)"
