"""M4 카드 스키마 DoD — spec 계약 + IMAGE 목업 렌더 + 기존 parity."""

from minint.cards.render import l3_mode, render_l2
from minint.cards.spec import L3Mode
from minint.core.task_model import DownloadTask, TaskState
from minint.media.kinds import MediaKind
from minint.media.variant import FormatVariant
from minint.ui.task_card_text import (
    _line2,
    l2_segments,
    render_task_card,
    spec_for_task,
)


def _img_task() -> DownloadTask:
    t = DownloadTask(url="https://example.com/pic.jpg", state=TaskState.QUEUED)
    t.kind = "image"
    t.title = "pic"
    t.variants = [
        FormatVariant(id="full", kind=MediaKind.IMAGE, ext="jpg",
                      label="4000x3000", sort_keys=(0,)),
        FormatVariant(id="thumb", kind=MediaKind.IMAGE, ext="jpg",
                      label="800x600", sort_keys=(1,)),
    ]
    return t


def test_spec_contract_parity():
    """spec fields join == _line2 (단일 규칙)."""
    t = DownloadTask(url="https://youtu.be/x", state=TaskState.QUEUED)
    t.kind = "vod"
    t.title = "t"
    spec = spec_for_task(t)
    assert render_l2(spec) == _line2(t)
    assert spec.l3 == L3Mode.DETERMINATE


def test_l3_mode_matrix():
    assert l3_mode(True, True) == L3Mode.INDETERMINATE
    assert l3_mode(True, False) == L3Mode.DETERMINATE
    assert l3_mode(False, True) == L3Mode.DETERMINATE


def test_image_mock_renders_without_crash():
    """M4 DoD — fields 선언만으로 깨짐 없는 렌더."""
    t = _img_task()
    segs = l2_segments(t)
    assert segs and all(s[0] for s in segs)
    line = _line2(t)
    assert "4000x3000" in line and "800x600" in line
    _l1, l2, _l3, _l4 = render_task_card(t)
    assert l2.endswith(line) or line in l2
    spec = spec_for_task(t)
    assert spec.l3 == L3Mode.DETERMINATE
    assert render_l2(spec) == line


def test_live_downloading_indeterminate():
    t = _img_task()
    t.state = TaskState.DOWNLOADING
    t.kind = "live"
    assert spec_for_task(t).l3 == L3Mode.INDETERMINATE
