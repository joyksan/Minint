### media.py - 순수 미디어 처리 헬퍼 (해상도 라벨 / 임시파일 정리 / FFmpeg 리먹싱 / 코덱 랭킹)
import glob
import os
import re
import subprocess

# 침묵 실패(리먹싱 등)의 증거 기록용 — raw 버스 단일 경유로 이관됨(v3.3.0)

### 사이트 축약기호 매핑 (extractor → 3~4글자 약자)
# 공식 브랜드 축약 우선, 없으면 도메인 앞글자 추출
# 로그 PLATFORM 컬럼에 표시됨 (예: [DEPS] YT, [DL] CHZ)
_EXTRACTOR_SHORT_STATIC = {
    # 영상 플랫폼 (공식/통용 축약)
    "youtube": "YT",
    "twitch": "TW",
    "instagram": "IG",
    "tiktok": "TIKT",
    "facebook": "FB",
    "twitter": "X",
    "x": "X",
    "naver": "NAV",
    "afreecaTV": "AFTV",
    "chzzk": "CHZ",
    "bilibili": "BILI",
    "dailymotion": "DM",
    "vimeo": "VM",
    "rumble": "RM",
    "odysee": "ODY",
    "peertube": "PT",
    # 음악/오디오
    "soundcloud": "SC",
    "spotify": "SP",
    "bandcamp": "BC",
    "mixcloud": "MC",
    # 커뮤니티/포럼 (한국)
    "fmkorea": "FM",
    "theqoo": "TQ",
    "clien": "CL",
    "dcinside": "DC",
    "mlbpark": "MP",
    # 기타
    "reddit": "RD",
    "tumblr": "TB",
    "pornhub": "PH",
    "xvideos": "XV",
    "youku": "YK",
    "iqiyi": "IQ",
}

def platform_short(extractor):
    """yt-dlp extractor 이름 → 3~4글자 축약기호.

    규칙:
    1. 정적 매핑 테이블 우선 (공식 브랜드 축약)
    2. 없으면 추출기명에서 특수문자 제거 후 앞 3~4글자 대문자
    3. 2글자 이하면 그대로 대문자
    """
    if not extractor:
        return "???"
    ext = extractor.strip().lower()
    if ext in _EXTRACTOR_SHORT_STATIC:
        return _EXTRACTOR_SHORT_STATIC[ext]
    # 동적 생성: 언더스코어/하이픈 제거 후 앞 4글자
    clean = re.sub(r"[_\-\s]+", "", ext)
    if len(clean) <= 4:
        return clean.upper()
    return clean[:4].upper()

### 코덱 품질 랭킹 데이터 테이블 (높을수록 우선순위 높음)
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


def audio_lang_tag(lang) -> str | None:
    """오디오 언어 태그 — primary subtag 소문자 (`en-US` → `en`).

    미상·und 계열·비표준은 None (태그 생략). 국가 코드(kr)가 아니라
    yt-dlp이 주는 언어 코드(ko) 그대로 쓴다.
    """
    code = str(lang or "").strip().lower().replace("_", "-").split("-")[0]
    if not code or code in ("und", "mul", "zxx", "mis"):
        return None
    return code if re.fullmatch(r"[a-z]{2,3}", code) else None


def keep_original_audio_only(a_list: list) -> list:
    """오디오 트랙 원본만.

    1순위: `language_preference == 10` (yt-dlp 원본 표식).
    2순위: 표식 없으면 구 휴리스틱 — 더빙을 먼저 열거하고 원본을 마지막에
    붙인다 (`233-0` dubbed … `233-20` original, 2트랙이면 `-1`).
    MORE INFO 문자열은 읽지 않는다 (§12-48).
    대시 없는 구형 ID·비숫자 접미사(`251-drc`)는 단일 취급 — 그대로 둔다.
    입력 순서를 유지한다 (정렬 결과 보존).
    """
    items = list(a_list or [])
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

