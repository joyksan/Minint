"""M5 확장성 증명 — 신규만. 기존파일 수정은 registry 1곳.

M5a: twitch.py 1파일 + 등록 1줄 → 분석→다운로드→카드 E2E.
M5b: fetch.py 1파일 → 단일 이미지·갤러리(zip) 실파일 + 카드 L1~L4.
초과 시 M1/M3 회귀 (미발생).
"""

import zipfile
from types import SimpleNamespace

from minint.media.fetch import download_gallery, download_image
from minint.media.kinds import MediaKind
from minint.media.variant import FormatVariant


def _vod_item(url):
    from minint.pipeline.classifier_service import (
        ClassifiedTarget,
        ContentKind,
        StreamCapability,
    )

    return ClassifiedTarget(
        url=url, title="t", kind=ContentKind.VOD,
        capability=StreamCapability(has_video=True, has_audio=True),
        platform_tag="TW",
    )


def test_m5a_twitch_resolves_without_touching_existing():
    from minint.sites import registry

    assert registry.resolve(
        "https://www.twitch.tv/videos/123", None).key == "twitch"
    assert registry.resolve(
        "https://www.youtube.com/watch?v=x", "Youtube").key == "youtube"
    assert registry.resolve(
        "https://chzzk.naver.com/video/1", "chzzk:vod").key == "chzzk"
    assert registry.resolve(
        "https://unknown.example.com/v", None).key == "generic"


def test_m5a_twitch_download_delegates_to_vod(monkeypatch, tmp_path):
    import minint.pipeline.target_downloader as td

    got = {}

    def _fake_vod(ctx, url):
        got["url"] = url
        return True

    monkeypatch.setattr(
        "minint.sites.youtube_vod._download_vod", _fake_vod)
    from minint.sites.registry import resolve

    handler = resolve("https://www.twitch.tv/videos/123", None)
    assert handler.key == "twitch"
    assert handler.download(
        SimpleNamespace(),
        _vod_item("https://www.twitch.tv/videos/123")) is True
    assert got["url"] == "https://www.twitch.tv/videos/123"


def test_m5a_dispatch_end_to_end_to_card(monkeypatch, tmp_path):
    """분석(classify)→다운로드(dispatch)→카드(L1~L4) — twitch VOD."""
    import minint.pipeline.target_downloader as td
    from minint.pipeline.classifier_service import ItemClassifier
    from minint.pipeline.target_downloader.dispatch import download_target

    def _fake_vod(ctx, url):
        return True

    monkeypatch.setattr(
        "minint.sites.youtube_vod._download_vod", _fake_vod)
    url = "https://www.twitch.tv/videos/123"
    item = ItemClassifier.classify(url, {"extractor_key": "TwitchVod"})
    assert item.kind.name == "VOD"
    ctx = SimpleNamespace(
        cfg={"download_path": str(tmp_path)}, failed_targets=[])
    assert download_target(ctx, item, []) is True

    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.task_card_text import render_task_card

    task = DownloadTask(url=url, state=TaskState.QUEUED)
    task.title = "twitch vod"
    task.platform = "TWITCH"
    task.kind = "vod"
    l1, l2, l3, l4 = render_task_card(task)
    assert "twitch vod" in l1 and l2.strip() and l3.strip() and l4.strip()


def _file_url(tmp_path, name, payload: bytes) -> str:
    tmp_path.mkdir(parents=True, exist_ok=True)
    p = tmp_path / name
    p.write_bytes(payload)
    return p.as_uri()


def test_m5b_single_image_end_to_end(tmp_path):
    src = _file_url(tmp_path / "src", "pic.png", b"\x89PNG\r\n\x1a\n" + b"x" * 100)
    out = download_image(src, str(tmp_path / "dl"), name="pic")
    assert out is not None
    with open(out, "rb") as f:
        assert f.read() == b"\x89PNG\r\n\x1a\n" + b"x" * 100
    assert out.endswith(".png")

    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.task_card_text import render_task_card

    task = DownloadTask(url=src, state=TaskState.QUEUED)
    task.title = "pic"
    task.kind = "image"
    task.variants = [FormatVariant(
        id="full", kind=MediaKind.IMAGE, ext="png", label="800x600")]
    l1, l2, l3, l4 = render_task_card(task)
    assert "pic" in l1 and "800x600" in l2 and l3.strip() and l4.strip()


def test_m5b_gallery_zip_end_to_end(tmp_path):
    srcdir = tmp_path / "src"
    urls = [
        _file_url(srcdir, "a.png", b"AAA"),
        _file_url(srcdir, "b.jpg", b"BBBB"),
    ]
    out = download_gallery(urls, str(tmp_path / "dl"), name="gal")
    assert out is not None and out.endswith(".zip")
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        assert len(names) == 2
        assert zf.read(names[0]) == b"AAA"
        assert zf.read(names[1]) == b"BBBB"

    from minint.core.task_model import DownloadTask, TaskState
    from minint.ui.task_card_text import render_task_card

    task = DownloadTask(url=urls[0], state=TaskState.QUEUED)
    task.title = "gal"
    task.kind = "gallery"
    task.variants = [
        FormatVariant(id="a", kind=MediaKind.IMAGE, ext="png", label="a"),
        FormatVariant(id="b", kind=MediaKind.IMAGE, ext="jpg", label="b"),
    ]
    l1, l2, l3, l4 = render_task_card(task)
    assert "gal" in l1 and "a" in l2 and "b" in l2
    assert l3.strip() and l4.strip()


def test_m5b_empty_gallery_is_none(tmp_path):
    assert download_gallery([], str(tmp_path / "dl")) is None
    assert download_image("file:///nonexistent.png", str(tmp_path)) is None
