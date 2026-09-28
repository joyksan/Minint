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
APP_VERSION = "v3.13.0"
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
    return os.path.join(os.path.expanduser("~"), ".chzzktube")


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
ICON_PATH = os.path.join(BASE_DIR, "assets", "icon.ico")
FONT_PATH = os.path.join(BASE_DIR, "assets", "CascadiaMono-VariableFont_wght.ttf")
LOG_DIR = os.path.join(CONFIG_DIR, "logs")

def _pylib_root():
    """프로젝트 로컬 pip 오버레이 루트 (<repo>/.pylib).

    [DEPRECATED] 하위 호환용 별칭 — 새 코드는 pylib_overlay_path() 사용.
    호출부는 환경을 분기하지 않는다. pylib_overlay_path()가 SSOT다.
    """
    env = os.environ.get("CHZZKTUBE_PYLIB_DIR")
    if env:
        return os.path.abspath(env)
    # Dev 모드 기본값 (frozen이면 pylib_overlay_path()가 writable_base() 사용)
    return os.path.join(_repo_root(), ".pylib")


def pylib_overlay_path() -> str:
    """Python 오버레이 패키지(.pylib)의 단일 진실 공급원 (SSOT).

    호출부는 환경을 분기하지 않는다.
    우선순위 체인:
    1. 환경변수 강제 오버라이드 — CHZZKTUBE_PYLIB_DIR (CI/테스트/진단)
    2. Frozen 환경: writable_base()/.pylib (%LOCALAPPDATA%/ChzzkTube/.pylib 또는 ~/.chzzktube/.pylib)
    3. Dev 환경: <repo>/.pylib
    """
    env_override = os.environ.get("CHZZKTUBE_PYLIB_DIR")
    if env_override:
        return os.path.abspath(env_override)

    if is_frozen():
        base = writable_base()
    else:
        base = _repo_root()

    return os.path.join(base, ".pylib")


def default_config():
    """기본 설정 딕셔너리 생성. (download_path 는 현재 설정 디렉토리 기준)"""
    return {
        "download_path": CONFIG_DIR,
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
    from chzzktube.infra.paths import get_writable_base
    from chzzktube.infra.provisioning.manifest import ProvisionManifest
    from dataclasses import asdict
    from pathlib import Path

    # 이미 옮겼으면 종료 (멱등)
    if load_state_deps():
        return False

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
