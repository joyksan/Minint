"""raw_log — 앱 전체 동작의 단일 진실 공급원 (raw 버스).

[계약 v3.3.0 — 포함관계 모델]
- 진입: raw(tag, msg) — msg는 LogEvent(문자열은 즉시 LogEvent로 정규화).
- 포함관계: history=전량, F12(full)=시스템+태스크 생애주기,
  task(카드)=태스크 상세+생애주기, TUI(concise)=to_tui=True일 때만.
  → 태스크 상세는 F12가 아니라 카드 로그로 간다 (파일에는 전량 남는다).
- 라우팅: 채널은 발행자(raw() 호출점)가 결정한다 — 콘텐츠 정규식 판정 제로.
- 구독 전 호출도 history에 적재되므로 유실 없다.

[계층] 발행 스레드에서는 bounded queue 적재만 수행한다.
파일 I/O와 구독자 호출은 단일 dispatcher 스레드에서 순차 처리하며,
구독자 콜백은 dispatcher lock을 잡지 않은 상태에서 호출한다.
"""
import os
import queue
import sys
import threading
import time
from collections import deque
from collections.abc import Callable

from .log_event import LogEvent, sanitize_module_name

MAX_QUEUE = 2048
MAX_FULL_EVENTS = 4096
_HISTORY_SUMMARY = "raw_log queue overflow: UI mirror dropped"

LAYER_PREFIX_MAP: dict[str, str] = {
    "core": "CORE",
    "infra": "INFRA",
    "pipeline": "PIPE",
    "ui": "UI",
    "control": "CTRL",
    "workers": "WORK",
}


_CALLER_CACHE: dict = {}


def _resolve_caller_metadata(max_depth: int = 8) -> tuple[str, str]:
    """[v4.0.0 Plan 11] 호출자 프레임을 역추적하여 (layer, module)을 자동 감지한다.

    [W-10/P-5] f_code 캐시 — 판정은 코드 객체에만 의존하므로 한 번 본
    호출처는 dict 1회로 끝난다. 호출처는 정적 코드 위치라 무한 증가 없다.
    """
    try:
        cur_file = os.path.abspath(__file__)
        for depth in range(1, max_depth):
            try:
                frame = sys._getframe(depth)
            except ValueError:
                break
            code = frame.f_code
            hit = _CALLER_CACHE.get(code)
            if hit is not None:
                return hit
            filename = code.co_filename
            # raw_log_handler.py 내부 호출은 건너뜀
            if os.path.abspath(filename) == cur_file:
                continue

            # 1. 패키지 모듈명(__name__) 기반 검사
            mod_name = frame.f_globals.get("__name__", "")
            if mod_name.startswith("minint."):
                parts = mod_name.split(".")
                layer_key = parts[1] if len(parts) > 1 else "core"
                layer = LAYER_PREFIX_MAP.get(layer_key, "EXT")
                raw_mod = parts[-1]
                module = sanitize_module_name(raw_mod)
                res = (layer, module)
                _CALLER_CACHE[code] = res
                return res

            # 2. 파일 경로 기반 검사 (직접 실행이나 __main__인 경우)
            norm_path = os.path.normpath(filename).replace("\\", "/")
            if "/minint/" in norm_path:
                idx = norm_path.find("/minint/")
                sub_path = norm_path[idx + len("/minint/"):]
                parts = sub_path.split("/")
                layer_key = parts[0]
                layer = LAYER_PREFIX_MAP.get(layer_key, "EXT")
                base_file = os.path.splitext(parts[-1])[0]
                module = sanitize_module_name(base_file)
                res = (layer, module)
                _CALLER_CACHE[code] = res
                return res

            # minint 외부(예: main.py, scripts, tests) 호출
            base_file = os.path.splitext(os.path.basename(filename))[0]
            if base_file == "main":
                res = ("UI", "main")
            else:
                res = ("EXT", sanitize_module_name(base_file))
            _CALLER_CACHE[code] = res
            return res
    except Exception:  # noqa: BLE001, S110 — 호출 프레임 역추적 실패 시 안전 폴백
        pass
    return "EXT", "-"


