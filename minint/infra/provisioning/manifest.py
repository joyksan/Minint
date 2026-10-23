"""Dependency manifest — 단일 진실 공급원 (JSON).

writable_base()/manifest.json에 저장.
모든 구성요소의 버전/출처/경로/검증시점 영구 기록.
"""
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class AcquisitionProvenance:
    """Context of the most recent successful dependency acquisition."""

    attempted_at: float
    succeeded_at: float
    trigger: str
    action: str
    source: str
    mirror: str
    channel: str
    requested_version: str
    installed_version: str
    sha256: str = ""


@dataclass(frozen=True)
class ComponentRecord:
    name: str
    version: str
    source: str              # "pypi", "github", "nodejs.org", etc.
    mirror: str              # 실제 사용된 미러
    install_path: str        # writable_base 기준 상대 경로
    verified_at: float       # unix timestamp
    verify_version: str      # 검증 시 추출된 버전 문자열
    sha256: str = ""         # 다운로드 파일 해시
    channel: str = "stable"  # "stable" | "nightly"
    provenance: AcquisitionProvenance | None = None
    # [F12] 설치 시점 마커 파일 해시 {상대경로: sha256} — 존재 판정을
    # 내용 판정으로 격상한다. 기동 시에는 재해시하지 않고
    # `component_intact`의 존재+크기(stat)만 보며, 전체 대조는
    # `verify_content()`가 수급 직후·실행 실패 시에만 수행한다.
    file_sha256: dict[str, str] = field(default_factory=dict)


def _same_version(a: ComponentRecord, b: ComponentRecord) -> bool:
    """두 레코드가 같은 버전을 가리키는가 — 표기 차이(`v` 접두·leading zero)는 무력.

    `is_version_equal`을 재사용한다. manifest는 inf라 updater를 참조해도
    순환이 없다(실측: updater는 manifest를 import하지 않는다).
    """
    from minint.infra.updater import is_version_equal

    return is_version_equal(a.version, b.version)


# 디렉터리 컴포넌트의 "실제로 쓸 수 있는가"를 판정하는 최소 신호.
# [v3.13.0 P3-3] **재수급에 필요한 최소 파일**만 본다. 전체 해시·실행
# 검증은 Verifier가 수급 직후에 한다 — 여기서는 "다운로드가 필요한가"만
# 답하면 된다.
#
# [왜 목록이 아니라 함수인가] 컴포넌트마다 필요한 파일이 다르다:
#   node    → bin/node **+ npm** (npm 없이는 POT 빌드가 못 돈다)
#   ffmpeg  → ffmpeg **+ ffprobe** (한 패키지 — 하나만 있으면 병합이 깨진다)
#   bgutil  → server/build/main.js (빌드 산출물)
# 그리고 npm·ffprobe처럼 **같은 배포 묶음의 일부**라 부분 삭제가 현실적이다.
#
# [P3-8 교정] 경로 하드코딩은 **배치 모양마다 어긋난다** — `ffmpeg_exe()`는
# Cellar 깊은 곳까지 `os.walk`로 찾는데 `bin/`만 보면 resolver는 찾고 판정은
# 실패한다(역전). 그래서 아래는 경로가 아니라 **구성원 관계**로 옮겼다
# (`_COMPONENT_INTEGRITY` + `_SIBLING_PACKAGE`).


