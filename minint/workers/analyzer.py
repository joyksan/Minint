### analyzer.py - URL 분석 백그라운드 스레드
"""yt-dlp URL 분석 전용 워커 (AnalyzeWorker).

- 경량(매니페스트 미열거)/딥(매니페스트 열거) 분석 모드 지원.
- tv → web_safari 플레이어 클라이언트 순차 폴백 등 추출 우회 로직 보유.
- [계층] L1 Worker Thread — controller에서 직접 생성, log_full 시그널은
  log_console 경유로 View에 전달.
"""
import copy
import re
import threading

# [플러그인 기생 차단 — 여전히 필요]
# 구 getpot bgutil 플러그인(venv pip + %APPDATA% 잔재)이 모든 추출에
# 자동 로딩되어 자체 deno PO 생성을 돌려 분석 스톨과 "page needs to be
# reloaded" 실패를 유발했다. 바이너리로 전환한 뒤에는 플러그인 로딩 경로가
# exe 옆 `yt-dlp-plugins/`로 한정되므로(ADR-008) 여기에 별도 설정이
# 필요 없다. [TODO] P3-15d에서 exe 옆 경로로 배선한다.
from PySide6.QtCore import QThread, Signal

from minint.core.client_opts import (
    _apply_cookie_opts,
    _apply_ejs_opts,
    _apply_ffmpeg_opts,
    _apply_light_analysis_opts,
    _dedupe_by_label,
)
from minint.core.content_type import detect_content_type
from minint.core.media import (
    audio_quality_key,
    format_dropdown_label,
    get_video_codec_rank,
    keep_original_audio_only,
)
from minint.core.url_normalizer import normalize_target_url
from minint.foundation.diagnostics import error_log_handler as log_error
from minint.foundation.text_parser import clean_ansi
from minint.infra.provisioning.orchestrator import DependencyOrchestrator

# [P3-15b] `yt_dlp` 패키지 임베드를 **바이너리 subprocess로** 교체했다.
# 판정 대상(`MIRROR_REGISTRY`의 yt-dlp 바이너리)과 실행 대상이 같아진다.
# 계약: infra/ytdlp_runner.py — A형 분석(--dump-single-json) / B형 다운로드
# / C형 쿠키. 오류는 ErrorCode로 정규화된다(문자열 추측 금지).
from minint.infra.ytdlp import runner_service as ytdlp_runner
from minint.infra.ytdlp.logger_bridge import YtLoggerBridge
from minint.media.variant import variants_from_lists
from minint.pipeline.fault_interceptor import RuntimeFault, RuntimeFaultInterceptor
from minint.sites.chzzk_api import (
    ChzzkAuthError,
    analyze_chzzk_clip_api,
    analyze_chzzk_live_api,
    analyze_chzzk_vod_api,
)

# 분석 enrich 진행 슬롯 — (n/N) 틱을 1줄로 (종료 시 제거).
# MainWindow 종료 경로가 같은 값을 쓴다 (지연 import로 순환 방지).
ANALYSIS_PROGRESS_ID = "analysis-progress"

# 피드 탭 제목 — 받을 수 없는 추출 결과 (FEED 게이트).
_FEED_TAB_TITLES = frozenset({"recommended", "home"})


def _is_feed_tab(info) -> bool:
    """피드 탭 판정 — 추출 결과 필드로만 (URL 문자열 금지)."""
    try:
        if not isinstance(info, dict):
            return False
        if str(info.get("_type") or "") != "playlist":
            return False
        if str(info.get("extractor_key") or "") != "YoutubeTab":
            return False
        return str(info.get("title") or "").strip().lower() in _FEED_TAB_TITLES
    except Exception:  # noqa: BLE001 — 판정 실패 시 피드 아님
        return False


def _record_error_code(entry, ex) -> None:
    """probe 실패 코드 기록 — 발행 시점 1회 분류 (T-14).

    소비자는 코드만 읽는다 (§12-48). 성공 시 호출부가 지운다.
    """
    try:
        if isinstance(entry, dict):
            entry["error_code"] = log_error.classify(str(ex)).code.value
    except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
        logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
        pass


def _clear_error_code(entry) -> None:
    """치유 시 코드 제거 — stale 코드 오표시 방지."""
    try:
        if isinstance(entry, dict):
            entry.pop("error_code", None)
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
        pass


class _ActivityBridge(YtLoggerBridge):
    """추출 로그 겸용 브리지 — yt-dlp 콜백마다 activity를 쏜다.

    워치독은 무출력 침묵만 만료시킨다 (wall-clock 참수 방지).
    하트비트 실패가 추출을 막지 않는다.
    """

    def __init__(self, emit_activity):
        super().__init__()
        self._emit_activity = emit_activity

    def _flush_carriage(self, msg, level):
        try:
            self._emit_activity()
        except Exception:  # noqa: BLE001, S110 — 하트비트 실패 무시
            logger.debug("noqa: BLE001, S110 — 하트비트 실패 무시", exc_info=True)
            pass
        super()._flush_carriage(msg, level)


def _summarize_playlist_entries(entries, expanded=None) -> dict:
    """재생목록 2행 팩트 — 트랙/앨범 수 + 총재생시간.

    duration 있는 항목만 합산하고, 하나라도 빠지면 근사扱い.
    전부 없으면 total_duration=None (시간 생략, 구성만).
    전개분이 있으면 멤버 시간도 합산한다 (플리 카드는 멤버 합이 총시간).
    """
    tracks = [e for e in entries if str(e.get("ie_key") or "") == "Youtube"]
    lists = [e for e in entries if str(e.get("ie_key") or "") == "YoutubeTab"]
    durs = [e.get("duration") for e in entries
            if isinstance(e.get("duration"), (int, float))]
    member_durs = []
    member_total = 0
    for vs in (expanded or {}).values():
        member_total += len(vs)
        member_durs.extend(
            v.get("duration") for v in vs
            if isinstance(v.get("duration"), (int, float)))
    all_durs = durs + member_durs
    return {
        "tracks": len(tracks),
        "lists": len(lists),
        "total_duration": int(sum(all_durs)) if all_durs else None,
        "durations_known": len(all_durs),
        "durations_total": len(tracks) + member_total,
    }


