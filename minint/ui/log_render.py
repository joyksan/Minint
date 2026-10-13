"""log_render — 줄 렌더·삽입 믹스인 + 표식·세그먼트 헬퍼 (W-15).

ConciseLogConsole이 상속한다. 버퍼 구조(_buffer 등)는 본체 소유 —
여기는 덕타이핑으로만 본다 (역import 금지).
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QTextBlockUserData, QTextCharFormat

from minint.foundation.diagnostics.log_emitter_service import _flow_lines
from minint.foundation.diagnostics.log_event import TUI_COLUMN_GAP, TUI_HEADER_CHARS
from minint.ui.theme import (
    LOG_COLOR_ACCENT,
    LOG_COLOR_BAR_EMPTY,
    LOG_COLOR_BAR_FILLED,
    LOG_COLOR_BAR_HEAD,
    LOG_COLOR_CARD_ACCENT,
    LOG_COLOR_CARD_DIM,
    LOG_COLOR_CARD_LEAD,
    LOG_COLOR_CARD_RES,
    LOG_COLOR_CARD_SUBTLE,
    LOG_COLOR_CHECK,
    LOG_COLOR_ERROR,
    LOG_COLOR_FORMAT_ID,
    LOG_COLOR_INFO,
    LOG_COLOR_KIND_AUDIOONLY,
    LOG_COLOR_KIND_LIST,
    LOG_COLOR_KIND_LIVE,
    LOG_COLOR_KIND_PLAYLIST,
    LOG_COLOR_KIND_SHORTS,
    LOG_COLOR_KIND_STREAMED,
    LOG_COLOR_STRUCT,
    LOG_COLOR_TAG_BILI,
    LOG_COLOR_TAG_CHZZK,
    LOG_COLOR_TAG_NAVER,
    LOG_COLOR_TAG_SOOP,
    LOG_COLOR_TAG_TIKTOK,
    LOG_COLOR_TAG_TWITCH,
    LOG_COLOR_TAG_YOUTUBE,
    LOG_COLOR_VALUE,
    LOG_COLOR_WARN,
)

RIGHT_PADDING_PX = 20  # 픽셀 기반 절단 시 viewport 우측에 남기는 가독성 여백 (한글 1자 너비)

class _VerbatimMark(QTextBlockUserData):
    """완성 조판 블록 표시 — 그리드 오버레이가 덕타이핑으로 읽는다.

    log_console → tui_grid 직접 import를 만들지 않기 위해 속성 규약만 공유한다:
    `getattr(block.userData(), "verbatim", False)`.
    `row_index`는 pick 표 같은 선택 블록의 행 번호 (None이면 비데이터행).
    """

    verbatim = True

    def __init__(self, row_index: int | None = None,
                 component_id: str | None = None) -> None:
        super().__init__()
        self.row_index = row_index
        # [W-9] 표 블록 귀속 — surgical 치환이 런을 찾는 키.
        # 오버레이는 verbatim/row_index만 읽으므로 무해하다.
        self.component_id = component_id

class _MediaRef(QTextBlockUserData):
    """완료 줄의 클릭 원자 참조 — 파일 경로를 직접 든다 (B2).

    종전엔 렌더 텍스트 부분일치로 경로를 역추출해 동명 파일을 오매칭했다.
    발행자가 아는 경로를 블록에 저장하면 클릭은 조회만 한다.

    [S1] component_id도 함께 든다 — 진행줄 surgical 갱신이 블록을 찾는 키.
    클릭 판독(`_extract_target_path`)은 path 유무만 보므로 무해하다.
    """

    def __init__(self, path: str | None, component_id: str | None = None) -> None:
        super().__init__()
        self.path = path
        self.component_id = component_id

class LogRenderMixin:
    def _render_entry(self, cursor, e: dict, *, mark: bool = True) -> int:
        """버퍼 항목 1건 렌더 — reflow·surgical 공유 단일 출처 (S1).

        mark=False면 verbatim 재표식을 건너뛴다 (surgical 제자리 치환용 —
        기존 표식을 살린다).
        """
        if e.get("is_separator"):
            return 0
        return self._insert_clamped(
            cursor, e["msg"], e.get("is_status", False), e.get("is_error", False),
            e.get("fg_color"), e.get("no_wrap", False), e.get("verdict"),
            bool(e.get("verbatim", False)), e.get("row_ids"), e.get("spans"),
            e.get("media_ref"), e.get("line_spans"), e.get("component_id"),
            mark=mark,
        )

    def _render_clamp(self, line):
        """렌더 시점 절단 — 헤더는 두고 msg만 viewport 우측까지 픽셀 정렬.

        원본(msg 전체)은 _buffer에 보존되고, 이 함수는 화면 표시만
        viewport 픽셀 폭에 맞춰 **오른쪽을** 자른다. 핵심은 display_width
        (east_asian_width 기반 문자 단위 추정)가 아니라 fontMetrics의
        horizontalAdvance로 *실제 픽셀 폭*을 재는 것이다 — Cascadia Mono는
        한글 2칸·latin 1칸이 섞여 있고, 문자 단위 추론만으로는 짤림 위치가
        들쭉날쭉해진다. 픽셀 단위 절단으로 한영 혼용에 무관하게 viewport
        우측에서 일정하게 끝난다.

        [잘리는 건 msg의 오른쪽뿐이다] 헤더는 컬럼 앵커라 절대 자르지 않고,
        잘림 표시 `…`도 **끝**에 붙인다 — 잘린 것이 오른쪽이므로 표시도
        오른쪽에 있어야 화면이 거짓말하지 않는다(→ _truncate_tail).

        우측에는 RIGHT_PADDING_PX 만큼 가독성 여백을 남긴다 — 글자
        가장자리가 프레임에 붙는 것을 막아 위 압박감을 줄인다.
        """
        fm = self.te.fontMetrics()
        viewport_px = self.te.viewport().width()
        if viewport_px <= 0:
            # 위젯이 아직 실측되지 않은 시점(초기화 직후) — 보수적으로 원본 유지
            return line
        # [헤더 경계는 문자 수로 확정한다 — 여기서 하드코딩이 맞다]
        # 헤더는 5+3+5+3+5 = **21자 고정폭**이고 그 값은 core가 단독 소유한다
        # (core/log_event.TUI_HEADER_CHARS). 같은 값이 필요한 곳이 세 군데다:
        #   - core/log_emitter._blank_header() : 헤더를 공백으로 지우되 폭은 유지
        #   - ui/tui_grid.py                  : QPainter가 그리는 세로 열 경계
        #   - 여기                            : 헤더/msg 경계
        # [v4.0.0][13] 타임스탬프 제거 — 종전 11+5+3+5+3+5 = 32자였다.
        # v3.13.0이 구분자 글리프 '│'를 공백 TUI_COLUMN_GAP(3)으로 바꿔서
        # **헤더를 찾을 문자열(" │ ")이 더 이상 존재하지 않는다.** 그래서
        # rpartition(" │ ")은 매칭에 실패하고, 헤더가 msg로 밀려 통째로 잘린다.
        # 헤더는 4컬럼 배치의 앵커이므로 이건 화면 배치 전체가 무너지는 결함이다.
        prefix_end = TUI_HEADER_CHARS + TUI_COLUMN_GAP
        if len(line) <= prefix_end:
            # 헤더만 있는 라인(MSG 없음) — 통째로 자른다
            return _truncate_tail(line, viewport_px - RIGHT_PADDING_PX, fm)
        head = line[:TUI_HEADER_CHARS]
        gap = line[TUI_HEADER_CHARS:prefix_end]
        # 예산은 헤더+구분 슬롯까지의 **실측 폭**으로 뺀다. 헤더가 앵커라
        # msg가 줄어드는 것은 괜찮고, 헤더가 잘리는 것은 안 된다.
        prefix_px = fm.horizontalAdvance(head + gap)
        msg_budget_px = viewport_px - prefix_px - RIGHT_PADDING_PX
        return head + gap + _truncate_tail(line[prefix_end:], msg_budget_px, fm)

    def _insert_clamped(self, cursor, msg, is_status, is_error, fg_color, no_wrap=False,
                        verdict=None, verbatim=False, row_ids=None, spans=None,
                        media_ref: str | None = None, line_spans=None,
                        component_id: str | None = None, mark: bool = True):
        """한 로그(다중 줄 허용)를 렌더 클램프 후 삽입. (삽입 블록 수 반환)

        append와 reflow가 공유하는 유일한 삽입 경로 — 파이프라인 중복 제거.
        no_wrap 플래그를 _flow_lines에 그대로 전달한다.
        [v3.13.0] verdict는 판정 사실이므로 삽입 경로 끝까지 전달한다.
        [verbatim] 완성 조판 블록이면 색·구조 추론을 건너뛰고 중립색으로 찍으며,
        삽입 블록에 표시를 남겨 그리드 오버레이가 건너뛰게 한다.
        [row_ids] 삽입 줄과 1:1 대응하는 행 번호 (pick 표 클릭 매핑용).
        wrap 등으로 개수가 어긋나면 무시한다.
        [line_spans] 줄별 [(텍스트, 역할)] — pick 표 선택 구간 민트용.
        lines와 1:1. 클램프 절단과 어긋나면 그 줄은 중립으로 둔다.
        """
        inserted = 0
        lines = msg.split("\n")
        li = 0
        for idx, raw in enumerate(lines):
            for f_idx, line in enumerate(_flow_lines(raw, no_wrap)):
                if idx > 0 or f_idx > 0:
                    cursor.insertBlock()
                # [B2] 원자 참조는 첫 블록에만 — 완료 줄은 단일 줄이다.
                # [S1] 진행줄 탐색 키도 함께 — surgical 갱신·reflow 동일 태그.
                if (media_ref or component_id) and inserted == 0:
                    try:
                        cursor.block().setUserData(
                            _MediaRef(media_ref, component_id))
                    except Exception:  # noqa: BLE001, S110 — 표시 실패가 렌더를 막지 않음
                        pass
                inserted += 1
                line = self._render_clamp(line)
                seg = (line_spans[li] if line_spans is not None
                       and li < len(line_spans) else None)
                li += 1
                fitted, ell = _fit_spans(seg, line) if seg is not None else (None, False)
                if fitted is not None:
                    # [U18] 줄별 구간 색 — 좌우 선택을 따로 칠한다.
                    for text, color in _spans_to_segments(fitted):
                        self._insert_text(cursor, text, color)
                    if ell:
                        self._insert_text(cursor, "…", LOG_COLOR_VALUE)
                elif verbatim:
                    # [U14] 선택행 민트 — line_spans 없는 구 경로 폴백.
                    color = (LOG_COLOR_ACCENT if line.startswith("> ")
                             else LOG_COLOR_VALUE)
                    self._insert_text(cursor, line, color)
                elif fg_color is not None and spans is None:
                    self._insert_text(cursor, line, fg_color)
                else:
                    for seg_text, color in _line_segments(
                        line, is_error, is_status, verdict, spans
                    ):
                        self._insert_text(cursor, seg_text, color)
        if verbatim and mark:
            rows = list(row_ids) if row_ids is not None else []
            self._mark_verbatim_blocks(cursor, inserted, rows or None,
                                       component_id)
        return inserted

    @staticmethod
    def _mark_verbatim_blocks(cursor, count, row_ids=None, component_id=None):
        """최근 삽입된 블록에 verbatim 표시 — 오버레이가 덕타이핑으로 읽는다."""
        try:
            ids = list(row_ids) if row_ids is not None else []
            if ids and len(ids) != int(count):
                ids = []
            # 커서(마지막 블록)부터 거슬러 올라가므로 뒤에서부터 매칭한다.
            ids = ids[::-1]
            blk = cursor.block()
            for n in range(max(0, int(count))):
                if not blk.isValid():
                    break
                blk.setUserData(_VerbatimMark(ids[n] if ids else None,
                                             component_id))
                blk = blk.previous()
        except Exception:  # noqa: BLE001, S110 — 표시 실패가 렌더를 막지 않음
            pass

    def _insert_text(self, cursor, text, color):
        """텍스트를 본문 폰트 그대로 삽입한다.

        [LAY-4b] 폴백 축소 삭제 — 행 높이는 레이아웃이 소유하므로 글리프를
        줄이지 않는다. 전량 원본 크기 (파일럿 풀사이즈 실측 승인).
        """
        fmt = QTextCharFormat()
        fmt.setFont(self.te.font())
        fmt.setForeground(QColor(color))
        cursor.insertText(text, fmt)

def _truncate_tail(text, budget_px, fm):
    """msg를 **오른쪽에서** 자른다 — 앞(컬럼 앵커)은 절대 자르지 않는다.

    [방향 — 레거시가 맞다] 잘리는 것은 **끝(tail)** 이고 `…`도 **끝**에
    붙는다. 0aff1be가 "시간이 거꾸로 흐르지 않는다"는 이유로 앞자르기를
    도입했지만, 그것은 잘린 방향과 표시 위치가 어긋난 계약이었다.
      1. **컬럼 정렬**: 헤더가 고정폭이라 앞부분이 앵커다. 앞을 자르면
         STAGE/STATUS/SCOPE 열이 밀려 TuiGridOverlay의 세로줄과
         format_tree_item의 콜론 정렬이 깨진다.
      2. **F12가 원문 창고**: 잘린 오른쪽은 §12-47에 따라 F12에서 전량
         읽을 수 있다. TUI 한 줄에 다 담으려 하지 않아도 된다.
    [한계 — 명시] 로그에서 오류 원인은 줄 끝에 온다
    (`ERROR: connection refused at 10.0.0.5:5432`). 오른쪽을 자르면 그 원인은
    TUI에 안 보인다. 이건 방향을 뒤집어 고치는 게 아니라 1줄 규격의 본질적
    한계다 — 중간 생략 표기는 2줄을 요구하고, F12가 그 해법이다.

    [폭 측정] fontMetrics.horizontalAdvance로 **실제 픽셀 폭**을 잰다 —
    한글 2칸/latin 1칸이 섞여 있어 문자 수로 추론하면 짤림 위치가
    들쭉날쭉해진다.

    [v3.13.0 perf] O(N²) → O(N).
      이전 구현은 문자 1개마다 `"".join(out) + ch + "…"`로 문자열을 새로
      만들어 처음부터 다시 재었다(실측 17,884µs). 이제는 글자별 폭을 누적해
      한 번만 훑고(530µs), 힌팅 오차만큼만 뒤에서 되돌린다.
    """
    if budget_px <= 0:
        return ""
    ellipsis_px = fm.horizontalAdvance("…")
    if budget_px <= ellipsis_px:
        return "…"
    # [레거시 대비 개선] 전체가 들어가면 `…` 없이 원문을 그대로 보여준다.
    # 레거시는 매 문자마다 "지금까지 + ch + …"를 재다가 잘리면 잘린 줄에도
    # `…`를 붙였다 — 한 글자도 못 보인 빈_tail에 '잘림'을 표시한 셈이다.
    # 측정을 한 번만 하므로 평상시(대부분의 로그) 비용도 O(1)이다.
    if fm.horizontalAdvance(text) <= budget_px:
        return text

    limit = budget_px - ellipsis_px
    out, w = [], 0
    for ch in text:
        cw = fm.horizontalAdvance(ch)
        if w + cw > limit:
            break
        out.append(ch)
        w += cw
    # [가법 보정] 글자별 폭의 합이 실제 advance와 정확히 같지 않다(힌팅).
    # 실측: 합 567px vs 실제 574px. 초과분만 뒤에서 되돌린다 — 보통 0~2회.
    while out and fm.horizontalAdvance("".join(out) + "…") > budget_px:
        out.pop()
    result = "".join(out)
    return result + "…" if result else "…"


def _dim_hex(hex_color: str, factor: float = 0.5) -> str:
    """동일 hue 톤다운 — 배경 쪽으로 factor만큼 당긴다.

    미체크행 비활성화용. 새 역할 상수를 늘리는 대신 `_dim` 접미사로
    일반화한다. factor 0.5: 흰색→#7B7C7D 가독 유지.
    """
    from minint.ui.theme import BG_CONSOLE

    def _ch(h: str) -> int:
        return int(h, 16)

    r, g, b = _ch(hex_color[1:3]), _ch(hex_color[3:5]), _ch(hex_color[5:7])
    br, bg, bb = _ch(BG_CONSOLE[1:3]), _ch(BG_CONSOLE[3:5]), _ch(BG_CONSOLE[5:7])
    m = lambda c, base: round(base + (c - base) * factor)
    return f"#{m(r, br):02x}{m(g, bg):02x}{m(b, bb):02x}"


def _role_color(role: str) -> str:
    """spans 역할 → 색 매핑 단일 진실 (B5, E4 확장 + 2026-10-09 태그).

    렌더는 의미를 추론하지 않는다 — 역할별 매핑만 투영한다.
    E4 카드 역할: `accent`(불릿·해상도) · `dim`(코덱·BR) · `subtle`(상태).
    `*_dim` 접미사는 동일 hue 톤다운 (미체크행 비활성화용).
    """
    _ROLE_COLORS = {
        "value": LOG_COLOR_VALUE,
        "info": LOG_COLOR_INFO,
        "format_id": LOG_COLOR_FORMAT_ID,
        "check": LOG_COLOR_CHECK,
        "accent": LOG_COLOR_CARD_ACCENT,
        "lead": LOG_COLOR_CARD_LEAD,
        "res": LOG_COLOR_CARD_RES,
        "kind_list": LOG_COLOR_KIND_LIST,
        "dim": LOG_COLOR_CARD_DIM,
        "subtle": LOG_COLOR_CARD_SUBTLE,
        "kind_shorts": LOG_COLOR_KIND_SHORTS,
        "kind_live": LOG_COLOR_KIND_LIVE,
        "kind_streamed": LOG_COLOR_KIND_STREAMED,
        "kind_playlist": LOG_COLOR_KIND_PLAYLIST,
        # [A-1] 오디오 전용 모드 — RES 슬롯 한정 (흰 본문 인접 금지).
        "kind_audioonly": LOG_COLOR_KIND_AUDIOONLY,
        "pick_sel": LOG_COLOR_ACCENT,
        "bar_filled": LOG_COLOR_BAR_FILLED,
        "bar_head": LOG_COLOR_BAR_HEAD,
        "bar_empty": LOG_COLOR_BAR_EMPTY,
        # [2026-10-09] TUI 태그 브랜드 역할 — 태그 토큰에만.
        "tag_youtube": LOG_COLOR_TAG_YOUTUBE,
        "tag_chzzk": LOG_COLOR_TAG_CHZZK,
        "tag_twitch": LOG_COLOR_TAG_TWITCH,
        "tag_tiktok": LOG_COLOR_TAG_TIKTOK,
        "tag_naver": LOG_COLOR_TAG_NAVER,
        "tag_soop": LOG_COLOR_TAG_SOOP,
        "tag_bili": LOG_COLOR_TAG_BILI,
        # [2026-10-09] spans 경로 에러 리매핑용 — msg부는 빨강으로.
        "error": LOG_COLOR_ERROR,
        "warn": LOG_COLOR_WARN,
    }
    if role.endswith("_dim"):
        base = _ROLE_COLORS.get(role[:-4])
        if base is not None:
            return _dim_hex(base)
    return _ROLE_COLORS.get(role, LOG_COLOR_VALUE)


def _spans_to_segments(spans):
    """발행 시점 확정 토큰 → 색 매핑 (B5, E4 확장).

    렌더는 의미를 추론하지 않는다 — 역할별 매핑만 투영한다.
    E4 카드 역할: `accent`(불릿·해상도) · `dim`(코덱·BR) · `subtle`(상태).
    `*_dim` 접미사는 동일 hue 톤다운 (미체크행 비활성화용).
    """
    return [(text, _role_color(role)) for text, role in spans if text]


def _fit_spans(seg, line):
    """spans를 클램프된 줄에 맞춘다 — returns (spans|None, ellipsis?).

    [왜 필요한가] 줄별 spans는 발행 시점 전체 폭으로 조판되지만,
    `_render_clamp`가 뷰포트 예산에서 꼬리를 `…`로 자를 수 있다.
    그대로 두면 줄과 어긋나 색이 통째로 틀어지므로, 보이는 만큼만
    잘라낸다. 끝내 맞지 않으면 None (중립 폴백).
    """
    joined = "".join(t for t, _r in seg)
    if joined == line:
        return seg, False
    if line.endswith("…") and joined.startswith(line[:-1]):
        keep = len(line) - 1
        out, n = [], 0
        for text, role in seg:
            if n + len(text) <= keep:
                out.append((text, role))
                n += len(text)
            else:
                if n < keep:
                    out.append((text[:keep - n], role))
                break
        return out, True
    return None, False


def _line_segments(line, is_error, is_status=False, verdict=None, spans=None):
    """간결 로그 한 줄의 색 위계 — 구조는 딤, 값은 화이트, 상태만 액센트.

    [2026-10-09] spans가 있으면 태그 역할은 유지하고 나머지를 verdict로 덮는다 —
    에러줄도 브랜드 태그는 살리고 msg만 빨강으로 (어디서 났는지 즉시 식별).
    복구줄(degraded/rebuild)은 전행 주황이 덮어쓴다.
    """
    v = verdict or {}
    err = bool(is_error or v.get("is_error") or v.get("blocking"))
    if spans is not None:
        if err:
            out = []
            for text, role in spans:
                if not text:
                    continue
                if str(role).startswith("tag_"):
                    out.append((text, _role_color(role)))
                else:
                    out.append((text, LOG_COLOR_ERROR))
            return out
        if v.get("degraded") or v.get("rebuild"):
            return [(line, LOG_COLOR_WARN)]
        return _spans_to_segments(spans)
    # [v3.13.0] 컬럼 라인 판정을 " │ " → 헤더 고정폭으로 바꿨다(BUG-7).
    # '│'를 공백으로 치환하면서 그 문자열이 사라졌기 때문이다. 헤더는
    # TUI_HEADER_CHARS(21) 폭이라 길이만으로 판정할 수 있다.
    if len(line) > TUI_HEADER_CHARS:
        # [B5] 스펙 줄 ID 강조는 spans 매핑(위 분기)이 소유한다. spans 없이
        # 여기 오면 문자열을 뜯지 않고 중립색으로 둔다(§12-48).
        return _log_line_segments(line, verdict)
    if is_status:
        return [(line, LOG_COLOR_INFO)]
    # [R4] `[v]` 분기 삭제 — 발행자 0건 (grep 실측). 죽은 색 규칙이
    # 새 `[v...` 문자열을 잘못 칠하던 여지를 제거한다.
    if line.startswith(("[+]", "[~]")):
        return [(line, LOG_COLOR_INFO)]
    # [v3.13.0] '✔ ' 규칙 제거 — ✔ 이모지는 Apple Color Emoji로 폴백해
    # 12px TUI 폰트에서 검정으로 뭉개져 보였고(사용자 보고), 이모지가
    # 유발하는 행 높이 부풀림(BUG-7)의 원인 중 하나였다. 발행 측에서 제거.
    if line[:2] in (" ├", " └"):
        head, sep, tail = line.partition(": ")
        if sep:
            return [(head + sep, LOG_COLOR_STRUCT), (tail, LOG_COLOR_VALUE)]
        return [(line[:2], LOG_COLOR_STRUCT), (line[2:], LOG_COLOR_VALUE)]
    if line[:2] in (" │", "  "):
        # 줄기/들여쓰기 2칸만 딤 — 나머지는 전부 값(화이트)
        return [(line[:2], LOG_COLOR_STRUCT), (line[2:], LOG_COLOR_VALUE)]
    return [(line, LOG_COLOR_VALUE)]


def _log_line_segments(line, verdict=None):
    """컬럼 로그 라인의 색상 — 전면 화이트 롤백 (에러/경고만 유지).

    [v3.13.0] **판정은 verdict(발행 플래그)만 본다. 문자열 폴백 제거.**
    종전엔 `status == "FAIL"` / `in ("WARN","ABORT")`를 여기서 파싱했는데,
    그건 완성된 출력 문자열에서 판정을 되읽는 것이라 §12-48이 금지한
    패턴이다 — 표기를 조금만 바꿔도 색이 조용히 틀어진다.

    [_status_field() 삭제] STATUS 슬롯([8:13])을 잘라 태그를 읽던 함수가
    함께 제거됐다. 그 슬롯 자체는 계약이다 — TuiGridOverlay가 그 x좌표에
    세로줄을 그리고 _render_clamp()가 21자로 헤더를 자른다. **위치 계약은
    남기고, 거기서 값을 읽어 판정하던 것만 없앴다.**

    [verdict가 None인 경우] 판정 정보가 이 지점에 오기 전(경량 문자열 경로)
    이다. 그때는 **중립 색으로 두고 태그 문자열로 색을 추정하지 않는다.**
    추정은 "표기가 곧 사실"이라는 가정이고, 바로 그 가정 때문에 F12에
    `build needed`와 `Environment ready`가 연달아 찍혔다.
    """
    v = verdict or {}
    tag = v.get("tag")
    tag_color = _role_color(tag) if tag else LOG_COLOR_VALUE
    head, rest = line[:TUI_HEADER_CHARS], line[TUI_HEADER_CHARS:]
    if v.get("is_error") or v.get("blocking"):
        # [2026-10-09] 에러줄도 브랜드 태그는 유지, msg만 빨강.
        return [(head, tag_color), (rest, LOG_COLOR_ERROR)]
    if v.get("degraded") or v.get("rebuild"):
        return [(line, LOG_COLOR_WARN)]

    # [A-F5] 바 글리프 스캔 폐지 — 바 줄은 spans(bar_*)로 온다.
    # spans 없으면 중립색 (파일명 글리프 오착색 원천 차단).
    if tag:
        return [(head, tag_color), (rest, LOG_COLOR_VALUE)]
    return [(line, LOG_COLOR_VALUE)]
