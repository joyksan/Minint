"""entry_flow — 플레이리스트 ENTRY 선택 흐름 (PickController의 한 면).

[왜 분리했나] `pick_controller.py`가 1729줄 — 단일 매체 PICK 흐름과
플리 ENTRY 흐름이 한 클래스에 섞여 있었다. ENTRY는 항목 목록을 만들고
(제목·게이트 배지·비활성 판정) 메뉴·키·확인/취소로 이어지는 별개 회로다.

`PickController`가 이 mixin을 상속하므로 호출부·테스트 계약은 그대로다
(`self.win` 경유 — 상태는 여전히 win이 소유).
"""
from __future__ import annotations

from minint.core.url_normalizer import same_target
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics import raw_log_handler as raw_log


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
        pass
    return kind


class EntryFlowMixin:
    """ENTRY(플리) 메뉴·키·확정 흐름."""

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
            pass


    def _open_entry(self, data) -> None:
        """ENTRY 진입 단일점 — _open_pick의 ENTRY 대응 (재진입 안전)."""
        self._close_pick()
        self._show_entry_menu(data)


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
                pass
            curl = getattr(self.win, "base_anim_url", "") or ""
            if not curl:
                return None
            for b in list(tm._batches.values()):
                src = getattr(b, "source_url", "") or ""
                if same_target(src, curl):
                    return b
        except Exception:  # noqa: BLE001, S110 — 해소 실패 시 없음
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
            pass
        anchor = self._pick_anchor_id(4)
        if anchor is None:
            return None, None
        return anchor, self._pick_anchor_id(1)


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
                pass
        try:
            ctrl._progress = {str((e or {}).get("url") or ""): (0.0, "")
                             for e in entries if (e or {}).get("url")}
        except Exception:  # noqa: BLE001, S110 — 실패 시 컬럼 없음
            pass
        try:
            ctrl._expanded = dict(expanded)
        except Exception:  # noqa: BLE001, S110 — 보관 실패 무시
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
            pass
        try:
            ctrl._data_seq = getattr(self.win, "_extracted_seq", 0)
        except Exception:  # noqa: BLE001, S110 — 각인 실패 무시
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
                    pass
        except Exception:  # noqa: BLE001, S110 — 기하 전달 실패 무시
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
                    pass
        except Exception:  # noqa: BLE001, S110 — 계산 실패가 확정을 막지 않음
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
                        pass
                    try:
                        refresh_batch_card(
                            self.win.console, _target,
                            self.win.task_manager.batch_members(_target.batch_id),
                            pick_open=self._batch_pick_open(_target.batch_id),
                        )
                    except Exception:  # noqa: BLE001, S110 — 갱신 실패 무시
                        pass
        except Exception:  # noqa: BLE001, S110 — 반영 실패가 확정을 막지 않음
            pass
        self.win.update_ui_state()


    def _on_entry_cancelled(self) -> None:
        """ENTRY 망각 — 확정분 파기, 다음 오픈은 전체선택."""
        try:
            self.win._confirmed_entries = None
        except Exception:  # noqa: BLE001, S110 — 무시
            pass
        try:
            self.win._entry_batch_id = None
        except Exception:  # noqa: BLE001, S110 — 무시
            pass
        self._close_pick()
        self.win.update_ui_state()
