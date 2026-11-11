### dl_context.py - 다운로드 파이프라인 컨텍스트 (D: worker grab-bag 해결)
"""DownloadWorker가 파이프라인 모듈에 넘기는 명시적 컨텍스트.

[문제] target_downloader/progress_emitter/finalizer가 worker 객체를 통째로
받아 worker.cfg, worker.logger, worker._speed_win 등을 암시적으로 접근.
"worker가 뭘 제공하는지"가 불명확해 신규 파이프라인 추가 시 계약을 알 수 없다.

[해결] 아래 dataclass로 계약을 명시한다. DownloadWorker는 자신의 상태에서
DownloadContext를 생성해 파이프라인에 넘기고, 파이프라인은 이 컨텍스트만 본다.
Qt Signal(YtLoggerBridge)은 그대로 참조로 전달된다 (QThread 상속 구조 유지).
"""
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DownloadContext:
    """다운로드 파이프라인 함수들이 소비하는 컨텍스트.

    DownloadWorker 인스턴스에서 extract()로 생성된다.
    파이프라인 모듈(target_downloader, progress_emitter, finalizer)은
    worker 객체 대신 이 컨텍스트만 받아 명시적 계약을 이행한다.
    """

    # 설정 (worker.cfg 딕셔너리 참조)
    cfg: dict[str, Any]

    # 포맷 선택 ("auto"면 자동 선택)
    v_sel: str = "auto"
    a_sel: str = "auto"

    # 비디오 스펙 (대표 variants 행에서 추출된 height/fps 등)
    v_spec: dict[str, Any] = field(default_factory=dict)

    # 오디오 설명 (대표 variants 행에서 추출)
    audio_desc: str = ""

    # 로거 (YtLoggerBridge — raw 버스 직행 어댑터)
    logger: Any = None

    # 현재 처리 중인 대상
    current_url: str = ""
    current_file: str | None = None

    # 세션 상태 (UI→워커 단방향: canceled, skip)
    state: dict[str, bool] = field(default_factory=lambda: {"canceled": False, "skip": False, "paused": False})

    # 속도 계산 (SpeedWindow — 이동평균)
    speed_win: Any = None

    # 진행 틱 타임스탬프 (progress_emitter에서 사용)
    _last_tick_t: float = 0.0
    # 직전 발행 틱 서명 (E-2 동내용 억제)
    _last_tick_sig: object = None

    # 배치 진행 현황
    total_count: int = 0
    current_idx: int = 0

    # 라이브 관련
    is_live_hint: bool = False
    live_partially_saved: bool = False
    live_session_stats: dict[str, int] | None = None
    # 라이브 녹화 프로세스 핸들 (kill_live_process에서 사용)
    _live_proc: Any = None
    # 메타 로그 발행 여부 (advance_target에서 초기화)
    _meta_logged: bool = False

    # [v3.13.0] yt_client 필드 삭제 — 클라이언트는 yt-dlp 순정이 고른다.
    # 앱이 강제 지정하면 순정 폴백 체인(_DEFAULT_CLIENTS)을 덮어써서,
    # 순정이 못 고르는 상황을 앱이 못 고르게 된다.

    # [결함 5 수리] 워치독 참조 — 파이프라인 함수들이 하트비트 호출 가능
    _download_watchdog: Any = None
    _gate_watchdog: Any = None
    _live_watchdog: Any = None
    _analysis_watchdog: Any = None

    # Runtime dependency repair coordinator shared by all pipeline calls in this worker.
    dependency_orchestrator: Any = None

    # 대상 목록 (expand_targets에서 참조)
    targets: list = field(default_factory=list)

    # 배치 완료 시그널 (DownloadWorker.finished_all 바인딩)
    finished_all: Any = None

    # [TaskSlot] 소유 태스크 ID — 있으면 epoch 세대 대신 태스크 슬롯을 쓴다.
    # TaskManager 경로(TaskManager._spawn_worker → worker._task_id → extract)가
    # 세우며, 단일 구 경로(worker에 _task_id 없음)는 ""로 epoch 호환을 유지한다.
    task_id: str = ""

    # [BatchMember] URL → 멤버 태스크 ID — 배치 워커가 현재 항목의 멤버
    # 슬롯으로 귀속한다. 단일·미매칭은 빈 dict로 기존 분기 유지.
    member_map: dict[str, str] = field(default_factory=dict)

    # [Batch] 소유 배치 ID — 배치 결론줄 슬롯에 쓴다.
    batch_id: str = ""

    # [BatchFinish] 실패 URL 목록 — run() 종료 직전에 적재한다.
    failed_urls: list[str] = field(default_factory=list)

    # [C-2] 실패 항목 누적 — dispatch 진입마다 주입하던 동적 속성을 정식 필드로.
    # 핸들러(vod/chzzk/live)가 직접 적재한다. flatten 전개 실패도 여기로.
    failed_targets: list = field(default_factory=list)

    # 오류 수집 (다운로드 실패 시 메시지 누적)
    _errors: list[str] = field(default_factory=list, repr=False)

    # [skip 계약] 이번 항목에서 실제 바이트 수신 여부. hook이 세운다.
    # dispatch가 항목마다 False로 리셋. 스킵된 파일에는 hook 이벤트가 없다.
    _downloaded_any: bool = False
    # [skip 계약 — hook 목격] 어떤 hook dict라도 온 적 있는지. hook이 세운다.
    # 병합-레벨 스킵(YoutubeDL.py existing_video_file 경로)은 로거 한 줄만
    # 내고 hook을 안 쏘므로, 성공+무hook+무바이트가 스킵의 유일한 증거다.
    _hook_seen_any: bool = False

    # [배치 분모] 완료 파일 분량 누적합 — 매 틱 합산 분모용 (2026-10-07).
    _done_base: float = 0.0

    # 동적 부착 속성 선언화 (X-CTX/P-1) — 누락 시 AttributeError 대신 기본값.
    _prev_bytes: Any = None
    # [ENTRY-6] 플리 폴더 확정 캐시 — 출처별 1회 (충돌 접미사 고정용).
    folder_cache: dict[str, str] = field(default_factory=dict)
    _prev_file: Any = None
    _last_tmpfile: Any = None
    _hook_skip_file: Any = None
    _pp_last_file: Any = None
    _pp_final_size: Any = None
    _merge_expected: Any = None
    _live_tick_step: int = 0
    _last_pct: float = 0.0
    current_item: Any = None

    def add_error(self, msg: str) -> None:
        """오류 메시지를 수집한다. finalizer가 배치 마감에서 참조한다."""
        self._errors.append(msg)

    @property
    def errors(self) -> list[str]:
        """수집된 오류 목록 (읽기 전용)."""
        return list(self._errors)

    @property
    def last_pct(self) -> float:
        return self._last_pct

    @last_pct.setter
    def last_pct(self, value: float) -> None:
        self._last_pct = value

    @property
    def meta_logged(self) -> bool:
        return self._meta_logged

    @meta_logged.setter
    def meta_logged(self, value: bool) -> None:
        self._meta_logged = value

    @property
    def hook_seen_any(self) -> bool:
        return self._hook_seen_any

    @hook_seen_any.setter
    def hook_seen_any(self, value: bool) -> None:
        self._hook_seen_any = value

    @property
    def hook_skip_file(self) -> Any:
        return self._hook_skip_file

    @hook_skip_file.setter
    def hook_skip_file(self, value: Any) -> None:
        self._hook_skip_file = value

    @property
    def pp_last_file(self) -> Any:
        return self._pp_last_file

    @pp_last_file.setter
    def pp_last_file(self, value: Any) -> None:
        self._pp_last_file = value

    @property
    def live_tick_step(self) -> int:
        return self._live_tick_step

    @live_tick_step.setter
    def live_tick_step(self, value: int) -> None:
        self._live_tick_step = value

    @property
    def last_speed(self) -> str:
        return str(getattr(self, "_last_speed", "") or "")

    @last_speed.setter
    def last_speed(self, value: str) -> None:
        self._last_speed = value

    @property
    def last_out_path(self) -> Any:
        return getattr(self, "_last_out_path", None)

    @last_out_path.setter
    def last_out_path(self, value: Any) -> None:
        self._last_out_path = value

    def advance_target(self, idx: int, url: str) -> None:
        """타겟 진행 상태를 단일 지점에서 안전하게 업데이트하고 속도계 윈도우를 초기화한다."""
        self.current_idx = idx
        self.current_url = url
        self.current_file = None
        self._meta_logged = False
        self._last_tick_t = 0.0
        self._last_tick_sig = None
        if self.speed_win:
            self.speed_win.reset()

