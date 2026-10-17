### log_console.py - 간결 로그 콘솔 (Y-2c4: store 기반, 문서 경로 삭제)
"""행 저장소(LogStore) 기반 콘솔 — QTextDocument 렌더 경로 제거.

공개 API(append/separator/component 수술/scroll)는 유지 — feed 호출부
무손상. `_buffer`(엔트리 deque)는 기록 호환으로 유지, `_progress_lines`·
strip·padding·reflow·userData 표식은 삭제 (모델 키 기반으로 대체).
"""
from collections import deque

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
from minint.ui.log_store import LogStore
from minint.ui.row_interact import (
    pick_hover_pointer,  # noqa: F401 — 상동
)


class ConciseLogConsole:
    """간결 로그 패널 — 엔트리 기록 + 행 모델 소유."""

    def __init__(self, view=None, journal=None):
        # [Y-2c4] 구 하네스(QTextEdit 전달)는 뷰로 쓰지 않고 버린다 —
        # 모델 기반이라 문서 위젯이 필요 없다. prod는 view=None/QListView.
        self.view = view if isinstance(view, LogListView) else LogListView()
        self.store = LogStore(journal=journal)
        self.view.setModel(self.store.model)
        self.view.setItemDelegate(RowDelegate(self.view))
        self._sticky = StickyFollower(self.view)
        self._buffer: deque = deque(maxlen=4096)
        self._row_counts: list = []
        self.last_status_block_count = 1
        # detach 동결 ID — 틱이 되살리면 안 되는 세대 (finalize 잠금과 다름).
        self._detached: set = set()

    # ── 내부: 버퍼↔모델 동기 ──────────────────────────────
    def _model_index_of_entry(self, entry_idx: int) -> int:
        return sum(list(self._row_counts)[:entry_idx])

    def _sync_rows_for_entry(self, entry_idx: int) -> None:
        """버퍼 엔트리 교체 → 대응 행 재빌드 (동일 줄 수면 제자리 갱신)."""
        start = self._model_index_of_entry(entry_idx)
        old_n = self._row_counts[entry_idx]
        entry = self._buffer[entry_idx]
        new_rows = entry_to_rows(entry, first_key=self.store._next_key)
        self.store._next_key += len(new_rows)
        model = self.store.model
        if old_n == len(new_rows):
            for k, row in enumerate(new_rows):
                model.update_row(start + k, row)
        else:
            if old_n:
                model.remove_rows_at(start, old_n)
            if new_rows:
                model.insert_rows(start, new_rows)
        self._row_counts[entry_idx] = len(new_rows)

    def _drop_entries(self, n: int) -> None:
        """꼬리 n엔트리 제거 (버퍼+행)."""
        for _ in range(n):
            if not self._buffer:
                break
            self._buffer.pop()
            k = self._row_counts.pop()
            if k:
                total = self.store.model.rowCount()
                self.store.model.remove_rows_at(total - k, k)

    def _feed_rows(self, entry: dict) -> list:
        """엔트리 → 행 추가 (상태줄 교체는 호출부가 직접 처리)."""
        rows = entry_to_rows(entry, first_key=self.store._next_key)
        self.store._next_key += len(rows)
        self.store.model.append_rows(rows)
        over = self.store.model.rowCount() - self.store._cap
        if over > 0:
            self.store.model.remove_rows_at(0, over)
        self._row_counts.append(len(rows))
        return rows

    def _record_entry(self, entry: dict) -> list:
        """버퍼 기록 + 행 추가 — 좌측 추방 시 모델 행도 함께 버린다."""
        evicted = 0
        if len(self._buffer) >= (self._buffer.maxlen or 4096):
            evicted = self._row_counts[0] if self._row_counts else 0
        self._buffer.append(entry)
        rows = self._feed_rows(entry)
        if evicted:
            self.store.model.remove_rows_at(0, evicted)
        del self._row_counts[:max(0, len(self._row_counts) - len(self._buffer))]
        return rows

    def _entry_index_of_component(self, component_id: str) -> int | None:
        for i, e in enumerate(self._buffer):
            if e.get("component_id") == component_id:
                return i
        return None

    def _live_row_index(self, component_id: str) -> int | None:
        """살아있는(`live`) 첫 행 — frozen(detach) 부활 금지."""
        model = self.store.model
        for i in range(model.rowCount()):
            r = model.data(model.index(i, 0), ROW_ROLE)
            if isinstance(r, Row) and r.component_id == component_id and r.live:
                return i
        return None

    @property
    def last_log_was_status(self) -> bool:
        """직전 로그가 덮어쓰기 대상 상태 줄인가 — **파생값**(BUG-23)."""
        return bool(self._buffer and self._buffer[-1].get("is_status"))

    # ── append ────────────────────────────────────────────
    def append(self, msg, is_status=False, is_error=False, fg_color=None, no_wrap=False,
               component_id: str | None = None, is_progress: bool = False,
               verdict: dict | None = None, verbatim: bool = False,
               row_ids: list | None = None, spans=None, media_ref: str | None = None,
               line_spans: list | None = None, zones=None):
        """로그 1건 — 진행 갱신·마감·일반 3경로 (기존 계약 유지)."""
        clean_msg = str(msg)
        if component_id and is_progress:
            entry = {
                "msg": clean_msg, "is_status": bool(is_status),
                "is_error": bool(is_error), "fg_color": fg_color,
                "no_wrap": bool(no_wrap), "component_id": component_id,
                "is_progress": True, "verdict": dict(verdict) if verdict else None,
                "verbatim": bool(verbatim),
                "row_ids": list(row_ids) if row_ids is not None else None,
                "spans": list(spans) if spans is not None else None,
                "line_spans": list(line_spans) if line_spans is not None else None,
                "media_ref": media_ref,
                "zones": list(zones) if zones is not None else None,
            }
            idx = self._live_row_index(component_id)
            if idx is not None:
                rows = entry_to_rows(entry, first_key=self.store._next_key)
                self.store._next_key += len(rows)
                ei = self._entry_index_of_component(component_id)
                if ei is not None:
                    self._buffer[ei] = entry
                if len(rows) == 1:
                    self.store.model.update_row(idx, rows[0])
                elif ei is not None:
                    # 행 수 변동 — 엔트리 통째 교체.
                    self._sync_rows_for_entry(ei)
                return
            # [재입양] 살아있는 엔트리 없으면 마지막 동일 component를 깨운다 —
            # 단 detach 동결은 제외 (새 세대는 새 줄).
            ei = None
            for i, e in enumerate(self._buffer):
                if e.get("component_id") == component_id:
                    ei = i
            if ei is not None and component_id not in self._detached:
                e = self._buffer[ei]
                e["msg"] = clean_msg
                e["is_progress"] = True
                e["is_status"] = bool(is_status)
                e["is_error"] = bool(is_error)
                e["spans"] = list(spans) if spans is not None else None
                e["verdict"] = dict(verdict) if verdict else None
                self._sync_rows_for_entry(ei)
                return
            self._record_entry(entry)
            return

        if component_id and not is_progress:
            idx = self._live_row_index(component_id)
            if idx is not None:
                ei = self._entry_index_of_component(component_id)
                if ei is not None:
                    e = self._buffer[ei]
                    e["msg"] = clean_msg
                    e["is_progress"] = False
                    e["is_status"] = False
                    e["is_error"] = bool(is_error)
                    e["spans"] = list(spans) if spans is not None else None
                    e["line_spans"] = list(line_spans) if line_spans is not None else None
                    e["verdict"] = dict(verdict) if verdict else None
                    self._sync_rows_for_entry(ei)
                return
            # live 행이 없어도 버퍼 세대가 있으면 덮어쓴다 (에러 슬롯 —
            # detach 동결은 제외, 무조건 1줄 보장).
            ei = self._entry_index_of_component(component_id)
            if ei is not None and component_id not in self._detached:
                e = self._buffer[ei]
                e["msg"] = clean_msg
                e["is_progress"] = False
                e["is_status"] = False
                e["is_error"] = bool(is_error)
                e["spans"] = list(spans) if spans is not None else None
                e["line_spans"] = list(line_spans) if line_spans is not None else None
                e["verdict"] = dict(verdict) if verdict else None
                self._sync_rows_for_entry(ei)
                return

        entry = {
            "msg": clean_msg, "is_status": bool(is_status),
            "is_error": bool(is_error), "fg_color": fg_color,
            "no_wrap": bool(no_wrap), "component_id": component_id,
            "is_progress": bool(is_progress),
            "verdict": dict(verdict) if verdict else None,
            "verbatim": bool(verbatim),
            "row_ids": list(row_ids) if row_ids is not None else None,
            "spans": list(spans) if spans is not None else None,
            "line_spans": list(line_spans) if line_spans is not None else None,
            "media_ref": media_ref,
            "zones": list(zones) if zones is not None else None,
        }
        # 상태 줄 덮어쓰기 — 직전이 상태줄이면 교체한다 (단일 규칙).
        if is_status and self.last_log_was_status and len(self._buffer):
            self._drop_entries(1)
        rows = self._record_entry(entry)
        self.last_status_block_count = max(1, len(rows))

    # ── 삽입·교체 ─────────────────────────────────────────
    def insert_after_component(self, anchor_id: str, msg, is_status=False, is_error=False,
                               fg_color=None, no_wrap=False,
                               component_id: str | None = None, is_progress: bool = False,
                               verdict: dict | None = None, verbatim: bool = False,
                               row_ids: list | None = None, spans=None, media_ref: str | None = None,
                               line_spans: list | None = None) -> bool:
        """앵커 줄 바로 아래에 엔트리 삽입 — pick 카드 앵커용."""
        try:
            if not anchor_id:
                return False
            ai = self._entry_index_of_component(anchor_id)
            if ai is None:
                return False
            clean_msg = str(msg)
            entry = {
                "msg": clean_msg, "is_status": bool(is_status),
                "is_error": bool(is_error), "fg_color": fg_color,
                "no_wrap": bool(no_wrap), "component_id": component_id,
                "is_progress": bool(is_progress),
                "verdict": dict(verdict) if verdict else None,
                "verbatim": bool(verbatim),
                "row_ids": list(row_ids) if row_ids is not None else None,
                "spans": list(spans) if spans is not None else None,
                "line_spans": list(line_spans) if line_spans is not None else None,
                "media_ref": media_ref,
                "zones": None,
            }
            try:
                self._buffer.insert(ai + 1, entry)
            except IndexError:
                return False
            rows = entry_to_rows(entry, first_key=self.store._next_key)
            self.store._next_key += len(rows)
            at = self._model_index_of_entry(ai + 1)
            if rows:
                self.store.model.insert_rows(at, rows)
            self._row_counts.insert(ai + 1, len(rows))
            return True
        except Exception:  # noqa: BLE001 — 삽입 실패는 append 폴백
            return False

    def replace_component(self, component_id: str, msg: str, *, is_error: bool = False,
                          spans=None, line_spans=None, row_ids=None) -> bool:
        """제자리 갱신형 컴포넌트 로그를 새 메시지로 교체한다.

        행 수가 같으면 제자리 update, 다르면 범위 교체 — 동기화는
        `_sync_rows_for_entry` 단일 출처. row_ids를 갱신하는 이유: 표가
        행 수 변동(미니 진행바)을 겪으면 구 행 매핑이 stale해져 클릭이
        엉뚱한 행을 가리킨다.
        """
        ei = self._entry_index_of_component(component_id)
        if ei is None:
            return False
        e = self._buffer[ei]
        e["msg"] = str(msg)
        e["is_error"] = bool(is_error)
        if spans is not None:
            e["spans"] = list(spans)
        if line_spans is not None:
            e["line_spans"] = list(line_spans)
        if row_ids is not None:
            e["row_ids"] = list(row_ids)
        self._sync_rows_for_entry(ei)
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
        if not self._buffer:
            return
        if self._buffer and self._buffer[-1].get("is_separator"):
            return
        entry = {
            "msg": "", "is_status": False, "is_error": False,
            "fg_color": None, "no_wrap": True, "component_id": None,
            "is_progress": False, "is_separator": True,
        }
        self._record_entry(entry)

    def detach_batch_slots(self) -> list:
        """이전 배치 진행 슬롯 역사 동결 — `#` 파생 포함 전수."""
        detached = []
        for base in ("dl_progress", "batch-result"):
            hit = False
            for e in self._buffer:
                cid = e.get("component_id") or ""
                if (cid == base or cid.startswith(base + "#")) and e.get("is_progress"):
                    e["is_progress"] = False
                    hit = True
                    self._detached.add(cid)
            if hit:
                detached.append(base)
            for e in self._buffer:
                cid = e.get("component_id") or ""
                if cid.startswith(base + "#") and e.get("is_progress"):
                    e["is_progress"] = False
                    self._detached.add(cid)
                    if cid not in detached:
                        detached.append(cid)
        # 동결 행 재빌드.
        for i, e in enumerate(self._buffer):
            cid = e.get("component_id") or ""
            if (cid in ("dl_progress", "batch-result")
                    or cid.startswith(("dl_progress#", "batch-result#"))):
                self._sync_rows_for_entry(i)
        return detached

    def drop_trailing_failures(self) -> int:
        """새 분석 기동 시 직전 실패 블록 제거 — 구분자·일반줄에서 멈춤."""
        n = 0
        while self._buffer:
            last = self._buffer[-1]
            if last.get("is_separator"):
                break
            if last.get("is_error"):
                self._drop_entries(1)
                n += 1
                continue
            if last.get("is_status") and not last.get("is_progress"):
                self._drop_entries(1)
                n += 1
                continue
            break
        return n

    def clear_status_line(self):
        """남아있는 분석 상태 줄을 지운다."""
        if not self.last_log_was_status:
            return
        self._drop_entries(1)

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
        """마지막 count개 행 제거 — trailing separator 1개는 보호 (BUG-16).

        구 `remove_last_blocks` 동치: keep_one 빈칸이 제거를 흡수하던 것을
        separator 행 보호로 대체. 엔트리 단위 절단 (버퍼·행 동기).
        첫 엔트리는 항상 남긴다.
        """
        if count <= 0 or not self._buffer:
            return
        buf = list(self._buffer)
        protect = 1 if buf[-1].get("is_separator") else 0
        n = min(count, len(buf) - protect - 1)
        if n <= 0:
            return
        # 뒤에서 protect를 남기고 n엔트리 제거.
        cut = sorted(range(len(buf) - protect - n, len(buf) - protect))
        keep = [i for i in range(len(buf)) if i not in cut]
        counts = list(self._row_counts)
        pos = 0
        spans = []
        for i in range(len(buf)):
            spans.append((pos, counts[i]))
            pos += counts[i]
        model = self.store.model
        for i in sorted([c for c in cut], reverse=True):
            start, k = spans[i]
            if k:
                model.remove_rows_at(start, k)
        self._buffer = deque((buf[i] for i in keep), maxlen=4096)
        self._row_counts = [counts[i] for i in keep]

    # ── finalize · 제거 (P-1 일괄) ────────────────────────
    def finalize_lines(self, items) -> int:
        """진행줄 일괄 마감 — 버퍼 제자리 확정 + 행 재빌드."""
        done = 0
        for cid, msg, spans, is_error in items:
            ei = self._entry_index_of_component(cid)
            if ei is None:
                continue
            e = self._buffer[ei]
            if e.get("component_id") != cid:
                continue
            e["msg"] = str(msg)
            e["is_progress"] = False
            e["is_status"] = False
            e["is_error"] = bool(is_error)
            e["spans"] = list(spans) if spans is not None else None
            self._sync_rows_for_entry(ei)
            done += 1
        return done

    def remove_components(self, ids) -> int:
        want = set(ids or [])
        if not want:
            return 0
        # 모델 절단 구간 —旧 오프셋으로 뒤에서 앞으로.
        counts = list(self._row_counts)
        cuts = []
        pos = 0
        for i, e in enumerate(self._buffer):
            if e.get("component_id") in want:
                cuts.append((pos, counts[i]))
            pos += counts[i]
        if not cuts:
            return 0
        model = self.store.model
        for start, k in sorted(cuts, reverse=True):
            if k:
                model.remove_rows_at(start, k)
        keep = [i for i, e in enumerate(self._buffer)
                if e.get("component_id") not in want]
        removed = len(self._buffer) - len(keep)
        self._buffer = deque((self._buffer[i] for i in keep), maxlen=4096)
        self._row_counts = [self._row_counts[i] for i in keep]
        return removed

    def remove_component(self, component_id: str) -> bool:
        """component_id 엔트리 제거 — 다음 표시는 끝에서 새로 난다."""
        if not component_id:
            return False
        ei = self._entry_index_of_component(component_id)
        if ei is None:
            return False
        start = self._model_index_of_entry(ei)
        k = self._row_counts[ei]
        buf = list(self._buffer)
        cnt = list(self._row_counts)
        del buf[ei]
        del cnt[ei]
        self._buffer = deque(buf, maxlen=4096)
        self._row_counts = cnt
        if k:
            self.store.model.remove_rows_at(start, k)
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
