"""아이콘 크로스 플랫폼 계약 테스트.

[계약 검증]
1. Windows(.ico, 256x256 .png), macOS(.icns, 1024x1024 .png) 아이콘 파일이 assets/icons/에 물리적으로 존재한다.
2. 각 아이콘 파일은 PySide6 QIcon 및 QImage로 정상 로드된다 (isNull() == False).
3. config.resolve_icon_path()는 실행 플랫폼(Windows/macOS/Linux)에 맞는 최적 아이콘을 선택한다.
4. config.resolve_png_icon_path()는 플랫폼별 최적 PNG 아이콘을 선택한다.
"""
import os
import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication, QIcon, QImage

from chzzktube.core import config

_REPO = Path(__file__).resolve().parent.parent


def test_icon_files_exist_on_disk():
    """모든 타깃 플랫폼 아이콘 파일이 올바른 경로에 실제로 존재하고 비어있지 않다."""
    win_ico = _REPO / "assets" / "icons" / "win" / "icon.ico"
    win_png = _REPO / "assets" / "icons" / "win" / "icon.png"
    mac_icns = _REPO / "assets" / "icons" / "mac" / "icon.icns"
    mac_png = _REPO / "assets" / "icons" / "mac" / "icon.png"

    assert win_ico.is_file(), f"Windows ICO 부재: {win_ico}"
    assert win_ico.stat().st_size > 0

    assert win_png.is_file(), f"Windows PNG 부재: {win_png}"
    assert win_png.stat().st_size > 0

    assert mac_icns.is_file(), f"macOS ICNS 부재: {mac_icns}"
    assert mac_icns.stat().st_size > 0

    assert mac_png.is_file(), f"macOS PNG 부재: {mac_png}"
    assert mac_png.stat().st_size > 0


def test_qicon_loads_all_icon_variants():
    """PySide6 QIcon 및 QImage가 .ico, .icns, .png 파일을 손상 없이 파싱할 수 있다."""
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication([])

    win_ico_path = str(_REPO / "assets" / "icons" / "win" / "icon.ico")
    win_png_path = str(_REPO / "assets" / "icons" / "win" / "icon.png")
    mac_icns_path = str(_REPO / "assets" / "icons" / "mac" / "icon.icns")
    mac_png_path = str(_REPO / "assets" / "icons" / "mac" / "icon.png")

    ico = QIcon(win_ico_path)
    assert not ico.isNull(), f"QIcon이 Windows ico 파싱 실패: {win_ico_path}"

    icns = QIcon(mac_icns_path)
    assert not icns.isNull(), f"QIcon이 macOS icns 파싱 실패: {mac_icns_path}"

    win_img = QImage(win_png_path)
    assert not win_img.isNull(), f"QImage가 Windows png 파싱 실패: {win_png_path}"
    assert win_img.width() >= 256 and win_img.width() == win_img.height(), (
        f"Windows PNG 정사각형 규격 확인 (실제: {win_img.width()}x{win_img.height()})"
    )

    mac_img = QImage(mac_png_path)
    assert not mac_img.isNull(), f"QImage가 macOS png 파싱 실패: {mac_png_path}"
    assert mac_img.width() >= 256 and mac_img.width() == mac_img.height(), (
        f"macOS PNG 정사각형 규격 확인 (실제: {mac_img.width()}x{mac_img.height()})"
    )


def test_resolve_icon_path_by_platform(monkeypatch):
    """플랫폼 분기에 따라 기대되는 플랫폼 아이콘이 반환된다."""
    # 1. Windows 환경
    monkeypatch.setattr(config.sys, "platform", "win32")
    win_path = config.resolve_icon_path()
    assert os.path.exists(win_path)
    assert win_path.endswith("win\\icon.ico") or win_path.endswith("win/icon.ico")

    # 2. macOS 환경
    monkeypatch.setattr(config.sys, "platform", "darwin")
    mac_path = config.resolve_icon_path()
    assert os.path.exists(mac_path)
    assert mac_path.endswith("mac\\icon.icns") or mac_path.endswith("mac/icon.icns")

    # 3. Linux 환경
    monkeypatch.setattr(config.sys, "platform", "linux")
    linux_path = config.resolve_icon_path()
    assert os.path.exists(linux_path)
    assert linux_path.endswith("win\\icon.png") or linux_path.endswith("win/icon.png")


def test_resolve_png_icon_path_by_platform(monkeypatch):
    """PNG 전용 리졸버가 플랫폼에 맞는 해상도의 PNG 경로를 반환한다."""
    # macOS: 1024x1024 우선
    monkeypatch.setattr(config.sys, "platform", "darwin")
    mac_png = config.resolve_png_icon_path()
    assert os.path.exists(mac_png)
    assert mac_png.endswith("mac\\icon.png") or mac_png.endswith("mac/icon.png")

    # Windows / Linux: 256x256 우선
    monkeypatch.setattr(config.sys, "platform", "win32")
    win_png = config.resolve_png_icon_path()
    assert os.path.exists(win_png)
    assert win_png.endswith("win\\icon.png") or win_png.endswith("win/icon.png")
