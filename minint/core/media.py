### media.py - 순수 미디어 처리 헬퍼 (해상도 라벨 / 임시파일 정리 / FFmpeg 리먹싱 / 코덱 랭킹)
import re

from minint.core.analysis_card import (
    card_field_widths,
    format_analysis_card,
    format_analysis_card_spans,
    format_total_duration,
    playlist_second_line,
    short_codec,
    split_display_lists,
)
from minint.core.media_tables import (
    PICKER_AUDIO_COL_WIDTHS,
    PICKER_COLUMN_GAP,
    PICKER_COMBINED_COL_WIDTHS,
    PICKER_COMBINED_HEADERS,
    PICKER_MARKER_SLOTS,
    PICKER_TAG_SLOTS,
    PICKER_VIDEO_COL_WIDTHS,
    _display_id,
    _display_width,
    audio_lang_tag,
    base_format_id,
    format_entry_table,
    format_picker_block,
    format_picker_lines,
    format_picker_table,
    picker_asr_text,
    picker_audio_start,
    picker_combined_widths,
    picker_dual_widths,
    picker_is_combined,
    short_display_id,
)

__all__ = [
    "PICKER_AUDIO_COL_WIDTHS",
    "PICKER_COLUMN_GAP",
    "PICKER_COMBINED_COL_WIDTHS",
    "PICKER_COMBINED_HEADERS",
    "PICKER_MARKER_SLOTS",
    "PICKER_TAG_SLOTS",
    "PICKER_VIDEO_COL_WIDTHS",
    "_display_id",
    "_display_width",
    "audio_lang_tag",
    "base_format_id",
    "card_field_widths",
    "format_analysis_card",
    "format_analysis_card_spans",
    "format_entry_table",
    "format_picker_block",
    "format_picker_lines",
    "format_picker_table",
    "format_total_duration",
    "picker_asr_text",
    "picker_audio_start",
    "picker_combined_widths",
    "picker_dual_widths",
    "picker_is_combined",
    "playlist_second_line",
    "short_codec",
    "short_display_id",
    "split_display_lists",
]

# 침묵 실패(리먹싱 등)의 증거 기록용 — raw 버스 단일 경유로 이관됨(v3.3.0)

### 사이트 축약기호 매핑 (extractor → 3~4글자 약자)
# 공식 브랜드 축약 우선, 없으면 도메인 앞글자 추출
# 로그 PLATFORM 컬럼에 표시됨 (예: [DEPS] YT, [DL] CHZ)
_VIDEO_CODEC_RANKS = [
    (("av01", "av1"), 3),
    (("vp09", "vp9"), 2),
    (("avc", "h264", "h.264"), 1),
]
_AUDIO_CODEC_RANKS = [
    (("opus",), 30),
    (("mp4a", "aac", "m4a"), 20),
    (("vorbis",), 10),
]

def get_video_codec_rank(vcodec):
    v = str(vcodec).lower()
    return next(
        (rank for keywords, rank in _VIDEO_CODEC_RANKS if any(k in v for k in keywords)),
        0,
    )

def get_audio_codec_rank(acodec, fid=""):
    a = str(acodec).lower()
    f = str(fid).lower()
    rank = next(
        (rank for keywords, rank in _AUDIO_CODEC_RANKS if any(k in a for k in keywords)),
        0,
    )
    return rank - 1 if "drc" in f else rank


def audio_quality_key(item: dict) -> tuple:
    """오디오 화질 정렬 키 — 코덱 랭크 우선, 동급 내 비트레이트.

    [U22] 비트레이트만 보면 압축 효율이 좋은 코덱이 진다 (140 129k AAC가
    251 128k opus를 이기던 전도). yt-dlp -F도 251을 최상에 둔다.
    """
    item = item or {}
    try:
        abr = int(item.get("abr") or 0)
    except (TypeError, ValueError):
        abr = 0
    return (get_audio_codec_rank(item.get("acodec"), item.get("id")), abr)


ORIGINAL_LANG_PREFERENCE = 10  # yt-dlp: original 오디오 선호도


def _lang_pref(item: dict):
    v = (item or {}).get("language_preference")
    return v if isinstance(v, (int, float)) else None


def _base_itag(fid: str) -> str:
    m = re.match(r"^(\d+)(?:-\d+)?$", fid)
    return m.group(1) if m else fid