def _log_dispatch_failure(event: LogEvent, err: BaseException) -> None:
    """디스패치 실패를 **파일**에 직접 남긴다 (ADR-018).

    [왜 버스를 못 쓰나] 이 함수는 버스가 죽는 경로에서 호출된다. 버스를
    써서 실패를 알리려면 버스가 살아 있어야 하는데, 그게 보장되지 않는다.
    그래서 파일에 직접 쓴다 — 그게 유일하게 남을 수 있는 경로다.

    [무엇을 쓰나] 실패한 이벤트와 예외를 함께 적는다. "무엇이"를 모르면
    재현할 수 없고, "무엇이 안 죽었나"만 알면 아무것도 못 한다.
    """
    try:
        from . import log_history

        log_history.log(
            f"[raw-log] DISPATCH FAILED: {type(err).__name__}: {err}\n"
            f"   event: stage={getattr(event, 'stage', '?')} "
            f"scope={getattr(event, 'scope', '?')} "
            f"msg={str(getattr(event, 'msg', ''))[:160]}",
            level="ERROR",
        )
    except Exception:  # noqa: BLE001, S110 — 실패 기록도 실패하면 진짜 방법이 없다
        pass


def _log_subscriber_failure(kind: str, err: BaseException) -> None:
    """구독자 실패 기록 (ADR-018) — 다른 구독자 전달은 계속한다."""
    try:
        from . import log_history

        log_history.log(
            f"[raw-log] {kind} raised: {type(err).__name__}: {err}",
            level="WARN",
        )
    except Exception:  # noqa: BLE001, S110 — 실패 기록 실패는 무시 (전달은 계속)
        pass


