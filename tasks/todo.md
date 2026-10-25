# TODO — 살아 있는 백로그 (정본)

> **이력 보관**: 2026-10-23 이전의 닫힌 Phase(G·I·Y·T·U·SEC·S)·결정 로그·부록은
> [`tasks/archive/todo_legacy_20261023.md`](archive/todo_legacy_20261023.md)에 동결.
> 이 파일에는 **미완 항목만** 둔다. 완료 시 해당 줄을 삭제하고 커밋 해시를 CHANGELOG에 적는다.
>
> **베이스라인**: 2408 passed / 23 skipped / ruff 0 (2026-10-23).
> **원칙**: 항목 착수 전 전수 grep → 수정 → `pytest` + `ruff` → 1 Task = 1 커밋 (코드·문서 동시).
> **분할 원칙**: 이동만, 로직 변경 금지 — 동작 보존이 깨지면 중단하고 실측한다.
> **리스크 수용도**: 원자적 실행이면 중 리스크까지 감수. 불수용 = 무음 데이터 손실,
> 양 OS 미검증 분기, 복구 불가 사용자 가시 회귀.

---

## 0. God-object 실측 (2026-10-23 — code = 빈줄·`#`·docstring 제외)

| 파일 | total | code | 판정 |
| --- | --- | --- | --- |
| `minint/ui/main_window.py` | 2442 | 1662 | **분할 대상** — G-PICK 이관 완료, 잔여 seam |
| `minint/ui/pick_controller.py` | 1729 | 1399 | **분할 대상** — G-PICK-FMT 이관 결과물 |
| `minint/core/media_tables.py` | 1283 | 796 | 바 하회 (I-1' 완료) |
| `minint/control/analyze_coordinator.py` | 1213 | 848 | 바 하회 |
| `minint/workers/analyzer.py` | 1026 | 666 | 바 하회 |
| `minint/ui/task_card_text.py` | 901 | 604 | 해제 (I-2' 완료) |
| `minint/sites/youtube_vod.py` | 901 | — | 바 하회 (구 `pipeline/target_downloader/`) |
| `minint/ui/components/format_picker_overlay.py` | 892 | 591 | 바 하회 |
| `minint/control/pot_coordinator.py` | 692 | 486 | 바 하회 |
| `minint/control/download_coordinator.py` | 641 | 522 | 해제 (1210→641) |
| `minint/ui/log_console.py` | 579 | 476 | 해제 (1607→579) |
| `minint/core/media.py` | 351 | 251 | 해제 (1627→351) |
| `minint/foundation/diagnostics/log_emitter_service.py` | 710 | — | 바 하회 |

> total 1000줄 초과 = **5개** (main_window·pick_controller·media_tables·analyze_coordinator·analyzer).
> 5축 Readability 100 목표는 "초과 1개 이하" — 잔여 4개 분할이 필요하다
> ([`[22]` 5축 100 플랜](%5Bv4.0.0%5D%5B22%5Dfive_axis_100_plan.md) §4).

---

## Phase V — 2차 감사 잔여

- [x] 레이어 재작업 (control→ui 0, core→{infra,control,pipeline,ui,workers} 0)
- [x] 죽은 코드 정리 (`TuiTextDocumentLayout`, `minint.core.config` 경로)
- [x] **거짓·인형극 테스트 전수조사** (2026-10-23, 2,298 함수 census → 실결함 4건 복구 `90648077`)
  - 잔여 P3 7건: 소스 내 호출 "존재" 단정(`test_task_separator`·`test_integrity_notice` 2·
    `test_log_regressions`·`test_analysis_timeout` 외 2). 배선 계약이라 수용 판정.
- [x] **414건 블랭킷 재검토** — 3스냅샷 동일규칙 재계수(411→430→486), 미문서화 광역 **0건**.
      C-10 종결 (증거: `20261023_5AXIS_PHASE_V_REPORT.md` §3.2)
- [ ] **문서 정비** (100+건 재작성·SSOT 링크화) — 코드 안정 후. Phase V2 §4와 통합.

## Phase V2 — 5축 100점 달성

> 정본: [`tasks/[v4.0.0][22]five_axis_100_plan.md`](%5Bv4.0.0%5D%5B22%5Dfive_axis_100_plan.md)

- [ ] **C축(Deps-21)**: 기동 직렬화 게이트 + 허위 표기 제거 — 7 task
      ([`[21]`](%5Bv4.0.0%5D%5B21%5Dstrict_serial_deps_provisioning_plan.md), 교정 2건 반영)
- [ ] **R축**: R-6·R-7·R-13·R-14 해소 + God 4개 분할 → 페널티 0
- [ ] **A축**: A-3p(분할)·A-8p(entry 잔류)·A-2(버스 역전) 판정 종결
- [ ] **P축**: P-3p·P-6p 계측 종결 + 기동 지연 예산 회귀 테스트

## Phase P — 핵심 기능 플랜 연계 (v4.0.0)

- [ ] **Plan [18] TUI History Explorer & SQLite Archive**:
  - `HistoryStore` 무의존성 고속 SQLite 스토리지 (`minint/core/history_store.py`)
  - `HistoryLayoutEngine` 3-패널 모노스페이스 텍스트 조판 (아스키 `│` 배제, 공백 분할)
  - `TuiGridOverlay` QPainter 정수 픽셀 세로선 연동
  - 단일 뷰포트 `ViewMode` 전환 (`STREAM` ↔ `EXPLORER`, `F5`) 및 키보드/마우스 히트테스트 원터치 액션 (`Enter`/`O`/`R`/`Del`)

## Phase A — 오디오만 다운로드 (잔여)

- [ ] **A-5b 썸네일 합성 — 라이브/치지직**: `thumb_url` 데드 파라미터에 물을 썸네일 URL
      원천이 없다 (치지직 API 무키, YT라이브 오디오 경로 제외). 원천 확보(네트워크 실측)
      후 수동 ffmpeg 첨부 설계. DoD: 산출물 내장 확인 1건.
- [ ] **A-5b-1 YT-LIVE 오디오 전용** (설계 기록): (1) 셀렉터 `ba/b` 단일 오디오 URL,
      (2) AAC→m4a·OPUS→webm copy·그외 mp3 후변환(A-4b 재사용), (3) pick·카드 게이트 해제.
      live 오디오 rendition 실측이 선행 조건.

## 이월 백로그

- [ ] **B-THEME-ROLES**: 테마 교체 없음(Tokyo Night 유지). 신 요소 역할 배정만 —
      `>` primary(accent blue, path `>`와 분리), HUD 팝업 bar, `blocked`(error 적색 유지).
- [ ] **B-THEME-SWAP** (유보): 테마 전체 교체. `theme_shots_compare.html` 10종+alpha에서 선정.
- [ ] **B-STDLIB**: `os.path` 20파일 → `pathlib`, 파일 단위. 조건: Windows 실기 검증.
- [ ] **B-WIN**: Windows 플랫폼 분기 검증 — 실기 확인 전까지 유보.
- [ ] **B-G5-TEST**: 쿠키 게이트 단언 테스트 (현재 없음).

## 검증 자산

- `scripts/heal_matrix.py`: deps 수급 E2E 드라이버 — `--selftest`(CI) + `MININT_HEAL_E2E=1`(실제 수급).

## 제외·유보 (재론 금지 — 사유는 archive 부록)

- 네이티브 드래그 복사 → "행 복사 / 전체 복사" 액션 대체 (실손실 1건 수용).
- 문서 100+건 재작성 중 "A-2 이벤트버스 역전"은 D-GOD-SEAM 충돌로 기각 —
  단 Phase V2 A축에서 판정 종결 대상.

---

## 검증 명령어

```bash
uv run pytest tests/ -q                      # 전 스위트 (227파일)
uv run ruff check minint tests scripts main.py
```

메모리 제약 환경은 3분할: `ls tests/test_*.py | split -l 76 - /tmp/half_`.
