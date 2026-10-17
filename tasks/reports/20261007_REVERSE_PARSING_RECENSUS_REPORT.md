# 역파싱 재조사 리포트 — 2026-10-07 (목록 B 완료 후)

> **전신**: `../archive/reports/20261006_REVERSE_PARSING_CENSUS.md` (확정 35건, 2026-10-06 실측)
> **방법**: 4영역 병렬 재스캔 (ui / core / pipeline+workers+control / infra) + 기존 35건 해소 대조
> **잣대**: 렌더 판정 정규식/isdigit/고정슬라이스/`in line` 0건 (ingest 제외)
> **정책**: `docs/guides/LOGGING_POLICY.md` §1 방법론·§5.2 제9원칙

---

## 0. 한 줄 결론

**기존 35건 중 재조사 범위 내 전부 해소 확인. 신규 9건 검출** (ui 3 · pipeline 4 ·
infra 2) + 폴백 잔류 5건 + 유지 정당 4건. 신규는 차기 백로그(R4–R8)로 등록한다.

---

## 1. 해소 확인 (기존 35건)

| 영역 | 해소 | 근거 |
| :--- | :--- | :--- |
| ui | A-F1(spans)·A-F3(userData)·A-F6(토큰)·A-F8(원문우선) | 코드 대조 확인 |
| ui | A-F4·B-F3·C-F8·C-F12 삭제 | 심볼 0건 |
| core | B-F1(spans)·B-F5(구조키)·B-F3(삭제)·B-F4(위치계약) | 코드 대조 확인 |
| pipeline | C-F2·C-F4·C-F6·C-F7·C-F5(위임)·C-F11·C-F12 | 코드 대조 확인 |
| infra | D-F1·D-F2·D-F3·D-F4·D-F5·D-F6·D-F8 | 코드 대조 확인 |

---

## 2. 신규 검출 9건

### U1. `_line_segments` 문자열 색 분기 (ui, 주 경로)

- **위치**: `minint/ui/log_console.py:1256–1274`
- **내용**: `" | 용량:" in line` · `startswith("[v]"/"[+]"/"[~]")` · `line[:2]` ·
  `partition(": ")` 색 분기. spans 없을 때 주 경로로 발동한다.
- **판정**: 현존. spans 있는 줄은 우회하나 bare 문자열 로그 전체가 탐.
- **후속**: R4 — 발행 플래그화 또는 중립화. bare 외부 출력과 내부 bare 문자열을
  분리해야 한다 (후자는 발행자가 안다).

### U2. `len(line) > TUI_HEADER_CHARS` 컬럼 판정 (ui, 약형)

- **위치**: `minint/ui/log_console.py:1252`
- **내용**: 길이로 컬럼 줄 판정. 21자 이하 컬럼 줄은 U1로 추락한다.
- **판정**: 현존 (약형). U1과 함께 처리한다.
- **후속**: R4에 포함.

### U3. spans 정합 `endswith` (ui, 중립)

- **위치**: `minint/ui/log_mirror.py:99–107`
- **내용**: `line.endswith(msg_text)` 불일치 시 spans 폐기 → 중립 렌더.
- **판정**: 현존하나 오착색 없음 (판정→포기). 참고 기록, 후속 없음.

### P1. 터미널 마커 독자 판정 (pipeline)

- **위치**: `minint/pipeline/target_downloader/error.py:63`
- **내용**: `_TERMINAL_FAIL_MARKERS` 8문구 부분일치. `classify()`를 거치지 않는다.
- **판정**: 현존. B4에서 봇 5문구만 단일화하고 터미널은 남았다.
- **후속**: R5 — 터미널 마커를 `classify()`/`_RULES`로 흡수 후 이 분기 삭제.

### P2. 봇 마커 재판정 (pipeline)

- **위치**: `minint/pipeline/target_downloader/error.py:68`
- **내용**: `classify_bot_block` False 후 자체 7문구로 재판정.
- **판정**: 현존. 1차 정당한 분류를 2차 문자열 판정이 뒤집을 수 있다.
- **후속**: R5에 포함 — `_RETRYABLE_BOT_MARKERS` 잔여 7문구도 단일 출처로.

### P3. selector 재매칭 (pipeline)

- **위치**: `minint/pipeline/target_downloader/options.py:87`
- **내용**: `any(s in sel for s in _VP9_POSSIBLE_SELECTORS)` — 자신이 만든
  selector 문자열을 다시 읽어 용기 판정. `v_id="bv"` 명시 선택도 걸린다.
- **판정**: 현존.
- **후속**: R6 — `cfg`/`v_sel`/`a_sel` 구조로 판정.

### P4. `.fNNN` 파일명 정규식 (pipeline, = R1 부채)

- **위치**: `minint/pipeline/progress_emitter_service.py:242`
- **내용**: `_INTERMEDIATE_RE`로 TUI 은닉 판정. hook dict 구조 미활용.
- **판정**: 현존 (감사 기각 수용済). R1로 등록됨.

### I1. `YtdlpError.code` 리터럴 분산 (infra, 경계)

- **위치**: `minint/infra/ytdlp/runner_service.py:101,376` ·
  `minint/infra/dep_fault_signal.py:183` · 생성 6곳
- **내용**: `code == "NOT_INSTALLED"` 게이트 + 리터럴 생성 분산.
  코드 비교라 문자열 파싱은 아니나 enum 미적용.
- **판정**: 경계선. D-F8 동형 잔여.
- **후속**: R7 — `YtdlpCode` enum (str 상속, 값 유지).

### I2. runner `classify()` 내부 호출 (infra, 소지)

- **위치**: `minint/infra/dep_fault_signal.py:336` (`code = classify(str(ex))`)
- **내용**: CLI stderr 최초 분류용 `classify()`를 내부 예외 객체에 재사용.
- **판정**: 소지. CLI ingest 자체는 정당하나 내부 호출 1줄은 경계.
- **후속**: R8 — 내부 예외는 타입/코드 경로로, `classify()`는 CLI ingest 전용.

---

## 3. 폴백 잔류 5건 (신규 아님, B8 기록 유지)

A-F7 스탬프 · A-F8 역분할 · A-F9 partition · C-F3 문자열 폴백 · C-F10 split.
상세는 `tasks/todo.md` B8 항목 및 잔여 부채 R1–R3.

---

## 4. 유지 정당 4건 (감사 확정)

B-F4 위치계약 (SCOPE ASCII 불변식 확인) · B-F6 파싱없음 · A-F2 외부출력 ·
A-F5 자기출력 (논리 기각·유지 인정). 상세는 감사보고서 검토 반영 기록.

---

## 5. 차기 백로그 (본 리포트 신규)

- [ ] **R4**: U1+U2 — `_line_segments` 문자열 색 분기 구조화
- [ ] **R5**: P1+P2 — 터미널/봇 잔여 마커 단일화
- [ ] **R6**: P3 — selector 구조 판정
- [ ] **R7**: I1 — `YtdlpCode` enum
- [ ] **R8**: I2 — `classify()` CLI 전용화
- 기존 R1–R3 (2026-10-07 todo 잔여 부채)는 유지.

---

> **작성**: 2026-10-07 · 목록 B 완료 후 4영역 병렬 재스캔
> **상태**: 조사 완료, 치유 미착수 — R4–R8 백로그 등록
