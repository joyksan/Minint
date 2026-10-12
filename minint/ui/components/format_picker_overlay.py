# minint/ui/components/format_picker_overlay.py
"""[v4.0.0] 수동 포맷 선택 상태 컨트롤러 (Console Lifecycle Controller).

픽셀 렌더링 오버레이 위젯을 제거하고, 콘솔 버퍼에 포맷 선택 표를
문자열로 적재/갱신하는 컨트롤러로 축소한다.

[v4.0.0][12] Task 4 설계 계약:
- QWidget 상속 제거 -> QObject 기반 상태 머신
- `format_picker_lines()`로 생성된 문자열 블록을 콘솔에 `component_id`로 제자리 치환
- 위젯 트리(`QListWidget`, `QLabel`, `QFrame`, `QVBoxLayout`, `QHBoxLayout`) 완전 제거
- `setGeometry()`, `raise_()`, `show()`, `paintEvent()` 등 렌더링 경로 0건
- `format_confirmed(str, str)` / `format_cancelled()` 시그니처 100% 유지
"""

from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from minint.core.media import format_picker_lines

# 표식 태그 SSOT
TAG_BEST = "[BEST]"
TAG_COMPAT = "[COMPAT]"


@dataclass(frozen=True)
class FormatRow:
    """포맷 한 행의 순수 데이터 (조판 소유).

    Qt 위젯을 알지 않는다. `id` 는 확정 시 MainWindow로 방출되는 값이며,
    나머지 필드는 모두 **표시용으로 정규화된 문자열**이다.
    """

    id: str
    res: str = "-"
    fps: str = "-"
    codec: str = "-"
    ext: str = "-"
    bitrate: str = "-"
    # [2026-10-10] 표 ASR열 값 — `48kHz` / `44.1kHz` / `-`. EXT는 표에서
    # 폐지됐으나 필드는 유지한다 (결합표·매칭 등 ext 참조처가 살아있음).
    asr: str = "-"
    tag: str = ""
    is_fallback: bool = False
    # [U12] 결합형(V+A) 포맷용 — 일반 영상은 vcodec만 있고 acodec이
    # "none"이지만, 치지직 HLS/MP4는 한 행에 둘 다 있다. 분리 표시를
    # 하면 오디오열이 `auto` 빈 껍데기가 되므로, 행이 둘 다 기억한다.
    acodec: str = "-"
    proto: str = "-"

    def video_cells(self) -> tuple:
        """비디오 컬럼 셀 (ID, RES, FPS, BITRATE, CODEC)."""
        return (self.id, self.res, self.fps, self.bitrate, self.codec)

    def audio_cells(self) -> tuple:
        """오디오 컬럼 셀 (ID, BITRATE, CODEC, ASR)."""
        return (self.id, self.bitrate, self.codec, self.asr)

    def combined_cells(self) -> tuple:
        """결합형 단일표 셀 (ID, EXT, RES, FPS, TBR, PROTO, VCODEC, ACODEC).

        열 순서는 `yt-dlp -F`와 같다 — 사용자가 CLI와 대조할 수 있게.
        """
        return (self.id, self.ext, self.res, self.fps,
                self.bitrate, self.proto, self.codec, self.acodec)


def _bitrate_text(value) -> str:
    """비트레이트를 표시 문자열로 정규화 (기존 `_populate_data` 규칙 이관)."""
    try:
        br = int(value or 0)
    except (TypeError, ValueError):
        return "-"
    if br <= 0:
        return "-"
    if br >= 1000:
        return f"{br / 1000:.1f}M"
    return f"{br}k"


def _audio_bitrate_text(value) -> str:
    """오디오 비트레이트 표시 문자열 (k 단위 유지 규칙 이관)."""
    try:
        br = int(value or 0)
    except (TypeError, ValueError):
        return "-"
    if br <= 0:
        return "-"
    if br >= 1000:
        return f"{round(br / 1000)}k"
    return f"{br}k"


