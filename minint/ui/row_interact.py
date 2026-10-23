"""row_interact — 모델 기반 클릭·호버 (Y-2c3a, 미배선).

블록 스캔·userData·문자열 역탐색 없음. 좌표→문자열→zone 전 과정이
모델 Row에서 닫힌다. 폰트박스 확대(hitbox)는 zone 경계에 흡수 —
버튼 글리프 ±반자까지 같은 액션 (§hitbox 합의).
"""
from __future__ import annotations

from PySide6.QtGui import QFontMetrics

from minint.foundation.diagnostics.log_emitter_service import display_width
from minint.ui.log_rows import Row


def zone_rects(text: str, zones, metrics) -> list:
    """zone → 픽셀 rect [(action, x0, x1)] — 누적 advance, 드리프트 없음.

    각 zone을 반자씩 넓히되 파이프 `|` 글리프는 침범 금지 (중립 유지).
    """
    n = len(text)
    adv = []
    for ch in text:
        try:
            adv.append(float(metrics.horizontalAdvance(ch)))
        except Exception:  # noqa: BLE001 — 측정 실패 시 0폭
            adv.append(0.0)
    cum = [0.0]
    for w in adv:
        cum.append(cum[-1] + w)
    out = []
    for action, s, e in zones or ():
        try:
            s = max(0, min(int(s), n))
            e = max(0, min(int(e), n))
        except (TypeError, ValueError):
            continue
        if e <= s:
            continue
        x0, x1 = cum[s], cum[e]
        # 좌측 절반만 확장 — 우측 확장은 다음 슬롯/파이프를 삼켜 중심이
        # 글리프보다 오른쪽으로 밀리는 결함 (retry +5px 실측).
        if s > 0 and text[s - 1] != "|":
            x0 -= adv[s - 1] / 2
        out.append((action, x0, x1))
    return out


def paint_metrics(view):
    """그리기 폰트 메트릭 — delegate 페인트와 동일 폰트 (드리프트 방지)."""
    try:
        delegate = view.itemDelegate()
        _font = getattr(delegate, "_font", None)
        if _font is not None:
            from PySide6.QtGui import QFontMetrics

            return QFontMetrics(_font)
    except Exception:  # noqa: BLE001, S110 — 폴백은 뷰 메트릭
        logger.debug("noqa: BLE001, S110 — 폴백은 뷰 메트릭", exc_info=True)
        pass
    return view.fontMetrics()


def hit_zone_at(row, x_px: float, metrics) -> tuple:
    """x 픽셀 → (zone 인덱스, 액션) (호버 하이라이트용)."""
    try:
        zones = tuple(getattr(row, "zones", None) or ())
        if not zones:
            return None, None
        rects = zone_rects(row.text, zones, metrics)
        for i, (action, x0, x1) in enumerate(rects):
            if x0 <= float(x_px) < x1:
                return i, action
    except Exception:  # noqa: BLE001, S110 — 판정 실패 시 무반응
        logger.debug("noqa: BLE001, S110 — 판정 실패 시 무반응", exc_info=True)
        pass
    return None, None


def hit_action_at(row, x_px: float, metrics) -> str | None:
    """x 픽셀 → 액션 (zone rect 직접 판정)."""
    _i, action = hit_zone_at(row, x_px, metrics)
    return action


def col_at_px(text: str, metrics, x_px: float) -> int:
    """x 픽셀 → 문자 컬럼 (실측 advance, 경계 반올림).

    글리프 경계 ±반폭까지 같은 컬럼 — 폰트 실측이라 CJK·이모지·
    가변폭도 어긋나지 않는다. `|` 구분자 위는 정확히 해당 컬럼.
    """
    try:
        if x_px <= 0:
            return 0
        acc = 0.0
        for col, ch in enumerate(text):
            try:
                w = float(metrics.horizontalAdvance(ch))
            except Exception:  # noqa: BLE001 — 측정 실패 시 스킵
                continue
            if acc + w / 2 >= x_px:
                return col
            acc += w
        return len(text)
    except Exception:  # noqa: BLE001 — 실패 시末端
        return len(text)


def col_at(text: str, char_w: float, x_px: float) -> int:
    """x 픽셀 → 문자 컬럼 (CJK 2폭 가중, 반올림)."""
    if char_w <= 0 or x_px <= 0:
        return 0
    col = 0
    acc = 0.0
    for ch in text:
        w = display_width(ch) * char_w
        if acc + w / 2 > x_px:
            break
        acc += w
        col += 1
    return col


def hit_zone(zones: tuple[tuple[str, int, int], ...], col: int) -> str | None:
    """zone 목록 + 컬럼 → 액션 (경계 포함)."""
    for action, s, e in zones:
        if s <= col < e:
            return action
    return None


def card_action_at(rows: list[Row], index: int, col: int) -> str | None:
    """카드 그룹 내 클릭 → 액션. L4 zone만 살아 있다."""
    if not (0 <= index < len(rows)):
        return None
    row = rows[index]
    if row.zones:
        return hit_zone(row.zones, col)
    return None


def l4_row_of(rows: list[Row], index: int) -> int | None:
    """index가 속한 카드의 L4 행 인덱스 (호버·리페인트용)."""
    if not (0 <= index < len(rows)):
        return None
    cid = rows[index].card_id
    if not cid:
        return None
    return next((i for i, r in enumerate(rows)
                 if r.card_id == cid and r.zones), None)


def char_width_of(font) -> float:
    """고정폭 기준자 — 스페이스 advance (0이면 폴백)."""
    try:
        w = float(QFontMetrics(font).horizontalAdvance(" "))
        return w if w > 0 else 7.0
    except Exception:  # noqa: BLE001 — 측정 실패 시 관성값
        return 7.0


def pick_hover_pointer(ri, pos_in_block, entry_mode) -> bool:
    """호버 포인터 판정 — 클릭 가능한 곳에만 손가락 커서.

    ENTRY: 체크박스 범위([•] 3칸, 블록 문자 2~4)만. 줄 통째 히트박스 금지.
    포맷 표: 데이터행 전체가 히트박스라 행이면 전부.
    ri None/bool, 범위 밖은 False (기본 I빔 유지 — 텍스트 선택 방해 금지).
    """
    if ri is None or isinstance(ri, bool):
        return False
    if entry_mode:
        return 2 <= pos_in_block < 5
    return True
