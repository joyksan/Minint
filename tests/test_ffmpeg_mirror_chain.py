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


def test_macos_skip_follows_attribute_not_name(monkeypatch, tmp_path):
    """[행위] darwin skip은 no_darwin 속성으로 — 이름을 바꿔도 산다.

    개명한 정적 미러(no_darwin=True)는 건너뛰고, 속성이 없는 BtbN은
    시도해야 한다. 이름 비교로 되돌아가면 시도 목록이 뒤집혀 실패한다.
    """
    import asyncio

    from minint.infra.provisioning.resolver import (
        ComponentSpec,
        ComponentType,
        Mirror,
    )

    monkeypatch.setattr("sys.platform", "darwin")
    tried = []

    async def _fake_github(self, spec, mirror):
        tried.append(mirror.name)
        return ("9.0", "https://x/f", "sha", mirror.name, "macos")

    monkeypatch.setattr(Planner, "_fetch_from_github", _fake_github)
    spec = ComponentSpec(
        name="ffmpeg", type=ComponentType.BINARY,
        mirrors=(
            Mirror("github_renamed_static", "https://x", priority=1,
                   no_darwin=True),
            Mirror("github_btb", "https://y", priority=2),
        ),
        verify_cmd=("ffmpeg", "-version"),
        install_rel_path="ffmpeg/bin/ffmpeg",
    )
    res = asyncio.run(
        Planner(tmp_path, log_func=lambda *a, **k: None)._fetch_latest(spec))
    assert tried == ["github_btb"], (
        f"속성 기반 skip이 아니다 — 시도 목록: {tried}"
    )
    assert res[0] == "9.0" and res[3] == "github_btb", res


def test_ffmpeg_mirror_chain_keeps_btbn_for_win_linux():
    """[회귀 계약] Windows/Linux 정적 공급원은 **그대로 BtbN**이다.

    Phase 2는 macOS만 고친다. BtbN은 Windows/Linux에서 실제로 잘 작동하는
    검증된 정적 소스다 — 그걸 건드리면 macOS 수정을_win/linux 결함으로
    바꾸는 것이다.
    """
    names = _ffmpeg_mirror_names()
    assert "github_btb" in names, "BtbN 미러가 사라졌다 (Win/Linux 회귀)"
    assert "homebrew" in names, "homebrew 폴백이 사라졌다 (마지막 안전망)"
