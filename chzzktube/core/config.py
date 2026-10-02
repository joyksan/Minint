import importlib
import json
import os
import shutil
import sys


def _repo_root():
    """저장소 루트 — chzzktube/core/config.py 기준 parents[2] 고정."""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def resolve_dirs():
    """실행 모드에 따라 소스/설정 Base 경로를 결정. (frozen 여부 기반)

    Dev: 저장소 루트 고정 — config.py가 chzzktube/core/로 이동해도
    dl_config.json·logs/ 생성 위치는 이전(루트)과 동일하다.
    frozen: sys._MEIPASS + exe 디렉터리 (기존 계약 유지).
    """
    if getattr(sys, "frozen", False):
        base_dir = sys._MEIPASS
        config_dir = os.path.dirname(sys.executable)
    else:
        base_dir = _repo_root()
        config_dir = base_dir
    assert os.path.isdir(base_dir), base_dir
    return base_dir, config_dir


def is_frozen() -> bool:
    """단일 진실: 실행 환경의 frozen 여부.

    호출부는 이 함수를 직접 쓰지 말 것 — 경로 리졸버가 캡슐화한다.
    """
    return getattr(sys, "frozen", False)


_APP_NAME = "ChzzkTube"
APP_NAME = _APP_NAME
APP_VERSION = "v4.0.0"
_APP_VERSION = APP_VERSION  # 하위 호환 별칭


def writable_base():
    """쓰기 보장 앱 상태 루트 — 설정·로그·의존성(node/ffmpeg/ytdlp/PO) 공용.

    [경로 계약 v3.12.7]
    - Windows: %LOCALAPPDATA%/ChzzkTube
    - macOS / Linux: ~/.chzzktube

    설정(dl_config.json)·로그(logs/)·의존성이 모두 이 한 곳에 모인다.
    분산되면 "앱 상태"의 위치가 실행 모드마다 달라져
    포터블 사용자가 자기 데이터가 어디 갔는지 알 수 없게 된다.

    [플랫폼 가드] LOCALAPPDATA는 Windows 전용 환경변수다. macOS/Linux에서
    같은 이름의 변수가 우연히 존재하면 엉뚱한 경로로 새므로
    sys.platform으로 명시적으로 가드한다.
    """
    if sys.platform == "win32":
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            return os.path.join(local_appdata, _APP_NAME)
    return app_data_dir()


def app_data_dir() -> str:
    """OS 표준 앱 데이터 디렉터리 (P3-16 / ADR-011).

    [경로 계약 — 이전]
        Windows: %LOCALAPPDATA%/ChzzkTube
        macOS / Linux: ~/.chzzktube          ← 표준을 벗어났다

    [경로 계약 — 현재]
        macOS   : ~/Library/Application Support/ChzzkTube/
        Linux   : ~/.local/share/ChzzkTube/
        Windows : %LOCALAPPDATA%/ChzzkTube/   (변경 없음)

    [왜 `~/.chzzktube`를 버리는가]
    deps가 395M 산다. 앱을 지웠을 때 사용자가 "설정이 왜 사라졌지"를 겪는
    지점이며, 백업 도구가 기본적으로 모르는 위치다. OS 표준을 쓰면
    사용자가 "앱 지원 데이터"라는 익숙한 자리에서 찾는다.

    [플랫폼 가드] LOCALAPPDATA는 **Windows 전용 환경변수**다. macOS/Linux에서
    같은 이름의 변수가 우연히 존재하면(컨테이너·에뮬레이터 등) 엉뚱한
    경로로 새므로 `sys.platform`으로 명시적으로 가드한다.
    """
    if sys.platform == "win32":
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            return os.path.join(local_appdata, _APP_NAME)
        # LOCALAPPDATA 없이 Windows까지 도달했다면(환경변수 누락)
        # 조용히 Unix 경로로 떨어지지 않게 이어 붙인다.
        userprofile = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        return os.path.join(userprofile, "AppData", "Local", _APP_NAME)
    if sys.platform == "darwin":
        return os.path.join(
            os.path.expanduser("~"), "Library", "Application Support", _APP_NAME
        )
    return os.path.join(os.path.expanduser("~"), ".local", "share", _APP_NAME)


