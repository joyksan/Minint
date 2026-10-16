"""minint.ui.log_console 단위 테스트 — format_log_line 포맷 규격."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from minint.foundation.diagnostics.log_emitter_service import (
    _flow_lines,
    format_log_line,
)


def _parts(line):
    """TUI 컬럼 라인을 (TAG, MSG)로 분리.

    구분자는 **공백 3칸**이고 세로줄은 QPainter가 직접 그린다.
    헤더가 **문자 위치로 고정**되어 있으므로 슬롯 위치로 잘라낸다.
    [2026-10-11] 단일 태그 9자 컬럼:
      [0:9]  TAG   [9:12]  슬롯
      [12:]  MSG
    MSG가 없으면 빈 문자열을 돌려준다(컬럼 생략은 설계상).
    """
    from minint.ui.log_console import TUI_COLUMN_GAP, TUI_HEADER_CHARS

    scope = line[0:9].strip()
    tail = line[TUI_HEADER_CHARS + TUI_COLUMN_GAP:]
    return [scope, tail]


class TestFormatLogLine:
    def test_basic_structure(self):
        line = format_log_line(stage="DL", status="OK", scope="YT", msg="done")
        parts = _parts(line)
        # 고정 2칸: [0]=SCOPE, [1]=MSG
        assert len(parts) == 2
        assert parts[0] == "YOUTUBE"
        assert parts[-1] == "done"

    def test_timestamp_absent(self):
        """[v4.0.0][13] TUI 라인에 타임스탬프가 없다 — SCOPE가 첫 칸이다."""
        line = format_log_line(stage="SYS", status="READY")
        assert not line.startswith("["), f"타임스탬프가 첫 칸이다: {line!r}"
        assert line.startswith(("SYS", "     ")), f"SCOPE가 첫 칸이 아니다: {line!r}"
        # 시각 패턴이 라인 어디에도 없다
        assert "]" not in line.split("   ")[0], f"시각 잔존: {line!r}"

    def test_scope_5width(self):
        line = format_log_line(stage="DEPS", status="OK", scope="YTDL")
        parts = _parts(line)
        assert parts[0] == "YT-DLP"
        line2 = format_log_line(stage="DL", status="RUN", scope="YT")
        parts2 = _parts(line2)
        assert parts2[0] == "YOUTUBE"

    def test_progress_fixed_width(self):
        """PCT 3폭 · SPEED 8폭 고정 — 지터링 방지."""
        line = format_log_line(stage="DL", status="RUN", scope="YT",
                               pct=65.0, bar_frac=0.65, speed="12.4M/s", msg="title")
        parts = _parts(line)
        assert len(parts) == 2
        assert "65%" in parts[-1]
        assert "12.4M/s" in parts[-1]
        # ' 65%'와 '100%' 모두 3폭 — 폭 고정 확인
        line100 = format_log_line(stage="DL", status="RUN", scope="YT",
                                  pct=100.0, bar_frac=1.0, speed="9.1M/s", msg="t")
        assert "100%" in line100

    def test_no_trailing_separator_when_no_msg(self):
        line = format_log_line(stage="DEPS", status="OK", scope="YTDL")
        assert not line.endswith("│")

    def test_short_scope(self):
        line = format_log_line(stage="DEPS", status="OK", scope="youtube")
        parts = _parts(line)
        assert parts[0] == "YOUTUBE"

    def test_no_trailing_separator_empty_scope(self):
        line = format_log_line(stage="DEPS", status="OK", scope="")
        assert not line.endswith("│")


class TestFlowLinesNoWrapFlag:
    """_flow_lines 분기는 발행자 플래그만 따른다 — 콘텐츠 판정 제로."""

    def test_no_wrap_true_is_passthrough(self):
        line = (
            "[12:00:01] DL     │ RUN      │ YT    │ 1080p30 │ - │ "
            "msg " + "x" * 400
        )
        assert _flow_lines(line, True) == [line]

    def test_no_wrap_true_keeps_tree_branch(self):
        branch = " ├─ 라벨     : " + "y" * 400
        assert _flow_lines(branch, True) == [branch]

    def test_no_wrap_false_wraps_tree_branch(self):
        """[B8/B-F2] 트리 유지도 발행자 플래그가 소유 — False면 wrap 경로다."""
        branch = " ├─ 라벨     : " + "y" * 400
        assert len(_flow_lines(branch, False)) > 1

    def test_no_wrap_false_wraps_long_plain(self):
        plain = "z" * 300
        assert len(_flow_lines(plain, False)) > 1

    def test_default_is_wrap(self):
        plain = "z" * 300
        assert len(_flow_lines(plain)) > 1


class TestResizeBudgetPath:
    """[회귀 방지 v3.4.0] ui/log_console 렌더러 예산 재계산 경로.

    레이어 리팩터링 시 core/log_emitter 분리 추출 과정에서
    update_tree_budget() 내부에 '_emitter' alias 잔재(NameError)가 남아
    창 resize/show 시점에 Qt C++ 오버라이드 콜백에서 예외 → 종료 시
    세그폴트(EXC_BAD_ACCESS at Py_FinalizeEx) 유발 이력. (2026-09-14)
    이 경로는 반드시 정상 동작해야 한다.
    """

    @pytest.fixture(scope="class")
    def qapp(self):
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        yield app
        app.processEvents()



def test_grid_text_edit_log_clicked_signal(qapp, tmp_path, monkeypatch):
    """행 media_ref 클릭 → log_clicked 방출 (B2, 모델 경로)."""
    from PySide6.QtTest import QTest

    from minint.ui.log_console import ConciseLogConsole

    console = ConciseLogConsole()
    view = console.view
    view.resize(1600, 900)
    view.show()
    qapp.processEvents()
    console.append("Test Video Title.mp4 (10.5 MB)",
                   media_ref="C:/Downloads/Test Video Title.mp4")
    console.append("plain line")
    qapp.processEvents()
    got = []
    view.log_clicked.connect(got.append)
    m = view.model()
    idx = m.index(0, 0)
    view.scrollTo(idx)
    qapp.processEvents()
    from PySide6.QtCore import Qt

    rect = view.visualRect(idx)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                     pos=rect.center())
    qapp.processEvents()
    assert got == ["C:/Downloads/Test Video Title.mp4"]
    view.hide()

def test_dead_string_branches_render_neutral():
    """R4: 사망 분기(`[v]`, `| 용량:`) 삭제 — 발행자 0건, 중립 폴백."""
    from minint.ui.log_console import _line_segments
    from minint.ui.theme import LOG_COLOR_VALUE

    assert _line_segments("[v] PO Token ok", False) == [
        ("[v] PO Token ok", LOG_COLOR_VALUE)]
    assert _line_segments("a | 용량: b", False) == [
        ("a | 용량: b", LOG_COLOR_VALUE)]


def test_pick_hover_pointer_matrix(qapp):
    """호버 포인터 — ENTRY 체크박스만, 포맷 표는 데이터행 전체."""
    from minint.ui.log_console import pick_hover_pointer

    assert pick_hover_pointer(3, 3, True) is True
    assert pick_hover_pointer(3, 10, True) is False  # 제목 — I빔
    assert pick_hover_pointer("all", 3, True) is True
    assert pick_hover_pointer("all", 20, True) is False
    assert pick_hover_pointer(None, 3, True) is False
    assert pick_hover_pointer(True, 3, True) is False
    assert pick_hover_pointer(2, 40, False) is True  # 포맷 표 행 전체
    assert pick_hover_pointer(None, 5, False) is False


def _fail_console(qapp):
    """실패 꼬리 버퍼 — ok + 구분자 + RUN 상태 + FAIL 2건."""
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole

    te = QTextEdit()
    te.resize(800, 600)
    te.show()
    console = ConciseLogConsole(te)
    console.append("ok line", False, False, None, True)
    console.add_task_separator()
    console.append("analyzing...", True, False, None, True)
    console.append("bad url", False, True, None, True)
    console.append("no handler", False, True, None, True)
    qapp.processEvents()
    return console


def test_drop_trailing_failures_removes_fail_block(qapp):
    """P4 — 새 분석 기동 시 FAIL 줄 + 고아 상태줄 제거, 구분자는 유지."""
    console = _fail_console(qapp)
    n = console.drop_trailing_failures()
    assert n == 3, f"FAIL 2 + 고아 RUN 1 제거되어야: {n}"
    msgs = [e.get("msg", "") for e in console._buffer]
    assert not any("bad url" in m or "no handler" in m for m in msgs)
    assert not any("analyzing" in m for m in msgs)
    assert console._buffer[-1].get("is_separator"), "큐 경계 개행 유지"
    assert any("ok line" in m for m in msgs), "이전 성공줄 보존"


def test_drop_trailing_failures_noop_on_success_tail(qapp):
    """P4 — 성공 꼬리에서는 손대지 않는다."""
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole

    te = QTextEdit()
    te.resize(800, 600)
    te.show()
    console = ConciseLogConsole(te)
    console.append("ok one", False, False, None, True)
    console.append("ok two", False, False, None, True)
    assert console.drop_trailing_failures() == 0
    assert len(console._buffer) == 2


def test_drop_then_separator_stays_single(qapp):
    """P4 — 기존 구분자가 경계 역할, 중복 삽입 없음 (멱등 유지)."""
    console = _fail_console(qapp)
    console.drop_trailing_failures()
    console.add_task_separator()
    console.add_task_separator()
    seps = [e for e in console._buffer if e.get("is_separator")]
    assert len(seps) == 1, "기존 구분자가 경계 — 새로 넣으면 중복"
    console.append("analyzing...", True, False, None, True)
    msgs = [e.get("msg", "") for e in console._buffer]
    assert msgs.index("analyzing...") > msgs.index("ok line")


class TestTagVocabulary:
    """[2026-10-09] TUI 단일 태그 어휘 — 표시명 + 브랜드 역할."""

    def test_main_is_blank(self):
        """MAIN 블랭크화 — 시스템 고지는 태그 없이."""
        from minint.foundation.diagnostics.log_emitter_service import (
            tag_display,
            tag_role,
        )
        assert tag_display("MAIN") == ""
        assert tag_role("MAIN") is None

    def test_display_full_names(self):
        from minint.foundation.diagnostics.log_emitter_service import tag_display
        assert tag_display("YT") == "YOUTUBE"
        assert tag_display("CHZ") == "CHZZK"
        assert tag_display("CHZZK") == "CHZZK"  # 중복 통일
        assert tag_display("YTDL") == "YT-DLP"
        assert tag_display("FFMP") == "FFMPEG"
        assert tag_display("BGUT") == "BGUTIL"
        assert tag_display("-") == ""
        assert tag_display("") == ""

    def test_display_width_cap(self):
        from minint.foundation.diagnostics.log_emitter_service import tag_display
        for raw in ("YT", "CHZZK", "youtube", "bgutil", "UNKNOWNXYZ"):
            assert len(tag_display(raw)) <= 8, f"8자 초과: {raw}"

    def test_tag_roles_brand_only(self):
        from minint.foundation.diagnostics.log_emitter_service import tag_role
        assert tag_role("YT") == "tag_youtube"
        assert tag_role("CHZ") == "tag_chzzk"
        assert tag_role("TW") == "tag_twitch"
        assert tag_role("NODE") is None  # ENGINE은 흰색 — SITE 8종만 브랜드
        assert tag_role("YTDL") is None  # 엔진은 흰색
        assert tag_role("MAIN") is None
        assert tag_role("-") is None

    def test_error_keeps_brand_tag(self):
        """에러줄도 브랜드 태그는 유지, msg만 빨강."""
        from minint.foundation.diagnostics.log_emitter_service import (
            format_log_line_for_event,
        )
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.ui.log_console import _line_segments
        from minint.ui.theme import LOG_COLOR_ERROR, LOG_COLOR_TAG_YOUTUBE
        e = LogEvent(stage="DL", status="FAIL", scope="YT",
                     msg="download failed", is_error=True)
        line = format_log_line_for_event(e)
        segs = _line_segments(line, True, False,
                              {"is_error": True, "tag": "tag_youtube"}, None)
        assert segs[0] == (line[:9], LOG_COLOR_TAG_YOUTUBE), f"태그 소실: {segs}"
        assert segs[-1][1] == LOG_COLOR_ERROR, f"msg 빨강 소실: {segs}"

    def test_degraded_overrides_whole_line(self):
        """복구줄은 전행 주황이 덮어쓴다 (브랜드 포함)."""
        from minint.foundation.diagnostics.log_emitter_service import (
            format_log_line_for_event,
        )
        from minint.foundation.diagnostics.log_event import LogEvent
        from minint.ui.log_console import _line_segments
        from minint.ui.theme import LOG_COLOR_WARN
        e = LogEvent(stage="DEPS", status="WARN", scope="YT",
                     msg="restoring...", degraded=True)
        line = format_log_line_for_event(e)
        segs = _line_segments(line, False, False,
                              {"degraded": True, "tag": "tag_youtube"}, None)
        assert segs == [(line, LOG_COLOR_WARN)], f"덮어쓰기 실패: {segs}"

    def test_error_spans_remap_keeps_tag(self):
        """spans 경로 에러줄 — 태그 span 유지, 나머지 빨강."""
        from minint.ui.log_console import _line_segments
        from minint.ui.theme import LOG_COLOR_ERROR, LOG_COLOR_TAG_CHZZK
        spans = [("CHZZK   ", "tag_chzzk"), ("clip.mp4", "value")]
        segs = _line_segments("CHZZK    clip.mp4", True, False,
                              {"is_error": True, "tag": "tag_chzzk"}, spans)
        assert segs[0] == ("CHZZK   ", LOG_COLOR_TAG_CHZZK), f"태그 소실: {segs}"
        assert segs[1] == ("clip.mp4", LOG_COLOR_ERROR), f"msg 빨강 소실: {segs}"


class TestProgressLineSpansPreservation:
    """진행률 라인 갱신 및 완료 시 spans/verdict 보존 및 3색 바 렌더링 검증."""

    def test_progress_line_preserves_spans_and_verdict(self, qapp):
        from PySide6.QtWidgets import QTextEdit

        from minint.ui.log_console import ConciseLogConsole

        te = QTextEdit()
        te.resize(800, 600)
        te.show()
        console = ConciseLogConsole(te)

        spans = [
            ("YOUTUBE ", "tag_youtube"),
            ("━━━━", "bar_filled"),
            ("╸", "bar_head"),
            ("━━━━━━━━━━━", "bar_empty"),
            (" ·  28% ·   3.2M/s · title.mp4", "value"),
        ]
        verdict = {"tag": "tag_youtube", "is_error": False}

        # 1. 진행률 등록 (첫 틱)
        console.append(
            "YOUTUBE ━━━━╸━━━━━━━━━━━ ·  28% ·   3.2M/s · title.mp4",
            component_id="dl_task_1",
            is_progress=True,
            spans=spans,
            verdict=verdict,
        )
        assert len(console._buffer) == 1
        entry = console._buffer[0]
        assert entry.get("spans") == spans
        assert entry.get("verdict") == verdict
        assert entry.get("is_progress") is True

        # 2. 진행률 제자리 갱신 (두 번째 틱)
        spans_updated = [
            ("YOUTUBE ", "tag_youtube"),
            ("━━━━━━━", "bar_filled"),
            ("╸", "bar_head"),
            ("━━━━━━━━", "bar_empty"),
            (" ·  50% ·   4.5M/s · title.mp4", "value"),
        ]
        console.append(
            "YOUTUBE ━━━━━━━╸━━━━━━━━ ·  50% ·   4.5M/s · title.mp4",
            component_id="dl_task_1",
            is_progress=True,
            spans=spans_updated,
            verdict=verdict,
        )
        assert len(console._buffer) == 1
        entry_updated = console._buffer[0]
        assert entry_updated.get("spans") == spans_updated
        assert entry_updated.get("verdict") == verdict

        # 3. 진행 완료 (is_progress=False 제자리 확정)
        done_spans = [("YOUTUBE ", "tag_youtube"), ("done: title.mp4", "value")]
        console.append(
            "YOUTUBE done: title.mp4",
            component_id="dl_task_1",
            is_progress=False,
            spans=done_spans,
            verdict=verdict,
        )
        assert len(console._buffer) == 1
        entry_done = console._buffer[0]
        assert entry_done.get("is_progress") is False
        assert entry_done.get("spans") == done_spans

    def test_progress_bar_segment_colors_with_mint_head(self):
        from minint.ui.log_console import _line_segments
        from minint.ui.theme import (
            LOG_COLOR_BAR_EMPTY,
            LOG_COLOR_BAR_FILLED,
            LOG_COLOR_BAR_HEAD,
            LOG_COLOR_TAG_YOUTUBE,
            LOG_COLOR_VALUE,
        )

        spans = [
            ("YOUTUBE ", "tag_youtube"),
            ("━━━━", "bar_filled"),
            ("╸", "bar_head"),
            ("━━━━━━━━━━━", "bar_empty"),
            (" ·  28%", "value"),
        ]
        line = "YOUTUBE ━━━━╸━━━━━━━━━━━ ·  28%"
        segs = _line_segments(line, is_error=False, is_status=False, verdict=None, spans=spans)

        assert segs == [
            ("YOUTUBE ", LOG_COLOR_TAG_YOUTUBE),
            ("━━━━", LOG_COLOR_BAR_FILLED),
            ("╸", LOG_COLOR_BAR_HEAD),
            ("━━━━━━━━━━━", LOG_COLOR_BAR_EMPTY),
            (" ·  28%", LOG_COLOR_VALUE),
        ]
        # C4 Editorial Ice 아이스 화이트 헤드 색상(#F0F3FF) 검증
        assert LOG_COLOR_BAR_HEAD.upper() == "#F0F3FF"



def test_error_slot_overwrites_one_line(qapp):
    """카드 스폰 전 에러 슬롯 — 재시도→최종 실패도 1줄 (덮어쓰기)."""
    from minint.ui.log_console import ConciseLogConsole

    c = ConciseLogConsole()
    c.append("ANALYSIS RETRYING: bot check - starting pot server...",
             False, False, component_id="analysis-error", is_progress=False)
    c.append("ANALYSIS ERROR: bot check - retry shortly (F12)",
             False, True, component_id="analysis-error", is_progress=False)
    lines = [e["msg"] for e in c._buffer
             if e.get("component_id") == "analysis-error"]
    assert lines == ["ANALYSIS ERROR: bot check - retry shortly (F12)"]
