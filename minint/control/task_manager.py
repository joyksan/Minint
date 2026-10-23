### task_manager.py - 다중 다운로드 워커 풀 및 동시성 큐 오케스트레이터
"""다중 다운로드 작업의 수명주기, 동시성 제한, 워커 풀, 개별 제어를 관장한다.

- `max_concurrent` 제한 기반 FIFO 대기열 큐잉.
- `DownloadTask` 상태 머신과 `DownloadWorker` 인스턴스 1:1 매핑.
- 태스크별 독립된 제어 신호 브릿지(_TaskWorkerBridge)로 격리된 cancel/pause 지원.
- 좀비 워커 자연 회수 패턴(Guardrail §3-5, §3-75) 준수: GUI 블로킹 없이 자원 정리.
- UI와는 오직 Qt 시그널로만 소통하여 느슨한 결합(Decoupling) 보장.
"""
from __future__ import annotations

import copy
import logging
import os
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal

from minint.core.task_model import (
    BatchGroup,
    DownloadTask,
    InvalidStateTransitionError,
    TaskState,
    needs_pot,
)
from minint.core.url_normalizer import same_target

logger = logging.getLogger(__name__)


class _TaskWorkerBridge(QObject):
    """개별 워커 전용 제어 시그널 브릿지.

    단일 다운로드 시절의 전역 시그널 방식을 대체하여,
    특정 태스크의 워커에만 중단/일시중지 신호를 격리 전달한다.
    """

    canceled_changed = Signal(bool)
    paused_changed = Signal(bool)
    skip_changed = Signal(bool)


