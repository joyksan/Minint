"""YouTube 핸들러 (M1) — dispatch 분기 껍데기 이식, 로직 개선 금지."""
from minint.pipeline import live_recorder_handler as _lr
from minint.pipeline.classifier_service import ContentKind
from minint.sites import youtube_vod as _vod_mod


class YoutubeHandler:
    key = "youtube"

    def match(self, url: str) -> bool:
        u = str(url or "").lower()
        return "youtube.com" in u or "youtu.be" in u

    def classify(self, url: str) -> str:
        return ""  # kind 판정은 classifier_service (M2 흡수 예정)

    def download(self, ctx, item) -> bool | str:
        # [M6] shim 제거 — 모듈 경유 직접 참조 (패치점 유지: 호출마다 속성 조회).
        if item.kind == ContentKind.LIVE:
            return _lr.download_youtube_live(ctx, item.url)
        return _vod_mod._download_vod(ctx, item.url)

    def cookie_domains(self) -> tuple[str, ...]:
        # M2b — 핀고정 스냅샷 필터. 파티션 합집합 == 전역 allow (동작 동일).
        return ("youtube.com", "youtu.be", "google.com")

    def referer(self) -> str:
        return ""  # M2 — 현행 유튜브 Referer 사용 없음
