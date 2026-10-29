"""control/ports.py — 코디네이터가 의존하는 창 표면 (P2-6).

`control/`은 Qt/UI를 import하지 않는다. 이 모듈은 창이 제공해야 하는
메서드와 상태를 Protocol로 고정해, 코디네이터가 `Any`에 기대지 않게 한다.
픽·엔트리 표면은 P2-7에서 `_pick_ctrl`로 이동했다 — 포트도 그 경계를 따른다.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from minint.control.state import AppState


@runtime_checkable
class LogView(Protocol):
    """로그·상태줄 갱신 표면."""

    def append_concise_log(
        self, event: Any, is_status: bool = False, is_error: bool = False
    ) -> None: ...

    def update_ui_state(self) -> None: ...

    def stop_analysis_anim(self) -> None: ...


@runtime_checkable
class CardView(Protocol):
    """태스크 카드 표면 — 픽·엔트리는 `_pick_ctrl`이 소유한다."""

    task_manager: Any
    task_logs: Any
    _pick_ctrl: Any


@runtime_checkable
class InputView(Protocol):
    """URL 입력·pick 표면 — 실제 조작은 `_pick_ctrl`로 위임한다."""

    action_bar: Any
    _pick_ctrl: Any


class CoordinatorHost(LogView, CardView, InputView, Protocol):
    """코디네이터가 실제로 쓰는 창 표면 — 3 포트 + 상태/서비스."""

    state: AppState
    cfg: Any
    ctrl: Any
    console: Any
    update_worker: Any
    analyze_coord: Any
    download_coord: Any
    _pot_manager: Any
    _pick_ctrl: Any
    _startup_coord: Any
    _dependency_orchestrator: Any
    base_anim_url: str
    extracted_data: dict
    _analysis_failed: bool
    _analysis_seq: int
    _analysis_started_at: float
    _analysis_tick_nm: Any
    _deps_failed: list
    _dl_epoch: int
    _dl_epoch_used: bool
    _entry_batch_id: str
    _extracted_seq: int
    _last_dl_aborted: bool
    _last_dl_failed: Any
    _last_dl_key: Any
    _last_dl_paused: bool
    _last_dl_seq: int
    _last_guidance_key: Any
    _live_session_stats: dict
    _pending_download: tuple
    _pick_pending: bool
    _pick_targets: Any
    _pot_prewarm_started: bool
    _retry_ticker: Any
    _stale_updates: Any
    _update_recheck_started: bool

    def _arm_analysis_watchdog(self, *args: Any, **kwargs: Any) -> Any: ...

    def _clear_analysis_status_later(self, *args: Any, **kwargs: Any) -> Any: ...

    def _disarm_analysis_watchdog(self, *args: Any, **kwargs: Any) -> Any: ...

    def _ensure_gate_state(self, *args: Any, **kwargs: Any) -> Any: ...

    def _is_url_analyzed(self, *args: Any, **kwargs: Any) -> Any: ...

    def _maybe_retry_analysis(self, *args: Any, **kwargs: Any) -> Any: ...

    def _on_analysis_timeout(self, *args: Any, **kwargs: Any) -> Any: ...

    def _on_batch_action(self, *args: Any, **kwargs: Any) -> Any: ...

    def _on_deps_failed(self, *args: Any, **kwargs: Any) -> Any: ...

    def _on_retry_tick(self, *args: Any, **kwargs: Any) -> Any: ...

    def _on_update_check_done(self, *args: Any, **kwargs: Any) -> Any: ...

    def _on_upgrade_done(self, *args: Any, **kwargs: Any) -> Any: ...

    def _platform_of_url(self, *args: Any, **kwargs: Any) -> Any: ...

    def _preflight_deps_check(self, *args: Any, **kwargs: Any) -> Any: ...

    def _retire_qthread(self, *args: Any, **kwargs: Any) -> Any: ...

    def _run_pending_retry(self, *args: Any, **kwargs: Any) -> Any: ...

    def abort_download(self, *args: Any, **kwargs: Any) -> Any: ...

    def add_concise_task_separator(self, *args: Any, **kwargs: Any) -> Any: ...

    def enqueue_urls_to_task_manager(self, *args: Any, **kwargs: Any) -> Any: ...

    def get_current_app_state(self) -> Any: ...

    def on_analyze_error(self, *args: Any, **kwargs: Any) -> Any: ...

    def run_analysis(self, *args: Any, **kwargs: Any) -> Any: ...
