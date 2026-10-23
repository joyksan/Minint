"""minint/workers/txt_enrich.py - TXT 배치 enrich 드라이버 (T-3).

TXT는 컨테이너가 없어 flat 첫응답이 없다 — 행마다 1응답씩 받아야 해서
드라이버(=껍데기)가 새로 필요하다. 푸는 일은 전부 공유 `_enrich_entries`
1회 호출에 위임한다 (병렬4·취소·재시도·live 표식 상속, 신규 풀 금지).
"""
from PySide6.QtCore import QThread, Signal

from minint.foundation.site_detector import resolve_site

TXT_PROGRESS_PREFIX = "txt-progress#"


def is_chzzk_row(url: str) -> bool:
    """치지직 행 — yt-dlp probe 불가(tvcast 구경로만 지원)라 enrich 제외.
    T-18(chzzk API enrich)이 메운다. 그전까지 껍데기 유지·활성."""
    try:
        return resolve_site(url) == "chzzk"
    except Exception:  # noqa: BLE001 — 판정 실패 시 enrich (안전측)
        return False


def txt_slot_id(batch_id: str) -> str:
    """TXT enrich 슬롯 — 배치별. 분석 슬롯과 간섭 방지."""
    return f"{TXT_PROGRESS_PREFIX}{batch_id}"


class TxtEnrichWorker(QThread):
    """TXT 행 enrich — 공유 enrich 호출 + 결과 인도.

    inner AnalyzeWorker는 기동하지 않는다 — enrich 메서드 운반용.
    완료·취소 모두 finished_enrich로 인도한다 (취소는 부분 결과).
    """

    finished_enrich = Signal(str, list, dict, int)  # batch_id, entries, expanded, gen

    def __init__(self, batch_id, entries, cfg, parent=None, gen=0):
        super().__init__(parent)
        from minint.workers.analyzer import AnalyzeWorker

        self._batch_id = str(batch_id or "")
        self._gen = int(gen or 0)
        self._entries = entries
        self._inner = AnalyzeWorker("", cfg or {}, deep=False)
        self._inner._canceled = False

    def stop(self) -> None:
        """취소 — 최대 probe 1회 뒤에 끝난다."""
        try:
            self._inner._canceled = True
        except Exception:  # noqa: BLE001, S110 — 중단 실패 무시
            logger.debug("noqa: BLE001, S110 — 중단 실패 무시", exc_info=True)
            pass

    def _resolve_chzzk_lives(self) -> None:
        """치지직 live행 API 조회 — 제목 + 상태 (T-18).

        yt-dlp probe가 chzzk custom 경로를 못 풀어 전원 unreachable
        오표식된다. live-detail 1콜로 제목·상태를 확정한다.
        OPEN → live (기존 제외 기계). CLOSE → unreachable + ended 표식
        (END 렌더·제외). VOD·클립행은 손대지 않는다 (껍데기 유지).
        행별 격리 — 1행 실패가 나머지를 막지 않는다.
        """
        try:
            from minint.sites.chzzk_api import analyze_chzzk_live_api
        except Exception:  # noqa: BLE001 — 임포트 실패 시 전행 껍데기
            return
        for e in list(self._entries or []):
            try:
                if bool(getattr(self._inner, "_canceled", False)):
                    return
                if not isinstance(e, dict):
                    continue
                u = str(e.get("url") or "")
                low = u.lower()
                if resolve_site(u) != "chzzk" or "/live/" not in low:
                    continue
                try:
                    info = analyze_chzzk_live_api(u)
                except Exception as _ex:  # noqa: BLE001 — API 실패 시 코드 기록
                    try:
                        from minint.workers.analyzer import _record_error_code

                        _record_error_code(e, _ex)
                    except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                        logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
                        pass
                    continue
                if not isinstance(info, dict):
                    continue
                if info.get("title") and not str(e.get("title") or "").strip():
                    e["title"] = str(info["title"])
                st = str(info.get("live_status") or "").upper()
                if st == "PROGRESS":
                    e["live_state"] = "live"
                elif st == "CLOSE":
                    e["live_state"] = "ended"
                    e["unreachable"] = True
            except Exception:  # noqa: BLE001 — 행 실패 무시
                continue

    def run(self) -> None:
        import time as _time

        try:
            self._inner._tick_t0 = _time.monotonic()
        except Exception:  # noqa: BLE001, S110 — 시각 실패 시 n/m만
            logger.debug("noqa: BLE001, S110 — 시각 실패 시 n/m만", exc_info=True)
            pass
        try:
            self._resolve_chzzk_lives()
        except Exception:  # noqa: BLE001, S110 — 조회 실패 무시
            logger.debug("noqa: BLE001, S110 — 조회 실패 무시", exc_info=True)
            pass
        try:
            rest = [e for e in (self._entries or [])
                    if isinstance(e, dict)
                    and not is_chzzk_row(str(e.get("url") or ""))]
            out = self._inner._enrich_entries(
                rest, slot_id=txt_slot_id(self._batch_id),
                verb="loading...") if rest else {}
        except Exception:  # noqa: BLE001 — enrich 실패는 빈손 인도
            out = {}
        try:
            self.finished_enrich.emit(
                self._batch_id, list(self._entries), dict(out or {}),
                self._gen)
        except Exception:  # noqa: BLE001, S110 — 인도 실패 무시
            logger.debug("noqa: BLE001, S110 — 인도 실패 무시", exc_info=True)
            pass
