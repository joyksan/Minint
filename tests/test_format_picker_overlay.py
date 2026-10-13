# tests/test_format_picker_overlay.py
"""FormatPickerController 및 수동 포맷 선택 라이프사이클 단위 테스트.

[v4.0.0][12] Task 4 이후: 위젯 API 대신 상태 모델·문자열 계약·시그널을 검증한다.
"""

from PySide6.QtWidgets import QApplication

from minint.media.variant import variants_from_lists
from minint.ui.components.format_picker_overlay import FormatPickerOverlay


def _ensure_qapp():
    return QApplication.instance() or QApplication([])


def _sample_formats():
    v_list = [
        {
            "format_id": "616",
            "id": "616",
            "height": 1080,
            "fps": 60,
            "tbr": 13000,
            "vcodec": "av01.0.08M.08",
            "ext": "mp4",
        },
        {
            "format_id": "303",
            "id": "303",
            "height": 1080,
            "fps": 60,
            "tbr": 9500,
            "vcodec": "vp09.00.41.08",
            "ext": "webm",
        },
        {
            "format_id": "137",
            "id": "137",
            "height": 1080,
            "fps": 30,
            "tbr": 4200,
            "vcodec": "avc1.640028",
            "ext": "mp4",
        },
    ]
    a_list = [
        {
            "format_id": "251",
            "id": "251",
            "abr": 160,
            "acodec": "opus",
            "ext": "webm",
        },
        {
            "format_id": "140",
            "id": "140",
            "abr": 128,
            "acodec": "mp4a.40.2",
            "ext": "m4a",
        },
    ]
    return v_list, a_list


def _with_pick_ctrl(fake):
    """fake win에 PickController 부착 — unbound MainWindow pick 호출용."""
    from minint.ui.pick_controller import PickController

    fake._pick_ctrl = PickController(fake)
    return fake


def _ctrl_for(v_list, a_list, **kw):
    from minint.media.variant import variants_from_lists

    return FormatPickerOverlay(
        variants=variants_from_lists(v_list, a_list), **kw)


def test_format_picker_controller_init_and_format_lines():
    """컨트롤러 초기화 및 포맷 선택 표 문자열 생성 검증."""
    _ensure_qapp()
    v_list, a_list = _sample_formats()
    ctrl = _ctrl_for(v_list, a_list)

    # 행 모델 검증
    assert len(ctrl.video_rows) == 3
    assert len(ctrl.audio_rows) == 2

    # 비디오 행 검증
    assert ctrl.video_rows[0].id == "616"
    assert ctrl.video_rows[0].res == "1080p"
    assert "AV1" in ctrl.video_rows[0].codec
    assert ctrl.video_rows[0].tag == "[BEST]"

    assert ctrl.video_rows[1].id == "303"
    assert "VP9" in ctrl.video_rows[1].codec
    assert ctrl.video_rows[1].tag == ""

    assert ctrl.video_rows[2].id == "137"
    assert "H264" in ctrl.video_rows[2].codec
    assert ctrl.video_rows[2].tag == "[COMPAT]"

    # 오디오 행 검증
    assert ctrl.audio_rows[0].id == "251"
    assert "OPUS" in ctrl.audio_rows[0].codec
    assert ctrl.audio_rows[0].tag == "[BEST]"

    assert ctrl.audio_rows[1].id == "140"
    assert "AAC" in ctrl.audio_rows[1].codec
    assert ctrl.audio_rows[1].tag == "[COMPAT]"

    # 포맷 선택 표 문자열 생성 검증
    lines = ctrl.build_format_picker_lines()
    assert isinstance(lines, list)
    assert len(lines) > 0
    # 모든 행이 같은 폭
    widths = {len(line) for line in lines}
    assert len(widths) == 1, f"행마다 폭이 다름: {widths}"
    # 구분선 글리프 없음
    assert not any("│" in line for line in lines)
    # 선택 마커는 포커스 측에만 하나
    assert sum(1 for line in lines if line.lstrip().startswith(">")) == 1
    # 포커스 텍스트 표기 폐지
    assert not any("(Focus)" in line for line in lines)


def test_render_to_console_appends_directly_when_no_slot():
    """replace 실패(첫 표시) 시 콘솔에 직접 삽입 — 버스로 발행하지 않는다 (TUI 전용)."""
    from unittest.mock import patch

    _ensure_qapp()
    v_list, a_list = _sample_formats()
    ctrl = _ctrl_for(v_list, a_list)

    class _NoSlotConsole:
        def __init__(self):
            self.appended = []

        def replace_component(self, component_id, msg):
            return False

        def append(self, msg, *a, **k):
            self.appended.append((msg, k))

    console = _NoSlotConsole()
    ctrl.set_console(console)
    with patch(
        "minint.foundation.diagnostics.raw_log_handler.raw", autospec=True
    ) as raw_fn:
        ctrl.render_to_console()
        raw_fn.assert_not_called()
    assert len(console.appended) == 1
    _msg, kwargs = console.appended[0]
    assert kwargs.get("component_id") == ctrl.COMPONENT_ID
    assert kwargs.get("verbatim") is True


def test_remove_component_deletes_entry_for_dynamic_position():
    """husk 제거 — 다음 표가 옛 자리에 튀어나오지 않고 끝에서 새로 난다."""
    _ensure_qapp()
    from minint.ui.log_console import ConciseLogConsole, GridTextEdit

    console = ConciseLogConsole(GridTextEdit())
    console.append("old line", False, False, None, True, component_id="format-picker-table")
    assert console.remove_component("format-picker-table") is True
    assert all(
        e.get("component_id") != "format-picker-table" for e in console._buffer
    )
    assert console.remove_component("format-picker-table") is False


def test_pick_key_handler_forwards_arrows_to_callback():
    """url_input 포커스가 화살표를 삼켜도 핸들러로 간다."""
    _ensure_qapp()
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from minint.ui.components.action_bar import ActionBarWidget

    bar = ActionBarWidget()
    seen = []
    bar.pick_key_handler = lambda key, mods: seen.append(key)
    ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier)
    assert bar.eventFilter(bar.url_input, ev) is True
    assert seen == [Qt.Key.Key_Left]
    bar.pick_key_handler = None
    ev2 = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier)
    assert bar.eventFilter(bar.url_input, ev2) is False


