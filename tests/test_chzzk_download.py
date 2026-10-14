"""치지직 다운로드 — 포맷 URL 사용 계약 (실측: 전수 SKIP).

[왜 이 테스트가 있는가]
`_download_chzzk`가 API 결과의 최상위 `stream_url`을 요구했는데,
VOD·클립·라이브 API는 그 키를 절대 안 준다. 결과: 분석 OK 뒤
다운로드 100% `no stream url` SKIP. 포맷별 `url`이 진짜 스트림이다.
"""

from types import SimpleNamespace


def _muxed_formats():
    """합성(muxed) 포맷 — 치지직 실측형 (V+A 한 진입)."""
    return [
        {"id": "720p", "height": 720, "fps": 30, "bitrate": 1000,
         "url": "https://cdn.example/v720.mp4", "ext": "mp4",
         "protocol": "https", "vcodec": "H.264", "acodec": "AAC"},
        {"id": "1080p", "height": 1080, "fps": 60, "bitrate": 2000,
         "url": "https://cdn.example/v1080.mp4", "ext": "mp4",
         "protocol": "https", "vcodec": "H.264", "acodec": "AAC"},
    ]


def _ctx(tmp_path):
    return SimpleNamespace(
        cfg={"download_path": str(tmp_path)},
        current_item=SimpleNamespace(url="https://chzzk.naver.com/video/1"),
        failed_targets=[],
        v_sel="auto",
        a_sel="auto",
    )


def _vod_info():
    return {
        "title": "t", "video_no": "1", "channel_name": "c",
        "formats": [
            {"id": "PD_720P", "height": 720, "bitrate": 1000,
             "url": "https://cdn.example/v720.mp4",
             "vcodec": "H.264", "acodec": "AAC"},
            {"id": "PD_1080P", "height": 1080, "bitrate": 2000,
             "url": "https://cdn.example/v1080.mp4",
             "vcodec": "H.264", "acodec": "AAC"},
        ],
    }


def test_vod_download_uses_best_format_url(monkeypatch, tmp_path):
    """포맷 url로 받는다 — 최상위 stream_url 요구 금지."""
    import minint.sites.chzzk_downloader as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api", lambda url: _vod_info())
    got = {}
    monkeypatch.setattr(
        chzzk_mod, "_http_download",
        lambda ctx, url, out: got.setdefault("url", url) or True)

    assert chzzk_mod._download_chzzk(_ctx(tmp_path), "https://x", "vod") is True
    assert got["url"] == "https://cdn.example/v1080.mp4"


def test_vod_download_honors_picked_id(monkeypatch, tmp_path):
    """선택된 포맷 id가 있으면 그것을 받는다."""
    import minint.sites.chzzk_downloader as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api", lambda url: _vod_info())
    got = {}
    monkeypatch.setattr(
        chzzk_mod, "_http_download",
        lambda ctx, url, out: got.setdefault("url", url) or True)

    ctx = _ctx(tmp_path)
    ctx.v_sel = "PD_720P"
    assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
    assert got["url"] == "https://cdn.example/v720.mp4"


def test_no_usable_format_skips_honestly(monkeypatch, tmp_path):
    """받을 URL이 정말 없으면 스킵 — 침묵 실패가 아니라 명시."""
    import minint.sites.chzzk_downloader as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "formats": []})
    assert chzzk_mod._download_chzzk(_ctx(tmp_path), "https://x", "vod") == "skip"


def test_live_url_falls_back_to_live_handler(monkeypatch, tmp_path):
    """VOD API가 빈손이면 /live/ URL은 라이브 핸들러로 넘긴다.

    [왜 핸들러에서 폴백하는가] 분류기는 URL 추측 금지 계약이 있다.
    핸들러는 API 판정(PROGRESS)이 나올 때만 라이브로 간다 — 추측이 아니라
    확인 후 위임이다.
    """
    import minint.sites.chzzk_downloader as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "formats": []})
    called = {}
    monkeypatch.setattr(
        chzzk_mod, "_download_chzzk_live",
        lambda ctx, url: called.setdefault("live", True) or True)

    ctx = _ctx(tmp_path)
    assert chzzk_mod._download_chzzk(
        ctx, "https://chzzk.naver.com/live/abc123", "vod") is True
    assert called == {"live": True}


