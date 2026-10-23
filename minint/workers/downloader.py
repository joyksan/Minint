##### downloader.py - 다운로드 백그라운드 스레드
"""배치 다운로드 실행 워커 (DownloadWorker).

- 대상 평탄화·개별 분기(_td), 진행 틱(_pe), 배치 마감(_fin)을 worker 인자
  방식으로 호출하는 껍데기 오케스트레이션.
- [분리] YtLoggerBridge·AnalyzeWorker → analyzer.py / yt_logger_bridge.py.
  라우팅·종속 헬퍼는 각각의 전용 모듈에서만 import한다 (미사용 임포트 금지).
"""
import copy

from PySide6.QtCore import QThread, Signal

import minint.pipeline.finalizer_handler as _fin
import minint.pipeline.progress_emitter_service as _pe
import minint.pipeline.target_downloader as _td
from minint.foundation.diagnostics import raw_log_handler as raw_log
from minint.foundation.diagnostics.log_emitter_service import emit_error_warn
from minint.foundation.site_detector import _dl_platform
from minint.foundation.speed_window import SpeedWindow
from minint.infra.provisioning.orchestrator import DependencyOrchestrator
from minint.infra.watchdog import GATE_TIMEOUT_SEC, LivenessWatchdog
from minint.infra.ytdlp.logger_bridge import YtLoggerBridge
from minint.pipeline.target_downloader.error import _emit_error_log

# [P3-15b] `plugin_dirs` 차단 코드 제거.
# analyzer와 같은 사유였다 — venv의 구 getpot bgutil 플러그인이 모든
# 추출에 자동 로딩되어 deno PO 생성을 돌렸다. 이제 실행은 **바이너리
# subprocess**이고, 플러그인 로딩 경로는 exe 옆 `yt-dlp-plugins/`로
# 한정된다(ADR-008). P3-15d에서 그 경로로 배선한다.
# [여기서 YoutubeDL을 만들지 않는 이유] 이 워커는 분석 결과로 **옵션**을
# 만들고, 실제 실행은 `sites.youtube_vod`가 한다. 이 모듈은
# yt_dlp를 호출하지 않는다.

def _commit_to_media_library(ctx, item) -> None:
    """[v4.0.0 Phase 5] 다운로드 성공 미디어 레코드 라이브러리 원자적 커밋."""
    import datetime
    import os

    from minint.core import media_library

    url = getattr(item, "url", None) or (item.get("url") if isinstance(item, dict) else str(item))
    # [제목 운반] flat 저장자산 제목이 있으면 그걸 쓴다 —
    # 워커 분류 객체는 bare URL에서 "untitled"라 기록이 무제목이 됐다.
    try:
        _mi = (getattr(ctx, "cfg", None) or {}).get("member_info") or {}
        _ct = (_mi.get(str(url) or "") or {}).get("title") or ""
    except Exception:  # noqa: BLE001 — 조회 실패 시 항목 제목
        _ct = ""
    title = (_ct or getattr(item, "title", None)
             or (item.get("title") if isinstance(item, dict) else "")
             or "video")
    item_id = getattr(item, "id", None) or (item.get("id") if isinstance(item, dict) else "") or url

    # 최종 파일 경로 추적
    file_path = (
        getattr(ctx, "_pp_last_file", None)
        or getattr(ctx, "current_file", None)
        or (item.get("file_path") if isinstance(item, dict) else "")
        or ""
    )
    if not file_path or not os.path.exists(file_path):
        return

    file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0

    record = media_library.MediaRecord(
        id=str(item_id),
        title=str(title),
        url=str(url),
        file_path=str(file_path),
        file_size=file_size,
        duration=int(getattr(item, "duration", 0) or 0),
        thumbnail_path=str(getattr(item, "thumbnail", "") or ""),
        downloaded_at=datetime.datetime.now().astimezone().isoformat(),
        uploader=str(getattr(item, "uploader", "") or ""),
        format=str(getattr(item, "format", "") or ""),
        platform=str(_dl_platform(url)),
    )
    media_library.add_record(record)