def test_pick_click_selects_row_and_side():
    """클릭 매핑 — 행 번호+좌우로 선택+포커스, 카드 갱신까지."""
    from types import SimpleNamespace

    _ensure_qapp()
    v_list, a_list = _sample_formats()
    ctrl = _ctrl_for(v_list, a_list)

    clicked = {}

    class _FakeBlock:
        def __init__(self, ri):
            self._ud = SimpleNamespace(row_index=ri, verbatim=True)

        def isValid(self):
            return True

        def userData(self):
            return self._ud

    class _FakeCursor:
        def __init__(self, block, pos):
            self._block = block
            self._pos = pos

        def block(self):
            return self._block

        def positionInBlock(self):
            return self._pos

    class _FakeTe:
        def cursorForPosition(self, pos):
            return _FakeCursor(_FakeBlock(clicked["ri"]), clicked["x"])

    import minint.ui.main_window as main_module

    refreshed = []
    fake = SimpleNamespace(
        _format_picker_controller=ctrl,
        console=SimpleNamespace(te=_FakeTe()),
        _platform_of_url=lambda *a: "YT",
        _replace_analysis_stream_spec=lambda v, a, p: refreshed.append((v, a)),
        _refresh_pick_spec=lambda: main_module.MainWindow._refresh_pick_spec(fake),
    )
    fake = _with_pick_ctrl(fake)
    clicked.update(ri=2, x=5)
    assert main_module.MainWindow._on_pick_click(fake, object()) is True
    assert (ctrl.focus_column, ctrl.video_index) == ("video", 2)
    assert refreshed


def test_pick_click_ignores_non_data_and_overflow():
    """데이터행 아니면 클릭 통과, 범위 밖이면 무시."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    _ensure_qapp()
    v_list, a_list = _sample_formats()
    ctrl = _ctrl_for(v_list, a_list)

    class _FakeBlock:
        def __init__(self, ri):
            self._ud = SimpleNamespace(row_index=ri, verbatim=True)

        def isValid(self):
            return True

        def userData(self):
            return self._ud

    class _FakeCursor:
        def __init__(self, block, pos):
            self._block = block
            self._pos = pos

        def block(self):
            return self._block

        def positionInBlock(self):
            return self._pos

    state = {"ri": None, "x": 0}

    class _FakeTe:
        def cursorForPosition(self, pos):
            return _FakeCursor(_FakeBlock(state["ri"]), state["x"])

    fake = SimpleNamespace(
        _format_picker_controller=ctrl,
        console=SimpleNamespace(te=_FakeTe()),
        _platform_of_url=lambda *a: "YT",
        _replace_analysis_stream_spec=lambda v, a, p: None,
        _refresh_pick_spec=lambda: None,
    )
    fake = _with_pick_ctrl(fake)
    state.update(ri=None, x=5)
    assert main_module.MainWindow._on_pick_click(fake, object()) is False
    state.update(ri=9999, x=5)
    assert main_module.MainWindow._on_pick_click(fake, object()) is False


def test_app_wide_filter_routes_keys_regardless_of_focus():
    """포커스 위치 무관 가로채기 — 버튼·콘솔에 있어도 컨트롤러에 닿는다."""
    from types import SimpleNamespace

    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    import minint.ui.main_window as main_module

    _ensure_qapp()
    v_list, a_list = _sample_formats()
    ctrl = _ctrl_for(v_list, a_list)
    refreshed = []
    fake = SimpleNamespace(
        _format_picker_controller=ctrl,
        action_bar=SimpleNamespace(url_input=SimpleNamespace()),
        _platform_of_url=lambda *a: "YT",
        _replace_analysis_stream_spec=lambda v, a, p: refreshed.append((v, a)),
        _refresh_pick_spec=lambda: main_module.MainWindow._refresh_pick_spec(fake),
        _on_pick_key=lambda k, m: main_module.MainWindow._on_pick_key(fake, k, m),
        _pick_active=lambda: main_module.MainWindow._pick_active(fake),
    )
    fake = _with_pick_ctrl(fake)
    other_widget = SimpleNamespace()
    ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
    assert main_module.MainWindow.eventFilter(fake, other_widget, ev) is True
    assert ctrl.focus_column == "audio"
    fake._format_picker_controller = None
    ev2 = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
    assert main_module.MainWindow.eventFilter(fake, other_widget, ev2) is False


def test_format_picker_controller_empty_fallbacks():
    """빈 목록 입력 시 fallback (none/auto) 행이 문자열로 조판되는지 검증."""
    _ensure_qapp()
    ctrl = FormatPickerOverlay(variants=[])

    assert len(ctrl.video_rows) == 1
    assert ctrl.video_rows[0].id == "none"
    assert ctrl.video_rows[0].is_fallback is True

    assert len(ctrl.audio_rows) == 1
    assert ctrl.audio_rows[0].id == "auto"
    assert ctrl.audio_rows[0].is_fallback is True

    # 문자열 생성에도 fallback 반영
    lines = ctrl.build_format_picker_lines()
    assert any("none" in line for line in lines)
    assert any("auto" in line for line in lines)


def test_format_picker_controller_selection_and_signals():
    """선택 상태 변경 및 confirm/cancel 시그널 방출 검증."""
    _ensure_qapp()
    v_list, a_list = _sample_formats()
    ctrl = _ctrl_for(v_list, a_list)

    confirmed = []
    cancelled = []
    ctrl.format_confirmed.connect(lambda v, a: confirmed.append((v, a)))
    ctrl.format_cancelled.connect(lambda: cancelled.append(True))

    # 초기 선택 상태
    assert ctrl.selected_video_id == "616"
    assert ctrl.selected_audio_id == "251"

    # 비디오 2번째 행(303), 오디오 2번째 행(140) 선택
    ctrl.video_index = 1
    ctrl.audio_index = 1

    assert ctrl.selected_video_id == "303"
    assert ctrl.selected_audio_id == "140"

    # 확정 호출
    ctrl.on_enter()
    assert confirmed == [("303", "140")]

    # 취소 호출
    ctrl.on_escape()
    assert cancelled == [True]


def test_format_picker_controller_keyboard_navigation():
    """키보드 액션 메서드( Tab/Up/Down/Enter/Esc ) 검증."""
    _ensure_qapp()
    v_list, a_list = _sample_formats()
    ctrl = _ctrl_for(v_list, a_list)

    confirmed = []
    cancelled = []
    ctrl.format_confirmed.connect(lambda v, a: confirmed.append((v, a)))
    ctrl.format_cancelled.connect(lambda: cancelled.append(True))

    # 초기 상태: video 포커스, 인덱스 0
    assert ctrl.focus_column == "video"
    assert ctrl.video_index == 0
    assert ctrl.audio_index == 0

    # Tab -> audio 포커스로 전환
    ctrl.on_tab()
    assert ctrl.focus_column == "audio"

    # Tab 다시 -> video 포커스로 복귀
    ctrl.on_tab()
    assert ctrl.focus_column == "video"

    # Down -> video 인덱스 증가
    ctrl.on_down()
    assert ctrl.video_index == 1

    # Down -> video 인덱스 증가 (마지막)
    ctrl.on_down()
    assert ctrl.video_index == 2

    # Down -> 경계에서 더 이상 증가 안 함
    ctrl.on_down()
    assert ctrl.video_index == 2

    # Up -> video 인덱스 감소
    ctrl.on_up()
    assert ctrl.video_index == 1

    # Enter -> confirm
    ctrl.on_enter()
    assert confirmed == [("303", "251")]

    # Escape -> cancel
    ctrl.on_escape()
    assert cancelled == [True]


def test_format_picker_is_not_qwidget():
    """FormatPickerController는 QWidget이 아니다 (windowModality 등 없음)."""
    _ensure_qapp()
    ctrl = _ctrl_for(*_sample_formats())

    # QWidget 메서드/속성이 없어야 함
    assert not hasattr(ctrl, "windowModality")
    assert not hasattr(ctrl, "setGeometry")
    assert not hasattr(ctrl, "raise_")
    assert not hasattr(ctrl, "show")
    assert not hasattr(ctrl, "paintEvent")
    assert not hasattr(ctrl, "list_video")
    assert not hasattr(ctrl, "list_audio")
    assert not hasattr(ctrl, "lbl_active")
    assert not hasattr(ctrl, "_current_focus")


def test_pick_key_left_right_switch_focus_and_refresh_spec():
    """url_input 가로채기: 좌우키가 포커스를 바꾸고 카드 2행을 갱신한다."""
    from types import SimpleNamespace

    from PySide6.QtCore import Qt

    import minint.ui.main_window as main_module

    _ensure_qapp()
    v_list, a_list = _sample_formats()
    ctrl = _ctrl_for(v_list, a_list)
    refreshed = []
    fake = SimpleNamespace(
        _format_picker_controller=ctrl,
        _platform_of_url=lambda *a: "YT",
        _replace_analysis_stream_spec=lambda v, a, p: refreshed.append((v, a, p)),
        _refresh_pick_spec=lambda: main_module.MainWindow._refresh_pick_spec(fake),
    )
    fake = _with_pick_ctrl(fake)
    assert ctrl.focus_column == "video"
    main_module.MainWindow._on_pick_key(fake, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
    assert ctrl.focus_column == "audio"
    assert refreshed and refreshed[-1][0] == ctrl.selected_video_id
    main_module.MainWindow._on_pick_key(fake, Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier)
    assert ctrl.focus_column == "video"


def test_refresh_pick_spec_noops_without_controller():
    """컨트롤러 없으면 카드 갱신도 조용히 스킵."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    fake = SimpleNamespace(_format_picker_controller=None)
    fake = _with_pick_ctrl(fake)
    main_module.MainWindow._refresh_pick_spec(fake)


