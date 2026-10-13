"""작업 큐 경계 개행 계약 (HANDOVER §12 불변식 43).

[배경] 이전 불변식은 "미디어 전환 시에만 빈 줄"이라 적혀 있었으나 실제 구현은
"다운로드 배치 종료마다" 개행을 삽입했다. 문서와 구현이 어긋나 있었다.
v3.12.7에서 둘을 일치시켰다 — 호출은 판별 없이 항상 하고,
메커니즘은 "여백"이 아니라 "개행 한 줄"이다.

[계약]
  1. 새 큐마다 개행 1줄이 삽입된다 (insertBlock 1회)
  2. 같은 URL을 반복 다운로드해도 매번 분기한다 (미디어 판별 금지)
  3. 성공/실패 무관하게 분기한다
  4. 다운로드 없이 분석만 끝나도 분기한다
  5. 멱등 — 직전이 이미 구분자면 중복 삽입하지 않는다
"""
import inspect
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, '.')

from PySide6.QtWidgets import QTextEdit

from minint.ui.log_console import ConciseLogConsole


def _sep_count(console):
    return len([e for e in console._buffer if e.get("is_separator")])


class TestTaskQueueSeparator:
    """개행 1줄이 삽입되고, 호출 시점과 무관하게 항상 분기한다."""

    def test_single_separator_is_one_blank_line(self, qapp):
        """구분자 1개는 렌더 텍스트에서 개행 1줄이다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("로그 A")
        c.add_task_separator()
        c.append("로그 B")

        lines = c.te.toPlainText().split("\n")
        # [0]=A, [1]=개행, [2]=B, 이후는 tail padding
        assert lines[0].strip() == "로그 A"
        assert lines[1] == "", f"구분자가 개행 1줄이 아니다: {lines[1]!r}"
        assert lines[2].strip() == "로그 B"
        assert _sep_count(c) == 1

    def test_same_url_repeated_download_always_separates(self, qapp):
        """[핵심] 같은 URL을 3회 연속 다운로드해도 매 사이클마다 분기한다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()          # READY -> 첫 분석

        for _ in range(3):
            c.append("ANAL RUN")
            c.append("ANAL OK")
            c.append("DL RUN")
            c.append("DL DONE")
            c.add_task_separator()      # on_download_finished

        assert _sep_count(c) == 4, (
            f"같은 URL 반복 다운로드에서도 매번 분리해야 한다: {_sep_count(c)}개"
        )

    def test_failure_path_also_separates(self, qapp):
        """실패로 끝나도 분리한다 (성공/실패 판별 금지)."""
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()
        c.append("ANAL RUN")
        c.append("ANAL FAIL", is_error=True)
        c.add_task_separator()
        assert _sep_count(c) == 2

    def test_analysis_only_no_download_separates(self, qapp):
        """다운로드 없이 분석만 끝나도 분리한다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()
        c.append("ANAL RUN")
        c.append("ANAL OK")
        c.add_task_separator()
        assert _sep_count(c) == 2

    def test_separator_is_idempotent(self, qapp):
        """직전이 이미 구분자면 중복 삽입하지 않는다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("로그 A")
        c.add_task_separator()
        c.add_task_separator()
        c.add_task_separator()
        assert _sep_count(c) == 1

    def test_separator_before_any_log_is_noop(self, qapp):
        """문서 시작 전 호출은 무시한다."""
        c = ConciseLogConsole(QTextEdit())
        c.add_task_separator()
        assert _sep_count(c) == 0

    def test_buffer_and_render_agree(self, qapp):
        """버퍼의 구분자 수와 렌더의 중간 빈 줄 수가 일치해야 한다.

        [A안 v3.12.8] 마지막 append 뒤의 separator는 tail padding 영역으로
        빨려들어 문서 블록으로 남지 않는다(다음 로그가 오면 살아난다).
        따라서 '마지막 append 이후의 separator' 1개는 렌더 빈 줄에서 제외하고
        비교한다. 화면에서 안 보이는 것은 아직 소비되지 않은 경계 표시다.
        """
        c = ConciseLogConsole(QTextEdit())
        for i in range(4):
            c.append(f"로그 {i}")
            c.add_task_separator()
        # 마지막 separator를 소비시켜 렌더에 반영시킨다.
        c.append("마지막")

        n_sep = _sep_count(c)
        lines = c.te.toPlainText().split("\n")
        # 마지막 tail padding 2줄을 제외한 빈 줄이 구분자 수와 같아야 한다
        mid_blanks = sum(1 for line in lines[:-2] if not line)
        assert mid_blanks == n_sep, (
            f"버퍼({n_sep})와 렌더({mid_blanks}) 불일치 — 개행 손실/중복"
        )

    def test_separator_survives_analysis_result_discard(self, qapp):
        """[BUG-16] 동일 URL 재분석의 결과 철회가 큐 경계 개행을 지우면 안 된다.

        [사용자 화면 — 재현]
            [10:16:03] ANAL OK  [Rick Astley] · ...    (2번째 분석 결과)
                                                    (← 개행 있어야 함)
            [10:16:18] ANAL RUN  analyzing shorts...   (3번째 분석 시작)

        run_analysis()은 _discard_analysis_result()로 직전 결과 블록만
        철회한다(MainWindow._analysis_block_count 블록). 그런데 그 경로가
        _strip_tail_padding()을 keep_one 없이 호출해 separator 개행까지
        지웠다. 철회 대상은 '결과 블록'이지 '큐 경계'가 아니다.
        """
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()
        c.append("ANAL OK 2번째 결과")          # 직전 분석 결과
        c.add_task_separator()                  # → 3번째 큐 경계 개행

        # 동일 URL 재분석: 직전 분석 결과 블록만 철회한다.
        c.remove_last_blocks(1)

        c.append("analyzing shorts...")         # 3번째 분석 시작
        lines = c.te.toPlainText().split("\n")
        idx = next(i for i, ln in enumerate(lines) if "analyzing shorts" in ln)
        assert lines[idx - 1] == "", (
            f"큐 경계 개행이 사라졌다 — reanalyzing 앞 줄: {lines[idx-1]!r}\n"
            f"전체: {lines[:idx+1]!r}"
        )

    def test_reanalysis_keeps_queue_boundary_blank(self, qapp):
        """[BUG-17] 동일 URL 재분석에서도 큐 경계 개행이 살아야 한다.

        [사용자 화면 — 재현]
            [10:16:03] ANAL OK YT  [Rick Astley] · ...   (분석 1 결과)
            [10:16:03] ANAL OK POT [public]
            [10:16:03] ANAL OK YT  [2160p25] · ...
                                                     (← 개행 있어야 함)
            [10:16:18] ANAL RUN YT  analyzing shorts...  (동일 URL 재분석)

        run_analysis()은 _discard_analysis_result()로 직전 분석 결과만
        철회한다. 그런데 그때 쓰는 블록 개수(_analysis_block_count =
        last_status_block_count)가 구분 개행까지 세어 버려, 재분석이 시작될
        때 큐 경계가 사라졌다. 철회 대상은 결과 블록이지 큐 경계가 아니다.
        """
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()
        # 분석 1 결과 3줄 (MainWindow.stop_analysis_anim의 계약과 동일)
        c.append("ANAL OK  [Rick Astley] · Never Gonna Give You Up")
        c.append("ANAL OK  [public]")
        c.append("ANAL OK  [2160p25] · 9.2M")
        c.add_task_separator()          # on_analyze_success의 큐 경계

        # MainWindow.stop_analysis_anim가 기록하는 값 그대로 재현
        block_count = c.last_status_block_count
        last_line = c.last_content_block_text()
        assert last_line.startswith("ANAL OK  [2160p25]")

        # run_analysis() → _discard_analysis_result()
        if c.last_content_block_text() == last_line:
            c.remove_last_blocks(block_count)

        c.append("analyzing shorts...")   # 재분석 시작
        lines = c.te.toPlainText().split("\n")
        idx = next(i for i, ln in enumerate(lines) if "analyzing shorts" in ln)
        assert lines[idx - 1] == "", (
            f"재분석 전에 큐 경계 개행이 없다 — 앞줄={lines[idx-1]!r}\n"
            f"전체={lines[:idx+1]!r}"
        )

    def test_discard_runs_before_analyzing_append(self, qapp):
        """[BUG-17] 결과 철회는 'analyzing' 삽입 **전에** 실행되어야 한다.

        [근본 — run_analysis() 실행 순서 버그]
            964:  append_concise_log("analyzing shorts...", is_status=True)
            973:  self._discard_analysis_result()      # ← 삽입 "뒤에" 옛 결과 철회

        _discard_analysis_result()는 console.last_content_block_text()를
        기준 라인과 비교해 "아직 철회할 철회 대상이 맞는지" 판정한다.
        그런데 analyzing 줄이 **먼저** 들어가면 마지막 내용 줄이
        'analyzing shorts...'로 바뀌어 비교가 실패하고, 철회가 통째로
        스킵된다. 그 결과 직전 분석 결과 3줄이 화면에 그대로 남는다
        (사용자 화면: Rick Astley 결과가 2회 중복 출력).

        [계약] 큐 경계 개행은 살아 있어야 하고, 옛 결과는 사라져야 한다.
        """
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()
        c.append("ANAL OK  [Rick Astley] · Never Gonna Give You Up")
        c.append("ANAL OK  [public]")
        c.append("ANAL OK  [2160p25] · 9.2M")
        c.add_task_separator()          # on_analyze_success의 큐 경계

        # stop_analysis_anim이 기록하는 값
        c._analysis_last_line = c.last_content_block_text()
        c._analysis_block_count = c.last_status_block_count

        # ── 올바른 순서: discard 먼저, 그 다음 analyzing 삽입 ──
        assert c.last_content_block_text() == c._analysis_last_line
        c.remove_last_blocks(c.count_blocks_back_to(c.last_content_block_text()))
        c.append("analyzing shorts...", is_status=True)

        lines = c.te.toPlainText().split("\n")
        assert sum(1 for ln in lines if "2160p25" in ln) == 0, (
            f"직전 분석 결과가 남았다: {lines!r}"
        )
        idx = next(i for i, ln in enumerate(lines) if "analyzing shorts" in ln)
        assert lines[idx - 1] == "", (
            f"큐 경계 개행이 없다: {lines[:idx+1]!r}"
        )

    def test_discard_survives_reflow(self, qapp):
        """[BUG-17] 철회된 분석 결과는 reflow(리사이즈) 후에도 되살아나지 않는다.

        remove_last_blocks가 **문서만** 지우고 _buffer는 그대로 두면 두 표현이
        어긋난다. reflow()는 _buffer로 문서를 통째로 재구성하므로 철회한
        결과가 리플로우 때 되살아난다(창 크기를 바꾸면 옛 분석이 다시 보인다).
        """
        c = ConciseLogConsole(QTextEdit())
        c.append("ready")
        c.add_task_separator()
        c.append("ANAL OK  [Rick Astley] · Never Gonna Give You Up")
        c.append("ANAL OK  [public]")
        c.append("ANAL OK  [2160p25] · 9.2M")
        c.add_task_separator()

        n = c.count_blocks_back_to(c.last_content_block_text())
        c.remove_last_blocks(n)
        assert not any("2160p25" in str(e.get("msg") or "") for e in c._buffer), (
            f"버퍼에 철회 대상이 남았다: {[e.get('msg') for e in c._buffer]!r}"
        )

        c.reflow()   # 리사이즈 시 호출되는 재구성
        lines = c.te.toPlainText().split("\n")
        assert not any("2160p25" in ln for ln in lines), (
            f"reflow 후 철회 결과가 되살아났다: {lines!r}"
        )

    def test_separator_is_exactly_one_blank_line(self, qapp):
        """[A안 v3.12.8] separator는 개행 1줄 — tail padding을 위에 얹지 않는다.

        예전에는 separator 뒤에 padding 2줄을 다시 깔고 _pending_blank로
        다음 append가 1줄을 더 살려, separator 자리에 빈 줄 3줄이 쌓였다.
        규칙 §12-43("개행 1줄")을 코드·문서·화면이 모두 일치시키기 위한 단언.
        """
        c = ConciseLogConsole(QTextEdit())
        c.append("로그 A")
        c.add_task_separator()
        c.append("로그 B")

        lines = c.te.toPlainText().split("\n")
        # [0]=A, [1]=separator, [2]=B, [3][4]=tail padding
        assert lines[0].strip() == "로그 A"
        assert lines[1] == "", f"separator 바로 다음이 비어야 한다: {lines[1]!r}"
        assert lines[2].strip() == "로그 B", (
            f"separator가 1줄이 아니라 여러 줄이다: {lines[2:5]!r}"
        )

    def test_separator_does_not_double_blank_with_neighbour(self, qapp):
        """[A안] 연속 로그 사이 간격이 균일하다 (separator 유무와 무관하게)."""
        with_sep = ConciseLogConsole(QTextEdit())
        without = ConciseLogConsole(QTextEdit())

        for c, use_sep in ((with_sep, True), (without, False)):
            c.append("A")
            if use_sep:
                c.add_task_separator()
            c.append("B")

        def blanks(c):
            lines = c.te.toPlainText().split("\n")
            return sum(1 for line in lines[:-2] if not line)

        assert blanks(with_sep) == blanks(without) + 1, (
            f"separator가 1줄보다 많이 차지한다: "
            f"{blanks(with_sep)} vs {blanks(without)}+1"
        )