# [SSOT — v3.13.0 P3-8] 컴포넌트의 **패키지 정합성** 기준.
#
# [왜 경로가 아니라 "구성원 관계"인가 — 실측]
# 종전엔 `("bin/ffmpeg", "bin/ffprobe")` 처럼 **경로를 하드코딩**했다.
# 그러면 두 가지가 어긋난다:
#   ① `ffmpeg_exe()`는 Homebrew bottle의 Cellar 깊은 곳을 `os.walk`로
#      찾는데, 표는 `bin/`만 본다 → resolver는 찾고 판정은 실패한다.
#   ② macOS 승격은 ffprobe 복사를 `if host_probe.is_file()`로 **조건부**한다.
#      호스트에 ffmpeg만 있으면 표가 영구 실패 → 매 기동 재수급.
# 경로 모양은 **설치 방법마다 다르다**(bin/ · Cellar · staging). 판정 기준이
# 경로에 의존하면 그 차이만큼 어긋난다.
#
# [해법] **같은 배포 묶음의 구성원인지**를 본다 — 상대 위치가 아니라
# "형제 파일 / 같은 배포물의 서브트리" 관계. 이것은 배치 모양에 무관하다.
#
# [무한 재수급 루프] ffprobe는 필수다 — ffmpeg 패키지는 둘이 한 묶음이고,
# 하나만 있으면 병합·변환이 깨진다. 정상 수급 경로(BtbN zip·tar, Homebrew
# bottle, 호스트 승격)에서는 둘이 항상 함께 온다. 비표준 환경에서만
# 반복될 수 있고, 그건 WARN + 상한으로 막는다(별건).
_COMPONENT_INTEGRITY = {
    # node: 바이너리 **같은 배포물**의 다른 서브트리. 같은 디렉터리가 아니다
    # (`node/bin/node` vs `node/lib/node_modules/npm`).
    "node": "lib/node_modules/npm/package.json",
    # bgutil: 빌드 산출물. 소스가 아니라 **빌드**가 있어야 POT가 뜬다.
    "bgutil-ytdlp-pot-provider": "server/build/main.js",
    "bgutil": "server/build/main.js",
    # [ADR-016] yt-dlp는 더 이상 실행 파일이 아니라 **import되는 패키지**다.
    # 단일 기준(`yt_dlp`)은 [ADR-017]에서 `_MULTI_MARKER_PACKAGE`로 옮겼다.
    # 폴더 하나만으로는 3,000개 파일의 결손을 잡지 못한다(실측 7/7 통과).
    # 여기선 두 기준 사이의 어긋남만 막는다(중복 판정 방지).
    "ytdlp": "yt_dlp",
    # [F2] 플러그인 산출물 — whl 해제 시 최상위에 놓이는 네임스페이스 패키지.
    # ytdlp 선례와 같은 수준이다: 폴더 존재 + (아래 ROOT 표식과 함께) 결손 판정.
    # 파일 단위 표식은 상류 개명에 취약하므로 두지 않는다.
    "ytdlp_plugins": "yt_dlp_plugins",
}

# ffmpeg/ffprobe는 **형제 파일** 관계다 — 같은 디렉터리에 나란히 있다.
# 경로가 아니라 이름으로 묶어야 bin/이든 Cellar든 동일하게 판정된다.
_SIBLING_PACKAGE = {
    "ffmpeg": ("ffmpeg", "ffprobe"),
}


# [ADR-017] 여러 표식을 **전부** 봐야 하는 컴포넌트.
#
# [왜 yt-dlp만 이 표를 쓰는가 — 실측]
# yt_dlp는 파일 3,000개가 넘는데, 종전 기준은 `yt_dlp/` **폴더 하나**뿐
#이었다. 그래서 아래 7개 결손 시나리오에서 **전부 True**를 반환했다
# (폴더가 살아 있으면 통과). 게다가 그 폴더에 import를 걸어도
# __init__.py가 없으면 namespace 패키지로 통과해버린다(실측).
#
#   ② __init__.py 삭제  → 폴더만 보면 통과 / import도 통과 / 실제 사용 불가
#   ⑥ __init__.py 빈 파일 → 폴더만 보면 통과 / import도 통과 / 실제 사용 불가
#   ③ extractor/ 삭제   → 폴더만 보면 통과
#   ⑤ utils/ 삭제       → 폴더만 보면 통과
#   ⑦ networking/ 삭제  → 폴더만 보면 통과
#   ⑧ YoutubeDL.py 삭제 → 폴더만 보면 통과
#
# [이 표가 잡는 것 / 못 잡는 것 — 정직하게]
#   잡음: ② ③ ⑤ ⑦ ⑧ (5건) — 전부 파일 1ms 스캔으로 판정
#   못 잡음: ⑥ (빈 파일) — 존재하기만 하면 통과. **import가 필요하다.**
#   ⑥은 heal 시점의 2단계 판정이 잡는다. 매 기동 판정에 import를 넣으면
#   0.14초 + 게이트가 무거워져 L0 계약(subprocess 0회, ~1ms)을 깬다.
#   이 한계를 남긴 채 두는 게 맞다 — 없는 것을 "있다"고 하지 않는 편이 낫다.
_MULTI_MARKER_PACKAGE = {
    "ytdlp": (
        "yt_dlp/__init__.py",   # ② — namespace 패키지 함정
        "yt_dlp/YoutubeDL.py",  # ⑧ — 실행 진입점
        "yt_dlp/extractor",    # ③ — 추출기
        "yt_dlp/networking",   # ⑦ — 요청 계층
        "yt_dlp/utils",        # ⑤ — 공용 유틸
    ),
}

