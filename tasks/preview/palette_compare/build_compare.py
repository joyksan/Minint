"""Tokyo Night 이주 전/후 비교 HTML 생성기.

1. 현행 소스 → /tmp 복사본에 색 치환 표(MAPPING)를 적용해 "after" 소스 생성
   (저장소 파일은 건드리지 않는다).
2. 같은 render_shots.py로 before / after 화면을 실제 위젯으로 캡처.
3. 색별 사용처(file:line)와 장면별 노출 픽셀 수를 모아 tasks/preview/palette_compare.html 작성.

실행: python tasks/preview/palette_compare/build_compare.py   (저장소 루트에서)
"""
import base64
import collections
import html
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.getcwd()
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = "/tmp/minint_palette_compare"
AFTER_SRC = os.path.join(WORK, "after_src")
WEIGHTS = [100, 200, 300, 400, 500, 600]  # JetBrains Mono 굵기 후보 (Thin … DemiBold)
DEFAULT_W = 100
WNAMES = {100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium", 600: "SemiBold"}
SHOTS = {"before": os.path.join(WORK, "before")}
for _w in WEIGHTS:
    SHOTS[f"after_{_w}"] = os.path.join(WORK, f"after_{_w}")
SHOTS["after"] = SHOTS[f"after_{DEFAULT_W}"]  # 색 노출 집계 기준
OUT_HTML = os.path.join(os.path.dirname(HERE), "palette_compare.html")

# palette_migration.html 의 "후보" 행 + 결정 안건 D1~D5 권고안. (현행 → Tokyo Night)
# 키는 소문자. 한 현행 색이 여러 역할에 쓰여도 한 값으로 매핑한다 (표의 비고 참조).
MAPPING = {
    # 배경·표면·테두리
    "#1a1a1a": ("#12141b", "BG_SURFACE · 패널/버튼/입력 배경"),
    "#252526": ("#202435", "BG_HOVER · 호버 배경"),
    "#282828": ("#242838", "BORDER · 기본 테두리"),
    "#161616": ("#181b25", "settings 패널·버튼 배경"),
    "#141414": ("#12141b", "고스트 버튼 배경"),
    "#2a2a2a": ("#242838", "settings 테두리·체크박스"),
    "#333333": ("#343a52", "입력 밑줄·pressed·스크롤바"),
    "#555555": ("#565f89", "disabled·placeholder·스크롤 호버"),
    "#444444": ("#414868", "콘솔 스크롤 호버"),
    "#202020": ("#292d3e", "카드 하단 dashed 구분선"),
    "#1d3a34": ("#192b3a", "리스트 선택행 배경"),
    "#264f78": ("#3d59a1", "입력 선택영역 (D4)"),
    "#1a2924": ("#253724", "READY 뱃지 배경"),
    "#162438": ("#192b3a", "RUN 뱃지 배경"),
    "#142e26": ("#253724", "DONE 뱃지 배경"),
    "#332b16": ("#35291d", "PAUSE 뱃지 배경"),
    "#361c1e": ("#351f2a", "FAIL 뱃지 배경"),
    "#3a1515": ("#351f2a", "종료/삭제 버튼 호버 (D3)"),
    "#331818": ("#351f2a", "dim 기호 hover (D3)"),
    "#3a2525": ("#351f2a", "DANGER 버튼 hover (D3)"),
    "#5a1d1d": ("#db4b4b", "종료 버튼 테두리"),
    "#2a3a35": ("#162438", "액센트 버튼 호버"),
    # 텍스트
    "#cccccc": ("#c0caf5", "FG_TEXT · 기본 전경"),
    "#888888": ("#737aa2", "FG_DIM · 딤 텍스트"),
    "#e8eaed": ("#d5ddf7", "LOG_COLOR_VALUE · 값 텍스트"),
    "#b0b6bc": ("#a9b1d6", "LOG_COLOR_INFO · 정보 헤더"),
    "#d4d4d4": ("#a9b1d6", "힌트·체크박스·콘솔 텍스트"),
    "#dcdcdc": ("#c0caf5", "입력 텍스트"),
    "#e3e3e3": ("#c0caf5", "다이얼로그 라벨"),
    "#777777": ("#737aa2", "SYM_BTN_DIM · 딤 기호"),
    # 액센트·상태
    "#4ec9b0": ("#7aa2f7", "ACCENT · 액센트"),
    "#ce9178": ("#ff9e64", "ACCENT_ALT · SHORTS (D5)"),
    "#00d8b4": ("#9ece6a", "SUCCESS · FETCH·LIVE·CHECK·BAR_HEAD (D1)"),
    "#e5c07b": ("#e0af68", "WARN · 경고"),
    "#e06c75": ("#f7768e", "ERROR · 에러 (D2)"),
    "#ff7777": ("#f7768e", "danger hover 글자"),
    "#41a7b3": ("#73daca", "KIND_STREAMED"),
    "#5f6a72": ("#565f89", "CARD_STRUCT · 트리 글리프"),
    # 플랫폼 브랜드 (확정)
    "#ff0000": ("#ff5252", "TAG_YOUTUBE (확정)"),
    "#00ffa3": ("#00e59a", "TAG_CHZZK (확정)"),
}

# 장면(캡처) 목록 — render_shots.py 파일명과 일치
SCENES = [
    ("main", "메인 윈도우", [
        ("main_idle", "대기 화면 (시작 직후)"),
        ("main_cards", "작업 카드 모음 — 준비·다운로드·일시정지·완료·실패·LIVE·SHORTS·재생목록·로그 줄"),
        ("main_picker", "포맷 선택기"),
    ]),
    ("dialog", "다이얼로그", [
        ("dlg_settings", "설정 (F3)"),
        ("dlg_settings_combo", "설정 — 콤보 닫힘 상태"),
        ("dlg_settings_combo_popup", "설정 — 콤보 드롭다운"),
        ("dlg_exit_idle", "종료 확인 (대기 중)"),
        ("dlg_exit_running", "종료 확인 (다운로드 중)"),
        ("dlg_notice", "알림"),
        ("dlg_deps", "구성요소 설치"),
        ("dlg_cookie_select", "쿠키 선택"),
        ("dlg_cookie_viewer", "쿠키 뷰어"),
        ("dlg_verbose", "상세 로그 (F12)"),
    ]),
]


def run(cmd, cwd, env_extra=None):
    env = dict(os.environ, **(env_extra or {}))
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout, r.stderr)
        raise SystemExit(f"실패: {cmd}")
    return r.stdout


