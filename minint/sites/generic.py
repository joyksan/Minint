"""범용 핸들러 (M1) — 미등록 URL 폴백. 제3 사이트 기본값 (EXT 뭉개기 대체)."""


class GenericHandler:
    key = "generic"

    def match(self, url: str) -> bool:
        return False  # 직접 매칭 안 함 — registry 폴백 전용

    def classify(self, url: str) -> str:
        return ""  # kind 판정은 classifier_service (M2 흡수 예정)

    def download(self, ctx, item) -> bool | str:
        from minint.pipeline.target_downloader.youtube_vod import _download_vod

        return _download_vod(ctx, item.url)

    def cookie_domains(self) -> tuple[str, ...]:
        return ()

    def referer(self) -> str:
        return ""