def test_entry_kind_structural_only():
    """ENTRY 종류 — Playlist만 구조 판정(YoutubeTab), 나머지 video."""
    from minint.pipeline.classifier_service import ItemClassifier as IC

    assert IC.classify_entry_kind({"ie_key": "YoutubeTab"}) == "Playlist"
    assert IC.classify_entry_kind({"ie_key": "Youtube"}) == "video"
    assert IC.classify_entry_kind({"url": "https://www.youtube.com/shorts/x"}) == "video"
    assert IC.classify_entry_kind(None) == "video"
    assert IC.classify_entry_kind({}) == "video"


def test_entry_table_contract():
    """ENTRY 표 계약 — 줄/ID/spans 1:1, spans 합=줄, all줄 ID, 디폴트 전체선택."""
    from minint.core.media import format_entry_table

    rows = [
        {"title": "a", "kind": "video", "duration": 99, "url": "u1"},
        {"title": "b", "kind": "Playlist", "duration": None, "url": "u2"},
    ]
    lines, rids, sps = format_entry_table(rows)
    assert len(lines) == len(rids) == len(sps)
    assert rids[3] == "all"
    assert rids.count(0) == 1 and rids.count(1) == 1
    for ln, sp in zip(lines, sps):
        if sp is not None:
            assert "".join(t for t, _ in sp) == ln
    text = "\n".join(lines)
    assert "[•] 01" in text and "[•] 02" in text  # 디폴트 전체선택
    assert "[VIDEO" in text and "[PLAYLIST" in text


def test_entry_table_tiling_with_all_focus():
    """all 포커스(-1)에서도 spans 합=줄 — 마커 텍스트 일치 (흰색 폴백 방지)."""
    from minint.core.media import format_entry_table

    rows = [
        {"title": "a", "kind": "video", "duration": 99, "url": "u1"},
        {"title": "b", "kind": "video", "duration": 99, "url": "u2"},
    ]
    for focus in (-1, 0, 1):
        lines, _rids, sps = format_entry_table(rows, focus=focus)
        for ln, sp in zip(lines, sps):
            if sp is not None:
                assert "".join(t for t, _ in sp) == ln, (focus, ln, sp)
    all_focused = format_entry_table(rows, focus=-1)[0][3]
    assert all_focused.startswith("> ")


