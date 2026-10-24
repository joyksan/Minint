"""download_archive — 완료 ID 영속 아카이브 (안1, sqlite 무제한).

GUI형 "목록=영속"과 CLI형 "ID 아카이브+중복겸용"의 교집합:
완료 키는 sqlite에 무제한 보관하고, UI 표시 상한과 분리한다.
prune이 데이터 손실이 되지 않는 구조 — LRU eviction 없음.

키 = `normalize_target_url` (정규화 단일 출처 — youtu.be/watch 동일 영상 합병).
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from minint.core.url_normalizer import normalize_target_url

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS archive"
    "(entry TEXT PRIMARY KEY, done_at REAL NOT NULL)"
)


class DownloadArchive:
    """완료 키 저장소. `path` 지정 시 그 파일, 아니면 앱 상태 루트."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else _default_path()
        self._mem: set[str] = set()
        self._conn: sqlite3.Connection | None = None

    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self._path))
            self._conn.execute(_SCHEMA)
            self._conn.commit()
            try:
                rows = self._conn.execute("SELECT entry FROM archive").fetchall()
                # 합집합이어야 한다 — record()가 먼저 _mem에 넣고 _connect()를
                # 부르면, 대입은 그 첫 키를 DB 로드로 덮어써 len()이 1 작아진다
                # (check()는 DB 폴백이 있어 증상이 숨는다). 신규 인스턴스에서는
                # _mem이 비어 있으므로 합집합 = DB 전량이다.
                self._mem |= {r[0] for r in rows}
            except sqlite3.Error:
                pass
        return self._conn

    @staticmethod
    def key_of(url: str) -> str:
        # 동일 영상 합병 — youtu.be/watch 같은 영상은 1키 (enqueue dedup와 동일 규칙).
        try:
            from minint.core.url_normalizer import youtube_video_id

            vid = youtube_video_id(url or "")
        except Exception:  # noqa: BLE001 — ID 실패 시 정규 URL로 폴백
            vid = ""
        if vid:
            return f"vid:{vid}"
        return normalize_target_url(url or "")

    def check(self, url: str) -> bool:
        """완료 기록 있으면 True (중복방지 겸용)."""
        key = self.key_of(url)
        if key in self._mem:
            return True
        try:
            cur = self._connect().execute(
                "SELECT 1 FROM archive WHERE entry=?", (key,))
            hit = cur.fetchone() is not None
        except sqlite3.Error:
            return False
        if hit:
            self._mem.add(key)
        return hit

    def record(self, url: str) -> None:
        """완료 기록 (멱등 — `INSERT OR IGNORE`)."""
        key = self.key_of(url)
        if not key:
            return
        self._mem.add(key)
        try:
            self._connect().execute(
                "INSERT OR IGNORE INTO archive(entry, done_at) VALUES(?, ?)",
                (key, time.time()))
            self._conn.commit()
        except sqlite3.Error:
            pass

    def clear(self) -> int:
        """전량 삭제 — 수동 일괄 정리용. 삭제 건수 반환."""
        n = len(self._mem)
        self._mem.clear()
        try:
            self._connect().execute("DELETE FROM archive")
            self._conn.commit()
        except sqlite3.Error:
            pass
        return n

    def __len__(self) -> int:
        # 지연 로드 반영 — 신규 인스턴스에서 len()이 0을 돌려주면 "비었다"는
        # 거짓말이 된다(check()는 DB를 보므로 통과하고 len만 틀리는 비대칭).
        try:
            self._connect()
        except sqlite3.Error:
            pass
        return len(self._mem)

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass
            self._conn = None


def _default_path() -> Path:
    from minint.foundation.config import writable_base

    return Path(writable_base()) / "history" / "archive.db"


_default: DownloadArchive | None = None


def get_archive() -> DownloadArchive:
    """프로세스 공용 아카이브 (지연 생성)."""
    global _default
    if _default is None:
        _default = DownloadArchive()
    return _default
