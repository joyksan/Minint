"""M3a variants carry DoD — 순서·내용 parity + task 적재."""

from minint.core.task_model import DownloadTask, TaskState
from minint.media.kinds import MediaKind
from minint.media.variant import FormatVariant, variants_from_lists

V = [
    {"id": "399", "ext": "mp4", "label": "1080p"},
    {"id": "251", "ext": "webm", "label": "opus"},
]
A = [
    {"id": "140", "ext": "m4a", "label": "128k"},
]


def test_adapter_order_and_kind():
    vs = variants_from_lists(V, A)
    assert [(v.id, v.kind) for v in vs] == [
        ("399", MediaKind.VIDEO), ("251", MediaKind.VIDEO), ("140", MediaKind.AUDIO)]
    assert [v.sort_keys for v in vs] == [(0,), (1,), (2,)]
    assert [v.label for v in vs] == ["1080p", "opus", "128k"]


def test_adapter_empty_and_junk():
    assert variants_from_lists([], []) == []
    assert variants_from_lists(None, None) == []
    vs = variants_from_lists(["x", None, {"id": "1"}], [])
    assert [v.id for v in vs] == ["1"]


def test_task_variants_carry():
    t = DownloadTask(url="https://youtu.be/x", state=TaskState.QUEUED)
    t.variants = variants_from_lists(V, A)
    assert len(t.variants) == 3
    assert all(isinstance(v, FormatVariant) for v in t.variants)
    assert t.variants[0].id == "399"
    assert t.variants[0].meta == V[0]  # 원본 참조
