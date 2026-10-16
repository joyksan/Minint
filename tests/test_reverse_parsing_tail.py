"""B8: 잔여 역파싱 제거 — 삭제·구조화·유지 판정."""


def test_dead_parsers_are_gone():
    """죽은 판정기 삭제 — import 자체가 실패해야 한다."""
    import minint.foundation.diagnostics.log_emitter_service as le
    import minint.pipeline.progress_emitter_service as pe
    import minint.pipeline.target_downloader.naming as nm
    import minint.ui.log_console as lc

    for mod, name in (
        (le, "is_tui_line"), (nm, "_is_youtube_live_url"),
        (pe, "_dl_spec"), (lc, "insert_after_ready"),
    ):
        assert not hasattr(mod, name), f"사망 코드 잔류: {name}"


def test_dedupe_uses_struct_keys():
    """ID만 다른 variant가 소실되지 않는다 (B-F5)."""
    from minint.core.client_opts import _dedupe_by_label

    fmts = [
        {"id": "hls-a", "height": 720, "tbr": 1000, "vcodec": "avc",
         "label": "720p · 1M"},
        {"id": "hls-b", "height": 720, "tbr": 1000, "vcodec": "avc",
         "label": "720p · 1M"},
    ]
    out = _dedupe_by_label(fmts)
    assert [f["id"] for f in out] == ["hls-a", "hls-b"], "실포맷 소실"


def test_channel_single_pass():
    """채널 판정이 1차로 통합됐다 (C-F11)."""
    from minint.core.content_type import detect_content_type

    assert detect_content_type("https://www.youtube.com/@ch") == "channel"
    assert detect_content_type("https://www.youtube.com/channel/UCx") == "channel"
    assert detect_content_type("https://www.youtube.com/watch?v=abcdefghijk") == "video"


def test_env_summary_single_source():
    """버전 요약이 단일 헬퍼에서 나온다 (C-F10)."""
    from minint.infra.provisioning.verdict import Gate
    from minint.infra.updater import summarize_env_versions

    results = [
        ("ytdlp", "OK", "2026.8.19 at /p", Gate.OK),
        ("ffmpeg", "OK", "7.1 at /p", Gate.OK),
    ]
    s = summarize_env_versions(results)
    assert "ytdlp 2026.8.19" in s and "ffmpeg 7.1" in s


def test_stamped_flag_plumbing():
    """event 경로는 미스탬프 확정으로 찍는다 (A-F7)."""
    from minint.ui import log_mirror as lm

    got = {}

    class T:
        _full_log_buf = None
        verbose_win = None

        def _mirror_full_log(self, line, is_status=False):
            got["line"] = line

    lm.mirror_full_log(T(), "[12:00:00] body", stamped=False)
    assert got["line"] == "[12:00:00] body"


def test_combo_hint_role(qapp):
    """힌트가 모델 역할로 보관된다 (A-F9)."""
    from PySide6.QtCore import Qt

    from minint.ui.dialogs.custom_combo import CustomComboBox, HintRole

    cb = CustomComboBox()
    cb.addItem("mkv  ·  all codecs")
    cb.setItemData(0, "all codecs", HintRole)
    assert cb.itemData(0, HintRole) == "all codecs"
    assert cb.itemData(0, Qt.ItemDataRole.UserRole) is None


def test_platform_tag_marks_use_brand_colors():
    """플랫폼 칩은 콤보 전용 태그 — 순서 고정 (YOUTUBE, CHZZK), 로그 브랜드와 분리 소유 (C3)."""
    from minint.ui.dialogs.custom_combo import _COMBO_MARKS, platform_tag_marks

    assert platform_tag_marks() == _COMBO_MARKS
    assert platform_tag_marks() == (
        ("YOUTUBE", "#C96374"),
        ("CHZZK", "#58B89C"),
    )
    # [T1 핀] 로그 브랜드 톤다운 값 — 콤보와 별개로 고정 (C4 Editorial Ice).
    from minint.ui import theme

    assert theme.LOG_COLOR_TAG_YOUTUBE == "#C96374"
    assert theme.LOG_COLOR_TAG_CHZZK == "#58B89C"