class TestQueueBoundaryPolicy:
    """[v3.13.0 BUG-2·Q2] '분석 1회 = 큐 1개' 정책 — MainWindow 호출 지점 검증.

    [폐기된 정책] Q1=A: "ANAL RUN과 ANAL FAIL은 같은 작업이므로 붙인다" →
    분석이 반복될 때 큐 경계가 사라져 실패→실패, 성공→실패가 모두 직전 줄에
    붙었다. 사용자가 "큐 당 개행 정책 적용 안 됨"으로 보고한 것이 이것이다.

    [정정 정책] 분석이 끝나면(성공/실패 무관) 개행 1줄로 다음 큐와 분리한다.
    단, 같은 큐 내부(RUN → POT → OK)는 개행 없이 연속한다.
    """

    def test_queue_boundary_has_single_origin(self, qapp):
        """[BUG-25] 개행 호출은 run_analysis **한 곳**뿐이다.

        [근본] 종료 지점 3곳(on_analyze_success / on_analyze_error /
        on_download_finished)에도 개행이 있었다. 거기서는 '지금 막 넣은
        개행을 살아있는 analyzing이 덮어쓰지 못하게 해야 한다'는 판정이
        필요했다. 그 판정이 **ANAL 결과 줄 수**에 의존해, 재생목록(2줄)
        결과 뒤에는 개행이 사라졌다(실측 2026-09-28, 사용자 스크린샷).
        개행을 '분석 기동'으로 옮기면 판정이 필요 없어진다.
        """
        from minint.ui import main_window as mw

        with open(mw.__file__, encoding="utf-8") as f:
            src = f.read()
        # run_analysis 1곳에만 남아야 한다
        assert src.count("self.add_concise_task_separator()") == 1, (
            "큐 경계 호출이 여러 곳이다 — 단일 신호 계약 위반"
        )
        run_src = inspect.getsource(mw.MainWindow.run_analysis)
        assert "add_concise_task_separator()" in run_src, (
            "분석 기동에서 개행이 없다 — 큐 경계의 출발점"
        )

    def test_repeated_failed_analyses_are_separated(self, qapp):
        """[회귀] 실패가 반복돼도 큐마다 개행이 유지된다 (사용자 보고 시나리오).

        [BUG-25] 개행은 실패 종료가 아니라 **분석 기동**에서 들어간다.
        실패 3회 = 분석 3회 = 개행 3회.
        """
        c = ConciseLogConsole(QTextEdit())
        c.append("SYS READY")
        for _ in range(3):
            c.add_task_separator()      # ★ 분석 기동
            c.append("ANAL RUN", is_status=True)
            c.append("ANAL FAIL", is_error=True)   # 같은 큐 — 개행 없음

        assert _sep_count(c) == 3, (
            f"반복 실패에서 큐 경계가 사라졌다: {_sep_count(c)}개 (기대 3)"
        )
        # 실패 줄은 살아있다 (개행은 큐를 나누지 로그를 지우지 않는다)
        assert c.te.toPlainText().count("ANAL FAIL") == 3

    def test_success_then_failure_is_separated(self, qapp):
        """[회귀] 성공 → 실패 전환에서도 개행이 유지된다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("SYS READY")
        c.add_task_separator()          # 분석 1
        c.append("ANAL RUN", is_status=True)
        c.append("ANAL OK", is_status=True)          # 성공
        c.add_task_separator()          # ★ 분석 2 (종료가 아니라 기동)
        c.append("ANAL RUN", is_status=True)
        c.append("ANAL FAIL", is_error=True)

        assert _sep_count(c) == 2, (
            f"성공→실패 전환에서 경계가 사라졌다: {_sep_count(c)}개 (기대 2)"
        )


class TestRowHeightInvariant:
    """행 높이는 레이아웃이 소유한다 — 어떤 글리프가 와도 전행 동일 (§12).

    [LAY-4b] BUG-7 축소 기구 삭제. 폴백 메트릭이 행을 벌리던 시대의
    등식 테스트(plain == half/emoji)는 레이아웃 균일로 그대로 통과한다.
    """

    LINE_PLAIN = "[04:40:57] ANAL   OK    YT    [Plain] no pictograph"
    LINE_EMOJI = "[04:40:57] ANAL   OK    YT    [Calm] Jazz Hop \U0001F3AE Relaxing"
    LINE_CJK = "[04:40:57] ANAL   OK    YT    [한미] 예고B 게임 후기"
    LINE_HALF = "[04:40:57] ANAL   OK    YT    [rural] ｶﾀｶﾅ release"

    def _block_heights(self, qapp, lines):
        from PySide6.QtWidgets import QTextEdit

        from minint.ui.log_console import ConciseLogConsole

        c = ConciseLogConsole(QTextEdit())
        c.te.resize(1600, 400)
        c.te.show()
        qapp.processEvents()
        for line in lines:
            c.append(line)
        qapp.processEvents()
        doc = c.te.document()
        lay = doc.documentLayout()
        out, blk = [], doc.begin()
        while blk.isValid():
            # [LAY-4b] TUI 기하 기준 — QTextLayout.boundingRect(글리프 bounds)가
            # 아니라 레이아웃이 산출한 행 rect다. 축소 삭제 후 글리프 bounds는
            # 제각각이나 행 geometry는 균일하다 (§12).
            out.append(round(lay.blockBoundingRect(blk).height(), 2))
            blk = blk.next()
        c.te.close()
        return out

    def test_emoji_does_not_change_row_height(self, qapp):
        """[핵심 회귀] 이모지가 든 줄과 안 든 줄의 행 높이가 같아야 한다."""
        plain = self._block_heights(qapp, [self.LINE_PLAIN])[0]
        emoji = self._block_heights(qapp, [self.LINE_EMOJI])[0]
        assert plain == emoji, (
            f"이모지 때문에 행 높이가 달라졌다: plain={plain} emoji={emoji}"
        )

    def test_halfwidth_does_not_change_row_height(self, qapp):
        """[핵심 회귀] 반각 카타카나·한글자모 줄도 행 높이 동일 (네이티브 17~20px)."""
        plain = self._block_heights(qapp, [self.LINE_PLAIN])[0]
        half = self._block_heights(qapp, [self.LINE_HALF])[0]
        assert plain == half, (
            f"반각 때문에 행 높이가 달라졌다: plain={plain} half={half}"
        )

    def test_no_font_database_full_scan(self):
        """[v4.0.0][13] 시스템 폰트 전수 조회가 없어야 한다.

        [왜 이 계약인가] 종전 `_calibrate_emoji_font()` 는
        `QFontDatabase.families()` 로 **설치된 폰트 251개를 전수 조회**해
        OS 이모지 폰트를 골랐다(실측 65ms). 그런데 후보는 3개뿐이고,
        Qt 는 미설치 폰트를 요청하면 스스로 폴백한다. OS 폰트를 명시한
        경우와 본문 폰트만 지정한 경우가 **픽셀 단위로 동일**했다.
        즉 이 조회는 아무 정보도 추가하지 못하는 부하였다.

        [왜 grep 으로 잡는가] 런타임 호출만 봐서는 테스트 코드가 직접
        families() 를 부르는 경우를 못 잡는다. 소스에서 계약을 고정한다.
        """
        import re
        from pathlib import Path

        src = Path("minint/ui/log_console.py").read_text(encoding="utf-8")
        code = "\n".join(ln for ln in src.splitlines()
                         if not ln.lstrip().startswith("#"))
        assert not re.search(r"QFontDatabase\.families", code), (
            "log_console 가 시스템 폰트를 전수 조회하고 있다 — OS 이모지 폰트"
            "이 불필요해졌다(2026-10-05 제거)"
        )

    def test_no_os_font_name_in_code(self):
        """[v4.0.0][13] 앱 코드가 OS 폰트 이름을 박아넣지 않아야 한다.

        [왜 이 계약인가] 프로젝트 원칙은 "앱이 문자열과 좌표를 소유하고,
        Qt 가 최종 픽셀을 그린다" 이다. 폴백 폰트를 고르는 일은 Qt 몫인데,
        `EMOJI_FONTS = ["Apple Color Emoji", ...]` 처럼 OS 이름을
        상수로 들면 그 경계를 넘어선다. Qt 폴백은 같은 결과를 낸다(실측).
        """
        import io
        import tokenize
        from pathlib import Path

        # [왜 tokenize 로 파는가] 이 검사의 본질은 'OS 폰트 이름이 **실제 코드** 에
        # 박혀 있는가' 다. 주석과 docstring 은 제거 이유를 설명하는 기록이지
        # 사용이 아니므로 통과시켜야 한다.
        #   - ast.get_source_segment 는 함수 본문 전체를 반환하므로 docstring 이
        #     섞여 들어온다(실측: FunctionDef 세 개가 걸림).
        #   - 줄 앞 '#' 필터는 문자열 안의 주석을 놓친다.
        # tokenize 는 주석 토큰을 정확히 구분해 준다.
        src = Path("minint/ui/log_console.py").read_text(encoding="utf-8")
        OS_FONTS = ("Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji")
        offenders = []
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type != tokenize.STRING:
                continue
            s = tok.string.lstrip("'\"").lstrip("frbu")
            is_doc = s.startswith(('"""', "'''"))
            if is_doc:                       # docstring 은 '설명' 이므로 통과
                continue
            hit = [f for f in OS_FONTS if f in tok.string]
            if hit:
                offenders.append((tok.start[0], hit))
        assert not offenders, (
            f"앱 코드에 OS 폰트 이름이 남아 있다: {offenders} — "
            "폴백은 Qt 에 맡겨야 한다"
        )

    def test_cjk_keeps_natural_size(self, qapp):
        """한글은 **원본 크기**를 유지한다 (과도하게 축소하지 않는다).

        [사용자 요구] 한글 줄이 기준보다 1px 큰 것은 허용한다. 1px 차이는
        눈에 거의 띄지 않는 반면, 축소하면 글자가 작아져 가독성이 해친다.
        이 테스트는 한글이 본문보다 **작아지지 않는다**를 고정한다
        (LAY-4b 이후 축소 기구 자체가 없으므로 자명하게 통과 — 재도입 방지용).
        """
        heights = self._block_heights(qapp, [self.LINE_CJK])
        plain = self._block_heights(qapp, [self.LINE_PLAIN])[0]
        # 첫 블록이 실제 로그 줄이다(뒤는 tail padding 2줄이므로 무시)
        assert heights[0] >= plain - 0.01, (
            f"한글이 축소되었다: plain={plain} cjk={heights[0]} (원본 크기 유지해야)"
        )

