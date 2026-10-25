"""오프라인 프리필터 — flat 저장자산 + 디스크 대조 (추가 요청 없음).

다중 다운로드 전용. 단독 다운로드는 yt-dlp이 맡는다.
"""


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


class TestSinglesBypass:
    def test_bare_ctx_proceeds_despite_file(
            self, tmp_path, monkeypatch) -> None:
        """배치 맥락 없으면 파일이 있어도 yt-dlp이 맡는다."""
        import minint.sites.youtube_vod as yv

        _final(tmp_path)
        ctx = _ctx(tmp_path)
        called = []
        monkeypatch.setattr(
            yv, "_try_download",
            lambda c, u: called.append(u) or (False, Exception("go")))
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, VID_URL)
        assert called == [VID_URL]

    def test_member_context_skips(self, tmp_path, monkeypatch) -> None:
        import minint.sites.youtube_vod as yv

        _final(tmp_path)
        ctx = _ctx(tmp_path)
        ctx.member_map = {VID_URL: "m1"}

        def _boom(c, u):
            raise AssertionError("must skip")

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


class TestScanParts:
    def test_part_only_proceeds(self, tmp_path, monkeypatch) -> None:
        """완품 없이 조각만 있으면 진행 (이어받기)."""
        import minint.sites.youtube_vod as yv

        folder = tmp_path / "PL"
        folder.mkdir(exist_ok=True)
        (folder / "[t] Title [jn4SrymuA7U].f401.mp4.part").write_bytes(
            b"x" * 10)
        ctx = _ctx(tmp_path)
        ctx.member_map = {VID_URL: "m1"}
        called = []
        monkeypatch.setattr(
            yv, "_try_download",
            lambda c, u: called.append(u) or (False, Exception("go")))
        with pytest.raises(Exception, match="go"):
            yv._download_vod(ctx, VID_URL)
        assert called == [VID_URL]

    def test_scan_parts_lists_temps(self, tmp_path) -> None:
        import minint.sites.youtube_vod as yv

        folder = tmp_path / "PL"
        folder.mkdir(exist_ok=True)
        (folder / "[t] Title [jn4SrymuA7U].f401.mp4.part").write_bytes(b"x")
        (folder / "[t] Title [jn4SrymuA7U].ytdl").write_bytes(b"x")
        (folder / "[t] Title [jn4SrymuA7U].mkv").write_bytes(b"x" * 10)
        found = yv._scan_parts(str(folder), VID)
        assert len(found) == 2

    def test_final_wins_over_part(self, tmp_path, monkeypatch) -> None:
        """완품 있으면 조각은 무시하고 스킵."""
        import minint.sites.youtube_vod as yv

        folder = tmp_path / "PL"
        folder.mkdir(exist_ok=True)
        (folder / "[t] Title [jn4SrymuA7U].f401.mp4.part").write_bytes(
            b"x" * 10)
        _final(tmp_path)
        ctx = _ctx(tmp_path)
        ctx.member_map = {VID_URL: "m1"}

        def _boom(c, u):
            raise AssertionError("must skip")

        monkeypatch.setattr(yv, "_try_download", _boom)
        assert yv._download_vod(ctx, VID_URL) == "skip"
