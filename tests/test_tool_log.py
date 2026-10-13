"""외부툴 설정 fit 회귀 테스트 (tool_log 모듈은 C-DEAD-CORE에서 삭제)."""
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_double_timestamp_absent():
    """이중 ts 금지 — [v4.0.0][13] TUI에서 ts는 **0개**다.

    종전 계약은 "TUI 컬럼 라인과 F12 스탬프가 합쳐져도 ts는 1개"였다.
    TUI 타임스탬프를 제거하면서 이 테스트의 **진짜 목적(시각 중복 금지)**은
    그대로 살아 있고, 기대값만 1 → 0으로 낮아진다. 시각이 필요한 곳은 F12과
    로그 파일이고, 그쪽은 `log_mirror.mirror_full_log()`이 독자적으로 찍는다.
    """
    import re

    from minint.foundation.diagnostics.log_emitter_service import format_log_line
    line = format_log_line(stage="DL", status="RUN", scope="YT",
                           pct=65.0, bar_frac=0.65, speed="12.4M/s", msg="title")
    ts = re.findall(r"\[\d{2}:\d{2}:\d{2}\]", line)
    assert len(ts) == 0, f"TUI 라인에 시각이 남았다: {line!r}"


def test_f12_keeps_timestamp_while_tui_drops_it():
    """[v4.0.0][13] TUI에서 시각을 빼도 **F12 시각은 반드시 남는다.**

    [왜 이 대칭이 계약인가] 사용자는 "TUI는 초 단절, 상세 로그는 시각 유지"를
    요구했다. 두 조판 경로는 완전히 분리되어 있다 —
      TUI: log_emitter_service.format_log_line()   (시각 없음)
      F12: log_mirror.mirror_full_log()            (time.strftime 직접 호출)
    그래서 TUI만 고쳐도 F12은 멀쩡하다. 이 테스트는 그 사실을 고정한다 —
    누군가 나중에 두 경로를 합치거나 F12 스탬프를 지우면 여기서 깨진다.

    [주의] 대역은 `_full_log_buf` deque를 **반드시** 갖고 있어야 한다.
    없으면 `mirror_full_log()`이 다이얼로그 폴백으로 빠져 시각이 사라져
    "계약 파손"처럼 보이는데, 실제로는 경로 차이일 뿐이다(실측 함정).
    """
    import re
    from collections import deque

    from minint.foundation.diagnostics.log_event import LogEvent
    from minint.ui import log_mirror

    class _FakeMain:
        def __init__(self):
            self._last_status_line = ""
            self._full_log_buf = deque(maxlen=4096)

    m = _FakeMain()
    log_mirror.mirror_event_full(
        m,
        LogEvent(stage="DL", status="RUN", scope="YT", msg="downloading",
                 layer="PIPE", module="youtube_vod"),
        False,
    )

    buf = list(m._full_log_buf)
    assert len(buf) == 1, f"F12 버퍼가 1건이어야 한다: {buf!r}"
    assert re.search(r"\[\d{2}:\d{2}:\d{2}\]", buf[0]), (
        f"F12 시각이 사라졌다: {buf[0]!r}"
    )
    # [2026-10-09] 어휘 토큰 [STAGE STATUS SCOPE] 뒤에 원문.
    tok = re.search(r"([A-Z]{1,5}) +([A-Z]{1,5}) +([A-Z-]{0,8}) {3}\s*(.*)$", buf[0])
    assert tok, f"어휘 토큰이 없다: {buf[0]!r}"
    assert (tok.group(1), tok.group(2), tok.group(3)) == ("DL", "RUN", "YOUTUBE"), tok.groups()
    assert tok.group(4) == "downloading", f"토큰 뒤 원문 없음: {buf[0]!r}"


def test_f12_raw_msg_no_double_stamp():
    """F12 원문 보존 — 컬럼 문자열이 아닌 msg 원문이 적재된다."""
    import minint.ui.main_window as main_module
    from minint.foundation.diagnostics.log_event import LogEvent

    class _FakeMain:
        def __init__(self):
            self.rendered = []
            self._last_status_line = ""

        def _mirror_full_log(self, line, is_status=False):
            self.rendered.append((line, is_status))

    m = _FakeMain()
    ev = LogEvent(stage="DL", status="RUN", scope="YT",
                  pct=65.0, bar_frac=0.65, speed="12.4M/s", msg="raw line")
    main_module.MainWindow._mirror_event_full(m, ev, False)
    # [2026-10-09] 어휘 토큰 뒤 msg 원문. 스탬프는 _mirror_full_log 1곳에서만.
    line = m.rendered[0][0]
    tok = re.search(r"([A-Z]{1,5}) +([A-Z]{1,5}) +([A-Z-]{0,8}) {3}\s*(.*)$", line)
    assert tok, f"어휘 토큰이 없다: {line!r}"
    assert (tok.group(1), tok.group(2), tok.group(3)) == ("DL", "RUN", "YOUTUBE"), tok.groups()
    assert tok.group(4) == "raw line", f"원문이 보존되지 않았다: {line!r}"
    assert len(m.rendered) == 1
    assert m.rendered[0][1] is False