def test_entry_table_partial_and_focus_clamp():
    """부분 선택 + 포커스 범위 고정."""
    from minint.core.media import format_entry_table

    rows = [{"title": "a", "kind": "video", "duration": 60, "url": "u1"}]
    lines, _rids, _sps = format_entry_table(rows, checked=set(), focus=99)
    assert "[ ] 01" in "\n".join(lines)
    assert "[ ] all" in "\n".join(lines)

    lines2, _r, sps2 = format_entry_table(rows, checked={0}, focus=0)
    assert "[•] 01" in "\n".join(lines2)
    assert sps2 is not None


def _entries(n=3):
    return [{"title": f"t{i}", "kind": "video", "duration": 60 * i,
             "url": f"https://youtu.be/v{i}"} for i in range(n)]


def test_entry_default_all_checked():
    from minint.ui.components.format_picker_overlay import EntryPickerController

    c = EntryPickerController(_entries(3))
    assert c.checked == {0, 1, 2}
    assert [e["title"] for e in c.selected_entries()] == ["t0", "t1", "t2"]


def test_entry_toggle_and_all():
    from minint.ui.components.format_picker_overlay import EntryPickerController

    c = EntryPickerController(_entries(3))
    c.toggle_index(1)
    assert c.checked == {0, 2}
    c.toggle_index(1)
    assert c.checked == {0, 1, 2}
    c.toggle_index(99)  # 범위 밖 무시
    c.toggle_index("all")  # 문자열 무시
    assert c.checked == {0, 1, 2}
    c.toggle_all()
    assert c.checked == set()
    c.toggle_all()
    assert c.checked == {0, 1, 2}


def test_entry_move_clamp_and_left_right():
    from minint.ui.components.format_picker_overlay import EntryPickerController

    c = EntryPickerController(_entries(2))
    c.on_up()
    assert c.focus_index == -1  # all행까지 올라간다
    c.on_up()
    assert c.focus_index == -1
    c.on_down()
    assert c.focus_index == 0
    c.on_down()
    c.on_down()
    assert c.focus_index == 1
    c.on_right()  # 포커스 행 선택 — 이미 선택됨이라 유지
    assert c.checked == {0, 1}
    c.on_left()  # 해제
    assert c.checked == {0}


def test_entry_confirm_emits_checked_only(qapp):
    from minint.ui.components.format_picker_overlay import EntryPickerController

    c = EntryPickerController(_entries(3))
    c.toggle_index(0)
    got = []
    c.entry_confirmed.connect(got.append)
    c.on_enter()
    assert [e["title"] for e in got[0]] == ["t1", "t2"]


def test_entry_escape_emits_cancel(qapp):
    from minint.ui.components.format_picker_overlay import EntryPickerController

    c = EntryPickerController(_entries(1))
    got = []
    c.entry_cancelled.connect(lambda: got.append(1))
    c.on_escape()
    assert got == [1]


def _entry_ctrl(n=3):
    from minint.ui.components.format_picker_overlay import EntryPickerController

    entries = [{"title": f"t{i}", "kind": "video", "duration": 60,
                "url": f"https://youtu.be/v{i}"} for i in range(n)]
    return EntryPickerController(entries)


def _fake_te_for(ri):
    from types import SimpleNamespace

    class _FakeBlock:
        def __init__(self, ri):
            self._ud = SimpleNamespace(row_index=ri)

        def isValid(self):
            return True

        def userData(self):
            return self._ud

    class _FakeCursor:
        def __init__(self, block, pos=3):
            self._block = block
            self._pos = pos

        def block(self):
            return self._block

        def positionInBlock(self):
            return self._pos

    class _FakeTe:
        def __init__(self, pos=3):
            self._pos = pos

        def cursorForPosition(self, pos):
            return _FakeCursor(_FakeBlock(ri), self._pos)

    return _FakeTe(), ri


