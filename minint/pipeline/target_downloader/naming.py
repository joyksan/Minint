"""target_downloader 파일명 도출 헬퍼 (P-2).

- 치지직 파일명 생성 (_chzzk_filename)

[B8/C-F12] `_is_youtube_live_url` 삭제 — classifier에 해당 메서드도 없고
호출부도 없어 폴백이 사실상 주경로였다. 라이브 판정은 classifier kind로.
[C-DEAD-PIPE] `_extract_yt_id` 삭제 — 호출자 0 (ID는 yt-dlp info에서 온다).
"""
from __future__ import annotations

import re

from minint.foundation.text_parser import _FILENAME_STEM_BUDGET, fit_filename_stem


def sanitize_path_part(val, fallback: str = "untitled") -> str:
    """외부 메타데이터 → 경로 1조각. [S-1] 단일 진실 살균.

    금지문자(`\\/:*?"<>|` + 제어문자) → `_`, 앞뒤 공백·밑줄·점 제거
    (`..`·숨김파일·윈도우 후행점 차단). 빈손이면 폴백.
    """
    try:
        s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(val or ""))
    except Exception:  # noqa: BLE001 — 치환 실패 시 폴백
        return fallback
    s = s.strip(" _.")
    if not s or s in (".", ".."):
        return fallback
    return s


def _chzzk_filename(ch_info, fmt, cfg, media_kind: str = "vod"):
    """치지직 다운로드 파일명 — get_filename_template(cfg) 계약을 치지직 메타로 치환."""
    cfg = cfg or {}
    title = sanitize_path_part(
        str(ch_info.get("title") or ch_info.get("videoTitle") or "chzzk"),
        "chzzk")
    cid = sanitize_path_part(
        str(
            ch_info.get("clip_id")
            or ch_info.get("video_no")
            or ch_info.get("live_id")
            or ""
        ).strip(), "")
    chan = sanitize_path_part(
        str(ch_info.get("channel_name") or "").strip(), "")
    date = sanitize_path_part(str(ch_info.get("date") or ""), "")[:10]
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
    # [M3b-a] 미디어별 기본 확장자 — 현행 전부 mp4 (동작 동일, M5 확장).
    return f"{prefix}{title}{suffix}.{_media_ext(media_kind)}"


# [M3b-a] 미디어별 확장자 테이블 — .mp4 고정 해제 (값은 현행 유지).
_MEDIA_DEFAULT_EXT = {"vod": "mp4", "clip": "mp4", "live": "mp4", "audio": "mp3"}


def _media_ext(kind) -> str:
    return _MEDIA_DEFAULT_EXT.get(str(kind or "").strip().lower(), "mp4")


def playlist_folder_name(title) -> str:
    """플리/페이지 폴더명 — 설정 접두·접미사 제외, 순수 제목만 (결정 13).

    살균은 중앙 헬퍼 단일 진실. 빈 제목은 "playlist" 폴백.
    """
    return sanitize_path_part(title, "playlist")


def resolve_folder_collision(base_dir, name: str) -> str:
    """동명 폴더 재사용 — ` (1)`, ` (2)` 접미 없음.

    pause 후 재시도·다중 다운로드가 기존 폴더를 이어받지 못하고
    새 폴더를 파던 결함 수정. 같은 이름이면 그대로 반환해
    yt-dlp의 부분(.part) 재개·완성 스킵(nooverwrites)이 동작한다.
    서로 다른 플리가 제목만 같으면 같은 폴더에 합쳐진다 (사용자 확정).
    기존 호출부 호환용으로 유지.
    """
    return name


def playlist_index_prefix(index: int, count: int) -> str:
    """플리 순서 prefix — `[01] ` 제로패딩 (1-based, 전체 개수 기준 자릿수).

    순서 보장용이므로 원순서 번호를 유지한다 (선택 빠져도 번호 유지).
    """
    try:
        width = len(str(max(int(count), 1)))
        return f"[{int(index):0{width}d}] "
    except (TypeError, ValueError):
        return ""
