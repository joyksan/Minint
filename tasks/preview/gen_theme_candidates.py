"""새 테마 후보 4종 preview 생성 (B-THEME-SWAP). JetBrains Mono 기준 렌더."""
import html

CANDS = [
    {
        "id": "N1", "name": "Paper Trail (light)",
        "story": "유일한 라이트 테마. 어두운 10종과 정반대 — 종이+잉크, 색분할은 채도 낮은 고정 6hue.",
        "c": {
            "bg": "#F4F1EA", "surface": "#EAE5D8", "border": "#D4CCB8",
            "text": "#1A1A1A", "dim": "#8A8474",
            "primary": "#3F51B5", "path": "#5F6B5F",
            "fkey": "#8A5A00", "fid": "#3F51B5",
            "vod": "#3F51B5", "shorts": "#B3541E", "live": "#1E7E34",
            "playlist": "#6A5AC9", "audio": "#A03A6E",
            "bar_fill": "#1A1A1A", "bar_head": "#3F51B5", "bar_empty": "#D4CCB8",
            "success": "#1E7E34", "warn": "#8A5A00", "error": "#B3261E",
            "pick": "#3F51B5", "spec": "#4A4A4A",
        },
        "seg": "primary·ID·VOD=인디고 / LIVE·성공=그린 / SHORTS·경고=앰버·오렌지 분리 / 에러=레드 단독",
    },
    {
        "id": "N2", "name": "Mono Ink",
        "story": "무채색 강제 + 의미색 3종만. primary는 굵기(밝기)로, hue는 에러·경고·성공에만.",
        "c": {
            "bg": "#101010", "surface": "#1A1A1A", "border": "#2E2E2E",
            "text": "#E8E8E8", "dim": "#7A7A7A",
            "primary": "#FFFFFF", "path": "#7A7A7A",
            "fkey": "#B0B0B0", "fid": "#9A9A9A",
            "vod": "#C8C8C8", "shorts": "#C8C8C8", "live": "#C8C8C8",
            "playlist": "#9A9A9A", "audio": "#9A9A9A",
            "bar_fill": "#E8E8E8", "bar_head": "#FFFFFF", "bar_empty": "#2E2E2E",
            "success": "#4ADE80", "warn": "#FBBF24", "error": "#F87171",
            "pick": "#FFFFFF", "spec": "#A8A8A8",
        },
        "seg": "hue는 성공·경고·에러에만. primary·ID·kind 전부 무채색 명도 분리 — 충돌 원천 제거",
    },
    {
        "id": "N3", "name": "Abyss Teal",
        "story": "심해 틸 배경. primary=코럴(유일 난색), 정보=시안, 상태 3색 분리.",
        "c": {
            "bg": "#062225", "surface": "#0A2E33", "border": "#16454D",
            "text": "#D6E9E7", "dim": "#5F8A8C",
            "primary": "#FF7A90", "path": "#5F8A8C",
            "fkey": "#E0AF68", "fid": "#7DCFFF",
            "vod": "#7DCFFF", "shorts": "#E0AF68", "live": "#4ADE80",
            "playlist": "#BB9AF7", "audio": "#F7768E",
            "bar_fill": "#D6E9E7", "bar_head": "#FF7A90", "bar_empty": "#16454D",
            "success": "#4ADE80", "warn": "#E0AF68", "error": "#FF5555",
            "pick": "#FF7A90", "spec": "#9ABDBF",
        },
        "seg": "primary 코럴 단독 / F키·SHORTS·경고=앰버계 공유(위치로 구분) / ID·VOD=시안 / 에러=순레드",
    },
    {
        "id": "N4", "name": "Plum Dusk",
        "story": "자두빛 다크. primary=라벤더, path=딤로 분리 (기존 `>`충돌 해소안).",
        "c": {
            "bg": "#1E1420", "surface": "#2A1D2E", "border": "#453147",
            "text": "#E6DCE8", "dim": "#8A758E",
            "primary": "#B4A7FF", "path": "#8A758E",
            "fkey": "#F2C97D", "fid": "#7DCFFF",
            "vod": "#7DCFFF", "shorts": "#E0AF68", "live": "#4ADE80",
            "playlist": "#B4A7FF", "audio": "#E8A7C3",
            "bar_fill": "#E6DCE8", "bar_head": "#B4A7FF", "bar_empty": "#453147",
            "success": "#4ADE80", "warn": "#F2C97D", "error": "#F7768E",
            "pick": "#B4A7FF", "spec": "#B5A5B8",
        },
        "seg": "primary 라벤더 vs path 딤그레이 — 동일 글리프 `>` 충돌을 명도+채도로 분리",
    },
]

