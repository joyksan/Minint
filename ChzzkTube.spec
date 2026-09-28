# -*- mode: python ; coding: utf-8 -*-

import os


def _plugin_dir():
    """yt_dlp_plugins 네임스페이스 플러그인 폴더(site-packages 바로 아래)를 찾는다.

    frozen 빌드에서 PEP420 네임스페이스 패키지는 PYZ 내 find_spec 이 실패하는
    사례가 많으므로, 폴더째 datas 로 심어 _MEIPASS(sys.path) 파일시스템
    탐색으로 로드되도록 한다. (yt-dlp 플러그인 로더도 동일 경로로 탐색)
    """
    try:
        import importlib.util
        spec = importlib.util.find_spec("yt_dlp_plugins.extractor.getpot_bgutil")
        if spec and spec.origin:
            # .../site-packages/yt_dlp_plugins/extractor/getpot_bgutil.py → yt_dlp_plugins 폴더
            d = os.path.dirname(os.path.dirname(os.path.dirname(
                os.path.abspath(spec.origin))))
            if os.path.isdir(os.path.join(d, "yt_dlp_plugins")):
                return os.path.join(d, "yt_dlp_plugins")
    except Exception:
        pass
    try:
        import importlib.metadata as im
        dist = im.distribution("bgutil-ytdlp-pot-provider")
        for f in (dist.files or []):
            if f.path and f.path.startswith("yt_dlp_plugins/"):
                return os.path.dirname(os.path.dirname(f.locate()))
    except Exception:
        pass
    return None


# --- 번들 대상 계약 (v3.13.0) ---------------------------------------------
# [배치] 의존성 4종(ytdlp·ffmpeg·node·bgutil)은 **배포판에 동봉하지 않는다.**
#   첫 실행 시 `writable_base()`(~/.chzzktube)로 네트워크 수급한다.
#
# [왜 동봉하지 않는가 — 실측 2026-09-28]
#   이전까지 node.exe와 bgutil 서버를 여기서 동봉했으나, **읽는 코드가 없다**:
#     - `node_provider.node_exe()` — "frozen 번들(_MEIPASS, _internal),
#       bundle_root, 시스템 PATH 완전 제거" (v3.10.0 SSOT)
#     - `pot_server.server_home()` — "frozen 번들(bundle_root), _MEIPASS
#       경로 탐색 완전 제거"
#   아무도 읽지 않는 데이터를 패키지에 심고 있었다. 손해는 셋:
#     ① 빌드 산출물 부풀림 (의존성 그래프를 순회해 **읽히지 않는** node_modules
#        를 복사하던 _stage_pruned_server가 50줄이었다)
#     ② 재현성 결함 — bgutil 동봉 여부가 빌드 머신의
#        `~/bgutil-ytdlp-pot-provider` 유무에 따라 달라졌다
#     ③ "교차 빌드 불가" 제약의 유일한 이유가 죽은 코드였다
#        (HANDOVER §10.4에서 함께 해제)
#
# [유지하는 동봉] 아래 3종은 실제로 읽힌다:
#   - 아이콘·폰트 (UI 자산)
#   - `yt_dlp_plugins` — PyInstaller에서 PEP420 네임스페이스 패키지를
#     PYZ 내 find_spec 로 못 찾는 한계의 우회. 폴더째 심어야 로드된다.
#
# 계약 테스트: tests/test_build_spec_contract.py — 되살리면 즉시 걸린다.
_datas = [("assets/icon.ico", ".")]

_plugin_src = _plugin_dir()
if _plugin_src and os.path.isdir(_plugin_src):
    # yt_dlp_plugins 네임스페이스 플러그인(getpot_bgutil*) — yt-dlp PO Provider Framework
    _datas.append((_plugin_src, "yt_dlp_plugins"))
    print("[spec] 플러그인 번들:", _plugin_src)

# 폰트 번들
_datas.append(("assets/CascadiaMono-VariableFont_wght.ttf", "."))
_datas.append(("assets/CascadiaMono-Italic-VariableFont_wght.ttf", "."))

_hiddenimports = [
    "yt_dlp_plugins.extractor.getpot_bgutil",
    "yt_dlp_plugins.extractor.getpot_bgutil_http",
    "yt_dlp_plugins.extractor.getpot_bgutil_script",
]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=_datas,
    hiddenimports=_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ChzzkTube',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='ChzzkTube',
)