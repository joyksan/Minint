### controller.py - 다운로드 세션의 상태 머신 및 DownloadWorker 생명주기 관리
import os
import threading
import urllib.parse
from dataclasses import dataclass, replace

from PySide6.QtCore import QObject, Signal

from minint.core.url_normalizer import normalize_target_url
from minint.foundation.site_detector import _DOMAIN_EXTRACTORS
from minint.workers.analyzer import AnalyzeWorker
from minint.workers.downloader import DownloadWorker

# ── [v3.8.0] URL Validation Gate — 순수 함수 (컨트롤러/뷰 공용) ──────────────
# 알려진 도메인 추출기 테이블을 단일 진실 공급원으로 재사용
# (site_detector._DOMAIN_EXTRACTORS: chzzk/youtube/twitch/instagram 등)
_KNOWN_DOMAINS = tuple(p for p, _ in _DOMAIN_EXTRACTORS)


def _is_valid_url(url) -> bool:
    """입력 문자열이 다운로드 가능한 URL 규격인지 사전 검증 (v3.8.0).

    `afqweqasd` 같은 임의 문자열이 DownloadWorker까지 유입되어
    [generic] Extracting URL → DL FAIL 다중 로그를 남기는 것을 원천 차단.

    규칙:
    - 스킴 필수: http:// 또는 https:// 로 시작
    - 도메인 필수: 파싱 성공 + '.' 포함 + 알려진 도메인 계열(suffix 매치)
    - 실패 예시: 'afqweqasd', 'https://afqweqasd.com'(미지원 도메인)
    - 통과 예시: 'https://youtu.be/xxx', 'https://chzzk.naver.com/...'
    """
    s = str(url or "").strip()
    if not s.startswith(("http://", "https://")):
        return False
    try:
        host = urllib.parse.urlparse(s).netloc.lower()
    except ValueError:
        return False
    if not host or "." not in host:
        return False
    return any(host == d or host.endswith("." + d) for d in _KNOWN_DOMAINS)


@dataclass(frozen=True)
class SessionState:
    """불변 세션 상태 — 스레드 간 안전한 전달을 위해 불변 객체로 관리."""
    running: bool = False
    canceled: bool = False
    paused: bool = False
    skip: bool = False
    analyzing: bool = False
    picking: bool = False  # 포맷 직접 고르기 대기 (UI pick 입력 수신 중)


