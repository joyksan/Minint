"""테마(색 배합) × 굵기 매트릭스 비교 HTML 생성기.

palette_compare/build_compare.py와 같은 방식 — 다른 점:
- AFTER가 테마 5종 × 굵기 3종(100/400/600) 매트릭스다.
- 테마 = base MAPPING(병렬 세션안) + 테마별 override.
- 출력: tasks/preview/theme_shots_compare.html (기존 파일 불변).

실행: uv run python tasks/preview/palette_compare/theme_compare.py  (저장소 루트에서)
"""
import base64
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

# 테마별 override (키 소문자) — base MAPPING 위에 덮는다.
THEMES = {
    "T1": ("Abyss Blue",
            "accent 블루 #7AA2F7 · 민트 유지 · F키 주황→퍼플 #BB9AF7",
            {"#ce9178": ("#bb9af7", "F키·SHORTS·메타 → 퍼플")}),
    "T2": ("Mint Terminal",
            "현행 계승 — accent 청록 #73DACA · F키 Tokyo 오렌지 #FF9E64",
            {"#4ec9b0": ("#73daca", "ACCENT → 청록 유지"),
             "#ce9178": ("#ff9e64", "F키 → Tokyo 오렌지")}),
    "T3": ("Violet Dusk",
            "accent 퍼플 #BB9AF7 · F키 앰버 #E0AF68 · 딤 뮤트퍼플",
            {"#4ec9b0": ("#bb9af7", "ACCENT → 퍼플"),
             "#ce9178": ("#e0af68", "F키 → 앰버"),
             "#888888": ("#7a6aa6", "FG_DIM → 뮤트퍼플")}),
    "T4": ("Ember",
            "accent 오렌지 #FF9E64 · F키 청록 #73DACA · 에러 Tokyo 레드",
            {"#4ec9b0": ("#ff9e64", "ACCENT → 오렌지"),
             "#ce9178": ("#73daca", "F키 → 청록"),
             "#e06c75": ("#db4b4b", "ERROR → Tokyo 레드"),
             "#ff7777": ("#ff9e64", "danger hover → 오렌지")}),
    "T5": ("Forest Signal",
            "accent 그린 #9ECE6A · F키 퍼플 · 성공계 딥시안",
            {"#4ec9b0": ("#9ece6a", "ACCENT → 그린"),
             "#ce9178": ("#bb9af7", "F키 → 퍼플"),
             "#00d8b4": ("#2ac3de", "SUCCESS계 → 딥시안 (바 헤드 포함)")}),
}


def theme_mapping(tid):
    m = dict(B.MAPPING)
    for k, v in THEMES[tid][2].items():
        m[k] = v
    return m


