# tests/test_log_event_schema.py
"""LogEvent 스키마 확장 필드(level, audit_only, detail) 계약 검증 단위 테스트."""

import pytest

from minint.foundation.diagnostics.log_event import LogEvent, safe_log_msg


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
    assert ev.title == ""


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


def test_log_event_layer_module_fields():
    """[v4.0.0 Plan 11] F12 3칼럼 관측성 layer, module 필드 계약 검증."""
    ev = LogEvent(layer="PIPE", module="youtube_vod")
    assert ev.layer == "PIPE"
    assert ev.module == "youtube_vod"


def test_sanitize_module_name_abbreviations():
    """[v4.0.0 Plan 11] 역할 접미사 제거 및 표준 축약어 치환 검증."""
    from minint.foundation.diagnostics.log_event import sanitize_module_name

    assert sanitize_module_name("progress_emitter_service") == "progress_emit"
    assert sanitize_module_name("media_library") == "media_lib"
    assert sanitize_module_name("dep_fault_signal") == "dep_fault_sig"
    assert sanitize_module_name("pot_coordinator") == "pot_coord"
    assert sanitize_module_name("pot_manager") == "pot_mgr"
    assert sanitize_module_name("payload_manifest") == "payload_mnfst"
    assert sanitize_module_name("format_picker_overlay") == "fmt_picker"
    assert sanitize_module_name("main_window") == "main_win"
    assert sanitize_module_name("speed_window") == "speed_win"
    assert sanitize_module_name("live_recorder_handler") == "live_rec"
    assert sanitize_module_name("") == "-"
    assert len(sanitize_module_name("progress_emitter_service")) <= 13


