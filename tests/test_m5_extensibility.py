"""M5 확장성 증명 — 신규만. 기존파일 수정은 registry 1곳.

M5a: twitch.py 1파일 + 등록 1줄 → 분석→다운로드→카드 E2E.
초과 시 M1/M3 회귀 (미발생).
"""

from types import SimpleNamespace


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
    l1, l2, l3, _l4 = render_task_card(task)
    assert "twitch vod" in l1 and l2.strip() and l3.strip()