def normalize_video_formats(v_list) -> list:
    """yt-dlp 비디오 포맷 dict -> `FormatRow` 리스트.

    빈 입력 시 `id == "none"` fallback 행을 반환한다. 원본 dict는 수정하지 않는다.
    스토리보드(`sb0`, mhtml — 다운로드 불가)는 표에서 제외한다 (D1).
    """
    rows = []
    for idx, f in enumerate(v_list or []):
        f = f or {}
        if str(f.get("format_note") or "") == "storyboard" or str(f.get("ext") or "") == "mhtml":
            continue
        fid = str(f.get("format_id") or f.get("id") or "?")
        height = int(f.get("height") or 0)
        fps = f.get("fps") or 0
        try:
            fps_str = str(round(float(fps))) if fps else "-"
        except (TypeError, ValueError):
            fps_str = "-"
        vcodec = normalize_video_codec(f.get("vcodec"))
        ext = str(f.get("ext") or "mp4")
        tag = TAG_BEST if idx == 0 else (TAG_COMPAT if vcodec == "H264" else "")
        rows.append(
            FormatRow(
                id=fid,
                res=f"{height}p" if height else "audio",
                fps=fps_str,
                codec=vcodec,
                ext=ext,
                bitrate=_bitrate_text(f.get("tbr") or f.get("bitrate") or 0),
                tag=tag,
                # [U12] 결합형이면 오디오·프로토도 함께 — 분리 표시 때와 달리
                # 버리지 않는다. 일반 영상(acodec none)은 "-"로 남는다.
                acodec=normalize_audio_codec(f.get("acodec") or ""),
                proto=str(f.get("protocol") or f.get("proto") or "-"),
            )
        )
    if not rows:
        rows.append(FormatRow(id="none", res="-", fps="-", codec="-", ext="-",
                              bitrate="-", tag="", is_fallback=True))
    return rows


def normalize_audio_formats(a_list) -> list:
    """yt-dlp 오디오 포맷 dict -> `FormatRow` 리스트.

    빈 입력 시 `id == "auto"` fallback 행을 반환한다. 원본 dict는 수정하지 않는다.
    """
    rows = []
    for idx, f in enumerate(a_list or []):
        f = f or {}
        fid = str(f.get("format_id") or f.get("id") or "?")
        raw_acodec = str(f.get("acodec") or "")
        acodec = normalize_audio_codec(raw_acodec)
        ext = str(f.get("ext") or "m4a")
        is_aac = "AAC" in acodec or "aac" in raw_acodec.lower()
        tag = TAG_BEST if idx == 0 else (TAG_COMPAT if is_aac else "")
        from minint.core.media import picker_asr_text

        rows.append(
            FormatRow(
                id=fid,
                res="-",
                fps="-",
                codec=acodec,
                ext=ext,
                bitrate=_audio_bitrate_text(
                    f.get("abr") or f.get("tbr") or f.get("bitrate") or 0
                ),
                asr=picker_asr_text(f.get("asr")),
                tag=tag,
            )
        )
    if not rows:
        rows.append(FormatRow(id="auto", res="-", fps="-", codec="-", ext="-",
                              bitrate="-", tag="", is_fallback=True))
    return rows


def normalize_video_codec(vcodec: str) -> str:
    """비디오 코덱 정규화 (core.media.short_codec와 동일 로직)."""
    if not vcodec or vcodec.lower() == "none":
        return "-"
    v = vcodec.lower()
    if "av01" in v or "av1" in v:
        return "AV1"
    if "vp09" in v or "vp9" in v:
        return "VP9"
    if "avc" in v or "h264" in v or "h.264" in v:
        return "H264"
    if "hevc" in v or "h265" in v:
        return "H265"
    return vcodec.upper()[:10]


def normalize_audio_codec(acodec: str) -> str:
    """오디오 코덱 정규화 — 카드(`short_codec`)와 동일 표기.

    [U19] 종전 여기만 `mp4a.40.2`→`AAC`로 뭉개 카드(`AAC-LC`)와 어긋났다.
    단일 출처로 위임한다.
    [미상 구분] `none` 문자열(오디오 없음, V-only 행) → `-`,
    미제공(None/`""`, HLS audio-only의 yt-dlp "unknown") → `?`
    (카드·CLI(`cli_format_desc`) 하우스 스타일과 동일).
    """
    from minint.core.media import short_codec

    if acodec is None:
        return "?"
    s = str(acodec).strip()
    if not s:
        return "?"
    if s.lower() == "none":
        return "-"
    return short_codec(acodec)


# geometry SSOT (Task 2)
# 좌표는 모두 정수 픽셀이며, paint와 hit-test가 이 값들을 공유한다.

