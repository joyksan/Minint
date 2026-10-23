"""analysis_card — 분석 카드 조판 (순수 문자열, I/O·Qt 없음).

[왜 분리했나] `media_tables.py`가 1000줄을 넘겨 피커 표와 카드 조판이 한
파일에 섞였다. 여기 있는 것은 행 dict → 표시 문자열 변환뿐이다.
피커 표(`format_picker_*`)와 엔트리 표(`format_entry_table`)는 media_tables에
남는다 — 공유 프리미티브(_pad_to·_display_width·비트레이트 포맷)도 그쪽 소유다.
"""
from minint.core.media_tables import (
    _display_width,
    _fmt_audio_bitrate,
    _fmt_stream_bitrate,
    _pad_to,
    audio_lang_tag,
    base_format_id,
    short_display_id,
)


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

def card_field_widths(video_rows: list, audio_rows: list) -> dict:
    """분석별 카드 열폭 — 목록 전체의 필드별 최대 표시폭 (하한 포함).

    [실측 수정 3b] 상수폭(res7·codec4·…)은 `HE-AAC v1`(8자)·`139-drc`(7자)
    같은 실측치를 못 담아 카드가 요동쳤다. 폭을 분석마다 목록에서
    계산하면 같은 분석 내 선택 변경은 열을 흔들지 않는다. 새 분석이면
    폭을 다시 계산한다 (새 데이터 1회 이동, 허용).
    """
    widths = dict(_CARD_WIDTH_FLOORS)
    res_w, vc_w, vb_w, ac_w, ab_w, asr_w = (7, 4, 5, 4, 5, 8)
    for item in video_rows or []:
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
    for item in audio_rows or []:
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
        [_display_width(short_display_id(i.get("format_id") or i.get("id") or "")) for i in video_rows or []] or [0]
    )
    max_a = max(
        [_display_width(short_display_id(i.get("format_id") or i.get("id") or "")) for i in audio_rows or []] or [0]
    )
    widths["ids"] = max_v + (1 if max_v and max_a else 0) + max_a + 2
    return widths

def split_display_lists(video_rows: list, audio_rows: list, audio_only: bool = False):
    """표시용 목록 — 일반 모드에서 합성 파생 오디오는 뺀다.

    치지직 합성 진입은 V+A가 한 파일이라 일반 모드 표시는 결합표가 진실이자
    폭 예산이다. 파생 오디오는 오디오 모드에서만 목록화한다. 분석 데이터
    자체는 손대지 않는다 — 설정 토글 후에도 오디오 목록이 살아 있어야 하므로
    게이트는 표시 시점에만 둔다. 폭 산정은 전체 목록 기준(3b 규칙) 유지.
    """
    if audio_only:
        return video_rows, audio_rows
    return video_rows, [a for a in (audio_rows or []) if not (a or {}).get("muxed_src")]

def playlist_second_line(data: dict) -> str:
    """재생목록 2행 — core 이관 (Seam G-2, pure)."""
    """재생목록 2행 — "▪ 총재생시간 · 구성" (구성 항상 표시).

    1행은 제목만, 개수·시간은 2행이 전담한다. duration이 일부 빠지면 ≈.
    전부 없으면 시간 생략. 개수마저 없으면 "" (2행 생략).
    """
    tracks = int(data.get("tracks") or 0)
    lists = int(data.get("lists") or 0)
    parts = []
    if tracks:
        parts.append(f"{tracks} videos")
    if lists:
        parts.append(f"{lists} playlists")
    if not parts:
        # 레거시 payload 호환 — count/count_unit 폴백 (BUG-28).
        count = int(data.get("count") or 0)
        unit = str(data.get("count_unit") or "videos")
        if count:
            parts.append(f"{count} {unit}")
    if not parts:
        return ""
    comp = " · ".join(parts)
    total = data.get("total_duration")
    dur = format_total_duration(total)
    if dur:
        known = int(data.get("durations_known") or 0)
        total_units = int(data.get("durations_total") or (tracks + lists))
        if known < total_units:
            dur = f"≈{dur}"
        return f"▪ {dur} · {comp}"
    return f"▪ {comp}"

def format_analysis_card_spans(
    video_rows: list,
    audio_rows: list,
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
    `▪ AUDIO ONLY  KIND · ACODEC abr asr (aid)`를 낸다 — `▪`·`AUDIO ONLY`는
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
    top_v = video_rows[0] if video_rows else None
    top_a = audio_rows[0] if audio_rows else None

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
        # [A-1] 해상도 슬롯 대신 `AUDIO ONLY` — KIND는 유지 (종류 구분자).
        # 비디오 목록이 있어도 보여주지 않는다 (받는 게 오디오뿐이므로).
        spans.append(("▪ ", "kind_audioonly"))
        spans.append(("AUDIO ONLY  ", "kind_audioonly"))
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
    video_rows: list,
    audio_rows: list,
    media_kind: str = "",
    availability: str = "",
    audio_only: bool = False,
) -> str:
    """E4 카드 str 래퍼 — spans 합과 동일 보장."""
    return "".join(
        text
        for text, _role in format_analysis_card_spans(
            video_rows, audio_rows, media_kind=media_kind, availability=availability,
            audio_only=audio_only,
        )
    )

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