# 배포물 루트를 찾을 때 쓰는 **대표 표식** — 실행 파일이 사는 디렉터리.
# [배치 근거 — 실측] node tarball은 `node/bin/node` + `node/lib/…`,
# ffmpeg은 `ffmpeg/bin/ffmpeg`(+ffprobe), Homebrew bottle은
# `ffmpeg/Cellar/ffmpeg/9.0.2/bin/…`다. 셋 다 **bin/에 실행 파일이 있고
# 그 부모가 배포물 루트**다.
# [잘못 잡았던 것] 처음에 ffmpeg의 마커를 `ffprobe`로 두었더니,
# ffprobe가 없는 **손상 상태**에서는 루트를 찾지 못하고 `/Users`까지
# 올라가 버렸다(실측 — 정상 상태에서도 intact=False가 났다).
# 루트 판별 표식은 **정상 상태에 반드시 존재하는 것**이어야 한다.
# 손상된 항목으로는 루트를 찾을 수 없다.
_ROOT_MARKER = {
    "node": ("bin",),
    "ffmpeg": ("bin",),
    "bgutil-ytdlp-pot-provider": ("server",),
    "bgutil": ("server",),
    # [F2] 플러그인 배포물 루트 — `yt_dlp_plugins`가 사는 디렉터리.
    "ytdlp_plugins": ("yt_dlp_plugins",),
    # [ADR-017] yt-dlp 표식을 **갱신**(추가가 아니라 교체) — 실측으로 확정.
    #
    # [왜 교체인가] 이전엔 이 컴포넌트에 표식이 **아예 없었다.** 그래서
    # `_deploy_root`가 None을 반환했고, `component_intact`는
    # "기준이 없는 컴포넌트 — 존재만으로 통과"로 넘어가 **모든 결손을
    # 통과**시켰다. 표식 없는 컴포넌트를 관용하면 심판이 없는 경기로 된다.
    #
    # [제거로 확정된 사실 — 실측] 폴더 하나(`yt_dlp`)만으로는 부족하다.
    # extractor/ 를 통째로 지워도 통과했다. 그래서 파일 2개까지 본다.
    # (`_MULTI_MARKER_PACKAGE`가 나머지 3종을 맡는다)
    "ytdlp": ("yt_dlp/__init__.py",),
}


def _sibling_package_intact(name: str, root: Path) -> bool:
    """형제로 묶인 패키지 구성원이 모두 있는가 (ffmpeg/ffprobe)."""
    members = _SIBLING_PACKAGE.get(name)
    if not members:
        return True
    root = Path(root)
    # root가 파일이면 그 부모가 패키지 루트, 디렉터리면 자기 자신
    pkg_dir = root if root.is_dir() else root.parent
    exe = _exe_suffix()
    for member in members:
        candidate = pkg_dir / f"{member}{'' if pkg_dir.name == 'bin' else exe}"
        if not candidate.is_file() and not (pkg_dir / member).is_file():
            return False
    return True


def component_artifact(name: str) -> str:
    """컴포넌트 **산출물**의 상대 경로 (`component_intact` 기준, SSOT).

    [왜 accessor가 필요한가 — P3-15a]
    `_COMPONENT_INTEGRITY`는 private 표라 실행 코드(`built_server_js`)가
    직접 import하면 결합이 생기고, 나중에 표가 이름이 바뀌면
    실행 쪽만 조용히 어긋난다. **경로 일원화의 기준**으로 쓰려면
    public 출구가 있어야 한다. 값은 여기 한 곳에 남긴다.

    [무결성 판정이 아니라 경로 제공]
    여기서는 "어디에 있어야 하는가"만 답한다. 온전한지는 `component_intact`.
    """
    return _COMPONENT_INTEGRITY.get(name, "")


