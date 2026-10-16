"""Tokyo Night 80색표 기반 테마 5종 preview (B-THEME-SWAP). 배경 #0D0D0D 고정."""
import html

BG = "#0D0D0D"
SURF = "#12141B"
SURF2 = "#181B25"
BORDER = "#343A52"
TEXT = "#C0CAF5"
DIM = "#737AA2"
DIS = "#565F89"

VARIANTS = [
    {
        "id": "V1", "name": "Tokyo Blue (정통)",
        "story": "도쿄 야경의 간판 블루. primary=Tokyo Blue, path=스틸 딤.",
        "r": dict(primary="#7AA2F7", path="#565F89", fkey="#E0AF68",
                  fid="#BB9AF7", vod="#7DCFFF", shorts="#FF9E64", live="#73DACA",
                  playlist="#9D7CD8", audio="#C678DD",
                  bar_fill="#C0CAF5", bar_head="#7AA2F7", bar_empty="#292E42",
                  success="#9ECE6A", warn="#E0AF68", error="#F7768E",
                  pick="#7AA2F7", spec="#A9B1D6", plat="#FF5252"),
    },
    {
        "id": "V2", "name": "Cyan Signal",
        "story": "네온 시안. primary=Electric Cyan, 정보·ID는 블루로 분리.",
        "r": dict(primary="#7DCFFF", path="#565F89", fkey="#7AA2F7",
                  fid="#7AA2F7", vod="#7DCFFF", shorts="#FF9E64", live="#9ECE6A",
                  playlist="#BB9AF7", audio="#F7768E",
                  bar_fill="#C0CAF5", bar_head="#7DCFFF", bar_empty="#292E42",
                  success="#9ECE6A", warn="#E0AF68", error="#DB4B4B",
                  pick="#7DCFFF", spec="#A9B1D6", plat="#FF5252"),
    },
    {
        "id": "V3", "name": "Violet Dusk",
        "story": "황혼 퍼플. primary=Tokyo Purple, path=뮤트 퍼플.",
        "r": dict(primary="#BB9AF7", path="#7A6AA6", fkey="#E0AF68",
                  fid="#7DCFFF", vod="#BB9AF7", shorts="#FF9E64", live="#9ECE6A",
                  playlist="#C4A7E7", audio="#F7768E",
                  bar_fill="#C0CAF5", bar_head="#BB9AF7", bar_empty="#292E42",
                  success="#9ECE6A", warn="#E0AF68", error="#F7768E",
                  pick="#BB9AF7", spec="#A9B1D6", plat="#FF5252"),
    },
    {
        "id": "V4", "name": "Ember Flare",
        "story": "난색 주도. primary=Orange, 정보=시안으로 차갑게 분리.",
        "r": dict(primary="#FF9E64", path="#565F89", fkey="#7DCFFF",
                  fid="#BB9AF7", vod="#FF9E64", shorts="#D19A66", live="#73DACA",
                  playlist="#9D7CD8", audio="#C678DD",
                  bar_fill="#C0CAF5", bar_head="#FF9E64", bar_empty="#292E42",
                  success="#9ECE6A", warn="#E0AF68", error="#DB4B4B",
                  pick="#FF9E64", spec="#A9B1D6", plat="#FF5252"),
    },
    {
        "id": "V5", "name": "Mint Terminal",
        "story": "터미널 민트. primary=Teal, 에러는 Tokyo Red로 분리.",
        "r": dict(primary="#73DACA", path="#565F89", fkey="#FF9E64",
                  fid="#BB9AF7", vod="#7DCFFF", shorts="#FF9E64", live="#73DACA",
                  playlist="#9D7CD8", audio="#C678DD",
                  bar_fill="#C0CAF5", bar_head="#73DACA", bar_empty="#292E42",
                  success="#9ECE6A", warn="#E0AF68", error="#DB4B4B",
                  pick="#73DACA", spec="#A9B1D6", plat="#FF5252"),
    },
]

BAR = "━" * 24
FONT = '"JetBrains Mono", monospace'


def topbar(r):
    return f"""<div class="row"><b style="color:{r['success']}">Path</b> <span style="color:{DIM}">/Users/jskim/Downloads</span><span class="right"><span style="color:{r['fkey']}">F1 Path</span> · <span style="color:{r['fkey']}">F2 Open</span> · <span style="color:{r['fkey']}">F3 Settings</span> · <span style="color:{r['fkey']}">F12 Log</span></span></div>
<div class="row"><b style="color:{r['primary']}">&gt;</b> <span class="urlbox">https://www.youtube.com/watch?v=wOQS6PHda4M</span><span class="right"><span style="color:{r['fkey']}">F4 .txt</span> | Format | ESC Clear | &#8629; Start</span></div>"""


