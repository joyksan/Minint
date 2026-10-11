"""media_library — 다운로드 아카이브 라이브러리 스키마 및 원자적 영속화 매니저.

설계 철학 §8.3(원자적 파일 교체 os.replace)을 준수하여 시스템 크래시나 전원 단절 시에도
library.json 파일 손상을 원천 차단합니다. 독립 미디어 탐색기(MediaExplorerWindow)의 SSOT 저장소입니다.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass

from minint.core import config


@dataclass
class MediaRecord:
    """아카이브 미디어 레코드 스키마."""

    id: str               # 고유 식별자 (예: video_id 또는 uuid)
    title: str            # 미디어 제목
    url: str              # 원본 URL
    file_path: str        # 로컬 다운로드 파일 경로
    file_size: int = 0    # 파일 크기 (바이트)
    duration: int = 0     # 재생 시간 (초)
    thumbnail_path: str = ""  # 로컬 썸네일 경로
    downloaded_at: str = ""   # ISO 8601 타임스탬프
    uploader: str = ""    # 채널/업로더 이름
    format: str = ""      # 해상도/컨테이너 포맷 (예: 1080p60 MP4)
    platform: str = ""    # 플랫폼 태그 (YT, CHZ 등)
    # 수급 설정 지문 — 자막·컨테이너 등 산출물을 바꾸는 설정 스냅샷.
    # 재실행 스킵 판정이 네트워크 없이 "같은 설정으로 받은 파일"인지
    # 가린다. 구 레코드(빈값)는 미검증 취급한다 (안전측: 재수급 후 기록).
    sub_fingerprint: str = ""


def fetch_fingerprint(cfg: dict | None) -> str:
    """산출물 결정 설정 지문 — 스킵 판정용 (순서 고정, 소문자 정규화)."""
    cfg = cfg or {}
    try:
        langs = str(cfg.get("subtitle_langs") or "all").strip().lower()
    except Exception:  # noqa: BLE001 — 파손 시 기본값
        langs = "all"
    try:
        cont = str(cfg.get("container") or "mp4").strip().lower()
    except Exception:  # noqa: BLE001 — 파손 시 기본값
        cont = "mp4"

    def _b(key: str) -> str:
        try:
            return "1" if bool(cfg.get(key)) else "0"
        except Exception:  # noqa: BLE001 — 파손 시 0
            return "0"

    return (
        f"sub:{_b('embed_subtitles')}|langs:{langs}|cont:{cont}|"
        f"ao:{_b('audio_only')}|thumb:{_b('embed_thumbnail')}|"
        f"chap:{_b('embed_chapters')}"
    )


def find_record(
    url: str = "", video_id: str = "",
    library_path: str | None = None,
) -> MediaRecord | None:
    """URL·영상 ID로 레코드 조회 — 스킵 판정용 (URL 동등 + ID 동등)."""
    if not url and not video_id:
        return None
    try:
        from minint.core.url_normalizer import youtube_video_id
    except Exception:  # noqa: BLE001 — 임포트 실패 시 URL 동등만
        youtube_video_id = None  # type: ignore[assignment]
    try:
        qvid = str(video_id or "")
        if not qvid and url and youtube_video_id is not None:
            qvid = str(youtube_video_id(url) or "")
    except Exception:  # noqa: BLE001 — 정규화 실패 시 빈값
        qvid = str(video_id or "")
    for r in load_library(library_path):
        try:
            if url and (r.url == url or r.id == url):
                return r
            if qvid and (r.id == qvid or r.url == qvid):
                return r
            if qvid and youtube_video_id is not None:
                try:
                    if youtube_video_id(r.url or "") == qvid:
                        return r
                except Exception:  # noqa: BLE001, S110 — 판정 실패 무시
                    pass
        except Exception:  # noqa: BLE001 — 레코드 파손 스킵
            continue
    return None


def get_default_library_path() -> str:
    """기본 library.json 파일 경로 반환."""
    return os.path.join(config.writable_base(), "library.json")


def load_library(library_path: str | None = None) -> list[MediaRecord]:
    """library.json에서 미디어 레코드 목록을 로드한다. 파일이 없거나 손상 시 빈 목록 반환."""
    path = library_path or get_default_library_path()
    if not os.path.exists(path):
        return []

    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            return []
        records = []
        for item in data:
            if isinstance(item, dict) and "id" in item and "title" in item and "file_path" in item:
                records.append(
                    MediaRecord(
                        id=str(item.get("id", "")),
                        title=str(item.get("title", "")),
                        url=str(item.get("url", "")),
                        file_path=str(item.get("file_path", "")),
                        file_size=int(item.get("file_size", 0)),
                        duration=int(item.get("duration", 0)),
                        thumbnail_path=str(item.get("thumbnail_path", "")),
                        downloaded_at=str(item.get("downloaded_at", "")),
                        uploader=str(item.get("uploader", "")),
                        format=str(item.get("format", "")),
                        platform=str(item.get("platform", "")),
                        sub_fingerprint=str(item.get("sub_fingerprint", "")),
                    )
                )
        return records
    except Exception:  # noqa: BLE001
        return []


def save_library(records: list[MediaRecord], library_path: str | None = None) -> None:
    """미디어 레코드 목록을 원자적으로 library.json에 저장한다 (os.replace 기반)."""
    target_path = library_path or get_default_library_path()
    target_dir = os.path.dirname(target_path)
    os.makedirs(target_dir, exist_ok=True)

    data = [asdict(r) for r in records]
    payload = json.dumps(data, ensure_ascii=False, indent=2)

    # 동일 디렉터리 내 임시 파일 생성 후 원자적 교체
    tmp_fd, tmp_path = tempfile.mkstemp(dir=target_dir, prefix="library_", suffix=".tmp")
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


def add_record(record: MediaRecord, library_path: str | None = None) -> None:
    """새 미디어 레코드를 추가하거나 기존 ID 레코드를 갱신한다."""
    records = load_library(library_path)
    # 기존 동일 id 또는 동일 file_path 존재 시 업데이트, 없으면 추가
    updated = False
    for i, r in enumerate(records):
        if r.id == record.id or (r.file_path and r.file_path == record.file_path):
            records[i] = record
            updated = True
            break
    if not updated:
        records.append(record)

    save_library(records, library_path)