### 코덱 전체명 → 짧은 표기 매핑 (로그/배지용)
_CODEC_SHORT_NAMES = [
    (("av01", "av1"), "AV1"),
    (("vp09", "vp9"), "VP9"),
    (("avc", "h264", "h.264"), "H264"),
    (("opus",), "OPUS"),
    (("mp4a.40.2",), "AAC-LC"),
    (("mp4a.40.5",), "HE-AAC v1"),
    (("mp4a.40.29",), "HE-AAC v2"),
    (("mp4a", "aac", "m4a"), "AAC"),
    (("vorbis",), "VORBIS"),
]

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
def _fmt_stream_bitrate(tbr_value) -> str:
    """비트레이트를 `50k` / `4.0M` 형식으로 정규화한다.

    [단위 — 여기서 한 번 틀렸고 다시 잡았다]
    yt-dlp 의 `tbr` 은 **kbps** 다(bps 가 아니다). 실측 근거:
        616  1920x1080  vp09  tbr=4039   → 4039 kbps = 4.0M
        398  1280x720   av01  tbr=51     → 51 kbps
    처음에 bps 로 가정해 50000 을 50M 으로 표기했다가 바로잡았다.

    [왜 종전 합산이 틀렸는가]
    종전 구현은 `tbr`(kbps) 와 `abr`(kbps) 를 더했다. 단위는 같았지만,
    문제는 **합 자체가 무의미**하다는 점이다. 두 스트림의 합은 어느 하나의
    화질도 말해주지 않는다. 각자 표기하는 편이 정확하다.
    """
    try:
        br = int(tbr_value or 0)
    except (TypeError, ValueError):
        return ""
    if br <= 0:
        return ""
    if br >= 1000:
        val = br / 1000
        return f"{val:.1f}M" if val != int(val) else f"{int(val)}M"
    return f"{br}k"


def _fmt_audio_bitrate(kbps_value) -> str:
    """오디오 비트레이트 표기 (k 단위 유지).

    [입력 단위 주의] `abr` 는 yt-dlp 에서 **kbps** 로 온다(140 → 140kbps).
    값이 이미 bps 인 dict 도 섞여 있으므로 값의 크기를 보고 정규화한다.
    """
    try:
        br = int(kbps_value or 0)
    except (TypeError, ValueError):
        return ""
    if br <= 0:
        return ""
    if br >= 1000:
        return f"{round(br / 1000)}k"
    return f"{br}k"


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
    format_entry_table,
    format_picker_block,
    format_picker_lines,
    format_picker_table,
    picker_asr_text,
    picker_audio_start,
    picker_combined_widths,
    picker_dual_widths,
    picker_is_combined,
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
    "format_entry_table",
    "format_picker_block",
    "format_picker_lines",
    "format_picker_table",
    "picker_asr_text",
    "picker_audio_start",
    "picker_combined_widths",
    "picker_dual_widths",
    "picker_is_combined",
]

def short_display_id(fid: str) -> str:
    """포맷 ID 표시용 단축 — `_display_id`의 문자열 버전.

    치지직 라이브 ID는 스트림 URL 쿼리 통째(`1080p/hdntl=exp=…&mac=…`,
    100자+)라 카드·F12가 밀린다. 다운로드는 원본 ID로 매칭하므로
    여기서 자르는 건 **표시 문자열뿐**이다.

    [C — 실측 2026-10-08] 종전엔 여기서 숫자 접미사까지 벗겼다
    (`251-21` → `251`). 유튜브 표는 `251-21`을 그대로 보여줘서 같은 포맷이
    갈라졌고, 카드는 표에 없는 ID를 가리켰다. 접미사 제거는 폐기.
    """
    return _display_id(fid)


def base_format_id(fid: str) -> str:
    """숫자 오디오 트랙 접미사 제거 (`251-1` → `251`).

    카드 오디오 토큰 표시용 — 태그(`[ko]`)와 함께 쓴다. 표는 전체 ID를
    유지한다 (매칭 기준). 비숫자 접미사(`251-drc`)·URL은 손대지 않는다.
    """
    text = str(fid or "").strip()
    m = re.match(r"^(\d+)-(\d+)$", text)
    return m.group(1) if m else text


def _pad_to(text: str, width: int) -> str:
    """표시폭 기준 우측 패딩 — 모자라면 그대로(잘라내지 않는다)."""
    text = str(text)
    return text + " " * max(0, width - _display_width(text))


def _asr_text(asr: int) -> str:
    """asr 수치 → 카드 표기 (`· 22.05kHz `, 없으면 빈 문자열)."""
    if asr >= 1000:
        return f"· {asr / 1000:g}kHz "
    if asr > 0:
        return f"· {asr}Hz "
    return ""


