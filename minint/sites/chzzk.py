"""치지직 핸들러 (M1) — dispatch 분기 껍데기 이식, 로직 개선 금지."""
from minint.pipeline.classifier_service import ContentKind


class ChzzkHandler:
    key = "chzzk"

    def match(self, url: str) -> bool:
        return "chzzk.naver.com" in str(url or "").lower()

    def classify(self, url: str) -> str:
        return ""  # kind 판정은 classifier_service (M2 흡수 예정)

    def download(self, ctx, item) -> bool | str:
        # [M2a] 패키지 속성 경유 — 테스트 패치점 유지.
        from minint.pipeline import target_downloader as td

        if item.kind == ContentKind.LIVE:
            return td._download_chzzk_live(ctx, item.url)
        if item.kind == ContentKind.CLIP:
            return td._download_chzzk(ctx, item.url, "clip")
        return td._download_chzzk(ctx, item.url, "vod")

    def cookie_domains(self) -> tuple[str, ...]:
        # M2b — chzzk.naver.com ⊂ naver.com (접미사 매칭).
        return ("naver.com",)

    def referer(self) -> str:
        return "https://chzzk.naver.com/"  # chzzk.py:57·live_recorder:227 현행값
