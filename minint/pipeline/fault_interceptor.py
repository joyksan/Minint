"""Universal runtime dependency fault interception."""

from __future__ import annotations

import errno
import traceback
from collections.abc import Callable
from dataclasses import dataclass

from minint.infra.dep_fault_signal import DepSignal, analyze


@dataclass(frozen=True)
class RuntimeFault:
    """Structured runtime fault forwarded to the repair orchestrator."""

    exception: BaseException
    component: str
    reason: str
    evidence: str
    detail: str


class RuntimeFaultInterceptor:
    """Classify runtime exceptions and escalate only dependency faults."""

    def __init__(self, handle_runtime_fault: Callable[[RuntimeFault], object]):
        self._handle_runtime_fault = handle_runtime_fault

    def intercept(self, exception: BaseException) -> bool:
        signal = analyze(exception)
        if not signal.is_dep_fault:
            return False

        fault = RuntimeFault(
            exception=exception,
            component=signal.component,
            reason=signal.reason,
            evidence=signal.evidence,
            detail=self._detail(exception, signal),
        )
        result = self._handle_runtime_fault(fault)
        return result is not False

    @staticmethod
    def _detail(exception: BaseException, signal: DepSignal) -> str:
        lines = [
            f"component={signal.component or 'unknown'}",
            f"reason={signal.reason or 'unknown'}",
            f"evidence={signal.evidence or 'unknown'}",
        ]
        error_number = getattr(exception, "errno", None)
        winerror = getattr(exception, "winerror", None)
        if error_number is not None:
            lines.append(f"errno={error_number} ({errno.errorcode.get(error_number, 'UNKNOWN')})")
        if winerror is not None:
            lines.append(f"winerror={winerror}")
        lines.append("traceback:")
        lines.append("".join(traceback.format_exception(exception)))
        return "\n".join(lines)