def _is_audio_candidate(fmt) -> bool:
    """비디오 없는 포맷의 오디오 후보 판정 (YouTube HLS audio-only).

    HLS 오디오 renditions(233/234)는 `vcodec='none'` + `acodec=None`
    (yt-dlp -F 표기 "unknown")이라 기존 `has_a` 판정에서 통째로
    탈락해 오디오열이 `auto` 빈 껍데기가 됐다 (YouTube 라이브 실측).
    코덱 미상은 후보에서 제외 사유가 아니다 — 스토리보드 잔재만 걷는다
    (ext `mhtml` / note `storyboard`, 렌더단 제외 규칙과 동일).
    """
    acodec = str(fmt.get("acodec") or "").strip()
    if acodec.lower() not in ("none", "", "None"):
        return True
    if str(fmt.get("ext") or "").lower() == "mhtml":
        return False
    return str(fmt.get("format_note") or "") != "storyboard"


def _split_youtube_av(formats, content_type):
    """yt-dlp 포맷 목록 → (video_rows, audio_rows). run()의 순수 변환부.

    방출점(result_ready)에서 variants로 적재한다. 내부는 dict행 유지.

    [LIVE 단일화] YouTube Live는 오디오 분리 없이 단일 컬럼화(Combined Table)로
    제공되므로 오디오행을 생성하지 않는다.
    정렬(U22 코덱 랭크)·원본 유지(U23)·라벨 중복 제거까지 포함한다.
    네트워크·스레드 없이 돌므로 단위 테스트가 직접 본다.
    """
    is_live = str(content_type).upper() == "LIVE"
    video_rows, audio_rows = [], []

    # [LIVE 오디오 코덱] 메타데이터에 명시된 오디오 코덱이 있으면 반영하고,
    # 메타데이터에 없거나 unknown이면 임의 추정 없이 정직하게 미상(-)을 유지한다.
    live_acodec = None
    if is_live:
        for f in formats or []:
            if _is_audio_candidate(f):
                raw_a = str(f.get("acodec") or "").strip()
                if raw_a and raw_a.lower() not in ("none", "unknown"):
                    live_acodec = raw_a
                    break

    for f in formats or []:
        fid, ext = f.get("format_id", "?"), f.get("ext", "?")
        vcodec, acodec = f.get("vcodec", "none"), f.get("acodec", "none")
        tbr, fps, height = (
            int(f.get("tbr") or 0),
            f.get("fps") or 0,
            f.get("height") or 0,
        )
        proto = f.get("protocol") or ""
        has_v = str(vcodec or "").strip() not in ("none", "", "None")

        if has_v:
            eff_acodec = acodec
            if is_live and (not acodec or str(acodec).strip().lower() in ("none", "unknown", "")):
                eff_acodec = live_acodec or acodec

            # 비디오 드롭다운: 비디오 정보만 (오디오 코덱 생략)
            video_rows.append(
                {
                    "id": fid,
                    "height": height,
                    "fps": fps,
                    "tbr": tbr,
                    "vcodec": vcodec,
                    "acodec": eff_acodec,
                    "proto": proto,
                    "ext": ext,
                    # [E4] 오디오 샘플레이트 — 카드 재설계 입력.
                    "asr": int(f.get("asr") or 0),
                    "label": format_dropdown_label(
                        {**f, "acodec": ""}, content_type
                    ),
                }
            )
        elif not is_live and _is_audio_candidate(f):
            audio_rows.append(
                {
                    "id": fid,
                    "abr": int(f.get("abr") or tbr or 0),
                    "acodec": acodec,
                    "ext": ext,
                    "proto": proto,
                    # [LANG] 원본 판정·태그용 — yt-dlp이 준다.
                    # 없으면 U23 휴리스틱으로 폴백한다.
                    "language": f.get("language"),
                    "language_preference": f.get(
                        "language_preference", -1),
                    # [E4] 오디오 샘플레이트 — 카드 재설계 입력.
                    "asr": int(f.get("asr") or 0),
                    "label": format_dropdown_label(f, content_type),
                }
            )

    video_rows.sort(
        key=lambda x: (
            x["height"],
            x["fps"],
            get_video_codec_rank(x["vcodec"]),
            x["tbr"],
        ),
        reverse=True,
    )
    # [U22] 코덱 랭크 우선 — opus 128k가 AAC 129k보다 위다.
    # 비트레이트만 보면 압축 효율이 좋은 코덱이 진다 (실측:
    # 140 129k AAC가 251 128k opus를 이기던 전도). yt-dlp
    # -F도 251을 최상단에 둔다. DRC 패널티는 랭크 안에 있다.
    audio_rows.sort(key=audio_quality_key, reverse=True)
    # [U23] 원본 오디오만 — itag별 최대 접미사 생존.
    audio_rows = keep_original_audio_only(audio_rows)

    video_rows = _dedupe_by_label(video_rows)
    audio_rows = _dedupe_by_label(audio_rows)
    return video_rows, audio_rows


