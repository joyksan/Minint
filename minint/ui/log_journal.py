"""log_journal — 트림 행 sqlite 오버플로 (Y-5).

모델은 최근 N행 윈도우만 RAM에 두고, 밀려난 행은 여기서 무제한 보관한다 —
유한 RAM + 무한 히스토리. `download_archive`와 동일 패턴 (지연 연결·단일 파일).
읽기는 명시 API로만 (모델 fetchMore 자동 페이징은 YAGNI — 필요시 추가).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

_SCHEMA = """CREATE TABLE IF NOT EXISTS journal (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    payload TEXT NOT NULL
)"""


def _default_path() -> Path:
    from minint.foundation.config import writable_base

    return Path(writable_base()) / "history" / "tui_journal.db"


class LogJournal:
    """트림 행 보관 — append-only, seq 순서 읽기."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else _default_path()
        self._conn: sqlite3.Connection | None = None

    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self._path))
            self._conn.execute(_SCHEMA)
            self._conn.commit()
        return self._conn

    def append_rows(self, rows: list) -> int:
        """Row 목록 보관 — 보관 줄 수."""
        if not rows:
            return 0
        try:
            conn = self._connect()
            conn.executemany(
                "INSERT INTO journal (payload) VALUES (?)",
                [(json.dumps(_row_to_dict(r), ensure_ascii=False),)
                 for r in rows],
            )
            conn.commit()
            return len(rows)
        except (sqlite3.Error, OSError, TypeError, ValueError):
            return 0

    def count(self) -> int:
        """보관 총 줄 수 (실패 시 0)."""
        try:
            cur = self._connect().execute("SELECT COUNT(*) FROM journal")
            row = cur.fetchone()
            return int(row[0]) if row else 0
        except (sqlite3.Error, OSError):
            return 0

    def read_recent(self, n: int):
        """최근 n줄 텍스트 (오래된→최신 순, 실패 시 빈값)."""
        from minint.ui.log_rows import Row

        if n <= 0:
            return []
        try:
            cur = self._connect().execute(
                "SELECT payload FROM journal ORDER BY seq DESC LIMIT ?",
                (int(n),))
            rows = [_dict_to_row(payload) for (payload,) in cur.fetchall()]
            rows.reverse()
            return [r for r in rows if isinstance(r, Row)]
        except (sqlite3.Error, OSError, ValueError):
            return []

    def text_lines(self) -> list[str]:
        """보관 전체 텍스트 (grep·내보내기용, 실패 시 빈값)."""
        try:
            cur = self._connect().execute(
                "SELECT payload FROM journal ORDER BY seq")
            out = []
            for (payload,) in cur.fetchall():
                try:
                    out.append(str(json.loads(payload).get("text", "")))
                except (ValueError, AttributeError):
                    continue
            return out
        except (sqlite3.Error, OSError):
            return []

    def close(self) -> None:
        """연결 해제 — 테스트 격리용."""
        if self._conn is not None:
            try:
                self._conn.close()
            except sqlite3.Error:
                logger.debug("silent sqlite3.Error", exc_info=True)
                pass
            self._conn = None


def _row_to_dict(r) -> dict:
    return {
        "text": r.text,
        "spans": [list(s) for s in (r.spans or ())],
        "verbatim": bool(r.verbatim),
        "row_id": r.row_id,
        "component_id": r.component_id,
        "live": bool(r.live),
        "media_ref": r.media_ref,
        "card_id": r.card_id,
        "sep": bool(r.sep),
        "status": bool(r.status),
        "zones": [list(z) for z in (r.zones or ())],
        "key": r.key,
    }


def _dict_to_row(payload: str):
    from minint.ui.log_rows import Row

    try:
        d = json.loads(payload)
    except (ValueError, TypeError):
        return None
    if not isinstance(d, dict) or "text" not in d:
        return None
    try:
        return Row(
            text=str(d.get("text", "")),
            spans=tuple((str(t), str(c)) for t, c in (d.get("spans") or ())),
            verbatim=bool(d.get("verbatim", False)),
            row_id=d.get("row_id"),
            component_id=d.get("component_id"),
            live=bool(d.get("live", False)),
            media_ref=d.get("media_ref"),
            card_id=d.get("card_id"),
            sep=bool(d.get("sep", False)),
            status=bool(d.get("status", False)),
            zones=tuple((str(a), int(s), int(e))
                        for a, s, e in (d.get("zones") or ())),
            key=int(d.get("key", -1)),
        )
    except (TypeError, ValueError):
        return None
