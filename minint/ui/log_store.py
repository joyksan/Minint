"""log_store — 행 저장소 소유자 (Y-2c1, 미배선).

문서 경로(`_buffer`+reflow+strip+padding)의 대체재. 엔트리 ingest,
component 제자리 교체/제거, separator, is_status 덮어쓰기를 Row 연산으로
수행한다. 위치 기반 인덱스(`_progress_lines`) 없음 — 키/ID 기반.
"""
from __future__ import annotations

from minint.ui.log_row_view import ROW_ROLE, LogRowModel
from minint.ui.log_rows import Row, entry_to_rows

RING_CAP = 4096  # 문서 링과 동일 상한 (Y-5 sqlite 페이징까지 유지)


class LogStore:
    """append-only 행 저장소 (+상태줄 덮어쓰기·component 수술)."""

    def __init__(self, cap: int = RING_CAP, journal=None) -> None:
        self.model = LogRowModel()
        self._cap = max(1, int(cap))
        self._journal = journal
        self._next_key = 0
        self._last_count = 0
        self._last_was_status = False

    def __len__(self) -> int:
        return self.model.rowCount()

    def append_entry(self, entry: dict) -> list[Row]:
        """엔트리 1건 ingest — 상태줄이면 직전 상태줄을 교체한다."""
        if entry.get("is_status") and self._last_was_status and len(self) > 0:
            self.model.remove_rows_at(len(self) - self._last_count,
                                      self._last_count)
        rows = entry_to_rows(entry, first_key=self._next_key)
        self._next_key += len(rows)
        self.model.append_rows(rows)
        self._trim()
        self._last_count = len(rows)
        self._last_was_status = bool(entry.get("is_status", False))
        return rows

    def replace_component(self, component_id: str, rows: list[Row]) -> bool:
        """component 행군 교체 (없으면 False — 호출부 append 폴백)."""
        idx = self.model.row_index_of(component_id)
        if idx is None:
            return False
        n = 0
        while idx + n < len(self):
            r = self.model.data(self.model.index(idx + n, 0), ROW_ROLE)
            if not isinstance(r, Row) or r.component_id != component_id:
                break
            n += 1
        keyed = [Row(text=r.text, spans=r.spans, verbatim=r.verbatim,
                     row_id=r.row_id, component_id=component_id,
                     live=r.live, media_ref=r.media_ref, card_id=r.card_id,
                     sep=r.sep, status=r.status, key=self._next_key + i)
                 for i, r in enumerate(rows)]
        self._next_key += len(keyed)
        self.model.remove_rows_at(idx, n)
        self.model.insert_rows(idx, keyed)
        return True

    def remove_component(self, component_id: str) -> int:
        """component 행군 삭제 — 삭제 줄 수."""
        idx = self.model.row_index_of(component_id)
        if idx is None:
            return 0
        n = 0
        while idx + n < len(self):
            r = self.model.data(self.model.index(idx + n, 0), ROW_ROLE)
            if not isinstance(r, Row) or r.component_id != component_id:
                break
            n += 1
        self.model.remove_rows_at(idx, n)
        return n

    def _trim(self) -> None:
        over = len(self) - self._cap
        if over > 0:
            if self._journal is not None:
                # 오버플로는 저널에 보관 후 윈도우에서 제거 (무손실 링).
                doomed = [self.model.data(self.model.index(i, 0), ROW_ROLE)
                          for i in range(over)]
                self._journal.append_rows(
                    [r for r in doomed if isinstance(r, Row)])
            self.model.remove_rows_at(0, over)
