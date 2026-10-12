import os
import platform
import sys
from collections import deque

from PySide6.QtCore import (
    QEvent,
    QObject,
    Qt,
    QThread,
    QTimer,
    Signal,
    qInstallMessageHandler,
)
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from minint.control.analyze_coordinator import AnalyzeCoordinator
from minint.control.controller import MediaController, _is_valid_url
from minint.control.download_coordinator import DownloadCoordinator
from minint.control.gate_state import AppState, GateState
from minint.control.pot_coordinator import POTCoordinator
from minint.control.startup_coordinator import StartupCoordinator
from minint.control.task_manager import TaskManager
from minint.core import config
from minint.core.content_type import detect_log_content_kind
from minint.core.diagnostics import (
    error_log_handler as log_error,
)
from minint.core.diagnostics import log_emitter_service as log_emitter
from minint.core.diagnostics import (
    log_history,
)
from minint.core.diagnostics import (
    raw_log_handler as raw_log,
)
from minint.core.diagnostics.log_event import LogEvent
from minint.core.task_model import DownloadTask, InvalidStateTransitionError, TaskState
from minint.core.url_normalizer import normalize_target_url, strip_playlist_context
from minint.infra.os_platform import reveal_in_file_manager as _open_windows_explorer
from minint.infra.provisioning.orchestrator import (
    DependencyOrchestrator,
    LifecycleState,
)
from minint.infra.provisioning.verdict import State
from minint.infra.watchdog import (
    ANALYSIS_DEADLINE_SEC,
    ANALYSIS_TIMEOUT_SEC,
    FALLBACK_GRACE_SEC,
    GATE_TIMEOUT_SEC,
    LivenessWatchdog,
)
from minint.ui import log_console, theme
from minint.ui.components import ActionBarWidget
from minint.ui.dialogs import (
    DepsProvisioningDialog,
    ExitConfirmDialog,
    SettingsDialog,
    VerboseLogWindow,
)
from minint.workers.updater import UpdateWorker

try:
    import winsound
except ImportError:
    winsound = None

# Qt 내부 노이즈 필터링 핸들러
def qt_message_handler(mode, context, message):
    if "must be a top level window" in message:
        return
    sys.stderr.write(message + "\n")


qInstallMessageHandler(qt_message_handler)

# [pick 전역 가로채기] 표 표시 중 내비게이션 키 집합 — 포커스 위치 무관.
_PICK_NAV_KEYS = frozenset({
    Qt.Key.Key_Left, Qt.Key.Key_Right,
    Qt.Key.Key_Up, Qt.Key.Key_Down,
    Qt.Key.Key_Return, Qt.Key.Key_Enter,
    Qt.Key.Key_Tab, Qt.Key.Key_Backtab,
})
# [URL 인식 디바운스] 키 입력(타이핑) 침묵 기준 지연 — "타이핑 끝남"은 미래 입력
# 부재를 감지해야만 알 수 있어 키 입력 경로에선 구조상 필수다.
_ANALYZE_DEBOUNCE_MS = 900
# [벌크 입력 공출화] 붙여넣기·드래그&드롭·TXT 로드는 통째로 들어오므로 즉시 분석.
# 0ms 대신 150ms를 두는 건 프로그램적 다중 setText가 한 프레임에 겹칠 때의 점화 병합용.
_BULK_INPUT_DELAY_MS = 150
# [Followup-4] 폴백 유예 — GUI 블록 등으로 15초 폴백이 체인보다 먼저 만기한 경우
# 1회 유예 후 재판정한다(위양성 폴백 차단).
_FALLBACK_GRACE_MS = int(FALLBACK_GRACE_SEC * 1000)
# [v3.13.0 BUG-27] _BOT_CHECK_MARKERS / _needs_pot_retry() **삭제**.
# [근본] 뷰가 워커가 보낸 **문자열**을 읽어 "봇 체크인가?"를 판정했다.
#        발행자가 문자로 뜻을 표현하고 소비자가 다시 해석하는 구조라, 워커가
#        문구를 바꾸면 판정이 조용히 깨진다. §12-48이 금지한 그것이다.
# [지금] 판정은 발행 시점에 끝난다 — 워커가 log_error.AnalysisError(code=…)를
#        보내고, 여기서는 `err.code is ErrorCode.BOT_CHECK` 만 본다.

# [E1 단일화] POT 게이트 판정 — 3곳에 복사되던 판정식을 단일 진실로 통합한다.
# HANDOVER §3 '다운로드 게이트' 상수 목록의 유일한 코드 출처이다.
# [핵심 변경] subscriber_only(멤버십) 제거 — Layer 1/2에서 쿠키+JS솔버로 1080p+ 수급 가능
_POT_AVAIL_GATED = ("needs_auth", "premium_only", "private")


def _needs_pot(info):
    """PO 토큰 필요 여부 — age_limit>0(성인인증)만 필수 게이트.
    
    subscriber_only(멤버십)은 쿠키+EJS 솔버로 Layer 1/2에서 해결하므로
    POT 서버 기동 트리거에서 제외. 봇 체크 감지 시 ErrorCode.BOT_CHECK로
    판정해 Layer 3로 라우팅한다(_maybe_retry_analysis).
    """
    if not info:
        return False
    age_limit = info.get("age_limit") or 0
    if age_limit > 0:
        return True
    availability = info.get("availability") or ""
    return isinstance(availability, str) and availability.lower() in _POT_AVAIL_GATED


APP_NAME = config._APP_NAME
APP_VERSION = config._APP_VERSION
BASE_DIR = config.BASE_DIR
CONFIG_DIR = config.CONFIG_DIR
CONFIG_FILE = config.CONFIG_FILE
ICON_PATH = config.ICON_PATH
DEFAULT_CONFIG = config.default_config()


class _GuiLogBridge(QObject):
    """순수 raw_log 백그라운드 스레드 이벤트를 Qt GUI 루프로 안전하게 흡수하는 브리지.

    raw_log의 데몬 dispatcher 스레드는 본 브리지의 Signal.emit만 호출하고,
    슬롯은 QueuedConnection으로 메인 스레드 이벤트 루프에서 실행된다 —
    배경 스레드의 QTextEdit 직접 접근(세그폴트/레이스 원인)을 차단한다.
    raw_log는 표준 라이브러리 기반 순수성을 유지하고, 스레드 경계 책임은
    GUI를 점유한 수신층(main.py)이 진다.
    """

    tui_signal = Signal(object, bool, bool)   # (event, is_status, is_error)
    full_signal = Signal(object, bool)        # (event, is_status)


def _format_total_duration(total_secs) -> str:
    """재생목록 총재생시간 — media 단일 출처로 위임 (thin wrapper)."""
    from minint.core.media import format_total_duration as _fmt

    return _fmt(total_secs)


def _playlist_second_line(data: dict) -> str:
    """재생목록 2행 — "▪ 총재생시간 · 구성" (구성 항상 표시).

    1행은 제목만, 개수·시간은 2행이 전담한다. duration이 일부 빠지면 ≈.
    전부 없으면 시간 생략. 개수마저 없으면 "" (2행 생략).
    """
    tracks = int(data.get("tracks") or 0)
    lists = int(data.get("lists") or 0)
    parts = []
    if tracks:
        parts.append(f"{tracks} videos")
    if lists:
        parts.append(f"{lists} playlists")
    if not parts:
        # 레거시 payload 호환 — count/count_unit 폴백 (BUG-28).
        count = int(data.get("count") or 0)
        unit = str(data.get("count_unit") or "videos")
        if count:
            parts.append(f"{count} {unit}")
    if not parts:
        return ""
    comp = " · ".join(parts)
    total = data.get("total_duration")
    dur = _format_total_duration(total)
    if dur:
        known = int(data.get("durations_known") or 0)
        total_units = int(data.get("durations_total") or (tracks + lists))
        if known < total_units:
            dur = f"≈{dur}"
        return f"▪ {dur} · {comp}"
    return f"▪ {comp}"


def _is_same_batch(last_key, last_seq, was_aborted, was_failed, key, seq,
                   was_paused=False) -> bool:
    """같은 배치 재진입인가 — 슬롯 재사용 판정 단일 출처.

    중단 재개(abort→resume)·일시중지 계속(pause→resume) 또는 전패 실패
    재시도(fail→retry)면 같은 슬롯을 제자리 갱신한다 (4줄 유지).
    성공·스킵·부분실패 뒤는 새 배치다 —
    스킵은 닫힌 것으로 보고 다음 Start가 새 줄을 낸다 (쌓임이 증거).
    """
    if last_key is None or key != last_key or seq != last_seq:
        return False
    return bool(was_aborted or was_failed or was_paused)


def _media_kind_for_display(url: str, info: dict, data: dict) -> str:
    """ANAL 마감 줄(scope=AVAIL)에 찍을 미디어 종류 표기 (SSOT 위임).

    [v3.13.0] yt-dlp가 준 media_type/is_live 플래그를 **처음으로 화면에** 노출한다.
    예전엔 이 정보가 classification(다운로드 라우팅)에만 쓰이고 로그는
    'analyzing...' + '[public]'뿐이었다. 판정 로직을 또 만들지 않고
    detect_log_content_kind()에 info를 넘겨 **기존 SSOT를 그대로 재사용**한다.

    [왜 종료 줄에서만 가능한가]
    run_analysis()은 추출 **직전**에 'analyzing...'을 찍으므로 이 시점에 info는
    없다. 판별은 extract_info()가 끝난 뒤에야 확정된다.

    [표기 규칙] 화면 폭을 아끼고 또렷하게:
      playlist/channel → 개수를 첫 줄에 이미 보여주므로 여기선 생략
      vod/shorts/live/clip → 그대로 (사용자가 아는 단어)
    """
    kind = detect_log_content_kind(url, info)
    if kind in ("playlist", "channel"):
        return ""          # 첫 줄에 " (43 playlists)" 로 이미 표현된다
    if kind == "video":
        # [폴백 없음] 판별 근거가 없으면 'video'는 없는 정보를 지어내는 값이다
        # (dl_platform "폴백 없음" 계약). 영역을 넓혀 아는 단어만 남긴다.
        return "vod" if not data.get("is_playlist") else ""
    return kind


def _entry_title(e: dict) -> str:
    """ENTRY 표시 제목 — 실측 제목 > 정규 ID > URL 순.

    죽은 행(PRIVATE·N/A·무제목)은 정규 ID만 (추측 제목 금지).
    YT 11자·chzzk 숫자 ID. live 해시 등 불안정은 URL 유지.
    """
    try:
        if not isinstance(e, dict):
            return ""
        _t = str(e.get("title") or "").strip()
        if _t:
            return _t
        _u = str(e.get("url") or "").strip()
        if not _u:
            return ""
        try:
            from minint.core.url_normalizer import youtube_video_id

            _vid = youtube_video_id(_u)
        except Exception:  # noqa: BLE001 — 파싱 실패 시 하위 폴백
            _vid = ""
        if _vid:
            return _vid
        try:
            import re as _re

            _m = _re.search(r"chzzk\.naver\.com/video/(\d+)", _u)
            if _m:
                return _m.group(1)
        except Exception:  # noqa: BLE001, S110 — 판정 실패 시 URL 유지
            pass
        return _u
    except Exception:  # noqa: BLE001 — 판정 실패 시 빈값
        return ""


def _entry_gate_badges(e: dict) -> list:
    """게이트 뱃지 — MEMBERSHIP·ADULT. 활성 유지 (받을 길 있음).

    원문 그대로 매칭 (분류는 표시층 몫). 색 신설 없음 (info 역할).
    - MEMBERSHIP: availability premium_only/subscriber_only.
    - ADULT: age_limit > 0 (needs_pot와 동일 기준).
    """
    out: list = []
    try:
        if not isinstance(e, dict):
            return out
        _av = str(e.get("availability") or "").strip().lower()
        if _av in ("premium_only", "subscriber_only"):
            out.append("MEMBERSHIP")
        _al = e.get("age_limit")
        if isinstance(_al, (int, float)) and _al > 0:
            out.append("ADULT")
    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 뱃지 없음
        pass
    return out


def _entry_is_disabled(e: dict) -> bool:
    """ENTRY 고정-비활성 — 진행중 live·종료(ended)·예정·2회 실패.

    보여주되 체크 불가. 지금 못 받는 건 동일 취급 (나중에 받으려면 재분석).
    판정 입력은 enrich 구조 표식만 (문자열 금지).
    """
    try:
        if not isinstance(e, dict):
            return False
        if str(e.get("live_state") or "") in ("live", "ended", "upcoming"):
            return True
        return bool(e.get("unreachable"))
    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 활성
        return False


def _entry_display_kind(e: dict, tab_url: str) -> str:
    """ENTRY 표시 kind — probe된 종료행(over·수신 가능)은 STREAMED 승격.

    live/upcoming/unreachable는 고정-비활성이라 kind 그대로 (dim·틸 처리).
    single-card STREAMED 판정과 같은 원천(live_state) — 표시층만 공유.
    """
    from minint.pipeline.classifier_service import ItemClassifier

    try:
        kind = ItemClassifier.apply_tab_kind(
            ItemClassifier.normalize_container(
                (e or {}).get("url") or "", e),
            tab_url)
    except Exception:  # noqa: BLE001 — 분류 실패 시 video
        kind = "video"
    try:
        _ls = str((e or {}).get("live_state") or "")
        if kind == "video" and _ls == "over":
            return "STREAMED"
        # [T-19] 진행중 live 텍스트 — 민트 on-air. END 틸과 구분.
        if _ls == "live":
            return "LIVE"
        # [T-18] 치지직 종료 — END 텍스트 (틸). dim 합성은 렌더가 담당.
        if _ls == "ended":
            return "END"
        # [T-15] 단말 텍스트 — 비공개·삭제. 낱영상행 한정 (용기 진실 유지).
        # 색 신설 없음 (subtle). 플리행은 dim + 개수 행이 말한다.
        _ec = str((e or {}).get("error_code") or "")
        if kind == "video" and _ec == "private video":
            return "PRIVATE"
        if kind == "video" and _ec in ("unavailable", "not found"):
            return "N/A"
    except Exception:  # noqa: BLE001, S110 — 승격 실패 시 원 kind
        pass
    # [미검증 표기] active인데 길이도 probe 표식도 없으면 [video?].
    # 용기(낱영상)는 아는 사실, 존재·생방송·가용성은 모름 — 색은 그대로
    # (의심은 종류가 아니라 표시만). 비활성행은 dim이 이미 말하므로 제외.
    try:
        if (kind == "video" and not _entry_is_disabled(e)
                and not isinstance((e or {}).get("duration"), (int, float))
                and "live_state" not in (e or {})):
            return "video?"
    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 원 kind
        pass
    return kind


def _stale_enrich_rows(batch) -> list[dict]:
    """재검사 대상행 — 미검증·실패·상태변화 가능행만. (순수, Qt 무의존)

    - video행: 길이도 probe 표식도 없음 → 미검증.
    - unreachable행: 부활 확인 (재시도 1회분).
    - Playlist행: 전개분 없음 → 미전개.
    - live/upcoming행: 상태 전이(live→종료) 확인.
    - chzzk-live행: API 재확인 (安価).
    - chzzk其他행·종료(ended)행·검증済み행: 제외 (불변).
    """
    try:
        from minint.workers.txt_enrich import is_chzzk_row
    except Exception:  # noqa: BLE001 — 임포트 실패 시 빈손
        return []
    try:
        entries = list(getattr(batch, "entries", None) or [])
        expanded = getattr(batch, "expanded", None) or {}
    except Exception:  # noqa: BLE001 — 조회 실패 시 빈손
        return []
    out = []
    for e in entries:
        try:
            if not isinstance(e, dict):
                continue
            u = str(e.get("url") or "")
            if not u:
                continue
            if is_chzzk_row(u):
                if "/live/" in u.lower():
                    out.append(e)
                continue
            if bool(e.get("unreachable")):
                out.append(e)
                continue
            _ls = str(e.get("live_state") or "")
            if _ls in ("live", "upcoming"):
                out.append(e)
                continue
            if _ls == "ended":
                continue
            if str(e.get("kind") or "") == "Playlist":
                if u not in (expanded or {}):
                    out.append(e)
                continue
            if (not isinstance(e.get("duration"), (int, float))
                    and "live_state" not in e):
                out.append(e)
        except Exception:  # noqa: BLE001, S110 — 행 실패 무시
            continue
    return out


def _txt_pseudo_entries(urls: list) -> list[dict]:
    """TXT 행 → enrich 입력. ie_key(워커용)+kind(표시·폴더용) 동시 기재.

    제목은 공란 유지 — tick_title 백필이 실측 제목을 채운다.
    판정은 URL 형상만 (네트워크 없음). 행 순서는 파일 순서 유지.
    """
    try:
        from minint.pipeline.classifier_service import ItemClassifier
    except Exception:  # noqa: BLE001 — 분류 실패 시 전행 video
        ItemClassifier = None
    out: list[dict] = []
    for _u in urls or []:
        _u = str(_u or "").strip()
        if not _u:
            continue
        try:
            _is_pl = (ItemClassifier.classify_target_kind(_u) == "Playlist"
                       if ItemClassifier is not None else False)
        except Exception:  # noqa: BLE001, S110 — 판정 실패 시 video
            _is_pl = False
        # [제목 공란 유지] tick_title 백필(`not task.title` 조건)이
        # 실측 제목을 채운다. URL을 제목에 박으면 백필이 막힌다.
        # 표시는 ENTRY built가 url로 폴백한다.
        # [clip 표식] 치지직 클립행 — kind만 clip으로, enrich는 우회한다
        # (yt-dlp가 chzzk custom 경로를 못 풀어 unreachable 오표식 방지).
        _is_clip = ("chzzk.naver.com" in _u.lower()
                     and ("/clips/" in _u or "/clip/" in _u))
        out.append({"title": "",
                    "ie_key": "YoutubeTab" if _is_pl else "Youtube",
                    "kind": ("clip" if _is_clip
                             else "Playlist" if _is_pl else "video"),
                    "duration": None, "url": _u})
    return out


