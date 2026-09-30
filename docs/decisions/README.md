# Architecture Decision Records

`ADR-NNN-<slug>.md` 형식. 번호는 이어서 매긴다.

| ADR | 제목 | 상태 | 날짜 |
|---|---|---|---|
| [005](ADR-005-fix-pot-server-tsc-spawn-regression.md) | Fix POT Server TSC Spawn Regression | Accepted | 2025-09-26 |
| [006](ADR-006-single-source-of-truth-for-dependency-paths.md) | 의존성 경로는 "정해진 한 곳만" 조회한다 (폴백 금지) | Accepted | 2026-09-29 |
| [007](ADR-007-ytdlp-binary-only-no-embedded-package.md) | yt-dlp는 바이너리 subprocess로만 실행한다 (패키지 임베드 금지) | Accepted (구현 진행 중) | 2026-09-29 |
| [008](ADR-008-pot-token-plugin-hybrid.md) | POT 토큰은 플러그인 하이브리드로 얻는다 (앱이 서버를 소유) | Accepted (구현 미착수) | 2026-09-29 |
| [009](ADR-009-remove-manifest-file-deps-is-the-ssot.md) | 의존성 장부는 `dl_config.json`의 `deps` 하나뿐이다 (manifest 제거) | Accepted (구현 예정) | 2026-09-29 |
| [010](ADR-010-contract-tests-by-destruction-injection.md) | 계약 테스트는 파괴 주입으로 증명한다 (문자열 grep 금지) | Accepted | 2026-09-29 |
| [011](ADR-011-os-standard-path-and-startup-hash-verification.md) | 앱 상태 루트를 OS 표준 경로로 이전한다 + 기동 시 해시 검증 | Accepted (경로 이전 완료) | 2026-09-29 |
| [012](ADR-012-tui-messages-state-facts-not-defaults.md) | TUI 문구는 기본값을 알리지 않는다 (사실만 말한다) | Accepted | 2026-09-29 |
| [013](ADR-013-download-verdict-by-code-not-string.md) | 다운로드 판정은 코드로 한다 (문자열 판정식 제거) | Accepted | 2026-09-30 |
| [014](ADR-014-qt-widgets-rewire-last.md) | Qt 위젯은 마지막에 배선한다 | Accepted | 2026-09-30 |
| [015](ADR-015-ytdlp-onefile-boot-not-signing.md) | yt-dlp 11.7초는 서명이 아니라 Onefile 부팅이다 | Accepted | 2026-09-30 |
| [016](ADR-016-ytdlp-inprocess-import.md) | yt-dlp는 파이썬 패키지로 import한다 (in-process) | Accepted | 2026-09-30 |
| [017](ADR-017-dependency-state-is-four-valued.md) | 의존성 상태는 4가지다 (판정 SSOT) | Accepted | 2026-09-30 |
| [018](ADR-018-gate-verdict-is-an-enum.md) | 게이트 판정은 enum이다 (표기가 판정식이 되지 않게) | Accepted | 2026-09-30 |
| [019](ADR-019-ytdlp-signal-is-the-only-truth.md) | yt-dlp 신호만이 유일한 진실이다 (문자열 판정 금지) | Accepted | 2026-09-30 |
| [020](ADR-020-runtime-fault-structural-signals.md) | 런타임 결함은 의존성이 내보낸 구조 신호로만 판정한다 | Accepted (✅ 935 passed) | 2026-09-30 |

**번호 정리 (2026-09-30)**: `ADR-018`이 두 파일로 갈렸던 것을 정리했다.
`ADR-018-ytdlp-signal-is-the-only-truth` → **019**로 재번호.
근거: 코드가 이미 이 문서를 **ADR-019**(무결성 SSOT `component_intact`)로
인용하고 있어, 018과 겹친 채로는 참조가 모호했다.
`ADR-018-gate-verdict-is-an-enum`은 **018 유지** — 코드가 이쪽을
"ADR-018(enum 게이트)"로 인용한다.

**Superseded**: [007](ADR-007-ytdlp-binary-only-no-embedded-package.md)(binary-only)
→ [016](ADR-016-ytdlp-inprocess-import.md)가 대체. ADR-007의 **의도**
(판정 = 실행, 빌드 동봉 금지)는 유지되고 **실행 모델만** 바뀌었다.

**[OPEN-QUESTIONS.md](OPEN-QUESTIONS.md)** — 아직 결정하지 않은 것 + 내가 틀렸던 것

## 읽는 순서

1. **처음 오는 사람/에이전트** → `OPEN-QUESTIONS.md` (현재 상태와 다음 순서)
2. **왜 이렇게 했는지** → 위 ADR (006·007·010이 핵심)
3. **의존성 무결성 전체 흐름** → `../deps_integrity_flow.md`

## 001~004가 없는 이유

과거 결정이 `HANDOVER.md` / `CHANGELOG.md`에 산문으로 남아 있다.
역사를 다시 추적해 만드는 것보다 **앞으로의 결정**을 정확히 기록하는 편이
값어치가 높다고 판단해 번호 005부터 이어 붙였다. 001~004를 만들면
없는 역사를 창작하는 셈이 된다.
