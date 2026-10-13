"""포맷 단일 리스트 원자 (M0 동결, M3a 확장). v_list/a_list 듀얼 삭제 (M3b) 후 유일 경로."""
from dataclasses import dataclass, field

from minint.media.kinds import MediaKind


@dataclass(frozen=True)
class FormatVariant:
    """비디오 2건·이미지 N건·오디오 1건 — 동일 코드 경로."""

    kind: MediaKind
    ext: str
    label: str
    sort_keys: tuple = field(default_factory=tuple)
    id: str = ""  # M3a — yt-dlp format_id (선택 키, 말미 추가)
    meta: dict = field(default_factory=dict)  # M4 — 원본 행 참조 (코덱·BR 등)


def variants_from_lists(v_list, a_list) -> list[FormatVariant]:
    """듀얼 → 단일 (M3a) — 순서 보존(v 전량 + a 전량), 내용 무변환.

    렌더·선택은 기존 v/a를 그대로 본다. variants는 M4 렌더·M5 확장의 정본.
    meta는 원본 dict 참조 (복사 없음 — M3b 삭제 시 유일 출처).
    """
    out: list[FormatVariant] = []
    for d in list(v_list or []):
        if not isinstance(d, dict):
            continue
        out.append(FormatVariant(
            id=str(d.get("id") or ""),
            kind=MediaKind.VIDEO,
            ext=str(d.get("ext") or ""),
            label=str(d.get("label") or ""),
            sort_keys=(len(out),),
            meta=d,
        ))
    for d in list(a_list or []):
        if not isinstance(d, dict):
            continue
        out.append(FormatVariant(
            id=str(d.get("id") or ""),
            kind=MediaKind.AUDIO,
            ext=str(d.get("ext") or ""),
            label=str(d.get("label") or ""),
            sort_keys=(len(out),),
            meta=d,
        ))
    return out


def split_variant_dicts(variants) -> tuple[list, list]:
    """단일 → 듀얼 뷰 (M3b) — meta 참조, 복사 없음. 호출부 이전용."""
    v_rows, a_rows = [], []
    for v in list(variants or []):
        meta = getattr(v, "meta", None)
        if not isinstance(meta, dict):
            continue
        if v.kind == MediaKind.VIDEO:
            v_rows.append(meta)
        elif v.kind == MediaKind.AUDIO:
            a_rows.append(meta)
        # M5 종류(IMAGE/GALLERY)는 듀얼 뷰 없음
    return v_rows, a_rows
