# TODO — 잔류 1건 (Task 28 manual watch)

> **전신**: [`tasks/archive/[v4.0.0]todo.md`](archive/[v4.0.0]todo.md) (T1–T28 상세, 2026-10-10 baseline 오염 정화 전체 기록)
> **근거 보고서**: `tasks/reports/20261010_POST_BASELINE_DEFECT_AUDIT_REPORT.md` · `tasks/reports/20261010_LOGGING_EMISSION_CENSUS.md` · `tasks/reports/20261006_LOG_EMISSION_POINT_CENSUS.md`
> **기준선 커밋**: `54e7870` · **현재 스위트**: 1235 passed, 0 failed · **완료 판정자**: 사용자

---

## 남은 작업

#### Task 28 (watch): ffmpeg 다이제스트 핀 실측 확인

**상태**: 코드 완료 (원자적 2커밋: 28a 파일명 인식 → 28b record 대조, 테스트 6건). 발화 대기 중.

**기대 동작**: 상류가 같은 버전을 리빌드하면 해당 기동에 TUI·F12 각 1줄씩
`digest changed — updating` 후 재수급. 평시(다이제스트 일치·해시 부재)엔
조용함이 정상. 무장 확인됨 (manifest에 ytdlp·ffmpeg·node 다이제스트 적재,
bgutil은 버전 판정).

**Acceptance criteria:**

- [ ] Manual check: BtbN 신규 빌드 게시 시 `digest changed — updating` 1줄 후 갱신 확인 (상류 게시 시점 의존)

---

## 완료 대장 (상세는 전신 문서)

| # | Task | 상태 |
| :--- | :--- | :--- |
| T1 | Windows node 배치 정규화 | ✅ 코드+실측 |
| T2 | verify `component_intact` 게이트 (단일 단계 한정, AD-8) | ✅ 코드+실측 |
| T3 | 무한 재수급 카운트 상한 금지·원인 노출 | ✅ 코드+실측 |
| T4 | heal E2E (dawin 크로스플랫폼 수정 포함) | ✅ 1 passed |
| T5 | prewarm 무조건 호출 | ✅ 코드+M2 실측 |
| T6 | heal 중 `report_upgrade` 차단 | ✅ 코드+로그 실측 |
| T7 | 실패 테스트 되돌리기 | ✅ |
| T8 | 죽은 코드·분기 정리 (Q1 유지) | ✅ 132 passed |
| T9 | 거짓 문구·WARN 중복 단일화 | ✅ restoring 1회 실측 |
| T10 | `design_philosophy.md` §10.1 정정 | ✅ 3문서 일치 |
| T11 | Himari 파일 제거 | ✅ 참조 0건 |
| T12 | ADR-029 정식 문서화 | ✅ |
| T13 | `first_run` 단일화 | ✅ 60 passed |
| T14 | plan 문서 실측 정정 | ✅ |
| T15 | sham test 정리 (실행·AST 교체) | ✅ 118 passed |
| T16 | 개인 미러 제거 (homebrew 유지) | ✅ 107 passed |
| T17 | macOS DYLD 주입 (실 Mach-O 회귀) | ✅ 3 passed |
| T18 | verify 실패 단일 발행 | ✅ 실파이프라인 실측 |
| T19 | `_RULES` 교정 | ✅ 13 passed |
| T20 | 게이지 필드화 | ✅ 게이지 글리프 0건 |
| T21 | 기동 전수 기록 | ✅ 감사 통과 |
| T22 | bgutil 2단계 게이트 제외 | ✅ M1 실측 |
| T23 | 중복 수급 제거·ID 통일 | ✅ 다운로드 1회 실측 |
| T24 | 펄스 바 (바운스 육안 확정) | ✅ 사용자 육안 |
| T25 | sha256 전달 복구 | ✅ live 검증값 |
| T26 | 자식 출력 이중 발행 제거 | ✅ 13 passed |
| T27 | 완료順 settle (화석 슬롯·거짓 `$` 후속 수정 포함) | ✅ M0 overlap 실측 |
| T28 | ffmpeg 다이제스트 핀 | ✅ 코드, manual 대기중 (↑) |

**추가 마감 (todo 외 사용자 지시)**: TUI 성공 슬롯 제거 · READY 동사(fetch/heal/update) · verify CLI 실스폰 전용 — 전부 커밋됨, suite 그린.