class _RawDispatcher:
    """Single-consumer dispatcher; publishers only perform a non-blocking put."""

    def __init__(self) -> None:
        self._queue: queue.Queue[tuple] = queue.Queue(maxsize=MAX_QUEUE)
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._concise_subs: list[Callable] = []
        self._full_subs: list[Callable] = []
        # [Per-task Log] (task_id, event) 구독자 — 카드별 상세 로그 저장소.
        self._task_subs: list[Callable] = []
        self._full_events: deque[LogEvent] = deque(maxlen=MAX_FULL_EVENTS)
        self._overflowed = False
        # [ADR-018] 판정 상태를 **두지 않는다.** 종전엔 시간 기반 반복
        # 트래커와 진행 기억 dict가 있었지만, 둘 다 "완료인가"를 추측했다.
        # SSOT는 yt-dlp의 d["status"]이고 발행자가 is_progress를 직접 세운다.
        # 버스는 `not event.is_progress`만 본다 — 전달일 뿐 판단이 아니다.
        self._thread = threading.Thread(target=self._run, name="raw-log-dispatcher", daemon=True)
        self._thread.start()

    def subscribe_concise(self, fn: Callable) -> None:
        with self._lock:
            if fn not in self._concise_subs:
                self._concise_subs.append(fn)

    def subscribe_full(self, fn: Callable) -> None:
        with self._lock:
            if fn not in self._full_subs:
                self._full_subs.append(fn)

    def subscribe_task(self, fn: Callable) -> None:
        """카드별 상세 로그 구독 — `fn(task_id, event)`."""
        with self._lock:
            if fn not in self._task_subs:
                self._task_subs.append(fn)

    def unsubscribe_concise(self, fn: Callable) -> None:
        """TUI 구독 해제 — 소유 창 소멸 시 호출 (누수 차단). 없으면 조용히."""
        with self._lock:
            try:
                self._concise_subs.remove(fn)
            except ValueError:
                pass

    def unsubscribe_full(self, fn: Callable) -> None:
        """F12 구독 해제 — 소유 창 소멸 시 호출 (누수 차단). 없으면 조용히."""
        with self._lock:
            try:
                self._full_subs.remove(fn)
            except ValueError:
                pass

    def unsubscribe_task(self, fn: Callable) -> None:
        """카드 로그 구독 해제 (누수 차단). 없으면 조용히."""
        with self._lock:
            try:
                self._task_subs.remove(fn)
            except ValueError:
                pass

    def publish(self, event: LogEvent, to_tui: bool | None = None) -> bool:
        try:
            self._queue.put_nowait((event, to_tui))
            return True
        except queue.Full:
            self._record_overflow()
            return False

    def _record_overflow(self) -> None:
        with self._lock:
            if self._overflowed:
                return
            self._overflowed = True
        try:
            from . import log_history
            log_history.log(f"[raw-log] {_HISTORY_SUMMARY}", level="WARN")
        except Exception:  # noqa: BLE001, S110 — 버스 오버플로 기록 중 히스토리 실패는 격리
            pass
        event = LogEvent(
            stage="SYS",
            status="FAIL",
            scope="RAW",
            msg=_HISTORY_SUMMARY,
            is_error=True,
        )
        try:
            self._queue.put_nowait((event, True))
        except queue.Full:
            pass

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                event, to_tui = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                self._dispatch(event, to_tui)
            except Exception as e:  # noqa: BLE001 — 러너 스레드는 절대 죽지 않는다
                # [ADR-018] 예외를 삼키되 **증거는 남긴다.**
                # [왜] 종전엔 여기서 그냥 `pass`였다. 그래서 구독자 버그가
                # F12에 아무 흔적도 안 남겼고, 12MB 로그를 뒤져도
                # "왜 F12에 이게 안 뜨지"를 설명할 수 없었다. 진단 불능의
                # 직접 원인이다.
                # [왜 여기까지 쓰는가] 이건 버스 자신이 죽는 경로라
                # 로깅으로는 못 기록한다 — 대신 파일에 직접 남긴다.
                _log_dispatch_failure(event, e)
            finally:
                self._queue.task_done()

    def _dispatch(self, event: LogEvent, to_tui: bool | None) -> None:
        # [Per-task Log] 채널 술어를 셋으로 분리한다.
        #  - 파일: 전량(진행 하트비트만 제외) — 사후 grep의 유일한 증거.
        #  - F12 : 시스템 로그 + 태스크 시작/완료. 태스크 상세는 카드 로그로.
        #  - 카드: 그 태스크의 상세 + 시작/완료.
        # 진행 하트비트(is_progress)는 TUI 전용이다 — 완료 판정은 yt-dlp 신호를
        # 본 발행자가 한다(pct=100은 완료가 아니다 — 실패에도 붙는다).
        is_progress = bool(getattr(event, "is_progress", False))
        lifecycle = bool(getattr(event, "lifecycle", False))
        task_id = getattr(event, "task_id", None)
        to_file = (not is_progress) or lifecycle
        to_f12 = ((task_id is None) and (not is_progress)) or lifecycle
        to_task = bool(task_id) and ((not is_progress) or lifecycle)

        # to_tui 명시값은 존중, None이면 audit_only/DEBUG만 TUI에서 뺀다.
        if to_tui is None:
            audit_only = bool(getattr(event, "audit_only", False))
            level = str(getattr(event, "level", "INFO")).upper()
            to_tui_resolved = (not audit_only) and (level != "DEBUG")
        else:
            to_tui_resolved = bool(to_tui)

        try:
            from . import log_history
            if to_file:
                # 파일 히스토리에도 원문을 남긴다(F12 미오픈 grep용).
                detail = (getattr(event, "detail", "") or "").strip()
                body = event.msg
                if detail and detail not in str(body):
                    body = f"{body}\n   ↳ {detail}" if body else detail
                # 파일에도 F12와 같은 어휘 토큰을 병행 — 세 채널이 같은 단어로 grep된다.
                layer = getattr(event, "layer", "") or "SYS"
                module = getattr(event, "module", "") or "-"
                from minint.foundation.diagnostics.log_emitter_service import f12_token
                log_history.log(
                    f"[{getattr(event, 'tag', 'raw')}] [{layer}/{module}] "
                    f"[{f12_token(event)}] {body}",
                    level="ERROR" if event.is_error else "INFO",
                )
        except Exception:  # noqa: BLE001, S110 — 파일 히스토리 쓰기 실패가 구독자 전달을 막지 않음
            pass

        with self._lock:
            if to_f12:
                self._full_events.append(event)
            full_subs = tuple(self._full_subs) if to_f12 else ()
            concise_subs = tuple(self._concise_subs) if to_tui_resolved else ()
            task_subs = tuple(self._task_subs) if to_task else ()

        for fn in full_subs:
            try:
                fn(event, bool(event.is_status))
            except TypeError:
                try:
                    fn(event)
                except Exception as e:  # noqa: BLE001 — 다른 구독자 전달은 계속
                    _log_subscriber_failure("full subscriber (1-arg)", e)
            except Exception as e:  # noqa: BLE001 — 디스패처 스레드 보호 + 기록
                _log_subscriber_failure("full subscriber", e)
        for fn in concise_subs:
            try:
                fn(event, bool(event.is_status), bool(event.is_error))
            except TypeError:
                try:
                    fn(event)
                except Exception as e:  # noqa: BLE001 — 다른 구독자 전달은 계속
                    _log_subscriber_failure("concise subscriber (1-arg)", e)
            except Exception as e:  # noqa: BLE001 — 디스패처 스레드 보호 + 기록
                _log_subscriber_failure("concise subscriber", e)
        for fn in task_subs:
            try:
                fn(task_id, event)
            except Exception as e:  # noqa: BLE001 — 다른 구독자 전달은 계속
                _log_subscriber_failure("task subscriber", e)

    def shutdown(self, timeout: float = 1.0) -> None:
        self._stop.set()
        self._thread.join(timeout=timeout)

    def flush(self, timeout: float = 1.0) -> None:
        """현재 queue와 dispatcher가 처리 중인 이벤트를 순서대로 기다린다."""
        self._queue.join()
        deadline = time.monotonic() + timeout
        while self.pending and time.monotonic() < deadline:
            time.sleep(0.01)

    @property
    def pending(self) -> int:
        return self._queue.qsize()

    @property
    def overflowed(self) -> bool:
        with self._lock:
            return self._overflowed


