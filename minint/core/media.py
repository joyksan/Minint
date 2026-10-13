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


def picker_asr_text(value) -> str:
    """선택 표 ASR 셀 표기 — `48kHz` / `44.1kHz` / `-`.

    [왜 카드 `_asr_text`를 안 쓰는가] 카드는 `· 48kHz ` 형태(구분자 포함)의
    카드줄 토큰이고, 표 셀은 구분자 없는 순수 값이다. 합치면 한쪽이 깨진다.
    """
    try:
        asr = int(value or 0)
    except (TypeError, ValueError):
        return "-"
    if asr <= 0:
        return "-"
    if asr >= 1000:
        return f"{asr / 1000:g}kHz"
    return f"{asr}Hz"


def _display_id(src) -> str:
    """표시 ID **단일 출처** — 카드와 표가 함께 부른다.

    [C — 실측 2026-10-08] 종전엔 카드만 `base_format_id`로 접미사를 벗기고
    표는 원본(`251-21`)을 보여, SAME 포맷이 갈라졌다. 유효 ID를 고르는 유일한
    기준은 **표에 보이는 문자열**이어야 한다 — 카드가 그 기준을 깎으면 안 된다.
    → 접미사 제거를 접는다. URL만 줄인다(`1080p/hdntl=…` → `1080p`).

    [열폭 파생도 이 출처를 따른다 — 실측에서 발견한 2차 결함]
    `_dual_audio_cells`가 `base_format_id`로 **폭을 잰 뒤** 렌더는 원본
    (`251-21`)을 쓰면, 폭 3자 어긋나 오디오 열이 깨진다. 그래서 세 곳이
    같은 함수를 부른다.

    `FormatRow`·문자열·dict를 모두 받는다 — core가 ui 타입을 import하지 않으므로.
    """
    if isinstance(src, str):
        fid = src
    else:
        fid = str(getattr(src, "id", "") or "")
    text = fid.strip()
    if "/" not in text:
        return text
    if "://" in text:
        return text[:16] + "…"
    head = text.split("/", 1)[0]
    return head if head else text[:16] + "…"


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


def _display_width(text) -> int:
    """표시 폭 — 전각(CJK)은 2칸. 코덱 문자열은 ASCII지만 asr·ID 혼용 대비."""
    import unicodedata

    return sum(
        2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        for ch in str(text)
    )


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


# ── 포맷 선택 표 순수 문자열 조판 (v4.0.0 Plan 12 Task 3) ────────────
#
# [왜 core에 두는가] 포맷 선택 표는 `format_clean_stream_spec()`과 같은
# "앱이 문자열을 소유하고 Qt는 픽셀만 출력한다"는 조판 경계에 속한다.
# Qt를 import하면 core→ui 계층이 뒤집히므로 이 모듈은 순수 파이썬만 쓴다.
#
# [왜 폭 상수를 여기서 다시 선언하는가] Task 2의 `VIDEO_COL_WIDTHS` 는
# `ui/components/format_picker_overlay.py`에 있다. ui가 core를 import하는
# 방향은 정상이나 core가 ui를 import하면 뒤집힌다. 그래서 **값을 여기서
# 단독 소유**한다. 두 값이 어긋나면 열이 어긋나므로 테스트가 서로를
# 고정한다.

#: 좌(VIDEO) 컬럼 셀 문자 폭 (ID RES FPS BITRATE CODEC)
#: 하한 규칙 — 헤더 길이 이상 + 식별자(ID 8) 유지. 그 이상은 행 최장 기준
#: 동적 성장(`_grow_widths`)이라 렌더마다 전행에서 재계산되므로, 하한을
#: 낮춰도 분석 내 지터가 없다 (2026-10-10 실측: 구 하한이 rendered 109폭을
#: 강제해 viewport를 넘겼다). ID는 8 — DRC ID 7자·`hls-1234` 절단 금지.
PICKER_VIDEO_COL_WIDTHS = (8, 5, 3, 7, 5)
#: 우(AUDIO) 컬럼 셀 문자 폭 (ID BITRATE CODEC ASR) — 동일 규칙.
PICKER_AUDIO_COL_WIDTHS = (8, 7, 5, 5)
#: 결합형 단일표 셀 문자 폭 하한 (ID EXT RES FPS TBR PROTO VCODEC ACODEC).
#: 열 순서는 `yt-dlp -F`와 같다. 값은 하한 — 실제 폭은 행에서 계산한다.
PICKER_COMBINED_COL_WIDTHS = (10, 5, 9, 5, 8, 7, 8, 8)
PICKER_COMBINED_HEADERS = ("ID", "EXT", "RES", "FPS", "TBR", "PROTO", "VCODEC", "ACODEC")
#: 두 컬럼 사이 구분 슬롯(공백 2칸) — 선은 QPainter가 덧그린다
PICKER_COLUMN_GAP = 2
#: 선택 마커 접두 폭 ("> " 또는 "  ") — 마커는 셀 폭 밖 별도 슬롯
PICKER_MARKER_SLOTS = 2
#: TAG 최장 길이 ("[COMPAT]" = 8)
PICKER_TAG_SLOTS = 8


