"""B7: 소규모 2 — definitive, missing_runtime, hook skip, 분리, enum."""


def test_definitive_is_a_flag():
    """확정은 발행 플래그 — evidence 문자열을 읽지 않는다 (D-F2)."""
    from minint.infra.dep_fault_signal import DepSignal, _is_definitive

    assert _is_definitive(DepSignal(True, "ffmpeg", "x", "oserror:...", True)) is True
    # 접두사 없는 확정도 플래그로 선다
    assert _is_definitive(DepSignal(True, "ytdlp", "x", "custom-evidence", True)) is True
    assert _is_definitive(DepSignal(True, "ytdlp", "x", "custom-evidence")) is False


def test_missing_runtime_struct():
    """ytdlp/ffmpeg 구분이 구조 필드로 (D-F3)."""
    from minint.infra.ytdlp import inprocess as ip

    assert ip.ffmpeg_availability.__doc__ is not None
    # load 실패 시 missing_runtime=ytdlp (모듈 None 강제)
    orig = ip.load
    ip.load = lambda: None
    try:
        av = ip.ffmpeg_availability()
    finally:
        ip.load = orig
    assert av.get("missing_runtime") == "ytdlp"


def test_hook_skip_without_logger_string(tmp_path):
    """finished + 0바이트가 hook dict에서 스킵을 감지한다 (D-F5)."""
    from types import SimpleNamespace

    from minint.pipeline import progress_emitter_service as pe

    ctx = SimpleNamespace(_downloaded_any=False, current_file="")
    f = tmp_path / "done.mp4"
    f.write_bytes(b"x")
    d = {"status": "finished", "filename": str(f), "downloaded_bytes": 0}
    orig = pe.log_success_info
    pe.log_success_info = lambda c, p, **k: None
    try:
        pe.hook(ctx, d)
    finally:
        pe.log_success_info = orig
    assert getattr(ctx, "_hook_skip_file", "") == str(f)


def test_ffmpeg_version_split():
    """경로/원문이 함수로 분리됐다 (D-F6)."""
    from minint.infra import updater as up

    assert up._ffmpeg_version_from_text("ffmpeg version 7.1 Copyright") == "7.1"
    assert up._ffmpeg_version_of("") is None
    assert up._ffmpeg_version_of(None) is None


def test_result_code_is_enum():
    """Result 코드는 enum — 리터럴 분산 생성 금지 (D-F8)."""
    from minint.infra.pot_server_service import Result, ResultCode

    assert isinstance(ResultCode.OK, str)
    r = Result(success=False, code=ResultCode.TSC_FAILED, error="x")
    assert r.healable is False
    r2 = Result(success=False, code=ResultCode.NODE_MISSING, error="y")
    assert r2.healable is True
    # str 동등 — 기존 문자열 비교 계약 유지
    assert ResultCode.NODE_MISSING == "NODE_MISSING"