#: 좌/우 컬럼의 셀 문자 폭 (모노스페이스 기준 슬롯 수)
VIDEO_COL_WIDTHS = (8, 5, 3, 7, 5)   # ID RES FPS BITRATE CODEC
AUDIO_COL_WIDTHS = (8, 7, 5, 5)      # ID BITRATE CODEC ASR
#: 두 컬럼(비디오/오디오) 사이의 세로 구분선 슬롯 간격
COLUMN_GAP_SLOTS = 2
#: 행 높이(px)
ROW_HEIGHT = 18
#: 상단 여백/섹션 간격(px)
PAD_X = 12
PAD_TOP = 10
SECTION_GAP = 10
HEADER_ROW_HEIGHT = 16
TITLE_HEIGHT = 22
ACTIVE_HEIGHT = 24
FOOTER_HEIGHT = 22


@dataclass(frozen=True)
class ColumnSpec:
    """컬럼 하나가 차지하는 칸 목록과 픽셀 구간."""

    title: str
    headers: tuple
    widths: tuple          # 셀 문자 폭
    x: int                 # 첫 셀 x (px)
    char_w: int            # 한 칸 픽셀 폭

    @property
    def cell_count(self) -> int:
        return len(self.widths)

    def cell_x(self, cell: int) -> int:
        """특정 셀의 시작 x 좌표 (px)."""
        return self.x + char_slots_to_px(sum(self.widths[:cell]), self.char_w)

    @property
    def width_px(self) -> int:
        """컬럼 전체 픽셀 폭."""
        return char_slots_to_px(sum(self.widths), self.char_w)

    @property
    def header_text(self) -> str:
        """헤더 행 문자열 (셀 폭에 맞춰 정렬)."""
        return " ".join(
            h.ljust(w) for h, w in zip(self.headers, self.widths)
        )


def char_slots_to_px(slots: int, char_w: int) -> int:
    """문자 슬롯 수를 정수 픽셀로 환산."""
    return int(slots) * int(char_w)


def compute_column_x(video_slots: int, char_w: int) -> tuple:
    """좌(VIDEO) / 우(AUDIO) 컬럼의 시작 x 좌표를 반환한다.

    반환값은 항상 정수 픽셀 2개이며, 입력 순서와 무관하게 결정적이다.
    `char_w` 가 0 이하이면 최소 1px 로 클램프되어 두 컬럼이 겹치지 않는다.
    """
    char_w = max(int(char_w), 1)
    video_x = int(PAD_X)
    audio_x = (
        video_x
        + char_slots_to_px(video_slots, char_w)
        + int(COLUMN_GAP_SLOTS * char_w)
    )
    return (int(video_x), int(audio_x))


def compute_section_specs(char_w: int) -> tuple:
    """비디오/오디오 `ColumnSpec` 쌍을 산출한다.

    헤더와 데이터 행이 **동일한** `ColumnSpec` 를 공유하므로 열 정렬이 보장된다.
    """
    char_w = max(int(char_w), 1)
    video_x, audio_x = compute_column_x(sum(VIDEO_COL_WIDTHS), char_w)
    video = ColumnSpec(
        title="VIDEO FORMATS",
        headers=("ID", "RES", "FPS", "BITRATE", "CODEC"),
        widths=VIDEO_COL_WIDTHS,
        x=video_x,
        char_w=char_w,
    )
    audio = ColumnSpec(
        title="AUDIO FORMATS",
        headers=("ID", "BITRATE", "CODEC", "ASR"),
        widths=AUDIO_COL_WIDTHS,
        x=audio_x,
        char_w=char_w,
    )
    return (video, audio)


def compute_row_y(index: int, char_w: int, n_rows: int) -> int:
    """데이터 `index` 행의 y 좌표(px)를 반환한다.

    `index` 가 범위를 벗어나면 마지막 행으로 클램프된다.
    """
    char_w = max(int(char_w), 1)
    first_row_y = (
        PAD_TOP
        + TITLE_HEIGHT
        + ACTIVE_HEIGHT
        + SECTION_GAP
        + HEADER_ROW_HEIGHT
        + SECTION_GAP
    )
    idx = max(int(index), 0)
    n_rows = max(int(n_rows), 1)
    if idx >= n_rows:
        idx = n_rows - 1
    return int(first_row_y + idx * ROW_HEIGHT)


