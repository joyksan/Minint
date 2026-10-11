"""완성 파일 선확보 — 스킵은 네트워크 제로 (봇 노출 감축)."""

import os

import pytest

from minint.pipeline.dl_context import DownloadContext

PL_URL = "https://www.youtube.com/playlist?list=PLGPghxyurUFI"
VID_URL = "https://www.youtube.com/watch?v=jn4SrymuA7U"
VID = "jn4SrymuA7U"


def _ctx(tmp_path, **kw):
    from types import SimpleNamespace

    cfg = {"download_path": str(tmp_path)}
    cfg.update(kw)
    ctx = DownloadContext(cfg=cfg, v_sel="auto")
    ctx.current_item = SimpleNamespace(
        capability=SimpleNamespace(requires_auth=False),
        metadata={"playlist": {"title": "PL", "url": PL_URL}},
    )
    ctx.member_map = {}
    ctx.current_url = VID_URL
    return ctx


def _final(tmp_path, name="[t] Title [jn4SrymuA7U].mkv", size=100):
    folder = tmp_path / "PL"
    folder.mkdir(exist_ok=True)
    p = folder / name
    p.write_bytes(b"x" * size)
    return str(p)


class TestAlreadyHaveFinal:
    def test_hit(self, tmp_path) -> None:
        from minint.pipeline.target_downloader.youtube_vod import (
            _already_have_final,
        )

        want = _final(tmp_path)
        assert _already_have_final(_ctx(tmp_path), VID_URL) == want

    def test_fragment_excluded(self, tmp_path) -> None:
        from minint.pipeline.target_downloader.youtube_vod import (
            _already_have_final,
        )

        _final(tmp_path, name="[t] Title [jn4SrymuA7U].f401.mp4")
        _final(tmp_path, name="[t] Title [jn4SrymuA7U].f401.mp4.part", size=10)
        assert _already_have_final(_ctx(tmp_path), VID_URL) is None

    def test_zero_byte_excluded(self, tmp_path) -> None:
        from minint.pipeline.target_downloader.youtube_vod import (
            _already_have_final,
        )

        _final(tmp_path, size=0)
        assert _already_have_final(_ctx(tmp_path), VID_URL) is None

    def test_audio_only_skipped(self, tmp_path) -> None:
        from minint.pipeline.target_downloader.youtube_vod import (
            _already_have_final,
        )

        _final(tmp_path)
        assert _already_have_final(
            _ctx(tmp_path, audio_only=True), VID_URL) is None

    def test_non_youtube_none(self, tmp_path) -> None:
        from minint.pipeline.target_downloader.youtube_vod import (
            _already_have_final,
        )

        assert _already_have_final(
            _ctx(tmp_path), "https://example.com/v") is None

    def test_missing_folder_none(self, tmp_path) -> None:
        from minint.pipeline.target_downloader.youtube_vod import (
            _already_have_final,
        )

        assert _already_have_final(_ctx(tmp_path), VID_URL) is None


def _isolate_library(tmp_path, monkeypatch):
    """실 라이브러리 격리 — tmp library.json을 기본 경로로."""
    from minint.core import media_library

    lib = tmp_path / "library.json"
    monkeypatch.setattr(
        media_library, "get_default_library_path", lambda: str(lib))
    return lib


def _put_file(folder, name="[t] Title [jn4SrymuA7U].mkv", size=100):
    os.makedirs(str(folder), exist_ok=True)
    p = os.path.join(str(folder), name)
    with open(p, "wb") as f:
        f.write(b"x" * size)
    return p


def _put_record(url, file_path, fp=None):
    """레코드 적재 — fp None이면 현 기본 cfg 지문으로 (일치)."""
    from minint.core import media_library

    if fp is None:
        fp = media_library.fetch_fingerprint({})
    media_library.add_record(media_library.MediaRecord(
        id=url, title="V", url=url, file_path=str(file_path),
        sub_fingerprint=fp))