class TestConsoleFrameRemoved:
    """[v3.13.0 BUG-6] QTextEdit 네이티브 1px 프레임 제거.

    QSS `border: none`은 스타일시트 border만 지우고 Qt 기본 sunken frame은
    남긴다. 그 결과 콘솔 상단(y=194)·하단에 전체 폭 1px 선이 그려졌고,
    사용자는 이를 "title 로그 위아래 선"으로 인식했다(픽셀 실측으로 판정).
    """

    def test_console_has_no_native_frame(self, qapp):
        """실제 MainWindow를 띄워 콘솔의 네이티브 프레임이 없음을 단언한다.

        자가진단(QTextEdit에 직접 NoFrame 설정 후 확인)은 의미가 없으므로
        main_window가 실제로 만드는 위젯을 그대로 검사한다.
        """
        from PySide6.QtWidgets import QFrame

        from minint.ui import main_window as mw

        win = mw.MainWindow()
        try:
            assert win.te_concise.frameShape() == QFrame.Shape.NoFrame, (
                "콘솔에 네이티브 프레임이 남아 있다 — 1px 선이 다시 보인다"
            )
        finally:
            win.deleteLater()



class TestTruncateTail:
    """[v3.13.0] msg는 **오른쪽에서** 잘린다 — 헤더(컬럼 앵커)는 절대 안 잘린다.

    [픽스처 규칙 — 중요] '│' 구분자가 들어간 라인은 구 형식이다.
    지금 에미터가 내놓는 문자열에는 '│'가 없고 헤더는 공백 고정폭 8자(TAG)다.
    그런 픽스처로 회귀 테스트를 쓰면 헤더 경계가 어긋나도 통과해버린다.
    그래서 픽스처를 손으로 쓰지 않고 SSOT인 core.log_emitter.format_log_line로 만들어야 진짜를 잡는다.
    """

    TITLE = ("[철도경전신문] · 역시전 개발, 우린 시작도 못하는 중요한 일, "
             "지금 시작해야 합니다 — 2026년 9월 28일")
    ERR = ("analysis failed → ERROR: connection refused at "
           "10.0.0.5:5432 (database down)")

    def _line(self, stage="ANAL", status="OK", scope="YT", msg=None):
        from minint.foundation.diagnostics.log_emitter_service import format_log_line
        return format_log_line(stage=stage, status=status, scope=scope,
                               msg=self.TITLE if msg is None else msg)

    def _render(self, qapp, line, width=1000):
        from minint.ui.log_console import ConciseLogConsole
        c = ConciseLogConsole(QTextEdit())
        c.te.resize(width, 400)
        qapp.processEvents()
        return c._render_clamp(line)

    def _fm(self):
        from PySide6.QtGui import QFontMetrics

        from minint.ui.theme import get_tui_font
        return QFontMetrics(get_tui_font(10))

    def test_header_is_never_cut_even_when_msg_is_huge(self, qapp):
        """헤더 8자 + 구분 슬롯 3칸은 예산이 아무리 작아도 온전하다.

        [BUG-7 회귀] 헤더 경계를 ' │ '로 찾으면 헤더가 msg로 밀려 통째로
        잘린다. 헤더는 단일 TAG 앵커이므로 어떤 경우에도 잘리지 않아야 한다.
        """
        from minint.ui.log_console import TUI_COLUMN_GAP, TUI_HEADER_CHARS
        line = self._line(msg=self.TITLE * 20)
        for width in (120, 300, 600, 1000):
            out = self._render(qapp, line, width=width)
            assert out[:TUI_HEADER_CHARS] == line[:TUI_HEADER_CHARS], (
                f"헤더가 잘렸다 @{width}px: {out[:40]!r}"
            )
            assert (out[TUI_HEADER_CHARS:TUI_HEADER_CHARS + TUI_COLUMN_GAP]
                    == " " * TUI_COLUMN_GAP), (
                f"구분 슬롯 파괴 @{width}px: {out!r}"
            )

    def test_truncates_the_right_and_keeps_the_left(self, qapp):
        """좁은 예산: **오른쪽**이 잘리고 `…`는 **끝**에 붙는다.

        [0aff1be 회귀] 그 버전은 `reversed()`로 앞에서 잘라 `…`를 앞에
        붙였다. 잘린 방향과 표시 위치가 어긋난 계약이다.
        """
        from minint.ui import log_console as LC
        fm = self._fm()
        msg = self.TITLE
        out = LC._truncate_tail(msg, 200, fm)
        assert out.startswith("[철도경전신문]"), f"왼쪽이 잘렸다: {out!r}"
        assert out.endswith("…"), f"`…`가 끝이 아니다: {out!r}"
        assert msg.startswith(out[:-1]), f"원본의 접두사가 아니다: {out!r}"
        assert fm.horizontalAdvance(out) <= 200, (
            f"예산 초과: {fm.horizontalAdvance(out)}px > 200px {out!r}"
        )

    def test_wide_budget_shows_original_without_ellipsis(self, qapp):
        """전체가 예산 안이면 `…` 없이 원문 그대로 — '잘림'이 아니라 정직."""
        from minint.ui import log_console as LC
        fm = self._fm()
        out = LC._truncate_tail(self.TITLE, 4000, fm)
        assert out == self.TITLE, f"충분한 예산인데 변했다: {out!r}"
        assert "…" not in out, f"충분한 예산인데 절단 표시가 있다: {out!r}"

    def test_error_tail_is_cut_not_the_front(self, qapp):
        """오류 원인은 줄 끝에 온다 — 오른쪽을 자르면 TUI에 안 보인다.

        [한계 — 명시] 이건 방향을 뒤집어 고칠 문제가 아니라 1줄 규격의
        본질적 한계다. 중간 생략 표기는 2줄을 요구하고, F12(§12-47)가
        전문 창고다. TUI가 없는 정보를 만들어내지 않는 게 우선이다.
        """
        from minint.ui import log_console as LC
        fm = self._fm()
        out = LC._truncate_tail(self.ERR, 200, fm)
        assert out.startswith("analysis failed"), f"왼쪽이 잘렸다: {out!r}"
        assert "10.0.0.5:5432" not in out, (
            f"오른쪽이 잘리지 않았다 (방향 뒤집힘): {out!r}"
        )

    def test_degenerate_budgets(self, qapp):
        """예산이 0 이하거나 '…' 한 글자도 못 담으면 안전하게 물러난다."""
        from minint.ui import log_console as LC
        fm = self._fm()
        assert LC._truncate_tail(self.TITLE, 0, fm) == ""
        assert LC._truncate_tail(self.TITLE, -5, fm) == ""
        assert LC._truncate_tail(self.TITLE, fm.horizontalAdvance("…"), fm) == "…"
        assert LC._truncate_tail("", 500, fm) == ""

    def test_short_line_is_not_truncated(self, qapp):
        """예산 안의 짧은 줄에는 `…`가 붙지 않는다(잘림 아님)."""
        line = self._line(stage="SYS", status="OK", scope="MAIN", msg="준비 완료")
        out = self._render(qapp, line)
        assert "…" not in out, f"짧은 줄이 잘렸다: {out!r}"
        assert out == line, f"짧은 줄이 변했다: {out!r}"
        assert "준비 완료" in out

    def test_truncation_is_linear(self, qapp):
        """[perf] O(N²) → O(N) 선형 누적.

        이전 구현은 문자 1개마다 `"".join(out) + ch + "…"`로 문자열을 새로
        만들어 처음부터 다시 재었다(O(N²)). 이제는 글자별 폭을 누적해 한 번만
        훑고, 힌팅 오차만큼만 뒤에서 되돌린다.
        """
        import time

        from minint.ui.log_console import ConciseLogConsole
        c = ConciseLogConsole(QTextEdit())
        c.te.resize(1200, 400)
        qapp.processEvents()
        big = self._line(msg=self.TITLE + "추가 본문 " * 40)
        c._render_clamp(big)                     # 워밍
        samples = []
        for _ in range(3):
            t0 = time.perf_counter()
            for _ in range(200):
                c._render_clamp(big)
            samples.append((time.perf_counter() - t0) / 200 * 1e6)
        med = sorted(samples)[1]
        assert med < 1500, f"절단이 아직 느리다: {med:.0f} µs/op (기준 3,334)"


