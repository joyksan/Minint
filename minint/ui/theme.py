### theme.py - TUI-inspired fzf 스타일 테마 (C4 Editorial Ice · Tokyo Night)
""" UI 스킨 문자열은 이 모듈에서만 정의한다. main.py / dialogs.py / log_console.py 는 여기서 임포트해 사용한다. """

from PySide6.QtGui import QFont

# ── TUI 폰트 SSOT 상수 ──
# Windows: DirectWrite 보정 — px 단일화 + 힌팅 해제 + 회색조 AA + Normal(400).
# macOS: Core Text에 위임 — 힌팅/AA를 손대지 않고 시스템이 그리게 둔다.
# [Noto Color Emoji 파일럿] 말미 고정 — CJK는 앞순위 Gothic이 선점하고, SMP 이모지만
# Noto로 떨어진다. 순서 변경 시 폴백 실측(test_noto_emoji_fallback)부터.
TUI_FONT_PX = 12
TUI_ROW_H = 18.0  # visual row 고정 높이 (분포 실측 승인, LAY-3b)
TUI_FONT_PT = 10  # 하위 호환용 참고값 (신규 코드는 TUI_FONT_PX 사용)
TUI_FONT_QSS_PX = f"{TUI_FONT_PX}px"
TUI_FONT_WEIGHT = QFont.Weight.Normal
TUI_FONT_WEIGHT_MACOS = QFont.Weight.Normal
TUI_FONT_FAMILIES = ["JetBrains Mono", "Malgun Gothic", "맑은 고딕", "Apple SD Gothic Neo", "Noto Color Emoji"]
TUI_FONT_FAMILIES_MACOS = ["JetBrains Mono", "Apple SD Gothic Neo", "Noto Color Emoji"]


def get_tui_font(size: int = 10, weight: QFont.Weight | None = None) -> QFont:
    """TUI 전역 폰트 SSOT (SPEC-2026-UI-002 · JetBrains Mono 400).

    Windows: QSS `font-size: {TUI_FONT_PX}px`와 래스터 크기 일치를 위해
    px 기반 생성으로 단일화한다. `size` 인자는 하위 호환용으로 유지되며,
    기본 호출 `get_tui_font()`는 TUI_FONT_PX와 동일하게 렌더링된다.
    ClearType 서브픽셀 컬러 번짐 방지, 힌팅 해제, 1px 글리프 틈새 방지
    자간 압축.

    macOS: OS 렌더러(Core Text)에 위임 — 힌팅/AA 플래그를 건드리지 않고
    시스템 기본 품질로 그린다. weight 보상도 걸지 않는다.
    """
    from minint.infra.os_platform import is_macos

    if is_macos():
        return _get_macos_font(size, weight)
    if weight is None:
        weight = TUI_FONT_WEIGHT
    font = QFont("JetBrains Mono")
    font.setFamilies(TUI_FONT_FAMILIES)
    # px 단일화: 10pt 기본 호출 ≈ 13px가 아니라 QSS px에 맞춘다.
    # size 인자에 명시값이 오면 pt 해석 하위 호환을 유지한다.
    if size == 10:
        font.setPixelSize(TUI_FONT_PX)
    else:
        font.setPointSize(size)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    font.setStyleStrategy(
        QFont.StyleStrategy.NoSubpixelAntialias | QFont.StyleStrategy.PreferAntialias
    )
    font.setWeight(weight)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.0)
    return font


def _get_macos_font(size: int = 10, weight: QFont.Weight | None = None) -> QFont:
    """macOS 전용 — JetBrains Mono 400 통일 + Core Text 위임. 힌팅/AA 미지정, 자간 미조정."""
    if weight is None:
        weight = TUI_FONT_WEIGHT_MACOS
    font = QFont("JetBrains Mono")
    font.setFamilies(TUI_FONT_FAMILIES_MACOS)
    if size == 10:
        font.setPixelSize(TUI_FONT_PX)
    else:
        font.setPointSize(size)
    font.setWeight(weight)
    return font

