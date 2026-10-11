# -*- mode: python ; coding: utf-8 -*-

import os
import sys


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
#   첫 실행 시 `writable_base()`(OS 표준 앱 데이터 경로)로 네트워크 수급한다.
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
#   - 아이콘·폰트 (UI 자산) — Windows(.ico), macOS(.icns), 공용(.png)
#   - `yt_dlp_plugins` — PyInstaller에서 PEP420 네임스페이스 패키지를
#     PYZ 내 find_spec 로 못 찾는 한계의 우회. 폴더째 심어야 로드된다.
#
# 계약 테스트: tests/test_build_spec_contract.py — 되살리면 즉시 걸린다.
_datas = [
    ("assets/icons/win/icon.ico", "assets/icons/win"),
    ("assets/icons/win/icon.png", "assets/icons/win"),
    ("assets/icons/mac/icon.icns", "assets/icons/mac"),
    ("assets/icons/mac/icon.png", "assets/icons/mac"),
]

_plugin_src = _plugin_dir()
if _plugin_src and os.path.isdir(_plugin_src):
    # yt_dlp_plugins 네임스페이스 플러그인(getpot_bgutil*) — yt-dlp PO Provider Framework
    _datas.append((_plugin_src, "yt_dlp_plugins"))
    print("[spec] 플러그인 번들:", _plugin_src)
else:
    # [F1] 조용한 스킵 금지 — 플러그인 없이 빌드되면 PO 토큰 경로가 빠져
    # 나중에 "왜 봇 차단이 안 풀리지"로 귀결된다. 부재를 빌드 로그에 남긴다.
    print("[spec] WARNING: yt_dlp_plugins 미발견 — PO 토큰 플러그인 없이 빌드됨")

# 폰트 번들
_datas.append(("assets/CascadiaMono-VariableFont_wght.ttf", "."))
_datas.append(("assets/CascadiaMono-Italic-VariableFont_wght.ttf", "."))
_datas.append(("assets/NotoColorEmoji-Regular.ttf", "."))

_hiddenimports = [
    "yt_dlp_plugins.extractor.getpot_bgutil",
    "yt_dlp_plugins.extractor.getpot_bgutil_http",
    "yt_dlp_plugins.extractor.getpot_bgutil_script",
]

_app_icon = (
    "assets/icons/mac/icon.icns"
    if sys.platform == "darwin"
    else "assets/icons/win/icon.ico"
)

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
    name='Minint',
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
    icon=[_app_icon],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Minint',
)

# --- 배포판 자가 증명 매니페스트 발행 (v3.13.0) ---------------------------
# 빌드가 끝난 **실제 산출물**을 훑어 경로·크기·SHA-256을 기록한다.
# 앱이 기동 시 자기가 손상됐는지 판정할 근거다 (infra/payload_manifest.py).
#
# [왜 spec 하단인가] 매니페스트는 COLLECT가 만든 디렉터리를 본다.
# Analysis 단계(_datas)에서는 아직 파일이 없다. 그리고 이 파일은
# **COLLECT 이후에 써야 한다** — 지금 쓴다면 대상이 비어 있다.
#
# [왜 import인가] 매니페스트 형식(build_manifest)과 검증 로직
# (verify_manifest)이 **같은 파일**에 있어야 한다. 형식이 둘로 갈라지면
# 발행한 것과 검증하는 것이 어긋나고, 그건 테스트가 잡아내기 어려운
# 종류의 버그다. 로직을 복제하지 않고 참조한다.
#
# [실패해도 빌드는 계속] 매니페스트는 안전장치지 빌드 산출물이 아니다.
# 이 단계에서 예외를 내면 배포판 자체가 안 나오므로, 경고만 남기고
# 진행한다 — 무결성 부재를 "빌드 실패"로 승격시키지 않는다.
try:
    import sys as _sys
    _sys.path.insert(0, SPECPATH)
    from minint.core.config import APP_VERSION as _app_version
    from minint.infra.payload_manifest import build_manifest, save_manifest
    import os.path as _ospath

    # coll.name은 실제 빌드에서 문자열이다. 스텁 실행 시 MagicMock이므로
    # isinstance로 한 번 더 확인한다 — 그래야 "스텁 환경이라 건너뛰었다"와
    # "dist가 없어 건너뛰었다"가 구분돼 조용한 실패가 되지 않는다.
    _coll_name = getattr(coll, "name", None)
    if isinstance(_coll_name, str) and _ospath.isdir(_ospath.join(DISTPATH, _coll_name)):
        _out_dir = _ospath.join(DISTPATH, _coll_name)
        _mf = build_manifest(_out_dir, app_version=_app_version)
        _mp = save_manifest(_mf, _ospath.join(_out_dir, "payload.manifest.json"))
        print(f"[spec] payload manifest: {len(_mf['files'])} files -> {_mp}")
    elif not isinstance(_coll_name, str):
        # PyInstaller 없이 spec을 exec하는 도구(테스트) 경로다.
        pass
    else:
        print(f"[spec] payload manifest SKIPPED (dist not found: {_out_dir})")
except Exception as _e:  # noqa: BLE001 — 매니페스트 실패가 빌드를 막으면 안 된다
    print(f"[spec] payload manifest FAILED (build continues): {_e}")