def compute_body_top(char_w: int) -> int:
    """데이터 행 영역 시작 y(px)."""
    char_w = max(int(char_w), 1)
    return compute_row_y(0, char_w, 1)


def get_row_rect(spec: ColumnSpec, index: int, char_w: int) -> tuple:
    """행 사각형을 `(x, y, w, h)` 정수 튜플로 반환한다."""
    y = compute_row_y(index, char_w, 1000000)
    width = spec.width_px
    if spec.cell_count == len(AUDIO_COL_WIDTHS):
        # 오디오 컬럼은 TAG 를 본문 뒤에 덧붙인다.
        width += char_slots_to_px(1 + len(TAG_BEST), spec.char_w)
    return (int(spec.x), int(y), int(width), int(ROW_HEIGHT))


def hit_test(x: int, y: int, specs: tuple, char_w: int, n_rows: int) -> Optional[tuple]:
    """마우스 좌표 -> `(column, index)` 또는 `None`.

    `column` 은 `"video"` / `"audio"` 문자열이다. 어느 행 사각형에도
    속하지 않으면 `None` 을 반환한다.
    """
    x = int(x)
    y = int(y)
    n_rows = max(int(n_rows), 1)
    top = compute_body_top(char_w)
    if y < top:
        return None
    index = (y - top) // ROW_HEIGHT
    if index >= n_rows:
        return None
    for key, spec in zip(("video", "audio"), specs):
        rx, ry, rw, _rh = get_row_rect(spec, index, char_w)
        if ry != compute_row_y(index, char_w, n_rows):
            continue
        if rx <= x < rx + rw:
            return (key, int(index))
    return None


