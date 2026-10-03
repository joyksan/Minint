"""test_healing_hud — HealingHudWidget 및 16블록 게이지 계약 검증."""
from __future__ import annotations

from minint.ui.components.healing_hud import (
    HealingHudWidget,
    format_healing_gauge,
    format_hud_line,
)


def test_gauge_formatting_exact_16_blocks():
    """16블록 Sleek Dash & Head 프레임리스 글리프 정확성 검증."""
    # 0%: 16개 Empty
    gauge_0 = format_healing_gauge(0.0)
    assert gauge_0 == "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈"
    assert len(gauge_0) == 16

    # 100%: 16개 Filled
    gauge_100 = format_healing_gauge(1.0)
    assert gauge_100 == "━━━━━━━━━━━━━━━━"
    assert len(gauge_100) == 16

    # 50%: 8개 채움 (7 Filled + 1 Head + 8 Empty)
    gauge_50 = format_healing_gauge(0.5)
    assert gauge_50 == "━━━━━━━╸┈┈┈┈┈┈┈┈"
    assert len(gauge_50) == 16

    # None / 비정상값 방어: Empty 16개
    assert format_healing_gauge(None) == "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈"
    assert format_healing_gauge(-0.5) == "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈"
    assert format_healing_gauge(1.5) == "━━━━━━━━━━━━━━━━"


def test_format_hud_line_structure():
    """4컬럼 고정폭 포맷 정렬 검증: STAGE(5) │ STATUS(5) │ SCOPE(5) │ MSG."""
    line = format_hud_line("DEPS", "WARN", "FFMP", "ffmpeg missing — restoring...")
    assert line.startswith("DEPS  │ WARN  │ FFMP  │ ")
    assert line == "DEPS  │ WARN  │ FFMP  │ ffmpeg missing — restoring..."


def test_healing_hud_slot_lifecycle(qapp):
    """HUD 슬롯 생성, 3줄 제자리 갱신, 병렬 확장 및 제거 수명주기 검증."""
    hud = HealingHudWidget()
    assert hud.active_slots_count == 0
    assert not hud.isVisible()

    # 1. 1줄 경고 등록 -> 위젯 가시화
    hud.on_warn("ffmpeg", "FFMP", "ffmpeg missing")
    assert hud.active_slots_count == 1
    assert hud.isVisible()

    slot = hud._slots["ffmpeg"]
    assert slot.lbl_warn.isVisible()
    assert "ffmpeg missing — restoring..." in slot.lbl_warn.text()
    assert not slot.lbl_run.isVisible()
    assert not slot.lbl_ok.isVisible()

    # 2. 2줄 진행률 갱신
    hud.on_progress("ffmpeg", "FFMP", pct=65, speed="12.4M/s", nm="47.6/47.6 MB", bar_frac=0.65)
    assert slot.lbl_run.isVisible()
    assert "DEPS  │ RUN   │ FFMP  │" in slot.lbl_run.text()
    assert "65%" in slot.lbl_run.text()
    assert "12.4M/s" in slot.lbl_run.text()
    assert "47.6/47.6 MB" in slot.lbl_run.text()
    assert "╸" in slot.lbl_run.text()

    # 3. 3줄 완료 마감
    hud.on_done("ffmpeg", "FFMP", "ffmpeg")
    assert slot.lbl_ok.isVisible()
    assert "DEPS  │ OK    │ FFMP  │ ffmpeg ready" in slot.lbl_ok.text()

    # 4. 2번째 모듈 병렬 확장 (pot)
    hud.on_warn("pot", "POT", "pot server preparing")
    assert hud.active_slots_count == 2
    assert "pot" in hud._slots

    # 5. 개별 슬롯 제거
    hud.clear_slot("ffmpeg")
    assert hud.active_slots_count == 1
    assert "ffmpeg" not in hud._slots
    assert hud.isVisible()  # pot이 남아 있으므로 표시 유지

    # 6. 전체 초기화 -> 위젯 자동 숨김
    hud.clear_all()
    assert hud.active_slots_count == 0
    assert not hud.isVisible()
