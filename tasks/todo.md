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

## 0. God-object 실측 (2026-10-11 갱신 — code = 빈줄·`#`·docstring 제외)

| 파일 | total | code | 판정 |
|---|---|---|---|
| `minint/ui/main_window.py` | 5289 | 3934 | **분할 대상** — 아래 6 seams + shell |
| `minint/ui/task_card_text.py` | 1382 | 1049 | **분할 대상** — 배치측 이관 (I-2') |
| `minint/control/download_coordinator.py` | 1210 | 1024 | 제외 (G-1 신생·단일 책임 — G-5에서 재판정) |
| `minint/core/media.py` | 1627 | 1016 | **분할 대상** — 표 조판 이관 (I-1') |
| `minint/ui/log_console.py` | 1607 | 933 | 제외 (바 하회 — I-2 닫힘) |
| `minint/control/pot_coordinator.py` | 655 | 479 | 제외 (바 하회 — H-1은 유지 판정만) |
| `minint/core/diagnostics/log_emitter_service.py` | 717 | 547 | 제외 (바 하회 — H-2는 유지 판정만) |
| `minint/ui/components/format_picker_overlay.py` | 882 | 706 | 제외 (바 하회) |
| `minint/pipeline/target_downloader/youtube_vod.py` | 866 | 692 | 제외 (바 하회) |

> 2026-10-08 → 10-11 사이 main_window가 2699 → 5289로 불었다 (배치/ENTRY 플로우).
> 구 seam 추정치(G-2~G-4 약 350줄)는 무효 — 아래 전부 재실측. win 잔여
> 다운로드 메서드는 `DownloadCoordinator` 위임 껍데기라 shell 잔류가 정당.

### MainWindow seams (메서드 기준 실측, code 줄)

| Seam | 메서드군 | code |
|---|---|---|
| G-ANALYZE | `_ensure_pot_for_info`·`_preflight_deps_check`·`_platform_of_url`·`_is_url_analyzed`·`run_analysis`·`_clear_analysis_progress_slot`·`stop_analysis_anim`·`_clear_analysis_status_later`·`_arm/_disarm_analysis_watchdog`·`_on_analysis_timeout`·`_maybe_retry_analysis`·`_run_pending_retry`·`_is_stale_analyze_signal`·`on_analyze_success`·`_seed_task_card_later`·`on_analyze_error`·`_retry_deps` | ~635 |
| G-PICK-FMT | `_start_pick_flow`·`_open_pick`·`_close_pick`·`_task_pick_open`·`_pick_anchor_id`·`_task_matching_url`·`_show_pick_menu`·`_install_pick_devices`·`_on_pick_click/key`·`_note/remove_owned_spec`·`_refresh_pick_spec`·`_pick_first_url`·`_sync_pick_ids_to_tasks`·`_clear_pick_key_handler`·`_start_ids_for`·`_on_format_confirmed/cancelled`·`_spec_component_id`·`_replace_analysis_stream_spec`·`_submit/cancel_pick`·`_close_dl_batch` | ~656 |
| G-PICK-ENTRY | `_open_batch_entry`·`_open_entry`·`_batch_pick_open`·`_refresh_batch_live`·`_close_pick_if_anchored`·`_batch_for_source_url`·`_entry_target_batch`·`_entry_anchor_ids`·`_show_entry_menu`·`_on_entry_key`·`_refresh_entry_spec`·`_on_entry_confirmed/cancelled` | ~434 |
| G-CARD (신규) | `_on_task_card_click`·`_clear_task_hover`·`_on_task_hover`·`_on_card_action_requested`·`_on_batch_action`·`enqueue_urls_to_task_manager`·`pick_txt_from_path`·`_split_batch_lines`·`_wrap_confirmed_targets`·`_confirmed_playlist_context`·`_confirmed_entry_targets` | ~667 |
| G-STARTUP | `_terminate_pot_server`·`_on_pot_work_tick`·`_poll_watchdogs`·`_verify_payload_integrity`·`_retire_qthread`·`_drop_retired`·`_start_update_check`·`_on_update_check_done`·`_start_first_run/repair_provisioning`·`_on_stale_found`·`_on_upgrade_done`·`_on_deps_failed`·`_on_pot_finished`·`_on_startup_unlocked`·`_ensure_gate_state` | ~217 |
| G-RENDER (신규) | `_render_concise`·`_mirror_event_full`·`_mirror_full_log`·`append_concise_log`·`toggle_verbose_log`·`refresh_analysis_card`·`add_concise_task_separator` | ~323 |
| G-SHELL (잔류) | init/setup/closeEvent·키/이벤트·`update_ui_state`·다운로드 위임 껍데기·버스 구독점 | ~1000 → G-5 판정 |

### MainWindow seams (삭제 — §0 표로 통합, 2026-10-11)

선행 사례: `ConciseLogConsole` (위젯을 받는 합성 클래스), `MediaController(view)` — 합성이지 믹스인이 아니다.

---

## Phase 0 — 결정 1건 (코드 손대기 전)

- [x] **D-GOD-SEAM**: 분리 기제 결정 — 합성(도우미가 `win` 참조, `MediaController` 선례) vs 믹스인.
  Qt 소유권(QObject 부모·시그널)은 MainWindow에 잔류, 로직만 이전이 원칙. 결정 후 G-1~G-4 동일 기제. (합성 `DownloadCoordinator(main_window)` 확정)

## Phase G — MainWindow 분할 (순서: 의존 적은 것부터, 2026-10-11 재편)

- [x] **G-1 G-DOWNLOAD**: `minint/control/download_coordinator.py` 이관 완료.
- [ ] **G-2 G-ANALYZE** (code ~635 → `AnalyzeCoordinator`, ~800 raw): 분석 흐름. 주의: `_analysis_seq`·워치독 소유권 — 소유자는 win, 판정은 이전.
  DoD: `test_analysis_timeout` 전량 + 실네트워크 분석 1건 (ANAL OK 카드).
  - [step 1 완료]: `AnalyzeCoordinator` 골격 + arm/disarm/clear 3종 이전 (위임 껍데기, 호출부 무손상).
  - [step 2 완료]: poll + timeout 이전. 다형성(win 경유 호출) 유지 — 대역 오버라이드 착신 보장.
  - [step 3 완료]: retry·pending·seed 이전. 위임 껍데기, 호출부 무손상.
  - [ ] **G-2a 이벤트 전파화** (2026-10-11 합의): `on_analyze_success`가 카드 시드·태스크 매칭을
    직접 배선하지 않고 상태머신(TaskManager 전이)으로 전파, 뷰는 구독으로 반응.
    T-3 운전사는 현행 패턴(전이 + seed 직접) 유지 — 이 리팩터가 T-3 선행조건이 아님.
- [ ] **G-3F G-PICK-FMT** (code ~656 → `PickFormatCoordinator`, ~850 raw): 포맷 표 수명·동기·확정. 주의: `_format_picker_controller` 수명 — win이 소유.
  DoD: pick 테스트 전량 + 수동 pick 1건.
- [ ] **G-3E G-PICK-ENTRY** (code ~434 → `PickEntryCoordinator`, ~600 raw): ENTRY 표·배치 selected 연동. 주의: `_entry_batch_id` 연결 — win이 소유.
  DoD: entry/pick-anchor 테스트 전량 + 수동 [lst]→[sav] 1건.
- [ ] **G-CARD** (code ~667 → `CardActionCoordinator`, ~850 raw, 신규): 카드 클릭·호버·액션·enqueue·txt/배치 타깃. 주의: PICK 진입점 호출 — G-3F/E 먼저 (위임 안정).
  DoD: click/hover/anchor 테스트 전량 + 수동 버튼 전수.
- [ ] **G-4 G-STARTUP** (code ~217 → `StartupCoordinator`, ~350 raw): 기동·수급·업데이트 스레드. 주의: `update_worker`·`_pot_manager` 생성 주체 + Qt 소유권은 win 잔류 (D-GOD-SEAM).
  DoD: 기동 테스트 전량 + 앱 재기동 수동 확인 (READY·F12).
- [ ] **G-RENDER** (code ~323 → `ConciseRenderService`, ~450 raw, 신규): `_render_concise` + 미러 + verbose 토글 + 분석 카드 + 구분자. consumers가 다 굳은 뒤 마지막에 (이중 손댐 방지).
  DoD: render/concise/separator 테스트 전량.
- [ ] **G-5 G-SHELL 확정**: 잔류 ~1000 code가 shell인지 제2 god인지 판정. shell이면 완료 선언, 아니면 G-6 분기. `download_coordinator` 재판정 병행.

---

## Phase P — 핵심 기능 플랜 연계 (v4.0.0)

- [x] **Plan [17] 다중 다운로드 WorkerPool & 백엔드 오케스트레이션**:
  - `TaskManager` 워커 풀 & 동시성 제어기 (`minint/control/task_manager.py`)
  - `DownloadTask` 불변 도메인 모델 (`minint/core/task_model.py`)
  - `DownloadCoordinator` 분리 및 연동
  - **피봇 완결**: 독립 위젯 전면 배제 및 `ConciseLogConsole` 단일 뷰포트 복원 완료 (`9851c82f`).
- [ ] **Plan [18] TUI History Explorer & SQLite Archive**:
  - `HistoryStore` 무의존성 고속 SQLite 스토리지 (`minint/core/history_store.py`)
  - `HistoryLayoutEngine` 3-패널 모노스페이스 텍스트 조판 (아스키 `│` 배제, 공백 분할)
  - `TuiGridOverlay` QPainter 정수 픽셀 세로선 연동
  - 단일 뷰포트 `ViewMode` 전환 (`STREAM` ↔ `EXPLORER`, `F5`) 및 키보드/마우스 히트테스트 원터치 액션 (`Enter`/`O`/`R`/`Del`)

## Phase H — 유지 판정 (2026-10-11: 바 하회로 전원 유지, G-5에서 재판정 없이 종결)

- [x] **H-1**: `pot_coordinator.py` (code 479) — 유지. 길지만 응집이면 자르지 않는다.
- [x] **H-2**: `log_emitter_service.py` (code 547) — 유지.
- [x] **H-3**: `download_coordinator.py` (code 1024) — G-1 신생·단일 책임이라 유지. G-5에서만 재판정.

## Phase I — 1000줄 초과 분할 (2026-10-11 재편)

- [ ] **I-1'**: `core/media.py` (code 1016) — 표 조판만 `core/media_tables.py`로
  (M-TABLES ~368 + M-ENTRY ~77 + 공유 행헬퍼, ~520 code). M-FORMAT(~242)·
  M-ANALYSIS(~148)·M-FILE(~108)은 잔류 (~570 code). 테스트의
  `minint.core.media` 직접 참조는 re-export shim으로 유지.
  DoD: media/pick/entry/spec 계열 테스트 전량.
- [ ] **I-2'**: `ui/task_card_text.py` (code 1049) — 배치측만
  `ui/task_card_batch.py`로 (T-BATCH ~478, ~550 code). 단일+공유 잔류
  (~570 code). `task_card_text`에서 re-export.
  DoD: task_card_* 테스트 전량.
- [x] **I-2 구안 닫힘**: `ui/log_console.py` (code 933) — 바 하회로 분할 취소.
- [ ] 제외 — `scripts/heal_matrix.py` (1671): 단일 목적 E2E 드라이버, 정책 범위 `minint/` 한정.

---

## Phase S — 5축 감사 반영 (2026-10-12, 팩트체크済み)

> 출처: `tasks/reports/20261012_5AXIS_FULL_SCAN_REPORT.md`(코드 34.6) +
> `20261012_DOC_5AXIS_AUDIT_REPORT.md`(문서 27.2). 표본 P0·P1 전건 실측 일치
> 확인 (줄번호만 드리프트). 방향: 작은 근본 수정 먼저, 문서 재작성·대규모
> 역전은 보류, 성능은 계측 후.

- [x] **S-2 pilot hook env 게이트** (완료): prod 기본 OFF, 세션에서만 ON.
  `eval` 유지. 실행 시 `MININT_ENABLE_PILOT=1` 필요.
- [x] **S-1 파일명 살균** (완료): 중앙 `sanitize_path_part` 단일 진실.
  감금 가드는 정상 custom 폴더 차단으로 제외 (살균으로 구조 차단済み).
- [x] **C-1/C-2 finalize 유실** (완료): `skip_targets=[]` 선행 초기화 +
  `failed_targets` 정식 필드 + 전개 실패 집계 연결. ctx-None時は 최소 ctx 결론.
  DoD: 추출-실패 주입 테스트.
- [x] **C-5 빈 entries 가드** (완료): `.get` 가드 + 분류 실패 마감 테스트.
- [x] **C-6 main.py:38 경로 수정** (완료): `minint.core.diagnostics`로 교정. DoD: 기동 회수 동작.
- [x] **C-7 전이·완료 판정** (완료): PAUSED→READY 등록 + `fail==0 and success>0` 교정.
  DoD: 전이·부분실패 테스트.
- [x] **S-4 쿠키 격리** (완료): 전용 dir + 0600 + 4도메인 화이트리스트 +
  종료·기동 정리. DoD: 권한·경계·정리 테스트.
  DoD: 권한·잔류 테스트.
- [x] **A-1 TXT stale 세대 가드** (완료): 인도에 세대 동봉 + 현행 불일치 폐기.
  중단 시 슬롯은 stop이 직접 정리. DoD: 역전 주입 테스트.", 1)
- [x] **A-2 종료 대기** (완료): 중단 핸들 보관 + 종료 확정 시 bounded wait(1.5s).
  초과분 WARN 1줄. DoD: 종료 테스트.", 1)
- [x] **P-1 reflow 폭풍 계측** (완료): 실측 마감/삭제 1.4s·4회 → 0.35s·1회
  (일괄 API). 틱 O(V²) 불발(200멤버 0.5ms/tick, surgical 적중) — 범위 제외.
  피커 1회/key(멀티블록, 별도 수술 필요)는 P-1b로 이월.
- [x] **R-2 중복 제거** (완료): `needs_pot`→task_model 단일 출처 +
  `_is_same_batch` 사본 삭제(유일 호출부 잔류). DoD: 동일성 테스트.
- [ ] **보류**: 문서 100+건 재작성 (코드 안정 후) · A-2 이벤트버스 역전 (D-GOD-SEAM 충돌로 기각) ·
  414건 블랭킷 정리 (접촉 시) · sham 테스트 전량 전환 (건별).

## Phase V — 2차 감사·재평가 (5축 라운드 2)

> 전제: 수용항목(Phase S) 전량 완수 후. 같은 루브릭으로 review + 새 baseline 측정.

- [x] **C-3 SessionState 인덱싱** (완료): 생성자에서 스냅샷 1회 흡수 —
  하류 16곳 무수정 호환. 호출부 전원 None 실측(잠재→종결).
- [x] **C-4 POT 승격 사문화** (완료): ctx.v_spec 판독 + 문자열 높이 파싱 +
  coordinator v_spec 운반. DoD: 승격 발동 테스트.
- [x] **C-8 URL `in` 매칭 제거** (완료): `same_target` 단일 출처로 12곳 교체
  (정규화 동등→영상ID 동등). 양방향 오판 재현 후 수리. DoD: 계약 테스트.
- [ ] **레이어 재작업** (설계 후): control→ui·core→infra 역참조 해소 + G/I 분할 연계.
- [ ] **문서 정비** (코드 안정 후): 100+건 재작성, SSOT 링크화, 기준선 수치 갱신.
- [ ] **거짓·인형극 테스트 전수조사**: 계약-설계 판별 후 거짓만 전환 (건별).
- [ ] **414건 블랭킷 재검토**: 접촉 시 수정 원칙 유지 + 현황台帳.
- [ ] **P-1b 피커 surgical** (후속): `replace_component` 멀티블록 제자리 치환.
- [x] **5축 재평가** (완료): 34.6 → **59.4** (94/56/19/69/59).
  보고서 `tasks/reports/20261013_5AXIS_REEVAL_REPORT.md`. 잔류 P0 1건(P-1).

## Phase W — 90점 로드맵 (전축 90+, 평균 ≈97)

> 산정: 동일 루브릭. Corr 94→100, Read 56→99, Arch 19→93, Sec 69→100, Perf 59→94.
> 상세 해법은 세션 로그 (축별 실측 기반). 순서 = 아래 의존성 그래프 위상순.

```
W-1(C-9) ─┬─────────────────────────────→ W-17(C-10, 코드 확정 후)
W-2(ArchM0) ─→ W-12/W-13 (속성 선행)
W-3(S-2b) ─→ (독립)
W-4(S-5) ─→ W-14(ArchP3, 핀 함수 선행)
W-5(R-1) ─┬→ W-8(SecM3, binary 통합 전제)
           └→ W-10(PerfM5, updater 동일파일)
W-6(PerfM1/2) ─→ W-12(ReadM8, 고친 뒤 분할)
W-7(ReadM2-7) ─→ (독립 배치)
W-9(PerfM3) ─→ W-15(ReadM12, 수술 뒤 분할)
W-11(ArchP1 G-2) ─→ W-13(ReadM9-11, 로직 이관 뒤 뷰 분할)
W-12(ReadM8+ArchP2) ─→ W-15
W-14(ArchP3) ─→ W-16(ArchP4 A-5)
```

- [x] **W-1** Corr M1: C-9 중복 2건 병합 (완료).
- [x] **W-2** Arch M0 (정정): 위임 11곳 직접 접근만.
  PotState·파사드 삭제 기각 (prod 사용 중 실측). A-7 doc 잔류는 W-18로.
- [x] **W-3** Sec M1: S-2b eval 삭제 + frozen 2중 게이트 (완료).
- [x] **W-4** Sec M2: S-5 핀고정 + ffprobe_exe (완료). bare 실행 0건.
- [x] **W-5** Read M1 (정정): 캐시 사체+거짓주석 제거만.
  `binary.py` 삭제 기각 — runner live 경로 실측. Perf M5 대상 소멸.
- [x] **W-6** Perf M1/M2: 틱 단일화 + O(V) (완료). 출력 동일 실증.
- [x] **W-7** Read M2–M7 안전 배치 (완료): M3·R-11·R-8(media_tables 분할) 완료.
  M2→W-17 이월, M5·R-14 기각 (비용>이득). media.py 1654→863.
- [x] **W-8** Sec M3: fail-closed + ignore-scripts (완료).
  binary.py residual은 실행검증 패턴으로 유지 (urlopen済み).
- [x] **W-9** Perf M3/M4: 피커 surgical + viewport (완료).
  nav 14s→43ms·0회, 표식 파손 1건 수리 후 pick_anchor 녹색.
- [x] **W-10** 소형 배치 (완료): Sec M4/M5/M6 + Perf M6/M7 + 핑 캐시.
  P-3 전면 비동기화 기각 (reap 유령방지·sham 결합 — 분석 기록).
- [x] **W-11** Arch Phase 1: G-2 완결 (완료): entry·error·success 이관.
  main_window 5911→5435. 바인딩·순환 2건 수리 (house 패턴·core 이관).
- [x] **W-12** Read M8 (완료): task_card_batch 분할, text 1470→974.
  click 3건·retry 1건 기존불량. Arch P2 잔여(R-5)는 W-13으로.
- [x] **W-13** Read M9–M11 (완료): R-5ab·R-4ab·R-3 흡수 이관.
  ErrorCard 2건 기존불량.
- [x] **W-14** Arch Phase 3 (완료): A-4 주입·A-6 탈Qt·A-9 절단·A-8 이관 +
  tick 흡수 이관. cookies.py 유보 (체인 과대, 台帳).
- [x] **W-15** Read M12 + coord 분할 (완료): log mixin 3종 +
  starter/retrier 분리. 1000줄 초과 main_window만 잔류 (페널티 −8→0).
- [x] **W-16** Arch Phase 4 (완료): foundation 이전으로 infra→core 0건.
  dead remux 삭제. cookies.py만 잔류. 최종 재채점은 W-18.
- [x] **W-17** Corr M2/M3 (완료): 고아 삭제 + sham 13파일 전환/삭제.
  정적 게이트 유지 (import-ban·spec·배치·paint). pass 54건 정당 기록.
- [x] **W-18** 문서·414·최종 재채점 (완료): 34.6→59.4→**89.8**
  (100/92/69/100/88). 414台帳: 448건 중 394 정당·54 teardown. 보고서 FINAL.

## Phase X — 부채 완납 (점수 무관, 전량 해소)

> 전제: W-18 완료 (89.8). 목표는 잔류 0건. P-6 cap만 사용자 결정 게이트.
> 순서: 아래 **통합 그래프** (X 단독 그래프 폐기 — R/T와 얽힘).

- [x] **X-1** M1b 이벤트 소유 역전 (완료): `TaskCardEvent` 발행 (seed/refresh/finalize) +
  `core/batch_query` 데이터 이관 + picker 동기 win 헬퍼. DoD: control→ui 0건
  (test_layering AST census). starter/retrier는 coordinator 경유 유지.
- [x] **X-2** God 분할 (완료): entry/pick/download/view 잔재 → 컨트롤러.
  main_window 4977줄 단계적 축소 (완전 1000은 목표 아님, 책임 분리).
  X-1 선행 (이벤트가 있어야 view가 얇아진다).
  - [x] **X-2a** PickController (31메서드+헬퍼, win delegate, 상태는 win 유지).
  - [x] **X-2b** EnrichController (5메서드+헬퍼, 동일 패턴).
  - X-2 종결: 잔여는 view-core(paint·click·hover·콘솔 소유) + 위임済(delegates) — 추가 분리 無.
- [ ] **X-3** cookies provider 주입: M2b 흡수로 취소 (도메인이 핸들러 소유).
  호출부 6+곳 (chzzk·analyzer·TXT·settings·tests). core→infra 0건 마감.
- [x] **X-4** Read 잔류 (완료, 실체분만): `format_log_line` spec 인자 삭제.
  ConsoleEntry(부재)·nested hoist(지칭불명)·GateState(응집 유지)는 moot/keep으로 종결.
- [x] **X-5** Perf 잔류 (완료, 실측 moot): verify 0ms·reap 36ms(종료시不可視).
  P-7 one-liner 인용 루프는 E-3에서 삭제済. 워커행 이관할 프로파일 근거 없음.
  P-6 cap (완료분 200 LRU prune)은 히스토리 UX 변경이라 사용자 결정 게이트 (유지).
  → 2026-10-14 결정: 안1 (sqlite 무제한 아카이브 + UI 분리 + 수동삭제, LRU 폐기) — 조사 `tasks/reports/20261014_DOWNLOADER_HISTORY_RESEARCH.md`, 구현 `download_archive.py`.
- [x] **X-6** 문서·채점 (완료): arch 3종 수술분 반영 + 5축 리스코어 90.2.

## Phase R — 사이트·미디어 확장성 재설계 (전면 rewrite, 릴리스 전)

> 근거: `tasks/reports/20261013_SITE_MEDIA_EXTENSIBILITY_REDESIGN_REPORT.md`.
> 방침: 구조만 rewrite, 로직 동결 (행위는 E2E로 잠금).
> Phase X와 관계: X-1 유지 (직교) · X-3은 M2b 착수 시 취소 (흡수) ·
> X-2/X-4 중 삭제 대상 겹침분 취소 (task_card_text·media 잔재).

- [x] **M0** 계약 동결 (완료, `dc98b3f`): `sites/protocol.py` +
  `media/kinds.py`·`variant.py` + `cards/spec.py` + 계약 테스트 3건 녹색.
- [x] **M1** 사이트 레지스트리 + 라우팅 교체 (완료): `registry`·`generic` +
  youtube·chzzk 껍데기, dispatch 위임, ContentKind LIVE 단일화 + site.
  DoD: resolve 7케이스 + 전환 테스트 green (신규 실패 0, 기존불량 3 유지).
  Checkpoint 편차: `CHZ` 표시 약칭 잔류 (C1 설계) — 라우팅 심볼(`_is_chzzk`·
  테이블·LIVE_*·조건분기)은 0건. protocol download 서명 개정 (M0 계약 수정).
- [x] **M2a** 플러그인 껍데기 (완료): Referer 단일 출처·핸들러 패키지 경유
  (패치점 유지)·container→media 이동. M1 회귀 4건 수리.
- [x] **M2b** 다운로더 플러그인화 (완료): M2b-1 쿠키 격리 + M2b-2 chzzk_api 이전 +
  M2b-3 모듈 이전 (youtube_vod/live·chzzk→sites, td PEP 562 lazy).
  X-3 취소 (흡수 완료). 실측: chzzk API 실호출 (동일 영상·제목 일치).
  artifact 증명(mp3/TS 실파일)은 M5 E2E로 이관. cookies.py는 infra로 잔류
  (브라우저 기계론, 사이트 지식 아님 — 편차 기록).
  잔류 사이트 분기: main_window 태그 fast-path·flatten 플레이형상 (표시·kind용).
- [x] **M3a** variants carry (완료): FormatVariant.id + adapter +
  task.set_formats dual-write (2점). 렌더·선택 무변동, 신규 실패 0.
- [x] **M3b-a** variants 방출·흡입 (완료): split helper + 분석 3점 방출 +
  overlay variants 인자 + naming ext 테이블. 신규 실패 0.
  (selected_ids는 YAGNI — M5 소비처와 함께. 다운로드경로는 스칼라라 대상 아님.)
- [x] **M3b-b** 소비 이관·삭제 (완료): 리더 전량 variants + v/a 키·필드·로컬 삭제.
  `grep "v_list\|a_list" minint/` 0건. 신규 실패 0 (기존 20 유지).
  selected_ids는 M5로 (YAGNI 확정).
- [x] **M4** 카드 스키마 구동화 (완료): variants 절단·KIND_ROLE→theme·
  l2 단일 출처·spec/render 계약 + IMAGE 목업. if-video/chzzk 0건 확인.
  V/A pick표는 M3b로 (deferred). 기존 카드 테스트 전량으로 스냅샷 대체.
- [x] **M5** 증명 (완료): M5a twitch.py 1파일 + registry 등록·match 1곳 +
  M5b fetch.py (urllib+zip) + E2E 6건 green. 기존파일 수정은 registry 1곳.
  편차: item.site는 "generic" 유지 (라우팅은 match, BUG-20 key-우선 보존).
  초과 시 M1/M3 회귀 (미발생).
- [x] **M6** 삭제·문서 마감 (완료): td PEP 562 shim 삭제 + youtube_live 삭제 +
  `_KIND_ROLE` 별칭 삭제 + 패치점 sites/* 이동 + 아키텍처 문서 1건.
  신규 실패 0 (test_tool_log 1건 부활 — 구경로 테스트 갱신).

## Phase T — TUI append-only ([20] 개정, 원안 일부 기각·조건부)

> 원안: `tasks/[v4.0.0][20]tui_append_only_plan.md`. 실측 대조 결과 D-2 원안·
> D-6/D-8 무조건 수용을 기각, 아래 개정으로만 진행.
> 순서: 아래 **통합 그래프** (구 "E-1 → R-M1..M4 → E-2..E-6" 폐기 — R 완결 우선으로 변경).
> 전제: 전량 `pytest` 서브셋 (전체 스위트는 OOM) + `ruff` + 800px·와이드 스모크.

- [x] **E-1** 제목 cols 캡 (완료): cap 헬퍼는 `foundation/text_parser`행 순수함수 +
  3점 호출 (카드 L1·`_with_title:143`·ENTRY 제목). DoD: 146자 표본 3경로 ≤예산.
- [x] **E-2** 발행점 스로틀 (완료): VOD 틱 1Hz + 동내용 억제 + 하트비트 게이트内.
  ingestion(속도창)은 매 콜백 유지. live 펄스 10Hz 유지(단일 in-place 라인).
  실측: 5동시×10Hz×10s=505 hook → 게이지46+비트46 (구 1010, ~11×). 분석틱은 기존 1Hz 유지.
- [x] **E-3** 클램프 삭제 (완료, D-1만): `_render_clamp`·`_truncate_tail`·`_fit_spans`·
  `RIGHT_PADDING_PX` 삭제 + `_insert_lines` 직삽 + TestNoRenderTruncation.
  D-8 정적56은 미수행 (동적 `max(40,cols)` 와이드 펼침 유지 — 회귀 방지).
- [x] **E-4'** 존재원장 분리 (완료, U-4''): `_CardLedger` — refresh/finalize/remove 존재
  판정이 `_progress_lines`가 아니라 카드 원장을 본다 (악의 고리 절단).
  버퍼 본체 삭제는 폐기 — surgical 카드·picker primitives가 렌더 위치표로 의존.
  클릭 신선도 가드(`block.text()`)는 E-5b 결정대로 유지.
  로그 버퍼부 (`_buffer`·`_progress_lines`·reflow·collapse·tail 버퍼부)만 삭제.
  `replace/insert_after_component`는 picker 전용 primitives로 유지
  (live 호출: `overlay.py:35,39,43,649`·`main_window.py:4776`, W-9 43ms).
  근거: picker 표는 transient 오버레이지 로그 이중진실이 아님. 원안대로
  삭제 = W-9 원상복구 (14s nav 재발).
- [x] **E-5** 미러·버스 정리 (완료, 안전분): str 분기 삭제 + `format_target_url` 삭제.
  은퇴슬롯·close_slot은 잔재가 아니라 live (pot 복구·R3 좀비 방어) — 유지로 정정.
- [ ] **E-5b/5c** 클릭 가드·죽은 페이로드 (완료): 가드 유지 + 장제목 회귀 테스트,
  `line_text` 3곳 정리.
- [ ] **E-6** 문서 (수용, 시기만 X-6/R-M6와 통합).
- [ ] **§4 역독 가드레일** 원문 승격 (수용): `block.text()` 비교 금지, 잔존 3곳 명시.

## Phase U — TUI 표현통일 잔여 (handover 계승, 2026-10-13)

> 근거: `tasks/preview/expression_unification.html` (census 30: 제안14·요결정9·유지7) + 병렬세션 HANDOVER.
> 결정충돌 4건은 handover 승인으로 HTML keep 폐기: **B8** (STATUS 신설) ·
> **A6** (미니바) · **C6** (EXT 폴백) · **D8** (에러 flatten).
> D8 정의충돌 해소: HTML-D8 (화살표→ keep) 유지 유효 + handover-D8 (flatten) 신규 — 양립, 별개 작업.
> B2 확정: 코드 변경 없음 (본문 FAILED 통일, STATUS FAIL 유지).
> 환경注: test_analysis_queue 전체·test_pick_lifecycle Qt 4건 묶음 hang
> (단건 0.3s 통과, 부하 의심) — 한가할 때 재실행.

- [x] **U-0** handover 복원 (완료, `c6e5f54`): C1·D1·D2·D4·D5 + ruff --fix 17 + 124 green. C3는 keep 확정 (2칩 정확).
- [x] **U-1** C6 재구현 (완료): `site_detector.py:60,69` → `return "EXT"` + `test_fallback_ext`. M1이 generic으로 흡수.
- [x] **U-2** B7+B1+D8 한 패스 (완료): B7 소문화 / B1 done 통일 (카드→결론→DEPS 순, installed/updated 제외) / D8 flatten (`summary()` strip + `_failure_reason` 제거, `{상태}: {원인} ({액션})`).
- [x] **U-3** B8 PAUSED STATUS 신설 (완료): STATUSES + 최종 2점. F12 토큰 "PAUSE" 절단 고지.
- [x] **U-4** 카드 리디자인 v3 (완료): B모노바(헤드 진행시만)·S-4 파이프(»|R|/|L|C|O·E·S|X)·3줄카드(L3버튼·L2경고존·우측100)·F1 Path·범례. BAR_WIDTH 22 유지.
- [ ] **U-5** 문서: html 결정반영 + [19] changelog → DOCS에 통합.

## Phase Y — 렌더 가상화 (릴리스 전 rewrite, 2026-10-14 합의)

> 원칙: 릴리스 전 특권 — 기능·결함 없이 아키텍처 순수성만. QTextDocument가
> 저장소+뷰를 겸하는 원죄 제거 → Model/View 정석. 4096 링·userData 표식·
> tail 회계·reflow 전량 삭제가 목표 (중간 이중 운용 금지 — 4번에 일괄 절단).

- [ ] **Y-1** 행 모델 스키마: 버퍼 엔트리 dict → 불변 Row (segments·verbatim·row_ids·component, 발행 확정).
- [ ] **Y-2** QListView + delegate 외형 이식 (theme·폰트·3줄 카드·S-4 버튼열, ROW_H 고정).
  - 레이아웃 변경 (2026-10-14 합의): L4 버튼 + L3 msg 복귀 (4줄 카드).
  - 에러 원문 id 스트립 금지 — L3 `[id]`와 중복돼도 원문 보존 (2026-10-14 합의).
- [ ] **Y-3** 클릭 zone → 모델 role 이식 + grid 오버레이 viewport 페인트 유지.
- [ ] **Y-4** 틱 `dataChanged` 전환 + 旧 경로 절단 (reflow·strip·padding·userData·_matched 스캔 삭제).
- [ ] **Y-5** 모델 뒤 sqlite 페이징 + 4096 링 삭제 (무한 히스토리 + 유한 RAM).
- [ ] 실손실 1건 수용: 네이티브 드래그 복사 → "행 복사 / 전체 복사" 액션으로 대체 (F12 원문 유지).

## 통합 의존성 그래프 (X·R·T·U, 위상순 — 각 Phase内 그래프는 폐기)

```
M0 ✓ ─→ U-1 ─→ E-1 ─→ M1 ─→ M2a ✓ ─→ M3a ─→ M4 ─→ M3b ─→ M2b ─→ M5 ─→ M6 ─→ U-2 → U-3 → U-4 ─→ TUI ─→ X-1 ─→ X-2 ─→ DOCS
                                                        ├─→ X-4 ───────────→┤
                                                        └─→ X-5 ───────────→┘
                  │  TUI = E-2·E-3·E-5b·E-5c → E-4' → E-5 (X-4·X-5는 X-1/X-2와 병렬 가능,
                  │        도식은 단일스레드 실행 순서 — 어긋나도 무방)
                  │
                  └──────── X-3: M2b 착수 시 취소 (흡수) ───────────────┘
                         P-6 cap: 사용자 게이트 (X-5에서 분리, DOCS 전 결정)
                         DOCS = X-6 + T-E-6 + R 문서 + U-5 (1회 통합)
```

| 간선 | 이유 |
|---|---|
| M0 → U-1 | C6 2줄+테스트 (handover 유실분, M1이 generic으로 흡수 — 선행 고정) |
| U-1 → E-1 | 독립 파일 (`site_detector` vs `text_parser`) — handover 순서 존중 |
| E-1 → M1 | cap 헬퍼가 `foundation`에 먼저 있어야 M3/M4가 재사용 (호출부 1줄씩) |
| M6 → U-2 | B1·D8은 카드·finalizer 최종 기준 (M2/M4 후) |
| M1→M2a→M3a→M4→M3b→M2b→M5→M6 | 보고서 순서 + 분할 (검증가능분 선행, 증명 필요분 후행) |
| M4 → M3b | 렌더 확정 후 소비 이관·삭제 (selected_ids 포함) |
| M4 → M2b | 핸들러 최종형에서 흡수·삭제, 증명은 M5 E2E와 합동 |
| M4 → E-5b | 회귀 테스트는 신 렌더러 대상 (구 렌더 테스트는 M4에서 삭제됨) |
| E-4' → E-5 | 미러 정리(은퇴슬롯·close_slot)는 버퍼 삭제 후 잔재만 다룸 |
| E-5 → X-4 | ConsoleEntry·`format_log_line` 정리는 TUI 수술 후 최종 이름 기준 |
| M6 → TUI·X-1 | shim 삭제 후 최종 import 기준에서 작업 (재작업 방지) |
| M6 → X-5 | reap·verify는 provisioning·workers 최종 기준 (R-M2/M3 후) |
| U-4 → TUI | 바·STATUS 확정 후 미러 정리 (E-2 스팸상한·E-5가 최종형 기준) |
| X-1 → X-2 | 기존 전제 유지 (이벤트가 있어야 view가 얇아진다) |
| 전트랙 → DOCS | 문서 4종(X-6·E-6·R·U-5)은 1회 통합 마감 |
| R 全 → main_window 동결 | M0~M6 중 main_window 금지 (보고서 §3) — X-1 view 배선도 M6 이후 |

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

---

## Phase A — 오디오만 다운로드 풀스택 (2026-10-10 사용자 지정)

> 배경: `audio_only`+`container(mp3/m4a/webm)` 풀스택은 YouTube-VOD 전용으로만
> 배선돼 있음 (`options.py`+`client_opts.py:54-61`). YouTube-LIVE는 미배선,
> 치지직-LIVE는 `-vn`만 되고 컨테이너가 mp4로 강제됨, 라이브 썸네일 코드 없음
> (2026-10-10 전수 grep 실측). 원칙: 항목 착수 전 전수 grep → 수정 →
> `pytest` + `ruff` → 1 Task = 1 커밋.

- [x] **A-0 카드 문구·색 결정 (코드 손대기 전)**: 오디오만 모드 카드 2행은
  `▪ Audio only  KIND · ACODEC abr asr (aid)` — `Audio only` 전용 색상은
  **핑크 `#e8a7c3` 확정** (2026-10-10, ID 라벤더 이사 후 빈 자리 승계 —
  사용자 지정, `tasks/preview/palette.html` adopted 등록).
  **`▪` 리드도 함께 핑크** — KIND(VOD 파랑 등)는 기존 색 유지.
  KIND(VOD/LIVE/CLIP/SHORTS…)는 유지 — 미디어 종류 구분자라 생략 금지.
- [x] **A-1 분석 카드 오디오 전용행** (`core/media.py:413` `format_analysis_card_spans`):
  `audio_only`면 비디오 스펙(res·vcodec·vbr) 슬롯을 내리고 `Audio only KIND · …`
  행을 조판. `audio_only` 플래그 운반 경로(analyzer → main_window → card 호출부)
  착수 전 전수 grep. DoD: 카드 테스트 + 수동 분석 1건(오디오행目視).
- [x] **A-2 선택기 오디오 목록만** (YouTube-LIVE는 제외 — 레코더 구조상 불가):
  오디오만 모드에서 포맷 선택기는 AUDIO 열만 표시. VIDEO 열 제거 시
  `picker_audio_start`·클릭 매핑·`row_ids` 동반 수정 여부 grep. DoD: pick 테스트 전량.
- [x] **A-3 치지직 V+A 분리 목록** (비디오·클립·라이브): 현재 결합형(V+A 한 행)을
  v/a 분리 목록으로 만든다. 분석기(`analyze_chzzk_*`)가 무엇을 주는지 착수 전
  전수 grep — 분리 정보가 없으면 목록 생성 불가이므로 A-3가 전체 선행 조건.
  DoD: 분리 목록 단위 테스트 + 수동 pick 1건.
- [x] **A-4 치지직 라이브 오디오 컨테이너 추종** → **mp3 단일로 확정**
  (2026-10-10 사용자 결정: 치지직 오디오는 "mp3로만", 폴백 없음).
  VOD/클립/라이브 전부 다운로드 후 libmp3lame VBR(`-q:a 2`) 후처리.
  컨테이너 설정은 YouTube 경로 전용이다.
  순서대로 — ① `naming.py:53` `.mp4` 하드코딩 해제 ② `prepare_live_paths:145-147`·
  `_remux:170-172` mp4/mkv 게이트에 오디오 컨테이너 허용 ③ `-c copy` 대신
  컨테이너별 오디오 트랜스코딩. **코덱 삼체제 확정** (2026-10-10):
  `mp3 → MP3(libmp3lame)·.mp3` / `m4a·mp4a → AAC·.m4a` (둘 다 현행 유지,
  재인코딩이라 소스 불문) / `webm → OPUS·.webm` (opus 소스는 passthrough,
  아니면 libopus 트랜스코딩 — 현행 "변환 없음"이면 AAC 소스가 `.m4a`로 새는
  결함이 있어 폴백으로 바로잡는다) / **`mkv → 원본복사·.mkv` (2026-10-10 수정 —
  마트료시카는 AAC·OPUS·MP3를 다 담아 변환이 필요 없다. "Original audio"
  라벨과 일치. `AUDIO_CONTAINER_OPTIONS`에 mkv 추가 + 썸네일 PP는 mkv branch
  정식 지원)**.
  치지직 VOD
  (`chzzk.py:149-199`, 원본 직수신)도 범위 포함 여부 A-3 실측 후 결정.
  DoD: 컨테이너별 실파일 1건씩 + 코덱 프로브 확인.
- [x] **A-5 썸네일 합성 — VOD** (완료): `EmbedThumbnail`만 주입하고 `writethumbnail`
  미설정이라 PP가 "no thumbnails on disk" 무음 스킵이었다 (벤더 소스 실측).
  `writethumbnail=True` 병행으로 수리 (임베드 후 잔류 파일은 PP가 삭제).
  치지직 VOD는 `thumbnailImageUrl` 수신 + 수동 첨부 (mp3/mkv만).
- [x] **A-4b VOD/클립 오디오 추출 배선** (완료): `_download_chzzk`에 다운로드 후
  변환 단계 — mp3 파일 아니면 mp3-in-mkv 둘 중 하나 (m4a/webm 설정이어도
  mkv로). VOD mp3(`-q:a 2` VBR)와 같은 품질 정책. 실패 시 원본 유지.
- [ ] **A-5b 썸네일 합성 — 라이브/치지직** (후속): `thumb_url` 데드 파라미터에
  물을 썸네일 URL 원천이 없다 (치지직 API 무키, YT라이브 오디오 경로 제외).
  원천 확보(네트워크 실측) 후 수동 ffmpeg 첨부 설계. DoD: 산출물 내장 확인 1건.
- [ ] **비목표**: YouTube-LIVE 오디오만 (레코더가 `-c copy` TS 고정 — 별도 설계 필요),
  결합표(`yt-dlp -F` 순서) 열 변경.

---

## Phase T — TXT/배치 분석·live 정책 (2026-10-11 합의)

> 원칙: §10.6 (의도 추측 금지·진행 HUD 표시). 1 Task = 1 커밋, 실패 스폰 제거(`2f4a3c9`)·§10.6 기록(`2e52936`) 완료済.

- [x] **T-0 실패 스폰 제거**: `_on_analysis_timeout`·`on_analyze_error` 시드 예약 삭제.
  FAILED 전이 + bare 1줄만. 스폰은 성공 경로 전용. (`2f4a3c9`, 블라스트 232 passed)
- [x] **T-1 §10.6 기록**: `design_philosophy.md` §10.6 — 입력대로 실행·성능 조정만·진행 HUD 표시. (`2e52936`)
- [x] **T-2 진행중 live·도달 불가 처리** (완료 `3b870ce`·`65868c2`·`9358f08`):
  enrich probe 응답 `live_state` 기록 (S1, 추가 요청 없음) → ENTRY 고정-비활성
  (보여주되 체크 불가·dim 재사용) → 배치 기동 실행 제외 + `· live N 제외` 1줄 + F12.
  §10.6 예외 개정 포함. 범위 플리·페이지·TXT. DoD目視( streams 혼합·단독 live) 미실시.
- [x] **T-3 TXT enrich 드라이버** (완료 — B'안: 껍데기 즉시 + enrich 후 refresh):
  `_txt_pseudo_entries` (ie_key+kind, 제목 공란 유지로 tick_title 백필 보존) →
  공유 `_enrich_entries` 1회 (슬롯·동사 파라미터, 기본값 현행) → entries 교체 +
  refresh. TXT 틱 별도 슬롯 (`loading... · (n/m)`) + 활성 가드. 취소는 배치 [x]·
  창 닫기 (대기 없이 플래그만). `on_analyze_success` 경유 없음.
  DoD目視(TXT 혼합 실파일) 미실시.
- [x] **T-4 enrich LIVE 표기** (완료 `3b870ce` — 필드명 `live_state`, kind 아님):
  probe가 `is_live`를 보면 기록. ENTRY 표는 dim video행으로 표시.
  길이 미상.
- [x] **T-5 UPCOMING 표기** (완료): live와 동일 취급 — 고정-비활성 + 실행 제외.
  나중에 받으려면 재분석. `upcoming N excluded` 토큰.
- [결정] 스냅샷 고정 범위: 수명 내 재활성 금지 (재시도·ENTRY 재오픈·워커 재resolve).
  명시적 재분석만 새 스냅샷으로 교체. 사용자 확정 선택 뒤집힘 방지.
- [x] **T-6 releases류 전개 상한** (기각→현행 유지): 비용 선형(탭당 ~1초·병렬4) +
  깊이 1 구조 상한(중첩 재전개 없음). 개수 상한은 숨김에 준해서 안 둠.
- [x] **T-7 표시/라우팅 live 불일치** (완료): 종료 YT live 표시 STREAMED
  (틸 `#41A7B3`, VOD 폴백 없음). 라우팅은 기존대로 VOD. 목록 잔류 live행은
  틸 틴트 (`kind_streamed_dim` 자동 합성). 치지직 종료→VOD 전환은 실측 후 별건.
- [x] **T-8 ensure 메모이제이션** (완료): `_fetch_latest` 성공분 TTL 600초
  프로세스 메모. 실패 미캐시. 지역 판정·삭제 heal 그대로. 부팅時は 빈손.
- [x] **T-10 enrich 전행 분모** (완료 `6a670ca`): 길이 확정행 즉시 완료 틱.
  다중은 전행 n/m, 낱영상 영향 없음.
- [x] **T-11 틱 공존·실패 1패스** (완료 `82f4544`): `analyzing... · (n/m) · Ns`
  한 줄 공존 (구조 필드, 파싱 없음). 미해결만 분모 recount, 2회 실패분
  `unreachable` 표식 후 목록 잔류. terminal 분류 보류 (삼킴 2층).
- [x] **T-12 틱=해결수** (완료, `65868c2`에 합본): 미해결은 activity만·카운터
  미진행 + 패스 확정줄. 전개 []는 답(0곡)이라 틱.
- [x] **T-13 단독 카운트다운 정렬** (완료 `158c585`): 배치 없이 FAILED된
  재시도 가능분도 카운트다운 후 자동 재기동. 덤: 발화 데드(`> now` 명단) 수리.
- [x] **T-14 catch 분류** (완료 `51e296c`·`1a741ea`): PRIVATE_VIDEO 분리 +
  probe·API catch 기록 (치유 시 제거).
- [x] **T-15 `[PRIVATE]`/`[N/A]` 태그** (완료): 단말 텍스트 낱영상행 한정.
  플리행 용기 유지. 색 신설 없음 (subtle).
- [x] **T-16 죽은 행 제목 ID-only** (완료): YT 11자·chzzk 숫자 ID. live 해시는 URL 유지.
- [x] **T-17 배치 재enrich + `[R]` 재정의** (완료): `[R]` = stale행 enrich 후
  전체 재기동 연쇄 (`_restart_batch_download` + `_txt_after` 1회 콜백).
  stale 정의: 미검증·unreachable·미전개·live/upcoming/chzzk-live행.
  다운 중 [R] 잠금은 ff33b3e 済み.
- [x] **T-18 치지직 live행 API 라우팅** (완료): live-detail 1콜 → 제목+상태.
  OPEN→live 제외 기계, CLOSE→ended+unreachable+`[END]` 틸. VOD·클립행 껍데기 유지.
  실측済み (CLOSE+제목+재생불가).
- [x] **T-19 `[LIVE]` kind 텍스트** (완료): 진행중행 `[LIVE]` 민트. 종료 틸과 구분.
- [x] **T-20 `[video?]` 미검증 표기** (완료): active 미검증행 텍스트만 구분, 색 그대로.
- [x] **T-25 게이트 뱃지** (완료): probe가 `availability`·`age_limit` 기록 →
  ENTRY `[MEMBERSHIP]`·`[ADULT]` (활성 유지, 색 신설 없음).
- [x] **T-21 단일 FAIL bare줄 종류 표기** (종결: 미실시): 다운로드 실패는 L2에
  종류 이미 표시, 분석 실패는 알 수 있는 게 없어 생략이 정답.
- [ ] **info 재사용 단일 분석** (결정: 현행 2단계 유지): 다운로드時 재추출은
  신선도 보험 (URL 만료). handoff+폴백은 비용 대비 효용 미달로 park 유지.
- [ ] **A-5b-1 YT-LIVE 오디오 전용** (설계 기록, 미실시): 현행 `download_youtube_live`는
  V+A URL → ffmpeg `-c copy` TS 파이프 → Python 기록. 오디오안은 (1) 셀렉터 `ba/b`
  단일 오디오 URL, (2) AAC→m4a·OPUS→webm copy, 그외 mp3 후변환(A-4b 재사용),
  (3) pick·카드 게이트 해제 (A-2 역). live 오디오 rendition 실측이 선행 조건.
- [ ] **A-5b-2 결합표 컬럼 순서** (결정: 유지): `yt-dlp -F` 순서(ID EXT RES FPS TBR
  PROTO VCODEC ACODEC) 그대로. 외부 안정 계약 + 매핑층 부식 방지. 변경 요청 없음.
- [x] **T-22 포함관계 정규화** (완료): `is_live` 폴백 제거. `live_status` 없음 →
  무조건 unknown.
- [x] **T-23 정규화 중복 해소** (완료): 표시·힌트 3곳을 `resolve`+`was_ever_live`에
  위임. `upcoming` 패스스루. `was_live` 증거 비트 분리.
- [x] **T-24 용기 정규화** (완료): `normalize_container` 단일 출처
  (video|Playlist|clip, shorts는 탭 오버레이 유지). ENTRY 표시 이행済み.
  폴더·개수는 후속.

### 결정 로그 (2026-10-11 세션 — 원칙 충돌 시 이 목록이 최신 진실)

> 완료=구현済, 대기=합의済 미구현, 기각=안 함으로 잠금, 대체=새 결정으로 교체됨.

- [완료] 스폰 조건: 데이터 없이 카드 없음. 성공 경로만 스폰.
- [완료] `on_analyze_success`는 단일 진실 아님 (스폰 3계열). 진짜 머신은
  TaskManager 전이 + seed 함수. 운전사는 머신 직접 호출, 핸들러 우회.
- [완료] 카드 상태 = `task.state` (단독 1:1·배치 파생). 앱 모르는 독립 상태 기각.
  §10.5에 잠금.
- [완료] TUI 적재는 3층 직렬 (버스FIFO→GUI슬롯→이벤트루프). 새치기만 singleShot으로 회피.
- [완료] AppState 1개 + 플래그 벡터. IDLE≠무상태 (재시도 자동발화 원인).
- [완료] 동시 5 (`1dd6030`). fragment 4 유지 + F3 노브 유지. 총연결 5×4=20이 상한 근거.
  올리려면 실측 후. JD 기본 3·aria2 기본 5·YTDLnis fragment 1 조사済み.
- [완료] 403은 단정 불가 → 빨강 즉시 금지. 배치는 카운트다운済み. 단독도 동일 정렬済み.
- [완료] 발화 데드 수정 — `> now` 명단이 만료분을 빼서 발화 분기가 영원히 안 탐.
  `> 0`(미소비) 명단으로 batch·단독 동시 수리.
- [대기] 단독 카드도 카운트다운 정렬 (합의済, 미구현).
- [완료] 재시도 2층: 조각 10(yt-dlp 내부·불가시) + 작업 3(우리가 보여줌). 상한 곱이 아니라 폴백층.
- [완료] F12 원인 규명: gate ensure 중복(T-8 대기), 1회차 폐기(T-9 완료),
  체인 무손상, PO 상시 기각(200MB 실측)→분석時 예열, 쿠키는 있으나 web-leg 연령통과 아님.
- [완료] 워치독 wall→침묵 (`5e71a85`). 45초 침묵 + 900초 절대.
- [완료] live 정책: 실행 제외 + 목록 고정-비활성 + 분모 포함 + n/m 먼저 +
  URL별 계수 + 실패 1패스 + unreachable 잔류. 숨기기·자동분할·미루기/당기기 기각.
  단독 live는 낱입력으로 (코드 0줄).
  - YT 단일: 진행중 LIVE / 종료+불가 무카드(bare) / 종료+가능 STREAMED.
  - YT 배치행: 진행중 live 고정 / 종료+가능 STREAMED(probe 경유) / 불가 현행 표기.
  - 치지직 단일 종료: 무카드 (BROADCAST_ENDED, 현행).
  - TXT 치지직행: 진행중 live 고정 / 종료 현행 표기.
  - 치지직 종료→VOD 전환案 폐기 (종료 URL≠VOD URL, 기존 테스트·주석 유지).
- [완료] ENTRY 3종 공존(video/shorts/Playlist) + 치지직 video행 + 종료 live 표시결함 별건(T-7).
  upcoming 표기는 T-5 대기. releases 상한 T-6 대기.
- [완료] TXT 폴더 의미: txt-stem 1단·플리행 2단·동명 재사용 무접미 (기존 코드).
  T-3 조건: entries에 `kind` 필드.
- [대기] 단일-분석 info 재사용案 (가능 확인, 미결 — 정확성 우선 현행 유지 중).
- [기각] TXT enrich 행-순차 (공유 풀이 상한 4라 불필요). 1회 enrich 공용으로 대체.
- [기각] TXT 상시 스폰·상시 PO·적응형 fragment·terminal 분류 (사유 각 항목 참조).
  - [정정 2026-10-11] terminal 분류는 catch 기록 10줄로 가능 (T-14). 삼킴 구조
    뜯기 불필요. probe 실패율·치지직 뭉뚱그림 해소용으로 부활 제안.
- [확정] 스냅샷 주도 실행 — 재검증 N연타 대신 캐시 + 실패時 신선 resolve.
  probe 실패 분류: 네트워크 일시·단말 영구·봇연쇄·chz 체계실패·쓰레기·경계race.
- [확정] 삭제만 영구. 비공개·종료처리중·멤버십·지역·연령은 조건부 부활.
  `unreachable`="2회 실패"이지 영구가 아님. 재분석 경로 필수 (T-17 근거).
- [확정] 미검증행 `[video]` 유지 근거: 용기는 아는 사실. 무죄추정 + 아카이빙 목적.
  (T-20 `[video?]` 텍스트案은 별도 제안.)
- [실측] yt-dlp 원문 Private/unavailable 분리 + `isPrivate` 불리언 존재.
  우리 코덱은 UNAVAILABLE 뭉뚱 (쓸 곳 생기면 분리).
- [실측] chzzk live-detail: CLOSE+제목+재생불가 (URL 실측済み).
  종료 URL≠VOD URL (다시보기는 신규 URL).
- [x] **T-9 분석時 POT 예열** (완료 `15d36c2`, 프로덕션 검증):
  run_analysis에서 YT URL이면 추출과 병렬로 `ensure_ready("gate")` 1회.
  ready/busy면 스킵, 실패는 봇체크→게이트 폴백이 받음. 체인 무손상, 치지직 제외.
  PO 서버 상시(200MB 상주) 대신 선택.

## 부록: 사고 사례 → 가드레일 (Phase S–W 실측)

> 한 줄 요약: 삭제·이동 전 실측, 비교는 worktree/`git show`, edit 후 import 확인.

1. ** чужой stash pop 충돌** (`log_history.py`): bare `pop`이 타 세션 스태시를 끌어옴.
   → `pop` 전 `stash list` 확인. baseline 비교는 `git show HEAD:path` → /tmp + ruff/pytest, stash 사용 금지.
2. **G-2 `win` 바인딩 버그**: 이관 메서드가 `win`을 첫 인자로 → 인스턴스가 바인딩돼 {} 반환.
   → house 패턴 (`def m(self,...)` + `win = self.win`) 고정. 덕타입 직접호출로 먼저 검증 후 스위트.
3. **G-2 중복이관** (paste≠cut, 600줄): diff stat 비대칭 (+724/-117)으로 발각.
   → 이동 후 `git diff --stat` 대칭 확인 (+N≈-N+위임) 필수. 경계 첫/끝줄 출력 검증.
4. **edit def줄 삼킴** (`youtube_playlist_id`, docstring 조기종결): oldString 경계 실수 2건.
   → edit마다 `import` + 스모크 assert. 동일 파일 연속 edit 시 중간 확인.
5. **surgical re-mark 파손** (True/False 교대, 오버레이 표 상실): reflow 0회만 보고 통과 착각.
   → userData 변이 공유헬퍼는 텍스트+표식 둘 다 단언 (marks intact + 내용 일치).
6. **과잉 단언** (L1 trailing-space): 기존 drift를 신규모양으로 오인.
   → 구경로 vs 신경로 출력 동일 비교로 한정. 기존 drift는 범위 밖.
7. **삭제 범위 오판** 4건 (`binary.py` live, PotState·파사드 사용 중, R-14 호출 10+곳, P-3 비동기):
   → 삭제 전 `grep 호출부 (prod+tests)` 실측. 스코핑 에이전트 주장도 예외 없음.
8. **W-2 테스트 잔재** (`_FakeMain`, pause fake): 폴백 제거 시 테스트 더블이 깨짐 8건.
   → 방어코드 제거 후 테스트 더블 grep (`SimpleNamespace`, `Fake*`) + 해당 스위트 즉시 실행.
9. **감사 오탐 기각 2건**: C-2 alias 덮어쓰기 (중복집계 방지 설계), tick O(V²) 불발 (200멤버 0.5ms).
   → 지적은 설계주석과 먼저 대조, 재현 측정 후 기각/수리. 기각 사유 기록.
10. **간헐·환경 불량 목록** (pick_anchor 1건, chzzk offline, ErrorCard 2건, overlay 8건):
    → worktree(HEAD detach)로 baseline 대조. 목록 유지, 재발 시 추가.

## 부록: 범위밖 스킵台帳 (결함 판정 포함)

> 판정 기준: 재현 측정 → 결함이면 언젠가 처리, 아니면 영구 제외. 미판정은 없음.

| # | 항목 | 판정 | 근거·상태 |
|---|---|---|---|
| 1 | P-1 tick O(V²) | 아님 (불발) | 200멤버 0.5ms/tick 실측. 제외 |
| 2 | QImage paint 할당 | 아님 | resize 전용 실측. 제외 |
| 3 | `evaluate_cookie_policy`·`_needs_pot_promotion` | 아님 (중복 아님) | 반환·목적 상이. 제외 |
| 4 | C-2 dispatch 덮어쓰기 | 아님 (의도 설계) | 중복집계 방지. 제외 |
| 5 | `binary.py` 삭제안 | 전제 오판 | runner live 경로. 기각 (W-5) |
| 6 | PotState·파사드 삭제안 | 전제 오판 | prod 사용 중. 기각 (W-2) |
| 7 | R-14 인자 제거 | 비용>이득 | 호출 10+곳, `spec=` 실사용. 기각 (W-7) |
| 8 | M5 ConsoleEntry | 효과 PARTIAL | 시그니처 잔류. 유보 (W-7) |
| 9 | R-7 hoist | 미관만 | 450줄 순수이동, 점수 −3. 유보 (W-7) |
| 10 | P-3 전면 비동기화 | 리스크>이득 | 유령방지+sham결합. 기각, 핑캐시만 (W-10) |
| 11 | P-6/P-7 | 90과 무관 | headroom. 제외 |
| 12 | tick 경로 전이 | 아님 (판정 견고) | 가드·순서·독립성 확인. 위치만 W-14로 이월 |
| 13 | `_cells` | live | media_tables 내부 3곳. 유지 |
| 14 | S-3 bgutil 예외 | 설계 | 무해시 구조. 유지 |
| 15 | main_window 잔여 분할 | 범위밖 | 5024줄 잔류. W-14 이후 Phase G |
| 16 | R-13 잔여 7속성 | PARTIAL 유지 | 효과 −1. 유보 |
| 17 | S-2b capture 쓰기 | 잔류 (게이트内) | env=1에서만 도달. 기록만 |
| 18 | M2 고아위젯 | W-17 이월 | 테스트 4파일 연계. 대기 |
| 19 | C-10·414·문서 | W-17/W-18 | 대기 |
| 20 | A-5 문서지름길 | W-16 결정 | 86 cap vs 93. 대기 |

11. **정규식 일괄 변환 함정** (sub_self keep-set 누락): 도입한 `self._coord`를
    후속 패턴이 재변환해 `self._coord._coord` 20건. 변환 후 `self\._` 잔류 grep 필수.
| 21 | cookies.py core→infra 잔류 | 유보 (유일 잔존) | 체인: pipeline→chzzk_client.analyze_*→_headers→get_browser_cookies→importlib(infra). 주입 시 3계층 API 변경 6+곳 vs lazy 1줄 무해 동작. ui/foundation 이관 모두 방향 악화·위반 이동. 후속 요구: chzzk 인증 다음 수술 시 provider 주입 (analyze_*→_headers→cookies). S-4와 무관 별도 경로. |

22. **C-10 triage 분기점**: 행위 전환이 답이 아닌 경우 — import-ban·spec·배치·paint·배선은
    정적 게이트로 유지 (실행 단언 불가·불필요). 무음 pass 54건은 teardown 정석으로 유지.
    sham = 행위 대체가능한데 텍스트 단언한 것만.
23. **공유 main reset 증발 2회** (16:24·17:06, Phase R 등록 소실 → 재등록):
    병렬 세션 `reset --hard`가 미커밋 todo를 쓸어감. untracked(M0 파일)는 생존.
    → 작업 전 `git log` HEAD 확인 + 편집 후 즉시 커밋. 공유 브랜치 reset 금지.
24. **stash todo 오염** (stash@{0}에 미커밋 todo 7줄混入):
    → 복원 시 파일별 checkout, todo는 제외 (현재 todo가 상위호환인지 diff 확인).
25. **M1 패치점 회귀漏れ** (cancel 4건 AttributeError):
    라우팅 이동 후 `_DISPATCH_TABLE`만 보고 `disp._download_vod` 패치를 놓침.
    → 이동 시 `patch(`/`monkeypatch`/`setattr` + 심볼 전수 grep. 테이블·함수·패치 3종.
26. **edit 경계 실수 재발** (def줄 합침, 즉시 diff로 복원):
    → #4 동형. edit 후 `git diff --stat` 즉시 확인은 생략 불가.
27. **`ruff --fix` 전 baseline 대조**: stdin 방식(`git show HEAD:f | ruff --stdin-filename`)으로
    신규/기존 분리. 기존 위반은 손대지 않음 (동봉 금지는 아니나 의도적일 때만).
28. **live_recorder 중복 오판 기각**: TUI 슬롯줄(`is_progress`)은 dispatcher가
    파일에서 제외 (`to_f12 = not is_progress`) — 별도 F12건이 유일 기록이라 정당.
    → #9 동형. 지적 전 버스·생명주기 규칙과 먼저 대조.
29. **보고서 문언 편차 선언** (Checkpoint `CHZ 0건` vs 표시 약칭 잔류):
    문언-설계 충돌 시 intent(라우팅 심볼 0건) 기록·편차 선언 후 진행. 문자 그대로 강행 금지.
30. **M0 계약 개정 2회** (download 서명·classify stub):
    → 계약 개정 시 테스트·문서 동반 개정 + 커밋 메시지에 명시. stub는 흡수 마일스톤 기재.
31. **발행점 가공 채널 오염** (E-1 캡이 F12까지 절단):
    → 단일 msg 채널 가공은 TUI/F12/file 전 영향. 분리 필요시 이중 필드 (`tui_msg` 선례).
32. **Qt+bus 테스트 flush 규칙**: publish 비동기라 `flush()+processEvents()` 후 단언.
    없으면 StopIteration·텍스트 미반영 혼선 (Flaky 오인 금지).
33. **ctor 시그니처 변경 파손** (EntryPickerController super().__init__ 위치인자):
    테스트 18건 연쇄 실패. → 변경 시 `super().__init__` + 서브클래스 + 테스트 생성부 전수 grep.
34. **스크립트 import docstring 함정** (3파일 NameError): docstring 안(0번줄 뒤)에
    꽂힘. → 삽입 후 AST 파싱 검증 필수.
35. **read 표시 들여쓰기 오독** (8 vs 실제 4): edit 연속 실패.
    → `awk RLENGTH`/od 실측 후 수정.
36. **부하 hang 오진 단축** (pick_lifecycle 전수): 단건 통과·전체 hang을
    코드 회귀로 단정하고 추적 소모. 통제실험(worktree HEAD 동일 hang)으로
    환경(메모리 고갈·스레드 경합) 확정. HANDOVER 경고를 믿을 것.
    → 의심 시 worktree 대조 먼저, 코드는 그 다음.
37. **모듈 이전 순환 import** (td↔sites): sites-first 진입 시 td:57 부분초기화
    붕괴. → 패키지 `__init__` PEP 562 lazy (어느 진입 순서도 성립).
    patch 문자열·서브모듈 import·직접 import 3종 전부 검증.