class TestPreskipNoNetwork:
    def test_skip_without_ytdlp(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _isolate_library(tmp_path, monkeypatch)
        _final(tmp_path)
        ctx = _ctx(tmp_path)
        ctx.member_map = {VID_URL: "m1"}

        def _boom(c, u):
            raise AssertionError("yt-dlp must not run for done files")

        monkeypatch.setattr(yv, "_try_download", _boom)
        seen = []
        monkeypatch.setattr(
            yv.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        assert yv._download_vod(ctx, VID_URL) == "skip"
        assert len(seen) == 1
        ev, kw = seen[0]
        assert ev.status == "SKIP"
        assert kw.get("component_id") == "dl_task_m1"
        assert kw.get("is_progress") is False

    def test_miss_calls_ytdlp(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _isolate_library(tmp_path, monkeypatch)
        ctx = _ctx(tmp_path)
        called = []
        monkeypatch.setattr(
            yv, "_try_download",
            lambda c, u: called.append(u) or (False, Exception("no net")))
        with pytest.raises(Exception, match="no net"):
            yv._download_vod(ctx, VID_URL)
        assert called == [VID_URL]


class TestRecordGate:
    def test_record_hit_skips(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _isolate_library(tmp_path, monkeypatch)
        path = _put_file(tmp_path / "PL")
        _put_record(VID_URL, path)
        ctx = _ctx(tmp_path)

        def _boom(c, u):
            raise AssertionError("record hit must not run yt-dlp")

        monkeypatch.setattr(yv, "_try_download", _boom)
        assert yv._download_vod(ctx, VID_URL) == "skip"

    def test_path_changed_redownloads(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _isolate_library(tmp_path, monkeypatch)
        old = _put_file(tmp_path / "elsewhere")
        _put_record(VID_URL, old)
        ctx = _ctx(tmp_path)
        called = []
        monkeypatch.setattr(
            yv, "_try_download",
            lambda c, u: called.append(u) or (False, Exception("no net")))
        with pytest.raises(Exception, match="no net"):
            yv._download_vod(ctx, VID_URL)
        assert called == [VID_URL]

    def test_file_deleted_redownloads(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _isolate_library(tmp_path, monkeypatch)
        _put_record(VID_URL, str(tmp_path / "PL" / "gone.mkv"))
        ctx = _ctx(tmp_path)
        called = []
        monkeypatch.setattr(
            yv, "_try_download",
            lambda c, u: called.append(u) or (False, Exception("no net")))
        with pytest.raises(Exception, match="no net"):
            yv._download_vod(ctx, VID_URL)
        assert called == [VID_URL]

    def test_zero_byte_redownloads(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _isolate_library(tmp_path, monkeypatch)
        path = _put_file(tmp_path / "PL", size=0)
        _put_record(VID_URL, path)
        ctx = _ctx(tmp_path)
        called = []
        monkeypatch.setattr(
            yv, "_try_download",
            lambda c, u: called.append(u) or (False, Exception("no net")))
        with pytest.raises(Exception, match="no net"):
            yv._download_vod(ctx, VID_URL)
        assert called == [VID_URL]

    def test_settings_changed_redownloads(self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv
        from minint.core import media_library

        _isolate_library(tmp_path, monkeypatch)
        path = _put_file(tmp_path / "PL")
        _put_record(VID_URL, path,
                    fp=media_library.fetch_fingerprint(
                        {"embed_subtitles": True}))
        ctx = _ctx(tmp_path)  # 기본 cfg (자막 off) — 지문 불일치
        called = []
        monkeypatch.setattr(
            yv, "_try_download",
            lambda c, u: called.append(u) or (False, Exception("no net")))
        with pytest.raises(Exception, match="no net"):
            yv._download_vod(ctx, VID_URL)
        assert called == [VID_URL]

    def test_old_record_falls_back_to_glob(
            self, tmp_path, monkeypatch) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        _isolate_library(tmp_path, monkeypatch)
        path = _put_file(tmp_path / "PL")
        _put_record(VID_URL, path, fp="")  # 지문 없는 구 레코드
        ctx = _ctx(tmp_path)

        def _boom(c, u):
            raise AssertionError("glob fallback must skip")

        monkeypatch.setattr(yv, "_try_download", _boom)
        assert yv._download_vod(ctx, VID_URL) == "skip"


class TestSameFolder:
    def test_same(self, tmp_path) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        folder = os.path.join(str(tmp_path), "PL")
        assert yv._same_folder(
            folder, os.path.join(folder, "[t] V [x].mkv")) is True

    def test_different(self, tmp_path) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        assert yv._same_folder(
            os.path.join(str(tmp_path), "PL"),
            os.path.join(str(tmp_path), "old", "[t] V [x].mkv")) is False

    def test_broken(self) -> None:
        import minint.pipeline.target_downloader.youtube_vod as yv

        assert yv._same_folder(None, "") is False


class TestFetchFingerprint:
    def test_stable_and_sensitive(self) -> None:
        from minint.core.media_library import fetch_fingerprint

        assert (fetch_fingerprint({}) ==
                "sub:0|langs:all|cont:mp4|ao:0|thumb:0|chap:0")
        assert (fetch_fingerprint({"embed_subtitles": True}) !=
                fetch_fingerprint({}))
        assert (fetch_fingerprint({"container": "MKV"}) ==
                fetch_fingerprint({"container": "mkv"}))


class TestFindRecord:
    def test_by_url_and_id(self, tmp_path, monkeypatch) -> None:
        from minint.core import media_library

        _isolate_library(tmp_path, monkeypatch)
        media_library.add_record(media_library.MediaRecord(
            id=VID_URL, title="V", url=VID_URL, file_path="p"))
        assert media_library.find_record(
            url=VID_URL).url == VID_URL
        assert media_library.find_record(
            video_id="jn4SrymuA7U").url == VID_URL
        assert media_library.find_record(
            url="https://youtu.be/jn4SrymuA7U").url == VID_URL
        assert media_library.find_record(url="https://x") is None
        assert media_library.find_record() is None
