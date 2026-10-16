"""target_downloader 파일명 도출 헬퍼 (P-2).

- 치지직 파일명 생성 (_chzzk_filename — M2b-3부터 sites.chzzk_downloader 소유)

[B8/C-F12] `_is_youtube_live_url` 삭제 — classifier에 해당 메서드도 없고
호출부도 없어 폴백이 사실상 주경로였다. 라이브 판정은 classifier kind로.
[C-DEAD-PIPE] `_extract_yt_id` 삭제 — 호출자 0 (ID는 yt-dlp info에서 온다).
"""
from __future__ import annotations

import os
import re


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


def contain_in_dir(base_dir, name: str, fallback: str = "untitled") -> str:
    """join + 최종방벽 — 살균을 뚫어도 디렉터리를 벗어나지 않는다 (S-1).

    탈출 시도로 판정되면 basename만 취해 base 안에 둔다. abspath 기준
    lexical 판정이라 symlink 해석 차이로 정상 경로가 튕기지 않는다.
    """
    base = os.path.abspath(base_dir or ".")
    cand = os.path.normpath(os.path.join(base, str(name or fallback)))
    if cand == base or cand.startswith(base + os.sep):
        return cand
    return os.path.join(base, os.path.basename(cand) or fallback)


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