def console(r):
    return f"""<div class="row"><span style="color:{TEXT}">Minint v4.0.0</span></div>
<div class="row"><span style="color:{TEXT}">environment ready</span></div>
<div class="row"><b style="color:{r['plat']}">YOUTUBE</b>     <span style="color:{TEXT}">[grapefruit] · The Chameleon - Links (1995)</span></div>
<div class="row"><span style="color:{DIM}">            ▪ 1080p60 </span><b style="color:{r['vod']}">VOD</b><span style="color:{r['spec']}"> AV1 120k · OPUS 127k · 48kHz</span> <span style="color:{r['fid']}">(399+251)</span></div>
<div class="row"><span style="color:{r['bar_fill']}">{BAR}</span><span style="color:{DIM}"> · done (17.2 MB) · [dc2dz6SPcTM]</span></div>
<div class="row"><b style="color:{r['primary']}">&gt; | R | / | L | C | O | X</b></div>
<div class="row"><span style="color:{r['error']}">ANALYSIS ERROR: bot check - retry shortly (F12)</span></div>
<div class="row"><span style="color:{r['warn']}">ANALYSIS RETRYING: bot check - starting pot server...</span></div>"""


def settings(r):
    return f"""<div class="dlg"><div class="dlgtitle" style="color:{TEXT}">Settings (F3)</div>
<div class="row"><span style="color:{DIM}">Download folder</span>  <span class="urlbox">/Users/jskim/Downloads</span></div>
<div class="row"><span style="color:{DIM}">Max resolution</span>  <span class="combo">1080p ▾</span></div>
<div class="row"><span style="color:{r['primary']}">[x]</span><span style="color:{TEXT}"> Save format picker choice</span>  <span style="color:{r['primary']}">[ ]</span><span style="color:{TEXT}"> Auto retry on 403</span></div>
<div class="row"><span class="btn">OK</span> <span class="btn">Cancel</span></div></div>"""


def fmtpicker(r):
    return f"""<div class="dlg"><div class="dlgtitle" style="color:{TEXT}">Format picker <span style="color:{r['fid']}">[401+251]</span></div>
<div class="row"><b style="color:{r['primary']}">▸ VIDEO FORMATS</b>  <span style="color:{DIM}">AUDIO FORMATS</span></div>
<div class="row picksel"><span style="color:{TEXT}">401 avc1 1080p60 2.8M</span></div>
<div class="row"><span style="color:{DIM}">251 opus 128k</span></div>
<div class="row"><span style="color:{DIM}">Enter: confirm · Esc: close</span></div></div>"""


def entrypicker(r):
    return f"""<div class="dlg"><div class="dlgtitle" style="color:{TEXT}">Playlist entries</div>
<div class="row"><span style="color:{r['primary']}">[•]</span><span style="color:{TEXT}"> 01 Chameleon - Links (1995)</span></div>
<div class="row"><span style="color:{DIM}">[ ]</span><span style="color:{DIM}"> 02 Desert Rose</span></div>
<div class="row"><span style="color:{DIM}">Space: toggle · Enter: confirm</span></div></div>"""


parts = ["""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>Tokyo Night 5 variants — bg #0D0D0D</title>
<style>
body{background:#000;color:#C0CAF5;font-family:"JetBrains Mono",monospace;padding:24px}
h1{font-weight:400}h2{font-weight:400;margin-bottom:4px}
.var{border:1px solid #343A52;margin:0 0 36px;padding:16px;background:#0D0D0D}
.sec{margin:14px 0 4px;color:#737AA2;font-size:12px}
.row{white-space:pre;font-size:13px;line-height:1.8}
.right{float:right}
.urlbox{border-bottom:1px solid #4EC9B0;padding-bottom:2px}
.dlg{border:1px solid #343A52;background:#12141B;padding:10px 14px;margin:8px 0;max-width:760px}
.dlgtitle{font-size:13px;margin-bottom:6px}
.combo{border:1px solid #343A52;padding:1px 8px}
.picksel{background:#202435}
.btn{border:1px solid #343A52;padding:2px 14px;margin-right:8px}
.story{color:#737AA2}
table.sw{border-collapse:collapse;font-size:11px;margin:8px 0}
table.sw td{padding:2px 8px;border:1px solid #242838}
.chip{display:inline-block;width:44px;height:14px;vertical-align:middle;margin-right:6px}
</style></head><body>
<h1>Tokyo Night 5 variants — bg #0D0D0D 고정 · JetBrains Mono</h1>"""]
for v in VARIANTS:
    r = v["r"]
    chips = "".join(
        f"<tr><td><span class='chip' style='background:{val}'></span></td><td>{k}</td><td>{val}</td></tr>"
        for k, val in r.items())
    parts.append(
        f"<div class='var'><h2>{v['id']} {html.escape(v['name'])}</h2>"
        f"<p class='story'>{html.escape(v['story'])}</p>"
        f"<table class='sw'>{chips}</table>"
        f"<div class='sec'>— 상단부 (path·F키·URL 입력기)</div>{topbar(r)}"
        f"<div class='sec'>— 콘솔 (헤더·카드·에러줄)</div>{console(r)}"
        f"<div class='sec'>— 설정창 (F3)</div>{settings(r)}"
        f"<div class='sec'>— 포맷 픽커</div>{fmtpicker(r)}"
        f"<div class='sec'>— 엔트리 픽커</div>{entrypicker(r)}</div>")
parts.append("</body></html>")
open("tasks/preview/theme_tokyo5.html", "w", encoding="utf-8").write("\n".join(parts))
print("wrote tasks/preview/theme_tokyo5.html")