def _fit(text: str, width: int) -> str:
    """셀 폭에 맞춰 좌측 정렬하고 초과분은 '…'로 절단한다.

    [왜 tail 절단인가] ID/비트레이트는 **끝**을 봐야 의미를 알 수 있다
    ('mp4' → 'mp…' 로 줄면 무엇인지 모른다). 그러니 앞을 자르지 않는다.
    한글 등 넓은 글리프는 고정폭에서 어긋나므로 너비 초과 시 잘라낸다.
    """
    text = str(text if text is not None else "")
    if len(text) <= width:
        return text.ljust(width)
    if width <= 1:
        return "…"[:width].ljust(width)
    return text[:width - 1] + "…"


def _row_cells(cells: tuple, widths: tuple) -> str:
    """셀들을 고정폭으로 이어붙인 한 줄 조판.

    반환 폭은 `sum(widths) + len(widths) - 1` 이다 — 셀 사이에 구분 공백이
    `len(widths) - 1` 개 들어가기 때문이다. **이 폭 산식은 표 전체의 기준**이므로
    마커 접두를 합칠 때도 반드시 같은 값을 쓴다.
    """
    parts = [_fit(c, w) for c, w in zip(cells, widths)]
    return " ".join(parts)


def _row_width(widths: tuple) -> int:
    """`_row_cells()` 가 돌려주는 문자열의 정확한 길이."""
    return sum(widths) + len(widths) - 1


def _row_attr(row, name: str, default: str = "-") -> str:
    """행에서 표시 문자열 한 칸 — FormatRow·dict 둘 다 된다."""
    if row is None:
        return default
    val = getattr(row, name, None) if not isinstance(row, dict) else row.get(name)
    if val is None or val == "":
        return default
    return str(val)


def _is_fallback_row(row) -> bool:
    """`none`/`auto` 껍데기 행 — 데이터가 없을 때의 자리 표시자."""
    if row is None:
        return True
    if isinstance(row, dict):
        fid = str(row.get("format_id") or row.get("id") or "")
        return fid in ("none", "auto") or not fid
    return bool(getattr(row, "is_fallback", False))


def picker_is_combined(v_rows, a_rows) -> bool:
    """결합형(단일표) 여부.

    1) 치지직 HLS/MP4 등 한 포맷에 영상+음성이 함께 있어 별도 오디오 목록이 없는 경우
    2) 유튜브 라이브 등 오디오 트랙이 분리 제공되지 않아 오디오열이 `auto` fallback만 남는 경우
    좌우 분할 대신 `yt-dlp -F`식 단일표(ID EXT RES FPS TBR PROTO VCODEC ACODEC)로 보여준다.
    판정은 행 데이터로 — URL·플랫폼 추측 금지.
    """
    vids = [r for r in (v_rows or []) if not _is_fallback_row(r)]
    if not vids:
        return False
    auds = [r for r in (a_rows or []) if not _is_fallback_row(r)]
    return not auds


def _grow_widths(cells_list: list, floors: tuple) -> tuple:
    """열별 최대 표시폭 — 하한(floors) 아래로는 내려가지 않는다."""
    widths = list(floors)
    for cells in cells_list:
        for i, c in enumerate(cells):
            if i < len(widths):
                widths[i] = max(widths[i], _display_width(str(c)))
    return tuple(widths)


def picker_dual_widths(v_rows, a_rows) -> tuple:
    """좌우 분할표 실제 열폭 — 최장 셀 기준, 상수 하한."""
    vw = _grow_widths(
        [_dual_video_cells(r) for r in (v_rows or [])],
        PICKER_VIDEO_COL_WIDTHS,
    )
    aw = _grow_widths(
        [_dual_audio_cells(r) for r in (a_rows or [])],
        PICKER_AUDIO_COL_WIDTHS,
    )
    return vw, aw


def picker_combined_widths(v_rows) -> tuple:
    """결합 단일표 실제 열폭 — 최장 셀 기준, 상수 하한."""
    return _grow_widths(
        [_combined_cells(r) for r in (v_rows or [])],
        PICKER_COMBINED_COL_WIDTHS,
    )


def picker_audio_start(v_rows, a_rows) -> int:
    """분할표에서 오디오열 시작 문자 오프셋 — 클릭 좌우 판정용."""
    vw, _aw = picker_dual_widths(v_rows, a_rows)
    return PICKER_MARKER_SLOTS + _row_width(vw) + PICKER_COLUMN_GAP + PICKER_MARKER_SLOTS


def _dual_video_cells(row) -> tuple:
    if row is None:
        return ("",) * 5
    return (
        _row_attr(row, "id"), _row_attr(row, "res"), _row_attr(row, "fps"),
        _row_attr(row, "bitrate"), _row_attr(row, "codec"),
    )


def _dual_audio_cells(row) -> tuple:
    if row is None:
        return ("",) * 4
    if isinstance(row, dict):
        asr = picker_asr_text(row.get("asr"))
    else:
        asr = _row_attr(row, "asr")
    return (
        # [C] 표시 ID는 `_display_id` 단일 출처 — 폭과 렌더가 같은 문자열을 쓴다.
        _display_id(_row_attr(row, "id")), _row_attr(row, "bitrate"),
        _row_attr(row, "codec"), asr,
    )


