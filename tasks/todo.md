# TODO — God-object 분할 + 이월 백로그

> 전신: `tasks/archive/[v4.0.0]todo_overengineering_20261008.md` (Phase 0~4 전부 닫힘, 1471 passed).
> 가드레일 후보 G1–G13은 전신 부록에 — 승격 시 `docs/guides/DEVELOPMENT_GUARDRAILS.md`로.
> 원칙: 전신과 동일 (항목 착수 전 전수 grep → 수정 → `pytest` + `ruff` → 1 Task = 1 커밋, 코드·문서 동시).
> 분할 추가 원칙: **이동만, 로직 변경 금지** — 동작 보존이 깨지면(테스트 실패) 중단하고 실측한다.
>
> ## 리스크 수용도 (릴리스 전제): 원자적 실행이면 중 리스크까지 감수한다.
> - 수용: 항목당 1커밋 + 전량 pytest + ruff. 깨지면 해당 커밋만 revert.
> - 불수용: 무음 데이터 손실형, 양 OS 미검증 플랫폼 분기, 사용자 가시 회귀 중 복구 불가형.
> - 베이스라인: 1471 passed, 21 skipped, ruff clean (2026-10-08).

---

## 0. God-object 실측 (2026-10-08)

| 파일 | 줄 | def | 판정 |
|---|---|---|---|
| `minint/ui/main_window.py` | 2699 | 109 | **분할 대상** — 아래 4 seams + shell |
| `minint/control/pot_coordinator.py` | 762 | — | 후보 (POTManager 수명주기 + heal + 버스 발행 혼재) |
| `minint/core/diagnostics/log_emitter_service.py` | 707 | — | 후보 (포매터 vs 빌더 vs 에러표준 3역할) |
| `minint/workers/analyzer.py` | 482 | — | 보류 (단일 책임: 분석 — 길지만 응집) |
| `minint/control/startup_coordinator.py` | 441 | — | 보류 (기동 판정 단일 책임) |

### MainWindow seams (메서드 기준, 실측)

| Seam | 메서드군 | 규모 |
|---|---|---|
| G-STARTUP | `_start_update_check`·`_on_update_check_done`·`_start_first_run_provisioning`·`_start_repair_provisioning`·`_on_stale_found`·`_on_upgrade_done`·`_on_deps_failed`·`_retire_qthread`·`_drop_retired`·`_verify_payload_integrity`·`_retry_deps`·`_on_startup_unlocked`·`_ensure_gate_state` | ~450줄 |
| G-ANALYZE | `run_analysis`·`_arm/_disarm_analysis_watchdog`·`_on_analysis_timeout`·`_maybe_retry_analysis`·`_run_pending_retry`·`_is_stale_analyze_signal`·`on_analyze_success/error`·`stop_analysis_anim`·`_ensure_pot_for_info`·`_preflight_deps_check`·`_platform_of_url` | ~350줄 |
| G-PICK | `_start_pick_flow`·`_open_pick`·`_close_pick`·`_show_pick_menu`·`_on_pick_click/key`·`_refresh_pick_spec`·`_clear_pick_key_handler`·`_start_ids_for`·`_on_format_confirmed/cancelled`·`_spec_component_id`·`_replace_analysis_stream_spec`·`_submit_pick`·`_cancel_pick` | ~350줄 |
| G-DOWNLOAD | `toggle_download`·`_start_download`·`_wait_pot_if_needed`·`on_download_finished`·`_on_bus_download_finished`·`abort_download`·`_esc_action`·`add_concise_task_separator` | ~250줄 |
| G-SHELL (잔류) | init/setup·액션바 배선·버튼·다이얼로그·keyPress/closeEvent·로그 렌더 위임·버스 구독점 | ~800줄 |

선행 사례: `ConciseLogConsole` (위젯을 받는 합성 클래스), `MediaController(view)` — 합성이지 믹스인이 아니다.

---

