"""concise_render — TUI concise 렌더 디스패치 (Seam G-RENDER).

이벤트 → TaskManager 흡수 + 카드 갱신, 미귀속만 log_mirror 인쇄.
MainWindow에는 위임 껍데기만 (Qt 슬롯 바인딩·테스트 호환).
"""
from __future__ import annotations

from typing import Any


class ConciseRenderService:
    """concise 렌더 소유 — 합성 (win 참조)."""

    def __init__(self, win: Any) -> None:
        self.win = win

    def render_concise(self, event, is_status=False, is_error=False):
        win = self.win
        from minint.ui import log_mirror as _lm

        # [HUD-HEAL] 치유 중 DEPS 진행은 HUD 바로 흡수 (별도 줄 금지).
        try:
            _cid = str(getattr(event, "component_id", None) or "")
            if (_cid.startswith("deps_") and bool(getattr(event, "is_progress", False))
                    and getattr(getattr(win, "console", None), "_buffer", None) is not None
                    and any(e.get("component_id") == "dep-heal-hud"
                            for e in win.console._buffer)):
                coord = getattr(win, "analyze_coord", None)
                if coord is not None and hasattr(coord, "update_heal_hud"):
                    coord.update_heal_hud(
                        pct=float(getattr(event, "pct", 0.0) or 0.0),
                        speed=str(getattr(event, "speed", "") or ""),
                        nm=str(getattr(event, "nm", "") or ""))
                return None
        except Exception:  # noqa: BLE001, S110 — HUD 흡수 실패 시 기존 경로
            logger.debug("noqa: BLE001, S110 — HUD 흡수 실패 시 기존 경로", exc_info=True)
            pass

        # [TaskCard 단일 진실] 태스크 슬롯 귀속 이벤트는 상태로 흡수하고
        # TUI 인쇄를 건너뛴다 — 카드는 상태에서 다시 그린다. F12·파일
        # 경로(_mirror_event_full)는 별도라 증거가 보존된다.
        # epoch 슬롯(구 경로)은 그대로 인쇄한다.
        if (hasattr(win, "task_manager")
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
            _sk_task = win.task_manager.absorb_skip(_sk_tid) \
                if _sk_tid is not None else None
            if _sk_task is not None:
                try:
                    _sk_batch = win.task_manager.batch_of_task(_sk_tid)
                    if _sk_batch is not None:
                        refresh_batch_card(
                            win.console, _sk_batch,
                            win.task_manager.batch_members(_sk_batch.batch_id),
                            pick_open=win._pick_ctrl._batch_pick_open(_sk_batch.batch_id),
                        )
                        try:
                            win._pick_ctrl.refresh_entry_minibar(
                                _sk_batch, win.task_manager.batch_members(_sk_batch.batch_id))
                        except Exception:  # noqa: BLE001, S110 — 미니바 실패 무시
                            logger.debug("noqa: BLE001, S110 — 미니바 실패 무시", exc_info=True)
                            pass
                    else:
                        refresh_task_card(win.console, _sk_task,
                                        pick_open=win._pick_ctrl._task_pick_open(_sk_task.task_id))
                except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                    logger.debug("noqa: BLE001, S110 — 카드 갱신 실패 무시", exc_info=True)
                    pass
                return None
        if (hasattr(win, "task_manager")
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
            _dn_task = win.task_manager.absorb_done(
                _dn_tid,
                media_ref=str(getattr(event, "media_ref", None) or ""),
            ) if _dn_tid is not None else None
            if _dn_task is not None:
                try:
                    _dn_batch = win.task_manager.batch_of_task(_dn_tid)
                    if _dn_batch is not None:
                        refresh_batch_card(
                            win.console, _dn_batch,
                            win.task_manager.batch_members(_dn_batch.batch_id),
                            pick_open=win._pick_ctrl._batch_pick_open(_dn_batch.batch_id),
                        )
                        try:
                            win._pick_ctrl.refresh_entry_minibar(
                                _dn_batch, win.task_manager.batch_members(_dn_batch.batch_id))
                        except Exception:  # noqa: BLE001, S110 — 미니바 실패 무시
                            logger.debug("noqa: BLE001, S110 — 미니바 실패 무시", exc_info=True)
                            pass
                    else:
                        refresh_task_card(win.console, _dn_task,
                                        pick_open=win._pick_ctrl._task_pick_open(_dn_task.task_id))
                except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                    logger.debug("noqa: BLE001, S110 — 카드 갱신 실패 무시", exc_info=True)
                    pass
                return None
        if (hasattr(win, "task_manager")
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
            try:
                _fl_code = str(getattr(event, "error_code", "") or "")
            except Exception:  # noqa: BLE001 — 코드 조회 실패 무시
                _fl_code = ""
            _fl_task = win.task_manager.absorb_fail(
                _fl_tid, msg=str(getattr(event, "msg", "") or ""),
                error_code=_fl_code,
            ) if _fl_tid is not None else None
            if _fl_task is not None:
                try:
                    _fl_batch = win.task_manager.batch_of_task(_fl_tid)
                    if _fl_batch is not None:
                        refresh_batch_card(
                            win.console, _fl_batch,
                            win.task_manager.batch_members(_fl_batch.batch_id),
                            pick_open=win._pick_ctrl._batch_pick_open(_fl_batch.batch_id),
                        )
                        try:
                            win._pick_ctrl.refresh_entry_minibar(
                                _fl_batch, win.task_manager.batch_members(_fl_batch.batch_id))
                        except Exception:  # noqa: BLE001, S110 — 미니바 실패 무시
                            logger.debug("noqa: BLE001, S110 — 미니바 실패 무시", exc_info=True)
                            pass
                    else:
                        refresh_task_card(win.console, _fl_task,
                                        pick_open=win._pick_ctrl._task_pick_open(_fl_task.task_id))
                except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                    logger.debug("noqa: BLE001, S110 — 카드 갱신 실패 무시", exc_info=True)
                    pass
                return None
        if hasattr(win, "task_manager") and getattr(event, "is_progress", False):
            from minint.ui.task_card_console import (
                batch_id_from_slot,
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
                        getattr(getattr(win, "ctrl", None), "analyzing", False)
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
                        win._analysis_tick_nm = (_pn, _pm)
                except Exception:  # noqa: BLE001, S110 — 보관 실패 무시
                    logger.debug("noqa: BLE001, S110 — 보관 실패 무시", exc_info=True)
                    pass
            # [T-3 좀비 틱 차단] TXT enrich 틱은 드라이버 활성 배치 것만 받는다.
            _tcid = str(getattr(event, "component_id", None) or "")
            if _tcid.startswith("txt-progress#"):
                try:
                    _tactive = _tcid.split("#", 1)[1] in getattr(
                        win, "_txt_enrich_active", set())
                except Exception:  # noqa: BLE001 — 조회 실패 시 통과(안전측)
                    _tactive = True
                if not _tactive:
                    return None
            cid = getattr(event, "component_id", None)
            tid = task_id_from_slot(cid)
            if tid is not None:
                task = win.task_manager.get_task(tid)
                if task is None:
                    return _lm.render_concise(win, event, is_status, is_error)
                pct = getattr(event, "pct", None)
                if pct is not None:
                    _abs = win.task_manager.absorb_tick_progress(
                        tid, pct=float(pct),
                        title=str(getattr(event, "title", "") or "").strip(),
                        speed=str(getattr(event, "speed", "") or ""),
                    )
                    if _abs is None:
                        return _lm.render_concise(win, event, is_status, is_error)
                    task, title_arrived = _abs
                    try:
                        batch = win.task_manager.batch_of_task(tid)
                        if batch is not None:
                            _members = win.task_manager.batch_members(batch.batch_id)
                            refresh_batch_card(
                                win.console,
                                batch,
                                _members,
                                pick_open=win._pick_ctrl._batch_pick_open(batch.batch_id),
                            )
                            try:
                                win._pick_ctrl.refresh_entry_minibar(batch, _members)
                            except Exception:  # noqa: BLE001, S110 — 미니바 실패 무시
                                logger.debug("noqa: BLE001, S110 — 미니바 실패 무시", exc_info=True)
                                pass
                        elif title_arrived:
                            refresh_task_card(
                                win.console, task,
                                pick_open=win._pick_ctrl._task_pick_open(task.task_id),
                            )
                        else:
                            update_task_bar(
                                win.console, task,
                                pick_open=win._pick_ctrl._task_pick_open(task.task_id))
                    except Exception:  # noqa: BLE001, S110 — 바 갱신 실패 무시
                        logger.debug("noqa: BLE001, S110 — 바 갱신 실패 무시", exc_info=True)
                        pass
                else:
                    # 결론 흡수 — 경로는 원자 참조, 크기는 실측한다.
                    # 문자열 파싱으로 값을 뽑지 않는다 (§12-48).
                    try:
                        _ecode = str(getattr(event, "error_code", "") or "")
                    except Exception:  # noqa: BLE001 — 코드 조회 실패 무시
                        _ecode = ""
                    task = win.task_manager.absorb_tick_conclusion(
                        tid,
                        media_ref=str(getattr(event, "media_ref", None) or ""),
                        msg=str(getattr(event, "msg", "") or ""),
                        error_code=_ecode,
                        is_error=bool(getattr(event, "is_error", False)),
                    )
                    if task is None:
                        return _lm.render_concise(win, event, is_status, is_error)
                    try:
                        batch = win.task_manager.batch_of_task(tid)
                        if batch is not None:
                            _members = win.task_manager.batch_members(batch.batch_id)
                            refresh_batch_card(
                                win.console,
                                batch,
                                _members,
                                pick_open=win._pick_ctrl._batch_pick_open(batch.batch_id),
                            )
                            try:
                                win._pick_ctrl.refresh_entry_minibar(batch, _members)
                            except Exception:  # noqa: BLE001, S110 — 미니바 실패 무시
                                logger.debug("noqa: BLE001, S110 — 미니바 실패 무시", exc_info=True)
                                pass
                        else:
                            refresh_task_card(
                                win.console, task,
                                pick_open=win._pick_ctrl._task_pick_open(task.task_id),
                            )
                    except Exception:  # noqa: BLE001, S110 — 카드 갱신 실패 무시
                        logger.debug("noqa: BLE001, S110 — 카드 갱신 실패 무시", exc_info=True)
                        pass
                return None
            bid = batch_id_from_slot(cid)
            if bid is not None:
                # 배치 결론줄 — 배치 카드만 갱신하고 인쇄는 생략한다
                try:
                    batch = win.task_manager.get_batch(bid)
                    if batch is not None:
                        refresh_batch_card(
                            win.console,
                            batch,
                            win.task_manager.batch_members(bid),
                            pick_open=win._pick_ctrl._batch_pick_open(bid),
                        )
                except Exception:  # noqa: BLE001, S110 — 갱신 실패 무시
                    logger.debug("noqa: BLE001, S110 — 갱신 실패 무시", exc_info=True)
                    pass
                return None

        return _lm.render_concise(win, event, is_status, is_error)
