import os
import sys
from collections import deque

from PySide6.QtCore import (
    Qt,
    QTimer,
    qInstallMessageHandler,
)
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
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
from minint.control.controller import MediaController
from minint.control.download_coordinator import DownloadCoordinator
from minint.control.gate_state import AppState, GateState
from minint.control.pot_coordinator import POTCoordinator
from minint.control.startup_coordinator import StartupCoordinator
from minint.control.task_manager import TaskManager
from minint.core.media import (
    playlist_second_line as _playlist_second_line,  # noqa: F401 — 테스트 re-export shim
)
from minint.foundation import config
from minint.foundation.diagnostics import (
    raw_log_handler as raw_log,
)
from minint.foundation.diagnostics.log_event import LogEvent
from minint.infra.os_platform import reveal_in_file_manager as _open_windows_explorer
from minint.infra.watchdog import (
    ANALYSIS_DEADLINE_SEC,
    ANALYSIS_TIMEOUT_SEC,
    FALLBACK_GRACE_SEC,
    GATE_TIMEOUT_SEC,
    LivenessWatchdog,
)
from minint.ui import log_console, theme
from minint.ui.components import ActionBarWidget
from minint.ui.enrich_controller import EnrichController
from minint.ui.log_journal import LogJournal
from minint.ui.mw_cards import MainWindowCardsMixin
from minint.ui.mw_input import MainWindowInputMixin
from minint.ui.mw_keys import MainWindowKeysMixin
from minint.ui.mw_lifecycle import MainWindowLifecycleMixin, _mark_session_begin
from minint.ui.mw_logs import MainWindowLogsMixin, _GuiLogBridge
from minint.ui.mw_pick_delegates import MainWindowPickDelegatesMixin
from minint.ui.pick_controller import PickController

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
# [R-2] _needs_pot → core.task_model 단일 출처 (import 별칭).
# _is_same_batch 사본도 삭제 — 유일 호출부는 download_coordinator다.


APP_NAME = config._APP_NAME
APP_VERSION = config._APP_VERSION
BASE_DIR = config.BASE_DIR
CONFIG_DIR = config.CONFIG_DIR
CONFIG_FILE = config.CONFIG_FILE
ICON_PATH = config.ICON_PATH
DEFAULT_CONFIG = config.default_config()