### 색상 팔레트 (C4 Editorial Ice — Tokyo Night Curated Editorial Theme)
BG_WINDOW = "#0D0D0D"        # 메인/다이얼로그 콘솔 톤
BG_SURFACE = "#12141B"       # 패널 배경 (surf1)
BG_CONSOLE = "#0D0D0D"       # 콘솔 배경
BG_HOVER = "#202435"         # 호버 배경 (surf3)
FG_TEXT = "#C0CAF5"          # 기본 전경 (Tokyo Night text-primary)
FG_DIM = "#737AA2"           # 딤 텍스트 (text_dim)
BORDER = "#242838"           # 테두리 (border_sub)
ACCENT = "#89B4FA"           # 유일 포인트 액센트 (Bright Blue)
ACCENT_ALT = "#A9B1D6"       # 보조 텍스트/태그 (text_sec — Soft Slate)
ERROR = "#DB4B4B"            # 에러 레드 (Tokyo Night Semantic Error)
WARN = "#E0AF68"             # 경고 앰버 (Tokyo Night Yellow)
SUCCESS = "#73DACA"          # 성공 틸 (Tokyo Night Teal)

### MainWindow 전역 스타일 (fzf border-line aesthetic)
MAIN_WINDOW_QSS = f"""
QMainWindow, QDialog {{ background-color: {BG_WINDOW}; color: {FG_TEXT}; font-family: 'JetBrains Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QLabel {{ color: {FG_TEXT}; font-family: 'JetBrains Mono', monospace; }}
QPushButton {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px 12px; font-family: 'JetBrains Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border-color: {ACCENT}; }}
QPushButton:pressed {{ background-color: #181B25; }}
QPushButton:disabled {{ background-color: #12141B; color: #565F89; border-color: #242838; }}
QLineEdit {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 6px 10px; font-family: 'JetBrains Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QLineEdit:focus {{ border: 1px solid {ACCENT}; }}
QProgressBar {{ text-align: center; border: none; background-color: {BG_SURFACE}; height: 4px; color: transparent; }}
QProgressBar::chunk {{ background-color: {ACCENT}; }}
QScrollBar:vertical {{ border: none; background: transparent; width: 6px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; min-height: 20px; border-radius: 0px; }}
QScrollBar::handle:vertical:hover {{ background: #565F89; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
QListWidget {{ background-color: {BG_CONSOLE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; font-family: 'JetBrains Mono', monospace; font-size: {TUI_FONT_QSS_PX}; outline: none; }}
QListWidget::item {{ padding: 3px 6px; border: none; }}
QListWidget::item:hover {{ background-color: {BG_HOVER}; }}
QListWidget::item:selected {{ background-color: #181B25; color: {ACCENT}; }}
QSplitter::handle {{ background-color: {BORDER}; }}

/* ── [v4.0.0 TaskCard] 3줄 고정 조판 ── */
QFrame[tuiRole="task-card"] {{
    background-color: transparent;
    border: none;
    border-bottom: 1px dashed #202435;
    padding: 0px;
    margin: 0px;
}}
QScrollArea#task_list_scroll {{
    background-color: transparent;
    border: none;
}}
QPushButton[tuiRole="sym-btn"] {{
    background-color: transparent;
    border: none;
    color: #F0F3FF;
    font-family: 'JetBrains Mono', monospace;
    font-size: 13px;
    padding: 1px 4px;
    border-radius: 2px;
    min-width: 18px;
    max-height: 18px;
}}
QPushButton[tuiRole="sym-btn"]:hover {{
    background-color: {BG_HOVER};
    color: #F0F3FF;
}}
QPushButton[tuiRole="sym-btn"]:pressed {{
    background-color: #181B25;
    color: {ACCENT};
}}
QPushButton[tuiRole="sym-btn"][variant="dim"] {{
    color: #737AA2;
}}
QPushButton[tuiRole="sym-btn"][variant="dim"]:hover {{
    color: #F0F3FF;
    background-color: {BG_HOVER};
}}
QPushButton[tuiRole="sym-btn"][variant="danger"]:hover {{
    color: #F7768E;
    background-color: #2D1820;
}}

/* ── 카드 내부 요소 전용 타이포그래피 및 배지 ── */
QLabel[tuiRole="gutter-yt"] {{ color: #C96374; font-weight: bold; }}
QLabel[tuiRole="gutter-chz"] {{ color: #58B89C; font-weight: bold; }}
QLabel[tuiRole="gutter-default"] {{ color: #565F89; font-weight: bold; }}
QLabel[tuiRole="sep"] {{ color: #565F89; }}
QLabel[tuiRole="card-lead"] {{ color: #F0F3FF; }}
QLabel[tuiRole="badge-ready"] {{ color: #89B4FA; background-color: #162035; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="badge-run"] {{ color: #A5C7FF; background-color: #18243B; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="badge-done"] {{ color: #73DACA; background-color: #142A2A; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="badge-pause"] {{ color: #E0AF68; background-color: #2C2418; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="badge-fail"] {{ color: #DB4B4B; background-color: #2D181C; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="card-dim"] {{ color: #737AA2; }}
QLabel[tuiRole="card-struct"] {{ color: #565F89; }}
QLabel[tuiRole="kind-vod"] {{ color: #A5C7FF; }}
QLabel[tuiRole="kind-live"] {{ color: #73DACA; }}
QLabel[tuiRole="kind-streamed"] {{ color: #828BB8; }}
QLabel[tuiRole="kind-shorts"] {{ color: #A9B1D6; }}
"""