def _mark_session_begin() -> None:
    """실행 세션 시작 마커 — 파일 경계 + F12 추적 (A5).

    [왜 둘 다인가] `session_begin()`은 파일 로그의 세션 구분선(구조)이라
    파일전용이 정당하다. 그러나 F12에서는 "언제 시작"이 안 보여 기동~종료
    추적이 끊겼다. 버스에 audit_only로 1줄 병행하면 TUI 오염 없이 F12에 남는다.
    """
    # [히스토리] 실행 세션 시작 마커 — 이후 모든 구성요소/PO 서버/다운로드 로그 기록
    log_history.session_begin(APP_NAME, APP_VERSION)
    raw_log.raw(
        "sys",
        LogEvent(stage="SYS", status="RUN", scope="MAIN", msg="session begin",
                 audit_only=True),
        to_tui=False,
    )


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        _mark_session_begin()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.setMinimumSize(800, 680)
        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        self.setStyleSheet(theme.TUI_STYLE)

        self.cfg = self._load_config()

        # 다운로드 + 분석 세션 상태/워커는 컨트롤러가 소유 (ctrl.state 단일 참조)
        self.ctrl = MediaController(self)
        self.extracted_data = {"info": None, "v_list": [], "a_list": []}
        # [세대 가드] 분석 기동마다 +1, 성공 시 extracted에 각인. pick 표·카드는
        # 같은 세대끼리만 섞는다 — 다른 분석 결과를 뒤섞으면 144p 카드에 1080p
        # 선택이 붙는 식의 교차 오염이 난다 (2026-10-07 실측).
        self._analysis_seq = 0
        self._extracted_seq = 0
        # [v3.12.8 BUG-3] 마지막 분석이 실패했는가.
        # extracted_data를 비우는 것만으로는 "분석 실패"와 "분석 전"을 구분할 수 없어
        # Enter가 그대로 통과해 실패한 URL로 다운로드가 시작된다.
        # 이 플래그가 게이트를 막는 SSOT다.
        self._analysis_failed = False
        self._live_session_stats = {"partial_saved": 0, "fail": 0, "success": 0}
        self._last_dl_key = None
        self._last_dl_seq = None
        self._last_dl_aborted = False
        # [일시중지-재개] pause로 끝난 배치는 닫지 않는다 — 같은 URL Start가
        # 같은 슬롯을 이어받는다 (중단점 계속). finish에서 지우지 않는다
        # (abort/failed와 달리 재개가 기본값). 다음 Start·_close_dl_batch 정리.
        self._last_dl_paused = False
        # [실패-열림] 전패로 끝난 배치는 닫지 않는다 — 같은 URL Start가
        # 같은 슬롯에 재시도한다 (4줄 유지). 성공·스킵·부분실패는 닫힘.
        self._last_dl_failed = False
        self._dl_epoch = 0
        # [슬롯 세대 사용 여부] 첫 배치만 0세대(기본 ID) — 이후 새 배치는
        # 항상 +1. key/seq None 판정으로 첫 배치를 가리면 _close_dl_batch
        # (key/seq 초기화) 뒤 배치가 0세대로 되돌아 옛 블록을 덮는다.
        self._dl_epoch_used = False

                # StartupCoordinator: DEPS/POT/업데이트 시그널을 중앙에서 수신하고 3대 로그에 전파
        # POTManager: POT 서버 수명주기 단일 관리자 (prewarm + gate 통합).
        # 단일 인스턴스 원칙 (HANDOVER §7): 시그널 연결 전 최초 1회만 생성
        self._pot_coordinator = POTCoordinator()
        self._pot_manager = self._pot_coordinator
        self._startup_coord = StartupCoordinator(self._pot_coordinator, self)
        self.download_coord = DownloadCoordinator(self)
        self.analyze_coord = AnalyzeCoordinator(self)
        self.task_manager = TaskManager(cfg=self.cfg, parent=self)
        # [T-3] TXT enrich 드라이버 등록부 — 배치별 1워커 + 활성 슬롯 집합.
        # 종료(abort 파기·창 닫기)가 아니면 워커가 스스로 finished로 정리한다.
        self._txt_enrichers: dict = {}
        self._txt_enrich_active: set = set()
        # enrich 완료 후 연쇄 콜백 — [R] 재시작 연쇄용 (1회 소비).
        self._txt_after: dict = {}
        self._pot_manager.pot_finished.connect(self._on_pot_finished)
        # [v3.8.1] 폴백 타이머 제거로 _on_pot_activity 연결 제거
        # POT 진행은 기동 폴백과 활성 게이트의 생존 시간을 함께 연장한다.
        self._pot_manager.pot_work_tick.connect(self._on_pot_work_tick)
        # Qt ui_unlocked 직결은 D-ORPHAN에서 버스 구독으로 이관 (READY·폴백 양 경로 버스 발행済).
        # [v4.0.0 Phase 2] QtEventBridge 어댑터 주입으로 백그라운드 워커 emit을 메인 UI 루프로 안전 디스패치
        from minint.control.event_bridge import QtEventBridge
        from minint.core import event_bus as _bus_mod

        self._event_bridge = QtEventBridge(self)
        _bus_mod.get_bus().set_dispatcher(self._event_bridge.dispatch)

        # [v4.0.0 Phase 1] Coordinator가 EventBus를 구독한다. 워커가 버스에
        # 던지면 MainWindow를 거치지 않고 Coordinator에 닿는다. 기존 Qt Signal
        # 직결은 Phase 1 기간 병렬 유지 — View 쪽 버스 이관(Task 1.2/1.3) 후 제거.
        self._startup_coord.subscribe_bus()
        # [v4.0.0 Phase 3 / Task 3.1-3.2] DownloadFinished 이벤트 버스 구독.
        # Controller/View 직결 제거로 MainWindow가 버스를 구독해 UI 상태를 스스로 갱신한다.
        _bus_mod.on(_bus_mod.DownloadFinished, self._on_bus_download_finished)
        # [v4.0.0 Phase 6 / Task 6.1] 분석 도메인 이벤트 버스 구독
        _bus_mod.on(_bus_mod.AnalyzeResult, self._on_bus_analyze_result)
        _bus_mod.on(_bus_mod.AnalyzeError, self._on_bus_analyze_error)
        _bus_mod.on(_bus_mod.AnalyzeActivity, self._on_bus_analyze_activity)
        # [D-ORPHAN] StaleFound 버스 구독 — Qt stale_found 릴레이는 X-BUS-2에서 제거.
        # 동일 사건에 Qt+버스가 둘 다 나가므로 버스만 남기고 Qt 쪽을 끊는다.
        _bus_mod.on(_bus_mod.StaleFound, self._on_bus_stale_found)
        # [D-ORPHAN] StartupUnlocked 버스 구독 — Qt ui_unlocked 직결과 원자 스왑.
        _bus_mod.on(_bus_mod.StartupUnlocked, self._on_bus_startup_unlocked)
        # [버스 누수 차단 — 해제 시점 주의] 죽은 창의 핸들러·브릿지가 전역
        # 버스에 남으면 이후 발행이 소멸된 C++ 객체를 밟아 fail-fast한다.
        # self.destroyed에 직접 걸지 않는다 — 소멸 중 자기 슬롯은 발화하지
        # 않음이 실측 확정. 해제는 소유자(테스트 reaper)가 명시 호출한다
        # (`_on_destroyed_unsubscribe` 직접 호출).
        # [v4.0.0 Phase 2] 기동 타이머가 Coordinator 소유가 됐다. Coordinator가
        # "언제"를 정하고 View는 요청 신호를 받아 "무엇을" 한다.
        self._startup_coord.update_check_due.connect(self._start_update_check)
        self._startup_coord.integrity_check_due.connect(self._verify_payload_integrity)

        self.settings_dlg = None
        self.verbose_win = None

        self.analyze_timer = QTimer()
        self.analyze_timer.setSingleShot(True)
        self.analyze_timer.timeout.connect(self.run_analysis)

        # ── 분석 워커 시그널 바인딩 (X-BUS: 버스 단일화) ──
        # Controller→View Qt 직결 제거 — _on_bus_analyze_*가 동일 슬롯을 호출한다.
        # 릴레이 Signal 정의는 테스트 포워딩 계약용으로 유지 (controller.py).

        # POTManager가 서버 수명주기를 담당
        self._startup_completed = False
        self._pending_download = None

        # [워치독] 단일 진실 시간(monotonic) 기반 워치독 인스턴스들.
        # 기동 폴백은 워치독으로 감시하지 않는다 — 만료의 단일 기준은 아래 _fallback_timer.
        self._gate_watchdog = LivenessWatchdog(GATE_TIMEOUT_SEC, 0.0)
        # [D2] 절대 상한 — trickle heartbeat가 45초를 영원히 리셋해도 90초에 마감.
        self._analysis_watchdog = LivenessWatchdog(
            ANALYSIS_TIMEOUT_SEC, 0.0, deadline_sec=ANALYSIS_DEADLINE_SEC,
        )
        # [Watchdog] 워커의 무페이로드 진행 신호가 분석 워치독 수명을 연장한다.
        # 수명은 스폰 3곳의 명시적 무장에서만 시작되고, 만료 판정·복구·해제는
        # 뷰(_on_analysis_timeout)가 단독 수행한다(만료의 영속 재판정 금지).
        # X-BUS: Qt 직결 제거 — _on_bus_analyze_activity가 heartbeat를 담당한다.

        # 워치독 폴링 타이머 (1초 주기)
        # [v4.0.0 Phase 2] 폴링 타이머 소유권은 StartupCoordinator로 이관됐다.
        # MainWindow는 판정(_poll_watchdogs)만 수행하고, 주기는 Coordinator가 쥔다.
        # Coordinator의 폴링은 여기 신호로 연결된다.
        self._startup_coord.watchdog_poll.connect(self._poll_watchdogs)

        # [작업 구분] 큐 경계는 판정식 대신 'URL 입력 횟수'로 센다(run_analysis).
        # 여기서는 그 상태 변수를 두지 않는다 — 단일 진입점 원칙.

        self.init_ui()

        # [v3.12.6] 기동 헤더 로그: 앱 식별자 및 단일 진실 버전 1줄 TUI 발행
        raw_log.raw(
            "SYS",
            LogEvent(stage="SYS", status="OK", scope="MAIN", msg=f"{APP_NAME} {APP_VERSION}", is_status=False),
            to_tui=True,
        )

        # [v4.0.0 Phase 2] 기동 타이머 예약·기동은 Coordinator가 소유한다.
        # View는 "무엇을"만 준비하고, "언제"는 위에서 연결한 신호가 알려준다.
        # — 500ms deps 검사 / 700ms 무결성 검증 / 1초 워치독 폴링.

        # POT prewarm은 check_deps 결과의 pot 상태를 보고 조건부 시작
        # pot="OK"(최신 빌드 존재)일 때만 즉시 prewarm 시작
        # pot="WARN"(빌드 필요) 또는 "FAIL"(node 없음)일 때는 upgrade/fetch 완료 후 시작
        self._pot_prewarm_started = False

        # [v3.8.1] 폴백 타이머 제거 — deps 수급 실패 시 영구 잠금, 사용자 재시도(ENTER) 대기
        # self._fallback_timer = QTimer(self)
        # self._fallback_timer.setSingleShot(True)
        # self._fallback_timer.timeout.connect(self._force_unlock_input)
        # self._fallback_timer.start(int(FALLBACK_TIMEOUT_SEC * 1000))
        # [정리] 기동 폴백 만료의 단일 기준 — 이 타이머가 유일한 판정자다(폴링
        # 워치독이 같은 만료를 따로 판정해 유예를 끊던 이중 구조 제거).
        # [v3.8.1] 폴백 완전 제거 — deps 수급 완료까지 입력 잠금 유지

        # [Task 4-2] 게이트·분석 워치독 무장/해제 + POT 재시도 상태를
        # GateState 컨테이너로 통합 — 상태 변수 개별 초기화 금지(§6) 준수.
        self._gate_state = GateState(self._gate_watchdog, self._analysis_watchdog)

        # [Followup-5] DEPS 검사의 실제 FAIL(미설치 등)은 게이트 사유로 승격한다.
        self._deps_failed = []
        self._dependency_orchestrator = DependencyOrchestrator()

        # [v4.0.0 Phase 2] 기동 타이머를 Coordinator 소유로 시작한다.
        # 500ms deps 검사 / 700ms 무결성 / 1초 워치독 폴링이 여기서 예약된다.
        self._startup_coord.begin_startup()

    # ── GateState 호환 property ──────────────────────────────────────────
    # 판정 로직 실체는 GateState 메서드. 여기는 데이터 위임 층만 담당.
    @property
    def _gate_watchdog_active(self) -> bool:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            return gs.gate_active
        # fallback: old attribute (tests/mocks)
        return bool(getattr(self, "_gate_watchdog_active_fallback", False))

    @_gate_watchdog_active.setter
    def _gate_watchdog_active(self, val: bool) -> None:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            gs.gate_active = val
        else:
            # fallback: old attribute (tests/mocks)
            self._gate_watchdog_active_fallback = val

    @property
    def _analysis_watchdog_active(self) -> bool:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            return gs.analysis_active
        return bool(getattr(self, "_analysis_watchdog_active_fallback", False))

    @_analysis_watchdog_active.setter
    def _analysis_watchdog_active(self, val: bool) -> None:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            gs.analysis_active = val
        else:
            self._analysis_watchdog_active_fallback = val

    @property
    def _pot_retry_pending(self) -> bool:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            return gs.pot_retry_pending
        return bool(getattr(self, "_pot_retry_pending_fallback", False))

    @_pot_retry_pending.setter
    def _pot_retry_pending(self, val: bool) -> None:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            gs.pot_retry_pending = val
        else:
            self._pot_retry_pending_fallback = val

    @property
    def _pot_retry_url(self):
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            return gs.pot_retry_url
        return getattr(self, "_pot_retry_url_fallback", None)

    @_pot_retry_url.setter
    def _pot_retry_url(self, val) -> None:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            gs.pot_retry_url = val
        else:
            self._pot_retry_url_fallback = val

    @property
    def _pot_retry_done(self):
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            return gs.pot_retry_done
        return getattr(self, "_pot_retry_done_fallback", set())

    @_pot_retry_done.setter
    def _pot_retry_done(self, val) -> None:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            gs.pot_retry_done = val
        else:
            self._pot_retry_done_fallback = val

    @property
    def _gate_watchdog(self):
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            return gs.gate_watchdog
        return getattr(self, "_gate_watchdog_fallback", None)

    @_gate_watchdog.setter
    def _gate_watchdog(self, val) -> None:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            gs.gate_watchdog = val
        else:
            self._gate_watchdog_fallback = val

    @property
    def _analysis_watchdog(self):
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            return gs.analysis_watchdog
        return getattr(self, "_analysis_watchdog_fallback", None)

    @_analysis_watchdog.setter
    def _analysis_watchdog(self, val) -> None:
        gs = getattr(self, "_gate_state", None)
        if gs is not None:
            gs.analysis_watchdog = val
        else:
            self._analysis_watchdog_fallback = val

    # ── 게이트·분석 워치독·재시도 메서드 (Thin Wrapper 금지: 실체는 gate_state) ──
    # [v4.0.0 Phase 2 / Task 2.3] 게이트 워치독 회로 제거 — B1/Q1 종결.
    #
    # [왜 제거했나] `_POTWorker.run()`은 `finally`에서 `finished_signal`을
    # **무조건 1회** 발행한다. 도달 가능한 실행 경로에서 `pot_finished`가
    # 반드시 나오므로, "신호가 안 올 때"를 잡는 `GATE_TIMEOUT_SEC`(900초)
    # 워치독은 오탐만 만들었다(느린 빌드 → "gate timeout — pot abandoned").
    # 판정의 진실은 이벤트(`pot_finished`)이고 타이머는 그 사본이었다.
    #
    # [남긴 것] `_arm/_disarm_analysis_watchdog`과 `_on_analysis_timeout`은
    # 무관하므로 유지. `_on_pot_work_tick`도 두 번째 정의(하단부)에서 유지된다.


    def _on_pot_work_tick(self):
        """POT 빌드 진행 피드백 — 게이트 판정이 아니다.

        [v4.0.0 Phase 2] 게이트 워치독이 제거되었으므로 watchdog 연장은 하지
        않는다. 이 훅은 진행 상황 훅 자리로만 남는다 — 등록 자체는 유지해야
        `POTManager.pot_work_tick` 구독이 끊기지 않는다.
        """
        return


    def _poll_watchdogs(self):
        """1초마다 분석 워치독 타임아웃을 폴링해 발화 조건 충족 시 처리.

        [v4.0.0 Phase 2] 게이트 항목 제거 — B1/Q1 종결. POT 완료는
        `pot_finished` 이벤트가 단독으로 알린다.
        [호출] 주기 소유는 StartupCoordinator다 — `watchdog_poll` 신호가 부른다.
        """
        gs = self._ensure_gate_state()
        # 분석 워치독 — 워커의 activity 신호가 수명을 연장하고,
        # 만료 시 여기서 복구(워커 유기 + FAIL 마감)를 단독 수행한다.
        if gs.analysis_active and gs.analysis_watchdog.check_timeout():
            self._on_analysis_timeout()
            return
        # [분석 생기] analyzing 중 슬롯에 경과초 + 최신 (n/N) 공존 조립.
        # enrich 틱과 같은 슬롯 제자리 갱신 (줄 추가 없음, 교대 없음).
        # 좀비 틱은 _render_concise 가드가 버린다 (analyzing False).
        try:
            _t0 = getattr(self, "_analysis_started_at", None)
            _on = bool(gs.analysis_active
                       and getattr(getattr(self, "ctrl", None), "analyzing", False))
        except Exception:  # noqa: BLE001 — 조회 실패 시 침묵
            _on, _t0 = False, None
        if _on and _t0 is not None:
            try:
                import time as _time

                from minint.core.diagnostics import log_emitter_service as _le
                from minint.core.diagnostics import raw_log_handler as _raw

                _n = max(0, int(_time.monotonic() - _t0))
                _nm = getattr(self, "_analysis_tick_nm", None)
                _pn, _pm = (_nm if isinstance(_nm, tuple) else (None, None))
                _ev = _le.emit_event(
                    "ANAL", "RUN", "YT",
                    _le.analysis_tick_msg(_pn, _pm, _n),
                    is_status=True)
                _raw.raw("analyze", _ev, component_id="analysis-progress",
                         is_progress=True)
            except Exception:  # noqa: BLE001, S110 — 틱 실패 무시
                pass

    def _terminate_pot_server(self):
        """POT 서버 프로세스 종료 — 좀비 방지의 마지막 한 조각.

        [배치 근거] 다음 2지점이 이 한 함수를 함께 부른다.
          - closeEvent(창 X)          : 정상 종료
          - aboutToQuit(앱 종료)      : 비정상 종료(QCoreApplication.quit)

        [판정 기준 — 산출물 무관] 종전 `ensure_pot_server_terminated`는
        빌드가 있으면 손대지 않아, 정상 종료할 때마다 node가 고아로
        남았다 (실측: 목요일 프로세스 3일 상주). 추적분은 cancel()로,
        추적 밖 잔재는 bgutil 커맨드 판명으로만 정리한다 (낯선 포트
        점유자는 살려둔다 — 멀티 인스턴스 오폭 방지).
        """
        try:
            pm = getattr(self, "_pot_manager", None)
            if pm is not None and hasattr(pm, "cancel"):
                pm.cancel()
        except Exception:  # noqa: BLE001, S110 — 추적분 정리 실패 무시
            pass
        try:
            from minint.core.diagnostics import raw_log_handler as raw_log
            from minint.infra.pot_server_service import reap_bgutil_orphans

            reap_bgutil_orphans(
                log_func=lambda m: raw_log.raw("POT-LIFECYCLE", str(m), to_tui=False)
            )
        except Exception as e:  # noqa: BLE001 — 종료 시 정리 실패는 앱을 막지 않는다
            # [P3-18] 이전엔 `as e`만 받고 `pass`로 삼켰다(미사용 변수 F841).
            # POT 서버가 안 죽으면 **다음 실행**에서 포트 충돌로 이어지는데
            # 원인이 **아무 데에도 안 남았다.** 조용히 삼키지 않고 남긴다.
            # [A5] 파일 + 버스(audit_only) 병행 — 종료 경로는 버스가 살아있어
            # (shutdown은 closeEvent 말미) F12 추적이 끊기지 않는다.
            try:
                from minint.core.diagnostics import log_history
                from minint.core.diagnostics.log_event import LogEvent

                log_history.log(
                    f"[pot-lifecycle] shutdown cleanup failed: {type(e).__name__}: {e}",
                    level="ERROR",
                )
                raw_log.raw(
                    "shutdown",
                    LogEvent(stage="SYS", status="FAIL", scope="POT",
                             msg=f"shutdown cleanup failed: {type(e).__name__}",
                             detail=f"{type(e).__name__}: {e}",
                             is_error=True, audit_only=True),
                    to_tui=False,
                )
            except Exception:  # noqa: BLE001, S110 — 로그 실패도 무시(종료 경로)
                pass

    def closeEvent(self, event):
        # 1. 최소화 상태 해제 및 Qt 표준 창 활성화
        self.setWindowState(
            self.windowState() & ~Qt.WindowState.WindowMinimized
            | Qt.WindowState.WindowActive
        )
        self.activateWindow()

        # [v3.13.0] POT 서버 킬체인 — 창 닫기 전에 반드시 호출한다.
        # [왜 app.exec()의 aboutToQuit에 두지 않는가] 창 X를 누르면 closeEvent가
        #   불리는데, 여기서 죽이지 않으면 다음 세션까지 살아남아 포트를 물고
        #   다음 스폰을 막는다. 특히 산출물(빌드)이 없는 프로세스는
        #   "살아 있지만 재현 불가"인 좀비라 두면 안 된다.
        self._terminate_pot_server()
        # [T-3] TXT enrich 중단 — 대기 없이 플래그만 (스레드 스스로 종료).
        try:
            self._stop_all_txt_enrich()
        except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
            pass

        is_running = getattr(self.ctrl, "running", False)
        
        # 2. 수급 중(UpdateWorker/POTManager) 감지
        is_upgrading = (
            hasattr(self, "update_worker") 
            and self.update_worker is not None 
            and self.update_worker.isRunning()
        )
        is_pot_busy = (
            hasattr(self, "_pot_manager") 
            and self._pot_manager is not None 
            and self._pot_manager.is_busy()
        )

        parent_dlg = (
            self.settings_dlg
            if (hasattr(self, "settings_dlg")
                and self.settings_dlg
                and self.settings_dlg.isVisible())
            else self
        )

        # 수급 중이면 전용 다이얼로그 표시
        if is_upgrading or is_pot_busy:
            dlg = DepsProvisioningDialog(
                parent_dlg, 
                is_upgrading=is_upgrading, 
                is_pot_busy=is_pot_busy
            )
        else:
            dlg = ExitConfirmDialog(parent_dlg, is_running=is_running)

        # 3. [소리 복구 & 반짝임] Windows 시스템 알림 음(Beep) 재생 및 작업 표시줄 알림
        if platform.system() == "Windows":
            self._flash_dialog(dlg, winsound)

        result = dlg.exec()

        # [종료] 클릭 시 -> 스레드 안전 중단 후 즉시 종료
        if result == 1:
            # 수급 중 강제 종료 시 협조적 취소 요청
            if is_upgrading and hasattr(self, "update_worker") and self.update_worker is not None:
                self.update_worker.cancel()
            if is_pot_busy and hasattr(self, "_pot_manager") and self._pot_manager is not None:
                self._pot_manager.cancel()

            if hasattr(self, "settings_dlg") and self.settings_dlg:
                self.settings_dlg.close()
            if getattr(self, "verbose_win", None) is not None:
                self.verbose_win.close()
            self.ctrl.shutdown(1000)
            if self.ctrl.worker_dl is not None and self.ctrl.worker_dl.isRunning():
                raw_log.raw(
                    "shutdown",
                    LogEvent(
                        stage="SYS", status="WARN",
                        msg="shutdown: download worker not stopped (1s) — cancelling then exiting",
                        is_error=False,
                    ),
                    to_tui=False,
                )
            # [스레드 경계] 종료 전 러닝 QThread 회수 — 좀비 분석 워커/기동 워커가
            # 살아있으면 Qt가 "QThread: Destroyed while thread is still running"
            # 경고와 함께 종료 크래시를 낼 수 있다. terminate 금지 원칙 유지,
            # 짧은 wait만 시도 (워커들은 취소 플래그로 자연 종료를 약속받는다).
            for w in list(getattr(self, "_zombie_workers", []) or []):
                if w is not None and w.isRunning():
                    w.wait(1500)
                    if w.isRunning():
                        raw_log.raw(
                            "shutdown",
                            LogEvent(
                                stage="SYS",
                                status="WARN",
                                msg="shutdown: orphaned analyze worker (1.5s) — forcing exit",
                                is_error=False,
                            ),
                            to_tui=False,
                        )
            # POTManager가 서버/워커 정리 담당
            self._pot_manager.cancel()

            for name in ("update_worker",):
                w = getattr(self, name, None)
                if w is not None and w.isRunning():
                    w.wait(1500)
                    if w.isRunning():
                        raw_log.raw(
                            "shutdown",
                            LogEvent(
                                stage="SYS",
                                status="WARN",
                                msg=f"shutdown: startup worker ({name}) not stopped (1.5s) — forcing exit",
                                is_error=False,
                            ),
                            to_tui=False,
                        )

            # 다운로드 워커의 라이브 녹화 프로세스 정리
            if hasattr(self.ctrl, "worker_dl") and self.ctrl.worker_dl is not None:
                try:
                    if hasattr(self.ctrl.worker_dl, "kill_live_process"):
                        self.ctrl.worker_dl.kill_live_process()
                except OSError:
                    pass

            # 프로비저닝 아티팩트 정리 (종료 시)
            import minint.infra.cleaner as _cleanup
            _cleanup.cleanup_on_shutdown()

            # [상태머신 ③] 종료 확정 — 다운로드 임시파일 일괄 삭제.
            # CLOSED batch 분은 손대지 않는다 (완성본·스킵본).
            # OPEN batch의 미완성분(_last_tmpfile)까지 지운다.
            try:
                _w = getattr(getattr(self, "ctrl", None), "worker_dl", None)
                _ctx = getattr(_w, "_ctx", None) if _w is not None else None
                _tmp = (getattr(_ctx, "_last_tmpfile", None)
                        if _ctx is not None else None)
                if getattr(self, "_last_dl_key", None) is None:
                    _tmp = None
                _cleanup.cleanup_download_tmps(
                    (self.cfg or {}).get("download_path") or "", _tmp)
            except Exception:  # noqa: BLE001, S110 — 정리 실패가 종료를 막지 않음
                pass

            # [v4.0.0 Zero Redundancy] 앱 정상 종료 마커 — 화면 지연(0ms) 없이 파일에 즉시 기록
            raw_log.raw(
                "shutdown",
                LogEvent(
                    stage="SYS",
                    status="END",
                    scope="MAIN",
                    msg="application shutdown completed",
                    audit_only=True,
                ),
            )

            # [A5] session_end 파일전용 정당 — 파일 세션 구분선(구조)이며,
            # F12 추적은 위 audit_only END 마커가 담당한다. 둘의 역할이 다르다.
            log_history.session_end()
            raw_log.flush()
            raw_log.shutdown()
            event.accept()

        # [취소] 클릭 시 -> 창 닫기 취소
        else:
            event.ignore()

    @staticmethod
    def _flash_dialog(dlg, winsound):
        """Windows에서 종료 확인 대화상자에 알림음 발생 + 작업 표시줄 반짝임."""
        from minint.infra.os_platform import flash_window, play_beep

        play_beep()
        hwnd = int(dlg.winId())
        flash_window(hwnd)

    def save_cfg(self):
        config.save_config(self.cfg)

    def _load_config(self):
        """설정 로드 (기본값 + 기존 설정 병합). 상세 로직은 config 모듈에 위임."""
        return config.load_config()

    def center_on_screen(self):
        """가상 모니터 또는 창 위치 고정 문제를 방지하기 위해 화면 정중앙에 배치."""
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            w = max(self.width(), 800)
            h = max(self.height(), 680)
            self.resize(w, h)
            x = geo.x() + (geo.width() - w) // 2
            y = geo.y() + (geo.height() - h) // 2
            self.move(x, y)

    def init_ui(self):
        """[4단계] Blank Slate — setup_ui()로 위임."""
        self.setup_ui()

    def setup_ui(self):
        """[TUI Refactor] Hyper-Minimal Modern TUI — flat, borderless, mono.

        ├── Path ...  │ [F1] [F2] │ [F12] [F3]
        ├── ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─
        │ > [url_input..........................] [F4] [ENTER]
        ├── ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─
        └── [10:54:14] DEPS  │ OK  │ ...        ← console (stretch=1)
        """
        # ── 중앙 위젯 / 메인 레이아웃 (flat, no master wrapper) ──
        self.setFont(theme.get_tui_font(10))
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(12, 8, 12, 8)
        main_layout.setSpacing(0)

        # ── 헬퍼: tui-tag 클래스 버튼 ──
        def _tui_tag(text, tooltip, slot):
            b = QPushButton(text)
            b.setFont(theme.get_tui_font(10))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(slot)
            b.setToolTip(tooltip)
            b.setProperty("class", "tui-tag")
            b.style().unpolish(b)
            b.style().polish(b)
            return b

        # ── 헬퍼: 힌트 버튼 사이 딤 '·' 구분자 ──
        def _tui_sep():
            sep = QLabel("·")
            sep.setFont(theme.get_tui_font(10, QFont.Weight.Bold))
            sep.setStyleSheet(
                "color: #555555; border: none; background: transparent; padding: 0px 2px; font-weight: bold;"
            )
            return sep

        # [v3.13.0] _separator() 헬퍼 제거 — 1px 레이아웃 구분선은 더 이상 쓰이지
        # 않는다. 큐 경계는 콘솔의 개행 separator만 담당한다(§12-43).
        # QFrame import도 이 헬퍼 전용이면 함께 정리한다(아래 _tui_sep 확인).

        # ════════════════════════════════════════════════════════════════════
        # Layer 1: Configuration (flat — no border, no title)
        # ════════════════════════════════════════════════════════════════════
        self.header_group = QGroupBox("")
        self.header_group.setObjectName("header_group")
        self.header_group.setProperty("class", "tui-panel")
        self.header_group.style().unpolish(self.header_group)
        self.header_group.style().polish(self.header_group)
        hlay = QHBoxLayout(self.header_group)
        hlay.setContentsMargins(0, 0, 0, 0)
        hlay.setSpacing(6)

        self.path_label = QLabel()
        self.path_label.setFont(theme.get_tui_font(10))
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._update_path_label()
        hlay.addWidget(self.path_label, 1)

        self.btn_change = _tui_tag("F1 Change", "Change download folder (F1)", self.change_folder)
        self.btn_change.setObjectName("btn_change")
        self.btn_open = _tui_tag(
            "F2 Open",
            "Open download folder (F2)",
            lambda: _open_windows_explorer(self.cfg["download_path"]),
        )
        self.btn_open.setObjectName("btn_open")
        hlay.addWidget(self.btn_change)
        hlay.addWidget(_tui_sep())
        hlay.addWidget(self.btn_open)

        # v_line: Change/Open과 Full Log/Settings 그룹 사이 미들 닷 시각 구분
        self.v_line = _tui_sep()
        hlay.addWidget(self.v_line)

        self.btn_full_log = _tui_tag("F12 Log", "Toggle full log window (F12)", self.toggle_verbose_log)
        self.btn_full_log.setObjectName("btn_full_log")
        self.btn_settings = _tui_tag("F3 Settings", "Open settings (F3)", self.open_settings)
        self.btn_settings.setObjectName("btn_settings")
        hlay.addWidget(self.btn_full_log)
        hlay.addWidget(_tui_sep())
        hlay.addWidget(self.btn_settings)

        main_layout.addWidget(self.header_group)

        # [v3.13.0] 1px 구분선 제거 — 헤더/액션바 아래 얇은 선이 로그 본문 위에
        # 걸쳐 "단절선"으로 읽혔다. 큐(작업 블록) 경계는 이미 콘솔의 개행
        # separator가 담당하므로 레이아웃 구분선은 중복 표현이다.
        # §12-43(개행이 유일한 큐 경계 표현) 정합성을 위해 전부 걷어낸다.

        # ═════════════════════════════════════════════════════════════════════
        # Layer 2: Input Area — ActionBarWidget (SRP: URL 입력, 검증, 디바운스, 액션 캡슐화)
        # ═══════════════════════════════════════════════════════════════════
        self.action_bar = ActionBarWidget(self)
        self.action_bar.url_changed.connect(self.on_url_changed)
        self.action_bar.analyze_triggered.connect(self.run_analysis)
        self.action_bar.download_requested.connect(self.toggle_download)
        self.action_bar.esc_requested.connect(self._esc_action)
        self.action_bar.load_txt_requested.connect(self.pick_txt)
        self.action_bar.format_requested.connect(self._on_format_button)
        main_layout.addWidget(self.action_bar)

        # Layer 3: Live Console Monitor
        self.console_group = QGroupBox("")
        self.console_group.setObjectName("console_group")
        self.console_group.setProperty("class", "tui-panel")
        self.console_group.style().unpolish(self.console_group)
        self.console_group.style().polish(self.console_group)
        self.console_group.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        clay = QVBoxLayout(self.console_group)
        clay.setContentsMargins(0, 0, 0, 0)
        clay.setSpacing(0)

        # [v3.13.0 BUG-7] GridTextEdit — TUI 세로줄을 QPainter로 직접 그린다.
        # 일반 QTextEdit는 '│' 글리프로 열을 그리는데, 그 글리프는 폰트
        # 폴백에 종속되어 이모지/CJK가 섞인 줄에서만 행이 부풀어 세로줄이
        # 끊겼다(실측 14px → 20px). 행 높이 고정·폰트 교체는 모두 무효였고
        # (Qt가 레이아웃에서 재계산 / 폴백 자체가 동일), QPainter는
        # 폰트·DPI·글리프와 무관하게 정수 픽셀 선을 보장한다.
        self.te_concise = log_console.GridTextEdit()
        self.te_concise.setObjectName("console_log")
        self.te_concise.setReadOnly(True)
        # Qt 기본 1px sunken frame 제거 — QSS `border: none`은 스타일시트
        # border만 지우고 네이티브 프레임은 남긴다(실측: 로그 상단 y=194에
        # 1664px 연속 선). v3.12.8에서 QFrame 선을 걷어냈으나 이것이 남았다.
        self.te_concise.setFrameStyle(QFrame.Shape.NoFrame)
        self.te_concise.document().setDocumentMargin(0)
        # 격자 부착 — 열 3개(STATUS | SCOPE | MSG 앞). 지금은 세로줄만.
        self.te_concise.attach_grid(column_count=1)
        # [B2-배선] 완료줄 클릭 → 해당 파일 노출. media_ref 원자 참조라
        # 동명 오매칭이 없다. pick 표 행은 _MediaRef가 없어 무반응이다.
        self.te_concise.log_clicked.connect(self._on_log_clicked)
        # [TaskCard] 4행 ASCII 버튼 클릭 → 태스크 액션 (pick 핸들러와 독립)
        self.te_concise.task_click_handler = self._on_task_card_click
        # [TaskCard] 4행 호버 하이라이트+영문 툴팁 — 클릭 판정 재사용
        self.te_concise.task_hover_handler = self._on_task_hover
        self.console = log_console.ConciseLogConsole(self.te_concise)

        clay.addWidget(self.te_concise, 1)
        main_layout.addWidget(self.console_group, stretch=1)

        self._full_log_buf: deque[str] = deque(maxlen=4096)
        self._full_log_win_n = 0
        self._last_status_line = ""

        self._gui_bridge = _GuiLogBridge(self)
        self._gui_bridge.tui_signal.connect(self._render_concise, Qt.ConnectionType.QueuedConnection)
        self._gui_bridge.full_signal.connect(self._mirror_event_full, Qt.ConnectionType.QueuedConnection)

        raw_log.subscribe_concise(self._gui_bridge.tui_signal.emit)
        raw_log.subscribe_full(self._gui_bridge.full_signal.emit)
        self.update_ui_state()

    # ── [v4.0.0 TaskManager 백엔드 연동] ────────────────

    def _on_task_card_click(self, pos) -> bool:
        """카드 4행 버튼 클릭 판정 — (pos) -> 소비 시 True.

        블록 userData의 카드 줄 ID에서 태스크/배치를 되돌리고, 블록 내
        문자 오프셋으로 버튼 구간을 명중한다. 4행 본문과 다르면(클램프·
        구행) 손대지 않는다. 무반응 액션은 조용히 삼킨다.
        """
        _clear_hover = getattr(self, "_clear_task_hover", None)
        if callable(_clear_hover):
            try:
                _clear_hover()
            except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                pass
        try:
            from minint.pipeline.progress_emitter_service import batch_id_from_slot
            from minint.ui.task_card_console import task_id_from_slot
            from minint.ui.task_card_text import (
                batch_hit,
                batch_noop,
                batch_visual_state,
                hit_button,
                noop_actions,
                render_batch_button_row,
                render_button_row,
            )

            te = self.te_concise
            cursor = te.cursorForPosition(pos)
            block = cursor.block()
            if not block.isValid():
                return False
            cid = getattr(block.userData(), "component_id", None)
            if not cid or not str(cid).startswith("card_"):
                return False
            if not hasattr(self, "task_manager"):
                return False
            bid = batch_id_from_slot(cid)
            if bid is not None:
                batch = self.task_manager.get_batch(bid)
                if batch is None:
                    return False
                members = self.task_manager.batch_members(bid)
                bstate = batch_visual_state(members)
                _pick_open_fn = getattr(self, "_batch_pick_open", None)
                _pick_open = (bool(_pick_open_fn(bid))
                              if callable(_pick_open_fn) else False)
                if block.text() != render_batch_button_row(bstate, _pick_open):
                    return False
                action = batch_hit(bstate, cursor.positionInBlock(), _pick_open)
                if action is None:
                    return False
                has_failed = any(
                    t.state == TaskState.FAILED for t in members
                )
                if action in batch_noop(bstate, has_failed):
                    return True
                self._on_batch_action(action, bid)
                return True
            tid = task_id_from_slot(cid)
            if tid is None:
                return False
            task = self.task_manager.get_task(tid)
            if task is None:
                return False
            _task_open = (self._task_pick_open(tid)
                          if callable(getattr(self, "_task_pick_open", None)) else False)
            if block.text() != render_button_row(task.state, _task_open):
                return False
            action = hit_button(task.state, cursor.positionInBlock(), _task_open)
            if action is None:
                return False
            if action in noop_actions(task.state):
                return True
            self._on_card_action_requested(action, tid)
            return True
        except Exception:  # noqa: BLE001 — 클릭 판정 실패는 무반응
            return False

    def _clear_task_hover(self) -> None:
        """호버 하이라이트+툴팁 정리 — 이전 카드만 다시 그린다."""
        try:
            from PySide6.QtWidgets import QToolTip

            QToolTip.hideText()
        except Exception:  # noqa: BLE001, S110 — 숨기기 실패 무시
            pass
        key = getattr(self, "_hover_key", None)
        self._hover_key = None
        if not key:
            return
        cid, _index = key
        try:
            from minint.pipeline.progress_emitter_service import batch_id_from_slot
            from minint.ui.task_card_console import (
                refresh_batch_card,
                refresh_task_card,
                task_id_from_slot,
            )

            if not hasattr(self, "task_manager"):
                return
            bid = batch_id_from_slot(cid)
            if bid is not None:
                batch = self.task_manager.get_batch(bid)
                if batch is None:
                    return
                refresh_batch_card(
                    self.console, batch, self.task_manager.batch_members(bid),
                    pick_open=self._batch_pick_open(bid),
                )
                return
            tid = task_id_from_slot(cid)
            if tid is None:
                return
            task = self.task_manager.get_task(tid)
            if task is None:
                return
            refresh_task_card(
                self.console, task,
                pick_open=(self._task_pick_open(tid)
                           if callable(getattr(self, "_task_pick_open", None)) else False),
            )
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass

    def _on_task_hover(self, pos) -> bool:
        """카드 4행 호버 — 하이라이트+영문 툴팁. 구역 안이면 True.

        클릭 판정과 같은 구조 판독(userData+오프셋)이라 파싱이 없다.
        같은 구역이면 재도색·재표시 없이 True만 돌린다.
        """
        try:
            from PySide6.QtWidgets import QToolTip

            from minint.pipeline.progress_emitter_service import batch_id_from_slot
            from minint.ui.task_card_console import (
                refresh_batch_card,
                refresh_task_card,
                task_id_from_slot,
            )
            from minint.ui.task_card_text import (
                batch_button_zones,
                batch_visual_state,
                button_zones,
                render_batch_button_row,
                render_button_row,
                tooltip_for,
            )

            te = self.te_concise
            cursor = te.cursorForPosition(pos)
            block = cursor.block()
            hit = None
            if block.isValid():
                cid = getattr(block.userData(), "component_id", None)
                if cid and str(cid).startswith("card_") and hasattr(self, "task_manager"):
                    off = cursor.positionInBlock()
                    row = block.text()
                    bid = batch_id_from_slot(cid)
                    if bid is not None:
                        batch = self.task_manager.get_batch(bid)
                        if batch is not None:
                            members = self.task_manager.batch_members(bid)
                            bstate = batch_visual_state(members)
                            _pick_open_fn = getattr(self, "_batch_pick_open", None)
                            _pick_open = (bool(_pick_open_fn(bid))
                                          if callable(_pick_open_fn) else False)
                            if row == render_batch_button_row(bstate, _pick_open):
                                for i, (action, start, end) in enumerate(
                                    batch_button_zones(bstate, _pick_open)
                                ):
                                    if start <= off < end:
                                        hit = (cid, i, action, row[start:end])
                                        break
                    else:
                        tid = task_id_from_slot(cid)
                        if tid is not None:
                            task = self.task_manager.get_task(tid)
                            _task_open = (
                                self._task_pick_open(tid)
                                if callable(getattr(self, "_task_pick_open", None))
                                else False)
                            if (task is not None
                                    and row == render_button_row(task.state, _task_open)):
                                for i, (action, start, end) in enumerate(
                                    button_zones(task.state, _task_open)
                                ):
                                    if start <= off < end:
                                        hit = (cid, i, action, row[start:end])
                                        break
            key = (hit[0], hit[1]) if hit is not None else None
            if key == getattr(self, "_hover_key", None):
                return key is not None
            _clear_hover = getattr(self, "_clear_task_hover", None)
            if callable(_clear_hover):
                _clear_hover()
            if hit is None:
                return False
            cid, index, action, label = hit
            self._hover_key = key
            bid = batch_id_from_slot(cid)
            if bid is not None:
                batch = self.task_manager.get_batch(bid)
                if batch is not None:
                    refresh_batch_card(
                        self.console, batch,
                        self.task_manager.batch_members(bid),
                        hover_index=index,
                        pick_open=self._batch_pick_open(bid),
                    )
            else:
                task = self.task_manager.get_task(task_id_from_slot(cid))
                if task is not None:
                    _to = (self._task_pick_open(task.task_id)
                           if callable(getattr(self, "_task_pick_open", None))
                           else False)
                    refresh_task_card(
                        self.console, task, hover_index=index,
                        pick_open=_to,
                    )
            tip = tooltip_for(action, label)
            if tip:
                QToolTip.showText(te.mapToGlobal(pos), tip, te)
            return True
        except Exception:  # noqa: BLE001 — 호버 판정 실패는 무반응
            return False

    def _on_card_action_requested(self, action: str, task_id: str) -> None:
        """단일 카드 액션 — go 계열은 정규 파이프라인(입력+토글)으로 위임한다.

        TaskManager 직접 기동은 포맷·POT·AppState를 우회하는 규격 외
        다운로드가 되므로 쓰지 않는다. 일시정지·중단은 실행 중 워커를
        가진 코디네이터가 담당한다.
        """
        task = self.task_manager.get_task(task_id) if hasattr(self, "task_manager") else None
        if task is None:
            return
        if action in ("start", "retry"):
            # 입력에 URL을 걸고 토글 — 미분석이면 분석 체이닝, 분석済み면 시작.
            # 방안 A와 동일한 진입점이다.
            try:
                self.action_bar.url_input.setText(task.url)
            except Exception:  # noqa: BLE001, S110 — 입력 실패 무시
                pass
            try:
                self.toggle_download()
            except Exception:  # noqa: BLE001, S110 — 토글 실패 무시
                pass
        elif action == "pause":
            try:
                self.download_coord.pause_download()
            except Exception:  # noqa: BLE001, S110 — 중지 실패 무시
                pass
        elif action == "abort":
            # [④ 중단 stuck 해소] QUEUED/READY는 워커가 없으니 제거.
            # ANALYZING은 제거 + 진행 중 분석이 우리 URL이면 함께 유기한다
            # (base/입력은 건드리지 않는다 — 디바운스 재발화 방지).
            # PAUSED는 ABORTED 마감 (재[x]로 제거). DOWNLOADING은 코디네이터가.
            # [x]는 히스토리 삭제 — 파일이 아니라 카드 4줄이 사라진다.
            if task.state in (
                TaskState.FINISHED,
                TaskState.FAILED,
                TaskState.ABORTED,
                TaskState.QUEUED,
                TaskState.READY,
            ):
                try:
                    from minint.ui.task_card_console import (
                        card_line_id,
                        remove_task_card,
                    )

                    self._close_pick_if_anchored(card_line_id(task_id, 4))
                    remove_task_card(self.console, task)
                    self._remove_owned_spec_line("task", task_id)
                except Exception:  # noqa: BLE001, S110 — 줄 제거 실패 무시
                    pass
                self.task_manager.remove_task(task_id)
            elif task.state == TaskState.ANALYZING:
                self.task_manager.remove_task(task_id)
                try:
                    base = getattr(self, "base_anim_url", "") or ""
                    base_cleaned = strip_playlist_context(base)
                    turl_cleaned = strip_playlist_context(task.url or "")
                    if base and (task.url == base or turl_cleaned == base_cleaned):
                        self.ctrl.abandon_analysis()
                        self._disarm_analysis_watchdog()
                        # 유기된 분석의 슬롯은 결과가 안 온다 — 여기서 닫는다.
                        self._clear_analysis_progress_slot()
                except Exception:  # noqa: BLE001, S110 — 유기 실패 무시
                    pass
                try:
                    from minint.ui.task_card_console import (
                        card_line_id,
                        remove_task_card,
                    )

                    self._close_pick_if_anchored(card_line_id(task_id, 4))
                    remove_task_card(self.console, task)
                    self._remove_owned_spec_line("task", task_id)
                except Exception:  # noqa: BLE001, S110 — 줄 제거 실패 무시
                    pass
            elif task.state == TaskState.PAUSED:
                try:
                    if getattr(getattr(self, "ctrl", None), "running", False):
                        self.ctrl.request_cancel()
                except Exception:  # noqa: BLE001, S110 — 취소 실패 무시
                    pass
                try:
                    self.task_manager.abort_task(task_id)
                    from minint.ui.task_card_console import finalize_task_card

                    finalize_task_card(self.console, task)
                except Exception:  # noqa: BLE001, S110 — 마감 실패 무시
                    pass
            else:
                try:
                    self.download_coord.abort_download()
                except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
                    pass
        elif action == "copy":
            try:
                from PySide6.QtWidgets import QApplication

                QApplication.clipboard().setText(task.url)
            except Exception:  # noqa: BLE001, S110 — 클립보드 실패 무시
                pass
        elif action == "log":
            try:
                self.toggle_verbose_log()
            except Exception:  # noqa: BLE001, S110 — 로그창 실패 무시
                pass
        elif action == "folder":
            if task.state in (TaskState.QUEUED, TaskState.READY):
                from PySide6.QtWidgets import QFileDialog

                folder = QFileDialog.getExistingDirectory(
                    self, "Select Download Folder", self.cfg.get("download_path", "")
                )
                if folder:
                    task.file_path = folder
            else:
                path = task.file_path or self.cfg.get("download_path", "")
                _open_windows_explorer(path)
        elif action == "play":
            if task.file_path and os.path.exists(task.file_path):
                try:
                    from minint.infra.os_platform import play_file

                    play_file(task.file_path)
                except Exception:  # noqa: BLE001, S110 — 파일 열기 실패 무시
                    pass
        elif action == "options" and task.url:
            # fmt 토글 — 열려 있으면 닫고, 닫혀 있으면 연다.
            try:
                if self.get_current_app_state() == AppState.PICKING:
                    self._cancel_pick()
                    return
            except Exception:  # noqa: BLE001, S110 — 상태 조회 실패 무시
                pass
            if hasattr(self, "_start_pick_flow"):
                try:
                    self._start_pick_flow(task.url)
                except Exception:  # noqa: BLE001, S110 — 선택기 실패 무시
                    pass
        elif action == "save" and task.url:
            # [sav] 저장 확정 — 이 카드 표가 열려 있을 때만 동작한다.
            # 닫혀 있으면 [fmt] 자리라 올 수 없는 경로 (안전망).
            try:
                if self._task_pick_open(task_id):
                    ctrl = getattr(self, "_format_picker_controller", None)
                    if ctrl is not None and hasattr(ctrl, "on_enter"):
                        ctrl.on_enter()
            except Exception:  # noqa: BLE001, S110 — 확정 실패 무시
                pass

    def _restart_batch_download(self, batch, refresh_first: bool = True) -> None:
        """배치 전체 재기동 — 수신済み는 시작부 프리필터가 스킵한다.

        refresh_first면 stale행 enrich를 먼저 돌리고 완료 후 기동한다
        ([R] 1회에 스냅샷 교체 + 재기동 연쇄). stale 없으면 즉시 기동.
        수동 재시도가 예약 대기를 대체한다 (이중 기동 방지).
        """
        try:
            tm = getattr(self, "task_manager", None)
            _bid = getattr(batch, "batch_id", "")
            members = tm.batch_members(_bid) if tm is not None else []
        except Exception:  # noqa: BLE001 — 조회 실패 시 중단
            return
        if refresh_first:
            try:
                if _stale_enrich_rows(batch):
                    self._start_txt_enrich(
                        _bid, stale_only=True,
                        _after=lambda _b=batch: self._restart_batch_download(
                            _b, refresh_first=False))
                    return
            except Exception:  # noqa: BLE001, S110 — 판정 실패 시 즉시 기동
                pass
        try:
            self.download_coord._cancel_retry_waits(_bid)
        except Exception:  # noqa: BLE001, S110 — 취소 실패 무시
            pass
        try:
            _all_urls = [t.url for t in members if t.url]
            if not _all_urls:
                return
            self._start_download(
                _all_urls, getattr(batch, "v_id", None) or "auto",
                getattr(batch, "a_id", None) or "auto",
            )
        except Exception:  # noqa: BLE001, S110 — 재시작 실패 무시
            pass

    def _on_batch_action(self, action: str, batch_id: str) -> None:
        """배치 카드 액션 — 배치 스코프로 단일 카드와 같은 규칙을 적용한다.

        [x]는 상태로 갈린다: 진행·일시정지 중이면 워커 중단, 끝나면
        멤버 제거 + 카드 마감. [R]은 완주 후 전체 재기동한다.
        """
        tm = getattr(self, "task_manager", None)
        tm = getattr(self, "task_manager", None)
        if tm is None:
            return
        try:
            batch = tm.get_batch(batch_id)
        except Exception:  # noqa: BLE001 — 조회 실패 무시
            return
        if batch is None:
            return
        members = tm.batch_members(batch_id)
        if action == "start":
            # [배치 기동] selected 멤버 URL로 직접 기동 — 입력 우회.            # entries 없는 구 배치는 기존 토글 경로 유지.
            try:
                from minint.ui.task_card_text import _batch_selected_videos

                vids = _batch_selected_videos(batch)
            except Exception:  # noqa: BLE001 — 판정 실패 시 토글 폴백
                vids = []
            # [T-2] 고정-비활성 실행 제외 — 진행중 live·종료·예정·도달 불가.
            # 목록 표시는 유지, 실행에서만 뺀다. 중첩 전개內 live는
            # 표식 없어 경계 밖 (그대로 받는다).
            _excluded_live = 0
            _excluded_ended = 0
            _excluded_upcoming = 0
            _excluded_dead = 0
            try:
                _flagged: dict = {}
                for _e in list(getattr(batch, "entries", None) or []):
                    if not isinstance(_e, dict) or not _e.get("url"):
                        continue
                    _ls = str(_e.get("live_state") or "")
                    if _ls == "live":
                        _flagged[str(_e.get("url"))] = "live"
                    elif _ls == "ended":
                        _flagged[str(_e.get("url"))] = "ended"
                    elif _ls == "upcoming":
                        _flagged[str(_e.get("url"))] = "upcoming"
                    elif bool(_e.get("unreachable")):
                        _flagged[str(_e.get("url"))] = "dead"
                if _flagged:
                    _kept = []
                    for _u in vids:
                        _f = _flagged.get(str(_u or ""))
                        if _f == "live":
                            _excluded_live += 1
                        elif _f == "ended":
                            _excluded_ended += 1
                        elif _f == "upcoming":
                            _excluded_upcoming += 1
                        elif _f == "dead":
                            _excluded_dead += 1
                        else:
                            _kept.append(_u)
                    vids = _kept
            except Exception:  # noqa: BLE001, S110 — 판정 실패 시 제외 없음
                pass
            if _excluded_live or _excluded_ended or _excluded_upcoming or _excluded_dead:
                try:
                    from minint.core.diagnostics import log_emitter_service as _le
                    from minint.core.diagnostics import raw_log_handler as _raw

                    _bits = []
                    if _excluded_live:
                        _bits.append(f"live {_excluded_live} excluded")
                    if _excluded_ended:
                        _bits.append(f"ended {_excluded_ended} excluded")
                    if _excluded_upcoming:
                        _bits.append(f"upcoming {_excluded_upcoming} excluded")
                    if _excluded_dead:
                        _bits.append(f"{_excluded_dead} unreachable")
                    _msg = " · ".join(_bits) + " (single input)"
                    _ev = _le.emit_event(
                        "BATCH", "SKIP",
                        getattr(batch, "platform", "") or "YT", _msg)
                    _ev.is_continuation = True
                    self.append_concise_log(_ev, False, False)
                    _raw.raw(
                        "batch",
                        _le.emit_event(
                            "BATCH", "SKIP",
                            getattr(batch, "platform", "") or "YT",
                            f"{_msg} :: {batch.batch_id}"),
                        to_tui=False)
                except Exception:  # noqa: BLE001, S110 — 고지 실패 무시
                    pass
            if not vids:
                # 전원 제외면 토글 폴백 금지 — 빈손 분석으로 엉뚱한 카드가 난다.
                if (_excluded_live or _excluded_ended or _excluded_upcoming
                        or _excluded_dead):
                    return
                try:
                    self.toggle_download()
                except Exception:  # noqa: BLE001, S110 — 토글 실패 무시
                    pass
                return
            try:
                tasks = self.enqueue_urls_to_task_manager(vids)
                try:
                    _tmap: dict = {}
                    for _e in list(getattr(batch, "entries", None) or []):
                        if isinstance(_e, dict) and _e.get("url"):
                            _tmap[str(_e.get("url"))] = str(_e.get("title") or "")
                    for _vids in (getattr(batch, "expanded", None) or {}).values():
                        for _v in _vids or []:
                            if isinstance(_v, dict) and _v.get("url"):
                                _tmap.setdefault(str(_v.get("url")), str(_v.get("title") or ""))
                    for _t in tasks or []:
                        if not _t.title and _t.url in _tmap and _tmap[_t.url]:
                            _t.title = _tmap[_t.url]
                except Exception:  # noqa: BLE001, S110 — 제목 실패 무시
                    pass
                self._start_download(
                    vids, getattr(batch, "v_id", None) or "auto",
                    getattr(batch, "a_id", None) or "auto",
                )
            except Exception:  # noqa: BLE001, S110 — 기동 실패 무시
                pass
            return
        elif action == "pause":
            # 대기 중 자동 재시도는 사용자 중지가 이긴다.
            try:
                self.download_coord._cancel_retry_waits(batch_id)
            except Exception:  # noqa: BLE001, S110 — 취소 실패 무시
                pass
            try:
                self.download_coord.pause_download()
            except Exception:  # noqa: BLE001, S110 — 중지 실패 무시
                pass
        elif action == "abort":
            active = any(
                t.state in (TaskState.DOWNLOADING, TaskState.PAUSED)
                for t in members
            )
            # [x]는 히스토리 삭제 — 진행 중이면 워커 중단, 끝나면 카드 4줄이
            # 사라지고 빈자리는 다른 카드가 메운다 (파일 삭제 아님).
            if not active:
                # [T-3] enrich 중 파기면 드라이버 먼저 멈춘다.
                try:
                    self._stop_txt_enrich(batch_id)
                except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
                    pass
                try:
                    from minint.ui.task_card_console import (
                        batch_line_id,
                        remove_batch_card,
                    )

                    self._close_pick_if_anchored(batch_line_id(batch_id, 4))
                    remove_batch_card(self.console, batch)
                except Exception:  # noqa: BLE001, S110 — 줄 제거 실패 무시
                    pass
                try:
                    if getattr(self, "_entry_batch_id", None) == batch_id:
                        self._entry_batch_id = None
                except Exception:  # noqa: BLE001, S110 — 연결 정리 실패 무시
                    pass
                try:
                    tm.discard_batch(batch_id)
                except Exception:  # noqa: BLE001, S110 — 파기 실패 무시
                    pass
            else:
                try:
                    self.download_coord.abort_download()
                except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
                    pass
        elif action == "retry":
            # [완주 후 전체 재기동] 실패분만이 아니라 멤버 전원 — 수신済み는
            # 시작부 프리필터가 스킵한다. 다운 중 호출은 noop이 막는다.
            # 스냅샷이 stale하면(미검증·실패·상태변화 행) enrich 먼저 —
            # [R] 1회에 스냅샷 교체 + 재기동을 연쇄한다.
            self._restart_batch_download(batch, refresh_first=True)
        elif action == "select":
            # [목록 ENTRY] 배치 보유 entries로 연다 (제목·시간 보존).
            # 없으면(구 배치) 멤버 URL로 폴백한다.
            try:
                self._entry_batch_id = batch.batch_id
            except Exception:  # noqa: BLE001, S110 — 연결 실패 무시
                pass
            try:
                _bent = list(getattr(batch, "entries", None) or [])
                if _bent:
                    self._open_entry({
                        "entries": _bent,
                        "expanded": dict(getattr(batch, "expanded", None) or {}),
                    })
                    return
            except Exception:  # noqa: BLE001, S110 — 보유분 실패 시 폴백
                pass
            try:
                urls = [t.url for t in members if t.url]
                if urls:
                    self._open_batch_entry(list(urls))
            except Exception:  # noqa: BLE001, S110 — 선택기 실패 무시
                pass
        elif action == "save":
            # [sav] 저장 확정 — 이 배치 표가 열려 있을 때만 동작한다.
            # 닫혀 있으면 [lst] 자리라 올 수 없는 경로 (안전망).
            try:
                if self._batch_pick_open(batch_id):
                    ctrl = getattr(self, "_format_picker_controller", None)
                    if ctrl is not None and hasattr(ctrl, "on_enter"):
                        ctrl.on_enter()
            except Exception:  # noqa: BLE001, S110 — 확정 실패 무시
                pass
        elif action in ("folder", "play"):
            # [③ 배치 play] 배치 재생은 없다 — 전체완료 [>]는 폴더로 간다.
            # (단일 play=파일 실행과 짝. [/]와 같은 목적지다.)
            try:
                _open_windows_explorer(self.cfg.get("download_path", ""))
            except Exception:  # noqa: BLE001, S110 — 탐색기 실패 무시
                pass
        elif action == "log":
            try:
                self.toggle_verbose_log()
            except Exception:  # noqa: BLE001, S110 — 로그창 실패 무시
                pass
        elif action == "copy":
            try:
                from PySide6.QtWidgets import QApplication

                QApplication.clipboard().setText(
                    batch.source_url or (members[0].url if members else "")
                )
            except Exception:  # noqa: BLE001, S110 — 클립보드 실패 무시
                pass

    def enqueue_urls_to_task_manager(self, urls: list[str]) -> list[DownloadTask]:
        """URL 목록을 TaskManager 큐에 등록하고 TaskListView 카드로 안착시킨다."""
        created: list[DownloadTask] = []
        if not hasattr(self, "task_manager"):
            return created

        for u in urls:
            u_clean = u.strip()
            if not u_clean:
                continue

            # [중복 카드 방지] 문자열 동등 + 유튜브 영상 ID 동등.
            # youtu.be/xxx와 watch?v=xxx는 같은 영상이라 1장으로 합친다
            # (플레이리스트 전개·붙여넣기가 형식을 섞어 내놓는다).
            try:
                from minint.core.url_normalizer import youtube_video_id

                vid_clean = youtube_video_id(u_clean)
            except Exception:  # noqa: BLE001 — ID 실패 시 문자열 비교만
                vid_clean = ""

            existing = None
            for _t in self.task_manager.list_tasks():
                # [중복 카드 방지] 전 상태 매칭 — 끝난 것도 재사용한다.
                # 겹치면 새로 만들지 않는다 (단독·목록 공통).
                if _t.url == u_clean:
                    existing = _t
                    break
                if not vid_clean:
                    continue
                try:
                    from minint.core.url_normalizer import youtube_video_id as _vid

                    _match = bool(_vid(_t.url or "") == vid_clean)
                except Exception:  # noqa: BLE001 — ID 실패 시 다름
                    _match = False
                if _match:
                    existing = _t
                    break
            if existing:
                created.append(existing)
                continue

            task = DownloadTask(url=u_clean, state=TaskState.QUEUED)
            if hasattr(self, "_platform_of_url"):
                try:
                    task.platform = str(self._platform_of_url(u_clean))
                except Exception:  # noqa: BLE001, S110
                    pass

            # 현재 분석 완료된 데이터와 동일한 URL이면 즉시 메타데이터 동기화
            if (
                getattr(self, "extracted_data", None)
                and getattr(self, "base_anim_url", "") == u_clean
            ):
                info = self.extracted_data.get("info") or {}
                task.title = str(info.get("title") or "")
                task.author = str(info.get("uploader") or "")
                task.resolution = str(info.get("resolution") or "")
                task.kind = str(info.get("kind") or "vod")
                task.vcodec = str(info.get("vcodec") or "")
                task.acodec = str(info.get("acodec") or "")
                task.format_id = str(info.get("format_id") or "")
                task.info = dict(info)
                task.v_list = list(self.extracted_data.get("v_list") or [])
                task.a_list = list(self.extracted_data.get("a_list") or [])
                try:
                    task.transition_to(TaskState.READY)
                except InvalidStateTransitionError:
                    task.state = TaskState.READY

            self.task_manager.add_task(task, auto_start=False)
            created.append(task)

        return created

    def _on_log_clicked(self, _line_text, target_path) -> None:
        """완료줄 클릭 → 파일 노출, 삭제됐으면 폴더로 폴백 (B2-배선)."""
        import os

        if not target_path:
            return
        _open_windows_explorer(target_path if os.path.exists(target_path) else self.cfg["download_path"])

    def _on_url_drop(self, mime_data):
        """드래그드롭된 .txt 파일 URL 자동 추출."""
        if not mime_data.hasUrls():
            return
        for url in mime_data.urls():
            path = url.toLocalFile()
            if path.lower().endswith(".txt"):
                self.pick_txt_from_path(path)
                return
            if path.startswith(("http://", "https://")):
                self.action_bar.url_input.setText(path)
                return

    def pick_txt_from_path(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = [raw.strip() for raw in f if raw.strip() and not raw.strip().startswith("#")]
            if lines:
                self.action_bar.url_input.setText("\n".join(lines))
                # [v4.0.0 TaskCard] 로드된 TXT URL 목록을 TaskManager 대기열 카드로 안착
                created = self.enqueue_urls_to_task_manager(lines)
                # [TXT 헤드] 목록 배치 카드 1장 — 멤버는 조용히, 표시는 카드가.
                # 같은 파일은 헤드를 새로 만들지 않는다.
                try:
                    if hasattr(self, "task_manager") and created:
                        _dup_txt = None
                        try:
                            for _b in list(self.task_manager._batches.values()):
                                if (getattr(_b, "kind", "") == "txt"
                                        and (getattr(_b, "source_url", "") or "") == path):
                                    _dup_txt = _b
                                    break
                        except Exception:  # noqa: BLE001 — 검사 실패 시 생성 계속
                            _dup_txt = None
                        if _dup_txt is None:
                            from minint.ui.task_card_console import seed_batch_card

                            _plats = {t.platform for t in created if t.platform}
                            _bent = _txt_pseudo_entries(
                                [t.url for t in created if t.url])
                            _bid = self.task_manager.create_batch(
                                [t.task_id for t in created],
                                title=os.path.basename(path),
                                source_url=path,
                                kind="txt",
                                platform=next(iter(_plats)) if len(_plats) == 1 else "",
                                entries=_bent,
                                expanded={},
                                selected=[],
                            )
                            _batch = self.task_manager.get_batch(_bid)
                            if _batch is not None:
                                seed_batch_card(self.console, _batch, created)
                                # [T-3] enrich 기동 — 헤드는 즉시 landed, 진실은
                                # 점진 refresh. (0/m) 선행은 분모 공짜(줄 수).
                                try:
                                    self._start_txt_enrich(_bid)
                                except Exception:  # noqa: BLE001, S110 — 기동 실패 무시
                                    pass
                except Exception:  # noqa: BLE001, S110 — 헤드 실패 무시
                    pass
                # [v4.0.0 Zero Redundancy] 일괄 TXT는 분석 후 데이터가 표시되므로 TUI 배제, F12/파일에만 기록
                raw_log.raw(
                    "txt",
                    LogEvent(stage="BATCH", status="OK", scope="TXT", msg=f"loaded {len(lines)} urls from {os.path.basename(path)}", audit_only=True),
                )
        except OSError:
            self.append_concise_log(
                log_emitter.emit_event("BATCH", "FAIL", "TXT", "failed to read txt file"),
                is_status=False,
                is_error=True,
            )

    def _on_destroyed_unsubscribe(self, _obj=None) -> None:
        """창 소멸 시 전역 버스 구독·디스패처 해제 (누수 차단).

        바인딩 메서드는 창을 강 참조하므로 해제하지 않으면 죽은 창의
        핸들러가 버스에 영원히 남아 이후 발행이 소멸된 C++ 객체를 밟는다.
        브릿지도 마찬가지 — 전역 디스패처가 죽은 브릿지를 가리키면
        이후 모든 bus.emit이 소멸 객체에 시그널을 쏜다.
        순수 파이썬 해제만 하므로 소멸 중 호출해도 안전하다.
        """
        try:
            from minint.core import event_bus as _bus_mod

            bus = _bus_mod.get_bus()
            for _et, _h in (
                (_bus_mod.DownloadFinished, self._on_bus_download_finished),
                (_bus_mod.AnalyzeResult, self._on_bus_analyze_result),
                (_bus_mod.AnalyzeError, self._on_bus_analyze_error),
                (_bus_mod.AnalyzeActivity, self._on_bus_analyze_activity),
                (_bus_mod.StaleFound, self._on_bus_stale_found),
                (_bus_mod.StartupUnlocked, self._on_bus_startup_unlocked),
            ):
                try:
                    bus.off(_et, _h)
                except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                    pass
            try:
                coord = getattr(self, "_startup_coord", None)
                if coord is not None and hasattr(coord, "unsubscribe_bus"):
                    coord.unsubscribe_bus()
            except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                pass
            try:
                bridge = getattr(self, "_event_bridge", None)
                if bridge is not None and bus._dispatcher == bridge.dispatch:
                    bus.set_dispatcher(None)
            except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                pass
            # [raw_log 브릿지 해제] 죽은 브릿지의 emit이 디스패처 스레드에서
            # 호출되면 `Signal source has been deleted`가 터진다. 소멸 중
            # C++ 경합과 겹치면 fail-fast로 번질 수 있어 여기서 끊는다.
            try:
                from minint.core.diagnostics import raw_log_handler as _raw

                _bridge = getattr(self, "_gui_bridge", None)
                if _bridge is not None:
                    _raw.unsubscribe_concise(_bridge.tui_signal.emit)
                    _raw.unsubscribe_full(_bridge.full_signal.emit)
            except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                pass
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass

    def abort_download(self):
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        coord.abort_download()

    def pause_download(self):
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        coord.pause_download()

    def _esc_action(self):
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        coord._esc_action()

    def eventFilter(self, obj, event):
        if (
            obj is self.action_bar.url_input
            and event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
        ):
            self._esc_action()
            return True
        # [pick 전역 가로채기] pick 표가 떠 있는 동안 포커스 위치와 무관하게
        # 내비게이션 키를 컨트롤러로 보낸다. url_input·버튼·콘솔 어디에 포커스가
        # 있어도 (QLineEdit 커서 이동, 버튼 포커스 이동이 선점하므로) 도달한다.
        # 모달 다이얼로그가 떠 있으면 양보한다.
        # [ENTRY Space] 전체토글은 ENTRY 전용 — 포맷 표에선 Space를 삼키지
        # 않는다 (버튼 키보드 확정이 죽는다). 컨트롤러 종류로 분기.
        if event.type() == QEvent.Type.KeyPress and self._pick_active():
            from PySide6.QtWidgets import QApplication

            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
            )

            if QApplication.activeModalWidget() is None:
                is_entry = isinstance(
                    getattr(self, "_format_picker_controller", None),
                    EntryPickerController)
                # ENTRY는 전용 핸들러 (Space 전체토글 포함), 포맷은 기존 핸들러.
                handler = self._on_entry_key if is_entry else self._on_pick_key
                if event.key() == Qt.Key.Key_Space:
                    if is_entry:
                        handler(event.key(), event.modifiers())
                        return True
                elif event.key() in _PICK_NAV_KEYS:
                    handler(event.key(), event.modifiers())
                    return True
        # QObject 기본값 False — 대역(SimpleNamespace) 테스트 호환을 위해
        # super() 호출 대신 직접 반환한다 (기본 구현도 False다).
        return False

    def _pick_active(self) -> bool:
        return getattr(self, "_format_picker_controller", None) is not None

    def _update_path_label(self):
        path = self.cfg.get("download_path", "")
        self.path_label.setText(
            f"<span style='color:{theme.ACCENT}; font-weight:bold;'>Path</span> {path}"
        )

    def change_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Select Download Folder", self.cfg["download_path"]
        )
        if folder:
            self.cfg["download_path"] = os.path.normpath(folder)
            self._update_path_label()
            self.save_cfg()
            # [v4.0.0 Zero Redundancy] 다운로드 경로는 상단 헤더에 이미 표시되므로 TUI 배제, F12/파일에만 기록
            raw_log.raw(
                "path",
                LogEvent(
                    stage="SYS",
                    status="OK",
                    scope="PATH",
                    msg=f"download dir set: {self.cfg['download_path']}",
                    audit_only=True,
                ),
            )


    def open_settings(self):
        if hasattr(self, "settings_dlg") and self.settings_dlg and self.settings_dlg.isVisible():
            self.settings_dlg.activateWindow()
            return
        self.settings_dlg = SettingsDialog(self)
        self.settings_dlg.show()

    def pick_txt(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select TXT File",
            self.cfg["download_path"],
            "Text Files (*.txt);;All Files (*.*)",
        )
        if path:
            self.action_bar.url_input.setText(os.path.normpath(path))

    def on_url_changed(self):
        self.analyze_timer.stop()
        text = self.action_bar.url_input.text().strip()

        if not text:
            self._last_input_len = 0
            self.extracted_data = {"info": None, "v_list": [], "a_list": []}
            self.base_anim_url = ""
            self._analysis_failed = False
            # [보류 stale 제거] 입력이 비면 POT 보류분은 무효 — 엉뚱한 URL 발화 방지.
            self._pending_download = None
            self._disarm_analysis_watchdog()
            self.ctrl.abandon_analysis()
            self.console.clear_status_line()
            # [v3.13.0 BUG-20] 철회 제거 — URL을 비우는 것까지 큐 경계다.
            # 이전 결과를 지우면 안 된다: 로그는 지워지지 않는다.
            self.update_ui_state()
            return

        # 분석은 POT 서버 준비 전, deps 검사 전에도 즉시 가능해야 함
        # 게이트(_startup_completed, deps_ok)는 다운로드 단계에서만 필요
        # 분석 단계: URL 파싱, 메타데이터 수집은 로컬/네트워크만으로 가능
        #
        # [v3.13.0 BUG-9] 여기서 더 이상 디바운스 타이머를 걸지 않는다.
        # ActionBarWidget가 이미 자체 디바운스 타이머를 갖고 있어
        # analyze_triggered 시그널로 run_analysis을 부른다(단일 진입점).
        # 양쪽이 각각 타이머를 걸면 같은 URL이 2경로로 분석된다.
        # 실측: 치지직 종료 라이브가
        #   [ANAL RUN analyzing live] [WARN offline] [FAIL ended]
        #   [ANAL RUN analyzing live] [WARN offline] [FAIL ended]   ← 2회 반복
        # 으로 두 번 돌았다. 한쪽이 실패로 끝나면(analyzing=False) 다른
        # 쪽 타이머가 또 시작해 개행까지 중복 삽입됐다.
        # 입력 초기화만 수행하고 분석 트리거는 ActionBarWidget에 위임한다.

    def _ensure_pot_for_info(self, info):
        info = info or {}
        platform_tag = self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT"
        if platform_tag != "YT" or (getattr(self, "extracted_data", {}) or {}).get("is_playlist"):
            return
        needs_pot = _needs_pot(info)
        age_limit = info.get("age_limit") or 0
        availability = info.get("availability") or ""

        # 의미 있는 게이트나 가용성 상태가 없는 일반 영상은 콘솔 로깅 억제
        if not needs_pot and not availability and not age_limit:
            return

        event = LogEvent(
            stage="POT",
            status="RUN",
            scope="POT",
            msg=f"gated={needs_pot} age_limit={age_limit if info else '-'} availability={availability or '-'}",
        )
        # [v3.13.0 BUG-12] POT 게이트 진단은 **F12 전용**으로 격리한다.
        #
        # [근본] 이 라인은 내부 판정 상태(gated/age_limit/availability)를
        # 그대로 노출하는 진단 로그다. 1) TUI의 정보 밀도를 해치고,
        # 2) is_status=True라 'analyzing ...' 상태 줄 자리를 선점해
        #    분석 완료 메시지가 그 위에 덮어써지지 못하게 만든다
        #    (사용자 보고: "analyzing 덮어쓰기 적용 안됐음").
        # 실제로 POT가 필요할지는 아래 needs_pot 분기가 별도로 사용자에게
        # 알리므로("starting..."), 여기서는 F12에만 남겨 진단 가능성을 보존한다.
        raw_log.raw("pot-gate", event, to_tui=False)

        if needs_pot:
            # [TUI 정책] 게이트 진행의 TUI 진실은 카드 L3 단일 — 상태줄 은퇴.
            # "starting..." 상태줄은 카드 스폰 전후로 어긋나 고착한다 (실측).
            # F12 감사줄은 유지하고, 카드 L3 probing이 대신 말한다.
            raw_log.raw(
                "pot-gate",
                log_emitter.emit_event("POT", "RUN", "POT", "starting..."),
                to_tui=False,
            )
            self._pot_manager.ensure_ready("gate")

    def _preflight_deps_check(self) -> bool:
        """런타임 deps 무결성 사전 체크 — 실패 시 사용자 알림 후 False 반환."""
        from minint.infra.updater import verify_deps_integrity
        ok, missing = verify_deps_integrity()
        if not ok:
            self.append_concise_log(
                log_emitter.emit_event("DEPS", "FAIL", "DEPS", f"deps missing: {', '.join(missing)}"),
                False,
                True,
            )
            try:
                from PySide6.QtWidgets import QWidget

                from minint.ui.dialogs import TuiNoticeDialog
                # 부모가 유효한 QWidget인지 확인 (테스트 mock 환경 방지)
                if isinstance(self, QWidget):
                    TuiNoticeDialog(
                        self,
                        title="Minint",
                        text=f"missing dependencies:\n{', '.join(missing)}\nrestart to auto-provision",
                        ok_label="OK",
                    ).exec()
            except Exception:  # noqa: BLE001, S110 — 다이얼로그 표시 실패는 deps 게이트만 유지
                pass
            return False
        return True

    def _platform_of_url(self, url: str | None = None) -> str:
        if url is None:
            url = self.action_bar.url_input.text().strip()
        if not url:
            return ""
        from minint.core.site_detector import _dl_platform, _short_platform
        u = url.split()[0].lower() if url else ""
        if "chzzk.naver.com" in u:
            return "CHZ"
        if "youtube.com" in u or "youtu.be" in u:
            return "YT"
        p = _dl_platform(url)
        return _short_platform(p)

    def _is_url_analyzed(self, url: str | None = None) -> bool:
        """현재 URL이 성공적으로 분석 완료되어 유효한 메타데이터를 보유하는지 검증."""
        if url is None:
            url = self.action_bar.url_input.text().strip() if hasattr(self, "action_bar") else ""
        if not url:
            return False
        cleaned = strip_playlist_context(url)
        base = getattr(self, "base_anim_url", "") or ""
        base_cleaned = strip_playlist_context(base)
        if not base or (base != url and base_cleaned != cleaned):
            return False
        if getattr(self, "_analysis_failed", False):
            return False
        data = getattr(self, "extracted_data", None) or {}
        if not isinstance(data, dict):
            return False
        has_info = bool(data.get("info"))
        has_entries = bool(data.get("is_playlist") or data.get("entries"))
        return has_info or has_entries

    def _seed_analysis_status(self, url: str) -> None:
        """분석 상태줄 시드 — analyzing... 1줄 (브랜드 홀더).

        큐 경계 개행 이후에 부른다. 성공·실패 마감줄이 이 슬롯을
        덮어쓰므로 좀비를 남기지 않는다. 차단 안내는 시드를 거치지 않고
        독립 블록으로 브랜드를 직접 단다.
        """
        kind = detect_log_content_kind(url)
        # [큐 경계 백스톱] opener에 새 큐 선언을 동봉한다 — 렌더가
        # 동기 separator 누락 시 멱등하게 보충한다 (위 LogEvent 주석).
        _anal_ev = log_emitter.emit_event(
            "ANAL", "RUN",
            self._platform_of_url(url) if hasattr(self, "_platform_of_url") else "YT",
            log_emitter.analysis_start_msg(kind),
        )
        _anal_ev.new_queue = True
        # [슬롯 씨드] enrich (n/N) 틱과 같은 슬롯 — 별개 줄이 아니라 제자리에서
        # 이어진다. 성공/실패/좀비 틱 가드가 이 슬롯 하나만 본다.
        _anal_ev.component_id = "analysis-progress"
        _anal_ev.is_progress = True
        self.append_concise_log(
            _anal_ev,
            is_status=True,
            is_error=False,
        )
        self.base_anim_url = url

    def run_analysis(self):
        url = self.action_bar.url_input.text().strip()
        if not url:
            return
        cleaned = normalize_target_url(url)
        if cleaned != url:
            url = cleaned
            # [에코 차단] 재기입이 textChanged를 쏴 디바운스 타이머를 다시
            # 걸면 같은 URL이 2회 돈다. 시그널을 잠그고 쓴다 (검증 스타일은
            # 이미 valid라 손해 없음).
            try:
                _inp = self.action_bar.url_input
                _inp.blockSignals(True)
                try:
                    _inp.setText(url)
                finally:
                    _inp.blockSignals(False)
            except Exception:  # noqa: BLE001, S110 — 재기입 실패 시 기존 텍스트로 진행
                pass
        if not self._preflight_deps_check():
            return
        # [v4.0.0 카드 단일화] 이미 분석된 URL은 재분석하지 않는다.
        # 카드 Start의 setText·Enter가 디바운스를 다시 쏴도 같은 분석을
        # 반복하지 않는다. 반복은 analyzing 유령 + 실행 중 절단(abort)을
        # 유발해 재생 큐에 섞여나왔다. 실패·미분석은 _is_url_analyzed가
        # False라 그대로 진행한다. 강제 재분석은 spawn 직접 경로가 맡는다.
        if self._is_url_analyzed(url):
            return
        self._live_session_stats = {"partial_saved": 0, "fail": 0, "success": 0}
        self.extracted_data = {"info": None, "v_list": [], "a_list": []}
        self._analysis_failed = False
        # [v3.12.8 BUG-1] 분석 단일 진입점.
        # run_analysis은 3개 진입점(analyze_timer.timeout / analyze_triggered /
        # keyPressEvent)에서 불린다. 디바운스 타이머가 살아 있는 중에 Enter를
        # 누르면 즉시 경로와 지연 경로가 둘 다 실행되어
        # 'analyzing ...'가 2줄, F12에 워커 기동 2회가 찍혔다.
        # 진행 중인 분석을 다시 시작하지 않도록 가드로 막는다.
        if getattr(getattr(self.ctrl, "state", None), "analyzing", False):
            return
        # [이중 기동 차단 — 확정 진입] 보류 중인 디바운스 에코를 죽인다.
        # Enter(즉시)+타이머(지연) 2경로가 같은 URL을 두 번 돌리면 TUI는
        # 깜빡이고 F12는 append-only라 2줄이 영구 남는다. 소비(drop)로는
        # TUI만 가려질 뿐 발행 자체를 막지 못한다. 확정된 여기서 끈다.
        try:
            _tm = getattr(getattr(self, "action_bar", None), "_analyze_timer", None)
            if _tm is not None:
                _tm.stop()
        except Exception:  # noqa: BLE001, S110 — 타이머 정지 실패 무시
            pass
        # [v3.13.0 BUG-25 · 큐 경계 정책 — 단일 신호]
        #
        # [사용자 확정] "중요한 건 사용자 url 입력이 아니라, url 분석의 실제
        # 가동을 플래그화하는 거임. 그러면 이전 레거시 개행 로직들은 싹 지워도
        # 되는 거임. analyzing... 은 개행된 다음 줄에 등장한 뒤 덮어씌워지기만
        # 하면 되고. 개행 여부 판단은 로그가 몇 줄이냐? 뭐로 시작하냐? 가 아니라
        # 로직에서 내보내는 신호 그 자체로 가는 게 맞음."
        #
        # [계약] 큐 경계(개행 1줄)는 **분석이 실제로 도는 이 지점 하나**에서만
        # 만들어진다. 그 이전에는 종료 지점(on_analyze_success / on_analyze_error
        # / on_download_finished)에 개행을 넣었으나, 거기서는 판정이 필요했다:
        #   · separator는 동기로 도는데 결과 3줄은 비동기(raw_log → 데몬
        #     디스패처 → QueuedConnection)로 도착한다.
        #   · 그래서 '직전 줄이 상태 줄인가'로 문을 걸어야 했고, 그 판정이
        #     **ANAL 결과 줄 수에 의존**해 버그를 냈다.
        #     실측(2026-09-28): 재생목록(2줄) 사이 개행이 사라졌다.
        #       [nbuna Playlists]  ← 개행 없음 →  [nbuna Releases]
        #     단일 미디어(3줄)는 마지막이 AVAIL(일반 줄)이라 우연히 통과했다.
        #   → 개행을 '시작'으로 옮기면 판정 자체가 필요 없어진다.
        #
        # [동시 큐 처리] 분석과 다운로드가 겹치면 새 분석이 도는 배치를
        # 먼저 끊는다 (아래 배치 절단). 끊긴 옛 배치는 제자리에서
        # 마감되므로 큐 경계가 의미를 잃지 않는다.
        # [P4] 직전 실패 블록 제거 — 새 분석이 오면 FAIL 줄은 덮어쓴다.
        # 구분자 삽입보다 먼저 (구분자에서 멈추므로). 큐 경계 개행은 유지.
        # F12는 별도 저장이라 유지.
        try:
            if hasattr(self, "console") and hasattr(self.console, "drop_trailing_failures"):
                self.console.drop_trailing_failures()
        except Exception:  # noqa: BLE001, S110 — 정리 실패가 기동을 막지 않음
            pass
        # [배치 절단 — 사용자 확정 2026-10-10] 새 분석이 오면 도는 배치는
        # 끊는다. URL 재입력인데 이전 배치가 계속 돌면 슬롯이 뒤섞인다
        # (실측: 44% 바 위에 새 카드가 붙고 옛 워커가 살아남음).
        # abort_download가 즉시 옛 바에 user canceled를 박고, 마무리는
        # 워커가 옛 슬롯 제자리에 한다 (separator에서는 굳히지 않음).
        # Start는 IDLE에서만 되므로 분석이 다운로드를 가로채지 않는다.
        # (기존 `downloading` attr 검사는 존재하지 않는 속성이라 항상
        # False였다 — running으로 본다.)
        if getattr(getattr(self, "ctrl", None), "running", False):
            try:
                self.abort_download()
            except Exception:  # noqa: BLE001, S110 — 절단 실패 무시
                pass
        # [pick 상태줄 정리] 대체된 pick 분석의 죽은 줄을 치운다 —
        # 새 씨드는 슬롯이라 상태줄을 덮지 못한다.
        try:
            _cs = getattr(getattr(self, "console", None), "clear_status_line", None)
            if callable(_cs):
                _cs()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        self.add_concise_task_separator()
        # [실측 수정 3] 새 분석은 낡은 표를 치운다 — 단일 종료점.
        # 결과 도착 시 update_data로 갈아끼우는 것과 별개로, 기동 시점에
        # 닫아야 분석 중 표가 옛 세대로 오인되지 않는다.
        self._close_pick()
        # [시스템 목록 차단 — 카드 이전] LL/WL은 사적 맥락이라 카드 스폰
        # 없이 안내만 낸다. 큐 경계 뒤에 두어 직전 안내(`drop_trailing_failures`)
        # 와 함께 중복을 막는다 — 경계 밖 발행이 2줄 중복의 원인이었다.
        # 안내줄은 독립 블록이라 브랜드 태그를 직접 단다 (시드 없음).
        try:
            from minint.core.url_normalizer import system_blocked_list as _bl
            _blocked = _bl(url)
        except Exception:  # noqa: BLE001, S110 — 판정 실패 시 기존 흐름
            _blocked = ""
        if _blocked:
            self.ctrl._set_analyzing(True)
            _code = (log_error.ErrorCode.LIKED_LIST if _blocked == "LL"
                     else log_error.ErrorCode.WATCH_LATER)
            self.on_analyze_error(log_error.AnalysisError(_code, ""))
            self.update_ui_state()
            return
        # [v3.13.0 BUG-17] 분석 결과 블록 철회를 **삭제**했다.
        #
        # [근본 — 판정식 철회가 안 먹은 이유]
        #   철회는 "기준 라인과 마지막 내용이 같은지"를 검사해 맞으면 지웠다.
        #   그런데 그 기준 라인을 *기억*하는 상태(3개 변수)와 버퍼를 세는
        #   책임이 MainWindow과 LogConsole에 나뉘어 있었다. 창을 조절하면
        #   reflow()가 버퍼로 문서를 통째로 재구성하는데, 그 시점에 상태
        #   변수(_analysis_block_active 등)가 문서와 어긋나 철회가 통째로
        #   스킵되거나, 되살아난 'analyzing...'이 튀어나왔다(사용자 화면).
        #
        #   판정식이 세 군데(_analysis_* 3변수 + count_blocks_back_to +
        #   remove_last_blocks)에 흩어져 있어 어느 하나만 어긋나도 깨진다.
        #   "지금 몇 블록을 지울지"를 기억해야 한다는 발상 자체가 원인이었다.
        #
        # [해법] 큐는 **순수한 추가열**이다. URL을 입력하면 개행 하나를 넣고
        #   새 분석을 시작한다. 이전 결과는 지우지 않는다 — 로그이니까.
        #   'analyzing...'은 is_status라 결과 줄에 자연히 덮여 쓰인다.
        self._seed_analysis_status(url)
        self._arm_analysis_watchdog()
        self._analysis_seq += 1
        # [v4.0.0 TaskCard] 분석 진입 시 TaskManager에 태스크 등록 및 TaskListView 카드 표출
        if hasattr(self, "enqueue_urls_to_task_manager"):
            tasks = self.enqueue_urls_to_task_manager([url])
            for t in tasks:
                if t.state in (TaskState.QUEUED, TaskState.READY,
                               TaskState.FAILED, TaskState.ABORTED,
                               TaskState.FINISHED):
                    try:
                        t.transition_to(TaskState.ANALYZING)
                    except Exception:  # noqa: BLE001
                        t.state = TaskState.ANALYZING
                    if hasattr(self, "task_manager"):
                        self.task_manager.task_state_changed.emit(t.task_id, TaskState.ANALYZING)
        self.ctrl.spawn_analyzer(url, self.cfg)
        # [분석時 예열] YT면 POT 서버를 추출과 병렬로 깨운다 — PO 시점(~28초)
        # 안에 준비돼 1회차 폐기를 없앤다. ready/busy면 무손상 스킵, 실패해도
        # 분석은 계속 가고 봇체크→게이트 폴백이 받는다. 체인 무손상.
        # 치지직은 PO가 없어 예열하지 않는다.
        try:
            _pm = getattr(self, "_pot_manager", None)
            if (_pm is not None and self._platform_of_url(url) == "YT"
                    and not _pm.is_ready() and not _pm.is_busy()):
                _pm.ensure_ready("gate")
        except Exception:  # noqa: BLE001, S110 — 예열 실패는 폴백에 위임
            pass
        self.update_ui_state()

    def _clear_analysis_progress_slot(self) -> None:
        """enrich (n/N) 슬롯 제거 — 종료 시 TUI 잔류 금지 (S5)."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.clear_analysis_progress_slot()

    # ── TXT enrich 드라이버 생명주기 (T-3) ──────────────────────────
    def _start_txt_enrich(self, batch_id: str, stale_only: bool = False,
                          _after=None) -> None:
        """enrich 기동 — (0/m) 선행 후 백그라운드 enrich.

        분모는 줄 수라 공짜다. 헤드는 이미 landed, 완료 시 refresh한다
        (재시드 아님). 중복 기동이면旧 워커를 먼저 멈춘다.
        stale_only면 재검사 대상행만 (`_stale_enrich_rows`) — [R] 연쇄용.
        _after가 있으면 완료 후 1회 호출한다 (재시작 연쇄).
        """
        from minint.core.diagnostics import log_emitter_service as _le
        from minint.core.diagnostics import raw_log_handler as _raw

        tm = getattr(self, "task_manager", None)
        batch = tm.get_batch(batch_id) if tm is not None else None
        if batch is None:
            return
        entries = list(getattr(batch, "entries", None) or [])
        if not entries:
            return
        from minint.workers.txt_enrich import (
            TxtEnrichWorker,
            is_chzzk_row,
            txt_slot_id,
        )

        # [chzzk 우회] yt-dlp probe가 chzzk custom 경로를 못 풀어
        # 전원 unreachable 오표식된다. T-18 API enrich까지 껍데기 유지·활성.
        # 분모는 enrich 대상만 (치지직행 제외).
        # stale_only([R] 연쇄): 재검사 대상행만 — 나머지는 스냅샷 고정 존중.
        if stale_only:
            targets = _stale_enrich_rows(batch)
        else:
            targets = entries
        driven = [e for e in targets
                  if isinstance(e, dict)
                  and not is_chzzk_row(e.get("url") or "")]
        _has_chz_live = any(
            isinstance(e, dict)
            and is_chzzk_row(str(e.get("url") or ""))
            and "/live/" in str(e.get("url") or "").lower()
            for e in targets)
        if not driven and not _has_chz_live:
            return
        self._stop_txt_enrich(batch_id)
        worker = TxtEnrichWorker(
            batch_id, targets, getattr(self, "cfg", None) or {})
        if _after is not None:
            try:
                _aft = getattr(self, "_txt_after", None)
                if _aft is None:
                    _aft = self._txt_after = {}
                _aft[batch_id] = _after
            except Exception:  # noqa: BLE001, S110 — 연쇄 등록 실패 무시
                pass
        worker.finished_enrich.connect(self._on_txt_enrich_finished)
        try:
            _regs = getattr(self, "_txt_enrichers", None)
            if _regs is None:
                _regs = self._txt_enrichers = {}
            _regs[batch_id] = worker
            _act = getattr(self, "_txt_enrich_active", None)
            if _act is None:
                _act = self._txt_enrich_active = set()
            _act.add(batch_id)
        except Exception:  # noqa: BLE001, S110 — 등록 실패 시 기동 계속
            pass
        _ev = _le.emit_event(
            "ANAL", "RUN", "YT",
            _le.analysis_tick_msg(0, len(driven), None, "loading..."),
            is_status=True)
        _raw.raw("txt", _ev, component_id=txt_slot_id(batch_id),
                 is_progress=True)
        worker.finished.connect(
            lambda: getattr(self, "_txt_enrichers", {}).pop(batch_id, None))
        try:
            worker.finished.connect(worker.deleteLater)
        except Exception:  # noqa: BLE001, S110 — 정리 연결 실패 무시
            pass
        worker.start()

    def _on_txt_enrich_finished(self, batch_id, entries, expanded) -> None:
        """enrich 인도 — 전개 병합 + 카드 refresh + 슬롯 정리.

        entries는 배치와 공유된 동일 객체라 제자리 반영済み — 대입하지
        않는다 (우회행 삭제 버그 방지). 취소분도 부분 그대로 refresh한다.
        배치가 없으면 버린다 (슬롯 잔류 포함).
        """
        from minint.ui.task_card_console import refresh_batch_card
        from minint.workers.txt_enrich import txt_slot_id

        try:
            getattr(self, "_txt_enrich_active", set()).discard(batch_id)
        except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
            pass
        try:
            remove = getattr(getattr(self, "console", None),
                             "remove_component", None)
            if callable(remove):
                remove(txt_slot_id(batch_id))
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        try:
            tm = getattr(self, "task_manager", None)
            batch = tm.get_batch(batch_id) if tm is not None else None
            if batch is None:
                return
            try:
                batch.expanded = {**(getattr(batch, "expanded", None) or {}),
                                  **(expanded or {})}
            except Exception:  # noqa: BLE001, S110 — 전개 병합 실패 무시
                pass
            refresh_batch_card(
                self.console, batch, tm.batch_members(batch_id),
                pick_open=self._batch_pick_open(batch_id),
            )
        except Exception:  # noqa: BLE001, S110 — 반영 실패 무시
            pass
        # [R] 연쇄 — 등록된 1회 콜백을 소비한다.
        try:
            _cb = getattr(self, "_txt_after", {}).pop(batch_id, None)
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            _cb = None
        if callable(_cb):
            try:
                _cb()
            except Exception:  # noqa: BLE001, S110 — 연쇄 실패 무시
                pass

    def _stop_txt_enrich(self, batch_id: str) -> None:
        """드라이버 중단 — 최대 probe 1회 뒤 스레드가 스스로 끝난다."""
        try:
            worker = getattr(self, "_txt_enrichers", {}).pop(batch_id, None)
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            worker = None
        try:
            getattr(self, "_txt_after", {}).pop(batch_id, None)
        except Exception:  # noqa: BLE001, S110 — 연쇄 파기 실패 무시
            pass
        try:
            getattr(self, "_txt_enrich_active", set()).discard(batch_id)
        except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
            pass
        if worker is None:
            return
        try:
            worker.stop()
        except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
            pass

    def _stop_all_txt_enrich(self) -> None:
        """창 종료용 — 대기 없이 취소 플래그만 (스레드는 스스로 종료)."""
        try:
            ids = list(getattr(self, "_txt_enrichers", {}).keys())
        except Exception:  # noqa: BLE001 — 조회 실패 시 없음
            return
        for _bid in ids:
            try:
                self._stop_txt_enrich(_bid)
            except Exception:  # noqa: BLE001, S110 — 개별 실패 무시
                pass

    def stop_analysis_anim(self, ok=True):
        try:
            _clear = getattr(self, "_clear_analysis_progress_slot", None)
            if callable(_clear):
                _clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        if not ok:
            return

        data = self.extracted_data or {}
        info = data.get("info") or {}
        v_list = data.get("v_list", [])
        a_list = data.get("a_list", [])
        uploader = (
            info.get("channel_name")
            or info.get("uploader")
            or (info.get("channel") if isinstance(info.get("channel"), str) else (info.get("channel") or {}).get("channelName"))
            or info.get("uploader_id")
            or info.get("creator")
            or ""
        )
        title = info.get("title") or data.get("title") or ""

        # [v3.8.0 Hyper-Minimalist TUI] ANAL 마감 정갈 명세:
        #   1) OK   채널 · 제목              — [채널명] · 제목   ('analyzing ...' 덮어씀)
        #   2) OK   가용성(public/member 등) — POT 스코프 (YouTube 한정)
        #   3) OK   대표 포맷(해상도/fps/비트레이트/코덱) — 실무 표준 정렬
        availability = str(info.get("availability") or "").strip() or "-"
        platform_tag = self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT"
        # [v3.13.0 BUG-21] 'analyzing {kind} complete!' 상태 줄을 **삭제**했다.
        #
        # [근본]
        #   'analyzing shorts...' (RUN, is_status=True)   ← 진행 중 표시
        #   'analyzing complete!'  (RUN, is_status=True)   ← 완료 표시 (레거시)
        #   '[채널] · 제목'         (OK,  is_status 없음)  ← 결과
        #
        #   완료 줄이 is_status라 진행 줄을 덮어쓰지만, **결과 줄은 is_status가
        #   아니라 새 줄로 추가**된다. 그래서 'analyzing complete!'이 화면에
        #   남았다. 창을 조절하면 reflow()가 버퍼를 다시 그리며 그 줄이
        #   튀어나왔다(사용자 화면).
        #
        #   완료 표시를 별도 줄로 만들면 "지금 분석 중인가, 끝났는가"를
        #   문장으로 표현해야 하는데, TUI에서는 **결과가 나온 것 자체**가
        #   완료 신호다. 진행 줄을 결과로 덮어쓰면 그一贯이 성립한다.
        # [v4.0.0 카드 단일화] 구 2줄 분석 카드는 TUI에 찍지 않는다 — 1번
        # 태스크 카드가 제목·스펙·진행을 모두 보여준다 (SSOT). 같은 내용은
        # F12 감사로그로만 남긴다 (to_tui=False — history/F12=전량 계약).
        # 'analyzing...' 상태줄은 카드 시드(seed_task_card→clear_status_line)가
        # 치운다. is_status 플래그는 F12 기록용으로 유지한다.
        if data.get("is_playlist"):
            # 1행은 제목만 — 개수·시간은 2행이 전담한다.
            meta_msg = f"[{uploader}] · {title}" if (title and uploader) else (title or uploader or "[playlist]")
        else:
            meta_msg = f"[{uploader}] · {title}" if (title and uploader) else (title or uploader or "unknown")
        # [v3.13.0 BUG-26 · 헤더 생략] ANAL 결과 3줄은 **하나를 설명하는 세 facet**
        # 이므로 scope를 전부 플랫폼(YT/CHZ)으로 통일하고, 2·3번째 줄은
        # is_continuation=True로 헤더(STAGE/STATUS/SCOPE)를 공백으로 비운다.
        #   1) [채널] · 제목
        #   2) [shorts] [public]        ← 헤더 생략
        #   3) [1920p60] · 522k · [AV1] ← 헤더 생략
        # 판정은 뷰가 하지 않는다 — 여기(발행 로직)가 플래그로 **선언**한다.
        raw_log.raw(
            "anal",
            LogEvent(
                stage="ANAL", status="OK", scope=platform_tag,
                # is_status=True — F12 기록용 플래그 유지. TUI 덮어쓰기는
                # 카드 시드가 담당한다 (위 카드 단일화 주석).
                msg=meta_msg, is_status=True, is_error=False,
            ),
            to_tui=False,
        )
        # [v4.0.0 Clean 2-Line 규격] 두 번째 줄: 해상도/비트레이트 │ 비디오코덱 │ 오디오코덱 │ 미디어종류(가용성)
        # 1행(제목/채널)에 이어 2행은 is_continuation=True로 헤더를 생략하여 단정한 2줄 카드로 조판한다.
        # 재생목록은 스펙 카드 대신 "▪ 총재생시간 · 구성" 줄을 낸다 (빈 카드 방지).
        if data.get("is_playlist"):
            summary_2nd_line = _playlist_second_line(data)
            summary_spans = [(summary_2nd_line, "value")] if summary_2nd_line else []
        else:
            media_kind = _media_kind_for_display(self.base_anim_url or "", info, data)
            from minint.core.media import (
                card_field_widths,
                format_analysis_card_spans,
                split_display_lists,
            )

            _audio_mode = bool(self.cfg.get("audio_only", False))
            # [합성 결합표] 일반 모드면 파생 오디오는 표시에서 뺀다 —
            # V+A 한 파일이라 결합표가 진실이자 폭 예산이다.
            _dv, _da = split_display_lists(v_list, a_list, _audio_mode)
            summary_spans = format_analysis_card_spans(
                _dv, _da, media_kind=media_kind, availability=availability,
                # [실측 수정 3b] 폭은 전체 목록에서 — 이후 선택 변경에 흔들리지 않는다.
                widths=card_field_widths(v_list, a_list),
                # [A-1] 오디오 전용행 — 설정이 켜져 있으면 비디오를 보여주지 않는다.
                audio_only=_audio_mode,
            )
            summary_2nd_line = "".join(text for text, _role in summary_spans)
        if summary_2nd_line.strip():
            raw_log.raw(
                "anal",
                LogEvent(
                    stage="ANAL",
                    status="OK",
                    scope=platform_tag,
                    is_continuation=True,   # 헤더 생략 — 1번 줄의 연속 facet
                    msg=summary_2nd_line,
                    spans=tuple(summary_spans),
                    component_id=self._spec_component_id(),
                    is_error=False,
                ),
                to_tui=False,
            )
        # [작업 구분] 개행(큐 경계)은 on_analyze_success()가 stop_analysis_anim()
        # 직후에 1회 삽입한다. 여기 넣으면 stop_analysis_anim 소스와 뒤섞여
        # 호출 지점을 잃는다(실제로 v3.13.0 개발 중 잘못 배치된 이력이 있다).
        # [v3.13.0 BUG-17] 분석 결과 블록 철회 상태를 **삭제**했다.
        # 개행으로 큐를 나누고 'analyzing...'은 마감줄이 is_status로 덮어써서
        # "몇 블록을 지울지"를 기억할 필요가 없다. 순수한 추가열.
        # (BUG-20 — Irony: 남겨둔 철회 상태가 리사이즈 때 resurrect를 유발)
        # [v4.0.0 카드 단일화] 마감줄이 TUI를 떠나(F12 전용) 덮어쓰기가
        # 정리(clear)로 바뀌었다 — 아래 예약이 그 자리를 잇는다.
        # [v4.0.0 카드 단일화] TUI 상태줄('analyzing...') 정리 예약.
        # 구 마감줄이 그 자리를 덮는 대신 카드 시드가 잇는다 — 플리처럼
        # 시드가 없는 분기도 있으므로 여기서 직접 예약한다. 버스 큐 뒤에
        # 붙여 순서 보장 (카드 시드와 같은 singleShot(0) 계약).
        try:
            from PySide6.QtCore import QTimer

            QTimer.singleShot(0, self._clear_analysis_status_later)
        except Exception:  # noqa: BLE001, S110 — 정리 예약 실패 무시
            pass


    def _clear_analysis_status_later(self) -> None:
        """지연 상태줄 정리 — singleShot(0)에서 호출된다 (순서 보장).

        카드 시드가 없는 분석(플레이리스트 마감)도 상태줄을 남기지 않는다.
        시드가 있는 분기는 여기서 먼저 치우고 시드가 카드만 쓴다.
        """
        try:
            clear = getattr(getattr(self, "console", None), "clear_status_line", None)
            if callable(clear):
                clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass


    def _verify_payload_integrity(self):
        """배포판 무결성 검증 — 손상이면 안내창. 앱은 계속 돈다.

        [v3.13.0 P3-2] `integrity_notice`가 문구와 로깅을 소유한다.
        이 메서드는 **오케스트레이션만** 한다 — 판정·문구·로그 계약이
        흩어지면 세 군데가 서로 다른 말을 하게 된다.

        [예외를 삼키는 이유] 검증기 고장으로 앱이 죽으면 안 된다. 무결성
        확인을 시도하다 앱을 못 여는 것은 그 자체로 무결성 실패다.
        """
        from minint.control.integrity_notice import (
            report_startup_integrity,
            show_integrity_dialog,
        )
        from minint.infra.payload_manifest import verify_deployment

        try:
            report = verify_deployment()
        except Exception:  # noqa: BLE001 — 검증 실패가 기동을 막으면 안 된다
            return

        if report_startup_integrity(report):
            show_integrity_dialog(self)

    def _retire_qthread(self, worker):
        if worker is None:
            return
        retired = getattr(self, "_retired_workers", None)
        if retired is None:
            retired = []
            self._retired_workers = retired
        if worker.isFinished() or worker in retired:
            return
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(lambda w=worker: self._drop_retired(w))
        retired.append(worker)

    def _drop_retired(self, worker):
        retired = getattr(self, "_retired_workers", [])
        try:
            retired.remove(worker)
        except ValueError:
            pass

    def _start_update_check(self):
        if hasattr(self, "update_worker"):
            self._retire_qthread(self.update_worker)
        self.update_worker = UpdateWorker(
            self,
            upgrade=False,
            channel=self.cfg.get("update_channel", "stable"),
            check_updates=self.cfg.get("auto_update_check", True),
        )
        self.update_worker.check_done.connect(self._on_update_check_done)
        # [Perf] 게이트는 check_done으로 즉시 열리고, PyPI 결과는 StaleFound 버스로 뒤따른다.
        # Qt stale_found 직결은 D-ORPHAN/X-BUS-2에서 버스 구독으로 완전히 이관.
        # [Followup-5] DEPS 검사 FAIL 목록 — 게이트 판정에 반영
        self.update_worker.deps_failed.connect(self._on_deps_failed)
        self.update_worker.start(QThread.Priority.LowPriority)

    def _on_update_check_done(self, _stale_placeholder=None):
        """로컬 deps 검사 완료 — READY 게이트를 즉시 연다.

        [Perf] 게이트는 "검사를 끝냈는가"만 요구하므로 PyPI 조회 결과를 기다리지 않는다.
        네트워크 조회는 UpdateWorker가 stale_found로 별도 발행한다.
        """
        # [PLAN-20261005-DEPS-13 Task 2.1 / ADR-028]
        # heal 트리거는 판정 결과를 소비한다 — 재판정하지 않는다.
        # UpdateWorker._do_check가 이미 Gate.BLOCK 사실을 _deps_failed에 실었다.
        # MainWindow가 startup_state()를 재호출하면 워커 판정과 갈라져
        # 이중 진실이 된다. FIRST_RUN은 manifest 부재 기준이라 재사용이 타당하다.
        from minint.infra.updater import is_first_run

        # [First run] 첫 실행은 검사 결과(not installed 등)를 띄우지 않고
        # 곧바로 수급(progress bar)을 시작한다. 의존성 라인 대신 진행률이
        # 바로 보이는 것이 정직하고, "고장났다"는 오해를 만들지 않는다.
        if is_first_run():
            self._start_first_run_provisioning()
            return

        if getattr(self, "_deps_failed", []):
            self._startup_coord.report_deps(False, "deps damage: repairing")
            if self._dependency_orchestrator.begin_repair(State.DAMAGE):
                self._start_repair_provisioning()
            return

        self._stale_updates = False
        self._retire_qthread(self.update_worker)

        # [READY 승격 2026-10-01] deps 검사는 heal **이전**이다. 여기서 READY를
        # 내면 "준비됐다"가 "복구 중"보다 앞서므로, 요약(근거)만 넘기고
        # 결론은 StartupCoordinator가 deps+pot 신호를 모두 본 뒤 낸다.
        env_summary = getattr(self.update_worker, "env_summary", "") or ""
        if getattr(self, "_deps_failed", []):
            self._startup_coord.report_deps(
                False, "deps fail: " + ", ".join(self._deps_failed),
                summary=env_summary,
            )
            # deps 실패 시: 수리 후 _on_upgrade_done에서 prewarm 시작
            if self._dependency_orchestrator.begin_repair(State.DAMAGE):
                self._start_repair_provisioning()
        else:
            self._startup_coord.report_deps(True, "deps ok", summary=env_summary)
            # deps 정상 시: 즉시 prewarm 시작 (수리 없음 → upgrade_done 없음)
            if not self._pot_prewarm_started:
                self._pot_prewarm_started = True
                self._pot_manager.ensure_ready("prewarm")

        self._startup_coord.report_upgrade(not getattr(self, "_deps_failed", []), "")  # 수리 필요 없으면 즉시 완료

    def _start_first_run_provisioning(self):
        """첫 실행 — 수급(progress bar)을 즉시 시작한다.

        [설계] 게이트를 즉시 열지 않는다. 의존성을 받아야 입력을 쓸 수 있으므로
        upgrade_done이 도착해야 열린다. 진행률은 UpdateWorker의 _provision_cb가
        진행률 바로 발행한다(yt-dlp/ffmpeg/node 각각 component_id로 제자리 갱신).
        """
        self._stale_updates = False
        self._retire_qthread(self.update_worker)
        self._dependency_orchestrator.begin_repair(State.FIRST_RUN)

        # 게이트는 닫힌 채로 — 수급 완료 시 _on_upgrade_done이 연다
        self._startup_coord.report_deps(False, "first run: provisioning")

        self.update_worker = UpdateWorker(
            self,
            upgrade=True,
            stale_updates=[],
            channel=self.cfg.get("update_channel", "stable"),
            check_updates=self.cfg.get("auto_update_check", True),
        )
        self.update_worker.upgrade_done.connect(self._on_upgrade_done)
        self.update_worker.start()

    def _start_repair_provisioning(self):
        """Repair startup dependencies through the existing progress pipeline."""
        self._stale_updates = False
        self._retire_qthread(self.update_worker)
        self.update_worker = UpdateWorker(
            self,
            upgrade=True,
            stale_updates=[],
            channel=self.cfg.get("update_channel", "stable"),
            check_updates=self.cfg.get("auto_update_check", True),
        )
        self.update_worker.upgrade_done.connect(self._on_upgrade_done)
        self.update_worker.start()

    def _on_stale_found(self, stale):
        """PyPI 조회 완료 — 갱신 대상이 있으면 수급 워커를 시작한다.

        게이트는 이미 열려 있다. 갱신은 사용자가 현재 작업에 방해받지 않도록
        백그라운드로 진행되며, 진행률은 진행률 바로 표시된다.
        """
        real_stale = [s for s in (stale or []) if s[2] and s[2] != "not installed"]
        if not real_stale:
            return

        for label, _, cur, latest in real_stale:
            self.append_concise_log(
                log_emitter.emit_event(
                    "DEPS", "RUN", label.upper(), f"update {cur} to {latest} (wait)"
                ),
                is_status=False,
                is_error=False,
            )
        self._stale_updates = True

        self._retire_qthread(self.update_worker)
        self.update_worker = UpdateWorker(
            self,
            upgrade=True,
            stale_updates=stale,
            channel=self.cfg.get("update_channel", "stable"),
            check_updates=self.cfg.get("auto_update_check", True),
        )
        self.update_worker.upgrade_done.connect(self._on_upgrade_done)
        # [P5] 수급 진행 하트비트 → 폴백 타이머 연장
        self.update_worker.start()

    def _on_upgrade_done(self, ok: bool, summary: str, changed: int = 0, failed: int = 0):
        """업그레이드 완료 수신 — 실패 목록 리셋 및 prewarm 순차 실행."""
        # [수급 동사] orchestrator 상태 기계가 무엇을 돌렸는지 안다 —
        # PROVISIONING=첫수급(fetch), REPAIRING=복구(heal), 그 외=갱신(update).
        # complete_repair()가 상태를 되돌리기 전에 읽는다.
        orch_state = getattr(self._dependency_orchestrator, "state", None)
        kind = {
            LifecycleState.PROVISIONING: "fetch",
            LifecycleState.REPAIRING: "heal",
        }.get(orch_state, "update")
        if self._dependency_orchestrator.state in {
            LifecycleState.PROVISIONING,
            LifecycleState.REPAIRING,
        }:
            self._dependency_orchestrator.complete_repair(ok)
        if ok:
            self._deps_failed = []
        self._startup_coord.report_upgrade(ok, summary, kind=kind,
                                           changed=changed, failed=failed)
        # upgrade 완료 후 prewarm 순차 실행 (빌드 완료 → pot_ready)
        # [Task 5] deps-ok 경로(1324)와 동일한 가드 — 이미 시작했으면 재호출 금지.
        # 종전엔 가드 없이 `ensure_ready`를 직접 불러 이중 기동이 가능했다
        # (coordinator 내부 가드가 흡수했으나 flag 계약이 어긋나 있었다).
        if ok and not self._pot_prewarm_started:
            self._pot_prewarm_started = True
            self._pot_manager.ensure_ready("prewarm")
        self.update_ui_state()

    def _on_deps_failed(self, labels):
        """[Followup-5] DEPS 검사 FAIL 목록 수신 — 게이트 판정에 반영하며 상세 로그(F12)로 격리."""
        self._deps_failed = list(labels or [])
        if self._deps_failed:
            raw_log.raw(
                "deps",
                log_emitter.emit_event("DEPS", "FAIL", "MAIN",
                                       "deps fail: " + ", ".join(self._deps_failed)),
                to_tui=False,
            )

    def _on_pot_finished(self, ok: bool, msg: str):
        # [v4.0.0 Phase 2] gate 워치독 해제 제거 — 회로 자체가 사라졌다.
        # [카드 구독] 게이트 종료는 대기 카드를 갱신한다 — TUI 게이트
        # 진실은 카드 단일 (상태줄 은퇴). 성공이면 probing→ready로 뒤집고,
        # 실패면 대기 표시를 내린다. 시드 안 된 카드는 가드가 건너뛴다.
        # (pot_wait 기준 — gated는 판정 보관이라 건드리지 않는다.)
        try:
            tm = getattr(self, "task_manager", None)
            con = getattr(self, "console", None)
            tasks = tm.list_tasks() if tm is not None and hasattr(tm, "list_tasks") else []
            for t in tasks:
                if not getattr(t, "pot_wait", False):
                    continue
                t.pot_wait = False
                if ok and con is not None:
                    try:
                        from minint.ui.task_card_console import refresh_task_card

                        refresh_task_card(
                            con, t,
                            pick_open=self._task_pick_open(t.task_id)
                            if hasattr(self, "_task_pick_open") else False,
                        )
                    except Exception:  # noqa: BLE001 — 개별 갱신 실패 무시
                        continue
        except Exception:  # noqa: BLE001, S110 — 구독 실패가 종료 처리를 막지 않음
            pass
        # [Followup-6] 봇 체크 재시도가 대기 중이면 POT 준비와 함께 재분석한다.
        if ok and self._ensure_gate_state().pot_retry_pending:
            self._run_pending_retry()
            return
        pending = getattr(self, "_pending_download", None)
        if pending is None or not ok or not self._pot_manager.is_ready():
            return
        # 보류 소비를 먼저 — 아래 분기에서 복귀해도 이중 발화하지 않는다.
        self._pending_download = None
        if getattr(getattr(self, "ctrl", None), "running", False):
            # [이중 기동 차단 — 실측] 대기 중 수동 시작이면 보류분은 폐기한다.
            # 현재 다운로드가 우선이고, 옛 타겟 발화는 좀비 워커를 낳는다.
            try:
                from minint.core.diagnostics.log_event import LogEvent

                raw_log.raw(
                    "dl",
                    LogEvent(stage="DL", status="SKIP", scope="POT",
                             msg="stale queued download dropped — manual start wins"),
                    to_tui=False,
                )
            except Exception:  # noqa: BLE001, S110 — 진단 실패 무시
                pass
            return
        targets, v_id, a_id = pending
        self._start_download(targets, v_id, a_id)

    def _on_startup_unlocked(self):
        self._startup_completed = True
        self.update_ui_state()
        # [작업 구분] 구분선은 첫 분석 실행(run_analysis)에서 추가 — 미실행 시 불필요

    def _ensure_gate_state(self):
        """[Task 4-2] GateState 보장 — 기존 테스트 대역(SimpleNamespace)이
        직접 플래그만 가질 때 자동으로 GateState를 구성해 호환성을 유지한다.
        Thin Wrapper 금지(§6) 준수: gate_state 모듈 함수가 판정 로직의
        단일 진실이며, 여기는 호출부 컨테이너 생성만 담당한다.
        """
        if getattr(self, "_gate_state", None) is not None:
            return self._gate_state
        # watchdog 인스턴스는 property일 수 있지만, 재귀 루프를 막기 위해
        # property 내부가 또 _ensure_gate_state를 호출하기 전에 종료해야 한다.
        # _gate_watchdog/_analysis_watchdog property는 자신의 _gate_state를
        # 먼저 조회하므로, _gate_state가 없을 때만 인스턴스 dict로 폴백한다.
        # _analysis_watchdog_raw 키도 함께 확인한다 (테스트 대역 Raw 저장용).
        gs = GateState(
            self.__dict__.get("_gate_watchdog", None),
            self.__dict__.get("_analysis_watchdog",
                              self.__dict__.get("_analysis_watchdog_raw", None)),
        )
        # 기존 플래그 값 마이그레이션 (설정자 우선, 없으면 기본 False)
        # __dict__ 직접 조회 대신 getattr 사용 — 테스트 대역의 property getter가
        # 다시 _ensure_gate_state()를 호출하는 순환(RecursionError)을 원천 차단한다.
        # watchdog 인스턴스는 property일 수 있으므로 getattr 유지 (재귀 없음).
        gs.gate_active = bool(getattr(self, "_gate_watchdog_active", False))
        gs.analysis_active = bool(getattr(self, "_analysis_watchdog_active", False))
        gs.pot_retry_pending = bool(getattr(self, "_pot_retry_pending", False))
        gs.pot_retry_url = getattr(self, "_pot_retry_url", None)
        gs.pot_retry_done = getattr(self, "_pot_retry_done", set())
        self._gate_state = gs
        return gs

    def get_current_app_state(self) -> AppState:
        """[P3b] POT 백그라운드 작업(is_busy)은 입력 잠금 사유가 아니다 — 그 역할은
        toggle_download의 큐잉(_pending_download)이 맡는다. is_busy를 STARTUP 사유로
        두면 프리웜 진행 중 ENTER가 큐잉 분기에 도달하지 못하고 무반응으로 끝났다.
        """
        if not getattr(self, "_startup_completed", False):
            return AppState.STARTUP
        if self.ctrl.running:
            return AppState.RUNNING
        if self.ctrl.analyzing:
            return AppState.ANALYZING
        if self.ctrl.picking:
            return AppState.PICKING
        return AppState.IDLE

    # ── 게이트·분석 워치독·재시도 메서드 ─────────────────────────
    # [v4.0.0 Phase 2 / Task 2.3] gate 워치독 회로 제거 — B1/Q1 종결.
    #
    # [왜 제거했나] `_POTWorker.run()`은 `finally`에서 `finished_signal`을
    # **무조건 1회** 발행한다. 도달 가능한 실행 경로에서 `pot_finished`가
    # 반드시 나오므로, "신호가 안 올 때"를 잡는 `GATE_TIMEOUT_SEC`(900초)
    # 워치독은 오탐만 만들었다(느린 빌드 → "gate timeout — pot abandoned").
    # 판정의 진실은 이벤트(`pot_finished`)이고 타이머는 그 사본이었다.
    #
    # [남긴 것] `_arm/_disarm_analysis_watchdog`과 `_on_analysis_timeout`은
    # 무관하므로 유지한다. POT 진행 피드백(`pot_work_tick`)도 남긴다.

    def _arm_analysis_watchdog(self):
        """[Watchdog] 분석 스폰 1회 무장 — 이후 만료 판정은 폴링이 담당한다."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.arm_analysis_watchdog()

    def _disarm_analysis_watchdog(self):
        """[Watchdog] 분석 마감(성공/실패/만료) 해제 — 만료의 영속 재판정을 끊는다."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.disarm_analysis_watchdog()

    def _on_analysis_timeout(self):
        """[Watchdog] 분석 무응답 — 워커를 유기하고 FAIL로 마감한다.

        강제 terminate() 금지. 유기된 워커는 좀비 패턴으로 자연 종료를 기다리고,
        늦게 도착한 결과는 `_is_stale_analyze_signal()`이 폐기한다.
        """
        self._disarm_analysis_watchdog()
        if not self.ctrl.analyzing:
            return
        self.ctrl.abandon_analysis()
        self._pick_pending = False
        self._pick_targets = []
        self.ctrl._set_picking(False)
        self._clear_pick_key_handler()
        try:
            _clear = getattr(self, "_clear_analysis_progress_slot", None)
            if callable(_clear):
                _clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        # [pick 상태줄 정리] 죽은 analyzing 줄을 치운다 (카드·FAIL줄 고아 방지).
        try:
            _cs = getattr(getattr(self, "console", None), "clear_status_line", None)
            if callable(_cs):
                _cs()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        self.update_ui_state()
        # [P1] 타임아웃은 카드 없이 — 매칭 태스크를 FAILED로 닫고 bare
        # 1줄이 말한다. 비정상 분석에서 카드를 만들지 않는다 (ID L1 노출·
        # 자동 재시도 경합의 공장). 재시도·성공-fill은 태스크를 잇는다.
        if hasattr(self, "task_manager"):
            url = getattr(self, "base_anim_url", "") or ""
            for t in self.task_manager.list_tasks():
                if not t.url or not url:
                    continue
                if t.url == url or (t.url in url or url in t.url):
                    t.error_msg = "analysis timeout (retry)"
                    if t.state in (TaskState.QUEUED, TaskState.ANALYZING):
                        try:
                            t.transition_to(TaskState.FAILED)
                        except InvalidStateTransitionError:
                            t.state = TaskState.FAILED
                        self.task_manager.task_state_changed.emit(t.task_id, TaskState.FAILED)
        self.append_concise_log(
            log_emitter.emit_event(
                "ANAL", "FAIL",
                self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT",
                "analysis timeout (retry)",
            ),
            True,
            True,
        )

    def _maybe_retry_analysis(self, err) -> bool:
        """[BUG-27] POT 서버 기동 후 1회만 재분석을 큐잉한다.

        [v3.13.0] 판정 입력은 문자열이 아니라 **ErrorCode**다. 이전엔
        `err_msg.lower()`에 마커가 들어있는지 세었다(§12-48 위반).
        """
        if not isinstance(err, log_error.AnalysisError):
            err = log_error.classify(str(err))
        if err.code is not log_error.ErrorCode.BOT_CHECK:
            return False
        gs = self._ensure_gate_state()
        if gs.pot_retry_pending:
            return False
        url = self.action_bar.url_input.text().strip()
        # [정규 링크 재시도] 입력 폼 드리프트 방지 — 기존 정규화로 해소한
        # 링크로 스케줄한다 (매칭 폴백 없음).
        try:
            from minint.core.url_normalizer import normalize_target_url

            _norm = normalize_target_url(url)
            if _rlink_stripped := (_norm or "").strip():
                url = _rlink_stripped
                try:
                    self.action_bar.url_input.setText(url)
                except Exception:  # noqa: BLE001, S110 — 입력 반영 실패 무시
                    pass
        except Exception:  # noqa: BLE001, S110 — 정규화 실패 시 원문 유지
            pass
        if not gs.schedule_retry(url):
            return False
        # [F12 전용] 재시도 안내는 카드·FAIL 요약이 맡는다 — TUI 중복 방지.
        # 저수준 POT 가동 내역은 상세 로그로만 간다.
        raw_log.raw(
            "pot",
            log_emitter.emit_event("POT", "RUN", "POT",
                                   "bot-check detected — starting pot server, retrying once"),
            to_tui=False,
        )
        if self._pot_manager.is_ready():
            self._run_pending_retry()
        else:
            self._pot_manager.ensure_ready("gate")
        return True

    def _run_pending_retry(self):
        """[Followup-6] POT 준비 완료 후 보류 URL을 명시적으로 재분석한다."""
        url = self._ensure_gate_state().consume_retry()
        if not url:
            return
        self.action_bar.url_input.setText(url)
        _retry_ev = log_emitter.emit_event("POT", "RUN", "YT", "retrying analysis with po token")
        # [슬롯 씨드] enrich 틱과 한 줄 — 별개 상태줄 고아 방지.
        _retry_ev.component_id = "analysis-progress"
        _retry_ev.is_progress = True
        self.append_concise_log(
            _retry_ev,
            is_status=True,
            is_error=False,
        )
        self._arm_analysis_watchdog()
        if not self._preflight_deps_check():
            return
        self._analysis_seq += 1
        self.ctrl.spawn_analyzer(url, self.cfg)
        self.update_ui_state()

    def _is_stale_analyze_signal(self) -> bool:
        """유령 분석 결과 판별 — 지운 뒤 "stream analyzed"가 한 번 더 뜨는 버그 차단."""
        if not self.ctrl.state.analyzing:
            return True
        return not bool(self.action_bar.url_input.text().strip())

    def on_analyze_success(self, data):
        if self._is_stale_analyze_signal():
            return
        self._disarm_analysis_watchdog()
        self.ctrl._set_analyzing(False)
        # [v3.12.8 BUG-3] 성공했으므로 실패 게이트를 해제한다.
        self._analysis_failed = False
        self.extracted_data = data
        self._extracted_seq = getattr(self, "_analysis_seq", 0)
        # [v3.13.0 BUG-11/12] 마감 라인이 'analyzing ...' 상태 줄을 덮어쓴다.
        #
        # [근본] POT 게이트 진단(is_status=True)이 analyzing 자리를 선점해
        # 마감 라인이 덮어쓸 자리를 빼앗았다. 그 진단 라인을 F12로 격리
        # (BUG-12)했으므로 이제 마감 라인이 그 자리를 온전히 차지한다.
        #
        # [결과 — 사용자가 요구한 최종 형태 v4.0.0 카드 단일화]
        #   [ANAL RUN analyzing shorts...]      ← 분석 중(상태 줄)
        #   (태스크 카드 4줄)                   ← analyzing 자리를 이어받는다
        #   (개행)                              ← 큐 경계
        # 분석이 끝나면 진행 중 문구는 카드 시드가 치운다. 구 2줄 분석
        # 카드(제목·스펙)는 TUI에 찍지 않고 F12 감사로그로만 남긴다.
        if data.get("is_playlist"):
            self.stop_analysis_anim()
            # [목록 카드] 목록 분석도 4줄 카드로 완성한다 — 침묵 금지.
            # ENTRY 표는 자동 전개하지 않는다 (58줄 덤프 대신 카드가 표지다).
            # 멤버 선택은 카드 [lst]/Select에서 연다. formats intent 보류는
            # 여기서 해소한다 (목록에 포맷 표는 없다).
            self._pick_pending = False
            if hasattr(self, "task_manager"):
                url = getattr(self, "base_anim_url", "") or self.action_bar.url_input.text().strip()
                info = data.get("info") or {}
                entries = list(data.get("entries") or [])
                expanded = dict(data.get("expanded") or {})
                try:
                    from minint.core.url_normalizer import (
                        is_playlist_url,
                        page_identity_key,
                        page_tab_kind,
                        youtube_playlist_id,
                    )

                    _is_pl = is_playlist_url(url)
                except Exception:  # noqa: BLE001
                    _is_pl = False
                kind = "playlist" if _is_pl else "page"
                try:
                    tab = "" if _is_pl else page_tab_kind(url)
                except Exception:  # noqa: BLE001
                    tab = ""
                # 목록 URL 태스크 제거 — 배치 헤드가 대신한다.
                try:
                    for t in list(self.task_manager.list_tasks()):
                        if not t.url or not url:
                            continue
                        if t.url == url or (t.url in url or url in t.url):
                            self.task_manager.remove_task(t.task_id)
                except Exception:  # noqa: BLE001, S110
                    pass
                # [중복 배치 방지] 같은 목록 ID·페이지 키는 새로 만들지 않는다.
                try:
                    _dup = None
                    if _is_pl:
                        try:
                            _pid = youtube_playlist_id(url)
                        except Exception:  # noqa: BLE001 — ID 실패 시 중복 검사 스킵
                            _pid = ""
                        if _pid:
                            for _b in list(self.task_manager._batches.values()):
                                if getattr(_b, "kind", "") != "playlist":
                                    continue
                                try:
                                    _bpid = youtube_playlist_id(
                                        getattr(_b, "source_url", "") or "")
                                except Exception:  # noqa: BLE001 — ID 실패 무시
                                    _bpid = ""
                                if _bpid and _bpid == _pid:
                                    _dup = _b
                                    break
                    else:
                        try:
                            _pkey = page_identity_key(url)
                        except Exception:  # noqa: BLE001 — 키 실패 시 스킵
                            _pkey = ""
                        if _pkey:
                            for _b in list(self.task_manager._batches.values()):
                                if getattr(_b, "kind", "") != "page":
                                    continue
                                try:
                                    _bkey = page_identity_key(
                                        getattr(_b, "source_url", "") or "")
                                except Exception:  # noqa: BLE001 — 키 실패 무시
                                    _bkey = ""
                                if _bkey and _bkey == _pkey:
                                    _dup = _b
                                    break
                    if _dup is not None:
                        self.update_ui_state()
                        return
                except Exception:  # noqa: BLE001, S110 — 검사 실패 시 생성 계속
                    pass
                title = str(info.get("title") or data.get("title") or url)
                try:
                    platform = str(
                        self._platform_of_url(url)
                        if hasattr(self, "_platform_of_url")
                        else ""
                    )
                except Exception:  # noqa: BLE001
                    platform = ""
                # 목록 URL 태스크 제거 — 배치 헤드가 대신한다.
                try:
                    for t in list(self.task_manager.list_tasks()):
                        if not t.url or not url:
                            continue
                        if t.url == url or (t.url in url or url in t.url):
                            self.task_manager.remove_task(t.task_id)
                except Exception:  # noqa: BLE001, S110
                    pass
                # [목록 배치 헤드] 멤버 없이 배치만 — 표시 SSOT.
                # 멤버 태스크는 다운로드 기동 때 만든다.
                try:
                    from minint.ui.task_card_console import seed_batch_card

                    bid = self.task_manager.create_batch(
                        [],
                        title=title,
                        source_url=url,
                        kind=kind,
                        platform=platform,
                        page_tab=tab,
                        entries=entries,
                        expanded=expanded,
                        selected=[],
                    )
                    batch = self.task_manager.get_batch(bid)
                    if batch is not None:
                        seed_batch_card(self.console, batch, [])
                except Exception:  # noqa: BLE001, S110
                    pass
            self.update_ui_state()
            return
        if getattr(self, "_pick_pending", False):
            self._pick_pending = False
            self._open_pick(data)
            self.update_ui_state()
            return
        # [세대 혼합 방지] pick 표가 떠 있는 채로 새 분석이 오면 표 데이터를
        # 새 세대로 갈아끼운다 — 옛 표+새 카드의 교차 오염을 구조 차단.
        # ENTRY 표는 갈아끼울 스펙이 없어 닫는다 (확정분은 seq 가드가 버린다).
        ctrl = getattr(self, "_format_picker_controller", None)
        if ctrl is not None:
            try:
                from minint.ui.components.format_picker_overlay import (
                    EntryPickerController,
                )

                if isinstance(ctrl, EntryPickerController):
                    self._close_pick()
                else:
                    ctrl.update_data(data.get("v_list", []), data.get("a_list", []))
                    ctrl._data_seq = getattr(self, "_extracted_seq", 0)
            except Exception:  # noqa: BLE001, S110 — 표 갱신 실패가 카드를 막지 않음
                pass
        self.stop_analysis_anim()
        self._ensure_pot_for_info(data.get("info"))
        self.update_ui_state()

        # [v4.0.0 TaskCard] 분석 성공 시 TaskManager 내 해당 태스크 메타데이터 채우기 및 READY 전이
        if hasattr(self, "task_manager"):
            url = getattr(self, "base_anim_url", "") or self.action_bar.url_input.text().strip()
            info = data.get("info") or {}
            for t in self.task_manager.list_tasks():
                # 빈 URL 태스크는 매칭 제외 — "" in url이 True라 전 분석을 가로챈다
                if not t.url or not url:
                    continue
                if t.url == url or (t.url in url or url in t.url):
                    t.title = str(info.get("title") or t.title or "")
                    t.author = str(info.get("uploader") or t.author or "")
                    t.platform = str(
                        self._platform_of_url(url)
                        if hasattr(self, "_platform_of_url")
                        else (t.platform or "")
                    )
                    t.resolution = str(info.get("resolution") or t.resolution or "")
                    # 종류는 표시 SSOT에 위임 — URL 추측 금지 (BUG-18/19).
                    # _media_kind_for_display가 info 플래그→labs 순으로 판정한다.
                    t.kind = _media_kind_for_display(url, info, data) or t.kind or ""
                    t.format_id = str(info.get("format_id") or t.format_id or "")
                    t.info = dict(info)
                    try:
                        t.info["audio_only"] = bool(self.cfg.get("audio_only", False))
                    except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
                        pass
                    t.v_list = list(data.get("v_list") or [])
                    t.a_list = list(data.get("a_list") or [])
                    # 게이트 판정 보관 — 카드 L3 게이트 진행 표시용.
                    try:
                        t.gated = bool(_needs_pot(info))
                        # 시드 시점에 게이트가 안 끝났으면 카드 L3가 probing을
                        # 말한다 (plain ready 성급 표기 방지).
                        t.pot_wait = bool(
                            t.gated
                            and hasattr(self, "_pot_manager")
                            and self._pot_manager is not None
                            and not self._pot_manager.is_ready()
                        )
                    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 미표시
                        pass
                    # 재시도 성공이면 FAILED에서도 부활한다 — 제목·포맷이 왔으니 READY가 맞다
                    if t.state in (TaskState.QUEUED, TaskState.ANALYZING, TaskState.FAILED):
                        try:
                            t.transition_to(TaskState.READY)
                        except InvalidStateTransitionError:
                            t.state = TaskState.READY
                        self.task_manager.task_state_changed.emit(t.task_id, TaskState.READY)
                    # 묵은 실패 요약줄이 있으면 치운다 — 성공이 덮은 자리다
                    try:
                        clear_slot = getattr(self.console, "clear_component", None)
                        if callable(clear_slot):
                            clear_slot(f"analfail_{t.task_id}")
                    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                        pass
                    # [TaskCard] READY 카드 시드 — 빈 트랙 + 7버튼 (후보 A)
                    # [순서 보장] F12 감사줄은 버스 큐(QueuedConnection)에 대기 중이라
                    # 직접 append하면 새치기한다. singleShot(0)으로 큐를 비운 뒤
                    # 시드한다 — 카드가 analyzing 상태줄 자리를 잇는다.
                    try:
                        from PySide6.QtCore import QTimer

                        _tid = t.task_id
                        QTimer.singleShot(
                            0, lambda _tid=_tid: self._seed_task_card_later(_tid)
                        )
                    except Exception:  # noqa: BLE001, S110 — 시드 예약 실패 무시
                        pass

    def _seed_task_card_later(self, task_id: str) -> None:
        """지연 카드 시드 — singleShot(0)에서 호출된다.

        태스크가 그 사이 제거됐으면 조용히 끝낸다.
        """
        try:
            if not hasattr(self, "task_manager"):
                return
            task = self.task_manager.get_task(task_id)
            if task is None:
                return
            from minint.ui.task_card_console import seed_task_card

            seed_task_card(self.console, task)
        except Exception:  # noqa: BLE001, S110 — 시드 실패 무시
            pass

    def on_analyze_error(self, err):
        """[v3.13.0 BUG-27] payload는 log_error.AnalysisError (문자열 아님)."""
        if not isinstance(err, log_error.AnalysisError):
            err = log_error.classify(str(err))
        if self._is_stale_analyze_signal():
            return
        self._disarm_analysis_watchdog()
        self.ctrl._set_analyzing(False)
        self._analysis_failed = True
        self.extracted_data = {"info": None, "v_list": [], "a_list": []}
        self._extracted_seq = getattr(self, "_analysis_seq", 0)

        # [안내 전용 — 카드 없음] 재시도 버튼이 무의미한 입력·상태
        # 오류(GUIDANCE_ONLY_CODES)는 FAILED 카드를 남기지 않는다.
        # 스폰된 ANALYZING 흔적은 회수한다 (카드와 안내 동시 노출 금지).
        # TUI 1줄만 내고, 원문은 F12에 남긴다. 쿠키 팝업·POT 재시도도 없다.
        if err.code in log_error.GUIDANCE_ONLY_CODES:
            _gurl = getattr(self, "base_anim_url", "") or self.action_bar.url_input.text().strip()
            if hasattr(self, "task_manager"):
                for t in self.task_manager.list_tasks():
                    if not t.url or not _gurl:
                        continue
                    if t.url == _gurl or (t.url in _gurl or _gurl in t.url):
                        try:
                            from minint.ui.task_card_console import remove_task_card

                            remove_task_card(self.console, t)
                        except Exception:  # noqa: BLE001, S110 — 회수 실패 무시
                            pass
                        try:
                            self._remove_owned_spec_line("task", t.task_id)
                        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                            pass
                        try:
                            self.task_manager.remove_task(t.task_id)
                        except Exception:  # noqa: BLE001, S110 — 제거 실패 무시
                            pass
            self._close_pick()
            self.stop_analysis_anim(ok=False)
            self.update_ui_state()
            _platform = self._platform_of_url() if hasattr(self, "_platform_of_url") else "-"
            # [독립 블록] 안내줄은 브랜드 태그를 직접 단다 — analyzing...
            # 시드를 거치지 않으므로 후속줄(공백 거터)이면 브랜드가 없다.
            _g_ev = log_emitter.emit_event("ANAL", "FAIL", _platform, err.summary())
            _g_ev.is_continuation = False
            try:
                clear = getattr(getattr(self, "console", None), "clear_status_line", None)
                if callable(clear):
                    clear()
            except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                pass
            self.append_concise_log(_g_ev, False, True)
            # [F12 원문 보존] 앱 책임 차단(LL/WL)은 detail이 없어 조용히
            # 넘어가고, yt-dlp 책임(사적 플리)은 원문이 남는다.
            if err.detail:
                raw_log.raw("anal-error", err.detail, to_tui=False)
            return

        # [v4.0.0 TaskCard] 분석 실패 시 TaskManager 내 해당 태스크 FAILED 전이.
        # 시드는 하지 않는다 — 비정상 분석에서 카드를 만들지 않는다.
        # 실패 표시는 아래 bare 요약줄이 단독으로 맡는다.
        if hasattr(self, "task_manager"):
            url = getattr(self, "base_anim_url", "") or self.action_bar.url_input.text().strip()
            for t in self.task_manager.list_tasks():
                # 빈 URL 태스크는 매칭 제외 — "" in url이 True라 전 분석을 가로챈다
                if not t.url or not url:
                    continue
                if t.url == url or (t.url in url or url in t.url):
                    # [TaskCard] 카드 L3는 정규 요약으로 — 저수준 원문은 F12가 맡는다.
                    # 구 batch의 세련된 에러줄(err.summary)과 같은 문장이다.
                    try:
                        t.error_msg = err.summary()
                    except Exception:  # noqa: BLE001 — 요약 실패 시 원문 폴백
                        t.error_msg = str(getattr(err, "cause", err))
                    if t.state in (TaskState.QUEUED, TaskState.ANALYZING):
                        try:
                            t.transition_to(TaskState.FAILED)
                        except InvalidStateTransitionError:
                            t.state = TaskState.FAILED
                        self.task_manager.task_state_changed.emit(t.task_id, TaskState.FAILED)
        # [실측 수정 3] 실패는 열려 있는 표도 닫는다 — 단일 종료점.
        # 종전엔 플래그만 내리고 표가 유령으로 남았다.
        self._close_pick()
        self.stop_analysis_anim(ok=False)
        self.update_ui_state()
        platform_tag = self._platform_of_url() if hasattr(self, "_platform_of_url") else "-"
        # [브랜드 1회] 위에 `analyzing...` 브랜드가 남으므로 FAIL 요약은 후속줄로.
        # 실패는 카드 없이 bare 요약줄 1개가 단독으로 말한다 (시드 없음).
        _err_ev = log_emitter.emit_event("ANAL", "FAIL", platform_tag, err.summary())
        _err_ev.is_continuation = True
        # [pick 상태줄 정리] 죽은 analyzing 줄을 치운다.
        try:
            clear = getattr(getattr(self, "console", None), "clear_status_line", None)
            if callable(clear):
                clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        # 실패는 항상 TUI bare 요약 1줄 — 카드 시드가 없으므로 분기 없다.
        self.append_concise_log(
            _err_ev,
            False,
            True,
        )
        # [F12 원문 보존] TUI는 요약만, 원문은 F12에 남는다(§12-47).
        if err.detail:
            raw_log.raw("anal-error", err.detail, to_tui=False)
        # [v3.13.0 BUG-25] 여기서 개행을 넣지 않는다.
        # [사용자 확정] "실패는 그 작업 블록의 일부니까 개행 안 하는 게 맞음.
        #               물론 다음 작업은 오류로 끝난 이전 작업의 로그에서
        #               띄워져야겠지. 이 또한 방금 구현한 로직에서 우아하게 작동함.
        #               url 분석 자체가 새 작업 시작을 뜻하니까."
        # → 큐 경계는 **분석 기동 신호**(run_analysis) 1곳이 단독으로 만든다.
        #   실패 큐 뒤의 개행도 그 신호가 넣으므로, 종료 지점 개행은 중복이다.
        # [쿠키 안내 — 팝업 없음] 연령·인증 실패는 강제 다이얼로그 대신
        # 안내줄 "(set up account cookies)"로 설정(F3)을 가리킨다.
        # 쿠키를 넣은 사용자는 URL을 다시 입력 — 다음 카드가 올 때 소비된다.
        # [Followup-6] 봇 체크/PO 토큰 사유면 POT 기동 후 1회 재시도를 큐잉한다.
        if self._maybe_retry_analysis(err):
            return

    def _retry_deps(self):
        """[v3.8.1] deps 에러 시 ENTER로 재시도 — 에러 상태 초기화 후 재시도."""
        # 에러 상태 초기화
        self._startup_coord._state.deps_error_msg = ""
        # URL 입력창에 포커스
        self.action_bar.url_input.setFocus()
        # deps 체크 재시도 (toggle_download와 유사하지만 에러 상태에서 호출)
        try:
            targets = MediaController.parse_targets(
                self.action_bar.url_input.text().strip(),
                dedup=self.cfg.get("remove_duplicates"),
            )
        except ValueError:
            self.append_concise_log(
                log_emitter.emit_event("ANAL", "FAIL", "-", "invalid url (fix url)"),
                False,
                True,
            )
            return
        if not targets:
            return
        # deps 재시도 트리거
        self._startup_coord.report_deps(False, "")  # 에러 상태 클리어용
        self.toggle_download()

    def update_ui_state(self):
        state = self.get_current_app_state()

        # ActionBarWidget에 상태 위임 (SRP: UI 상태 동기화)
        # [실측 수정] Format 잠금 — 분석 데이터 있을 때만 켠다.
        _data = getattr(self, "extracted_data", None) or {}
        _has_pick = bool(
            getattr(self, "base_anim_url", "")
            and (_data.get("v_list") or _data.get("a_list"))
        )
        # [ENTRY] 플리·채널은 v/a가 없어도 entries로 Select 진입.
        _has_entry = bool(
            getattr(self, "base_anim_url", "")
            and _data.get("is_playlist") and _data.get("entries")
        )
        self.action_bar.update_state(state, has_deps_error=bool(getattr(self._startup_coord._state, "deps_error_msg", "")), has_pick=_has_pick, has_entry=_has_entry)
        # [ESC 문구] 표가 열려 있으면 ESC는 표 취소다 — RUNNING이어도 Cancel.
        # 라우팅(_esc_action)과 같은 순서 (표 우선). 상태머신은 그대로.
        try:
            if self._pick_active():
                self.action_bar.btn_esc.setEnabled(True)
                self.action_bar.btn_esc.setText("ESC Cancel")
        except Exception:  # noqa: BLE001, S110 — 문구 실패 무시
            pass

        # HeaderBarWidget 버튼들만 직접 제어
        self.btn_open.setEnabled(True)
        self.btn_change.setEnabled(state == AppState.IDLE)
        self.btn_settings.setEnabled(True)

        # [실패→재시도] 전패 배치가 열려 있고 입력 URL이 같으면 Start→Retry.
        # 둘 다 5자라 폰트가 안 밀린다. URL이 바뀌면 새 배치라 Start 그대로.
        # 입력창 원문과 키(정규화됨) 비교라 strip도 맞춘다.
        try:
            if state == AppState.IDLE and getattr(self, "_last_dl_failed", False):
                _key = getattr(self, "_last_dl_key", None) or ()
                _inp = strip_playlist_context(
                    self.action_bar.url_input.text().strip())
                if len(_key) == 1 and _inp and _inp == _key[0]:
                    self.action_bar.btn_enter.setText("↵ Retry")
        except Exception:  # noqa: BLE001, S110 — 라벨 실패가 상태를 막지 않음
            pass

        # [일시중지→계속] paused 배치가 열려 있고 입력 URL이 같으면 Start→Resume.
        # "↵ Resume"은 8자라 Start(7자)보다 1칸 넓지만 허용 (사용자 확정).
        # 실패-재시도와 겹치면 Resume 우선 (더 나중의 사용자 의도).
        # AppState는 늘리지 않는다 — IDLE+플래그+바로 paused가 다 드러난다.
        try:
            if state == AppState.IDLE and getattr(self, "_last_dl_paused", False):
                _key = getattr(self, "_last_dl_key", None) or ()
                _inp = strip_playlist_context(
                    self.action_bar.url_input.text().strip())
                if len(_key) == 1 and _inp and _inp == _key[0]:
                    self.action_bar.btn_enter.setText("↵ Resume")
        except Exception:  # noqa: BLE001, S110 — 라벨 실패가 상태를 막지 않음
            pass

        # [A-2/A-3] 열려 있는 설정 다이얼로그의 배치 설정을 상태에 맞게 잠근다.
        # 모델리스라 다운로드 시작 후에도 설정창이 살아있을 수 있다.
        try:
            dlg = getattr(self, "settings_dlg", None)
            if dlg is not None and dlg.isVisible():
                gate = getattr(dlg, "refresh_state_gate", None)
                if callable(gate):
                    gate()
        except Exception:  # noqa: BLE001, S110 — 게이트 실패가 상태 갱신을 막지 않음
            pass

        # [v3.13.0 BUG-15] 콘솔 상태 줄 플래그를 여기서 건드리지 않는다.
        # 상태 줄 덮어쓰기는 ConciseLogConsole.append()가 단독 소유한다.
        # 이전엔 run_analysis()이 끝나는 update_ui_state() → reset_status_flag()
        # 로 플래그를 지워, 완료 라인이 'analyzing...'을 치우지 못하고 새 줄로
        # 추가됐다(사용자 화면). 버튼 활성 상태와 덮어쓰기 상태는 무관하다.

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_centered_once", False):
            self._centered_once = True
            self.center_on_screen()
        if hasattr(self, "console"):
            self.console.on_resize()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "console"):
            self.console.on_resize()


    # [v3.9.0] 로그 미러는 ui/log_mirror.py로 이전 — 아래 4종은 호환 바인딩.

    def _render_concise(self, event, is_status=False, is_error=False):
        from minint.ui import log_mirror as _lm

        # [TaskCard 단일 진실] 태스크 슬롯 귀속 이벤트는 상태로 흡수하고
        # TUI 인쇄를 건너뛴다 — 카드는 상태에서 다시 그린다. F12·파일
        # 경로(_mirror_event_full)는 별도라 증거가 보존된다.
        # epoch 슬롯(구 경로)은 그대로 인쇄한다.
        if (hasattr(self, "task_manager")
                and not getattr(event, "is_progress", False)
                and str(getattr(event, "status", "") or "") == "SKIP"):
            # [스킵 흡수] 멤버 스킵은 조용히 FINISHED+skipped로 — 카드 꼬리가
            # 셈한다. 매칭 없으면 기존대로 인쇄한다.
            from minint.ui.task_card_console import (
                refresh_batch_card,
                refresh_task_card,
                task_id_from_slot,
            )

            _sk_tid = task_id_from_slot(getattr(event, "component_id", None))
            _sk_task = (self.task_manager.get_task(_sk_tid)
                        if _sk_tid is not None else None)
            if _sk_task is not None:
                try:
                    _sk_task.skipped = True
                except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                    pass
                if _sk_task.state != TaskState.FINISHED:
                    try:
                        _sk_task.transition_to(TaskState.FINISHED)
                    except InvalidStateTransitionError:
                        _sk_task.state = TaskState.FINISHED
                    self.task_manager.task_state_changed.emit(
                        _sk_tid, TaskState.FINISHED
                    )
                try:
                    _sk_batch = self.task_manager.batch_of_task(_sk_tid)
                    if _sk_batch is not None:
                        refresh_batch_card(
                            self.console, _sk_batch,
                            self.task_manager.batch_members(_sk_batch.batch_id),
                            pick_open=self._batch_pick_open(_sk_batch.batch_id),
                        )
                    else:
                        refresh_task_card(self.console, _sk_task,
                                        pick_open=self._task_pick_open(_sk_task.task_id))
                except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                    pass
                return None
        if (hasattr(self, "task_manager")
                and not getattr(event, "is_progress", False)
                and str(getattr(event, "status", "") or "") == "DONE"):
            # [완료 흡수] 멤버 1건 성공은 조용히 FINISHED로 — 카드 [n/N]이
            # 전진한다. 없으면 배치 끝까지 [1/N] 고착 (실측). 스킵과 달리
            # skipped 플래그는 세우지 않는다. 매칭 없으면 기존대로 인쇄.
            from minint.ui.task_card_console import (
                refresh_batch_card,
                refresh_task_card,
                task_id_from_slot,
            )

            _dn_tid = task_id_from_slot(getattr(event, "component_id", None))
            _dn_task = (self.task_manager.get_task(_dn_tid)
                        if _dn_tid is not None else None)
            if _dn_task is not None:
                try:
                    self.task_manager.update_task_progress(
                        _dn_tid, pct=100.0, speed="")
                except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                    pass
                try:
                    _ref = getattr(event, "media_ref", None)
                    if _ref:
                        _dn_task.file_path = str(_ref)
                except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                    pass
                if _dn_task.state in (
                    TaskState.DOWNLOADING,
                    TaskState.READY,
                    TaskState.QUEUED,
                ):
                    try:
                        _dn_task.transition_to(TaskState.FINISHED)
                    except InvalidStateTransitionError:
                        _dn_task.state = TaskState.FINISHED
                    self.task_manager.task_state_changed.emit(
                        _dn_tid, TaskState.FINISHED
                    )
                try:
                    _dn_batch = self.task_manager.batch_of_task(_dn_tid)
                    if _dn_batch is not None:
                        refresh_batch_card(
                            self.console, _dn_batch,
                            self.task_manager.batch_members(_dn_batch.batch_id),
                            pick_open=self._batch_pick_open(_dn_batch.batch_id),
                        )
                    else:
                        refresh_task_card(self.console, _dn_task,
                                        pick_open=self._task_pick_open(_dn_task.task_id))
                except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                    pass
                return None
        if (hasattr(self, "task_manager")
                and not getattr(event, "is_progress", False)
                and str(getattr(event, "status", "") or "") == "FAIL"
                and bool(getattr(event, "is_error", False))):
            # [실패 흡수] 귀속 실패는 조용히 FAILED로 — 카드가 DOWNLOADING에
            # 고착되지 않는다. 원인 코드도 함께 기록한다 (L3 표시용).
            # 매칭 없으면 기존대로 인쇄한다 (일반 결론줄 보존).
            from minint.ui.task_card_console import (
                refresh_batch_card,
                refresh_task_card,
                task_id_from_slot,
            )

            _fl_tid = task_id_from_slot(getattr(event, "component_id", None))
            _fl_task = (self.task_manager.get_task(_fl_tid)
                        if _fl_tid is not None else None)
            if _fl_task is not None:
                if getattr(event, "msg", ""):
                    try:
                        _fl_task.error_msg = str(event.msg)
                    except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                        pass
                try:
                    _fl_code = str(getattr(event, "error_code", "") or "")
                except Exception:  # noqa: BLE001 — 코드 조회 실패 무시
                    _fl_code = ""
                if _fl_code:
                    try:
                        _fl_task.error_code = _fl_code
                    except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                        pass
                if _fl_task.state in (
                    TaskState.DOWNLOADING,
                    TaskState.READY,
                    TaskState.QUEUED,
                ):
                    try:
                        _fl_task.transition_to(TaskState.FAILED)
                    except InvalidStateTransitionError:
                        _fl_task.state = TaskState.FAILED
                    self.task_manager.task_state_changed.emit(
                        _fl_tid, TaskState.FAILED
                    )
                try:
                    _fl_batch = self.task_manager.batch_of_task(_fl_tid)
                    if _fl_batch is not None:
                        refresh_batch_card(
                            self.console, _fl_batch,
                            self.task_manager.batch_members(_fl_batch.batch_id),
                            pick_open=self._batch_pick_open(_fl_batch.batch_id),
                        )
                    else:
                        refresh_task_card(self.console, _fl_task,
                                        pick_open=self._task_pick_open(_fl_task.task_id))
                except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                    pass
                return None
        if hasattr(self, "task_manager") and getattr(event, "is_progress", False):
            from minint.pipeline.progress_emitter_service import batch_id_from_slot
            from minint.ui.task_card_console import (
                refresh_batch_card,
                refresh_task_card,
                task_id_from_slot,
                update_task_bar,
            )

            # [좀비 틱 차단] enrich (n/N)은 raw 버스(지연)와 결과 신호(즉시)의
            # 순서가 역전될 수 있다 — 결과보다 늦게 도착한 틱이 제거된 슬롯을
            # 되살려 히스토리에 남긴다 (실측: analyzing (9/9) 잔류).
            # 정상 틱은 분석 중에만 오므로 analyzing이 아니면 버린다.
            if getattr(event, "component_id", None) == "analysis-progress":
                try:
                    _analyzing = bool(
                        getattr(getattr(self, "ctrl", None), "analyzing", False)
                    )
                except Exception:  # noqa: BLE001 — 조회 실패 시 통과(안전측)
                    _analyzing = True
                if not _analyzing:
                    return None
                # [(n/N) 보관] enrich 구조 필드만 읽는다 (문자열 파싱 금지).
                # 폴링 경과초와 한 줄 공존 조립용. 좀비는 위에서 버려졌으므로
                # 여기는 살아있는 분석의 틱만 온다.
                try:
                    _pn = getattr(event, "progress_n", None)
                    _pm = getattr(event, "progress_m", None)
                    if isinstance(_pn, int) and isinstance(_pm, int):
                        self._analysis_tick_nm = (_pn, _pm)
                except Exception:  # noqa: BLE001, S110 — 보관 실패 무시
                    pass
            # [T-3 좀비 틱 차단] TXT enrich 틱은 드라이버 활성 배치 것만 받는다.
            _tcid = str(getattr(event, "component_id", None) or "")
            if _tcid.startswith("txt-progress#"):
                try:
                    _tactive = _tcid.split("#", 1)[1] in getattr(
                        self, "_txt_enrich_active", set())
                except Exception:  # noqa: BLE001 — 조회 실패 시 통과(안전측)
                    _tactive = True
                if not _tactive:
                    return None
            cid = getattr(event, "component_id", None)
            tid = task_id_from_slot(cid)
            if tid is not None:
                task = self.task_manager.get_task(tid)
                if task is None:
                    return _lm.render_concise(self, event, is_status, is_error)
                pct = getattr(event, "pct", None)
                if pct is not None:
                    # 멤버 DOWNLOADING 승격 — 배치 진행 중 첫 틱에서 올라탄다
                    if task.state in (
                        TaskState.QUEUED,
                        TaskState.READY,
                        TaskState.ANALYZING,
                    ):
                        try:
                            task.transition_to(TaskState.DOWNLOADING)
                        except Exception:  # noqa: BLE001 — 전이 실패 시 강제
                            task.state = TaskState.DOWNLOADING
                        self.task_manager.task_state_changed.emit(
                            tid, TaskState.DOWNLOADING
                        )
                    # [구 단계 계승] hook 구조 제목 — 미분석 태스크 1행이 여기서 채워진다
                    tick_title = str(getattr(event, "title", "") or "").strip()
                    title_arrived = bool(tick_title and not task.title)
                    if title_arrived:
                        task.title = tick_title
                    speed = str(getattr(event, "speed", "") or "")
                    self.task_manager.update_task_progress(
                        tid, pct=float(pct), speed=speed
                    )
                    try:
                        batch = self.task_manager.batch_of_task(tid)
                        if batch is not None:
                            refresh_batch_card(
                                self.console,
                                batch,
                                self.task_manager.batch_members(batch.batch_id),
                                pick_open=self._batch_pick_open(batch.batch_id),
                            )
                        elif title_arrived:
                            refresh_task_card(
                                self.console, task,
                                pick_open=self._task_pick_open(task.task_id),
                            )
                        else:
                            update_task_bar(self.console, task)
                    except Exception:  # noqa: BLE001, S110 — 바 갱신 실패 무시
                        pass
                else:
                    # 결론 흡수 — 경로는 원자 참조, 크기는 실측한다.
                    # 문자열 파싱으로 값을 뽑지 않는다 (§12-48).
                    # LIVE 펄스(분모 없는 녹화 틱)는 스텝만 전진시킨다.
                    if (task.kind or "").upper() == "LIVE":
                        task.live_step += 1
                    ref = getattr(event, "media_ref", None)
                    if ref:
                        task.file_path = str(ref)
                        try:
                            task.file_size = int(os.path.getsize(ref))
                        except OSError:
                            pass
                    if bool(getattr(event, "is_error", False)) and getattr(
                        event, "msg", ""
                    ):
                        task.error_msg = str(event.msg)
                    try:
                        _ecode = str(getattr(event, "error_code", "") or "")
                    except Exception:  # noqa: BLE001 — 코드 조회 실패 무시
                        _ecode = ""
                    if _ecode:
                        try:
                            task.error_code = _ecode
                        except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                            pass
                    # [실패 즉시 전이] 멤버 실패는 배치 끝을 기다리지 않는다 —
                    # 카드가 DOWNLOADING에 고착되면 고장으로 보인다.
                    if bool(getattr(event, "is_error", False)) and task.state in (
                        TaskState.DOWNLOADING,
                        TaskState.READY,
                        TaskState.QUEUED,
                    ):
                        try:
                            task.transition_to(TaskState.FAILED)
                        except InvalidStateTransitionError:
                            task.state = TaskState.FAILED
                        self.task_manager.task_state_changed.emit(
                            tid, TaskState.FAILED
                        )
                    try:
                        batch = self.task_manager.batch_of_task(tid)
                        if batch is not None:
                            refresh_batch_card(
                                self.console,
                                batch,
                                self.task_manager.batch_members(batch.batch_id),
                                pick_open=self._batch_pick_open(batch.batch_id),
                            )
                        else:
                            refresh_task_card(
                                self.console, task,
                                pick_open=self._task_pick_open(task.task_id),
                            )
                    except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                        pass
                return None
            bid = batch_id_from_slot(cid)
            if bid is not None:
                # 배치 결론줄 — 배치 카드만 갱신하고 인쇄는 생략한다
                try:
                    batch = self.task_manager.get_batch(bid)
                    if batch is not None:
                        refresh_batch_card(
                            self.console,
                            batch,
                            self.task_manager.batch_members(bid),
                            pick_open=self._batch_pick_open(bid),
                        )
                except Exception:  # noqa: BLE001, S110 — 갱신 실패 무시
                    pass
                return None

        return _lm.render_concise(self, event, is_status, is_error)

    def _mirror_event_full(self, event, is_status=False):
        from minint.ui import log_mirror as _lm

        return _lm.mirror_event_full(self, event, is_status)

    def _mirror_full_log(self, line, is_status=False, component_id: str | None = None):
        from minint.ui import log_mirror as _lm

        return _lm.mirror_full_log(self, line, is_status, component_id)

    def append_concise_log(self, msg, is_status=False, is_error=False, fg_color=None):
        if isinstance(msg, LogEvent):
            msg.is_status = is_status
            msg.is_error = is_error
            raw_log.raw("ui", msg, to_tui=True)
        else:
            raw_log.raw("ui", msg, is_status=is_status, is_error=is_error, to_tui=True)

    def toggle_verbose_log(self):
        """F12 상세 로그 창 토글 — 정돈된 버퍼만 표시."""
        if getattr(self, "verbose_win", None) is not None and self.verbose_win.isVisible():
            self.verbose_win.close()
            return
        if self.verbose_win is None:
            self.verbose_win = VerboseLogWindow(self)
            content = "\n".join(self._full_log_buf)
            if not content.strip():
                content = log_emitter.emit_event("SYS", "OK", "LOG", "empty buffer")
            self.verbose_win.set_content(content)
            self._full_log_win_n = len(self._full_log_buf)
        else:
            pending = list(self._full_log_buf)[self._full_log_win_n:]
            for line in pending:
                # [F12 append-only] 버퍼가 진실 — 재생도 추가만 한다.
                self.verbose_win.append(line)
            self._full_log_win_n = len(self._full_log_buf)
        self.verbose_win.show()
        self.verbose_win.raise_()
        self.verbose_win.activateWindow()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_F12:
            self.toggle_verbose_log()
            event.accept()
            return
        if key == Qt.Key.Key_F1:
            if getattr(self, "btn_change", None) and self.btn_change.isEnabled():
                self.change_folder()
            event.accept()
            return
        if key == Qt.Key.Key_F2:
            if getattr(self, "btn_open", None) and self.btn_open.isEnabled():
                _open_windows_explorer(self.cfg["download_path"])
            event.accept()
            return
        if key == Qt.Key.Key_F3:
            if getattr(self, "btn_settings", None) and self.btn_settings.isEnabled():
                self.open_settings()
            event.accept()
            return
        if key == Qt.Key.Key_F4:
            action_bar = getattr(self, "action_bar", None)
            btn_txt = getattr(action_bar, "btn_txt", None) if action_bar else None
            if btn_txt and btn_txt.isEnabled():
                self.pick_txt()
            event.accept()
            return
        if key == Qt.Key.Key_F5:
            # [일시중지] 실행 중 VOD만 멈추고 .part는 남긴다.
            # 라이브는 abort로 우회한다. 그 외 상태에선 조용히 무시.
            self.pause_download()
            event.accept()
            return

        # PICKING 상태에서 포맷 선택 컨트롤러로 키 라우팅
        state = self.get_current_app_state()
        if state == AppState.PICKING:
            ctrl = getattr(self, "_format_picker_controller", None)
            if ctrl is not None:
                if key == Qt.Key.Key_Tab:
                    # Shift+Tab은 Backtab으로 처리
                    if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                        ctrl.on_backtab()
                    else:
                        ctrl.on_tab()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Up:
                    ctrl.on_up()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Down:
                    ctrl.on_down()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Left:
                    ctrl.on_left()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Right:
                    ctrl.on_right()
                    event.accept()
                    self._refresh_pick_spec()
                    return
                if key == Qt.Key.Key_Return or key == Qt.Key.Key_Enter:
                    ctrl.on_enter()
                    event.accept()
                    return
                if key == Qt.Key.Key_Escape:
                    ctrl.on_escape()
                    event.accept()
                    return

        if key == Qt.Key.Key_Escape:
            self._esc_action()
            event.accept()
            return
        if key == Qt.Key.Key_Return or key == Qt.Key.Key_Enter:
            # [v3.8.1] deps 에러 시 ENTER로 재시도
            if self._startup_coord._state.deps_error_msg and not self._startup_completed:
                self._retry_deps()
                event.accept()
                return
            # [v3.8.1] Setup 완료 후 ENTER로 다운로드 시작
            if self._startup_completed:
                self.toggle_download()
                event.accept()
                return
        super().keyPressEvent(event)

    def _split_batch_lines(self, raw: str) -> list:
        """배치 입력 줄 분해 — 유효 URL만, 무효는 조용히 제거 (ENTRY-4).

        parse_targets는 한 줄이라도 비URL이면 전체를 거부하는데, txt·붙여넣기
        배치는 어중간한 줄이 섞이는 게 정상이라 여기서 먼저 건진다.
        전량 무효면 [] (조용히 귀환 — 빨간 줄 없음).
        """
        import os as _os

        if _os.path.isfile(raw) and raw.lower().endswith(".txt"):
            try:
                with open(raw, "r", encoding="utf-8") as f:
                    lines = [ln.strip() for ln in f]
            except OSError:
                return []
        else:
            lines = [ln.strip() for ln in raw.splitlines()]
        out = []
        for ln in lines:
            if not ln or ln.startswith("#"):
                continue
            if ln.startswith("www."):
                ln = "https://" + ln
            if _is_valid_url(ln):
                out.append(ln)
        return out

    def _wrap_confirmed_targets(self, targets):
        """확정 URL에 플리 출처를 입힌다 (P5 fix).

        파싱 경로는 문자열, 확정분은 분류 객체로 (메타 보존).
        출처 없으면 문자열 그대로.
        """
        from minint.pipeline.classifier_service import ItemClassifier

        plctx = self._confirmed_playlist_context(targets)
        if not plctx:
            return targets
        wrapped = []
        for u in targets or []:
            meta = plctx.get(u) if isinstance(u, str) else None
            if meta:
                wrapped.append(ItemClassifier.classify(
                    u, raw_info={"url": u, "playlist": meta}))
            else:
                wrapped.append(u)
        return wrapped

    def _confirmed_playlist_context(self, urls):
        """확정 URL별 플리 출처 — {url: {title,index,count,url}} (P5 fix).

        분석 flat 목록 순서가 플리 순서다. 중첩 전개분은 expanded 역조회.
        플리 출처 아니면 빈 dict (폴더 없음).
        """
        data = getattr(self, "extracted_data", None) or {}
        if not data.get("is_playlist"):
            return {}
        title = str(data.get("title") or "").strip()
        if not title:
            return {}
        entries = data.get("entries") or []
        order = [e.get("url") for e in entries if e.get("url")]
        expanded = data.get("expanded") or {}
        parent_of = {}
        parent_title = {}
        for pl in entries:
            if str(pl.get("ie_key") or "") != "YoutubeTab":
                continue
            purl = pl.get("url") or ""
            for n, v in enumerate(expanded.get(purl) or [], 1):
                if v.get("url"):
                    parent_of[v["url"]] = (purl, n, len(expanded.get(purl) or []))
                    parent_title[purl] = str(pl.get("title") or title)
        try:
            source = self.action_bar.url_input.text().strip()
        except Exception:  # noqa: BLE001 — 읽기 실패 무시
            source = getattr(self, "base_anim_url", "") or ""
        ctx = {}
        for u in urls or []:
            if u in order:
                ctx[u] = {"title": title, "url": source,
                          "index": order.index(u) + 1, "count": len(order)}
            elif u in parent_of:
                purl, n, c = parent_of[u]
                ctx[u] = {"title": parent_title.get(purl, title), "url": purl,
                          "index": n, "count": c,
                          "page": {"title": title, "url": source}}
        return ctx


    def _confirmed_entry_targets(self):
        """ENTRY 확정 subset — 유효할 때만 URL 목록, 아니면 None.

        유효 조건 2개: ① 확정 시점 분석 세대와 현 세대 일치
        ② 입력창 URL이 확정 시점 URL과 일치 (다운로드 후 clear되면 파싱 경로로).
        """
        saved = getattr(self, "_confirmed_entries", None) or {}
        urls = saved.get("download_urls") or saved.get("urls") or []
        if not urls:
            return None
        if saved.get("seq") != getattr(self, "_extracted_seq", 0):
            return None
        try:
            current = self.action_bar.url_input.text().strip()
        except Exception:  # noqa: BLE001 — 입력 읽기 실패는 파싱 경로로
            return None
        if saved.get("source") and current != saved["source"]:
            return None
        return urls

    def toggle_download(self):
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        coord.toggle_download()

    def _on_format_button(self):
        """[E3] Format 버튼 — 현 분석에 pick flow. 분석 없으면 힌트."""
        if self.get_current_app_state() == AppState.PICKING:
            # [실측 수정 2] 선택기 오픈 중 Format("Select") 클릭 = 확정.
            self._submit_pick()
            return
        url = getattr(self, "base_anim_url", "") or ""
        data = getattr(self, "extracted_data", None) or {}
        # [ENTRY] 플리·채널은 v/a 대신 entries로 Select 진입.
        if self.get_current_app_state() == AppState.IDLE and data.get("is_playlist"):
            try:
                self._entry_batch_id = None
            except Exception:  # noqa: BLE001, S110 — 무시
                pass
            if data.get("entries"):
                self._open_entry(data)
            return
        if not url or not (data.get("v_list") or data.get("a_list")):
            # [실측 수정] 데이터 없으면 조용히 귀환 — 버튼이 잠겨 있어
            # 정상 경로에서 도달하지 않는다. 빨간 힌트는 무례하다.
            return
        if self.get_current_app_state() != AppState.IDLE:
            return
        self._start_pick_flow(url)

    def _start_download(self, targets, v_id, a_id):
        # [v3.8.0 2차 방어선] 워커 구동 직전 URL 재검증
        bad = [t for t in targets or [] if not _is_valid_url(getattr(t, "url", t))]
        if bad:
            self.append_concise_log(
                log_emitter.emit_event(
                    "ANAL", "FAIL", "-",
                    "invalid url (fix url)",
                ),
                False,
                True,
            )
            return
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        coord._start_download(targets, v_id, a_id)

    def _attach_live_info(self, targets):
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        return coord._attach_live_info(targets)

    def _wait_pot_if_needed(self):
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        coord._wait_pot_if_needed()

    def _start_pick_flow(self, url):
        # [D1] light 결과가 이미 표 전체 분량이면 deep 재분석 없이 즉시 표출.
        # deep 재분석은 m3u8 간헐 hang + heartbeat 연장으로 "analyzing formats..."
        # 영구 정지를 만들었다(20261007 리포트). HLS 변형은 표에서 빠진다.
        data = getattr(self, "extracted_data", None) or {}
        # [세대 가드] 새 분석이 진행 중이면 옛 캐시로 표를 내지 않는다 —
        # 결과 도착 시 _pick_pending 경로로 새 세대가 표가 된다.
        analyzing = bool(getattr(getattr(self, "ctrl", None), "analyzing", False))
        # [카드 목록 우선] 태스크가 포맷 목록을 들고 있으면 전역 세대와
        # 무관하게 재분석 없이 연다 — 카드 [fmt] 연타 스피너 해소.
        if not analyzing and hasattr(self, "task_manager"):
            try:
                _t = self._task_matching_url(url)
            except Exception:  # noqa: BLE001 — 매칭 실패 시 기존 경로
                _t = None
            if _t is not None and (getattr(_t, "v_list", None) or getattr(_t, "a_list", None)):
                self._pick_targets = [url]
                self._open_pick({
                    "v_list": list(_t.v_list or []),
                    "a_list": list(_t.a_list or []),
                    "info": dict(getattr(_t, "info", None) or {}),
                })
                return
        if (
            getattr(self, "base_anim_url", "") == url
            and (data.get("v_list") or data.get("a_list"))
            and not analyzing
        ):
            self._pick_targets = [url]
            self._open_pick(data)
            return
        self._pick_targets = [url]
        # [실측 수정 1] preflight를 먼저 — 실패 시 보류·워치독·RUN줄 없이
        # 조용히 돌아간다. 종전엔 보류가 남고 워치독이 만료 FAIL을 쐈다.
        if not self._preflight_deps_check():
            return
        self._pick_pending = True
        platform_tag = self._platform_of_url(url) if hasattr(self, "_platform_of_url") else "YT"
        raw_log.raw(
            "anal",
            LogEvent(
                stage="ANAL",
                status="RUN",
                scope=platform_tag,
                msg="analyzing formats...",
                is_status=True,
            ),
            to_tui=True,
        )
        self._arm_analysis_watchdog()
        self._analysis_seq += 1
        self.ctrl.spawn_analyzer(url, self.cfg)
        self.update_ui_state()

    def _open_batch_entry(self, batch: list) -> None:
        """txt·붙여넣기 배치 ENTRY 오픈 — 줄별 pseudo 항목.

        kind는 classify_target_kind 1함수, 무효 줄은 _split_batch_lines에서
        이미 제거됨. 확정 시 source는 입력창 원문(읽기전용 잠금 중이라 불변).
        """
        try:
            self._entry_batch_id = None
        except Exception:  # noqa: BLE001, S110 — 무시
            pass
        from minint.pipeline.classifier_service import ItemClassifier

        self._open_entry({"is_playlist": True, "entries": [
            {"title": u, "ie_key": "YoutubeTab"
             if ItemClassifier.classify_target_kind(u) == "Playlist"
             else "Youtube",
             "duration": None, "url": u}
            for u in batch
        ]})

    def _open_entry(self, data) -> None:
        """ENTRY 진입 단일점 — _open_pick의 ENTRY 대응 (재진입 안전)."""
        self._close_pick()
        self._show_entry_menu(data)

    def _open_pick(self, data) -> None:
        """선택기 진입 단일점 — 이미 열려 있으면 닫고 연다 (재진입 안전).

        [실측 수정 3] 열기 경로(캐시 직접·분석 결과 보류)가 둘이라 둘째가
        첫째 표를 고아로 남겼다. 진입이 하나면 그런 일이 구조적으로 없다.
        [표적 보존] _close_pick이 _pick_targets를 비우므로, 진입 전 표적을
        살려둔다 — 비워지면 앵커·실시간동기·확정이 엉뚱한 카드(보통 마지막
        분석 URL)로 간다.
        """
        try:
            _saved_targets = list(getattr(self, "_pick_targets", None) or [])
        except Exception:  # noqa: BLE001 — 저장 실패 시 빈손
            _saved_targets = []
        self._close_pick()
        if _saved_targets:
            self._pick_targets = _saved_targets
        self._show_pick_menu(data)

    def _close_pick(self) -> None:
        """선택기 종료 단일점 — 멱등. 참조·핸들러·플래그 전부 정리.

        [실측 수정 3] 확정·취소·에러·새 분석 어디서 와도 같은 뒷정리다.
        흩어진 해제가 하나라도 빠지면 표 유령 + 상태 desync가 된다.
        """
        ctrl = getattr(self, "_format_picker_controller", None)
        try:
            _anchor = getattr(ctrl, "_anchor_component_id", None) if ctrl is not None else None
        except Exception:  # noqa: BLE001 — 앵커 조회 실패 무시
            _anchor = None
        if ctrl is not None:
            try:
                ctrl.remove_from_console()
            except Exception:  # noqa: BLE001, S110 — 제거 실패 무시
                pass
            self._format_picker_controller = None
        try:
            _te = getattr(getattr(self, "console", None), "te", None)
            _grid = getattr(_te, "_grid_overlay", None) if _te is not None else None
            if _grid is not None and hasattr(_grid, "picker_geometry"):
                _grid.picker_geometry = None
        except Exception:  # noqa: BLE001, S110 — 기하 정리 실패 무시
            pass
        self._clear_pick_key_handler()
        self.ctrl._set_picking(False)
        self._pick_pending = False
        self._pick_targets = []
        # [sav 복원] 닫힌 표의 소유 카드 6슬롯을 [lst]로 되돌린다.
        # 단일 카드 [sav]도 [fmt]로 되돌린다.
        try:
            _bid = None
            _tid = None
            if _anchor and str(_anchor).startswith("card_batch_"):
                _bid = str(_anchor)[len("card_batch_"):].split("#l", 1)[0] or None
            elif _anchor and str(_anchor).startswith("card_"):
                _tid = str(_anchor)[len("card_"):].split("#l", 1)[0] or None
            if _bid and hasattr(self, "task_manager"):
                from minint.ui.task_card_console import refresh_batch_card

                _b = self.task_manager.get_batch(_bid)
                if _b is not None:
                    refresh_batch_card(
                        self.console, _b,
                        self.task_manager.batch_members(_bid),
                        pick_open=False,
                    )
            elif _tid and hasattr(self, "task_manager"):
                from minint.ui.task_card_console import refresh_task_card

                _t = self.task_manager.get_task(_tid)
                if _t is not None:
                    refresh_task_card(self.console, _t, pick_open=False)
        except Exception:  # noqa: BLE001, S110 — 복원 실패 무시
            pass

    def _batch_pick_open(self, batch_id: str | None) -> bool:
        """해당 배치의 ENTRY 표가 열려 있는가 — [sav] 표시 판정 단일 출처."""
        try:
            if not batch_id:
                return False
            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
            )
            from minint.ui.task_card_console import batch_line_id

            ctrl = getattr(self, "_format_picker_controller", None)
            return (
                isinstance(ctrl, EntryPickerController)
                and getattr(ctrl, "_anchor_component_id", None)
                == batch_line_id(batch_id, 4)
            )
        except Exception:  # noqa: BLE001 — 판정 실패 시 닫힘 취급
            return False

    def _task_pick_open(self, task_id: str | None) -> bool:
        """해당 단일 카드의 포맷 표가 열려 있는가 — [sav] 표시 판정 단일 출처."""
        try:
            if not task_id:
                return False
            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
                FormatPickerController,
            )
            from minint.ui.task_card_console import card_line_id

            ctrl = getattr(self, "_format_picker_controller", None)
            return (
                isinstance(ctrl, FormatPickerController)
                and not isinstance(ctrl, EntryPickerController)
                and getattr(ctrl, "_anchor_component_id", None)
                == card_line_id(task_id, 4)
            )
        except Exception:  # noqa: BLE001 — 판정 실패 시 닫힘 취급
            return False

    def _refresh_batch_live(self, batch_id: str) -> bool:
        """생방송 배치 갱신 — [sav]/[lst] 보존 (틱이 표를 덮지 않는다).

        틱·일시중지·재시도 경로가 pick_open 기본값(False)으로 고치면
        열린 표와 버튼 행이 어긋나 클릭이 죽는다 (실측). 소유 배치의
        표 상태를 읽어 그대로 다시 그린다.
        """
        try:
            tm = getattr(self, "task_manager", None)
            if tm is None:
                return False
            batch = tm.get_batch(batch_id)
            if batch is None:
                return False
            from minint.ui.task_card_console import refresh_batch_card

            refresh_batch_card(
                self.console, batch, tm.batch_members(batch_id),
                pick_open=self._batch_pick_open(batch_id),
            )
            return True
        except Exception:  # noqa: BLE001 — 갱신 실패 무시
            return False

    def _close_pick_if_anchored(self, line4_id: str | None) -> None:
        """제거되는 카드에 붙은 표면 닫는다 — 다른 카드 표는 유지."""
        try:
            if not line4_id:
                return
            ctrl = getattr(self, "_format_picker_controller", None)
            if ctrl is not None and getattr(
                ctrl, "_anchor_component_id", None
            ) == line4_id:
                self._close_pick()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass

    def _task_matching_url(self, url: str):
        """URL 매칭 태스크 — 카드 경로 공용 (부분일치 허용, 빈 URL 제외)."""
        if not url or not hasattr(self, "task_manager"):
            return None
        for t in self.task_manager.list_tasks():
            if not t.url:
                continue
            if t.url == url or (t.url in url or url in t.url):
                return t
        return None

    def _batch_for_source_url(self, url: str):
        """입력 URL의 소유 목록 배치 — Start 확장용 (playlist/page만).

        원 URL 단일 호출은 카드 추적·멤버 재시도를 우회한다 (실측:
        플레이리스트 원 URL 기동이 배치 카드를 영원히 얼림). entries가
        있는 배치만 반환한다. 없으면 None (기존 단일 경로).
        """
        try:
            tm = getattr(self, "task_manager", None)
            if tm is None or not url:
                return None
            from minint.core.url_normalizer import (
                page_identity_key,
                youtube_playlist_id,
            )

            for b in list(tm._batches.values()):
                try:
                    kind = str(getattr(b, "kind", "") or "")
                    if kind not in ("playlist", "page"):
                        continue
                    if not (getattr(b, "entries", None) or []):
                        continue
                    src = str(getattr(b, "source_url", "") or "")
                    if not src:
                        continue
                    if kind == "playlist":
                        try:
                            _pid = youtube_playlist_id(url)
                            _bpid = youtube_playlist_id(src)
                        except Exception:  # noqa: BLE001 — ID 실패 시 다름
                            continue
                        if _pid and _pid == _bpid:
                            return b
                    else:
                        try:
                            _pkey = page_identity_key(url)
                            _bkey = page_identity_key(src)
                        except Exception:  # noqa: BLE001 — 키 실패 시 다름
                            continue
                        if _pkey and _pkey == _bkey:
                            return b
                except Exception:  # noqa: BLE001 — 배치 파손 스킵
                    continue
        except Exception:  # noqa: BLE001, S110 — 조회 실패 시 없음
            pass
        return None

    def _pick_anchor_id(self, line: int = 4) -> str | None:
        """포맷 표 앵커 — pick 대상 카드 줄 ID. 없으면 None (끝 append)."""
        try:
            targets = getattr(self, "_pick_targets", None) or []
            first = getattr(targets[0], "url", targets[0]) if targets else ""
            t = self._task_matching_url(str(first or "")) if first else None
            if t is None:
                return None
            from minint.ui.task_card_console import card_line_id

            return card_line_id(t.task_id, line)
        except Exception:  # noqa: BLE001 — 앵커 실패 시 끝 append
            return None

    def _entry_target_batch(self):
        """ENTRY 소유 배치 — [lst] 연결 우선, base URL 매칭 폴백."""
        try:
            tm = getattr(self, "task_manager", None)
            if tm is None:
                return None
            try:
                link = getattr(self, "_entry_batch_id", None)
                if link is not None:
                    target = tm.get_batch(link)
                    if target is not None:
                        return target
            except Exception:  # noqa: BLE001, S110 — 연결 조회 실패 무시
                pass
            curl = getattr(self, "base_anim_url", "") or ""
            if not curl:
                return None
            for b in list(tm._batches.values()):
                src = getattr(b, "source_url", "") or ""
                if src and (src == curl or (src in curl or curl in src)):
                    return b
        except Exception:  # noqa: BLE001, S110 — 해소 실패 시 없음
            pass
        return None

    def _entry_anchor_ids(self) -> tuple[str | None, str | None]:
        """ENTRY 앵커 (삽입 L4, 노출 L1) — 배치 우선, 태스크 폴백."""
        try:
            from minint.ui.task_card_console import batch_line_id

            target = self._entry_target_batch()
            if target is not None:
                return (
                    batch_line_id(target.batch_id, 4),
                    batch_line_id(target.batch_id, 1),
                )
        except Exception:  # noqa: BLE001, S110 — 배치 해소 실패 시 태스크 폴백
            pass
        anchor = self._pick_anchor_id(4)
        if anchor is None:
            return None, None
        return anchor, self._pick_anchor_id(1)

    def _show_pick_menu(self, data):
        # [① 포맷 상태줄 정리] deep 진입의 'analyzing formats...'가 표 위에
        # 고아로 남았다 — 표가 그 자리를 잇는다. 표를 그리기 전에 치운다
        # (후에는 표 줄 때문에 last-상태 판정이 no-op이 된다).
        # enrich (n/N) 슬롯도 함께 치운다 (S5 — pick 분석 enrich분).
        try:
            clear = getattr(getattr(self, "console", None), "clear_status_line", None)
            if callable(clear):
                clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        try:
            _clear = getattr(self, "_clear_analysis_progress_slot", None)
            if callable(_clear):
                _clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        v_list = data.get("v_list", [])
        a_list = data.get("a_list", [])
        platform_tag = self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT"
        if not v_list and not a_list:
            raw_log.raw(
                "anal",
                LogEvent(
                    stage="ANAL",
                    status="FAIL",
                    scope=platform_tag,
                    msg="no formats for pick",
                    is_error=True,
                    # 위에 상태줄이 있었으므로 후속줄로 (헤더 공백 continuation).
                    is_continuation=True,
                ),
                to_tui=True,
            )
            self.update_ui_state()
            return

        from minint.ui.components.format_picker_overlay import FormatPickerController

        # [합성 결합표] 일반 모드면 파생 오디오는 표시에서 뺀다 —
        # V+A 한 파일이라 결합표가 진실이자 폭 예산이다. 오디오 모드는
        # 컨트롤러가 AUDIO 단일열로 그린다 (A-2).
        # [A-2] 오디오 전용 선택기 — AUDIO열만. 유튜브 라이브는 레코더가
        # 오디오 전용을 못 받으므로 표를 내지 않는다 (A-3 범위 밖).
        audio_only = bool(self.cfg.get("audio_only", False))
        if not audio_only:
            from minint.core.media import split_display_lists

            v_list, a_list = split_display_lists(v_list, a_list, False)
        if audio_only and platform_tag == "YOUTUBE":
            # [A-3] 판정 기준은 표의 대상 URL — 전역 분석 URL이 아닐 수 있다
            # (카드 목록 우선 오픈 시 다른 세대 URL이다).
            _kind_targets = getattr(self, "_pick_targets", None) or []
            _kind_first = getattr(_kind_targets[0], "url", _kind_targets[0]) if _kind_targets else ""
            kind = _media_kind_for_display(
                str(_kind_first or "") or self.base_anim_url or "",
                data.get("info") or {}, data)
            if kind == "live":
                raw_log.raw(
                    "anal",
                    LogEvent(
                        stage="ANAL",
                        status="SKIP",
                        scope=platform_tag,
                        msg="audio-only pick unavailable for live",
                        # 위에 상태줄이 있었으므로 후속줄로 (헤더 공백 continuation).
                        is_continuation=True,
                    ),
                    to_tui=True,
                )
                self.update_ui_state()
                return

        self.ctrl._set_picking(True)
        self.update_ui_state()

        # 포맷 선택 컨트롤러 생성 및 콘솔에 렌더링
        ctrl = FormatPickerController(v_list, a_list, audio_only=audio_only)
        ctrl.set_console(self.console)
        # [카드 앵커] 카드 [fmt]면 해당 카드 4행 아래에 표를 끼운다.
        # 없으면(전역 Format 버튼) 끝 append — 기존 동작 유지.
        try:
            ctrl._anchor_component_id = self._pick_anchor_id()
        except Exception:  # noqa: BLE001, S110 — 앵커 실패 시 끝 append
            pass
        # [카드 상단 고정] 오픈 시 카드 L1을 뷰포트 맨 위에 둔다 (목록이 아닌 카드부터).
        try:
            ctrl._reveal_component_id = self._pick_anchor_id(1)
        except Exception:  # noqa: BLE001, S110 — 노출 실패 시 표 상단 폴백
            pass
        ctrl.format_confirmed.connect(self._on_format_confirmed)
        ctrl.format_cancelled.connect(self._on_format_cancelled)
        self._format_picker_controller = ctrl
        # [세대 각인] 이 표가 어느 분석 세대 것인지 기록 — 카드·선택 혼합 방지.
        try:
            ctrl._data_seq = getattr(self, "_extracted_seq", 0)
        except Exception:  # noqa: BLE001, S110 — 각인 실패 무시
            pass
        self._install_pick_devices(ctrl)
        # [sav 표시] 단일 카드 [fmt]면 5슬롯을 [sav]로 — 닫힐 때 복원한다.
        try:
            _anchor = getattr(ctrl, "_anchor_component_id", None)
            if (_anchor and str(_anchor).startswith("card_")
                    and not str(_anchor).startswith("card_batch_")):
                _tid = str(_anchor)[len("card_"):].split("#l", 1)[0] or None
                if _tid and hasattr(self, "task_manager"):
                    from minint.ui.task_card_console import refresh_task_card

                    _t = self.task_manager.get_task(_tid)
                    if _t is not None:
                        refresh_task_card(self.console, _t, pick_open=True)
        except Exception:  # noqa: BLE001, S110 — 표시 실패 무시
            pass
        # [픽셀선] 수평선 기하를 오버레이에 건넨다 (스냅샷, 참조 없음).
        # 렌더 뒤에 읽어야 row_ids가 있다. 없으면(미렌더) 선 없음.
        # 닫을 때 치운다.
        try:
            _te = getattr(getattr(self, "console", None), "te", None)
            _grid = getattr(_te, "_grid_overlay", None) if _te is not None else None
            if _grid is not None and hasattr(_grid, "picker_geometry"):
                _grid.picker_geometry = ctrl.picker_rule_geometry()
        except Exception:  # noqa: BLE001, S110 — 기하 전달 실패 무시
            pass

    def _install_pick_devices(self, ctrl) -> None:
        """pick 입력 장치 설치 — 키 가로채기 + 클릭 + URL 잠금 + 포커스.

        포맷 표·ENTRY 표 공용. 키 라우팅만 컨트롤러 종류로 갈린다
        (ENTRY면 _on_entry_key). 해제는 _clear_pick_key_handler.
        """
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        if getattr(self, "action_bar", None) is not None:
            if isinstance(ctrl, EntryPickerController):
                self.action_bar.pick_key_handler = self._on_entry_key
            else:
                self.action_bar.pick_key_handler = self._on_pick_key
        # [전역 필터] 포커스가 버튼·콘솔 등에 있어도 키가 닿게 앱 단위로 설치.
        # 해제는 _clear_pick_key_handler. 중복 설치 방지 플래그.
        try:
            if not getattr(self, "_pick_filter_installed", False):
                QApplication.instance().installEventFilter(self)
                self._pick_filter_installed = True
        except Exception:  # noqa: BLE001, S110 — 설치 실패 시 기존 경로로
            pass
        # [pick 포커스 탈취] Tab을 누르기 전에는 url_input이 키를 삼킨다.
        # 표가 뜨면 URL을 잠그고(편집 불가) 포커스를 본체로 가져온다.
        # 해제(확정/취소/타임아웃)는 _clear_pick_key_handler가 담당한다.
        try:
            self.action_bar.url_input.setReadOnly(True)
            from PySide6.QtCore import Qt as _Qt

            self.setFocusPolicy(_Qt.FocusPolicy.StrongFocus)
            self.setFocus()
        except Exception:  # noqa: BLE001, S110 — 포커스 실패가 표를 막지 않음
            pass
        te = getattr(getattr(self, "console", None), "te", None)
        if te is not None:
            te.pick_click_handler = self._on_pick_click
            try:
                te.pick_entry_mode = isinstance(ctrl, EntryPickerController)
            except Exception:  # noqa: BLE001, S110 — 호버 모드 실패 무시
                pass

        # 초기 렌더링
        ctrl.render_to_console()

    def _show_entry_menu(self, data) -> None:
        """ENTRY 선택 목록 오픈 — 플리·채널·txt 항목 체크리스트."""
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        platform_tag = self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT"
        raw_entries = data.get("entries") or []
        tab_url = getattr(self, "base_anim_url", "") or ""
        # [P10] 플리 행 시간 — 전개 멤버 합. 가져온 데이터 버리면 낭비.
        # 전달 payload 우선, 없으면 저장 분석분 (배치 표는 url 매칭이라 stale 무해).
        expanded = (data.get("expanded")
                    or ((getattr(self, "extracted_data", None) or {})
                        .get("expanded")) or {})
        built = []
        for e in raw_entries:
            if not (e.get("url") or "").strip():
                continue
            kind = _entry_display_kind(e, tab_url)
            dur = e.get("duration")
            cnt = None
            if kind == "Playlist":
                mem = expanded.get(e.get("url") or "") or []
                if not isinstance(dur, (int, float)):
                    ds = [v.get("duration") for v in mem
                          if isinstance(v.get("duration"), (int, float))]
                    dur = int(sum(ds)) if ds else None
                cnt = len(mem) or None
            built.append({"title": _entry_title(e),
                          "kind": kind,
                          "duration": dur, "url": e.get("url"),
                          "count": cnt,
                          "badges": _entry_gate_badges(e),
                          "disabled": _entry_is_disabled(e)})
        entries = built
        if not entries:
            raw_log.raw(
                "anal",
                log_emitter.emit_error_standard(
                    "ANAL", platform_tag, "no entries for pick", ""),
                to_tui=True,
            )
            self.update_ui_state()
            return

        self.ctrl._set_picking(True)
        self.update_ui_state()

        # [확정분 반영] 소유 배치가 확정 선택을 들고 있으면 그대로 체크 —
        # 빈손이면 전체선택 (기존 동작). 표가 쓴 expanded도 확정과 공유해
        # 확정 시점 extracted_data 오염에 흔들리지 않는다.
        _checked = None
        try:
            _tb = self._entry_target_batch()
            _selset = {str(u or "") for u in (getattr(_tb, "selected", None) or []) if u}
            if _tb is not None and _selset:
                _idx = []
                for _i, _e in enumerate(entries):
                    _u = str(_e.get("url") or "")
                    if str(_e.get("kind") or "") == "Playlist":
                        _mem = [str(_v.get("url") or "")
                                for _v in (expanded.get(_u) or [])
                                if (_v.get("url") or "")]
                        if _mem and all(_m in _selset for _m in _mem):
                            _idx.append(_i)
                    elif _u and _u in _selset:
                        _idx.append(_i)
                _checked = _idx
        except Exception:  # noqa: BLE001 — 매핑 실패 시 전체선택
            _checked = None
        ctrl = EntryPickerController(entries, checked=_checked)
        try:
            ctrl._expanded = dict(expanded)
        except Exception:  # noqa: BLE001, S110 — 보관 실패 무시
            pass
        ctrl.set_console(self.console)
        ctrl.entry_confirmed.connect(self._on_entry_confirmed)
        ctrl.entry_cancelled.connect(self._on_entry_cancelled)
        self._format_picker_controller = ctrl
        # [카드 앵커] 배치 [lst]이면 해당 카드 4행 아래에 표를 끼운다 —
        # 카드 상단 고정 노출과 짝. 앵커 없으면 끝 append + 표 상단 폴백.
        try:
            _anchor, _reveal = self._entry_anchor_ids()
            ctrl._anchor_component_id = _anchor
            ctrl._reveal_component_id = _reveal
        except Exception:  # noqa: BLE001, S110 — 앵커 실패 시 끝 append
            pass
        try:
            ctrl._data_seq = getattr(self, "_extracted_seq", 0)
        except Exception:  # noqa: BLE001, S110 — 각인 실패 무시
            pass
        self._install_pick_devices(ctrl)
        ctrl.render_to_console()
        # [픽셀선] ENTRY 구분선 실선 기하 전달 (렌더 뒤 — row_ids 기록 후).
        # 스냅샷이라 참조 없음. 닫을 때 치운다.
        try:
            _te = getattr(getattr(self, "console", None), "te", None)
            _grid = getattr(_te, "_grid_overlay", None) if _te is not None else None
            if _grid is not None and hasattr(_grid, "picker_geometry"):
                _grid.picker_geometry = ctrl.picker_rule_geometry()
        except Exception:  # noqa: BLE001, S110 — 기하 전달 실패 무시
            pass
        # [sav 표시] 소유 배치 카드 6슬롯을 [sav]로 — 닫힐 때 복원한다.
        try:
            _tb = self._entry_target_batch()
            if _tb is not None and hasattr(self, "task_manager"):
                from minint.ui.task_card_console import refresh_batch_card

                refresh_batch_card(
                    self.console, _tb,
                    self.task_manager.batch_members(_tb.batch_id),
                    pick_open=True,
                )
        except Exception:  # noqa: BLE001, S110 — 표시 실패 무시
            pass

    def _on_entry_key(self, key, modifiers) -> None:
        """ENTRY 표 키 라우팅 — Space=전체토글, Enter=확정(다운로드 아님)."""
        from PySide6.QtCore import Qt

        ctrl = getattr(self, "_format_picker_controller", None)
        if ctrl is None:
            return
        if key == Qt.Key.Key_Up:
            ctrl.on_up()
        elif key == Qt.Key.Key_Down:
            ctrl.on_down()
        elif key == Qt.Key.Key_Right:
            ctrl.on_right()
        elif key == Qt.Key.Key_Left:
            ctrl.on_left()
        elif key == Qt.Key.Key_Space:
            ctrl.toggle_all()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            ctrl.on_enter()
            return
        # [선택-카운트 실시간 연동] 체크 변경을 목록 카드 L2에 반영 (fmt와 동일).
        self._refresh_entry_spec()

    def _refresh_entry_spec(self) -> None:
        """ENTRY 체크를 소유 배치 selected에 반영하고 카드 L2를 다시 그린다.

        표 체크 → 평탄 URL → 배치 selected → `▪ N · M selected · 시간`.
        확정(enqueue·닫기)은 [sav]/Enter 때만 — 여기는 미리보기 갱신뿐이다.
        """
        try:
            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
            )

            ctrl = getattr(self, "_format_picker_controller", None)
            if not isinstance(ctrl, EntryPickerController):
                return
            entries = list(getattr(ctrl, "entries", None) or [])
            try:
                checked = set(getattr(ctrl, "checked", None) or set())
            except Exception:  # noqa: BLE001 — 집합화 실패 시 빈손
                checked = set()
            sel = [entries[i] for i in sorted(checked)
                   if 0 <= i < len(entries)]
            urls = [str(e.get("url") or "").strip() for e in sel
                    if str(e.get("url") or "").strip()]
            if not urls:
                return
            _exp = (dict(getattr(ctrl, "_expanded", None) or {})
                    or ((getattr(self, "extracted_data", None) or {})
                        .get("expanded")) or {})
            durls: list = []
            for e in sel:
                u = str(e.get("url") or "").strip()
                if not u:
                    continue
                if str(e.get("kind") or "") == "Playlist":
                    mem = [str(v.get("url") or "").strip()
                           for v in _exp.get(u) or []
                           if str(v.get("url") or "").strip()]
                    durls.extend(mem or [u])
                else:
                    durls.append(u)
            if not durls:
                return
            tm = getattr(self, "task_manager", None)
            if tm is None:
                return
            _target = None
            try:
                _link = getattr(self, "_entry_batch_id", None)
                if _link is not None:
                    _target = tm.get_batch(_link)
            except Exception:  # noqa: BLE001 — 연결 조회 실패 무시
                _target = None
            if _target is None:
                _curl = getattr(self, "base_anim_url", "") or ""
                for _b in list(tm._batches.values()):
                    _src = getattr(_b, "source_url", "") or ""
                    if _src and _curl and (
                        _src == _curl or _src in _curl or _curl in _src
                    ):
                        _target = _b
                        break
            if _target is None:
                return
            _target.selected = list(durls)
            from minint.ui.task_card_console import refresh_batch_card

            refresh_batch_card(
                self.console, _target,
                tm.batch_members(_target.batch_id),
                pick_open=self._batch_pick_open(_target.batch_id),
            )
        except Exception:  # noqa: BLE001, S110 — 미리보기 실패가 선택을 막지 않음
            pass

    def _on_entry_confirmed(self, entries: list) -> None:
        """ENTRY 확정 — 저장만, 다운로드는 Start가 (U21과 동일)."""
        ctrl = getattr(self, "_format_picker_controller", None)
        self._close_pick()
        urls = [e.get("url") for e in (entries or []) if e.get("url")]
        if not urls:
            self.update_ui_state()
            return
        # [T1] 다운로드는 비디오 단위 — 플리는 확정 시점 전개분으로 펼친다.
        # 분석 세대가 확정분을 보증하므로 Start 때 재전개(43요청)가 불필요하고,
        # 타겟별 바 리셋·n/145 분모·플리별 폴더가 덩달아 맞는다. 전개 실패분은
        # 플리 URL로 폴백 (noplaylist 단일 수신, 구 동작).
        # [표 출처 우선] 표를 만들 때 쓴 전개표가 진실 — 확정 사이
        # extracted_data가 바뀌어도(재분석 등) 선택이 증발하지 않는다.
        _exp = (dict(getattr(ctrl, "_expanded", None) or {})
                or ((getattr(self, "extracted_data", None) or {})
                    .get("expanded")) or {})
        durls = []
        for e in (entries or []):
            u = (e.get("url") or "").strip()
            if not u:
                continue
            if str(e.get("kind") or "") == "Playlist":
                mem = [(v.get("url") or "").strip()
                       for v in _exp.get(u) or [] if (v.get("url") or "").strip()]
                durls.extend(mem or [u])
            else:
                durls.append(u)
        try:
            # source=확정 시점 입력 원문 (pick 중 읽기전용 잠금이라 불변).
            # 플리 분석 흐름과 txt 배치 흐름이 여기서 합류한다.
            try:
                _source = self.action_bar.url_input.text().strip()
            except Exception:  # noqa: BLE001 — 읽기 실패는 분석 URL로 폴백
                _source = getattr(self, "base_anim_url", "")
            self._confirmed_entries = {
                "seq": getattr(self, "_extracted_seq", 0),
                "source": _source,
                "urls": urls,
                "download_urls": durls,
            }
        except Exception:  # noqa: BLE001, S110 — 저장 실패가 확정을 막지 않음
            pass
        # 확정 video 총수 — Start 분모용. 표시줄은 카드 L2가 맡는다
        # (레거시 확정 피드백줄 삭제 — 카드와 중복이라 고아만 낳았다).
        try:
            sel = list(entries or [])
            play_urls = [e.get("url") for e in sel
                         if str(e.get("kind") or "") == "Playlist" and e.get("url")]
            if play_urls:
                direct = sum(1 for e in sel
                             if str(e.get("kind") or "") != "Playlist")
                vids = direct + sum(len(_exp.get(u) or []) for u in play_urls)
                try:
                    self._confirmed_entries["video_total"] = vids
                except Exception:  # noqa: BLE001, S110 — 저장 실패 무시
                    pass
        except Exception:  # noqa: BLE001, S110 — 계산 실패가 확정을 막지 않음
            pass
        # [TaskCard 팬아웃] 확정 URL을 태스크로 등록 — 배치·플리·페이지
        # 선택분이 카드 큐에 안착한다. 제목은 아는 것만 (빈 제목은 URL 폴백).
        # 종류는 탭 확정(shorts)만 단언하고 나머지는 표시 SSOT에 맡긴다.
        # [S3] 목록 카드 selected 반영 — 분자·duration 동적 연동.
        try:
            if durls and hasattr(self, "enqueue_urls_to_task_manager"):
                _titles = {}
                _kinds = {}
                for e in (entries or []):
                    _u = (e.get("url") or "").strip()
                    _t = (e.get("title") or "").strip()
                    if _u and _t:
                        _titles[_u] = _t
                    if _u and str(e.get("kind") or "") == "shorts":
                        _kinds[_u] = "shorts"
                for _t in self.enqueue_urls_to_task_manager(durls):
                    if not _t.title and _t.url in _titles:
                        _t.title = _titles[_t.url]
                    if not _t.kind and _t.url in _kinds:
                        _t.kind = _kinds[_t.url]
        except Exception:  # noqa: BLE001, S110 — 등록 실패가 확정을 막지 않음
            pass
        # [S3] 확정 선택을 목록 배치에 반영 — 분자·duration 동적 연동.
        # ENTRY를 배치 [lst]에서 열었으면 그 배치, 아니면 base 분석 URL의
        # source_url 배치를 찾아 selected(평탄 URL)를 쓴다.
        try:
            if hasattr(self, "task_manager"):
                from minint.ui.task_card_console import refresh_batch_card

                _sel_urls = [str(u or "") for u in (durls or []) if u]
                _target = None
                try:
                    _link = getattr(self, "_entry_batch_id", None)
                    if _link is not None:
                        _target = self.task_manager.get_batch(_link)
                except Exception:  # noqa: BLE001 — 연결 조회 실패 무시
                    _target = None
                if _target is None:
                    _curl = getattr(self, "base_anim_url", "") or ""
                    for _b in list(self.task_manager._batches.values()):
                        _src = getattr(_b, "source_url", "") or ""
                        if not _src or not _curl:
                            continue
                        if _src == _curl or (_src in _curl or _curl in _src):
                            _target = _b
                            break
                if _target is not None:
                    try:
                        _target.selected = list(_sel_urls)
                    except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                        pass
                    try:
                        refresh_batch_card(
                            self.console, _target,
                            self.task_manager.batch_members(_target.batch_id),
                            pick_open=self._batch_pick_open(_target.batch_id),
                        )
                    except Exception:  # noqa: BLE001, S110 — 갱신 실패 무시
                        pass
        except Exception:  # noqa: BLE001, S110 — 반영 실패가 확정을 막지 않음
            pass
        self.update_ui_state()

    def _on_entry_cancelled(self) -> None:
        """ENTRY 망각 — 확정분 파기, 다음 오픈은 전체선택."""
        try:
            self._confirmed_entries = None
        except Exception:  # noqa: BLE001, S110 — 무시
            pass
        try:
            self._entry_batch_id = None
        except Exception:  # noqa: BLE001, S110 — 무시
            pass
        self._close_pick()
        self.update_ui_state()

    def _on_pick_click(self, pos) -> bool:
        """pick 표 클릭 — 행+좌우를 선택에 반영한다."""
        ctrl = getattr(self, "_format_picker_controller", None)
        te = getattr(getattr(self, "console", None), "te", None)
        if ctrl is None or te is None:
            return False
        try:
            cursor = te.cursorForPosition(pos)
            block = cursor.block()
            if not block.isValid():
                return False
            ri = getattr(block.userData(), "row_index", None)
            if ri is None:
                return False
            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
            )

            if isinstance(ctrl, EntryPickerController):
                # ENTRY: 체크박스 범위([•] 3칸, 블록 2~4)만 토글.
                # 줄 통째 히트박스면 제목 클릭 실수로 선택이 뒤집힌다.
                # 범위 밖 클릭은 포커스만 옮긴다.
                in_box = 2 <= cursor.positionInBlock() < 5
                if ri == "all":
                    try:
                        ctrl.focus_index = -1
                    except Exception:  # noqa: BLE001, S110 — 포커스 실패 무시
                        pass
                    if in_box:
                        ctrl.toggle_all()
                        self._refresh_entry_spec()
                    else:
                        ctrl.sync_selection()
                    return True
                if isinstance(ri, bool) or not isinstance(ri, int):
                    return False
                if 0 <= ri < len(ctrl.entries):
                    ctrl.focus_index = ri
                    if in_box:
                        ctrl.toggle_index(ri)
                        self._refresh_entry_spec()
                    return True
                return False
            from minint.core.media import picker_audio_start, picker_is_combined

            if picker_is_combined(ctrl.video_rows, ctrl.audio_rows):
                # 단일표 — 좌우 구분 없이 행 선택. 오디오열이 없다.
                rows = ctrl.video_rows
                if ri >= len(rows):
                    return False
                ctrl.focus_column = "video"
                ctrl.video_index = ri
                ctrl.sync_selection()
                self._refresh_pick_spec()
                return True
            if getattr(ctrl, "_audio_only", False):
                # [A-2] 단일열이라 좌우 구분 없음 — 행 클릭은 오디오 선택.
                rows = ctrl.audio_rows
                if ri >= len(rows):
                    return False
                ctrl.audio_index = ri
                ctrl.sync_selection()
                self._refresh_pick_spec()
                return True
            audio_start = picker_audio_start(ctrl.video_rows, ctrl.audio_rows)
            cursor = te.cursorForPosition(pos)
            if cursor.positionInBlock() >= audio_start:
                rows = ctrl.audio_rows
                if ri >= len(rows):
                    return False
                ctrl.focus_column = "audio"
                ctrl.audio_index = ri
            else:
                rows = ctrl.video_rows
                if ri >= len(rows):
                    return False
                ctrl.focus_column = "video"
                ctrl.video_index = ri
            ctrl.sync_selection()
            self._refresh_pick_spec()
            return True
        except Exception:  # noqa: BLE001 — 클릭 실패는 기본 동작으로
            return False

    def _on_pick_key(self, key, modifiers) -> None:
        """pick 표 표시 중 url_input 키 가로채기 — 컨트롤러로 라우팅."""
        from PySide6.QtCore import Qt

        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        ctrl = getattr(self, "_format_picker_controller", None)
        if ctrl is None:
            return
        if isinstance(ctrl, EntryPickerController):
            # ENTRY는 _on_entry_key가 담당 — 여기로 오면 무시 (카드 갱신도 없음).
            return
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        if key == Qt.Key.Key_Tab:
            ctrl.on_backtab() if shift else ctrl.on_tab()
        elif key == Qt.Key.Key_Left:
            ctrl.on_left()
        elif key == Qt.Key.Key_Right:
            ctrl.on_right()
        elif key == Qt.Key.Key_Up:
            ctrl.on_up()
        elif key == Qt.Key.Key_Down:
            ctrl.on_down()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            ctrl.on_enter()
            return
        # [선택-메타 실시간 연동] 이동마다 분석 카드 2행을 현재 선택으로 갱신.
        self._refresh_pick_spec()

    def _note_spec_owner_for_url(self, url: str | None) -> None:
        """확정줄 소유 태스크 기록 — [x] 때 함께 치운다 (고아 방지)."""
        try:
            if not url or not hasattr(self, "_task_matching_url"):
                return
            t = self._task_matching_url(str(url))
            if t is None:
                return
            self._spec_owner = (
                self._spec_component_id(), "task", t.task_id)
        except Exception:  # noqa: BLE001, S110 — 추적 실패 무시
            pass

    def _remove_owned_spec_line(self, kind: str, ref: str | None) -> None:
        """소유 확정줄 제거 — 현 세대 것이고 주인이 맞을 때만."""
        try:
            owner = getattr(self, "_spec_owner", None)
            if not owner or len(owner) != 3:
                return
            spec_id, okind, oref = owner
            if okind != kind or oref != ref:
                return
            if spec_id != self._spec_component_id():
                return
            remove = getattr(getattr(self, "console", None),
                             "remove_component", None)
            if callable(remove):
                remove(spec_id)
            self._spec_owner = None
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass

    def _refresh_pick_spec(self) -> None:
        """pick 표 선택을 분석 카드 2행+태스크 카드에 실시간 반영한다 (동일 세대만)."""
        ctrl = getattr(self, "_format_picker_controller", None)
        if ctrl is None:
            return
        if getattr(ctrl, "_data_seq", None) != getattr(self, "_extracted_seq", None):
            return
        try:
            platform_tag = self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT"
            v_id = getattr(ctrl, "selected_video_id", "")
            a_id = getattr(ctrl, "selected_audio_id", "")
            self._replace_analysis_stream_spec(v_id, a_id, platform_tag)
            sync = getattr(self, "_sync_pick_ids_to_tasks", None)
            if callable(sync):
                sync(v_id, a_id)
            try:
                _note = getattr(self, "_note_spec_owner_for_url", None)
                if callable(_note):
                    _note(self._pick_first_url())
            except Exception:  # noqa: BLE001, S110 — 추적 실패 무시
                pass
        except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패가 선택을 막지 않음
            pass

    def _pick_first_url(self) -> str:
        """픽 대상 선두 URL — _pick_targets 우선, 없으면 현 분석/입력 URL."""
        targets = getattr(self, "_pick_targets", None) or []
        if targets:
            first = getattr(targets[0], "url", targets[0])
            if first:
                return str(first)
        base = getattr(self, "base_anim_url", "") or ""
        if base:
            return str(base)
        try:
            url = self.action_bar.url_input.text().strip()
        except Exception:  # noqa: BLE001 — 입력창 접근 실패 시 빈값
            url = ""
        return str(url or "")

    def _sync_pick_ids_to_tasks(self, v_id: str, a_id: str, first_url: str = "") -> None:
        """픽 ID를 매칭 태스크·배치에 기록하고 카드를 갱신한다 (확정/실시간 공용)."""
        if not first_url:
            pick_first = getattr(self, "_pick_first_url", None)
            if callable(pick_first):
                first_url = pick_first()
            else:  # 최소 계약 테스트용 SimpleNamespace 호환 — 타깃 직접 해석
                targets = getattr(self, "_pick_targets", None) or []
                if targets:
                    first_url = str(getattr(targets[0], "url", targets[0]) or "")
        if not first_url or not hasattr(self, "task_manager"):
            return
        try:
            from minint.ui.task_card_text import _resolve_pick_ids
        except Exception:  # noqa: BLE001 — 임포트 실패 시 원값
            _resolve_pick_ids = None
        for t in self.task_manager.list_tasks():
            if not t.url:
                continue
            if t.url == first_url or (
                t.url in first_url or first_url in t.url
            ):
                if _resolve_pick_ids is not None:
                    try:
                        _rv, _ra = _resolve_pick_ids(
                            t.v_list, t.a_list, v_id, a_id
                        )
                    except Exception:  # noqa: BLE001 — 분해 실패 시 원값
                        _rv, _ra = v_id, a_id
                else:
                    _rv, _ra = v_id, a_id
                t.selected_v_id = _rv
                t.selected_a_id = _ra
                try:
                    from minint.ui.task_card_console import refresh_task_card

                    refresh_task_card(self.console, t,
                                        pick_open=self._task_pick_open(t.task_id))
                except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                    pass
        try:
            from minint.ui.task_card_console import refresh_batch_card

            seen: set = set()
            for t in self.task_manager.list_tasks():
                batch = self.task_manager.batch_of_task(t.task_id)
                if batch is None or batch.batch_id in seen:
                    continue
                if not batch.source_url:
                    continue
                if batch.source_url == first_url or (
                    first_url
                    and (
                        batch.source_url in first_url
                        or first_url in batch.source_url
                    )
                ):
                    seen.add(batch.batch_id)
                    members = self.task_manager.batch_members(batch.batch_id)
                    for m in members:
                        if _resolve_pick_ids is not None:
                            try:
                                _mrv, _mra = _resolve_pick_ids(
                                    m.v_list, m.a_list, v_id, a_id
                                )
                            except Exception:  # noqa: BLE001 — 분해 실패 시 원값
                                _mrv, _mra = v_id, a_id
                        else:
                            _mrv, _mra = v_id, a_id
                        m.selected_v_id = _mrv
                        m.selected_a_id = _mra
                    refresh_batch_card(
                        self.console, batch, members,
                        pick_open=self._batch_pick_open(batch.batch_id),
                    )
        except Exception:  # noqa: BLE001, S110 — 배치 갱신 실패 무시
            pass

    def _clear_pick_key_handler(self) -> None:
        """pick 입력 장치 해제 — 키 가로채기 + 클릭 + URL 잠금 해제 + 본체 포커스."""
        if getattr(self, "action_bar", None) is not None:
            self.action_bar.pick_key_handler = None
            try:
                self.action_bar.url_input.setReadOnly(False)
                self.action_bar.url_input.deselect()
            except Exception:  # noqa: BLE001, S110 — 복원 실패 무시
                pass
        try:
            self.setFocus()
        except Exception:  # noqa: BLE001, S110 — 포커스 이동 실패 무시
            pass
        try:
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self)
        except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
            pass
        try:
            self._pick_filter_installed = False
        except Exception:  # noqa: BLE001, S110 — 무시
            pass
        te = getattr(getattr(self, "console", None), "te", None)
        if te is not None:
            try:
                te.pick_click_handler = None
                te.pick_entry_mode = False
            except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                pass

    def _start_ids_for(self, targets):
        """Start 시 포맷 ID — Select 저장 선택이 같은 URL이면 그것을 쓴다.

        [U21] Select는 선택일 뿐 다운로드가 아니다. 확정은 여기서
        읽을 수 있게 보관만 하고, Start를 눌러야 내려받는다.
        URL이 바뀌면 저장은 무시하고 auto (엉뚱한 ID 매칭 금지).
        """
        pick = getattr(self, "_picked_format", None) or {}
        if not pick:
            return ("auto", "auto")
        first = getattr(targets[0], "url", targets[0]) if targets else ""
        if pick.get("url") and first and pick["url"] != first:
            return ("auto", "auto")
        return (pick.get("v") or "auto", pick.get("a") or "auto")

    def _on_format_confirmed(self, v_id: str, a_id: str) -> None:
        targets = getattr(self, "_pick_targets", None)
        if not targets and hasattr(self, "action_bar"):
            url = self.action_bar.url_input.text().strip()
            if url:
                targets = [url]
        # [실측 수정 3] 뒷정리는 단일 종료점 — targets를 먼저 읽는다.
        self._close_pick()

        platform_tag = self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT"
        self._replace_analysis_stream_spec(v_id, a_id, platform_tag)
        raw_log.raw(
            "dl",
            LogEvent(
                stage="DL",
                status="OK",
                scope=platform_tag,
                msg=f"picked {v_id} · {a_id}",
            ),
            to_tui=False,
        )
        # [U21] 확정은 저장만 — 다운로드는 Start가 담당한다.
        first_url = getattr(targets[0], "url", targets[0]) if targets else ""
        if first_url:
            try:
                self._picked_format = {
                    "url": first_url, "v": v_id, "a": a_id}
            except Exception:  # noqa: BLE001, S110 — 저장 실패가 확정을 막지 않음
                pass
        # [TaskCard] 확정 포맷을 매칭 태스크에 기록 — 실시간(_refresh_pick_spec)과
        # 같은 헬퍼로. 렌더러가 선택 포맷에서 해상도·코덱·ID를 도출하므로 L2가 따라간다.
        # 최소 계약 테스트(SimpleNamespace) 호환 — 헬퍼 없으면 저장까지만 수행.
        sync = getattr(self, "_sync_pick_ids_to_tasks", None)
        if callable(sync):
            sync(v_id, a_id, first_url)
        # [고아 추적] 확정줄 소유 태스크 — [x] 때 함께 치운다.
        try:
            _note = getattr(self, "_note_spec_owner_for_url", None)
            if callable(_note):
                _note(first_url)
        except Exception:  # noqa: BLE001, S110 — 추적 실패 무시
            pass
        self.update_ui_state()

    def _on_format_cancelled(self) -> None:
        # [실측 수정 3] 뒷정리는 단일 종료점.
        self._close_pick()
        platform_tag = self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT"
        raw_log.raw(
            "dl",
            LogEvent(
                stage="DL",
                status="ABORT",
                scope=platform_tag,
                msg="format pick canceled",
                is_error=True,
            ),
            to_tui=False,
        )
        self.update_ui_state()

    def refresh_analysis_card(self):
        """설정(audio_only) 토글 시 재렌더 — IDLE+분석済み 한정.

        [v4.0.0 카드 단일화] 구 2줄 분석 카드는 발행하지 않으므로 이 경로는
        조용히 끝난다 (신규 TUI 줄을 만들지 않는다). 토글의 실제 효과는
        이후 분석·다운로드에 반영된다. 호출부(설정 다이얼로그 게이트)가
        IDLE을 보증한다. 여기서도 분석 데이터 유무만 본다 — 상태 판정은
        게이트가 소유한다. 저장된 선택이 현 URL 것이면 그것을, 아니면
        선두 포맷으로 그린다.
        """
        data = getattr(self, "extracted_data", None) or {}
        v_list = data.get("v_list", [])
        a_list = data.get("a_list", [])
        if not (v_list or a_list):
            return
        url = getattr(self, "base_anim_url", "") or ""
        v_id, a_id = self._start_ids_for([url]) if url else ("auto", "auto")
        if (not v_id or v_id == "auto") and v_list:
            v_id = str(v_list[0].get("format_id") or v_list[0].get("id") or "")
        if (not a_id or a_id == "auto") and a_list:
            a_id = str(a_list[0].get("format_id") or a_list[0].get("id") or "")
        if not v_id and not a_id:
            return
        platform_tag = self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT"
        self._replace_analysis_stream_spec(v_id, a_id, platform_tag)

    def _spec_component_id(self) -> str:
        """분석 카드 2행의 component_id — 세대별 분리.

        카드가 분석마다 새 엔트리로 쌓이는데 ID가 고정이라 replace가
        첫 번째(옛 세대) 카드를 덮었다. 세대 접미사로 현 세대만 갱신된다.
        """
        return f"analysis-stream-spec-{getattr(self, '_extracted_seq', 0) or 0}"

    def _replace_analysis_stream_spec(self, v_id: str, a_id: str, platform_tag: str) -> None:
        """구 2줄 분석 카드 2행 제자리 갱신 — 슬롯이 있을 때만 (ENTRY 확정줄 공용).

        [v4.0.0 카드 단일화] 분석 카드 신규 발행은 stop_analysis_anim이
        끊었으므로, 옛 슬롯이 없으면 조용히 끝낸다. 피커 이동·확정의
        시각 반영은 태스크 카드(_sync_pick_ids_to_tasks)가 맡는다.
        ENTRY 확정 요약줄이 같은 슬롯을 재사용하므로 replace 시도는 둔다.
        """
        data = self.extracted_data or {}
        info = data.get("info") or {}
        v_list = [
            item for item in data.get("v_list", [])
            if str(item.get("format_id") or item.get("id")) == v_id
        ]
        a_list = [
            item for item in data.get("a_list", [])
            if str(item.get("format_id") or item.get("id")) == a_id
        ]
        if not v_list and not a_list:
            return
        from minint.core.media import (
            card_field_widths,
            format_analysis_card_spans,
            split_display_lists,
        )

        # [실측 수정 3b] 폭은 전체 목록에서 — 골라진 1건이 아니라 후보 전체다.
        full = data.get("v_list", []) or []
        full_a = data.get("a_list", []) or []
        # [A-1] 수동 선택 확정도 오디오 전용행을 유지한다.
        _audio_mode = bool(self.cfg.get("audio_only", False))
        # [합성 결합표] 일반 모드면 파생 오디오는 표시에서 뺀다.
        v_list, a_list = split_display_lists(v_list, a_list, _audio_mode)
        if not v_list and not a_list:
            return
        summary_spans = format_analysis_card_spans(
            v_list,
            a_list,
            media_kind=_media_kind_for_display(self.base_anim_url or "", info, data),
            availability=str(info.get("availability") or "").strip(),
            widths=card_field_widths(full, full_a),
            audio_only=_audio_mode,
        )
        summary = "".join(text for text, _role in summary_spans)
        replace_component = getattr(self.console, "replace_component", None)
        if callable(replace_component):
            # [컬럼 침범 방지] replace는 문자열을 그대로 덮으므로, continuation
            # 공백 헤더를 여기서 입혀 넘긴다. 생 summary를 넘기면 0열 침범.
            display = log_emitter.format_log_line_for_event(
                LogEvent(
                    stage="ANAL", status="OK", scope=platform_tag,
                    is_continuation=True, msg=summary,
                )
            )
            # [B5] spans 정합 — display는 헤더+msg이므로 헤더부를 value
            # 토큰으로 앞에 붙인다. 접미사 불일치(절단 등)면 spans를 버리고
            # 중립 렌더로 폴백한다 (어긋난 색보다 무색이 낫다).
            if summary and display.endswith(summary):
                full_spans = (
                    [(display[:len(display) - len(summary)], "value")]
                    + summary_spans
                )
            else:
                full_spans = None
            # 슬롯이 없으면(카드 단일화 이후 정상) 조용히 끝낸다 —
            # 여기서 append로 새로 만들면 구 카드가 되살아난다.
            replace_component(self._spec_component_id(), display, spans=full_spans)

    def _submit_pick(self):
        ctrl = getattr(self, "_format_picker_controller", None)
        if ctrl is not None:
            ctrl.on_enter()
            return
        self.ctrl._set_picking(False)

    def _cancel_pick(self):
        ctrl = getattr(self, "_format_picker_controller", None)
        if ctrl is not None:
            ctrl.on_escape()
            return
        self._on_format_cancelled()


    def _close_dl_batch(self):
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        coord._close_dl_batch()

    def add_concise_task_separator(self):
        """새 작업 큐가 시작될 때 개행 1줄을 삽입한다 (구 명칭 유지).

        [v3.13.0 BUG-25 · 단일 신호 계약] 호출자는 **`run_analysis()` 한 곳뿐**이다.
        [용어] 실제 메커니즘은 `QTextCursor.insertBlock()` 1회 = 개행 한 줄이다.
        이전 "빈 줄(여백)" 표현은 상시 tail padding(TAIL_PADDING_BLOCKS = 2)과
        혼동되므로 v3.12.7에서 "개행"으로 정정했다.

        [폐기된 호출 계약 — v3.12.7]
        다음도 1회 호출 대상이라고 적혀 있었으나 **전부 폐기**했다:
          - 다운로드 배치 종료 (on_download_finished)
          - 분석 오류로 종료 (on_analyze_error)
          - 분석 성공으로 종료 (on_analyze_success)
        [이유] 종료 지점에서 넣으면 '아직 살아있는 analyzing을 덮어쓰지 않도록'
        판정이 필요했다. separator는 **동기**인데 결과 3줄은 raw_log → 데몬
        디스패처 → QueuedConnection으로 **비동기** 도착한다. 게다가 그 판정이
        **ANAL 결과 줄 수**에 의존했다 — 실측(2026-09-28):
            [nbuna Playlists (9)]     ← 개행 없음
            [nbuna Releases (43)]       ← 재생목록은 2줄이라 막혔다
            [M과함께] + AVAIL [shorts]  ← 3줄이라 우연히 통과했다
        개행을 **분석 기동**으로 옮기면 판정 자체가 사라진다.
        [사용자 확정] "중요한 건 사용자 url 입력이 아니라, url 분석의 실제 가동을
        플래그화하는 거임. 개행 여부 판단은 로그가 몇 줄이냐? 뭐로 시작하냐?
        가 아니라 로직에서 내보내는 신호 그 자체로 가는 게 맞음."

        [멱등성] 직전 버퍼 항목이 이미 구분자면 중복 추가하지 않는다.
                이 판정은 로그 내용이 아니라 **버퍼 구조**에서 나온다.
        """
        if hasattr(self, "console") and hasattr(self.console, "add_task_separator"):
            self.console.add_task_separator()

    def on_download_finished(self, success_count, fail_count):
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        coord.on_download_finished(success_count, fail_count)

    # [v4.0.0 Phase 3 / Task 3.1-3.2] EventBus 핸들러 — DownloadFinished 이벤트로
    # UI 상태를 스스로 갱신한다. 기존 on_download_finished는 Qt Signal 직결용으로
    # 남아 있으며, 버스 경로와 병렬 유지 — Phase 3 완료 후 Qt Signal 제거 시 함께 정리.
    def _on_bus_startup_unlocked(self, event) -> None:
        from minint.core.event_bus import StartupUnlocked
        assert isinstance(event, StartupUnlocked)
        self._on_startup_unlocked()

    def _on_bus_stale_found(self, event) -> None:
        from minint.core.event_bus import StaleFound
        assert isinstance(event, StaleFound)
        self._on_stale_found(event.stale)

    def _on_bus_download_finished(self, event) -> None:
        coord = getattr(self, "download_coord", None)
        if coord is None:
            coord = DownloadCoordinator(self)
        coord._on_bus_download_finished(event)

    def _on_retry_tick(self) -> None:
        """재시도 카운트다운 1초 틱 — 코디네이터에 위임 (win 소유 타이머)."""
        try:
            coord = getattr(self, "download_coord", None)
            if coord is None:
                coord = DownloadCoordinator(self)
            coord._retry_tick()
        except Exception:  # noqa: BLE001, S110 — 틱 실패 무시
            pass

    def _on_bus_analyze_result(self, event) -> None:
        from minint.core.event_bus import AnalyzeResult
        if isinstance(event, AnalyzeResult):
            self.on_analyze_success(event.payload)

    def _on_bus_analyze_error(self, event) -> None:
        from minint.core.event_bus import AnalyzeError
        if isinstance(event, AnalyzeError):
            self.on_analyze_error(event.error)

    def _on_bus_analyze_activity(self, event) -> None:
        from minint.core.event_bus import AnalyzeActivity
        if (
            isinstance(event, AnalyzeActivity)
            and hasattr(self, "_analysis_watchdog")
            and hasattr(self._analysis_watchdog, "heartbeat")
        ):
            self._analysis_watchdog.heartbeat()


def _excepthook_with_bus(t, v, tb):
    """미처리 예외 훅 — 파일 기록 + 버스 병행 (A4).

    [왜 bus인가] 종전 lambda는 파일에만 남겨 F12에 크래시 원인이 안 떴다
    (V2 "가장 아픈 우회"). 버스에 is_error로 실으면 F12에 traceback이 남는다.

    [안전성 — excepthook 내 호출이므로]
    1. 각 단계 try/except 격리 — 훅 내 예외가 재귀 호출을 만들지 않는다.
    2. Qt/GUI에 손대지 않는다 — 훅 시점 GUI 상태는 불명이다.
    3. 마지막에 `sys.__excepthook__`으로 콘솔 기본 출력 유지.
    """
    try:
        log_history.exception("미처리 예외", t, v, tb)
    except Exception:  # noqa: BLE001, S110 — 파일 기록 실패가 버스 병행을 막지 않음
        pass
    try:
        import traceback as _tb

        detail = "".join(_tb.format_exception(t, v, tb)).strip()
        cause = f"unhandled {type(v).__name__}" if v is not None else "unhandled error"
        # [단일 발행] TUI 1줄 + F12 원문을 같은 발행에 — msg/spans는 TUI,
        # detail(traceback 전량)은 F12/파일로 자동 투영된다(§5.2-3).
        evt = log_emitter.emit_error_standard("SYS", "MAIN", cause, "check logs (F12)")
        if detail:
            evt.detail = detail
        raw_log.raw("sys", evt, to_tui=True)
    except Exception:  # noqa: BLE001, S110 — 버스 장애가 훅을 깨뜨리지 않음
        pass
    try:
        sys.__excepthook__(t, v, tb)
    except Exception:  # noqa: BLE001, S110 — 최후 출력 실패 무시
        pass


def main() -> int:
    sys.excepthook = _excepthook_with_bus

    from minint.infra.os_platform import set_app_user_model_id

    set_app_user_model_id(config.APP_USER_MODEL_ID)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    if os.path.exists(ICON_PATH):
        app.setWindowIcon(QIcon(ICON_PATH))

    font_path = os.path.join(BASE_DIR, "assets", "CascadiaMono-VariableFont_wght.ttf")
    if os.path.exists(font_path):
        # 전 OS 공통 — Cascadia Mono 통일. macOS도 번들 폰트로 Core Text가 그린다.
        QFontDatabase.addApplicationFont(font_path)

    noto_path = os.path.join(BASE_DIR, "assets", "NotoColorEmoji-Regular.ttf")
    if os.path.exists(noto_path):
        # [Noto Color Emoji 파일럿] 이모지 폴백 — families 말미 theme 상수 참조.
        # 부재면 조용히 스킵하고 시스템 cascade로 (기존 동작 유지).
        QFontDatabase.addApplicationFont(noto_path)

    # Windows: DirectWrite 보정(힌팅 해제+회색조 AA+DemiBold). macOS: Core Text 위임.
    font = theme.get_tui_font(10)
    app.setFont(font)

    win = MainWindow()
    win.center_on_screen()
    win.show()

    # Qt-Pilot 수신 대기 시작 (개발용 — scripts/ 경로 폴백 포함)
    try:
        from app_pilot_hook import QtPilotHook
        win._pilot_hook = QtPilotHook(win)
    except ImportError:
        try:
            import sys as _sys

            _scripts = os.path.join(BASE_DIR, "scripts")
            if os.path.isdir(_scripts) and _scripts not in _sys.path:
                _sys.path.insert(0, _scripts)
            from app_pilot_hook import QtPilotHook as _PilotHook

            win._pilot_hook = _PilotHook(win)
        except ImportError:
            pass

    # [v3.13.0] 킬체인 2/3 — 비정상 종료 경로.
    # [왜 aboutToQuit인가] 창 X(closeEvent)와 프로그램적 종료(app.quit())는
    #   서로 다른 경로다. quit()은 closeEvent를 거치지 않으므로 여기 없으면
    #   서버가 살아남는다. 기동 시(main.py) 회수와 함께 3중으로 막는다.
    app.aboutToQuit.connect(win._terminate_pot_server)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
