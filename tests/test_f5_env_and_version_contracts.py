"""F5: 환경 불변식 + 버전 단일성 계약 2건.

[왜 이 테스트가 있는가 — P7]
- 환경 불변식: 의존성 경로는 Mac/Win × Dev/Frozen 4조합에서 동일해야
  한다. dev에서 `<repo>/` 아래로 새면 사용자 첫 기동에서만 터진다(ADR-011).
- 버전 단일성: 런타임 사본은 상태본(provisioned overlay) 하나뿐이다.
  venv에 두 번째 사본이 있으면 판정과 실행이 갈라진다(ADR-007 3중 중복).
"""

from minint.foundation import config as config_mod
from minint.infra.provisioning.resolver import MIRROR_REGISTRY

_PLATFORMS = ("darwin", "win32", "linux")


def _dep_paths():
    """(writable_base, {key: install_abs_path}) — 현행 해석 그대로."""
    base = config_mod.writable_base()
    paths = {}
    for key, spec in MIRROR_REGISTRY.items():
        if key == "ytdlp":
            paths[key] = config_mod.yt_dlp_package_dir()
        elif key == "ytdlp_plugins":
            paths[key] = config_mod.ytdlp_plugins_dir()
        else:
            import os

            paths[key] = os.path.join(base, spec.install_rel_path)
    return base, paths


def test_dep_paths_identical_across_platform_and_mode(monkeypatch, tmp_path):
    """Mac/Win × Dev/Frozen 동일 경로 — frozen은 번들 자원만 가른다.

    [판정 기준] 4조합 모두: ① writable_base 동일(플랫폼별 OS 표준),
    ② 전 컴포넌트 설치 경로가 base 아래, ③ `_MEIPASS`·번들 참조 0건,
    ④ frozen 여부가 경로를 바꾸지 않는다.
    """
    import os
    import sys

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))

    # [Windows] os.path.expanduser("~")는 HOME을 무시하고 USERPROFILE을 본다
    # (실측). darwin/linux 분기의 격리가 깨지므로 테스트 범위에서 고정한다.
    _real_expanduser = os.path.expanduser

    def _isolated_expanduser(p):
        s = os.fspath(p)
        if s == "~":
            return str(home)
        if s.startswith(("~/", "~\\")):
            return str(home) + s[1:]
        return _real_expanduser(p)

    monkeypatch.setattr(os.path, "expanduser", _isolated_expanduser)

    seen: dict[str, dict[str, str]] = {}
    for platform in _PLATFORMS:
        for frozen in (False, True):
            monkeypatch.setattr(sys, "platform", platform)
            monkeypatch.setattr(sys, "frozen", frozen, raising=False)
            base, paths = _dep_paths()
            for key, path in paths.items():
                assert "_MEIPASS" not in path, f"{key}: 번들 참조"
                assert "bundle" not in path.lower(), f"{key}: 번들 참조"
                assert path.startswith(base), (
                    f"{key}: 상태 루트 이탈 ({platform}, frozen={frozen}): {path}"
                )
            seen[f"{platform}"] = paths
            if platform == "win32":
                assert base == os.path.join(str(tmp_path / "local"), "Minint")
            else:
                assert base.startswith(str(home)), f"{platform}: OS 표준 이탈"

    # frozen은 경로를 바꾸지 않는다 — 동결 전후 동일함의 고정.
    for platform in _PLATFORMS:
        monkeypatch.setattr(sys, "platform", platform)
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        dev_base, dev_paths = _dep_paths()
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        frozen_base, frozen_paths = _dep_paths()
        assert dev_base == frozen_base
        assert dev_paths == frozen_paths


def test_no_dual_runtime_copies():
    """venv/상태본 2중 존재 불가 — 런타임 사본은 오버레이 하나뿐이다.

    [판정 기준] 프로젝트 venv site-packages에 `yt_dlp`·`yt_dlp_plugins`
    배포가 있으면 판정(메타데이터 reading)과 실행(import)이 갈라진다.
    네임스페이스 패키지는 sys.path 전 항목을 합성하므로 venv 사본은
    순서와 무관하게 오버레이와 합쳐진다(P3-15b 실측). 둘 중 하나라도
    있으면 이중 존재이므로 실패다 — 해소는 제거(설치가 아니다).

    [범위] base 인터프리터(pyenv 공용)의 사본은 다루지 않는다.
    오버레이가 sys.path 선두이므로 직접 import는 오버레이가 이기고,
    inprocess는 메타데이터를 직접 읽어 스캔 오염을 원천 차단한다.
    금지 상태는 프로젝트 venv(uv 소유, 동일 tier)의 사본이다 —
    실행 인터프리터가 무엇이든 repo 기준이므로 결정적이다
    (`uv run pytest`는 base 인터프리터로 suite를 돌린다).
    """
    import glob
    import os

    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    venv_lib = os.path.join(repo, ".venv", "lib")
    candidates = []
    if os.path.isdir(venv_lib):
        # posix: .venv/lib/pythonX.Y/site-packages (버전 하드코딩 금지)
        for entry in os.listdir(venv_lib):
            site = os.path.join(venv_lib, entry, "site-packages")
            if os.path.isdir(site):
                candidates.append(site)
    nt_site = os.path.join(repo, ".venv", "Lib", "site-packages")
    if os.path.isdir(nt_site):
        candidates.append(nt_site)
    doubles = []
    for site in candidates:
        for dist in ("yt_dlp", "yt_dlp_plugins", "bgutil_ytdlp_pot_provider"):
            doubles.extend(glob.glob(os.path.join(site, f"{dist}-*.dist-info")))
            doubles.extend(
                glob.glob(os.path.join(site, f"{dist.replace('_', '-')}-*.dist-info"))
            )
    assert doubles == [], (
        f"venv에 두 번째 사본이 있다 — 상태본과 갈라진다: {doubles}"
    )