def component_intact(name: str, root: Path) -> bool:
    """컴포넌트가 **쓸 수 있는 패키지**인가 — 무결성 판정 SSOT.

    [SSOT — v3.13.0 P3-8] 의존성 무결성 판정의 **유일한 기준**이다.
    파일이 있다는 건 아무것도 증명하지 않는다. "경로가 있다"와
    "패키지가 온전하다"는 다른 사실이고, 종전엔 그것을 3곳이 각자
    다르게 판단했다.

    [입력 계약 — resolver가 준 경로]
    `root`는 **실행 파일 경로**다(`ffmpeg_exe()`/`node_exe()` 결과).
    배치 모양은 설치 방법마다 다르다:
      - `ffmpeg/bin/*`            (직접 배치)
      - `ffmpeg/Cellar/…/bin/*`    (Homebrew bottle — `ffmpeg_exe()`가
                                  `os.walk`로 찾는 그 경로)
    그래서 판정 기준을 **경로로 하드코딩하지 않는다** — 같은 패키지의
    **구성원 관계**로 본다.

    [배포물 루트 판별 — 실측으로 잡은 함정]
    파일의 부모가 배포물 루트라는 가정이 **틀렸다**:
        node/bin/node  →  부모 `node/bin/`
        실제 npm 위치  →  `node/lib/node_modules/npm/package.json`
    `lib`은 `bin`의 형제다. 부모를 루트로 삼으면 `bin/lib`을 찾아
    node가 영영 불완전이 된다(실측: heal이 매 기동 트리거되며 반복 실패).
    그래서 루트는 **요구 항목의 첫 세그먼트와 `bin`이 나란히 있는
    디렉터리**로 판별한다.

    [is_stale은 이 함수를 쓰지 않는다 — 비대칭이 의도다]
    두 소비자가 다른 것을 준다:
      - `is_stale`            : manifest의 `install_path` = **디렉터리**
      - `_resolve_component`  : resolver의 실제 **파일**
    `is_stale`의 질문은 "다시 받을 **필요**가 있는가"다. 이미 실행 가능한
    ffmpeg을 찾았다면 셀 필요가 없다 — Cellar에 있으면 매 기동 20MB를
    다시 받는 셈이다. 그래서 `is_stale`은 **디렉터리 존재**만 보고,
    **무결성 판정**은 여기(resolver 경로)에서 한다. 느슨함은 heal이 메운다:
    판정 실패 → deps FAIL → `ensure_ffmpeg()` → 실제 재수급.
    여기서까지 무결성을 보면 Cellar 배치에서 무한 재수급이 생긴다.

    [판정에 넣지 않은 것 — 이유]
    전체 해시·실행 검증은 여기 없다. 이 판정은 **기동마다 전 컴포넌트**에 대해
    돌아가므로 파일 읽기까지 하면 비용이 크다(ffmpeg 21MB + node 113MB =
    해시만 190ms 이상). 대신 존재 + 0바이트 여부(`stat` 1회)까지만 본다.
    전체 해시는 `Verifier`가 **수급 직후** 1회 수행하고 `verify_content()`가
    실행 실패 시 대조한다 (F12 2층). 두 판정의 대상이 다르다 — 하나가 다른
    것을 대체하는 게 아니다.

    Returns:
        bool: 기준이 없는 컴포넌트는 True. 기준이 있으면 전부 있어야 한다.
    """
    root = Path(root)
    base = _deploy_root(name, root)
    if base is None:
        return True  # 기준이 없는 컴포넌트 — 존재만으로 통과

    # ① 형제 패키지 구성원 (ffmpeg + ffprobe) — 같은 디렉터리에 나란히
    # [F12] 존재 + 0바이트 여부까지 본다 (stat 1회, 해시 없음).
    members = _SIBLING_PACKAGE.get(name)
    if members:
        exe = _exe_suffix()
        for member in members:
            if not (_nonempty(base / f"{member}{exe}")
                    or _nonempty(base / member)
                    or _nonempty(base / "bin" / f"{member}{exe}")
                    or _nonempty(base / "bin" / member)):
                return False

    # ② 같은 배포물의 다른 서브트리 (node → lib/node_modules/npm)
    # Windows용 zip은 node_modules가 루트에 있으므로 lib/ 없을 때 루트도 확인
    required = _COMPONENT_INTEGRITY.get(name)
    if required and not _nonempty(base / required):
        # Windows 폴백: 루트에 node_modules가 있는 경우
        if name == "node" and required == "lib/node_modules/npm/package.json":
            windows_fallback = "node_modules/npm/package.json"
            if _nonempty(base / windows_fallback):
                return True
        return False
    # ③ [ADR-017] yt-dlp의 **구성원 전체** — 디렉터리 하나로는 부족하다
    marks = _MULTI_MARKER_PACKAGE.get(name)
    if marks:
        for m in marks:
            if not _nonempty(base / m):
                return False
    # ④ [L0 공백 수리 — 실측 2026-09-30]
    # `_deploy_root`는 대표 표식(`bin`)을 못 찾으면 **가장 가까운 조상**을
    # 루트로 돌려준다. node 실행 파일만 지우면 `bin/`이 사라져 루트 판별이
    # 실패하고, 조상(`node/`)에서 `lib/node_modules/npm/package.json`을 찾아
    # **정상으로 통과**했다(실측: `component_intact=True, missing=()`).
    #
    # `_deploy_root` docstring은 "못 찾으면 아래 existence가 실패시킨다"고
    # 약속하지만, `root`가 **실행 파일 경로**로 주어졌는데 아무도 그
    # 파일을 보지 않았다. 실행 파일을 **필수 구성원**으로 여기서 본다.
    # (ffmpeg는 ①의 형제 표가, bgutil은 ③이 이미 처리한다)
    # ④ node 실행 파일 (ADR-020) — 존재 자체가 사실이지 확장자가 아니다.
    # Windows 레이아웃 픽스처를 posix에서 돌려도 허용 (Task 4 E2E).
    if name != "node":
        return True
    return any(
        _nonempty(base / loc / n)
        for loc in ("bin", "")
        for n in ("node", "node.exe")
    )


