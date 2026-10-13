"""포맷 단일 리스트 원자 (M0 동결). v_list/a_list 듀얼 삭제 (M3) 후 유일 경로."""
from dataclasses import dataclass, field

from minint.media.kinds import MediaKind


@dataclass(frozen=True)
class FormatVariant:
    """비디오 2건·이미지 N건·오디오 1건 — 동일 코드 경로."""

    kind: MediaKind
    ext: str
    label: str
    sort_keys: tuple = field(default_factory=tuple)