def _combined_cells(row) -> tuple:
    if row is None:
        return ("",) * 8
    combined = getattr(row, "combined_cells", None)
    if callable(combined):
        cells = tuple(combined())
        # [C] 결합표 ID도 `_display_id` 단일 출처 — 매칭은 행 원본 ID로.
        return (_display_id(cells[0]),) + cells[1:]
    return (
        _display_id(_row_attr(row, "id")), _row_attr(row, "ext"), _row_attr(row, "res"),
        _row_attr(row, "fps"), _row_attr(row, "bitrate"),
        _row_attr(row, "proto"), _row_attr(row, "codec"),
        _row_attr(row, "acodec"),
    )


def format_picker_lines(
    v_rows,
    a_rows,
    focus: str = "video",
    sel_v: int = 0,
    sel_a: int = 0,
    combined: bool | None = None,
    audio_only: bool = False,
) -> list:
    """포맷 선택 표를 **순수 문자열 목록**으로 조판한다.

    형태(분할):
        [빈 줄]
        VIDEO FORMATS (Focus)          AUDIO FORMATS
        ID    RES       FPS   BITRATE   CODEC        ID ...
        > 137  1080p     30    4.0M      H264         ...

    형태(오디오 전용 — A-2): AUDIO 섹션 단일열. VIDEO 섹션 없음.

    형태(결합 — 치지직 등 V+A 한 행):
        FORMATS
        ID   EXT   RES   FPS   TBR   PROTO   VCODEC   ACODEC
        > hls-1080p mp4 ...

    형태(결합 — 치지직 등 V+A 한 행):
        FORMATS
        ID   EXT   RES   FPS   TBR   PROTO   VCODEC   ACODEC
        > hls-1080p mp4 ...

    [핵심 계약]
    - 반환되는 모든 문자열은 **길이가 같다**. 모노스페이스에서 이것이
      열 정렬의 전제이며, 한 행이라도 폭이 흔들리면 표 전체가 깨진다.
    - `│`(U+2502)를 쓰지 않는다. 구분은 공백 슬롯으로 비워 두고 선은
      `TuiGridOverlay`가 QPainter로 덧그린다(BUG-7 재발 방지).
    - Qt를 import하지 않는다. 순수 파이썬만 쓴다.
    - 열폭은 행 최장 기준 동적 — 상수는 하한이다. `…` 절단은 폭이
      행보다 좁을 때만 일어나므로, 같은 데이터 안에서는 짤림이 없다.

    [인자]
    - `v_rows` / `a_rows`: `normalize_*_formats()` 산출 `FormatRow` 리스트
    - `focus`: `"video"` / `"audio"` — 어느 컬럼이 포커스인지
    - `sel_v` / `sel_a`: 각 컬럼의 선택 인덱스 (`>` 마커 위치)
    - `combined`: `None`이면 행 데이터로 자동 판정 (`picker_is_combined`)
    - `audio_only`: 오디오 단일열 (A-2). 결합형이면 무시된다 (A-3에서 분리).
    """
    if combined is None:
        combined = picker_is_combined(v_rows, a_rows)
    if combined:
        return _combined_picker_lines(v_rows, sel_v)
    if audio_only:
        return _audio_picker_lines(a_rows, sel_a)
    return _dual_picker_lines(v_rows, a_rows, focus, sel_v, sel_a)


def _audio_picker_lines(a_rows, sel_a: int = 0) -> list:
    """오디오 전용 단일표 — A-2. VIDEO 섹션 없이 AUDIO열만."""
    lines, _spans = _audio_table(a_rows, sel_a)
    return lines


def _combined_picker_lines(v_rows, sel_v: int = 0) -> list:
    """결합형 단일표 — `yt-dlp -F` 열 순서."""
    lines, _spans = _combined_table(v_rows, sel_v)
    return lines


def _dual_v_spec(v_row) -> str:
    """듀얼 표 비디오 스펙 문자열: res_fps + vcodec."""
    if v_row is None:
        return ""
    res = _row_attr(v_row, "res", "")
    fps = _row_attr(v_row, "fps", "")
    fps_str = str(fps).strip()
    res_fps = f"{res}{fps_str}" if fps_str not in ("-", "", "0") else res
    vcodec = _row_attr(v_row, "codec", "")
    return " ".join(p for p in (res_fps, vcodec) if p and p != "-")


def _dual_a_spec(a_row) -> str:
    """듀얼 표 오디오 스펙 문자열: abr + acodec."""
    if a_row is None or _is_fallback_row(a_row):
        return ""
    abr = _row_attr(a_row, "bitrate", "")
    acodec = _row_attr(a_row, "codec", "")
    return " ".join(p for p in (abr, acodec) if p and p != "-")