class FormatPickerController(QObject):
    """포맷 선택 상태 머신 (콘솔 라이프사이클 컨트롤러).

    - 더 이상 QWidget이 아니다
    - 위젯 렌더링 코드 0건
    - `format_picker_lines()`로 문자열 블록 생성
    - selection state: video_index, audio_index, focus_column
    - 키보드/마우스 입력은 MainWindow가 처리, 컨트롤러는 상태만 관리
    """

    format_confirmed = Signal(str, str)
    format_cancelled = Signal()

    COMPONENT_ID = "format-picker-table"

    def __init__(self, v_list: list, a_list: list, parent=None,
                 audio_only: bool = False) -> None:
        super().__init__(parent)
        # [A-2] 오디오 전용 모드 — VIDEO열 없이 AUDIO열만. 비디오는 받지
        # 않으므로 v 행을 들고 있어도 표·선택·확정에서 쓰지 않는다.
        self._audio_only = bool(audio_only)
        self._v_rows = [] if self._audio_only else normalize_video_formats(v_list)
        self._a_rows = normalize_audio_formats(a_list)
        self._video_index = 0
        self._audio_index = 0
        # 단일열이라 포커스는 오디오 고정 — 좌우 이동 없음.
        self._focus_column = "audio" if self._audio_only else "video"  # "video" or "audio"
        self._console = None
        self._parent_widget = None
        # 카드 앵커 — 카드 [fmt]에서 열면 해당 카드 4행 component_id.
        # 있으면 그 아래에 끼우고, 없으면 끝 append (기존 동작).
        self._anchor_component_id: str | None = None
        # 오픈 노출 목표 — 카드 L1 component_id. 있으면 카드 상단을
        # 뷰포트 맨 위에 고정한다. 없으면 표 #1 상단 고정이 폴백이다.
        self._reveal_component_id: str | None = None
        # 픽셀선 기하 스냅샷 재료 — 마지막 렌더의 row_ids (선택 이동에도 유지).
        self._last_row_ids: list | None = None

    # --- 상태 접근자 ---
    @property
    def video_rows(self) -> list:
        return self._v_rows

    @property
    def audio_rows(self) -> list:
        return self._a_rows

    @property
    def video_index(self) -> int:
        return self._video_index

    @video_index.setter
    def video_index(self, value: int):
        self._video_index = max(0, min(value, len(self._v_rows) - 1))

    @property
    def audio_index(self) -> int:
        return self._audio_index

    @audio_index.setter
    def audio_index(self, value: int):
        self._audio_index = max(0, min(value, len(self._a_rows) - 1))

    @property
    def focus_column(self) -> str:
        return self._focus_column

    @focus_column.setter
    def focus_column(self, value: str):
        # [A-2] 단일열이라 포커스 고정 — 좌우 이동 없음.
        if self._audio_only:
            return
        if value in ("video", "audio"):
            self._focus_column = value

    @property
    def is_combined(self) -> bool:
        """결합형 단일표 여부 — 행 데이터로 판정 (core 단일 출처)."""
        from minint.core.media import picker_is_combined

        return picker_is_combined(self._v_rows, self._a_rows)

    @property
    def selected_video_id(self) -> str:
        # [A-2] 오디오 전용은 비디오 선택 없음 — ""는 selector가 무시한다
        # ("none"이면 `none+bestaudio` 오매칭이 되므로 금지).
        if self._audio_only:
            return ""
        return self._v_rows[self._video_index].id if self._v_rows else "none"

    @property
    def selected_audio_id(self) -> str:
        return self._a_rows[self._audio_index].id if self._a_rows else "auto"

    def update_data(self, v_list: list, a_list: list) -> None:
        """새 분석 세대로 표 데이터를 갈아끼운다 — 선택은 처음으로.

        on_analyze_success가 pick 표가 떠 있는 채로 도착했을 때 호출한다.
        옛 표+새 카드의 교차 오염 방지.
        """
        self._v_rows = [] if self._audio_only else normalize_video_formats(v_list)
        self._a_rows = normalize_audio_formats(a_list)
        self._video_index = 0
        self._audio_index = 0
        self._focus_column = "video"
        self.sync_selection()

    def set_console(self, console):
        """콘솔 레퍼런스 설정 (제자리 치환용)."""
        self._console = console

    def set_parent_widget(self, widget):
        """부모 위젯 레퍼런스 (시그럴 연결용)."""
        self._parent_widget = widget

    # --- 문자열 조판 ---
    def build_format_picker_lines(self) -> list:
        """포맷 선택 표 문자열 리스트 생성."""
        return format_picker_lines(
            self._v_rows,
            self._a_rows,
            focus=self._focus_column,
            sel_v=self._video_index,
            sel_a=self._audio_index,
            audio_only=self._audio_only,
        )

    def render_to_console(self):
        """콘솔에 포맷 선택 표 블록 적재 (component_id로 제자리 치환).

        [TUI 전용] 표는 버스로 발행하지 않는다 — F12에 표 덤프가 쌓이지 않는다.
        첫 표시도 직접 삽입한다 (replace-or-append). 줄별 행 번호를 함께 실어
        클릭 매핑에 쓴다.
        """
        if self._console is None:
            return
        from minint.core.media import format_picker_table

        lines, row_ids, line_spans = format_picker_table(
            self._v_rows,
            self._a_rows,
            focus=self._focus_column,
            sel_v=self._video_index,
            sel_a=self._audio_index,
            audio_only=self._audio_only,
        )
        self._last_row_ids = list(row_ids) if row_ids is not None else None
        # 전체 블록을 단일 component_id로 관리
        try:
            replaced = self._console.replace_component(
                self.COMPONENT_ID, "\n".join(lines), line_spans=line_spans)
        except TypeError:
            # 구 콘솔 API — 줄별 spans 없이 교체한다.
            replaced = self._console.replace_component(
                self.COMPONENT_ID, "\n".join(lines))
        if replaced:
            self._follow_selection()
            return
        # [카드 앵커] 카드 [fmt]에서 열면 카드 4행 바로 아래에 끼운다 —
        # 아래 카드들은 밀려나고 덮어쓰지 않는다. 앵커가 없으면 끝 append.
        anchor = getattr(self, "_anchor_component_id", None)
        insert = getattr(self._console, "insert_after_component", None)
        if anchor and callable(insert):
            try:
                if insert(
                    anchor, "\n".join(lines), False, False, None, True,
                    component_id=self.COMPONENT_ID, verbatim=True,
                    row_ids=row_ids, line_spans=line_spans,
                ):
                    self._reveal_from_top()
                    return
            except TypeError:
                pass
        append = getattr(self._console, "append", None)
        if callable(append):
            try:
                append(
                    "\n".join(lines), False, False, None, True,
                    component_id=self.COMPONENT_ID, verbatim=True,
                    row_ids=row_ids, line_spans=line_spans,
                )
            except TypeError:
                # 구 콘솔 API — 표 삽입 불가. 조용히 포기한다.
                pass
        self._reveal_from_top()

    def _reveal_from_top(self) -> None:
        """오픈 직후 상단 고정 — 카드 L1 우선, 없으면 표 #1.

        동기 시도 + 레이아웃 안정 후 1회 재시도 (실기기 하단 고착 수리).
        키보드 이동(제자리 치환 경로)은 _follow_selection 최소 이동을 유지 —
        이 함수는 첫 삽입 때만 탄다.
        """
        try:
            self._reveal_now()
        except Exception:  # noqa: BLE001, S110 — 노출 실패가 렌더를 막지 않음
            pass
        try:
            QTimer.singleShot(0, self._reveal_after_layout)
        except Exception:  # noqa: BLE001, S110 — 예약 실패 무시
            pass

    def _reveal_row(self) -> int:
        """오픈 노출 기준 행 — 현재 선택행 (신규 오픈은 0)."""
        try:
            if self.is_combined or self._focus_column == "video":
                return int(self._video_index)
            return int(self._audio_index)
        except Exception:  # noqa: BLE001 — 판정 실패 시 선두
            return 0

    def _reveal_now(self) -> bool:
        """현 레이아웃으로 1회 고정 시도 — 성공 시 True."""
        try:
            reveal = getattr(self, "_reveal_component_id", None)
            if reveal:
                pin_card = getattr(self._console, "scroll_component_to_top", None)
                if callable(pin_card):
                    return bool(pin_card(reveal))
            pin_row = getattr(self._console, "scroll_row_to_top", None)
            if callable(pin_row):
                return bool(pin_row(self._reveal_row()))
            self._follow_selection()
            return False
        except Exception:  # noqa: BLE001 — 노출 실패 무시
            return False

    def _reveal_after_layout(self) -> None:
        """지연 1회 재고정 — 동기 시점 레이아웃 미완 보정."""
        try:
            if getattr(self, "_console", None) is None:
                return
            self._reveal_now()
        except Exception:  # noqa: BLE001, S110 — 노출 실패 무시
            pass

    def picker_rule_geometry(self) -> dict | None:
        """픽셀선 기하 스냅샷 — 표 행(row_ids).

        paint가 버퍼 블록 run을 찾을 키다. 텍스트를 읽지 않는다.
        미렌더는 None (선 없음).
        """
        row_ids = list(getattr(self, "_last_row_ids", None) or [])
        if not row_ids:
            return None
        return {"row_ids": row_ids}

    def _follow_selection(self) -> None:
        """현재 선택행을 뷰포트에 노출 — 안에 있으면 no-op.

        [U25] 키보드 이동이 화면 밖으로 나가던 수리. 마우스 클릭은 이미
        보이는 행이라 보존된 스크롤 그대로 + 여기도 no-op이다.
        """
        try:
            follow = getattr(self._console, "scroll_to_row", None)
            if not callable(follow):
                return
            if self.is_combined or self._focus_column == "video":
                follow(self._video_index)
            else:
                follow(self._audio_index)
        except Exception:  # noqa: BLE001, S110 — 추적 실패가 렌더를 막지 않음
            pass

    def remove_from_console(self):
        """콘솔에서 포맷 선택 표 블록 제거 — 엔트리ごと 삭제한다."""
        if self._console is None:
            return
        remove = getattr(self._console, "remove_component", None)
        if callable(remove):
            # husk를 남기면 다음 표가 옛 자리에 튀어나온다 (위치 고정 버그).
            remove(self.COMPONENT_ID)
        else:
            # 구 콘솔 API — 빈 문자열 치환으로 숨긴다.
            self._console.replace_component(self.COMPONENT_ID, "")
        # [닫힘 확정] 지연 노출 타이머가 닫힌 뒤 뷰포트를 당기지 않게
        # ([sav] 저장 후 상단 고정 금지). _reveal_after_layout이 본다.
        self._console = None

    # --- 선택 상태 동기화 ---
    def sync_selection(self):
        """선택 상태 변경 시 콘솔 갱신."""
        self.render_to_console()

    # --- 키보드 액션 ---
    def on_tab(self):
        """Tab: 포커스 컬럼 전환 (Qt 선점 시 동작 안 함 — Left/Right 권장)."""
        if self._audio_only or self.is_combined:
            return  # 단일열에는 옮길 열이 없다.
        self._focus_column = "audio" if self._focus_column == "video" else "video"
        self.sync_selection()

    def on_left(self):
        """Left: 비디오 컬럼으로 포커스."""
        if self._audio_only or self.is_combined:
            return
        self._focus_column = "video"
        self.sync_selection()

    def on_right(self):
        """Right: 오디오 컬럼으로 포커스."""
        if self._audio_only or self.is_combined:
            return
        self._focus_column = "audio"
        self.sync_selection()

    def on_backtab(self):
        """Shift+Tab: 포커스 컬럼 역전환."""
        self.on_tab()

    def on_up(self):
        """Up: 현재 포커스 컬럼 인덱스 감소."""
        if self._focus_column == "video":
            self._video_index = max(0, self._video_index - 1)
        else:
            self._audio_index = max(0, self._audio_index - 1)
        self.sync_selection()

    def on_down(self):
        """Down: 현재 포커스 컬럼 인덱스 증가."""
        if self._focus_column == "video":
            self._video_index = min(len(self._v_rows) - 1, self._video_index + 1)
        else:
            self._audio_index = min(len(self._a_rows) - 1, self._audio_index + 1)
        self.sync_selection()

    def on_enter(self):
        """Enter: 선택 확정."""
        self.format_confirmed.emit(self.selected_video_id, self.selected_audio_id)

    def on_escape(self):
        """Escape: 선택 취소."""
        self.format_cancelled.emit()


