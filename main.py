"""ChzzkTube — 씬 런처 (루트 진입점).

실행 계약:
- `python main.py` (개발) — chzzktube.ui.main_window.main() 호출
- PyInstaller `Analysis(['main.py'])` (번들) — 동일 진입점 자동 추적

앱 본체는 chzzktube/ 패키지에 계층별로 분리되어 있다.
"""
import sys

# Qt보다 먼저: 프로젝트 로컬 pip 오버레이(.pylib)를 sys.path 선두에.
# (venv는 uv 소유 → 앱이 직접 수정 금지. 상세: pylib_bootstrap.docstring)
import chzzktube.infra.cleanup as _cleanup
import chzzktube.infra.pylib_bootstrap as _pylib_bootstrap

_PYLIB_PATH = _pylib_bootstrap.bootstrap()

# [ADR-016] yt-dlp 파이썬 패키지를 sys.path 선두에 올린다.
#
# [왜 여기서 하나] onefile 바이너리는 매 실행마다 72MB를 풀어 쓰며 기동에
# 11.7초가 든다(ADR-015). 패키지를 import하면 0.14초다. 배치는:
#     macOS   ~/Library/Application Support/ChzzkTube/yt-dlp
#     Windows %LOCALAPPDATA%/ChzzkTube/yt-dlp
# 컴포넌트 폴더이므로 ffmpeg·node와 같은 깊이다.
#
# [주의] 디렉터리가 없으면 조용히 넘어간다 — 첫 실행에는 아직 수급 전이다.
# 무조건 생성하거나 예외를 던지면 "설치 전"과 "설치 실패"를 구분할 수 없다.
# 판정과 실제 import는 infra/ytdlp_inprocess.probe()가 맡는다.
from chzzktube.infra import ytdlp_inprocess as _ytdlp_inprocess

_YTDLP_PKG_PATH = _ytdlp_inprocess.bootstrap()

# 앱 기동 시 이전 세션 잔재 정리
_cleanup.cleanup_on_startup()

# [v3.13.0] 킬체인 3/3 — 이전 세션이 남긴 POT 서버 좀비 회수.
# [판정 기준] 살아 있는지가 아니라 **산출물(빌드) 존재 여부**다. 산출물이
#   없는데 포트를 잡고 있는 프로세스는 어떤 실행 파일로 떴는지 확인할 수 없어
#   재현도, 검증도 불가능하다. 다음 세션의 스폰을 막으므로 여기서 죽인다.
try:
    from chzzktube.core import raw_log
    from chzzktube.infra.pot_server import ensure_pot_server_terminated

    ensure_pot_server_terminated(
        log_func=lambda m: raw_log.raw("POT-LIFECYCLE", str(m), to_tui=False)
    )
except Exception:  # noqa: BLE001, S110 — 회수 실패는 기동을 막지 않는다
    pass

# [경로 이관 v3.12.7] 옛 위치(dev=<repo>/, frozen=exe옆)의 설정·로그를
# 앱 상태 루트(~/.chzzktube)로 1회성 이관. 순서상 cleanup 뒤 — 잔재 정리가
# 먼저 끝나야 옮길 로그가 깔끔하다. 실패해도 기동은 계속된다.
from chzzktube.core import config as _config

_config.migrate_legacy_state()
# manifest의 의존성 레지스트리를 설정 파일 deps 키로 흡수 (멱등)
_config.migrate_manifest_to_state()

# [경로 이관 P3-16] `~/.chzzktube` → OS 표준 경로
# (`~/Library/Application Support/ChzzkTube`, `~/.local/share/ChzzkTube`).
# deps 395M가 여기에 있다. deps.install_path는 **상대경로**라 자동으로 따라간다.
# [순서] 위 두 마이그레이션 **뒤**에 둔다 — 이관이 deps 위치를 바꾸므로
# deps를 읽는 마이그레이션이 먼저 끝나야 한다.
_config.migrate_pre_p3_16_state()

from chzzktube.ui.main_window import main

if __name__ == "__main__":
    sys.exit(main())
