"""카드 조판 스키마 (M0 동결). 렌더러는 순회만 — `if video/if chzzk` 0건 계약 (M4)."""
import enum
from dataclasses import dataclass, field


class L3Mode(enum.Enum):
    DETERMINATE = "determinate"
    INDETERMINATE = "indeterminate"  # LIVE 바운스바 일반화


@dataclass(frozen=True)
class CardField:
    key: str
    label: str
    role: str = ""  # M4 — spans 역할 (미지정 시 렌더 기본)


@dataclass(frozen=True)
class CardAction:
    id: str
    label: str


@dataclass(frozen=True)
class CardSpec:
    title: str
    fields: tuple = field(default_factory=tuple)  # L2 — CardField[]
    l3: L3Mode = L3Mode.DETERMINATE  # L3 진행률
    actions: tuple = field(default_factory=tuple)  # L4 — CardAction[]
