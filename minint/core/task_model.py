### task_model.py - 개별 다운로드 태스크 도메인 모델
"""다중 다운로드 파이프라인의 개별 작업 상태 및 메타데이터 엔티티.

Core 계층의 순수 파이썬 데이터클래스로 정의되며, UI나 Qt에 의존하지 않는다.
상태 전이 유효성 검증 및 Plan [18] HistoryStore 연계 직렬화 계약을 제공한다.
"""
from __future__ import annotations

import datetime
import uuid
from dataclasses import dataclass, field
from enum import Enum


class TaskState(Enum):
    """개별 태스크의 상태 머신."""

    QUEUED = "QUEUED"            # 대기열 진입 (대기 중)
    ANALYZING = "ANALYZING"      # URL 메타데이터 분석 중
    READY = "READY"              # 분석 완료 (다운로드 준비 완료)
    DOWNLOADING = "DOWNLOADING"  # 다운로드 진행 중
    PAUSED = "PAUSED"            # 일시정지됨
    FINISHED = "FINISHED"        # 다운로드 완료
    FAILED = "FAILED"            # 실패 / 에러 발생
    ABORTED = "ABORTED"          # 사용자 취소 / 중단


class InvalidStateTransitionError(ValueError):
    """허용되지 않은 태스크 상태 전이 시도 시 발생하는 예외."""


# [R-2 단일화] POT 게이트 판정 — ui·control에 복사되던 판정식의 단일 진실.
# HANDOVER §3 '다운로드 게이트' 상수 목록의 유일한 코드 출처이다.
# [핵심 변경] subscriber_only(멤버십) 제외 — Layer 1/2에서 쿠키+JS솔버로
# 1080p+ 수급 가능. 봇 체크는 ErrorCode.BOT_CHECK → Layer 3 라우팅.
_POT_AVAIL_GATED = ("needs_auth", "premium_only", "private")


def needs_pot(info: dict | None) -> bool:
    """PO 토큰 필요 여부 — age_limit>0(성인인증)만 필수 게이트."""
    if not info:
        return False
    age_limit = info.get("age_limit") or 0
    if age_limit > 0:
        return True
    availability = info.get("availability") or ""
    return isinstance(availability, str) and availability.lower() in _POT_AVAIL_GATED


@dataclass
class BatchGroup:
    """한 번 기동된 묶음 다운로드 — 멤버 태스크 ID 순서 = 배치 순서.

    카드는 배치당 1장(`card_batch_{id}#l1..4`). 멤버는 상태 추적용으로만
    존재하고 화면은 배치 카드가 소유한다. [R]은 완주 후 전체 멤버 재기동
    (입양으로 같은 카드, 수신済み는 스킵). 다운 중 [R]은 잠금.
    목록(플레이리스트·페이지·TXT) 분석 성공 시 멤버 없이 먼저 생긴다 —
    entries/selected가 표시 SSOT, 멤버 태스크는 다운로드 기동 때 만든다.
    """

    batch_id: str = field(default_factory=lambda: f"batch_{uuid.uuid4().hex[:8]}")
    title: str = ""
    source_url: str = ""
    member_ids: list[str] = field(default_factory=list)
    v_id: str = "auto"
    a_id: str = "auto"
    # 자동 재시도 — 재시도 가능 실패만 최대 2회 추가 패스 (총 3 시도).
    retry_pass: int = 0
    # 재시도 대기 마감 (monotonic 초, 0이면 대기 없음) — L3 카운트다운용.
    retry_wait_until: float = 0.0
    # 목록 헤드 (PLAYLIST/PAGE/TXT) — L1 거터 KIND + L2 개수 표시 SSOT
    kind: str = ""               # "playlist", "page", "txt"
    platform: str = ""           # "YOUTUBE" 등 (L1 거터)
    page_tab: str = ""           # kind="page"일 때 탭명
    entries: list = field(default_factory=list)
    expanded: dict = field(default_factory=dict)
    selected: list = field(default_factory=list)  # 확정 entry url, 비어 있으면 전체


