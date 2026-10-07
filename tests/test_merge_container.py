"""R6: 컨테이너 판정이 입력 구조로 — selector 재매칭 폐지."""

from types import SimpleNamespace


def _ctx(v_sel="", a_sel="auto", container="mp4", max_res="none", audio_only=False):
    return SimpleNamespace(
        v_sel=v_sel, a_sel=a_sel,
        cfg={"container": container, "max_video_res": max_res,
             "audio_only": audio_only},
    )


def test_auto_select_opens_mkv():
    """자동 선택은 VP9 가능 — mp4 요청이면 mkv로 연다."""
    from minint.pipeline.target_downloader.options import _merge_container_for

    assert _merge_container_for(_ctx()) == "mkv"


def test_explicit_id_with_bv_inside_does_not_open():
    """ID에 bv가 들어간 명시 선택은 오판하지 않는다 (R6)."""
    from minint.pipeline.target_downloader.options import _merge_container_for

    assert _merge_container_for(_ctx(v_sel="xbv", a_sel="140")) == "mp4"


def test_explicit_bv_opens():
    """bv 명시는 VP9 가능으로 본다 (기존 동작 보존)."""
    from minint.pipeline.target_downloader.options import _merge_container_for

    assert _merge_container_for(_ctx(v_sel="bv", a_sel="auto")) == "mkv"
