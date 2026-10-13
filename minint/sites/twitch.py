"""Twitch 핸들러 (M5a 증명) — existing-file 수정 없이 추가된 제3 사이트.

VOD는 yt-dlp 순정(`_download_vod`)에 위임 — 새 다운로드 로직 없음.
신규파일 1 + registry 등록 1줄로 E2E가 돈다.
"""
from minint.pipeline import live_recorder_handler as _lr
from minint.pipeline.classifier_service import ContentKind
from minint.sites import youtube_vod as _vod_mod


class TwitchHandler:
    key = "twitch"

    def match(self, url: str) -> bool:
        return "twitch.tv" in str(url or "").lower()

    def classify(self, url: str) -> str:
        return ""  # kind 판정은 classifier_service (M2와 동일)

    def download(self, ctx, item) -> bool | str:
        # [M6] shim 제거 — 모듈 경유 직접 참조.
        # LIVE 릴레이는 yt-dlp 포맷 추출+ffmpeg 구조라 사이트 불문 동일
        # (함수명은 유튜브 유산 — M6 이후 개명 검토).
        if item.kind == ContentKind.LIVE:
            return _lr.download_youtube_live(ctx, item.url)
        return _vod_mod._download_vod(ctx, item.url)

    def cookie_domains(self) -> tuple[str, ...]:
        return ()  # 전역 allow (generic과 동일 — 필요한 쿠키를 모른다)

    def referer(self) -> str:
        return ""