FRAME_QSS = f"""
QFrame {{
    border: 1px solid {BORDER};
    border-radius: 0px;
    background-color: {BG_SURFACE};
}}
"""
### 콘솔 로그 영역
CONSOLE_LOG_QSS = f"""
QTextEdit {{
    background-color: {BG_CONSOLE};
    color: {FG_TEXT};
    border: 1px solid {BORDER};
    border-radius: 0px;
    font-size: {TUI_FONT_QSS_PX};
    padding: 6px;
}}
QScrollBar:vertical {{ border: none; background: transparent; width: 6px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; min-height: 20px; border-radius: 0px; }}
QScrollBar::handle:vertical:hover {{ background: #565F89; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
"""
TE_CONTENT_QSS = CONSOLE_LOG_QSS


# [v3.12.8 BUG-4] ActionBar가 입력 유효성 색을 덮어쓸 때 되돌려놓는 QSS.
# setStyleSheet("")는 위젯의 QSS를 통째로 지워 :focus(포커스 박스)까지 없애므로,
# 유효성 스타일을 걸 때 반드시 이 QSS를 먼저 복원해야 한다.
INPUT_QSS = f"""
QLineEdit#url_input {{
    background-color: transparent;
    border: none;
    border-bottom: 1px solid #343A52;
    color: #F0F3FF;
    font-size: {TUI_FONT_QSS_PX};
    padding: 4px 0px 4px 0px;
    selection-background-color: #202435;
}}
QLineEdit#url_input:focus {{
    border-bottom: 1px solid {ACCENT};
}}
QLineEdit#url_input[validationState="valid"] {{
    border-bottom: 1px solid {ACCENT};
}}
QLineEdit#url_input[validationState="partial"] {{
    border-bottom: 1px solid {ACCENT};
}}
QLineEdit#url_input[validationState="invalid"] {{
    border-bottom: 2px solid {WARN};
}}
"""