class TestStatusFlagIsDerived:
    """[BUG-23] 상태 줄 여부는 파생값이다 — 플래그로 저장하지 않는다.

    [근본] last_log_was_status은 _buffer[-1].is_status의 **복사본**이었다.
    append/separator/clear/reflow/reset 5곳이 각자 갱신했고, 그 복사본이
    진실과 어긋나는 순간이 BUG-22의 세 번의 재발이었다. 진실을 복사해
    저장하는 방식 자체가 버그의 원인이므로, 구조로 막는다.
    """

    def test_status_flag_is_read_only(self, qapp):
        """쓰는 곳이 남아 있지 않아야 한다 (컴파일 타임이 아니라 런타임 가드)."""
        c = ConciseLogConsole(QTextEdit())
        with pytest.raises(AttributeError):
            c.last_log_was_status = False

    def test_status_flag_tracks_buffer(self, qapp):
        """값이 버퍼 마지막 엔트리를 그대로 따른다 — 어긋날 수 없다.

        [v3.13.0 BUG-25] separator 뒤에는 last_log_was_status가 False다.
        개행 뒤 마지막 항목이 separator(일반 줄)이므로 **파생값 정의상** 그렇다.
        이전 테스트는 "separator가 상태 줄을 끊지 않는다"고 단정했으나 그건
        판정 게이트(`if last_log_was_status: return`)가 있었기에 성립하던
        것이고, 게이트를 걷어낸 지금은 판정이 아니다 — 개행은 분석 기동
        신호가 넣고, 뒤따르는 'analyzing...'이 자기 줄을 쓴다.
        """
        c = ConciseLogConsole(QTextEdit())
        assert c.last_log_was_status is False          # 버퍼 비어 있음
        c.append("일반 줄", is_status=False)
        assert c.last_log_was_status is False
        c.append("진행 중", is_status=True)
        assert c.last_log_was_status is True
        c.add_task_separator()
        # 개행 = 분석 기동 신호. 뒤따르는 진행 줄이 그 자리에 온다.
        assert c.last_log_was_status is False, "separator는 일반 줄이다"
        c.append("진행 중 2", is_status=True)
        assert c.last_log_was_status is True
        c.append("결과", is_status=True)      # 진행 줄을 덮어씀
        assert c.last_log_was_status is True
        c.append("다음 줄", is_status=False)
        assert c.last_log_was_status is False

    def test_reflow_does_not_disturb_status_flag(self, qapp):
        """리플로우는 화면만 다시 그린다 — 상태 플래그는 그대로다.

        [BUG-22] 예전 reflow()는 플래그를 무조건 False로 덮어써, 리플로우 한 번으로
        append()가 덮어쓴 상태 줄이 되살아났다. 리플로우는 버퍼를 바꾸지 않으므로
        파생값은 원래대로 유지되어야 한다.
        """
        c = ConciseLogConsole(QTextEdit())
        c.append("[SYS] READY", is_status=False)
        c.add_task_separator()
        c.append("ANAL RUN analyzing...", is_status=True)
        c.append("ANAL OK [제목]", is_status=True)
        assert c.last_log_was_status is True
        buf_before = [e["msg"] for e in c._buffer]
        c.reflow()
        assert c.last_log_was_status is True, "리플로우가 상태 줄을 잊었다"
        assert [e["msg"] for e in c._buffer] == buf_before, "리플로우가 버퍼를 바꿨다"

    def test_no_orphan_side_channel_flag(self, qapp):
        """BUG-22의 진짜 원인 — 전역 사이드채널 플래그가 남아 있지 않아야 한다.

        `_just_removed_status`는 '방금 상태 줄을 지웠다'는 사실을 다음 append까지
        전달했는데, 그건 **문서가 이미 답을 가진 질문**이었다. 플래그가 문서보다
        오래 살아남으면 두 표현이 어긋난다. 이제 _open_insertion_point()가 문서를
        직접 읽으므로 이 플래그는 존재할 이유가 없다.
        """
        c = ConciseLogConsole(QTextEdit())
        assert not hasattr(c, "_just_removed_status"), (
            "사이드채널 플래그가 되살아났다 — 두 표현이 어긋날 수 있다"
        )


