### chzzk_api.py - 치지직 공개 API 통신 (클립/VOD/LIVE 메타데이터 + 스트림 목록)
import json
import re
import urllib.error
import urllib.request
from urllib.parse import urljoin

from minint.core.media import get_video_codec_rank
from minint.foundation.config import SHORT_API_TIMEOUT
from minint.infra.ytdlp.cookies import get_browser_cookies

# [S-8] 응답 상한 — read(MAX+1)로 초과 거부 (무제한 read 금지).
_MAX_API_BYTES = 5 * 1024 * 1024
_MAX_M3U8_BYTES = 5 * 1024 * 1024


def _capped_read(res, limit: int) -> bytes:
    """상한 읽기 — 초과 시 ValueError (호출부가 실패로 처리)."""
    data = res.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"response exceeds {limit} bytes")
    return data


class ChzzkAuthError(Exception):
    """치지직 인증 실패(쿠키 만료/부재/권한 없음) — 상위에서 리커버리 유도용."""
    def __init__(self, message, status_code=None, response_body=None):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


def _chzzk_headers():
    """치지직/네이버 API 공통 헤더 — 쿠키는 naver/chzzk 도메인만 평탄화.
    cookies.py 반환 구조는 {도메인: {이름: 값}} 중첩 딕셔너리다.
    치지직/네이버 API 인증에는 naver 계열 쿠키(NID_SEAUT, LDTID 등)가
    필요하므로 해당 도메인만 골라 Cookie 헤더를 구성한다.
    """
    flat_cookies = {}
    # [M2b-2] 쿠키 도메인은 핸들러 단일 출처 (naver 계열).
    from minint.sites.chzzk import ChzzkHandler

    _allow = tuple(ChzzkHandler().cookie_domains())
    for host, names in get_browser_cookies().items():
        _h = str(host or "").lower()
        if not any(_h == _d or _h.endswith("." + _d) for _d in _allow) \
                and "chzzk" not in _h:
            continue
        flat_cookies.update(names)
    from minint.sites.chzzk import ChzzkHandler  # M2a — core→sites 해소는 M2b

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": ChzzkHandler().referer(),  # M2a — 핸들러 단일 출처
    }
    if flat_cookies:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in flat_cookies.items())
    return headers

def _get_json(url, headers):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=SHORT_API_TIMEOUT) as res:
        return json.loads(_capped_read(res, _MAX_API_BYTES).decode("utf-8"))