def resolve_ffmpeg_location():
    """ffmpeg 해소 (A-4) — pipeline이 infra를 본다. 미수급이면 None."""
    try:
        from minint.infra.components_registry import ffmpeg_exe

        _p = ffmpeg_exe()
        return str(_p) if _p else None
    except Exception:  # noqa: BLE001 — 해석 실패는 미설치 취급
        return None


def resolve_node_path():
    """node 해소 (A-4) — 미수급이면 None (deno 폴백)."""
    try:
        from minint.infra.node_provider_service import node_exe

        _p = node_exe()
        return str(_p) if _p else None
    except Exception:  # noqa: BLE001 — 탐색 실패 무시
        return None


def resolve_cookiefile(cfg: dict | None, domains=None) -> str | None:
    """쿠키 스냅샷 해소 (A-4) — 핀고정 우선, 실패 시 None (레거시 폴백).

    [핀고정 스냅샷] browser dir newest-pickup은 컴포넌트 데코이 DB를
    고를 때가 있어 age 인증이 깨진다. 핀고정 추출→cookies.txt를
    먼저 시도하고, 실패해야 레거시 browser 모드로 떨어진다.

    domains: 핸들러 쿠키 도메인 (M2b). None/빈값이면 전역 allow (호환).
    """
    try:
        browser = (cfg or {}).get("browser_cookie", "none")
        if browser in ("none", "auto", "cookie_file"):
            return None
        from minint.infra.ytdlp.pinned_cookies import (
            snapshot_path,
            snapshot_pinned_cookies,
        )

        snap = snapshot_pinned_cookies(browser, domains=domains or None)
        return snapshot_path() if snap is not None else None
    except Exception:  # noqa: BLE001 — 스냅샷 실패는 레거시
        return None


def _site_cookie_domains(ctx) -> tuple | None:
    """현 항목 사이트의 쿠키 도메인 (M2b) — 모르면 None (전역 allow)."""
    try:
        from minint.sites import registry as _sites_reg

        _item = getattr(ctx, "current_item", None)
        _site = str(getattr(_item, "site", "") or "")
        _h = _sites_reg.HANDLERS.get(_site)
        if _h is None:
            return None
        return tuple(_h.cookie_domains()) or None
    except Exception:  # noqa: BLE001 — 판정 실패 시 전역 allow
        return None
