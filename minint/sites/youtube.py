"""YouTube 핸들러 (M1) — dispatch 분기 껍데기 이식, 로직 개선 금지."""
from minint.pipeline.classifier_service import ContentKind


class YoutubeHandler:
    key = "youtube"

    def match(self, url: str) -> bool:
        u = str(url or "").lower()
        return "youtube.com" in u or "youtu.be" in u

    def classify(self, url: str) -> str:
        return ""  # kind 판정은 classifier_service (M2 흡수 예정)

    def download(self, ctx, item) -> bool | str:
        from minint.pipeline.target_downloader.youtube_live import (
            _download_youtube_live,
        )
        from minint.pipeline.target_downloader.youtube_vod import _download_vod

        if item.kind == ContentKind.LIVE:
            return _download_youtube_live(ctx, item.url)
        return _download_vod(ctx, item.url)

    def cookie_domains(self) -> tuple[str, ...]:
        return ()  # M2 — 현행 코드에 사이트별 상수 없음 (발명 금지)

    def referer(self) -> str:
        return ""  # M2 — 현행 유튜브 Referer 사용 없음
