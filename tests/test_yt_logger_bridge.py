"""minint.infra.ytdlp.logger_bridge 캐리지 리턴/\r 청크 처리 회귀 테스트.

[검증]
- 한 콜백 안 \r 반복 → 마지막 스냅샷만 발행 (중간 조각 폐기)
- \r로 끝나는 미완결 청크 → 다음 청크와 이어붙이도록 버퍼 이월
- warning/error는 버퍼에 갇히지 않고 즉시 보존

[ADR-018 — 제거된 것]
- progress tick 0.5초 스로틀 (2Hz 상한)
- 진행/완료 문자열 분류

이유: yt-dlp은 진행을 **두 경로**로 낸다 —
    ① progress_hooks(dict) → progress_emitter (유일한 SSOT)
    ② logger(문자열)     → 여기
여기서 ②를 진행으로 분류하면 같은 틱이 두 번 도착하고, 완료 여부를
문자열 모양(frag 포함 여부, 100% 여부)에 의존하게 된다. pct=100이
다운로드 **실패**에도 붙는다는 사실이 그 위험을 실증한다.
진행·완료 판정은 전부 ①로 이관했다.
"""

from minint.infra.ytdlp.logger_bridge import YtLoggerBridge


def _bridge():
    b = YtLoggerBridge()
    b.snapshots = []
    b._emit_non_progress = lambda msg, level: b.snapshots.append(
        ("non-progress", level, msg)
    )
    return b


def test_multiple_carriage_snapshots_keep_latest():
    b = _bridge()
    b.debug("a\rb\r[download]  12%")
    assert b.snapshots[-1] == ("non-progress", "debug", "[download]  12%")


def test_carriage_ending_buffers_for_next_chunk():
    b = _bridge()
    # \r로 끝남 → 미완결 상태로 버퍼 이월, 무발행
    b.debug("first\r\nsecond\r")
    assert b.snapshots == []
    assert b._carriage_buffer == "second"
    # 다음 청크는 \r로 시작 → 이월 버퍼 폐기, 최신 스냅샷만 발행
    b.debug("\r[download]  25%")
    assert b.snapshots[-1] == ("non-progress", "debug", "[download]  25%")
    assert b._carriage_buffer == ""


def test_warning_immediate_not_buffered():
    b = _bridge()
    b.warning("some warning text")
    assert b.snapshots == [("non-progress", "warning", "some warning text")]


def test_emit_progress_is_dead_code():
    """진행 재발행은 죽었다 — progress_hooks 경로만 한다 (경합 방지).

    [ADR-018] 같은 틱이 두 경로로 흐르면 어느 쪽이 완료인지 알 수 없고
    판정도 두 개가 된다(ADR-013 §12-48). 로거는 원문만 F12에 남긴다.
    """
    import pytest

    b = YtLoggerBridge()
    with pytest.raises(NotImplementedError):
        b._emit_progress("[download] 42%")


def test_logger_never_classifies_progress():
    """로거는 진행/완료를 판정하지 않는다.

    [완료 오인의 실증] pct=100은 완료가 **아니다**:
        executor.py:510  다운로드 **실패** → pct=100
        executor.py:520  extracting...     → pct=100
    문자열의 100%만 보고 완료라 단정하면 **실패를 성공으로 기록한다.**
    판정은 yt-dlp의 d["status"]로만 한다.
    """
    b = YtLoggerBridge()
    for line in (
        "[download]  42.0% of 1.91GiB at 10MiB/s",
        "[download] 100% of    1.91GiB in 00:01:43 at 18.82MiB/s",
        "[download] 100.0% of ~ 1.91GiB ETA 00:01 (frag 1157/1158)",
    ):
        assert b._is_progress(line) is False, f"로거가 진행을 판정했다: {line!r}"


def test_every_logger_line_reaches_f12_as_raw_text():
    """로거 문자열은 전부 원문으로 F12에 남는다 — 가공하지 않는다."""
    b = _bridge()
    for line, level in (
        ("[download] Destination: video.mp4", "info"),
        ("[Merger] Merging formats into video.f401.mp4", "info"),
        ("ERROR: unable to write metadata", "error"),
    ):
        b.snapshots.clear()
        getattr(b, level)(line)
        assert b.snapshots, f"F12에 안 남았다: {line!r}"
        assert b.snapshots[-1][2] == line


def test_duration_negative_warning_stays_off_tui(monkeypatch):
    """라이브 정상 경고는 TUI에 올리지 않는다 — F12/파일은 보존.

    duration 미상은 라이브의 정상 상태이며 yt-dlp이 필드를 걷고
    계속 받는다. TUI 경고줄은 "고장"으로 오독된다 (YouTube 라이브 실측).
    """
    import minint.foundation.diagnostics.raw_log_handler as raw_mod

    seen = []
    monkeypatch.setattr(
        raw_mod, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    b = YtLoggerBridge()
    b.warning('"duration" field is negative, there is an error in extractor')
    assert seen, "F12에도 안 남았다 — 원문 증발"
    assert seen[-1][1].get("to_tui") is False, seen
    # 일반 경고도 F12로 — TUI 주인은 카드/슬롯이다 (P1 귀속).
    seen.clear()
    b.warning("some other warning")
    assert seen and seen[-1][1].get("to_tui") is False, seen
    # 봇체크만 분류 요약 1줄로 TUI에 낸다.
    seen.clear()
    b.warning("WARNING: [youtube] Sign in to confirm you're not a bot")
    assert seen and seen[-1][1].get("to_tui") is True, seen
    assert seen[-1][0].msg == "bot check (retry with PO token (F12))", seen


def test_extraction_warnings_stay_off_tui(monkeypatch):
    """추출 단계 저수준 경고 2종은 TUI에 올리지 않는다 (2026-10-10 실측).

    둘 다 yt-dlp이 warning 레벨로 내보내 TUI로 샜다. 최종 실패면 분류기에
    걸려 결론 1줄로 표면화되므로 (SSL→NETWORK, Only-images→NO_FORMATS)
    중간 경고는 F12/파일 격리로 충분하다.
    """
    import minint.foundation.diagnostics.raw_log_handler as raw_mod

    seen = []
    monkeypatch.setattr(
        raw_mod, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    b = YtLoggerBridge()
    for msg in (
        "[youtube] Unable to download API page: [SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred",
        "Only images are available for download. Use --list-formats to see them",
    ):
        seen.clear()
        b.warning(msg)
        assert seen, f"F12에도 안 남았다 — 원문 증발: {msg!r}"
        assert seen[-1][1].get("to_tui") is False, seen


def test_no_title_warning_stays_off_tui(monkeypatch):
    """제목 폴백 경고는 TUI에 올리지 않는다 — 카드가 영상 ID로 대신한다."""
    import minint.foundation.diagnostics.raw_log_handler as raw_mod

    seen = []
    monkeypatch.setattr(
        raw_mod, "raw", lambda tag, ev, **k: seen.append((ev, k)))
    b = YtLoggerBridge()
    b.warning("[youtube] No title found in player responses; falling back to title from initial data. Other messages")
    assert seen, "F12에도 안 남았다 — 원문 증발"
    assert seen[-1][1].get("to_tui") is False, seen