class MainWindow(
    MainWindowLifecycleMixin,
    MainWindowCardsMixin,
    MainWindowLogsMixin,
    MainWindowKeysMixin,
    MainWindowInputMixin,
    MainWindowPickDelegatesMixin,
    QMainWindow,
):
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
        self.extracted_data = {"info": None, "variants": []}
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
        self._pick_ctrl = PickController(self)
        self._enrich_ctrl = EnrichController(self)
        from minint.ui.concise_render import ConciseRenderService

        self._render_service = ConciseRenderService(self)
        self.task_manager = TaskManager(cfg=self.cfg, parent=self)
        # [G-2a] 분석 귀속 뷰 반응 — 카드 시드·슬롯 정리는 구독으로만 온다.
        try:
            self.task_manager.analysis_adopted.connect(self._on_analysis_adopted_view)
        except Exception:  # noqa: BLE001, S110 — 구 TaskManager 호환
            pass
        # [T-3] TXT enrich 드라이버 등록부 — 배치별 1워커 + 활성 슬롯 집합.
        # 종료(abort 파기·창 닫기)가 아니면 워커가 스스로 finished로 정리한다.
        self._txt_enrichers: dict = {}
        self._txt_enrich_active: set = set()
        # enrich 완료 후 연쇄 콜백 — [R] 재시작 연쇄용 (1회 소비).
        self._txt_after: dict = {}
        # [A-1] enrich 세대 — 재기동 시旧 인도 폐기 (늦은 1회차가 신 결과 덮어씀 방지).
        self._txt_gen: dict = {}
        # [A-2] 중단된 TXT 워커 보관 — 종료 확정 시 bounded wait 회수용.
        self._txt_stopping: list = []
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
        # [X-1] 카드 view 조작 구독 — control은 TaskCardEvent로만 요청한다.
        _bus_mod.on(_bus_mod.TaskCardEvent, self._on_bus_task_card)
        # [v4.0.0 Phase 6 / Task 6.1] 분석 도메인 이벤트 버스 구독
        _bus_mod.on(_bus_mod.AnalyzeResult, self._on_bus_analyze_result)
        _bus_mod.on(_bus_mod.AnalyzeError, self._on_bus_analyze_error)
        _bus_mod.on(_bus_mod.AnalyzeActivity, self._on_bus_analyze_activity)
        _bus_mod.on(_bus_mod.HealStarted, self._on_bus_heal_started)
        _bus_mod.on(_bus_mod.HealFinished, self._on_bus_heal_finished)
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
        # [R-13] 소유자는 GateState 하나다 — 창에 같은 객체를 한 번 더 두지 않는다.
        _gate_wd = LivenessWatchdog(GATE_TIMEOUT_SEC, 0.0)
        # [D2] 절대 상한 — trickle heartbeat가 45초를 영원히 리셋해도 90초에 마감.
        _analysis_wd = LivenessWatchdog(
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

        # [v3.12.6] 기동 헤더 로그: 앱 식별자 및 단일 진실 버전 1줄 TUI 발행.
        # component 고정 — dep-heal HUD가 이 줄 아래에 끼운다.
        _brand_ev = LogEvent(stage="SYS", status="OK", scope="MAIN", msg=f"{APP_NAME} {APP_VERSION}", is_status=False)
        _brand_ev.component_id = "brand-header"
        raw_log.raw(
            "SYS",
            _brand_ev,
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
        self._gate_state = GateState(_gate_wd, _analysis_wd)

        # [Followup-5] DEPS 검사의 실제 FAIL(미설치 등)은 게이트 사유로 승격한다.
        self._deps_failed = []
        self._dependency_orchestrator = \
            self._startup_coord.make_dependency_orchestrator()

        # [v4.0.0 Phase 2] 기동 타이머를 Coordinator 소유로 시작한다.
        # 500ms deps 검사 / 700ms 무결성 / 1초 워치독 폴링이 여기서 예약된다.
        self._startup_coord.begin_startup()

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
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.poll_watchdogs()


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
                f"color: {theme.LOG_COLOR_CARD_SUBTLE}; border: none; background: transparent; padding: 0px 2px; font-weight: bold;"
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

        self.btn_change = _tui_tag("F1 Path", "Download folder (F1)", self.change_folder)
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
        hlay.addWidget(_tui_sep())

        # [U-4d] F키 순서 정렬 — F12가 꼬다리.
        self.btn_settings = _tui_tag("F3 Settings", "Open settings (F3)", self.open_settings)
        self.btn_settings.setObjectName("btn_settings")
        self.btn_full_log = _tui_tag("F12 Log", "Toggle full log window (F12)", self.toggle_verbose_log)
        self.btn_full_log.setObjectName("btn_full_log")
        hlay.addWidget(self.btn_settings)
        hlay.addWidget(_tui_sep())
        hlay.addWidget(self.btn_full_log)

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
        self.action_bar.download_requested.connect(self._on_download_requested)
        self.action_bar.esc_requested.connect(self._esc_action)
        self.action_bar.load_txt_requested.connect(self.pick_txt)
        self.action_bar.txt_requested.connect(self.pick_txt)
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

        # [Y-2c4] 가상화 뷰포트 — 보이는 행만 delegate가 그린다.
        # 구 GridTextEdit/QTextDocument 경로는 삭제 (모델 키 기반).
        self.te_concise = log_console.LogListView()
        self.te_concise.setObjectName("console_log")
        # [B2-배선] 완료줄 클릭 → 해당 파일 노출. media_ref 원자 참조라
        # 동명 오매칭이 없다. pick 표 행은 media_ref가 없어 무반응이다.
        self.te_concise.log_clicked.connect(self._on_log_clicked)
        # [TaskCard] 버튼 클릭 → 태스크 액션 (pick 핸들러와 독립)
        self.te_concise.task_click_handler = self._on_task_card_click
        # [TaskCard] 호버 하이라이트 — 클릭 판정 재사용
        self.te_concise.task_hover_handler = self._on_task_hover
        self.console = log_console.ConciseLogConsole(
            self.te_concise, journal=LogJournal())

        clay.addWidget(self.te_concise, 1)
        main_layout.addWidget(self.console_group, stretch=1)

        self._full_log_buf: deque[str] = deque(maxlen=4096)
        self._full_log_win_n = 0
        self._last_status_line = ""
        # [Per-task Log] 카드별 상세 — 메모리 전용, 카드 수명과 함께 소멸.
        from minint.ui.task_log_store import TaskLogStore

        self.task_logs = TaskLogStore()
        self._task_log_win = None  # (task_id, VerboseLogWindow)

        self._gui_bridge = _GuiLogBridge(self)
        self._gui_bridge.tui_signal.connect(self._render_concise, Qt.ConnectionType.QueuedConnection)
        self._gui_bridge.full_signal.connect(self._mirror_event_full, Qt.ConnectionType.QueuedConnection)
        self._gui_bridge.task_signal.connect(self._on_task_event, Qt.ConnectionType.QueuedConnection)

        raw_log.subscribe_concise(self._gui_bridge.tui_signal.emit)
        raw_log.subscribe_full(self._gui_bridge.full_signal.emit)
        raw_log.subscribe_task(self._gui_bridge.task_signal.emit)
        self.update_ui_state()

    # ── [v4.0.0 TaskManager 백엔드 연동] ────────────────


        # 분석은 POT 서버 준비 전, deps 검사 전에도 즉시 가능해야 함
        # 게이트(_startup_completed, deps_ok)는 다운로드 단계에서만 필요
        # 분석 단계: URL 파싱, 메타데이터 수집은 로컬/네트워크만으로 가능
        #
        # [v3.13.0 BUG-9] 여기서 더 이상 디바운스 타이머를 걸지 않는다.
        # ActionBarWidget 입력 변경은 on_url_changed가 받는다. 분석 기동은
        # Enter 명시 입력(returnPressed→toggle)만 — 타이핑 자동 분석 폐지.
        # 양쪽이 각각 타이머를 걸면 같은 URL이 2경로로 분석된다.
        # 실측: 치지직 종료 라이브가
        #   [ANAL RUN analyzing live] [WARN offline] [FAIL ended]
        #   [ANAL RUN analyzing live] [WARN offline] [FAIL ended]   ← 2회 반복
        # 으로 두 번 돌았다. 한쪽이 실패로 끝나면(analyzing=False) 다른
        # 쪽 타이머가 또 시작해 개행까지 중복 삽입됐다.
        # 입력 초기화만 수행하고 분석 트리거는 ActionBarWidget에 위임한다.

    def _ensure_pot_for_info(self, info):
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.ensure_pot_for_info(info)

    def _preflight_deps_check(self) -> bool:
        """런타임 deps 무결성 사전 체크 — 실패 시 사용자 알림 후 False 반환."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.preflight_deps_check()

    def _show_deps_missing_notice(self, missing) -> None:
        """deps 누락 알림 다이얼로그 — 뷰 소유 (coordinator에서 호출)."""
        from PySide6.QtWidgets import QWidget

        from minint.ui.dialogs import TuiNoticeDialog
        # 부모가 유효한 QWidget인지 확인 (테스트 mock 환경 방지)
        if isinstance(self, QWidget):
            TuiNoticeDialog(
                self,
                title="Minint",
                text=f"missing dependencies:\n{', '.join(missing)}\npress ENTER to retry",
                ok_label="OK",
            ).exec()

    def _platform_of_url(self, url: str | None = None) -> str:
        if url is None:
            url = self.action_bar.url_input.text().strip()
        if not url:
            return ""
        from minint.foundation.site_detector import _dl_platform, _short_platform
        u = url.split()[0].lower() if url else ""
        if "chzzk.naver.com" in u:
            return "CHZZK"
        if "youtube.com" in u or "youtu.be" in u:
            return "YT"
        p = _dl_platform(url)
        return _short_platform(p)

    def _is_url_analyzed(self, url: str | None = None) -> bool:
        """Coordinator 위임 껍데기."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.is_url_analyzed(url)

    def _seed_analysis_status(self, url: str) -> None:
        """Coordinator 위임 껍데기."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.seed_analysis_status(url)

    def run_analysis(self):
        """분석 기동 단일 진입점 — Coordinator 위임 껍데기."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.run_analysis()

    def _clear_analysis_progress_slot(self) -> None:
        """enrich (n/N) 슬롯 제거 — 종료 시 TUI 잔류 금지 (S5)."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.clear_analysis_progress_slot()

    # ── TXT enrich 드라이버 생명주기 (T-3) ──────────────────────────
    def _start_txt_enrich(self, batch_id: str, stale_only: bool=False, _after=None):
        return self._enrich_ctrl._start_txt_enrich(batch_id, stale_only, _after)

    def _on_txt_enrich_finished(self, batch_id, entries, expanded, gen=0):
        return self._enrich_ctrl._on_txt_enrich_finished(batch_id, entries, expanded, gen)

    def _stop_txt_enrich(self, batch_id: str):
        return self._enrich_ctrl._stop_txt_enrich(batch_id)

    def _stop_all_txt_enrich(self):
        return self._enrich_ctrl._stop_all_txt_enrich()

    def _wait_txt_stopping(self, timeout_ms: int=1500):
        return self._enrich_ctrl._wait_txt_stopping(timeout_ms)

    def stop_analysis_anim(self, ok=True):
        """ANAL 마감 조판 — Coordinator 위임 껍데기."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.stop_analysis_anim(ok)

    def _clear_analysis_status_later(self) -> None:
        """Coordinator 위임 껍데기."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.clear_analysis_status_later()

    def _verify_payload_integrity(self):
        return self._startup_coord.verify_payload_integrity(self)

    # ── control→ui 주입점 (X-1 레이어 역전) ──────────────────────────
    # control은 minint.ui를 import하지 않는다. 뷰 조작이 필요하면
    # coordinator가 win(=MainWindow)의 이 헬퍼들을 duck-typing으로 부른다.

    def _show_info_message(self, parent, title, text, is_error=False) -> None:
        """규격 안내창 표시 — coordinator의 주입점 (control→ui 금지)."""
        from minint.ui.dialogs import show_info_message

        show_info_message(parent, title, text, is_error=is_error)


    def _start_update_check(self):
        return self._startup_coord.start_update_check(self)

    def _on_update_check_done(self, stale=None):
        return self._startup_coord.on_update_check_done(self, stale)

    def _start_first_run_provisioning(self):
        return self._startup_coord.start_first_run_provisioning(self)

    def _start_repair_provisioning(self):
        return self._startup_coord.start_repair_provisioning(self)

    def _on_stale_found(self, stale):
        return self._startup_coord.on_stale_found(self, stale)

    def _on_upgrade_done(self, ok: bool, summary: str, changed: int = 0, failed: int = 0):
        return self._startup_coord.on_upgrade_done(self, ok, summary, changed=changed, failed=failed)

    def _on_deps_failed(self, labels):
        return self._startup_coord.on_deps_failed(self, labels)

    def _on_pot_finished(self, ok: bool, msg: str):
        return self._startup_coord.on_pot_finished(self, ok, msg)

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
        # [R-13] 실제 창은 언제나 _gate_state를 먼저 갖는다(위 조기 반환).
        # 여기는 테스트 대역(SimpleNamespace) 전용 경로다 — 대역이 들고 있는
        # 원시 속성에서 컨테이너를 재구성한다.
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
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.on_analysis_timeout()

    def _maybe_retry_analysis(self, err) -> bool:
        """[BUG-27] POT 서버 기동 후 1회만 재분석을 큐잉한다.

        [v3.13.0] 판정 입력은 문자열이 아니라 **ErrorCode**다. 이전엔
        `err_msg.lower()`에 마커가 들어있는지 세었다(§12-48 위반).
        """
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.maybe_retry_analysis(err)

    def _run_pending_retry(self):
        """[Followup-6] POT 준비 완료 후 보류 URL을 명시적으로 재분석한다."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.run_pending_retry()

    def _is_stale_analyze_signal(self) -> bool:
        """Coordinator 위임 껍데기."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.is_stale_analyze_signal()

    def on_analyze_success(self, data):
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.on_analyze_success(data)

    def on_analyze_error(self, err):
        """[v3.13.0 BUG-27] payload는 log_error.AnalysisError (문자열 아님)."""
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord.on_analyze_error(err)

    def _retry_deps(self):
        """[v3.8.1] deps 에러 시 ENTER로 재시도 — StartupCoordinator 위임 껍데기."""
        return self._startup_coord.retry_deps(self)

    def _on_download_requested(self):
        """[T-C13] ENTER 표면 단일 라우터 — 실패 중이면 재시도, 아니면 시작.

        버튼 클릭과 url_input returnPressed가 같은 시그널을 쓴다. 분기를 두
        곳에 두면 한쪽만 고치는 회귀가 나므로 여기서 한 번만 판정한다.
        """
        if getattr(self._startup_coord._state, "deps_error_msg", ""):
            return self._retry_deps()
        return self.toggle_download()

    def update_ui_state(self):
        state = self.get_current_app_state()

        # ActionBarWidget에 상태 위임 (SRP: UI 상태 동기화)
        # [실측 수정] Format 잠금 — 분석 데이터 있을 때만 켠다.
        _data = getattr(self, "extracted_data", None) or {}
        _has_pick = bool(
            getattr(self, "base_anim_url", "")
            and (_data.get("variants"))
        )
        # [ENTRY] 플리·채널은 v/a가 없어도 entries로 Select 진입.
        _has_entry = bool(
            getattr(self, "base_anim_url", "")
            and _data.get("is_playlist") and _data.get("entries")
        )
        self.action_bar.update_state(state, has_deps_error=bool(getattr(self._startup_coord._state, "deps_error_msg", "")), has_pick=_has_pick, has_entry=_has_entry)
        # [ESC 문구] 표가 열려 있으면 ESC는 표 취소다 — RUNNING이어도 Cancel.
        # 라우팅(_esc_action)과 같은 순서 (표 우선). 상태머신은 그대로.
        # X 문구는 고정이라 활성만 맞춘다.
        try:
            if self._pick_ctrl._pick_active():
                self.action_bar.btn_esc.setEnabled(True)
        except Exception:  # noqa: BLE001, S110 — 문구 실패 무시
            pass

        # HeaderBarWidget 버튼들만 직접 제어
        self.btn_open.setEnabled(True)
        self.btn_change.setEnabled(state == AppState.IDLE)
        self.btn_settings.setEnabled(True)
        self.action_bar.btn_txt.setEnabled(state == AppState.IDLE)

        # [실패→재시도] 전패 배치가 열려 있고 입력 URL이 같으면 Start→Retry.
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


    # [v3.9.0] 로그 미러는 ui/log_mirror.py로 이전 — 아래 4종은 호환 바인딩.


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


    def _on_retry_tick(self) -> None:
        """재시도 카운트다운 1초 틱 — 코디네이터에 위임 (win 소유 타이머)."""
        try:
            self.download_coord._retry_tick()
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

    def _on_bus_heal_started(self, event) -> None:
        from minint.core.event_bus import HealStarted
        if isinstance(event, HealStarted):
            coord = getattr(self, "analyze_coord", None)
            if coord is None:
                from minint.control.analyze_coordinator import AnalyzeCoordinator

                coord = self.analyze_coord = AnalyzeCoordinator(self)
            coord.seed_heal_hud(event.component)

    def _on_bus_heal_finished(self, event) -> None:
        from minint.core.event_bus import HealFinished
        if isinstance(event, HealFinished):
            coord = getattr(self, "analyze_coord", None)
            if coord is None:
                from minint.control.analyze_coordinator import AnalyzeCoordinator

                coord = self.analyze_coord = AnalyzeCoordinator(self)
            coord.remove_heal_hud()

    def _on_bus_analyze_activity(self, event) -> None:
        from minint.core.event_bus import AnalyzeActivity
        if (
            isinstance(event, AnalyzeActivity)
            and hasattr(self._gate_state.analysis_watchdog, "heartbeat")
        ):
            self._gate_state.analysis_watchdog.heartbeat()
