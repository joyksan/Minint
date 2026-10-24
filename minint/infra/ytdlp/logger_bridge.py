### yt_logger_bridge.py - yt-dlp 로거 어댑터 (Analyze/Download 공용)
"""yt-dlp logger 콜백을 raw_log 버스로 연결하는 공용 어댑터.

- ANSI 제거는 utils.clean_ansi()만 사용한다.
- \r progress tick은 한 청크로 조립해 최신 meaningful tick만 발행한다.
- 일반 info/warning/error는 원문을 F12/history에 보존한다.

[ADR-018 — 이 모듈의 지위를 낮췄다: 판정하지 않는다]
yt-dlp이 진행을 두 경로로 낸다:
    ① progress_hooks(dict) → pipeline/progress_emitter  (유일한 SSOT)
    ② logger(문자열)       → 이 모듈
②는 **사람이 읽는 원문**을 F12에 담는 통로일 뿐이다. 진행/완료를 여기서
판정하면 같은 정보가 두 경로로 흐르고, 어느 쪽이 완료인지 **문자열 모양**에
의존하게 된다(ADR-013 §12-48 — 표기가 판정식이 되는 것).

[완료 오인의 실증 — pct=100은 완료가 아니다]
    executor.py:510  다운로드 **실패** → pct=100, is_progress=False
    executor.py:520  "extracting..."     → pct=100, is_progress=True
같은 100이 상반된 두 상태에 붙는다. 100은 "바가 가득 찼다"일 뿐 완료가
아니며, 문자열로 구분하려 들면 반드시 틀린다. 그래서 판정은 전부 ①로 이관.

[삭제된 것]
`_DONE_RE`(100% + frag 부정) 정규식이 있었다. Bug 2 수리 당시 HLS
프래그먼트 진행(`100.0% ... (frag 1157/1158)`)을 완료로 오인해 잡았던
것이다. 같은 문제를 정규식으로 풀면 yt-dlp 출력 형식에 묶이고, 형식이
바뀌면 조용히 틀린다. yt-dlp 신호(`d["status"]`)로 푸는 게 정확하다.
"""
import re
import threading

from minint.foundation.text_parser import clean_ansi

# [P3-10] **완료(100%)는 진행이 아니다** — 마감이 히스토리로 남아야 한다.
# [P3-10] 진행 하트비트의 소유자 ID — **단일 출처**.
# [왜 상수로 모으는가] yt-dlp은 같은 파일에 대해 로거(`[download] 42% ...`)
# 와 progress_hooks(dict) **양쪽**으로 진행을 낸다. 두 경로가 서로 다른
# component_id를 쓰면 TUI에 진행 줄이 **2줄** 생겨 제자리 갱신이 깨진다.
# 한 ID를 공유해야 "한 파일 = 한 줄"이 성립한다.
# [참고] infra에 두지 않는다. 이 값은 TUI 렌더 계약의 일부이고 infra 계층을
# ui 계약에 묶으면 의존 방향이 뒤집힌다. `progress_emitter`가 여기를 임포트한다.
# [P3-10] 진행 하트비트의 **소유자 ID**. **단일 출처**.
PROGRESS_COMPONENT_ID = "dl_progress"

# [F12 tick 차단] `[download] 42.1% ...` 진행 chat은 F12에도 쌓지 않는다.
# 문자열로 완료를 판정하는 게 아니라(ADR-018 준수), 고빈도 갱신물의 채널
# 제외다 — 완료·실패는 hooks/finalizer 구조 신호가 담당한다.
_PROGRESS_TICK_RE = re.compile(r"\[\s*download\s*\]\s*[\d.]+%")