def _item_asr(item: dict) -> int:
    try:
        return int((item or {}).get("asr") or 0)
    except (TypeError, ValueError):
        return 0


# 고정폭 하한 — 기존 상수와 동일 (폭 미지정 호출·기존 테스트 불변).
_CARD_WIDTH_FLOORS = {
    "res": 7, "vcodec": 4, "vbr": 5, "acodec": 4, "abr": 5, "asr": 8,
}


def card_field_widths(v_list: list, a_list: list) -> dict:
    """분석별 카드 열폭 — 목록 전체의 필드별 최대 표시폭 (하한 포함).

    [실측 수정 3b] 상수폭(res7·codec4·…)은 `HE-AAC v1`(8자)·`139-drc`(7자)
    같은 실측치를 못 담아 카드가 요동쳤다. 폭을 분석마다 목록에서
    계산하면 같은 분석 내 선택 변경은 열을 흔들지 않는다. 새 분석이면
    폭을 다시 계산한다 (새 데이터 1회 이동, 허용).
    """
    widths = dict(_CARD_WIDTH_FLOORS)
    res_w, vc_w, vb_w, ac_w, ab_w, asr_w = (7, 4, 5, 4, 5, 8)
    for item in v_list or []:
        try:
            height = int(item.get("height") or 0)
        except (TypeError, ValueError):
            height = 0
        try:
            fps_val = round(float(item.get("fps") or 0))
        except (TypeError, ValueError):
            fps_val = 0
        res = f"{height}p{fps_val}" if height and fps_val > 0 else (f"{height}p" if height else "AUDIO")
        res_w = max(res_w, _display_width(res))
        vc_w = max(vc_w, _display_width(short_codec(item.get("vcodec")) or "-"))
        vb_w = max(vb_w, _display_width(_fmt_stream_bitrate(item.get("tbr") or item.get("bitrate"))))
        # [U17] 결합형(V+A 한 행)은 오디오열이 비어 acodec이 v쪽에만 있다.
        # 여기서 안 세면 `AAC-LC`(6자)가 4칸에 넘쳐 뒷열이 밀린다.
        vac = item.get("acodec")
        if vac and str(vac).lower() not in ("none", ""):
            ac_w = max(ac_w, _display_width(short_codec(vac)))
        asr_w = max(asr_w, _display_width(_asr_text(_item_asr(item))))
    for item in a_list or []:
        acodec = item.get("acodec")
        if str(acodec or "").lower() in ("none", ""):
            acodec = None
        ac_w = max(ac_w, _display_width(short_codec(acodec) if acodec else "-"))
        ab_w = max(
            ab_w,
            _display_width(_fmt_audio_bitrate(
                item.get("abr") or item.get("tbr") or item.get("bitrate")
            )),
        )
        asr_w = max(asr_w, _display_width(_asr_text(_item_asr(item))))
    widths.update(
        {"res": res_w, "vcodec": vc_w, "vbr": vb_w,
         "acodec": ac_w, "abr": ab_w, "asr": asr_w}
    )
    # ID 구간 — 최장 (v·a) 쌍 + 괄호. 단독도 같은 자릿수로 맞춘다.
    # [표시 단축] 폭은 화면에 나가는 짧은 ID 기준 — 원본은 행 데이터에 산다.
    max_v = max(
        [_display_width(short_display_id(i.get("format_id") or i.get("id") or "")) for i in v_list or []] or [0]
    )
    max_a = max(
        [_display_width(short_display_id(i.get("format_id") or i.get("id") or "")) for i in a_list or []] or [0]
    )
    widths["ids"] = max_v + (1 if max_v and max_a else 0) + max_a + 2
    return widths


def split_display_lists(v_list: list, a_list: list, audio_only: bool = False):
    """표시용 목록 — 일반 모드에서 합성 파생 오디오는 뺀다.

    치지직 합성 진입은 V+A가 한 파일이라 일반 모드 표시는 결합표가 진실이자
    폭 예산이다. 파생 오디오는 오디오 모드에서만 목록화한다. 분석 데이터
    자체는 손대지 않는다 — 설정 토글 후에도 오디오 목록이 살아 있어야 하므로
    게이트는 표시 시점에만 둔다. 폭 산정은 전체 목록 기준(3b 규칙) 유지.
    """
    if audio_only:
        return v_list, a_list
    return v_list, [a for a in (a_list or []) if not (a or {}).get("muxed_src")]