def _format_summary_spec(v_row, a_row=None, is_combined: bool = False) -> str:
    """포맷 선택기 상단 요약 바의 스펙 문자열 (proposal 규약)."""
    if is_combined:
        if v_row is None:
            return ""
        res = _row_attr(v_row, "res", "")
        fps = _row_attr(v_row, "fps", "")
        fps_str = str(fps).strip()
        res_fps = f"{res}{fps_str}" if fps_str not in ("-", "", "0") else res
        tbr = _row_attr(v_row, "bitrate", "")
        vcodec = _row_attr(v_row, "codec", "")
        acodec = _row_attr(v_row, "acodec", "")
        codec_str = ""
        has_vc = vcodec and vcodec not in ("-", "none")
        has_ac = acodec and acodec not in ("-", "none", "unknown", "?")
        if has_vc and has_ac:
            codec_str = f"{vcodec} + {acodec}"
        elif has_vc:
            codec_str = vcodec
        elif has_ac:
            codec_str = acodec
        parts = [p for p in (res_fps, tbr, codec_str) if p and p != "-"]
        return " ".join(parts)

    v_spec = _dual_v_spec(v_row)
    a_spec = _dual_a_spec(a_row)

    if v_spec and a_spec:
        return f"{v_spec} + {a_spec}"
    return v_spec or a_spec


def _format_summary_max_width(rows_v, rows_a=None, is_combined: bool = False) -> int:
    """스펙 요약 바(f"{badge}{spec_summary}")의 동적 최대 너비 계산.

    메타데이터 행(card_field_widths)과 동일하게, 목록 전체에서 나올 수 있는
    가장 긴 ID·코덱·비트레이트 조합을 미리 계산하여 `· Enter: confirm`의
    시작 컬럼 위치를 고정한다 (선택 행 이동 시 Jittering 방지).
    """
    if is_combined or rows_a is None:
        if not rows_v:
            return 0
        widths = []
        for v in rows_v:
            fid = _display_id(_row_attr(v, "id"))
            badge = f"[{fid}] "
            spec = _format_summary_spec(v, is_combined=True)
            widths.append(len(badge) + len(spec))
        return max(widths, default=0)

    # 듀얼 표: 최장 vid, aid로 badge 너비 계산
    max_vid = max((len(_display_id(_row_attr(v, "id"))) for v in rows_v or []), default=1)
    max_aid = max((len(_display_id(_row_attr(a, "id"))) for a in rows_a or []), default=1)
    max_badge_len = max_vid + 1 + max_aid + 3  # len(f"[{vid}+{aid}] ")

    max_v_spec = max((len(_dual_v_spec(v)) for v in rows_v or []), default=0)
    max_a_spec = max((len(_dual_a_spec(a)) for a in rows_a or []), default=0)

    if max_v_spec and max_a_spec:
        max_spec_len = max_v_spec + 3 + max_a_spec  # " + " 3자
    else:
        max_spec_len = max_v_spec or max_a_spec

    return max_badge_len + max_spec_len


def _combined_table(v_rows, sel_v: int = 0) -> tuple:
    """결합표 줄 + 줄별 spans — spans는 lines와 1:1, 비데이터줄은 None.

    entry-picker 통일 디자인:
    - 2칸 인덴트
    - 구분선 88자 이상
    - 상단 요약 바: `  [ID] 스펙요약 · Enter: confirm` (ID는 format_id 분홍, 본문 subtle)
    - 활성 헤더: `▸ FORMATS (COMBINED)` (accent 민트)
    - 컬럼 헤더: `  ID EXT RES ...` (dim)
    - 데이터 행: 커서 행 민트 (`pick_sel`), 일반 행 기본색 (`value`)
    - 하단 가이드: `  ↑↓ move · Enter: confirm · ESC: cancel` (subtle)
    """
    cw = picker_combined_widths(v_rows)
    cw_row = _row_width(cw)
    total_w = max(88, PICKER_MARKER_SLOTS + cw_row)

    lines: list = []
    spans: list = []

    def emit(text: str = "", seg=None) -> None:
        line = str(text).ljust(total_w)
        lines.append(line)
        if seg is not None:
            joined_len = sum(len(t) for t, _r in seg)
            if joined_len < total_w:
                seg = list(seg) + [(" " * (total_w - joined_len), "value")]
        spans.append(seg)

    rows_v = list(v_rows or [])
    sel_idx = max(0, min(int(sel_v), max(0, len(rows_v) - 1)))
    v_sel = rows_v[sel_idx] if rows_v else None

    # 0-1: 빈 줄 2개 (상단 로그 경계 격리 + 규칙·타이틀 간격 — PICK ENTRIES와 동일)
    emit()
    emit()
    # (구분선 글리프行 없음 — 0행 아래 QPainter 실선이 대신한다)
    # 2: 타이틀
    emit("  PICK FORMATS", [("  ", "value"), ("PICK FORMATS", "value")])
    # 3: 상단 요약 바
    fid = _display_id(_row_attr(v_sel, "id")) if v_sel else "-"
    badge = f"[{fid}] "
    spec_summary = _format_summary_spec(v_sel, is_combined=True)
    max_prefix_w = _format_summary_max_width(rows_v, is_combined=True)
    cur_prefix_len = len(badge) + len(spec_summary)
    pad = " " * max(0, max_prefix_w - cur_prefix_len)
    summary_text = f"{spec_summary}{pad} · Enter: confirm" if spec_summary else "Enter: confirm"
    emit(f"  {badge}{summary_text}",
         [("  ", "value"), (badge, "format_id"), (summary_text, "subtle")])
    # 4: 섹션 헤더
    sec_title = "▸ FORMATS (COMBINED)"
    emit(sec_title, [(sec_title, "pick_sel")])
    # 5: 컬럼 헤더
    col_header = "  " + _row_cells(PICKER_COMBINED_HEADERS, cw)
    emit(col_header, [(col_header, "dim")])

    # 6 ~ 6+n-1: 데이터 행
    for i, v in enumerate(rows_v):
        mv = "> " if i == sel_idx else "  "
        role = "pick_sel" if i == sel_idx else "value"
        row_text = mv + _row_cells(_combined_cells(v), cw)
        emit(row_text, [(row_text, role)])

    # 6+n: 가이드
    guide = "  ↑↓ move · Enter: confirm · ESC: cancel"
    emit(guide, [(guide, "subtle")])
    # 6+n+1, 6+n+2:末尾 빈 줄 2개 (목록 끝 공기 + 세로줄 연결)
    emit()
    emit()

    return lines, spans


