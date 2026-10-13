"""범용 핸들러 (M1) — 미등록 URL 폴백. 제3 사이트 기본값 (EXT 뭉개기 대체)."""


class GenericHandler:
    key = "generic"

    def match(self, url: str) -> bool:
        return False  # 직접 매칭 안 함 — registry 폴백 전용

    def classify(self, url: str) -> str:
        return ""  # kind 판정은 classifier_service (M2 흡수 예정)

    def download(self, ctx, item) -> bool | str:
        # [M2a] 패키지 속성 경유 — 테스트 패치점 유지.
        from minint.pipeline import target_downloader as td

        return td._download_vod(ctx, item.url)

    def cookie_domains(self) -> tuple[str, ...]:
        # 미확인 사이트는 무제한 (전역 allow) — 필요한 쿠키를 모른다.
        return ()

    def referer(self) -> str:
        return ""
