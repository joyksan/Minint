"""기동 검증 안내 — 영문 미니멀 (P3-2).

[이 파일의 지표 하나 — HANDOVER 기준]
사용자 대면 문구는 전부 영문 소문자다. 근거:
  - §6.2-3: TUI는 "영문 소문자 중심 최대 55자 내외"
  - §8.5:   워커 시그널은 "미니멀 영문 오류 코드"
  - dialogs.py:128 — "수급 중 종료 확인 다이얼로그 — 280×125, 중앙 정렬, **영문**"
실측: "Post-Download Action" / "Full Log (F12)" / "Load cookies…" /
      "buffer — N lines" / "provisioning in progress.\nstop and exit?"

[안내가 말해야 하는 것]
"reinstall"만으로는 **거짓말이 될 수 있다.** 이 앱의 배포판이 어디서
오는지(README에도 배포 경로 안내가 없다)에 따라 reinstall의 뜻이
달라진다. 그래서 문구는 **사용자가 지금 할 수 있는 행동**을 말한다:
배포판 zip을 다시 받아 같은 폴더에 덮어쓴다. 그리고 그것이 **유일한
복구 경로**임을 코드에 남긴다 — 매니페스트는 진단만 하고 복구하지
않는다(`payload_manifest`의 docstring 참조).

[이 안내가 하지 않는 것]
검증 실패로 **앱을 죽이지 않는다.** 복구가 없는 상태에서 앱을 닫으면
사용자는 아무것도 못 한다(설정·로그·수동 정리조차). 그래서 graceful
degrade 한다: 경고 1줄(F12에 근거) + 안내창 1회, 앱은 계속.
"""
from chzzktube.core.diagnostics import raw_log_handler as raw_log
from chzzktube.core.diagnostics.log_emitter_service import emit_error_standard

# TUI 한 줄 — `<간결 원인> → <진행/액션>` 규격(§6.2-6), 55자 내외(§6.2-3).
# 조합(`→`)은 emit_error_standard가 만든다 — 내 문자열에는 넣지 않는다.
# [실측] 그 결과 "payload corrupt → reinstall (F12)" = 35자.
_TUI_CAUSE = "payload corrupt"
_TUI_ACTION = "reinstall (F12)"

# F12 성공 줄 — TUI로 가지 않는다(정상 경로는 조용해야 한다, §6.2-3).
_OK_MSG = "payload verified - {n} hashed"

# 안내창 제목 — 규격: "ChzzkTube" 고정 (dialogs.py 93·131·324와 동일)
_DLG_TITLE = "ChzzkTube"

# 안내창 본문 — 3줄. 무엇이/왜/뭐를. 한 줄 하나에 사실 하나(§6.2-4).
_DLG_LINES = (
    "application files are damaged.",
    "reinstall is the only way to recover.",
    "replace this folder with a fresh build.",
)


def _default_emit(event, to_tui=False):
    """raw 버스 발행 — 로깅은 무조건 단일 버스로 (§6.2-1)."""
    raw_log.raw("payload", event, to_tui=to_tui)


def report_startup_integrity(report, log_func=None) -> bool:
    """기동 검증 결과를 로그로 보고한다 — True면 손상 있음.

    [왜 로그만이고 예외가 없는가] 검증 실패는 앱을 죽이지 않는다. 복구가
    없으므로 종료시키면 사용자는 아무것도 못 한다. 경고로 남기고 진행한다.

    Args:
        report: `payload_manifest.VerifyReport`.
        log_func: 테스트에서 쓰는 대리(기본은 raw 버스).

    Returns:
        bool: 손상이 있으면 True (안내창 띄울 조건).
    """
    emit = log_func or _default_emit
    from chzzktube.core.diagnostics.log_event import LogEvent

    if report.unverified:
        # dev이거나 매니페스트가 없는 배포판 — 경고도 하지 않는다.
        # "검증 안 함"을 "정상"으로 말하면 거짓말이고, 매 기동 경고로
        # 채우면 개발이 불가능해진다. 조용히 넘어가는 게 맞다.
        return False

    if report.ok:
        emit(
            LogEvent(
                stage="SYS",
                status="OK",
                scope="MAIN",
                msg=_OK_MSG.format(n=report.hashed),
                is_status=True,
            ),
            to_tui=False,
        )
        # [실측으로 잡은 함정] 손상은 없지만 **매니페스트에 없는 파일**은
        # 있을 수 있다(사용자가 플러그인·로그를 남긴 것). 이것까지 조용히
        # 넘기면 "무언가 있는데 말 안 함"이 되어 진단 가치가 사라진다.
        # 손상(FATAL)이 아니므로 TUI는 내지 않고 F12에만 남긴다.
        for rel in report.unlisted:
            emit(
                LogEvent(
                    stage="SYS", status="WARN", scope="MAIN", msg=f"unlisted: {rel}"
                ),
                to_tui=False,
            )
        return False

    # 손상 — TUI 1줄(영문 미니멀) + F12에 근거 전량.
    # 구분자는 규격 기호를 쓴다(HANDOVER §6.1 컬럼 구분자 │) — 내 모듈
    # 경계에서 어긋나면 컬럼이 깨진다. 실측: emit_error_standard가
    # 인자를 정규화해 `→` 조합을 만든다.
    emit(emit_error_standard("SYS", "MAIN", _TUI_CAUSE, _TUI_ACTION), to_tui=True)

    for rel in report.missing:
        emit(LogEvent(stage="SYS", status="FAIL", scope="MAIN", msg=f"missing: {rel}"), to_tui=False)
    for rel in report.hash_mismatch:
        emit(LogEvent(stage="SYS", status="FAIL", scope="MAIN", msg=f"corrupt: {rel}"), to_tui=False)
    for rel in report.unlisted:
        emit(LogEvent(stage="SYS", status="WARN", scope="MAIN", msg=f"unlisted: {rel}"), to_tui=False)

    return True


def show_integrity_dialog(parent=None):
    """무결성 손상 안내창을 띄운다 — 앱 규격 그대로(영문·280×125·중앙).

    [왜 TuiNoticeDialog을 쓰는가] `show_info_message`가 기본 경로로
    위임하므로 규격이 자동 일치한다. 직접 QMessageBox를 만들면 스타일과
    크기가 어긋난다 — 실제로 dialogs.py 41-48이 그렇게 주석으로 고정한다.

    Returns:
        None — 확인만 받는 안내창이라 반환값이 없다.
    """
    from chzzktube.ui.dialogs import show_info_message

    show_info_message(
        parent,
        integrity_dialog_title(),
        integrity_dialog_text(),
        is_error=True,
    )


def integrity_dialog_text() -> str:
    """안내창 본문 — 영문 3줄."""
    return "\n".join(_DLG_LINES)


def integrity_dialog_title() -> str:
    return _DLG_TITLE