def default_download_dir() -> str:
    """OS별 기본 다운로드 폴더 (P3-16 / ADR-011).

    [앱 상태와 다른 곳을 쓰는 이유]
    deps·로그·설정은 **앱이 소유**하지만 다운로드한 영상은 **사용자가 소유**한다.
    앱 데이터 루트에 영상을 두면 앱을 지울 때 영상도 함께 사라진다.

    [Windows를 하드코딩하지 않는 이유]
    Windows의 다운로드 폴더는 **사용자가 이름을 바꿀 수 있고 로케일에 따라
    달라진다**("Downloads" / "내 다운로드"). `KnownFolder` API가
    `FOLDERID_Downloads`로 실제 경로를 준다. 하드코딩하면 그 사용자는
    존재하지 않는 폴더를 받는다. → ctypes SHGetKnownFolderPath 사용.
    """
    if sys.platform == "win32":
        known = _windows_known_folder("Downloads")
        if known:
            return known
        userprofile = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        return os.path.join(userprofile, "Downloads")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Downloads")
    # Linux: XDG 표준. `xdg-user-dir`이 실제 경로를 준다(로케일 반영).
    xdg = _xdg_user_dir("DOWNLOAD")
    if xdg:
        return xdg
    return os.path.join(os.path.expanduser("~"), "Downloads")


def _windows_known_folder(folder_name: str) -> str | None:
    """Windows KnownFolder API로 실제 경로 (실패 시 None).

    [왜 API인가] 폴더 이름이 사용자 설정·로케일에 따라 달라진다.
    GUID를 하드코딩하고 SHGetKnownFolderPath를 부른다.
    """
    if sys.platform != "win32":
        return None
    # FOLDERID_Downloads = {374DE290-123F-4565-9164-39C4925E467B}
    folder_ids = {
        "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
        "Documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
    }
    guid = folder_ids.get(folder_name)
    if not guid:
        return None
    try:
        import ctypes

        # [왜 구조체가 필요한가]
        # CLSIDFromString의 시그니처는 HRESULT CLSIDFromString(LPCOLESTR, LPCLSID) —
        # **인자 2개**다. 두 번째 인자는 결과 수신 out-param 이다.
        # ctypes는 argtypes 미지정 시 인자 개수를 검증하지 않으므로, 인자를 하나만
        # 넘기면 쓰레기 포인터가 pclsid 자리로 전달되고 ole32가 그 자리에 16바이트를
        # 쓴다 → 하드웨어 접근 위반. 파이썬 예외가 아니므로 아래 except로 잡히지 않는다.
        #   실측: 인자 1개 호출은 "성공"했다가 메모리를 조용히 오염시킬 수 있다(UB).
        class _GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", ctypes.c_ulong),
                ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        ole32 = ctypes.windll.ole32  # type: ignore[attr-defined]
        shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
        clsid = _GUID()
        if ole32.CLSIDFromString(guid, ctypes.byref(clsid)) != 0:
            return None
        buf = ctypes.c_wchar_p()
        # KF_FLAG_DEFAULT = 0x0000
        # c_wchar_p는 포인터 래퍼라 byref가 "PWSTR* 자리"가 되고, DLL이 거기에
        # 쓴 문자열 포인터를 buf.value 가 그대로 읽는다.
        hr = shell32.SHGetKnownFolderPath(
            ctypes.byref(clsid), 0, None, ctypes.byref(buf)
        )
        if hr != 0:
            return None
        path = buf.value
        # ctypes는 c_wchar_p를 넘길 때 그 값(=문자열 주소)을 그대로 전달하므로
        # 해제 대상이 올바른 COM 할당 블록이다.
        ole32.CoTaskMemFree(buf)
        return path or None
    except Exception:  # noqa: BLE001 — ctypes 실패는 폴백으로 계속
        return None


