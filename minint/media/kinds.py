"""미디어 종류 축 (M0 동결). 사이트축·수명축과 직교 — `ContentKind` 폭발 대체."""
import enum


class MediaKind(enum.Enum):
    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"
    GALLERY = "gallery"


class Lifecycle(enum.Enum):
    """수명축 — `resolve_live_state` SSOT 흡수처 (M1). LIVE는 종류가 아니다."""

    LIVE = "live"
    OVER = "over"
    UPCOMING = "upcoming"
    UNKNOWN = "unknown"
