"""batch_query — 배치 데이터 조회 (core, Qt-free).

ui/task_card_batch에서 이관 (X-1b 소유 역전) — control·ui가 함께 쓰는
순수 데이터 함수. 배치 dict 형태만 읽는다.
"""
from __future__ import annotations


def batch_playlist_map(batch) -> dict[str, dict]:
    """멤버 URL → playlist 메타 — 폴더 2단용.

    Playlist행: {title: 서브플리명, url, page: {title: 배치명}}.
    비디오행: {title: 배치명, url: 출처} (1단).
    TXT 배치명은 확장자를 뗀다 (표시는 그대로).
    """
    out: dict[str, dict] = {}
    try:
        entries = [e for e in (batch.entries or []) if isinstance(e, dict)]
        expanded = batch.expanded if isinstance(batch.expanded, dict) else {}
        src = str(getattr(batch, "source_url", "") or "")
        top = str(getattr(batch, "title", "") or "")
        if str(getattr(batch, "kind", "") or "") == "txt" and top:
            import os as _os

            top = _os.path.splitext(top)[0]
    except Exception:  # noqa: BLE001 — 파손 시 빈값
        return {}
    for e in entries:
        try:
            u = str(e.get("url") or "")
            if not u:
                continue
            if str(e.get("kind") or "") == "Playlist":
                sub = str(e.get("title") or "") or u
                for v in expanded.get(u) or []:
                    if not isinstance(v, dict):
                        continue
                    vu = str(v.get("url") or "")
                    if vu and vu not in out:
                        out[vu] = {"title": sub, "url": u,
                                   "page": {"title": top}}
            elif u not in out:
                out[u] = {"title": top, "url": src}
        except Exception:  # noqa: BLE001 — 항목 실패 무시
            continue
    return out


def _batch_selected_videos(batch) -> list[str]:
    """다운로드 대상 비디오 URL — 확정 subset 평탄, 비어 있으면 전체."""
    try:
        entries = [e for e in (batch.entries or []) if isinstance(e, dict)]
        expanded = batch.expanded or {}
    except Exception:  # noqa: BLE001 — 목록 파손 시 빈값
        return []
    sel = []
    try:
        sel = list(batch.selected or [])
    except Exception:  # noqa: BLE001, S110 — 선택 파손 시 전체
        logger.debug("noqa: BLE001, S110 — 선택 파손 시 전체", exc_info=True)
        pass
    # [W-6] O(V²) 제거 — `in sel`·`not in out` 선형 탐색을 집합으로.
    sel_set = set(str(u or "") for u in sel)
    picked = [e for e in entries
              if not sel_set or str(e.get("url") or "") in sel_set]
    out: list[str] = []
    seen: set[str] = set()
    for e in picked:
        if str(e.get("kind") or "") == "Playlist":
            for v in expanded.get(e.get("url") or "") or []:
                if not isinstance(v, dict):
                    continue
                u = str(v.get("url") or "")
                if u and u not in seen:
                    seen.add(u)
                    out.append(u)
        else:
            u = str(e.get("url") or "")
            if u and u not in seen:
                seen.add(u)
                out.append(u)
    return out


def batch_member_info(batch) -> dict[str, dict]:
    """URL → flat 정보 — 오프라인 프리필터 운반용 (추가 요청 없음).

    분석 저장자산 그대로: 제목·길이·업로더·자막 유무. 다운로드 워커가
    디스크 대조(동명·길이·자막 치유)에 쓴다. `_batch_selected_videos`와
    같은 평탄 규칙이라 기동 집합과 어긋나지 않는다.
    """
    out: dict[str, dict] = {}
    try:
        entries = [e for e in (batch.entries or []) if isinstance(e, dict)]
        expanded = batch.expanded if isinstance(
            batch.expanded, dict) else {}
    except Exception:  # noqa: BLE001 — 목록 파손 시 빈값
        return out
    sel = []
    try:
        sel = list(batch.selected or [])
    except Exception:  # noqa: BLE001, S110 — 선택 파손 시 전체
        logger.debug("noqa: BLE001, S110 — 선택 파손 시 전체", exc_info=True)
        pass
    sel_set = set(str(u or "") for u in sel)
    picked = [e for e in entries
              if not sel_set or str(e.get("url") or "") in sel_set]

    def _put(u: str, src: dict) -> None:
        try:
            u = str(u or "")
            if not u or u in out or not isinstance(src, dict):
                return
            out[u] = {
                "title": str(src.get("title") or ""),
                "duration": src.get("duration"),
                "uploader": str(src.get("uploader") or ""),
                "has_subs": src.get("has_subs"),
                "has_live_chat": src.get("has_live_chat"),
            }
        except Exception:  # noqa: BLE001, S110 — 항목 실패 무시
            logger.debug("noqa: BLE001, S110 — 항목 실패 무시", exc_info=True)
            pass

    for e in picked:
        if str(e.get("kind") or "") == "Playlist":
            for v in expanded.get(e.get("url") or "") or []:
                if not isinstance(v, dict):
                    continue
                _put(str(v.get("url") or ""), v)
        else:
            _put(str(e.get("url") or ""), e)
    return out