def test_entry_click_toggles_row_and_all():
    """ENTRY 클릭 — 행 토글+포커스, all줄 전체토글."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    _ensure_qapp()
    ctrl = _entry_ctrl(3)
    holder = {}

    def run_click(ri):
        te, _ = _fake_te_for(ri)
        fake = SimpleNamespace(_format_picker_controller=ctrl,
                               console=SimpleNamespace(te=te))
        fake = _with_pick_ctrl(fake)
        return main_module.MainWindow._on_pick_click(fake, object())

    assert run_click(1) is True
    assert ctrl.checked == {0, 2} and ctrl.focus_index == 1
    holder["te"], _ = _fake_te_for("all")
    fake = SimpleNamespace(_format_picker_controller=ctrl,
                           console=SimpleNamespace(te=holder["te"]))
    fake = _with_pick_ctrl(fake)
    assert main_module.MainWindow._on_pick_click(fake, object()) is True
    assert ctrl.checked == {0, 1, 2}  # 부분→전체
    assert main_module.MainWindow._on_pick_click(fake, object()) is True
    assert ctrl.checked == set()  # 전체→해제
    assert run_click(99) is False  # 범위 밖


def test_entry_key_routing():
    """ENTRY 키 — 이동·선택·해제·전체·확정(다운로드 아님)."""
    from types import SimpleNamespace

    from PySide6.QtCore import Qt

    import minint.ui.main_window as main_module

    _ensure_qapp()
    ctrl = _entry_ctrl(3)
    confirmed = []
    ctrl.entry_confirmed.connect(confirmed.append)
    fake = SimpleNamespace(_format_picker_controller=ctrl)
    fake = _with_pick_ctrl(fake)
    key = main_module.MainWindow._on_entry_key
    key(fake, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier)
    assert ctrl.focus_index == 1
    key(fake, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)
    assert ctrl.checked == {0, 1, 2}
    key(fake, Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier)
    assert ctrl.checked == {0, 2}
    key(fake, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
    assert ctrl.checked == {0, 1, 2}
    key(fake, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
    assert [e["title"] for e in confirmed[0]] == ["t0", "t1", "t2"]


def _entry_fake():
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    replaced = []

    class _FakeConsole:
        def replace_component(self, cid, msg, **kw):
            replaced.append((cid, msg))
            return True

        def append(self, *a, **k):
            pass

    fake = SimpleNamespace(
        _format_picker_controller=None,
        _extracted_seq=7,
        _confirmed_entries=None,
        _pick_pending=False,
        _pick_targets=[],
        console=_FakeConsole(),
        action_bar=SimpleNamespace(
            pick_key_handler=None,
            url_input=SimpleNamespace(setReadOnly=lambda v: None,
                                      setFocus=lambda: None)),
        ctrl=SimpleNamespace(_set_picking=lambda v: None),
        update_ui_state=lambda: None,
        _platform_of_url=lambda *a: "YT",
        _spec_component_id=lambda: "spec-7",
    )
    fake = _with_pick_ctrl(fake)
    # 실메서드 바인딩 — 시그널 연결·종료 경로가 실코드로 돈다.
    fake._on_entry_confirmed = lambda entries: (
        main_module.MainWindow._on_entry_confirmed(fake, entries))
    fake._on_entry_cancelled = lambda: (
        main_module.MainWindow._on_entry_cancelled(fake))
    fake._close_pick = lambda: main_module.MainWindow._close_pick(fake)
    fake._on_entry_key = lambda k, m: (
        main_module.MainWindow._on_entry_key(fake, k, m))
    fake._on_pick_key = lambda k, m: (
        main_module.MainWindow._on_pick_key(fake, k, m))
    fake._install_pick_devices = lambda ctrl: (
        main_module.MainWindow._install_pick_devices(fake, ctrl))
    fake._clear_pick_key_handler = lambda: setattr(
        fake.action_bar, "pick_key_handler", None)
    return fake, replaced


def test_entry_open_builds_all_checked():
    """ENTRY 오픈 — url 없는 행 제거, 전체선택, 렌더."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, _replaced = _entry_fake()
    data = {"is_playlist": True, "entries": [
        {"title": "a", "ie_key": "Youtube", "duration": 60, "url": "https://youtu.be/a"},
        {"title": "no-url", "ie_key": "Youtube", "duration": 60, "url": ""},
        {"title": "p", "ie_key": "YoutubeTab", "duration": None,
         "url": "https://www.youtube.com/playlist?list=x"},
    ]}
    main_module.MainWindow._show_entry_menu(fake, data)
    ctrl = fake._format_picker_controller
    assert [e["kind"] for e in ctrl.entries] == ["video", "Playlist"]
    assert ctrl.checked == {0, 1}


def test_entry_confirm_stores_and_closes():
    """ENTRY 확정 — 저장+닫힘, 다운로드는 안 함. 표시줄은 카드 L2가 맡는다."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, replaced = _entry_fake()
    data = {"is_playlist": True, "entries": [
        {"title": "a", "ie_key": "Youtube", "duration": 60, "url": "https://youtu.be/a"},
        {"title": "b", "ie_key": "Youtube", "duration": 60, "url": "https://youtu.be/b"},
        {"title": "c", "ie_key": "Youtube", "duration": 60, "url": "https://youtu.be/c"},
    ]}
    main_module.MainWindow._show_entry_menu(fake, data)
    ctrl = fake._format_picker_controller
    ctrl.toggle_index(0)
    main_module.MainWindow._on_entry_confirmed(
        fake, [e for i, e in enumerate(ctrl.entries) if i in ctrl.checked])
    assert fake._confirmed_entries == {
        "seq": 7, "source": "",
        "urls": ["https://youtu.be/b", "https://youtu.be/c"],
        "download_urls": ["https://youtu.be/b", "https://youtu.be/c"]}
    assert fake._format_picker_controller is None  # 닫힘
    assert all(cid != "spec-7" for cid, _ in replaced)  # 레거시 확정줄 없음


def test_entry_cancel_forgets():
    """ENTRY 망각 — 확정분 파기, 다음 오픈은 전체선택."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, _replaced = _entry_fake()
    fake._confirmed_entries = {"seq": 7, "urls": ["https://youtu.be/a"]}
    fake._format_picker_controller = _entry_ctrl(1)
    main_module.MainWindow._on_entry_cancelled(fake)
    assert fake._confirmed_entries is None
    assert fake._format_picker_controller is None


def test_entry_label_is_select_static(qapp):
    """ENTRY 라벨 — 플리 데이터 IDLE에 "Select" 단일 (토글 없음)."""
    from minint.control.gate_state import AppState
    from minint.ui.components.action_bar import ActionBarWidget

    bar = ActionBarWidget()
    bar.update_state(AppState.IDLE, has_pick=False, has_entry=True)
    assert bar.btn_format.text() == "Select"
    assert bar.btn_format.isEnabled()
    bar.update_state(AppState.IDLE, has_pick=False, has_entry=False)
    assert bar.btn_format.text() == "Format"
    assert not bar.btn_format.isEnabled()


def _toggle_fake(confirmed, seq=7, source="https://youtu.be/pl", Dassault=None):
    from types import SimpleNamespace

    import minint.ui.main_window as main_module
    from minint.control.download_coordinator import DownloadCoordinator
    from minint.control.gate_state import AppState

    _ensure_qapp()
    started = []
    fake = SimpleNamespace(
        _analysis_failed=False,
        _extracted_seq=seq,
        _confirmed_entries=confirmed,
        base_anim_url=source,
        action_bar=SimpleNamespace(
            url_input=SimpleNamespace(text=lambda: Dassault if Dassault is not None else source)),
        cfg={},
        extracted_data={},
        get_current_app_state=lambda: AppState.IDLE,
        _preflight_deps_check=lambda: True,
        append_concise_log=lambda *a, **k: None,
        update_ui_state=lambda: None,
    )
    fake = _with_pick_ctrl(fake)
    fake.download_coord = DownloadCoordinator(fake)
    fake._start_download = lambda targets, v, a: started.append(targets)
    fake._start_ids_for = lambda targets: main_module.MainWindow._start_ids_for(fake, targets)
    fake._split_batch_lines = lambda raw: (
        main_module.MainWindow._split_batch_lines(fake, raw))
    fake._open_batch_entry = lambda batch: None
    fake._confirmed_entry_targets = lambda: (
        main_module.MainWindow._confirmed_entry_targets(fake))
    fake._confirmed_playlist_context = lambda urls: (
        main_module.MainWindow._confirmed_playlist_context(fake, urls))
    fake._wrap_confirmed_targets = lambda targets: (
        main_module.MainWindow._wrap_confirmed_targets(fake, targets))
    return fake, started