def format_analysis_card_spans(
    v_list: list,
    a_list: list,
    media_kind: str = "",
    availability: str = "",
    widths: dict | None = None,
    audio_only: bool = False,
) -> list[tuple[str, str]]:
    """분석 카드 2행 — E4 A안 고정폭 조판 (B5 spans 계승).

    형태: `▪ 1080p30  AV1  3.2M · OPUS 135k          (399·251)  VOD (public)`
    고정 구간: `▪`+res7+2칸 · codec4+1칸+br5+1칸 · `·`+acodec4+1칸+abr5 · asr 8칸.
    가변 구간: IDs · KIND (avail). 선택이 바뀌어도 고정 구간 열이 어긋나지 않는다.
    asr 없으면 8칸 공백 (A안 폭 고정). ID는 실제 ID만 — 단독 `(251)`, 쌍 `(399·251)`.

    [A-1 오디오 전용행] `audio_only=True`면 비디오 슬롯을 내리고
    `▪ Audio only  KIND · ACODEC abr asr (aid)`를 낸다 — `▪`·`Audio only`는
    `kind_audioonly`(골드), KIND는 기존 종류색 유지. ID는 오디오만.

    [실측 수정 3b] `widths`가 있으면 그 폭을 쓴다 (`card_field_widths`로
    분석별 계산). 없으면 상수 하한 — 기존 호출·테스트 불변.

    반환 role: `lead`(불릿·해상도) · `dim`(코덱·BR·asr) · `format_id` ·
    `subtle`(상태) · `value`(구조 공백·구분자·IDs).
    """
    w = dict(_CARD_WIDTH_FLOORS)
    w["ids"] = 0
    if widths:
        w.update(widths)
    top_v = v_list[0] if v_list else None
    top_a = a_list[0] if a_list else None

    height = int(top_v.get("height") or 0) if top_v else 0
    fps = top_v.get("fps") if top_v else 0
    try:
        fps_val = round(float(fps or 0))
    except (ValueError, TypeError):
        fps_val = 0

    v_br = _fmt_stream_bitrate(
        (top_v.get("tbr") or top_v.get("bitrate")) if top_v else 0
    )
    a_br = _fmt_audio_bitrate(
        (top_a.get("abr") or top_a.get("tbr") or top_a.get("bitrate"))
        if top_a else 0
    )

    v_short = short_codec(top_v.get("vcodec")) if top_v else "-"
    acodec = None
    if top_a and str(top_a.get("acodec") or "").lower() not in ("none", ""):
        acodec = top_a.get("acodec")
    elif top_v and str(top_v.get("acodec") or "").lower() not in ("none", ""):
        acodec = top_v.get("acodec")

    if height:
        res = f"{height}p{fps_val}" if fps_val > 0 else f"{height}p"
    else:
        res = "AUDIO"

    spans: list[tuple[str, str]] = []
    audio_mode = bool(audio_only)
    if audio_mode:
        # [A-1] 해상도 슬롯 대신 `Audio only` — KIND는 유지 (종류 구분자).
        # 비디오 목록이 있어도 보여주지 않는다 (받는 게 오디오뿐이므로).
        spans.append(("▪ ", "kind_audioonly"))
        spans.append(("Audio only  ", "kind_audioonly"))
    else:
        spans.append(("▪ ", "lead"))
        spans.append((_pad_to(res, w["res"]) + "  ", "lead"))
    # [U17] KIND를 해상도 바로 뒤로 — ID가 길어져도 종류가 끝으로
    # 밀려나지 않는다.
    # [2026-10-09 종류별 색] pick `.t-*` 어휘를 카드로 확장. VOD는 기존
    # accent 유지, SHORTS/CLIP(숏폼)·LIVE/Playlist 전용 역할. AUDIO는 subtle.
    # [가용성 표기 폐지] 기본값 public은 정보가 아니고, 제한(멤버십·연령)은
    # 쿠키 팝업+에러 로그가 이미 알린다. 카드 줄은 종류만 남긴다.
    kind = str(media_kind or "VOD").upper()
    kind_role = {
        "SHORTS": "kind_shorts",
        "CLIP": "kind_shorts",
        "LIVE": "kind_live",
        "STREAMED": "kind_streamed",
        "PLAYLIST": "kind_playlist",
    }.get(kind, "accent" if kind == "VOD" else "subtle")
    spans.append((f"{kind}  ", kind_role))
    if top_v and not audio_mode:
        spans.append((_pad_to(v_short, w["vcodec"]) + " ", "dim"))
        spans.append((_pad_to(v_br, w["vbr"]) + " ", "dim"))
    elif not audio_mode:
        # 오디오 전용 — v 슬롯은 공백으로 (열 맞춤, A안 폭 고정).
        spans.append((" " * (w["vcodec"] + 1 + w["vbr"] + 1), "value"))
    spans.append(("· ", "dim"))
    spans.append((_pad_to(short_codec(acodec) if acodec else "-", w["acodec"]) + " ", "dim"))
    asr = 0
    for src in (top_a, top_v):
        asr = _item_asr(src)
        if asr:
            break
    # [U17] 값 없는 열은 패딩째 버린다 — 빈 abr(5)+asr(8)이 `AAC-LC` 뒤에
    # 14칸 공백을 만들던 범인. 값 있으면 기존 폭 유지.
    spans.append((_pad_to(a_br, w["abr"]) if a_br else "", "dim"))
    spans.append((_pad_to(_asr_text(asr), w["asr"]) if asr else "", "dim"))

    v_fid = str((top_v or {}).get("format_id") or (top_v or {}).get("id") or "").strip()
    a_fid = str((top_a or {}).get("format_id") or (top_a or {}).get("id") or "").strip()
    # ID는 실제 ID만 토큰 분리 — 라벤더 식별 유지 (B5 계승).
    # [표시 단축] 화면에는 짧은 ID — 매칭은 원본 ID로 행 데이터에서 한다.
    # [A-1] 오디오 모드는 오디오 ID만 — 비디오는 받지 않으므로 제시하지 않는다.
    ids = [x for x in ((a_fid,) if audio_mode else (v_fid, a_fid)) if x]
    disp = [short_display_id(x) for x in ids]
    if disp:
        # [사용자 지정] ID 토큰 전체를 연보라로 — 괄호·구분자 포함.
        spans.append(("(", "format_id"))
        for i, fid in enumerate(disp):
            if i:
                spans.append(("·", "format_id"))
            # 오디오는 itag만 + 언어 태그 — `-2` deduplication 번호는
            # 표(전체 ID)와 카드(원본 추적)의 역할이 다르다. 매칭은 표가,
            # 카드는 `251 [ko]`로 읽힌다. 미상 언어는 번호 유지(정보 보존).
            if i == len(disp) - 1 and top_a:
                tag = audio_lang_tag(top_a.get("language"))
                if tag:
                    spans.append((base_format_id(fid), "format_id"))
                    spans.append((")", "format_id"))
                    spans.append((f" [{tag}]", "format_id"))
                    return spans
            spans.append((fid, "format_id"))
        # [U17] IDs 뒤 패딩 삭제 — KIND가 앞으로 오면서 뒤에 정렬할
        # 대상이 없어졌다. 줄 끝 공백은 `endswith` spans 검증을 깨서
        # 색 전체를 날린다 (실측: 카드 무색).
        spans.append((")", "format_id"))

    return spans