# 허용된 상태 전이 매트릭스 (현재 상태 -> 전이 가능한 다음 상태 집합)
_ALLOWED_TRANSITIONS: dict[TaskState, set[TaskState]] = {
    TaskState.QUEUED: {
        TaskState.ANALYZING,
        TaskState.READY,
        TaskState.DOWNLOADING,
        TaskState.ABORTED,
    },
    TaskState.ANALYZING: {
        TaskState.READY,
        TaskState.FAILED,
        TaskState.ABORTED,
    },
    TaskState.READY: {
        TaskState.DOWNLOADING,
        TaskState.ANALYZING,     # 재분석 / 포맷 재선택
        TaskState.FINISHED,      # 스킵 확정 (받을 게 없음)
        TaskState.ABORTED,
    },
    TaskState.DOWNLOADING: {
        TaskState.PAUSED,
        TaskState.FINISHED,
        TaskState.FAILED,
        TaskState.ABORTED,
    },
    TaskState.PAUSED: {
        TaskState.DOWNLOADING,   # 재개
        TaskState.READY,         # [C-7] 대기 복귀 — resume_task 우회 제거
        TaskState.ABORTED,
    },
    TaskState.FINISHED: {
        TaskState.DOWNLOADING,   # 재다운로드
        TaskState.READY,
    },
    TaskState.FAILED: {
        TaskState.ANALYZING,     # 재분석
        TaskState.DOWNLOADING,   # 재시도
        TaskState.READY,
        TaskState.ABORTED,
    },
    TaskState.ABORTED: {
        TaskState.QUEUED,        # 재기동
        TaskState.ANALYZING,
        TaskState.READY,
        TaskState.DOWNLOADING,
    },
}


def _now() -> datetime.datetime:
    """타임존 aware 현재 시각."""
    return datetime.datetime.now().astimezone()


