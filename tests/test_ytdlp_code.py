"""R7: YtdlpCode enum — 리터럴 분산 0건."""


def test_code_is_enum():
    from minint.infra.ytdlp.runner_service import YtdlpCode, YtdlpError

    assert isinstance(YtdlpCode.NOT_INSTALLED, str)
    assert YtdlpCode.NOT_INSTALLED == "NOT_INSTALLED"
    e = YtdlpError("x", code=YtdlpCode.TIMEOUT)
    assert e.code is YtdlpCode.TIMEOUT


def test_classify_returns_enum():
    from minint.infra.ytdlp.runner_service import YtdlpCode, classify

    assert classify("timed out") is YtdlpCode.TIMEOUT
    assert classify("weird") is YtdlpCode.EXTRACTOR_FAIL


def test_dep_fault_gate_uses_enum():
    from minint.infra.ytdlp.runner_service import YtdlpCode, YtdlpError

    assert YtdlpError("x", code=YtdlpCode.NOT_INSTALLED).is_dep_fault is True
    assert YtdlpError("x", code=YtdlpCode.TIMEOUT).is_dep_fault is False