class MediaController(QObject):
    """다운로드 + 분석 세션의 상태 머신과 생명주기를 통치하는 완벽한 컨트롤러.

    계약:
    *  SessionState 불변 객체로 상태 관리 — 스레드 간 공유 시 replace()로 새 인스턴스 생성
    *  상태 전달은 세 경로다: ① 취소·스킵·일시중지는 시그널(canceled_changed/skip_changed/paused_changed) —
    *     DownloadWorker 생성자에 **인자로 넘겨** 워커가 구독한다(ESC 무반응 사고의 수리).
    *     인자 전달은 `.connect()` grep으로 안 잡히므로 살아있는 경로다.
    *  ② 나머지 상태는 읽기 전용 프로퍼티로 조회한다(`state` 불변 객체).
    *  워커 → UI 통보는 Qt 시그널(finished_all/result_ready/error_occurred)로만
    *  분석 워커 종료 시 quit() + wait()로 정상 종료 보장 (좀비 패턴 제거) """

    # ── 분석 워커 결과 통보: EventBus 단일 경로 ──
    # [X-BUS-2] Qt 릴레이(analyze_result_ready/error_occurred/activity) 삭제.
    #   워커 시그널 → 버스로 직결하고 View는 버스를 구독한다(§12-48).
    #   Qt 릴레이를 살려둔 이유는 "View가 버스를 구독하면 제거한다"였고,
    #   그 시점이 왔으므로 계약대로 걷어냈다 — 프로덕션 구독자 0.
    # ── 상태 변경 시그널 (UI 스레드에서만 emit, 워커는 읽기 전용) ──
    # [X-BUS-2 #10] analyzing_changed 삭제 — 소비처 0. 취소·스킵만 남는다
    #   (DownloadWorker에 인자로 넘겨 ESC/스킵이 워커까지 전달된다).
    #   버스 쌍둥이도 없다 — bus 단일화가 아니라 미사용 통지 제거다.
    canceled_changed = Signal(bool)
    skip_changed = Signal(bool)
    paused_changed = Signal(bool)

    def __init__(self, view):
        super().__init__()
        self.view = view
        self._state = SessionState()
        self.worker_dl: DownloadWorker | None = None
        self.worker_analyze: AnalyzeWorker | None = None
        # 유기 분석 워커 — finished 때 회수. terminate 금지 (좀비 패턴).
        self._zombie_analyzers: list = []
        # [레이스] worker_analyze 참조는 UI 스레드(spawn/terminate)와
        # 워커 스레드(finished 슬롯)가 공유한다. 참조 교환만 이 락으로 묶고,
        # 워커 생성·종료 대기에는 걸지 않는다 (교착 방지).
        self._worker_ref_lock = threading.RLock()

    # ── 상태 읽기 전용 프로퍼티 ──
    @property
    def state(self) -> SessionState:
        return self._state

    @property
    def running(self) -> bool:
        return self._state.running

    @property
    def analyzing(self) -> bool:
        return self._state.analyzing

    @property
    def picking(self) -> bool:
        return self._state.picking

    # ── 상태 변경 메서드 (불변 객체 교체 + 시그널 emit) ──
    def _set_running(self, val: bool):
        if self._state.running != val:
            self._state = replace(self._state, running=val)

    def _set_canceled(self, val: bool):
        if self._state.canceled != val:
            self._state = replace(self._state, canceled=val)
            self.canceled_changed.emit(val)
        if val:
            # [cancel killchain] 시그널만으론 바쁜 워커에 안 닿는다 —
            # GUI→워커 QueuedConnection은 워커가 yt-dlp 블로킹을 빠져나와
            # 이벤트를 처리해야 배달된다. 그 사이 다운로드는 계속돼
            # "빨간 바 + 저장 계속"이 된다. dict 직접 쓰기는 같은 스레드
            # 즉시 반전이라 hook이 다음 틱에 본다 (旧워커 무력화와 동형).
            # False 때 쓰면 좀비가 되살아나므로 True일 때만.
            # [tick gate] 취소 동결줄 속도 소거 — 라이브 ABORT와 동일 계약.
            # ponytail: 청크 단위 킬이라 최종 청크 수신 후·PP 중 취소는
            # 실행 자체를 못 멈춘다 — 회계만 ABORT로 맞춘다(PP 게이트).
            # upgrade: PP ffmpeg 핸들 확보 시 진짜 킬.
            try:
                _w = self.worker_dl
                _st = getattr(_w, "_live_state", None)
                if isinstance(_st, dict):
                    _st["canceled"] = True
                _ctx = getattr(_w, "_ctx", None)
                if _ctx is not None:
                    _ctx._last_speed = ""
            except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
                logger.debug("noqa: BLE001, S110 — 플래그 실패 무시", exc_info=True)
                pass

    def _set_paused(self, val: bool):
        if self._state.paused != val:
            self._state = replace(self._state, paused=val)
            self.paused_changed.emit(val)
        if val:
            # [pause killchain] 취소와 같은 이유 — 시그널은 바쁜 워커에
            # 늦게 닿는다. dict 직접 쓰기로 hook이 다음 틱에 본다.
            # 속도는 지우지 않는다 — 동결줄이 마지막 속도를 보여준다.
            # False 때 쓰면 좀비가 되살아나므로 True일 때만.
            try:
                _w = self.worker_dl
                _st = getattr(_w, "_live_state", None)
                if isinstance(_st, dict):
                    _st["paused"] = True
            except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
                logger.debug("noqa: BLE001, S110 — 플래그 실패 무시", exc_info=True)
                pass

    def _set_skip(self, val: bool):
        if self._state.skip != val:
            self._state = replace(self._state, skip=val)
            self.skip_changed.emit(val)

    def _set_analyzing(self, val: bool):
        if self._state.analyzing != val:
            # [X-BUS-2 #10] 신호 없음 — 소비자가 읽기 전용 `state.analyzing`으로 본다.
            self._state = replace(self._state, analyzing=val)

    def _set_picking(self, val: bool):
        if self._state.picking != val:
            self._state = replace(self._state, picking=val)

    # ── 분석 워커 생명주기 ──
    @staticmethod
    def _analyzable(url: str) -> bool:
        """분석 가능 입력 — .txt·URL만 통과, 홈페이지·피드·비URL 차단."""
        import os
        import urllib.parse

        s = str(url or "").strip()
        if not s:
            return False
        if os.path.isfile(s) and s.lower().endswith(".txt"):
            return True
        if not s.startswith(("http://", "https://")):
            return False
        try:
            path = urllib.parse.urlparse(s).path.rstrip("/")
        except ValueError:
            return False
        return path not in ("", "/feed/recommended")

    def spawn_analyzer(self, url, cfg, deep=False) -> bool:
        """URL 분석 워커 생성 및 관리 (기존 분석 정상 종료 후 교체).

        [GATE-SPAWN] 입력 정문 — 전 스폰 경로가 여기로 수렴하므로
        분석 가능 판정도 여기서 단독 소유한다. 불가면 워커 없이
        INVALID_URL 에러를 버스로 발행하고 False.
        """
        from minint.control.controller import MediaController

        if not MediaController._analyzable(url):
            from minint.foundation.diagnostics import error_log_handler as log_error

            self._emit_bus_analyze_error(log_error.AnalysisError(
                log_error.ErrorCode.INVALID_URL, str(url or "")))
            return False
        self._terminate_analyzer()

        url = normalize_target_url(url)
        self._set_analyzing(True)
        with self._worker_ref_lock:
            self.worker_analyze = AnalyzeWorker(url, cfg, deep=deep)
        # [X-BUS-2] 워커 → EventBus 직결. Qt 릴레이 단계는 삭제되었다.
        self.worker_analyze.result_ready.connect(self._emit_bus_analyze_result)
        self.worker_analyze.error_occurred.connect(self._emit_bus_analyze_error)
        self.worker_analyze.activity.connect(self._emit_bus_analyze_activity)
        self.worker_analyze.heal_started.connect(self._emit_bus_heal_started)
        self.worker_analyze.heal_finished.connect(self._emit_bus_heal_finished)
        self.worker_analyze.finished.connect(self._on_analyzer_finished)
        self.worker_analyze.start()
        return True

    # ── EventBus 발행 (v4.0.0 Phase 1 Task 1.3) ──────────────
    # 단일 경로 — Qt 릴레이 병행 발행은 X-BUS-2에서 제거했다.

    @staticmethod
    def _emit_bus_analyze_result(payload) -> None:
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.AnalyzeResult(
                payload=dict(payload or {})
            ))
        except Exception:  # noqa: BLE001, S110 — 버스 발행 실패가 분석 결과를 막지 않음
            logger.debug("noqa: BLE001, S110 — 버스 발행 실패가 분석 결과를 막지 않음", exc_info=True)
            pass

    @staticmethod
    def _emit_bus_analyze_error(error) -> None:
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.AnalyzeError(error=error))
        except Exception:  # noqa: BLE001, S110 — 버스 발행 실패가 오류 보고를 막지 않음
            logger.debug("noqa: BLE001, S110 — 버스 발행 실패가 오류 보고를 막지 않음", exc_info=True)
            pass

    @staticmethod
    def _emit_bus_analyze_activity() -> None:
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.AnalyzeActivity())
        except Exception:  # noqa: BLE001, S110 — 버스 발행 실패가 하트비트를 막지 않음
            logger.debug("noqa: BLE001, S110 — 버스 발행 실패가 하트비트를 막지 않음", exc_info=True)
            pass

    @staticmethod
    def _emit_bus_heal_started(component) -> None:
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.HealStarted(
                component=str(component or "")))
        except Exception:  # noqa: BLE001, S110 — 버스 발행 실패 무시
            logger.debug("noqa: BLE001, S110 — 버스 발행 실패 무시", exc_info=True)
            pass

    @staticmethod
    def _emit_bus_heal_finished() -> None:
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.HealFinished())
        except Exception:  # noqa: BLE001, S110 — 버스 발행 실패 무시
            logger.debug("noqa: BLE001, S110 — 버스 발행 실패 무시", exc_info=True)
            pass

    def _terminate_analyzer(self):
        """분석 워커 유기 — 협력 종료만, 대기·terminate 금지 (좀비 패턴).

        [왜 기다리지 않는가] wait(2000)은 GUI를 2초 묶고, terminate()는
        네트워크 I/O 중인 스레드를 죽여 인터프리터 데드락(앱 프리징)을
        일으킨다 (실측). 워커는 _canceled + wall-timeout probe(30초)로
        스스로 멈추고, 늦은 결과는 stale-seq 폐기한다.
        좀비는 finished 때 회수한다. 종료 시 shutdown이 유한 대기한다.
        """
        with self._worker_ref_lock:
            w = self.worker_analyze
        if not w:
            self._set_analyzing(False)
            return
        try:
            running = bool(w.isRunning())
        except Exception:  # noqa: BLE001 — mock 대응
            running = True
        # [P0] backfill 루프는 매 항목 전 중단 플래그를 본다.
        # requestInterruption은 미기동 스레드에 안 박히므로(실측)
        # 명시 플래그를 함께 세운다. 최대 지연 = probe 1회.
        try:
            w._canceled = True
        except Exception:  # noqa: BLE001, S110 — 세팅 실패 무시
            logger.debug("noqa: BLE001, S110 — 세팅 실패 무시", exc_info=True)
            pass
        request = getattr(w, "requestInterruption", None)
        if callable(request):
            try:
                request()
            except Exception:  # noqa: BLE001, S110 — 요청 실패 무시
                logger.debug("noqa: BLE001, S110 — 요청 실패 무시", exc_info=True)
                pass
        # 시그널 연결 해제
        if running:
            for sig in (w.result_ready, w.error_occurred, w.activity, w.finished):
                try:
                    sig.disconnect()
                except (TypeError, AttributeError):
                    logger.debug("silent (TypeError, AttributeError)", exc_info=True)
                    pass
        try:
            quit_method = getattr(w, "quit", None)
            if callable(quit_method):
                quit_method()
        except Exception:  # noqa: BLE001, S110 — 무시
            logger.debug("noqa: BLE001, S110 — 무시", exc_info=True)
            pass
        with self._worker_ref_lock:
            try:
                zombies = getattr(self, "_zombie_analyzers", None)
                if zombies is not None and w not in zombies:
                    zombies.append(w)
            except Exception:  # noqa: BLE001, S110 — 무시
                logger.debug("noqa: BLE001, S110 — 무시", exc_info=True)
                pass
            if self.worker_analyze is w:
                self.worker_analyze = None
        self._set_analyzing(False)

    def abandon_analysis(self):
        """분석 중단 — 워커 정상 종료."""
        self._terminate_analyzer()

    def _on_analyzer_finished(self):
        """워커 종료 — 좀비 회수 + 현행 참조 정리. analyzing 상태는 건드리지 않는다.

        [X-BUS-2 회귀 수리] 종전엔 여기서 analyzing=False까지 내렸다. 그런데
        버스 결과는 브릿지 2홉(emit→dispatch→deliver) 뒤에 도착하고 finished는
        1홉이라, finished가 항상 먼저 와서 analyzing이 False가 된 뒤 결과는
        `_is_stale_analyze_signal()`에 유령으로 폐기됐다 — "analyzing..." 영구
        정지의 원인. Qt 릴레이 시절엔 릴레이(1홉)가 먼저 결과를 처리해서
        가려져 있었다. 자연 종료의 상태 전이는 결과/에러 핸들러가 단독 소유하고,
        둘 다 없이 끝나면 워치독 타임아웃이 backstop이다 (그게 설계).
        """
        try:
            sender = self.sender()
        except Exception:  # noqa: BLE001 — mock 대응
            sender = None
        # [레이스] 워커 스레드에서 돈다 — 참조 교환은 락 안에서, 새 워커를
        # 지우지 않게 비교 후 제거한다 (compare-and-clear).
        with self._worker_ref_lock:
            try:
                zombies = getattr(self, "_zombie_analyzers", None) or []
                if sender is not None and sender in zombies:
                    zombies.remove(sender)
            except Exception:  # noqa: BLE001, S110 — 무시
                logger.debug("noqa: BLE001, S110 — 무시", exc_info=True)
                pass
            cur = self.worker_analyze
            if sender is None or (sender is cur and cur is not None):
                self.worker_analyze = None

    ### ── 순수 로직: 타겟 파싱 ──────────────────────────────────
    @staticmethod
    def parse_targets(raw_text, dedup=False):
        """URL/TXT 입력을 다운로드 타겟 목록으로 파싱.
        *  TXT 파일 경로면 줄 단위로 읽는다 (# 주석 제외). 실패 시 ValueError.
        *  www. 로 시작하는 항목은 https:// 접두사를 보정한다.
        *  URL 의도 해소·추적 정리는 normalize_target_url 1함수에 위임한다.
        *  [v3.8.0] URL 규격 검증 게이트 — 비URL 임의 문자열은 즉시 ValueError.
        *  dedup=True 이면 중복 타겟을 제거한다.
        *  의도 해소는 normalize_target_url 1함수 — 카드 출처(v+list+pp)는
           통째로, 주소창 복사(v+list 맨몸)·회차 지정(index)·믹스(RD)는 단독으로.
           LL/WL은 여기서 막지 않고 worker가 카드 이전에 차단한다. """
        targets = []
        if os.path.isfile(raw_text) and raw_text.lower().endswith(".txt"):
            try:
                with open(raw_text, "r", encoding="utf-8") as f:
                    for l in f:
                        t = l.strip()
                        if t and not t.startswith("#"):
                            targets.append(
                                "https://" + t if t.startswith("www.") else t
                            )
            except Exception as e:
                raise ValueError(f"TXT read fail: {e}") from e
        else:
            for l in raw_text.splitlines():
                t = l.strip()
                if t:
                    targets.append("https://" + t if t.startswith("www.") else t)

        # [v3.8.0 게이트] 검증 실패 항목 전수 수집 — 한 줄이라도 비URL이면
        # 전체 배치를 시작하지 않는다 (무검증 억지 다운로드 차단).
        invalid = [t for t in targets if not _is_valid_url(t)]
        if invalid:
            bad = invalid[0][:40] + ("..." if len(invalid[0]) > 40 else "")
            raise ValueError(f"Invalid URL format: {bad}")

        # [핵심] URL 의도 해소 정규화 — normalize_target_url 1함수.
        # 카드 출처(v+list+pp)는 통째로, 주소창 복사(v+list 맨몸)·회차
        # 지정(index)·믹스(RD)는 단독으로. LL/WL은 worker가 카드 이전에 차단.
        targets = [normalize_target_url(u) for u in targets]

        if dedup:
            targets = list(dict.fromkeys(targets))
        return targets

    ### ── 다운로드 워커 생명주기 ─────────────────────────────────
    def spawn_worker(
        self,
        targets,
        cfg,
        video_id,
        audio_id,
        is_live_hint=False,
        v_spec=None,
        audio_desc="",
        live_session_stats=None,
    ):
        """DownloadWorker 생성 + 시그널 연결 + 구동."""
        # [v4.0.0 Phase 3 / Task 3.2] Worker가 View 메서드를 직접 참조하지 않게.
        # 완료 신호는 EventBus로만 전달한다 (Phase 1에서 이미 구현됨).
        # MainWindow가 DownloadFinished를 구독해 UI 상태를 스스로 갱신한다.
        # [좀비 교차 차단 — 실측] 교체되는旧 워커가 살아 있으면 먼저 무력화한다.
        # begin_download의 canceled=False 송신이旧 슬롯에도 닿아 중단됐던
        # 다운로드가 되살아나고(부활), 옛 틱이 화면을 어지럽힌다.
        # 직접 플래그 + 슬롯 해제만 한다. wait()/terminate() 금지(§62).
        # 옛 워커의 뒤늦은 종료 통지는 세대 판정으로 버린다.
        old = self.worker_dl
        if old is not None:
            try:
                _old_alive = bool(old.isRunning())
            except Exception:  # noqa: BLE001 — 상태 조회 실패 시 정리 스킵
                _old_alive = False
            if _old_alive:
                try:
                    _old_state = getattr(old, "_live_state", None)
                    if isinstance(_old_state, dict):
                        _old_state["canceled"] = True
                except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
                    logger.debug("noqa: BLE001, S110 — 플래그 실패 무시", exc_info=True)
                    pass
                for _sig_name, _slot_name in (
                    ("canceled_changed", "_on_canceled"),
                    ("skip_changed", "_on_skip"),
                    ("paused_changed", "_on_paused"),
                ):
                    try:
                        _sig = getattr(self, _sig_name, None)
                        _slot = getattr(old, _slot_name, None)
                        if _sig is not None and _slot is not None:
                            _sig.disconnect(_slot)
                    except Exception:  # noqa: BLE001, S110 — 미연결 해제 무시
                        logger.debug("noqa: BLE001, S110 — 미연결 해제 무시", exc_info=True)
                        pass
                try:
                    from minint.infra.os_platform import kill_tree

                    _old_ctx = getattr(old, "_ctx", None)
                    _procs = (
                        getattr(old, "_live_proc", None),
                        getattr(_old_ctx, "_live_proc", None)
                        if _old_ctx is not None else None,
                    )
                    for _p in _procs:
                        if _p is None:
                            continue
                        try:
                            kill_tree(_p)
                        except OSError:
                            logger.debug("silent OSError", exc_info=True)
                            pass
                    try:
                        old._live_proc = None
                    except Exception:  # noqa: BLE001, S110 — 핸들 정리 실패 무시
                        logger.debug("noqa: BLE001, S110 — 핸들 정리 실패 무시", exc_info=True)
                        pass
                except Exception:  # noqa: BLE001, S110 — 킬 실패 무시
                    logger.debug("noqa: BLE001, S110 — 킬 실패 무시", exc_info=True)
                    pass
        self._dl_gen = int(getattr(self, "_dl_gen", 0) or 0) + 1
        w = DownloadWorker(
            targets,
            cfg,
            state_dict=None,  # 새 신호 기반 상태 사용
            v_sel=video_id,
            a_sel=audio_id,
            is_live_hint=is_live_hint,
            v_spec=v_spec,
            audio_desc=audio_desc,
            canceled_signal=self.canceled_changed,
            skip_signal=self.skip_changed,
            paused_signal=self.paused_changed,
            live_session_stats=live_session_stats,
        )
        # Qt Signal 직결 제거 — 버스 발행(_forward_finished 세대 판정)만 남김
        try:
            w._gen = int(getattr(self, "_dl_gen", 0) or 0)
        except Exception:  # noqa: BLE001, S110 — 세대 기록 실패 무시
            logger.debug("noqa: BLE001, S110 — 세대 기록 실패 무시", exc_info=True)
            pass
        w.finished_all.connect(lambda _s, _f: self._forward_finished(w, _s, _f))
        self.worker_dl = w
        w.start()

    def _forward_finished(self, worker, success_count, fail_count) -> None:
        """좀비 종료 통지 차단 — 현 세대 워커가 아니면 버린다 (F12 기록만).

        교체된旧 워커가 뒤늦게 죽으면 그 종료 통지가 새 다운로드의
        running을 끄고 입력창을 비우는 등 UI 상태를 오염시킨다 (실측).
        §68 좀비 침묵: 발행 자체를 막고 F12에만 남긴다.
        """
        try:
            if getattr(worker, "_gen", None) != getattr(self, "_dl_gen", None):
                try:
                    from minint.foundation.diagnostics.raw_log_handler import (
                        log_f12_net,
                    )

                    log_f12_net(
                        f"[dl] stale worker finish ignored "
                        f"(gen {getattr(worker, '_gen', '?')})"
                    )
                except Exception:  # noqa: BLE001, S110 — 진단 실패 무시
                    logger.debug("noqa: BLE001, S110 — 진단 실패 무시", exc_info=True)
                    pass
                return
        except Exception:  # noqa: BLE001, S110 — 판정 실패 시 발행(안전측)
            logger.debug("noqa: BLE001, S110 — 판정 실패 시 발행(안전측)", exc_info=True)
            pass
        self._emit_bus_download_finished(success_count, fail_count)

    @staticmethod
    def _emit_bus_download_finished(success_count, fail_count) -> None:
        try:
            from minint.core import event_bus as _bus_mod

            _bus_mod.emit(_bus_mod.DownloadFinished(
                success_count=int(success_count), fail_count=int(fail_count)
            ))
        except Exception:  # noqa: BLE001, S110 — 버스 발행 실패가 완료 보고를 막지 않음
            logger.debug("noqa: BLE001, S110 — 버스 발행 실패가 완료 보고를 막지 않음", exc_info=True)
            pass

    def begin_download(self):
        self._set_running(True)
        self._set_canceled(False)
        self._set_paused(False)
        self._set_skip(False)

    def end_download(self):
        self._set_running(False)
        self._set_canceled(False)
        self._set_paused(False)
        self._set_skip(False)

    def on_download_finished(self, success_count, fail_count):
        """다운로드 완료 후 상태 정리 (View → Controller 이관)."""
        self.end_download()

        # [v4.0.0 Phase 3 / Task 3.1] View 직접 쓰기 제거.
        # 분석 데이터 초기화는 DownloadFinished 이벤트를 받은 View가 스스로 수행한다.
        # Controller는 내부 상태만 정리하고 이벤트 발행은 Phase 1에서 이미 구현됨.

    def request_cancel(self):
        if self.running:
            self._set_canceled(True)
        elif self.analyzing:
            self._terminate_analyzer()

    def request_pause(self):
        """일시중지 요청 — 실행 중일 때만. 분석 중에는 무시된다.

        취소와 달리 임시 파일(.part)을 지우지 않으므로 재시작이
        중단점에서 이어받는다. 라이브는 pausable 스트림이 아니라
        View에서 abort로 우회한다 (여기서는 플래그만 세운다).
        """
        if self.running:
            self._set_paused(True)

    def request_skip(self):
        if self.running:
            self._set_skip(True)

    def shutdown(self, wait_ms=1000):
        """앱 종료 시 활성 스레드 안전 중단 (closeEvent용)."""
        if self.worker_dl and self.worker_dl.isRunning():
            self._set_canceled(True)
            self.worker_dl.wait(wait_ms)
        try:
            for z in list(getattr(self, "_zombie_analyzers", None) or []):
                try:
                    if z.isRunning():
                        z.wait(min(500, wait_ms))
                except Exception:  # noqa: BLE001, S110 — 무시
                    logger.debug("noqa: BLE001, S110 — 무시", exc_info=True)
                    pass
        except Exception:  # noqa: BLE001, S110 — 무시
            logger.debug("noqa: BLE001, S110 — 무시", exc_info=True)
            pass

        # POT 서버 워커 정리는 POTCoordinator.cancel()이 담당 (MainWindow.closeEvent에서 호출)
