### analyzer.py - URL 분석 백그라운드 스레드
"""yt-dlp URL 분석 전용 워커 (AnalyzeWorker).

- 경량(매니페스트 미열거)/딥(매니페스트 열거) 분석 모드 지원.
- tv → web_safari 플레이어 클라이언트 순차 폴백 등 추출 우회 로직 보유.
- [계층] L1 Worker Thread — controller에서 직접 생성, log_full 시그널은
  log_console 경유로 View에 전달.
"""
import copy
import re
from typing import ClassVar

# [P3-15b] `yt_dlp` 패키지 임베드를 **바이너리 subprocess로** 교체했다.
# 판정 대상(`MIRROR_REGISTRY`의 yt-dlp 바이너리)과 실행 대상이 같아진다.
# 계약: infra/ytdlp_runner.py — A형 분석(--dump-single-json) / B형 다운로드
# / C형 쿠키. 오류는 ErrorCode로 정규화된다(문자열 추측 금지).
from minint.infra.ytdlp import runner_service as ytdlp_runner

# 테스트 및 모듈 호환성을 위한 별칭 — 타입/테스트가 `YoutubeDL`을 참조한다.
# [주의] 이 이름은 더 이상 yt_dlp.YoutubeDL이 **아니다.** 남겨둔 이유는
# 호출부가 아직 전환 전이기 때문이며, P3-15b 완료를 RED가 증명한다.
YoutubeDL = ytdlp_runner.extract_info

# [플러그인 기생 차단 — 여전히 필요]
# 구 getpot bgutil 플러그인(venv pip + %APPDATA% 잔재)이 모든 추출에
# 자동 로딩되어 자체 deno PO 생성을 돌려 분석 스톨과 "page needs to be
# reloaded" 실패를 유발했다. 바이너리로 전환한 뒤에는 플러그인 로딩 경로가
# exe 옆 `yt-dlp-plugins/`로 한정되므로(ADR-008) 여기에 별도 설정이
# 필요 없다. [TODO] P3-15d에서 exe 옆 경로로 배선한다.

from PySide6.QtCore import QThread, Signal