def test_toggle_uses_confirmed_subset():
    import minint.ui.main_window as main_module

    urls = ["https://youtu.be/v1", "https://youtu.be/v2"]
    fake, started = _toggle_fake({"seq": 7, "source": "https://youtu.be/pl", "urls": urls})
    main_module.MainWindow.toggle_download(fake)
    assert started == [urls]


def test_toggle_ignores_stale_subset():
    import minint.ui.main_window as main_module

    urls = ["https://youtu.be/v1"]
    # seq 불일치 → 파싱 경로 (입력=단일 URL이면 그대로 1건).
    fake, started = _toggle_fake(
        {"seq": 6, "source": "https://youtu.be/pl", "urls": urls},
        Dassault="https://youtu.be/v9")
    main_module.MainWindow.toggle_download(fake)
    assert started and started[0] != [urls]


def test_toggle_cleared_input_does_not_redownload():
    import minint.ui.main_window as main_module

    urls = ["https://youtu.be/v1"]
    # 다운로드 후 입력 clear → 파싱 빈손 → 중단 (subset 재탕 금지).
    fake, started = _toggle_fake(
        {"seq": 7, "source": "https://youtu.be/pl", "urls": urls}, Dassault="")
    main_module.MainWindow.toggle_download(fake)
    assert started == []


def test_classify_target_kind():
    """txt 줄 종류 — 페이지 통째 vs 단일."""
    from minint.pipeline.classifier_service import ItemClassifier as IC

    assert IC.classify_target_kind("https://youtu.be/abcDEFghijk") == "video"
    assert IC.classify_target_kind("https://www.youtube.com/watch?v=x") == "video"
    assert IC.classify_target_kind("https://www.youtube.com/watch?v=x&list=PL1") == "Playlist"
    assert IC.classify_target_kind("https://www.youtube.com/shorts/abc") == "video"
    assert IC.classify_target_kind("https://www.youtube.com/live/abc") == "video"
    assert IC.classify_target_kind("https://chzzk.naver.com/video/1") == "video"
    assert IC.classify_target_kind("https://chzzk.naver.com/live/abc") == "video"
    assert IC.classify_target_kind(
        "https://www.youtube.com/playlist?list=PL1") == "Playlist"
    assert IC.classify_target_kind("https://www.youtube.com/@nbuna/videos") == "Playlist"
    assert IC.classify_target_kind("https://www.youtube.com/@nbuna/releases") == "Playlist"
    assert IC.classify_target_kind("https://www.youtube.com/@nbuna") == "Playlist"
    assert IC.classify_target_kind(
        "https://www.youtube.com/channel/UCRIgIJQWuBJ0Cv_VlU3USNA") == "Playlist"
    assert IC.classify_target_kind("") == "video"


def test_split_batch_lines_drops_invalid_quietly(tmp_path):
    """배치 분해 — 무효 제거, 전량 무효면 빈손 (빨간 줄 없음)."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    from types import SimpleNamespace

    fake = SimpleNamespace()
    fake = _with_pick_ctrl(fake)
    split = lambda raw: main_module.MainWindow._split_batch_lines(fake, raw)
    assert split("https://youtu.be/a\nhello\n\n# c\nwww.youtu.be/b") == [
        "https://youtu.be/a", "https://www.youtu.be/b"]
    assert split("hello\nworld") == []
    assert split("https://youtu.be/a") == ["https://youtu.be/a"]

    f = tmp_path / "l.txt"
    f.write_text("https://youtu.be/a\njunk line\n", encoding="utf-8")
    assert split(str(f)) == ["https://youtu.be/a"]
    assert split(str(tmp_path / "nope.txt")) == []


def test_toggle_multi_opens_entry_not_download():
    """복수 타겟 Start → ENTRY 오픈, 다운로드는 다음 Start."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module
    from minint.control.gate_state import AppState

    _ensure_qapp()
    opened = []
    started = []
    fake = SimpleNamespace(
        _analysis_failed=False,
        _extracted_seq=7,
        _confirmed_entries=None,
        base_anim_url="",
        action_bar=SimpleNamespace(url_input=SimpleNamespace(
            text=lambda: "https://youtu.be/a\nhttps://youtu.be/b\njunk")),
        cfg={},
        extracted_data={},
        get_current_app_state=lambda: AppState.IDLE,
        _preflight_deps_check=lambda: True,
        append_concise_log=lambda *a, **k: None,
        update_ui_state=lambda: None,
    )
    from minint.control.download_coordinator import DownloadCoordinator

    fake = _with_pick_ctrl(fake)
    fake.download_coord = DownloadCoordinator(fake)
    fake._start_download = lambda t, v, a: started.append(t)
    fake._confirmed_entry_targets = lambda: None
    fake._split_batch_lines = lambda raw: (
        main_module.MainWindow._split_batch_lines(fake, raw))
    fake._pick_ctrl._open_batch_entry = lambda batch: opened.append(batch)
    fake._open_batch_entry = lambda batch: opened.append(batch)
    main_module.MainWindow.toggle_download(fake)
    assert started == []
    assert opened == [["https://youtu.be/a", "https://youtu.be/b"]]