# [저수준 yt-dlp 경고 격리 — TUI 노출 금지, F12/파일 보존]
# LOGGING_POLICY §5.2-7 + DEVELOPMENT_GUARDRAILS "저수준 예외 원문은 TUI 배제".
# yt-dlp warning은 자동 복구되는 중간 노이즈이거나 최종 실패는 finalizer가
# `network error → retry (F12)` 1줄로 요약하므로 TUI(HUD)에 올릴 이유가 없다.
# TUI에 올리면 한글 OS 메시지 + 원시 소켓 코드 + CLI 안내문이 그대로 노출되고
# (영문 미니멀 위반), 성공해도 "고장"처럼 남는다.
# 입력(yt-dlp 원문) 필터이며 출력 판정이 아니다.
_TRANSIENT_TUI_SUPPRESS = (
    "winerror",
    "wsaecon",
    "connection reset",
    "connection aborted",
    "connection timed out",
    "timed out",
    "timeouterror",
    "temporary failure in name resolution",
    "network is unreachable",
    "retrying",
    # [2026-10-10 병렬 세션 실측] 추출 단계 저수준 경고 2종 — warning 레벨이라
    # TUI로 샜다 (`_base.py` API 폴백·`YoutubeDL.py` 스토리보드 판정). 둘 다
    # 최종 실패면 분류기에 걸려 결론 1줄로 표면화되므로(SSL→NETWORK,
    # Only-images→NO_FORMATS) 중간 경고는 F12로 격리한다.
    "unable to download",
    "unexpected_eof",
    "only images are available",
    # [2026-10-10 실측] 분석 단계 yt 초기데이터 경고 2종 — 둘 다 warning으로
    # 오고 자동 재시도로 복구된다. 다운로드가 막히면 finalizer 결론 1줄이
    # TUI에 오르므로 중간 경고는 F12로 격리한다 (사용자 결정: F12-only).
    "unable to extract yt initial data",
    "incomplete data received",
    # [실측] 제목 폴백 경고 — 원문 그대로 TUI에 오르면 저수준 누출이다.
    # 제목은 카드가 영상 ID로 대신하고, 원문은 F12에 보존된다.
    "no title found in player responses",
)


