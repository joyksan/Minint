"""테마(색 배합) × 굵기 매트릭스 비교 HTML 생성기 (확장 10종).

Tokyo Night 팔레트를 다채롭게 활용한 10종 테마:
- T1 Abyss Blue: 정통 블루 & 시안, 퍼플 포인트
- T2 Mint Terminal: 해커 터미널 청록 & 네온 민트, 오렌지 F키
- T3 Violet Dusk: 몽환적인 밤안개 퍼플 & 앰버
- T4 Ember Flare: 타오르는 오렌지 & 도쿄 레드, 청록 대비
- T5 Forest Signal: 매트릭스 네온 그린 & 딥 틸, 라임
- T6 Cyber Neon: 일렉트릭 시안 & 핫 핑크 사이버펑크
- T7 Sakura Night: 벚꽃 네온 핑크 & 소프트 라일락
- T8 Golden Hour: 도쿄 노을빛 솔라 앰버 & 샴페인 골드
- T9 Deep Tokyo Navy: 표면까지 감청색 톤으로 물들인 나이트폴
- T10 Prism Spectrum: 8대 액센트를 영역별로 모두 배치한 풀 스펙트럼

실행: uv run python tasks/preview/palette_compare/theme_compare.py (저장소 루트에서)
"""
import base64
import collections
import html
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_compare as B

ROOT = os.getcwd()
WORK = "/tmp/minint_theme_compare"
OUT_HTML = os.path.join(os.path.dirname(HERE), "theme_shots_compare.html")

WEIGHTS = [100, 400, 600]
WNAMES = {100: "Thin", 400: "Regular", 600: "SemiBold"}
DEF_W = 400

