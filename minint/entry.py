"""entry — 앱 부트스트랩(합성 루트).

[왜 ui가 아닌가] `QApplication` 생성·폰트 등록·`sys.excepthook`·`aboutToQuit`
배선은 창(`MainWindow`)의 일이 아니다. 종전에는 이 전부가
`ui/main_window.py`에 있었고 `__main__` 블록까지 있어 진입점이 둘이었다
(A-8p). 조립은 모든 계층을 아는 **한 지점**에서만 한다 — 여기다.

[import 순서] `main.py`가 cleaner·yt-dlp 경로 주입을 **먼저** 끝낸 뒤 이
모듈을 import 한다. 여기서 Qt가 로드되므로 순서를 뒤집으면 잔재 정리가
Qt 뒤로 밀린다.
"""
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication

from minint.foundation import config
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics import log_history
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.ui import theme
from minint.ui.main_window import MainWindow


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


def _maybe_start_pilot(win) -> bool:
    """Qt-Pilot 수신 대기 시작 (개발 세션 전용 — 기본 OFF).

    [S-2] 무인증 로컬 바인딩이라 prod 기본 기동 금지.
    세션 실측이 필요하면 MININT_ENABLE_PILOT=1 로 기동한다.
    [S-2b] 번들(frozen)에선 env=1이어도 기동하지 않는다 — 2중 게이트.
    """
    if os.environ.get("MININT_ENABLE_PILOT") != "1":
        return False
    try:
        if config.is_frozen():
            return False
    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 env 게이트만
        pass
    try:
        from app_pilot_hook import QtPilotHook
        win._pilot_hook = QtPilotHook(win)
        return True
    except ImportError:
        try:
            import sys as _sys

            _scripts = os.path.join(config.BASE_DIR, "scripts")
            if os.path.isdir(_scripts) and _scripts not in _sys.path:
                _sys.path.insert(0, _scripts)
            from app_pilot_hook import QtPilotHook as _PilotHook
            win._pilot_hook = _PilotHook(win)
            return True
        except ImportError:
            return False


def main() -> int:
    sys.excepthook = _excepthook_with_bus

    from minint.infra.os_platform import set_app_user_model_id

    set_app_user_model_id(config.APP_USER_MODEL_ID)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    if os.path.exists(config.ICON_PATH):
        app.setWindowIcon(QIcon(config.ICON_PATH))

    font_path = os.path.join(
        config.BASE_DIR, "assets", "JetBrainsMono-VariableFont_wght.ttf"
    )
    if os.path.exists(font_path):
        # 전 OS 공통 — JetBrains Mono 400 통일. macOS도 번들 폰트로 Core Text가 그린다.
        QFontDatabase.addApplicationFont(font_path)

    noto_path = os.path.join(config.BASE_DIR, "assets", "NotoColorEmoji-Regular.ttf")
    if os.path.exists(noto_path):
        # [Noto Color Emoji 파일럿] 이모지 폴백 — families 말미 theme 상수 참조.
        # 부재면 조용히 스킵하고 시스템 cascade로 (기존 동작 유지).
        QFontDatabase.addApplicationFont(noto_path)

    # Windows: DirectWrite 보정(힌팅 해제+회색조 AA+Normal 400). macOS: Core Text 위임.
    app.setFont(theme.get_tui_font(10))

    win = MainWindow()
    win.center_on_screen()
    win.show()

    # Qt-Pilot 수신 대기 시작 (개발 세션 전용 — 기본 OFF, 헬퍼가 게이트).
    _maybe_start_pilot(win)

    # [v3.13.0] 킬체인 2/3 — 비정상 종료 경로.
    # [왜 aboutToQuit인가] 창 X(closeEvent)와 프로그램적 종료(app.quit())는
    #   서로 다른 경로다. quit()은 closeEvent를 거치지 않으므로 여기 없으면
    #   서버가 살아남는다. 기동 시(main.py) 회수와 함께 3중으로 막는다.
    app.aboutToQuit.connect(win._terminate_pot_server)

    return app.exec()
