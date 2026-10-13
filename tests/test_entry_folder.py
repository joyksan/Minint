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

    # 동명 폴더 재사용 — (1)(2) 접미 없음 (pause 재시도 이어받기).
    assert resolve_folder_collision(tmp_path, "nbuna") == "nbuna"
    (tmp_path / "nbuna").mkdir()
    assert resolve_folder_collision(tmp_path, "nbuna") == "nbuna"
    (tmp_path / "nbuna (2)").mkdir()
    assert resolve_folder_collision(tmp_path, "nbuna") == "nbuna"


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
    from minint.foundation import config as config_mod

    assert config_mod.default_config()["playlist_index_prefix"] is False


def test_confirmed_context_maps_top_level_order():
    """P5 fix — 확정 URL → 플리 출처 (순서·개수)."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    fake = SimpleNamespace(
        extracted_data={
            "is_playlist": True,
            "title": "NB Page",
            "entries": [
                {"title": "a", "url": "https://youtu.be/a"},
                {"title": "b", "url": "https://youtu.be/b"},
            ],
        },
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(text=lambda: "https://u/page")),
        base_anim_url="",
    )
    ctx = main_module.MainWindow._confirmed_playlist_context(
        fake, ["https://youtu.be/b"])
    assert ctx == {"https://youtu.be/b": {
        "title": "NB Page", "url": "https://u/page",
        "index": 2, "count": 2}}


def test_confirmed_context_reverse_lookup_nested():
    """P5 fix — 중첩 전개분은 부모 플리로 역조회."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    fake = SimpleNamespace(
        extracted_data={
            "is_playlist": True,
            "title": "Releases",
            "entries": [
                {"title": "pl", "ie_key": "YoutubeTab",
                 "url": "https://www.youtube.com/playlist?list=x"},
            ],
            "expanded": {"https://www.youtube.com/playlist?list=x": [
                {"title": "v1", "url": "https://youtu.be/v1"},
                {"title": "v2", "url": "https://youtu.be/v2"},
            ]},
        },
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(text=lambda: "https://u/rel")),
        base_anim_url="",
    )
    ctx = main_module.MainWindow._confirmed_playlist_context(
        fake, ["https://youtu.be/v2"])
    assert ctx["https://youtu.be/v2"]["index"] == 2
    assert ctx["https://youtu.be/v2"]["count"] == 2
    assert ctx["https://youtu.be/v2"]["title"] == "pl"


def test_confirmed_context_empty_without_playlist():
    """P5 fix — 단일·비플리는 빈 dict (폴더 없음)."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    fake = SimpleNamespace(extracted_data={"is_playlist": False})
    assert main_module.MainWindow._confirmed_playlist_context(
        fake, ["https://youtu.be/a"]) == {}


def test_wrap_confirmed_targets_preserves_metadata():
    """P5 fix — 확정분은 분류 객체로, 파싱 문자열과 분리."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    fake = SimpleNamespace(
        extracted_data={
            "is_playlist": True,
            "title": "NB",
            "entries": [{"title": "a", "url": "https://youtu.be/a"}],
        },
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(text=lambda: "https://u/page")),
        base_anim_url="",
    )
    fake._confirmed_playlist_context = lambda urls: (
        main_module.MainWindow._confirmed_playlist_context(fake, urls))
    fake._wrap_confirmed_targets = lambda targets: (
        main_module.MainWindow._wrap_confirmed_targets(fake, targets))
    out = fake._wrap_confirmed_targets(["https://youtu.be/a", "https://youtu.be/b"])
    assert out[1] == "https://youtu.be/b"
    assert out[0].url == "https://youtu.be/a"
    assert out[0].metadata["playlist"]["title"] == "NB"


def test_expand_passthrough_keeps_classified():
    """P5 fix — 분류 객체는 expand를 그대로 통과."""
    from types import SimpleNamespace

    from minint.pipeline.classifier_service import ItemClassifier
    from minint.pipeline.target_downloader import flatten as fl

    item = ItemClassifier.classify(
        "https://youtu.be/a",
        raw_info={"url": "https://youtu.be/a",
                  "playlist": {"title": "NB"}})
    assert item.metadata["playlist"]["title"] == "NB"
    ctx = SimpleNamespace(targets=[item])
    out = fl.expand_targets(ctx)
    assert out == [item]
    assert out[0].metadata["playlist"]["title"] == "NB"


def test_confirmed_context_nested_carries_page():
    """T2 — 중첩 역조회에 페이지 출처 포함."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    fake = SimpleNamespace(
        extracted_data={
            "is_playlist": True,
            "title": "NB Page",
            "entries": [
                {"title": "Bubble", "ie_key": "YoutubeTab",
                 "url": "https://www.youtube.com/playlist?list=x"},
            ],
            "expanded": {"https://www.youtube.com/playlist?list=x": [
                {"title": "v1", "url": "https://youtu.be/v1"},
            ]},
        },
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(text=lambda: "https://u/rel")),
        base_anim_url="",
    )
    ctx = main_module.MainWindow._confirmed_playlist_context(
        fake, ["https://youtu.be/v1"])
    assert ctx["https://youtu.be/v1"]["title"] == "Bubble"
    assert ctx["https://youtu.be/v1"]["page"] == {
        "title": "NB Page", "url": "https://u/rel"}


def test_subdir_nests_page_over_playlist(tmp_path):
    """T2 — 페이지/플리 2단, page 없으면 단일 (불변)."""
    import os

    from minint.pipeline.target_downloader.options import _download_subdir

    pl = {"url": "px", "title": "Bubble", "index": 1, "count": 1,
          "page": {"title": "NB Page", "url": "https://u/rel"}}
    ctx = _ctx(tmp_path, pl)
    assert _download_subdir(ctx) == os.path.join("NB Page", "Bubble")
    ctx2 = _ctx(tmp_path, {"url": "px", "title": "Bubble"})
    assert _download_subdir(ctx2) == "Bubble"
