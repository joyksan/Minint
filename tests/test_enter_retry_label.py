"""ENTER 재시도 표면 — 실패 시 라벨("Enter Retry")과 클릭 라우팅 (T-C13).

STARTUP 잠금 상태에서 ENTER 버튼은 비활성이라, deps 실패 시 물리 ENTER만
남는다. 실패 중에는 이 버튼 하나만 살려 재시도를 클릭 표면으로 노출한다.
라벨은 11자 모노스페이스를 유지한다 — 폭이 변하면 바 전체가 흔들린다.
"""
from types import SimpleNamespace

from minint.control.state import AppPhase, ProvisioningState
from minint.ui.components.action_bar import ActionBarWidget
from minint.ui.main_window import MainWindow


def test_download_request_router_prefers_retry_on_deps_error():
    """버튼 클릭·returnPressed 공용 라우터 — 실패 중엔 수급이 먼저다."""
    calls = []
    provisioning = ProvisioningState()
    ui = SimpleNamespace(
        state=SimpleNamespace(provisioning=provisioning),
        _startup_coord=SimpleNamespace(_state=provisioning),
        _retry_deps=lambda: calls.append("retry"),
        download_coord=SimpleNamespace(
            toggle_download=lambda: calls.append("download")),
    )

    provisioning.deps_error_msg = "deps fail: boom"
    MainWindow._on_download_requested(ui)
    assert calls == ["retry"]

    ui._startup_coord._state.deps_error_msg = ""
    MainWindow._on_download_requested(ui)
    assert calls == ["retry", "download"]


def test_action_bar_lock_matrix_and_retry_label(qapp):
    bar = ActionBarWidget()

    # STARTUP — 입력·시작 잠금, 라벨은 기본값
    bar.update_state(AppPhase.STARTUP)
    assert not bar.url_input.isEnabled()
    assert not bar.btn_enter.isEnabled()
    assert bar.btn_enter.text() == "Enter Start"

    # STARTUP + deps 실패 — 재시도 표면만 열린다 (라벨 폭 11자 유지)
    bar.update_state(AppPhase.STARTUP, has_deps_error=True)
    assert not bar.url_input.isEnabled()
    assert bar.btn_enter.isEnabled()
    assert bar.btn_enter.text() == "Enter Retry"
    assert len(bar.btn_enter.text()) == len("Enter Start")

    # 해금 — 입력·시작 열림, 라벨 복귀
    bar.update_state(AppPhase.IDLE)
    assert bar.url_input.isEnabled()
    assert bar.btn_enter.isEnabled()
    assert bar.btn_enter.text() == "Enter Start"
    bar.deleteLater()