_dispatcher = _RawDispatcher()

# [Per-task Log] 태스크 슬롯 접두사 — `progress_emitter_service.task_dl_slot`이
# 유일한 생산자다. 자유 문자열이 아니라 이 모듈이 소유한 규약이므로 파생이 안전하다.
_TASK_SLOT_PREFIXES = ("dl_task_", "batch_task_")
_BATCH_SLOT_PREFIX = "dl_batch_"


def task_id_from_slot(component_id: str | None) -> str | None:
    """슬롯 ID → 태스크 귀속 키. 태스크 슬롯이 아니면 None.

    `dl_task_<id>` / `batch_task_<id>` → `<id>`
    `dl_batch_<id>` → `batch:<id>` (배치 카드의 로그 키)
    """
    cid = str(component_id or "")
    if not cid:
        return None
    for prefix in _TASK_SLOT_PREFIXES:
        if cid.startswith(prefix):
            return cid[len(prefix):] or None
    if cid.startswith(_BATCH_SLOT_PREFIX):
        bid = cid[len(_BATCH_SLOT_PREFIX):]
        return f"batch:{bid}" if bid else None
    return None



def subscribe_concise(fn):
    """메인로그(TUI) 구독 등록 (중복 방지)."""
    _dispatcher.subscribe_concise(fn)


def subscribe_full(fn):
    """F12 상세로그 구독 등록 (중복 방지)."""
    _dispatcher.subscribe_full(fn)


def unsubscribe_concise(fn):
    """메인로그(TUI) 구독 해제 (중복·부재 내성)."""
    _dispatcher.unsubscribe_concise(fn)


def unsubscribe_full(fn):
    """F12 상세로그 구독 해제 (중복·부재 내성)."""
    _dispatcher.unsubscribe_full(fn)


def subscribe_task(fn):
    """카드별 상세 로그 구독 등록 — `fn(task_id, event)` (중복 방지)."""
    _dispatcher.subscribe_task(fn)


def unsubscribe_task(fn):
    """카드별 상세 로그 구독 해제 (중복·부재 내성)."""
    _dispatcher.unsubscribe_task(fn)