def _xdg_user_dir(name: str) -> str | None:
    """`xdg-user-dir <NAME>` 실행 결과 (없으면 None)."""
    import subprocess

    try:
        r = subprocess.run(
            ["xdg-user-dir", name], capture_output=True, text=True,
            timeout=3, check=False,
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:  # noqa: BLE001 — 명령 없음/실패는 폴백으로 계속
        pass
    return None


BASE_DIR, _LEGACY_CONFIG_DIR = resolve_dirs()

# [경로 이관 v3.12.7] 설정·로그를 의존성과 같은 앱 상태 루트로 통합한다.
# 이전: dev=<repo>/ , frozen=exe옆  →  현재: writable_base() (dev/frozen 동일)
#
# 통합 이유: 앱 상태(설정·로그·의존성)가 한 곳에 있어야 포터블 사용자가
# 자기 데이터 위치를 예측할 수 있다. 분산되면 실행 모드마다 달라진다.
#
# 마이그레이션은 기동 시 1회만 수행한다 (migrate_legacy_state).
# 신규 경로에 이미 파일이 있으면 손대지 않는다 (멱등).
def _legacy_state_dir():
    """옛 설정·로그 위치 (마이그레이션 출발점) — 실행 모드에 따라 달라진다."""
    if getattr(sys, "frozen", False):
        return _LEGACY_CONFIG_DIR
    return _repo_root()


def _safe_state_file(name):
    """옛 경로의 파일을 새 경로로 1회성 이관 (없으면 아무 것도 하지 않음)."""
    if _legacy_state_dir() == writable_base():
        return False
    src = os.path.join(_legacy_state_dir(), name)
    dst = os.path.join(writable_base(), name)
    if not os.path.exists(src) or os.path.exists(dst):
        return False
    os.makedirs(writable_base(), exist_ok=True)
    try:
        shutil.move(src, dst)
        return True
    except OSError:
        return False


def _pre_p3_16_base() -> str | None:
    """P3-16 **이전** 앱 상태 루트 (이관 출발점). 지금과 같으면 None.

    [이전 계약]
        macOS / Linux: `~/.chzzktube`      ← 395M deps가 여기 있었다
        Windows      : `%LOCALAPPDATA%/ChzzkTube`

    [Windows는 이관이 필요 없다]
    Windows의 이전 경로가 이미 OS 표준이라 이전 경로 == 현재 경로다.
    그 경우 None을 돌려 아무것도 하지 않는다 — 자기 자신을 자기 자신에게
    옮기는 사고를 막는다.
    """
    if sys.platform == "win32":
        old = os.path.join(
            os.environ.get("LOCALAPPDATA")
            or os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "Local"),
            _APP_NAME,
        )
    else:
        old = os.path.join(os.path.expanduser("~"), ".chzzktube")
    if not os.path.isdir(old) or os.path.normpath(old) == os.path.normpath(
        app_data_dir()
    ):
        return None
    return old


def _move_preserving(src: str, dst: str) -> bool:
    """파일을 옮긴다 — 같은 볼륨이면 rename(메타데이터만), 아니면 복사.

    [왜 rename 우선인가]
    deps 395M를 실제로 복사하면 첫 실행이 수 분 걸린다. 같은 볼륨 내
    `os.rename`은 **데이터를 복사하지 않고 디렉터리 엔트리만 갱신**한다.
    다른 볼륨(외장 디스크 등)일 때만 `shutil.move`로 폴백한다.
    """
    if os.path.exists(dst):
        return False  # 목적지에 있으면 손대지 않는다 — 새 데이터를 지우지 않는다
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.rename(src, dst)
        return True
    except OSError:
        # EXDEV(다른 볼륨) 또는 rename 실패 → 복사로 폴백
        try:
            shutil.move(src, dst)
            return True
        except (OSError, shutil.Error):
            return False