### 간결 로그 색 위계 (C4 Editorial Ice — 85% Cool Slate/Ice Hierarchy)
LOG_COLOR_SUCCESS = SUCCESS
LOG_COLOR_ERROR = ERROR
LOG_COLOR_WARN = WARN
LOG_COLOR_INFO = "#A9B1D6"    # text_sec — 정보성 헤더 및 보조 라벨
LOG_COLOR_STRUCT = "#565F89"  # text_sub — 트리 글리프·구분자·비활성 라벨
LOG_COLOR_VALUE = "#D5DDF7"   # text_val — 트리 값·일반 본문 텍스트
LOG_COLOR_DIM = FG_DIM        # text_dim (#737AA2)
LOG_COLOR_ACCENT = ACCENT     # 유일 강조 (#89B4FA)
LOG_COLOR_ACCENT_ALT = ACCENT_ALT

### 포맷 ID 강조색 (C4 Editorial Ice — Cool Gray #828BB8)
LOG_COLOR_FORMAT_ID = "#828BB8"  # 스틸 그레이 — 스펙 줄 format_id 전용
LOG_COLOR_CHECK = "#89B4FA"      # 브라이트 블루 — ENTRY 체크박스 전용 (별칭 재사용 금지)

# 종류 → spans 역할 (M4 — task_card_text에서 이관, 카드 스타일 단일 출처).
# 렌더러는 매핑만 한다 (if kind 분기 금지).
KIND_ROLE = {
    "VOD": "accent",
    "SHORTS": "kind_shorts",
    "CLIP": "kind_shorts",
    "LIVE": "kind_live",
    "STREAMED": "kind_streamed",
    "PLAYLIST": "kind_playlist",
    "AUDIO": "subtle",
}

### 미디어 종류색 (C4 Editorial Ice — 채도를 억제한 쿨 슬레이트/틸 중심)
LOG_COLOR_KIND_SHORTS = "#A9B1D6"     # 소프트 슬레이트 — SHORTS 전용
LOG_COLOR_KIND_LIVE = "#73DACA"       # 도쿄 틸 — LIVE 전용 (on-air)
LOG_COLOR_KIND_STREAMED = "#828BB8"   # 쿨 그레이 — STREAMED 전용 (종료 live 아카이브)
LOG_COLOR_KIND_PLAYLIST = "#A9B1D6"   # 소프트 슬레이트 — Playlist 전용
LOG_COLOR_KIND_AUDIOONLY = "#A9B1D6"  # 소프트 슬레이트 — AUDIO ONLY 모드 전용 (A-1)

### 프로그레스 바 3색 (C4 Editorial Ice — 아이스 화이트 헤드 & 슬레이트 트랙)
LOG_COLOR_BAR_FILLED = "#D5DDF7"
LOG_COLOR_BAR_HEAD = "#F0F3FF"
LOG_COLOR_BAR_EMPTY = "#202435"

# [C4 Editorial Ice] 브랜드 태그 톤다운 (채도 완화 + Tokyo Night 조화)
LOG_COLOR_TAG_YOUTUBE = "#C96374"   # YouTube 로즈 레드 톤다운
LOG_COLOR_TAG_CHZZK = "#58B89C"     # Chzzk 뮤트 에메랄드 톤다운
LOG_COLOR_TAG_TWITCH = "#9D7CD8"    # Twitch 뮤트 퍼플
LOG_COLOR_TAG_TIKTOK = "#41A6B5"    # TikTok 틸 블루
LOG_COLOR_TAG_NAVER = "#7DAA58"     # Naver 세이지 그린
LOG_COLOR_TAG_SOOP = "#7AA2F7"      # SOOP 도쿄 블루
LOG_COLOR_TAG_BILI = "#E06C9F"      # bilibili 로즈 핑크

### 분석 카드 강조색 (C4 Editorial Ice)
LOG_COLOR_CARD_ACCENT = "#A5C7FF"  # VOD 종류 (소프트 아이스 블루)
LOG_COLOR_CARD_DIM = "#737AA2"     # 코덱·비트레이트 (text_dim)
LOG_COLOR_CARD_SUBTLE = "#565F89"  # 상태(KIND·avail, text_sub)

