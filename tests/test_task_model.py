### test_task_model.py - DownloadTask 및 TaskState 단위 테스트
from __future__ import annotations

import datetime

import pytest

from minint.core.task_model import (
    DownloadTask,
    InvalidStateTransitionError,
    TaskState,
)


class TestTaskState:
    def test_all_state_enums_exist(self):
        expected_states = {
            "QUEUED",
            "ANALYZING",
            "READY",
            "DOWNLOADING",
            "PAUSED",
            "FINISHED",
            "FAILED",
            "ABORTED",
        }
        actual_states = {s.value for s in TaskState}
        assert actual_states == expected_states


class TestDownloadTaskCreation:
    def test_default_creation(self):
        task = DownloadTask(url="https://youtube.com/watch?v=abcdef12345")
        assert task.url == "https://youtube.com/watch?v=abcdef12345"
        assert task.task_id.startswith("task_")
        assert task.state == TaskState.QUEUED
        assert task.progress_pct == 0.0
        assert task.created_at is not None
        assert task.finished_at is None
        assert task.title == ""
        assert task.author == ""
        assert task.file_path == ""

    def test_custom_fields(self):
        task = DownloadTask(
            url="https://chzzk.naver.com/live/123",
            task_id="task_custom_1",
            platform="CHZZK",
            title="테스트 방송",
            author="스트리머",
            resolution="1080p60",
            kind="live",
            vcodec="av01",
            acodec="opus",
            format_id="1080p",
        )
        assert task.task_id == "task_custom_1"
        assert task.platform == "CHZZK"
        assert task.title == "테스트 방송"
        assert task.vcodec == "av01"
        assert task.acodec == "opus"


class TestTaskStateTransitions:
    def test_happy_path_lifecycle(self):
        task = DownloadTask(url="https://youtube.com/watch?v=123")
        assert task.state == TaskState.QUEUED

        # 1. 분석 시작
        task.transition_to(TaskState.ANALYZING)
        assert task.state == TaskState.ANALYZING
        assert task.finished_at is None

        # 2. 분석 완료 (대기)
        task.transition_to(TaskState.READY)
        assert task.state == TaskState.READY
        assert task.finished_at is None

        # 3. 다운로드 시작
        task.transition_to(TaskState.DOWNLOADING)
        assert task.state == TaskState.DOWNLOADING
        assert task.finished_at is None

        # 4. 다운로드 완료
        task.transition_to(TaskState.FINISHED)
        assert task.state == TaskState.FINISHED
        assert task.finished_at is not None
        assert isinstance(task.finished_at, datetime.datetime)

    def test_pause_and_resume_lifecycle(self):
        task = DownloadTask(url="https://youtube.com/watch?v=123")
        task.transition_to(TaskState.ANALYZING)
        task.transition_to(TaskState.READY)
        task.transition_to(TaskState.DOWNLOADING)

        # 일시정지
        task.transition_to(TaskState.PAUSED)
        assert task.state == TaskState.PAUSED

        # 재개
        task.transition_to(TaskState.DOWNLOADING)
        assert task.state == TaskState.DOWNLOADING

        # 취소
        task.transition_to(TaskState.ABORTED)
        assert task.state == TaskState.ABORTED
        assert task.finished_at is not None

    def test_failure_and_retry(self):
        task = DownloadTask(url="https://youtube.com/watch?v=123")
        task.transition_to(TaskState.ANALYZING)
        task.transition_to(TaskState.FAILED)
        assert task.state == TaskState.FAILED
        assert task.finished_at is not None

        # 재시도 다운로드
        task.transition_to(TaskState.DOWNLOADING)
        assert task.state == TaskState.DOWNLOADING
        assert task.finished_at is None

    def test_idempotent_transition_is_noop(self):
        task = DownloadTask(url="https://youtube.com/watch?v=123")
        task.transition_to(TaskState.QUEUED)
        assert task.state == TaskState.QUEUED

    def test_invalid_transitions_raise_error(self):
        task = DownloadTask(url="https://youtube.com/watch?v=123")

        # QUEUED -> PAUSED 는 허용되지 않음
        with pytest.raises(InvalidStateTransitionError):
            task.transition_to(TaskState.PAUSED)

        # QUEUED -> FINISHED 는 허용되지 않음
        with pytest.raises(InvalidStateTransitionError):
            task.transition_to(TaskState.FINISHED)

        task.transition_to(TaskState.ANALYZING)
        # ANALYZING -> PAUSED 는 허용되지 않음
        with pytest.raises(InvalidStateTransitionError):
            task.transition_to(TaskState.PAUSED)


class TestTaskProgressAndHistory:
    def test_update_progress(self):
        task = DownloadTask(url="https://youtube.com/watch?v=123")
        task.update_progress(45.5, speed="12.4MiB/s", eta="00:32")
        assert task.progress_pct == 45.5
        assert task.speed == "12.4MiB/s"
        assert task.eta == "00:32"

        # 클램핑 검증
        task.update_progress(-5.0)
        assert task.progress_pct == 0.0

        task.update_progress(150.0)
        assert task.progress_pct == 100.0

    def test_to_history_record_plan18_schema(self):
        task = DownloadTask(
            url="https://youtube.com/watch?v=video999",
            task_id="task_h123",
            platform="YOUTUBE",
            title="샘플 비디오",
            author="채널명",
            resolution="1080p60",
            vcodec="av01",
            acodec="opus",
            file_path="C:/Downloads/video.mp4",
            file_size=104857600,
        )
        task.transition_to(TaskState.ANALYZING)
        task.transition_to(TaskState.READY)
        task.transition_to(TaskState.DOWNLOADING)
        task.transition_to(TaskState.FINISHED)

        record = task.to_history_record()
        assert record["task_id"] == "task_h123"
        assert record["url"] == "https://youtube.com/watch?v=video999"
        assert record["title"] == "샘플 비디오"
        assert record["author"] == "채널명"
        assert record["platform"] == "YOUTUBE"
        assert record["quality"] == "1080p60"
        assert record["codec"] == "av01 + opus"
        assert record["file_path"] == "C:/Downloads/video.mp4"
        assert record["file_size"] == 104857600
        assert record["status"] == "FINISHED"
        assert record["created_at"] is not None
        assert record["finished_at"] is not None