class TaskManager(QObject):
    """다중 다운로드 워커 풀 및 큐 관리 오케스트레이터."""

    # UI / View 연동용 Qt 시그널
    task_added = Signal(object)              # (task: DownloadTask)
    task_removed = Signal(str)               # (task_id: str)
    task_state_changed = Signal(str, object) # (task_id: str, new_state: TaskState)
    task_progress = Signal(str, dict)        # (task_id: str, payload: dict)
    task_finished = Signal(str, int, int)    # (task_id: str, success: int, fail: int)
    all_tasks_finished = Signal()             # 큐와 실행 풀이 모두 비었을 때 방출
    analysis_adopted = Signal(str)            # (task_id) 분석 귀속+READY — 뷰는 구독으로 반응 (G-2a)

    def __init__(
        self,
        max_concurrent: int = 5,
        worker_factory: Callable[..., Any] | None = None,
        cfg: dict | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.max_concurrent = max(1, int(max_concurrent))
        self._cfg = cfg or {}
        self._worker_factory = worker_factory or self._default_worker_factory

        self._tasks: dict[str, DownloadTask] = {}
        self._queue: list[str] = []
        self._workers: dict[str, Any] = {}
        self._bridges: dict[str, _TaskWorkerBridge] = {}
        self._batches: dict[str, BatchGroup] = {}
        self._batch_member: dict[str, str] = {}
        self._zombies: list[Any] = []

    # ── 기본 워커 생성 팩토리 ──────────────────────────────────
    @staticmethod
    def _default_worker_factory(
        targets: list,
        cfg: dict,
        v_sel: str = "auto",
        a_sel: str = "auto",
        is_live_hint: bool = False,
        v_spec: dict | None = None,
        audio_desc: str = "",
        canceled_signal: Any = None,
        skip_signal: Any = None,
        paused_signal: Any = None,
        live_session_stats: Any = None,
    ) -> Any:
        from minint.workers.downloader import DownloadWorker

        return DownloadWorker(
            targets=targets,
            cfg=cfg,
            state_dict=None,
            v_sel=v_sel,
            a_sel=a_sel,
            is_live_hint=is_live_hint,
            v_spec=v_spec or {},
            audio_desc=audio_desc,
            canceled_signal=canceled_signal,
            skip_signal=skip_signal,
            paused_signal=paused_signal,
            live_session_stats=live_session_stats,
        )

    # ── 속성 및 조회 ──────────────────────────────────────────
    @property
    def running_count(self) -> int:
        return len(self._workers)

    @property
    def queued_count(self) -> int:
        return len(self._queue)

    @property
    def total_count(self) -> int:
        return len(self._tasks)

    def get_task(self, task_id: str) -> DownloadTask | None:
        return self._tasks.get(task_id)

    def list_tasks(self) -> list[DownloadTask]:
        return list(self._tasks.values())

    # ── 배치 그룹 ─────────────────────────────────────────────
    def create_batch(
        self,
        member_ids: list[str],
        title: str = "",
        source_url: str = "",
        v_id: str = "auto",
        a_id: str = "auto",
        kind: str = "",
        platform: str = "",
        page_tab: str = "",
        entries: list | None = None,
        expanded: dict | None = None,
        selected: list | None = None,
    ) -> str:
        """배치 그룹 생성 — 멤버 순서가 배치 순서다. batch_id 반환."""
        batch = BatchGroup(
            title=title,
            source_url=source_url,
            member_ids=list(member_ids),
            v_id=v_id,
            a_id=a_id,
            kind=kind,
            platform=platform,
            page_tab=page_tab,
            entries=list(entries or []),
            expanded=dict(expanded or {}),
            selected=list(selected or []),
        )
        self._batches[batch.batch_id] = batch
        for tid in batch.member_ids:
            self._batch_member[tid] = batch.batch_id
        return batch.batch_id

    def get_batch(self, batch_id: str) -> BatchGroup | None:
        """배치 조회 — 없으면 None."""
        return self._batches.get(batch_id)

    def attach_members(self, batch_id: str, task_ids: list[str]) -> bool:
        """멤버 등록 — 다운로드 기동 시 lazy 멤버를 배치에 귀속시킨다."""
        batch = self._batches.get(batch_id)
        if batch is None:
            return False
        try:
            for tid in task_ids or []:
                if tid and tid not in batch.member_ids:
                    batch.member_ids.append(tid)
                if tid:
                    self._batch_member[tid] = batch_id
        except Exception:  # noqa: BLE001 — 귀속 실패 무시
            return False
        return True

    def discard_batch(self, batch_id: str) -> bool:
        """배치 파기 — 배치 + 현 소속 멤버 태스크를 매니저에서 제거한다 ([x]).

        다른 배치로 재귀속된 멤버는 건드리지 않는다.
        """
        batch = self._batches.pop(batch_id, None)
        if batch is None:
            return False
        for tid in list(batch.member_ids or []):
            if self._batch_member.get(tid) != batch_id:
                continue
            self._batch_member.pop(tid, None)
            if tid in self._tasks:
                self.abort_task(tid)
                self._tasks.pop(tid, None)
                self.task_removed.emit(tid)
        return True

    def batch_of_task(self, task_id: str) -> BatchGroup | None:
        """태스크가 속한 배치 — 미소속이면 None."""
        bid = self._batch_member.get(task_id)
        return self._batches.get(bid) if bid else None

    def batch_members(self, batch_id: str) -> list[DownloadTask]:
        """배치 멤버 태스크 (배치 순서 유지, 소실분 제외)."""
        batch = self._batches.get(batch_id)
        if batch is None:
            return []
        return [t for tid in batch.member_ids if (t := self._tasks.get(tid)) is not None]

    # ── 태스크 등록 / 제거 ────────────────────────────────────
    def add_task(self, task: DownloadTask, auto_start: bool = True) -> str:
        """새 다운로드 태스크를 등록하고 필요 시 대기열에 진입시킨다."""
        if task.task_id in self._tasks:
            return task.task_id

        self._tasks[task.task_id] = task
        self.task_added.emit(task)

        if auto_start and task.state in (TaskState.QUEUED, TaskState.READY):
            if task.task_id not in self._queue:
                self._queue.append(task.task_id)
            self._pump_queue()

        return task.task_id

    def remove_task(self, task_id: str) -> bool:
        """태스크를 중단하고 풀/대기열에서 완전히 제거한다."""
        if task_id not in self._tasks:
            return False

        self.abort_task(task_id)
        self._tasks.pop(task_id, None)
        self._batch_member.pop(task_id, None)
        self.task_removed.emit(task_id)
        return True

    # ── 태스크 제어 API ───────────────────────────────────────
    def start_task(self, task_id: str) -> bool:
        """대기열에 있는 태스크를 수동 기동하거나 큐에 인입한다."""
        task = self._tasks.get(task_id)
        if task is None:
            return False

        if task.state == TaskState.PAUSED:
            return self.resume_task(task_id)

        if task.state in (TaskState.FAILED, TaskState.ABORTED):
            return self.retry_task(task_id)

        if task_id not in self._queue and task_id not in self._workers:
            if task.state != TaskState.READY:
                try:
                    task.transition_to(TaskState.READY)
                except InvalidStateTransitionError:
                    task.state = TaskState.READY
                self.task_state_changed.emit(task_id, TaskState.READY)
            self._queue.append(task_id)

        self._pump_queue()
        return True

    def abort_task(self, task_id: str) -> bool:
        """특정 태스크를 즉시 중단한다. 다른 워커에는 일체 영향을 주지 않는다."""
        task = self._tasks.get(task_id)
        if task is None:
            return False

        # 1) 대기열에서 제거
        self._queue = [tid for tid in self._queue if tid != task_id]

        # 2) 실행 중인 워커가 있는 경우 격리 킬체인 가동
        worker = self._workers.pop(task_id, None)
        bridge = self._bridges.pop(task_id, None)

        if worker is not None:
            if bridge is not None:
                try:
                    bridge.canceled_changed.emit(True)
                except Exception:  # noqa: BLE001, S110 — 신호 발송 실패 무시
                    logger.debug("noqa: BLE001, S110 — 신호 발송 실패 무시", exc_info=True)
                    pass

            try:
                st = getattr(worker, "_live_state", None)
                if isinstance(st, dict):
                    st["canceled"] = True
            except Exception:  # noqa: BLE001, S110 — 플래그 세팅 실패 무시
                logger.debug("noqa: BLE001, S110 — 플래그 세팅 실패 무시", exc_info=True)
                pass

            try:
                req = getattr(worker, "requestInterruption", None)
                if callable(req):
                    req()
            except Exception:  # noqa: BLE001, S110 — 인터럽트 요청 실패 무시
                logger.debug("noqa: BLE001, S110 — 인터럽트 요청 실패 무시", exc_info=True)
                pass

            try:
                from minint.infra.os_platform import kill_tree

                ctx = getattr(worker, "_ctx", None)
                procs = [
                    getattr(worker, "_live_proc", None),
                    getattr(ctx, "_live_proc", None) if ctx else None,
                ]
                for p in procs:
                    if p is not None:
                        try:
                            kill_tree(p)
                        except OSError:
                            logger.debug("silent OSError", exc_info=True)
                            pass
                worker._live_proc = None
            except Exception:  # noqa: BLE001, S110 — 킬 실패 무시
                logger.debug("noqa: BLE001, S110 — 킬 실패 무시", exc_info=True)
                pass

            try:
                worker.finished_all.disconnect()
            except Exception:  # noqa: BLE001, S110 — 시그널 해제 실패 무시
                logger.debug("noqa: BLE001, S110 — 시그널 해제 실패 무시", exc_info=True)
                pass

            self._zombies.append(worker)

        # 3) 태스크 상태 전이
        if task.state != TaskState.ABORTED:
            try:
                task.transition_to(TaskState.ABORTED)
            except InvalidStateTransitionError:
                task.state = TaskState.ABORTED
            self.task_state_changed.emit(task_id, TaskState.ABORTED)

        # 4) 빈 슬롯 확보로 다음 대기 작업 펌프
        self._pump_queue()
        return True

    def pause_task(self, task_id: str) -> bool:
        """실행 중인 태스크를 일시정지하고 슬롯을 양보한다."""
        task = self._tasks.get(task_id)
        if task is None or task.state != TaskState.DOWNLOADING:
            return False

        worker = self._workers.pop(task_id, None)
        bridge = self._bridges.pop(task_id, None)

        if worker is not None:
            if bridge is not None:
                try:
                    bridge.paused_changed.emit(True)
                except Exception:  # noqa: BLE001, S110 — 신호 발송 실패 무시
                    logger.debug("noqa: BLE001, S110 — 신호 발송 실패 무시", exc_info=True)
                    pass

            try:
                st = getattr(worker, "_live_state", None)
                if isinstance(st, dict):
                    st["paused"] = True
            except Exception:  # noqa: BLE001, S110 — 플래그 세팅 실패 무시
                logger.debug("noqa: BLE001, S110 — 플래그 세팅 실패 무시", exc_info=True)
                pass

            try:
                worker.finished_all.disconnect()
            except Exception:  # noqa: BLE001, S110 — 시그널 해제 실패 무시
                logger.debug("noqa: BLE001, S110 — 시그널 해제 실패 무시", exc_info=True)
                pass

            self._zombies.append(worker)

        try:
            task.transition_to(TaskState.PAUSED)
        except InvalidStateTransitionError:
            task.state = TaskState.PAUSED
        self.task_state_changed.emit(task_id, TaskState.PAUSED)

        self._pump_queue()
        return True

    def resume_task(self, task_id: str) -> bool:
        """일시정지된 태스크를 대기열에 재진입시켜 재개한다."""
        task = self._tasks.get(task_id)
        if task is None or task.state != TaskState.PAUSED:
            return False

        try:
            task.transition_to(TaskState.READY)
        except InvalidStateTransitionError:
            task.state = TaskState.READY
        self.task_state_changed.emit(task_id, TaskState.READY)

        if task_id not in self._queue:
            self._queue.append(task_id)
        self._pump_queue()
        return True

    def retry_task(self, task_id: str, force: bool = False) -> bool:
        """실패하거나 중단된 태스크를 재시도한다.

        force면 FINISHED(완료·스킵)도 받아 같은 카드에서 다시 받는다 —
        아카이브·nooverwrites 스킵 우회 (명시 R 전용, 자동 재시도 무관).
        """
        task = self._tasks.get(task_id)
        if task is None:
            return False
        if not force and task.state not in (TaskState.FAILED, TaskState.ABORTED):
            return False

        try:
            task.transition_to(TaskState.READY)
        except InvalidStateTransitionError:
            task.state = TaskState.READY
        task.force_redownload = bool(force)
        task.skipped = False
        task.error_msg = ""
        task.update_progress(0.0, "", "")
        self.task_state_changed.emit(task_id, TaskState.READY)

        if task_id not in self._queue:
            self._queue.append(task_id)
        self._pump_queue()
        return True

    # ── 진행률 갱신 라우팅 ───────────────────────────────────
    def update_task_progress(
        self,
        task_id: str,
        pct: float,
        speed: str = "",
        eta: str = "",
        file_name: str = "",
    ) -> None:
        """특정 태스크의 진행률을 갱신하고 시그널을 방출한다."""
        task = self._tasks.get(task_id)
        if task is None:
            return

        task.update_progress(pct, speed, eta)
        if file_name and not task.file_path:
            task.file_path = file_name

        payload = {
            "percent": task.progress_pct,
            "speed": task.speed,
            "eta": task.eta,
            "file_name": file_name or task.file_path,
        }
        self.task_progress.emit(task_id, payload)

    def adopt_analysis_result(self, url: str, *, info: dict | None = None,
                              variants: list | None = None, platform: str = "",
                              kind: str = "", audio_only: bool = False,
                              pot_ready: bool = True) -> str | None:
        """[G-2a] 분석 결과 귀속 — 매칭·필드 채움·READY 전이를 상태머신이 수행.

        카드 시드·슬롯 정리는 하지 않는다 — `analysis_adopted` 구독(뷰)이 반응.
        매칭 없으면 None.
        """
        info = info or {}
        variants = variants or []
        task = None
        try:
            for t in self.list_tasks():
                # 빈 URL 태스크는 매칭 제외 — "" in url이 True라 전 분석을 가로챈다
                if not t.url or not url:
                    continue
                if same_target(t.url, url):
                    task = t
                    break
        except Exception:  # noqa: BLE001 — 조회 실패 시 미귀속
            return None
        if task is None:
            return None
        task.title = str(info.get("title") or task.title or "")
        # [표시 체인과 동일 폴백] 치지직 라이브 등은 channel_name만 있다.
        _ch = info.get("channel")
        if isinstance(_ch, dict):
            _ch = _ch.get("channelName") or ""
        task.author = str(info.get("uploader") or info.get("channel_name") or _ch or task.author or "")
        task.platform = str(platform or task.platform or "")
        task.resolution = str(info.get("resolution") or task.resolution or "")
        # 종류는 표시 SSOT에 위임 — URL 추측 금지 (BUG-18/19).
        task.kind = str(kind or task.kind or "")
        task.format_id = str(info.get("format_id") or task.format_id or "")
        task.info = dict(info)
        try:
            task.info["audio_only"] = bool(audio_only)
        except Exception:  # noqa: BLE001, S110 — 플래그 실패 무시
            logger.debug("noqa: BLE001, S110 — 플래그 실패 무시", exc_info=True)
            pass
        task.variants = list(variants)
        # 게이트 판정 보관 — 카드 L3 게이트 진행 표시용.
        try:
            task.gated = bool(needs_pot(info))
            # 시드 시점에 게이트가 안 끝났으면 카드 L3가 probing을 말한다.
            task.pot_wait = bool(task.gated and not pot_ready)
        except Exception:  # noqa: BLE001, S110 — 판정 실패 시 미표시
            logger.debug("noqa: BLE001, S110 — 판정 실패 시 미표시", exc_info=True)
            pass
        # 재시도 성공이면 FAILED에서도 부활한다 — 제목·포맷이 왔으니 READY가 맞다
        if task.state in (TaskState.QUEUED, TaskState.ANALYZING, TaskState.FAILED):
            try:
                task.transition_to(TaskState.READY)
            except InvalidStateTransitionError:
                task.state = TaskState.READY
            self.task_state_changed.emit(task.task_id, TaskState.READY)
        self.analysis_adopted.emit(task.task_id)
        return task.task_id

    def absorb_skip(self, task_id: str) -> DownloadTask | None:
        """SKIP 흡수 (R-11/M11) — 멤버 조용히 FINISHED+skipped.

        매칭 없으면 None (호출부는 기존대로 인쇄한다).
        """
        task = self._tasks.get(task_id)
        if task is None:
            return None
        try:
            task.skipped = True
        except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
            logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
            pass
        if task.state != TaskState.FINISHED:
            try:
                task.transition_to(TaskState.FINISHED)
            except InvalidStateTransitionError:
                task.state = TaskState.FINISHED
            self.task_state_changed.emit(task_id, TaskState.FINISHED)
            # [안1] 완료 키 영속 — 재시작 후 중복방지 + 히스토리.
            try:
                from minint.core.download_archive import get_archive

                get_archive().record(getattr(task, "url", "") or "")
            except Exception:  # noqa: BLE001, S110 — 기록 실패가 전이를 막지 않음
                logger.debug("noqa: BLE001, S110 — 기록 실패가 전이를 막지 않음", exc_info=True)
                pass
        return task

    def absorb_done(self, task_id: str, *,
                    media_ref: str = "") -> DownloadTask | None:
        """완료 흡수 (R-11/M11) — 멤버 1건 성공 조용히 FINISHED.

        스킵과 달리 skipped 플래그는 세우지 않는다. 제목은 틱 경로가
        맡으므로 여기서 손대지 않는다. 매칭 없으면 None.
        """
        task = self._tasks.get(task_id)
        if task is None:
            return None
        try:
            self.update_task_progress(task_id, pct=100.0, speed="")
        except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
            logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
            pass
        try:
            if media_ref:
                task.file_path = str(media_ref)
                try:
                    import os as _os

                    task.file_size = int(_os.path.getsize(media_ref))
                except OSError:
                    logger.debug("silent OSError", exc_info=True)
                    pass
        except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
            logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
            pass
        if task.state in (
            TaskState.DOWNLOADING,
            TaskState.READY,
            TaskState.QUEUED,
        ):
            try:
                task.transition_to(TaskState.FINISHED)
            except InvalidStateTransitionError:
                task.state = TaskState.FINISHED
            self.task_state_changed.emit(task_id, TaskState.FINISHED)
            # [안1] 완료 키 영속 — 재시작 후 중복방지 + 히스토리.
            try:
                from minint.core.download_archive import get_archive

                get_archive().record(getattr(task, "url", "") or "")
            except Exception:  # noqa: BLE001, S110 — 기록 실패가 전이를 막지 않음
                logger.debug("noqa: BLE001, S110 — 기록 실패가 전이를 막지 않음", exc_info=True)
                pass
        return task

    def absorb_fail(self, task_id: str, *, msg: str = "",
                    error_code: str = "") -> DownloadTask | None:
        """실패 흡수 (R-11/M11) — 귀속 실패 조용히 FAILED + 원인 기록.

        매칭 없으면 None (호출부는 기존대로 인쇄한다).
        """
        task = self._tasks.get(task_id)
        if task is None:
            return None
        if msg:
            try:
                task.error_msg = str(msg)
            except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
                pass
        if error_code:
            try:
                task.error_code = str(error_code)
            except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
                pass
        if task.state in (
            TaskState.DOWNLOADING,
            TaskState.READY,
            TaskState.QUEUED,
        ):
            try:
                task.transition_to(TaskState.FAILED)
            except InvalidStateTransitionError:
                task.state = TaskState.FAILED
            self.task_state_changed.emit(task_id, TaskState.FAILED)
        return task

    def absorb_tick_progress(self, task_id: str, *, pct: float,
                             title: str = "",
                             speed: str = "") -> tuple | None:
        """진행 틱 흡수 (W-14) — DOWNLOADING 승격 + 제목 + 진행률.

        (task, title_arrived) 반환. 매칭 없으면 None.
        """
        task = self._tasks.get(task_id)
        if task is None:
            return None
        # 멤버 DOWNLOADING 승격 — 배치 진행 중 첫 틱에서 올라탄다
        if task.state in (
            TaskState.QUEUED,
            TaskState.READY,
            TaskState.ANALYZING,
        ):
            try:
                task.transition_to(TaskState.DOWNLOADING)
            except Exception:  # noqa: BLE001 — 전이 실패 시 강제
                task.state = TaskState.DOWNLOADING
            self.task_state_changed.emit(task_id, TaskState.DOWNLOADING)
        # [구 단계 계승] hook 구조 제목 — 미분석 태스크 1행이 여기서 채워진다
        title_arrived = bool(title and not task.title)
        if title_arrived:
            task.title = title
        self.update_task_progress(task_id, pct=float(pct), speed=speed)
        return task, title_arrived

    def absorb_tick_conclusion(self, task_id: str, *, media_ref: str = "",
                               msg: str = "", error_code: str = "",
                               is_error: bool = False) -> DownloadTask | None:
        """결론 틱 흡수 (W-14) — LIVE 스텝·경로·원인 기록 + 실패 즉시 전이.

        경로는 원자 참조, 크기는 실측한다. 매칭 없으면 None.
        """
        import os as _os

        task = self._tasks.get(task_id)
        if task is None:
            return None
        # LIVE 펄스(분모 없는 녹화 틱)는 스텝만 전진시킨다.
        if (task.kind or "").upper() == "LIVE":
            task.live_step += 1
        if media_ref:
            task.file_path = str(media_ref)
            try:
                task.file_size = int(_os.path.getsize(media_ref))
            except OSError:
                logger.debug("silent OSError", exc_info=True)
                pass
        if is_error and msg:
            task.error_msg = str(msg)
        if error_code:
            try:
                task.error_code = str(error_code)
            except Exception:  # noqa: BLE001, S110 — 기록 실패 무시
                logger.debug("noqa: BLE001, S110 — 기록 실패 무시", exc_info=True)
                pass
        # [실패 즉시 전이] 멤버 실패는 배치 끝을 기다리지 않는다 —
        # 카드가 DOWNLOADING에 고착되면 고장으로 보인다.
        if is_error and task.state in (
            TaskState.DOWNLOADING,
            TaskState.READY,
            TaskState.QUEUED,
        ):
            try:
                task.transition_to(TaskState.FAILED)
            except InvalidStateTransitionError:
                task.state = TaskState.FAILED
            self.task_state_changed.emit(task_id, TaskState.FAILED)
        return task

    # ── 내부 스케줄러 및 워커 수명주기 ───────────────────────
    def _pump_queue(self) -> None:
        """대기열에서 여유 동시성 슬롯만큼 태스크를 꺼내어 기동한다."""
        self._cleanup_zombies()

        while len(self._workers) < self.max_concurrent and self._queue:
            task_id = self._queue.pop(0)
            task = self._tasks.get(task_id)
            if task is None:
                continue

            # 이미 종료, 취소, 또는 실행 중인 태스크는 건너뜀
            if task.state in (TaskState.FINISHED, TaskState.ABORTED, TaskState.DOWNLOADING):
                continue

            self._spawn_worker(task)

    def _spawn_worker(self, task: DownloadTask) -> None:
        """태스크에 대응하는 워커 인스턴스를 생성하고 시작한다."""
        try:
            task.transition_to(TaskState.DOWNLOADING)
        except InvalidStateTransitionError:
            task.state = TaskState.DOWNLOADING
        self.task_state_changed.emit(task.task_id, TaskState.DOWNLOADING)

        bridge = _TaskWorkerBridge(self)
        self._bridges[task.task_id] = bridge

        worker_cfg = copy.deepcopy(self._cfg)
        if task.file_path and os.path.dirname(task.file_path):
            worker_cfg["download_path"] = os.path.dirname(task.file_path)
        if getattr(task, "force_redownload", False):
            worker_cfg["force_redownload"] = True
            task.force_redownload = False

        targets = [task.url]
        v_sel = task.selected_v_id or "auto"
        a_sel = task.selected_a_id or "auto"
        v_spec = {"height": task.resolution} if task.resolution else {}

        worker = self._worker_factory(
            targets=targets,
            cfg=worker_cfg,
            v_sel=v_sel,
            a_sel=a_sel,
            is_live_hint=bool(task.kind == "live"),
            v_spec=v_spec,
            canceled_signal=bridge.canceled_changed,
            skip_signal=bridge.skip_changed,
            paused_signal=bridge.paused_changed,
        )
        worker._task_id = task.task_id

        def _finished_handler(s: int, f: int, tid: str = task.task_id) -> None:
            self._on_worker_finished(tid, s, f)

        worker.finished_all.connect(_finished_handler)
        self._workers[task.task_id] = worker

        try:
            worker.start()
        except Exception as e:  # noqa: BLE001 — 워커 기동 실패 예외 포착
            logger.error("Failed to start worker for task %s: %s", task.task_id, e)
            self._workers.pop(task.task_id, None)
            self._bridges.pop(task.task_id, None)
            try:
                task.transition_to(TaskState.FAILED)
            except InvalidStateTransitionError:
                task.state = TaskState.FAILED
            self.task_state_changed.emit(task.task_id, TaskState.FAILED)
            self._pump_queue()

    def _on_worker_finished(self, task_id: str, success_count: int, fail_count: int) -> None:
        """워커 완료 시 상태 전이 및 다음 대기 작업 스케줄링."""
        worker = self._workers.pop(task_id, None)
        self._bridges.pop(task_id, None)
        if worker is not None:
            self._zombies.append(worker)

        task = self._tasks.get(task_id)
        if task is not None and task.state not in (TaskState.ABORTED, TaskState.PAUSED):
            # [C-7] 부분 실패는 FAILED — `success>0 or fail==0`은 9실패/1성공을
            # FINISHED로 둔갑시켰다. 성공 0·실패 0(집계 전 크래시)도 FAILED다.
            new_state = (
                TaskState.FINISHED
                if (fail_count == 0 and success_count > 0)
                else TaskState.FAILED
            )
            try:
                task.transition_to(new_state)
            except InvalidStateTransitionError:
                task.state = new_state
            self.task_state_changed.emit(task_id, task.state)

        self.task_finished.emit(task_id, success_count, fail_count)

        self._pump_queue()

        if not self._workers and not self._queue:
            self.all_tasks_finished.emit()

    def _cleanup_zombies(self) -> None:
        """실행이 종료된 좀비 워커들을 컬렉션에서 회수한다."""
        still_running = []
        for z in self._zombies:
            try:
                if bool(z.isRunning()):
                    still_running.append(z)
            except Exception:  # noqa: BLE001, S110 — 상태 조회 실패 무시
                logger.debug("noqa: BLE001, S110 — 상태 조회 실패 무시", exc_info=True)
                pass
        self._zombies = still_running

    def shutdown(self, wait_ms: int = 1000) -> None:
        """매니저 종료 시 모든 워커에 안전 중단 요청 후 정리한다."""
        self._queue.clear()
        for tid in list(self._workers.keys()):
            self.abort_task(tid)

        for z in list(self._zombies):
            try:
                if bool(z.isRunning()):
                    z.wait(wait_ms)
            except Exception:  # noqa: BLE001, S110 — 대기 실패 무시
                logger.debug("noqa: BLE001, S110 — 대기 실패 무시", exc_info=True)
                pass
