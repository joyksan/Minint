"""minint/workers/txt_enrich.py - TXT 배치 enrich 드라이버 (T-3).

TXT는 컨테이너가 없어 flat 첫응답이 없다 — 행마다 1응답씩 받아야 해서
드라이버(=껍데기)가 새로 필요하다. 푸는 일은 전부 공유 `_enrich_entries`
1회 호출에 위임한다 (병렬4·취소·재시도·live 표식 상속, 신규 풀 금지).
"""
from PySide6.QtCore import QThread, Signal

TXT_PROGRESS_PREFIX = "txt-progress#"


def txt_slot_id(batch_id: str) -> str:
    """TXT enrich 슬롯 — 배치별. 분석 슬롯과 간섭 방지."""
    return f"{TXT_PROGRESS_PREFIX}{batch_id}"


class TxtEnrichWorker(QThread):
    """TXT 행 enrich — 공유 enrich 호출 + 결과 인도.

    inner AnalyzeWorker는 기동하지 않는다 — enrich 메서드 운반용.
    완료·취소 모두 finished_enrich로 인도한다 (취소는 부분 결과).
    """

    finished_enrich = Signal(str, list, dict)  # batch_id, entries, expanded

    def __init__(self, batch_id, entries, cfg, parent=None):
        super().__init__(parent)
        from minint.workers.analyzer import AnalyzeWorker

        self._batch_id = str(batch_id or "")
        self._entries = entries
        self._inner = AnalyzeWorker("", cfg or {}, deep=False)
        self._inner._canceled = False

    def stop(self) -> None:
        """취소 — 최대 probe 1회 뒤에 끝난다."""
        try:
            self._inner._canceled = True
        except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
            pass

    def run(self) -> None:
        import time as _time

        try:
            self._inner._tick_t0 = _time.monotonic()
        except Exception:  # noqa: BLE001, S110 — 시각 실패 시 n/m만
            pass
        try:
            out = self._inner._enrich_entries(
                self._entries, slot_id=txt_slot_id(self._batch_id),
                verb="loading...")
        except Exception:  # noqa: BLE001 — enrich 실패는 빈손 인도
            out = {}
        try:
            self.finished_enrich.emit(
                self._batch_id, list(self._entries), dict(out or {}))
        except Exception:  # noqa: BLE001, S110 — 인도 실패 무시
            pass
