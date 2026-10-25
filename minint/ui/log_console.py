### log_console.py - 간결 로그 콘솔 (Y-2c4: store 기반, 문서 경로 삭제)
"""행 저장소(LogStore) 기반 콘솔 — QTextDocument 렌더 경로 제거.

공개 API(append/separator/component 수술/scroll)는 유지 — feed 호출부
무손상. 진실은 **행 하나뿐이다(D-2)**: 엔트리는 발행 시점의 빌드 레시피로만
쓰이고 저장되지 않는다. 같은 엔트리에서 나온 행은 `Row.group`이 같고
연속이므로, 엔트리 단위 수술은 그룹 경계(`group_bounds`)로 수행한다.
`_buffer`·`_row_counts` 병렬 구조는 삭제됐다 — 두 진실이 어긋나던 자리.
"""
from dataclasses import replace
from typing import TypedDict, Unpack

from minint.foundation.diagnostics.log_event import (  # noqa: F401 — 상동
    TUI_COLUMN_GAP,
    TUI_HEADER_CHARS,
)
from minint.ui.log_render import (
    _line_segments,  # noqa: F401 — 상동
    _log_line_segments,  # noqa: F401 — 상동
    _role_color,  # noqa: F401 — 상동
    _spans_to_segments,  # noqa: F401 — 상동
)
from minint.ui.log_row_view import ROW_ROLE, LogListView, RowDelegate, StickyFollower
from minint.ui.log_rows import Row, entry_to_rows
from minint.ui.log_store import RING_CAP, LogStore
from minint.ui.row_interact import (
    pick_hover_pointer,  # noqa: F401 — 상동
)


class LogLine(TypedDict, total=False):
    """줄 메타 — `append`/`insert_after_component`의 13개 인자를 한 덩어리로.

    키는 `entry_to_rows`가 읽는 엔트리 키와 1:1이다. `total=False`인 이유는
    호출부가 실제로 쓰는 키만 넘기기 때문 — 빠진 키의 기본값은 `_entry`가
    채운다. 타입 검사기는 오타 키를 여기서 잡는다.
    """

    component_id: str | None
    is_progress: bool
    verdict: dict | None
    verbatim: bool
    row_ids: list | None
    spans: list | None
    media_ref: str | None
    line_spans: list | None
    zones: list | None


def _entry(msg, is_status, is_error, fg_color, no_wrap, line: LogLine) -> dict:
    """엔트리 dict 단일 생성점 — 세 경로(진행·마감·일반)와 insert가 공유한다.

    종전에는 같은 14키 dict를 세 번 손으로 적었다. 한 곳이 빠지면 경로별로
    다른 줄이 나왔다(예: 마감 경로만 line_spans 유실).
    """
    unknown = set(line) - set(LogLine.__annotations__)
    if unknown:
        raise TypeError(f"unknown line keys: {sorted(unknown)}")
    return {
        "msg": str(msg),
        "is_status": bool(is_status),
        "is_error": bool(is_error),
        "fg_color": fg_color,
        "no_wrap": bool(no_wrap),
        "component_id": line.get("component_id"),
        "is_progress": bool(line.get("is_progress", False)),
        "verdict": dict(line["verdict"]) if line.get("verdict") else None,
        "verbatim": bool(line.get("verbatim", False)),
        "row_ids": list(line["row_ids"]) if line.get("row_ids") is not None else None,
        "spans": list(line["spans"]) if line.get("spans") is not None else None,
        "line_spans": (
            list(line["line_spans"]) if line.get("line_spans") is not None else None
        ),
        "media_ref": line.get("media_ref"),
        "zones": list(line["zones"]) if line.get("zones") is not None else None,
    }