class EntryPickerController(FormatPickerController):
    """ENTRY 선택 상태 머신 — 플리·채널·txt 항목 체크리스트.

    포맷 표와 달리 다중선택이다: 작업셋(디폴트 전체선택)을 토글로 바꾸고
    Enter는 확정만 한다 (다운로드 아님). ESC는 망각 — 저장은 MainWindow 몫.
    렌더·component_id·추적은 부모 인프라를 그대로 쓴다.
    """

    COMPONENT_ID = "entry-picker-table"

    entry_confirmed = Signal(list)  # 선택된 entry dict 목록
    entry_cancelled = Signal()

    def __init__(self, entries: list, parent=None, checked=None) -> None:
        super().__init__([], [], parent)
        self._entries = list(entries or [])
        try:
            self._disabled = {i for i, e in enumerate(self._entries)
                              if isinstance(e, dict) and bool(e.get("disabled"))}
        except Exception:  # noqa: BLE001 — 판정 실패 시 전부 활성
            self._disabled = set()
        if checked is None:
            # 디폴트 전체선택 — 고정-비활성은 제외한다.
            self._checked = {i for i in range(len(self._entries))
                             if i not in self._disabled}
        else:
            self._checked = {int(i) for i in (checked or [])
                             if 0 <= int(i) < len(self._entries)
                             and int(i) not in self._disabled}
        self._focus_index = 0

    def _enabled(self, idx: int) -> bool:
        """고정-비활성(진행중 live·도달 불가)은 토글 불가."""
        try:
            return int(idx) not in self._disabled
        except Exception:  # noqa: BLE001 — 판정 실패 시 활성
            return True

    # --- 상태 접근자 ---
    @property
    def entries(self) -> list:
        return self._entries

    @property
    def checked(self) -> set[int]:
        return set(self._checked)

    @property
    def focus_index(self) -> int:
        return self._focus_index

    @focus_index.setter
    def focus_index(self, value: int) -> None:
        try:
            v = int(value)
        except Exception:  # noqa: BLE001 — 파손 시 선두
            v = 0
        lo = -1 if self._entries else 0
        self._focus_index = max(lo, min(v, max(len(self._entries) - 1, 0)))

    def selected_entries(self) -> list:
        """확정용 — 체크된 항목만 순서대로."""
        return [self._entries[i] for i in sorted(self._checked)
                if 0 <= i < len(self._entries)]

    # --- 토글 액션 (키·클릭 공용) ---
    def toggle_index(self, idx: int) -> None:
        """해당 행 선택/해제. 범위 밖·"all"·고정-비활성은 무시 (all은 toggle_all)."""
        if isinstance(idx, bool) or not isinstance(idx, int):
            return
        if 0 <= idx < len(self._entries) and self._enabled(idx):
            if idx in self._checked:
                self._checked.discard(idx)
            else:
                self._checked.add(idx)
            self.sync_selection()

    def toggle_all(self) -> None:
        """전체선택 ↔ 전체해제 — 고정-비활성 제외."""
        _all = {i for i in range(len(self._entries)) if i not in self._disabled}
        if self._checked == _all:
            self._checked = set()
        else:
            self._checked = set(_all)
        self.sync_selection()

    # --- 이동·확정 (키보드) ---
    def on_up(self):
        """Up: all행(-1)까지 올라간다."""
        self._focus_index = max(-1 if self._entries else 0, self._focus_index - 1)
        self.sync_selection()

    def on_down(self):
        self._focus_index = min(max(len(self._entries) - 1, 0), self._focus_index + 1)
        self.sync_selection()

    def on_right(self):
        """Right: 포커스 행 선택 — all행이면 전체선택 (멱등). 고정-비활성은 거부."""
        if self._focus_index == -1:
            if self._checked != {i for i in range(len(self._entries))
                                 if i not in self._disabled}:
                self._checked = {i for i in range(len(self._entries))
                                 if i not in self._disabled}
                self.sync_selection()
            return
        if 0 <= self._focus_index < len(self._entries):
            if not self._enabled(self._focus_index):
                return
            self._checked.add(self._focus_index)
            self.sync_selection()

    def on_left(self):
        """Left: 포커스 행 해제 — all행이면 전체해제."""
        if self._focus_index == -1:
            if self._checked:
                self._checked = set()
                self.sync_selection()
            return
        if 0 <= self._focus_index < len(self._entries):
            if not self._enabled(self._focus_index):
                return
            self._checked.discard(self._focus_index)
            self.sync_selection()

    def on_enter(self):
        """Enter: all행이면 전체토글, 아니면 확정만 (다운로드는 Start가)."""
        if self._focus_index == -1:
            self.toggle_all()
            return
        self.entry_confirmed.emit(self.selected_entries())

    def on_escape(self):
        self.entry_cancelled.emit()

    # --- 렌더 ---
    def render_to_console(self):
        if self._console is None:
            return
        from minint.core.media import format_entry_table

        lines, row_ids, line_spans = format_entry_table(
            self._entries, checked=self._checked, focus=self._focus_index)
        self._last_row_ids = list(row_ids) if row_ids is not None else None
        try:
            replaced = self._console.replace_component(
                self.COMPONENT_ID, "\n".join(lines), line_spans=line_spans)
        except TypeError:
            replaced = self._console.replace_component(
                self.COMPONENT_ID, "\n".join(lines))
        if replaced:
            self._follow_selection()
            return
        # [카드 앵커] 배치 [lst]에서 열면 해당 카드 4행 바로 아래에 끼운다 —
        # 카드 상단 고정 노출과 짝. 앵커가 없으면 끝 append.
        anchor = getattr(self, "_anchor_component_id", None)
        insert = getattr(self._console, "insert_after_component", None)
        if anchor and callable(insert):
            try:
                if insert(
                    anchor, "\n".join(lines), False, False, None, True,
                    component_id=self.COMPONENT_ID, verbatim=True,
                    row_ids=row_ids, line_spans=line_spans,
                ):
                    self._reveal_from_top()
                    return
            except TypeError:
                pass
        append = getattr(self._console, "append", None)
        if callable(append):
            try:
                append(
                    "\n".join(lines), False, False, None, True,
                    component_id=self.COMPONENT_ID, verbatim=True,
                    row_ids=row_ids, line_spans=line_spans,
                )
            except TypeError:
                pass
        self._reveal_from_top()

    def _reveal_row(self):
        """오픈 노출 기준 행 — ENTRY 포커스행, all행이면 "all" (신규 오픈은 0)."""
        try:
            if int(self._focus_index) == -1:
                return "all"
            return int(self._focus_index)
        except Exception:  # noqa: BLE001 — 판정 실패 시 선두
            return 0

    def _follow_selection(self) -> None:
        try:
            follow = getattr(self._console, "scroll_to_row", None)
            if callable(follow):
                try:
                    _fi = int(self._focus_index)
                except Exception:  # noqa: BLE001 — 판정 실패 시 선두
                    _fi = 0
                follow("all" if _fi == -1 else _fi)
        except Exception:  # noqa: BLE001, S110 — 추적 실패가 렌더를 막지 않음
            pass


# 백워드 호환성을 위한 별칭 (기존 코드가 FormatPickerOverlay를 import하는 경우)
FormatPickerOverlay = FormatPickerController