def test_platform_tags_paint_without_crash(qapp):
    """태그 행 렌더가 죽지 않는다 — 우측 정렬 작은 글씨."""
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QStyleOptionViewItem

    from minint.ui.dialogs.custom_combo import (
        AUDIO_CONTAINER_OPTIONS,
        CustomComboBox,
        HintRole,
    )

    cb = CustomComboBox()
    cb.show_platform_tags = True
    cb.resize(520, 30)
    for k, v in AUDIO_CONTAINER_OPTIONS:
        cb.addItem(v, k)
    sep = cb._DIM_HINT_SEP
    for i in range(cb.count()):
        _head, found, tail = cb.itemText(i).partition(sep)
        if found:
            cb.setItemData(i, tail, HintRole)
    img = QImage(520, 30 * cb.count(), QImage.Format.Format_ARGB32)
    img.fill(0x0D0D0D)
    p = QPainter(img)
    try:
        opt = QStyleOptionViewItem()
        opt.rect = p.viewport()
        for i in range(cb.count()):
            idx = cb.model().index(i, 0)
            cb._delegate.paint(p, opt, idx)
    finally:
        p.end()
    assert cb.show_platform_tags is True


def test_platform_tag_marks_filter():
    """행별 지원 플랫폼 필터 — 순서 유지, 미지정 양쪽."""
    from minint.ui.dialogs.custom_combo import platform_tag_marks

    assert [t for t, _c in platform_tag_marks(["CHZZK"])] == ["CHZZK"]
    assert [t for t, _c in platform_tag_marks(None)] == ["YOUTUBE", "CHZZK"]
    assert [t for t, _c in platform_tag_marks([])] == ["YOUTUBE", "CHZZK"]


def test_audio_rows_carry_platform_roles(qapp):
    """오디오행 PlatformRole — mp3만 양쪽, 나머지 YOUTUBE."""
    from unittest.mock import patch

    from minint.ui.dialogs.custom_combo import PlatformRole
    from minint.ui.dialogs.settings import SettingsDialog

    dlg = SettingsDialog()
    try:
        dlg.cfg = {"container": "mp3", "audio_only": True,
                   "filename_prefix": "none", "filename_suffix": "id"}
        with patch.object(dlg, "save_cfg"):
            dlg._populate_container(True)
            got = {}
            for i in range(dlg.cb_container.count()):
                got[dlg.cb_container.itemData(i)] = list(
                    dlg.cb_container.itemData(i, PlatformRole) or [])
        assert got["mp3"] == ["YOUTUBE", "CHZZK"], got
        assert got["mkv"] == ["YOUTUBE", "CHZZK"], got
        assert got["m4a"] == ["YOUTUBE"], got
        assert got["webm"] == ["YOUTUBE"], got
    finally:
        dlg.deleteLater()
        qapp.processEvents()


def test_video_rows_carry_platform_roles(qapp):
    """비디오행 — mkv/mp4 양쪽, webm YOUTUBE만."""
    from unittest.mock import patch

    from minint.ui.dialogs.custom_combo import PlatformRole
    from minint.ui.dialogs.settings import SettingsDialog

    dlg = SettingsDialog()
    try:
        dlg.cfg = {"container": "mp4", "audio_only": False,
                   "filename_prefix": "none", "filename_suffix": "id"}
        with patch.object(dlg, "save_cfg"):
            dlg._populate_container(False)
            got = {}
            for i in range(dlg.cb_container.count()):
                got[dlg.cb_container.itemData(i)] = list(
                    dlg.cb_container.itemData(i, PlatformRole) or [])
        assert got["mkv"] == ["YOUTUBE", "CHZZK"], got
        assert got["mp4"] == ["YOUTUBE", "CHZZK"], got
        assert got["webm"] == ["YOUTUBE"], got
    finally:
        dlg.deleteLater()
        qapp.processEvents()