class AnalyzeWorker(QThread):
    # [v3.3.0] 로그는 raw 버스 단일 경유 — log_full 시그널 폐기.
    result_ready = Signal(dict)
    # [v3.13.0 BUG-27] 실패를 **분류된 사건**으로 보낸다.
    #   이전엔 Signal(str)라 소비자가 문자열을 다시 파싱했다(§12-48 위반).
    #   이제 발행자(여기)가 원문을 보고 ErrorCode로 분류해 실으므로,
    #   소비자는 payload.code 만 읽으면 된다.
    error_occurred = Signal(object)  # object = log_error.AnalysisError
    # [Watchdog] 무페이로드 진행 하트비트. 뷰가 소유한 분석 워치독 수명 연장 전용.
    # §5-21에 따라 문자열을 싣지 않으며, 만료 판정·복구는 뷰가 단독 수행한다.
    activity = Signal()
    # [HUD-HEAL] dep 치유 개시·마감 — coordinator가 HUD 팝업을 시드·제거한다.
    heal_started = Signal(str)  # component
    heal_finished = Signal()

    def __init__(self, target_url, cfg, deep=False):
        super().__init__()
        self.target_url = normalize_target_url(target_url)
        self.cfg = copy.deepcopy(cfg) if isinstance(cfg, dict) else cfg
        self.deep = bool(deep)  # True → 매니페스트 열거 포함(포맷 직접 고르기). False → 경량(기본)
        # [추출 하트비트] 본 추출 브리지만 activity 겸용 — probe 스레드용(505행)
        # 브리지는 wall-box 30초 + 완료 틱으로 충분해 손대지 않는다.
        self.logger = _ActivityBridge(self.activity.emit)
        self._dependency_orchestrator = DependencyOrchestrator()

    # [순정 위임] yt-dlp 순정 클라이언트 로테이션 완전 위임 (web_embedded → tv_downgraded → web_safari → mweb → tv...)
    # 앱 레벨 수동 로테이션 제거 — 단일 auto 호출로 순정이 알아서 최적 클라 선택 + EJS 솔버 작동
    # PO token 필요 시(age-gate/봇체크) 동일 호출에 token만 주입

    @staticmethod
    def _is_bot_block(ex):
        """YouTube 봇 체크/JS 챌린지 실패 판별 — 클라이언트 회전 대상 여부.

        [주의] 회전 중간 클라이언트(ios 등 쿠키 미지원 스킵)의 2차 오류인
        "No video formats found" / "Requested format is not available"도
        bot-block에서 파생된 것이므로 회전을 계속해야 한다. 이를 포함하지
        않으면 회전이 중간에 끊겨 마지막 폴백이 시도조차 되지 않는다.

        [B4] 마커는 `log_error.classify_bot_block` 단일 출처에 위임한다.
        """
        from minint.foundation.diagnostics.error_log_handler import classify_bot_block
        return classify_bot_block(ex)

    def _extract_youtube(self, url):
        # yt-dlp progress_hook → 무페이로드 하트비트 (뷰 워치독 수명 연장)
        def _progress_hook(d):
            if d.get("status"):
                self.activity.emit()

        """yt-dlp 추출 — extract_flat='in_playlist' 고정, 클라이언트 미지정.

        [v3.13.0 순정 위임] `flat`/`lazy_flat` 인자를 제거했다. 프로덕션
        호출부는 `flat=True` 하나였고 설정에도 선택지가 없다 — 사용자가 고를
        수 없는 내부 분기였다. (초기 분석은 playlist 개수만 가볍게 세는 것이
        목적이고, 개별 영상 추출은 다운로드 개시 때 순차 진행된다.)

        [왜 'in_playlist'인가 — 실측 2026-09-28, 같은 URL 3조합 대조]
          extract_flat=True         + watch?v=…&list=…
              → _type='url', entries 없음 (0개로 표시) ❌
          extract_flat='in_playlist'+ 같은 URL
              → _type='playlist', entries=11 ✅
          extract_flat=False        + 같은 URL
              → _type='playlist', entries=11 ✅ (단, playlist면 40초 소요)
          불리언 flat는 playlist 파서를 통째로 건너뛰고, 그래서 위와 같이
          'watch + list' URL을 단일 영상으로 강등시킨다. 2회차가 `flat=False`
          를 쓰던 것은 playlist일 때 40초 탐색 비용을 **지불하지 않기
          위해서**였고, 그 조건(2회차)이 사라졌다.
        """
        base = {
            "logger": self.logger,
            "skip_download": True,
            # [가드] updater.py의 socket.setdefaulttimeout(2) 전역값이 새 소켓에
            # 적용되는 것 대비 — 명시 타임아웃으로 안전하게 오버라이드.
            "socket_timeout": 30,
            # playlist는 평탄화해 항목 수만 세고(빠름), 단일 영상은 풀 추출.
            "extract_flat": "in_playlist",
            "noplaylist": False,
        }

        # [순정 위임] 클라이언트를 지정하지 않는다 — yt-dlp 순정이 고른다.
        self.activity.emit()
        ydl_opts = dict(base)
        ydl_opts["progress_hooks"] = [_progress_hook]
        _apply_cookie_opts(ydl_opts, self.cfg)
        if not self.deep:
            _apply_light_analysis_opts(ydl_opts)
        _apply_ffmpeg_opts(ydl_opts)
        _apply_ejs_opts(ydl_opts)

        # [F3] PO 토큰 직접 주입 폐지 — 필요 시점은 yt-dlp의 POT 프레임워크가
        # 판단해 수급 플러그인에 요청한다(ADR-008). 앱의 클라이언트 추측
        # (`web` vs `web_embedded`)이 순정 폴백을 덮어쓰던 결함 해소.

        # [P3-15b] `YoutubeDL(opts).extract_info(url, download=False)` →
        # 바이너리 subprocess 한 번. `ydl_opts`는 표에 있는 것만 CLI로 옮겨
        # yt-dlp에 위임한다(재현하지 않는다).
        try:
            info = ytdlp_runner.extract_info(url, ydl_opts)
        except Exception as ex:
            # [라이브 폴백] 경량 스킵(hls/dash 제외)이 24시간 라이브 같은
            # "매니페스트만 있는" 영상의 포맷을 전멸시킨다 ("No video formats").
            # URL로 라이브를 미리 알 수 없으니(watch?v= 형태) 실패로 판단한다:
            # NO_FORMATS + 스킵 적용 중이면 스킵을 풀고 딱 한 번 재시도.
            # 그 외 에러는 그대로 올려 heal·분류가 처리한다 (재시도 남발 금지).
            yt_args = ydl_opts.get("extractor_args", {}).get("youtube", {})
            skipped = [s for s in (yt_args.get("skip") or []) if s in ("hls", "dash")]
            if skipped and log_error.classify(clean_ansi(str(ex))).code is log_error.ErrorCode.NO_FORMATS:
                from minint.foundation.diagnostics.raw_log_handler import log_f12_net
                log_f12_net("[analyze] manifest-skip hid all formats — retrying with manifests (live?)")
                yt_args["skip"] = [s for s in (yt_args.get("skip") or []) if s not in ("hls", "dash")]
                info = ytdlp_runner.extract_info(url, ydl_opts)
            else:
                raise
        # [v3.13.0] client_used 삭제 — 이 필드는 항상 "auto"였고 아무 정보도
        # 담지 못했다. yt-dlp 순정은 실제로 쓴 클라이언트를 extractor_args에
        # **기록하지 않는다**(info의 client/player 키도 비어 있음 — 실측).
        # CLI는 `[youtube] Extracting URL: … with <client>` 로그로만 찍는다.
        # 그 값을 앱이 받아 다운스트림에 흘려보내도 "auto"가 그대로 돌아올
        # 뿐이고, 순정 위임 시대에는 강제 클라이언트가 폴백 체인을 덮어써
        # 해가 된다.
        # (예외를 삼키지 않고 그대로 상승 — 호출자 run()의 원인 분류가 처리)
        return info

    def _extract_with_repair(self, url):
        """Retry extraction once after a centrally approved dependency repair."""
        try:
            return self._extract_youtube(url)
        except Exception as error:  # noqa: BLE001 — 전수 분류는 heal·호출부가 담당
            from minint.foundation.diagnostics.raw_log_handler import log_f12_net

            # [D3] 재수급 무음 해소 — 개시/마감 F12 1줄씩. log_func=None이라
            # 수급 자체는 조용하고, 여기 개시·마감만 추적 가능하게 남긴다.
            log_f12_net(f"[repair] heal before retry: {type(error).__name__}")
            def _repair(fault: RuntimeFault) -> bool:
                from minint.infra.provisioning.bridge import (
                    provision_all_sync,
                    provision_component_sync,
                )

                if fault.component:
                    result = provision_component_sync(
                        fault.component,
                        log_func=None,
                        force=True,
                    )
                    return result is None or bool(getattr(result, "success", False))
                results = provision_all_sync(log_func=None, stale_only=True)
                return bool(results) and all(
                    bool(getattr(result, "success", False)) for result in results
                )

            interceptor = RuntimeFaultInterceptor(
                lambda fault: self._dependency_orchestrator.handle_runtime_fault(
                    fault, _repair
                )
            )
            try:
                self.heal_started.emit("deps")
                if not interceptor.intercept(error):
                    raise
            finally:
                try:
                    self.heal_finished.emit()
                except Exception:  # noqa: BLE001, S110 — 종료 신호 실패 무시
                    logger.debug("noqa: BLE001, S110 — 종료 신호 실패 무시", exc_info=True)
                    pass
            log_f12_net("[repair] retrying extraction after heal")
            return self._extract_youtube(url)

    def _expand_one_playlist(self, url):
        """플리 1개 flat 전개 — 빈 목록은 정상 응답(0곡)이다.

        [T-14] 실패는 예외로 올린다 — 호출부(work)가 항목 귀속·코드 기록·
        재시도 수집을 한곳에서 한다. 종전 삼킴(`except: []`)은 정당 빈 플리와
        실패를 구분 못 했다.
        """
        opts = {"extract_flat": True, "skip_download": True,
                "noplaylist": False, "socket_timeout": 30}
        _apply_cookie_opts(opts, self.cfg)
        _apply_light_analysis_opts(opts)
        info = self._probe_one(url, opts)
        return [
            {"title": v.get("title"),
             "duration": v.get("duration"),
             "uploader": v.get("uploader"),
             "channel": v.get("channel") or v.get("channel_id"),
             "url": v.get("url") or v.get("webpage_url")}
            for v in ((info or {}).get("entries") or [])
            if v and (v.get("url") or v.get("webpage_url"))]

    def _probe_one_duration(self, entry) -> None:
        """비디오 1건 duration 채우기 — 제자리 기록, 실패 시 미상 (결정 18).

        probe 응답에 자막 목록이 같이 오므로 유무만 기록한다 (추가 요청
        없음) — 다운로드時 오프라인 치유 판정용 (있는はず인데 파일에
        없으면 재수급, 없으면 스킵 확정).
        """
        url = entry.get("url") or entry.get("webpage_url")
        if not url:
            return
        try:
            opts = {"skip_download": True, "socket_timeout": 10,
                    "no_warnings": True, "retries": 1,
                    "extractor_retries": 1}
            _apply_cookie_opts(opts, self.cfg)
            info = self._probe_one(url, opts)
            dur = (info or {}).get("duration")
            if isinstance(dur, (int, float)):
                entry["duration"] = dur
            try:
                subs = (info or {}).get("subtitles") or {}
                entry["has_subs"] = bool(subs)
                entry["has_live_chat"] = "live_chat" in subs
            except Exception:  # noqa: BLE001, S110 — 자막 기록 실패 무시
                logger.debug("noqa: BLE001, S110 — 자막 기록 실패 무시", exc_info=True)
                pass
            # [T-2 S1] live 표식 — 배치 실행 제외 판정용. 추가 요청 없음
            # (probe 응답 재사용). 판정은 resolve_live_state 단일 출처.
            # S2가 `live_state == "live"`만 제외한다. 미표식=제외 안 됨.
            # [게이트 표식] 접근 표식도 같이 기록 — MEMBERSHIP·ADULT 토큰용.
            # 원문 그대로 (분류는 표시층 몫). 활성 유지 (받을 길 있음).
            try:
                from minint.pipeline.classifier_service import ItemClassifier

                entry["live_state"] = ItemClassifier.resolve_live_state(info or {})
                _av = (info or {}).get("availability")
                if isinstance(_av, str) and _av.strip():
                    entry["availability"] = _av.strip().lower()
                _al = (info or {}).get("age_limit")
                if isinstance(_al, (int, float)) and _al > 0:
                    entry["age_limit"] = _al
            except Exception:  # noqa: BLE001, S110 — 표식 실패 시 미표식
                logger.debug("noqa: BLE001, S110 — 표식 실패 시 미표식", exc_info=True)
                pass
            _clear_error_code(entry)
        except Exception as ex:  # 코드 기록 후 상위로 (재시도 수집)
            _record_error_code(entry, ex)
            raise

    def _enrich_entries(self, entries, slot_id=None, verb="analyzing..."):
        """통합 enrich — 전개+backfill 병렬 + 통합 `(n/N)` 틱.

        [병렬] 4 workers. yt-dlp 인스턴스는 호출마다 생성이라 공유 상태
        없음. 순서는 jobs 제출 순서와 무관 — 매핑은 url/entry 참조로.
        [취소] 작업 시작 전 + 완료 대기 중 체크. 최대 지연 = probe 1회.
        [실패] 항목별 격리 — 전체 중단 금지 (결정 18).
        [재사용] TXT 드라이버가 슬롯·동사만 바꿔 공용한다. 기본값은
        분석 경로와 동일 (기존 호출·테스트 불변).
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        jobs = []
        for e in entries:
            url = e.get("url") or e.get("webpage_url")
            if not url:
                continue
            if str(e.get("ie_key") or "") == "YoutubeTab":
                # [P9] 플리는 단일 duration이 없다 — 전개만 (통째 probe 금지).
                jobs.append(("expand", url))
            elif not isinstance(e.get("duration"), (int, float)):
                jobs.append(("probe", e))
            else:
                # [전수 분모] 길이 확정행도 즉시 완료 1틱 — 다중은 전행 n/m.
                jobs.append(("instant", e))
        if not jobs:
            return {}
        total = len(jobs)
        # [좀비 침묵] 시작 전 취소됐으면 (0/N)도 내지 않는다 (report 가드와 짝).
        if bool(getattr(self, "_canceled", False)):
            return {}

        def _tick(n: int, m: int, failed: int = 0, tick_verb: str | None = None):
            """enrich 틱 1줄 — n/m 구조 운반 + 워커 경과초 공존 조립."""
            try:
                import time as _time

                _t0 = getattr(self, "_tick_t0", None)
                _secs = int(_time.monotonic() - _t0) if _t0 is not None else None
            except Exception:  # noqa: BLE001 — 시각 실패 시 n/m만
                _secs = None
            _ev = log_emitter.emit_event(
                "ANAL", "RUN", "YT",
                log_emitter.analysis_tick_msg(n, m, _secs, tick_verb or verb,
                                              failed),
                is_status=True)
            _ev.progress_n = n
            _ev.progress_m = m
            return _ev

        def _emit(ev) -> None:
            raw_log.raw(
                "analyze", ev,
                component_id=slot_id or ANALYSIS_PROGRESS_ID,
                is_progress=True,
            )

        # [n/M 선행] 첫 probe 완료 전에도 분모를 보여준다.
        _emit(_tick(0, total))
        out: dict = {}
        lock = threading.Lock()
        state = {"n": 0}
        # 미해결 ref 수집 — 1회 재시도 패스 대상. (kind, ref) 그대로.
        # probe: 길이도 live 표식도 못 얻은 행. expand: [] (빈 플리·실패
        # 구분 불가 — 정당 빈 플리도 1회 더 전개한다. 상한 1패스라 유한).
        failed_refs: list = []

        def canceled():
            return bool(getattr(self, "_canceled", False)) or self.isInterruptionRequested()

        def _entry_of(url):
            """전개 url → 원 entries dict (코드 귀속용)."""
            try:
                for _e in entries:
                    if not isinstance(_e, dict):
                        continue
                    if (_e.get("url") or _e.get("webpage_url")) == url:
                        return _e
            except Exception:  # noqa: BLE001, S110 — 조회 실패 시 없음
                logger.debug("noqa: BLE001, S110 — 조회 실패 시 없음", exc_info=True)
                pass
            return None

        def _run_jobs(jobs, total, pass_verb):
            def report(resolved: bool = True):
                # [좀비 침묵] 취소 후 완료되는 비행 중 작업은 틱을 내지 않는다.
                # 연타 취소→재입력 시 옛 워커의 늦은 틱이 새 세션 줄에 끼어
                # 상태 블록 bookkeeping을 어긋나게 했다 (옛 위치 고착 실측).
                if canceled():
                    return
                # 하트비트는 완료 여분과 무관 — 살아있음만 알린다.
                try:
                    self.activity.emit()
                except Exception:  # noqa: BLE001, S110 — 시그널 실패 무시
                    logger.debug("noqa: BLE001, S110 — 시그널 실패 무시", exc_info=True)
                    pass
                # 틱은 해결된 것만 — 미해결은 카운터를 안 올린다.
                # 전개 []는 답(0곡)이라 틱, probe 무응답은 activity만.
                if not resolved:
                    return
                with lock:
                    state["n"] += 1
                    n = state["n"]
                    fails = len(failed_refs)
                _emit(_tick(n, total, fails, pass_verb))

            def work(kind, ref):
                if canceled():
                    return
                try:
                    if kind == "expand":
                        out[ref] = self._expand_one_playlist(ref)
                        if out[ref] == []:
                            with lock:
                                failed_refs.append((kind, ref))
                            _clear_error_code(_entry_of(ref))
                        else:
                            _clear_error_code(_entry_of(ref))
                        report(True)
                    elif kind == "instant":
                        pass  # 길이 확정 — 네트워크 없이 완료 틱만.
                        report(True)
                    else:
                        self._probe_one_duration(ref)
                        if ("duration" not in ref
                                and ref.get("live_state") != "live"):
                            with lock:
                                failed_refs.append((kind, ref))
                            report(False)
                        else:
                            report(True)
                except Exception as ex:  # noqa: BLE001 — 항목별 격리 + 코드 기록
                    with lock:
                        failed_refs.append((kind, ref))
                    if kind == "expand":
                        # probe는 자가 기록 후 상승 — 전개분만 여기서 귀속.
                        _record_error_code(_entry_of(ref), ex)
                    report(False)

            with ThreadPoolExecutor(max_workers=4,
                                    thread_name_prefix="enrich") as ex:
                futs = [ex.submit(work, kind, ref) for kind, ref in jobs]
                for fut in as_completed(futs):
                    if canceled():
                        ex.shutdown(wait=False, cancel_futures=True)
                        break
                    try:
                        fut.result()
                    except Exception:  # noqa: BLE001, S110 — 항목별 격리
                        logger.debug("noqa: BLE001, S110 — 항목별 격리", exc_info=True)
                        pass

        _run_jobs(jobs, total, verb)
        # [패스 확정줄] 미해결이 있으면 해결수/전체+실패수를 확정으로 찍는다 —
        # 진행 중 틱의 토큰은 순서 경쟁이라 최종 진실 보장이 안 된다.
        if failed_refs and not canceled():
            with lock:
                _emit(_tick(state["n"], total, len(failed_refs), verb))
        # [실패분 1패스] 미해결만 분모로 recount. 정당 빈 플리도 1회 포함.
        # 2회차도 미해결이면 미상으로 확정 (무한 재시도 금지).
        if failed_refs and not canceled():
            _retry_jobs = list(failed_refs)
            failed_refs.clear()
            state["n"] = 0
            _emit(_tick(0, len(_retry_jobs), 0, "retrying..."))
            _run_jobs(_retry_jobs, len(_retry_jobs), "retrying...")
            if failed_refs and not canceled():
                with lock:
                    _emit(_tick(state["n"], len(_retry_jobs),
                                len(failed_refs), "retrying..."))
            # [도달 불가 표식] 2회 실패분은 목록에 남기고 표시만 고정한다
            # (live 고정-비활성과 동일 렌더). 성공은 세션 완주 기준이라
            # 죽은 행이 있어도 세션은 성공이다. 원인 분류는 안 한다 —
            # "2회 시도 실패"라는 사실만으로 충분하다.
            for _kind, _ref in _retry_jobs:
                try:
                    if _kind == "probe" and isinstance(_ref, dict):
                        if ("duration" not in _ref
                                and _ref.get("live_state") != "live"):
                            _ref["unreachable"] = True
                    elif _kind == "expand" and out.get(_ref) == []:
                        for _e in entries:
                            if not isinstance(_e, dict):
                                continue
                            if (_e.get("url") or _e.get("webpage_url")) == _ref:
                                _e["unreachable"] = True
                                break
                except Exception:  # noqa: BLE001, S110 — 표식 실패 무시
                    logger.debug("noqa: BLE001, S110 — 표식 실패 무시", exc_info=True)
                    pass
        return out

    @staticmethod
    def _probe_one(url, opts, secs=30):
        """단일 probe 벽시계 — 무한 대기를 유한으로 (hang→미상).

        socket_timeout·retries를 뚫는 대기(POT 대기 등)에 대비한 최후방벽.
        시간 초과 스레드는 daemon이라 프로세스 종료를 막지 않는다.
        """
        try:
            opts = dict(opts or {})
            # [F12 누락 방지] logger 없이 in-process 추출하면 yt-dlp이
            # 터미널에 직접 찍는다. 호출마다 새 브리지 (버퍼 공유 금지).
            if not opts.get("logger"):
                opts["logger"] = YtLoggerBridge()
        except Exception:  # noqa: BLE001, S110 — 브리지 주입 실패 시 기존 동작
            logger.debug("noqa: BLE001, S110 — 브리지 주입 실패 시 기존 동작", exc_info=True)
            pass
        box: dict = {}

        def _run():
            try:
                box["info"] = ytdlp_runner.extract_info(url, opts)
            except Exception as e:  # noqa: BLE001 — 호출부에서 미상 처리
                box["err"] = e

        t = threading.Thread(target=_run, daemon=True)
        t.start()
        t.join(timeout=max(1.0, float(secs)))
        if t.is_alive():
            return None
        if "err" in box:
            raise box["err"]
        return box.get("info")

    def run(self):
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        raw_log.raw("analyze", f"--- [format analysis start] {self.target_url} ---")
        # 분석 시작 통보 — 뷰 워치독 수명 연장
        self.activity.emit()
        # [틱 기준시] enrich 공존 틱의 경과초 기준 — run 기동 ≈ 분석 시작.
        try:
            import time as _time

            self._tick_t0 = _time.monotonic()
        except Exception:  # noqa: BLE001 — 시각 실패 시 n/m만
            self._tick_t0 = None

        # [시스템 목록 차단 — 네트워크 전] LL/WL은 사적 맥락이라 단독
        # 폴백 없이 거부한다. detail 없음 = 앱 책임, F12 원문 없음.
        # 단일 진입(run_analysis)은 카드 이전에 막고, 여긴 배치·직접
        # 스폰 경로의 문지기다. 발행은 기존 AnalyzeError 단일 경로.
        try:
            from minint.core.url_normalizer import system_blocked_list as _blocked
            _bl = _blocked(self.target_url)
        except Exception:  # noqa: BLE001 — 판정 실패 시 기존 흐름
            _bl = ""
        if _bl:
            _code = (log_error.ErrorCode.LIKED_LIST if _bl == "LL"
                     else log_error.ErrorCode.WATCH_LATER)
            self.error_occurred.emit(log_error.AnalysisError(_code, ""))
            return

        try:
            m_clip = re.search(r"chzzk\.naver\.com/clips?/", self.target_url)
            m_vod = re.search(r"chzzk\.naver\.com/video/(\d+)", self.target_url)
            m_live = re.search(r"chzzk\.naver\.com/live/", self.target_url)
            if m_clip or m_vod or m_live:
                # 콘텐츠 타입 감지
                content_type = "CLIP" if m_clip else ("LIVE" if m_live else "VOD")
                
                ch_info = (
                    analyze_chzzk_clip_api(self.target_url)
                    if m_clip
                    else (analyze_chzzk_live_api(self.target_url) if m_live
                          else analyze_chzzk_vod_api(self.target_url))
                )
                video_rows = []
                audio_rows = []
                _derived_a = []
                for fmt in ch_info.get("formats", []):
                    vcodec = fmt.get("vcodec", "")
                    acodec = fmt.get("acodec", "")
                    # [A-3 실측] "none" 문자열은 없음이다 — truthy지만 스트림 없음.
                    # 오디오 전용 진입(vcodec none)이 비디오로 오판하면
                    # 진짜 오디오행이 묻힌다.
                    has_v = bool(vcodec) and str(vcodec).lower() != "none"
                    has_a = bool(acodec) and str(acodec).lower() != "none"
                    base = {
                        "id": fmt.get("id"),
                        "height": fmt.get("height") or 0,
                        "fps": fmt.get("fps", 0),
                        "vcodec": vcodec,
                        "acodec": acodec,
                        "bitrate": fmt.get("bitrate", 0),
                        "tbr": fmt.get("bitrate", 0),
                        # [E4] 오디오 샘플레이트 — 카드 재설계 입력.
                        "asr": int(fmt.get("asr") or 0),
                        # [U12] 결합표 열 입력 — API가 주는 ext/proto 통과.
                        "ext": fmt.get("ext") or "mp4",
                        "protocol": fmt.get("protocol") or "https",
                    }
                    if has_v:
                        video_rows.append({
                            **base,
                            "label": format_dropdown_label(
                                {
                                    "ext": base["ext"],
                                    "height": fmt.get("height"),
                                    "fps": fmt.get("fps") or None,
                                    "tbr": fmt.get("bitrate"),
                                    "protocol": base["protocol"],
                                    "vcodec": vcodec,
                                    "acodec": "",
                                },
                                content_type,
                            ),
                        })
                    if has_a:
                        a_row = {
                            **base,
                            "label": format_dropdown_label(
                                {
                                    "ext": "m4a",
                                    "tbr": fmt.get("bitrate"),
                                    "protocol": "https",
                                    "vcodec": "none",
                                    "acodec": acodec,
                                },
                                content_type,
                            ),
                        }
                    if has_a and not has_v:
                        # 오디오 전용 소스만 bitrate가 오디오 것이다.
                        a_row["abr"] = fmt.get("abr", fmt.get("bitrate", 0))
                        audio_rows.append(a_row)
                    elif has_a:
                        # [A-3] 합성(muxed) 진입의 오디오 파생 — 같은 id로
                        # 같은 파일에 닿고 오디오 facet만 carrying한다.
                        # 진짜 오디오행이 있으면 묻어둔다 (단일 트랙 우선).
                        a_row["abr"] = int(fmt.get("abr") or 0)
                        a_row["tbr"] = 0
                        a_row["bitrate"] = 0
                        # [표시 게이트] 합성 파생 표시 — 일반 모드 표시는
                        # 결합표로 (폭 예산·진실). 오디오 모드에서만 목록화.
                        a_row["muxed_src"] = True
                        _derived_a.append(a_row)
                # [단일 트랙 우선] 진짜 오디오행이 있으면 파생은 버린다 —
                # 같은 파일 가리키는 중복 선택지가 된다.
                if not audio_rows:
                    audio_rows = _derived_a
                if not video_rows and not audio_rows:
                    # [v3.13.0 BUG-8/27] 원인별로 **분류된 사건**을 보낸다.
                    # 이전엔 사람이 읽을 문장("broadcast ended (CLOSE) - …")을
                    # 보내고 뷰가 그 문자열을 다시 읽어 POT 재시도 여부를
                    # 판정했다(§12-48 위반). 이제 분류는 발행 시점에 끝난다.
                    #
                    # [왜 구분해야 하는가] 원인이 다르면 대응도 다르다.
                    #   종료(CLOSE) → 다시 방송되면 재분석, 쿠키로 안 된다
                    #   API 실패     → 네트워크/일시적 오류, 재시도 가능
                    #   그 외        → 실제로 쿠키/멤버십 문제
                    # 하나로 뭉뚱그리면 사용자가 쿠키를 넣어도 해결이 안 된다.
                    live_status = ch_info.get("live_status")
                    if live_status and live_status != "PROGRESS":
                        self.error_occurred.emit(log_error.AnalysisError(
                            log_error.ErrorCode.BROADCAST_ENDED,
                            f"live_status={live_status}"))
                    else:
                        self.error_occurred.emit(log_error.AnalysisError(
                            log_error.ErrorCode.AUTH_EXPIRED,
                            "chzzk stream fail (cookie)"))
                    return
                self.result_ready.emit(
                    {"info": ch_info,
                     "variants": variants_from_lists(video_rows, audio_rows),
                     "is_chzzk": True}
                )
            else:
                # [v3.13.0 BUG-26] 채널/재생목록 판정을 URL 정규식에서
                # **yt-dlp 플래그**로 옮긴다.
                #
                # [근본 — 실측 2026-09-28]
                #   이전: is_playlist = ("playlist?list=" in url) or ("list=" in url)
                #         is_channel  = any(k in url for k in ["/@", "/channel/", …])
                #   URL 정규식은 근거가 아니라 추측이다. playlist.py:29 처럼
                #   탭 이름을 열거하는 순간 다음 탭에서 깨진다.
                #
                # [新] 평탄화 여부도 URL이 아니라 _type 플래그로 결정한다.
                #   _type == 'playlist' → 채널 탭 / 재생목록 (평탄화 필요)
                #   그 외              → 단일 영상
                #
                # [BUG-27] 평탄화 시 extract_flat는 불리언이어야 한다.
                #   실측(15링크):
                #     extract_flat=True       + watch?v=…&list=…
                #         → _type='url',  entries 없음 (0개로 표시됨)
                #     extract_flat='in_playlist'
                #         → _type='playlist', entries=11  ✅
                #     extract_flat=False
                #         → _type='playlist', entries=11  ✅
                #   불리언 flat는 playlist 파서를 통째로 건너뛰어
                #   'watch + list' URL을 단일 영상으로 강등시킨다.
                # [PERF v3.13.0] 단일 영상은 이 1회 호출로 끝난다 — 2회차를
                # 제거했다(네트워크 왕복 1회분 ≈ 1.0~2.6s 절감).
                #
                # [왜 1회로 충분한가 — 실측 2026-09-28, 5개 URL 대조]
                #   단일 영상 5건( watch / shorts / youtu.be / 서로 다른 2视频)
                #   전부 1회차와 2회차의 **표시 필드가 완전히 동일**했다:
                #     포맷 36개 동일, height/fps/vcodec/acodec/ext/tbr/abr
                #     필드 차이 0건, title/channel/duration/media_type/
                #     live_status/thumbnail/uploader 전부 동일.
                #   이건 '충분하다'가 아니라 **완전히 같다**는 뜻이다.
                #
                # [통제 실험 — 왜 확신하는가]
                #   처음엔 "1회차가 포맷 22개, 2회차가 23개(360p 누락)"라
                #   보고 1회차를 범인으로 지목했다. **틀렸다.** 같은 설정을
                #   4회 반복한 결과 1회차는 36/36/36/36(안정), 2회차는
                #   36/36/36/**37**(불안정)이었다. 설정 차이였다면 매번
                #   달라야 한다 — 즉 그 차이는 YouTube 응답 변동 노이즈였고,
                #   오히려 **현행 2회차 쪽이 더 흔들린다.**
                #
                # [extract_flat='in_playlist' 은 여기서 건드리지 않는다]
                #   이 값이 playlist를 40초에서 0.7초로 만든다(실측):
                #     extract_flat=False        → playlist 40,090ms
                #     extract_flat='in_playlist'→ playlist    729ms
                #   불리언 flat는 playlist 파서를 통째로 건너뛰고, 그래서
                #   40초가 나온다. 2회차가 `flat=False`을 쓰던 것은 이
                #   탐색 비용을 **playlist가 아닐 때만** 지불하기 위해서였다.
                info = self._extract_with_repair(self.target_url)
                _t = str(info.get("_type") or "")

                # [FEED 게이트 — BUG-26 후속] 추출 결과로 판정한다 (URL 추측 금지).
                # 홈페이지·추천피드는 _type=playlist + YoutubeTab 추출기로
                # 360건이 쏟아진다 — 받을 수 있는 콘텐츠가 아니라 분석을
                # 여기서 끝낸다 (INVALID_URL, detail에 추출 정체 보존).
                # 채널 탭(/videos 등)은 title이 채널명이라 통과한다.
                if _is_feed_tab(info):
                    self.error_occurred.emit(log_error.AnalysisError(
                        log_error.ErrorCode.INVALID_URL,
                        f"feed tab not downloadable (extractor=YoutubeTab title={info.get('title')})"))
                    return

                if _t == "playlist":
                    entries = [e for e in (info.get("entries") or []) if e]
                    # [P1] duration 없는 항목 backfill — (n/N) 진척 + 취소 체크.
                    # 중단 시 부분 채움 그대로 반환하고 결과는 발행하지 않는다.
                    expanded = self._enrich_entries(entries)
                    if getattr(self, "_canceled", False) or self.isInterruptionRequested():
                        return
                    title = info.get("title") or "playlist/channel"
                    # [BUG-28] 개수 단위를 명시한다.
                    #   실측: entries[i]['ie_key'] 가 곡/목록을 알려준다.
                    #     'Youtube'    → 곡 (동영상·쇼츠)   : ie_key='Youtube'
                    #     'YoutubeTab' → 목록 (앨범·재생목록) : ie_key='YoutubeTab'
                    #   @releases(43) / @playlists(9) 는 곡이 아니라
                    #   앨범·재생목록의 개수다. "43 videos"로 표시하면 거짓말이다.
                    tracks = [e for e in entries
                              if str(e.get("ie_key") or "") == "Youtube"]
                    lists = [e for e in entries
                             if str(e.get("ie_key") or "") == "YoutubeTab"]
                    if lists and not tracks:
                        count = len(lists)
                        unit = "playlists"     # 앨범/재생목록 목록
                    else:
                        count = len(entries)
                        unit = "videos"
                    self.result_ready.emit({
                        "is_playlist": True,
                        "title": title,
                        "count": count,
                        "count_unit": unit,
                        **_summarize_playlist_entries(entries, expanded),
                        "entries": [
                            {"title": e.get("title"),
                             "ie_key": e.get("ie_key"),
                             "duration": e.get("duration"),
                             "uploader": e.get("uploader"),
                             "channel": e.get("channel"),
                             "has_subs": e.get("has_subs"),
                             "has_live_chat": e.get("has_live_chat"),
                             # [T-2] enrich 표식 운반 — ENTRY 고정-비활성 판정용.
                             "live_state": e.get("live_state"),
                             "unreachable": bool(e.get("unreachable")),
                             # [T-14] 실패 코드 운반 — PRIVATE/N/A 표시용.
                             "error_code": e.get("error_code") or "",
                             "url": e.get("url") or e.get("webpage_url")}
                            for e in entries
                        ],
                        "variants": [],
                        "expanded": expanded,
                        "total_videos": (
                            len([e for e in entries
                                 if str(e.get("ie_key") or "") != "YoutubeTab"])
                            + sum(len(v) for v in expanded.values())),
                    })
                    return

                # [PERF v3.13.0] 2회차 `self._extract_youtube(flat=False)` 제거.
                # 위 1회차 결과가 이미 단일 영상의 완전한 info다(실측 동일).
                # 1회차에서 playlist로 판정되면 위에서 return했으므로 여기
                # 도달하는 info는 항상 단일 영상이다 — `info['entries'][0]`
                # 접기도 playlist에서만 필요한 코드라 지금 죽은 코드다.
                if info:
                    # [C-5] 빈 배열 가드 — `"entries": []`에서 [0]은 IndexError.
                    if info.get("entries"):
                        info = info["entries"][0]
                    
                    # 콘텐츠 타입 감지 (URL + 메타데이터)
                    content_type = detect_content_type(self.target_url, info)

                    # [순수 변환] V/A 분할·정렬·유지는 위 헬퍼가 소유한다.
                    video_rows, audio_rows = _split_youtube_av(
                        info.get("formats", []), content_type)

                    self.result_ready.emit(
                        {
                            "info": info,
                            "variants": variants_from_lists(video_rows, audio_rows),
                            "is_chzzk": False,
                        }
                    )
                else:
                    self.error_occurred.emit(log_error.AnalysisError(
                        log_error.ErrorCode.NO_FORMATS, "media info: no streams"))
        except Exception as ex:  # noqa: BLE001 — 분석 실패는 원인 분류 후 error_occurred 발행
            # [v3.13.0 BUG-27] 문자열 분기 4개 → 분류 1회.
            #
            # [근본] 이전엔 여기서 `"… in ex_str"`로 4번 갈라 문장을 만들고,
            # 뷰의 _needs_pot_retry()가 **그 문장을 다시 읽어** POT 재시도
            # 여부를 판정했다. 표기가 바뀌면 판정이 조용히 깨지는 구조였다
            # (§12-48). 이제 예외를 보고 여기서 분류를 끝내고,
            # 소비자는 ErrorCode만 읽는다.
            #
            # [예외 타입 우선] ChzzkAuthError는 타입이 알려 주는데 문자열을
            # 뒤지면 "cookie"가 탐지 흐름에서 프롬프트를 가려 못 찾는 결함이
            # 있었다. 타입을 먼저 본다.
            if isinstance(ex, ChzzkAuthError):
                err = log_error.AnalysisError(
                    log_error.ErrorCode.AUTH_EXPIRED, str(ex))
            else:
                err = log_error.classify(clean_ansi(str(ex)))
            # [F12] 원문은 보존한다(§12-47 F12 = 원문 창고). TUI는 요약만.
            self.error_occurred.emit(err)
