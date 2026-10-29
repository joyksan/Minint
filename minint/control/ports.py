"""control/ports.py — 코디네이터가 의존하는 창 표면 (P2-6).

`control/`은 Qt/UI를 import하지 않는다. 이 모듈은 창이 제공해야 하는
메서드와 상태를 Protocol로 고정해, 코디네이터가 `Any`에 기대지 않게 한다.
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
    """태스크 카드·엔트리 표면."""

    task_manager: Any
    task_logs: Any

    def _open_entry(self, *args: Any, **kwargs: Any) -> Any: ...

    def _open_batch_entry(self, *args: Any, **kwargs: Any) -> Any: ...


@runtime_checkable
class InputView(Protocol):
    """URL 입력·pick 표면."""

    action_bar: Any

    def _submit_pick(self) -> Any: ...

    def _cancel_pick(self) -> Any: ...

    def _open_pick(self, *args: Any, **kwargs: Any) -> Any: ...

    def _close_pick(self, *args: Any, **kwargs: Any) -> Any: ...

    def _split_batch_lines(self, raw: str) -> Any: ...


class CoordinatorHost(LogView, CardView, InputView, Protocol):
    """코디네이터가 실제로 쓰는 창 표면 — 3 포트 + 상태/서비스.

    비공개 멤버는 P2-7에서 코디네이터로 이동할 때까지의 임시 표면이다.
    """

    state: AppState
    cfg: Any
    ctrl: Any
    console: Any
    update_worker: Any
    _pot_manager: Any
    _pick_ctrl: Any
    _startup_coord: Any
    base_anim_url: str
    extracted_data: dict
    _analysis_failed: bool
    _analysis_seq: int
    _analysis_started_at: float
    _analysis_tick_nm: Any
    _dl_epoch: int
    _dl_epoch_used: bool
    _entry_batch_id: str
    _last_dl_aborted: bool
    _last_dl_failed: Any
    _last_dl_key: Any
    _last_dl_paused: bool
    _last_dl_seq: int
    _last_guidance_key: Any
    _live_session_stats: dict
    _pending_download: tuple
    _pick_active: bool
    _pick_pending: bool
    _pick_targets: Any
    _retry_ticker: Any
    _spec_component_id: str
    _update_recheck_started: bool

    def _arm_analysis_watchdog(self, *args: Any, **kwargs: Any) -> Any: ...

    def _attach_live_info(self, *args: Any, **kwargs: Any) -> Any: ...

    def _clear_analysis_status_later(self, *args: Any, **kwargs: Any) -> Any: ...

    def _clear_pick_key_handler(self, *args: Any, **kwargs: Any) -> Any: ...

    def _confirmed_entry_targets(self, *args: Any, **kwargs: Any) -> Any: ...

    def _confirmed_playlist_context(self, *args: Any, **kwargs: Any) -> Any: ...

    def _disarm_analysis_watchdog(self, *args: Any, **kwargs: Any) -> Any: ...

    def _ensure_gate_state(self, *args: Any, **kwargs: Any) -> Any: ...

    def _is_url_analyzed(self, *args: Any, **kwargs: Any) -> Any: ...

    def _maybe_retry_analysis(self, *args: Any, **kwargs: Any) -> Any: ...

    def _on_analysis_timeout(self, *args: Any, **kwargs: Any) -> Any: ...

    def _on_batch_action(self, *args: Any, **kwargs: Any) -> Any: ...

    def _on_retry_tick(self, *args: Any, **kwargs: Any) -> Any: ...

    def _platform_of_url(self, *args: Any, **kwargs: Any) -> Any: ...

    def _preflight_deps_check(self, *args: Any, **kwargs: Any) -> Any: ...

    def _remove_owned_spec_line(self, *args: Any, **kwargs: Any) -> Any: ...

    def _run_pending_retry(self, *args: Any, **kwargs: Any) -> Any: ...

    def _start_download(self, *args: Any, **kwargs: Any) -> Any: ...

    def _start_ids_for(self, *args: Any, **kwargs: Any) -> Any: ...

    def _wrap_confirmed_targets(self, *args: Any, **kwargs: Any) -> Any: ...

    def abort_download(self, *args: Any, **kwargs: Any) -> Any: ...

    def add_concise_task_separator(self, *args: Any, **kwargs: Any) -> Any: ...

    def enqueue_urls_to_task_manager(self, *args: Any, **kwargs: Any) -> Any: ...

    def get_current_app_state(self) -> Any: ...

    def on_analyze_error(self, *args: Any, **kwargs: Any) -> Any: ...

    def run_analysis(self, *args: Any, **kwargs: Any) -> Any: ...