def _dual_picker_lines(v_rows, a_rows, focus: str = "video",
                       sel_v: int = 0, sel_a: int = 0) -> list:
    lines, _spans = _dual_table(v_rows, a_rows, focus, sel_v, sel_a)
    return lines


def _dual_table(v_rows, a_rows, focus: str = "video",
                sel_v: int = 0, sel_a: int = 0) -> tuple:
    """분할표 줄 + 줄별 spans — spans는 lines와 1:1, 비데이터줄은 None.

    entry-picker 통일 디자인:
    - 2칸 인덴트
    - 구분선 88자 이상
    - 상단 요약 바: `  [vid+aid] 스펙요약 · Enter: confirm` (ID는 format_id 분홍, 본문 subtle)
    - 활성 열 인디케이터: 포커스 열에 `▸ `, 반대쪽에 `  ` (포커스 헤더 accent 민트, 반대쪽 dim)
    - 컬럼 헤더: `  ID RES FPS ...` (dim)
    - 데이터 행: 선택된 비디오/오디오 셀 모두 민트 (`pick_sel`), 커서 열만 `> ` (Case 2-1)
    - 하단 가이드: `  ↑↓ move · ←/→ side · Enter: confirm · ESC: cancel` (subtle)
    """
    is_video_focus = str(focus) != "audio"

    video_w, audio_w = picker_dual_widths(v_rows, a_rows)
    vb, ab = _row_width(video_w), _row_width(audio_w)
    gap = " " * PICKER_COLUMN_GAP

    video_section_w = PICKER_MARKER_SLOTS + vb
    audio_section_w = PICKER_MARKER_SLOTS + ab
    total_w = max(88, video_section_w + PICKER_COLUMN_GAP + audio_section_w)

    lines: list = []
    spans: list = []

    def emit(text: str = "", seg=None) -> None:
        line = str(text).ljust(total_w)
        lines.append(line)
        if seg is not None:
            joined_len = sum(len(t) for t, _r in seg)
            if joined_len < total_w:
                seg = list(seg) + [(" " * (total_w - joined_len), "value")]
        spans.append(seg)

    rows_v = list(v_rows or [])
    rows_a = list(a_rows or [])
    n = max(len(rows_v), len(rows_a), 1)

    sel_v_idx = max(0, min(int(sel_v), max(0, len(rows_v) - 1)))
    sel_a_idx = max(0, min(int(sel_a), max(0, len(rows_a) - 1)))
    v_sel = rows_v[sel_v_idx] if rows_v else None
    a_sel = rows_a[sel_a_idx] if rows_a else None

    # 0-1: 빈 줄 2개 (상단 로그 경계 격리 + 규칙·타이틀 간격 — PICK ENTRIES와 동일)
    emit()
    emit()
    # (구분선 글리프行 없음 — 0행 아래 QPainter 실선이 대신한다)
    # 2: 타이틀
    emit("  PICK FORMATS", [("  ", "value"), ("PICK FORMATS", "value")])
    # 3: 상단 요약 바
    vid = _display_id(_row_attr(v_sel, "id")) if v_sel else "-"
    aid = _display_id(_row_attr(a_sel, "id")) if a_sel else "-"
    badge = f"[{vid}+{aid}] "
    spec_summary = _format_summary_spec(v_sel, a_sel, is_combined=False)
    max_prefix_w = _format_summary_max_width(rows_v, rows_a, is_combined=False)
    cur_prefix_len = len(badge) + len(spec_summary)
    pad = " " * max(0, max_prefix_w - cur_prefix_len)
    summary_text = f"{spec_summary}{pad} · Enter: confirm" if spec_summary else "Enter: confirm"
    emit(f"  {badge}{summary_text}",
         [("  ", "value"), (badge, "format_id"), (summary_text, "subtle")])

    # 4: 섹션 헤더 (활성 열 인디케이터 ▸)
    v_prefix = "▸ " if is_video_focus else "  "
    a_prefix = "▸ " if not is_video_focus else "  "
    v_head_padded = _fit(v_prefix + "VIDEO FORMATS", video_section_w)
    a_head_padded = _fit(a_prefix + "AUDIO FORMATS", audio_section_w)
    v_head_role = "pick_sel" if is_video_focus else "dim"
    a_head_role = "pick_sel" if not is_video_focus else "dim"
    head_line = v_head_padded + gap + a_head_padded
    emit(head_line, [(v_head_padded, v_head_role), (gap, "value"), (a_head_padded, a_head_role)])

    # 5: 컬럼 헤더 (dim)
    left_cols = "  " + _row_cells(("ID", "RES", "FPS", "BITRATE", "CODEC"), video_w)
    right_cols = "  " + _row_cells(("ID", "BITRATE", "CODEC", "ASR"), audio_w)
    col_line = left_cols + gap + right_cols
    emit(col_line, [(left_cols, "dim"), (gap, "value"), (right_cols, "dim")])

    # 6 ~ 6+n-1: 데이터 행
    for i in range(n):
        v = rows_v[i] if i < len(rows_v) else None
        a = rows_a[i] if i < len(rows_a) else None

        mv = "> " if (is_video_focus and i == sel_v_idx) else "  "
        ma = "> " if ((not is_video_focus) and i == sel_a_idx) else "  "

        left = (mv + _row_cells(_cells(v, video=True), video_w)) if v is not None else (" " * video_section_w)
        right = (ma + _row_cells(_cells(a, video=False), audio_w)) if a is not None else (" " * audio_section_w)

        rv = "pick_sel" if (v is not None and i == sel_v_idx) else "value"
        ra = "pick_sel" if (a is not None and i == sel_a_idx) else "value"
        emit(left + gap + right, [(left, rv), (gap, "value"), (right, ra)])

    # 6+n: 가이드
    guide = "  ↑↓ move · ←/→ side · Enter: confirm · ESC: cancel"
    emit(guide, [(guide, "subtle")])
    # 6+n+1, 6+n+2:末尾 빈 줄 2개 (목록 끝 공기 + 세로줄 연결)
    emit()
    emit()

    return lines, spans


