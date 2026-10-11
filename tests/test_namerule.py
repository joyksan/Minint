"""동명·길이·자막 프리필터 — flat 저장자산 대조 (ID 같아도 제목 다르면 별개)."""

import os

import pytest

TITLE = "Mikazuki Bigwave - Just U and Me (feat. Hatsune Miku)"
FILE_UP = f"[Mikazuki BIGWAVE] {TITLE} [jn4SrymuA7U].mkv"
CFG_UP = {"filename_prefix": "uploader", "filename_suffix": "id"}
URL = "https://www.youtube.com/watch?v=jn4SrymuA7U"


def _tctx(tmp_path, info=None, **kw):
    from types import SimpleNamespace

    from minint.pipeline.dl_context import DownloadContext

    cfg = {"download_path": str(tmp_path)}
    cfg.update(CFG_UP)
    cfg.update(kw)
    if info is not None:
        cfg["member_info"] = {URL: info}
    ctx = DownloadContext(cfg=cfg, v_sel="auto")
    ctx.current_item = SimpleNamespace(
        capability=SimpleNamespace(requires_auth=False),
        metadata={"playlist": {"title": "PL", "url": "x"}}, title="untitled",
    )
    ctx.member_map = {URL: "m1"}
    ctx.current_url = URL
    return ctx


def _info(title=TITLE, duration=None, **kw):
    d = {"title": title, "duration": duration, "uploader": "Mikazuki BIGWAVE",
         "has_subs": None, "has_live_chat": None}
    d.update(kw)
    return d


def _drop(folder, name, size=100):
    os.makedirs(str(folder), exist_ok=True)
    p = os.path.join(str(folder), name)
    with open(p, "wb") as f:
        f.write(b"x" * size)
    return p


def _boom(monkeypatch):
    import minint.pipeline.target_downloader.youtube_vod as yv

    def _boom(c, u):
        raise AssertionError("must not run yt-dlp")

    monkeypatch.setattr(yv, "_try_download", _boom)


def _pass(monkeypatch):
    import minint.pipeline.target_downloader.youtube_vod as yv

    called = []
    monkeypatch.setattr(
        yv, "_try_download",
        lambda c, u: called.append(u) or (False, Exception("go")))
    return called


class TestTitleCore:
    def test_uploader_prefix(self) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        assert yv._title_core(FILE_UP, "jn4SrymuA7U", CFG_UP) == (
            "mikazuki bigwave - just u and me (feat. hatsune miku)")

    def test_date_and_index_prefix(self) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        cfg = dict(CFG_UP, playlist_index_prefix=True)
        assert yv._title_core(
            "[03] [U] T [jn4SrymuA7U].mkv", "jn4SrymuA7U", cfg) == "t"
        cfg2 = {"filename_prefix": "date_dash_uploader",
                "filename_suffix": "id"}
        assert yv._title_core(
            "2024-05-01 [U] T [jn4SrymuA7U].mkv",
            "jn4SrymuA7U", cfg2) == "t"

    def test_res_suffix(self) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        cfg = {"filename_prefix": "none", "filename_suffix": "id_res"}
        assert yv._title_core(
            "T [jn4SrymuA7U] [720p].mkv", "jn4SrymuA7U", cfg) == "t"
        assert yv._title_core(
            "T [jn4SrymuA7U] [720p].mkv", "jn4SrymuA7U",
            {"filename_prefix": "none", "filename_suffix": "id"}) is None

    def test_sanitize_folded(self) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        assert yv._normalize_title("A⧸B？ \"Q\"") == 'a/b? "q"'

    def test_plain_core(self) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        assert yv._title_core(
            "[U] Other [jn4SrymuA7U].mkv", "jn4SrymuA7U",
            CFG_UP) == "other"