def format_analysis_card(
    v_list: list,
    a_list: list,
    media_kind: str = "",
    availability: str = "",
    audio_only: bool = False,
) -> str:
    """E4 카드 str 래퍼 — spans 합과 동일 보장."""
    return "".join(
        text
        for text, _role in format_analysis_card_spans(
            v_list, a_list, media_kind=media_kind, availability=availability,
            audio_only=audio_only,
        )
    )

def short_codec(codec):
    raw = str(codec or "")
    c = raw.strip().lower()
    if not c:
        return "?"
    exact = next((name for keys, name in _CODEC_SHORT_NAMES if c in keys), None)
    if exact:
        return exact
    return next(
        (name for keywords, name in _CODEC_SHORT_NAMES if any(k in c for k in keywords)),
        raw.upper(),
    )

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

def cleanup_temp_files(filepath):
    """작업 중단 시 .part, .ytdl, .f*** 스트림 조각 및 임시 썸네일 일괄 삭제.

    [cleanup.py 통합] .f251 등 yt-dlp 스트림 조각(f코드)과 mp4/webm 등
    출력 확장자를 정규식으로 먼저 벗겨 base 경로를 산정한다 — splitext만
    쓰는 구버전은 '제목.f251.mp4' 형태의 조각을 잡지 못했다.
    """
    if not filepath:
        return
    try:
        dir_name = os.path.dirname(filepath)
        file_name = os.path.basename(filepath)

        # f코드 검출 및 제거 (예: .f251, .f137, .f401)
        file_name_clean = re.sub(r"\.f\d+.*$", "", file_name)

        # 일반 확장자 제거 (예: .part, .ytdl, .webm, .mp4)
        file_name_clean = re.sub(
            r"\.(part|ytdl|temp|mp4|webm|mkv|3gp|flv|ts)$",
            "",
            file_name_clean,
            flags=re.IGNORECASE,
        )

        base_path = os.path.join(dir_name, file_name_clean)
        # [D — 실측 2026-10-08] glob 패턴에 `[` `]`가 그대로 실리면 문자
        # 클래스로 해석돼 0건이 나온다. 영상 제목은 `[26.10.01] … [xfjwwR_SNYM]`
        # 처럼 대괄호를 자주 담고 그래서, 취소 후 241MB `.part`가 남았다.
        # `escape`는 경로를 **리터럴**로 만든다 — 우리가 원하는 동작이다.
        # (반대로 `_combined_cells`의 ID 폭 산출은 escape가 아니다 — 거긴
        #  문자열 폭만 재고 glob을 타지 않는다.)
        search_pattern = glob.escape(base_path) + "*"

        for target in glob.glob(search_pattern):
            base = os.path.basename(target)
            # [T5] 취소 잔여 2종 추가 — `-Frag`(DASH/HLS 조각, audio opus 포함)와
            # 미병합 `.fNNN` 스트림 고아. 둘 다 최종 산출물에 올 수 없는 이름이다
            # (최종물은 `[id].ext`로 끝나고 PP 출력에 f코드가 없다 — R1).
            if (target.endswith(
                (
                    ".part",
                    ".ytdl",
                    ".temp",
                    "_temp.ts",
                    "_temp_thumb.jpg",
                    ".webp",
                    ".jpg",
                    ".png",
                )
            ) or "-Frag" in base
                    or re.search(r"\.f\d+\.(mp4|webm|mkv|m4a|opus|m4v|mov|flv|ts)$",
                                 base, re.IGNORECASE)
                    ) and os.path.exists(target):
                try:
                    os.remove(target)
                except OSError:
                    pass
    except OSError:
        pass

