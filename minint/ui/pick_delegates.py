"""control→ui 위임 껍데기 — 컨트롤러가 win.<method>로 부르는 계약면.

    여기 있는 메서드는 판단하지 않는다. 몸통은 PickController /
    DownloadCoordinator / AnalyzeCoordinator에 있고, 이 층은 호출 경로만
    유지한다. 계약면이므로 삭제가 아니라 이동이다(호출부 84곳 무접촉).

    [분할 근거] main_window.py 2,324줄 → 1,000줄 미만. 순수 이동이며
    동작 변경은 없다. MainWindow가 이 믹신을 상속해 메서드 해석 순서만
    바뀐다 — 호출부는 여전히 `win.<method>()`다.
"""
from __future__ import annotations

from minint.control.controller import _is_valid_url
from minint.foundation.diagnostics import log_emitter_service as log_emitter

try:
    import winsound
except ImportError:
    winsound = None



class MainWindowPickDelegatesMixin:
    def _split_batch_lines(self, raw: str) -> list:
        return self._pick_ctrl._split_batch_lines(raw)

    def _wrap_confirmed_targets(self, targets):
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord._wrap_confirmed_targets(targets)

    def _confirmed_playlist_context(self, urls):
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord._confirmed_playlist_context(urls)

    def _confirmed_entry_targets(self):
        coord = getattr(self, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.analyze_coord = AnalyzeCoordinator(self)
        return coord._confirmed_entry_targets()

    def toggle_download(self):
        self.download_coord.toggle_download()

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
        self.download_coord._start_download(targets, v_id, a_id)

    def _attach_live_info(self, targets):
        return self.download_coord._attach_live_info(targets)

    def _wait_pot_if_needed(self):
        self.download_coord._wait_pot_if_needed()

    def _start_pick_flow(self, url):
        return self._pick_ctrl._start_pick_flow(url)

    def _open_batch_entry(self, batch: list):
        return self._pick_ctrl._open_batch_entry(batch)

    def _refresh_entry_picker(self, data):
        return self._pick_ctrl._refresh_entry_picker(data)

    def _open_entry(self, data):
        return self._pick_ctrl._open_entry(data)

    def _open_pick(self, data):
        return self._pick_ctrl._open_pick(data)

    def _close_pick(self):
        return self._pick_ctrl._close_pick()

    def _batch_pick_open(self, batch_id: str | None):
        return self._pick_ctrl._batch_pick_open(batch_id)

    def _task_pick_open(self, task_id: str | None):
        return self._pick_ctrl._task_pick_open(task_id)

    def _refresh_batch_live(self, batch_id: str) -> bool:
        return self._pick_ctrl._refresh_batch_live(batch_id)

    def _close_pick_if_anchored(self, line4_id: str | None):
        return self._pick_ctrl._close_pick_if_anchored(line4_id)

    def _task_matching_url(self, url: str):
        return self._pick_ctrl._task_matching_url(url)

    def _batch_for_source_url(self, url: str):
        return self._pick_ctrl._batch_for_source_url(url)

    def _pick_anchor_id(self, line: int=3):
        return self._pick_ctrl._pick_anchor_id(line)

    def _entry_target_batch(self):
        return self._pick_ctrl._entry_target_batch()

    def _entry_anchor_ids(self):
        return self._pick_ctrl._entry_anchor_ids()

    def _show_pick_menu(self, data):
        return self._pick_ctrl._show_pick_menu(data)

    def _install_pick_devices(self, ctrl):
        return self._pick_ctrl._install_pick_devices(ctrl)

    def _show_entry_menu(self, data):
        return self._pick_ctrl._show_entry_menu(data)

    def _on_entry_key(self, key, modifiers):
        return self._pick_ctrl._on_entry_key(key, modifiers)

    def _refresh_entry_spec(self):
        return self._pick_ctrl._refresh_entry_spec()

    def _on_entry_confirmed(self, entries: list):
        return self._pick_ctrl._on_entry_confirmed(entries)

    def _on_entry_cancelled(self):
        return self._pick_ctrl._on_entry_cancelled()

    def _on_pick_click(self, pos):
        return self._pick_ctrl._on_pick_click(pos)

    def _on_pick_key(self, key, modifiers):
        return self._pick_ctrl._on_pick_key(key, modifiers)

    def _note_spec_owner_for_url(self, url: str | None) -> None:
        return self._pick_ctrl._note_spec_owner_for_url(url)

    def _remove_owned_spec_line(self, kind: str, ref: str | None) -> None:
        return self._pick_ctrl._remove_owned_spec_line(kind, ref)

    def _refresh_pick_spec(self) -> None:
        return self._pick_ctrl._refresh_pick_spec()

    def _pick_first_url(self):
        return self._pick_ctrl._pick_first_url()

    def _sync_pick_ids_to_tasks(self, v_id: str, a_id: str, first_url: str=''):
        return self._pick_ctrl._sync_pick_ids_to_tasks(v_id, a_id, first_url)

    def _clear_pick_key_handler(self):
        return self._pick_ctrl._clear_pick_key_handler()

    def _start_ids_for(self, targets):
        return self._pick_ctrl._start_ids_for(targets)

    def _on_format_confirmed(self, v_id: str, a_id: str):
        return self._pick_ctrl._on_format_confirmed(v_id, a_id)

    def _on_format_cancelled(self):
        return self._pick_ctrl._on_format_cancelled()

    def refresh_analysis_card(self):
        """설정 토글 시 재렌더 — PickController 위임 껍데기."""
        return self._pick_ctrl.refresh_analysis_card()

    def _spec_component_id(self) -> str:
        return self._pick_ctrl._spec_component_id()

    def _replace_analysis_stream_spec(self, v_id: str, a_id: str, platform_tag: str) -> None:
        return self._pick_ctrl._replace_analysis_stream_spec(v_id, a_id, platform_tag)

    def _submit_pick(self):
        return self._pick_ctrl._submit_pick()

    def _cancel_pick(self):
        return self._pick_ctrl._cancel_pick()

    def _close_dl_batch(self):
        self.download_coord._close_dl_batch()