### 카드 리드(▪·해상도) 전용색 (C4 Editorial Ice — Ice Bright #F0F3FF)
LOG_COLOR_CARD_LEAD = "#F0F3FF"  # 리드(▪·해상도) 전용 — 고대비 아이스 화이트

### 목록 카드 색 (C4 Editorial Ice)
LOG_COLOR_CARD_RES = "#F0F3FF"   # 단일 L2 리드(▪·해상도)
LOG_COLOR_KIND_LIST = "#F0F3FF"  # 목록 KIND 거터 태그

### 버튼 QSS — 새 팔레트 단일 출처
BTN_ACTION_QSS = f"""QPushButton {{ background-color: {BG_SURFACE}; color: {ACCENT}; border: 1px solid {ACCENT}; border-radius: 0px; padding: 6px 16px; font-family: 'JetBrains Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: {BG_HOVER}; }}
QPushButton:pressed {{ background-color: #181B25; }}
QPushButton:disabled {{ background-color: #12141B; color: #565F89; border-color: #242838; }}
"""

BTN_DANGER_QSS = f"""QPushButton {{ background-color: {BG_SURFACE}; color: {ERROR}; border: 1px solid {ERROR}; border-radius: 0px; padding: 6px 16px; font-family: 'JetBrains Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: #2D181C; }}
QPushButton:pressed {{ background-color: #201215; }}
QPushButton:disabled {{ background-color: #12141B; color: #565F89; border-color: #242838; }}
"""

BTN_NEUTRAL_QSS = f"""QPushButton {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 6px 16px; font-family: 'JetBrains Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: {BG_HOVER}; }}
QPushButton:disabled {{ background-color: #12141B; color: #565F89; border-color: #242838; }}
"""
### 다이얼로그 QSS
MSGBOX_QSS = f"""
QMessageBox {{ background-color: {BG_WINDOW}; }}
QLabel {{ color: {FG_TEXT}; padding: 8px 16px; }}
QPushButton {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 6px 16px; min-width: 70px; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border-color: {ACCENT}; }}
QTextEdit {{ background-color: {BG_CONSOLE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px; }}
"""

### 설정 다이얼로그 — 모던 TUI 패널
SETTINGS_TUI_QSS = f"""
QGroupBox.tui-panel {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    margin-top: 10px;
    padding: 8px;
    background-color: {BG_WINDOW};
}}
QGroupBox.tui-panel::title {{
    subcontrol-origin: margin;
    subcontrol-position: top center;
    padding: 0 8px;
    background-color: {BG_WINDOW};
    color: {ACCENT};
    font-size: {TUI_FONT_QSS_PX};
    font-weight: bold;
}}
QLabel {{ color: {FG_TEXT}; font-size: {TUI_FONT_QSS_PX}; }}
QCheckBox {{ color: {LOG_COLOR_VALUE}; spacing: 6px; }}
QCheckBox::indicator {{
    width: 14px; height: 14px;
    border: 1px solid #343A52;
    background: {BG_SURFACE};
    border-radius: 2px;
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}
QPushButton {{
    background: {BG_SURFACE};
    color: {LOG_COLOR_VALUE};
    border: 1px solid {BORDER};
    padding: 4px 12px;
    font-size: {TUI_FONT_QSS_PX};
}}
QPushButton:hover {{
    border-color: {ACCENT};
    color: {ACCENT};
}}
"""

DIALOG_BG_QSS = f"background-color: {BG_WINDOW}; color: {FG_TEXT}; font-size: {TUI_FONT_QSS_PX};"
# [v4.0.0][13] F12 상세 로그 전용. TUI와 같은 값색(LOG_COLOR_VALUE)을 쓴다.
F12_CONTENT_QSS = f"background-color: {BG_CONSOLE}; color: {LOG_COLOR_VALUE}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px;"
TE_CONTENT_QSS = f"background-color: {BG_CONSOLE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px;"
DLG_SECTION_TITLE_QSS = f"font-weight: bold; border: none; background: transparent; color: {ACCENT};"
DLG_STATUS_QSS = f"color: {FG_DIM}; border: none; background: transparent;"
DLG_GHOST_BTN_QSS = f"""
QPushButton {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px 10px; font-size: {TUI_FONT_QSS_PX}; font-family: 'JetBrains Mono', monospace; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border-color: {ACCENT}; }}
QPushButton:disabled {{ background-color: #12141B; color: #565F89; border-color: #242838; }}
"""

