### log_console.py - 간결 로그 콘솔 렌더러
"""간결 로그 QTextEdit의 렌더링 책임을 MainWindow로부터 분리한 모듈.
상태 줄 덮어쓰기(진행률 갱신), 색상 출력, 작업 구분 여백을 담당하며, MainWindow는 이 모듈에 로그 출력만 위임한다. """
from collections import deque

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QTextEdit

from minint.foundation.diagnostics.log_event import (  # noqa: F401 — 상동
    TUI_COLUMN_GAP,
    TUI_HEADER_CHARS,
)
from minint.ui.log_buffer import LogBufferMixin
from minint.ui.log_grid_view import (
    GridTextEdit,  # noqa: F401 — 구 import 경로 유지
    pick_hover_pointer,  # noqa: F401 — 상동
)
from minint.ui.log_render import (
    LogRenderMixin,
    _line_segments,  # noqa: F401 — 상동
    _log_line_segments,  # noqa: F401 — 상동
    _MediaRef,
    _role_color,  # noqa: F401 — 상동
    _spans_to_segments,  # noqa: F401 — 상동
)
from minint.ui.theme import TUI_ROW_H, get_tui_font
from minint.ui.tui_doc_layout import TuiTextDocumentLayout


class ConciseLogConsole(LogBufferMixin, LogRenderMixin):
    """간결 로그 패널 전용 렌더러."""

    def __init__(self, text_edit):
        self.te = text_edit
        # [v3.13.0 BUG-23] 상태 줄 여부는 캐시가 아니라 **파생값**이다.
        # 예전엔 boolean 필드를 append/separator/clear/reflow/reset 5곳이 각자
        # 갱신했고, 그 복사본이 진실(_buffer)과 어긋나 BUG-22가 세 번 재발했다.
        # 이제 last_log_was_status는 _buffer[-1].is_status를 읽는 속성이라
        # **쓸 수 없고, 어긋날 수 없다.**
        self.last_status_block_count = 1
        # [BUG-22] add_task_separator가 남긴 큐 경계 개행 — 다음 append가 보존.
        self._pending_blank = False
        # [핵심] 자동 워드랩 금지 — QTextEdit이 임의로 줄을 접으면 '│' 줄기 없는
        # 침범 줄이 생겨 트리 문법이 파괴된다. 줄바꿈은 format_tree_item의
        # 예산 기반 wrap이 유일해야 하며, 화면 초과분은 가로로 흘러버리는 것을
        # 방지하기 위해 가로 스크롤로 흘린다.
        self.te.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        # [가로 스크롤 금지] 넘치는 내용은 '…' 절단이 처리 — 스크롤바가 생기지 않는다.
        self.te.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        # [폰트 엔진 보정] ClearType 서브픽셀 컬러 번짐 방지, 힌팅 해제, 1px 글리프 틈새 방지 자간 압축
        self.te.setFont(get_tui_font(10))
        # [행 높이] 레이아웃이 고정하므로 폴백 글리프를 축소하지 않는다.
        # 전량 원본 크기 렌더 — BUG-7 축소 기구는 LAY-4b에서 삭제 (실측 승인).
        # [LAY-1d] 행 기하 소유 — stock 레이아웃을 고정 행 레이아웃으로 교체 (§12).
        # NoWrap 문서는 textWidth가 0이라 줄 폭을 viewport에서 준다.
        # [소유권] setDocumentLayout 후에도 Python 래퍼를 살려둔다 —
        # 지역 변수로 두면 GC가 C++ 객체를 먼저 지워 문서가 댕글링을 문다 (실측).
        # [순환] 폭 클로저가 te를 직접 물면 console→layout→te→console 고리가
        # 돼 teardown GC에서 터진다. weakref로 끊는다.
        import weakref

        te = self.te
        te_ref = weakref.ref(te)

        def _viewport_width():
            w = te_ref()
            return w.viewport().width() if w is not None else 0.0

        self._row_layout = TuiTextDocumentLayout(
            te.document(), TUI_ROW_H, width_provider=_viewport_width,
        )
        te.document().setDocumentLayout(self._row_layout)
        # 예산 동기화 캐시 — (뷰포트 폭, 글자 폭)이 바뀔 때만 재계산
        self._budget_key = None
        # [리플로우 대비] 원본 로그 버퍼 — msg는 잘리지 않은 전체를 보관하고,
        # 화면에는 렌더 시점 예산으로 잘라서 그린다. 창 폭 변경 시 재구성 루트.
        # list[dict] = {msg, is_status, is_error, fg_color, no_wrap, component_id, is_progress}
        self._buffer = deque(maxlen=4096)
        # 진행률 갱신형 라인 추적: component_id -> buffer index
        self._progress_lines: dict[str, int] = {}
        # [리사이즈 안정화] 리사이즈 드래그 시 clear로 인한 텍스트 증발 방지용 디바운스 타이머
        self._resize_timer = QTimer(self.te)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(60)
        self._resize_timer.timeout.connect(self._do_reflow)


    def _sync_budget(self):
        """로그를 찍는 시점 기준으로 트리 줄바꿈 예산을 재동기화한다."""
        vp_w = self.te.viewport().width()
        char_w = self.te.fontMetrics().horizontalAdvance(" ")
        if vp_w <= 0 or char_w <= 0:
            return
        key = (vp_w, char_w)
        if key != self._budget_key:
            self._budget_key = key
            update_tree_budget(self.te)

    def on_resize(self):
        """콘솔 뷰포트 폭/폰트 변화 감시 — 바뀌면 예산 갱신 + 디바운스 reflow."""
        vp_w = self.te.viewport().width()
        char_w = self.te.fontMetrics().horizontalAdvance(" ")
        if vp_w <= 0 or char_w <= 0:
            return
        key = (vp_w, char_w)
        if key != self._budget_key:
            self._budget_key = key
            update_tree_budget(self.te)
            if self._buffer:
                self._resize_timer.start()

    def _do_reflow(self):
        if self._buffer:
            self.reflow()

    def append(self, msg, is_status=False, is_error=False, fg_color=None, no_wrap=False,
               component_id: str | None = None, is_progress: bool = False,
               verdict: dict | None = None, verbatim: bool = False,
               row_ids: list | None = None, spans=None, media_ref: str | None = None,
               line_spans: list | None = None):
        """빈 줄 생성 차단 및 정밀 문단 삭제 파이프라인.

        [v3.13.0] verdict는 **판정 사실**이다(문자열이 아니다). 버퍼에 그대로
        보관해 reflow 때 `_line_segments()`가 되읽는다. 이게 없으면 뷰는
        완성된 문자열을 파싱해 색을 정해야 하고, 그건 §12-48이 금지한 패턴이다.

        [진행률 갱신형 계약] 진행률/진행 중 상태 로그는 반드시 is_status=True로
        호출할 것 — ConciseLogConsole이 직전 상태 블록을 같은 줄에 덮어쓴다
        (Single-Line In-Place Status, HANDOVER §6). is_status=False로 emit하면
        매 틱 새 줄이 쌓여 '한 행 = 한 정보' 규칙을 위반한다. DL/LIVE 틱,
        DEPS 다운로드 %, PO 서버 진행 등 모든 반복 로그가 해당.

        [다중 컴포넌트 진행률 갱신형] component_id와 is_progress=True로 호출하면
        해당 컴포넌트의 기존 진행 라인을 갱신한다 (여러 컴포넌트 동시 갱신형 지원).
        이 라인은 is_status 로그에 의해 지워지지 않으며, 완료 시 is_progress=False로
        호출하면 히스토리로 확정된다.

        [줄바꿈 계약] 줄바꿈 결정은 발행자(raw() 경유 LogEvent → 구독자) 측의
        no_wrap 플래그를 그대로 따르며, 렌더 레이어에서 문자열 내용을 다시
        뜯어 판단하지 않는다(정규식 라우팅 제로). LogEvent 경유분(컬럼 포맷·
        프리포맷)은 True, 큐 호환용 bare 문자열은 False다.
        """
        self._sync_budget()  # 현재 뷰포트/폰트 기준 예산 보장 — 자동랩 침범 방지
        clean_msg = str(msg)     # 인자로 들어온 msg를 함수 진입 즉시 안전한 문자열로 바인딩

        # [U26] 스티키 바텀 — 바닥에 붙어 있을 때만 새 로그를 따라간다.
        # 위를 보고 있는데 백그라운드 로그가 오면 끌려 내려가던 전도를 막는다.
        # 허용 오차 2px (최대값 반올림·폰트 경계 흔들림 흡수).
        _sb0 = self.te.verticalScrollBar()
        _stick = _sb0.value() + 2 >= _sb0.maximum()
        _saved0 = _sb0.value()

        # 진행률 갱신형: 기존 라인 갱신
        if component_id and is_progress:
            self._update_progress_line(
                component_id, clean_msg, is_error, fg_color, no_wrap,
                media_ref=media_ref, spans=spans, verdict=verdict)
            return

        # 진행률 완료: 진행 중이던 기존 버퍼 엔트리의 is_progress를 False로 잠그고 제자리 확정
        if component_id and not is_progress and component_id in self._progress_lines:
            idx = self._progress_lines.pop(component_id)
            if 0 <= idx < len(self._buffer):
                self._buffer[idx]["msg"] = clean_msg
                self._buffer[idx]["is_progress"] = False
                self._buffer[idx]["is_status"] = False
                self._buffer[idx]["is_error"] = is_error
                self._buffer[idx]["spans"] = spans
                self._buffer[idx]["verdict"] = verdict
            # 버퍼 제자리 라인을 완료 메시지로 갱신한 뒤 즉시 화면에 확정 박제!
            self.reflow()
            return

        clean_msg = str(msg)     # 인자로 들어온 msg를 함수 진입 즉시 안전한 문자열로 바인딩
        doc = self.te.document()
        cursor = self.te.textCursor()

        # 0. 바닥 여백용 빈 블록을 치운다 — 새 로그는 항상 내용 위에 붙고,
        #    여백은 삽입 완료 후 다시 깔린다(상시 유지).
        #
        #    [_pending_blank] 직전 add_task_separator()가 만든 개행 1줄은 지우면 안 된다.
        #    separator는 버퍼 항목이지 padding이 아니라, 다음 로그 앞에 남아 있어야 할
        #    실제 큐 경계다. 그래서 keep_one=True로 1줄을 보존한다.
        keep_blank = self._pending_blank
        self._pending_blank = False
        self._strip_tail_padding(keep_one=keep_blank)

        # 1. 상태 줄 덮어쓰기 — **규칙은 하나뿐**이다.
        # is_status인 줄만 직전 상태 줄을 덮어쓴다. 덮어쓰면 그 자리가 빈 블록이
        # 되고 _open_insertion_point()가 재사용한다. 덮어쓰지 않으면 상태 줄은
        # 자리에 히스토리로 확정되고 새 줄이 그 아래 추가된다.
        # (BUG-22: 예전엔 last_log_was_status만 보고 무조건 지워, [public]가
        #  메타 결과줄을 삭제했다.)
        if is_status and self.last_log_was_status and not doc.isEmpty():
            self._remove_status_blocks()

        # [리플로우 대비] 원본 로그를 버퍼에 보관
        self._buffer_push(
            {"msg": clean_msg, "is_status": is_status, "is_error": is_error,
             "fg_color": fg_color, "no_wrap": bool(no_wrap),
             "component_id": component_id, "is_progress": is_progress,
             # [v3.13.0] 판정 사실 보관 — reflow 때 색 판정에 쓰인다.
             "verdict": dict(verdict) if verdict else None,
             # [verbatim 블록] 완성 조판 — reflow 때도 파싱하지 않는다.
             "verbatim": bool(verbatim),
             # [행 매핑] 삽입 줄과 1:1인 행 번호 (pick 표 클릭용).
             "row_ids": list(row_ids) if row_ids is not None else None,
             # [B5] 발행 시점 확정 토큰 — reflow 때도 문자열을 뜯지 않는다.
             "spans": list(spans) if spans is not None else None,
             "line_spans": list(line_spans) if line_spans is not None else None,
             # [B2] 클릭 원자 참조 — reflow 때도 블록에 복원한다.
             "media_ref": media_ref}
        )

        # 2. 새 줄을 넣을 위치를 정한다 (빈 칸 재사용 · 큐 경계 개행 보존).
        cursor = self._open_insertion_point(doc, keep_blank)

        # 3. [핵심] 줄바꿈(\n) 사이에만 insertBlock()을 호출하여 문장 끝 불필요한 빈 줄 생성 완전 차단
        #    비트리 일반 라인(pip 출력 등)은 예산 폭을 넘기면 여기서 wrap한다 —
        #    NoWrap 콘솔에서 화면 초과분이 가로로 흘러버리는 것을 방지.
        #    [리플로우] 렌더 시점 예산으로 msg를 잘라서 그린다 (원본은 버퍼 보존).
        inserted = self._insert_lines(
            cursor, clean_msg, is_status, is_error, fg_color, bool(no_wrap), verdict,
            bool(verbatim), row_ids, spans, media_ref, line_spans, component_id,
        )

        # 4. 블록 수 기록 — wrap 포함 실제 삽입 블록 수.
        #    [BUG-23] last_log_was_status는 여기서 설정하지 않는다. 파생
        #    속성이라 _buffer[-1].is_status에서 자동으로 읽힌다.
        self.last_status_block_count = max(1, inserted)

        # 5. 바닥 여백 상시 유지 — 마지막 로그와 콘솔 바닥 사이 2줄 간격
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._add_tail_padding(cursor)

        self.te.moveCursor(QTextCursor.MoveOperation.End)
        sb = self.te.verticalScrollBar()
        # [U26] 스티키 — 붙어 있었으면 바닥으로, 올라가 있었으면 제자리.
        sb.setValue(sb.maximum() if _stick else min(_saved0, sb.maximum()))

    def insert_after_component(self, anchor_id: str, msg, is_status=False, is_error=False,
                             fg_color=None, no_wrap=False,
                             component_id: str | None = None, is_progress: bool = False,
                             verdict: dict | None = None, verbatim: bool = False,
                             row_ids: list | None = None, spans=None, media_ref: str | None = None,
                             line_spans: list | None = None) -> bool:
        """앵커 줄 바로 아래에 블록 삽입 — 포맷 선택기 카드 앵커용.

        append와 같은 항목 dict를 버퍼의 앵커 뒤에 끼우고 reflow로
        다시 그린다 (문서 직접 수술 없음 — 버퍼가 진실). 진행줄 인덱스는
        재주사로 맞춘다. 앵커가 없거나 버퍼가 가득 차면 False를 돌려
        호출부가 append 폴백을 타게 한다.
        """
        try:
            if not anchor_id:
                return False
            idx = None
            for i, e in enumerate(self._buffer):
                if e.get("component_id") == anchor_id:
                    idx = i
            if idx is None:
                return False
            clean_msg = str(msg)
            entry = {
                "msg": clean_msg, "is_status": bool(is_status),
                "is_error": bool(is_error), "fg_color": fg_color,
                "no_wrap": bool(no_wrap), "component_id": component_id,
                "is_progress": bool(is_progress),
                "verdict": dict(verdict) if verdict else None,
                "verbatim": bool(verbatim),
                "row_ids": list(row_ids) if row_ids is not None else None,
                "spans": list(spans) if spans is not None else None,
                "line_spans": list(line_spans) if line_spans is not None else None,
                "media_ref": media_ref,
            }
            try:
                self._buffer.insert(idx + 1, entry)
            except IndexError:  # 가득 찬 deque는 append 폴백
                return False
            self._rebuild_progress_index()
            self.reflow()
            return True
        except Exception:  # noqa: BLE001 — 삽입 실패는 append 폴백
            return False
    def replace_component(self, component_id: str, msg: str, *, is_error: bool = False,
                            spans=None, line_spans=None) -> bool:
        """제자리 갱신형 컴포넌트 로그를 새 메시지로 교체한다."""
        for entry in self._buffer:
            if entry.get("component_id") == component_id:
                old_msg = entry.get("msg")
                entry["msg"] = str(msg)
                entry["is_error"] = is_error
                if spans is not None:
                    entry["spans"] = list(spans)
                if line_spans is not None:
                    entry["line_spans"] = list(line_spans)
                if not self._surgical_replace(component_id, entry, old_msg):
                    self.reflow()
                return True
        return False

    def scroll_to_row(self, row_id) -> bool:
        """행 번호 블록이 뷰포트 밖에 있으면 최소 이동으로 노출시킨다.

        [U25] 키보드 선택이 화면 밖으로 나가도 스크롤이 안 따라오던 수리.
        안에 있으면 손대지 않는다. pick 표 행(`row_index` 표시 블록) 전용 —
        같은 번호가 여럿이면 가장 마지막(최신) 블록을 쓴다.
        """
        if row_id is None:
            return False
        try:
            doc = self.te.document()
            target = None
            blk = doc.begin()
            while blk.isValid():
                ud = blk.userData()
                if (getattr(ud, "verbatim", False)
                        and getattr(ud, "row_index", None) == row_id):
                    target = blk
                blk = blk.next()
            if target is None:
                return False
            layout = doc.documentLayout()
            sb = self.te.verticalScrollBar()
            rect = layout.blockBoundingRect(target)
            top = rect.top() - sb.value()
            bottom = rect.bottom() - sb.value()
            vh = self.te.viewport().height()
            if vh <= 0:
                return False
            margin = max(1, int(rect.height()))
            if top < 0:
                sb.setValue(max(0, int(sb.value() + top - margin)))
                return True
            if bottom > vh:
                sb.setValue(sb.value() + int(bottom - vh + margin))
                return True
            return False
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    def scroll_row_to_top(self, row_id, context_lines: int = 3) -> bool:
        """지정 행을 뷰포트 상단에 고정 — 피커 오픈용 (#1부터 보기).

        scroll_to_row(최소 이동)와 달리 이미 화면에 보여도 상단으로
        당긴다. 표 머리말이 함께 보이게 context_lines만큼 위에서 잡고
        문서 상단에서는 0에 클램프한다. 레이아웃 미완(null rect)이면
        False — 호출부가 지연 재시도한다.
        """
        if row_id is None:
            return False
        try:
            doc = self.te.document()
            target = None
            blk = doc.begin()
            while blk.isValid():
                ud = blk.userData()
                if (getattr(ud, "verbatim", False)
                        and getattr(ud, "row_index", None) == row_id):
                    target = blk
                blk = blk.next()
            if target is None:
                return False
            layout = doc.documentLayout()
            sb = self.te.verticalScrollBar()
            rect = layout.blockBoundingRect(target)
            if rect.isNull() or rect.height() <= 0:
                return False
            vh = self.te.viewport().height()
            if vh <= 0:
                return False
            above = max(0, int(context_lines or 0)) * rect.height()
            sb.setValue(max(0, int(rect.top() - above)))
            return True
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    def scroll_component_to_top(self, component_id: str | None) -> bool:
        """카드 L1 블록을 뷰포트 상단에 고정 — 피커 오픈용 (카드부터 보기).

        같은 component_id면 가장 마지막(최신) 블록을 쓴다.
        해당 블록이 없거나 레이아웃 미완이면 False.
        """
        if not component_id:
            return False
        try:
            doc = self.te.document()
            target = None
            blk = doc.begin()
            while blk.isValid():
                ud = blk.userData()
                if (isinstance(ud, _MediaRef)
                        and ud.component_id == component_id):
                    target = blk
                blk = blk.next()
            if target is None:
                return False
            rect = doc.documentLayout().blockBoundingRect(target)
            if rect.isNull() or rect.height() <= 0:
                return False
            vh = self.te.viewport().height()
            if vh <= 0:
                return False
            sb = self.te.verticalScrollBar()
            sb.setValue(max(0, int(rect.top())))
            return True
        except Exception:  # noqa: BLE001 — 스크롤 실패가 선택을 막지 않음
            return False

    def add_task_separator(self):
        """새 작업 큐가 시작될 때 **개행 1줄**(insertBlock)을 삽입한다.

        [v3.12.7 정정] 이전 docstring은 "1줄 여백"이었으나 실제 메커니즘은
        `QTextCursor.insertBlock()` 1회 = **개행 한 줄**이다. "여백"으로 읽히면
        tail padding(TAIL_PADDING_BLOCKS)과 혼동되므로 용어를 개행으로 통일한다.

        [호출 계약] 어떤 경우든 새 큐가 시작되면 1회 호출한다 —
        미디어가 같아도, 다운로드가 끝난 뒤에도, 오류로 끝났어도,
        분석만 하고 다운로드하지 않았어도 동일하다. 판별 로직으로 가드하지 않는다.

        - 버퍼가 비어있으면(문서 시작 전) 무시.
        - 직전 버퍼 항목이 이미 구분자면 중복 추가하지 않는다(멱등).

        [A안 v3.12.8] separator 뒤에는 tail padding을 다시 깐다지 않는다.
        separator는 "개행 1줄"이 정확히 1줄이어야 한다(규칙 §12-43).
        예전에는 insertBlock()로 개행한 뒤 _add_tail_padding()으로 2줄을 더 깔고,
        _pending_blank로 다음 append가 1줄을 더 살려. 결과적으로 separator 자리에
        빈 줄 3줄이 쌓여 "두 줄처럼" 보였다. 곧바로 다음 로그가 붙을 자리이므로
        여백은 필요 없다 — 다음 append()가 정상적으로 다시 깐다.
        """
        if not self._buffer:
            return
        if self._buffer and self._buffer[-1].get("is_separator"):
            self._pending_blank = True
            return

        # [v3.13.0 BUG-25] 여기서 **판정하지 않는다.** 호출부(분석 기동 신호)가
        # 한 번만 부르고, 여기서는 중복 금지만 본다 — 그것도 버퍼 구조에서 나온다.
        # 이전의 `if self.last_log_was_status: return` 게이트는 개행 여부를
        # '로그가 몇 줄이냐'에 달랐고, ANAL 결과가 2줄(재생목록)이면 개행이
        # 사라졌다(§12-43·§12-48).

        self._buffer.append({
            "msg": "",
            "is_status": False,
            "is_error": False,
            "fg_color": None,
            "no_wrap": True,
            "component_id": None,
            "is_progress": False,
            "is_separator": True,
        })
        doc = self.te.document()
        if not doc.isEmpty():
            self._strip_tail_padding()
            cursor = self.te.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            # [v3.13.0 BUG-22] 살아있는 상태 줄은 여기서 지우지 **않는다**.
            # 위에서 이미 return했으므로 직전 로그는 일반 줄이고, 여기 오는
            # 동안 상태 줄이 새로 생기지는 않는다. 개행 1줄만 넣는다.
            #   [_add_tail_padding 호출하지 않음] separator는 정확히 1줄이어야
            #   한다(규칙 §12-43). 여백은 다음 append()가 다시 깐다.
            #   [_pending_blank] 다음 append()의 _strip_tail_padding이 이
            #   개행을 지우지 않도록 1줄을 보존해야 한다.
            cursor.insertBlock()
            self._pending_blank = True

    def detach_batch_slots(self) -> list:
        """이전 배치의 진행 슬롯을 역사로 굳힌다 (추적 해제 + is_progress=False).

        [바 세대 교체 — 사용자 확정 2026-10-10] 호출은 다운로드 기동
        (`_start_download`)에서 배치 키가 바뀔 때만 한다. 분석
        separator에서는 굳히지 않는다 — 아직 도는 배치가 있으면
        그 틱이 끝으로 새끼줄을 낳고 옛 바가 멈춘 채로 굳는다 (실측).
        Start는 IDLE에서만 되므로 여기 오는 시점에 옛 배치는 끝난
        상태다. 제거가 아니라 굳히기라 옛 바·옛 결론이 증거로 남고,
        다음 시드·틱·결론은 끝에서 새 줄을 만든다. 추적 중인 게
        없으면 no-op. 같은 batch 재시작은 호출 자체를 안 하므로
        같은 슬롯을 0부터 재사용한다.

        [전수 동결] 추적 인덱스 1건만 굳히지 않고 같은 ID의 진행 중
        항목을 전부 굳힌다. 장시간 세션에서 인덱스가 어긋나 있으면
        추적 밖 핫 엔트리가 남아 다음 틱이 옛 블록을 제자리에서
        덮는다 (4번째가 3번째 바를 잡아먹은 실측). 전수 동결 후에는
        rebuild가 되살릴 수 없어 새 틱이 반드시 새 줄을 만든다.

        [세대 접두어] 슬롯 ID는 세대별로 파생(`dl_progress#N`)되므로
        기본 ID 일치뿐 아니라 `#` 접미 파생까지 전부 굳힌다.

        굳힌 ID 목록을 돌려준다 (기동 진단용).
        """
        _detached = []
        for _base in ("dl_progress", "batch-result"):
            if self._progress_lines.pop(_base, None) is not None:
                _detached.append(_base)
            for _suffixed in [k for k in self._progress_lines
                              if k.startswith(_base + "#")]:
                self._progress_lines.pop(_suffixed, None)
                _detached.append(_suffixed)
            for _e in self._buffer:
                _cid = _e.get("component_id") or ""
                if (_cid == _base or _cid.startswith(_base + "#")) \
                        and _e.get("is_progress"):
                    _e["is_progress"] = False
        return _detached

    def drop_trailing_failures(self) -> int:
        """새 분석 기동 시 직전 실패 블록 제거 (P4).

        뒤에서부터 is_error 항목 + 고아 상태줄을 걷고 구분자·일반줄에서 멈춘다.
        이전 분석은 끝난 상태이므로(기동 중 재기동은 run_analysis 가드) 뒤쪽
        상태줄은 죽은 줄이다. 성공 분석은 뒤가 일반 결과줄이라 no-op.
        앞쪽 인덱스는 안 건드리므로 _progress_lines 보존. F12 미러는 별도라 유지.
        반환: 제거 수.
        """
        n = 0
        buf = self._buffer
        while buf:
            last = buf[-1]
            if last.get("is_separator"):
                break
            if last.get("is_error"):
                buf.pop()
                n += 1
                continue
            if last.get("is_status") and not last.get("is_progress"):
                buf.pop()
                n += 1
                continue
            break
        if n:
            self._progress_lines = {
                k: i for k, i in self._progress_lines.items() if i < len(buf)}
            self.reflow()
        return n

    def clear_status_line(self):
        """남아있는 분석 상태 줄을 지운다 (빈 자리는 남긴다).

        [v3.13.0 BUG-24] tail padding을 먼저 걷어야 상태 줄에 닿는다.
        [근본 — 실측]
          append 직후 doc = ['READY', 'analyzing...', '', '']
          clear 후  doc = ['READY', 'analyzing...', '', '']   ← 지워지지 않음
        append()는 5단계에서 tail padding 2줄을 깔기 때문에 **문서 마지막
        블록이 항상 빈 여백**이다. _remove_status_blocks()는 마지막 블록의
        텍스트만 지우므로 여백만 닦고 살아있는 'analyzing...'을 그대로 둔
        채 끝난다. 버퍼는 pop되므로 문서/버퍼가 어긋나고, 재진입한
        'analyzing...'이 그 위에 **새 줄로** 쌓인다(2줄).

        [왜 지금 드러났나] 개행 정책을 '분석 기동 신호'로 통일하는 검증 중
        우연히 발견했다. BUG-22와 별개로 원래 있던 결함이다.

        [해법] 다른 모든 경로(append / remove_last_blocks)와 **같은 순서**를
        따른다 — padding 제거 → 상태 줄 정리 → padding 복원.
        """
        if not self.last_log_was_status:
            return
        self._strip_tail_padding()
        self._remove_status_blocks()
        self._add_tail_padding()
        if self._buffer and self._buffer[-1].get("is_separator"):
            self._pending_blank = True

    def _remove_status_blocks(self):
        """상태 로그 블록을 '빈 홈 블록 1개'로 정리하고 **버퍼에서도 제거한다**.

        블록 경계는 (n-1)개만 병합하고 마지막 블록은 텍스트만 지워 빈 채로
        남긴다. 기존 방식(n회 clear+병합)은 상태 줄의 첫 블록을 직전 블록에
        병합해버려서, 직전 블록이 작업 구분 여백(빈 줄)이면 여백이 먹혔다 —
        '중단 로그 바로 아래에 다음 작업 로그가 붙는' 현상의 원인.

        [v3.13.0 BUG-22] **버퍼도 같이 정리한다.** 문서만 지우면 reflow()
        (창 조절)가 버퍼로 문서를 통째로 재구성하면서 지워진 줄을 되살린다 —
        사용자 화면: READY와 'analyzing...'이 창을 조절하니 튀어나왔다.
        문서와 버퍼는 언제나 같은 내용을 보여야 한다.

        [append()와 같은 규칙] 버퍼의 마지막 엔트리가 문서의 마지막 상태 줄에
        대응한다 — append()가 "직전 상태 줄을 덮어쓴다"고 선언했으므로.

        [BUG-23] 이 함수는 호출자에게 아무 신호도 남기지 않는다. 예전엔
        `_just_removed_status = True`를 여기서 설정해 append()가 '빈 자리가
        생겼다'는 사실을 전달했는데, 그건 **문서가 이미 답을 가진 질문**이었다.
        플래그가 문서와 어긋날 수 있으므로 제거했다 — _open_insertion_point()가
        문서를 직접 읽는다.
        """
        if self._buffer and self._buffer[-1].get("is_status"):
            self._buffer.pop()
        cursor = self.te.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        for _ in range(max(0, self.last_status_block_count - 1)):
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock,
                QTextCursor.MoveMode.KeepAnchor,
            )
            cursor.removeSelectedText()
            if not cursor.atStart():
                cursor.deletePreviousChar()
            cursor.movePosition(QTextCursor.MoveOperation.End)
        # 마지막 남은 상태 블록의 텍스트만 제거 (블록/여백은 유지)
        cursor.movePosition(
            QTextCursor.MoveOperation.StartOfBlock,
            QTextCursor.MoveMode.KeepAnchor,
        )
        cursor.removeSelectedText()

    def _open_insertion_point(self, doc, keep_blank: bool) -> QTextCursor:
        """새 로그를 넣을 커서를 반환한다 (Single-Line In-Place Status).

        [BUG-13] '상태 줄을 덮어쓴 빈 자리'와 '큐 경계 개행'은 둘 다 빈 블록이라
        문서만으로 구분이 안 된다. 상태 줄 자리를 덮으면 'analyzing...'이 결과
        위에 남고, 큐 경계를 덮으면 큐 간 구분이 사라진다. 구분의 진실은
        **버퍼**(separator가 명시 항목)이고 keep_blank가 그 신호다.

        [BUG-23] 예전엔 `_just_removed_status` 플래그로 "방금 지웠다"를
        전달했으나, 그건 **문서가 이미 답을 가진 질문**이었다. 플래그가 진실보다
        오래 살아남아 두 표현이 어긋나는 것이 BUG-22의 재발 원인이었다.
        """
        # [BUG-11] 상태 줄 제거는 문서를 변조하므로 커서를 변조 **후에** 얻는다.
        # 변조 전 커서를 재사용하면 위치가 stale이 되어 잉여 개행이 생긴다.
        cursor = self.te.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if doc.isEmpty():
            return cursor
        # 빈 칸이고 그것이 '지킬 개행'이 아니면 그 자리에 쓴다.
        # 그 외(내용이 있거나, 지킬 개행이거나)는 1줄을 더 연다.
        # [grid-hrule] marked 빈 블록(표 꼬리 공기)은 재사용 금지 —
        # 덮어쓰면 표 run이 깨져 hrule을 잃는다. 새 줄을 연다.
        if not doc.lastBlock().text() and not keep_blank:
            try:
                if getattr(doc.lastBlock().userData(),
                           "verbatim", False) is True:
                    cursor.insertBlock()
                    return cursor
            except Exception:  # noqa: BLE001, S110 — 표식 조회 실패 시 기존 경로
                pass
            return cursor
        cursor.insertBlock()
        return cursor

    @property
    def last_log_was_status(self) -> bool:
        """직전 로그가 덮어쓰기 대상 상태 줄인가 — **파생값**(BUG-23).

        예전엔 boolean 필드였고 5곳이 각자 갱신했다. 그 복사본이 진실
        (_buffer)과 어긋나는 순간이 BUG-22의 세 번의 재발이었다. 이제
        버퍼를 직접 읽으므로 **쓸 수 없고, 어긋날 수 없다.**
        """
        return bool(self._buffer and self._buffer[-1].get("is_status"))

    def reflow(self):
        """창 폭 변경 시 전체 재렌더링 — 버퍼의 원본 로그를 새 예산으로 다시 그린다.

        상태 로그(is_status)는 연속 그룹의 마지막 것만 그려 Single-Line In-Place를
        유지한다. 진행률 라인(is_progress=True)은 모두 보존한다.

        [v3.13.0 BUG-22/23] **상태 변수를 만지지 않는다.** 리플로우는 문서를
        다시 그릴 뿐 로그를 추가/삭제하지 않는다. 그러므로 버퍼는 그대로이고
        last_log_was_status는 파생 속성이라 자동으로 옛 값을 유지한다.
        예전의 재계산/무조건 리셋은 전부 "진실을 다시 써서 어긋나게 만든" 코드였고
        그 탓에 리플로우 한 번으로 덮어쓴 상태 줄이 되살아났다(창을 조절하니
        READY와 'analyzing...'이 튀어나옴).
        """
        buf = self._buffer
        if not buf:
            return
        # [U25] 재조판은 제자리 — 스크롤 위치 보존. picker 이동·창 조절마다
        # 바닥으로 끌려내려가던 범인. 새 로그의 하단 점프는 append()가 담당.
        _sb = self.te.verticalScrollBar()
        _saved = _sb.value()
        self.te.clear()
        entries = self._collapse_status_runs(buf)
        self.last_status_block_count = 1
        self._pending_blank = bool(buf and buf[-1].get("is_separator"))

        doc = self.te.document()
        cursor = self.te.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        for idx, e in enumerate(entries):
            if idx > 0 or not doc.isEmpty():
                cursor.insertBlock()
            self._render_entry(cursor, e)

        # 바닥 여백 상시 유지
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._add_tail_padding(cursor)

        self.te.moveCursor(QTextCursor.MoveOperation.End)
        sb = self.te.verticalScrollBar()
        sb.setValue(min(_saved, sb.maximum()))

    def _collapse_status_runs(self, buf):
        """연속 상태 줄 그룹을 '마지막 것만' 남긴다 — Single-Line In-Place의 SSOT.

        [v3.13.0 BUG-22] 이 규칙을 reflow()만 갖고 있었다. 그 결과 두 표현이
        어긋났다:
          append()  → 문서에서만 상태 줄을 지운다(_remove_status_blocks)
          reflow()  → 버퍼를 통째로 다시 그리면서 '연속 중 마지막'을 남긴다
        창을 조절하면 reflow()가 발화해 버퍼 기준의 결과가 화면에 나타나고,
        이미 덮어써져消えた 'analyzing...'이 되살아났다(사용자 화면).

        [해법] 한 곳에서 계산하고 두 경로가 공유한다. 문서와 버퍼는
        언제나 같은 내용을 보여야 한다.
        """
        entries = []
        i = 0
        while i < len(buf):
            e = buf[i]
            if e.get("is_separator"):
                entries.append(e)
                i += 1
            elif e.get("is_status"):
                j = i
                while j + 1 < len(buf) and buf[j + 1].get("is_status"):
                    j += 1
                entries.append(buf[j])
                i = j + 1
            else:
                # 진행률 라인(is_progress)도 여기에 포함된다 — 전부 보존.
                entries.append(e)
                i += 1
        return entries

    def count_blocks_back_to(self, target_line: str) -> int:
        """직전 분석 결과가 차지한 전체 블록 수(뒤쪽 큐 경계 포함)를 센다.

        [BUG-17] 철회 대상은 '마지막 append의 블록 수'가 아니다. stop_analysis_anim은
        제목·[public]·포맷 3줄을 찍는데 last_status_block_count는 마지막 append의
        값(=1)이라 1줄만 철회되고 2줄이 화면에 남았다(사용자 화면: Rick Astley
        결과 중복).

        계산: 기준 라인의 위치를 찾고, 그 바로 앞의 **큐 경계(separator)**까지
        거슬러 올라간다. 그 사이의 블록 + 뒤에 붙은 separator가 철회 대상이다.
        뒤쪽 separator까지 포함하는 이유는, 분석 결과 뒤의 경계는 옛 결과와
        같은 큐에 속하므로 함께 치워야 새 'analyzing' 줄이 이전 큐 경계
        자리에 정확히 놓이기 때문이다.
        """
        entries = list(self._buffer)
        target = str(target_line).strip()
        tidx = None
        for i, entry in enumerate(entries):
            if entry.get("is_separator"):
                continue
            if str(entry.get("msg") or "").strip() == target:
                tidx = i
        if tidx is None:
            return 1
        start = tidx
        while start > 0 and not entries[start - 1].get("is_separator"):
            start -= 1
        return len(entries) - start

    def remove_last_blocks(self, count):
        """마지막 count개 블록을 흔적 없이 제거 (분석 결과 블록 철회용).

        _remove_status_blocks가 '빈 홈'을 남기는 것과 달리 블록 경계까지
        완전히 삭제한다 — '없었던 일'로 만드는 것이 목적. 문서 첫 블록
        (초기 안내문)은 항상 남긴다.
        """
        doc = self.te.document()
        if count <= 0 or doc.isEmpty():
            return
        # [v3.13.0 BUG-16] 큐 경계 개행(separator)은 철회 대상이 아니다.
        # keep_one=self._pending_blank — add_task_separator가 세운 개행은
        # "아직 소비되지 않은 큐 경계"이므로, 결과 블록 철회 중에도 살아남아야
        # 한다. 같은 URL 재분석 시 다음 'analyzing ...' 앞에 개행이 사라지는
        # 증상이 여기서 났다.
        self._strip_tail_padding(keep_one=self._pending_blank)
        count = min(count, doc.blockCount() - 1)
        if count <= 0:
            return
        cursor = self.te.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        for _ in range(count):
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock,
                QTextCursor.MoveMode.KeepAnchor,
            )
            cursor.removeSelectedText()
            if not cursor.atStart():
                cursor.deletePreviousChar()
            cursor.movePosition(QTextCursor.MoveOperation.End)
        # [v3.13.0 BUG-17] 버퍼도 같은 수만큼 정리한다.
        #
        # [근본] 문서만 지우고 _buffer는 그대로 두면 두 표현이 어긋난다.
        # reflow()(창 폭 변경)는 _buffer로 문서를 통째로 재구성하므로,
        # 철회한 분석 결과가 리플로우 때 되살아난다. 화면과 버퍼는 언제나
        # 같은 내용을 보여야 한다.
        for _ in range(min(count, len(self._buffer))):
            self._buffer.pop()
        self._add_tail_padding()
        if self._buffer and self._buffer[-1].get("is_separator"):
            self._pending_blank = True

    def _strip_tail_padding(self, keep_one=False):
        """문서 끝의 여백용 빈 블록을 제거한다 (내용 블록이 마지막이 되도록).

        첫 블록은 어떤 경우에도 남긴다 — 문서 전체가 빈 블록뿐일 때는
        그 상태를 유지해야 QTextEdit '빈 문서' 판정(isEmpty)이 유효하기 때문.
        keep_one=True면 내용 블록 바로 뒤의 빈 블록 한 개는 남긴다 —
        작업 종료 시 보증된 여백(add_task_separator)이다.
        """
        doc = self.te.document()
        while doc.blockCount() > 1:
            b = doc.lastBlock()
            if b.text():
                break
            # [grid-hrule] 여백이 아닌 빈 블록은 지우지 않는다.
            # 텍스트 비어있음만 보고 지우면 표 꼬리 공기(verbatim 빈 블록)가
            # 잘려 `_matched_picker_run`이 geometry와 불일치해 hrule을 잃는다.
            # merge 경합도 함께 막는다 — 빈 블록 삭제는 아래 블록과의 merge라,
            # 아래가 marked(verbatim 표식 등)면 그 표식까지 죽는다 (실측).
            # 텍스트 블록 아래로의 merge는 표식을 살린다 (실측: _MediaRef 유지).
            try:
                if getattr(b.userData(), "verbatim", False) is True:
                    break
                _prev = b.previous()
                if _prev.isValid() and not _prev.text():
                    _pu = _prev.userData()
                    if _pu is not None and getattr(
                            _pu, "verbatim", False) is True:
                        break
            except Exception:  # noqa: BLE001, S110 — 표식 조회 실패 시 기존 경로
                pass
            cursor = self.te.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.movePosition(
                QTextCursor.MoveOperation.StartOfBlock,
                QTextCursor.MoveMode.KeepAnchor,
            )
            cursor.removeSelectedText()
            if not cursor.atStart():
                cursor.deletePreviousChar()
        # keep_one — 마지막 내용 블록 바로 뒤 of 빈 블록 '한 개'를 보증한다.
        # (strip은 문서 앞쪽 크기와 무관하게 전부 걷으므로, 보증은 재삽입으로)
        if keep_one and not doc.isEmpty():
            b = doc.lastBlock()
            if b.text():
                cursor = self.te.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.End)
                cursor.insertBlock()

    def _add_tail_padding(self, cursor=None):
        """콘솔 바닥에 2줄 여백을 깐다 — 마지막 로그가 테두리에 붙지 않게.

        QSS padding-bottom(정적 여백)과 달리 문서 블록이라 스크롤 범위에
        포함되며, 새 로그 삽입 직전 _strip_tail_padding으로 걷어낸다.
        """
        if cursor is None:
            cursor = self.te.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
        for _ in range(TAIL_PADDING_BLOCKS):
            cursor.insertBlock()

    def last_content_block_text(self):
        """바닥 여백 빈 블록을 건너뛴 마지막 내용 블록의 텍스트.

        setHtml 산출 블록은 줄구분자(U+2028)·공백 꼬리를 가질 수 있어
        toPlainText 기반 문자열과 비교 가능하도록 잘라낸다.
        """
        b = self.te.document().lastBlock()
        while b.isValid() and not b.text():
            b = b.previous()
        return b.text().rstrip("\u2028 \t") if b.isValid() else ""

TAIL_PADDING_BLOCKS = 2  # 콘솔 바닥에 상시 유지하는 여백 빈 블록 수
# TUI_HEADER_CHARS / TUI_COLUMN_GAP 은 파일 상단에서 정의한다(클래스보다
# 먼저 평가돼야 하므로). v3.13.0 BUG-7 참조.


def update_tree_budget(text_edit):
    """콘솔 뷰포트 폭을 글자 폭으로 나눠 트리 줄바꿈 예산을 동적 갱신한다.

    상한(100)을 두지 않는다 — 창을 가로로 늘리면 잘려 보이던 로그가
    유연하게 펼쳐진다. 초과분은 format_log_line의 '…' 절단이 처리한다.
    """
    from minint.foundation.diagnostics import log_emitter_service as log_emitter
    char_w = text_edit.fontMetrics().horizontalAdvance(" ")
    if char_w > 0:
        # document margin(8px × 2) + QSS 프레임 여백을 제외한 실제 텍스트 폭
        cols = (text_edit.viewport().width() - 16) // char_w
        log_emitter.TREE_TOTAL_WIDTH = max(40, int(cols))
