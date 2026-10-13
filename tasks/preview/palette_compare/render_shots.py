"""실제 앱 위젯을 오프스크린으로 띄워 화면을 PNG로 저장한다.

사용: python render_shots.py <출력 디렉터리>   (cwd = 렌더할 minint 소스 루트)
before/after는 같은 스크립트를 서로 다른 소스 루트(원본 / 색 치환본)에서 돌려 얻는다.
HOME을 임시 디렉터리로 바꿔 사용자 설정을 건드리지 않는다.
"""
import array
import collections
import json
import os
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["HOME"] = tempfile.mkdtemp(prefix="minint_home_")
sys.path.insert(0, os.getcwd())

from unittest.mock import patch  # noqa: E402

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
from PySide6.QtGui import QFontDatabase  # noqa: E402

# main()과 동일한 기동 순서 — 번들 폰트 등록 → app.setFont(get_tui_font) (OS별 후보정 포함)
QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
app = QApplication([])
for _fp in [p for p in os.environ.get("MININT_FONT_FILES", "").split(os.pathsep) if p]:
    _id = QFontDatabase.addApplicationFont(_fp)
    print("font", os.path.basename(_fp), "->", QFontDatabase.applicationFontFamilies(_id), flush=True)
_noto = os.path.join(os.getcwd(), "assets", "NotoColorEmoji-Regular.ttf")
if os.path.exists(_noto):
    QFontDatabase.addApplicationFont(_noto)

from minint.core.task_model import BatchGroup, DownloadTask, TaskState  # noqa: E402
from minint.ui.main_window import MainWindow  # noqa: E402
from minint.ui import task_card_console as tcc  # noqa: E402
from minint.ui import theme  # noqa: E402

if os.environ.get("MININT_WEIGHT"):  # 굵기 비교용 — macOS 기본 굵기 상수를 덮어쓴다
    from PySide6.QtGui import QFont
    theme.TUI_FONT_WEIGHT_MACOS = QFont.Weight(int(os.environ["MININT_WEIGHT"]))
app.setFont(theme.get_tui_font(10))
print("app font:", app.font().family(), app.font().weight(), app.font().pixelSize(), flush=True)


def pump(n=3):
    for _ in range(n):
        app.processEvents()


def snap(widget, name):
    pump()
    pix = widget.grab()
    pix.save(os.path.join(OUT, name + ".png"))
    img = pix.toImage().convertToFormat(QImage.Format_RGB32)
    ptr = img.constBits()
    arr = array.array("I")
    arr.frombytes(bytes(ptr)[: img.sizeInBytes()])
    hist = collections.Counter(arr)
    out = {"#%06x" % (k & 0xFFFFFF): v for k, v in hist.items() if v >= 3}
    with open(os.path.join(OUT, name + ".hist.json"), "w") as f:
        json.dump({"w": img.width(), "h": img.height(), "hist": out}, f)
    print("saved", name, widget.size().width(), widget.size().height(), flush=True)


def make_window():
    with patch.object(MainWindow, "_start_update_check", lambda self: None):
        w = MainWindow()
    w.resize(1100, 760)
    w.show()
    pump()
    return w


def task(**kw):
    base = dict(
        url="https://youtu.be/k9Xm2P80aL", task_id="k9Xm2P80aL", platform="YOUTUBE",
        author="Studio 4SHOP", title="지하 70m 승강장의 기묘한 역 도아이역",
        resolution="1080p60", kind="VOD", vcodec="AV1 2.8M", acodec="OPUS 128k",
        format_id="401+251", state=TaskState.READY,
    )
    base.update(kw)
    return DownloadTask(**base)


# ── 메인 윈도우 ──────────────────────────────────────────────
w = make_window()
snap(w, "main_idle")

con = w.console
tasks = [
    task(task_id="t_ready", url="https://youtu.be/AAAAAAAAAAA", state=TaskState.READY),
    task(task_id="t_down", url="https://youtu.be/BBBBBBBBBBB", state=TaskState.DOWNLOADING,
         progress_pct=42.0, speed="8.4MiB/s", eta="00:31", title="Lo-fi 코딩 음악 24시간 플레이리스트",
         author="Chill Beats", resolution="1080p30", vcodec="AVC 4.1M", acodec="AAC 128k", format_id="137+140"),
    task(task_id="t_pause", url="https://youtu.be/CCCCCCCCCCC", state=TaskState.PAUSED,
         progress_pct=67.0, title="일시정지된 영상", resolution="720p60", vcodec="VP9 2.1M"),
    task(task_id="t_done", url="https://youtu.be/DDDDDDDDDDD", state=TaskState.FINISHED,
         progress_pct=100.0, title="다운로드 완료된 영상", resolution="2160p60", vcodec="AV1 12M",
         file_path="/Users/me/Downloads/done.mp4", file_size=734003200),
    task(task_id="t_fail", url="https://youtu.be/EEEEEEEEEEE", state=TaskState.FAILED,
         progress_pct=12.0, title="실패한 영상", error_msg="HTTP Error 403: Forbidden", error_code="HTTP_403"),
    task(task_id="t_live", url="https://chzzk.naver.com/live/xxx", platform="CHZZK", kind="LIVE",
         state=TaskState.DOWNLOADING, title="치지직 라이브 방송", author="스트리머", resolution="1080p",
         vcodec="AVC", acodec="AAC", format_id="1080p", live_step=9),
    task(task_id="t_short", url="https://youtube.com/shorts/FFFFFFFFFFF", kind="SHORTS", state=TaskState.READY,
         title="짧은 영상", resolution="1080p60"),
]
for t in tasks:
    tcc.seed_task_card(con, t)
    con.add_task_separator()