class TestNameRule:
    def test_same_title_skips(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info())
        _boom(monkeypatch)
        assert yv._download_vod(ctx, URL) == "skip"

    def test_retitle_proceeds(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info(title="Completely Different Name"))
        called = _pass(monkeypatch)
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, URL)
        assert called == [URL]

    def test_moved_same_name_skips(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "elsewhere", FILE_UP)
        new = _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info())
        _boom(monkeypatch)
        assert yv._download_vod(ctx, URL) == "skip"
        assert yv._already_have(ctx, URL) == new

    def test_foreign_other_title_proceeds(
            self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", "[Hitomi] Something Else [jn4SrymuA7U].mkv")
        ctx = _tctx(tmp_path, _info())
        called = _pass(monkeypatch)
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, URL)
        assert called == [URL]

    def test_ambiguous_multi_proceeds(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        _drop(tmp_path / "PL", f"[01] {FILE_UP}")
        ctx = _tctx(tmp_path, _info(), playlist_index_prefix=True)
        called = _pass(monkeypatch)
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, URL)
        assert called == [URL]

    def test_bare_url_ignores_title(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", "[Whatever] [jn4SrymuA7U].mkv")
        ctx = _tctx(tmp_path)  # flat 정보 없음 — 동명 판정 생략
        _boom(monkeypatch)
        assert yv._download_vod(ctx, URL) == "skip"


class TestDurationQuarantine:
    def test_short_file_quarantined(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        path = _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info(duration=240))
        monkeypatch.setattr(
            yv, "_probe_local",
            lambda p: {"ok": True, "duration": 100.0, "has_subs": False})
        called = _pass(monkeypatch)
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, URL)
        assert called == [URL]
        assert os.path.exists(path + ".bad")
        assert not os.path.exists(path)

    def test_broken_header_quarantined(
            self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        path = _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info(duration=240))
        monkeypatch.setattr(
            yv, "_probe_local",
            lambda p: {"ok": False, "duration": None, "has_subs": False})
        called = _pass(monkeypatch)
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, URL)
        assert called == [URL]
        assert os.path.exists(path + ".bad")

    def test_quarantine_loop_guarded(self, tmp_path, monkeypatch) -> None:
        """격리 전적 있으면 또 안 치운다 — flat 오차 무한 루프 방지."""
        import minint.pipeline.target_downloader.youtube_vod as yv

        path = _drop(tmp_path / "PL", FILE_UP)
        with open(path + ".bad", "wb") as f:
            f.write(b"y")
        ctx = _tctx(tmp_path, _info(duration=240))
        monkeypatch.setattr(
            yv, "_probe_local",
            lambda p: {"ok": True, "duration": 100.0, "has_subs": False})
        called = _pass(monkeypatch)
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, URL)
        assert called == [URL]
        assert os.path.exists(path)  # 원본 유지

    def test_matching_duration_skips(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info(duration=240))
        monkeypatch.setattr(
            yv, "_probe_local",
            lambda p: {"ok": True, "duration": 239.5, "has_subs": False})
        _boom(monkeypatch)
        assert yv._download_vod(ctx, URL) == "skip"

    def test_probe_missing_skips(self, tmp_path, monkeypatch) -> None:
        """ffprobe 부재는 미확인 취급 — 스킵 (입증 불가)."""
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info(duration=240))
        monkeypatch.setattr(yv, "_probe_local", lambda p: None)
        _boom(monkeypatch)
        assert yv._download_vod(ctx, URL) == "skip"

    def test_probe_unit_missing_binary(self, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        monkeypatch.setattr(yv.shutil, "which", lambda *a, **k: None)
        assert yv._probe_local("/nope.mkv") is None


class TestSubsHeal:
    def test_heal_proceeds(self, tmp_path, monkeypatch) -> None:
        """자막 있음はず인데 파일에 없으면 진행 (파일은 유지)."""
        import minint.pipeline.target_downloader.youtube_vod as yv

        path = _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info(has_subs=True), embed_subtitles=True)
        monkeypatch.setattr(
            yv, "_probe_local",
            lambda p: {"ok": True, "duration": 240.0, "has_subs": False})
        called = _pass(monkeypatch)
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, URL)
        assert called == [URL]
        assert os.path.exists(path)  # 격리 아님

    def test_settled_absent_skips(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info(has_subs=False), embed_subtitles=True)
        _boom(monkeypatch)
        assert yv._download_vod(ctx, URL) == "skip"

    def test_unknown_skips(self, tmp_path, monkeypatch) -> None:
        """probe 안 뜬 영상 미상은 스킵 — 매번 추출 방지."""
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(tmp_path, _info(has_subs=None), embed_subtitles=True)
        _boom(monkeypatch)
        assert yv._download_vod(ctx, URL) == "skip"


class TestLiveChatGate:
    def test_missing_proceeds(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(
            tmp_path, _info(has_live_chat=True),
            embed_subtitles=True, subtitle_langs="en,live_chat")
        monkeypatch.setattr(
            yv, "_probe_local",
            lambda p: {"ok": True, "duration": 240.0, "has_subs": True})
        called = _pass(monkeypatch)
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, URL)
        assert called == [URL]

    def test_present_skips(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        _drop(tmp_path / "PL", "[t] X [jn4SrymuA7U].live_chat.json", size=10)
        ctx = _tctx(
            tmp_path, _info(has_live_chat=True),
            embed_subtitles=True, subtitle_langs="en,live_chat")
        monkeypatch.setattr(
            yv, "_probe_local",
            lambda p: {"ok": True, "duration": 240.0, "has_subs": True})
        _boom(monkeypatch)
        assert yv._download_vod(ctx, URL) == "skip"

    def test_flag_false_skips(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _drop(tmp_path / "PL", FILE_UP)
        ctx = _tctx(
            tmp_path, _info(has_live_chat=False),
            embed_subtitles=True, subtitle_langs="en,live_chat")
        _boom(monkeypatch)
        assert yv._download_vod(ctx, URL) == "skip"


class TestCommitTitle:
    def test_member_info_title_preferred(
            self, tmp_path, monkeypatch) -> None:
        """기록 제목은 flat 실명 — untitled 방지 (탐색기 품질)."""
        from types import SimpleNamespace

        from minint.core import media_library
        from minint.workers import downloader as dl_mod

        lib = tmp_path / "library.json"
        monkeypatch.setattr(
            media_library, "get_default_library_path", lambda: str(lib))
        path = _drop(tmp_path, "v.mkv")
        ctx = SimpleNamespace(
            cfg={"member_info": {URL: {"title": TITLE}}},
            _pp_last_file=path, current_file=None)
        item = SimpleNamespace(url=URL, title="untitled", duration=0,
                               thumbnail="", uploader="", format="")
        dl_mod._commit_to_media_library(ctx, item)
        recs = [r for r in media_library.load_library() if r.url == URL]
        assert len(recs) == 1
        assert recs[0].title == TITLE
