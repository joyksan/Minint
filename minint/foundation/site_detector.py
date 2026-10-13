### site_detector.py - 다운로더 플랫폼/도메인 감별
"""URL 및 메타데이터 기반 플랫폼(추출기) 식별 순수 함수."""
import re
from collections.abc import Mapping

_DOMAIN_EXTRACTORS = [
    # (도메인 패턴, extractor 이름)
    ("chzzk.naver.com", "chzzk"),
    ("twitch.tv", "twitch"),
    ("sooplive.co.kr", "sooplive"),
    ("soop.co.kr", "sooplive"),
    ("afreecatv.com", "afreecatv"),
    ("youtube.com", "youtube"),      # music./nocookie. 포함
    ("youtu.be", "youtube"),
    ("instagram.com", "instagram"),
    ("tiktok.com", "tiktok"),
    ("facebook.com", "facebook"),
    ("fb.watch", "facebook"),
    ("twitter.com", "twitter"),
    ("x.com", "twitter"),
    ("bilibili.com", "bilibili"),
    ("b23.tv", "bilibili"),
    ("dailymotion.com", "dailymotion"),
    ("vimeo.com", "vimeo"),
    ("soundcloud.com", "soundcloud"),
    ("rumble.com", "rumble"),
    ("odysee.com", "odysee"),
    ("naver.com", "naver"),
    ("kakao.com", "kakao"),
    # 한국 커뮤니티 (yt-dlp 미지원 — 컬렉터로만 사용)
    ("fmkorea.com", "fmkorea"),
    ("theqoo.net", "theqoo"),
    ("clien.net", "clien"),
    ("dcinside.com", "dcinside"),
]


def _dl_platform(url, info=None):
    """플랫폼 추출기명을 반환한다.

    [v3.13.0 BUG-20] info(메타데이터)가 있으면 **extractor_key를 그대로 쓴다.**
    yt-dlp는 이미 URL에서 플랫폼을 판별했으므로 우리가 도메인 문자열을
    다시 파싱해 맞추는 것은 중복이자 오류 원인이 된다.

    [실측 — yt-dlp, 2026-09-28]
        youtube.com/watch?v=…          → extractor_key='Youtube'
        youtu.be/…                     → extractor_key='Youtube'
        music.youtube.com/watch?v=…    → extractor_key='Youtube'
        youtube-nocookie.com/embed/…   → extractor_key='Youtube'
        chzzk.naver.com/live/…         → [chzzk:live] extractor
        twitch.tv/videos/…             → [twitch:vod] extractor

    4종 YouTube URL이 모두 하나의 extractor로 수렴하므로, 도메인 테이블은
    이 단계를 대체할 뿐 정확한 정보를 더하지 못한다.

    info가 없을 때(추출 전 로그)만 도메인 테이블로 추정한다 — 이때는
    판정 근거가 URL밖에 없으므로 근거 없는 지어내기를 하지 않고
    "EXT"로 둔다(미확인 외부 — youtube 단정은 거짓말, U-1).
    """
    if not url:
        return "EXT"
    if info and isinstance(info, dict):
        key = str(info.get("extractor_key") or info.get("ie_key") or "").strip()
        if key:
            return key
    u = str(url).lower()
    for pattern, extractor in _DOMAIN_EXTRACTORS:
        if pattern in u:
            return extractor
    return "EXT"  # 폴백: 미확인 외부 (M1 generic 흡수 예정)


def resolve_site(url, extractor_key=None) -> str:
    """사이트 키 판정 (M1) — 라우팅 단일 출처. kind 판정이 아니다.

    extractor_key(추출기 플래그) 우선, 없으면 URL 도메인. 미등록 → "generic".
    핸들러 객체 조회는 `sites/registry.resolve` (M5 증명용 등록점).
    """
    key = str(extractor_key or "").strip().lower()
    if key.startswith("chzzk"):
        return "chzzk"
    if key.startswith("youtube"):
        return "youtube"
    u = str(url or "").lower()
    if "chzzk.naver.com" in u:
        return "chzzk"
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    return "generic"


def platform_of_ctx(ctx) -> str:
    """DownloadContext에서 플랫폼 추출기명을 얻는다 (extractor_key 우선).

    [v3.13.0 BUG-20] 파이프라인 로그(runner)의 scope를 매번
    _dl_platform(url)만으로 붙이면 URL 도메인 테이블에 의존하게 된다.
    ctx에는 이미 분류된 ClassifiedTarget(current_item)이 있고, 그 metadata
    에 yt-dlp가 준 extractor_key가 들어 있다. 그 값을 쓰면 URL 재파싱이
    사라진다.

    현재 항목이 아직 없을 때(분류 전)만 URL로 폴백한다.
    """
    item = getattr(ctx, "current_item", None)
    if item is not None:
        md = getattr(item, "metadata", None) or {}
        url = getattr(item, "url", None) or getattr(ctx, "current_url", "") or ""
        return _dl_platform(url, md)
    return _dl_platform(getattr(ctx, "current_url", "") or "")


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


def _short_platform(p):
    """플랫폼 문자열을 TUI 컬럼 폭에 맞게 축약 (로컬 정본)."""
    if not p or p == "-":
        return "-"
    try:
        return platform_short(p)
    except Exception:  # noqa: BLE001 — 판정 실패 시 절단 폴백
        return str(p)[:8]


# ── 라이브 상태 정규화 (W-18: classifier SSOT를 foundation으로) ──
_LIVE_ACTIVE = frozenset({"is_live", "live", "progress", "open"})
_LIVE_OVER = frozenset({
    "was_live", "post_live", "not_live", "ended", "archived",
    "close", "closed", "stopped", "finished",
})
_LIVE_UPCOMING = frozenset({
    "is_upcoming", "upcoming", "scheduled", "wait",
})


def resolve_live_state(info) -> str:
    """추출기 플래그로부터 라이브 상태를 판정한다 (SSOT 본체).

    반환: "live" | "over" | "upcoming" | "unknown"

    [어휘] yt-dlp 표준(is_live/was_live/not_live…) + 커스텀 치지직 API
    (PROGRESS/CLOSE/UNKNOWN) 두 체계를 함께 정규화한다.
    [T-22] 포함관계 판정 — `live_status` 집합만 본다. `is_live` 불리언
    폴백은 없다: 단독 불리언은 진행/종료를 뭉뚱그려 없는 정보를 있는
    것처럼 만든다. 없으면 "unknown" — 호출자가 명시적으로 처리한다.
    """
    if not info:
        return "unknown"
    status = str(info.get("live_status") or "").strip().lower()
    if status in _LIVE_ACTIVE:
        return "live"
    if status in _LIVE_OVER:
        return "over"
    if status in _LIVE_UPCOMING:
        return "upcoming"
    return "unknown"


def was_ever_live(info) -> bool:
    """종료-live 증거 비트 — STREAMED 표기용 (T-23).

    `live_status == "was_live"` 또는 `was_live` 참. `post_live`·
    `not_live`는 제외한다 (처리중·일반 VOD와 섞이면 STREAMED 오표식).
    resolve("over")와 분리된 한 비트 — 합성은 표시층 몫이다.
    """
    if not isinstance(info, Mapping):
        return False
    try:
        if str(info.get("live_status") or "").strip().lower() == "was_live":
            return True
        return bool(info.get("was_live"))
    except Exception:  # noqa: BLE001 — 판정 실패 시 거짓(안전측)
        return False
