### theme.py - TUI-inspired fzf 스타일 테마 (Dark Terminal Palette)
""" UI 스킨 문자열은 이 모듈에서만 정의한다. main.py / dialogs.py / log_console.py 는 여기서 임포트해 사용한다. """

from PySide6.QtGui import QFont

# ── TUI 폰트 SSOT 상수 ──
# Windows: DirectWrite 보정 필요 — px 단일화 + 힌팅 해제 + 회색조 AA + DemiBold 보상.
# macOS: Core Text에 위임 — 힌팅/AA를 손대지 않고 시스템이 그리게 둔다.
# [Noto Color Emoji 파일럿] 말미 고정 — CJK는 앞순위 Gothic이 선점하고, SMP 이모지만
# Noto로 떨어진다. 순서 변경 시 폴백 실측(test_noto_emoji_fallback)부터.
TUI_FONT_PX = 12
TUI_ROW_H = 18.0  # visual row 고정 높이 (분포 실측 승인, LAY-3b)
TUI_FONT_PT = 10  # 하위 호환용 참고값 (신규 코드는 TUI_FONT_PX 사용)
TUI_FONT_QSS_PX = f"{TUI_FONT_PX}px"
TUI_FONT_WEIGHT = QFont.Weight.DemiBold
TUI_FONT_WEIGHT_MACOS = QFont.Weight.Normal
TUI_FONT_FAMILIES = ["Cascadia Mono", "Malgun Gothic", "맑은 고딕", "Apple SD Gothic Neo", "Noto Color Emoji"]
TUI_FONT_FAMILIES_MACOS = ["Cascadia Mono", "Apple SD Gothic Neo", "Noto Color Emoji"]