class TestStatusLineResurrect:
    """[BUG-22] 창을 조절해도 'analyzing ...'이 되살아나지 않는다.

    [근본] 상태 줄 덮어쓰기 규칙이 reflow()에만 존재했다.
      append() → _remove_status_blocks()가 **문서만** 지운다
      reflow() → 버퍼를 통째로 다시 그리면서 '연속 중 마지막만' 남긴다
    두 표현이 어긋나 리사이즈 시 이미 덮어써진 줄이 되살아났다.

    [계약]
      1. 분석 결과 줄은 'analyzing ...'을 **덮어쓴다**(같은 줄, 개행 없음)
      2. reflow() 전후 버퍼 내용이 동일하다
      3. reflow() 후 'analyzing ...'이 화면에 없다

    [시드 주의] READY는 실제 앱에서 is_status=False(일반 줄)로 발행된다
    (startup_coordinator._emit). 이전 시드는 is_status=True로 줬는데
    그건 '진행 중' 상태 줄을 뜻해 버그-22의 게이트(add_task_separator가
    살아있는 상태 줄 앞에서 개행을 넣지 않음)가 발동해 READY와 analyzing
    사이에 개행이 아예 생기지 않았다. 실제 동작을 그대로 재현한다.
    """

    def _seed(self, qapp):
        c = ConciseLogConsole(QTextEdit())
        c.append("[SYS] READY ready — input unlocked", is_status=False)
        c.add_task_separator()
        c.append("ANAL RUN analyzing...", is_status=True)   # 진행 줄
        return c

    def test_buffer_keeps_only_last_of_status_run(self, qapp):
        """버퍼에 'analyzing ...'이 남지 않는다 (덮어쓰기 계약).

        [v3.13.0 BUG-22] 계약은 세 가지다:
          1. 상태 줄은 **삭제** 대상이 아니라 **덮어쓰기** 대상이다.
             is_status=True인 줄만 직전 상태 줄을 덮어쓴다.
          2. 'analyzing...'과 결과 사이에는 **개행이 없어야 한다**(레거시).
             on_analyze_success()가 separator를 동기 호출하고 결과는 비동기로
             도착해, 개행이 덮어쓸 대상과 결과 사이에 끼어든 결함이 있었다.
          3. 그 외 개행(진짜 큐 경계)은 그대로 유지된다.
        """
        c = self._seed(qapp)
        assert [e["msg"] for e in c._buffer] == [
            "[SYS] READY ready — input unlocked",
            "",                                   # separator (READY는 일반 줄)
            "ANAL RUN analyzing...",
        ], [e["msg"] for e in c._buffer]

        c.append("ANAL OK [채널] · 제목", is_status=True)     # 결과가 덮어씀
        # analyzing이 덮어써졌고, 그 자리에 결과가 들어간다. 개행은 그대로.
        assert [e["msg"] for e in c._buffer] == [
            "[SYS] READY ready — input unlocked",
            "",
            "ANAL OK [채널] · 제목",
        ], [e["msg"] for e in c._buffer]
        # [핵심 불변식] 버퍼와 문서가 같은 내용을 보여야 한다.
        assert "analyzing..." not in c.te.toPlainText(), "진행 줄이 남았다"
        assert "[채널] · 제목" in c.te.toPlainText()

    def test_no_separator_between_progress_and_result(self, qapp):
        """[BUG-25] 개행은 '분석 기동'에서만 — 결과 뒤가 아니다.

        [사용자 확정] "작업 블록의 처음과 끝을 구분하는 거니까. 끝은 어차피
        구분할 필요없지. URL 분석 때만 한 줄 띄우면, 그 전 작업이 뭐든간에
        사용자 의도가 들어간 가장 순수한 판정이다."

        이전 계약('진행 중이면 separator가 무시된다')은 판정 게이트
        (`if self.last_log_was_status: return`)에 의존했다. 그 게이트는
        ANAL 결과 줄 수에 따라 개행 여부가 달라지는 버그를 낼 수 있었다
        (재생목록 2줄이면 개행 소실 — 실측 2026-09-28).
        """
        c = self._seed(qapp)          # READY → [sep] → analyzing
        # [분석 기동 신호] 개행은 여기서 이미 들어갔다(시드).
        # on_analyze_success는 개행을 넣지 않는다 → 그 자리에 결과가 온다.
        c.append("ANAL OK [채널] · 제목", is_status=True)
        c.append("ANAL OK [public]", is_status=False)
        c.append("ANAL OK [1080p] · 5.0M", is_status=False)

        # [검증 기준 — 버퍼] toPlainText()는 렌더 클램프가 적용된 결과라
        # 화면 폭에 따라 글자가 잘린다. 클램프는 원문이 아니라 표시만
        # 건드리는 것이 계약이므로(원본은 _buffer 보존) 내용 정합성은 버퍼로,
        # 개행은 버퍼의 separator 항목으로 확인한다.
        bufs = [e["msg"] for e in c._buffer if e.get("msg")]
        assert bufs == [
            "[SYS] READY ready — input unlocked",
            "ANAL OK [채널] · 제목",                # analyzing을 덮어쓴 자리
            "ANAL OK [public]",
            "ANAL OK [1080p] · 5.0M",
        ], bufs
        assert not any("analyzing" in m for m in bufs), bufs

        # [개행 검증 — 버퍼 기준]
        #   toPlainText()의 '\n\n'은 tail padding이라 문서 블록 수만으로
        #   '큐 경계 개행인가 단순 여백인가'를 구분할 수 없다. 버퍼는
        #   separator를 명시적으로 갖고 있으므로 그쪽이 정확한 판정 근거다.
        #   계약: READY 뒤 큐 경계 개행 1개는 남고, analyzing↔결과 사이에는 없다.
        kinds = ["<SEP>" if e.get("is_separator") else e.get("msg", "")
                 for e in c._buffer]
        assert kinds == [
            "[SYS] READY ready — input unlocked",
            "<SEP>",                               # 큐 경계 개행 (유지)
            "ANAL OK [채널] · 제목",                # analyzing을 덮어쓴 자리
            "ANAL OK [public]",
            "ANAL OK [1080p] · 5.0M",
        ], kinds
        assert not any("analyzing" in k for k in kinds), kinds

        # [문서 검증] 화면에도 analyzing이 남지 않는다.
        assert "analyzing" not in c.te.toPlainText()

    def test_reflow_does_not_resurrect_progress_line(self, qapp):
        """리플로우 후에도 'analyzing...'이 없다."""
        c = self._seed(qapp)
        c.append("ANAL OK [채널] · 제목", is_status=True)
        before = [e["msg"] for e in c._buffer]
        c.reflow()
        after = [e["msg"] for e in c._buffer]
        assert before == after, "리플로우가 버퍼를 바꿨다"
        text = c.te.toPlainText()
        assert "analyzing..." not in text, "진행 줄이 되살아났다"
        assert "[채널] · 제목" in text

    def test_reflow_is_idempotent_for_status_lines(self, qapp):
        """리플로우를 여러 번 해도 화면이 변하지 않는다.

        [근본] append()는 직전 상태 줄을 덮어쓰지만 reflow()는 버퍼에
        남아 있던 이전 상태 줄을 되살렸다. 즉 리플로우 한 번으로
        화면이 '되돌아갔다'. READY가 튀어나온 것이 이 현상이다.
        """
        c = self._seed(qapp)
        c.append("ANAL OK [채널] · 제목", is_status=True)
        c.append("ANAL OK [public]", is_status=True)
        first = c.te.toPlainText()
        c.reflow()
        assert c.te.toPlainText() == first, "리플로우가 화면을 되돌렸다"
        c.reflow()
        assert c.te.toPlainText() == first, "리플로우가 멱등하지 않다"
        assert "analyzing..." not in c.te.toPlainText()

    def test_separator_survives_status_compression(self, qapp):
        """상태 줄 압축이 큐 경계 개행을 삼키지 않는다."""
        c = self._seed(qapp)
        c.append("ANAL OK [채널] · 제목", is_status=True)
        assert _sep_count(c) == 1, "개행이 사라졌다"

    def test_non_status_lines_are_all_kept(self, qapp):
        """일반 줄은 압축 대상이 아니다 — 로그이므로 남아야 한다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("첫 줄", is_status=False)
        c.append("둘째 줄", is_status=False)
        c.append("상태", is_status=True)
        c.append("결과", is_status=True)
        msgs = [e["msg"] for e in c._buffer]
        assert "첫 줄" in msgs and "둘째 줄" in msgs
        assert msgs[-1] == "결과"

    def test_cancel_and_reanalysis_preserves_separator(self, qapp):
        """분석 취소 후 재분석 시 큐 경계 개행 1줄이 즉각(리플로우 전후 모두) 유지된다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("READY", is_status=False)

        # 1차 분석 기동
        c.add_task_separator()
        c.append("analyzing 1...", is_status=True)

        # 취소 (URL 클리어 / ESC)
        c.clear_status_line()

        # 2차 분석 기동 (run_analysis 순서)
        c.drop_trailing_failures()
        c.add_task_separator()
        c.append("analyzing 2...", is_status=True)
        c.append("CHZZK [한동숙]", is_status=True)

        # 동기 문서 검증 (리플로우 전)
        assert c.te.toPlainText() == "READY\n\nCHZZK [한동숙]\n\n", (
            f"리플로우 전 개행 누락: {c.te.toPlainText()!r}"
        )

        # 리플로우 후 검증 (일치성)
        c.reflow()
        assert c.te.toPlainText() == "READY\n\nCHZZK [한동숙]\n\n", (
            f"리플로우 후 개행 불일치: {c.te.toPlainText()!r}"
        )

    def test_drop_trailing_failures_then_reanalysis_preserves_separator(self, qapp):
        """drop_trailing_failures로 미완료 상태 줄을 걷은 후 재분석 시 개행 1줄 유지."""
        c = ConciseLogConsole(QTextEdit())
        c.append("READY", is_status=False)

        c.add_task_separator()
        c.append("analyzing 1...", is_status=True)

        # 새 URL 입력으로 drop_trailing_failures 직접 발화
        c.drop_trailing_failures()
        c.add_task_separator()
        c.append("analyzing 2...", is_status=True)
        c.append("CHZZK [한동숙]", is_status=True)

        assert c.te.toPlainText() == "READY\n\nCHZZK [한동숙]\n\n"
        c.reflow()
        assert c.te.toPlainText() == "READY\n\nCHZZK [한동숙]\n\n"

    def test_multiple_cancels_leave_single_separator(self, qapp):
        """연속 취소 후 최종 분석 완료 시 개행이 정확히 1줄만 남는다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("READY", is_status=False)

        for i in range(3):
            c.drop_trailing_failures()
            c.add_task_separator()
            c.append(f"analyzing {i}...", is_status=True)
            c.clear_status_line()

        c.drop_trailing_failures()
        c.add_task_separator()
        c.append("analyzing final...", is_status=True)
        c.append("CHZZK [한동숙]", is_status=True)

        assert c.te.toPlainText() == "READY\n\nCHZZK [한동숙]\n\n"
        c.reflow()
        assert c.te.toPlainText() == "READY\n\nCHZZK [한동숙]\n\n"

    def test_reflow_between_separator_and_append_preserves_blank(self, qapp):
        """separator 삽입 후 append 직전에 reflow가 돌아도 개행이 유지된다."""
        c = ConciseLogConsole(QTextEdit())
        c.append("READY", is_status=False)
        c.add_task_separator()
        c.reflow()  # 리사이즈 등으로 끼어든 리플로우
        c.append("analyzing...", is_status=True)
        c.append("RESULT", is_status=True)

        assert c.te.toPlainText() == "READY\n\nRESULT\n\n"
        c.reflow()
        assert c.te.toPlainText() == "READY\n\nRESULT\n\n"