class YtLoggerBridge:
    """yt-dlp logger → raw_log bus adapter."""

    _MAX_CARRIAGE_CHARS = 4096

    def __init__(self, slot_fn=None) -> None:
        self._lock = threading.Lock()
        self._carriage_buffer = ""
        # [Per-task Log] 현재 귀속 슬롯을 묻는 콜백 — None이면 시스템 로그.
        # 슬롯을 여기서 계산하지 않는 이유: 배치 멤버는 진행에 따라 슬롯이
        # 바뀐다(`dl_slot(ctx)`의 member_map). 브리지는 "누구 것인가"를
        # 소유하지 않고 매 줄 발행 시점에 묻기만 한다.
        self._slot_fn = slot_fn

    def _current_slot(self):
        """지금 이 줄의 귀속 슬롯 — 판정 실패는 시스템 로그로 강등."""
        if self._slot_fn is None:
            return None
        try:
            return self._slot_fn()
        except Exception:  # noqa: BLE001 — 귀속 실패가 로그를 잃게 하지 않는다
            return None

    @staticmethod
    def _is_progress(msg: str) -> bool:
        """진행 틱인가 — **항상 False**. ADR-018.

        [왜 문자열 파싱 판정을 폐기했나 — 경합 제거]
        yt-dlp은 같은 파일에 대해 **두 경로**로 진행을 낸다:
            ① progress_hooks: dict  → `progress_emitter.hook` (직접, SSOT)
            ② logger:        문자열 → 여기가 `[download] 42%`를 정규식으로 파싱
        두 경로가 같은 `PROGRESS_COMPONENT_ID`로 TUI/F12에 썼다. 그래서
        같은 틱이 **두 번** 도착했고, ②는 문자열 모양에 의존해
        완료(100%)를 오인했다.

        [완료 오인의 근거 — 실측]
        `pct=100`은 완료가 아니다. `executor.py`에서
            다운로드 **실패** → pct=100, is_progress=False
            "extracting..."  → pct=100, is_progress=True
        로 **같은 100**이 상반된 두 상태에 붙는다. 즉 100은 "바가 가득"일
        뿐 완료가 아니다. 문자열 파싱으로 이걸 구분하려 들면 반드시 틀린다.

        [SSOT — yt-dlp 신호만이 유일한 답]
            progress_hooks    : d["status"] == "downloading"
            postprocessor_hooks: d["status"] == "finished"
        `progress_emitter.hook`이 이미 이걸 그대로 `is_progress`에 세운다.
        여기서 같은 정보를 **문자열로 재구성하면 판정이 두 개**가 된다
        (ADR-013 §12-48 — 표기가 판정식이 되는 것).

        [그래서 진행을 발행하지 않는다]
        로거는 **사람이 읽는 원문**을 F12에 남기는 통로다. 진행 틱은
        ①이 담당한다. 여기서 진행을 또 내면 같은 줄이 두 번 쌓인다.
        완료/실패/병합 문자열도 그대로 통과시킨다 — 그것은 원문이다.
        """
        return False

    def _emit_progress(self, msg: str) -> None:
        """[ADR-018 폐기] 진행 재발행 — 더 이상 쓰지 않는다.

        진행은 `progress_hooks`(dict) → `progress_emitter.emit_progress_tick`이
        **유일하게** 담당한다. 여기서 문자열로 다시 만들면 같은 틱이 두 번
        도착하고, 어느 쪽이 옳은지 알 수 없게 된다(판정이 두 개).

        호출부(195행)도 함께 제거했다 — `_is_progress`가 항상 False라
        도달하지 않는다. 메서드를 남겨 두면 "쓰일지도 모른다"는 죽은
        코드가 되어 재발 경로가 된다.
        """
        raise NotImplementedError(
            "진행 발행은 progress_hooks 경로(progress_emitter)만 한다 — ADR-018"
        )

    def _emit_non_progress(self, clean_msg: str, level: str) -> None:
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent
        status = {
            "warning": "WARN",
            "error": "FAIL",
            "info": "OK",
            "debug": "OK",
        }.get(level, "OK")
        # [LIVE 정상 경고 격리] duration 미상은 라이브의 정상 상태다 —
        # yt-dlp이 필드를 걷어내고 계속 받으므로 TUI 경고줄로 올리면
        # "고장"으로 오독된다 (YouTube 라이브 실측). F12/파일에는 보존한다.
        # [P1] 경고 기본 F12 — 카드/슬롯이 주인인 TUI에 yt-dlp 원문이
        # 끼면 줄이 샌다. 단 봇체크는 즉시 행동(PO 재시도)이 필요해
        # 분류 요약 1줄만 TUI에 낸다 (판정은 classify_bot_block 단일 출처).
        # 입력(yt-dlp 원문) 필터이며 TUI 출력 판정이 아니다 (C1 % 틱과 동급).
        _low = clean_msg.lower()
        demote = (
            level == "warning"
            and (
                '"duration" field is negative' in clean_msg
                or any(p in _low for p in _TRANSIENT_TUI_SUPPRESS)
            )
        )
        if level == "warning" and not demote:
            try:
                from minint.foundation.diagnostics.error_log_handler import (
                    ErrorCode,
                    classify,
                )
            except Exception:  # noqa: BLE001 — 임포트 실패 시 F12로
                classify = None
            if classify is not None:
                try:
                    _err = classify(clean_msg, fallback=ErrorCode.DOWNLOAD_FAILED)
                except Exception:  # noqa: BLE001 — 분류 실패 시 F12로
                    _err = None
                if _err is not None and _err.code is ErrorCode.BOT_CHECK:
                    _bot = LogEvent(
                        stage="DL",
                        status="WARN",
                        scope="YTDL",
                        msg=_err.summary(),
                    )
                    _bot.is_continuation = True
                    raw_log.raw("ytdlp", _bot, to_tui=True)
                    return
        # [C1/결정 a] TUI에는 finished 계열 + warning만. info/debug 작업 내역
        # (`Writing…to:`, `Testing`, `Destination:` 등)은 F12 전용 — 모듈 독스트링의
        # "로거는 원문을 F12에 담는 통로" 선언과 일치시킨다. 진행 틱은 hooks 전담.
        # [P8] error도 F12로 — 작업당 에러 표면은 결론 1줄. 개별 ERROR 줄이
        # 파일마다 쌓이던 중복 제거. 실패 내역은 F12 원문 + failed_urls.txt.
        # [tick F12 제외] `%` 진행 chat은 F12·파일에도 쌓지 않는다 (TUI 바가 주인).
        # [브랜드 1회] TUI 노출 경고는 작업 후속줄로 블랭크 — F12 토큰은 유지.
        _ev = LogEvent(
            stage="DL",
            status=status,
            scope="YTDL",
            msg=clean_msg,
            is_error=level == "error",
        )
        _ev.is_continuation = True
        raw_log.raw(
            "ytdlp",
            _ev,
            to_tui=False,
            # [Per-task Log] yt-dlp 원문은 그 태스크의 상세다 — F12가 아니라
            # 카드 로그로. 파일 히스토리에는 전량 남는다 (사후 grep).
            component_id=self._current_slot(),
            is_progress=bool(_PROGRESS_TICK_RE.search(clean_msg)),
        )
        # [ADR-018] `_MERGE_TEXT`로 병합을 추론하지 않는다.
        # 종전엔 `[download] Merging formats into` 문자열을 보고
        # `MERG merging`을 별도로 냈다. 그런데 병합 완료를 yt-dlp이
        # **postprocessor_hooks(d["status"]="finished")**로 직접 준다
        # (`progress_emitter.pp_hook`). 문자열로 추론한 쪽은
        # ① 두 경로(추론 vs 신호)가 생기고 ② 병합이 실제로 실패해도
        # "merging"이 먼저 찍혀 성공처럼 보인다.
        # 병합 표시는 pp_hook이 단독으로 담당한다(정확성 우선).
        # [B7/D-F5] skip 줄 발행 삭제 — 판정은 hook dict 신호가 소유한다
        # (`progress_emitter.hook` finished + `_download_vod` 파일 실존).
        # 로거는 원문 통과만 한다 (ADR-018). replace-strip 파일명 추출 폐지.

    def _flush_carriage(self, msg: str, level: str) -> None:
        clean_msg = clean_ansi(msg)
        if not clean_msg:
            return

        # warning/error는 progress buffer에 갇히지 않고 즉시 보존한다.
        if level in {"warning", "error"}:
            clean_msg = clean_msg.replace("\r", " ").replace("\n", " ").strip()
            if clean_msg:
                self._emit_non_progress(clean_msg, level)
            return

        with self._lock:
            parts = clean_msg.replace("\n", "\r").split("\r")
            if len(parts) > 1:
                # 같은 콜백 안 \r 반복 = 같은 줄 덮어쓰기 스냅샷 → 마지막이 최신.
                candidate = parts[-1] or (parts[-2] if len(parts) > 1 else "")
                if clean_msg.endswith("\r"):
                    # 줄이 아직 진행 중 → 다음 청크와 연결하기 위해 이월 보류.
                    self._carriage_buffer = candidate[-self._MAX_CARRIAGE_CHARS:]
                    return
                self._carriage_buffer = ""

                clean_msg = candidate
            elif self._carriage_buffer:
                # \r 없는 청크 = 직전 이월 조각의 이어짐 → 합쳐 한 줄로 재구성.
                clean_msg = (
                    self._carriage_buffer + parts[-1]
                )[-self._MAX_CARRIAGE_CHARS:]
                self._carriage_buffer = ""

            else:
                clean_msg = parts[-1]

        clean_msg = clean_msg.strip()
        if not clean_msg:
            return
        # [ADR-018] 진행 분기 제거 — 모든 로거 문자열은 **원문**으로 F12에
        # 남긴다. 진행 틱의 유일한 발행자는 progress_hooks 경로다
        # (`progress_emitter.emit_progress_tick`). 여기서 문자열로 판정하면
        # 같은 정보가 두 경로로 흐르고, 어느 쪽이 완료인지 문자열 모양에 의존한다
        # (ADR-013 §12-48).
        self._emit_non_progress(clean_msg, level)

    def debug(self, msg):
        self._flush_carriage(msg, "debug")

    def info(self, msg):
        self._flush_carriage(msg, "info")

    def warning(self, msg):
        self._flush_carriage(msg, "warning")

    def error(self, msg):
        self._flush_carriage(msg, "error")