def migrate_pre_p3_16_state() -> list[str]:
    """`~/.chzzktube` → OS 표준 앱 데이터 경로로 이관 (P3-16 / ADR-011).

    [이관 대상]
      - 의존성 4종 폴더 (`MIRROR_REGISTRY`의 `install_rel_path` 최상위)
      - `dl_config.json` (deps + 사용자 설정)
      - `provision_manifest.json` (구 형식 — 읽지 않지만 지우지 않는다)
      - `logs/` (사용자 확정: 보존)
      - `bgutil_server.log`

    [왜 `deps` 수정이 필요 없는가]
    `deps.install_path`는 **상대경로**다. 이관이 끝나면 새 루트를 자동으로
    따라간다. 절대경로였다면 395M를 받은 사용자가 전량 재수급을 겪는다.

    [멱등] 기동 시 매번 호출해도 안전하다. 옮길 것이 없으면 빈 리스트.
    [실패해도 조용히 넘어간다] 마이그레이션은 편의 기능이지 기동의 전제조건이 아니다.
    """
    old = _pre_p3_16_base()
    if not old:
        return []
    new = app_data_dir()
    if not os.path.isdir(old):
        return []

    moved: list[str] = []

    # 의존성 폴더는 registry가 SSOT — 경로 이름을 여기서 다시 박지 않는다.
    # 계층 경계: core -> infra 정적 역참조 방지를 위해 importlib로 지연 로드
    try:
        resolver_mod = importlib.import_module("chzzktube.infra.provisioning.resolver")
        mirror_registry = getattr(resolver_mod, "MIRROR_REGISTRY", {})

        top_dirs = {
            spec.install_rel_path.split("/")[0]
            for spec in mirror_registry.values()
            if getattr(spec, "install_rel_path", None)
        }
    except Exception:  # noqa: BLE001 — registry를 못 읽으면 이관하지 않는다
        top_dirs = set()

    for name in sorted(top_dirs) + [
        "dl_config.json", "provision_manifest.json",
        "logs", "bgutil_server.log",
    ]:
        src = os.path.join(old, name)
        if not os.path.exists(src):
            continue
        if _move_preserving(src, os.path.join(new, name)):
            moved.append(name)
    return moved


def migrate_legacy_state():
    """옛 경로의 설정·로그를 앱 상태 루트로 이관. 기동 시 1회 호출.

    이관 대상: dl_config.json, logs/
    실패해도 조용히 넘어간다 — 마이그레이션은 편한 기능이지 앱 기동의 전제조건이 아니다.
    """
    moved = []
    if _safe_state_file("dl_config.json"):
        moved.append("dl_config.json")
    legacy_logs = os.path.join(_legacy_state_dir(), "logs")
    new_logs = os.path.join(writable_base(), "logs")
    if os.path.isdir(legacy_logs) and not os.path.exists(new_logs):
        os.makedirs(writable_base(), exist_ok=True)
        try:
            shutil.move(legacy_logs, new_logs)
            moved.append("logs/")
        except OSError:
            pass
    return moved


CONFIG_DIR = writable_base()
CONFIG_FILE = os.path.join(CONFIG_DIR, "dl_config.json")


def resolve_icon_path() -> str:
    """플랫폼별 앱 아이콘 경로를 결정한다 (크로스 플랫폼: Windows / macOS / Linux).

    [경로 계약]
    - Windows: assets/icons/win/icon.ico (폴백: assets/icons/win/icon.png)
    - macOS  : assets/icons/mac/icon.icns (폴백: assets/icons/mac/icon.png)
    - Linux  : assets/icons/win/icon.png (폴백: assets/icons/mac/icon.png)
    - frozen 환경(_MEIPASS)과 소스 환경(BASE_DIR) 모두 동일 계층 구조를 참조한다.
    """
    icons_dir = os.path.join(BASE_DIR, "assets", "icons")
    if sys.platform == "win32":
        candidates = [
            os.path.join(icons_dir, "win", "icon.ico"),
            os.path.join(icons_dir, "win", "icon.png"),
            os.path.join(icons_dir, "mac", "icon.png"),
            os.path.join(icons_dir, "icon.png"),
            os.path.join(BASE_DIR, "assets", "icon.ico"),
        ]
    elif sys.platform == "darwin":
        candidates = [
            os.path.join(icons_dir, "mac", "icon.icns"),
            os.path.join(icons_dir, "mac", "icon.png"),
            os.path.join(icons_dir, "win", "icon.png"),
            os.path.join(icons_dir, "win", "icon.ico"),
            os.path.join(icons_dir, "icon.png"),
            os.path.join(BASE_DIR, "assets", "icon.ico"),
        ]
    else:
        candidates = [
            os.path.join(icons_dir, "win", "icon.png"),
            os.path.join(icons_dir, "mac", "icon.png"),
            os.path.join(icons_dir, "icon.png"),
            os.path.join(icons_dir, "win", "icon.ico"),
            os.path.join(icons_dir, "mac", "icon.icns"),
            os.path.join(BASE_DIR, "assets", "icon.ico"),
        ]

    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0]


