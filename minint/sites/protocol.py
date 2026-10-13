"""사이트 플러그인 계약 (M0 동결 — 구현 없음, 이후 전 마일스톤의 컴파일 기준)."""
from typing import Protocol


class SiteHandler(Protocol):
    """유일한 사이트 지식 보유처. 사이트별 분기는 전부 `registry.resolve` 위임."""

    key: str

    def match(self, url: str) -> bool:
        """이 핸들러가 담당하는 URL인지."""
        ...

    def classify(self, url: str) -> str:
        """kind 판정 (VOD/LIVE/CLIP/PLAYLIST…) — 도메인 `in` 체인 대체."""
        ...

    def download(self, url: str, dest: str) -> str:
        """산출물 경로 반환. 쿠키·Referer·후처리는 핸들러 내부 (M2)."""
        ...

    def cookie_domains(self) -> tuple[str, ...]:
        """`cookies.py` 분산 하드코딩 대체 (M2 단일 출처)."""
        ...

    def referer(self) -> str:
        """핸들러별 Referer — 호출부 분기 대체."""
        ...