def raw(tag, msg, is_status=False, is_error=False, to_tui=None,
        component_id: str | None = None, is_progress: bool = False):
    """단일 진입점 — 앱의 모든 행동과 갱신형 메타데이터는 여기로 수신된다.

    [v4.0.0 단일 발행-이원 투영 SSOT]
    - to_tui=None (기본값):
      - LogEvent 객체: audit_only 및 level 속성을 기반으로 TUI 투영 여부 자동 판정
      - 일반 문자열(str): 디버그/상세 레거시 호출이므로 F12 전용(to_tui=False)으로 안전 격리
    - to_tui=True/False (명시값): 호출부 지정 의사를 존중 (하위 호환)
    """
    if not isinstance(msg, LogEvent):
        if to_tui is None:
            to_tui = False
        msg = LogEvent(
            stage="SYS",
            status="FAIL" if is_error else "OK",
            scope="-",
            msg=str(msg),
            is_status=is_status,
            is_error=is_error,
            audit_only=(to_tui is False),
            rendered=True,
        )
    else:
        if is_status:
            msg.is_status = True
        if is_error:
            msg.is_error = True
    if component_id is not None:
        msg.component_id = component_id
    if is_progress:
        msg.is_progress = True
    # [Per-task Log] 귀속 파생 — 슬롯 접두사가 곧 태스크 키다.
    # 명시 `task_id`가 있으면 그것이 이긴다 (발행자가 더 정확할 때).
    if not msg.task_id and msg.component_id:
        msg.task_id = task_id_from_slot(msg.component_id)

    # [v4.0.0 Plan 11] F12 3칼럼 관측성 — 호출 프레임 기반 계층 및 모듈 무간섭 자동 주입
    if not msg.is_progress and (not msg.layer or not msg.module):
        auto_layer, auto_module = _resolve_caller_metadata()
        if not msg.layer:
            msg.layer = auto_layer
        if not msg.module:
            msg.module = auto_module

    # [ADR-018] 버스는 판정하지 않는다. `is_progress`는 **발행자가 yt-dlp
    # 신호(d["status"])를 보고 직접** 세운다. 버스는 그것을 그대로 통과시킨다 —
    # 완료 여부를 추측하면 `pct=100`(실패에도 붙는 값)을 완료로 오인한다.
    _dispatcher.publish(msg, to_tui)


def flush(timeout: float = 1.0) -> None:
    """테스트/종료용: 현재 queue가 처리될 때까지 기다린다."""
    _dispatcher.flush(timeout)


def shutdown(timeout: float = 1.0) -> None:
    _dispatcher.shutdown(timeout)


def log_f12_cli(cmd: str | None = None, output: str | None = None, is_error: bool = False,
                tag: str = "deps-cli", stage: str = "DEPS", scope: str = "CLI",
                max_lines: int | None = 6):
    """F12 상세로그 전용 CLI 실행 결과 발행 ($ cmdline + 원문 출력).

    - to_tui=False 강제: 메인 TUI 콘솔 오염을 완벽히 차단
    - truncate_for_full_log 적용: 최대 6줄, 160자 제한 (max_lines=None이면
      configuration 제거만 하고 전량 — 버전 확인용).
    """
    if cmd == "":
        return
    if cmd:
        raw(
            tag,
            LogEvent(
                stage=stage,
                status="FAIL" if is_error else "RUN",
                scope=scope,
                msg=f"$ {cmd}",
                detail=(output or "").strip(),
                is_error=is_error,
                audit_only=True,
                rendered=True,
            ),
            to_tui=False,
        )
    if output:
        from minint.foundation.text_parser import truncate_for_full_log
        clean_out = truncate_for_full_log(output, max_lines=max_lines, max_width=160)
        for line in clean_out.splitlines():
            raw(
                tag,
                LogEvent(
                    stage=stage,
                    status="FAIL" if is_error else "OK",
                    scope=scope,
                    msg=line,
                    is_error=is_error,
                    audit_only=True,
                    rendered=True,
                ),
                to_tui=False,
            )


def log_f12_net(msg: str, is_error: bool = False, tag: str = "deps-net"):
    """F12 상세로그 전용 네트워크/시스템 원문 로그 발행."""
    if not msg:
        return
    raw(
        tag,
        LogEvent(
            stage="DEPS",
            status="FAIL" if is_error else "RUN",
            scope="NET",
            msg=str(msg),
            is_error=is_error,
            audit_only=True,
            rendered=True,
        ),
        to_tui=False,
    )