# 테마 10종 정의: (표시명, 대표 도트색, 한줄 설명, override 매핑 딕셔너리)
THEMES = {
    "T1": (
        "Abyss Blue",
        "#7AA2F7",
        "정통 Tokyo Blue #7AA2F7 · F키 퍼플 #BB9AF7 · 라이브 시안 #7DCFFF · 쿨그레이 슬롯",
        {
            "#4ec9b0": ("#7aa2f7", "ACCENT → Tokyo Blue"),
            "#ce9178": ("#bb9af7", "F키·SHORTS → Tokyo Purple"),
            "#00d8b4": ("#7dcfff", "SUCCESS·LIVE → Electric Cyan"),
            "#b4a7ff": ("#c7a9ff", "FORMAT_ID → Light Violet"),
            "#a9b8d0": ("#b4f9f8", "CARD_RES(리드) → Ice Pale Cyan"),
            "#7aa2f7": ("#89b4fa", "CARD_ACCENT(VOD) → Bright Blue"),
            "#808592": ("#828bb8", "CARD_DIM → Cool Gray"),
            "#264f78": ("#3d59a1", "선택영역 → Deep Blue"),
        },
    ),
    "T2": (
        "Mint Terminal",
        "#73DACA",
        "클래식 해커 청록 #73DACA · F키 오렌지 #FF9E64 · 라이브 그린 #9ECE6A · 민트 리드",
        {
            "#4ec9b0": ("#73daca", "ACCENT → Mint 청록"),
            "#ce9178": ("#ff9e64", "F키·SHORTS → Tokyo Orange"),
            "#00d8b4": ("#9ece6a", "SUCCESS·LIVE → Tokyo Green"),
            "#b4a7ff": ("#d0bfff", "FORMAT_ID → Soft Purple"),
            "#a9b8d0": ("#b8f1d0", "CARD_RES(리드) → Pale Mint"),
            "#808592": ("#7daa58", "CARD_DIM → Olive Green"),
            "#e5c07b": ("#f7d794", "WARN → Pale Gold"),
        },
    ),
    "T3": (
        "Violet Dusk",
        "#BB9AF7",
        "도쿄 황혼 퍼플 #BB9AF7 · F키 앰버 #E0AF68 · 딤 뮤트퍼플 #7A6AA6 · 라일락 ID",
        {
            "#4ec9b0": ("#bb9af7", "ACCENT → Tokyo Purple"),
            "#ce9178": ("#e0af68", "F키·SHORTS → Tokyo Yellow / 앰버"),
            "#00d8b4": ("#73daca", "SUCCESS·LIVE → Mint"),
            "#888888": ("#7a6aa6", "FG_DIM → Muted Purple"),
            "#b4a7ff": ("#c4a7e7", "FORMAT_ID → Lilac"),
            "#7aa2f7": ("#c678dd", "CARD_ACCENT → Orchid"),
            "#a9b8d0": ("#d0bfff", "CARD_RES(리드) → Soft Purple"),
            "#808592": ("#9d7cd8", "CARD_DIM → Deep Purple"),
            "#e06c75": ("#f7768e", "ERROR → Tokyo Pink"),
        },
    ),
    "T4": (
        "Ember Flare",
        "#FF9E64",
        "타오르는 오렌지 #FF9E64 · F키 청록 #73DACA · 에러 Tokyo 레드 #DB4B4B · 골드 리드",
        {
            "#4ec9b0": ("#ff9e64", "ACCENT → Orange"),
            "#ce9178": ("#73daca", "F키·SHORTS → Mint 청록"),
            "#e06c75": ("#db4b4b", "ERROR → Tokyo Red"),
            "#ff7777": ("#ff7a90", "danger hover → Coral"),
            "#5a1d1d": ("#a83a50", "danger border → Deep Red"),
            "#b4a7ff": ("#ffb86c", "FORMAT_ID → Bright Orange"),
            "#a9b8d0": ("#f7d794", "CARD_RES(리드) → Pale Gold"),
            "#7aa2f7": ("#ff9e64", "CARD_ACCENT → Orange"),
            "#808592": ("#b8734e", "CARD_DIM → Copper"),
            "#00d8b4": ("#b9e58a", "SUCCESS·LIVE → Bright Green"),
        },
    ),
    "T5": (
        "Forest Signal",
        "#9ECE6A",
        "사이버 그린 #9ECE6A · F키 퍼플 #BB9AF7 · 성공계 딥시안 #2AC3DE · 라임 바헤드",
        {
            "#4ec9b0": ("#9ece6a", "ACCENT → Tokyo Green"),
            "#ce9178": ("#bb9af7", "F키·SHORTS → Tokyo Purple"),
            "#00d8b4": ("#2ac3de", "SUCCESS·LIVE → Deep Teal"),
            "#b4a7ff": ("#b9e58a", "FORMAT_ID → Bright Green"),
            "#a9b8d0": ("#b8f1d0", "CARD_RES(리드) → Pale Mint"),
            "#808592": ("#7daa58", "CARD_DIM → Olive Green"),
            "#888888": ("#3d6b55", "FG_DIM → Deep Green"),
        },
    ),
    "T6": (
        "Cyber Neon",
        "#7DCFFF",
        "일렉트릭 시안 #7DCFFF · 핫핑크 F키 #FF5C9A · 마젠타 에러 #D65DB1 · 네온 사이버펑크",
        {
            "#4ec9b0": ("#7dcfff", "ACCENT → Electric Cyan"),
            "#ce9178": ("#ff5c9a", "F키·SHORTS → Hot Pink"),
            "#00d8b4": ("#73daca", "SUCCESS·LIVE → Mint"),
            "#e06c75": ("#d65db1", "ERROR → Magenta"),
            "#ff7777": ("#ff5c9a", "danger hover → Hot Pink"),
            "#b4a7ff": ("#b4f9f8", "FORMAT_ID → Pale Cyan"),
            "#7aa2f7": ("#89ddff", "CARD_ACCENT → Bright Cyan"),
            "#a9b8d0": ("#ff9eaf", "CARD_RES(리드) → Soft Pink"),
            "#808592": ("#828bb8", "CARD_DIM → Cool Gray"),
        },
    ),
    "T7": (
        "Sakura Night",
        "#F7768E",
        "도쿄 벚꽃 핑크 #F7768E · 라일락 F키 #C4A7E7 · 소프트 핑크 리드 #FF9EAF · 로즈 VOD",
        {
            "#4ec9b0": ("#f7768e", "ACCENT → Tokyo Pink"),
            "#ce9178": ("#c4a7e7", "F키·SHORTS → Lilac"),
            "#00d8b4": ("#b8f1d0", "SUCCESS·LIVE → Pale Mint"),
            "#b4a7ff": ("#ffc0cb", "FORMAT_ID → Pale Pink"),
            "#7aa2f7": ("#e06c9f", "CARD_ACCENT → Rose"),
            "#a9b8d0": ("#ff9eaf", "CARD_RES(리드) → Soft Pink"),
            "#808592": ("#7a6aa6", "CARD_DIM → Muted Purple"),
            "#e5c07b": ("#f7d794", "WARN → Pale Gold"),
            "#e06c75": ("#a83a50", "ERROR → Deep Red"),
        },
    ),
    "T8": (
        "Golden Hour",
        "#E0AF68",
        "솔라 골드 #E0AF68 · 블루 F키 #7AA2F7 · 샴페인 리드 #F2C97D · 앰버 코덱",
        {
            "#4ec9b0": ("#e0af68", "ACCENT → Tokyo Yellow / 골드"),
            "#ce9178": ("#7aa2f7", "F키·SHORTS → Tokyo Blue"),
            "#00d8b4": ("#9ece6a", "SUCCESS·LIVE → Tokyo Green"),
            "#b4a7ff": ("#f7d794", "FORMAT_ID → Pale Gold"),
            "#7aa2f7": ("#ffb86c", "CARD_ACCENT → Bright Orange"),
            "#a9b8d0": ("#f2c97d", "CARD_RES(리드) → Soft Yellow"),
            "#808592": ("#d19a66", "CARD_DIM → Amber"),
            "#e5c07b": ("#ff7a90", "WARN → Coral"),
            "#888888": ("#b8734e", "FG_DIM → Copper"),
        },
    ),
    "T9": (
        "Tokyo Navy",
        "#89B4FA",
        "나이트폴 서피스 #161925 · 브라이트 블루 #89B4FA · 시안 F키 #7DCFFF · 감청색 레이어",
        {
            "#1a1a1a": ("#161925", "BG_SURFACE → Deep Navy"),
            "#252526": ("#24283b", "BG_HOVER → Soft Navy"),
            "#282828": ("#292e42", "BORDER → Elevated Navy"),
            "#161616": ("#1a1b26", "settings 패널 → Tokyo Navy 원본"),
            "#4ec9b0": ("#89b4fa", "ACCENT → Bright Blue"),
            "#ce9178": ("#7dcfff", "F키·SHORTS → Electric Cyan"),
            "#00d8b4": ("#73daca", "SUCCESS·LIVE → Teal"),
            "#b4a7ff": ("#a5c7ff", "FORMAT_ID → Soft Blue"),
            "#7aa2f7": ("#7aa2f7", "CARD_ACCENT → Tokyo Blue"),
            "#a9b8d0": ("#d5ddf7", "CARD_RES(리드) → Light Silver"),
            "#808592": ("#565f89", "CARD_DIM → Steel Blue"),
        },
    ),
    "T10": (
        "Prism Spectrum",
        "#2AC3DE",
        "신스웨이브 8색 분할 — 시안#7DCFFF · 오렌지#FF9E64 · 퍼플#BB9AF7 · 핑크#FF5C9A · 틸#2AC3DE",
        {
            "#4ec9b0": ("#7dcfff", "ACCENT → Electric Cyan"),
            "#ce9178": ("#ff9e64", "F키·SHORTS → Orange"),
            "#00d8b4": ("#9ece6a", "SUCCESS·LIVE → Tokyo Green"),
            "#b4a7ff": ("#bb9af7", "FORMAT_ID → Tokyo Purple"),
            "#41a7b3": ("#2ac3de", "STREAMED → Deep Teal"),
            "#e8a7c3": ("#ff5c9a", "AUDIOONLY → Hot Pink"),
            "#7aa2f7": ("#7aa2f7", "CARD_ACCENT → Tokyo Blue"),
            "#a9b8d0": ("#f0f3ff", "CARD_RES(리드) → Near White"),
            "#808592": ("#828bb8", "CARD_DIM → Cool Gray"),
            "#e5c07b": ("#e0af68", "WARN → Tokyo Yellow"),
            "#e06c75": ("#f7768e", "ERROR → Tokyo Pink"),
        },
    ),
}


