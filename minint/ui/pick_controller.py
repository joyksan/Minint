"""pick_controller — ENTRY/포맷 선택기 로직 네임스페이스 (X-2a God 분할).

MainWindow의 pick/entry 클러스터 이관. 상태(_pick_targets 등)는 win에 두고
로직만 여기로 — fakes·호출부 무변경이 목적이다. win이 소유한 것(콘솔·매니저·
시퀀스·액션바·선택 상태)은 self.win 경유. win의 동명 메서드는 아래로
위임하는 얇은 API다 (download_coord 위임 선례와 동일).
"""
from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QApplication

from minint.core.content_type import _media_kind_for_display
from minint.core.url_normalizer import same_target
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_event import LogEvent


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
            logger.debug("noqa: BLE001, S110 — 판정 실패 시 URL 유지", exc_info=True)
            pass
        return _u
    except Exception:  # noqa: BLE001 — 판정 실패 시 빈값
        return ""


def _entry_have_on_disk(win, url) -> bool:
    """스킵 예정 — 아카이브 적중 + 온전품 (HAVE 뱃지·미체크용)."""
    try:
        from minint.core.download_archive import get_archive
        from minint.ui.card_action_coordinator import _intact_on_disk

        u = str(url or "").strip()
        if not u:
            return False
        if not get_archive().check(u):
            return False
        return bool(_intact_on_disk(win, u))
    except Exception:  # noqa: BLE001 — 판정 실패 시 보유 아님
        return False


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
        logger.debug("noqa: BLE001, S110 — 판정 실패 시 뱃지 없음", exc_info=True)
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
    except Exception:  # noqa: BLE001 — 판정 실패 시 활성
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
        logger.debug("noqa: BLE001, S110 — 승격 실패 시 원 kind", exc_info=True)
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
        logger.debug("noqa: BLE001, S110 — 판정 실패 시 원 kind", exc_info=True)
        pass
    return kind

