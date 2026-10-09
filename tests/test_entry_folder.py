"""ENTRY-6 — 플리 폴더 감싸기 + 인덱스 prefix (결정 13·14)."""
from types import SimpleNamespace


def _ctx(dl_path, playlist=None, index_on=False):
    from minint.pipeline.dl_context import DownloadContext

    cfg = {"download_path": str(dl_path),
           "filename_prefix": "none", "filename_suffix": "id",
           "playlist_index_prefix": index_on}
    ctx = DownloadContext(cfg=cfg)
    if playlist is not None:
        ctx.current_item = SimpleNamespace(metadata={"playlist": playlist})
    return ctx


def test_folder_name_sanitizes_and_strips():
    from minint.pipeline.target_downloader.naming import playlist_folder_name

    assert playlist_folder_name("a/b:c") == "a_b_c"
    assert playlist_folder_name("  ") == "playlist"
    assert playlist_folder_name("[NB] releases [2024]") == "[NB] releases [2024]"


def test_folder_collision_suffixes(tmp_path):
    from minint.pipeline.target_downloader.naming import resolve_folder_collision

    assert resolve_folder_collision(tmp_path, "nbuna") == "nbuna"
    (tmp_path / "nbuna").mkdir()
    assert resolve_folder_collision(tmp_path, "nbuna") == "nbuna (2)"
    (tmp_path / "nbuna (2)").mkdir()
    assert resolve_folder_collision(tmp_path, "nbuna") == "nbuna (3)"


def test_index_prefix_width_and_base():
    from minint.pipeline.target_downloader.naming import playlist_index_prefix

    assert playlist_index_prefix(1, 80) == "[01] "
    assert playlist_index_prefix(80, 80) == "[80] "
    assert playlist_index_prefix(5, 200) == "[005] "
    assert playlist_index_prefix("x", "y") == ""


def test_flatten_attaches_playlist_context(monkeypatch):
    from minint.pipeline.target_downloader import flatten as fl

    def fake_extract(url, opts):
        return {"title": "NB Page", "entries": [
            {"url": "https://youtu.be/a", "title": "a"},
            None,
            {"url": "https://youtu.be/b", "title": "b"},
        ]}

    monkeypatch.setattr(
        "minint.infra.ytdlp.runner_service.extract_info", fake_extract)
    ctx = SimpleNamespace(logger=None, cfg={})
    targets = fl._flatten(ctx, "https://www.youtube.com/@nbuna/videos")
    assert len(targets) == 2
    assert targets[0].metadata["playlist"] == {
        "url": "https://www.youtube.com/@nbuna/videos",
        "title": "NB Page", "index": 1, "count": 3}
    assert targets[1].metadata["playlist"]["index"] == 3


def test_outtmpl_wraps_folder_and_prefix(tmp_path):
    from minint.pipeline.target_downloader.options import _make_ytdl_opts

    pl = {"url": "u", "title": "NB Page", "index": 1, "count": 80}
    ctx = _ctx(tmp_path, pl, index_on=True)
    opts = _make_ytdl_opts(ctx, {}, "https://youtu.be/a")
    assert opts["outtmpl"] == str(
        tmp_path / "NB Page" / "[01] %(title)s [%(id)s].%(ext)s"), opts["outtmpl"]


def test_outtmpl_plain_without_playlist_or_setting(tmp_path):
    from minint.pipeline.target_downloader.options import _make_ytdl_opts

    ctx = _ctx(tmp_path)
    opts = _make_ytdl_opts(ctx, {}, "https://youtu.be/a")
    assert opts["outtmpl"] == str(
        tmp_path / "%(title)s [%(id)s].%(ext)s"), opts["outtmpl"]
    pl = {"url": "u", "title": "NB Page", "index": 1, "count": 80}
    ctx2 = _ctx(tmp_path, pl, index_on=False)
    opts2 = _make_ytdl_opts(ctx2, {}, "https://youtu.be/a")
    assert "[01]" not in opts2["outtmpl"]
    assert "NB Page" in opts2["outtmpl"]


def test_config_default_off():
    from minint.core import config as config_mod

    assert config_mod.default_config()["playlist_index_prefix"] is False