def test_toggle_single_invalid_still_fails():
    """단일 무효 URL은 기존 FAIL 유지 (조용한 귀환은 배치만)."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module
    from minint.control.gate_state import AppState

    _ensure_qapp()
    logs = []
    fake = SimpleNamespace(
        _analysis_failed=False,
        _extracted_seq=7,
        _confirmed_entries=None,
        base_anim_url="",
        action_bar=SimpleNamespace(url_input=SimpleNamespace(text=lambda: "hello")),
        cfg={},
        extracted_data={},
        get_current_app_state=lambda: AppState.IDLE,
        _preflight_deps_check=lambda: True,
        append_concise_log=lambda m, *a, **k: logs.append(m),
        update_ui_state=lambda: None,
    )
    from minint.control.download_coordinator import DownloadCoordinator

    fake = _with_pick_ctrl(fake)
    fake.download_coord = DownloadCoordinator(fake)
    fake._start_download = lambda t, v, a: None
    fake._confirmed_entry_targets = lambda: None
    fake._split_batch_lines = lambda raw: (
        main_module.MainWindow._split_batch_lines(fake, raw))
    fake._pick_ctrl._open_batch_entry = lambda batch: None
    main_module.MainWindow.toggle_download(fake)
    assert any("invalid url" in str(getattr(m, "msg", m)) for m in logs)


def test_format_button_routes_playlist_to_entry():
    """Select 버튼 — 플리 데이터 IDLE에 ENTRY 오픈."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module
    from minint.control.gate_state import AppState

    _ensure_qapp()
    opened = []
    fake = SimpleNamespace(
        base_anim_url="https://www.youtube.com/playlist?list=x",
        extracted_data={"is_playlist": True, "entries": [
            {"title": "a", "url": "https://youtu.be/a"}]},
        get_current_app_state=lambda: AppState.IDLE,
    )
    fake = _with_pick_ctrl(fake)
    fake._pick_ctrl._open_entry = lambda data: opened.append(data)
    main_module.MainWindow._on_format_button(fake)
    assert opened and opened[0]["is_playlist"] is True


def test_entry_guide_row_is_dim_with_pink_box():
    """가이드줄 — subtle 본문 + 분홍 format_id 체크박스 (포맷 ID 통일 포인트)."""
    from minint.core.media import format_entry_table

    rows = [{"title": "a", "kind": "video", "duration": 60, "url": "u1"}]
    _lines, rids, sps = format_entry_table(rows)
    guide = sps[rids.index("all")]
    roles = [r for _t, r in guide]
    assert roles[1] == "format_id", roles  # [•] 분홍 (#e8a7c3)
    assert roles[2] == "subtle", roles  # 본문 #565F89
    assert "".join(t for t, _r in guide).startswith("  [•] all (1)")


def test_entry_click_outside_box_moves_focus_only():
    """체크박스 밖 클릭 — 포커스만, 토글 없음."""
    from types import SimpleNamespace

    import minint.ui.main_window as main_module

    _ensure_qapp()
    ctrl = _entry_ctrl(3)
    te, _ = _fake_te_for(1)
    te._pos = 20  # 제목 영역
    fake = SimpleNamespace(_format_picker_controller=ctrl,
                           console=SimpleNamespace(te=te))
    fake = _with_pick_ctrl(fake)
    assert main_module.MainWindow._on_pick_click(fake, object()) is True
    assert ctrl.focus_index == 1
    assert ctrl.checked == {0, 1, 2}  # 토글 안 됨

    te2, _ = _fake_te_for("all")
    te2._pos = 30  # 가이드 본문
    fake2 = SimpleNamespace(_format_picker_controller=ctrl,
                            console=SimpleNamespace(te=te2))
    fake2 = _with_pick_ctrl(fake2)
    assert main_module.MainWindow._on_pick_click(fake2, object()) is True
    assert ctrl.checked == {0, 1, 2}  # 전체토글 안 됨


def test_space_routing_entry_only():
    """Space — ENTRY에서만 소비+전체토글, 포맷 표에선素通り."""
    from types import SimpleNamespace

    from PySide6.QtCore import QEvent, Qt

    import minint.ui.main_window as main_module
    from minint.ui.components.format_picker_overlay import FormatPickerController

    _ensure_qapp()

    class _FakeEvent:
        def __init__(self, key):
            self._key = key

        def type(self):
            return QEvent.Type.KeyPress

        def key(self):
            return self._key

        def modifiers(self):
            return Qt.KeyboardModifier.NoModifier

    ui = SimpleNamespace(
        action_bar=SimpleNamespace(url_input=SimpleNamespace()))
    ui = _with_pick_ctrl(ui)
    ui._format_picker_controller = _entry_ctrl(3)
    ui._on_entry_key = lambda k, m: main_module.MainWindow._on_entry_key(ui, k, m)
    ui._on_pick_key = lambda k, m: main_module.MainWindow._on_pick_key(ui, k, m)
    ui._pick_active = lambda: main_module.MainWindow._pick_active(ui)
    assert main_module.MainWindow.eventFilter(
        ui, object(), _FakeEvent(Qt.Key.Key_Space)) is True
    assert ui._format_picker_controller.checked == set()

    # 포맷 표에선 Space素通り (버튼 키보드 확정 유지).
    ui._format_picker_controller = FormatPickerController(
        variants=variants_from_lists(
            [{"id": "137", "height": 1080}], []))
    assert main_module.MainWindow.eventFilter(
        ui, object(), _FakeEvent(Qt.Key.Key_Space)) is False


def test_entry_confirm_playlists_video_total():
    """P2 — 전부 플리 확정 시 video_total 기록 (표시줄 없음)."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, replaced = _entry_fake()
    fake.extracted_data = {"expanded": {
        "https://www.youtube.com/playlist?list=a": [
            {"title": "v1", "url": "https://youtu.be/v1"},
            {"title": "v2", "url": "https://youtu.be/v2"},
        ],
        "https://www.youtube.com/playlist?list=b": [
            {"title": "w1", "url": "https://youtu.be/w1"},
        ],
    }}
    main_module.MainWindow._on_entry_confirmed(fake, [
        {"title": "pa", "kind": "Playlist",
         "url": "https://www.youtube.com/playlist?list=a"},
        {"title": "pb", "kind": "Playlist",
         "url": "https://www.youtube.com/playlist?list=b"},
    ])
    assert all(cid != "spec-7" for cid, _ in replaced)
    assert fake._confirmed_entries["video_total"] == 3


def test_entry_confirm_mixed_stores_flat_urls():
    """P2 — 혼합 확정 시 평탄 URL 저장 (표시줄 없음)."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, replaced = _entry_fake()
    fake.extracted_data = {"expanded": {
        "https://www.youtube.com/playlist?list=a": [
            {"title": "v1", "url": "https://youtu.be/v1"},
        ],
    }}
    main_module.MainWindow._on_entry_confirmed(fake, [
        {"title": "v", "kind": "video", "url": "https://youtu.be/v"},
        {"title": "pa", "kind": "Playlist",
         "url": "https://www.youtube.com/playlist?list=a"},
    ])
    assert all(cid != "spec-7" for cid, _ in replaced)
    assert fake._confirmed_entries["download_urls"] == [
        "https://youtu.be/v", "https://youtu.be/v1"]