def test_apply_post_opts_subtitles_thumbnail_chapters():
    from minint.core.client_opts import _apply_post_opts
    opts = _apply_post_opts({}, {"embed_subtitles": True, "subtitle_langs": "ko,en",
                                 "embed_thumbnail": True, "embed_chapters": True})
    assert opts["writesubtitles"] is True
    assert opts["subtitleslangs"] == ["ko", "en"]
    keys = [p["key"] for p in opts["postprocessors"]]
    assert "FFmpegSubtitlesConvertor" in keys
    assert "FFmpegEmbedSubtitle" in keys
    assert "EmbedThumbnail" in keys
    assert "FFmpegMetadata" in keys


def test_apply_post_opts_all_langs():
    from minint.core.client_opts import _apply_post_opts
    opts = _apply_post_opts({}, {"embed_subtitles": True, "subtitle_langs": "all"})
    assert opts.get("allsubtitles") is True
    # [live_chat 제외] JSON은 임베드 불가 — 받지도 않는다.
    assert opts.get("subtitleslangs") == ["all", "-live_chat"]


def test_apply_post_opts_off_is_clean():
    from minint.core.client_opts import _apply_post_opts
    opts = _apply_post_opts({}, {"embed_subtitles": False, "embed_thumbnail": False,
                                 "embed_chapters": False})
    assert opts.get("postprocessors") == []
    assert "writesubtitles" not in opts


def test_concurrent_fragments_fit():
    from minint.core.client_opts import _concurrent_fragments
    assert _concurrent_fragments({"fast_download": True, "concurrent_fragments": 8}) == 8
    assert _concurrent_fragments({"fast_download": False, "concurrent_fragments": 8}) == 1
    assert _concurrent_fragments({"fast_download": True}) == 4
    assert _concurrent_fragments({"fast_download": True, "concurrent_fragments": 99}) == 16


def test_streamlink_fully_removed():
    """[v3.10.0] Streamlink 완전 제거 — 실행 인자/설정 키/재수출/의존성 부재."""
    import minint.pipeline.target_downloader as td
    from minint.foundation import config

    # 1. target_downloader 재수출 및 실체 제거
    assert not hasattr(td, "_download_streamlink")
    # 2. 설정 키 제거
    assert "streamlink_quality" not in config.default_config()
    # 3. updater의 streamlink 업그레이드 경로 제거
    from minint.infra import updater
    assert not hasattr(updater, "_frozen_upgrade_streamlink")
    assert not hasattr(updater, "_extract_streamlink_whl")
    assert all(label != "streamlink" for label, _, _ in updater.PACKAGES)
    # 4. 앱 코드에 streamlink '실행/설정/의존' 형태 잔존 없음
    #    (제거 이력 서술 주석은 허용 — 테스트 관례: 호출 형태만 금지)
    import os
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    violations = (
        r'"streamlink',           # 실행 인자/설정값 리터럴
        r"'streamlink",
        r"import streamlink",     # import 문
        r"from streamlink",
        r"streamlink_quality",    # 설정 키
        r"cmd\s*=\s*\[\s*[\"']streamlink",
    )
    for rel in ("minint/pipeline/target_downloader/youtube_live.py",
                "minint/pipeline/target_downloader/dispatch.py",
                "minint/pipeline/target_downloader/__init__.py",
                "minint/core/config.py",
                "minint/ui/dialogs/settings.py",
                "minint/infra/updater.py"):
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            src = f.read()
        for pattern in violations:
            assert not re.search(pattern, src), f"streamlink 잔존({pattern}): {rel}"
    # 5. pyproject 의존성에서도 제거
    with open(os.path.join(root, "pyproject.toml"), encoding="utf-8") as f:
        assert "streamlink" not in f.read().lower()