def resolve_png_icon_path() -> str:
    """플랫폼별 PNG 아이콘 경로를 결정한다 (Windows 256x256, macOS 1024x1024)."""
    icons_dir = os.path.join(BASE_DIR, "assets", "icons")
    if sys.platform == "darwin":
        candidates = [
            os.path.join(icons_dir, "mac", "icon.png"),
            os.path.join(icons_dir, "win", "icon.png"),
            os.path.join(icons_dir, "icon.png"),
        ]
    else:
        candidates = [
            os.path.join(icons_dir, "win", "icon.png"),
            os.path.join(icons_dir, "mac", "icon.png"),
            os.path.join(icons_dir, "icon.png"),
        ]

    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0]


ICON_PATH = resolve_icon_path()
ICON_PNG_PATH = resolve_png_icon_path()
FONT_PATH = os.path.join(BASE_DIR, "assets", "CascadiaMono-VariableFont_wght.ttf")
LOG_DIR = os.path.join(CONFIG_DIR, "logs")

def yt_dlp_package_dir() -> str:
    """yt-dlp **파이썬 패키지**가 산는 디렉터리 — ADR-016 SSOT.

    [경로 계약 — 컴포넌트 폴더 관례를 따른다]
        macOS   : ~/Library/Application Support/ChzzkTube/yt-dlp
        Windows : %LOCALAPPDATA%/ChzzkTube/yt-dlp
        Linux   : ~/.local/share/ChzzkTube/yt-dlp

    ffmpeg→"ffmpeg", node→"node", bgutil→"bgutil-ytdlp-pot-provider"와
    **같은 관례**다. 이전의 `yt-dlp/yt-dlp`(바이너리)도 이 폴더를 썼고,
    ADR-016에서 **패키지**로 바뀌었을 뿐 폴더 계약은 그대로다.

    [왜 .pylib가 아니라 여기인가]
    `.pylib`는 "pip 오버레이"라는 이름이 성격을 규정한다. 하지만 실제로
    놓이는 것은 **앱이 소유하는 의존성 하나**이며, ffmpeg·node와 같은
    성격이다. 같은 성격에 다른 폴더를 쓰면 경로만으로 성격을 추론할 수
    없다. 컴포넌트 폴더로 통일한다.

    [구조]
        <이 경로>/yt_dlp/              ← 코드
        <이 경로>/yt_dlp-<ver>.dist-info/  ← 메타데이터(버전 판정 근거)
    sys.path에는 **이 디렉터리 자체**를 넣는다(`yt_dlp`가 바로 보이기 때문).
    """
    env_override = os.environ.get("CHZZKTUBE_YTDLP_DIR")
    if env_override:
        return os.path.abspath(env_override)
    return os.path.join(writable_base(), "yt-dlp")


def default_config():
    """기본 설정 딕셔너리 생성.

    [P3-16] `download_path` 기본값을 **OS 다운로드 폴더**로 바꿨다.
    이전엔 앱 상태 루트(`~/.chzzktube`)였는데, 앱을 지우면 사용자가 받은
    영상까지 함께 사라진다. deps·로그는 **앱이 소유**하지만 영상은
    **사용자가 소유**한다. → `default_download_dir()`.
    """
    return {
        "download_path": default_download_dir(),
        "container": "mp4",
        "embed_subtitles": False,
        "audio_only": False,
        "fast_download": True,
        "remove_duplicates": True,
        "auto_open_folder": True,
        "completion_action": "none",
        "play_sound": True,
        "max_video_res": "none",
        "pick_format": False,
        "filename_prefix": "none",
        "filename_suffix": "id",
        "browser_cookie": "auto",
        "cookie_file_path": "",
        # [v3.13.0] "yt_player_client" 키 삭제 — 순정 위임. 클라이언트 선택은
        # yt-dlp 체인의 몫이고, 앱이 지정하면 그 폴백을 덮어쓴다.
        "update_channel": "stable",
        "auto_update_check": True,
        # [외부툴 가변 설정 — client_opts._apply_* 헬퍼가 yt-dlp/ffmpeg
        #  옵션으로 배선한다. 새 키 추가 시 (1) 아래 기본값 (2) _apply_* 헬퍼
        #  (3) dialogs.py 체크박스/콤보 3점 세트를 함께 추가할 것.]
        "embed_thumbnail": False,          # 커버 썸네일 병합 (ffmpeg -c copy + 썸네일 주입)
        "embed_chapters": True,            # 챕터/메타데이터 병합 (mp4/mkv)
        "subtitle_langs": "all",           # 자막 언어 (all/ko,en/ko 등, embed_subtitles와 연동)
        "concurrent_fragments": 4,         # 병렬 조각 수 (fast_download와 연동)
    }

