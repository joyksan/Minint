"""chzzktube.core.diagnostics - 로깅 및 진단 시스템 서브패키지 (Facade)."""
from chzzktube.core.diagnostics import (
    error_log_handler,
    log_emitter_service,
    log_event,
    log_history,
    progress_bar,
    raw_log_handler,
)
from chzzktube.core.diagnostics.error_log_handler import (
    AnalysisError,
    ErrorCode,
    classify,
)
from chzzktube.core.diagnostics.progress_bar import (
    ProgressBar,
    ProgressManager,
)
from chzzktube.core.diagnostics.log_emitter_service import (
    emit_component,
    emit_error_standard,
    emit_error_warn,
    emit_event,
    emit_progress,
    format_log_line,
    is_tui_line,
    visibility_of,
)
from chzzktube.core.diagnostics.log_event import STAGES, STATUSES, LogEvent
from chzzktube.core.diagnostics.log_history import log
from chzzktube.core.diagnostics.raw_log_handler import log_f12_cli, log_f12_net, raw

__all__ = [
    # Submodules
    "error_log_handler",
    "log_emitter_service",
    "log_event",
    "log_history",
    "progress_bar",
    "raw_log_handler",
    # Progress bar and manager
    "ProgressBar",
    "ProgressManager",
    # Error classification
    "AnalysisError",
    "ErrorCode",
    "classify",
    # Log emitter helpers
    "emit_component",
    "emit_error_standard",
    "emit_error_warn",
    "emit_event",
    "emit_progress",
    "format_log_line",
    "is_tui_line",
    "visibility_of",
    # Log event data structures
    "LogEvent",
    "STAGES",
    "STATUSES",
    # In-memory log history
    "log",
    # Raw log persistence
    "log_f12_cli",
    "log_f12_net",
    "raw",
]