@dataclass
class DownloadTask:
    """개별 다운로드 작업의 생명주기와 메타데이터를 소유하는 도메인 엔티티."""

    url: str
    task_id: str = field(default_factory=lambda: f"task_{uuid.uuid4().hex[:8]}")
    state: TaskState = TaskState.QUEUED

    # 미디어 메타데이터
    platform: str = ""           # "YOUTUBE", "CHZZK", "SOOP" 등
    title: str = ""
    author: str = ""
    resolution: str = ""         # "1080p60", "720p" 등
    kind: str = ""               # "vod", "shorts", "live" 등
    page_tab: str = ""           # kind="page"일 때 탭명 (videos/shorts/streams/...)
    vcodec: str = ""
    acodec: str = ""
    format_id: str = ""          # "399+251", "1080p" 등

    # 파일 및 진행률
    file_path: str = ""
    file_size: int = 0           # 바이트 단위
    progress_pct: float = 0.0    # 0.0 ~ 100.0
    speed: str = ""
    eta: str = ""
    error_msg: str = ""
    # 라이브 펄스 스텝 — 분모 없는 녹화 진행의 바운스 위치 (틱마다 +1)
    live_step: int = 0

    # 시간 기록
    created_at: datetime.datetime = field(default_factory=_now)
    finished_at: datetime.datetime | None = None

    # 원시 분석 데이터 (선택 포맷 및 상세)
    info: dict = field(default_factory=dict)
    v_list: list = field(default_factory=list)
    a_list: list = field(default_factory=list)
    variants: list = field(default_factory=list)  # M3a — 단일 정본 (M4 렌더·M5 확장)
    selected_v_id: str | None = None
    selected_a_id: str | None = None

    def set_formats(self, v_list, a_list) -> None:
        """포맷 적재 (M3a) — variants 정본 + v/a 호환 dual-write (M3b 삭제)."""
        from minint.media.variant import variants_from_lists

        self.v_list = list(v_list or [])
        self.a_list = list(a_list or [])
        self.variants = variants_from_lists(self.v_list, self.a_list)
    # 스킵 확정 ( avalready/중복·게이트 등) — FINISHED와 함께, tails 집계용
    skipped: bool = False
    # 실패 원인 코드 (ErrorCode.value) — L3 원인 표시용
    error_code: str = ""
    # 단독 자동 재시도 — 배치 retry_wait_until/retry_pass와 동일 계약.
    # 배치 없는 FAILED이 재시도 가능 코드면 카운트다운 후 자동 재기동한다
    # (빨강 즉시 금지 — 403 원인 불명). 배치 멤버는 배치 측이 맡는다.
    retry_wait_until: float = 0.0
    retry_pass: int = 0
    # POT 게이트 추적 — 카드 L3 게이트 진행 표시용 ( PotCoordinator 바깥 상태).
    # gated: 분석/기동 시점에 needs_pot 판정 (서버 필요 영상).
    # pot_wait: 게이트 대기 중 (worker 기동 시 transition_to가 내린다).
    gated: bool = False
    pot_wait: bool = False

    def transition_to(self, new_state: TaskState) -> None:
        """상태 전이 수행 및 타임스탬프 갱신.

        허용되지 않은 전이 시 InvalidStateTransitionError 발생.
        """
        if new_state == self.state:
            return

        allowed = _ALLOWED_TRANSITIONS.get(self.state, set())
        if new_state not in allowed:
            raise InvalidStateTransitionError(
                f"Invalid transition from {self.state.name} to {new_state.name} (task_id: {self.task_id})"
            )

        self.state = new_state
        # [POT 대기 해제] 워커가 실제로 뛰면 게이트 대기는 끝이다 —
        # 카드 L3 probing 표시의 유일한 하강 지점 (실패 시는 호출부가 내린다).
        if new_state == TaskState.DOWNLOADING:
            self.pot_wait = False
        if new_state in (TaskState.FINISHED, TaskState.FAILED, TaskState.ABORTED):
            self.finished_at = _now()
        elif new_state == TaskState.DOWNLOADING and self.finished_at is not None:
            # 재시작 시 완료 시각 초기화
            self.finished_at = None

    def update_progress(self, pct: float, speed: str = "", eta: str = "") -> None:
        """진행률 및 속도 갱신."""
        self.progress_pct = max(0.0, min(100.0, float(pct)))
        if speed:
            self.speed = str(speed)
        if eta:
            self.eta = str(eta)

    def to_history_record(self) -> dict:
        """Plan [18] SQLite HistoryStore 연계용 직렬화 레코드 딕셔너리."""
        codecs = [c for c in (self.vcodec, self.acodec) if c and c != "-"]
        codec_str = " + ".join(codecs) if codecs else ""
        return {
            "task_id": self.task_id,
            "url": self.url,
            "title": self.title,
            "author": self.author,
            "platform": self.platform,
            "quality": self.resolution,
            "codec": codec_str,
            "file_path": self.file_path,
            "file_size": self.file_size,
            "status": self.state.value,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


def _is_same_batch(last_key, last_seq, was_aborted, was_failed, key, seq,
                   was_paused: bool = False) -> bool:
    """같은 배치 재진입인가 — 슬롯 재사용 판정 단일 출처.

    중단 재개(abort→resume)·일시중지 계속(pause→resume) 또는 전패 실패
    재시도(fail→retry)면 같은 슬롯을 제자리 갱신한다 (4줄 유지).
    성공·스킵·부분실패 뒤는 새 배치다 —
    스킵은 닫힌 것으로 보고 다음 Start가 새 줄을 낸다 (쌓임이 증거).
    """
    if last_key is None or key != last_key or seq != last_seq:
        return False
    return bool(was_aborted or was_failed or was_paused)