def keep_original_audio_only(audio_rows: list) -> list:
    """오디오 트랙 원본만.

    1순위: `language_preference == 10` (yt-dlp 원본 표식).
    2순위: 표식 없으면 구 휴리스틱 — 더빙을 먼저 열거하고 원본을 마지막에
    붙인다 (`233-0` dubbed … `233-20` original, 2트랙이면 `-1`).
    MORE INFO 문자열은 읽지 않는다 (§12-48).
    대시 없는 구형 ID·비숫자 접미사(`251-drc`)는 단일 취급 — 그대로 둔다.
    입력 순서를 유지한다 (정렬 결과 보존).
    """
    items = list(audio_rows or [])
    groups: dict = {}
    for item in items:
        fid = str((item or {}).get("format_id") or (item or {}).get("id") or "")
        groups.setdefault(_base_itag(fid), []).append(item)

    def _keep(item) -> bool:
        fid = str((item or {}).get("format_id") or (item or {}).get("id") or "")
        group = groups[_base_itag(fid)]
        prefs = [(x, _lang_pref(x)) for x in group]
        if any(p == ORIGINAL_LANG_PREFERENCE for _, p in prefs):
            return _lang_pref(item) == ORIGINAL_LANG_PREFERENCE
        if any(p is not None for _, p in prefs):
            best = max(p for _, p in prefs if p is not None)
            return _lang_pref(item) == best
        # 표식 전무 — 구 휴리스틱 (숫자 접미사 최대 생존).
        m = re.match(r"^(\d+)-(\d+)$", fid)
        if not m:
            return True
        nums = [int(re.match(r"^(\d+)-(\d+)$", str(
            (x or {}).get("format_id") or (x or {}).get("id") or "")).group(2))
            for x in group
            if re.match(r"^(\d+)-(\d+)$", str(
                (x or {}).get("format_id") or (x or {}).get("id") or ""))]
        return bool(nums) and int(m.group(2)) == max(nums)

    return [x for x in items if _keep(x)]

def codec_detail(codec):
    """코덱 상세 문자열('mp4a.40.2', 'avc1.640028') — 없으면 빈 값."""
    c = str(codec or "").strip()
    if not c or c.lower() in ("none", "?"):
        return ""
    s = short_codec(c)
    # 총칭 이름과 동일하거나 구두점만 다른 경우 (예: 'H.264' == 'H264', 'AAC' == 'AAC')
    norm_c = re.sub(r"[-._\s]", "", c).lower()
    norm_s = re.sub(r"[-._\s]", "", s).lower()
    if norm_c == norm_s:
        return ""
    return c

def audio_flat(acodec):
    """짧은 이름과 상세를 괄호 없이 결합('AAC-LC mp4a.40.2') — 헤더 가지·배지용."""
    s = short_codec(acodec)
    d = codec_detail(acodec)
    return f"{s} {d}".strip()

def audio_spec(acodec):
    """오디오 코덱 표기의 단일 출처 — 짧은 이름과 상세(mp4a.40.2 등) 결합."""
    s = short_codec(acodec)
    d = codec_detail(acodec)
    return f"{s} ({d})" if d else s


# [v4.0.0][13] 폐기 — format_codec_spec() / format_stream_summary()
#
# 두 함수는 구형 ANAL 마감 경로(`MainWindow._emit_format_logs()`) 전용이었다.
# 그 경로는 호출부 0건으로 죽어 있고, 스펙 줄 SSOT는 아래
# format_analysis_card() 단 하나다 (E4에서 format_clean_stream_spec 계승).
# 자동 분석(on_analyze_success) · 수동 선택(_replace_analysis_stream_spec) ·
# 셀렉터 실시간 프리뷰가 모두 이 함수 하나를 쓰므로, 구형 두 함수를 지워
# 출력 이갈림을 없앤다.
def cli_format_desc(f):
    """yt-dlp -F 표(CLI) 컬럼을 한 줄로 재현 — 모든 소스의 포맷 표기 단일 출처."""
    f = f or {}
    vc = f.get("vcodec")
    ac = f.get("acodec")
    has_v = str(vc or "none") not in ("none", "")
    has_a = str(ac or "none") not in ("none", "")
    br = int(f.get("tbr") or f.get("abr") or 0)
    proto = str(f.get("protocol") or "").strip()
    rate_proto = " ".join(x for x in ((f"{br}k" if br else ""), proto) if x)

    parts = [str(f.get("ext") or "?").lower()]
    if has_v or int(f.get("height") or 0):
        res = f.get("resolution") or (
            f"{f.get('height')}p" if f.get("height") else "?"
        )
        fps_s = f" {int(f['fps'])}fps" if f.get("fps") else ""
        parts.append(f"{res}{fps_s}".strip())
        if rate_proto:
            parts.append(rate_proto)
        parts.append(short_codec(vc) if has_v else "?")
        if has_a:
            parts.append(audio_spec(ac))
    else:
        parts.append(audio_spec(ac) if has_a else "?")
    return " | ".join(p for p in parts if p)