def test_ended_live_skips_not_fails(monkeypatch, tmp_path):
    """종료된 라이브는 FAIL이 아니라 스킵이다 — 다시보기가 없으니까."""
    import minint.sites.chzzk_downloader as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "formats": []})
    monkeypatch.setattr(
        chzzk_mod, "_download_chzzk_live",
        lambda ctx, url: (_ for _ in ()).throw(RuntimeError("chzzk live offline")))

    assert chzzk_mod._download_chzzk(
        _ctx(tmp_path), "https://chzzk.naver.com/live/abc123", "vod") == "skip"


def test_output_lands_in_download_path(monkeypatch, tmp_path):
    """출력은 download_path 안 — CWD 낙하 금지 (실측: 프로젝트 폴더행)."""
    import os

    import minint.sites.chzzk_downloader as chzzk_mod

    monkeypatch.setattr(
        chzzk_mod, "analyze_chzzk_vod_api",
        lambda url: {"title": "t", "video_no": "1", "channel_name": "c",
                     "formats": [{"id": "PD_720P", "height": 720,
                                  "bitrate": 1000,
                                  "url": "https://cdn.example/v.mp4"}]})
    got = {}
    monkeypatch.setattr(
        chzzk_mod, "_http_download",
        lambda ctx, url, out: got.setdefault("out", out) or True)

    sub = tmp_path / "Downloads"
    ctx = _ctx(tmp_path)
    ctx.cfg = {"download_path": str(sub)}
    assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
    assert os.path.dirname(got["out"]) == str(sub)


def test_http_download_canceled_before_start(tmp_path):
    """시작 전 취소면 네트워크 손도 안 대고 부분도 지운다."""
    from types import SimpleNamespace

    import minint.sites.chzzk_downloader as chzzk_mod
    from minint.pipeline.progress_emitter_service import UserCanceledDownload

    out = tmp_path / "partial.mp4"
    out.write_bytes(b"junk")
    ctx = SimpleNamespace(state={"canceled": True})
    try:
        chzzk_mod._http_download(ctx, "https://cdn.example/v.mp4", str(out))
    except UserCanceledDownload:
        pass
    else:
        raise AssertionError("cancel must raise")
    assert not out.exists()


def test_http_download_writes_bytes_and_ticks(tmp_path, monkeypatch):
    """정상 수신은 파일에 실기록 + 속도창에 누적한다."""
    from types import SimpleNamespace

    import minint.sites.chzzk_downloader as chzzk_mod

    payload = [b"ab" * 1000, b"cd" * 1000, b""]

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def getheader(self, name):
            return "4000" if name == "Content-Length" else None

        def read(self, n=-1):
            return payload.pop(0)

    monkeypatch.setattr(
        "urllib.request.urlopen", lambda req, timeout=None: _Resp())
    added = []
    ctx = SimpleNamespace(
        state={}, speed_win=SimpleNamespace(
            add=lambda n: added.append(n), speed=lambda: 1000.0))
    out = tmp_path / "v.mp4"
    assert chzzk_mod._http_download(
        ctx, "https://cdn.example/v.mp4", str(out)) is True
    assert out.read_bytes() == b"ab" * 1000 + b"cd" * 1000
    assert sum(added) == 4000