def _get_json_with_auth_check(url, headers):
    """JSON GET + 인증 실패 시 ChzzkAuthError 발생."""
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=SHORT_API_TIMEOUT) as res:
            return json.loads(
                _capped_read(res, _MAX_API_BYTES).decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            body = _capped_read(e, _MAX_API_BYTES).decode("utf-8", "replace") \
                if e.fp else ""
        except ValueError:
            body = ""
        if e.code in (401, 403):
            raise ChzzkAuthError(
                f"chzzk auth failed (HTTP {e.code}): cookie expired or missing",
                status_code=e.code,
                response_body=body,
            )
        raise


def analyze_chzzk_clip_api(target_url):
    """치지직 클립 — detail(제목/생성일/채널명) + play-info(rmcnmv MP4 목록)."""
    clean_url = target_url.split("?")[0].rstrip("/")
    clip_id = clean_url.split("/")[-1]
    headers = _chzzk_headers()

    clip_title = clip_id
    created_date = None
    channel_name = None

    detail_url = f"https://api.chzzk.naver.com/service/v1/clips/{clip_id}/detail"
    try:
        d_data = _get_json_with_auth_check(detail_url, headers).get("content", {})
        if d_data.get("clipTitle"):
            clip_title = d_data.get("clipTitle")
        if d_data.get("createdDate"):
            created_date = d_data.get("createdDate").split(" ")[0]
        # 채널명 파싱
        owner = d_data.get("ownerChannel") or {}
        channel_name = owner.get("channelName") or d_data.get("channelName")
    except Exception as e:  # noqa: BLE001 — 세부 정보 폴백(제목=ID)으로 계속 진행
        # [증거 남김] 세부 정보 폴백(제목=ID 표기)으로 계속 진행 — 원인은 히스토리에.
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent
        raw_log.raw(
            "chzzk",
            LogEvent(
                stage="ANAL", status="WARN", scope="CHZZK",
                msg=f"chzzk clip detail api failed (clip {clip_id}): {type(e).__name__}: {e}",
                is_error=True,
            ),
            to_tui=False,
        )

    play_info_url = f"https://api.chzzk.naver.com/service/v1/play-info/clip/{clip_id}"
    video_formats = []
    try:
        data = _get_json_with_auth_check(play_info_url, headers)
        cnt = data.get("content", {})
        if not channel_name:
            owner = cnt.get("ownerChannel") or {}
            channel_name = owner.get("channelName") or cnt.get("channelName")
        if (not clip_title or clip_title == clip_id) and cnt.get("contentTitle"):
            clip_title = cnt.get("contentTitle")
        in_key, video_id = cnt.get("inKey"), cnt.get("videoId")

        if in_key and video_id:
            rmc_url = f"https://apis.naver.com/rmcnmv/rmcnmv/vod/play/v2.0/{video_id}?key={in_key}"
            rmc_data = _get_json_with_auth_check(rmc_url, headers)
            videos = rmc_data.get("videos", {}).get("list", [])
            seen_ids: set = set()
            for idx, v in enumerate(videos):
                enc = v.get("encodingOption", {}) or {}
                encoding_opt = enc.get("name", f"Stream_{idx}")
                height = int(enc.get("height") or 0)
                if not height:
                    h_match = re.search(r"(\d+)p", encoding_opt, re.IGNORECASE)
                    if h_match:
                        height = int(h_match.group(1))
                br = v.get("bitrate", {})
                bitrate_kbps = (
                    int(br.get("video", 0) or 0)
                    if isinstance(br, dict)
                    else int(br or 0)
                )
                # [A-3 실측 후보] rmcnmv bitrate에 "audio" 키가 있으면 오디오
                # 비트레이트다. 없으면 0 → "-" (기존 동작 유지).
                abr_kbps = (
                    int(br.get("audio", 0) or 0)
                    if isinstance(br, dict)
                    else 0
                )
                source_url = v.get("source", "")
                v_codec = enc.get("vcodec", "H.264")
                a_codec = enc.get("acodec", "AAC")
                # [실측] id는 다운로드 URL 통째가 아니라 짧은 안정 식별자.
                # 인코딩명(`1080p` 등)이 짧으면 그대로, 아니면 화질 기반.
                # 분석·다운로드가 같은 함수를 쓰므로 매칭이 깨지지 않는다.
                base_id = str(encoding_opt or "").strip()
                if not base_id or len(base_id) > 16 or "/" in base_id or "://" in base_id:
                    base_id = f"{height}p" if height else f"clip-{idx}"
                cand, n = base_id, 2
                while cand in seen_ids:
                    cand, n = f"{base_id}-{n}", n + 1
                seen_ids.add(cand)

                video_formats.append(
                    {
                        "id": cand,
                        "res": encoding_opt,
                        "height": height,
                        "fps": int(float(enc.get("fps") or 0)),
                        "bitrate": bitrate_kbps,
                        # [A-3 실측 후보] "audio" 키가 있을 때만 실값.
                        # 없으면 0 → 파생행 "-" (기존 동작 유지).
                        "abr": abr_kbps,
                        "url": source_url,
                        "ext": "mp4",
                        "protocol": "https",
                        "vcodec": v_codec,
                        "acodec": a_codec,
                    }
                )
    except Exception as e:  # noqa: BLE001 — play-info 실패는 raw 버스 로깅
        # [증거 남김] play-info 실패 → formats 비어 상위에서 RuntimeError fail-fast.
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent
        raw_log.raw(
            "chzzk",
            LogEvent(
                stage="ANAL", status="WARN", scope="CHZZK",
                msg=f"chzzk clip play-info api failed (clip {clip_id}): {type(e).__name__}: {e}",
                is_error=True,
            ),
            to_tui=False,
        )

    video_formats.sort(
        key=lambda x: (x["height"], get_video_codec_rank(x["vcodec"]), x["bitrate"]),
        reverse=True,
    )
    return {
        "title": clip_title,
        "date": created_date,
        "clip_id": clip_id,
        "formats": video_formats,
        "channel_name": channel_name,
    }

def analyze_chzzk_vod_api(target_url):
    """치지직 VOD(다시보기) — 메타 + progressive MP4 포맷 목록."""
    m = re.search(r"chzzk\.naver\.com/(?:video|live)/(\d+)", target_url)
    if not m:
        return {"title": None, "date": None, "duration": None, "formats": [], "channel_name": None}
    video_no = m.group(1)
    headers = _chzzk_headers()

    title, date, duration = video_no, None, None
    channel_name = None
    video_formats = []
    try:
        meta = (
            _get_json_with_auth_check(
                f"https://api.chzzk.naver.com/service/v2/videos/{video_no}",
                headers,
            ).get("content")
            or {}
        )
        title = meta.get("videoTitle") or video_no
        title = re.sub(r"\.(mp4|mkv|ts|webm|mov)$", "", title, flags=re.IGNORECASE)
        date = (meta.get("publishDate") or "").split(" ")[0] or None
        duration = meta.get("duration")
        vid, inkey = meta.get("videoId"), meta.get("inKey")
        
        # 채널명 파싱
        channel = meta.get("channel") or {}
        channel_name = channel.get("channelName") or meta.get("channelName")

        if vid and inkey:
            pb = _get_json_with_auth_check(
                f"https://apis.naver.com/neonplayer/vodplay/v2/playback/{vid}"
                f"?key={inkey}&env=real&country=KR&platform=web",
                headers,
            )
            for period in pb.get("period") or []:
                for aset in period.get("adaptationSet") or []:
                    # [A-3 실측] 오디오 전용 AdaptationSet 분리 수신.
                    # neonplayer는 `audio/mp4` 셋에 128k AAC 렌디션을 따로 준다
                    # (MP4A02_128, 48kHz, .m4a URL). 합성 진입과 섞으면
                    # 오디오만 받기가 불가능하므로 여기서 가른다.
                    if str(aset.get("mimeType") or "").startswith("audio"):
                        for rep in aset.get("representation") or []:
                            url = next(
                                (
                                    b.get("value")
                                    for b in (rep.get("baseURL") or [])
                                    if isinstance(b, dict)
                                    and str(b.get("value")).split("?")[0].endswith(".m4a")
                                ),
                                None,
                            )
                            if not url:
                                continue
                            qid = ""
                            for any_ in rep.get("any") or []:
                                if isinstance(any_, dict) and any_.get("kind") == "qualityId":
                                    qid = str(any_.get("value") or "")
                                    break
                            qid = re.sub(r"_SEGBASE$", "", qid) or "audio"
                            try:
                                abr = int(rep.get("bandwidth") or 0) // 1000
                            except (TypeError, ValueError):
                                abr = 0
                            try:
                                asr = int(rep.get("audioSamplingRate") or 0)
                            except (TypeError, ValueError):
                                asr = 0
                            video_formats.append(
                                {
                                    "id": qid,
                                    "res": "audio",
                                    "height": 0,
                                    "fps": 0,
                                    "bitrate": abr,
                                    "abr": abr,
                                    "asr": asr,
                                    "url": url,
                                    "ext": "m4a",
                                    "protocol": "https",
                                    "vcodec": "none",
                                    "acodec": str(rep.get("codecs") or "mp4a.40.2"),
                                }
                            )
                        continue
                    for rep in aset.get("representation") or []:
                        url = next(
                            (
                                b.get("value")
                                for b in (rep.get("baseURL") or [])
                                if isinstance(b, dict)
                                and ".mp4" in str(b.get("value")).split("?")[0]
                            ),
                            None,
                        )
                        if not url:
                            continue
                        codecs = [
                            c.strip()
                            for c in str(rep.get("codecs") or "").split(",")
                            if c.strip()
                        ]
                        h = int(rep.get("height") or 0)
                        video_formats.append(
                            {
                                "id": rep.get("id") or f"vod_{h}",
                                "res": f"{h}p",
                                "height": h,
                                "fps": int(float(rep.get("frameRate") or 0)),
                                "bitrate": int(rep.get("bandwidth") or 0) // 1000,
                                "url": url,
                                "ext": "mp4",
                                "protocol": "https",
                                "vcodec": codecs[0] if codecs else "H.264",
                                "acodec": codecs[1] if len(codecs) > 1 else "AAC",
                            }
                        )
    except Exception as e:  # noqa: BLE001 — VOD API 실패는 raw 버스 로깅
        # [증거 남김] VOD API 실패 → formats 비어 상위에서 RuntimeError fail-fast.
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent
        raw_log.raw(
            "chzzk",
            LogEvent(
                stage="ANAL", status="WARN", scope="CHZZK",
                msg=f"chzzk vod api failed (video/{video_no}): {type(e).__name__}: {e}",
                is_error=True,
            ),
            to_tui=False,
        )

    video_formats.sort(
        key=lambda x: (x["height"], get_video_codec_rank(x["vcodec"]), x["bitrate"]),
        reverse=True,
    )
    return {
        "title": title,
        "date": date,
        "duration": duration,
        "video_no": video_no,
        "formats": video_formats,
        "channel_name": channel_name,
        # [커버] 오디오 썸네일 원천 — 있으면 VOD 후처리에서 붙인다.
        "thumbnail": meta.get("thumbnailImageUrl"),
    }


def _fetch_m3u8_streams(m3u8_url, headers, timeout=SHORT_API_TIMEOUT):
    """m3u8 HLS 매니페스트를 경량 조회 — 분석 단계에서 format 목록만 추출.

    yt-dlp의 'Downloading m3u8 information' 스텝은 매니페스트 전체를
    변형하며 (variants/iframe/subtitle 등) googlevideo 셔드 스로틀에서
    영구 HANG 위험이 있다. 여기서는 #EXT-X-STREAM-INF 라인만 빠르게
    스캔해 (resolution/bandwidth) 포맷 목록을 반환한다.
    """
    req = urllib.request.Request(m3u8_url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as res:
        content = _capped_read(res, _MAX_M3U8_BYTES).decode(
            "utf-8", errors="replace")

    fmt_by_res = {}
    cur_bw = 0
    cur_res = ""
    cur_codecs: list = []
    cur_fps = 0
    for line in content.splitlines():
        line = line.strip()
        if line.startswith("#EXT-X-STREAM-INF"):
            attrs = {
                key: quoted or plain
                for key, quoted, plain in re.findall(
                    r'([\w-]+)=(?:"([^"]*)"|([^,\s]+))', line
                )
            }
            cur_bw = int(float(attrs.get("BANDWIDTH", 0) or 0)) // 1000
            cur_res = attrs.get("RESOLUTION", "")
            # [실측] CODECS/FRAME-RATE는 매니페스트에 있다 — 하드코딩 금지.
            # 예: CODECS="avc1.4D000C,mp4a.40.2", FRAME-RATE=60.000
            cur_codecs = [
                c.strip()
                for c in str(attrs.get("CODECS") or "").split(",")
                if c.strip()
            ]
            try:
                cur_fps = int(float(attrs.get("FRAME-RATE") or 0))
            except (TypeError, ValueError):
                cur_fps = 0
        elif line and not line.startswith("#"):
            height = 0
            h_match = re.search(r"(\d+)x(\d+)", cur_res)
            if h_match:
                height = int(h_match.group(2))
            elif cur_res:
                h_match = re.search(r"(\d+)p", cur_res, re.IGNORECASE)
                if h_match:
                    height = int(h_match.group(1))
            if height and height not in fmt_by_res:
                # [실측] id는 변형 URI 통째가 아니라 짧은 안정 식별자.
                # yt-dlp식 `hls-N` 인덱스는 yt-dlp 내부 명명이라 여기서
                # 재현 불가 — 화질 기반 `hls-{height}p`으로 같은 역할을 한다
                # (짧고, 행 안에서 유일하고, 분석·다운로드가 같은 함수에서
                # 나와 매칭이 깨지지 않는다).
                fmt_by_res[height] = {
                    "id": f"hls-{height}p",
                    "res": cur_res,
                    "height": height,
                    "fps": cur_fps,
                    "bitrate": cur_bw,
                    "url": urljoin(m3u8_url, line),
                    "ext": "mp4",
                    "protocol": "m3u8",
                    "vcodec": cur_codecs[0] if cur_codecs else "H.264",
                    "acodec": cur_codecs[1] if len(cur_codecs) > 1 else "AAC",
                }
    return sorted(fmt_by_res.values(), key=lambda x: x["height"], reverse=True)


def _parse_live_playback_url(content):
    raw = content.get("livePlaybackJson") or ""
    try:
        playback = json.loads(raw) if isinstance(raw, str) else {}
    except (json.JSONDecodeError, TypeError):
        return ""
    media = playback.get("media") if isinstance(playback, dict) else None
    if not isinstance(media, list):
        return ""
    hls = [m for m in media if isinstance(m, dict) and m.get("protocol") == "HLS" and m.get("path")]
    if not hls:
        return ""
    for m in hls:
        if m.get("mediaId") == "HLS":
            return m["path"]
    return hls[0]["path"]


def _parse_live_status(content):
    raw = content.get("livePlaybackJson") or ""
    live_state = ""
    try:
        playback = json.loads(raw) if isinstance(raw, str) else {}
        inner = (playback.get("live") or {}) if isinstance(playback, dict) else {}
        live_state = inner.get("status", "")
    except (json.JSONDecodeError, TypeError, AttributeError):
        live_state = ""
    status = str(content.get("status") or "").upper()
    live_state = str(live_state or "").upper()
    if status == "OPEN" and live_state in ("", "STARTED"):
        return "PROGRESS"
    if status in ("CLOSE", "CLOSED", "ENDED") or live_state in ("STOPPED", "ENDED", "CLOSED"):
        return "CLOSE"
    return "UNKNOWN"


def _analyze_chzzk_live_v2(channel_id, headers):
    meta = (
        _get_json(
            f"https://api.chzzk.naver.com/service/v2/channels/{channel_id}/live-detail",
            headers,
        ).get("content", {})
        or {}
    )
    title = meta.get("liveTitle") or channel_id
    title = re.sub(r"\.(mp4|mkv|ts|webm|mov)$", "", title, flags=re.IGNORECASE)
    date = (meta.get("openDate") or "").split(" ")[0] or None
    channel = meta.get("channel") or {}
    channel_name = channel.get("channelName") or meta.get("channelName")
    live_status = _parse_live_status(meta)
    m3u8_url = _parse_live_playback_url(meta)
    formats = _fetch_m3u8_streams(m3u8_url, headers) if m3u8_url else []
    return {
        "title": title,
        "date": date,
        "duration": None,
        "live_id": str(meta.get("liveId") or channel_id),
        "live_status": live_status,
        "formats": formats,
        "channel_name": channel_name,
    }


def _analyze_chzzk_live_v1(live_id, headers):
    meta = (
        _get_json(
            f"https://api.chzzk.naver.com/service/v1/live/{live_id}",
            headers,
        ).get("content", {})
        or {}
    )
    title = meta.get("liveTitle") or live_id
    title = re.sub(r"\.(mp4|mkv|ts|webm|mov)$", "", title, flags=re.IGNORECASE)
    date = (meta.get("liveStartTime") or "").split(" ")[0] or None
    channel = meta.get("channel") or {}
    channel_name = channel.get("channelName") or meta.get("channelName")
    live_status = meta.get("liveStatus", "PROGRESS")
    stream_info = meta.get("liveStreamInfo", {})
    if isinstance(stream_info, dict):
        m3u8_url = (
            stream_info.get("serviceUrl")
            or stream_info.get("streamingUrl")
            or stream_info.get("sourceUrl")
            or ""
        )
    elif isinstance(stream_info, str):
        m3u8_url = stream_info
    else:
        m3u8_url = ""
    formats = _fetch_m3u8_streams(m3u8_url, headers) if m3u8_url else []
    return {
        "title": title,
        "date": date,
        "duration": None,
        "live_id": live_id,
        "live_status": live_status,
        "formats": formats,
        "channel_name": channel_name,
    }


def analyze_chzzk_live_api(target_url):
    """치지직 실시간 방송 — 메타 + HLS 포맷 목록 (m3u8 경량 스캔).

    live ID는 32자리 16진수 해시(a0e26a105c3b5ac212d5e0ca40c5c747)이므로
    기존 VOD API의 (\\d+) 정규식과 분리 필요.
    """
    m = re.search(r"chzzk\.naver\.com/live/([\w-]+)", target_url)
    if not m:
        return {"title": None, "date": None, "duration": None, "formats": [], "channel_name": None}
    live_id = m.group(1)
    headers = _chzzk_headers()

    title = live_id
    date = None
    duration = None
    channel_name = None
    video_formats = []
    live_status = "UNKNOWN"

    live_id_out = live_id

    try:
        if re.fullmatch(r"[0-9a-fA-F]{32}", live_id):
            info = _analyze_chzzk_live_v2(live_id, headers)
        elif live_id.isdigit():
            info = _analyze_chzzk_live_v1(live_id, headers)
        else:
            try:
                info = _analyze_chzzk_live_v2(live_id, headers)
            except Exception:  # noqa: BLE001 — v2 실패 시 v1 폴백
                info = _analyze_chzzk_live_v1(live_id, headers)
        title = info.get("title") or live_id
        date = info.get("date")
        duration = info.get("duration")
        channel_name = info.get("channel_name")
        live_status = info.get("live_status", "UNKNOWN")
        video_formats = info.get("formats") or []
        live_id_out = info.get("live_id") or live_id
    except Exception as e:  # noqa: BLE001 — live API 전체 실패는 raw 버스 로깅
        # [증거 남김] live API 실패 → formats 비어 상위에서 fail-fast.
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent
        raw_log.raw(
            "chzzk",
            LogEvent(
                stage="ANAL", status="WARN", scope="CHZZK",
                msg=f"chzzk live api failed (live/{live_id}): {type(e).__name__}: {e}",
                is_error=True,
            ),
            to_tui=False,
        )

    if not video_formats and live_status != "PROGRESS":
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent
        # [v3.13.0 BUG-8] 종료 감지를 TUI에 노출한다.
        #
        # [배경] 감지 로직(_parse_live_status)은 정확히 동작한다 — 실측으로
        #   종료된 라이브는 content.status="CLOSE" → live_status="CLOSE" 반환.
        #   그런데 to_tui=False라 F12에만 기록되고 메인 콘솔에는 아무 것도
        #   안 떠서, 사용자가 "종료 감지를 못 하나?"로 오해했다(실측 재현).
        #
        # [왜 TUI에 올리는가] "이 방송은 종료되었습니다"는 사용자가 다음
        #   행동을 결정하는 1순위 정보다. F12를 열어야만 보이면 practically
        #   숨은 정보가 된다. 종료는 정상 상태(에러 아님)이므로 WARN으로,
        #   편집 화면(ESC/클릭)이면 재분석/다른 URL로 넘어갈 수 있게 한다.
        raw_log.raw(
            "chzzk",
            LogEvent(
                stage="ANAL", status="OK", scope="CHZZK",
                msg=f"offline ({str(live_status or '').lower()}) live/{live_id_out}",
                is_error=False,
                # [브랜드 1회] 위에 `analyzing...` 브랜드가 있으므로 후속줄로.
                # TUI 노출 자체는 유지 (다음 행동의 1순위 정보).
                is_continuation=True,
            ),
            to_tui=True,
        )

    video_formats.sort(
        key=lambda x: (x["height"], get_video_codec_rank(x["vcodec"]), x["bitrate"]),
        reverse=True,
    )
    return {
        "title": title,
        "date": date,
        "duration": duration,
        "live_id": live_id_out,
        "live_status": live_status,
        "formats": video_formats,
        "channel_name": channel_name,
    }
