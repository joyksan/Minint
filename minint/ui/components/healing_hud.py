"""healing_hud — 자가 치유 3줄 HUD 위젯 (LOGGING_POLICY §3 정합).

LOGGING_POLICY §3 및 HANDOVER 규격에 따른 Sleek Dash & Head 프레임리스 16블록
(Filled '━', Head '╸', Empty '┈') 조판과 영문 미니멀 로깅을 엄격 준수합니다.

3줄 조판 규격:
  1줄 경고: DEPS  │ WARN  │ <SCOPE> │ <cause> — restoring...
  2줄 진행: DEPS  │ RUN   │ <SCOPE> │ <GAUGE> · <PCT>% · <SPEED> · <NM> · downloading...
  3줄 완료: DEPS  │ OK    │ <SCOPE> │ <name> ready (또는 server running)
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from minint.ui import theme

# 16블록 프레임리스 게이지 글리프 사양 (LOGGING_POLICY §3)
_GAUGE_FILLED = "━"  # U+2501
_GAUGE_HEAD = "╸"    # U+2578
_GAUGE_EMPTY = "┈"   # U+2508
_GAUGE_WIDTH = 16


def format_healing_gauge(bar_frac: float | None, width: int = _GAUGE_WIDTH) -> str:
    """16블록 Sleek Dash & Head 프레임리스 진행률 바를 조판한다."""
    if bar_frac is None:
        return _GAUGE_EMPTY * width
    try:
        frac = min(max(float(bar_frac), 0.0), 1.0)
    except (TypeError, ValueError):
        return _GAUGE_EMPTY * width

    fill_count = round(frac * width)
    empty_count = width - fill_count

    if fill_count <= 0:
        return _GAUGE_EMPTY * width
    if fill_count >= width:
        return _GAUGE_FILLED * width

    body = _GAUGE_FILLED * (fill_count - 1)
    return f"{body}{_GAUGE_HEAD}{_GAUGE_EMPTY * empty_count}"


def format_hud_line(stage: str, status: str, scope: str, msg: str) -> str:
    """4컬럼 고정폭 포맷 라인 생성: STAGE(5) │ STATUS(5) │ SCOPE(5) │ MSG."""
    stg = f"{stage:<5}"[:5]
    sts = f"{status:<5}"[:5]
    scp = f"{scope:<5}"[:5]
    return f"{stg} │ {sts} │ {scp} │ {msg}"


class _ModuleSlotWidget(QFrame):
    """단일 모듈 전담 3줄 HUD 슬롯 위젯."""

    def __init__(self, module_id: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.module_id = module_id
        self.setStyleSheet(
            "QFrame { background-color: #0d0d0d; border-bottom: 1px solid #1a1a1a; padding: 2px; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(2)

        self.lbl_warn = QLabel(self)
        self.lbl_warn.setFont(theme.get_tui_font(10))
        self.lbl_warn.setStyleSheet("color: #ce9178;")  # WARN: 주황

        self.lbl_run = QLabel(self)
        self.lbl_run.setFont(theme.get_tui_font(10))
        self.lbl_run.setStyleSheet("color: #4ec9b0;")   # RUN: 청록

        self.lbl_ok = QLabel(self)
        self.lbl_ok.setFont(theme.get_tui_font(10))
        self.lbl_ok.setStyleSheet("color: #6a9955;")    # OK: 녹색

        layout.addWidget(self.lbl_warn)
        layout.addWidget(self.lbl_run)
        layout.addWidget(self.lbl_ok)

        self.lbl_warn.setVisible(False)
        self.lbl_run.setVisible(False)
        self.lbl_ok.setVisible(False)

    def set_warn(self, scope: str, cause: str) -> None:
        text = format_hud_line("DEPS", "WARN", scope, f"{cause} — restoring...")
        self.lbl_warn.setText(text)
        self.lbl_warn.setVisible(True)

    def set_progress(
        self,
        scope: str,
        pct: int | None = None,
        speed: str = "",
        nm: str = "",
        bar_frac: float | None = None,
        msg: str = "downloading...",
    ) -> None:
        gauge = format_healing_gauge(bar_frac)
        pct_str = f"{pct:>3}%" if pct is not None else "    "
        parts = [gauge, pct_str]
        if speed:
            parts.append(f"{speed:>8}")
        if nm:
            parts.append(f"{nm:>14}")
        parts.append(msg)
        body = " · ".join(parts)
        text = format_hud_line("DEPS", "RUN", scope, body)
        self.lbl_run.setText(text)
        self.lbl_run.setVisible(True)

    def set_done(self, scope: str, name: str) -> None:
        text = format_hud_line("DEPS", "OK", scope, f"{name} ready")
        self.lbl_ok.setText(text)
        self.lbl_ok.setVisible(True)


class HealingHudWidget(QWidget):
    """자가 치유 3줄 HUD 통합 위젯 (N개 모듈 병렬 확장)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setStyleSheet("background-color: #0d0d0d; border-bottom: 1px solid #222222;")
        self._slots: dict[str, _ModuleSlotWidget] = {}

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

        # 초기에는 숨김 상태
        self.setVisible(False)

    def _ensure_slot(self, module_id: str) -> _ModuleSlotWidget:
        if module_id not in self._slots:
            slot = _ModuleSlotWidget(module_id, self)
            self._slots[module_id] = slot
            self._layout.addWidget(slot)
            self.setVisible(True)
        return self._slots[module_id]

    def on_warn(self, module_id: str, scope: str, cause: str) -> None:
        """1줄 경고 등록: DEPS │ WARN │ <SCOPE> │ <cause> — restoring..."""
        slot = self._ensure_slot(module_id)
        slot.set_warn(scope, cause)

    def on_progress(
        self,
        module_id: str,
        scope: str,
        pct: int | None = None,
        speed: str = "",
        nm: str = "",
        bar_frac: float | None = None,
        msg: str = "downloading...",
    ) -> None:
        """2줄 진행률 갱신: DEPS │ RUN │ <SCOPE> │ <GAUGE> · <PCT>% · <SPEED> · <NM> · downloading..."""
        slot = self._ensure_slot(module_id)
        slot.set_progress(
            scope=scope,
            pct=pct,
            speed=speed,
            nm=nm,
            bar_frac=bar_frac,
            msg=msg,
        )

    def on_done(self, module_id: str, scope: str, name: str) -> None:
        """3줄 완료 등록: DEPS │ OK │ <SCOPE> │ <name> ready"""
        slot = self._ensure_slot(module_id)
        slot.set_done(scope, name)

    def clear_slot(self, module_id: str) -> None:
        """특정 모듈 슬롯 제거."""
        slot = self._slots.pop(module_id, None)
        if slot is not None:
            self._layout.removeWidget(slot)
            slot.deleteLater()
        if not self._slots:
            self.setVisible(False)

    def clear_all(self) -> None:
        """모든 슬롯 초기화 및 위젯 숨김."""
        for slot in self._slots.values():
            self._layout.removeWidget(slot)
            slot.deleteLater()
        self._slots.clear()
        self.setVisible(False)

    @property
    def active_slots_count(self) -> int:
        return len(self._slots)