def test_entry_confirm_stores_urls_without_spec_line():
    """확정 저장에 표시줄 없음 — 카드 L2가 말한다."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, replaced = _entry_fake()
    main_module.MainWindow._on_entry_confirmed(fake, [
        {"title": "a", "kind": "video", "duration": 60,
         "url": "https://youtu.be/a"},
        {"title": "b", "kind": "video", "duration": 60,
         "url": "https://youtu.be/b"},
    ])
    assert all(cid != "spec-7" for cid, _ in replaced)
    assert fake._confirmed_entries["urls"] == [
        "https://youtu.be/a", "https://youtu.be/b"]


def test_entry_open_shows_playlist_member_total():
    """P10 — 플리 행에 전개 멤버 합 시간 (버리면 낭비)."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, _replaced = _entry_fake()
    data = {"is_playlist": True, "entries": [
        {"title": "p", "ie_key": "YoutubeTab", "duration": None,
         "url": "https://www.youtube.com/playlist?list=x"},
    ], "expanded": {"https://www.youtube.com/playlist?list=x": [
        {"title": "v1", "duration": 60, "url": "https://youtu.be/v1"},
        {"title": "v2", "duration": 120, "url": "https://youtu.be/v2"},
        {"title": "v3", "url": "https://youtu.be/v3"},
    ]}}
    main_module.MainWindow._show_entry_menu(fake, data)
    ctrl = fake._format_picker_controller
    assert ctrl.entries[0]["duration"] == 180


def test_entry_open_playlist_without_expansion_stays_unknown():
    """P10 — 전개 없으면 --:-- 유지."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, _replaced = _entry_fake()
    data = {"is_playlist": True, "entries": [
        {"title": "p", "ie_key": "YoutubeTab", "duration": None,
         "url": "https://www.youtube.com/playlist?list=x"},
    ]}
    main_module.MainWindow._show_entry_menu(fake, data)
    ctrl = fake._format_picker_controller
    assert ctrl.entries[0]["duration"] is None


def test_entry_table_dynamic_widths_and_count():
    """동적 폭 + 플리 개수열 — spans 합=줄 유지."""
    from minint.core.media import format_entry_table

    rows = [
        {"title": "a", "kind": "video", "duration": 200, "url": "u1"},
        {"title": "p", "kind": "Playlist", "duration": 3720,
         "url": "u2", "count": 22},
    ]
    lines, _rids, sps = format_entry_table(rows)
    text = "\n".join(lines)
    assert "3:20" in text and "1:02:00" in text and "22  " in text
    assert "(22)" not in text
    for ln, sp in zip(lines, sps):
        if sp is not None:
            assert "".join(t for t, _ in sp) == ln
    # 개수 없는 표는 개수칸 없이 타이틀이 붙는다
    lines2, _, _ = format_entry_table(
        [{"title": "a", "kind": "video", "duration": 200, "url": "u1"}])
    assert "3:20  a" in "\n".join(lines2)


def test_entry_open_passes_playlist_count():
    """P10 — count는 expanded 멤버 수."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, _replaced = _entry_fake()
    data = {"is_playlist": True, "entries": [
        {"title": "p", "ie_key": "YoutubeTab", "duration": None,
         "url": "https://www.youtube.com/playlist?list=x"},
    ], "expanded": {"https://www.youtube.com/playlist?list=x": [
        {"title": "v1", "duration": 60, "url": "https://youtu.be/v1"},
        {"title": "v2", "duration": 120, "url": "https://youtu.be/v2"},
    ]}}
    main_module.MainWindow._show_entry_menu(fake, data)
    ctrl = fake._format_picker_controller
    assert ctrl.entries[0]["count"] == 2


def test_entry_confirm_expands_playlists_to_videos():
    """T1 — 확정 시점에 플리를 비디오로 펼친다 (순서 유지·실패분 폴백)."""
    import minint.ui.main_window as main_module

    _ensure_qapp()
    fake, _replaced = _entry_fake()
    fake.extracted_data = {
        "is_playlist": True,
        "expanded": {
            "https://www.youtube.com/playlist?list=x": [
                {"title": "v1", "url": "https://youtu.be/v1"},
                {"title": "v2", "url": "https://youtu.be/v2"},
            ],
        },
    }
    fake.action_bar.url_input.text = lambda: "https://u/rel"
    entries = [
        {"title": "p1", "kind": "Playlist",
         "url": "https://www.youtube.com/playlist?list=x"},
        {"title": "p2", "kind": "Playlist",
         "url": "https://www.youtube.com/playlist?list=empty"},
        {"title": "v", "kind": "video", "url": "https://youtu.be/solo"},
    ]
    main_module.MainWindow._on_entry_confirmed(fake, entries)
    saved = fake._confirmed_entries
    assert saved["urls"] == [
        "https://www.youtube.com/playlist?list=x",
        "https://www.youtube.com/playlist?list=empty",
        "https://youtu.be/solo"]
    assert saved["download_urls"] == [
        "https://youtu.be/v1", "https://youtu.be/v2",
        "https://www.youtube.com/playlist?list=empty",
        "https://youtu.be/solo"]
    got = main_module.MainWindow._confirmed_entry_targets(fake)
    assert got == saved["download_urls"]