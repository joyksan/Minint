"""사이트 레지스트리 (M1) — dict 등록·조회, if/elif 금지.

M5 증명: 신사이트는 `HANDLERS` 1행 + 파일 1개로 추가된다.
"""
from minint.sites.chzzk import ChzzkHandler
from minint.sites.generic import GenericHandler
from minint.sites.protocol import SiteHandler
from minint.sites.twitch import TwitchHandler
from minint.sites.youtube import YoutubeHandler

HANDLERS: dict[str, SiteHandler] = {
    h.key: h
    for h in (YoutubeHandler(), ChzzkHandler(), TwitchHandler(), GenericHandler())
}


def resolve(url: str, extractor_key=None) -> SiteHandler:
    """URL·추출기 키 → 핸들러. 미등록은 generic (VOD 시도).

    [M5a] resolve_site가 generic일 때만 등록 핸들러의 match()를 본다 —
    extractor_key 우선(BUG-20)은 그대로. 신사이트는 등록 1줄로 라우팅된다.
    기존 youtube/chzzk 판정 불변.
    """
    from minint.foundation.site_detector import resolve_site

    key = resolve_site(url, extractor_key)
    if key != "generic":
        handler = HANDLERS.get(key)
        if handler is not None:
            return handler
    for handler in HANDLERS.values():
        if handler.key == "generic":
            continue
        try:
            if handler.match(url):
                return handler
        except Exception:  # noqa: BLE001 — 매칭 실패 시 다음 핸들러
            continue
    return HANDLERS["generic"]
