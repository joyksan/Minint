"""target_downloader 파일명 도출 헬퍼 (P-2).

- 치지직 파일명 생성 (_chzzk_filename)

[B8/C-F12] `_is_youtube_live_url` 삭제 — classifier에 해당 메서드도 없고
호출부도 없어 폴백이 사실상 주경로였다. 라이브 판정은 classifier kind로.
[C-DEAD-PIPE] `_extract_yt_id` 삭제 — 호출자 0 (ID는 yt-dlp info에서 온다).
"""
from __future__ import annotations

import re

from minint.core.text_parser import _FILENAME_STEM_BUDGET, fit_filename_stem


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
    # 긴 제목 ENAMETOOLONG — 표시 절단과 별개로 파일명도 예산에 맞춘다.
    # 접미사([id])는 잘라내지 않고 제목분만 줄인다(동명 식별 유지).
    fixed = len((prefix + suffix).encode("utf-8"))
    title = fit_filename_stem(title, max(16, _FILENAME_STEM_BUDGET - fixed))
    return f"{prefix}{title}{suffix}.mp4"
