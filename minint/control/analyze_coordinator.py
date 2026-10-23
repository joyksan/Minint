### analyze_coordinator.py - 분석 워치독·진행 슬롯 Coordinator
"""[Seam G-2, step 1] MainWindow의 분석 생명주기 책임을 분리하는 모듈.

합성(Composition) 패턴으로 MainWindow(또는 duck-typing 호환 객체)를 주입받아
동일한 동작을 100% 보존하며 수행한다 (Pure Move).
MainWindow에는 위임 껍데기만 남겨 호출부·테스트를 건드리지 않는다.
"""
from __future__ import annotations

from typing import Any

from minint.core.content_type import _media_kind_for_display, detect_log_content_kind
from minint.core.media import playlist_second_line
from minint.core.task_model import InvalidStateTransitionError, TaskState
from minint.core.task_model import needs_pot as _needs_pot
from minint.core.url_normalizer import (
    normalize_target_url,
    same_target,
    strip_playlist_context,
)
from minint.foundation.diagnostics import error_log_handler as log_error
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.foundation.diagnostics import raw_log_handler as raw_log


class AnalyzeCoordinator:
    """분석 워치독 무장/해제 및 enrich 진행 슬롯 Coordinator (Seam G-2)."""

    def __init__(self, win: Any) -> None:
        self.win = win

    def arm_analysis_watchdog(self):
        """[Watchdog] 분석 스폰 1회 무장 — 이후 만료 판정은 폴링이 담당한다."""
        win = self.win
        win._ensure_gate_state().arm_analysis()
        try:
            win._analysis_tick_nm = None
        except Exception:  # noqa: BLE001, S110 — 보관 초기화 실패 무시
            pass
        try:
            import time as _time

            win._analysis_started_at = _time.monotonic()
        except Exception:  # noqa: BLE001 — 시각 실패 시 틱 생략
            win._analysis_started_at = None

    def disarm_analysis_watchdog(self):
        """[Watchdog] 분석 마감(성공/실패/만료) 해제 — 만료의 영속 재판정을 끊는다."""
        self.win._ensure_gate_state().disarm_analysis()

    def preflight_deps_check(self) -> bool:
        """[Seam G-2] 런타임 deps 무결성 사전 체크 — 실패 시 알림 후 False."""
        from minint.infra.updater import verify_deps_integrity

        win = self.win
        ok, missing = verify_deps_integrity()
        if not ok:
            win.append_concise_log(
                log_emitter.emit_event("DEPS", "FAIL", "DEPS", f"deps missing: {', '.join(missing)}"),
                False,
                True,
            )
            # 다이얼로그는 뷰(win) 소유 — control→ui import 금지 (layering).
            try:
                _show = getattr(win, "_show_deps_missing_notice", None)
                if callable(_show):
                    _show(missing)
            except Exception:  # noqa: BLE001, S110 — 다이얼로그 표시 실패는 deps 게이트만 유지
                pass
            return False
        self._recheck_updates_if_unknown()
        return True

    def _recheck_updates_if_unknown(self) -> bool:
        """[T-C14] 최신성 판정이 UNKNOWN인 기동 — 런타임에서 한 번 더 묻는다.

        [왜 여기인가] 최신 버전 조회는 **세션당 1회**(기동)가 원칙이다. 매
        분석마다 네트워크를 치면 진행 중 다운로드와 대역폭을 다툰다. 그런데
        조회 실패(오프라인)는 판정이 아니라 **판정 불가**다 — 게이트는 열되
        READY에 고지하고(`update check unavailable`), 이 경로가 판정을
        되찾을 기회다. 재시도 자격은 UNKNOWN 하나뿐이다.

        [IDLE 가드를 두지 않는 이유] 판정 중 수급이 다운로드를 방해하는지는
        판단하지 않는다. yt_dlp는 이미 in-process로 import돼 있고 ffmpeg
        subprocess는 inode를 쥔다 — 수급은 진행 중 다운로드를 깨지 않는다.
        그래서 상태를 보고 미루지 않고, 한 줄로 알린 뒤 그냥 한다.
        """
        win = self.win
        try:
            coord = getattr(win, "_startup_coord", None)
            state = getattr(coord, "_state", None)
            if coord is None or state is None:
                return False
            if getattr(state, "freshness", "fresh") != "unknown":
                return False
            if getattr(win, "_update_recheck_started", False):
                return False
            worker = getattr(win, "update_worker", None)
            if worker is not None and worker.isRunning():
                return False
            win._update_recheck_started = True
            win.append_concise_log(
                log_emitter.emit_event(
                    "DEPS", "RUN", "MAIN",
                    "update check unavailable — rechecking in background",
                ),
                False,
                False,
            )
            coord.start_update_check(win)
            return True
        except Exception:  # noqa: BLE001 — 재확인 실패가 분석을 막지 않는다
            return False

    def ensure_pot_for_info(self, info):
        """[Seam G-2] 분석 info POT 게이트 진단 (F12 전용) + 필요 시 서버 기동."""
        win = self.win
        info = info or {}
        platform_tag = win._platform_of_url() if hasattr(win, "_platform_of_url") else "YT"
        if platform_tag != "YT" or (getattr(win, "extracted_data", {}) or {}).get("is_playlist"):
            return
        needs_pot = _needs_pot(info)
        age_limit = info.get("age_limit") or 0
        availability = info.get("availability") or ""

        # 의미 있는 게이트나 가용성 상태가 없는 일반 영상은 콘솔 로깅 억제
        if not needs_pot and not availability and not age_limit:
            return

        # [v3.13.0 BUG-12] POT 게이트 진단은 **F12 전용**으로 격리한다.
        raw_log.raw(
            "pot-gate",
            log_emitter.emit_event(
                "POT", "RUN", "POT",
                f"gated={needs_pot} age_limit={age_limit if info else '-'} availability={availability or '-'}"),
            to_tui=False)

        if needs_pot:
            # [TUI 정책] 게이트 진행의 TUI 진실은 카드 L3 단일 — 상태줄 은퇴.
            raw_log.raw(
                "pot-gate",
                log_emitter.emit_event("POT", "RUN", "POT", "starting..."),
                to_tui=False,
            )
            win._pot_manager.ensure_ready("gate")

    def maybe_retry_analysis(self, err) -> bool:
        """[BUG-27] POT 서버 기동 후 1회만 재분석을 큐잉한다.

        [v3.13.0] 판정 입력은 문자열이 아니라 **ErrorCode**다. 이전엔
        `err_msg.lower()`에 마커가 들어있는지 세었다(§12-48 위반).
        """
        win = self.win
        if not isinstance(err, log_error.AnalysisError):
            err = log_error.classify(str(err))
        if err.code is not log_error.ErrorCode.BOT_CHECK:
            return False
        gs = win._ensure_gate_state()
        if gs.pot_retry_pending:
            return False
        url = win.action_bar.url_input.text().strip()
        # [정규 링크 재시도] 입력 폼 드리프트 방지 — 기존 정규화로 해소한
        # 링크로 스케줄한다 (매칭 폴백 없음).
        try:
            _norm = normalize_target_url(url)
            if _rlink_stripped := (_norm or "").strip():
                url = _rlink_stripped
                try:
                    win.action_bar.url_input.setText(url)
                except Exception:  # noqa: BLE001, S110 — 입력 반영 실패 무시
                    pass
        except Exception:  # noqa: BLE001, S110 — 정규화 실패 시 원문 유지
            pass
        if not gs.schedule_retry(url):
            return False
        # [F12 전용] 재시도 안내는 카드·FAIL 요약이 맡는다 — TUI 중복 방지.
        # 저수준 POT 가동 내역은 상세 로그로만 간다.
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        raw_log.raw(
            "pot",
            log_emitter.emit_event("POT", "RUN", "POT",
                                   "bot-check detected — starting pot server, retrying once"),
            to_tui=False,
        )
        if win._pot_manager.is_ready():
            # [다형성] win 경유 호출 — 대역·하위 클래스의 오버라이드를 살린다.
            win._run_pending_retry()
        else:
            win._pot_manager.ensure_ready("gate")
        return True

    def run_pending_retry(self):
        """[Followup-6] POT 준비 완료 후 보류 URL을 명시적으로 재분석한다."""
        win = self.win
        url = win._ensure_gate_state().consume_retry()
        if not url:
            return
        win.action_bar.url_input.setText(url)
        _retry_ev = log_emitter.emit_event("POT", "RUN", "YT", "retrying analysis with po token")
        # [슬롯 씨드] enrich 틱과 한 줄 — 별개 상태줄 고아 방지.
        _retry_ev.component_id = "analysis-progress"
        _retry_ev.is_progress = True
        win.append_concise_log(
            _retry_ev,
            is_status=True,
            is_error=False,
        )
        win._arm_analysis_watchdog()
        if not self.preflight_deps_check():
            return
        win._analysis_seq += 1
        win.ctrl.spawn_analyzer(url, win.cfg)
        win.update_ui_state()

    def seed_task_card_later(self, task_id: str) -> None:
        """지연 카드 시드 — singleShot(0)에서 호출된다.

        태스크가 그 사이 제거됐으면 조용히 끝낸다.
        """
        win = self.win
        try:
            if not hasattr(win, "task_manager"):
                return
            task = win.task_manager.get_task(task_id)
            if task is None:
                return
            from minint.control.card_events import emit_card

            emit_card("seed", task_id=task.task_id)
        except Exception:  # noqa: BLE001, S110 — 시드 실패 무시
            pass

    def is_url_analyzed(self, url: str | None = None) -> bool:
        """현재 URL이 성공적으로 분석 완료되어 유효한 메타데이터를 보유하는지 검증."""
        win = self.win
        if url is None:
            url = win.action_bar.url_input.text().strip() if hasattr(win, "action_bar") else ""
        if not url:
            return False
        cleaned = strip_playlist_context(url)
        base = getattr(win, "base_anim_url", "") or ""
        base_cleaned = strip_playlist_context(base)
        if not base or (base != url and base_cleaned != cleaned):
            return False
        if getattr(win, "_analysis_failed", False):
            return False
        data = getattr(win, "extracted_data", None) or {}
        if not isinstance(data, dict):
            return False
        has_info = bool(data.get("info"))
        has_entries = bool(data.get("is_playlist") or data.get("entries"))
        return has_info or has_entries

    def seed_analysis_status(self, url: str) -> None:
        """분석 상태줄 시드 — analyzing... 1줄 (브랜드 홀더).

        큐 경계 개행 이후에 부른다. 성공·실패 마감줄이 이 슬롯을
        덮어쓰므로 좀비를 남기지 않는다. 차단 안내는 시드를 거치지 않고
        독립 블록으로 브랜드를 직접 단다.
        """
        win = self.win
        kind = detect_log_content_kind(url)
        # [큐 경계 백스톱] opener에 새 큐 선언을 동봉한다 — 렌더가
        # 동기 separator 누락 시 멱등하게 보충한다 (위 LogEvent 주석).
        _anal_ev = log_emitter.emit_event(
            "ANAL", "RUN",
            win._platform_of_url(url) if hasattr(win, "_platform_of_url") else "YT",
            log_emitter.analysis_start_msg(kind),
        )
        _anal_ev.new_queue = True
        # [슬롯 씨드] enrich (n/N) 틱과 같은 슬롯 — 별개 줄이 아니라 제자리에서
        # 이어진다. 성공/실패/좀비 틱 가드가 이 슬롯 하나만 본다.
        _anal_ev.component_id = "analysis-progress"
        _anal_ev.is_progress = True
        win.append_concise_log(
            _anal_ev,
            is_status=True,
            is_error=False,
        )
        win.base_anim_url = url

    def is_stale_analyze_signal(self) -> bool:
        """유령 분석 결과 판별 — 지운 뒤 "stream analyzed"가 한 번 더 뜨는 버그 차단."""
        win = self.win
        if not win.ctrl.state.analyzing:
            return True
        return not bool(win.action_bar.url_input.text().strip())

    def clear_analysis_status_later(self) -> None:
        """지연 상태줄 정리 — singleShot(0)에서 호출된다 (순서 보장).

        카드 시드가 없는 분석(플레이리스트 마감)도 상태줄을 남기지 않는다.
        시드가 있는 분기는 여기서 먼저 치우고 시드가 카드만 쓴다.
        """
        win = self.win
        try:
            clear = getattr(getattr(win, "console", None), "clear_status_line", None)
            if callable(clear):
                clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass

    def stop_analysis_anim(self, ok=True):
        """[Seam G-2] ANAL 마감 조판 — F12 전용 결과 2줄 + 상태줄 정리 예약."""
        from minint.foundation.diagnostics.log_event import LogEvent

        win = self.win
        try:
            _clear = getattr(win, "_clear_analysis_progress_slot", None)
            if callable(_clear):
                _clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        if not ok:
            return

        data = win.extracted_data or {}
        info = data.get("info") or {}
        from minint.media.variant import split_variant_dicts

        v_rows, a_rows = split_variant_dicts(data.get("variants"))
        uploader = (
            info.get("channel_name")
            or info.get("uploader")
            or (info.get("channel") if isinstance(info.get("channel"), str) else (info.get("channel") or {}).get("channelName"))
            or info.get("uploader_id")
            or info.get("creator")
            or ""
        )
        title = info.get("title") or data.get("title") or ""

        # [v3.8.0 Hyper-Minimalist TUI] ANAL 마감 정갈 명세:
        #   1) OK   채널 · 제목              — [채널명] · 제목   ('analyzing ...' 덮어씀)
        #   2) OK   가용성(public/member 등) — POT 스코프 (YouTube 한정)
        #   3) OK   대표 포맷(해상도/fps/비트레이트/코덱) — 실무 표준 정렬
        availability = str(info.get("availability") or "").strip() or "-"
        platform_tag = win._platform_of_url() if hasattr(win, "_platform_of_url") else "YT"
        # [v3.13.0 BUG-21] 'analyzing {kind} complete!' 상태 줄을 **삭제**했다.
        #
        # [근본]
        #   'analyzing shorts...' (RUN, is_status=True)   ← 진행 중 표시
        #   'analyzing complete!'  (RUN, is_status=True)   ← 완료 표시 (레거시)
        #   '[채널] · 제목'         (OK,  is_status 없음)  ← 결과
        #
        #   완료 줄이 is_status라 진행 줄을 덮어쓰지만, **결과 줄은 is_status가
        #   아니라 새 줄로 추가**된다. 그래서 'analyzing complete!'이 화면에
        #   남았다. 창을 조절하면 reflow()가 버퍼를 다시 그리며 그 줄이
        #   튀어나왔다(사용자 화면).
        #
        #   완료 표시를 별도 줄로 만들면 "지금 분석 중인가, 끝났는가"를
        #   문장으로 표현해야 하는데, TUI에서는 **결과가 나온 것 자체**가
        #   완료 신호다. 진행 줄을 결과로 덮어쓰면 그一贯이 성립한다.
        # [v4.0.0 카드 단일화] 구 2줄 분석 카드는 TUI에 찍지 않는다 — 1번
        # 태스크 카드가 제목·스펙·진행을 모두 보여준다 (SSOT). 같은 내용은
        # F12 감사로그로만 남긴다 (to_tui=False — history/F12=전량 계약).
        # 'analyzing...' 상태줄은 카드 시드(seed_task_card→clear_status_line)가
        # 치운다. is_status 플래그는 F12 기록용으로 유지한다.
        if data.get("is_playlist"):
            # 1행은 제목만 — 개수·시간은 2행이 전담한다.
            meta_msg = f"[{uploader}] · {title}" if (title and uploader) else (title or uploader or "[playlist]")
        else:
            meta_msg = f"[{uploader}] · {title}" if (title and uploader) else (title or uploader or "unknown")
        # [v3.13.0 BUG-26 · 헤더 생략] ANAL 결과 3줄은 **하나를 설명하는 세 facet**
        # 이므로 scope를 전부 플랫폼(YT/CHZ)으로 통일하고, 2·3번째 줄은
        # is_continuation=True로 헤더(STAGE/STATUS/SCOPE)를 공백으로 비운다.
        #   1) [채널] · 제목
        #   2) [shorts] [public]        ← 헤더 생략
        #   3) [1920p60] · 522k · [AV1] ← 헤더 생략
        # 판정은 뷰가 하지 않는다 — 여기(발행 로직)가 플래그로 **선언**한다.
        raw_log.raw(
            "anal",
            LogEvent(
                stage="ANAL", status="OK", scope=platform_tag,
                # is_status=True — F12 기록용 플래그 유지. TUI 덮어쓰기는
                # 카드 시드가 담당한다 (위 카드 단일화 주석).
                msg=meta_msg, is_status=True, is_error=False,
            ),
            to_tui=False,
        )
        # [v4.0.0 Clean 2-Line 규격] 두 번째 줄: 해상도/비트레이트 │ 비디오코덱 │ 오디오코덱 │ 미디어종류(가용성)
        # 1행(제목/채널)에 이어 2행은 is_continuation=True로 헤더를 생략하여 단정한 2줄 카드로 조판한다.
        # 재생목록은 스펙 카드 대신 "▪ 총재생시간 · 구성" 줄을 낸다 (빈 카드 방지).
        if data.get("is_playlist"):
            summary_2nd_line = playlist_second_line(data)
            summary_spans = [(summary_2nd_line, "value")] if summary_2nd_line else []
        else:
            media_kind = _media_kind_for_display(win.base_anim_url or "", info, data)
            from minint.core.media import (
                card_field_widths,
                format_analysis_card_spans,
                split_display_lists,
            )

            _audio_mode = bool(win.cfg.get("audio_only", False))
            # [합성 결합표] 일반 모드면 파생 오디오는 표시에서 뺀다 —
            # V+A 한 파일이라 결합표가 진실이자 폭 예산이다.
            _dv, _da = split_display_lists(v_rows, a_rows, _audio_mode)
            summary_spans = format_analysis_card_spans(
                _dv, _da, media_kind=media_kind, availability=availability,
                # [실측 수정 3b] 폭은 전체 목록에서 — 이후 선택 변경에 흔들리지 않는다.
                widths=card_field_widths(v_rows, a_rows),
                # [A-1] 오디오 전용행 — 설정이 켜져 있으면 비디오를 보여주지 않는다.
                audio_only=_audio_mode,
            )
            summary_2nd_line = "".join(text for text, _role in summary_spans)
        if summary_2nd_line.strip():
            raw_log.raw(
                "anal",
                LogEvent(
                    stage="ANAL",
                    status="OK",
                    scope=platform_tag,
                    is_continuation=True,   # 헤더 생략 — 1번 줄의 연속 facet
                    msg=summary_2nd_line,
                    spans=tuple(summary_spans),
                    component_id=win._spec_component_id(),
                    is_error=False,
                ),
                to_tui=False,
            )
        # [작업 구분] 개행(큐 경계)은 on_analyze_success()가 stop_analysis_anim()
        # 직후에 1회 삽입한다. 여기 넣으면 stop_analysis_anim 소스와 뒤섞여
        # 호출 지점을 잃는다(실제로 v3.13.0 개발 중 잘못 배치된 이력이 있다).
        # [v3.13.0 BUG-17] 분석 결과 블록 철회 상태를 **삭제**했다.
        # 개행으로 큐를 나누고 'analyzing...'은 마감줄이 is_status로 덮어써서
        # "몇 블록을 지울지"를 기억할 필요가 없다. 순수한 추가열.
        # (BUG-20 — Irony: 남겨둔 철회 상태가 리사이즈 때 resurrect를 유발)
        # [v4.0.0 카드 단일화] 마감줄이 TUI를 떠나(F12 전용) 덮어쓰기가
        # 정리(clear)로 바뀌었다 — 아래 예약이 그 자리를 잇는다.
        # [v4.0.0 카드 단일화] TUI 상태줄('analyzing...') 정리 예약.
        # 구 마감줄이 그 자리를 덮는 대신 카드 시드가 잇는다 — 플리처럼
        # 시드가 없는 분기도 있으므로 여기서 직접 예약한다. 버스 큐 뒤에
        # 붙여 순서 보장 (카드 시드와 같은 singleShot(0) 계약).
        try:
            from PySide6.QtCore import QTimer

            QTimer.singleShot(0, win._clear_analysis_status_later)
        except Exception:  # noqa: BLE001, S110 — 정리 예약 실패 무시
            pass

    def run_analysis(self):
        """[Seam G-2] 분석 기동 단일 진입점 — 디바운스·가드·시드·스폰."""
        win = self.win
        url = win.action_bar.url_input.text().strip()
        if not url:
            return
        # [E-2 부분] 새 분석 시도는 안내 중복 억제 키를 리셋한다.
        win._last_guidance_key = None
        cleaned = normalize_target_url(url)
        if cleaned != url:
            url = cleaned
            # [에코 차단] 재기입이 textChanged를 쏴 디바운스 타이머를 다시
            # 걸면 같은 URL이 2회 돈다. 시그널을 잠그고 쓴다 (검증 스타일은
            # 이미 valid라 손해 없음).
            try:
                _inp = win.action_bar.url_input
                _inp.blockSignals(True)
                try:
                    _inp.setText(url)
                finally:
                    _inp.blockSignals(False)
            except Exception:  # noqa: BLE001, S110 — 재기입 실패 시 기존 텍스트로 진행
                pass
        if not win._preflight_deps_check():
            return
        # [v4.0.0 카드 단일화] 이미 분석된 URL은 재분석하지 않는다.
        # 카드 Start의 setText·Enter가 디바운스를 다시 쏴도 같은 분석을
        # 반복하지 않는다. 반복은 analyzing 유령 + 실행 중 절단(abort)을
        # 유발해 재생 큐에 섞여나왔다. 실패·미분석은 _is_url_analyzed가
        # False라 그대로 진행한다. 강제 재분석은 spawn 직접 경로가 맡는다.
        if self.is_url_analyzed(url):
            return
        # [GATE-SPAWN] 입력 게이트는 spawn_analyzer가 단독 소유 — 여기 중복 금지.
        win._live_session_stats = {"partial_saved": 0, "fail": 0, "success": 0}
        win.extracted_data = {"info": None, "variants": []}
        win._analysis_failed = False
        # [v3.12.8 BUG-1] 분석 단일 진입점.
        # run_analysis는 명시 경로(Enter·returnPressed·재시도)에서만 불린다.
        # 타이핑 자동 분석은 폐지 — 진행 중인 분석을 다시 시작하지 않도록
        # 가드로 막는다.
        if getattr(getattr(win.ctrl, "state", None), "analyzing", False):
            return
        # [이중 기동 차단 — 확정 진입] 보류 중인 디바운스 에코를 죽인다.
        # Enter(즉시)+타이머(지연) 2경로가 같은 URL을 두 번 돌리면 TUI는
        # 깜빡이고 F12는 append-only라 2줄이 영구 남는다. 소비(drop)로는
        # TUI만 가려질 뿐 발행 자체를 막지 못한다. 확정된 여기서 끈다.
        try:
            _tm = getattr(getattr(win, "action_bar", None), "_analyze_timer", None)
            if _tm is not None:
                _tm.stop()
        except Exception:  # noqa: BLE001, S110 — 타이머 정지 실패 무시
            pass
        # [v3.13.0 BUG-25 · 큐 경계 정책 — 단일 신호]
        #
        # [사용자 확정] "중요한 건 사용자 url 입력이 아니라, url 분석의 실제
        # 가동을 플래그화하는 거임. 그러면 이전 레거시 개행 로직들은 싹 지워도
        # 되는 거임. analyzing... 은 개행된 다음 줄에 등장한 뒤 덮어씌워지기만
        # 하면 되고. 개행 여부 판단은 로그가 몇 줄이냐? 뭐로 시작하냐? 가 아니라
        # 로직에서 내보내는 신호 그 자체로 가는 게 맞음."
        #
        # [계약] 큐 경계(개행 1줄)는 **분석이 실제로 도는 이 지점 하나**에서만
        # 만들어진다. 그 이전에는 종료 지점(on_analyze_success / on_analyze_error
        # / on_download_finished)에 개행을 넣었으나, 거기서는 판정이 필요했다:
        #   · separator는 동기로 도는데 결과 3줄은 비동기(raw_log → 데몬
        #     디스패처 → QueuedConnection)로 도착한다.
        #   · 그래서 '직전 줄이 상태 줄인가'로 문을 걸어야 했고, 그 판정이
        #     **ANAL 결과 줄 수에 의존**해 버그를 냈다.
        #     실측(2026-09-28): 재생목록(2줄) 사이 개행이 사라졌다.
        #       [nbuna Playlists]  ← 개행 없음 →  [nbuna Releases]
        #     단일 미디어(3줄)는 마지막이 AVAIL(일반 줄)이라 우연히 통과했다.
        #   → 개행을 '시작'으로 옮기면 판정 자체가 필요 없어진다.
        #
        # [동시 큐 처리] 분석과 다운로드가 겹치면 새 분석이 도는 배치를
        # 먼저 끊는다 (아래 배치 절단). 끊긴 옛 배치는 제자리에서
        # 마감되므로 큐 경계가 의미를 잃지 않는다.
        # [P4] 직전 실패 블록 제거 — 새 분석이 오면 FAIL 줄은 덮어쓴다.
        # 구분자 삽입보다 먼저 (구분자에서 멈추므로). 큐 경계 개행은 유지.
        # F12는 별도 저장이라 유지.
        try:
            if hasattr(win, "console") and hasattr(win.console, "drop_trailing_failures"):
                win.console.drop_trailing_failures()
        except Exception:  # noqa: BLE001, S110 — 정리 실패가 기동을 막지 않음
            pass
        # [배치 절단 — 사용자 확정 2026-10-10] 새 분석이 오면 도는 배치는
        # 끊는다. URL 재입력인데 이전 배치가 계속 돌면 슬롯이 뒤섞인다
        # (실측: 44% 바 위에 새 카드가 붙고 옛 워커가 살아남음).
        # abort_download가 즉시 옛 바에 user canceled를 박고, 마무리는
        # 워커가 옛 슬롯 제자리에 한다 (separator에서는 굳히지 않음).
        # Start는 IDLE에서만 되므로 분석이 다운로드를 가로채지 않는다.
        # (기존 `downloading` attr 검사는 존재하지 않는 속성이라 항상
        # False였다 — running으로 본다.)
        if getattr(getattr(win, "ctrl", None), "running", False):
            try:
                win.abort_download()
            except Exception:  # noqa: BLE001, S110 — 절단 실패 무시
                pass
        # [pick 상태줄 정리] 대체된 pick 분석의 죽은 줄을 치운다 —
        # 새 씨드는 슬롯이라 상태줄을 덮지 못한다.
        try:
            _cs = getattr(getattr(win, "console", None), "clear_status_line", None)
            if callable(_cs):
                _cs()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        win.add_concise_task_separator()
        # [실측 수정 3] 새 분석은 낡은 표를 치운다 — 단일 종료점.
        # 결과 도착 시 update_data로 갈아끼우는 것과 별개로, 기동 시점에
        # 닫아야 분석 중 표가 옛 세대로 오인되지 않는다.
        win._pick_ctrl._close_pick()
        # [시스템 목록 차단 — 카드 이전] LL/WL은 사적 맥락이라 카드 스폰
        # 없이 안내만 낸다. 큐 경계 뒤에 두어 직전 안내(`drop_trailing_failures`)
        # 와 함께 중복을 막는다 — 경계 밖 발행이 2줄 중복의 원인이었다.
        # 안내줄은 독립 블록이라 브랜드 태그를 직접 단다 (시드 없음).
        try:
            from minint.core.url_normalizer import system_blocked_list as _bl
            _blocked = _bl(url)
        except Exception:  # noqa: BLE001 — 판정 실패 시 기존 흐름
            _blocked = ""
        if _blocked:
            win.ctrl._set_analyzing(True)
            _code = (log_error.ErrorCode.LIKED_LIST if _blocked == "LL"
                     else log_error.ErrorCode.WATCH_LATER)
            win.on_analyze_error(log_error.AnalysisError(_code, ""))
            win.update_ui_state()
            return
        # [v3.13.0 BUG-17] 분석 결과 블록 철회를 **삭제**했다.
        #
        # [근본 — 판정식 철회가 안 먹은 이유]
        #   철회는 "기준 라인과 마지막 내용이 같은지"를 검사해 맞으면 지웠다.
        #   그런데 그 기준 라인을 *기억*하는 상태(3개 변수)와 버퍼를 세는
        #   책임이 MainWindow과 LogConsole에 나뉘어 있었다. 창을 조절하면
        #   reflow()가 버퍼로 문서를 통째로 재구성하는데, 그 시점에 상태
        #   변수(_analysis_block_active 등)가 문서와 어긋나 철회가 통째로
        #   스킵되거나, 되살아난 'analyzing...'이 튀어나왔다(사용자 화면).
        #
        #   판정식이 세 군데(_analysis_* 3변수 + count_blocks_back_to +
        #   remove_last_blocks)에 흩어져 있어 어느 하나만 어긋나도 깨진다.
        #   "지금 몇 블록을 지울지"를 기억해야 한다는 발상 자체가 원인이었다.
        #
        # [해법] 큐는 **순수한 추가열**이다. URL을 입력하면 개행 하나를 넣고
        #   새 분석을 시작한다. 이전 결과는 지우지 않는다 — 로그이니까.
        #   'analyzing...'은 is_status라 결과 줄에 자연히 덮여 쓰인다.
        self.seed_analysis_status(url)
        win._arm_analysis_watchdog()
        win._analysis_seq += 1
        # [v4.0.0 TaskCard] 분석 진입 시 TaskManager에 태스크 등록 및 TaskListView 카드 표출
        if hasattr(win, "enqueue_urls_to_task_manager"):
            tasks = win.enqueue_urls_to_task_manager([url])
            for t in tasks:
                if t.state in (TaskState.QUEUED, TaskState.READY,
                               TaskState.FAILED, TaskState.ABORTED,
                               TaskState.FINISHED):
                    try:
                        t.transition_to(TaskState.ANALYZING)
                    except Exception:  # noqa: BLE001
                        t.state = TaskState.ANALYZING
                    if hasattr(win, "task_manager"):
                        win.task_manager.task_state_changed.emit(t.task_id, TaskState.ANALYZING)
        win.ctrl.spawn_analyzer(url, win.cfg)
        # [분석時 예열] YT면 POT 서버를 추출과 병렬로 깨운다 — PO 시점(~28초)
        # 안에 준비돼 1회차 폐기를 없앤다. ready/busy면 무손상 스킵, 실패해도
        # 분석은 계속 가고 봇체크→게이트 폴백이 받는다. 체인 무손상.
        # 치지직은 PO가 없어 예열하지 않는다.
        try:
            _pm = getattr(win, "_pot_manager", None)
            if (_pm is not None and win._platform_of_url(url) == "YT"
                    and not _pm.is_ready() and not _pm.is_busy()):
                _pm.ensure_ready("gate")
        except Exception:  # noqa: BLE001, S110 — 예열 실패는 폴백에 위임
            pass
        win.update_ui_state()

    # HUD 블록 — 브랜드 헤더 바로 아래. 스탬프는 HUD **위**에 쌓인다 (T-C15).
    # 값은 마지막 스탬프의 component_id. 테스트는 `__new__`로 인스턴스를
    # 만들므로(__init__ 미실행) 클래스 기본값이 필요하다.
    _stamp_anchor = "brand-header"

    def _hud_anchor(self, console) -> str:
        """HUD 블록 삽입 앵커 — 마지막 스탬프, 없으면 브랜드 헤더.

        [순서 계약] 브랜드 → 스탬프들(도착 순) → HUD. 진행은 HUD 한 줄이
        덮고, 완료는 스탬프 한 줄이 남는다. 카드와는 항상 분리된다.
        """
        anchor = getattr(self, "_stamp_anchor", "brand-header")
        if console._entry_index_of_component(anchor) is None:
            return "brand-header"
        return anchor

    def append_provision_stamp(self, text: str, component_id: str) -> bool:
        """수급 완료 스탬프 1줄 — HUD 블록에 넣는다 (꼬리 금지).

        [왜 꼬리가 아닌가] 수급은 기동 중에도, 카드가 이미 있는 런타임에도
        돈다. 꼬리에 붙이면 카드 **아래**로 밀려 완료가 늦게 보이고,
        진행(HUD)과 결과(스탬프)가 화면에서 갈라진다.
        """
        win = self.win
        try:
            console = getattr(win, "console", None)
            if console is None:
                return False
            anchor = self._hud_anchor(console)
            ok = bool(console.insert_after_component(
                anchor, str(text), component_id=component_id, is_status=True,
                no_wrap=True,
            ))
            if ok:
                self._stamp_anchor = component_id
            return ok
        except Exception:  # noqa: BLE001 — 스탬프 실패는 꼬리 폴백
            return False

    def seed_heal_hud(self, component: str) -> bool:
        """수급 HUD 시드 — 브랜드 헤더 아래 문서 블록 (카드와 1줄 분리).

        바는 DEPS 게이지 규격 정적형 (수급 pct 원천 없음 — 텍스트 중심).
        이미 있으면 False (중복 시드 금지).

        [T-C15] 시드는 분석 heal 전용이 아니다 — 기동 첫수급·갱신 배치도
        같은 블록을 쓴다. 그래서 문구는 동사 중립("provisioning")이고,
        삽입 앵커는 마지막 스탬프(없으면 브랜드 헤더)다.
        """
        win = self.win
        try:
            console = getattr(win, "console", None)
            if console is None:
                return False
            if console._entry_index_of_component("dep-heal-hud") is not None:
                return False
            from minint.foundation.diagnostics.log_emitter_service import (
                BAR_WIDTH,
                bar_spans,
            )

            _bar = "━" * BAR_WIDTH
            _l1 = "provisioning deps…"
            _l2 = f"DEPS       {_bar} · waiting"
            _spans = [[(_l1, "warn")],
                      [("DEPS       ", "value")] + list(bar_spans(0.0, BAR_WIDTH)) + [(" · waiting", "value")],
                      None]
            return bool(console.insert_after_component(
                self._hud_anchor(console),
                _l1 + "\n" + _l2 + "\n",
                component_id="dep-heal-hud",
                no_wrap=True,
                line_spans=_spans,
            ))
        except Exception:  # noqa: BLE001 — HUD 실패 무시
            return False

    def update_heal_hud(self, pct: float = 0.0, speed: str = "",
                        nm: str = "") -> bool:
        """HUD 바 갱신 — DEPS 진행 슬롯 흡수 (카드 바와 동일 원리).

        바 · pct · speed · nm. entry 통째 덮어쓰기 (행 수 불변).
        """
        win = self.win
        try:
            console = getattr(win, "console", None)
            if console is None:
                return False
            if console._entry_index_of_component("dep-heal-hud") is None:
                return False
            from minint.foundation.diagnostics.log_emitter_service import (
                BAR_WIDTH,
                bar_spans,
            )

            _p = max(0.0, min(100.0, float(pct)))
            _bar = "".join(t for t, _ in bar_spans(_p / 100.0, BAR_WIDTH))
            _tail = f" {_p:3.0f}%"
            if speed:
                _tail += f" · {speed}"
            if nm:
                _tail += f" · {nm}"
            _l1 = "provisioning deps…"
            _l2 = f"DEPS       {_bar}{_tail}"
            _runs = ([(_l1, "warn")],)
            _b = ([("DEPS       ", "value")] + list(bar_spans(_p / 100.0, BAR_WIDTH))
                  + [(_tail, "value")])
            console.append(
                _l1 + "\n" + _l2 + "\n",
                component_id="dep-heal-hud",
                is_progress=False,
                no_wrap=True,
                line_spans=[_runs[0], _b, None],
            )
            return True
        except Exception:  # noqa: BLE001 — HUD 실패 무시
            return False

    def remove_heal_hud(self) -> bool:
        """dep-heal HUD 제거 — 종료 시 소멸 (잔류 금지)."""
        try:
            console = getattr(self.win, "console", None)
            if console is None:
                return False
            return bool(console.remove_component("dep-heal-hud"))
        except Exception:  # noqa: BLE001 — 제거 실패 무시
            return False

    def clear_analysis_progress_slot(self) -> None:
        """enrich (n/N) 슬롯 제거 — 종료 시 TUI 잔류 금지 (S5)."""
        win = self.win
        try:
            win._analysis_tick_nm = None
        except Exception:  # noqa: BLE001, S110 — 보관 초기화 실패 무시
            pass
        try:
            remove = getattr(getattr(win, "console", None), "remove_component", None)
            if callable(remove):
                remove("analysis-progress")
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass

    def poll_watchdogs(self):
        """1초마다 분석 워치독 타임아웃을 폴링해 발화 조건 충족 시 처리.

        [v4.0.0 Phase 2] 게이트 항목 제거 — B1/Q1 종결. POT 완료는
        `pot_finished` 이벤트가 단독으로 알린다.
        [호출] 주기 소유는 StartupCoordinator다 — `watchdog_poll` 신호가 부른다.
        """
        win = self.win
        gs = win._ensure_gate_state()
        # 분석 워치독 — 워커의 activity 신호가 수명을 연장하고,
        # 만료 시 여기서 복구(워커 유기 + FAIL 마감)를 단독 수행한다.
        # [다형성] win 경유 호출 — 대역·하위 클래스의 오버라이드를 살린다.
        if gs.analysis_active and gs.analysis_watchdog.check_timeout():
            win._on_analysis_timeout()
            return
        # [분석 생기] analyzing 중 슬롯에 경과초 + 최신 (n/N) 공존 조립.
        # enrich 틱과 같은 슬롯 제자리 갱신 (줄 추가 없음, 교대 없음).
        # 좀비 틱은 _render_concise 가드가 버린다 (analyzing False).
        try:
            _t0 = getattr(win, "_analysis_started_at", None)
            _on = bool(gs.analysis_active
                       and getattr(getattr(win, "ctrl", None), "analyzing", False))
        except Exception:  # noqa: BLE001 — 조회 실패 시 침묵
            _on, _t0 = False, None
        if _on and _t0 is not None:
            try:
                import time as _time

                from minint.foundation.diagnostics import log_emitter_service as _le
                from minint.foundation.diagnostics import raw_log_handler as _raw

                _n = max(0, int(_time.monotonic() - _t0))
                _nm = getattr(win, "_analysis_tick_nm", None)
                _pn, _pm = (_nm if isinstance(_nm, tuple) else (None, None))
                _ev = _le.emit_event(
                    "ANAL", "RUN", "YT",
                    _le.analysis_tick_msg(_pn, _pm, _n),
                    is_status=True)
                _raw.raw("analyze", _ev, component_id="analysis-progress",
                         is_progress=True)
            except Exception:  # noqa: BLE001, S110 — 틱 실패 무시
                pass

    def on_analysis_timeout(self):
        """[Watchdog] 분석 무응답 — 워커를 유기하고 FAIL로 마감한다.

        강제 terminate() 금지. 유기된 워커는 좀비 패턴으로 자연 종료를 기다리고,
        늦게 도착한 결과는 `_is_stale_analyze_signal()`이 폐기한다.
        """
        win = self.win
        # [다형성] win 경유 호출 — 대역·하위 클래스의 오버라이드를 살린다.
        win._disarm_analysis_watchdog()
        if not win.ctrl.analyzing:
            return
        win.ctrl.abandon_analysis()
        win._pick_pending = False
        win._pick_targets = []
        win.ctrl._set_picking(False)
        win._clear_pick_key_handler()
        try:
            _clear = getattr(win, "_clear_analysis_progress_slot", None)
            if callable(_clear):
                _clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        # [pick 상태줄 정리] 죽은 analyzing 줄을 치운다 (카드·FAIL줄 고아 방지).
        try:
            _cs = getattr(getattr(win, "console", None), "clear_status_line", None)
            if callable(_cs):
                _cs()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        win.update_ui_state()
        # [P1] 타임아웃은 카드 없이 — 매칭 태스크를 FAILED로 닫고 bare
        # 1줄이 말한다. 비정상 분석에서 카드를 만들지 않는다 (ID L1 노출·
        # 자동 재시도 경합의 공장). 재시도·성공-fill은 태스크를 잇는다.
        if hasattr(win, "task_manager"):
            url = getattr(win, "base_anim_url", "") or ""
            for t in win.task_manager.list_tasks():
                if not t.url or not url:
                    continue
                from minint.core.url_normalizer import same_target

                if same_target(t.url, url):
                    t.error_msg = "analysis timeout (retry)"
                    if t.state in (TaskState.QUEUED, TaskState.ANALYZING):
                        try:
                            t.transition_to(TaskState.FAILED)
                        except InvalidStateTransitionError:
                            t.state = TaskState.FAILED
                        win.task_manager.task_state_changed.emit(t.task_id, TaskState.FAILED)
        win.append_concise_log(
            log_emitter.emit_event(
                "ANAL", "FAIL",
                win._platform_of_url() if hasattr(win, "_platform_of_url") else "YT",
                "analysis timeout (retry)",
            ),
            True,
            True,
        )


    def _wrap_confirmed_targets(self, targets):
        """확정 URL에 플리 출처를 입힌다 (P5 fix).

        파싱 경로는 문자열, 확정분은 분류 객체로 (메타 보존).
        출처 없으면 문자열 그대로.
        """
        win = self.win
        from minint.pipeline.classifier_service import ItemClassifier

        plctx = win._confirmed_playlist_context(targets)
        if not plctx:
            return targets
        wrapped = []
        for u in targets or []:
            meta = plctx.get(u) if isinstance(u, str) else None
            if meta:
                wrapped.append(ItemClassifier.classify(
                    u, raw_info={"url": u, "playlist": meta}))
            else:
                wrapped.append(u)
        return wrapped


    def _confirmed_playlist_context(self, urls):
        """확정 URL별 플리 출처 — {url: {title,index,count,url}} (P5 fix).

        분석 flat 목록 순서가 플리 순서다. 중첩 전개분은 expanded 역조회.
        플리 출처 아니면 빈 dict (폴더 없음).
        """
        win = self.win
        data = getattr(win, "extracted_data", None) or {}
        if not data.get("is_playlist"):
            return {}
        title = str(data.get("title") or "").strip()
        if not title:
            return {}
        entries = data.get("entries") or []
        order = [e.get("url") for e in entries if e.get("url")]
        expanded = data.get("expanded") or {}
        parent_of = {}
        parent_title = {}
        for pl in entries:
            if str(pl.get("ie_key") or "") != "YoutubeTab":
                continue
            purl = pl.get("url") or ""
            for n, v in enumerate(expanded.get(purl) or [], 1):
                if v.get("url"):
                    parent_of[v["url"]] = (purl, n, len(expanded.get(purl) or []))
                    parent_title[purl] = str(pl.get("title") or title)
        try:
            source = win.action_bar.url_input.text().strip()
        except Exception:  # noqa: BLE001 — 읽기 실패 무시
            source = getattr(win, "base_anim_url", "") or ""
        ctx = {}
        for u in urls or []:
            if u in order:
                ctx[u] = {"title": title, "url": source,
                          "index": order.index(u) + 1, "count": len(order)}
            elif u in parent_of:
                purl, n, c = parent_of[u]
                ctx[u] = {"title": parent_title.get(purl, title), "url": purl,
                          "index": n, "count": c,
                          "page": {"title": title, "url": source}}
        return ctx


    def _confirmed_entry_targets(self):
        """ENTRY 확정 subset — 유효할 때만 URL 목록, 아니면 None.

        유효 조건 2개: ① 확정 시점 분석 세대와 현 세대 일치
        ② 입력창 URL이 확정 시점 URL과 일치 (다운로드 후 clear되면 파싱 경로로).
        """
        win = self.win
        saved = getattr(win, "_confirmed_entries", None) or {}
        urls = saved.get("download_urls") or saved.get("urls") or []
        if not urls:
            return None
        if saved.get("seq") != getattr(win, "_extracted_seq", 0):
            return None
        try:
            current = win.action_bar.url_input.text().strip()
        except Exception:  # noqa: BLE001 — 입력 읽기 실패는 파싱 경로로
            return None
        if saved.get("source") and current != saved["source"]:
            return None
        return urls


    def _open_batch_entry(self, batch: list) -> None:
        """txt·붙여넣기 배치 ENTRY 오픈 — 줄별 pseudo 항목.

        kind는 classify_target_kind 1함수, 무효 줄은 _split_batch_lines에서
        이미 제거됨. 확정 시 source는 입력창 원문(읽기전용 잠금 중이라 불변).
        """
        win = self.win
        try:
            win._entry_batch_id = None
        except Exception:  # noqa: BLE001, S110 — 무시
            pass
        from minint.pipeline.classifier_service import ItemClassifier

        win._open_entry({"is_playlist": True, "entries": [
            {"title": u, "ie_key": "YoutubeTab"
             if ItemClassifier.classify_target_kind(u) == "Playlist"
             else "Youtube",
             "duration": None, "url": u}
            for u in batch
        ]})


    def on_analyze_error(self, err):
        """[v3.13.0 BUG-27] payload는 log_error.AnalysisError (문자열 아님)."""
        win = self.win
        if not isinstance(err, log_error.AnalysisError):
            err = log_error.classify(str(err))
        if self.is_stale_analyze_signal():
            return
        win._disarm_analysis_watchdog()
        win.ctrl._set_analyzing(False)
        win._analysis_failed = True
        win.extracted_data = {"info": None, "variants": []}
        win._extracted_seq = getattr(win, "_analysis_seq", 0)

        # [안내 전용 — 카드 없음] 재시도 버튼이 무의미한 입력·상태
        # 오류(GUIDANCE_ONLY_CODES)는 FAILED 카드를 남기지 않는다.
        # 스폰된 ANALYZING 흔적은 회수한다 (카드와 안내 동시 노출 금지).
        # TUI 1줄만 내고, 원문은 F12에 남긴다. 쿠키 팝업·POT 재시도도 없다.
        if err.code in log_error.GUIDANCE_ONLY_CODES:
            _gurl = getattr(win, "base_anim_url", "") or win.action_bar.url_input.text().strip()
            if hasattr(win, "task_manager"):
                for t in win.task_manager.list_tasks():
                    if not t.url or not _gurl:
                        continue
                    if same_target(t.url, _gurl):
                        from minint.control.card_events import emit_card

                        emit_card("remove", task_id=t.task_id)
                        try:
                            win._remove_owned_spec_line("task", t.task_id)
                        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                            pass
                        try:
                            win.task_manager.remove_task(t.task_id)
                        except Exception:  # noqa: BLE001, S110 — 제거 실패 무시
                            pass
            win._close_pick()
            win.stop_analysis_anim(ok=False)
            win.update_ui_state()
            _platform = win._platform_of_url() if hasattr(win, "_platform_of_url") else "-"
            # [F12 원문 보존] 앱 책임 차단(LL/WL)은 detail이 없어 조용히
            # 넘어가고, yt-dlp 책임(사적 플리)은 원문이 남는다.
            # TUI 억제와 무관하게 매회 기록한다 (forensic append-only).
            if err.detail:
                raw_log.raw("anal-error", err.detail, to_tui=False)
            # [E-2 부분] 동일 안내 연속 중복 억제 — 메모리 키 비교 (문서 역독 금지).
            # 재시도·반복 실패가 같은 bare줄을 쌓지 않는다. F12는 위에서 보존.
            _gkey = (_gurl, err.summary())
            if getattr(win, "_last_guidance_key", None) == _gkey:
                return
            win._last_guidance_key = _gkey
            # [독립 블록] 안내줄은 브랜드 태그를 직접 단다 — analyzing...
            # 시드를 거치지 않으므로 후속줄(공백 거터)이면 브랜드가 없다.
            _g_ev = log_emitter.emit_event("ANAL", "FAIL", _platform, err.summary())
            _g_ev.is_continuation = False
            try:
                clear = getattr(getattr(win, "console", None), "clear_status_line", None)
                if callable(clear):
                    clear()
            except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                pass
            win.append_concise_log(_g_ev, False, True)
            return

        # [v4.0.0 TaskCard] 분석 실패 시 TaskManager 내 해당 태스크 FAILED 전이.
        # 시드는 하지 않는다 — 비정상 분석에서 카드를 만들지 않는다.
        # 실패 표시는 아래 bare 요약줄이 단독으로 맡는다.
        if hasattr(win, "task_manager"):
            url = getattr(win, "base_anim_url", "") or win.action_bar.url_input.text().strip()
            for t in win.task_manager.list_tasks():
                # 빈 URL 태스크는 매칭 제외 — "" in url이 True라 전 분석을 가로챈다
                if not t.url or not url:
                    continue
                if same_target(t.url, url):
                    # [TaskCard] 카드 L3는 정규 요약으로 — 저수준 원문은 F12가 맡는다.
                    # 구 batch의 세련된 에러줄(err.summary)과 같은 문장이다.
                    try:
                        t.error_msg = err.summary()
                    except Exception:  # noqa: BLE001 — 요약 실패 시 원문 폴백
                        t.error_msg = str(getattr(err, "cause", err))
                    if t.state in (TaskState.QUEUED, TaskState.ANALYZING):
                        try:
                            t.transition_to(TaskState.FAILED)
                        except InvalidStateTransitionError:
                            t.state = TaskState.FAILED
                        win.task_manager.task_state_changed.emit(t.task_id, TaskState.FAILED)
        # [실측 수정 3] 실패는 열려 있는 표도 닫는다 — 단일 종료점.
        # 종전엔 플래그만 내리고 표가 유령으로 남았다.
        win._close_pick()
        win.stop_analysis_anim(ok=False)
        win.update_ui_state()
        platform_tag = win._platform_of_url() if hasattr(win, "_platform_of_url") else "-"
        # [브랜드 1회] 위에 `analyzing...` 브랜드가 남으므로 FAIL 요약은 후속줄로.
        # [카드 스폰 전 1줄] 재시도 중(주황, 슬롯 공유) → 최종 실패(빨강, 같은 슬롯
        # 덮어쓰기). 슬롯 `analysis-error`가 중복 bare줄을 구조적으로 막는다.
        if win._maybe_retry_analysis(err):
            _err_ev = log_emitter.emit_event(
                "ANAL", "RUN", platform_tag, err.precard_summary(retrying=True))
            _err_ev.is_continuation = True
            _err_ev.degraded = True
            _err_ev.component_id = "analysis-error"
            try:
                clear = getattr(getattr(win, "console", None), "clear_status_line", None)
                if callable(clear):
                    clear()
            except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
                pass
            win.append_concise_log(_err_ev, False, False)
            if err.detail:
                raw_log.raw("anal-error", err.detail, to_tui=False)
            return
        _err_ev = log_emitter.emit_event(
            "ANAL", "FAIL", platform_tag, err.precard_summary())
        _err_ev.is_continuation = True
        _err_ev.component_id = "analysis-error"
        # [pick 상태줄 정리] 죽은 analyzing 줄을 치운다.
        try:
            clear = getattr(getattr(win, "console", None), "clear_status_line", None)
            if callable(clear):
                clear()
        except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
            pass
        # 실패는 항상 TUI bare 요약 1줄 — 카드 시드가 없으므로 분기 없다.
        win.append_concise_log(
            _err_ev,
            False,
            True,
        )
        # [F12 원문 보존] TUI는 요약만, 원문은 F12에 남는다(§12-47).
        if err.detail:
            raw_log.raw("anal-error", err.detail, to_tui=False)
        # [v3.13.0 BUG-25] 여기서 개행을 넣지 않는다.
        # [사용자 확정] "실패는 그 작업 블록의 일부니까 개행 안 하는 게 맞음.
        #               물론 다음 작업은 오류로 끝난 이전 작업의 로그에서
        #               띄워져야겠지. 이 또한 방금 구현한 로직에서 우아하게 작동함.
        #               url 분석 자체가 새 작업 시작을 뜻하니까."
        # → 큐 경계는 **분석 기동 신호**(run_analysis) 1곳이 단독으로 만든다.
        #   실패 큐 뒤의 개행도 그 신호가 넣으므로, 종료 지점 개행은 중복이다.
        # [쿠키 안내 — 팝업 없음] 연령·인증 실패는 강제 다이얼로그 대신
        # 안내줄 "(set up account cookies)"로 설정(F3)을 가리킨다.
        # 쿠키를 넣은 사용자는 URL을 다시 입력 — 다음 카드가 올 때 소비된다.


    def on_analyze_success(self, data):
        win = self.win
        if self.is_stale_analyze_signal():
            return
        win._disarm_analysis_watchdog()
        win.ctrl._set_analyzing(False)
        # [v3.12.8 BUG-3] 성공했으므로 실패 게이트를 해제한다.
        win._analysis_failed = False
        win._last_guidance_key = None  # E-2 부분 — 새 결과는 억제 키 리셋
        win.extracted_data = data
        win._extracted_seq = getattr(win, "_analysis_seq", 0)
        # [v3.13.0 BUG-11/12] 마감 라인이 'analyzing ...' 상태 줄을 덮어쓴다.
        #
        # [근본] POT 게이트 진단(is_status=True)이 analyzing 자리를 선점해
        # 마감 라인이 덮어쓸 자리를 빼앗았다. 그 진단 라인을 F12로 격리
        # (BUG-12)했으므로 이제 마감 라인이 그 자리를 온전히 차지한다.
        #
        # [결과 — 사용자가 요구한 최종 형태 v4.0.0 카드 단일화]
        #   [ANAL RUN analyzing shorts...]      ← 분석 중(상태 줄)
        #   (태스크 카드 4줄)                   ← analyzing 자리를 이어받는다
        #   (개행)                              ← 큐 경계
        # 분석이 끝나면 진행 중 문구는 카드 시드가 치운다. 구 2줄 분석
        # 카드(제목·스펙)는 TUI에 찍지 않고 F12 감사로그로만 남긴다.
        if data.get("is_playlist"):
            win.stop_analysis_anim()
            # [목록 카드] 목록 분석도 4줄 카드로 완성한다 — 침묵 금지.
            # ENTRY 표는 자동 전개하지 않는다 (58줄 덤프 대신 카드가 표지다).
            # 멤버 선택은 카드 [lst]/Select에서 연다. formats intent 보류는
            # 여기서 해소한다 (목록에 포맷 표는 없다).
            win._pick_pending = False
            if hasattr(win, "task_manager"):
                url = getattr(win, "base_anim_url", "") or win.action_bar.url_input.text().strip()
                info = data.get("info") or {}
                entries = list(data.get("entries") or [])
                expanded = dict(data.get("expanded") or {})
                try:
                    from minint.core.url_normalizer import (
                        is_playlist_url,
                        page_identity_key,
                        page_tab_kind,
                        youtube_playlist_id,
                    )

                    _is_pl = is_playlist_url(url)
                except Exception:  # noqa: BLE001
                    _is_pl = False
                kind = "playlist" if _is_pl else "page"
                try:
                    tab = "" if _is_pl else page_tab_kind(url)
                except Exception:  # noqa: BLE001
                    tab = ""
                # 목록 URL 태스크 제거 — 배치 헤드가 대신한다.
                try:
                    for t in list(win.task_manager.list_tasks()):
                        if not t.url or not url:
                            continue
                        if same_target(t.url, url):
                            win.task_manager.remove_task(t.task_id)
                except Exception:  # noqa: BLE001, S110
                    pass
                # [중복 배치 방지] 같은 목록 ID·페이지 키는 새로 만들지 않는다.
                try:
                    _dup = None
                    if _is_pl:
                        try:
                            _pid = youtube_playlist_id(url)
                        except Exception:  # noqa: BLE001 — ID 실패 시 중복 검사 스킵
                            _pid = ""
                        if _pid:
                            for _b in list(win.task_manager._batches.values()):
                                if getattr(_b, "kind", "") != "playlist":
                                    continue
                                try:
                                    _bpid = youtube_playlist_id(
                                        getattr(_b, "source_url", "") or "")
                                except Exception:  # noqa: BLE001 — ID 실패 무시
                                    _bpid = ""
                                if _bpid and _bpid == _pid:
                                    _dup = _b
                                    break
                    else:
                        try:
                            _pkey = page_identity_key(url)
                        except Exception:  # noqa: BLE001 — 키 실패 시 스킵
                            _pkey = ""
                        if _pkey:
                            for _b in list(win.task_manager._batches.values()):
                                if getattr(_b, "kind", "") != "page":
                                    continue
                                try:
                                    _bkey = page_identity_key(
                                        getattr(_b, "source_url", "") or "")
                                except Exception:  # noqa: BLE001 — 키 실패 무시
                                    _bkey = ""
                                if _bkey and _bkey == _pkey:
                                    _dup = _b
                                    break
                    if _dup is not None:
                        win.update_ui_state()
                        return
                except Exception:  # noqa: BLE001, S110 — 검사 실패 시 생성 계속
                    pass
                title = str(info.get("title") or data.get("title") or url)
                try:
                    platform = str(
                        win._platform_of_url(url)
                        if hasattr(win, "_platform_of_url")
                        else ""
                    )
                except Exception:  # noqa: BLE001
                    platform = ""
                # 목록 URL 태스크 제거 — 배치 헤드가 대신한다.
                try:
                    for t in list(win.task_manager.list_tasks()):
                        if not t.url or not url:
                            continue
                        if same_target(t.url, url):
                            win.task_manager.remove_task(t.task_id)
                except Exception:  # noqa: BLE001, S110
                    pass
                # [목록 배치 헤드] 멤버 없이 배치만 — 표시 SSOT.
                # 멤버 태스크는 다운로드 기동 때 만든다.
                from minint.control.card_events import emit_card

                try:
                    bid = win.task_manager.create_batch(
                        [],
                        title=title,
                        source_url=url,
                        kind=kind,
                        platform=platform,
                        page_tab=tab,
                        entries=entries,
                        expanded=expanded,
                        selected=[],
                    )
                    batch = win.task_manager.get_batch(bid)
                    if batch is not None:
                        emit_card("seed", batch_id=bid)
                except Exception:  # noqa: BLE001, S110
                    pass
            win.update_ui_state()
            return
        if getattr(win, "_pick_pending", False):
            win._pick_pending = False
            win._open_pick(data)
            win.update_ui_state()
            return
        # [세대 혼합 방지] pick 표 동기화는 view 헬퍼가 맡는다 (X-1b).
        try:
            _refresh = getattr(win, "_refresh_entry_picker", None)
            if callable(_refresh):
                _refresh(data)
        except Exception:  # noqa: BLE001, S110 — 표 갱신 실패가 카드를 막지 않음
            pass
        win.stop_analysis_anim()
        self.ensure_pot_for_info(data.get("info"))
        win.update_ui_state()

        # [G-2a] 귀속·READY는 상태머신(TaskManager.adopt)이 수행 — 직접 배선 금지.
        # 카드 시드·슬롯 정리는 analysis_adopted 구독(뷰)이 반응한다.
        if hasattr(win, "task_manager"):
            url = getattr(win, "base_anim_url", "") or win.action_bar.url_input.text().strip()
            info = data.get("info") or {}
            try:
                platform = str(
                    win._platform_of_url(url)
                    if hasattr(win, "_platform_of_url")
                    else ""
                )
            except Exception:  # noqa: BLE001 — 판정 실패 시 빈값
                platform = ""
            # 종류는 표시 SSOT에 위임 — URL 추측 금지 (BUG-18/19).
            kind = _media_kind_for_display(url, info, data) or ""
            try:
                audio_only = bool(win.cfg.get("audio_only", False))
            except Exception:  # noqa: BLE001 — 플래그 실패 무시
                audio_only = False
            try:
                _pm = getattr(win, "_pot_manager", None)
                pot_ready = _pm is not None and bool(_pm.is_ready())
            except Exception:  # noqa: BLE001 — 판정 실패 시 미대기 취급
                pot_ready = True
            win.task_manager.adopt_analysis_result(
                url, info=info, variants=data.get("variants") or [],
                platform=platform, kind=kind, audio_only=audio_only,
                pot_ready=pot_ready)
