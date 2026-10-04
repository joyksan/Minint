import errno

from minint.infra.provisioning.orchestrator import (
    DependencyOrchestrator,
    LifecycleState,
)
from minint.pipeline.fault_interceptor import RuntimeFaultInterceptor


def test_business_exception_is_not_escalated():
    received = []
    interceptor = RuntimeFaultInterceptor(received.append)

    assert interceptor.intercept(ValueError("Video unavailable")) is False
    assert received == []


def test_exec_fault_escalates_with_errno_and_traceback():
    received = []
    interceptor = RuntimeFaultInterceptor(received.append)
    exception = OSError(errno.ENOEXEC, "Exec format error")

    assert interceptor.intercept(exception) is True
    fault = received[0]
    assert fault.component == ""
    assert "errno=8 (ENOEXEC)" in fault.detail
    assert "Exec format error" in fault.detail
    assert "traceback:" in fault.detail


def test_wrapped_import_fault_preserves_component():
    received = []
    interceptor = RuntimeFaultInterceptor(received.append)
    exception = ImportError("No module named yt_dlp", name="yt_dlp")

    assert interceptor.intercept(exception) is True
    assert received[0].component == "ytdlp"


def test_fault_escalates_to_orchestrator():
    orchestrator = DependencyOrchestrator()
    interceptor = RuntimeFaultInterceptor(orchestrator.handle_runtime_fault)

    assert interceptor.intercept(ImportError("missing", name="yt_dlp")) is True
    assert orchestrator.state is LifecycleState.REPAIRING
