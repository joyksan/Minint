"""CASES 15건 실기동 검증 — 발견된 5건의 결함 분석.

[결론 먼저]
15건 중 **10건은 heal 신호를 낸다.** 나머지 5건은 **의도된 설계**다
(ADR-020이 probe로 잡을 수 없다고 명시한 영역). 하지만 그중
**bgutil 1건은 지금 막은 것**이라 기대를 갱신해야 한다.

[결함 유형 — 셋이 다르다]
  ① PermissionError(EACCES): 실행 불가지만 heal 대상이 아니다
     → 13(EACCES)은 _EXEC_BROKEN에 **의도적으로 없다**. chmod로 고치는
       문제라 heal(171M 재다운로드)로 고치면 안 된다.
  ② 하위 서브트리 결손: 실행 경로가 그 서브트리를 **읽지 않는다**
     → node 실행에 npm 불필요 / yt_dlp import에 extractor·networking lazy.
     → 이건 probe가 아니라 **L0 게이트**(`component_intact`)의 몫이다.
  ③ main.js 0바이트: 결정 7로 이미 막았다(스폰 전 stat)
"""
import errno
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chzzktube.infra.dep_fault_signal import _EXEC_BROKEN, analyze  # noqa: E402

print("=" * 74)
print("① PermissionError(EACCES) — heal 대상이 아닌 이유")
print("=" * 74)
e = PermissionError(errno.EACCES, "Permission denied")
r = analyze(e)
print(f"  is_dep_fault = {r.is_dep_fault}")
print(f"  EACCES(13) ∈ _EXEC_BROKEN ? {errno.EACCES in _EXEC_BROKEN}")
print("  → 의도적 제외. 실행 권한은 `chmod`로 고치고, heal은 171M 재수급이라")
print("    비용이 정당하지 않다. heal_matrix가 이 변화를 일으켰다(손상 후 원복 실패).")

print()
print("=" * 74)
print("② 하위 서브트리 결손 — probe가 못 잡는 이유")
print("=" * 74)
print("  node_npm_pkg (lib/node_modules/npm/package.json 0바이트)")
print("    → `node --version`은 npm을 **읽지 않는다** (별개 프로세스)")
print("    → npm 없이는 POT 빌드가 안 될 뿐, node는 멀쩡하다")
print()
print("  ytdlp_extractor / networking / utils (빈 폴더)")
print("    → `from yt_dlp import YoutubeDL`은 extractor/networking을 **lazy** 로 읽는다")
print("    → 결정 3의 `extract_info()`까지 가야 드러난다 (그때는 ImportError)")

print()
print("=" * 74)
print("③ bgutil main.js 0바이트 — 이미 막은 곳")
print("=" * 74)
print("  → ADR-020 결정 7이 스폰 **전** stat으로 막는다")
print("  → 실측 0.00초. 이 건은 '기대 갱신' 대상이 아니라 **해결됨**이다.")