SETTINGS_SCROLL_QSS = f"""
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 6px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 0px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #565F89; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""

### MainWindow TUI 스타일 (Hyper-Minimal Modern TUI — flat, borderless, mono)
### ──────────────────────────────────────────────────────────────
# ── TUI_STYLE (메인 윈도우 및 설정창 공용) ──
TUI_STYLE = f"""
QWidget, QMainWindow {{
    background-color: {BG_WINDOW};
    color: {FG_TEXT};
    font-size: {TUI_FONT_QSS_PX};
}}

QGroupBox.tui-panel {{
    border: none;
    border-radius: 0px;
    margin-top: 0px;
    padding: 8px 0px 8px 0px;
    background-color: {BG_WINDOW};
}}

QGroupBox.tui-panel::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0px;
    background-color: transparent;
    color: transparent;
    font-size: 1px;
}}

QFrame.tui-separator {{
    /* [v3.13.0] 제거 — 1px 레이아웃 구분선은 더 이상 쓰이지 않는다.
       큐(작업 블록) 경계는 콘솔의 개행 separator만 담당한다(§12-43).
       규칙을 그대로 QSS에도 남겨 "개행이 유일한 경계 표현"을 보장한다. */
    background-color: transparent;
    max-height: 0px;
    min-height: 0px;
    border: none;
}}

QPushButton[class="tui-tag"] {{
    background-color: transparent;
    border: none;
    color: {FG_DIM};
    font-size: {TUI_FONT_QSS_PX};
    padding: 2px 6px;
}}

QPushButton[class="tui-tag"]:hover {{
    color: #F0F3FF;
    background-color: transparent;
}}

QPushButton[class="tui-tag"]:pressed {{
    color: {ACCENT};
}}

QLineEdit#url_input::placeholder {{ color: #565F89; }}

QLineEdit#url_input {{
    background-color: transparent;
    border: none;
    border-bottom: 1px solid #343A52;
    color: #F0F3FF;
    font-size: {TUI_FONT_QSS_PX};
    padding: 4px 0px 4px 0px;
    selection-background-color: #202435;
}}

QLineEdit#url_input:focus {{
    border-bottom: 1px solid {ACCENT};
}}

/* [v3.12.8 BUG-4] 입력 유효성 색은 ActionBar가 setProperty로 주입한다.
   테마 QSS를 통째로 덮어쓰지 않고 색만 바꿔야 :focus 규칙이 살아 있다. */
QLineEdit#url_input[validationState="valid"] {{
    border-bottom: 1px solid {ACCENT};
}}
QLineEdit#url_input[validationState="partial"] {{
    border-bottom: 1px solid {ACCENT};
}}
QLineEdit#url_input[validationState="invalid"] {{
    border-bottom: 2px solid {WARN};
}}

QPlainTextEdit#console_log, QTextEdit#console_log {{
    background-color: {BG_CONSOLE};
    border: none;
    color: {LOG_COLOR_VALUE};
    font-size: {TUI_FONT_QSS_PX};
    line-height: 1.3;
}}

QScrollBar:vertical {{
    border: none;
    background: {BG_WINDOW};
    width: 6px;
}}

QScrollBar::handle:vertical {{
    background: {BORDER};
    border-radius: 3px;
    min-height: 20px;
}}

