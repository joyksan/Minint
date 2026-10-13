"""사이트 레지스트리 (M1) — dict 등록·조회, if/elif 금지.

M5 증명: 신사이트는 `HANDLERS` 1행 + 파일 1개로 추가된다.
"""
from minint.sites.chzzk import ChzzkHandler
from minint.sites.generic import GenericHandler
from minint.sites.protocol import SiteHandler
from minint.sites.youtube import YoutubeHandler

HANDLERS: dict[str, SiteHandler] = {
    h.key: h
    for h in (YoutubeHandler(), ChzzkHandler(), GenericHandler())
}


def resolve(url: str, extractor_key=None) -> SiteHandler:
    """URL·추출기 키 → 핸들러. 미등록은 generic (VOD 시도)."""
    from minint.foundation.site_detector import resolve_site

    handler = HANDLERS.get(resolve_site(url, extractor_key))
    if handler is not None:
        return handler
    return HANDLERS["generic"]