from minint.core.chzzk_client import (
    ChzzkAuthError,
    analyze_chzzk_clip_api,
    analyze_chzzk_live_api,
    analyze_chzzk_vod_api,
)
from minint.core.client_opts import (
    _apply_cookie_opts,
    _apply_ejs_opts,
    _apply_ffmpeg_opts,
    _apply_light_analysis_opts,
    _apply_pot_opts,
    _dedupe_by_label,
)
from minint.core.content_type import detect_content_type
from minint.core.diagnostics import error_log_handler as log_error
from minint.core.media import (
    format_dropdown_label,
    get_audio_codec_rank,
    get_video_codec_rank,
)
from minint.core.text_parser import clean_ansi
from minint.infra.po_client import extract_video_id
from minint.infra.provisioning.orchestrator import DependencyOrchestrator
from minint.infra.ytdlp.logger_bridge import YtLoggerBridge
from minint.pipeline.fault_interceptor import RuntimeFault, RuntimeFaultInterceptor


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

    def __init__(self, target_url, cfg, deep=False):
        super().__init__()
        self.target_url = target_url
        self.cfg = copy.deepcopy(cfg) if isinstance(cfg, dict) else cfg
        self.deep = bool(deep)  # True → 매니페스트 열거 포함(포맷 직접 고르기). False → 경량(기본)
        self.logger = YtLoggerBridge()
        self._dependency_orchestrator = DependencyOrchestrator()

    # [순정 위임] yt-dlp 순정 클라이언트 로테이션 완전 위임 (web_embedded → tv_downgraded → web_safari → mweb → tv...)
    # 앱 레벨 수동 로테이션 제거 — 단일 auto 호출로 순정이 알아서 최적 클라 선택 + EJS 솔버 작동
    # PO token 필요 시(age-gate/봇체크) 동일 호출에 token만 주입
    # RUF012: 테스트가 `_RETRY_CLIENTS == []` 계약을 단언하므로 유지 —
    # 추후 계약 테스트 제거 시 함께 삭제할 것.
    _RETRY_CLIENTS: ClassVar[list] = []  # 사용 안 함 — 순정 위임

    @staticmethod
    def _is_bot_block(ex):
        """YouTube 봇 체크/JS 챌린지 실패 판별 — 클라이언트 회전 대상 여부.

        [주의] 회전 중간 클라이언트(ios 등 쿠키 미지원 스킵)의 2차 오류인
        "No video formats found" / "Requested format is not available"도
        bot-block에서 파생된 것이므로 회전을 계속해야 한다. 이를 포함하지
        않으면 회전이 중간에 끊겨 마지막 폴백이 시도조차 되지 않는다.

        [B4] 마커는 `log_error.classify_bot_block` 단일 출처에 위임한다.
        """
        from minint.core.diagnostics.error_log_handler import classify_bot_block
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

        # PO token 주입 (age-gate/봇체크용) — 순정 호출에 token만 추가
        video_id = extract_video_id(url)
        if video_id:
            # client="auto" 시 순정이 최종 선택할 클라와 일치하도록 web_embedded 기준 주입
            # (순정은 쿠키 있으면 web/web_embedded 우선, 없으면 visionos→web_embedded)
            from minint.pipeline.target_downloader import _has_configured_cookies
            pot_client = "web" if _has_configured_cookies(self.cfg) else "web_embedded"
            _apply_pot_opts(ydl_opts, video_id, client=pot_client)

        # [P3-15b] `YoutubeDL(opts).extract_info(url, download=False)` →
        # 바이너리 subprocess 한 번. `ydl_opts`는 표에 있는 것만 CLI로 옮겨
        # yt-dlp에 위임한다(재현하지 않는다).
        info = ytdlp_runner.extract_info(url, ydl_opts)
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
        except Exception as error:
            from minint.core.diagnostics.raw_log_handler import log_f12_net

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
            if not interceptor.intercept(error):
                raise
            log_f12_net("[repair] retrying extraction after heal")
            return self._extract_youtube(url)

    def run(self):
        from minint.core.diagnostics import raw_log_handler as raw_log
        raw_log.raw("analyze", f"--- [format analysis start] {self.target_url} ---")
        # 분석 시작 통보 — 뷰 워치독 수명 연장
        self.activity.emit()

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
                v_list = []
                a_list = []
                for fmt in ch_info.get("formats", []):
                    vcodec = fmt.get("vcodec", "")
                    acodec = fmt.get("acodec", "")
                    has_v = bool(vcodec)
                    has_a = bool(acodec)
                    base = {
                        "id": fmt["id"],
                        "height": fmt["height"],
                        "fps": fmt.get("fps", 0),
                        "vcodec": vcodec,
                        "acodec": acodec,
                        "bitrate": fmt["bitrate"],
                        "tbr": fmt["bitrate"],
                        # [E4] 오디오 샘플레이트 — 카드 재설계 입력.
                        "asr": int(fmt.get("asr") or 0),
                    }
                    if has_v:
                        v_list.append({
                            **base,
                            "label": format_dropdown_label(
                                {
                                    "ext": "mp4",
                                    "height": fmt.get("height"),
                                    "fps": fmt.get("fps") or None,
                                    "tbr": fmt.get("bitrate"),
                                    "protocol": "https",
                                    "vcodec": vcodec,
                                    "acodec": "",
                                },
                                content_type,
                            ),
                        })
                    elif has_a:
                        a_list.append({
                            **base,
                            "abr": fmt.get("bitrate", 0),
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
                        })
                if not v_list and not a_list:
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
                    {"info": ch_info, "v_list": v_list, "a_list": [], "is_chzzk": True}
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

                if _t == "playlist":
                    entries = [e for e in (info.get("entries") or []) if e]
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
                        "v_list": [],
                        "a_list": [],
                    })
                    return

                # [PERF v3.13.0] 2회차 `self._extract_youtube(flat=False)` 제거.
                # 위 1회차 결과가 이미 단일 영상의 완전한 info다(실측 동일).
                # 1회차에서 playlist로 판정되면 위에서 return했으므로 여기
                # 도달하는 info는 항상 단일 영상이다 — `info['entries'][0]`
                # 접기도 playlist에서만 필요한 코드라 지금 죽은 코드다.
                if info:
                    if "entries" in info:
                        info = info["entries"][0]
                    
                    # 콘텐츠 타입 감지 (URL + 메타데이터)
                    content_type = detect_content_type(self.target_url, info)
                    
                    v_list, a_list = [], []
                    for f in info.get("formats", []):
                        fid, ext = f.get("format_id", "?"), f.get("ext", "?")
                        vcodec, acodec = f.get("vcodec", "none"), f.get("acodec", "none")
                        tbr, fps, height = (
                            int(f.get("tbr") or 0),
                            f.get("fps") or 0,
                            f.get("height") or 0,
                        )
                        proto = f.get("protocol") or ""
                        has_v = str(vcodec or "").strip() not in ("none", "", "None")
                        has_a = str(acodec or "").strip() not in (
                            "none",
                            "",
                            "None",
                        )

                        if has_v:
                            # 비디오 드롭다운: 비디오 정보만 (오디오 코덱 생략)
                            v_list.append(
                                {
                                    "id": fid,
                                    "height": height,
                                    "fps": fps,
                                    "tbr": tbr,
                                    "vcodec": vcodec,
                                    "acodec": acodec,
                                    "proto": proto,
                                    "ext": ext,
                                    # [E4] 오디오 샘플레이트 — 카드 재설계 입력.
                                    "asr": int(f.get("asr") or 0),
                                    "label": format_dropdown_label(
                                        {**f, "acodec": ""}, content_type
                                    ),
                                }
                            )
                        if has_a and not has_v:
                            a_list.append(
                                {
                                    "id": fid,
                                    "abr": int(f.get("abr") or tbr or 0),
                                    "acodec": acodec,
                                    "ext": ext,
                                    "proto": proto,
                                    # [E4] 오디오 샘플레이트 — 카드 재설계 입력.
                                    "asr": int(f.get("asr") or 0),
                                    "label": format_dropdown_label(f, content_type),
                                }
                            )

                    v_list.sort(
                        key=lambda x: (
                            x["height"],
                            x["fps"],
                            get_video_codec_rank(x["vcodec"]),
                            x["tbr"],
                        ),
                        reverse=True,
                    )
                    a_list.sort(
                        key=lambda x: (
                            x["abr"],
                            get_audio_codec_rank(x["acodec"], x["id"]),
                        ),
                        reverse=True,
                    )

                    v_list = _dedupe_by_label(v_list)
                    a_list = _dedupe_by_label(a_list)

                    self.result_ready.emit(
                        {
                            "info": info,
                            "v_list": v_list,
                            "a_list": a_list,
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