def get_tui_font(size: int = 10, weight: QFont.Weight | None = None) -> QFont:
    """TUI 전역 폰트 SSOT (SPEC-2026-UI-002).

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
    font = QFont("Cascadia Mono")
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
    """macOS 전용 — Cascadia Mono 통일 + Core Text 위임. 힌팅/AA 미지정, 자간 미조정."""
    if weight is None:
        weight = TUI_FONT_WEIGHT_MACOS
    font = QFont("Cascadia Mono")
    font.setFamilies(TUI_FONT_FAMILIES_MACOS)
    if size == 10:
        font.setPixelSize(TUI_FONT_PX)
    else:
        font.setPointSize(size)
    font.setWeight(weight)
    return font

### 색상 팔레트 (fzf-inspired dark terminal)
BG_WINDOW = "#0d0d0d"        # 메인/다이얼로그 콘솔 톤
BG_SURFACE = "#1a1a1a"       # 패널 배경
BG_CONSOLE = "#0d0d0d"       # 콘솔 배경
BG_HOVER = "#252526"         # 호버 배경
FG_TEXT = "#cccccc"          # 기본 전경
FG_DIM = "#888888"           # 딤 텍스트
BORDER = "#282828"           # 테두리
ACCENT = "#4ec9b0"           # 액센트 (청록)
ACCENT_ALT = "#ce9178"       # 보조 액센트 (주황)
ERROR = "#E06C75"            # 에러 레드 (One Dark 소프트 — SPEC-2026-UI-002)
                             # [2026-10-09] 종전 #FF5555에서 완화. 배경 대비 6.08:1 유지,
                             # YouTube 브랜드(#FF0000, 순수)와 변별된다.
WARN = "#e5c07b"             # 경고 옐로
SUCCESS = "#00D8B4"          # 성공 민트 (SPEC-2026-UI-002)

### MainWindow 전역 스타일 (fzf border-line aesthetic)
MAIN_WINDOW_QSS = f"""
QMainWindow, QDialog {{ background-color: {BG_WINDOW}; color: {FG_TEXT}; font-family: 'Cascadia Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QLabel {{ color: {FG_TEXT}; font-family: 'Cascadia Mono', monospace; }}
QPushButton {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px 12px; font-family: 'Cascadia Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border-color: {ACCENT}; }}
QPushButton:pressed {{ background-color: #333333; }}
QPushButton:disabled {{ background-color: #1a1a1a; color: #555555; border-color: #333333; }}
QLineEdit {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 6px 10px; font-family: 'Cascadia Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QLineEdit:focus {{ border: 1px solid {ACCENT}; }}
QProgressBar {{ text-align: center; border: none; background-color: {BG_SURFACE}; height: 4px; color: transparent; }}
QProgressBar::chunk {{ background-color: {ACCENT}; }}
QScrollBar:vertical {{ border: none; background: transparent; width: 6px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; min-height: 20px; border-radius: 0px; }}
QScrollBar::handle:vertical:hover {{ background: #555555; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
QListWidget {{ background-color: {BG_CONSOLE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; font-family: 'Cascadia Mono', monospace; font-size: {TUI_FONT_QSS_PX}; outline: none; }}
QListWidget::item {{ padding: 3px 6px; border: none; }}
QListWidget::item:hover {{ background-color: {BG_HOVER}; }}
QListWidget::item:selected {{ background-color: #1d3a34; color: {ACCENT}; }}
QSplitter::handle {{ background-color: {BORDER}; }}

/* ── [v4.0.0 TaskCard] 4줄 고정 조판 및 순백 모노크롬 기호 버튼 스타일 ── */
QFrame[tuiRole="task-card"] {{
    background-color: transparent;
    border: none;
    border-bottom: 1px dashed #202020;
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
    color: #ffffff;
    font-family: 'Cascadia Mono', monospace;
    font-size: 13px;
    padding: 1px 4px;
    border-radius: 2px;
    min-width: 18px;
    max-height: 18px;
}}
QPushButton[tuiRole="sym-btn"]:hover {{
    background-color: {BG_HOVER};
    color: #ffffff;
}}
QPushButton[tuiRole="sym-btn"]:pressed {{
    background-color: #333333;
    color: {ACCENT};
}}
QPushButton[tuiRole="sym-btn"][variant="dim"] {{
    color: #777777;
}}
QPushButton[tuiRole="sym-btn"][variant="dim"]:hover {{
    color: #ffffff;
    background-color: {BG_HOVER};
}}
QPushButton[tuiRole="sym-btn"][variant="danger"]:hover {{
    color: #ff7777;
    background-color: #331818;
}}

/* ── 카드 내부 요소 전용 타이포그래피 및 배지 ── */
QLabel[tuiRole="gutter-yt"] {{ color: #ff5252; font-weight: bold; }}
QLabel[tuiRole="gutter-chz"] {{ color: #00e59a; font-weight: bold; }}
QLabel[tuiRole="gutter-default"] {{ color: #5f6a72; font-weight: bold; }}
QLabel[tuiRole="sep"] {{ color: #5f6a72; }}
QLabel[tuiRole="card-lead"] {{ color: #ffffff; }}
QLabel[tuiRole="badge-ready"] {{ color: #4ec9b0; background-color: #1a2924; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="badge-run"] {{ color: #7aa2f7; background-color: #162438; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="badge-done"] {{ color: #00d8b4; background-color: #142e26; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="badge-pause"] {{ color: #e5c07b; background-color: #332b16; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="badge-fail"] {{ color: #e06c75; background-color: #361c1e; padding: 0px 4px; border-radius: 2px; font-weight: bold; }}
QLabel[tuiRole="card-dim"] {{ color: #808592; }}
QLabel[tuiRole="card-struct"] {{ color: #5f6a72; }}
QLabel[tuiRole="kind-vod"] {{ color: #7aa2f7; }}
QLabel[tuiRole="kind-live"] {{ color: #00d8b4; }}
QLabel[tuiRole="kind-streamed"] {{ color: #41a7b3; }}
QLabel[tuiRole="kind-shorts"] {{ color: #ce9178; }}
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
QScrollBar::handle:vertical:hover {{ background: #444444; }}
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
    border-bottom: 1px solid #333333;
    color: #dcdcdc;
    font-size: {TUI_FONT_QSS_PX};
    padding: 4px 0px 4px 0px;
    selection-background-color: #264f78;
}}
QLineEdit#url_input:focus {{
    border-bottom: 1px solid #4ec9b0;
}}
QLineEdit#url_input[validationState="valid"] {{
    border-bottom: 1px solid #4ec9b0;
}}
QLineEdit#url_input[validationState="partial"] {{
    border-bottom: 1px solid #4ec9b0;
}}
QLineEdit#url_input[validationState="invalid"] {{
    border-bottom: 2px solid #e5c07b;
}}
"""

### 간결 로그 색 위계
LOG_COLOR_SUCCESS = SUCCESS
LOG_COLOR_ERROR = ERROR
LOG_COLOR_WARN = WARN
LOG_COLOR_INFO = "#b0b6bc"   # 회백 — 정보성 헤더
LOG_COLOR_STRUCT = "#5f6a72"  # 트리 글리프·라벨 (딤 그레이)
LOG_COLOR_VALUE = "#e8eaed"   # 트리 값·일반 텍스트
LOG_COLOR_DIM = FG_DIM
LOG_COLOR_ACCENT = ACCENT
LOG_COLOR_ACCENT_ALT = ACCENT_ALT

### 포맷 ID 강조색 (v4.0.0[13] → 2026-10-09 B안 → 당일 철회)
#
# [왜 전용 상수인가] 종전 스펙 줄 ID 는 `LOG_COLOR_FETCH` 를 썼다. 그런데 그
# 상수는 `SUCCESS` 의 재사용 별칭이고 이름은 "수집 중" 이다. 즉 **의미가 다른
# 두 용도가 한 색을 공유**하고 있었다. 다른 코드가 FETCH 를 손보면 ID 색까지
# 함께 바뀌어, 어느 쪽이 바뀌는지 알 수 없는 재발 구조가 된다.
#
# [색 변경 — 사용자 판단 (2026-10-05)]
# 민트(#00D8B4) 는 값색(#e8eaed) 대비 1.52:1 이라 노랗게 튀었다. 사용자는
# "명확한 분리로 튀는 것보다 흰색에 가깝되 ID 는 식별되는 색" 을 원했다.
#
#   후보        배경 대비   값색 대비   값색 ΔE   팔레트 최소ΔE
#   민트 00D8B4   10.6:1      1.52:1       240         0
#   라벤더 b4a7ff  9.2:1      1.76:1        87       131  ← 채택
#   리프   a8e6a3  13.4:1      1.20:1        98        82
#
# 라벤더는 파스텔 후보 중 값색 대비가 가장 높고(값에 덜 묻힘), 기존 팔레트
# (청록·주황·옐로·레드)와는 가장 멀다(ΔE 131). 민트보다 튀지 않으면서
# 식별은 유지되는 지점이 여기다.
#
# [B안 철회 — 사용자 지시 (2026-10-09)]
# 서브톤(#808592)은 코덱 회색과 동색이라 ID가 묻혀 "색 미적용"처럼 보였다.
# 기능 회귀는 없음(값·매핑·테스트 전부 정상). ID+괄호+태그 전부 라벤더로 복귀.
#
# [라벤더 복원 — 사용자 확정 (2026-10-10)]
# 분홍(#e8a7c3)의 붉은기(FAIL/에러 오인)를 탈피하고 차분한 뮤트 라벤더로 정돈.
# 배경 9.2:1·값색 1.76:1.
LOG_COLOR_FORMAT_ID = "#b4a7ff"  # 라벤더 — 스펙 줄 format_id 전용
LOG_COLOR_CHECK = "#00D8B4"  # 민트 — ENTRY 체크박스 전용 (별칭 재사용 금지)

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

### 미디어 종류색 (2026-10-09 — pick `.t-*` 어휘를 카드로 확장)
#
# pick 미리보기(entry_pick_preview.html)가 이미 종류별 색을 쓰므로 카드도
# 같은 어휘를 따른다. 각자 전용 상수 — 상태색과 공유하지 않는다.
# CLIP/AUDIO 는 전용색 없이 subtle 유지 (마이너 종류).
# [A-1 AUDIO KIND 주의] `AUDIO` 종류(음원 콘텐츠) 자체는 여전히 subtle이다.
# 아래 핑크는 종류가 아니라 **오디오 전용 모드**(`audio_only` 설정) 표시 전용 —
# `kind_audioonly` 역할로만 쓴다 (RES 슬롯 한정). ID 분홍(#e8a7c3)이 라벤더로
# 이사간 뒤 빈 자리다 (2026-10-10 사용자 지정).
LOG_COLOR_KIND_SHORTS = "#ce9178"  # 주황 — SHORTS 전용
LOG_COLOR_KIND_LIVE = "#00D8B4"  # 민트 — LIVE 전용 (on-air)
LOG_COLOR_KIND_STREAMED = "#41A7B3"  # 테일틸 — STREAMED 전용 (종료 live 아카이브)
# [2026-10-11 사용자 지정] VOD 파랑(#7AA2F7)과 LIVE 민트(#00D8B4) 사이.
# 치지직·유튜브 동일 공식. 비활성 live행 틴트도 이 색.
LOG_COLOR_KIND_PLAYLIST = "#b4a7ff"  # 연보라 — Playlist 전용 (ID 에서 이관)
LOG_COLOR_KIND_AUDIOONLY = "#e8a7c3"  # 핑크 — AUDIO ONLY 모드 전용 (A-1)

### 프로그레스 바 3색 (A-F5 — 기존 값 단일 출처화)
LOG_COLOR_BAR_FILLED = "#E5E5E5"
LOG_COLOR_BAR_HEAD = "#00D8B4"
LOG_COLOR_BAR_EMPTY = "#383838"

# [2026-10-09] TUI 단일 태그 컬럼 브랜드색 — 태그 토큰에만, verdict 중립줄에만.
# 에러줄은 태그 브랜드 유지 + 본문 에러레드, 복구줄은 전행 주황이 덮어쓴다.
# 겹침 허용: 컬럼 위치 + 태그 텍스트가 함께 식별하므로 hue 근접은 무해.
# 단 에러레드 계열(#FF5555/#E06C75)은 YOUTUBE 태그에만 (오도 방지).
# [2026-10-13] YT/CHZZK 톤다운 (Tokyo Night 조화, 사용자 확정):
# YT #FF0000→#FF5252 (bg 6.09, ERROR #E06C75와 채도 분리),
# CHZZK #00FFA3→#00E59A (bg 11.73, 네온 glare 완화).
LOG_COLOR_TAG_YOUTUBE = "#FF5252"   # YouTube 톤다운 — bg 6.09:1
LOG_COLOR_TAG_CHZZK = "#00E59A"     # Chzzk 톤다운 — bg 11.73:1
LOG_COLOR_TAG_TWITCH = "#9146FF"    # Twitch 브랜드 — bg 4.2:1 (토큰 한정 허용)
LOG_COLOR_TAG_TIKTOK = "#25F4EE"    # TikTok 시안
LOG_COLOR_TAG_NAVER = "#03C75A"     # Naver 그린
LOG_COLOR_TAG_SOOP = "#0080FF"      # SOOP(아프리카) 블루
LOG_COLOR_TAG_BILI = "#FB7299"      # bilibili 핑크

### 분석 카드 강조색 (E4 — A안)
#
# [색 결정 — 사용자 확정 (2026-10-07)]
# 불릿+해상도는 스카이블루(게이지 헤드 민트와 겹치지 않게), 코덱·BR은 서브 그레이,
# 상태는 어두운 슬레이트. ID는 기존 라벤더 유지(계량 계약 고정).
LOG_COLOR_CARD_ACCENT = "#7AA2F7"  # VOD 종류 (불릿·해상도는 리드로 이관)
LOG_COLOR_CARD_DIM = "#808592"  # 코덱·비트레이트
LOG_COLOR_CARD_SUBTLE = "#565F89"  # 상태(KIND·avail)

### 카드 리드(▪·해상도) 전용색 (2026-10-10)
#
# 다운로드 핵심 1순위 정보인 해상도(1080p 등)를 선명한 순백(#ffffff)으로 부각.
# 배경 대비 21:1 최고 가독성.
LOG_COLOR_CARD_LEAD = "#ffffff"  # 리드(▪·해상도) 전용 — 고대비 순백

### 목록 카드 색 (2026-10-11 — 사용자 확정)
#
# 단일 메타 행 해상도는 #a9b8d0 (big dot 포함). 목록 KIND 태그
# (PLAYLIST·TXT·채널탭)는 순백 #ffffff 단일 (다중다운로드 헤드태그 통일).
LOG_COLOR_CARD_RES = "#a9b8d0"  # 단일 L2 리드(▪·해상도)
LOG_COLOR_KIND_LIST = "#ffffff"  # 목록 KIND 거터 태그 (순백 단일)

### 버튼 QSS — 새 팔레트 단일 출처
BTN_ACTION_QSS = f"""QPushButton {{ background-color: {BG_SURFACE}; color: {ACCENT}; border: 1px solid {ACCENT}; border-radius: 0px; padding: 6px 16px; font-family: 'Cascadia Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: #2a3a35; }}
QPushButton:pressed {{ background-color: #1a2a25; }}
QPushButton:disabled {{ background-color: #1a1a1a; color: #555555; border-color: #333333; }}
"""

BTN_DANGER_QSS = f"""QPushButton {{ background-color: {BG_SURFACE}; color: {ERROR}; border: 1px solid {ERROR}; border-radius: 0px; padding: 6px 16px; font-family: 'Cascadia Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: #3a2525; }}
QPushButton:pressed {{ background-color: #2a1515; }}
QPushButton:disabled {{ background-color: #1a1a1a; color: #555555; border-color: #333333; }}
"""

BTN_NEUTRAL_QSS = f"""QPushButton {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 6px 16px; font-family: 'Cascadia Mono', monospace; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: {BG_HOVER}; }}
QPushButton:disabled {{ background-color: #1a1a1a; color: #555555; border-color: #333333; }}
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
    border: 1px solid #2a2a2a;
    border-radius: 6px;
    margin-top: 10px;
    padding: 8px;
    background-color: #0d0d0d;
}}
QGroupBox.tui-panel::title {{
    subcontrol-origin: margin;
    subcontrol-position: top center;
    padding: 0 8px;
    background-color: #0d0d0d;
    color: #4ec9b0;
    font-size: {TUI_FONT_QSS_PX};
    font-weight: bold;
}}
QLabel {{ color: #cccccc; font-size: {TUI_FONT_QSS_PX}; }}
QCheckBox {{ color: #d4d4d4; spacing: 6px; }}
QCheckBox::indicator {{
    width: 14px; height: 14px;
    border: 1px solid #2a2a2a;
    background: #161616;
    border-radius: 2px;
}}
QCheckBox::indicator:checked {{
    background: #4ec9b0;
    border-color: #4ec9b0;
}}
QPushButton {{
    background: #161616;
    color: #d4d4d4;
    border: 1px solid #2a2a2a;
    padding: 4px 12px;
    font-size: {TUI_FONT_QSS_PX};
}}
QPushButton:hover {{
    border-color: #4ec9b0;
    color: #4ec9b0;
}}
"""

DIALOG_BG_QSS = f"background-color: {BG_WINDOW}; color: {FG_TEXT}; font-size: {TUI_FONT_QSS_PX};"
# [v4.0.0][13] F12 상세 로그 전용. TUI와 같은 값색(LOG_COLOR_VALUE)을 쓴다.
#
# [왜 TE_CONTENT_QSS를 고치지 않았나] TE_CONTENT_QSS는 쿠키 다이얼로그가
# 함께 쓰는 공유 상수라 색을 바꾸면 저쪽까지 영향을 준다. F12만 TUI 톤에
# 맞추자는 이번 요구의 범위는 F12이므로 전용 상수를 둔다.
#
# [참고 — 기존 결함] TE_CONTENT_QSS는 이 파일에 **두 번 정의**돼 있다
# (148행 `= CONSOLE_LOG_QSS`, 261행). 파이썬은 후정이 이기므로 261행이
# 148행을 조용히 덮어쓴다. 중복 정리는 별건으로 다룬다.
F12_CONTENT_QSS = f"background-color: {BG_CONSOLE}; color: {LOG_COLOR_VALUE}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px;"
TE_CONTENT_QSS = f"background-color: {BG_CONSOLE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px;"
DLG_SECTION_TITLE_QSS = f"font-weight: bold; border: none; background: transparent; color: {ACCENT};"
DLG_STATUS_QSS = f"color: {FG_DIM}; border: none; background: transparent;"
DLG_GHOST_BTN_QSS = f"""
QPushButton {{ background-color: {BG_SURFACE}; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px 10px; font-size: {TUI_FONT_QSS_PX}; font-family: 'Cascadia Mono', monospace; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border-color: {ACCENT}; }}
QPushButton:disabled {{ background-color: #1a1a1a; color: #555555; border-color: #333333; }}
"""

SETTINGS_SCROLL_QSS = f"""
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 6px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 0px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #555555; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""

### MainWindow TUI 스타일 (Hyper-Minimal Modern TUI — flat, borderless, mono)
### ──────────────────────────────────────────────────────────────
# ── TUI_STYLE (메인 윈도우 및 설정창 공용) ──
TUI_STYLE = f"""
QWidget, QMainWindow {{
    background-color: #0d0d0d;
    color: #cccccc;
    font-size: {TUI_FONT_QSS_PX};
}}

QGroupBox.tui-panel {{
    border: none;
    border-radius: 0px;
    margin-top: 0px;
    padding: 8px 0px 8px 0px;
    background-color: #0d0d0d;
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
    color: #ce9178;
    font-size: {TUI_FONT_QSS_PX};
    padding: 2px 6px;
}}

QPushButton[class="tui-tag"]:hover {{
    color: #ffffff;
    background-color: #252526;
    border-radius: 2px;
}}

QPushButton[class="tui-tag"]:pressed {{
    color: #4ec9b0;
}}

QLineEdit#url_input::placeholder {{ color: #555555; }}

QLineEdit#url_input {{
    background-color: transparent;
    border: none;
    border-bottom: 1px solid #333333;
    color: #dcdcdc;
    font-size: {TUI_FONT_QSS_PX};
    padding: 4px 0px 4px 0px;
    selection-background-color: #264f78;
}}

QLineEdit#url_input:focus {{
    border-bottom: 1px solid #4ec9b0;
}}

/* [v3.12.8 BUG-4] 입력 유효성 색은 ActionBar가 setProperty로 주입한다.
   테마 QSS를 통째로 덮어쓰지 않고 색만 바꿔야 :focus 규칙이 살아 있다. */
QLineEdit#url_input[validationState="valid"] {{
    border-bottom: 1px solid #4ec9b0;
}}
QLineEdit#url_input[validationState="partial"] {{
    border-bottom: 1px solid #4ec9b0;
}}
QLineEdit#url_input[validationState="invalid"] {{
    border-bottom: 2px solid #e5c07b;
}}

QPlainTextEdit#console_log, QTextEdit#console_log {{
    background-color: #0d0d0d;
    border: none;
    color: #d4d4d4;
    font-size: {TUI_FONT_QSS_PX};
    line-height: 1.3;
}}

QScrollBar:vertical {{
    border: none;
    background: #0d0d0d;
    width: 6px;
}}

QScrollBar::handle:vertical {{
    background: #333333;
    border-radius: 3px;
    min-height: 20px;
}}

QScrollBar::handle:vertical:hover {{
    background: #555555;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""

# ── 플랫 TUI 버튼 3종 (TUI_FONT_QSS_PX 일괄 매칭) ──
BTN_EXIT_DANGER_QSS = f"""
QPushButton {{ background-color: transparent; color: {ERROR}; border: 1px solid #5a1d1d; border-radius: 0px; padding: 4px 12px; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: #3a1515; border-color: {ERROR}; }}
QPushButton:pressed {{ background-color: #2a0f0f; }}
"""

BTN_NEUTRAL_QSS = f"""
QPushButton {{ background-color: transparent; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px 12px; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border-color: #555555; color: #ffffff; }}
QPushButton:pressed {{ background-color: #141414; }}
"""

DLG_GHOST_BTN_QSS = f"""
QPushButton {{ background-color: #141414; color: {FG_TEXT}; border: 1px solid {BORDER}; border-radius: 0px; padding: 4px 10px; font-size: {TUI_FONT_QSS_PX}; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border-color: {ACCENT}; color: {ACCENT}; }}
"""

### 호환 참조 (main.py / dialogs.py 가 참조하는 이름 — 새 팔레트로 연결)
BAR_PANEL_QSS = f"background-color: {BG_SURFACE}; border: 1px solid {BORDER}; border-radius: 0px;"
LBL_STREAM_QSS = f"color: {FG_DIM}; font-size: {TUI_FONT_QSS_PX}; border: none; background: transparent; font-family: 'Cascadia Mono', monospace;"
LBL_META_QSS = f"color: {ACCENT_ALT}; font-size: {TUI_FONT_QSS_PX}; border: none; background: transparent; font-family: 'Cascadia Mono', monospace;"
CONSOLE_INIT_QSS = CONSOLE_LOG_QSS

BTN_PRIMARY_QSS = BTN_ACTION_QSS        # 다운로드 시작 (액센트 아웃라인)
BTN_INFO_QSS = BTN_NEUTRAL_QSS          # 건너뛰기 (중립)
BTN_SETTINGS_FONT_QSS = BTN_NEUTRAL_QSS # 설정 (중립)
BTN_EXIT_DANGER_QSS = BTN_DANGER_QSS    # 종료 확인 (에러 아웃라인)
BTN_GRID_QSS = BTN_NEUTRAL_QSS          # 쿠키 소스 그리드
BTN_CLOSE_QSS = BTN_NEUTRAL_QSS         # 다이얼로그 닫기

### ── [v4.0.0 TaskCard] 4줄 고정 조판 및 순백 모노크롬 기호 버튼 SSOT ──
TASK_CARD_H = int(4 * TUI_ROW_H)         # 72px 고정 높이 (ADR-17-02)
SYM_BTN_WHITE = "#ffffff"                # 순백 모노크롬 기본 기호색
SYM_BTN_DIM = "#777777"                  # 딤 기호색

TUI_SYM_BTN_QSS = f"""
QPushButton[tuiRole="sym-btn"] {{
    background-color: transparent;
    border: none;
    color: {SYM_BTN_WHITE};
    font-family: 'Cascadia Mono', monospace;
    font-size: 13px;
    padding: 1px 4px;
    border-radius: 2px;
    min-width: 18px;
    max-height: 18px;
}}
QPushButton[tuiRole="sym-btn"]:hover {{
    background-color: {BG_HOVER};
    color: #ffffff;
}}
QPushButton[tuiRole="sym-btn"]:pressed {{
    background-color: #333333;
    color: {ACCENT};
}}
QPushButton[tuiRole="sym-btn"][variant="dim"] {{
    color: {SYM_BTN_DIM};
}}
QPushButton[tuiRole="sym-btn"][variant="dim"]:hover {{
    color: #ffffff;
    background-color: {BG_HOVER};
}}
QPushButton[tuiRole="sym-btn"][variant="danger"]:hover {{
    color: #ff7777;
    background-color: #331818;
}}
"""

TASK_CARD_QSS = """
QFrame[tuiRole="task-card"] {
    background-color: transparent;
    border: none;
    border-bottom: 1px dashed #202020;
    padding: 0px;
    margin: 0px;
}
QScrollArea#task_list_scroll {
    background-color: transparent;
    border: none;
}
"""