QScrollBar::handle:vertical:hover {{
    background: #565F89;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""

# ── 플랫 TUI 버튼 3종 (TUI_FONT_QSS_PX 일괄 매칭) ──
BTN_EXIT_DANGER_QSS = f"""
QPushButton {{ background-color: transparent; color: {ERROR}; border: 1px solid #5A2328; border-radius: 0px; padding: 4px 12px; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: #2D181C; border-color: {ERROR}; }}
QPushButton:pressed {{ background-color: #201215; }}
"""

BTN_NEUTRAL_QSS = f"""
QPushButton {{ background-color: transparent; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px 12px; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border-color: #565F89; color: #F0F3FF; }}
QPushButton:pressed {{ background-color: {BG_SURFACE}; }}
"""

DLG_GHOST_BTN_QSS = f"""
QPushButton {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px 10px; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border-color: {ACCENT}; color: {ACCENT}; }}
"""

### 호환 참조 (main.py / dialogs.py 가 참조하는 이름 — 새 팔레트로 연결)
BAR_PANEL_QSS = f"background-color: {BG_SURFACE}; border: 1px solid {BORDER}; border-radius: 0px;"
LBL_STREAM_QSS = f"color: {FG_DIM}; font-size: {TUI_FONT_QSS_PX}; border: none; background: transparent; font-family: 'JetBrains Mono', monospace;"
LBL_META_QSS = f"color: {ACCENT_ALT}; font-size: {TUI_FONT_QSS_PX}; border: none; background: transparent; font-family: 'JetBrains Mono', monospace;"
CONSOLE_INIT_QSS = CONSOLE_LOG_QSS

BTN_PRIMARY_QSS = BTN_ACTION_QSS        # 다운로드 시작 (액센트 아웃라인)
BTN_INFO_QSS = BTN_NEUTRAL_QSS          # 건너뛰기 (중립)
BTN_SETTINGS_FONT_QSS = BTN_NEUTRAL_QSS # 설정 (중립)
BTN_EXIT_DANGER_QSS = BTN_DANGER_QSS    # 종료 확인 (에러 아웃라인)
BTN_GRID_QSS = BTN_NEUTRAL_QSS          # 쿠키 소스 그리드
BTN_CLOSE_QSS = BTN_NEUTRAL_QSS         # 다이얼로그 닫기

### ── [v4.0.0 TaskCard] 4줄 고정 조판 및 아이스 화이트 기호 버튼 SSOT ──
TASK_CARD_H = int(3 * TUI_ROW_H)         # 54px 고정 높이 (U-4c1 L4 소멸)
SYM_BTN_WHITE = "#F0F3FF"                # 아이스 화이트 기본 기호색
SYM_BTN_DIM = "#737AA2"                  # 딤 기호색

TUI_SYM_BTN_QSS = f"""
QPushButton[tuiRole="sym-btn"] {{
    background-color: transparent;
    border: none;
    color: {SYM_BTN_WHITE};
    font-family: 'JetBrains Mono', monospace;
    font-size: 13px;
    padding: 1px 4px;
    border-radius: 2px;
    min-width: 18px;
    max-height: 18px;
}}
QPushButton[tuiRole="sym-btn"]:hover {{
    background-color: {BG_HOVER};
    color: {SYM_BTN_WHITE};
}}
QPushButton[tuiRole="sym-btn"]:pressed {{
    background-color: #181B25;
    color: {ACCENT};
}}
QPushButton[tuiRole="sym-btn"][variant="dim"] {{
    color: {SYM_BTN_DIM};
}}
QPushButton[tuiRole="sym-btn"][variant="dim"]:hover {{
    color: {SYM_BTN_WHITE};
    background-color: {BG_HOVER};
}}
QPushButton[tuiRole="sym-btn"][variant="danger"]:hover {{
    color: #F7768E;
    background-color: #2D1820;
}}
"""

TASK_CARD_QSS = """
QFrame[tuiRole="task-card"] {
    background-color: transparent;
    border: none;
    border-bottom: 1px dashed #202435;
    padding: 0px;
    margin: 0px;
}
QScrollArea#task_list_scroll {
    background-color: transparent;
    border: none;
}
"""