def theme_mapping(tid):
    m = dict(B.MAPPING)
    for k, v in THEMES[tid][3].items():
        m[k] = v
    return m


def collect_all_sites():
    """모든 테마에서 참조되는 hex 키의 코드 사용처 전수 조사."""
    all_keys = set(B.MAPPING.keys())
    for t in THEMES.values():
        all_keys.update(t[3].keys())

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
                    continue
                for m in set(pat.findall(line)):
                    m_low = m.lower()
                    if m_low in all_keys:
                        sites[m_low].append((rel, i, stripped[:150]))
    return sites


def build_theme_tree(mapping):
    d = os.path.join(WORK, "theme_src")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    shutil.copytree(
        os.path.join(ROOT, "minint"),
        os.path.join(d, "minint"),
        ignore=shutil.ignore_patterns("__pycache__", "*.bak"),
    )
    for extra in ("assets", "ffmpeg", "node", "main.py"):
        src = os.path.join(ROOT, extra)
        if os.path.exists(src):
            os.symlink(src, os.path.join(d, extra))
    pat = re.compile(r"#[0-9a-fA-F]{6}\b")

    def sub(mo):
        old = mo.group(0).lower()
        if old in mapping:
            return mapping[old][0]
        return mo.group(0)

    for dp, _, fns in os.walk(os.path.join(d, "minint")):
        for fn in fns:
            if not fn.endswith(".py"):
                continue
            p = os.path.join(dp, fn)
            s = open(p, encoding="utf-8").read()
            ns = pat.sub(sub, s)
            ns = ns.replace("Cascadia Mono", "JetBrains Mono")
            if ns != s:
                open(p, "w", encoding="utf-8").write(ns)
    return d


