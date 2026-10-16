"""헤더 L1 미니멀 후보 preview."""
BG = "#0D0D0D"
ACC = "#4EC9B0"
DIM = "#737AA2"

CANDS = [
    ("A", "F번호만", "F1 | F2 | F3 | F4 | F12 — 단어 삭제, F키는 유지",
     f'<span style="color:{ACC}">F1</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">F2</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">F3</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">F4</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">F12</span>'),
    ("B", "1글리프", "P | O | S | T | L — 카드 L4와 동형, 의미는 툴팁",
     f'<span style="color:{ACC}">P</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">O</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">S</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">T</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">L</span>'),
    ("C", "혼합", "F1 Path 유지 + 나머지 1글리프 — 빈도 높은 것만 축약",
     f'<span style="color:{ACC}">F1 Path</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">O</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">S</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">T</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">L</span>'),
    ("K", "동사만", "Path | Open | Settings | .txt | Log — F번호 삭제, 행위 서술만. 단축키는 툴팁",
     f'<span style="color:{ACC}">Path</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">Open</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">Settings</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">.txt</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">Log</span>'),
    ("L", "k:v 압축", "F1:Path … — 번호+행위 한 토큰",
     f'<span style="color:{ACC}">F1:Path</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">F2:Open</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">F3:Set</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">F4:.txt</span> <span style="color:{DIM}">|</span> <span style="color:{ACC}">F12:Log</span>'),
]

parts = ["""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>L1 minimal candidates</title>
<style>body{background:#000;color:#C0CAF5;font-family:"JetBrains Mono",monospace;padding:24px}
h2{font-weight:400}.row{white-space:pre;font-size:14px;line-height:2.2;background:#0D0D0D;padding:8px 12px;margin:8px 0}
.d{color:#737AA2;font-size:12px}</style></head><body>
<h1>L1 minimal candidates</h1>"""]
for cid, name, desc, buttons in CANDS:
    parts.append(
        f"<h2>{cid} {name}</h2><p class='d'>{desc}</p>"
        f"<div class='row'><span style='color:#9ECE6A;font-weight:bold'>Path</span> <span style='color:{DIM}'>/Users/jskim/Downloads</span>    {buttons}</div>")
parts.append("</body></html>")
open("tasks/preview/header_l1_candidates.html", "w", encoding="utf-8").write("\n".join(parts))
print("wrote tasks/preview/header_l1_candidates.html")
