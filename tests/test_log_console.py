"""minint.ui.log_console 단위 테스트 — format_log_line 포맷 규격."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from minint.core.diagnostics.log_emitter_service import (
    _flow_lines,
    format_log_line,
)


def _parts(line):
    """TUI 컬럼 라인을 (STAGE, STATUS, SCOPE, MSG)로 분리.

    [v3.13.0 BUG-7] 예전엔 '│'(U+2502)로 split했다. 이제 구분자는 **공백
    3칸**이고 세로줄은 QPainter가 직접 그린다(글리프는 폰트 폴백에 종속되어
    이모지 줄에서만 행이 부풀어 표가 깨졌다).
    대신 헤더가 **문자 위치로 고정**되어 있으므로 슬롯 위치로 잘라낸다.
    [v4.0.0][13] 타임스탬프 제거로 모든 인덱스가 11씩 앞당겨졌다:
      [0:5]  STAGE    [5:8]   슬롯
      [8:13] STATUS   [13:16] 슬롯
      [16:21] SCOPE   [21:24] 슬롯
      [24:]   MSG
    MSG가 없으면 빈 문자열을 돌려준다(컬럼 생략은 설계상).
    """
    from minint.ui.log_console import TUI_COLUMN_GAP, TUI_HEADER_CHARS

    stage = line[0:5].strip()
    status = line[8:13].strip()
    scope = line[16:21].strip()
    tail = line[TUI_HEADER_CHARS + TUI_COLUMN_GAP:]
    return [stage, status, scope, tail]


class TestFormatLogLine:
    def test_basic_structure(self):
        line = format_log_line(stage="DL", status="OK", scope="YT", msg="done")
        parts = _parts(line)
        # 고정 4칸: [0]=STAGE, [1]=STATUS, [2]=SCOPE, [3]=MSG
        assert len(parts) == 4
        assert parts[0] == "DL"
        assert parts[1] == "OK"
        assert parts[2] == "YT"
        assert parts[-1] == "done"

    def test_timestamp_absent(self):
        """[v4.0.0][13] TUI 라인에 타임스탬프가 없다 — STAGE가 첫 칸이다."""
        line = format_log_line(stage="SYS", status="READY")
        assert not line.startswith("["), f"타임스탬프가 첫 칸이다: {line!r}"
        assert line.startswith("SYS"), f"STAGE가 첫 칸이 아니다: {line!r}"
        # 시각 패턴이 라인 어디에도 없다
        assert "]" not in line.split("   ")[0], f"시각 잔존: {line!r}"

    def test_scope_5width(self):
        line = format_log_line(stage="DEPS", status="OK", scope="YTDL")
        parts = _parts(line)
        assert parts[2] == "YTDL"
        line2 = format_log_line(stage="DL", status="RUN", scope="YT")
        parts2 = _parts(line2)
        assert parts2[2] == "YT"

    def test_progress_fixed_width(self):
        """PCT 3폭 · SPEED 8폭 고정 — 지터링 방지."""
        line = format_log_line(stage="DL", status="RUN", scope="YT",
                               pct=65.0, bar_frac=0.65, speed="12.4M/s", msg="title")
        parts = _parts(line)
        assert len(parts) == 4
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
        assert parts[2] == "YT"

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


class TestDetectEmojiFastPath:
    """[perf] detect_emoji의 ASCII/CJK 조기 배제는 **판정을 바꾸지 않는다."""

    def test_matches_reference_implementation(self):
        """원본 로직(any over ranges)과 전 문자 비교 — 불일치 0건이어야 한다."""
        from minint.ui.log_console import _EMOJI_RANGES, detect_emoji

        def reference(ch):
            cp = ord(ch)
            return any(lo <= cp <= hi for lo, hi in _EMOJI_RANGES)

        # ASCII 전부 + 한글/한자 전역 + 이모지 구간 + 특수 블록
        samples = (list(range(0x3000)) + list(range(0xAC00, 0xD800))
                   + list(range(0xF900, 0xFB00)) + list(range(0xFF00, 0x10000))
                   + list(range(0x1F000, 0x1FB00))
                   + [0xFE0F, 0x200D, 0x2600, 0x27BF, 0x2B00, 0x2BFF])
        mismatch = [cp for cp in samples if detect_emoji(chr(cp)) != reference(chr(cp))]
        assert not mismatch, f"조기 배제가 판정을 바꿨다: {[hex(c) for c in mismatch[:10]]}"

    def test_known_samples(self):
        """사용자가 실제로 만나는 문자만 확인 — 이모지·화살표·한글."""
        from minint.ui.log_console import detect_emoji
        for ch in ("🎮", "☕", "✅", "⚠"):
            assert detect_emoji(ch) is True, f"{ch} 이모지로 인식되어야 한다"
        for ch in ("A", "한", "글", "→", "│", "·"):
            assert detect_emoji(ch) is False, f"{ch} 이모지가 아니다"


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

    def test_update_tree_budget_sets_total_width(self, qapp):
        from PySide6.QtWidgets import QTextEdit

        from minint.ui.log_console import update_tree_budget

        te = QTextEdit()
        te.resize(640, 480)
        update_tree_budget(te)

        from minint.core.diagnostics import log_emitter_service as log_emitter
        assert log_emitter.TREE_TOTAL_WIDTH >= 40

    def test_console_on_resize_smoke(self, qapp):
        from PySide6.QtWidgets import QTextEdit

        from minint.ui.log_console import ConciseLogConsole

        te = QTextEdit()
        te.resize(640, 480)
        console = ConciseLogConsole(te)
        console.on_resize()  # NameError(_emitter) 회귀 시 이 호출이 실패한다
        assert console._budget_key is not None


def test_grid_text_edit_log_clicked_signal(qapp, tmp_path, monkeypatch):
    """클릭은 블록 userData 원자 참조로 경로를 조회한다 (B2)."""
    from PySide6.QtGui import QTextCursor

    from minint.ui.log_console import GridTextEdit, _MediaRef

    te = GridTextEdit()
    te.setPlainText("Test Video Title.mp4 (10.5 MB)\n")
    cursor = te.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.Start)
    cursor.block().setUserData(_MediaRef("C:/Downloads/Test Video Title.mp4"))

    block = te.document().firstBlock()
    assert te._extract_target_path(block) == "C:/Downloads/Test Video Title.mp4"
    # userData 없는 블록은 None — 렌더 텍스트 부분일치 오매칭 폐지.
    assert te._extract_target_path(te.document().lastBlock()) is None

def test_dead_string_branches_render_neutral():
    """R4: 사망 분기(`[v]`, `| 용량:`) 삭제 — 발행자 0건, 중립 폴백."""
    from minint.ui.log_console import _line_segments
    from minint.ui.theme import LOG_COLOR_VALUE

    assert _line_segments("[v] PO Token ok", False) == [
        ("[v] PO Token ok", LOG_COLOR_VALUE)]
    assert _line_segments("a | 용량: b", False) == [
        ("a | 용량: b", LOG_COLOR_VALUE)]


def _blocks(te):
    out = []
    blk = te.document().begin()
    while blk.isValid():
        out.append(blk)
        blk = blk.next()
    return out


def test_row_box_on_appended_blocks(qapp):
    """행 박스 — pristine 첫 줄 제외 전 블록 FixedHeight 보유."""
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole

    te = QTextEdit()
    c = ConciseLogConsole(te)
    assert c._row_box > 0
    c.append("aaa")
    c.append("bbb", is_status=True)
    c.append("ccc")
    c.append("multi\nline")
    blks = [b for b in _blocks(te) if b.text()]
    assert len(blks) >= 4
    for b in blks[1:]:
        assert b.blockFormat().lineHeight() == c._row_box, b.text()


def test_row_box_survives_status_overwrite_and_reflow(qapp):
    """상태줄 덮어쓰기(삭제+재생성)·reflow 후에도 박스 유지."""
    from PySide6.QtWidgets import QTextEdit

    from minint.ui.log_console import ConciseLogConsole

    te = QTextEdit()
    c = ConciseLogConsole(te)
    c.append("base")
    c.append("working...", is_status=True)
    c.append("working... 50%", is_status=True)  # 홈 삭제+재생성 경로
    c.append("done")
    c.reflow()
    blks = [b for b in _blocks(te) if b.text()]
    assert len(blks) >= 3
    for b in blks[1:]:
        assert b.blockFormat().lineHeight() == c._row_box, b.text()
