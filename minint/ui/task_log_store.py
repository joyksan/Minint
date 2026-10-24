"""task_log_store — 카드별 상세 로그 저장소 (v4.0.0 Phase 6).

[수명] 메모리 전용. 카드가 사라지면 로그도 사라진다.
[왜 영속하지 않는가] 카드는 세션 메모리다 — 재시작하면 로그를 열 버튼 자체가
없다. 사후 증거는 `logs/minint_*.log`(30일)가 이미 전담한다. 영속은 열 수 없는
데이터를 쌓는 일이 된다.

[키] `task_id`(태스크) 또는 `batch:<id>`(배치). `raw_log_handler.task_id_from_slot`이
슬롯 접두사에서 파생한 값과 같은 어휘를 쓴다.
"""
from __future__ import annotations

from collections import deque

DEFAULT_CAP = 2000


class TaskLogStore:
    """카드 1장당 1개 deque — 오래된 줄부터 버린다."""

    def __init__(self, cap: int = DEFAULT_CAP) -> None:
        self._cap = max(1, int(cap))
        self._lines: dict[str, deque[str]] = {}

    def record(self, key: str, line: str) -> None:
        if not key or not line:
            return
        dq = self._lines.get(key)
        if dq is None:
            dq = self._lines[key] = deque(maxlen=self._cap)
        dq.append(line)

    def lines(self, key: str) -> list[str]:
        return list(self._lines.get(key, ()))

    def forget(self, key: str) -> None:
        self._lines.pop(key, None)

    def adopt(self, old_key: str, new_key: str) -> None:
        """카드 교체 시 로그 인계 — 목록 태스크 → 배치 카드.

        인계하지 않으면 방금 모은 분석 원문이 카드와 함께 사라진다.
        """
        if not old_key or not new_key or old_key == new_key:
            return
        old = self._lines.pop(old_key, None)
        if not old:
            return
        dst = self._lines.get(new_key)
        if dst is None:
            dst = self._lines[new_key] = deque(maxlen=self._cap)
        dst.extend(old)

    def keys(self) -> list[str]:
        return list(self._lines)
