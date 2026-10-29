"""테스트 전용 뷰 호출 어댑터 — P2-7 위임 삭제 마이그레이션.

실제 창은 컨트롤러를 직접 호출한다. 레거시 대역이 자체 메서드를 가진
경우에만 그 메서드로 폴백해, 테스트가 위임 껍데기에 결합하지 않게 한다.
"""
from __future__ import annotations

from typing import Any

_CONTROLLERS = ("_pick_ctrl", "analyze_coord", "download_coord")


def call_view(obj: Any, name: str, *args: Any, **kwargs: Any) -> Any:
    for attr in _CONTROLLERS:
        ctrl = getattr(obj, attr, None)
        if ctrl is None:
            continue
        method = getattr(ctrl, name, None)
        if callable(method):
            return method(*args, **kwargs)
    return getattr(obj, name)(*args, **kwargs)