# 드롭다운 라벨용 콘텐츠 타입 상수
_CONTENT_TYPE_LIVE = "LIVE"
_CONTENT_TYPE_VOD = "VOD"
_CONTENT_TYPE_SHORTS = "SHORTS"
_CONTENT_TYPE_CLIP = "CLIP"


def _format_bitrate(br):
    """비트레이트를 읽기 좋은 단위로 변환 — 8.4M, 119k 등."""
    br = int(br or 0)
    if br >= 1000:
        val = br / 1000
        # 소수점 첫째 자리까지 표기 (8.4M, 1.2M 등)
        return f"{val:.1f}M" if val != int(val) else f"{int(val)}M"
    return f"{br}k" if br else "?k"


def _format_protocol(f):
    """프로토콜 정보를 'PROTOCOL : TYPE' 형식으로 포맷."""
    proto = str(f.get("protocol") or "").strip().upper()
    ext = str(f.get("ext") or "").strip().upper()
    note = str(f.get("format_note") or "").strip().upper()
    
    # format_note에서 DASH, HLS 등 키워드 추출
    dash = "DASH" if "DASH" in note else ""
    hls = "HLS" if "HLS" in note else ""
    
    parts = []
    if proto:
        parts.append(proto)
    # ext가 protocol과 다르면 추가 (예: HTTPS + M3U8)
    if ext and ext != proto and ext != "?":
        if dash and dash not in parts:
            parts.append(dash)
        elif hls and hls not in parts:
            parts.append(hls)
        elif ext not in parts:
            parts.append(ext)
    elif dash:
        parts.append(dash)
    elif hls:
        parts.append(hls)
    
    return " : ".join(p for p in parts if p) if parts else "?"


def format_dropdown_label(f, content_type=""):
    """Fixed-Column ASCII Pipe Style 드롭다운 라벨 — 모든 소스의 포맷 표기 단일 출처.
    
    포맷: [1080p60]  8.4M  │  HTTPS : DASH  │  LIVE
           [ AUDIO ]  119k  │  HTTPS : DASH  │  VOD
    
    콘텐츠 타입(content_type): LIVE, VOD, SHORTS, CLIP (또는 빈 문자열)
    f: yt-dlp format dict
    """
    f = f or {}
    vc = f.get("vcodec")
    ac = f.get("acodec")
    has_v = str(vc or "none").strip() not in ("none", "", "None")
    has_a = str(ac or "none").strip() not in ("none", "", "None")
    br = int(f.get("tbr") or f.get("abr") or 0)
    height = int(f.get("height") or 0)
    fps = int(f.get("fps") or 0)
    
    # Column 1: 해상도/오디오 표시
    if has_v or height:
        res_str = f"{height}p" if height else "?"
        if fps:
            res_str += str(fps)
        col1 = f"[{res_str}]"
    elif has_a:
        col1 = "[ AUDIO ]"
    else:
        col1 = "[ ? ]"
    
    # Column 2: 비트레이트
    col2 = _format_bitrate(br)
    
    # Column 3: 프로토콜 정보
    col3 = _format_protocol(f)
    
    # Column 4: 콘텐츠 타입 (선택)
    col4 = content_type.upper() if content_type else ""
    
    # 고정 칼럼 조립 (Column 1은 9칸, Column 2은 6칸으로 정렬)
    label = f"{col1:<9} {col2:>5}  │  {col3}"
    if col4:
        label += f"  │  {col4}"
    return label

def format_bytes(size):
    """바이트(Bytes) 수치를 KB, MB, GB 단위로 자동 환산"""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PB"

def selected_time_summary(sel_entries, expanded) -> str:
    """확정 선택 총시간 — `11m` / 부분이면 `≈11m` / 전무면 "" (P3).

    직접 항목 duration + 선택 플리의 전개분 duration을 합산한다.
    목록 카드 L2 duration도 같은 관례를 쓴다.
    """
    durs: list = []
    units = 0
    expanded = expanded or {}
    for e in sel_entries or []:
        if not isinstance(e, dict):
            continue
        if str(e.get("kind") or "") == "Playlist":
            vids = expanded.get(e.get("url") or "") or []
            units += len(vids)
            durs.extend(v.get("duration") for v in vids
                        if isinstance(v, dict) and isinstance(v.get("duration"), (int, float)))
        else:
            units += 1
            d = e.get("duration")
            if isinstance(d, (int, float)):
                durs.append(d)
    if not durs:
        return ""
    text = format_total_duration(sum(durs))
    if not text:
        return ""
    return f"≈{text}" if len(durs) < units else text