class ConciseLogConsole:
    """간결 로그 패널 — 엔트리 기록 + 행 모델 소유."""

    def __init__(self, view=None, journal=None, cap: int | None = None):
        # [Y-2c4] 구 하네스(QTextEdit 전달)는 뷰로 쓰지 않고 버린다 —
        # 모델 기반이라 문서 위젯이 필요 없다. prod는 view=None/QListView.
        self.view = view if isinstance(view, LogListView) else LogListView()
        self.store = LogStore(cap=cap or RING_CAP, journal=journal)
        self.view.setModel(self.store.model)
        self.view.setItemDelegate(RowDelegate(self.view))
        self._sticky = StickyFollower(self.view)
        self.last_status_block_count = 1
        # detach 동결 ID — 틱이 되살리면 안 되는 세대 (finalize 잠금과 다름).
        self._detached: set = set()

    # ── 조회 (테스트·진단) ────────────────────────────────
    def rows(self) -> list:
        """행 스냅샷 — 엔트리 뷰 대체 (읽기 전용)."""
        return self.store.model.snapshot()

    def entry_count(self) -> int:
        """링에 남은 엔트리 수 — 구 `len(_buffer)`."""
        return self.store.model.group_count()

    def has_component(self, component_id: str) -> bool:
        """해당 component 그룹이 링에 있는가 — 수술 가능 여부 판정."""
        return self.store.model.row_index_of(component_id) is not None

    @property
    def cap(self) -> int:
        """행 링 상한 — 구 `_buffer.maxlen`."""
        return self.store._cap

    # ── 내부: 행 그룹 수술 ────────────────────────────────
    def _replace_group(self, start: int, count: int, entry: dict) -> None:
        """행 그룹을 새 엔트리로 재빌드 — 같은 줄 수면 제자리 갱신."""
        rows = entry_to_rows(entry, first_key=self.store._next_key)
        self.store._next_key += len(rows)
        model = self.store.model
        if count == len(rows):
            for i, row in enumerate(rows):
                model.update_row(start + i, row)
            return
        if count:
            model.remove_rows_at(start, count)
        if rows:
            model.insert_rows(start, rows)

    def _entry_patch(self, old_rows: list, entry: dict, *, keep_line_spans: bool) -> dict:
        """새 엔트리에 기존 그룹 메타를 얹는다 — 구 `entry.update(...)` 동치.

        구 코드는 `_buffer`의 엔트리 dict를 제자리 갱신해 zones·media_ref·
        verbatim·no_wrap·fg_color·row_ids를 보존했다. 그 dict가 이제 없으므로
        같은 정보를 첫 행(그룹 공통 필드)과 행별 `roles`/`row_id`에서 복원한다.
        """
        head = old_rows[0]
        merged = dict(entry)
        merged["component_id"] = head.component_id
        merged["verbatim"] = head.verbatim
        merged["media_ref"] = head.media_ref
        merged["fg_color"] = head.fg_color
        merged["no_wrap"] = head.no_wrap
        merged["zones"] = list(head.zones) or None
        if merged.get("row_ids") is None:
            merged["row_ids"] = [r.row_id for r in old_rows]
        if keep_line_spans and merged.get("line_spans") is None:
            roles = [list(r.roles) for r in old_rows]
            merged["line_spans"] = roles if any(roles) else None
        return merged

    def _set_group_live(self, start: int, count: int, live: bool) -> None:
        """그룹의 live 플래그만 바꾼다 — 줄 수 불변이라 update_row."""
        model = self.store.model
        for i in range(start, start + count):
            row = model._rows[i]
            if row.live != live:
                model.update_row(i, replace(row, live=live))

    def _drop_groups(self, n: int) -> None:
        """꼬리 n엔트리(행 그룹) 제거."""
        model = self.store.model
        for _ in range(n):
            total = model.rowCount()
            if not total:
                return
            start, count = model.group_bounds(total - 1)
            model.remove_rows_at(start, count)

    def _record_entry(self, entry: dict) -> list:
        """엔트리 1건 기록 — 행 추가 + 링 상한 유지."""
        rows = entry_to_rows(entry, first_key=self.store._next_key)
        self.store._next_key += len(rows)
        self.store.model.append_rows(rows)
        over = self.store.model.rowCount() - self.store._cap
        if over > 0:
            self.store.model.remove_rows_at(0, over)
        return rows

    def _live_row_index(self, component_id: str) -> int | None:
        """살아있는(`live`) 첫 행 — frozen(detach) 부활 금지."""
        return self.store.model.live_row_index_of(component_id)

    @property
    def last_log_was_status(self) -> bool:
        """직전 로그가 덮어쓰기 대상 상태 줄인가 — **파생값**(BUG-23)."""
        rows = self.store.model._rows
        return bool(rows and rows[-1].status)

    # ── append ────────────────────────────────────────────
    def append(self, msg, is_status=False, is_error=False, fg_color=None, no_wrap=False,
               **line: Unpack[LogLine]):
        """로그 1건 — 진행 갱신·마감·일반 3경로.

        메타는 `LogLine`(파라미터 객체)으로 받는다. 종전 13개 인자는 호출부가
        위치 인자 5개 + 나머지 키워드로 쓰던 것을 그대로 수용한다.
        """
        entry = _entry(msg, is_status, is_error, fg_color, no_wrap, line)
        component_id = entry["component_id"]
        model = self.store.model

        if component_id and entry["is_progress"]:
            idx = self._live_row_index(component_id)
            if idx is not None:
                start, count = model.group_bounds(idx)
                self._replace_group(start, count, entry)
                return
            # [재입양] 살아있는 그룹이 없으면 마지막 동일 component를 깨운다 —
            # 단 detach 동결은 제외 (새 세대는 새 줄).
            adopt = model.last_row_index_of(component_id)
            if adopt is not None and component_id not in self._detached:
                start, count = model.group_bounds(adopt)
                self._replace_group(
                    start, count,
                    self._entry_patch(model._rows[start:start + count], entry,
                                      keep_line_spans=True))
                return
            self._record_entry(entry)
            return

        if component_id:
            idx = self._live_row_index(component_id)
            if idx is None:
                # live 행이 없어도 같은 component 그룹이 있으면 덮어쓴다
                # (에러 슬롯 — detach 동결은 제외, 무조건 1줄 보장).
                idx = model.row_index_of(component_id)
                if idx is not None and component_id in self._detached:
                    idx = None
            if idx is not None:
                start, count = model.group_bounds(idx)
                self._replace_group(
                    start, count,
                    self._entry_patch(model._rows[start:start + count], entry,
                                      keep_line_spans=False))
                return

        # 상태 줄 덮어쓰기 — 직전이 상태줄이면 교체한다 (단일 규칙).
        if entry["is_status"] and self.last_log_was_status and model.rowCount():
            self._drop_groups(1)
        rows = self._record_entry(entry)
        self.last_status_block_count = max(1, len(rows))

    # ── 삽입·교체 ─────────────────────────────────────────
    def insert_after_component(self, anchor_id: str, msg, is_status=False, is_error=False,
                               fg_color=None, no_wrap=False,
                               **line: Unpack[LogLine]) -> bool:
        """앵커 줄 바로 아래에 엔트리 삽입 — pick 카드 앵커용."""
        try:
            if not anchor_id:
                return False
            model = self.store.model
            ai = model.row_index_of(anchor_id)
            if ai is None:
                return False
            entry = _entry(msg, is_status, is_error, fg_color, no_wrap, line)
            entry["zones"] = None
            rows = entry_to_rows(entry, first_key=self.store._next_key)
            self.store._next_key += len(rows)
            if rows:
                start, count = model.group_bounds(ai)
                model.insert_rows(start + count, rows)
            return True
        except Exception:  # noqa: BLE001 — 삽입 실패는 append 폴백
            return False

    def replace_component(self, component_id: str, msg: str, *, is_error: bool = False,
                          spans=None, line_spans=None, row_ids=None) -> bool:
        """제자리 갱신형 컴포넌트 로그를 새 메시지로 교체한다.

        호출부가 주지 않은 스팬·행매핑은 기존 행에서 복원한다. row_ids를
        갱신하는 이유: 표가 행 수 변동(미니 진행바)을 겪으면 구 행 매핑이
        stale해져 클릭이 엉뚱한 행을 가리킨다.
        """
        model = self.store.model
        start = model.row_index_of(component_id)
        if start is None:
            return False
        _, count = model.group_bounds(start)
        old = model._rows[start:start + count]
        head = old[0]
        entry = {
            "msg": str(msg), "is_error": bool(is_error),
            "component_id": head.component_id,
            "is_progress": head.live, "is_status": head.status,
            "verbatim": head.verbatim, "media_ref": head.media_ref,
            "fg_color": head.fg_color, "no_wrap": head.no_wrap,
            "zones": list(head.zones) or None,
            "spans": list(spans) if spans is not None else None,
            "line_spans": list(line_spans) if line_spans is not None else None,
            "row_ids": list(row_ids) if row_ids is not None else [r.row_id for r in old],
        }
        if entry["line_spans"] is None:
            roles = [list(r.roles) for r in old]
            if any(roles):
                entry["line_spans"] = roles
        self._replace_group(start, count, entry)
        return True

    # ── 스크롤 ────────────────────────────────────────────
    def _scroll_to_model_index(self, idx: int, top: bool = False) -> bool:
        try:
            model = self.store.model
            if not (0 <= idx < model.rowCount()):
                return False
            if top:
                # 고정행 — 인덱스 산술이 정확하다 (레이아웃 의존 없음).
                from PySide6.QtWidgets import QApplication

                from minint.ui.theme import TUI_ROW_H

                app = QApplication.instance()
                self.view.scrollTo(model.index(idx, 0))
                if app is not None:
                    app.processEvents()
                sb = self.view.verticalScrollBar()
                sb.setValue(max(0, min(int(idx * TUI_ROW_H), sb.maximum())))
                return True
            mi = model.index(idx, 0)
            self.view.scrollTo(mi)
            return True
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    def scroll_to_row(self, row_id) -> bool:
        """pick 표 행 번호 블록 노출 — 같은 번호면 가장 마지막."""
        if row_id is None:
            return False
        try:
            model = self.store.model
            target = None
            for i in range(model.rowCount()):
                r = model.data(model.index(i, 0), ROW_ROLE)
                if isinstance(r, Row) and r.verbatim and r.row_id == row_id:
                    target = i
            if target is None:
                return False
            return self._scroll_to_model_index(target)
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    def scroll_row_to_top(self, row_id, context_lines: int = 3) -> bool:
        if row_id is None:
            return False
        try:
            model = self.store.model
            target = None
            for i in range(model.rowCount()):
                r = model.data(model.index(i, 0), ROW_ROLE)
                if isinstance(r, Row) and r.verbatim and r.row_id == row_id:
                    target = i
            if target is None:
                return False
            return self._scroll_to_model_index(target, top=True)
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    def scroll_component_to_top(self, component_id: str | None) -> bool:
        """카드 L1 블록을 뷰포트 상단에 고정 — 피커 오픈용."""
        if not component_id:
            return False
        try:
            model = self.store.model
            target = None
            for i in range(model.rowCount()):
                r = model.data(model.index(i, 0), ROW_ROLE)
                if isinstance(r, Row) and r.component_id == component_id:
                    target = i
            if target is None:
                return False
            return self._scroll_to_model_index(target, top=True)
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    # ── separator · detach · 정리 ─────────────────────────
    def add_task_separator(self):
        """새 작업 큐 개행 1줄 — 멱등 (직전 구분자면 무시)."""
        model = self.store.model
        if not model.rowCount() or model._rows[-1].sep:
            return
        entry = {
            "msg": "", "is_status": False, "is_error": False,
            "fg_color": None, "no_wrap": True, "component_id": None,
            "is_progress": False, "is_separator": True,
        }
        self._record_entry(entry)

    def detach_batch_slots(self) -> list:
        """이전 배치 진행 슬롯 역사 동결 — `#` 파생 포함 전수."""
        model = self.store.model
        detached = []
        for base in ("dl_progress", "batch-result"):
            hit = False
            for start, count in model.group_runs():
                cid = model._rows[start].component_id or ""
                if not (cid == base or cid.startswith(base + "#")):
                    continue
                if model._rows[start].live:
                    self._set_group_live(start, count, False)
                    self._detached.add(cid)
                    hit = True
            if hit:
                detached.append(base)
        return detached

    def drop_trailing_failures(self) -> int:
        """새 분석 기동 시 직전 실패 블록 제거 — 구분자·일반줄에서 멈춤."""
        model = self.store.model
        n = 0
        while model.rowCount():
            start, _count = model.group_bounds(model.rowCount() - 1)
            last = model._rows[start]
            if last.sep:
                break
            if last.error or (last.status and not last.live):
                self._drop_groups(1)
                n += 1
                continue
            break
        return n

    def clear_status_line(self):
        """남아있는 분석 상태 줄을 지운다."""
        if not self.last_log_was_status:
            return
        self._drop_groups(1)

    def _remove_status_blocks(self):
        self.clear_status_line()

    def last_content_block_text(self):
        model = self.store.model
        for i in range(model.rowCount() - 1, -1, -1):
            r = model.data(model.index(i, 0), ROW_ROLE)
            if isinstance(r, Row) and r.text:
                return r.text
        return ""

    def text_lines(self) -> list[str]:
        """문서 toPlainText 대응 — 행 텍스트 목록 (테스트·진단용)."""
        model = self.store.model
        out = []
        for i in range(model.rowCount()):
            r = model.data(model.index(i, 0), ROW_ROLE)
            if isinstance(r, Row):
                out.append(r.text)
        return out

    def count_rows_back_to(self, target_text: str) -> int:
        """뒤에서 목표 텍스트까지 행 수 (큐 경계 검사용)."""
        model = self.store.model
        n = 0
        for i in range(model.rowCount() - 1, -1, -1):
            r = model.data(model.index(i, 0), ROW_ROLE)
            if not isinstance(r, Row):
                continue
            n += 1
            if r.text == target_text:
                return n
        return n

    # ── 구 문서명 호환 별칭 (Y-2c4 하네스 이식용) ──
    def remove_last_blocks(self, count: int) -> None:
        self.remove_last_rows(count)

    def count_blocks_back_to(self, target_text: str) -> int:
        return self.count_rows_back_to(target_text)

    def remove_last_rows(self, count: int) -> None:
        """마지막 count개 엔트리 제거 — trailing separator 1개는 보호 (BUG-16).

        구 `remove_last_blocks` 동치: keep_one 빈칸이 제거를 흡수하던 것을
        separator 행 보호로 대체. 엔트리 단위 절단 (그룹 경계). 첫 엔트리는
        항상 남긴다.
        """
        if count <= 0:
            return
        model = self.store.model
        runs = model.group_runs()
        if not runs:
            return
        protect = 1 if model._rows[-1].sep else 0
        n = min(count, len(runs) - protect - 1)
        if n <= 0:
            return
        cut = runs[len(runs) - protect - n: len(runs) - protect]
        for start, k in sorted(cut, reverse=True):
            if k:
                model.remove_rows_at(start, k)

    # ── finalize · 제거 (P-1 일괄) ────────────────────────
    def finalize_lines(self, items) -> int:
        """진행줄 일괄 마감 — 행 그룹 제자리 확정."""
        model = self.store.model
        done = 0
        for cid, msg, spans, is_error in items:
            start = model.row_index_of(cid)
            if start is None:
                continue
            _, count = model.group_bounds(start)
            old = model._rows[start:start + count]
            head = old[0]
            entry = {
                "msg": str(msg), "is_progress": False, "is_status": False,
                "is_error": bool(is_error), "component_id": cid,
                "verbatim": head.verbatim, "media_ref": head.media_ref,
                "fg_color": head.fg_color, "no_wrap": head.no_wrap,
                "zones": list(head.zones) or None,
                "spans": list(spans) if spans is not None else None,
                "row_ids": [r.row_id for r in old],
            }
            roles = [list(r.roles) for r in old]
            if any(roles):
                entry["line_spans"] = roles
            self._replace_group(start, count, entry)
            done += 1
        return done

    def remove_components(self, ids) -> int:
        want = set(ids or [])
        if not want:
            return 0
        model = self.store.model
        cuts = [(start, k) for start, k in model.group_runs()
                if model._rows[start].component_id in want]
        if not cuts:
            return 0
        for start, k in sorted(cuts, reverse=True):
            if k:
                model.remove_rows_at(start, k)
        return len(cuts)

    def remove_component(self, component_id: str) -> bool:
        """component_id 엔트리 제거 — 다음 표시는 끝에서 새로 난다."""
        if not component_id:
            return False
        model = self.store.model
        start = model.row_index_of(component_id)
        if start is None:
            return False
        _, k = model.group_bounds(start)
        if k:
            model.remove_rows_at(start, k)
        return True

    def clear_component(self, component_id: str) -> bool:
        """추적 중인 진행 슬롯 제거 — 아니면 False (호출부 폴백)."""
        if not component_id:
            return False
        if self._live_row_index(component_id) is None:
            return False
        return self.remove_component(component_id)

    # ── 호환 noop ─────────────────────────────────────────
    def on_resize(self) -> None:
        """리사이즈 — 고정행이라 재조판 없음."""

    def reflow(self) -> None:
        """구 문서 재렌더 — 모델은 항상 최신이라 noop."""