def missing_members(name: str, root: Path) -> tuple[str, ...]:
    """없는 구성원 목록 — `component_intact`와 **같은 표**를 쓴다.

    [왜 별도 함수인가] 판정(bool)만으로는 진단할 수 없다. F12에
    "어떤 파일이 없었나"를 남겨야 사람이 원인을 안다. 판정과 진단이
    다른 표를 쓰면 둘이 어긋나므로 **반드시 같은 표를 쓴다.**
    """
    root = Path(root)
    base = _deploy_root(name, root)
    if base is None:
        return ()
    missing: list[str] = []

    members = _SIBLING_PACKAGE.get(name)
    if members:
        exe = _exe_suffix()
        for member in members:
            if not (_nonempty(base / f"{member}{exe}")
                    or _nonempty(base / member)
                    or _nonempty(base / "bin" / f"{member}{exe}")
                    or _nonempty(base / "bin" / member)):
                missing.append(member)

    required = _COMPONENT_INTEGRITY.get(name)
    if required and not _nonempty(base / required):
        # Windows 폴백: 루트에 node_modules가 있으면 missing으로 보고하지 않음.
        # (긍정 조건으로 서술 — 빈 `pass` 분기를 두지 않는다.)
        node_windows_layout = (
            name == "node"
            and required == "lib/node_modules/npm/package.json"
            and _nonempty(base / "node_modules/npm/package.json")
        )
        if not node_windows_layout:
            missing.append(required)

    for m in _MULTI_MARKER_PACKAGE.get(name, ()):
        if not _nonempty(base / m):
            missing.append(m)
    # ④ node 실행 파일 (ADR-020) — 판정과 **같은 표**를 쓴다.
    # [_deploy_root docstring] "못 찾으면 아래 existence가 실패시킨다"는 약속이
    # 실제로 성립하지 않았다 — root가 실행 파일 경로인데 아무도 그 파일을
    # 안 봤다. 그래서 실행 파일을 필수 구성원으로 넣는다.
    # ④ node 실행 파일 (ADR-020) — 판정과 **같은 표**를 쓴다.
    if name == "node" and not any(
        _nonempty(base / loc / n)
        for loc in ("bin", "")
        for n in ("node", "node.exe")
    ):
        missing.append("bin/node")
    return tuple(missing)


def _nonempty(p: Path) -> bool:
    """stat-only 존재+내용 판정 — 0바이트 바이너리를 잡는다.

    [F12 1층] 기동 시 intact는 이 함수만 쓴다. `stat` 1회라 비용은 0ms급.
    크기 판정은 **실행 파일**(무확장·`.exe`)에만 적용한다: 빈
    `__init__.py`는 합법이라 존재 판정이어야 한다(ADR-017 ⑥ — 빈 파일은
    import 판정에 맡기고 여기서 잡지 않는다). 0바이트 ffmpeg/node 같은
    실행 불능 바이너리는 여기서 FAIL로 heal을 움직인다.
    """
    try:
        if p.is_dir():
            return True
        if not p.is_file():
            return False
        return not (p.suffix in ("", ".exe") and p.stat().st_size == 0)
    except OSError:
        return False


def _content_marker_rels(name: str, root: Path) -> list[str]:
    """내용 해시 대상 — intact 표가 보는 파일만 (디렉터리 제외).

    [단일 출처] intact 판정 표(`_COMPONENT_INTEGRITY`·`_SIBLING_PACKAGE`·
    `_MULTI_MARKER_PACKAGE`·node 바이너리)와 같은 집합에서 파일만 추린다.
    표가 바뀌면 해시 대상도 함께 바뀌므로 둘이 어긋나지 않는다.
    """
    root = Path(root)
    cands: list[str] = []
    single = _COMPONENT_INTEGRITY.get(name)
    if single:
        cands.append(single)
    cands.extend(_MULTI_MARKER_PACKAGE.get(name, ()))
    for member in _SIBLING_PACKAGE.get(name, ()):
        for loc in ("bin", ""):
            for suffix in ("", _exe_suffix(), ".exe"):
                cands.append(str(Path(loc) / f"{member}{suffix}"))
    if name == "node":
        for loc in ("bin", ""):
            for n in ("node", "node.exe"):
                cands.append(str(Path(loc) / n))
    seen: list[str] = []
    for rel in cands:
        if rel not in seen and (root / rel).is_file():
            seen.append(rel)
    return seen


