"""단일 렌더러 순수 루프 (M4) — 사이트·미디어 분기 금지.

TUI 텍스트 규칙만 둔다. spans 역할·클릭 geometry는 호출부 소유.
"""
from minint.cards.spec import CardSpec, L3Mode


def l3_mode(is_downloading: bool, is_live: bool) -> L3Mode:
    """LIVE 녹화중 → INDETERMINATE (바운스 일반화), 나머지 DETERMINATE."""
    if is_downloading and is_live:
        return L3Mode.INDETERMINATE
    return L3Mode.DETERMINATE


def render_l2(spec: CardSpec) -> str:
    """L2 텍스트 — fields 순회 join (단일 규칙, trailing-space 포함)."""
    return "".join(f.label for f in spec.fields)