def load_hist(d, name):
    p = os.path.join(d, name + ".hist.json")
    if not os.path.exists(p):
        return {}
    return json.load(open(p))["hist"]


def b64(d, name):
    p = os.path.join(d, name + ".png")
    if not os.path.exists(p):
        return None
    return base64.b64encode(open(p, "rb").read()).decode()


JS = """let theme = DEFT, weight = DEFW;
const scenes = [...document.querySelectorAll('.scene')];
function render(sc) {
  const d = IMGS[sc.dataset.scene];
  const t = d[theme] || {};
  const [imgB, imgA] = sc.querySelectorAll('.side img');
  imgB.src = d.before;
  imgA.src = t['w' + weight];
  sc.querySelector('.acap').textContent = `AFTER · ${TNAMES[theme]} · JetBrains Mono ${weight} ${WN[weight]}`;
  sc.querySelector('.slider .b').src = d.before;
  sc.querySelector('.slider .a').src = t['w' + weight];
  const single = sc.querySelector('.single img');
  single.dataset.before = d.before; single.dataset.after = t['w' + weight];
  if (!sc.querySelector('.single').hidden) single.src = single.dataset[sc.dataset.mode];
  const chips = sc.querySelector('.chips');
  chips.innerHTML = (CHIPS[theme][sc.dataset.scene] || []).map(c =>
    `<span class="chip" title="${c[2]}"><i style="background:${c[0]}"></i>→<i style="background:${c[1]}"></i></span>`).join('');
  const wv = sc.querySelector('.weights');
  wv.dataset.built = '';
  wv.innerHTML = '<figure><figcaption>BEFORE · Cascadia Mono 400</figcaption><img></figure>' +
    Object.keys(WN).filter(w => t['w' + w]).map(w => `<figure><figcaption>${TNAMES[theme]} · ${w} ${WN[w]}</figcaption><img></figure>`).join('');
  const ims = wv.querySelectorAll('img');
  ims[0].src = d.before;
  Object.keys(WN).filter(w => t['w' + w]).forEach((w, i) => { ims[i + 1].src = t['w' + w]; });
  wv.dataset.built = '1';
}
scenes.forEach(sc => {
  const views = { side: sc.querySelector('.side'), weights: sc.querySelector('.weights'), slide: sc.querySelector('.slide'), single: sc.querySelector('.single') };
  sc.dataset.mode = 'side';
  render(sc);
  sc.querySelectorAll('.modes button').forEach(b => b.addEventListener('click', () => {
    sc.querySelectorAll('.modes button').forEach(x => x.classList.toggle('on', x === b));
    const m = b.dataset.mode;
    sc.dataset.mode = m;
    views.side.hidden = m !== 'side';
    views.weights.hidden = m !== 'weights';
    views.slide.hidden = m !== 'slide';
    views.single.hidden = !(m === 'before' || m === 'after');
    if (m === 'before' || m === 'after') { const i = views.single.querySelector('img'); i.src = i.dataset[m]; }
  }));
  const range = sc.querySelector('.slider input'), clip = sc.querySelector('.clip'), knob = sc.querySelector('.knob');
  range.addEventListener('input', () => {
    clip.style.clipPath = `inset(0 0 0 ${range.value}%)`;
    knob.style.left = range.value + '%';
  });
});
document.querySelectorAll('#themebar button').forEach(b => b.addEventListener('click', () => {
  theme = b.dataset.t;
  document.querySelectorAll('#themebar button').forEach(x => x.classList.toggle('on', x === b));
  scenes.forEach(render);
}));
document.querySelectorAll('#fontbar button').forEach(b => b.addEventListener('click', () => {
  weight = Number(b.dataset.w);
  document.querySelectorAll('#fontbar button').forEach(x => x.classList.toggle('on', x === b));
  scenes.forEach(render);
}));
document.querySelectorAll('#tabs button').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('#tabs button').forEach(x => x.classList.toggle('on', x === b));
  document.getElementById('tab-scenes').hidden = b.dataset.tab !== 'scenes';
  document.getElementById('tab-colors').hidden = b.dataset.tab !== 'colors';
}));
"""


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    render = os.path.join(HERE, "render_shots.py")
    cas = os.path.join(ROOT, "assets", "CascadiaMono-VariableFont_wght.ttf")
    jb = os.path.join(
        ROOT,
        "assets",
        "JetBrainsMono-2.304",
        "fonts",
        "variable",
        "JetBrainsMono[wght].ttf",
    )
    before_d = os.path.join(WORK, "before")
    print(
        B.run(
            [sys.executable, render, before_d],
            ROOT,
            {"QT_SCALE_FACTOR": "2", "MININT_FONT_FILES": cas},
        )
    )
    all_scenes = [n for _, _, items in B.SCENES for n, _ in items]
    hb = {n: load_hist(before_d, n) for n in all_scenes}
    shot_dirs, hists = {}, {}
    for tid in THEMES:
        src = build_theme_tree(theme_mapping(tid))
        for w in WEIGHTS:
            d = os.path.join(WORK, f"{tid}_{w}")
            B.run(
                [sys.executable, render, d],
                src,
                {
                    "QT_SCALE_FACTOR": "2",
                    "MININT_FONT_FILES": jb,
                    "MININT_WEIGHT": str(w),
                },
            )
            print(tid, "weight", w, "done", flush=True)
            shot_dirs[(tid, w)] = d
            for n in all_scenes:
                hists[(tid, n)] = (
                    load_hist(d, n) if w == DEF_W else hists.get((tid, n), {})
                )

    sites = collect_all_sites()
    css = open(os.path.join(HERE, "compare.css"), encoding="utf-8").read()
    tnames = {t: f"{t} {v[0]}" for t, v in THEMES.items()}

    parts = [f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Theme × Weight — 실화면 매트릭스 비교</title>
<style>{css}
.stickybars{{position:sticky;top:0;z-index:5;background:#0D0D0Df2;backdrop-filter:blur(6px);padding-bottom:6px;}}
.stickybars .fontbar{{position:static;margin:6px 0 0;}}
.tdot{{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:middle;box-shadow:0 0 6px rgba(255,255,255,0.2);}}
</style></head><body><main class="wrap">
<div class="pill">THEME MATRIX / TOKYO NIGHT 10 PALETTES</div>
<h1>테마 10종 × 굵기 <span class="accent">실화면</span> 비교</h1>
<p class="intro">Tokyo Night 팔레트를 다채롭게 활용한 <b>테마 10종 × JetBrains Mono 3굵기</b> 실화면 매트릭스입니다.
영역별 색분할(액센트, F키, 라이브, 포맷ID, 리드, 코덱, 서피스 등)을 특화하여 테마마다 고유한 무드를 구현했습니다.
<b>BEFORE</b>는 현재 소스 그대로(Cascadia Mono). 저장소 코드는 수정하지 않았습니다.</p>
<div class="meta">
<span class="pill">테마 <strong>10종</strong></span>
<span class="pill">굵기 <strong>100 · 400 · 600</strong></span>
<span class="pill">장면 <strong>{len(all_scenes)}개</strong></span>
</div>
<div class="stickybars">
<div class="fontbar" id="themebar"><span>AFTER 테마</span>{{tbtns}}</div>
<div class="fontbar" id="fontbar"><span>AFTER 글꼴</span><b>JetBrains Mono</b><span>굵기</span>{{wbtns}}</div>
</div>
<nav class="tabs" id="tabs"><button data-tab="scenes" class="on">장면별 비교</button><button data-tab="colors">테마별 매핑</button></nav>
<section id="tab-scenes">"""]
    parts[0] = parts[0].replace(
        "{tbtns}",
        "".join(
            f'<button data-t="{t}"{" class=on" if t == "T1" else ""}><span class="tdot" style="background:{THEMES[t][1]}"></span>{t} {THEMES[t][0]}</button>'
            for t in THEMES
        ),
    )
    parts[0] = parts[0].replace(
        "{wbtns}",
        "".join(
            f'<button data-w="{w}"{" class=on" if w == DEF_W else ""}>{w} {WNAMES[w]}</button>'
            for w in WEIGHTS
        ),
    )

    imgs, chips = {}, {t: {} for t in THEMES}
    for gid, glabel, items in B.SCENES:
        parts.append(f"<h2>{html.escape(glabel)}</h2>")
        for name, label in items:
            bb = b64(before_d, name)
            cell = {"before": "data:image/png;base64," + bb} if bb else {}
            for tid in THEMES:
                m = theme_mapping(tid)
                cell[tid] = {}
                for w in WEIGHTS:
                    v = b64(shot_dirs[(tid, w)], name)
                    if v:
                        cell[tid][f"w{w}"] = "data:image/png;base64," + v
                ch = []
                for old, (new, role) in m.items():
                    if hb[name].get(old, 0):
                        ch.append((old, new, role))
                chips[tid][name] = ch
            imgs[name] = cell
            if "before" not in cell:
                parts.append(
                    f'<div class="scene"><h3>{html.escape(label)}</h3><p class="note">캡처 실패</p></div>'
                )
                continue
            parts.append(f"""<div class="scene" data-scene="{name}">
<div class="scene-head"><h3>{html.escape(label)}</h3>
<div class="modes" role="group"><button data-mode="side" class="on">나란히</button><button data-mode="weights">굵기 전체</button><button data-mode="slide">슬라이더</button><button data-mode="before">BEFORE</button><button data-mode="after">AFTER</button></div></div>
<div class="chips"></div>
<div class="view side">
<figure><figcaption>BEFORE</figcaption><img alt="{name} before"></figure>
<figure><figcaption class="acap">AFTER</figcaption><img alt="{name} after"></figure>
</div>
<div class="view weights" hidden></div>
<div class="view slide" hidden><div class="slider"><img class="b" alt=""><div class="clip"><img class="a" alt=""></div><input type="range" min="0" max="100" value="50" aria-label="전후 슬라이더"><span class="knob"></span></div></div>
<div class="view single" hidden><img alt=""></div>
</div>""")
    parts.append('</section><section id="tab-colors" hidden>')
    parts.append(
        '<p class="sub">테마별 override(base 매핑 제외). base 전체표는'
        " palette_compare.html의 색별 사용처 탭 참조.</p>"
    )
    for tid, (tname, tdot, tdesc, ov) in THEMES.items():
        parts.append(
            f'<h2><span class="tdot" style="background:{tdot}"></span>{tid}'
            f" {html.escape(tname)} — {html.escape(tdesc)}</h2>"
        )
        parts.append(
            '<table class="ct"><tr><th>현행 →'
            " 테마</th><th>역할</th><th>코드 사용처</th></tr>"
        )
        for old, (new, role) in ov.items():
            site_html = "".join(
                f'<div class="site"><code>{html.escape(f)}:{ln}</code>'
                f" <span>{html.escape(code)}</span></div>"
                for f, ln, code in sites.get(old, [])
            ) or '<span class="dim">코드 없음</span>'
            parts.append(
                f'<tr><td class="sw2"><i style="background:{old}"></i><code>{old}</code><br><i'
                f' style="background:{new}"></i><code>{new}</code></td><td>{html.escape(role)}</td><td>{site_html}</td></tr>'
            )
        parts.append("</table>")
    parts.append(
        "<footer>생성: <code>tasks/preview/palette_compare/theme_compare.py</code>"
        " · base 매핑은 <code>build_compare.MAPPING</code>과 동일.</footer>"
    )
    parts.append(
        f"</main><script>const IMGS={json.dumps(imgs)};const"
        f" CHIPS={json.dumps(chips)};const TNAMES={json.dumps(tnames)};const"
        f" WN={json.dumps({str(k): v for k, v in WNAMES.items()})};const"
        f" DEFT='T1';const DEFW={DEF_W};</script><script>{JS}</script></body></html>"
    )
    open(OUT_HTML, "w", encoding="utf-8").write("\n".join(parts))
    print("작성:", OUT_HTML, os.path.getsize(OUT_HTML) // 1024, "KB")


if __name__ == "__main__":
    main()