def remux_live_to_container(ts_path, container_setting="mp4"):
    if not ts_path or not os.path.exists(ts_path):
        return None
    target_ext = container_setting.lower()
    if target_ext not in ["mp4", "mkv"]:
        target_ext = "mp4"

    out_path = os.path.splitext(ts_path)[0] + f".{target_ext}"
    try:
        from minint.infra.components_registry import ffmpeg_bin

        _ff = ffmpeg_bin()
    except RuntimeError:
        return None
    cmd = [_ff, "-y", "-i", ts_path, "-c", "copy", out_path]

    try:
        subprocess.run(cmd, capture_output=True, check=True, timeout=120)
        if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
            os.remove(ts_path)
            return out_path
    except Exception as e:  # noqa: BLE001 — remux 실패는 raw 버스 로깅
        # [증거 남김] windowed 빌드에선 print가 소멸하므로 히스토리에 기록 —
        # 임시 ts는 실패 시 보존되므로 사용자가 재시도할 수 있다.
        from minint.core.diagnostics import raw_log_handler as raw_log
        from minint.core.diagnostics.log_event import LogEvent
        raw_log.raw(
            "media",
            LogEvent(
                stage="MERG", status="FAIL", scope="FFMP",
                msg=f"live remux failed - ts kept ({os.path.basename(ts_path)}): "
                f"{type(e).__name__}: {e}",
                is_error=True,
            ),
            to_tui=False,
        )

    return ts_path


def format_total_duration(total_secs) -> str:
    """재생목록 총재생시간 — "18m 12s" / "40m" / "1h 5m" / "45s". 0 단위 생략."""
    try:
        s = int(total_secs or 0)
    except (TypeError, ValueError):
        return ""
    if s <= 0:
        return ""
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}h {m}m" if m else f"{h}h"
    if m:
        return f"{m}m {sec}s" if sec else f"{m}m"
    return f"{sec}s"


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
