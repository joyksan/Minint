"""pick_spec — 포맷 선택 카드의 스펙 줄 갱신 (PickController의 한 면).

[왜 분리했나] `pick_controller.py` 1729줄 중 스펙 줄(선택한 v/a를 콘솔
앵커 아래 한 줄로 유지·교체) 회로는 독립적이다. 소유자 추적(중복 방지)과
교체가 여기 모인다.
"""
from __future__ import annotations

from minint.core.content_type import _media_kind_for_display
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics.log_event import LogEvent
from minint.foundation.errors import Boundary, guard


class PickSpecMixin:
    """스펙 줄 소유권·교체."""

    def _note_spec_owner_for_url(self, url: str | None) -> None:
        """확정줄 소유 태스크 기록 — [x] 때 함께 치운다 (고아 방지)."""
        win = self.win
        with guard(Boundary.UI_SLOT, "pick_spec._note_spec_owner_for_url:20"):
            if not url or not hasattr(self, "_task_matching_url"):
                return
            t = self._task_matching_url(str(url))
            if t is None:
                return
            win._spec_owner = (
                self._spec_component_id(), "task", t.task_id)


    def _remove_owned_spec_line(self, kind: str, ref: str | None) -> None:
        """소유 확정줄 제거 — 현 세대 것이고 주인이 맞을 때만."""
        win = self.win
        with guard(Boundary.UI_SLOT, "pick_spec._remove_owned_spec_line:35"):
            owner = getattr(win, "_spec_owner", None)
            if not owner or len(owner) != 3:
                return
            spec_id, okind, oref = owner
            if okind != kind or oref != ref:
                return
            if spec_id != self._spec_component_id():
                return
            remove = getattr(getattr(win, "console", None),
                             "remove_component", None)
            if callable(remove):
                remove(spec_id)
            win._spec_owner = None


    def _refresh_pick_spec(self) -> None:
        """pick 표 선택을 분석 카드 2행+태스크 카드에 실시간 반영한다 (동일 세대만)."""
        win = self.win
        ctrl = getattr(win, "_format_picker_controller", None)
        if ctrl is None:
            return
        if getattr(ctrl, "_data_seq", None) != getattr(win.state.analysis, "extracted_seq", None):
            return
        with guard(Boundary.UI_SLOT, "pick_spec._refresh_pick_spec:61"):
            platform_tag = win._platform_of_url() if hasattr(win, "_platform_of_url") else "YT"
            v_id = getattr(ctrl, "selected_video_id", "")
            a_id = getattr(ctrl, "selected_audio_id", "")
            # (delegate 경유 — fake override와 prod 동일 경로)
            self._replace_analysis_stream_spec(v_id, a_id, platform_tag)
            sync = getattr(self, "_sync_pick_ids_to_tasks", None)
            if callable(sync):
                sync(v_id, a_id)
            with guard(Boundary.UI_SLOT, "pick_spec._refresh_pick_spec:70"):
                _note = getattr(self, "_note_spec_owner_for_url", None)
                if callable(_note):
                    _note(self._pick_first_url())


    def _spec_component_id(self) -> str:
        """분석 카드 2행의 component_id — 세대별 분리.

        카드가 분석마다 새 엔트리로 쌓이는데 ID가 고정이라 replace가
        첫 번째(옛 세대) 카드를 덮었다. 세대 접미사로 현 세대만 갱신된다.
        """
        win = self.win
        return f"analysis-stream-spec-{getattr(win.state.analysis, 'extracted_seq', 0) or 0}"


    def _replace_analysis_stream_spec(self, v_id: str, a_id: str, platform_tag: str) -> None:
        win = self.win
        """구 2줄 분석 카드 2행 제자리 갱신 — 슬롯이 있을 때만 (ENTRY 확정줄 공용).

        [v4.0.0 카드 단일화] 분석 카드 신규 발행은 stop_analysis_anim이
        끊었으므로, 옛 슬롯이 없으면 조용히 끝낸다. 피커 이동·확정의
        시각 반영은 태스크 카드(_sync_pick_ids_to_tasks)가 맡는다.
        ENTRY 확정 요약줄이 같은 슬롯을 재사용하므로 replace 시도는 둔다.
        """
        data = win.state.analysis.extracted or {}
        info = data.get("info") or {}
        from minint.media.variant import split_variant_dicts

        v_rows, a_rows = split_variant_dicts(data.get("variants"))
        sel_rows = [
            item for item in v_rows
            if str(item.get("format_id") or item.get("id")) == v_id
        ]
        sel_a_rows = [
            item for item in a_rows
            if str(item.get("format_id") or item.get("id")) == a_id
        ]
        if not sel_rows and not sel_a_rows:
            return
        from minint.core.media import (
            card_field_widths,
            format_analysis_card_spans,
            split_display_lists,
        )

        # [실측 수정 3b] 폭은 전체 목록에서 — 골라진 1건이 아니라 후보 전체다.
        full, full_a = v_rows, a_rows
        # [A-1] 수동 선택 확정도 오디오 전용행을 유지한다.
        _audio_mode = bool(win.cfg.get("audio_only", False))
        # [합성 결합표] 일반 모드면 파생 오디오는 표시에서 뺀다.
        v_rows, a_rows = split_display_lists(sel_rows, sel_a_rows, _audio_mode)
        if not v_rows and not a_rows:
            return
        summary_spans = format_analysis_card_spans(
            v_rows,
            a_rows,
            media_kind=_media_kind_for_display(win.base_anim_url or "", info, data),
            availability=str(info.get("availability") or "").strip(),
            widths=card_field_widths(full, full_a),
            audio_only=_audio_mode,
        )
        summary = "".join(text for text, _role in summary_spans)
        replace_component = getattr(win.console, "replace_component", None)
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