def _audio_table(a_rows, sel_a: int = 0) -> tuple:
    """오디오 전용 단일표 줄 + 줄별 spans — A-2 (VIDEO 섹션 없음).

    `_dual_table`의 AUDIO 절반과 같은 조판 계약 (동일 길이·`│` 금지·
    spans 1:1). 단일열이라 포커스 마커·pick 색은 오디오 선택행에만.
    요약 바는 `[aid] aspec · Enter: confirm`, 가이드는 좌우 이동 없음.
    """
    _vw, audio_w = picker_dual_widths([], a_rows)
    ab = _row_width(audio_w)

    audio_section_w = PICKER_MARKER_SLOTS + ab
    total_w = max(88, audio_section_w)

    lines: list = []
    spans: list = []

    def emit(text: str = "", seg=None) -> None:
        line = str(text).ljust(total_w)
        lines.append(line)
        if seg is not None:
            joined_len = sum(len(t) for t, _r in seg)
            if joined_len < total_w:
                seg = list(seg) + [(" " * (total_w - joined_len), "value")]
        spans.append(seg)

    rows_a = list(a_rows or [])
    sel_idx = max(0, min(int(sel_a), max(0, len(rows_a) - 1)))
    a_sel = rows_a[sel_idx] if rows_a else None

    # 0-1: 빈 줄 2개 (상단 로그 경계 격리 + 규칙·타이틀 간격 — PICK ENTRIES와 동일)
    emit()
    emit()
    # (구분선 글리프行 없음 — 0행 아래 QPainter 실선이 대신한다)
    # 2: 타이틀
    emit("  PICK FORMATS", [("  ", "value"), ("PICK FORMATS", "value")])
    # 3: 상단 요약 바
    aid = _display_id(_row_attr(a_sel, "id")) if a_sel else "-"
    badge = f"[{aid}] "
    spec_summary = _dual_a_spec(a_sel)
    max_spec = max([len(_dual_a_spec(a)) for a in rows_a] or [0])
    pad = " " * max(0, max_spec - len(spec_summary))
    summary_text = f"{spec_summary}{pad} · Enter: confirm" if spec_summary else "Enter: confirm"
    emit(f"  {badge}{summary_text}",
         [("  ", "value"), (badge, "format_id"), (summary_text, "subtle")])
    # 4: 섹션 헤더 (단일열이라 항상 활성)
    a_head_padded = _fit("▸ AUDIO FORMATS", audio_section_w)
    emit(a_head_padded, [(a_head_padded, "pick_sel")])

    # 5: 컬럼 헤더 (dim)
    cols = "  " + _row_cells(("ID", "BITRATE", "CODEC", "ASR"), audio_w)
    emit(cols, [(cols, "dim")])

    # 6 ~ 6+n-1: 데이터 행
    for i, a in enumerate(rows_a):
        m = "> " if i == sel_idx else "  "
        line = m + _row_cells(_cells(a, video=False), audio_w)
        role = "pick_sel" if i == sel_idx else "value"
        emit(line, [(line, role)])

    # 6+n: 가이드 (좌우 이동 없음 — 단일열)
    guide = "  ↑↓ move · Enter: confirm · ESC: cancel"
    emit(guide, [(guide, "subtle")])
    # 6+n+1, 6+n+2:末尾 빈 줄 2개 (목록 끝 공기 + 세로줄 연결)
    emit()
    emit()

    return lines, spans