class TestChzzkAudioSplit:
    """[A-3] 합성 진입 V+A 분리 — 같은 id, 오디오 facet만."""

    def test_analyzer_emits_derived_audio_list(self, qapp, monkeypatch):
        """분석기가 합성 포맷에서 오디오 목록을 파생한다 (a_list 버림 금지)."""
        import minint.workers.analyzer as aw_mod
        from minint.workers.analyzer import AnalyzeWorker

        monkeypatch.setattr(
            aw_mod, "analyze_chzzk_vod_api",
            lambda url: {"title": "t", "formats": _muxed_formats()})
        got = []
        w = AnalyzeWorker("https://chzzk.naver.com/video/1", cfg={})
        w.result_ready.connect(got.append)
        w.run()
        data = got[0]
        from minint.media.variant import split_variant_dicts

        rv, ra = split_variant_dicts(data["variants"])
        assert [e["id"] for e in rv] == ["720p", "1080p"]
        # 오디오행은 같은 id, 코덱 facet만 — 비트레이트는 미상이라 비운다.
        assert [e["id"] for e in ra] == ["720p", "1080p"]
        assert all(e["acodec"] == "AAC" for e in ra)
        assert all(not e.get("abr") for e in ra)

    def test_pick_format_honors_audio_sel(self):
        """오디오 전용이면 a_sel 우선 — 같은 파일에 닿는다."""
        import minint.sites.chzzk_downloader as chzzk_mod

        ctx = SimpleNamespace(
            cfg={"audio_only": True}, v_sel="auto", a_sel="720p")
        fmt = chzzk_mod._pick_chzzk_format(ctx, _muxed_formats())
        assert fmt["url"] == "https://cdn.example/v720.mp4"

    def test_pick_format_keeps_video_priority_normally(self):
        """일반 모드는 기존대로 비디오 선택 우선."""
        import minint.sites.chzzk_downloader as chzzk_mod

        ctx = SimpleNamespace(cfg={}, v_sel="720p", a_sel="1080p")
        fmt = chzzk_mod._pick_chzzk_format(ctx, _muxed_formats())
        assert fmt["url"] == "https://cdn.example/v720.mp4"

    def test_live_selection_honors_audio_sel(self):
        """라이브 선택도 오디오 전용이면 a_sel 우선."""
        import minint.sites.chzzk_downloader as chzzk_mod

        ctx = SimpleNamespace(
            cfg={"audio_only": True, "max_video_res": "none"},
            v_sel="auto", a_sel="720p")
        fmt = chzzk_mod._select_chzzk_live_format(ctx, _muxed_formats())
        assert fmt["url"] == "https://cdn.example/v720.mp4"


class TestDispatchFailedTargets:
    """[실패 누적 계약] 핸들러는 `ctx.failed_targets`에 적재한다.

    DownloadContext에 필드가 없어 dispatch 진입 시 주입한다 (2026-10-10 실측:
    `ctx.failed_targets` AttributeError가 진짜 403 download failed를 가렸다).
    """

    def test_ctx_failed_targets_injected(self, monkeypatch):
        from types import SimpleNamespace

        import minint.pipeline.target_downloader.dispatch as dispatch_mod
        from minint.pipeline.classifier_service import (
            ClassifiedTarget,
            ContentKind,
            StreamCapability,
        )
        from minint.pipeline.target_downloader.error import _emit_error_log

        ctx = SimpleNamespace(cfg={})  # failed_targets 없음
        assert not hasattr(ctx, "failed_targets")
        failed = []

        def _boom(self, ctx, item):
            _emit_error_log(ctx, item.url, "boom", ctx.failed_targets)
            return False

        monkeypatch.setattr(
            "minint.sites.youtube.YoutubeHandler.download", _boom)
        item = ClassifiedTarget(
            url="https://youtu.be/x", title="t", kind=ContentKind.VOD,
            capability=StreamCapability(has_video=True, has_audio=True),
            platform_tag="YT",
        )
        assert dispatch_mod.download_target(ctx, item, failed) is False
        assert failed and failed[0][0] == "https://youtu.be/x"


