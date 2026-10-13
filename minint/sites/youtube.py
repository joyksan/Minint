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
        # [M2a] 패키지 속성 경유 — 테스트 패치점(conftest td.*) 유지.
        from minint.pipeline import target_downloader as td

        if item.kind == ContentKind.LIVE:
            return td._download_youtube_live(ctx, item.url)
        return td._download_vod(ctx, item.url)

    def cookie_domains(self) -> tuple[str, ...]:
        # M2b — 핀고정 스냅샷 필터. 파티션 합집합 == 전역 allow (동작 동일).
        return ("youtube.com", "youtu.be", "google.com")

    def referer(self) -> str:
        return ""  # M2 — 현행 유튜브 Referer 사용 없음