class PickController:
    """ENTRY/포맷 선택기 로직 — 상태는 win 소유, 여기는 동작만."""

    def __init__(self, win: Any) -> None:
        self.win = win

    def _pick_active(self) -> bool:
        return getattr(self.win, "_format_picker_controller", None) is not None

    def _start_pick_flow(self, url):
        # [D1] light 결과가 이미 표 전체 분량이면 deep 재분석 없이 즉시 표출.
        # deep 재분석은 m3u8 간헐 hang + heartbeat 연장으로 "analyzing formats..."
        # 영구 정지를 만들었다(20261007 리포트). HLS 변형은 표에서 빠진다.
        data = getattr(self.win, "extracted_data", None) or {}
        # [ENTRY] 플리·채널은 v/a 대신 entries로 진입 — 현 분석 맥락일 때만
        # (카드 O가 낡은 플리 데이터를 타면 엉뚱한 표가 열린다).
        if (data.get("is_playlist") and data.get("entries")
                and url == getattr(self.win, "base_anim_url", "")):
            try:
                self.win._entry_batch_id = None
            except Exception:  # noqa: BLE001, S110 — 무시
                logger.debug("noqa: BLE001, S110 — 무시", exc_info=True)
                pass
            self._open_entry(data)
            return
        # [세대 가드] 새 분석이 진행 중이면 옛 캐시로 표를 내지 않는다 —
        # 결과 도착 시 _pick_pending 경로로 새 세대가 표가 된다.
        analyzing = bool(getattr(getattr(self.win, "ctrl", None), "analyzing", False))
        # [카드 목록 우선] 태스크가 포맷 목록을 들고 있으면 전역 세대와
        # 무관하게 재분석 없이 연다 — 카드 [fmt] 연타 스피너 해소.
        if not analyzing and hasattr(self.win, "task_manager"):
            try:
                _t = self._task_matching_url(url)
            except Exception:  # noqa: BLE001 — 매칭 실패 시 기존 경로
                _t = None
            if _t is not None and getattr(_t, "variants", None):
                self.win._pick_targets = [url]
                self._open_pick({
                    "variants": list(_t.variants or []),
                    "info": dict(getattr(_t, "info", None) or {}),
                })
                return
        if (
            getattr(self.win, "base_anim_url", "") == url
            and data.get("variants")
            and not analyzing
        ):
            self.win._pick_targets = [url]
            self._open_pick(data)
            return
        self.win._pick_targets = [url]
        # [실측 수정 1] preflight를 먼저 — 실패 시 보류·워치독·RUN줄 없이
        # 조용히 돌아간다. 종전엔 보류가 남고 워치독이 만료 FAIL을 쐈다.
        if not self.win._preflight_deps_check():
            return
        self.win._pick_pending = True
        platform_tag = self.win._platform_of_url(url) if hasattr(self.win, "_platform_of_url") else "YT"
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
        self.win._arm_analysis_watchdog()
        self.win._analysis_seq += 1
        self.win.ctrl.spawn_analyzer(url, self.win.cfg)
        self.win.update_ui_state()

    def _open_batch_entry(self, batch: list) -> None:
        coord = getattr(self.win, "analyze_coord", None)
        if coord is None:
            from minint.control.analyze_coordinator import AnalyzeCoordinator

            coord = self.win.analyze_coord = AnalyzeCoordinator(self.win)
        return coord._open_batch_entry(batch)

    def _refresh_entry_picker(self, data) -> None:
        """새 분석 도착 시 표 동기화 — ENTRY는 닫고 포맷 표는 교체 (X-1b).

        [세대 혼합 방지] pick 표가 떠 있는 채로 새 분석이 오면 표 데이터를
        새 세대로 갈아끼운다 — 옛 표+새 카드의 교차 오염을 구조 차단.
        ENTRY 표는 갈아끼울 스펙이 없어 닫는다 (확정분은 seq 가드가 버린다).
        picker 종류 지식은 view 소유 — control은 이 헬퍼만 호출한다.
        """
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        ctrl = getattr(self.win, "_format_picker_controller", None)
        if ctrl is None:
            return
        try:
            if isinstance(ctrl, EntryPickerController):
                self._close_pick()
            else:
                ctrl.update_data(variants=data.get("variants"))
                ctrl._data_seq = getattr(self.win, "_extracted_seq", 0)
        except Exception:  # noqa: BLE001, S110 — 표 갱신 실패 무시
            logger.debug("noqa: BLE001, S110 — 표 갱신 실패 무시", exc_info=True)
            pass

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
            _saved_targets = list(getattr(self.win, "_pick_targets", None) or [])
        except Exception:  # noqa: BLE001 — 저장 실패 시 빈손
            _saved_targets = []
        self._close_pick()
        if _saved_targets:
            self.win._pick_targets = _saved_targets
        self._show_pick_menu(data)

    def _close_pick(self) -> None:
        """선택기 종료 단일점 — 멱등. 참조·핸들러·플래그 전부 정리.

        [실측 수정 3] 확정·취소·에러·새 분석 어디서 와도 같은 뒷정리다.
        흩어진 해제가 하나라도 빠지면 표 유령 + 상태 desync가 된다.
        """
        ctrl = getattr(self.win, "_format_picker_controller", None)
        try:
            _anchor = getattr(ctrl, "_anchor_component_id", None) if ctrl is not None else None
        except Exception:  # noqa: BLE001 — 앵커 조회 실패 무시
            _anchor = None
        if ctrl is not None:
            try:
                ctrl.remove_from_console()
            except Exception:  # noqa: BLE001, S110 — 제거 실패 무시
                logger.debug("noqa: BLE001, S110 — 제거 실패 무시", exc_info=True)
                pass
            self.win._format_picker_controller = None
        try:
            _view = getattr(getattr(self.win, "console", None), "view", None)
            if _view is not None:
                _view.picker_row_ids = None
        except Exception:  # noqa: BLE001, S110 — 기하 정리 실패 무시
            logger.debug("noqa: BLE001, S110 — 기하 정리 실패 무시", exc_info=True)
            pass
        self._clear_pick_key_handler()
        self.win.ctrl._set_picking(False)
        self.win._pick_pending = False
        self.win._pick_targets = []
        # [sav 복원] 닫힌 표의 소유 카드 6슬롯을 [lst]로 되돌린다.
        # 단일 카드 [sav]도 [fmt]로 되돌린다.
        try:
            _bid = None
            _tid = None
            if _anchor and str(_anchor).startswith("card_batch_"):
                _bid = str(_anchor)[len("card_batch_"):].split("#l", 1)[0] or None
            elif _anchor and str(_anchor).startswith("card_"):
                _tid = str(_anchor)[len("card_"):].split("#l", 1)[0] or None
            if _bid and hasattr(self.win, "task_manager"):
                from minint.ui.task_card_console import refresh_batch_card

                _b = self.win.task_manager.get_batch(_bid)
                if _b is not None:
                    refresh_batch_card(
                        self.win.console, _b,
                        self.win.task_manager.batch_members(_bid),
                        pick_open=False,
                    )
            elif _tid and hasattr(self.win, "task_manager"):
                from minint.ui.task_card_console import refresh_task_card

                _t = self.win.task_manager.get_task(_tid)
                if _t is not None:
                    refresh_task_card(self.win.console, _t, pick_open=False)
        except Exception:  # noqa: BLE001, S110 — 복원 실패 무시
            logger.debug("noqa: BLE001, S110 — 복원 실패 무시", exc_info=True)
            pass

    def refresh_entry_minibar(self, batch, members: list) -> bool:
        """열린 ENTRY 표가 이 배치와 겹치면 미니바 갱신 (absorb 구동).

        progress 없으면 컬럼 없음 — 선택 UI 레이아웃 불변. 동일 서명이면
        스킵 (틱당 표 재조판 금지). 겹침 없으면 False.
        """
        from minint.core.task_model import TaskState
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        try:
            ctrl = getattr(self.win, "_format_picker_controller", None)
            if not isinstance(ctrl, EntryPickerController):
                return False
            urls = [str((e or {}).get("url") or "")
                    for e in (getattr(ctrl, "_entries", None) or [])]
            urls = [u for u in urls if u]
            if not urls:
                return False
            mmap = {}
            for m in members or []:
                _u = str(getattr(m, "url", "") or "")
                if _u:
                    mmap[_u] = m
            if not any(u in mmap or any(same_target(u, k) for k in mmap)
                       for u in urls):
                return False
            progress = {}
            for u in urls:
                m = mmap.get(u)
                if m is None:
                    try:
                        m = next(_m for _k, _m in mmap.items()
                                 if same_target(u, _k))
                    except StopIteration:
                        continue
                st = getattr(m, "state", None)
                try:
                    _pct = float(getattr(m, "progress_pct", 0.0) or 0.0) / 100.0
                except (TypeError, ValueError):
                    _pct = 0.0
                # [틱 버킷] 5% 단위 양자화 — 틱당 표 재조판 방지.
                _pct = round(max(0.0, min(1.0, _pct)) * 20.0) / 20.0
                if st == TaskState.FAILED or st == TaskState.ABORTED:
                    progress[u] = (0.0, "error")
                elif st == TaskState.PAUSED:
                    progress[u] = (_pct, "warn")
                elif st == TaskState.FINISHED:
                    progress[u] = (1.0, "")
                elif st == TaskState.DOWNLOADING:
                    progress[u] = (_pct, "run")
                else:
                    progress[u] = (0.0, "")
            if getattr(ctrl, "_progress", None) == progress:
                return False
            ctrl._progress = progress
            ctrl.render_to_console()
            return True
        except Exception:  # noqa: BLE001 — 미니바 실패 무시
            return False

    def _batch_pick_open(self, batch_id: str | None) -> bool:
        """해당 배치의 ENTRY 표가 열려 있는가 — S 표시 판정 단일 출처."""
        try:
            if not batch_id:
                return False
            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
            )
            from minint.ui.task_card_console import batch_line_id

            ctrl = getattr(self.win, "_format_picker_controller", None)
            return (
                isinstance(ctrl, EntryPickerController)
                and getattr(ctrl, "_anchor_component_id", None)
                == batch_line_id(batch_id, 4)
            )
        except Exception:  # noqa: BLE001 — 판정 실패 시 닫힘 취급
            return False

    def _task_pick_open(self, task_id: str | None) -> bool:
        """해당 단일 카드의 포맷 표가 열려 있는가 — S 표시 판정 단일 출처."""
        try:
            if not task_id:
                return False
            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
                FormatPickerController,
            )
            from minint.ui.task_card_console import card_line_id

            ctrl = getattr(self.win, "_format_picker_controller", None)
            return (
                isinstance(ctrl, FormatPickerController)
                and not isinstance(ctrl, EntryPickerController)
                and getattr(ctrl, "_anchor_component_id", None)
                == card_line_id(task_id, 4)
            )
        except Exception:  # noqa: BLE001 — 판정 실패 시 닫힘 취급
            return False

    def _close_pick_if_anchored(self, line4_id: str | None) -> None:
        """제거되는 카드에 붙은 표면 닫는다 — 다른 카드 표는 유지."""
        try:
            if not line4_id:
                return
            ctrl = getattr(self.win, "_format_picker_controller", None)
            if ctrl is not None and getattr(
                ctrl, "_anchor_component_id", None
            ) == line4_id:
                self._close_pick()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
            pass

    def _pick_anchor_id(self, line: int = 4) -> str | None:
        """포맷 표 앵커 — pick 대상 카드 줄 ID. 없으면 None (끝 append)."""
        try:
            targets = getattr(self.win, "_pick_targets", None) or []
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
            tm = getattr(self.win, "task_manager", None)
            if tm is None:
                return None
            try:
                link = getattr(self.win, "_entry_batch_id", None)
                if link is not None:
                    target = tm.get_batch(link)
                    if target is not None:
                        return target
            except Exception:  # noqa: BLE001, S110 — 연결 조회 실패 무시
                logger.debug("noqa: BLE001, S110 — 연결 조회 실패 무시", exc_info=True)
                pass
            curl = getattr(self.win, "base_anim_url", "") or ""
            if not curl:
                return None
            for b in list(tm._batches.values()):
                src = getattr(b, "source_url", "") or ""
                if same_target(src, curl):
                    return b
        except Exception:  # noqa: BLE001, S110 — 해소 실패 시 없음
            logger.debug("noqa: BLE001, S110 — 해소 실패 시 없음", exc_info=True)
            pass
        return None

    def _entry_anchor_ids(self) -> tuple[str | None, str | None]:
        """ENTRY 앵커 (삽입 L3, 노출 L1) — 배치 우선, 태스크 폴백."""
        try:
            from minint.ui.task_card_console import batch_line_id

            target = self._entry_target_batch()
            if target is not None:
                return (
                    batch_line_id(target.batch_id, 4),
                    batch_line_id(target.batch_id, 1),
                )
        except Exception:  # noqa: BLE001, S110 — 배치 해소 실패 시 태스크 폴백
            logger.debug("noqa: BLE001, S110 — 배치 해소 실패 시 태스크 폴백", exc_info=True)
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
            clear = getattr(getattr(self.win, "console", None), "clear_status_line", None)
            if callable(clear):
                clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
            pass
        try:
            _clear = getattr(self.win, "_clear_analysis_progress_slot", None)
            if callable(_clear):
                _clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
            pass
        from minint.media.variant import split_variant_dicts

        v_rows, a_rows = split_variant_dicts(data.get("variants"))
        platform_tag = self.win._platform_of_url() if hasattr(self.win, "_platform_of_url") else "YT"
        if not v_rows and not a_rows:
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
            self.win.update_ui_state()
            return

        from minint.ui.components.format_picker_overlay import FormatPickerController

        # [합성 결합표] 일반 모드면 파생 오디오는 표시에서 뺀다 —
        # V+A 한 파일이라 결합표가 진실이자 폭 예산이다. 오디오 모드는
        # 컨트롤러가 AUDIO 단일열로 그린다 (A-2).
        # [A-2] 오디오 전용 선택기 — AUDIO열만. 유튜브 라이브는 레코더가
        # 오디오 전용을 못 받으므로 표를 내지 않는다 (A-3 범위 밖).
        audio_only = bool(self.win.cfg.get("audio_only", False))
        if not audio_only:
            from minint.core.media import split_display_lists

            v_rows, a_rows = split_display_lists(v_rows, a_rows, False)
        if audio_only and platform_tag == "YOUTUBE":
            # [A-3] 판정 기준은 표의 대상 URL — 전역 분석 URL이 아닐 수 있다
            # (카드 목록 우선 오픈 시 다른 세대 URL이다).
            _kind_targets = getattr(self.win, "_pick_targets", None) or []
            _kind_first = getattr(_kind_targets[0], "url", _kind_targets[0]) if _kind_targets else ""
            kind = _media_kind_for_display(
                str(_kind_first or "") or self.win.base_anim_url or "",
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
                self.win.update_ui_state()
                return

        self.win.ctrl._set_picking(True)
        self.win.update_ui_state()

        # 포맷 선택 컨트롤러 생성 및 콘솔에 렌더링
        ctrl = FormatPickerController(variants=data.get("variants"), audio_only=audio_only)
        ctrl.set_console(self.win.console)
        # [카드 앵커] 카드 [fmt]면 해당 카드 4행 아래에 표를 끼운다.
        # 없으면(전역 Format 버튼) 끝 append — 기존 동작 유지.
        try:
            ctrl._anchor_component_id = self._pick_anchor_id()
        except Exception:  # noqa: BLE001, S110 — 앵커 실패 시 끝 append
            logger.debug("noqa: BLE001, S110 — 앵커 실패 시 끝 append", exc_info=True)
            pass
        # [카드 상단 고정] 오픈 시 카드 L1을 뷰포트 맨 위에 둔다 (목록이 아닌 카드부터).
        try:
            ctrl._reveal_component_id = self._pick_anchor_id(1)
        except Exception:  # noqa: BLE001, S110 — 노출 실패 시 표 상단 폴백
            logger.debug("noqa: BLE001, S110 — 노출 실패 시 표 상단 폴백", exc_info=True)
            pass
        ctrl.format_confirmed.connect(self._on_format_confirmed)
        ctrl.format_cancelled.connect(self._on_format_cancelled)
        self.win._format_picker_controller = ctrl
        # [세대 각인] 이 표가 어느 분석 세대 것인지 기록 — 카드·선택 혼합 방지.
        try:
            ctrl._data_seq = getattr(self.win, "_extracted_seq", 0)
        except Exception:  # noqa: BLE001, S110 — 각인 실패 무시
            logger.debug("noqa: BLE001, S110 — 각인 실패 무시", exc_info=True)
            pass
        self._install_pick_devices(ctrl)
        # [sav 표시] 단일 카드 [fmt]면 5슬롯을 [sav]로 — 닫힐 때 복원한다.
        try:
            _anchor = getattr(ctrl, "_anchor_component_id", None)
            if (_anchor and str(_anchor).startswith("card_")
                    and not str(_anchor).startswith("card_batch_")):
                _tid = str(_anchor)[len("card_"):].split("#l", 1)[0] or None
                if _tid and hasattr(self.win, "task_manager"):
                    from minint.ui.task_card_console import refresh_task_card

                    _t = self.win.task_manager.get_task(_tid)
                    if _t is not None:
                        refresh_task_card(self.win.console, _t, pick_open=True)
        except Exception:  # noqa: BLE001, S110 — 표시 실패 무시
            logger.debug("noqa: BLE001, S110 — 표시 실패 무시", exc_info=True)
            pass
        # [픽셀선] 수평선 기하를 오버레이에 건넨다 (스냅샷, 참조 없음).
        # 렌더 뒤에 읽어야 row_ids가 있다. 없으면(미렌더) 선 없음.
        # 닫을 때 치운다.
        try:
            _view = getattr(getattr(self.win, "console", None), "view", None)
            if _view is not None:
                try:
                    _view.picker_row_ids = list(
                        (ctrl.picker_rule_geometry() or {}).get("row_ids") or [])
                except Exception:  # noqa: BLE001, S110 — 기하 실패 무시
                    logger.debug("noqa: BLE001, S110 — 기하 실패 무시", exc_info=True)
                    pass
        except Exception:  # noqa: BLE001, S110 — 기하 전달 실패 무시
            logger.debug("noqa: BLE001, S110 — 기하 전달 실패 무시", exc_info=True)
            pass

    def _install_pick_devices(self, ctrl) -> None:
        """pick 입력 장치 설치 — 키 가로채기 + 클릭 + URL 잠금 + 포커스.

        포맷 표·ENTRY 표 공용. 키 라우팅만 컨트롤러 종류로 갈린다
        (ENTRY면 _on_entry_key). 해제는 _clear_pick_key_handler.
        """
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        if getattr(self.win, "action_bar", None) is not None:
            if isinstance(ctrl, EntryPickerController):
                self.win.action_bar.pick_key_handler = self._on_entry_key
            else:
                self.win.action_bar.pick_key_handler = self._on_pick_key
        # [전역 필터] 포커스가 버튼·콘솔 등에 있어도 키가 닿게 앱 단위로 설치.
        # 해제는 _clear_pick_key_handler. 중복 설치 방지 플래그.
        try:
            if not getattr(self.win, "_pick_filter_installed", False):
                QApplication.instance().installEventFilter(self.win)
                self.win._pick_filter_installed = True
        except Exception:  # noqa: BLE001, S110 — 설치 실패 시 기존 경로로
            logger.debug("noqa: BLE001, S110 — 설치 실패 시 기존 경로로", exc_info=True)
            pass
        # [pick 포커스 탈취] Tab을 누르기 전에는 url_input이 키를 삼킨다.
        # 표가 뜨면 URL을 잠그고(편집 불가) 포커스를 본체로 가져온다.
        # 해제(확정/취소/타임아웃)는 _clear_pick_key_handler가 담당한다.
        try:
            self.win.action_bar.url_input.setReadOnly(True)
            from PySide6.QtCore import Qt as _Qt

            self.win.setFocusPolicy(_Qt.FocusPolicy.StrongFocus)
            self.win.setFocus()
        except Exception:  # noqa: BLE001, S110 — 포커스 실패가 표를 막지 않음
            logger.debug("noqa: BLE001, S110 — 포커스 실패가 표를 막지 않음", exc_info=True)
            pass
        _view = getattr(getattr(self.win, "console", None), "view", None)
        if _view is not None:
            _view.pick_click_handler = self._on_pick_click
            try:
                _view.pick_entry_mode = isinstance(ctrl, EntryPickerController)
            except Exception:  # noqa: BLE001, S110 — 호버 모드 실패 무시
                logger.debug("noqa: BLE001, S110 — 호버 모드 실패 무시", exc_info=True)
                pass

        # 초기 렌더링
        ctrl.render_to_console()

    def _show_entry_menu(self, data) -> None:
        """ENTRY 선택 목록 오픈 — 플리·채널·txt 항목 체크리스트."""
        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        platform_tag = self.win._platform_of_url() if hasattr(self.win, "_platform_of_url") else "YT"
        raw_entries = data.get("entries") or []
        tab_url = getattr(self.win, "base_anim_url", "") or ""
        # [P10] 플리 행 시간 — 전개 멤버 합. 가져온 데이터 버리면 낭비.
        # 전달 payload 우선, 없으면 저장 분석분 (배치 표는 url 매칭이라 stale 무해).
        expanded = (data.get("expanded")
                    or ((getattr(self.win, "extracted_data", None) or {})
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
            _have = _entry_have_on_disk(self.win, e.get("url"))
            _badges = _entry_gate_badges(e)
            if _have and "HAVE" not in _badges:
                _badges = list(_badges) + ["HAVE"]
            built.append({"title": _entry_title(e),
                          "kind": kind,
                          "duration": dur, "url": e.get("url"),
                          "count": cnt,
                          "badges": _badges,
                          "have": _have,
                          "disabled": _entry_is_disabled(e)})
        entries = built
        if not entries:
            raw_log.raw(
                "anal",
                log_emitter.emit_error_standard(
                    "ANAL", platform_tag, "no entries for pick", ""),
                to_tui=True,
            )
            self.win.update_ui_state()
            return

        self.win.ctrl._set_picking(True)
        self.win.update_ui_state()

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
        # [HAVE] 보유분은 미체크 기본 (활성화 가능) + 빈 미니바 선시.
        # 소유 배치 확정분이 있으면 그 선택이 우선 (위 _checked).
        if _checked is None:
            try:
                _have_idx = {i for i, e in enumerate(entries)
                             if isinstance(e, dict) and e.get("have")}
                if _have_idx:
                    ctrl._checked = set(getattr(ctrl, "_checked", set())) - _have_idx
            except Exception:  # noqa: BLE001, S110 — 실패 시 전체선택 유지
                logger.debug("noqa: BLE001, S110 — 실패 시 전체선택 유지", exc_info=True)
                pass
        try:
            ctrl._progress = {str((e or {}).get("url") or ""): (0.0, "")
                             for e in entries if (e or {}).get("url")}
        except Exception:  # noqa: BLE001, S110 — 실패 시 컬럼 없음
            logger.debug("noqa: BLE001, S110 — 실패 시 컬럼 없음", exc_info=True)
            pass
        try:
            ctrl._expanded = dict(expanded)
        except Exception:  # noqa: BLE001, S110 — 보관 실패 무시
            logger.debug("noqa: BLE001, S110 — 보관 실패 무시", exc_info=True)
            pass
        ctrl.set_console(self.win.console)
        ctrl.entry_confirmed.connect(self._on_entry_confirmed)
        ctrl.entry_cancelled.connect(self._on_entry_cancelled)
        self.win._format_picker_controller = ctrl
        # [카드 앵커] 배치 [lst]이면 해당 카드 4행 아래에 표를 끼운다 —
        # 카드 상단 고정 노출과 짝. 앵커 없으면 끝 append + 표 상단 폴백.
        try:
            _anchor, _reveal = self._entry_anchor_ids()
            ctrl._anchor_component_id = _anchor
            ctrl._reveal_component_id = _reveal
        except Exception:  # noqa: BLE001, S110 — 앵커 실패 시 끝 append
            logger.debug("noqa: BLE001, S110 — 앵커 실패 시 끝 append", exc_info=True)
            pass
        try:
            ctrl._data_seq = getattr(self.win, "_extracted_seq", 0)
        except Exception:  # noqa: BLE001, S110 — 각인 실패 무시
            logger.debug("noqa: BLE001, S110 — 각인 실패 무시", exc_info=True)
            pass
        self._install_pick_devices(ctrl)
        ctrl.render_to_console()
        # [픽셀선] ENTRY 구분선 실선 기하 전달 (렌더 뒤 — row_ids 기록 후).
        # 스냅샷이라 참조 없음. 닫을 때 치운다.
        try:
            _view = getattr(getattr(self.win, "console", None), "view", None)
            if _view is not None:
                try:
                    _view.picker_row_ids = list(
                        (ctrl.picker_rule_geometry() or {}).get("row_ids") or [])
                except Exception:  # noqa: BLE001, S110 — 기하 실패 무시
                    logger.debug("noqa: BLE001, S110 — 기하 실패 무시", exc_info=True)
                    pass
        except Exception:  # noqa: BLE001, S110 — 기하 전달 실패 무시
            logger.debug("noqa: BLE001, S110 — 기하 전달 실패 무시", exc_info=True)
            pass
        # [sav 표시] 소유 배치 카드 6슬롯을 [sav]로 — 닫힐 때 복원한다.
        try:
            _tb = self._entry_target_batch()
            if _tb is not None and hasattr(self.win, "task_manager"):
                from minint.ui.task_card_console import refresh_batch_card

                refresh_batch_card(
                    self.win.console, _tb,
                    self.win.task_manager.batch_members(_tb.batch_id),
                    pick_open=True,
                )
        except Exception:  # noqa: BLE001, S110 — 표시 실패 무시
            logger.debug("noqa: BLE001, S110 — 표시 실패 무시", exc_info=True)
            pass

    def _on_entry_key(self, key, modifiers) -> None:
        """ENTRY 표 키 라우팅 — Space=전체토글, Enter=확정(다운로드 아님)."""
        from PySide6.QtCore import Qt

        ctrl = getattr(self.win, "_format_picker_controller", None)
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

    def _task_matching_url(self, url: str):
        """URL 매칭 태스크 — 카드 경로 공용 (부분일치 허용, 빈 URL 제외)."""
        win = self.win
        if not url or not hasattr(win, "task_manager"):
            return None
        for t in win.task_manager.list_tasks():
            if not t.url:
                continue
            if same_target(t.url, url):
                return t
        return None

    def _note_spec_owner_for_url(self, url: str | None) -> None:
        """확정줄 소유 태스크 기록 — [x] 때 함께 치운다 (고아 방지)."""
        win = self.win
        try:
            if not url or not hasattr(win, "_task_matching_url"):
                return
            t = win._task_matching_url(str(url))
            if t is None:
                return
            win._spec_owner = (
                win._spec_component_id(), "task", t.task_id)
        except Exception:  # noqa: BLE001, S110 — 추적 실패 무시
            logger.debug("noqa: BLE001, S110 — 추적 실패 무시", exc_info=True)
            pass

    def _remove_owned_spec_line(self, kind: str, ref: str | None) -> None:
        """소유 확정줄 제거 — 현 세대 것이고 주인이 맞을 때만."""
        win = self.win
        try:
            owner = getattr(win, "_spec_owner", None)
            if not owner or len(owner) != 3:
                return
            spec_id, okind, oref = owner
            if okind != kind or oref != ref:
                return
            if spec_id != win._spec_component_id():
                return
            remove = getattr(getattr(win, "console", None),
                             "remove_component", None)
            if callable(remove):
                remove(spec_id)
            win._spec_owner = None
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
            pass

    def _refresh_pick_spec(self) -> None:
        """pick 표 선택을 분석 카드 2행+태스크 카드에 실시간 반영한다 (동일 세대만)."""
        win = self.win
        ctrl = getattr(win, "_format_picker_controller", None)
        if ctrl is None:
            return
        if getattr(ctrl, "_data_seq", None) != getattr(win, "_extracted_seq", None):
            return
        try:
            platform_tag = win._platform_of_url() if hasattr(win, "_platform_of_url") else "YT"
            v_id = getattr(ctrl, "selected_video_id", "")
            a_id = getattr(ctrl, "selected_audio_id", "")
            # (delegate 경유 — fake override와 prod 동일 경로)
            win._replace_analysis_stream_spec(v_id, a_id, platform_tag)
            sync = getattr(win, "_sync_pick_ids_to_tasks", None)
            if callable(sync):
                sync(v_id, a_id)
            try:
                _note = getattr(win, "_note_spec_owner_for_url", None)
                if callable(_note):
                    _note(win._pick_ctrl._pick_first_url())
            except Exception:  # noqa: BLE001, S110 — 추적 실패 무시
                logger.debug("noqa: BLE001, S110 — 추적 실패 무시", exc_info=True)
                pass
        except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패가 선택을 막지 않음
            logger.debug("noqa: BLE001, S110 — 카드 갱신 실패가 선택을 막지 않음", exc_info=True)
            pass

    def _spec_component_id(self) -> str:
        """분석 카드 2행의 component_id — 세대별 분리.

        카드가 분석마다 새 엔트리로 쌓이는데 ID가 고정이라 replace가
        첫 번째(옛 세대) 카드를 덮었다. 세대 접미사로 현 세대만 갱신된다.
        """
        win = self.win
        return f"analysis-stream-spec-{getattr(win, '_extracted_seq', 0) or 0}"

    def _replace_analysis_stream_spec(self, v_id: str, a_id: str, platform_tag: str) -> None:
        win = self.win
        """구 2줄 분석 카드 2행 제자리 갱신 — 슬롯이 있을 때만 (ENTRY 확정줄 공용).

        [v4.0.0 카드 단일화] 분석 카드 신규 발행은 stop_analysis_anim이
        끊었으므로, 옛 슬롯이 없으면 조용히 끝낸다. 피커 이동·확정의
        시각 반영은 태스크 카드(_sync_pick_ids_to_tasks)가 맡는다.
        ENTRY 확정 요약줄이 같은 슬롯을 재사용하므로 replace 시도는 둔다.
        """
        data = win.extracted_data or {}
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
            replace_component(win._spec_component_id(), display, spans=full_spans)

    def _split_batch_lines(self, raw: str) -> list:
        """배치 입력 줄 분해 — 유효 URL만, 무효는 조용히 제거 (ENTRY-4).

        parse_targets는 한 줄이라도 비URL이면 전체를 거부하는데, txt·붙여넣기
        배치는 어중간한 줄이 섞이는 게 정상이라 여기서 먼저 건진다.
        전량 무효면 [] (조용히 귀환 — 빨간 줄 없음).
        """
        import os as _os

        from minint.control.controller import _is_valid_url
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

    def _refresh_batch_live(self, batch_id: str) -> bool:
        win = self.win
        """생방송 배치 갱신 — [sav]/[lst] 보존 (틱이 표를 덮지 않는다).

        틱·일시중지·재시도 경로가 pick_open 기본값(False)으로 고치면
        열린 표와 버튼 행이 어긋나 클릭이 죽는다 (실측). 소유 배치의
        표 상태를 읽어 그대로 다시 그린다.
        """
        try:
            tm = getattr(win, "task_manager", None)
            if tm is None:
                return False
            batch = tm.get_batch(batch_id)
            if batch is None:
                return False
            from minint.ui.task_card_console import refresh_batch_card

            refresh_batch_card(
                win.console, batch, tm.batch_members(batch_id),
                pick_open=self._batch_pick_open(batch_id),
            )
            return True
        except Exception:  # noqa: BLE001 — 갱신 실패 무시
            return False

    def _batch_for_source_url(self, url: str):
        win = self.win
        """입력 URL의 소유 목록 배치 — Start 확장용 (playlist/page만).

        원 URL 단일 호출은 카드 추적·멤버 재시도를 우회한다 (실측:
        플레이리스트 원 URL 기동이 배치 카드를 영원히 얼림). entries가
        있는 배치만 반환한다. 없으면 None (기존 단일 경로).
        """
        try:
            tm = getattr(win, "task_manager", None)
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
            logger.debug("noqa: BLE001, S110 — 조회 실패 시 없음", exc_info=True)
            pass
        return None

    def refresh_analysis_card(self):
        """설정(audio_only) 토글 시 재렌더 — IDLE+분석済み 한정.

        [v4.0.0 카드 단일화] 구 2줄 분석 카드는 발행하지 않으므로 이 경로는
        조용히 끝난다 (신규 TUI 줄을 만들지 않는다). 토글의 실제 효과는
        이후 분석·다운로드에 반영된다. 호출부(설정 다이얼로그 게이트)가
        IDLE을 보증한다. 여기서도 분석 데이터 유무만 본다 — 상태 판정은
        게이트가 소유한다. 저장된 선택이 현 URL 것이면 그것을, 아니면
        선두 포맷으로 그린다.
        """
        win = self.win
        data = getattr(win, "extracted_data", None) or {}
        from minint.media.variant import split_variant_dicts

        v_rows, a_rows = split_variant_dicts(data.get("variants"))
        if v_rows or a_rows:
            url = getattr(win, "base_anim_url", "") or ""
            v_id, a_id = self._start_ids_for([url]) if url else ("auto", "auto")
            if (not v_id or v_id == "auto") and v_rows:
                v_id = str(v_rows[0].get("format_id") or v_rows[0].get("id") or "")
            if (not a_id or a_id == "auto") and a_rows:
                a_id = str(a_rows[0].get("format_id") or a_rows[0].get("id") or "")
            if v_id or a_id:
                platform_tag = win._platform_of_url() if hasattr(win, "_platform_of_url") else "YT"
                win._replace_analysis_stream_spec(v_id, a_id, platform_tag)
        self.sync_audio_mode()

    def sync_audio_mode(self) -> int:
        """READY 카드 오디오 모드 실시간 연동 — 설정 토글 즉시 반영.

        `task.info.audio_only`를 현 cfg로 맞추고 READY 카드(단일·배치)를
        제자리 갱신. 선택 ID는 유지 (표시는 모드대로, 복귀 시 복원).
        진행·완료분은 손대지 않는다. 갱신 카드 수 반환.
        """
        win = self.win
        try:
            tm = getattr(win, "task_manager", None)
            console = getattr(win, "console", None)
            if tm is None or console is None:
                return 0
            from minint.core.task_model import TaskState
            from minint.ui.task_card_console import (
                refresh_batch_card,
                refresh_task_card,
            )

            _ao = bool((getattr(win, "cfg", None) or {}).get("audio_only", False))
            n = 0
            _done_batches: set = set()
            for t in tm.list_tasks():
                if t.state != TaskState.READY:
                    continue
                try:
                    info = getattr(t, "info", None)
                    if not isinstance(info, dict):
                        continue
                    if bool(info.get("audio_only", False)) == _ao:
                        continue
                    info["audio_only"] = _ao
                except Exception:  # noqa: BLE001 — 플래그 실패 시 건너뜀
                    continue
                try:
                    b = tm.batch_of_task(t.task_id)
                except Exception:  # noqa: BLE001 — 조회 실패 시 단독 취급
                    b = None
                try:
                    if b is not None and b.batch_id not in _done_batches:
                        _done_batches.add(b.batch_id)
                        refresh_batch_card(
                            console, b, tm.batch_members(b.batch_id),
                            pick_open=self._batch_pick_open(b.batch_id))
                    elif b is None:
                        refresh_task_card(console, t)
                    n += 1
                except Exception:  # noqa: BLE001, S110 — 카드 실패 무시
                    logger.debug("noqa: BLE001, S110 — 카드 실패 무시", exc_info=True)
                    pass
            return n
        except Exception:  # noqa: BLE001 — 동기 실패 무시
            return 0

    def _refresh_entry_spec(self) -> None:
        """ENTRY 체크를 소유 배치 selected에 반영하고 카드 L2를 다시 그린다.

        표 체크 → 평탄 URL → 배치 selected → `▪ N · M selected · 시간`.
        확정(enqueue·닫기)은 [sav]/Enter 때만 — 여기는 미리보기 갱신뿐이다.
        """
        try:
            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
            )

            ctrl = getattr(self.win, "_format_picker_controller", None)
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
                    or ((getattr(self.win, "extracted_data", None) or {})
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
            tm = getattr(self.win, "task_manager", None)
            if tm is None:
                return
            _target = None
            try:
                _link = getattr(self.win, "_entry_batch_id", None)
                if _link is not None:
                    _target = tm.get_batch(_link)
            except Exception:  # noqa: BLE001 — 연결 조회 실패 무시
                _target = None
            if _target is None:
                _curl = getattr(self.win, "base_anim_url", "") or ""
                for _b in list(tm._batches.values()):
                    _src = getattr(_b, "source_url", "") or ""
                    if _src and _curl and same_target(_src, _curl):
                        _target = _b
                        break
            if _target is None:
                return
            _target.selected = list(durls)
            from minint.ui.task_card_console import refresh_batch_card

            refresh_batch_card(
                self.win.console, _target,
                tm.batch_members(_target.batch_id),
                pick_open=self._batch_pick_open(_target.batch_id),
            )
        except Exception:  # noqa: BLE001, S110 — 미리보기 실패가 선택을 막지 않음
            logger.debug("noqa: BLE001, S110 — 미리보기 실패가 선택을 막지 않음", exc_info=True)
            pass

    def _on_entry_confirmed(self, entries: list) -> None:
        """ENTRY 확정 — 저장만, 다운로드는 Start가 (U21과 동일)."""
        ctrl = getattr(self.win, "_format_picker_controller", None)
        self._close_pick()
        urls = [e.get("url") for e in (entries or []) if e.get("url")]
        if not urls:
            self.win.update_ui_state()
            return
        # [T1] 다운로드는 비디오 단위 — 플리는 확정 시점 전개분으로 펼친다.
        # 분석 세대가 확정분을 보증하므로 Start 때 재전개(43요청)가 불필요하고,
        # 타겟별 바 리셋·n/145 분모·플리별 폴더가 덩달아 맞는다. 전개 실패분은
        # 플리 URL로 폴백 (noplaylist 단일 수신, 구 동작).
        # [표 출처 우선] 표를 만들 때 쓴 전개표가 진실 — 확정 사이
        # extracted_data가 바뀌어도(재분석 등) 선택이 증발하지 않는다.
        _exp = (dict(getattr(ctrl, "_expanded", None) or {})
                or ((getattr(self.win, "extracted_data", None) or {})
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
            # [중복 제거] 플리 전개+직접 선택이 같은 영상을 두 번 넣는다 —
            # 순서 유지 dedup (아카이브 스킵줄 중복 방지).
            try:
                _seen = set()
                _uniq = []
                for _u in durls:
                    if _u not in _seen:
                        _seen.add(_u)
                        _uniq.append(_u)
                durls = _uniq
            except Exception:  # noqa: BLE001, S110 — dedup 실패 시 원본 유지
                logger.debug("noqa: BLE001, S110 — dedup 실패 시 원본 유지", exc_info=True)
                pass
            try:
                _source = self.win.action_bar.url_input.text().strip()
            except Exception:  # noqa: BLE001 — 읽기 실패는 분석 URL로 폴백
                _source = getattr(self.win, "base_anim_url", "")
            self.win._confirmed_entries = {
                "seq": getattr(self.win, "_extracted_seq", 0),
                "source": _source,
                "urls": urls,
                "download_urls": durls,
            }
        except Exception:  # noqa: BLE001, S110 — 저장 실패가 확정을 막지 않음
            logger.debug("noqa: BLE001, S110 — 저장 실패가 확정을 막지 않음", exc_info=True)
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
                    self.win._confirmed_entries["video_total"] = vids
                except Exception:  # noqa: BLE001, S110 — 저장 실패 무시
                    logger.debug("noqa: BLE001, S110 — 저장 실패 무시", exc_info=True)
                    pass
        except Exception:  # noqa: BLE001, S110 — 계산 실패가 확정을 막지 않음
            logger.debug("noqa: BLE001, S110 — 계산 실패가 확정을 막지 않음", exc_info=True)
            pass
        # [TaskCard 팬아웃] 확정 URL을 태스크로 등록 — 배치·플리·페이지
        # 선택분이 카드 큐에 안착한다. 제목은 아는 것만 (빈 제목은 URL 폴백).
        # 종류는 탭 확정(shorts)만 단언하고 나머지는 표시 SSOT에 맡긴다.
        # [S3] 목록 카드 selected 반영 — 분자·duration 동적 연동.
        try:
            if durls and hasattr(self.win, "enqueue_urls_to_task_manager"):
                _titles = {}
                _kinds = {}
                for e in (entries or []):
                    _u = (e.get("url") or "").strip()
                    _t = (e.get("title") or "").strip()
                    if _u and _t:
                        _titles[_u] = _t
                    if _u and str(e.get("kind") or "") == "shorts":
                        _kinds[_u] = "shorts"
                for _t in self.win.enqueue_urls_to_task_manager(durls):
                    if not _t.title and _t.url in _titles:
                        _t.title = _titles[_t.url]
                    if not _t.kind and _t.url in _kinds:
                        _t.kind = _kinds[_t.url]
        except Exception:  # noqa: BLE001, S110 — 등록 실패가 확정을 막지 않음
            logger.debug("noqa: BLE001, S110 — 등록 실패가 확정을 막지 않음", exc_info=True)
            pass
        # [S3] 확정 선택을 목록 배치에 반영 — 분자·duration 동적 연동.
        # ENTRY를 배치 [lst]에서 열었으면 그 배치, 아니면 base 분석 URL의
        # source_url 배치를 찾아 selected(평탄 URL)를 쓴다.
        try:
            if hasattr(self.win, "task_manager"):
                from minint.ui.task_card_console import refresh_batch_card

                _sel_urls = [str(u or "") for u in (durls or []) if u]
                _target = None
                try:
                    _link = getattr(self.win, "_entry_batch_id", None)
                    if _link is not None:
                        _target = self.win.task_manager.get_batch(_link)
                except Exception:  # noqa: BLE001 — 연결 조회 실패 무시
                    _target = None
                if _target is None:
                    _curl = getattr(self.win, "base_anim_url", "") or ""
                    for _b in list(self.win.task_manager._batches.values()):
                        _src = getattr(_b, "source_url", "") or ""
                        if not _src or not _curl:
                            continue
                        if same_target(_src, _curl):
                            _target = _b
                            break
                if _target is not None:
                    try:
                        _target.selected = list(_sel_urls)
                    except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                        logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
                        pass
                    try:
                        refresh_batch_card(
                            self.win.console, _target,
                            self.win.task_manager.batch_members(_target.batch_id),
                            pick_open=self._batch_pick_open(_target.batch_id),
                        )
                    except Exception:  # noqa: BLE001, S110 — 갱신 실패 무시
                        logger.debug("noqa: BLE001, S110 — 갱신 실패 무시", exc_info=True)
                        pass
        except Exception:  # noqa: BLE001, S110 — 반영 실패가 확정을 막지 않음
            logger.debug("noqa: BLE001, S110 — 반영 실패가 확정을 막지 않음", exc_info=True)
            pass
        self.win.update_ui_state()

    def _on_entry_cancelled(self) -> None:
        """ENTRY 망각 — 확정분 파기, 다음 오픈은 전체선택."""
        try:
            self.win._confirmed_entries = None
        except Exception:  # noqa: BLE001, S110 — 무시
            logger.debug("noqa: BLE001, S110 — 무시", exc_info=True)
            pass
        try:
            self.win._entry_batch_id = None
        except Exception:  # noqa: BLE001, S110 — 무시
            logger.debug("noqa: BLE001, S110 — 무시", exc_info=True)
            pass
        self._close_pick()
        self.win.update_ui_state()

    def _on_pick_click(self, pos) -> bool:
        """pick 표 클릭 — 행+좌우를 선택에 반영한다."""
        ctrl = getattr(self.win, "_format_picker_controller", None)
        view = getattr(getattr(self.win, "console", None), "view", None)
        if ctrl is None or view is None:
            return False
        try:
            _idx, row = view._row_at(pos)
            if row is None:
                return False
            ri = row.row_id if row.verbatim else None
            if ri is None:
                return False
            col = view._col_at(row, pos.x() if hasattr(pos, "x") else 0)
            from minint.ui.components.format_picker_overlay import (
                EntryPickerController,
            )

            if isinstance(ctrl, EntryPickerController):
                # ENTRY: 체크박스 범위([•] 3칸, 블록 2~4)만 토글.
                # 줄 통째 히트박스면 제목 클릭 실수로 선택이 뒤집힌다.
                # 범위 밖 클릭은 포커스만 옮긴다.
                in_box = 2 <= col < 5
                if ri == "all":
                    try:
                        ctrl.focus_index = -1
                    except Exception:  # noqa: BLE001, S110 — 포커스 실패 무시
                        logger.debug("noqa: BLE001, S110 — 포커스 실패 무시", exc_info=True)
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
                self.win._refresh_pick_spec()
                return True
            if getattr(ctrl, "_audio_only", False):
                # [A-2] 단일열이라 좌우 구분 없음 — 행 클릭은 오디오 선택.
                rows = ctrl.audio_rows
                if ri >= len(rows):
                    return False
                ctrl.audio_index = ri
                ctrl.sync_selection()
                self.win._refresh_pick_spec()
                return True
            audio_start = picker_audio_start(ctrl.video_rows, ctrl.audio_rows)
            if col >= audio_start:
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
            self.win._refresh_pick_spec()
            return True
        except Exception:  # noqa: BLE001 — 클릭 실패는 기본 동작으로
            return False

    def _on_pick_key(self, key, modifiers) -> None:
        """pick 표 표시 중 url_input 키 가로채기 — 컨트롤러로 라우팅."""
        from PySide6.QtCore import Qt

        from minint.ui.components.format_picker_overlay import (
            EntryPickerController,
        )

        ctrl = getattr(self.win, "_format_picker_controller", None)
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
        self.win._refresh_pick_spec()

    def _pick_first_url(self) -> str:
        """픽 대상 선두 URL — _pick_targets 우선, 없으면 현 분석/입력 URL."""
        targets = getattr(self.win, "_pick_targets", None) or []
        if targets:
            first = getattr(targets[0], "url", targets[0])
            if first:
                return str(first)
        base = getattr(self.win, "base_anim_url", "") or ""
        if base:
            return str(base)
        try:
            url = self.win.action_bar.url_input.text().strip()
        except Exception:  # noqa: BLE001 — 입력창 접근 실패 시 빈값
            url = ""
        return str(url or "")

    def _sync_pick_ids_to_tasks(self, v_id: str, a_id: str, first_url: str = "") -> None:
        """픽 ID를 매칭 태스크·배치에 기록하고 카드를 갱신한다 (확정/실시간 공용)."""
        if not first_url:
            pick_first = getattr(self.win, "_pick_first_url", None)
            if callable(pick_first):
                first_url = pick_first()
            else:  # 최소 계약 테스트용 SimpleNamespace 호환 — 타깃 직접 해석
                targets = getattr(self.win, "_pick_targets", None) or []
                if targets:
                    first_url = str(getattr(targets[0], "url", targets[0]) or "")
        if not first_url or not hasattr(self.win, "task_manager"):
            return
        try:
            from minint.ui.task_card_text import _resolve_pick_ids
        except Exception:  # noqa: BLE001 — 임포트 실패 시 원값
            _resolve_pick_ids = None
        for t in self.win.task_manager.list_tasks():
            if not t.url:
                continue
            if same_target(t.url, first_url):
                if _resolve_pick_ids is not None:
                    try:
                        from minint.media.variant import split_variant_dicts

                        _rv, _ra = _resolve_pick_ids(
                            *split_variant_dicts(t.variants), v_id, a_id
                        )
                    except Exception:  # noqa: BLE001 — 분해 실패 시 원값
                        _rv, _ra = v_id, a_id
                else:
                    _rv, _ra = v_id, a_id
                t.selected_v_id = _rv
                t.selected_a_id = _ra
                try:
                    from minint.ui.task_card_console import refresh_task_card

                    refresh_task_card(self.win.console, t,
                                        pick_open=self._task_pick_open(t.task_id))
                except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                    logger.debug("noqa: BLE001, S110 — 카드 갱신 실패 무시", exc_info=True)
                    pass
        try:
            from minint.ui.task_card_console import refresh_batch_card

            seen: set = set()
            for t in self.win.task_manager.list_tasks():
                batch = self.win.task_manager.batch_of_task(t.task_id)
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
                    members = self.win.task_manager.batch_members(batch.batch_id)
                    for m in members:
                        if _resolve_pick_ids is not None:
                            try:
                                from minint.media.variant import split_variant_dicts

                                _mrv, _mra = _resolve_pick_ids(
                                    *split_variant_dicts(m.variants), v_id, a_id
                                )
                            except Exception:  # noqa: BLE001 — 분해 실패 시 원값
                                _mrv, _mra = v_id, a_id
                        else:
                            _mrv, _mra = v_id, a_id
                        m.selected_v_id = _mrv
                        m.selected_a_id = _mra
                    refresh_batch_card(
                        self.win.console, batch, members,
                        pick_open=self._batch_pick_open(batch.batch_id),
                    )
        except Exception:  # noqa: BLE001, S110 — 배치 갱신 실패 무시
            logger.debug("noqa: BLE001, S110 — 배치 갱신 실패 무시", exc_info=True)
            pass

    def _clear_pick_key_handler(self) -> None:
        """pick 입력 장치 해제 — 키 가로채기 + 클릭 + URL 잠금 해제 + 본체 포커스."""
        if getattr(self.win, "action_bar", None) is not None:
            self.win.action_bar.pick_key_handler = None
            try:
                self.win.action_bar.url_input.setReadOnly(False)
                self.win.action_bar.url_input.deselect()
            except Exception:  # noqa: BLE001, S110 — 복원 실패 무시
                logger.debug("noqa: BLE001, S110 — 복원 실패 무시", exc_info=True)
                pass
        try:
            self.win.setFocus()
        except Exception:  # noqa: BLE001, S110 — 포커스 이동 실패 무시
            logger.debug("noqa: BLE001, S110 — 포커스 이동 실패 무시", exc_info=True)
            pass
        try:
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self.win)
        except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
            logger.debug("noqa: BLE001, S110 — 해제 실패 무시", exc_info=True)
            pass
        try:
            self.win._pick_filter_installed = False
        except Exception:  # noqa: BLE001, S110 — 무시
            logger.debug("noqa: BLE001, S110 — 무시", exc_info=True)
            pass
        _view = getattr(getattr(self.win, "console", None), "view", None)
        if _view is not None:
            try:
                _view.pick_click_handler = None
                _view.pick_entry_mode = False
                _view.picker_row_ids = None
            except Exception:  # noqa: BLE001, S110 — 해제 실패 무시
                logger.debug("noqa: BLE001, S110 — 해제 실패 무시", exc_info=True)
                pass

    def _start_ids_for(self, targets):
        """Start 시 포맷 ID — Select 저장 선택이 같은 URL이면 그것을 쓴다.

        [U21] Select는 선택일 뿐 다운로드가 아니다. 확정은 여기서
        읽을 수 있게 보관만 하고, Start를 눌러야 내려받는다.
        URL이 바뀌면 저장은 무시하고 auto (엉뚱한 ID 매칭 금지).
        """
        pick = getattr(self.win, "_picked_format", None) or {}
        if not pick:
            return ("auto", "auto")
        first = getattr(targets[0], "url", targets[0]) if targets else ""
        if pick.get("url") and first and pick["url"] != first:
            return ("auto", "auto")
        return (pick.get("v") or "auto", pick.get("a") or "auto")

    def _on_format_confirmed(self, v_id: str, a_id: str) -> None:
        targets = getattr(self.win, "_pick_targets", None)
        if not targets and hasattr(self.win, "action_bar"):
            url = self.win.action_bar.url_input.text().strip()
            if url:
                targets = [url]
        # [실측 수정 3] 뒷정리는 단일 종료점 — targets를 먼저 읽는다.
        self._close_pick()

        platform_tag = self.win._platform_of_url() if hasattr(self.win, "_platform_of_url") else "YT"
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
                self.win._picked_format = {
                    "url": first_url, "v": v_id, "a": a_id}
            except Exception:  # noqa: BLE001, S110 — 저장 실패가 확정을 막지 않음
                logger.debug("noqa: BLE001, S110 — 저장 실패가 확정을 막지 않음", exc_info=True)
                pass
        # [TaskCard] 확정 포맷을 매칭 태스크에 기록 — 실시간(_refresh_pick_spec)과
        # 같은 헬퍼로. 렌더러가 선택 포맷에서 해상도·코덱·ID를 도출하므로 L2가 따라간다.
        # 최소 계약 테스트(SimpleNamespace) 호환 — 헬퍼 없으면 저장까지만 수행.
        sync = getattr(self.win, "_sync_pick_ids_to_tasks", None)
        if callable(sync):
            sync(v_id, a_id, first_url)
        # [고아 추적] 확정줄 소유 태스크 — [x] 때 함께 치운다.
        try:
            _note = getattr(self.win, "_note_spec_owner_for_url", None)
            if callable(_note):
                _note(first_url)
        except Exception:  # noqa: BLE001, S110 — 추적 실패 무시
            logger.debug("noqa: BLE001, S110 — 추적 실패 무시", exc_info=True)
            pass
        self.win.update_ui_state()

    def _on_format_cancelled(self) -> None:
        # [실측 수정 3] 뒷정리는 단일 종료점.
        self._close_pick()
        platform_tag = self.win._platform_of_url() if hasattr(self.win, "_platform_of_url") else "YT"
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
        self.win.update_ui_state()

    def _submit_pick(self):
        ctrl = getattr(self.win, "_format_picker_controller", None)
        if ctrl is not None:
            ctrl.on_enter()
            return
        self.win.ctrl._set_picking(False)

    def _cancel_pick(self):
        ctrl = getattr(self.win, "_format_picker_controller", None)
        if ctrl is not None:
            ctrl.on_escape()
            return
        self._on_format_cancelled()