# [앱 상태 키 v3.12.7] 설정 파일 최상위에 함께 기록되는 비-사용자 설정.
# 의존성 버전 레지스트리(deps)가 여기에 산다 — provision_manifest.json을 대체한다.
#
# [왜 여기에 두는가] 이 파일의 존재 자체가 "앱을 한 번이라도 실행했다"는 신호다.
# deps까지 함께 있으면 첫 실행 판별이 설정 파일 하나로 끝나고,
# 설정·로그·의존성이 앱 상태 루트 한 곳에 모인다.
_STATE_KEYS = ("deps",)

def migrate_manifest_to_state() -> bool:
    """provision_manifest.json의 컴포넌트 기록을 설정 파일 deps 키로 흡수. 1회성.

    [배경] manifest는 이미 "설치 시 검증까지 통과한 의존성 레지스트리"였다.
    앱 상태를 한 곳에 모으는 decisions(2026-09-28)에 따라 설정 파일의
    최상위 deps 키로 옮기고, manifest는 읽기 전용으로 남긴다.

    [멱등] config에 이미 deps가 있으면 아무 것도 하지 않는다.
    실패해도 조용히 넘어간다 — 마이그레이션은 편의 기능이다.
    """
    # 이미 옮겼으면 종료 (멱등)
    if load_state_deps():
        return False

    # 계층 경계: core -> infra 정적 역참조 방지를 위해 importlib로 지연 로드
    paths_mod = importlib.import_module("chzzktube.infra.paths")
    manifest_mod = importlib.import_module("chzzktube.infra.provisioning.manifest")
    get_writable_base = paths_mod.get_writable_base
    ProvisionManifest = manifest_mod.ProvisionManifest
    from dataclasses import asdict
    from pathlib import Path

    base = Path(get_writable_base())
    mf = ProvisionManifest.load(base)
    if not mf.components:
        return False

    deps = {name: asdict(rec) for name, rec in mf.components.items()}
    try:
        save_state_deps(deps)
    except OSError:
        return False
    return True


def load_config():
    """기본 설정에 config 파일을 병합.

    [download_path 검증의 범위] 경로 유효성 검사는 '사용자 설정'에만 적용한다.
    앱 상태 키(deps)는 파일이 유효하기만 하면 로드한다 — 경로가 아니라
    사용자가 건드리지 않는 기계 기록이므로 다운로드 폴더 존재 여부와 무관하다.
    (기존 동작: download_path가 없으면 파일 전체를 버림 → deps도 함께 사라짐)
    """
    cfg = default_config()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
        except Exception:  # noqa: BLE001, S110 — 설정 파일 손상 시 기본 설정 유지
            return cfg

        # 앱 상태 키는 경로 검증 없이 항상 반영
        for key in _STATE_KEYS:
            if key in loaded:
                cfg[key] = loaded[key]

        # 사용자 설정은 download_path 유효 시에만 (기존 계약 유지)
        user_keys = {k: v for k, v in loaded.items() if k not in _STATE_KEYS}
        if user_keys.get("download_path") and os.path.exists(user_keys["download_path"]):
            cfg.update(user_keys)
    return cfg

def save_config(cfg):
    """현재 설정을 config 파일로 저장 (앱 상태 키 포함)."""
    os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=4)

def load_state_deps() -> dict:
    """앱 상태 루트의 의존성 레지스트리 반환 (없으면 빈 dict).

    provision_manifest.json을 대체한다. 첫 실행 판별의 기준이 된다.
    """
    if not os.path.exists(CONFIG_FILE):
        return {}
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:  # noqa: BLE001, S110 — 손상된 상태 파일은 '없음'으로 취급
        return {}
    deps = data.get("deps")
    return deps if isinstance(deps, dict) else {}

def save_state_deps(deps: dict) -> None:
    """의존성 레지스트리를 설정 파일의 deps 키로 영속화 (다른 키 보존)."""
    data = {}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = loaded
        except Exception:  # noqa: BLE001, S110 — 손상 시 새로 시작
            data = {}
    data["deps"] = deps
    os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
