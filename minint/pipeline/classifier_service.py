"""minint/pipeline/classifier_service.py — 미디어 항목 사전 분류 및 규격 단일 출처 (SSOT).

[원칙]
- I/O 및 UI 설정(cfg) 오염 0건: 디스크나 전역 상태를 절대 건드리지 않는 순수 도메인 로직.
- 정직한 TriState 삼치 논리: 포맷 미확정(extract_flat) 상태를 함부로 True/False로 날조하지 않는다.
- None-Safety 보장: 하류 파이프라인이 None을 False로 오판해 스트림을 강등시키지 않도록 명시적 질의 메서드 제공.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any


class ContentKind(Enum):
    """콘텐츠 종류 — 플랫폼 및 스트림 성격의 명확한 분리."""
    VOD = auto()
    CLIP = auto()
    LIVE_YOUTUBE = auto()
    LIVE_CHZZK = auto()
    PLAYLIST = auto()
    UNKNOWN = auto()


@dataclass(frozen=True, slots=True)
class StreamCapability:
    """True / False / None(미확정) 삼치 논리를 엄격히 캡슐화한 스트림 역량 모델."""
    has_video: bool | None
    has_audio: bool | None
    requires_auth: bool = False


@dataclass(frozen=True, slots=True)
class CookiePolicyContext:
    """SRP 준수를 위한 인증/쿠키 요구사항 정책 명세 (I/O 없음)."""
    needs_cookie: bool
    reason: str = ""


@dataclass(slots=True)
class ClassifiedTarget:
    """파이프라인 전체가 공유하는 정규화된 항목 계약 객체."""
    url: str
    title: str
    kind: ContentKind
    capability: StreamCapability
    platform_tag: str
    downloadable: bool = True
    needs_pot: bool = False
    skip_reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class ItemClassifier:
    """UI cfg 및 부수 효과로부터 완벽히 격리된 순수 분류 엔진.

    [SSOT 원칙 — v3.13.0 BUG-8]
    미디어 종류 판정은 **추출기가 준 플래그가 유일한 진실**이다. URL 정규식은
    yt-dlp가 커버하지 못하는 영역(chzzk clip · chzzk live)에서만 쓴다.

    [왜 URL 패턴을 버렸는가 — 실측 근거]
    종료된 라이브도 URL에 /live/가 남으므로 URL 패턴으로 구분할 수 없다.
    실제 오판: "https://.../live/75cbf18..." (방송 종료)가 `analyzing live`
    로 분류됐다. 반면 플래그는 명확하다(실측 15링크 전수):
      진행 중  → is_live=true,  live_status="is_live"
      종료     → is_live=false, live_status="was_live"
      VOD      → is_live=false, live_status="not_live"
    채널 탭도 entries[0].url로 완전 구별된다(/watch, /shorts, /playlist).

    [폴백 없음] 플래그가 없으면 판별 불가로 남긴다. 없는 정보를 지어내지
    않는 것이 이 모듈의 원칙이다(None-Safety).
    """

    _POT_AVAIL_GATED = frozenset({
        "needs_auth", "premium_only", "private"
    })

    # 이모지/기호를 제외한 라이브 상태 어휘.
    # yt-dlp 표준(is_live/was_live/not_live…) + 커스텀 치지직 API
    # (PROGRESS/CLOSE/UNKNOWN) 두 체계를 함께 정규화한다 — 둘 다 추출기가
    # 준 값이므로 같은 SSOT 경로로 취급하는 것이 맞다.
    _LIVE_ACTIVE = frozenset({"is_live", "live", "progress", "open"})
    _LIVE_OVER = frozenset({
        "was_live", "post_live", "not_live", "ended", "archived",
        "close", "closed", "stopped", "finished",
    })
    _LIVE_UPCOMING = frozenset({
        "is_upcoming", "upcoming", "scheduled", "wait",
    })

    @classmethod
    def was_ever_live(cls, info: Mapping[str, Any] | None) -> bool:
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

    @classmethod
    def resolve_live_state(cls, info: Mapping[str, Any] | None) -> str:
        """추출기 플래그로부터 라이브 상태를 판정한다 (SSOT).

        반환: "live" | "over" | "upcoming" | "unknown"

        [T-22] 포함관계 판정 — `live_status` 5상태 집합만 본다.
        `is_live` 불리언 폴백을 제거했다: 단독 불리언은 진행/종료를
        뭉뚱그려 없는 정보를 있는 것처럼 만들었다 (예: live_status 없이
        `is_live=false` → over 단정). 없으면 "unknown" — 호출자가
        명시적으로 처리한다.
        """
        if not info:
            return "unknown"
        status = str(info.get("live_status") or "").strip().lower()
        if status in cls._LIVE_ACTIVE:
            return "live"
        if status in cls._LIVE_OVER:
            return "over"
        if status in cls._LIVE_UPCOMING:
            return "upcoming"
        return "unknown"

    @classmethod
    def classify_entry_kind(cls, entry: Mapping[str, Any] | None) -> str:
        """플랫 항목 종류 — "video" | "shorts" | "Playlist" (ENTRY 선택 목록용).

        YoutubeTab이면 Playlist, 나머지는 video. 개별 URL로 쇼츠를
        추측하지 않는다 — /shorts/ 경로에 장편 VOD가 있을 수 있다(BUG-18).
        쇼츠 표기는 탭 소속에서만 온다(`apply_tab_kind`).
        [T-24] 신규는 `normalize_container`를 쓸 것 — clip 포함 통합본.
        """
        if not entry:
            return "video"
        if str(entry.get("ie_key") or "") == "YoutubeTab":
            return "Playlist"
        return "video"

    @classmethod
    def normalize_container(cls, url: str | None,
                            info: Mapping[str, Any] | None = None) -> str:
        """용기 종류 단일 출처 — "video" | "shorts" 제외 | "Playlist" | "clip".

        - YoutubeTab이면 Playlist (flat 증거).
        - clip_id 있거나 clip 경로면 clip (chzzk 클립·YT 클립).
        - 나머지는 video. shorts는 탭 소속에서만 오므로 여기서 내지 않는다
          (BUG-18) — `apply_tab_kind`이 뒤에 붙는다.
        URL 추측 금지: Playlist는 ie_key 증거만, clip은 식별자·경로만 본다.
        """
        info = info if isinstance(info, Mapping) else {}
        if str(info.get("ie_key") or "") == "YoutubeTab":
            return "Playlist"
        if info.get("clip_id"):
            return "clip"
        low = str(url or "").lower()
        if "/clips/" in low or "/clip/" in low:
            return "clip"
        return "video"

    @classmethod
    def apply_tab_kind(cls, kind: str, tab_url: str | None) -> str:
        """탭 소속 종류 승격 — 쇼츠 탭 멤버는 video여도 shorts.

        개별 URL 추측이 아니다. 탭 목록 자체가 쇼츠 모음이라는 소속이
        근거다. 탭이 아니면 kind를 그대로 둔다.
        """
        if kind != "video":
            return kind
        from urllib.parse import urlparse

        try:
            path = urlparse(tab_url or "").path.rstrip("/")
        except Exception:  # noqa: BLE001 — 파싱 실패는 video 유지
            return kind
        return "shorts" if path.endswith("/shorts") else kind

    # txt·붙여넣기 줄 판별용 (입력 라우팅 전용 — 추출 분류 아님).
    # 추출기 플래그 분류(B-8 SSOT)와 층이 다르다: 여겐 네트워크 전에 줄을
    # 거르는 용도라 플래그가 없다. 한 곳에 모아 소비자는 enum만 읽는다.
    _PAGE_TAILS = frozenset({
        "playlists", "releases", "videos", "shorts",
        "featured", "streams", "podcasts",
    })

    @classmethod
    def classify_target_kind(cls, url: str) -> str:
        """원시 URL 줄 종류 — "video" | "Playlist" (txt 배치 ENTRY용).

        플리·채널 페이지는 통째(흩뿌리기 없음). 단일 영상(watch·youtu.be·
        shorts/xxx·chzzk video·live/xxx)은 video — youtube /live/xxx와
        chzzk /live/xxx는 단일 방송이라 video다.
        [v4.0.1] 영상+목록 공존(watch?v+list·youtu.be+list)은 원문 신호로
        해소한다 (정규화 normalize_target_url과 동일 규칙):
        LL/WL 차단·RD 믹스·index 회차 지정·pp 없는 맨몸은 video,
        pp 동반 카드 출처·list 단독은 Playlist다.
        """
        low = str(url or "").lower()
        # [표준 정규화] 추적값(pp/si 등)은 의도가 아니다 — 기능값만 본다.
        if "youtube.com" in low or "youtu.be" in low:
            try:
                from minint.core.url_normalizer import (
                    has_url_param,
                    is_radio_mix,
                    system_blocked_list,
                    youtube_playlist_id,
                    youtube_video_id,
                )

                _v = youtube_video_id(url)
                _lst = youtube_playlist_id(url)
                if _lst and system_blocked_list(url):
                    return "video"
                if _v:
                    if _lst:
                        if is_radio_mix(url) or has_url_param(url, "index"):
                            return "video"
                        if has_url_param(url, "pp"):
                            return "Playlist"
                        return "video"
                elif _lst:
                    return "Playlist"
                if _v:
                    return "video"
            except Exception:  # noqa: BLE001, S110 — 판별 실패 시 하위 분기
                pass
        if "playlist?list=" in low:
            return "Playlist"
        if ("youtube.com" in low or "youtu.be" in low) and re.search(r"[?&]list=[^&]", low):
            return "Playlist"
        path = low.split("?", 1)[0].rstrip("/")
        tail = path.rsplit("/", 1)[-1]
        if tail in cls._PAGE_TAILS:
            return "Playlist"
        if "/playlists/" in path or "/releases/" in path:
            return "Playlist"
        if "/channel/" in path or "/@" in path:
            return "Playlist"
        return "video"

    @classmethod
    def evaluate_cookie_policy(
        cls, info: Mapping[str, Any] | None = None
    ) -> CookiePolicyContext:
        """메타데이터 기반 인증 필요성 순수 판정."""
        if not info:
            return CookiePolicyContext(needs_cookie=False)
        age_limit = int(info.get("age_limit") or 0)
        availability = str(info.get("availability") or "").lower()

        if age_limit > 0:
            return CookiePolicyContext(needs_cookie=True, reason="age_limit")
        if availability in cls._POT_AVAIL_GATED:
            return CookiePolicyContext(needs_cookie=True, reason=availability)
        return CookiePolicyContext(needs_cookie=False)

    @classmethod
    def classify(
        cls, url: str, raw_info: Mapping[str, Any] | None = None
    ) -> ClassifiedTarget:
        """URL 및 메타데이터를 정밀 심사하여 ClassifiedTarget으로 변환."""
        info = dict(raw_info or {})
        u = url.lower().strip()

        # 1. 플랫폼 감별 — extractor_key(추출기 플래그) 우선
        #
        # [v3.13.0 BUG-22] 이전엔 도메인 문자열로 플랫폼을 판별했다.
        #   is_chzzk = "chzzk.naver.com" in u
        #   is_yt    = any(p in u for p in ("youtube.com", "youtu.be"))
        # 그 결과가 잘못되는 경우가 실측으로 확인됐다:
        #   https://youtube.com/@어떤채널/shorts/abc  ← is_chzzk=False지만
        #                                                     is_yt=False가 될 수 있음
        #   치지직 라이브가 아닌 URL의 video 도메인 충돌
        # extractor_key는 yt-dlp가 **직접 판별한 결과**이므로 진실에 가깝다.
        #
        # [실측] chzzk.naver.com → [chzzk:live]/[chzzk:vod], 모든 YouTube
        #        도메인(youtube.com/youtu.be/music/nocookie) → 'Youtube'
        #
        # info가 없을 때(추출 전)만 URL로 판별한다 — 이때는 판정 근거가 URL
        # 밖에 없고, 여기서도 "youtube.com"/"youtu.be" 도메인만 쓴다.
        extractor_key = str(info.get("extractor_key") or info.get("ie_key") or "").strip().lower()
        if extractor_key:
            is_chzzk = extractor_key.startswith("chzzk")
            is_yt = extractor_key.startswith("youtube")
        else:
            is_chzzk = "chzzk.naver.com" in u
            is_yt = any(p in u for p in ("youtube.com", "youtu.be"))
        platform = "CHZ" if is_chzzk else ("YT" if is_yt else "EXT")

        title = str(info.get("title") or info.get("videoTitle") or "untitled")
        # [SSOT] 라이브 상태는 추출기 플래그에서만 읽는다.
        # 이전엔 `is_live` 플래그를 읽으면서도 URL의 "/live/" 패턴이 그
        # 플래그를 덮어썼다 → 종료된 방송이 라이브로 오인됐다(실측).
        live_state = cls.resolve_live_state(info)
        is_live = live_state == "live"
        cookie_policy = cls.evaluate_cookie_policy(info)
        # [핵심 변경] needs_pot는 age_limit>0(성인인증)만 — 멤버십은 Layer 1/2에서 해결
        needs_pot = is_yt and (info.get("age_limit", 0) > 0)

        # 2. 치지직 분기 — URL 정규식은 clip 판별에만 쓴다
        if is_chzzk:
            # [v3.13.0 BUG-19] chzzk_api가 종류별 서로 다른 식별자를 뱉는다.
            #
            #   clip : clip_id   ← play-info API 결과 (정규식 불필요)
            #   live : live_status(PROGRESS/CLOSE/UNKNOWN) ← live API 결과
            #   vod  : video_no  (아래 VOD API가 /live/ URL도 받는다)
            #
            # [왜 clip만 정규식이 남는가]
            #   analyze_chzzk_clip_api()는 URL에서 clip id를 뽑아야 호출
            #   경로를 결정할 수 있다(아직 API 호출 전이라 플래그가 없다).
            #   live/vod는 API가 이미 호출되어 식별자가 돌아온 상태다.
            #
            #   ※ analyze_chzzk_vod_api()가 /live/ 경로도 받는다는 점이
            #     vod 판정을 URL로 못 하는 이유다. 워커(analyzer)가
            #     이미 API 호출을 분기했고, 그 결과 플래그로 구별한다.
            #
            # [SSOT] 치지직 라이브는 yt-dlp가 "The channel is not current"
            # 로 실패하므로 커스텀 API(chzzk_api)가 필요하다.
            #
            # [/live/ URL은 끝까지 live로 유지] 종료(live_state="over")여도
            # VOD로 내리면 안 된다. 치지직 라이브는 방송 종료 후 다시보기
            # VOD로 이전되지 않아, 다운로드가 **구조적으로 불가능**하다
            # (실측: yt-dlp도 종료 라이브를 "not current"로 거부).
            # VOD로 잘못 분류하면 "다운로드 시도 → 항상 실패"가 되고,
            # 사용자는 존재하지 않는 다시보기를 찾게 된다. 종료는 WARN으로
            # 알리고 다운로드 대상에서 제외하는 게 옳다.
            #
            # [판정 순서] extractor_key(추출기 종류) → 식별자 → clip 경로 폴백
            #
            # [v3.13.0 BUG-24] "live_status 키의 존재"로 라이브를 판정하면
            # 치지직 **VOD가 라이브로 오판**된다.
            #
            # [근본 — 15링크 실측 2026-09-28]
            #   CHZZKLive   live_status='is_live'   is_live=True    ← 라이브
            #   CHZZKVideo  live_status='was_live'  was_live=True   ← VOD인데 was_live!
            #   (video/15386663, '아시안게임 여자농구 결승', duration=6407)
            # 치지직 VOD도 "라이브에서 녹화된 영상"이라 was_live가 붙는다.
            # 키 존재만 보면 VOD가 LIVE_CHZZK로 분류돼 커스텀 라이브 경로로
            # 흘러 다운로드가 실패한다.
            #
            # [正解 — 정규식 없이 extractor_key로 구별] yt-dlp가 extractor를
            # 나눠 만든다. 'chzzklive' 와 'chzzkvideo' 는 서로 다른 문자열이다.
            if info.get("clip_id"):
                return ClassifiedTarget(
                    url=url, title=title, kind=ContentKind.CLIP,
                    capability=StreamCapability(has_video=True, has_audio=True),
                    platform_tag=platform, needs_pot=False, metadata=info,
                )
            if extractor_key.startswith("chzzklive"):
                return ClassifiedTarget(
                    url=url, title=title, kind=ContentKind.LIVE_CHZZK,
                    capability=StreamCapability(has_video=True, has_audio=True),
                    platform_tag=platform, needs_pot=False, metadata=info,
                )
            if extractor_key.startswith("chzzkvideo"):
                # VOD — was_live가 있어도 VOD다
                return ClassifiedTarget(
                    url=url, title=title, kind=ContentKind.VOD,
                    capability=StreamCapability(has_video=True, has_audio=True),
                    platform_tag=platform, needs_pot=False, metadata=info,
                )
            # [플래그 폴백] extractor_key가 없을 때(커스텀 API 응답)
            if info.get("live_status") or is_live:
                return ClassifiedTarget(
                    url=url, title=title, kind=ContentKind.LIVE_CHZZK,
                    capability=StreamCapability(has_video=True, has_audio=True),
                    platform_tag=platform, needs_pot=False, metadata=info,
                )
            # [clip 폴백] API 호출 전(플래그 없음)에는 경로로 판별한다.
            if "/clips/" in u or "/clip/" in u:
                return ClassifiedTarget(
                    url=url, title=title, kind=ContentKind.CLIP,
                    capability=StreamCapability(has_video=True, has_audio=True),
                    platform_tag=platform, needs_pot=False, metadata=info,
                )
            return ClassifiedTarget(
                url=url, title=title, kind=ContentKind.VOD,
                capability=StreamCapability(has_video=True, has_audio=True),
                platform_tag=platform, needs_pot=False, metadata=info,
            )

        # 3. 유튜브 라이브 판정 — 추출기 플래그만 (URL 정규식 금지)
        #
        # [v3.13.0 BUG-19] 이전엔 live_state=="unknown" 일 때 "/live/" URL로
        # 보조 판정했다. 이건 SSOT 계약 위반이다.
        #
        # [근본 — 실측] YouTube는 어떤 경로로 들어와도 video id로 수렴한다.
        #   /live/ 경로 → 실체는 라이브가 아닐 수 있다
        #   /shorts/ 경로 → 실체는 213초 VOD일 수 있다 (BUG-18 실측)
        # URL 정규식은 **근거가 아니라 추측**이다. "unknown"은 정보가 없다는
        # 뜻이지 "라이브일 수도 있다"는 뜻이 아니다. 이 모듈의 계약
        # (100행 "[폴백 없음]")대로 플래그 없으면 판별 불가로 남긴다.
        if is_yt and is_live:
            return ClassifiedTarget(
                url=url, title=title, kind=ContentKind.LIVE_YOUTUBE,
                capability=StreamCapability(has_video=True, has_audio=True, requires_auth=cookie_policy.needs_cookie),
                platform_tag=platform, needs_pot=needs_pot, metadata=info,
            )

        # 3.5 재생목록 / 채널 — yt-dlp 플래그로만 판별 (URL 정규식 금지)
        #
        # [v3.13.0 BUG-25] 15링크 실측에서 채널 6종과 재생목록 3종이 모두
        # VOD로 떨어졌다. _type='playlist' 를 여기서 처리하지 않아서였다.
        #
        # [실측 — yt-dlp --flat-playlist, 2026-09-28]
        #   채널 탭 6종 : _type='playlist'  id='UCRIgIJQ…'  channel_id='UCRIgIJQ…'
        #                            uploader_id='@nbuna'
        #   재생목록 3종: _type='playlist'  id='PLUQKJP1s…' channel_id='UCRIgIJQ…'
        #                            uploader_id=None
        # 둘 다 _type='playlist' 로 오지만 id와 channel_id의 관계가 다르다.
        #   id == channel_id  → 채널 페이지
        #   id != channel_id  → 재생목록
        # URL 문자열은 판정에 전혀 쓰지 않는다.
        if is_yt and str(info.get("_type") or "") == "playlist":
            _id = str(info.get("id") or "").strip()
            _chid = str(info.get("channel_id") or "").strip()
            # 채널 여부는 metadata의 플래그(id==channel_id / uploader_id)로
            # 이미 판정 가능하다. 여기서는 Kind만 정하고 세부 판정은
            # content_type._yt_kind_from_info()가 로그 라벨을 담당한다.
            is_channel = bool(_id and _chid and _id == _chid) or bool(
                str(info.get("uploader_id") or "").strip()
            )
            meta = dict(info)
            meta["_is_channel_tab"] = is_channel
            return ClassifiedTarget(
                url=url,
                title=title,
                kind=ContentKind.PLAYLIST,
                capability=StreamCapability(
                    has_video=None, has_audio=None,
                    requires_auth=cookie_policy.needs_cookie,
                ),
                platform_tag=platform,
                needs_pot=needs_pot,
                metadata=meta,
            )

        # 4. 평탄화(Flat) 단계: 거짓말하지 않는 TriState 적용
        formats = info.get("formats")
        if info.get("_type") == "url" or not formats:
            # [v3.13.0 BUG-21] "music.youtube.com" → 오디오 전용 추측을 제거한다.
            #
            # [근본 — 실측 2026-09-28, yt-dlp --dump-single-json]
            #   https://music.youtube.com/watch?v=dQw4w9WgXcQ
            #       extractor_key='Youtube'  media_type='video'
            #       formats=49  vcodec=['av01.0.12M.08','vp09.00.10.08']  ← 영상 있음
            #   https://www.youtube.com/watch?v=dQw4w9WgXcQ
            #       extractor_key='Youtube'  media_type='video'
            #       formats=49  vcodec=['av01.0.12M.08','vp09.00.10.08']  ← 동일
            #
            # 두 URL의 플래그가 완전히 같다. music.youtube.com은 영상·오디오가
            # 모두 있는 일반 VOD이며 yt-dlp는 "음악 전용"이라는 정보를 **주지
            # 않는다**. 즉 URL로 has_video=False 를 선언하는 것은 없는 정보를
            # 지어내는 것이었다. 아래 5단계의 포맷 실사(vcodec/acodec)가 정답을
            # 스스로 계산한다.
            return ClassifiedTarget(
                url=url,
                title=title,
                kind=ContentKind.VOD,
                capability=StreamCapability(
                    has_video=None,
                    has_audio=None,
                    requires_auth=cookie_policy.needs_cookie,
                ),
                platform_tag=platform,
                needs_pot=needs_pot,
                metadata=info,
            )

        # 5. 완전 추출 포맷 메타데이터 심사 (이미지 전용 / 오디오 전용 정밀 감별)
        has_v = any(f.get("vcodec") not in (None, "none", "") for f in formats)
        has_a = any(f.get("acodec") not in (None, "none", "") for f in formats)

        # 비디오도 오디오도 없는 이미지 전용 영상 사전 필터링
        if not has_v and not has_a:
            return ClassifiedTarget(
                url=url, title=title, kind=ContentKind.UNKNOWN,
                capability=StreamCapability(has_video=False, has_audio=False),
                platform_tag=platform, downloadable=False,
                skip_reason="image-only", metadata=info,
            )

        return ClassifiedTarget(
            url=url,
            title=title,
            kind=ContentKind.VOD,
            capability=StreamCapability(
                has_video=has_v,
                has_audio=has_a,
                requires_auth=cookie_policy.needs_cookie,
            ),
            platform_tag=platform,
            needs_pot=needs_pot,
            metadata=info,
        )