def _sha256_file(path: Path) -> str:
    """파일 내용 해시 — `hashlib.file_digest` 단일 호출 (청크 크기는 다이제스트와 무관)."""
    import hashlib

    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def hash_content_markers(name: str, root: Path | str) -> dict[str, str]:
    """설치 직후 1회: 마커 파일 해시 기록용 {상대경로: sha256}."""
    root = Path(root)
    return {rel: _sha256_file(root / rel) for rel in _content_marker_rels(name, root)}


def verify_content(
    manifest: "ProvisionManifest", name: str, base_dir: Path | str
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """기록 해시와 현재 파일 대조 — (변조 목록, 결손 목록).

    [호출 시점] 실행 실패 시 1회 (heal 진입 전). 기동 intact는 부르지
    않는다 — 여기는 해시를 읽으므로 느리다. 기록이 없으면 ((), ())로
    "판단 불가"를 반환하고 호출부가 정상 복구로 진행한다.
    """
    rec = manifest.components.get(name)
    if rec is None or not rec.file_sha256:
        return (), ()
    base = Path(base_dir) / rec.install_path
    mismatched: list[str] = []
    missing: list[str] = []
    for rel, recorded in rec.file_sha256.items():
        target = base / rel
        if not target.is_file():
            missing.append(rel)
            continue
        try:
            if _sha256_file(target) != recorded:
                mismatched.append(rel)
        except OSError:
            missing.append(rel)
    return tuple(mismatched), tuple(missing)


def _deploy_root(name: str, root: Path) -> Path:
    """실행 파일 경로에서 배포물 루트를 찾는다.

    [판별] `root`의 조상을 최대 4단계 올라가며 **compo넌트의 대표 표식**이
    존재하는 첫 디렉터리를 찾는다. `bin`이나 `lib`처럼 이식적인 이름
    (버전·플랫폼에 따라 안 있을 수 있음)을 기준으로 삼지 않는다.
    컴포넌트마다 루트를 알려 주는 **대표 표식**이 필요하다:
        node   → `lib/node_modules/npm/package.json` (npm은 어디서든 따라온다)
        ffmpeg → `ffprobe`                        (ffmpeg 패키지의 다른 절반)
        bgutil → `server`                        (빌드 산출물의 상위)
    깊이 제한이 있어 무한 탐색이 없고, 최대 수십 개의 `stat`뿐이다
    (1단계 stat 0.03ms 실측 — 무시할 만하다).
    """
    marker = _ROOT_MARKER.get(name)
    if not marker:
        return None
    probe = Path(root)
    if not probe.is_dir():
        probe = probe.parent
    for _ in range(4):
        for m in marker:
            if (probe / m).exists():
                return probe
        if probe.parent == probe:
            break
        probe = probe.parent
    return probe  # 못 찾으면 가장 가까운 곳 — 아래 existence가 실패시킨다


def _exe_suffix() -> str:
    from minint.infra.os_platform import exe_suffix

    return exe_suffix()


@dataclass
class ProvisionManifest:
    schema_version: int = 1
    components: dict[str, ComponentRecord] = field(default_factory=dict)
    # [v3.13.0] 컴포넌트별 과거 레코드 — 롤백 메타데이터.
    # 구조: {컴포넌트명: [ComponentRecord, ...]} (최근 것이 앞).
    # 이 dict는 "어느 버전이었는가"만 남긴다. **되돌릴 파일은 없다** —
    # 의존성은 writable_base에만 있고 배포판에 동봉하지 않으므로
    # (HANDOVER §4.2) 경로를 기록하면 "되돌릴 곳이 있다"는 거짓말을
    # 데이터 구조로 남기게 된다.
    history: dict[str, list[ComponentRecord]] = field(default_factory=dict)
    last_check: float = 0
    last_full_update: float = 0

    MANIFEST_FILENAME = "manifest.json"
    # 이력 상한 — 무한 증식하면 manifest가 앱 상태 파일을 먹는다.
    # 새 수급이 잦은 컴포넌트(ffmpeg/node)는 한 달에 수십 회 바뀐다.
    HISTORY_LIMIT = 10

    @classmethod
    def load(cls, base_dir: Path) -> "ProvisionManifest":
        """의존성 레지스트리를 읽는다.

        v4.0.0부터 `manifest.json`만 읽는다. 사용자 설정의 `deps` 키와
        `provision_manifest.json`은 지원하지 않는다.
        """
        path = base_dir / cls.MANIFEST_FILENAME
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                comps = {
                    k: ComponentRecord(
                        **{
                            **v,
                            "provenance": (
                                AcquisitionProvenance(**v["provenance"])
                                if v.get("provenance")
                                else None
                            ),
                        }
                    )
                    for k, v in data.get("components", {}).items()
                }
                return cls(
                    schema_version=data.get("schema_version", 1),
                    components=comps,
                    history={
                        k: [ComponentRecord(**r) for r in v]
                        for k, v in (data.get("history") or {}).items()
                    },
                    last_check=data.get("last_check", 0),
                    last_full_update=data.get("last_full_update", 0),
                )
            except Exception as e:  # noqa: BLE001 — 매니페스트 손상 시 raw 버스 로깅 후 기본값
                from minint.foundation.diagnostics import raw_log_handler as raw_log
                from minint.foundation.diagnostics.log_emitter_service import (
                    emit_error_standard,
                )
                raw_log.raw("DEPS", emit_error_standard("DEPS", "DEPS", "manifest load error", f"{type(e).__name__}: {e}"), to_tui=False)
        return cls()

    def save(self, base_dir: Path) -> None:
        """수급 결과를 원자적 기록.

        `manifest.json`만 기록한다. 사용자 설정 파일과 의존성 상태를
        함께 저장하지 않는다.
        """
        path = base_dir / self.MANIFEST_FILENAME
        data = {
            "schema_version": self.schema_version,
            "components": {k: asdict(v) for k, v in self.components.items()},
            # [v3.13.0] 이력 직렬화 — 비어 있으면 키 자체를 생략해
            # 구버전과 같은 형태를 유지한다(불필요한 노이즈 방지).
            **(
                {"history": {k: [asdict(r) for r in v] for k, v in self.history.items() if v}}
                if any(self.history.values())
                else {}
            ),
            "last_check": self.last_check,
            "last_full_update": self.last_full_update,
        }
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            handle.write(json.dumps(data, indent=2, ensure_ascii=False))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        # [G-2] manifest는 수급 지시서다 — 타사용자 읽기 차단 (0600).
        try:
            os.chmod(path, 0o600)
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass

    def is_stale(self, name: str, latest_version: str, base_dir: Path | None = None) -> bool:
        """manifest 버전 vs 최신 버전 비교 및 **실제 사용 가능 여부** 확인.

        [v3.13.0 P3-3] 종전엔 `base_dir / install_path`의 **존재**만
        봤다. 그런데 node·ffmpeg·bgutil의 `install_path`는 **디렉터리**
        ("node", "ffmpeg", "bgutil-ytdlp-pot-provider")이므로, 바이너리
        하나만 사라져도 디렉터리는 남아 "최신"으로 통과했다.

        실측 재현 (2026-09-29, 실제 앱 기동):
            $ rm ~/.config/minint/node/bin/node
            02:32:52  resolved node: v22.23.3        ← 조회 성공
            02:32:53  queue download: ffmpeg         ← ffmpeg만 큐에 들어감
                      ★ node의 queue download 줄이 없음
            45초 동안 node가 복구되지 않았다.
        같은 3분 안에 112MB를 받아야 했다.

        [왜 P1에서 고치지 않았나] v3.13.0이 `_resolve_component(intact=…)`로
        node/npm 부분 손상을 잡았으나 **yt-dlp 경로에만** 넣었다.
        같은 버그가 판정하는 **다른 함수(is_stale)**에 그대로 남아 있었다.
        한 줄을 고쳤다고 판정이 고쳐진 줄 알았다 — 이 테스트가 그걸 잡는다.

        [무결성 판정을 안 하는 이유 — v3.13.0 P3-8]
        여기는 "**다시 받을 필요가 있는가**"만 답한다. 컴포넌트 루트
        디렉터리(`ffmpeg/`)가 있으면 "받지 않는다"가 정답이다 — 이미
        설치된 20MB를 매 기동 다시 받지 않기 위해서다.
        패키지 구성원(ffprobe)까지 보는 **무결성 판정**은
        `component_intact()`가 resolver의 실제 파일 경로에서 수행한다
        (P3-8). 이 둘은 다른 질문에 답한다:
            is_stale          "셋을까?"          → 느슨하게
            component_intact  "쓸 수 있는가?"      → 정확하게
        느슨함은 heal이 메운다: 무결성 판정 실패 → deps FAIL → 재수급.
        여기서까지 무결성을 보면 Cellar 배치(깊은 경로)에서 매 기동
        20MB를 다시 받는 **무한 재수급**이 생긴다.
        """
        # [ADR-017] 판정 로직을 `verdict.classify`로 옮겼다.
        #
        # [느슨함 계약 — 절대 깨면 안 된다]
        # 이 함수는 **"받을 필요가 있는가"만** 답한다. 패키지 구성원
        # (ffprobe·extractor/)까지 보면 Cellar 배치에서 매 기동 20MB를
        # 다시 받는 **무한 재수급**이 된다 (test_dependency_verdict_ssot가
        # 이 계약을 지킨다). 그래서 여기서는 **루트 디렉터리 존재와
        # deps/registry 대조만** 본다.
        #
        # 구성원 판정은 `component_intact()`가 한다. 그리고 그 실패가
        # heal을 움직이는 경로는 따로 있다:
        #     _check_deps → DAMAGE → deps FAIL → heal → 재수급
        # 즉 **느슨함은 heal이 메운다.** 여기가 조여지면 heal이 메울
        # 자리가 사라져 무한 재수급이 된다.
        #
        # [UPDATE는 여기서 True다] 구버전은 "받을 필요가 있다"가 맞다.
        # 다만 DAMAGE와 **사유가 다르다** — 그 구분은 Verdict가 담는다.
        from minint.infra.provisioning.resolver import MIRROR_REGISTRY
        from minint.infra.provisioning.verdict import classify

        rec = self.components.get(name)
        spec = MIRROR_REGISTRY.get(name)
        expected_path = spec.install_rel_path if spec else None

        if base_dir is None:
            # 경로가 없으면 산출물 대조가 불가능하다. 버전만 본다.
            if not rec:
                return True
            from minint.infra.updater import is_version_equal

            return not is_version_equal(rec.version, latest_version)

        # [느슨함 — check_integrity는 여기서 **무조건 False**다]
        # 루트 디렉터리 존재는 `classify`가 DAMAGE(③)로 처리한다.
        # 구성원은 보지 않는다. 보이면 Cellar 배치에서 매 기동 20MB를
        # 다시 받는 무한 재수급이 된다(test_dependency_verdict_ssot 계약).
        # 구성원 판정은 `_check_deps`의 `component_intact`가 하고,
        # 그 실패가 heal을 움직인다. **느슨함은 heal이 메운다.**
        v = classify(
            name,
            rec.version if rec else None,
            rec.install_path if rec else None,
            expected_path,
            Path(base_dir),
            expected_version=latest_version,
            check_integrity=False,
        )
        return v.needs_provision

    def get_record(self, name: str) -> ComponentRecord | None:
        return self.components.get(name)

    def get_history(self, name: str) -> list[ComponentRecord]:
        """컴포넌트의 과거 레코드 (최근 것이 앞, 빈 리스트면 없음).

        [v3.13.0] **쓰기 전용 장부의 읽기 accessor다.** 실제로 소비하는
        로직(롤백·downgrade 감지)은 P3에서 추가한다 — 이 프로젝트에는
        **되돌릴 파일이 없다**(의존성은 `~/.config/minint`에만 있고 배포판에
        동봉하지 않는다). 지금 이 accessor는 상태 파일이 손상됐을 때
        무엇이 깔려 있었는지 확인하는 진단 용도에 한정된다.
        """
        return list(self.history.get(name, []))

    def update_component(self, record: ComponentRecord) -> None:
        """현재 레코드를 갱신하고 **이전 레코드를 이력으로 밀어 넣는다**.

        [v3.13.0] 종전엔 그냥 덮어써서 이전 버전의 흔적이 0이었다.
        롤백의 전제조건이 "어느 버전이었는가"이므로 그것만 남긴다.

        [같은 버전은 이력에 안 넣는 이유] 커밋터는 수급 결과가 나올 때마다
        기록하므로 버전이 같을 때(재시도·idempotent 재실행) 같은 항목이
        반복된다. 무한 증식하면 manifest가 앱 상태 파일을 먹는다.
        """
        previous = self.components.get(record.name)
        if previous is not None and not _same_version(previous, record):
            entries = self.history.setdefault(record.name, [])
            entries.insert(0, previous)
            del entries[self.HISTORY_LIMIT:]
        self.components[record.name] = record