def build_after_tree():
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(AFTER_SRC)
    shutil.copytree(os.path.join(ROOT, "minint"), os.path.join(AFTER_SRC, "minint"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.bak"))
    for extra in ("assets", "ffmpeg", "node", "main.py"):
        src = os.path.join(ROOT, extra)
        if os.path.exists(src):
            os.symlink(src, os.path.join(AFTER_SRC, extra))
    pat = re.compile(r"#[0-9a-fA-F]{6}\b")
    changed = collections.Counter()
    font_hits = 0
    for dp, _, fns in os.walk(os.path.join(AFTER_SRC, "minint")):
        for fn in fns:
            if not fn.endswith(".py"):
                continue
            p = os.path.join(dp, fn)
            s = open(p, encoding="utf-8").read()

            def sub(m):
                old = m.group(0).lower()
                if old in MAPPING:
                    changed[old] += 1
                    return MAPPING[old][0]
                return m.group(0)

            ns = pat.sub(sub, s)
            # 글꼴 치환: Cascadia Mono → JetBrains Mono, macOS 기본 굵기 Normal → Thin
            n_font = ns.count("Cascadia Mono")
            ns = ns.replace("Cascadia Mono", "JetBrains Mono")
            font_hits += n_font
            if fn == "theme.py":
                ns = ns.replace("TUI_FONT_WEIGHT_MACOS = QFont.Weight.Normal",
                                "TUI_FONT_WEIGHT_MACOS = QFont.Weight.Thin")
            if ns != s:
                open(p, "w", encoding="utf-8").write(ns)
    return changed, font_hits


def collect_sites():
    """minint/**/*.py 에서 MAPPING 키의 사용처(file:line + 코드 조각)."""
    sites = collections.defaultdict(list)
    pat = re.compile(r"#[0-9a-fA-F]{6}\b")
    for dp, _, fns in os.walk(os.path.join(ROOT, "minint")):
        if "__pycache__" in dp:
            continue
        for fn in sorted(fns):
            if not fn.endswith(".py"):
                continue
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, ROOT)
            for i, line in enumerate(open(p, encoding="utf-8"), 1):
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue  # 주석 줄 제외
                for m in set(pat.findall(line)):
                    if m.lower() in MAPPING:
                        sites[m.lower()].append((rel, i, stripped[:150]))
    return sites


def load_hist(side, name):
    p = os.path.join(SHOTS[side], name + ".hist.json")
    if not os.path.exists(p):
        return {}
    return json.load(open(p))["hist"]


def b64(side, name):
    p = os.path.join(SHOTS[side], name + ".png")
    if not os.path.exists(p):
        return None
    return base64.b64encode(open(p, "rb").read()).decode()


def main():
    changed, font_hits = build_after_tree()
    print("치환된 hex:", sum(changed.values()), "곳 /", len(changed), "종, 폰트명:", font_hits, "곳")
    render = os.path.join(HERE, "render_shots.py")
    cas = os.path.join(ROOT, "assets", "CascadiaMono-VariableFont_wght.ttf")
    jb = os.path.join(ROOT, "assets", "JetBrainsMono-2.304", "fonts", "variable", "JetBrainsMono[wght].ttf")
    print(run([sys.executable, render, SHOTS["before"]], ROOT, {"QT_SCALE_FACTOR": "2", "MININT_FONT_FILES": cas}))
    for w in WEIGHTS:
        run([sys.executable, render, SHOTS[f"after_{w}"]], AFTER_SRC,
            {"QT_SCALE_FACTOR": "2", "MININT_FONT_FILES": jb, "MININT_WEIGHT": str(w)})
        print("after weight", w, "done")

    all_scenes = [n for _, _, items in SCENES for n, _ in items]
    hb = {n: load_hist("before", n) for n in all_scenes}
    ha = {n: load_hist("after", n) for n in all_scenes}
    sites = collect_sites()

    # 색별: 장면 노출 (정확 일치 픽셀 수 — 안티앨리어싱 제외 핵심 면/획만)
    rows = []
    for old, (new, role) in MAPPING.items():
        vis = []
        for n in all_scenes:
            c_old = hb[n].get(old, 0)
            c_new = ha[n].get(new, 0)
            if c_old or c_new:
                vis.append((n, c_old, c_new))
        rows.append((old, new, role, sites.get(old, []), vis))
    # 노출 많은 순
    rows.sort(key=lambda r: -sum(v[1] for v in r[4]))

    scene_label = {n: l for _, _, items in SCENES for n, l in items}
    css = open(os.path.join(HERE, "compare.css"), encoding="utf-8").read()
    js = open(os.path.join(HERE, "compare.js"), encoding="utf-8").read()

    parts = [f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Palette Before / After — 실제 화면 비교</title>
<style>{css}</style></head><body><main class="wrap">
<div class="pill">PALETTE COMPARE / TOKYO NIGHT</div>
<h1>이주 전 · 후 <span class="accent">실제 화면</span> 비교</h1>
<p class="intro">앱의 실제 위젯(<code>MainWindow</code>, 각 <code>QDialog</code>)을 오프스크린으로 띄워 캡처했습니다.
<b>BEFORE</b>는 현재 소스 그대로, <b>AFTER</b>는 같은 소스에 <a href="palette_migration.html">palette_migration.html</a>의 후보 값
(결정 안건 D1~D5 권고안 포함)을 치환하고, 글꼴도 <b>Cascadia Mono → JetBrains Mono Thin(100)</b>으로 바꿔 렌더한 결과입니다.
기동 순서는 <code>main()</code>과 같습니다(번들 폰트 등록 → <code>app.setFont(get_tui_font)</code>). 저장소 코드는 수정하지 않았습니다.</p>
<div class="meta">
<span class="pill">치환 매핑 <strong>{len(MAPPING)}종</strong></span>
<span class="pill">코드 치환 <strong>{sum(changed.values())}곳</strong></span>
<span class="pill">장면 <strong>{len(all_scenes)}개</strong></span>
<span class="pill">글꼴 <strong>Cascadia Mono → JetBrains Mono Thin</strong></span>
</div>
<div class="fontbar" id="fontbar"><span>AFTER 글꼴</span><b>JetBrains Mono</b><span>굵기</span>{{wbtns}}</div>
<nav class="tabs" id="tabs"><button data-tab="scenes" class="on">장면별 비교</button><button data-tab="colors">색별 사용처</button></nav>
<section id="tab-scenes">"""]
    parts[0] = parts[0].replace("{wbtns}", "".join(
        f'<button data-w="{w}"{" class=on" if w == DEFAULT_W else ""}>{w} {WNAMES[w]}</button>' for w in WEIGHTS))

    imgs = {}
    for gid, glabel, items in SCENES:
        parts.append(f'<h2>{html.escape(glabel)}</h2>')
        for name, label in items:
            bb = b64("before", name)
            aw = {w: b64(f"after_{w}", name) for w in WEIGHTS}
            aa = aw[DEFAULT_W]
            imgs[name] = {"before": "data:image/png;base64," + bb,
                          **{f"w{w}": "data:image/png;base64," + v for w, v in aw.items() if v}}
            if not bb or not aa:
                parts.append(f'<div class="scene"><h3>{html.escape(label)}</h3><p class="note">캡처 실패</p></div>')
                continue
            # 이 장면에서 실제로 바뀐 색 칩
            chips = []
            for old, new, role, _, vis in rows:
                for n, co, cn in vis:
                    if n == name and co:
                        chips.append(f'<span class="chip" title="{html.escape(role)}"><i style="background:{old}"></i>→<i style="background:{new}"></i></span>')
            parts.append(f"""<div class="scene" data-scene="{name}">
<div class="scene-head"><h3>{html.escape(label)}</h3>
<div class="modes" role="group"><button data-mode="side" class="on">나란히</button><button data-mode="weights">굵기 전체</button><button data-mode="slide">슬라이더</button><button data-mode="before">BEFORE</button><button data-mode="after">AFTER</button></div></div>
<div class="chips">{''.join(chips)}</div>
<div class="view side">
<figure><figcaption>BEFORE</figcaption><img alt="{name} before"></figure>
<figure><figcaption class="acap">AFTER</figcaption><img alt="{name} after"></figure>
</div>
<div class="view weights" hidden></div>
<div class="view slide" hidden><div class="slider"><img class="b" alt=""><div class="clip"><img class="a" alt=""></div><input type="range" min="0" max="100" value="50" aria-label="전후 슬라이더"><span class="knob"></span></div></div>
<div class="view single" hidden><img alt=""></div>
</div>""")
    parts.append("</section><section id=\"tab-colors\" hidden>")
    parts.append('<p class="sub">색마다 코드 사용처와, 캡처 화면에서 그 색이 실제로 노출된 장면(정확 일치 픽셀 수, 글자 가장자리 혼합색 제외)을 보여줍니다. 픽셀 수는 2배 해상도 기준 상대 비교용입니다.</p>')
    parts.append('<table class="ct"><tr><th>현행 → 이주</th><th>역할</th><th>코드 사용처</th><th>노출 장면 (before px → after px)</th></tr>')
    for old, new, role, st, vis in rows:
        site_html = "".join(
            f'<div class="site"><code>{html.escape(f)}:{ln}</code> <span>{html.escape(code)}</span></div>'
            for f, ln, code in st) or '<span class="dim">코드 없음</span>'
        vis_html = "".join(
            f'<div class="vis">{html.escape(scene_label[n])} <b>{co:,}</b> → <b>{cn:,}</b></div>'
            for n, co, cn in vis) or '<span class="dim">캡처에 정상 상태로 나타나지 않음 (호버·눌림·에러 상태 등)</span>'
        parts.append(f'<tr><td class="sw2"><i style="background:{old}"></i><code>{old}</code><br><i style="background:{new}"></i><code>{new}</code></td>'
                     f'<td>{html.escape(role)}</td><td>{site_html}</td><td>{vis_html}</td></tr>')
    parts.append("</table></section>")
    parts.append("""<footer>생성: <code>tasks/preview/palette_compare/build_compare.py</code> · 호버/눌림/비활성처럼 정적 캡처에 안 잡히는 상태는 “색별 사용처” 탭의 코드 위치로 확인하세요.</footer>""")
    parts.append(f"</main><script>const IMGS={json.dumps(imgs)};const WN={json.dumps({str(k): v for k, v in WNAMES.items()})};const DEFW={DEFAULT_W};</script><script>{js}</script></body></html>")
    open(OUT_HTML, "w", encoding="utf-8").write("\n".join(parts))
    print("작성:", OUT_HTML, os.path.getsize(OUT_HTML) // 1024, "KB")


if __name__ == "__main__":
    main()
