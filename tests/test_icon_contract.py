"""아이콘 크로스 플랫폼 계약 테스트.

[계약 검증]
1. Windows(.ico), macOS(.icns), 공용(.png) 아이콘 파일이 assets/icons/에 물리적으로 존재한다.
2. 각 아이콘 파일은 PySide6 QIcon으로 정상 로드된다 (isNull() == False).
3. config.resolve_icon_path()는 실행 플랫폼(Windows/macOS/Linux)에 맞는 아이콘을 우선적으로 선택한다.
"""
import os
import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication, QIcon

from chzzktube.core import config

_REPO = Path(__file__).resolve().parent.parent


def test_icon_files_exist_on_disk():
    """모든 타깃 플랫폼 아이콘 파일이 올바른 경로에 실제로 존재하고 비어있지 않다."""
    win_ico = _REPO / "assets" / "icons" / "win" / "icon.ico"
    mac_icns = _REPO / "assets" / "icons" / "mac" / "icon.icns"
    common_png = _REPO / "assets" / "icons" / "icon.png"

    assert win_ico.is_file(), f"Windows 아이콘 부재: {win_ico}"
    assert win_ico.stat().st_size > 0

    assert mac_icns.is_file(), f"macOS 아이콘 부재: {mac_icns}"
    assert mac_icns.stat().st_size > 0

    assert common_png.is_file(), f"공용 PNG 아이콘 부재: {common_png}"
    assert common_png.stat().st_size > 0


def test_qicon_loads_all_icon_variants():
    """PySide6 QIcon이 .ico, .icns, .png 파일을 손상 없이 파싱할 수 있다."""
    # QGuiApplication 인스턴스 확보 (QIcon 초기화에 필요할 수 있음)
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication([])

    win_ico_path = str(_REPO / "assets" / "icons" / "win" / "icon.ico")
    mac_icns_path = str(_REPO / "assets" / "icons" / "mac" / "icon.icns")
    common_png_path = str(_REPO / "assets" / "icons" / "icon.png")

    ico = QIcon(win_ico_path)
    assert not ico.isNull(), f"QIcon이 Windows ico 파싱 실패: {win_ico_path}"

    icns = QIcon(mac_icns_path)
    assert not icns.isNull(), f"QIcon이 macOS icns 파싱 실패: {mac_icns_path}"

    png = QIcon(common_png_path)
    assert not png.isNull(), f"QIcon이 공용 png 파싱 실패: {common_png_path}"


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
    assert linux_path.endswith("icon.png")