class TestChzzkBrandOnce:
    """[브랜드 1회] 치지직 후속줄은 TAG 블랭크 — YT와 동일."""

    def test_http_ticks_blank(self, tmp_path, monkeypatch):
        import time
        from types import SimpleNamespace

        import minint.sites.chzzk_downloader as chzzk_mod
        from minint.foundation.diagnostics.log_emitter_service import (
            format_log_line_for_event,
        )

        # 0.5초 틱 간격을 가짜 시계로 넘긴다 (실시간 대기 금지).
        clock = [1000.0]
        monkeypatch.setattr(time, "monotonic", lambda: clock[0])
        payload = [b"ab" * 4000, b"cd" * 4000, b""]
        total = sum(len(c) for c in payload)

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def getheader(self, name):
                return str(total) if name == "Content-Length" else None

            def read(self, n=-1):
                clock[0] += 0.6
                return payload.pop(0)

        monkeypatch.setattr(
            "urllib.request.urlopen", lambda req, timeout=None: _Resp())
        seen = []
        monkeypatch.setattr(
            chzzk_mod.raw_log, "raw",
            lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            state={}, speed_win=SimpleNamespace(
                add=lambda n: None, speed=lambda: 1000.0))
        out = tmp_path / "v.mp4"
        assert chzzk_mod._http_download(
            ctx, "https://cdn.example/v.mp4", str(out)) is True
        # component_id는 raw() kwargs에 실린다 (ev 세팅은 실제 raw가 하므로
        # 여기선 kwargs로 본다). msg는 파일명만 — 바/속도는 필드다.
        tui_ticks = [ev for ev, k in seen
                     if k.get("to_tui") and k.get("component_id")]
        assert tui_ticks, "진행틱이 TUI에 없다"
        for ev in tui_ticks:
            line = format_log_line_for_event(ev)
            assert line[:8].strip() == "", f"틱에 브랜드 잔존: {line!r}"

    def test_completed_blank(self, monkeypatch, tmp_path):
        import minint.sites.chzzk_downloader as chzzk_mod

        monkeypatch.setattr(
            chzzk_mod, "analyze_chzzk_vod_api", lambda url: {
                "title": "t", "video_no": "1", "channel_name": "c",
                "formats": [
                    {"id": "PD_720P", "height": 720, "bitrate": 1000,
                     "url": "https://cdn.example/v720.mp4",
                     "vcodec": "H.264", "acodec": "AAC"},
                ],
            })
        monkeypatch.setattr(
            chzzk_mod, "_http_download", lambda ctx, url, out: True)
        seen = []
        monkeypatch.setattr(
            chzzk_mod.raw_log, "raw",
            lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            cfg={"download_path": str(tmp_path)},
            current_item=SimpleNamespace(url="https://chzzk.naver.com/video/1"),
            failed_targets=[],
            v_sel="auto",
            a_sel="auto",
        )
        assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
        # [4줄 계약] `completed:` 줄 폐지 — 클릭 참조는 결론이 든다.
        assert not [ev for ev, k in seen
                    if k.get("to_tui") and "completed:" in (ev.msg or "")]

    def test_live_offline_notice_blank(self, monkeypatch):
        import minint.sites.chzzk_api as api
        from minint.foundation.diagnostics import raw_log_handler as raw_mod

        seen = []
        monkeypatch.setattr(
            raw_mod, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        monkeypatch.setattr(api, "_chzzk_headers", lambda: {})
        # 숫자 live ID → v1 경로이므로 v1 응답 형태(liveStatus)로 준다.
        monkeypatch.setattr(
            api, "_get_json",
            lambda url, headers: {"content": {
                "liveTitle": "t", "liveStatus": "CLOSE",
                "liveId": "1",
                "channel": {"channelName": "c"},
            }})
        api.analyze_chzzk_live_api("https://chzzk.naver.com/live/1")
        notes = [ev for ev, k in seen
                 if k.get("to_tui") and "offline" in (ev.msg or "")]
        assert notes, "종료 고지가 TUI에 없다"
        assert all(getattr(ev, "is_continuation", False) for ev in notes)


class TestMuxedDisplayGate:
    """[합성 결합표] 일반 모드 표시는 결합 — 파생 오디오는 오디오 모드에서만."""

    def test_derived_rows_marked(self, qapp, monkeypatch):
        import minint.workers.analyzer as aw_mod
        from minint.workers.analyzer import AnalyzeWorker

        muxed = [
            {"id": "1080p", "height": 1080, "fps": 60, "bitrate": 2000,
             "url": "https://cdn.example/v1080.mp4", "ext": "mp4",
             "protocol": "https", "vcodec": "H.264", "acodec": "AAC"},
        ]
        monkeypatch.setattr(
            aw_mod, "analyze_chzzk_vod_api",
            lambda url: {"title": "t", "formats": muxed})
        got = []
        w = AnalyzeWorker("https://chzzk.naver.com/video/1", cfg={})
        w.result_ready.connect(got.append)
        w.run()
        data = got[0]
        from minint.media.variant import split_variant_dicts

        _rv, ra = split_variant_dicts(data["variants"])
        assert [e["id"] for e in ra] == ["1080p"]
        assert all(e.get("muxed_src") is True for e in ra)

    def test_split_display_lists(self):
        from minint.core.media import split_display_lists

        v = [{"id": "1080p"}]
        a = [{"id": "1080p", "muxed_src": True},
             {"id": "251", "acodec": "opus"}]
        # 오디오 모드: 전부 표시.
        assert split_display_lists(v, a, True) == (v, a)
        # 일반 모드: 파생만 빠지고 진짜 분리는 남는다.
        dv, da = split_display_lists(v, a, False)
        assert dv == v
        assert [x["id"] for x in da] == ["251"]


class TestChzzkFinishTick:
    """[완결 틱] 성공 시 바 100% 확정 — 87% 동결 방지."""

    def test_success_emits_100(self, tmp_path, monkeypatch):
        import time
        from types import SimpleNamespace

        import minint.sites.chzzk_downloader as chzzk_mod

        clock = [1000.0]
        monkeypatch.setattr(time, "monotonic", lambda: clock[0])
        # Content-Length 뻥튀기 — 실제보다 크게 와도 100%로 마감한다.
        payload = [b"ab" * 1000, b""]

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def getheader(self, name):
                return "100000" if name == "Content-Length" else None

            def read(self, n=-1):
                clock[0] += 0.6
                return payload.pop(0)

        monkeypatch.setattr(
            "urllib.request.urlopen", lambda req, timeout=None: _Resp())
        seen = []
        monkeypatch.setattr(
            chzzk_mod.raw_log, "raw",
            lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            state={}, speed_win=SimpleNamespace(
                add=lambda n: None, speed=lambda: 1000.0))
        out = tmp_path / "v.mp4"
        assert chzzk_mod._http_download(
            ctx, "https://cdn.example/v.mp4", str(out)) is True
        ticks = [ev for ev, k in seen if k.get("component_id")]
        assert ticks, "틱이 없다"
        assert ticks[-1].pct == 100.0
        assert ticks[-1].bar_frac == 1.0


class TestChzzkAudioAutoPick:
    """[오디오 자동] audio_only + auto면 오디오 전용 진입 우선."""

    def _formats(self):
        return [
            {"id": "1080p", "height": 1080, "bitrate": 8000,
             "url": "https://cdn.example/v1080.mp4",
             "vcodec": "H.264", "acodec": "AAC"},
            {"id": "MP4A02_128", "height": 0, "bitrate": 128,
             "url": "https://cdn.example/a.m4a",
             "vcodec": "none", "acodec": "mp4a.40.2"},
        ]

    def test_audio_only_auto_prefers_audio(self):
        from types import SimpleNamespace

        import minint.sites.chzzk_downloader as chzzk_mod

        ctx = SimpleNamespace(
            cfg={"audio_only": True}, v_sel="auto", a_sel="auto")
        fmt = chzzk_mod._pick_chzzk_format(ctx, self._formats())
        assert fmt["id"] == "MP4A02_128"

    def test_normal_auto_prefers_video(self):
        from types import SimpleNamespace

        import minint.sites.chzzk_downloader as chzzk_mod

        ctx = SimpleNamespace(cfg={}, v_sel="auto", a_sel="auto")
        fmt = chzzk_mod._pick_chzzk_format(ctx, self._formats())
        assert fmt["id"] == "1080p"

    def test_audio_only_falls_back_without_audio_entry(self):
        from types import SimpleNamespace

        import minint.sites.chzzk_downloader as chzzk_mod

        ctx = SimpleNamespace(
            cfg={"audio_only": True}, v_sel="auto", a_sel="auto")
        fmts = [f for f in self._formats() if f["id"] == "1080p"]
        # 순수 오디오행이 없어도 오디오 트랙 있는 최고화질을 받는다 —
        # 후처리가 `-vn libmp3lame`으로 뽑는다. None을 돌리면 받을 수 있는
        # 클립이 "no stream url"이 된다 (gr4nlj8F1F 실측: 720P+AAC만 존재).
        assert chzzk_mod._pick_chzzk_format(ctx, fmts)["id"] == "1080p"

    def test_audio_only_none_without_any_audio(self):
        from types import SimpleNamespace

        import minint.sites.chzzk_downloader as chzzk_mod

        ctx = SimpleNamespace(
            cfg={"audio_only": True}, v_sel="auto", a_sel="auto")
        fmts = [{"id": "v", "height": 720, "bitrate": 100,
                 "url": "https://cdn.example/v.mp4",
                 "vcodec": "avc1", "acodec": "none"}]
        # 오디오 트랙 자체가 없으면 그때만 None.
        assert chzzk_mod._pick_chzzk_format(ctx, fmts) is None


def _write_dummy(ctx, url, out):
    import pathlib

    pathlib.Path(out).write_bytes(b"x")
    return True


class TestVodAudioPostStep:
    """[A-4b] VOD/클립 오디오 후처리 — mp3 단일, 실패 시 원본 유지."""

    def _audio_info(self):
        return {
            "title": "t", "video_no": "1", "channel_name": "c",
            "formats": [
                {"id": "MP4A02_128", "height": 0, "bitrate": 128,
                 "url": "https://cdn.example/a.m4a",
                 "vcodec": "none", "acodec": "mp4a.40.2"},
            ],
        }

    def test_audio_only_remuxes_to_mp3(self, monkeypatch, tmp_path):
        import minint.pipeline.live_recorder_handler as lr
        import minint.sites.chzzk_downloader as chzzk_mod

        monkeypatch.setattr(
            chzzk_mod, "analyze_chzzk_vod_api", lambda url: self._audio_info())
        monkeypatch.setattr(
            chzzk_mod, "_http_download",
            _write_dummy)
        got = {}

        def _fake_finalize(ctx, out):
            got["in"] = out
            return str(out)[:-4] + ".mp3"

        monkeypatch.setattr(lr, "finalize_output_file", _fake_finalize)
        seen = []
        monkeypatch.setattr(
            chzzk_mod.raw_log, "raw",
            lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            cfg={"download_path": str(tmp_path), "audio_only": True,
                 "container": "webm"},
            current_item=SimpleNamespace(url="https://chzzk.naver.com/video/1"),
            failed_targets=[],
            v_sel="auto",
            a_sel="auto",
        )
        assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
        # 설정(webm) 무시하고 mp3 후처리로 갔다.
        assert got["in"].endswith(".mp4")
        assert ctx._last_out_path.endswith(".mp3")

    def test_remux_failure_keeps_original(self, monkeypatch, tmp_path):
        import minint.pipeline.live_recorder_handler as lr
        import minint.sites.chzzk_downloader as chzzk_mod

        monkeypatch.setattr(
            chzzk_mod, "analyze_chzzk_vod_api", lambda url: self._audio_info())
        monkeypatch.setattr(
            chzzk_mod, "_http_download",
            _write_dummy)
        monkeypatch.setattr(lr, "finalize_output_file", lambda ctx, out: None)
        seen = []
        monkeypatch.setattr(
            chzzk_mod.raw_log, "raw",
            lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            cfg={"download_path": str(tmp_path), "audio_only": True,
                 "container": "mp3"},
            current_item=SimpleNamespace(url="https://chzzk.naver.com/video/1"),
            failed_targets=[],
            v_sel="auto",
            a_sel="auto",
        )
        assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
        assert ctx._last_out_path.endswith(".mp4")


class TestVodMkvRemux:
    """[일반 mkv] VOD mp4 산출물을 무손실 리먹스."""

    def test_normal_mkv_goes_through_post_step(self, monkeypatch, tmp_path):
        import minint.pipeline.live_recorder_handler as lr
        import minint.sites.chzzk_downloader as chzzk_mod

        monkeypatch.setattr(
            chzzk_mod, "analyze_chzzk_vod_api", lambda url: {
                "title": "t", "video_no": "1", "channel_name": "c",
                "formats": [
                    {"id": "1080p", "height": 1080, "bitrate": 8000,
                     "url": "https://cdn.example/v.mp4",
                     "vcodec": "H.264", "acodec": "AAC"},
                ],
            })
        monkeypatch.setattr(
            chzzk_mod, "_http_download", _write_dummy)
        got = {}
        monkeypatch.setattr(
            lr, "finalize_output_file",
            lambda ctx, out: got.setdefault("in", out))
        seen = []
        monkeypatch.setattr(
            chzzk_mod.raw_log, "raw",
            lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            cfg={"download_path": str(tmp_path), "container": "mkv"},
            current_item=SimpleNamespace(url="https://chzzk.naver.com/video/1"),
            failed_targets=[],
            v_sel="auto",
            a_sel="auto",
        )
        assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
        assert got["in"].endswith(".mp4")

    def test_normal_mp4_skips_post_step(self, monkeypatch, tmp_path):
        import minint.pipeline.live_recorder_handler as lr
        import minint.sites.chzzk_downloader as chzzk_mod

        monkeypatch.setattr(
            chzzk_mod, "analyze_chzzk_vod_api", lambda url: {
                "title": "t", "video_no": "1", "channel_name": "c",
                "formats": [
                    {"id": "1080p", "height": 1080, "bitrate": 8000,
                     "url": "https://cdn.example/v.mp4",
                     "vcodec": "H.264", "acodec": "AAC"},
                ],
            })
        monkeypatch.setattr(
            chzzk_mod, "_http_download", _write_dummy)
        called = []
        monkeypatch.setattr(
            lr, "finalize_output_file",
            lambda ctx, out: called.append(out) or out)
        ctx = SimpleNamespace(
            cfg={"download_path": str(tmp_path), "container": "mp4"},
            current_item=SimpleNamespace(url="https://chzzk.naver.com/video/1"),
            failed_targets=[],
            v_sel="auto",
            a_sel="auto",
        )
        assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
        assert called == []

    def test_normal_webm_remuxes_to_mkv(self, monkeypatch, tmp_path):
        """일반 webm은 mkv에 담는다 — H.264 비표준. cfg는 복원된다."""
        import minint.pipeline.live_recorder_handler as lr
        import minint.sites.chzzk_downloader as chzzk_mod

        monkeypatch.setattr(
            chzzk_mod, "analyze_chzzk_vod_api", lambda url: {
                "title": "t", "video_no": "1", "channel_name": "c",
                "formats": [
                    {"id": "1080p", "height": 1080, "bitrate": 8000,
                     "url": "https://cdn.example/v.mp4",
                     "vcodec": "H.264", "acodec": "AAC"},
                ],
            })
        monkeypatch.setattr(
            chzzk_mod, "_http_download", _write_dummy)
        got = {}

        def _fake_finalize(ctx, out):
            got["cfg"] = dict(ctx.cfg)
            return out

        monkeypatch.setattr(lr, "finalize_output_file", _fake_finalize)
        ctx = SimpleNamespace(
            cfg={"download_path": str(tmp_path), "container": "webm"},
            current_item=SimpleNamespace(url="https://chzzk.naver.com/video/1"),
            failed_targets=[],
            v_sel="auto",
            a_sel="auto",
        )
        assert chzzk_mod._download_chzzk(ctx, "https://x", "vod") is True
        # remux에는 mkv로, 끝나면 webm으로 복원된다.
        assert got["cfg"].get("container") == "mkv", got
        assert ctx.cfg.get("container") == "webm"


class TestChzzkCoverAttach:
    """[커버] 치지직 오디오 썸네일 — mp3/mkv만, 조용히."""

    def test_thumb_url_key_order(self):
        import minint.sites.chzzk_downloader as chzzk_mod

        assert chzzk_mod._chzzk_thumb_url(
            {"thumbnailUrl": "https://x/t.jpg"}) == "https://x/t.jpg"
        assert chzzk_mod._chzzk_thumb_url(
            {"thumbnailImageUrl": "https://x/a.jpg",
             "thumbnailUrl": "https://x/t.jpg"}) == "https://x/a.jpg"
        assert chzzk_mod._chzzk_thumb_url({}) == ""
        assert chzzk_mod._chzzk_thumb_url(None) == ""

    def test_vod_info_carries_thumbnail(self, monkeypatch):
        import minint.sites.chzzk_api as api

        def _fake(url, headers):
            if "videos/" in url:
                return {"content": {
                    "videoTitle": "t", "videoId": "v", "inKey": "k",
                    "thumbnailImageUrl": "https://cdn.example/t.jpg",
                    "channel": {"channelName": "c"}}}
            return {"period": []}

        monkeypatch.setattr(api, "_chzzk_headers", lambda: {})
        monkeypatch.setattr(api, "_get_json_with_auth_check", _fake)
        info = api.analyze_chzzk_vod_api("https://chzzk.naver.com/video/1")
        assert info["thumbnail"] == "https://cdn.example/t.jpg"

    def _ctx(self, tmp_path):
        from types import SimpleNamespace

        return SimpleNamespace(cfg={})

    def test_attach_mp3_recipe(self, tmp_path, monkeypatch):
        import subprocess
        from types import SimpleNamespace

        import minint.pipeline.live_recorder_handler as lr

        target = tmp_path / "a.mp3"
        target.write_bytes(b"x" * 16)

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=-1):
                return b"JPEGDATA"

        import urllib.request
        monkeypatch.setattr(
            urllib.request, "urlopen", lambda req, timeout=None: _Resp())
        cmds = []

        def _fake_run(cmd, **kw):
            cmds.append(cmd)
            with open(cmd[-1], "wb") as f:
                f.write(b"o" * 16)
            return subprocess.CompletedProcess(args=cmd, returncode=0)

        monkeypatch.setattr(subprocess, "run", _fake_run)
        ctx = SimpleNamespace(cfg={})
        assert lr.attach_audio_thumbnail(
            ctx, str(target), "https://cdn.example/t.jpg") is True
        cmd = cmds[0]
        assert "-write_id3v1" in cmd and "1:0" in " ".join(cmd)

    def test_attach_mkv_recipe(self, tmp_path, monkeypatch):
        import subprocess
        from types import SimpleNamespace

        import minint.pipeline.live_recorder_handler as lr

        target = tmp_path / "a.mkv"
        target.write_bytes(b"x" * 16)

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=-1):
                return b"JPEGDATA"

        import urllib.request
        monkeypatch.setattr(
            urllib.request, "urlopen", lambda req, timeout=None: _Resp())
        cmds = []

        def _fake_run(cmd, **kw):
            cmds.append(cmd)
            with open(cmd[-1], "wb") as f:
                f.write(b"o" * 16)
            return subprocess.CompletedProcess(args=cmd, returncode=0)

        monkeypatch.setattr(subprocess, "run", _fake_run)
        ctx = SimpleNamespace(cfg={})
        assert lr.attach_audio_thumbnail(
            ctx, str(target), "https://cdn.example/t.jpg") is True
        assert "-attach" in cmds[0]

    def test_attach_skips_unsupported(self, tmp_path):
        from types import SimpleNamespace

        import minint.pipeline.live_recorder_handler as lr

        ctx = SimpleNamespace(cfg={})
        target = tmp_path / "a.m4a"
        target.write_bytes(b"x" * 16)
        assert lr.attach_audio_thumbnail(
            ctx, str(target), "https://cdn.example/t.jpg") is False
        assert lr.attach_audio_thumbnail(ctx, str(target), "") is False
        assert lr.attach_audio_thumbnail(
            ctx, str(tmp_path / "nope.mp3"), "https://x/t.jpg") is False


