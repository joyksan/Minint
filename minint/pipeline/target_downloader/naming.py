"""target_downloader 파일명 및 URL 식별자 도출 헬퍼 (P-2).

- 치지직 파일명 생성 (_chzzk_filename)
- YouTube ID 추출 (_extract_yt_id)
- YouTube 라이브 URL 판별 (_is_youtube_live_url)
"""
from __future__ import annotations

import re


def _chzzk_filename(ch_info, fmt, cfg):
    """치지직 다운로드 파일명 — get_filename_template(cfg) 계약을 치지직 메타로 치환."""
    cfg = cfg or {}
    title = str(ch_info.get("title") or ch_info.get("videoTitle") or "chzzk")
    title = re.sub(r'[\\/:*?"<>|]+', "_", title).strip(" _") or "chzzk"
    cid = str(
        ch_info.get("clip_id")
        or ch_info.get("video_no")
        or ch_info.get("live_id")
        or ""
    ).strip()
    chan = str(ch_info.get("channel_name") or "").strip()
    date = str(ch_info.get("date") or "").strip()[:10]
    height = fmt.get("height") if isinstance(fmt, dict) else None

    prefix_map = {
        "none": "",
        "uploader": f"[{chan}] " if chan else "",
        "date_dash_uploader": f"{date} [{chan}] " if (date and chan) else "",
        "date_compact_uploader": (
            f"{date.replace('-', '')} [{chan}] " if (date and chan) else ""
        ),
        "date_dash": f"{date} " if date else "",
        "date_compact": f"{date.replace('-', '')} " if date else "",
    }
    prefix = prefix_map.get(str(cfg.get("filename_prefix", "none") or "none"), "")

    suffix = ""
    if cid:
        suffix = f" [{cid}]"
        if str(cfg.get("filename_suffix", "id") or "id") == "id_res" and height:
            suffix += f" [{height}p]"
    return f"{prefix}{title}{suffix}.mp4"


def _extract_yt_id(url: str) -> str | None:
    """YouTube URL에서 video_id 추출."""
    patterns = [
        r"(?:v=|/)([0-9A-Za-z_-]{11})(?:[&?#]|$)",
        r"youtu\.be/([0-9A-Za-z_-]{11})",
        r"youtube\.com/shorts/([0-9A-Za-z_-]{11})",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def _is_youtube_live_url(ctx, url: str) -> bool:
    """현재 항목이 YouTube 라이브 URL인지 확인."""
    try:
        return ctx.classifier.is_youtube_live(url)
    except AttributeError:
        # classifier 미주입 시 폴백
        return "youtube.com/live" in url or "youtu.be/" in url and "live" in url