def test_apply_post_opts_audio_codec_matrix():
    """6번 — audio_only면 컨테이너 연동 추출, webm은 원본 유지."""
    from minint.core.client_opts import _apply_post_opts

    mp3 = _apply_post_opts({}, {"audio_only": True, "container": "mp3"})
    assert {"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
            "preferredquality": "2"} in mp3["postprocessors"]
    assert mp3.get("final_ext") == "mp3"
    m4a = _apply_post_opts({}, {"audio_only": True, "container": "m4a"})
    assert next(p for p in m4a["postprocessors"]
                if p["key"] == "FFmpegExtractAudio")["preferredcodec"] == "m4a"
    assert m4a.get("final_ext") == "m4a"
    legacy = _apply_post_opts({}, {"audio_only": True, "container": "mp4"})
    assert next(p for p in legacy["postprocessors"]
                if p["key"] == "FFmpegExtractAudio")["preferredcodec"] == "mp3"
    keep = _apply_post_opts({}, {"audio_only": True, "container": "webm"})
    assert [p for p in keep["postprocessors"]
            if p["key"] == "FFmpegExtractAudio"] == []
    mkv = _apply_post_opts({}, {"audio_only": True, "container": "mkv"})
    assert [p for p in mkv["postprocessors"]
            if p["key"] == "FFmpegExtractAudio"] == []
    assert mkv.get("final_ext") == "mkv"
    remux = [p for p in mkv["postprocessors"]
             if p["key"] == "FFmpegVideoRemuxer"]
    assert remux and remux[0]["preferedformat"] == "mkv"
    off = _apply_post_opts({}, {"audio_only": False, "container": "mp3"})
    assert [p for p in off["postprocessors"]
            if p["key"] == "FFmpegExtractAudio"] == []
    assert [p for p in off["postprocessors"]
            if p["key"] == "FFmpegVideoRemuxer"] == []
    assert "final_ext" not in off
    keep = _apply_post_opts({}, {"audio_only": True, "container": "webm"})
    assert "final_ext" not in keep


def test_apply_post_opts_thumbnail_writes_file():
    """[A-5 실측] 썸네일 임베드는 writethumbnail 없으면 무음 스킵된다."""
    from minint.core.client_opts import _apply_post_opts

    on = _apply_post_opts({}, {"embed_thumbnail": True})
    assert on.get("writethumbnail") is True
    assert "EmbedThumbnail" in [p["key"] for p in on["postprocessors"]]
    off = _apply_post_opts({}, {"embed_thumbnail": False})
    assert "writethumbnail" not in off


def test_apply_post_opts_thumbnail_skipped_for_webm():
    """[4종 실측] webm 산출물은 PP 미지원이라 주입 자체를 생략한다."""
    from minint.core.client_opts import _apply_post_opts

    webm = _apply_post_opts(
        {}, {"audio_only": True, "container": "webm", "embed_thumbnail": True})
    assert "EmbedThumbnail" not in [p["key"] for p in webm["postprocessors"]]
    assert "writethumbnail" not in webm
    mp3 = _apply_post_opts(
        {}, {"audio_only": True, "container": "mp3", "embed_thumbnail": True})
    assert "EmbedThumbnail" in [p["key"] for p in mp3["postprocessors"]]


def test_apply_post_opts_metadata_before_thumbnail():
    """[순서] Metadata가 썸네일보다 먼저 — 업스트림과 동일.

    반대로 하면 Metadata(`m4a`는 `-vn`)가 방금 박은 커버를 지운다 (4종 실측).
    """
    from minint.core.client_opts import _apply_post_opts

    opts = _apply_post_opts(
        {}, {"embed_thumbnail": True, "embed_chapters": True})
    keys = [p["key"] for p in opts["postprocessors"]]
    assert keys.index("FFmpegMetadata") < keys.index("EmbedThumbnail"), keys


def test_audio_container_options_are_real_exts():
    """6번 — 오디오 선택지 값은 실제 확장자 (A-5 사용자 지정 순서)."""
    from minint.ui.dialogs.custom_combo import AUDIO_CONTAINER_OPTIONS

    assert [k for k, _v in AUDIO_CONTAINER_OPTIONS] == ["mkv", "mp3", "m4a", "webm"]


def test_split_head_hint_no_double_render():
    """[중복 렌더 방지] 전문+힌트 결합 시 꼬리가 두 번 나오지 않는다."""
    from minint.ui.dialogs.custom_combo import _split_head_hint

    sep = "  ·  "
    head, found, tail = _split_head_hint(
        "mp3   ·  MP3 192k (convert)", "MP3 192k (convert)", sep)
    assert (head, found, tail) == ("mp3 ", True, "MP3 192k (convert)")
    # 힌트 없으면 기존 partition 폴백.
    assert _split_head_hint("a  ·  b", None, sep) == ("a", "  ·  ", "b")
    assert _split_head_hint("plain", None, sep) == ("plain", "", "")