def test_pot_promotion_lives_again():
    """[C-4] 승격 사문화 종결 — 1080 요청 + 저화질만 = 승격 발동."""
    from types import SimpleNamespace

    from minint.sites.youtube_vod import (
        _needs_pot_promotion,
    )

    def _info(heights):
        return {"formats": [
            {"height": h, "vcodec": "avc1.64001f"} for h in heights]}

    ctx1080 = SimpleNamespace(v_spec={"height": 1080})
    assert _needs_pot_promotion(ctx1080, _info([720, 480])) is True
    assert _needs_pot_promotion(ctx1080, _info([1080])) is False
    # [2026-10-14 실측] height 명시 None (오디오·스토리보드) — 성공 다운로드를
    # FAIL로 뒤집던 TypeError. None은 0으로 취급, 정상 포맷은 그대로 판정.
    assert _needs_pot_promotion(
        ctx1080, {"formats": [
            {"height": None, "vcodec": "avc1.64001f"},
            {"height": 1080, "vcodec": "avc1.640028"},
        ]}) is False
    assert _needs_pot_promotion(
        ctx1080, {"formats": [{"height": None, "vcodec": "none"}]}) is True
    # 문자열 해상도 ("1920x1080")도 파싱된다.
    ctx_str = SimpleNamespace(v_spec={"height": "1920x1080"})
    assert _needs_pot_promotion(ctx_str, _info([720])) is True
    # 미요청이면 승격 없음.
    assert _needs_pot_promotion(
        SimpleNamespace(v_spec={}), _info([720])) is False
    assert _needs_pot_promotion(
        SimpleNamespace(v_spec=None), _info([720])) is False


def test_ffmpeg_bin_requires_provisioning(monkeypatch):
    """[S-5] 미수급이면 PATH 실행 대신 실패."""
    from minint.infra import components_registry as _reg

    assert _reg.ffprobe_exe() is None or _reg.ffprobe_exe().is_file()
    monkeypatch.setattr(_reg, "ffmpeg_exe", lambda: None)
    import pytest

    with pytest.raises(RuntimeError):
        _reg.ffmpeg_bin()


def test_probe_local_no_path_fallback(monkeypatch):
    """[S-5] ffprobe 미수급이면 which 폴백 없이 None."""
    from minint.infra import components_registry as _reg
    from minint.sites import youtube_vod as _vod

    monkeypatch.setattr(_reg, "ffprobe_exe", lambda: None)
    assert _vod._probe_local("/nonexistent.mp4") is None