## Phase 0 — 결정 1건 (코드 손대기 전)

- [ ] **D-GOD-SEAM**: 분리 기제 결정 — 합성(도우미가 `win` 참조, `MediaController` 선례) vs 믹스인.
  Qt 소유권(QObject 부모·시그널)은 MainWindow에 잔류, 로직만 이전이 원칙. 결정 후 G-1~G-4 동일 기제.

## Phase G — MainWindow 분할 (순서: 의존 적은 것부터)

- [ ] **G-1 G-DOWNLOAD** (~250줄, 최소): 다운로드 흐름. 경계: `ctrl`·`console`·`action_bar`는 win 경유.
  DoD: 전량 green + 수동 다운로드 1건 (성공·실패 각 1).
- [ ] **G-2 G-ANALYZE** (~350줄): 분석 흐름. 주의: `_analysis_seq`·워치독 소유권 — 소유자는 win, 판정은 이전.
  DoD: `test_analysis_timeout` 전량 + 실네트워크 분석 1건 (ANAL OK 카드).
- [ ] **G-3 G-PICK** (~350줄): 포맷 고르기 흐름. 주의: `_format_picker_controller` 수명 — win이 소유.
  DoD: pick 테스트 전량 + 수동 pick 1건.
- [ ] **G-4 G-STARTUP** (~450줄, 최대): 기동·수급 오케스트레이션. 주의: `update_worker`·`_pot_manager` 생성 주체.
  DoD: 기동 테스트 전량 + 앱 재기동 수동 확인 (READY·F12).
- [ ] **G-5 G-SHELL 확정**: 잔류 ~800줄이 shell인지 제2 god인지 판정. shell이면 완료 선언, 아니면 G-6 분기.

## Phase H — 후보 판정 (G-5 후)

- [ ] **H-1**: `pot_coordinator.py` (762) — 수명주기/heal/버스 3역할 분리 여부.
- [ ] **H-2**: `log_emitter_service.py` (707) — 포매터/빌더/에러표준 3역할 분리 여부.
- [ ] 제외 가능 — "길지만 응집"이면 잘라내지 않는다 (G10 층위 API 패턴).

## Phase I — 1000줄 초과 분할 (2026-10-09 실측)

- [ ] **I-1**: `core/media.py` (1286) — seams: ①코덱/랭크/itag ②분석 카드 ③포맷 표 ④ENTRY 표 ⑤파일 처리. ③④ 표 조판 묶어 3분할. 주의: 테스트가 `minint.core.media` 직접 참조 — re-export 정리 병행.
- [ ] **I-2**: `ui/log_console.py` (1271) — seams: GridTextEdit(+userData/hover) / ConciseLogConsole / 순수헬퍼(예산·절단·spans, Qt 의존이라 ui 잔류).
- [ ] 제외 — `scripts/heal_matrix.py` (1671): 단일 목적 E2E 드라이버, 정책 범위 `minint/` 한정.

---

## 이월 백로그 (전신에서 — 순서 무관)

- [ ] **B-STDLIB** (F-STDLIB 유보): os.path 20파일 → pathlib, 파일 단위. 조건: Windows 실기 검증.
- [ ] **B-WIN** (G-8): Windows 플랫폼 분기 검증 — 실기 확인 전까지 유보.
- [ ] **B-G5-TEST**: 쿠키 게이트 단언 테스트 (G5 후보 상태 — 현재 없음).
- [ ] **B-GUARD-PROMOTE**: G1–G13 후보 승격 심사 (전신 부록 참조). 실측 1건당 1항 원칙 유지.
- [ ] **B-DEAD-COLOR**: `LOG_COLOR_QUEUE` (#707070) 미사용 상수 제거 — 전수 grep 무참조 확인됨(2026-10-09). theme 정의 + 문서 언급 정리.

---

## 검증 명령어

```bash
uv run pytest tests/ -q
uv run ruff check minint/ scripts/ tests/
```