# 배치(재생목록) 카드
try:
    members = [task(task_id=f"b{i}", url=f"https://youtu.be/batch{i:07d}", title=f"멤버 {i}",
                    state=TaskState.FINISHED if i < 2 else TaskState.DOWNLOADING, progress_pct=100 if i < 2 else 35)
               for i in range(4)]
    batch = BatchGroup(title="Lo-fi Playlist", source_url="https://youtube.com/playlist?list=PLxxx",
                       member_ids=[m.task_id for m in members], kind="playlist", platform="YOUTUBE")
    tcc.seed_batch_card(con, batch, members)
    con.add_task_separator()
except Exception as e:  # noqa: BLE001
    print("batch card failed:", repr(e))

# 일반 로그 줄 (정보/에러/경고)
con.append("[INFO] analyzing formats...", is_status=True)
con.append("[ERROR] 다운로드 실패: HTTP Error 403: Forbidden", is_error=True)
w.resize(1100, 1040)
snap(w, "main_cards")

# 포맷 선택기
try:
    w2 = make_window()
    v_list = [
        {"id": "401", "format_id": "401", "height": 2160, "fps": 60, "vcodec": "av01", "tbr": 12000},
        {"id": "400", "format_id": "400", "height": 1440, "fps": 60, "vcodec": "av01", "tbr": 6000},
        {"id": "399", "format_id": "399", "height": 1080, "fps": 30, "vcodec": "av01", "tbr": 3200},
        {"id": "137", "format_id": "137", "height": 1080, "fps": 30, "vcodec": "avc1", "tbr": 4100},
        {"id": "136", "format_id": "136", "height": 720, "fps": 30, "vcodec": "avc1", "tbr": 2100},
    ]
    a_list = [
        {"id": "251", "format_id": "251", "acodec": "opus", "abr": 160, "asr": 48000},
        {"id": "140", "format_id": "140", "acodec": "mp4a.40.2", "abr": 128, "asr": 44100},
        {"id": "139", "format_id": "139", "acodec": "mp4a.40.5", "abr": 48, "asr": 22050},
    ]
    tcc.seed_task_card(w2.console, tasks[0])
    w2._show_pick_menu({"v_list": v_list, "a_list": a_list, "info": {"title": "x"}})
    w2.resize(1100, 760)
    snap(w2, "main_picker")
    w2.hide()
except Exception as e:  # noqa: BLE001
    print("picker failed:", repr(e))

# ── 다이얼로그 ───────────────────────────────────────────────
def dlg(name, factory, size=None, pre=None):
    try:
        d = factory()
        if size:
            d.resize(*size)
        d.show()
        if pre:
            pre(d)
        snap(d, name)
        d.hide()
    except Exception as e:  # noqa: BLE001
        print(name, "failed:", repr(e))


from minint.ui.dialogs.settings import SettingsDialog  # noqa: E402
from minint.ui.dialogs.notice import ExitConfirmDialog, TuiNoticeDialog  # noqa: E402
from minint.ui.dialogs.deps_provisioning import DepsProvisioningDialog  # noqa: E402
from minint.ui.dialogs.cookie import CookieSelectDialog, CookieViewerDialog  # noqa: E402
from minint.ui.dialogs.verbose_log import VerboseLogWindow  # noqa: E402

dlg("dlg_settings", lambda: SettingsDialog(w), (760, 760))


def combo_popup(d):
    from minint.ui.dialogs.custom_combo import CustomComboBox
    cb = d.findChildren(CustomComboBox)[0]
    cb.showPopup()
    pump(5)
    popup = cb.view().window()
    snap(popup, "dlg_settings_combo_popup")
    cb.hidePopup()


dlg("dlg_settings_combo", lambda: SettingsDialog(w), (760, 760), lambda d: combo_popup(d))
dlg("dlg_exit_idle", lambda: ExitConfirmDialog(w, is_running=False))
dlg("dlg_exit_running", lambda: ExitConfirmDialog(w, is_running=True))
dlg("dlg_notice", lambda: TuiNoticeDialog(w, "Notice", "ffmpeg 구성요소 업데이트가 필요합니다.\n지금 진행할까요?", "OK", "Later"))
dlg("dlg_deps", lambda: DepsProvisioningDialog(w))
dlg("dlg_cookie_select", lambda: CookieSelectDialog(w))
dlg("dlg_cookie_viewer", lambda: CookieViewerDialog("Cookies", "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tabc123", w))


def fill_verbose(d):
    try:
        for ln in ["[INFO] start", "[WARN] retry 1/3", "[ERROR] HTTP 403", "[OK] done"]:
            d.append(ln)
    except Exception as e:  # noqa: BLE001
        print("verbose fill", repr(e))


dlg("dlg_verbose", lambda: VerboseLogWindow(w), (800, 500), fill_verbose)

os._exit(0)
