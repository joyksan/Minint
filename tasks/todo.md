# TODO — 잔류 1건 (Task 28 manual watch)

> **전신**: [`tasks/archive/[v4.0.0]todo.md`](archive/[v4.0.0]todo.md) (T1–T28 상세, baseline 오염 정화 전체 기록)
> **근거 보고서**: `tasks/reports/20261006_POST_BASELINE_DEFECT_AUDIT_REPORT.md` · `tasks/reports/20261006_LOGGING_EMISSION_CENSUS.md` · `tasks/reports/20261006_LOG_EMISSION_POINT_CENSUS.md` · `tasks/reports/20261006_REVERSE_PARSING_CENSUS.md`
> **정책**: `docs/guides/LOGGING_POLICY.md` §1 방법론·§5.2 제9원칙 (커밋 `5102411`)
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

## 계획 스택 (선언만 — 구현 미착수)

> **원칙**: 한 번에 하나씩, 1 Task = 1 커밋. 순서는 권장 순서이며 사용자 확정 전 착수 금지.

#### T29 (P0 선행 핫픽스): CRASH 6건 — `raw(EVENT)` 1인자 + `emit_event(url=)`
- 대상: `error.py:84` 스킵줄 · `youtube_vod.py:126` VOD 성공줄 · `chzzk.py:47/76` ·
  `youtube_vod.py:162` heal 브리지. 호출 즉시 `TypeError`, suite가 못 잡는 경로.
- 수정: `raw("dl", evt, …)` 형태 + `emit_event`의 `url` kwarg 정리. 본 보고서 범위 밖으로 적출됨.
- Acceptance: 해당 6 경로 직접 호출 실측 (TypeError 0) + suite 그린.

#### T30: 발행점 원값 3분류 census 확정본 저장
- 상태: 311곳 4영역 재전수 세션 완료 (집계: 리터럴 True 약 32 · False 약 25 · None 자동 ·
  `log_f12_*` 약 80 · N/A 약 100 · 래퍼 변환 30곳 전후). 파일화만 남음.
- 다음: `tasks/reports/20261006_EMISSION_POINT_CENSUS_V2.md`로 저장 후 본 항목 체크.

#### T31 (Epic): 역파싱 제거 — spans 구현
- 근거: `tasks/reports/20261006_REVERSE_PARSING_CENSUS.md` (확정 35건) + LOGGING_POLICY 제9원칙.
- Slice (순서대로, 각 1커밋):
  1. `LogEvent.spans` 필드 추가 + 렌더 매핑 (`Result.code` enum화 D-F8 포함 가능).
  2. D-F1 프로브 구조화 (`ProbeResult`) — 소비자 4곳.
  3. A-F6 35공백 토큰화 (데이터 손실) + A-F3 클릭 `userData`화 (오매칭).
  4. C-F2 finalizer 7-way → `classify()` + C-F1/C-F5 봇 마커 단일화 + D-F4 전용 예외.
  5. A-F1+B-F1 spans 발행 (`format_clean_stream_spec_spans`) + `_spec_id_segments` 매핑 전환.
  6. 나머지 소규모 (C-F3/F4/F6/F7/F8/F10/F11/F12 · D-F2/F3/F5/F6 · B-F2–F6 · A-F2/F4/F5/F7/F8/F9).
- Acceptance (Epic 완료 조건): `re.finditer/isdigit/line[:N]/"…" in line` 렌더 판정 0건 (ingest 제외) + suite 그린.

#### T32: `to_tui=True` 53건 원칙 적용
- 원칙 (미확정 — 사용자 결정 필요): 에러·게이트·헤더만 명시 허용, 나머지 `None`+자동.
  `_provision_log_func` True 강제는 진행틱/에러요약 분리.
- 전제: T30 census 파일 + T31 spans 기반 (순서 준수).

#### T33: F12 자기지시문 분리
- 대상: `emit_error_standard(…, "check logs (F12)")` 계열이 TUI+F12 양쪽에 투영됨.
- 방향: 액션 문구는 TUI 스팬/전용 발행으로, F12/파일엔 원문·근거만 (LOGGING_POLICY §5.2-7 추기済).
- 전제: T31 spans 이후.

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