BAR = "━" * 24


def mock(c):
    e = html.escape
    return f"""<div class="tui" style="background:{c['bg']};color:{c['text']};border-color:{c['border']}">
<span style="color:{c['success']};font-weight:bold">Path</span> <span style="color:{c['dim']}">/Users/jskim/Downloads</span>
<span style="color:{c['primary']};font-weight:bold">&gt;</span> <span style="color:{c['dim']}">https://www.youtube.com/watch?v=wOQS6PHda4M</span>
<span style="color:{c['text']}">YOUTUBE     [grapefruit] · The Chameleon - Links (1995)</span>
<span style="color:{c['dim']}">            ▪ 1080p60 </span><span style="color:{c['vod']};font-weight:bold">VOD</span><span style="color:{c['spec']}"> AV1 120k · OPUS 127k · 48kHz</span> <span style="color:{c['fid']}">(399+251)</span>
<span style="color:{c['bar_fill']}">{BAR}</span><span style="color:{c['dim']}"> · done (17.2 MB) · </span><span style="color:{c['dim']}">[dc2dz6SPcTM]</span>
<span style="color:{c['primary']};font-weight:bold">&gt; | R | / | L | C | O | X</span>
<span style="color:{c['error']}">ANALYSIS ERROR: bot check - retry shortly (F12)</span>
<span style="color:{c['warn']}">ANALYSIS RETRYING: bot check - starting pot server...</span>
</div>"""


def swatches(c):
    out = []
    for k, v in c.items():
        out.append(
            f'<span class="sw"><i style="background:{v}"></i>{html.escape(k)}<br>{html.escape(v)}</span>')
    return "".join(out)


parts = ["""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>Theme candidates N1-N4 (JetBrains Mono)</title>
<style>
body{background:#000;color:#ccc;font-family:"JetBrains Mono",monospace;padding:24px}
h1,h2{font-weight:400}
.cand{border:1px solid #333;margin:0 0 32px;padding:16px}
.tui{white-space:pre;font-size:13px;line-height:1.7;padding:12px;border:1px solid;margin-top:12px;font-family:"JetBrains Mono",monospace}
.sw{display:inline-block;width:118px;margin:2px;font-size:11px;vertical-align:top}
.sw i{display:block;height:22px}
.story{color:#888}
.seg{color:#aaa}
</style></head><body>
<h1>Theme candidates N1–N4 — JetBrains Mono 400 기준</h1>
<p class="story">색분할 원칙: 동일 hue는 동일 의미만. primary(`&gt;` 버튼) vs path 프롬프트(`&gt;`)는 반드시 분리.</p>"""]
for cd in CANDS:
    parts.append(
        f"<div class='cand'><h2>{cd['id']} {html.escape(cd['name'])}</h2>"
        f"<p class='story'>{html.escape(cd['story'])}</p>"
        f"<p class='seg'>분할: {html.escape(cd['seg'])}</p>"
        f"<div>{swatches(cd['c'])}</div>{mock(cd['c'])}</div>")
parts.append("</body></html>")
open("tasks/preview/theme_candidates_new.html", "w", encoding="utf-8").write("\n".join(parts))
print("wrote tasks/preview/theme_candidates_new.html")