def format_picker_block(v_rows, a_rows, focus="video", sel_v=0, sel_a=0,
                        combined: bool | None = None):
    """표 + 줄별 행 번호 — 클릭 매핑용.

    returns: (lines, row_ids). row_ids는 lines와 1:1, 데이터 행은 루프 인덱스,
    그 외(구분선·제목·헤더·여백·가이드)는 None.
    """
    lines, row_ids, _spans = format_picker_table(
        v_rows, a_rows, focus=focus, sel_v=sel_v, sel_a=sel_a,
        combined=combined)
    return lines, row_ids


def _entry_mss(secs) -> str:
    """초 → "M:SS" (시간 있으면 "H:MM:SS"). 없으면 "--:--"."""
    if not isinstance(secs, (int, float)):
        return "--:--"
    s = int(secs)
    m, sec = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def format_entry_table(entries, checked=None, focus: int = 0):
    """ENTRY 선택 목록 줄 + 줄별 spans — 콘솔 렌더용 단일 출처.

    entries: [{title, kind("video"|"shorts"|"Playlist"), duration, url,
    count(플리 동영상 수, 없으면 생략)}].
    checked: 선택된 인덱스 집합 (None이면 전체선택). focus: 커서 행.
    returns: (lines, row_ids, line_spans). 데이터줄 row_id=인덱스,
    전체선택줄 row_id="all", 그 외 None. line_spans는 lines와 1:1.
    """
    rows = list(entries or [])
    n = len(rows)
    sel = set(range(n)) if checked is None else set(checked)
    # focus -1 = all행 (키보드 상하로 도달). 데이터행은 0~n-1.
    try:
        focus = int(-1 if focus is None else focus)
    except Exception:  # noqa: BLE001 — 파손 시 선두
        focus = 0
    focus = max(-1 if n else 0, min(focus, max(n - 1, 0)))
    kind_w = max([len(str(e.get("kind") or "video")) for e in rows] + [5])
    # [동적 폭] duration·개수는 표 내용 최대폭 — 고정 8칸 낭비 제거.
    dur_strs = [_entry_mss(e.get("duration")) for e in rows]
    dur_w = max([len(d) for d in dur_strs] + [5])
    cnt_strs = []
    for e in rows:
        c = e.get("count")
        cnt_strs.append(str(c) if isinstance(c, int) and c > 0 else "")
    cnt_w = max([len(c) for c in cnt_strs] + [0])

    lines: list = []
    spans: list = []
    row_ids: list = []

    def emit(text="", seg=None, rid=None):
        lines.append(str(text))
        spans.append(seg)
        row_ids.append(rid)

    emit()
    # (구분선 글리프行 없음 — 0행 아래 QPainter 실선이 대신한다)
    # 빈 줄 (규칙·타이틀 간격)
    emit()
    emit("  PICK ENTRIES")
    # [모노스페이스] 체크는 ASCII "x" — "✓"(U+2713)는 Cascadia Mono에 없어
    # 폴백 폰트로 그려지며 폭이 어긋나 해제 시 컬럼이 깨진다 (실측).
    all_mark = "•" if sel == set(range(n)) and n else " "
    # [상단 뱃지 통일] 포맷 선택기 ID([398+251])와 통일감을 위해 전체선택 체크박스는 분홍(format_id).
    # 부분/미선택 시 format_id_dim으로 톤다운. 본문은 subtle(#565F89).
    all_box_role = "format_id" if all_mark == "•" else "format_id_dim"
    all_marker = "> " if focus == -1 else "  "
    all_marker_role = "pick_sel" if focus == -1 else "value"
    all_line = f"{all_marker}[{all_mark}] all ({n}) · space: toggle all · Enter: confirm"
    all_rest = all_line[6:]
    emit(all_line, [(all_marker, all_marker_role),
                    (f"[{all_mark}] ", all_box_role), (all_rest, "subtle")])
    # ↑ 가이드줄 row_id="all" — 클릭 매핑용 (아래 row_ids에서 지정).
    for i, e in enumerate(rows):
        mark = "•" if i in sel else " "
        kind = str(e.get("kind") or "video")
        # [UNCHECKED DIM] 미선택행은 동일 hue 톤다운 — 일괄 회색 덮기가
        # 아니라 `_dim` 접미사로 렌더가 base색을 낮춘다. dim/subtle은
        # 이미 낮으므로 그대로. 포커스 마커는 선택과 무관하게 유지.
        on = i in sel
        # [종료 live 틴트] streamed로 승격 안 된 목록행(live 표식)은 틸로 —
        # 비활성 dim과 합성된다 (`kind_streamed_dim` 자동). unreachable 등
        # 다른 비활성은 기존 dim 그대로.
        try:
            _live_row = str((e or {}).get("live_state") or "") == "live"
        except Exception:  # noqa: BLE001 — 판정 실패 시 기존 매핑
            _live_row = False
        # [T-19] 진행중 live는 민트(on-air) — 텍스트도 [LIVE].
        # 종료(END·STREAMED) 틸과 구분된다. 비활성은 dim 자동 합성.
        if _live_row:
            base_kind = "kind_live"
        else:
            base_kind = {"Playlist": "kind_playlist", "shorts": "kind_shorts",
                         "STREAMED": "kind_streamed", "LIVE": "kind_live",
                         "END": "kind_streamed", "PRIVATE": "subtle",
                         "N/A": "subtle",
                         "clip": "kind_shorts"}.get(kind, "accent")
        mark_role = "check" if on else "check_dim"
        num_role = "value" if on else "value_dim"
        kind_role = base_kind if on else base_kind + "_dim"
        dur_role = "dim"
        title_role = "value" if on else "value_dim"
        marker = "> " if i == focus else "  "
        marker_role = "pick_sel" if i == focus else "value"
        # [폭 맞춤] 괄호 닫고 빈칸 — `[video   ]`처럼 괄호 안 패딩 금지.
        kind_cell = f"[{kind}]" + " " * (kind_w - len(kind))
        dur_cell = f"{dur_strs[i]:>{dur_w}}"
        head = f"{marker}[{mark}] {i + 1:02d} {kind_cell} {dur_cell}  "
        seg = [(marker, marker_role), (f"[{mark}] ", mark_role),
               (f"{i + 1:02d} ", num_role), (f"{kind_cell} ", kind_role),
               (f"{dur_cell}  ", dur_role)]
        # [게이트 뱃지] MEMBERSHIP·ADULT — 활성 유지. 색 신설 없음(info).
        try:
            _badges = [str(b or "").strip().upper()
                       for b in (e.get("badges") or [])
                       if str(b or "").strip()]
        except Exception:  # noqa: BLE001 — 판독 실패 시 뱃지 없음
            _badges = []
        for _b in _badges[:2]:
            _cell = f"[{_b}] "
            head += _cell
            seg.append((_cell, "info" if on else "info_dim"))
        if cnt_w:
            cnt_cell = f"{cnt_strs[i]:>{cnt_w}}"
            head += f"{cnt_cell}  "
            seg.append((f"{cnt_cell}  ", "dim"))
        title = str(e.get("title") or "(untitled)")
        line = head + title
        seg.append((title, title_role))
        emit(line, seg, i)
    emit("  ↑↓ move · →select ←deselect · Enter: confirm · ESC: forget",
         [("  ↑↓ move · →select ←deselect · Enter: confirm · ESC: forget", "subtle")])
    # 末尾 빈 줄 2개 (목록 끝 공기 + 세로줄 연결)
    emit()
    emit()
    # 가이드줄 row_id 보정: emit 순서상 4번째 줄이 all 토글줄이다.
    row_ids[3] = "all"
    if len(row_ids) != len(lines) or len(spans) != len(lines):
        return lines, None, None
    return lines, row_ids, spans


