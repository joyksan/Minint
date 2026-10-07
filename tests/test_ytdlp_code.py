"""R7: YtdlpCode enum — 리터럴 분산 0건."""


def test_code_is_enum():
    from minint.infra.ytdlp.runner_service import YtdlpCode, YtdlpError

    assert isinstance(YtdlpCode.NOT_INSTALLED, str)
    assert YtdlpCode.NOT_INSTALLED == "NOT_INSTALLED"
    e = YtdlpError("x", code=YtdlpCode.TIMEOUT)
    assert e.code is YtdlpCode.TIMEOUT


def test_classify_returns_enum():
    from minint.infra.ytdlp.runner_service import YtdlpCode, classify_cli_stderr

    assert classify_cli_stderr("timed out") is YtdlpCode.TIMEOUT
    assert classify_cli_stderr("weird") is YtdlpCode.EXTRACTOR_FAIL


def test_dep_fault_gate_uses_enum():
    from minint.infra.ytdlp.runner_service import YtdlpCode, YtdlpError

    assert YtdlpError("x", code=YtdlpCode.NOT_INSTALLED).is_dep_fault is True
    assert YtdlpError("x", code=YtdlpCode.TIMEOUT).is_dep_fault is False


def test_wrap_exception_ignores_message_strings():
    """R8: 내부 경로는 문자열을 읽지 않는다 — 타입만 본다.

    `classify()`는 CLI stderr ingest 전용. `_wrap_exception`이 메시지의
    "age-restricted"를 읽었다면 AGE_RESTRICTED가 나왔을 것이다.
    """
    from minint.infra.ytdlp import runner_service as rs

    err = rs._wrap_exception(
        RuntimeError("sign in to confirm this video is age-restricted"))
    assert err.code is rs.YtdlpCode.UNKNOWN

    FakeDownloadError = type("DownloadError", (Exception,), {})
    err2 = rs._wrap_exception(
        FakeDownloadError("private video unavailable"))
    assert err2.code is rs.YtdlpCode.EXTRACTOR_FAIL
