# tests/test_log_event_schema.py
"""LogEvent 스키마 확장 필드(level, audit_only, detail) 계약 검증 단위 테스트."""

import pytest

from minint.core.diagnostics.log_event import LogEvent, safe_log_msg


def test_log_event_default_fields():
    """기본 필드값 계약 검증."""
    ev = LogEvent()
    assert ev.stage == "SYS"
    assert ev.status == "OK"
    assert ev.scope == "-"
    assert ev.msg == ""
    assert ev.detail == ""
    assert ev.level == "INFO"
    assert ev.audit_only is False
    assert ev.is_status is False
    assert ev.is_progress is False
    assert ev.rendered is False


def test_log_event_custom_dual_projection_fields():
    """듀얼 투영 및 Zero Redundancy 필드 할당 검증."""
    ev = LogEvent(
        stage="SYS",
        status="OK",
        scope="CFG",
        msg="set resolution=1080p",
        detail="stack trace / full config dump",
        level="DEBUG",
        audit_only=True,
    )
    assert ev.stage == "SYS"
    assert ev.status == "OK"
    assert ev.scope == "CFG"
    assert ev.msg == "set resolution=1080p"
    assert ev.detail == "stack trace / full config dump"
    assert ev.level == "DEBUG"
    assert ev.audit_only is True


def test_safe_log_msg_with_new_fields():
    """safe_log_msg()가 확장된 LogEvent에서도 안전하게 msg를 추출하는지 검증."""
    ev = LogEvent(
        stage="DEPS",
        status="RUN",
        scope="NET",
        msg="fetching binaries",
        detail="GET https://api.github.com/...",
        audit_only=False,
    )
    assert safe_log_msg(ev) == "fetching binaries"


def test_log_event_slots_contract():
    """slots=True 계약으로 인해 정의되지 않은 임의 속성 주입이 거부되는지 검증."""
    ev = LogEvent()
    with pytest.raises(AttributeError):
        ev.undefined_field = 123

