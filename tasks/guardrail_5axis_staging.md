# 가드레일 승격 대기 (5축 위반사례) — STAGING

> `docs/guides/DEVELOPMENT_GUARDRAILS.md` 승격 전 수집함. 건별 fakt + 규칙 초안.
> 상태: 제안. 승격 시 본 파일에서 삭제하고 가이드 문서 번호로 편입.

## Correctness

- [ ] **C-G1 이동 후 패치점 전수** (M1 cancel 4건): `patch(`/`monkeypatch`/`setattr` +
  심볼 grep. 테이블·함수·테스트더블 3종. 위반 시 조용한 회귀.
- [ ] **C-G2 발행점 가공 삼중 확인** (E-1 F12 절단): msg 가공 시 TUI/F12/file
  영향 확인. 분리 필요시 이중 필드. 위반 시 forensic 유실.
- [ ] **C-G3 동일 내용 연속 억제** (안내 bare 중복): 메모리 키 비교, 문서 역독 금지,
  F12는 매회 보존, 리셋점(새 시도·성공) 명시. 위반 시 TUI 스팸.
- [ ] **C-G4 파일 직접 기록 금지** (POT 종료 중복): dispatcher가 기록하므로 직접
  기록은 버스 사망 백업으로만. 위반 시 파일 중복.

## Readability

- [ ] **R-G1 폭 함수 단일 출처** (`_display_width` ≡ `display_width`):
  의미 동일 중복 발견 시 즉시 단일화 (R-M3 해소 예정). 위반 시 드리프트.
- [ ] **R-G2 ruff 신규 위반 금지**: `--fix` 전 stdin baseline 대조. 기존분 방치,
  신규분만 수정. 위반 시 무관 churn.

## Architecture

- [ ] **A-G1 계층 미등록 디렉터리 주의** (`sites/`): census 스크립트 미집계.
  core→sites lazy 잔류 (chzzk_client, M2b 해소). 위반 시 역참조 은폐.
- [ ] **A-G2 계약 stub 일자 명시** (classify `""`, cookie `()`): stub는 흡수
  마일스톤과 함께 기재. 위반 시 죽은 계약 방치.
- [ ] **A-G3 보고서 문언 편차 선언**: 문자-설계 충돌 시 intent 기록 후 진행.

## Performance

- [ ] **P-G1 슬롯 이벤트 파일 제외 인지** (`to_f12 = not is_progress`):
  진행줄 파일 부재는 결함 아님. 중복 발행으로 "해결" 금지.