def build_theme_tree(mapping):
    d = os.path.join(WORK, "theme_src")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    shutil.copytree(os.path.join(ROOT, "minint"), os.path.join(d, "minint"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.bak"))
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
    jb = os.path.join(ROOT, "assets", "JetBrainsMono-2.304", "fonts", "variable", "JetBrainsMono[wght].ttf")
    before_d = os.path.join(WORK, "before")
    print(B.run([sys.executable, render, before_d], ROOT, {"QT_SCALE_FACTOR": "2", "MININT_FONT_FILES": cas}))
    all_scenes = [n for _, _, items in B.SCENES for n, _ in items]
    hb = {n: load_hist(before_d, n) for n in all_scenes}
    shot_dirs, hists = {}, {}
    for tid in THEMES:
        src = build_theme_tree(theme_mapping(tid))
        for w in WEIGHTS:
            d = os.path.join(WORK, f"{tid}_{w}")
            B.run([sys.executable, render, d], src,
                  {"QT_SCALE_FACTOR": "2", "MININT_FONT_FILES": jb, "MININT_WEIGHT": str(w)})
            print(tid, "weight", w, "done", flush=True)
            shot_dirs[(tid, w)] = d
            for n in all_scenes:
                hists[(tid, n)] = load_hist(d, n) if w == DEF_W else hists.get((tid, n), {})

    sites = B.collect_sites()
    scene_label = {n: l for _, _, items in B.SCENES for n, l in items}
    css = open(os.path.join(HERE, "compare.css"), encoding="utf-8").read()
    tnames = {t: v[0] for t, v in THEMES.items()}

    parts = [f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Theme × Weight — 실화면 매트릭스 비교</title>
<style>{css}
.stickybars{{position:sticky;top:0;z-index:5;background:#0D0D0Df2;backdrop-filter:blur(6px);padding-bottom:6px;}}
.stickybars .fontbar{{position:static;margin:6px 0 0;}}</style></head><body><main class="wrap">
<div class="pill">THEME MATRIX / TOKYO NIGHT</div>
<h1>테마 × 굵기 <span class="accent">실화면</span> 비교</h1>
<p class="intro">같은 소스를 테마 5종 × JetBrains Mono 3굵기로 렌더했습니다. 테마는 base 매핑(병렬 세션안) + 테마별 override.
<b>BEFORE</b>는 현재 소스 그대로(Cascadia Mono). 저장소 코드는 수정하지 않았습니다.</p>
<div class="meta">
<span class="pill">테마 <strong>5종</strong></span>
<span class="pill">굵기 <strong>100 · 400 · 600</strong></span>
<span class="pill">장면 <strong>{len(all_scenes)}개</strong></span>
</div>
<div class="stickybars">
<div class="fontbar" id="themebar"><span>AFTER 테마</span>{{tbtns}}</div>
<div class="fontbar" id="fontbar"><span>AFTER 글꼴</span><b>JetBrains Mono</b><span>굵기</span>{{wbtns}}</div>
</div>
<nav class="tabs" id="tabs"><button data-tab="scenes" class="on">장면별 비교</button><button data-tab="colors">테마별 매핑</button></nav>
<section id="tab-scenes">"""]
    parts[0] = parts[0].replace("{tbtns}", "".join(
        f'<button data-t="{t}"{" class=on" if t == "T1" else ""}>{t} {tnames[t]}</button>' for t in THEMES))
    parts[0] = parts[0].replace("{wbtns}", "".join(
        f'<button data-w="{w}"{" class=on" if w == DEF_W else ""}>{w} {WNAMES[w]}</button>' for w in WEIGHTS))

    imgs, chips = {}, {t: {} for t in THEMES}
    for gid, glabel, items in B.SCENES:
        parts.append(f'<h2>{html.escape(glabel)}</h2>')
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
                parts.append(f'<div class="scene"><h3>{html.escape(label)}</h3><p class="note">캡처 실패</p></div>')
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
    parts.append("</section><section id=\"tab-colors\" hidden>")
    parts.append('<p class="sub">테마별 override(base 매핑 제외). base 전체표는 palette_compare.html의 색별 사용처 탭 참조.</p>')
    for tid, (tname, tdesc, ov) in THEMES.items():
        parts.append(f"<h2>{tid} {html.escape(tname)} — {html.escape(tdesc)}</h2>")
        parts.append('<table class="ct"><tr><th>현행 → 테마</th><th>역할</th><th>코드 사용처</th></tr>')
        for old, (new, role) in ov.items():
            site_html = "".join(
                f'<div class="site"><code>{html.escape(f)}:{ln}</code> <span>{html.escape(code)}</span></div>'
                for f, ln, code in sites.get(old, [])) or '<span class="dim">코드 없음</span>'
            parts.append(f'<tr><td class="sw2"><i style="background:{old}"></i><code>{old}</code><br><i style="background:{new}"></i><code>{new}</code></td>'
                         f'<td>{html.escape(role)}</td><td>{site_html}</td></tr>')
        parts.append("</table>")
    parts.append("<footer>생성: <code>tasks/preview/palette_compare/theme_compare.py</code> · base 매핑은 <code>build_compare.MAPPING</code>과 동일.</footer>")
    parts.append(f"</main><script>const IMGS={json.dumps(imgs)};const CHIPS={json.dumps(chips)};const TNAMES={json.dumps(tnames)};const WN={json.dumps({str(k): v for k, v in WNAMES.items()})};const DEFT='T1';const DEFW={DEF_W};</script><script>{JS}</script></body></html>")
    open(OUT_HTML, "w", encoding="utf-8").write("\n".join(parts))
    print("작성:", OUT_HTML, os.path.getsize(OUT_HTML) // 1024, "KB")


if __name__ == "__main__":
    main()