def _report_batch_result(ctx, done, total, success, fail) -> None:
    """[P6] 배치 결과 1줄 갱신 — 복수 타겟일 때만. 단일이면 결론줄이 맡는다.

    클릭-열기는 최신 확정 파일로 잇는다 (개별줄 강등분 대체).
    """
    if total <= 1:
        return
    try:
        url = getattr(ctx, "current_url", "") or ""
        path = (getattr(ctx, "_pp_last_file", None)
                or getattr(ctx, "_last_finished_path", None))
        ev = _pe.emit_dl(
            status="RUN",
            scope=_dl_platform(url),
            msg=(f"▪ {done}/{total} downloading... "
                 f"({success} success {fail} fail)"),
        )
        if path:
            ev.media_ref = str(path)
        raw_log.raw(
            "dl", ev,
            to_tui=True,
            component_id=_pe.batch_slot(ctx),
            is_progress=True,
        )
    except Exception:  # noqa: BLE001, S110 — 슬롯 실패가 다운로드를 막지 않음
        logger.debug("noqa: BLE001, S110 — 슬롯 실패가 다운로드를 막지 않음", exc_info=True)
        pass


class DownloadWorker(QThread):
    # [v3.3.0] 로그는 raw 버스(raw_log.raw) 단일 경유 — log_concise/log_full 시그널 폐기.
    finished_all = Signal(int, int)

    def __init__(
        self,
        targets,
        cfg,
        state_dict=None,  # 호환용: dict 또는 SessionState 또는 None
        v_sel="auto",
        a_sel="auto",
        is_live_hint=False,
        v_spec=None,
        audio_desc="",
        canceled_signal=None,  # Signal(bool) — 취소 신호 수신용
        skip_signal=None,      # Signal(bool) — 스킵 신호 수신용
        paused_signal=None,    # Signal(bool) — 일시중지 신호 수신용
        live_session_stats=None,
    ):
        super().__init__()
        self.targets = targets
        self.cfg = copy.deepcopy(cfg) if isinstance(cfg, dict) else cfg
        self._state_dict = None  # 아래 SessionState 흡수 후 확정된다 (C-3).
        self.v_sel = v_sel
        self.a_sel = a_sel
        self.audio_desc = str(audio_desc or "")
        self.v_spec = v_spec or {}
        self.is_live_hint = bool(is_live_hint)
        self.live_session_stats = live_session_stats
        self.current_file = None
        self._meta_logged = False
        self._last_tick_t = 0.0
        self._speed_win = SpeedWindow()
        self._tick_file = None
        self._tick_last = 0
        self.live_partially_saved = False
        self.logger = YtLoggerBridge()  # [v3.3.0] 버스 직행 — 시그널 인자 폐기
        self.total_count = len(targets)
        self.current_idx = 1
        self.current_url = None
        self._live_proc = None  # 라이브 녹화 프로세스 핸들 (앱 종료 시 정리용)
        self._ctx = None  # [A4] DownloadContext 참조 — 라이브 proc는 ctx에 부착된다
        # [live 상태 dict] 취소/스킵 플래그의 단일 진실 — property가 매번 새 dict를
        # 만들면 ctx가 옛 스냅샷을 들고 hook 틱이 취소를 못 본다 (실측: ESC 무반응).
        # _on_canceled/_on_skip이 이 dict를 직접 갱신하고, property·ctx가 공유한다.
        self._live_state = {
            "canceled": False, "skip": False, "paused": False,
            "running": True, "analyzing": False, "picking": False,
        }
        if state_dict is not None and not isinstance(state_dict, dict):
            # [C-3] SessionState 스냅샷 1회 흡수 — 하류 16곳이 `state[".."]`
            # 인덱싱이라 그대로 넘기면 TypeError. frozen 스냅샷은 신호로
            # 갱신될 수 없으니 live dict에 흡수하고 버린다.
            try:
                for _k in ("canceled", "skip", "paused"):
                    self._live_state[_k] = bool(getattr(state_dict, _k, False))
            except Exception:  # noqa: BLE001, S110 — 흡수 실패 시 기본값
                logger.debug("noqa: BLE001, S110 — 흡수 실패 시 기본값", exc_info=True)
                pass
            state_dict = None
        self._state_dict = state_dict
        # [Watchdog] 다운로드 진행용 워치독 — 게이트/분석 타임아웃 연장
        self._download_watchdog = LivenessWatchdog(GATE_TIMEOUT_SEC, 0.0)
        self._dependency_orchestrator = DependencyOrchestrator()
        
        # 신호 기반 상태 수신 (SessionState 패턴)
        self._canceled = False
        self._skip = False
        self._paused = False
        if canceled_signal:
            canceled_signal.connect(self._on_canceled)
        if skip_signal:
            skip_signal.connect(self._on_skip)
        if paused_signal:
            paused_signal.connect(self._on_paused)

    @property
    def state(self):
        """하위 호환: state_dict 또는 SessionState 모두 지원."""
        if self._state_dict is not None:
            return self._state_dict
        # live dict 공유 — 스냅샷 반환 금지 (위 참조).
        return self._live_state

    def _on_canceled(self, val: bool):
        self._canceled = val
        try:
            self._live_state["canceled"] = bool(val)
        except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
            logger.debug("noqa: BLE001, S110 — 플래그 실패 무시", exc_info=True)
            pass

    def _on_skip(self, val: bool):
        self._skip = val
        try:
            self._live_state["skip"] = bool(val)
        except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
            logger.debug("noqa: BLE001, S110 — 플래그 실패 무시", exc_info=True)
            pass

    def _on_paused(self, val: bool):
        self._paused = val
        try:
            self._live_state["paused"] = bool(val)
        except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
            logger.debug("noqa: BLE001, S110 — 플래그 실패 무시", exc_info=True)
            pass

    def extract(self):
        """파이프라인 모듈에 넘길 DownloadContext를 생성한다 (D: 명시적 계약)."""
        from minint.pipeline.dl_context import DownloadContext

        return DownloadContext(
            cfg=self.cfg,
            v_sel=self.v_sel,
            a_sel=self.a_sel,
            v_spec=self.v_spec,
            audio_desc=self.audio_desc,
            logger=self.logger,
            current_url=self.current_url or "",
            current_file=self.current_file,
            state=self.state,
            speed_win=self._speed_win,
            total_count=self.total_count,
            current_idx=self.current_idx,
            is_live_hint=self.is_live_hint,
            live_partially_saved=self.live_partially_saved,
            live_session_stats=self.live_session_stats,
            targets=self.targets,
            finished_all=self.finished_all,
            task_id=str(
                getattr(self, "_task_id", "")
                or (self.cfg.get("task_id") if isinstance(self.cfg, dict) else "")
                or ""
            ),
            member_map=dict(
                getattr(self, "_member_map", None)
                or (self.cfg.get("member_map") if isinstance(self.cfg, dict) else None)
                or {}
            ),
            batch_id=str(
                getattr(self, "_batch_id", "")
                or (self.cfg.get("batch_id") if isinstance(self.cfg, dict) else "")
                or ""
            ),
            _download_watchdog=self._download_watchdog,
            _gate_watchdog=self._download_watchdog,
            _live_watchdog=self._download_watchdog,
            _analysis_watchdog=self._download_watchdog,
            dependency_orchestrator=self._dependency_orchestrator,
        )


    def run(self):
        """DownloadWorker 메인 스레드 — 세션 종료 통지는 반드시 정확히 한 번."""
        ctx = None
        failed_targets = []
        success_count = 0
        # [C-1] finally 참조 전 선행 초기화 — extract/expand 실패 시
        # 미바인드 UnboundLocalError로 finalize가 유실됐다.
        skip_targets = []
        def report_error(message):
            # 로그 장애가 제어용 종료 통지를 막아서는 안 된다.
            try:
                # [v3.8.1] 표준 에러 헬퍼로 변환 + [P1] 원문 분류 — TUI는
                # 코드+액션 요약만, 원문은 detail(F12)로. 분류 불능은
                # 폴백 코드 요약이 나간다 (RAW가 아니다 — detail이 산다).
                from minint.foundation.diagnostics.error_log_handler import (
                    _TUI_ACTION,
                    ErrorCode,
                    classify,
                )
                from minint.foundation.diagnostics.log_emitter_service import (
                    emit_error_standard,
                )
                raw = str(message or "")
                err = classify(raw, fallback=ErrorCode.DOWNLOAD_FAILED)
                ev = emit_error_standard(
                    "DL", _dl_platform(""),
                    err.code.value, _TUI_ACTION.get(err.code, ""),
                )
                if raw:
                    ev.detail = raw
                raw_log.raw("dl", ev, to_tui=True)
            except Exception:  # noqa: BLE001, S110 — 로그 장애가 종료 통지를 막지 않음
                logger.debug("noqa: BLE001, S110 — 로그 장애가 종료 통지를 막지 않음", exc_info=True)
                pass

        try:
            # [Watchdog] 다운로드 시작 시 게이트 워치독 리셋
            self._download_watchdog.reset()
            ctx = self.extract()
            self._ctx = ctx
            ctx.targets = _td.expand_targets(ctx)
            self.targets = ctx.targets
            self.total_count = len(self.targets)
            ctx.total_count = self.total_count

            failed_targets = []
            skip_targets = []
            success_count = 0

            # [T3] 결론줄 선행 — 바와 동시 등장 (0/N). 단일이면 헬퍼가 조용.
            _report_batch_result(ctx, 0, self.total_count, 0, 0)

            for idx, item in enumerate(self.targets, 1):
                # ClassifiedTarget에서 URL 추출
                url = item.url if hasattr(item, 'url') else (item.get("url") if isinstance(item, dict) else str(item))
                ctx.advance_target(idx, url)
                self.current_idx = ctx.current_idx
                self.current_url = ctx.current_url

                if self.state["canceled"]:
                    break
                # [일시중지] 항목 경계에서도 멈춘다 — hook raise가 주 경로,
                # 여기는 틱 사이 경계용. .part는 지우지 않는다 (이어받기).
                try:
                    _state_obj = self.state
                    _paused = (_state_obj.get("paused")
                               if isinstance(_state_obj, dict)
                               else getattr(_state_obj, "paused", False))
                except Exception:  # noqa: BLE001 — 판정 실패 시 진행 계속
                    _paused = False
                if _paused:
                    break
                if self.state["skip"]:
                    self.state["skip"] = False
                    raw_log.raw(
                        "dl",
                        _pe.emit_dl("SKIP", scope=_dl_platform(url), msg=f"skipped ({idx}/{self.total_count})"),
                        to_tui=True,
                    )
                    skip_targets.append((url, "user skip"))
                    _report_batch_result(
                        ctx, idx, self.total_count, success_count,
                        len(failed_targets))
                    continue

                # [Watchdog] 실제 대상 진입 전 하트비트
                self._download_watchdog.heartbeat()
                # [P7] 파일 전환 즉시 바 리셋 — 전 파일 100% dwell 제거.
                # 제목은 첫 틱이 채운다 (0.25s 내).
                # [브랜드 1회] 작업 opener(분석카드·▪줄)가 브랜드를 맡고
                # 후속줄은 블랭크 — 발행자가 선언한다 (렌더 추론 금지).
                try:
                    from minint.pipeline.classifier_service import ContentKind
                    is_live_item = (
                        getattr(item, "kind", None) is ContentKind.LIVE
                        or bool(getattr(ctx, "is_live_hint", False))
                    )
                    if is_live_item:
                        from minint.foundation.diagnostics.log_emitter_service import (
                            make_bouncing_bar,
                        )
                        _bar = make_bouncing_bar(0)
                        _seed = _pe.emit_dl(
                            status="RUN",
                            scope=_dl_platform(url),
                            msg=f"{_bar} · recording",
                            speed="",
                            pct=None,
                            bar_frac=None,
                            is_status=True,
                        )
                    else:
                        _seed = _pe.emit_dl(
                            status="RUN",
                            scope=_dl_platform(url),
                            msg="",
                            speed="",
                            pct=0.0,
                            bar_frac=0.0,
                            is_status=True,
                        )
                    _seed.is_continuation = True
                    raw_log.raw(
                        "dl",
                        _seed,
                        to_tui=True,
                        component_id=_pe.dl_slot(ctx),
                        is_progress=True,
                    )
                except Exception:  # noqa: BLE001, S110 — 리셋 실패 무시
                    logger.debug("noqa: BLE001, S110 — 리셋 실패 무시", exc_info=True)
                    pass
                result = _td.download_target(ctx, item, failed_targets, skip_targets)
                if result is True:
                    success_count += 1
                    try:
                        _commit_to_media_library(ctx, item)
                    except Exception:  # noqa: BLE001, S110
                        logger.debug("noqa: BLE001, S110", exc_info=True)
                        pass
                    # [멤버 생방송] 항목 성공 즉시 DONE — 카드 [n/N] 전진.
                    # 없으면 전량 종료까지 [1/N] 고착 (실측).
                    try:
                        _pe.emit_member_done(ctx, url)
                    except Exception:  # noqa: BLE001, S110 — 발행 실패 무시
                        logger.debug("noqa: BLE001, S110 — 발행 실패 무시", exc_info=True)
                        pass
                elif result == "skip":
                    # download_target 내부에서 skip 로그 출력 및 skip_targets 수집 완료
                    pass
                # [Watchdog] 대상 완료 후 하트비트
                self._download_watchdog.heartbeat()
                _report_batch_result(
                    ctx, idx, self.total_count, success_count,
                    len(failed_targets))
        except _pe.UserCanceledDownload:
            # [B6] 취소는 실패가 아니다 — 전용 예외 우선 처리 (문자열 매칭 폐지).
            # hook이 취소를 raise하면 여기서 정리 없이 통과한다.
            logger.debug("사용자 취소 — 다운로드 중단", exc_info=True)
            pass
        except _pe.UserPausedDownload:
            # [일시중지] 취소와 같은 탈출이지만 정리 없이 통과한다.
            # .part·조각을 지우지 않으므로 재시작이 중단점에서 이어받는다.
            logger.debug("사용자 일시중지 — 다운로드 중단", exc_info=True)
            pass
        except Exception as ex:  # noqa: BLE001
            # [B6] 1차 판정은 구조 신호 — 문자열 매칭("CANCELED_BY_USER"/한글) 폐지.
            if not self.state["canceled"]:
                _emit_error_log(ctx, self.current_url or "", str(ex), failed_targets)
                report_error(str(ex))
        finally:
            try:
                if ctx is not None:
                    ctx.failed_urls = [u for u, *_ in failed_targets]
            except Exception:  # noqa: BLE001, S110 — 적재 실패 무시
                logger.debug("noqa: BLE001, S110 — 적재 실패 무시", exc_info=True)
                pass
            try:
                if ctx is not None:
                    _fin.finalize(ctx, self.total_count, failed_targets, success_count, skip_targets=skip_targets, notify=False)
                else:
                    # [C-2] extract 실패 — 최소 ctx로 결론 마감 (유실 금지).
                    # 비어 있어도 "success: 0, fail: 1" 결론 1줄이 난다.
                    from minint.pipeline.dl_context import DownloadContext

                    _ectx = DownloadContext(
                        cfg=self.cfg if isinstance(self.cfg, dict) else {})
                    _fin.finalize(_ectx, 0, failed_targets, success_count,
                                  skip_targets=skip_targets, notify=False)
            except Exception as ex:  # noqa: BLE001
                report_error(f"finalization error: {ex}")
            finally:
                self.finished_all.emit(success_count, len(failed_targets))

    def kill_live_process(self):
        """[A4] 라이브 녹화 프로세스 정리 — worker·ctx 양쪽 핸들을 모두 킬."""
        from minint.infra.os_platform import kill_tree

        handles = (self._live_proc, getattr(getattr(self, "_ctx", None), "_live_proc", None))
        for proc in handles:
            if proc is None:
                continue
            try:
                kill_tree(proc)
                raw_log.raw(
                    "dl",
                    emit_error_warn("DL", "FFMP", "live recorder killed", "worker terminated"),
                    to_tui=True,
                )
            except OSError:
                # 프로세스가 이미 종료되었거나 권한 부족일 때만 안전하게 무시
                logger.debug("라이브 녹화 프로세스 종료 실패(이미 종료/권한)", exc_info=True)
                pass
        self._live_proc = None

    def terminate(self):
        """스레드 강제 종료 시 라이브 녹화 프로세스도 함께 정리."""
        self.kill_live_process()
        super().terminate()