def format_picker_table(v_rows, a_rows, focus="video", sel_v=0, sel_a=0,
                        combined: bool | None = None,
                        audio_only: bool = False):
    """표 + 행 번호 + 줄별 spans — 콘솔 렌더용 단일 출처.

    returns: (lines, row_ids, line_spans). line_spans는 lines와 1:1,
    데이터줄은 [(텍스트, 역할)] 구간, 그 외는 None.
    """
    if combined is None:
        combined = picker_is_combined(v_rows, a_rows)
    if combined:
        lines, line_spans = _combined_table(v_rows, sel_v)
    elif audio_only:
        lines, line_spans = _audio_table(a_rows, sel_a)
    else:
        lines, line_spans = _dual_table(v_rows, a_rows, focus, sel_v, sel_a)
    n_v = len(list(v_rows or []))
    n_a = len(list(a_rows or []))
    # 결합표는 단일열이라 행 수가 비디오 목록 그대로다.
    # 오디오 전용표도 단일열이라 오디오 목록 그대로다.
    if combined:
        n = n_v
    elif audio_only:
        n = max(n_a, 1)
    else:
        n = max(n_v, n_a, 1)
    # 블록 구조 (밀집형) — 구분선 글리프行 없음 (0행 아래 QPainter 실선):
    # 0-1: blank, 2: title, 3: summary, 4: section_head, 5: col_head
    # 6 ~ 6+n-1: data rows (n개)
    # 6+n: guide, 6+n+1, 6+n+2: trailing blank
    head = 6
    row_ids = [None] * head + list(range(n)) + [None, None, None]
    if len(row_ids) != len(lines) or len(line_spans) != len(lines):
        return lines, None, None
    return lines, row_ids, line_spans


def _cells(row, video: bool) -> tuple:
    """`FormatRow` 한 행에서 해당 컬럼의 셀을 뽑는다.

    `FormatRow` 는 ui 컴포넌트에 있으므로 core가 그 타입을 import하지 않고
    **애트리뷰트 접근**으로 읽는다. 덕분에 순수 dict/객체도 그대로 쓸 수 있다.
    """
    if row is None:
        # [빈 여백] 짧은 쪽 패딩 행은 `-`가 아니라 공백. 대시 나열은
        # "데이터 누락/에러"로 오독되는 시각적 노이즈가 된다.
        return ("",) * (5 if video else 4)

    def g(name: str, default: str = "-") -> str:
        val = getattr(row, name, default)
        return default if val in (None, "") else str(val)

    # [C] ID는 `_display_id` 단일 출처 — `picker_*_widths`가 이 함수로 폭을
    # 재므로, 여기서 다르게 쓰면 오디오 열이 3자 어긋난다(실측 결함).
    if video:
        return (_display_id(row), g("res"), g("fps"), g("bitrate"), g("codec"))
    return (_display_id(row), g("bitrate"), g("codec"), g("asr"))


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
