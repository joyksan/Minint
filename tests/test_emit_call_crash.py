"""A0 회귀: 발행 호출 시그니처 크래시 6건 재발 방지.

`raw_log.raw(EVENT)` 1인자 호출은 `TypeError: missing 'msg'`로 죽고,
`emit_event(..., url=)`은 지원하지 않는 kwarg라 죽는다.
둘 다 호출 즉시 터지므로 직접 호출로 계약한다.
"""

from types import SimpleNamespace
from unittest.mock import patch

from minint.foundation.diagnostics.log_emitter_service import emit_component
from minint.pipeline.target_downloader.error import _emit_skip_log
from minint.pipeline.target_downloader.youtube_vod import (
    _emit_vod_success,
    _provision_log_func,
)


def _ctx():
    return SimpleNamespace()


def _item():
    return SimpleNamespace(url="https://youtu.be/abcDEFghijk")


def test_vod_success_emits_once_without_crash():
    calls = []
    with patch(
        "minint.pipeline.target_downloader.youtube_vod.raw_log", autospec=True
    ) as raw_mod:
        raw_mod.raw.side_effect = lambda *a, **k: calls.append((a, k))
        _emit_vod_success(_ctx(), {"title": "t"})
    assert len(calls) == 1
    assert calls[0][0][0] == "dl"


def test_skip_log_emits_once_without_crash():
    calls = []
    with patch(
        "minint.pipeline.target_downloader.error.raw_log", autospec=True
    ) as raw_mod:
        raw_mod.raw.side_effect = lambda *a, **k: calls.append((a, k))
        _emit_skip_log(_ctx(), _item(), "age/member gated")
    assert len(calls) == 1
    assert calls[0][0][0] == "dl"


def test_provision_bridge_emits_without_crash():
    calls = []
    emit = _provision_log_func()
    evt = emit_component("DEPS", "RUN", "YTDL", "x")
    with patch(
        "minint.pipeline.target_downloader.youtube_vod.raw_log", autospec=True
    ) as raw_mod:
        raw_mod.raw.side_effect = lambda *a, **k: calls.append((a, k))
        emit(evt, is_status=True)
    assert len(calls) == 1
    assert calls[0][0][0] == "provisioning"
