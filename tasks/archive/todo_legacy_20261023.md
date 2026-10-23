# [ARCHIVE] todo_legacy_20261023 — 동결 스냅샷

> **보관 사유**: `tasks/todo.md`가 439줄로 비대해져 살아 있는 항목과 닫힌 이력이
> 뒤섞였다(2026-10-23 정리). 아래는 **동결 스냅샷**이며 내용은 편집하지 않는다.
> 진행 중 항목은 `tasks/todo.md`(정본)에만 둔다.
>
> **포함**: Phase G·I·Y·T·U·P·A·SEC·S의 닫힌 이력, 결정 로그, 통합 의존성 그래프,
> 사고 사례 → 가드레일 부록, 범위밖 스킵台帳.
> **제외**: 살아 있는 백로그(신 todo.md로 이관), 5축 100 플랜(별도 문서).
>
> **주의**: 이 파일의 수치·경로는 2026-10-23 시점 기준이며 이후 갱신되지 않는다.
> 감사·채점의 정본은 아래가 아니라 `tasks/reports/`의 최신 리포트다.

---

# 동결 원문 — tasks/todo.md (2026-10-23)

> 전신: `tasks/archive/[v4.0.0]todo_overengineering_20261008.md` (Phase 0~4 전부 닫힘, 1471 passed).
> 가드레일 후보 G1–G13은 전신 부록에 — 승격 시 `docs/guides/DEVELOPMENT_GUARDRAILS.md`로.
> 원칙: 전신과 동일 (항목 착수 전 전수 grep → 수정 → `pytest` + `ruff` → 1 Task = 1 커밋, 코드·문서 동시).
> 분할 추가 원칙: **이동만, 로직 변경 금지** — 동작 보존이 깨지면(테스트 실패) 중단하고 실측한다.
>
> ## 리스크 수용도 (릴리스 전제): 원자적 실행이면 중 리스크까지 감수한다
>
> - 수용: 항목당 1커밋 + 전량 pytest + ruff. 깨지면 해당 커밋만 revert.
> - 불수용: 무음 데이터 손실형, 양 OS 미검증 플랫폼 분기, 사용자 가시 회귀 중 복구 불가형.
> - 베이스라인: 2408 passed, 23 skipped, ruff 0 (2026-10-23).

---

## 0. God-object 실측 (2026-10-23 갱신 — code = 빈줄·`#`·docstring 제외)

| 파일 | total | code | 판정 |
| --- | --- | --- | --- |
| `minint/ui/main_window.py` | 2442 | 1662 | **분할 대상** — G-PICK 이관 완료, 잔여 seam |
| `minint/ui/pick_controller.py` | 1729 | 1399 | **분할 대상** — G-PICK-FMT 이관 결과물 |
| `minint/core/media_tables.py` | 1283 | 796 | 제외 (바 하회 — I-1' 완료) |
| `minint/control/analyze_coordinator.py` | 1213 | 848 | 제외 (바 하회) |
| `minint/workers/analyzer.py` | 1026 | 666 | 제외 (바 하회) |
| `minint/ui/task_card_text.py` | 901 | 604 | 해제 (I-2' 완료) |
| `minint/sites/youtube_vod.py` | 901 | — | 제외 (바 하회; 구 `pipeline/target_downloader/`) |
| `minint/ui/components/format_picker_overlay.py` | 892 | 591 | 제외 (바 하회) |
| `minint/control/pot_coordinator.py` | 692 | 486 | 제외 (바 하회 — H-1 유지 판정) |
| `minint/control/download_coordinator.py` | 641 | 522 | 해제 (1210→641) |
| `minint/ui/log_console.py` | 579 | 476 | 해제 (1607→579) |
| `minint/core/media.py` | 351 | 251 | 해제 (1627→351, 표 조판 이관) |
| `minint/foundation/diagnostics/log_emitter_service.py` | 710 | — | 제외 (바 하회; 구 `core/diagnostics/`) |

> 2026-10-11 → 10-23: main_window 5289 → **2442** (code 3934 → 1662), download_coordinator
> 1210 → 641, media 1627 → 351, log_console 1607 → 579. 새 바 초과는 `pick_controller`
> (G-PICK-FMT 이관처) 1개 — 이동만 하고 분할은 미착수.
> code 1000줄 초과는 main_window·pick_controller 2개.

### MainWindow seams (메서드 기준 실측, code 줄)

| Seam | 메서드군 | code |
| --- | --- | --- |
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

## Phase G — MainWindow 분할 (순서: 의존 적은 것부터, 2026-10-11 재편)

- [x] **G-2 G-ANALYZE** (잔량: `_retry_deps`→G-4, `_platform_of_url` 공유헬퍼): 분석 흐름.
  DoD: `test_analysis_timeout` 전량 + 실네트워크 분석 1건 (ANAL OK 카드).
  - [step 1 완료]: `AnalyzeCoordinator` 골격 + arm/disarm/clear 3종 이전 (위임 껍데기, 호출부 무손상).
  - [step 2 완료]: poll + timeout 이전. 다형성(win 경유 호출) 유지 — 대역 오버라이드 착신 보장.
  - [step 3 완료]: retry·pending·seed 이전. 위임 껍데기, 호출부 무손상.
  - [step 4 완료]: preflight·pot게이트·run 본체·predicate 4종·stop_anim 이전 + G-2a adopt (`f4dfe9f8`, `analysis_adopted` 구독).
  - [G-3F 완료]: spec 소유 5종 + stream 교체 + batch entry 3종 → `PickController` (`975f8264`, `622bc8c3`, `f2574b82`). win 40종 전수 delegate 실측.
  - [G-3E 완료]: G-3F에 포함 (ENTRY 본체는 X-2a 이전済, 잔량 batch 3종 동행).
- [x] **G-CARD** (잔량: 클릭/호버 3종 → Y-3/Y-4에서 대체·삭제, 이동 없음): 카드 액션·enqueue·txt/배치 타깃.
  - [완료]: enqueue (`c654d2e7`) · txt 적재 (`395a3c35`). action/batch 위임済.
- [x] **G-4 G-STARTUP** (`b08c960e`): 잔량 `_retry_deps` 이관 완료.
  win 잔류는 위임 껍데기 + Qt 소유권(스레드 수명·pot 프로세스·update worker 생성) — D-GOD-SEAM 정당.
- [x] **GATE-SPAWN 정문 단일화** (`627f1cf5`): 게이트를 `spawn_analyzer`로
  내림 — 3경로 전부 상속, 거부 시 워커 없이 INVALID_URL 버스. `txt_enrich`
  직접 생성 1건은 예외로 남음.
- [x] **HUD-HEAL dep-heal 팝업 공사** (2026-10-16): worker heal 신호 →
  bus → coordinator 시드·제거. 브랜드 헤더 아래 문서 블록, 종료 시 소멸.
  바는 정적형 (수급 pct 원천 없음 — 편차 기록).
  `controller.spawn_analyzer`로 수렴, `txt_enrich` 직접 생성 1건만 예외.
  입력 게이트를 `run_analysis`가 아니라 `spawn_analyzer`로 내려야
  파편화가 해소된다 (현 `_analyzable`은 1경로만 커버 — 땜질 상태).
  DoD: 기동 테스트 전량 + 앱 재기동 수동 확인 (READY·F12).
  - [진행]: starter 3종 (`42ab3ef9`) · check 핸들러 3종 (`812a6275`) · verify+deps (`d2147e08`) · pot_finished (`6985a212`). 잔량: `_retry_deps`·view수명 5종(잔류 확정).
- [x] **G-RENDER** (닫힘 2026-10-15): 로직은 `ConciseRenderService`+`log_mirror`+컨트롤러에, win은 위임 껍데기·Qt수명(verbose)·계약점(separator)만 잔류 — G-5 잔류 명단과 일치, 이전할 것 없음.
  - [진행]: 분석카드 재렌더 → PickController (`b550ac2f`). mirror/append/toggle/separator 잔류 확정. ~~잔량: `_render_concise` 234줄~~ — 실측상 서비스에 이미 있음, win은 3줄 껍데기.
- [x] **G-5 G-SHELL 확정** (승인 2026-10-14): **SHELL — G-6 없음.**
  - [판정 2026-10-14]: **SHELL — 완료 선언, G-6 없음.** 5289→2470줄, code ≈1613, def 156 중 79가 위임 껍데기(≤3줄).
  - 잔류 명단: Qt 수명(init/setup/closeEvent/keys/retire/terminate/verbose) · 구독점(`_on_bus_*` 2종) · view-mouth (`append_concise_log`) · 계약점 (separator) · 호환심 (`_ensure_gate_state`) · 공유헬퍼 (`_platform_of_url`) · 교차글루 (`_restart_batch_download` — enrich+download 중재, 이전 시 control→ui 역참조 발생이라 잔류) · Y-bound (클릭/호버 3종).

---

## Phase I — 1000줄 초과 분할 (2026-10-11 재편)

- [x] **I-1'** (완료 `71b06095`): 표 조판 15종 → `core/media_tables.py`, `media.py` 735→351줄. re-export 유지.
- [x] **I-2'** (완료 `1dc91c3f`): 목록 헬퍼 5종 → `task_card_batch.py`, text 1021→890줄. 상수 유실·대량삭제 사고 2건 수습.
  DoD: task_card_* 테스트 전량.
- [ ] 제외 — `scripts/heal_matrix.py` (1671): 단일 목적 E2E 드라이버, 정책 범위 `minint/` 한정.

---

## Phase Y — 렌더 가상화 (릴리스 전 rewrite, 2026-10-14 합의)

> 원칙: 릴리스 전 특권 — 기능·결함 없이 아키텍처 순수성만. QTextDocument가
> 저장소+뷰를 겸하는 원죄 제거 → Model/View 정석. 4096 링·userData 표식·
> tail 회계·reflow 전량 삭제가 목표 (중간 이중 운용 금지 — 4번에 일괄 절단).

- [x] **Y-1** (완료): 행 모델 스키마 + `entry_to_rows` (`log_rows.py`, Qt-free 8건). wrap은 빌드 확정 (고정폭) — Row 플래그 없음.
- [x] **Y-2** QListView + delegate 외형 이식 (하위 전부 완료 — Y-2a~Y-5+L4).
  - [Y-2a 완료 `157d8e99`]: `LogRowModel` + `RowDelegate` (미배선, 5건).
  - [Y-2b 완료]: 4줄 카드 Row (`card_rows.py`, 5건) — L1/L2 재사용, L3 id-first 재배열, L4 `>` + zone.
  - [Y-2c1 완료]: `LogStore` (ingest·덮어쓰기·수술·링, 4건).
  - [Y-2c2 완료]: `batch_to_rows` + `batch_actions` 추출 (6건).
  - [Y-2c3a 완료]: Row zones 탑재 + hit/호버 헬퍼 (5건).
  - [Y-2c3b 완료]: grid 기하·스티키·복사 (5건).
  - [Y-2c4 완료 `92472429`+후속]: QListView 배선 + 스왑 테스트 수리 (319 passed, 가드레일 91).
  - [L4 컷오버 완료 `0b77e5c1`]: 4줄 카드 (L3 바·pct·상태어·[id] + L4 `>` 선두 버튼, 423 passed). `render_batch_buttons` 삭제 (호출자 0).
  - 레이아웃 변경 (2026-10-14 합의): L4 버튼 + L3 msg 복귀 (4줄 카드).
  - L3 순서: 바 · pct · 상태어 · [id] (2026-10-15 확정, id-first 합의 대체).
  - L4 버튼안 (2026-10-14 확정): `> | R | / | L | C | O | X` — primary 글리프만 `»`→`>` 교체, 슬롯 유지. path 프롬프트 `>`와 색 분리로 구분 (중복 우려 기각).
  - 헤더 범례행 삭제済 (`b2eb2878`) — L4 glyph 단독, 별도 사전 없음.
  - HUD 팝업 섹션 (2026-10-14 합의): 위젯 추가 없음, 문서 내 블록.
    헤더 2행(`Minint v4.0.0` + `env ready` 동적 진단) + 아래 bar 스택,
    카드 섹션과 항상 1줄 분리. heal 종료 시 소멸 (2행으로 복귀).
  - 히트박스: 하이라이팅(전경色)은 그대로, 클릭 zone만 폰트박스 단위로 확대 (2026-10-14 합의).
  - 에러 원문 id 스트립 금지 — L3 `[id]`와 중복돼도 원문 보존 (2026-10-14 합의).
- [x] **Y-3** 클릭 zone → 모델 role 이식 + grid 오버레이 viewport 페인트 유지 (`19780fbf`+`68f7b1fe`).
  - `pick_hover_pointer` → `row_interact` · 구 `GridTextEdit` 위젯 삭제 (209줄, 모델 클릭 E2E로 전환).
  - G-CARD 잔량 해소: win 클릭/호버 3종은 모델 zone 경로로 대체 완료 (이동 없음).
- [x] **Y-4** 틱 `dataChanged` 전환 + 旧 경로 절단 (154 passed).
  - 틱은 이미 `update_row`→`dataChanged` (Y-2c4에서 달성, 전환 작업 없음).
  - 절단: `log_buffer.py` 삭제 (307줄, 참조 0) · `finalize_concise_progress` 삭제 (상시 False).
  - 유지(편차): `reflow()`/`on_resize()` noop — 계약 테스트가 모델-신선도 불변식으로 고정 중, 삭제 시 6건 churn이라 존치.
- [x] **Y-5** 모델 뒤 sqlite 페이징 + 4096 링 삭제 (`591f2be4`, 10건).
  - `log_journal.py` (LogJournal: append/count/read_recent/text_lines, 실패 침묵).
  - `LogStore(cap, journal)` — 트림 시 저널 보관 후 윈도우 제거 (무손실 링). prod 배선 (MainWindow), 테스트 격리 (기본 None).
  - 편차: 자동 fetchMore 스크롤백은 YAGNI (명시 읽기 API만). 콘솔 `_buffer` 엔트리 링은 live 수술용으로 유지 — 행 히스토리는 저널이 보장.
- [ ] 실손실 1건 수용: 네이티브 드래그 복사 → "행 복사 / 전체 복사" 액션으로 대체 (F12 원문 유지).

## Phase T — TUI append-only ([20] 개정, 원안 일부 기각·조건부)

> 원안: `tasks/[v4.0.0][20]tui_append_only_plan.md`. 실측 대조 결과 D-2 원안·
> D-6/D-8 무조건 수용을 기각, 아래 개정으로만 진행.
> 순서: 아래 **통합 그래프** (구 "E-1 → R-M1..M4 → E-2..E-6" 폐기).
> 전제: 전량 `pytest` 서브셋 (전체 스위트는 OOM) + `ruff` + 800px·와이드 스모크.

- [x] **E-6** 문서 (수용, 시기만 DOCS와 통합) — `docs/architecture/ui_and_signal_map.md` §1.1-a(3폭)·§2.1(모델/뷰 append-only) 반영.
- [x] **§4 역독 가드레일** 원문 승격 (수용): `block.text()` 비교 금지 — 가드레일 106. 잔존 `.text()`는 빈줄·표시 전달뿐(구 신선도 가드 3곳은 Y-3에서 소멸).

## Phase U — TUI 표현통일 잔여 (handover 계승, 2026-10-13)

> 근거: `tasks/preview/expression_unification.html` (census 30: 제안14·요결정9·유지7) + 병렬세션 HANDOVER.
> 결정충돌 4건은 handover 승인으로 HTML keep 폐기: **B8** (STATUS 신설) ·
> **A6** (미니바) · **C6** (EXT 폴백) · **D8** (에러 flatten).
> D8 정의충돌 해소: HTML-D8 (화살표→ keep) 유지 유효 + handover-D8 (flatten) 신규 — 양립, 별개 작업.
> B2 확정: 코드 변경 없음 (본문 FAILED 통일, STATUS FAIL 유지).
> 환경注: test_analysis_queue 전체·test_pick_lifecycle Qt 4건 묶음 hang
> (단건 0.3s 통과, 부하 의심) — 한가할 때 재실행.

- [x] **U-5** 문서: html 결정반영 + [19] changelog → DOCS에 통합 — `docs/architecture/ui_and_signal_map.md` §2.5 (B8/A6/C6/D8·[19] Tokyo Night 유지).

## Phase P — 핵심 기능 플랜 연계 (v4.0.0)

- [ ] **Plan [18] TUI History Explorer & SQLite Archive**:
  - `HistoryStore` 무의존성 고속 SQLite 스토리지 (`minint/core/history_store.py`)
  - `HistoryLayoutEngine` 3-패널 모노스페이스 텍스트 조판 (아스키 `│` 배제, 공백 분할)
  - `TuiGridOverlay` QPainter 정수 픽셀 세로선 연동
  - 단일 뷰포트 `ViewMode` 전환 (`STREAM` ↔ `EXPLORER`, `F5`) 및 키보드/마우스 히트테스트 원터치 액션 (`Enter`/`O`/`R`/`Del`)

## Phase A — 오디오만 다운로드 풀스택 (2026-10-10 사용자 지정)

> 배경: `audio_only`+`container(mp3/m4a/webm)` 풀스택은 YouTube-VOD 전용으로만
> 배선돼 있음 (`options.py`+`client_opts.py:54-61`). YouTube-LIVE는 미배선,
> 치지직-LIVE는 `-vn`만 되고 컨테이너가 mp4로 강제됨, 라이브 썸네일 코드 없음
> (2026-10-10 전수 grep 실측). 원칙: 항목 착수 전 전수 grep → 수정 →
> `pytest` + `ruff` → 1 Task = 1 커밋.

- [ ] **A-5b 썸네일 합성 — 라이브/치지직** (후속): `thumb_url` 데드 파라미터에
  물을 썸네일 URL 원천이 없다 (치지직 API 무키, YT라이브 오디오 경로 제외).
  원천 확보(네트워크 실측) 후 수동 ffmpeg 첨부 설계. DoD: 산출물 내장 확인 1건.
- [x] **비목표**: YouTube-LIVE 오디오만 (레코더가 `-c copy` TS 고정 — 별도 설계 필요),
  결합표(`yt-dlp -F` 순서) 열 변경.

---

## Phase T — TXT/배치 분석·live 정책 (2026-10-11 합의)

> 원칙: §10.6 (의도 추측 금지·진행 HUD 표시). 1 Task = 1 커밋, 실패 스폰 제거(`2f4a3c9`)·§10.6 기록(`2e52936`) 완료済.

- [결정] 스냅샷 고정 범위: 수명 내 재활성 금지 (재시도·ENTRY 재오픈·워커 재resolve).
  명시적 재분석만 새 스냅샷으로 교체. 사용자 확정 선택 뒤집힘 방지.
- [x] **info 재사용 단일 분석** (결정: 현행 2단계 유지): 다운로드時 재추출은
  신선도 보험 (URL 만료). handoff+폴백은 비용 대비 효용 미달로 park 유지.
- [ ] **A-5b-1 YT-LIVE 오디오 전용** (설계 기록, 미실시): 현행 `download_youtube_live`는
  V+A URL → ffmpeg `-c copy` TS 파이프 → Python 기록. 오디오안은 (1) 셀렉터 `ba/b`
  단일 오디오 URL, (2) AAC→m4a·OPUS→webm copy, 그외 mp3 후변환(A-4b 재사용),
  (3) pick·카드 게이트 해제 (A-2 역). live 오디오 rendition 실측이 선행 조건.
- [x] **A-5b-2 결합표 컬럼 순서** (결정: 유지): `yt-dlp -F` 순서(ID EXT RES FPS TBR
  PROTO VCODEC ACODEC) 그대로. 외부 안정 계약 + 매핑층 부식 방지. 변경 요청 없음.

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
- [park] 단일-분석 info 재사용案 (결정: 현행 2단계 유지 — 위 결정과 동일).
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

## Phase V — 2차 감사·재평가 (5축 라운드 2)

> 전제: 수용항목(Phase S) 전량 완수 후. 같은 루브릭으로 review + 새 baseline 측정.

- [x] **레이어 재작업**: control→ui 역참조 해소 (`8bb75a85` — view 주입점 `_refresh_task_card`/`_show_info_message`/`_all_targets_have_cards`). core→infra 역참조 해소 (`9fc33b55` — `cookies.py`→`infra/ytdlp/cookies.py`). `test_layering`이 control→ui 및 core→{infra,control,pipeline,ui,workers} 역참조 0을 강제 (정적 + 런타임 importlib 우회).
- [x] **죽은 코드 정리**: `TuiTextDocumentLayout` 삭제 (`703765c5`, Y-2c4 이관 후 참조 0). `minint.core.config`→`foundation.config` 경로 정정 (`bdb3e907` — spec/매니페스트 발행 복구).
- [ ] **문서 정비** (코드 안정 후): 100+건 재작성, SSOT 링크화, 기준선 수치 갱신.
- [ ] **거짓·인형극 테스트 전수조사**: 계약-설계 판별 후 거짓만 전환 (건별).
      - [x] 2026-10-17 1차 6건 — 계약이 낡은 케이스(코드 정본 유지, 테스트만 현행화):
        `test_member_tick_promotes_and_refreshes_batch`(배치 L3는 집계 pct·speed, `8d3e5859`),
        `test_batch_bars_render_once_each_in_document`(은퇴 세대 틱 부활금지, `528c5900`),
        `test_mirror_event_full_*` 2건(서브라인은 하드코딩 34자가 아니라 1행 본문 열 정렬, `24cfaebf`),
        `test_verify_failure_emits_once_with_detail`(S-3 fail-closed 이후 더미 해시 필요, `1ba6fd6d`),
        `test_schedule_sets_wait`(U-4 empty 트랙도 `━` — 글리프 아닌 role/pulse 계약, `f9df1a11`),
        `test_repair_logs_begin_and_retry`(대역을 정식 생성자로 — shiboken 신호 초기화, `89336565`).
- [ ] **414건 블랭킷 재검토**: 접촉 시 수정 원칙 유지 + 현황台帳.
- [x] **P-1b 피커 surgical** (후속): `replace_component(..., row_ids=...)` — 행 수 변동 시 클릭 매핑 신선도. `tests/test_multiblock_replace.py`.

## Phase SEC — 보안 잔류 해소 (2026-10-16, 출처 `tasks/archive/20261016_SECURITY_REAUDIT_REPORT.md` — 종결됨)

> 순서: 1줄 수정부터. 각 항목 완료 시 `[x]` + 커밋 해시 기록.

- [x] **G-1 스킴 게이트** — `core/url_normalizer.py` normalize 단일 초크 (`e10dbb38`).
- [x] **G-5 frozen env 무시** — `foundation/config.py` 2곳 (`e10dbb38`).
- [x] **G-7 `--proxy` 마스킹** — `infra/ytdlp/runner_service.py` (`e10dbb38`).
- [x] **S-7 `ps` timeout** — `infra/pot_server_service.py:347-349`에 `timeout=5`. 수락: `check_output` 무타임아웃 0건.
- [x] **URL userinfo 마스킹** — `runner_service.py` `_run` 로깅에 `://user:pass@` 스크럽. 수락: F12에 자격증명 0건.
- [x] **normalize 사설호스트 차단** — `core/url_normalizer.py`에 IP/localhost 거부 (stdlib `ipaddress`, DNS 없음). 수락: `127.0.0.1`·`169.254.169.254`·`localhost` → ValueError.
- [x] **S-1 최종방벽** — `live_recorder_handler.py:126-129`·`chzzk_downloader.py:325-328`에 `resolve().is_relative_to()` 가드. 수락: 탈출 시 다운로드 dir 내 폴백.
- [x] **G-2 manifest 권한** — `manifest.py` save 시 0600 (다음 저장에 기존 파일도 교정). 수락: 타사용자 읽기 불가.
- [x] **S-3 bgutil TOFU 핀** — 최초 수급 sha를 manifest에 기록, 이후 불일치 시 재수급+경고. 수락: 무통보 교체 불가.
- [x] **G-3 리스너 신원 확인** — POT 사용 전 점유 PID가 자사 프로세스인지 대조. 수락: 타 프로세스 점유 시 사용 거부.
- [x] **G-4 자식 env 살균** — ffmpeg/node/yt-dlp 스폰 env에서 `LD_PRELOAD`·`DYLD_*`·`PYTHON*` 제거 (`os_platform` 단일 초크). 수락: 위험 env 상속 0건.
- [x] **G-8 디스크 프리플라이트** — 다운로드 전 여유공간 확인 + 아카이브 해제 상한. 수락: 가득 DoS 차단.
- [x] **G-6 종결** — BtbN manifest 핀+S-3 TOFU로 대체, 수리 불가 사유 기록. 수락: 보고서에 명시.

## Phase S — 5축 감사 반영 (2026-10-12, 팩트체크済み)

> 출처: `tasks/archive/reports/20261012_5AXIS_FULL_SCAN_REPORT.md`(코드 34.6) +
> `20261012_DOC_5AXIS_AUDIT_REPORT.md`(문서 27.2). 표본 P0·P1 전건 실측 일치
> 확인 (줄번호만 드리프트). 방향: 작은 근본 수정 먼저, 문서 재작성·대규모
> 역전은 보류, 성능은 계측 후.

- [ ] **보류**: 문서 100+건 재작성 (코드 안정 후) · A-2 이벤트버스 역전 (D-GOD-SEAM 충돌로 기각) ·
  414건 블랭킷 정리 (접촉 시) · sham 테스트 전량 전환 (건별).

## 이월 백로그 (전신에서 — 순서 무관)

- [x] **B-FONT-JB** JetBrains Mono 마이그레이션 (완료: theme.py TUI_FONT_FAMILIES + addApplicationFont, assets 번들) (후보: Regular 400, `theme_shots_compare.html`):
  1) 번들 확정 — `assets/JetBrainsMono-2.304/fonts/ttf/` 존재 (OFL). `QFontDatabase.addApplicationFont` 기동 등록.
  2) `TUI_FONT_FAMILIES` 선두 교체 (Cascadia→폴백 유지) + CJK·이모지 체인 유지.
  3) 컬럼 메트릭 회귀 (zone·폭 테스트 전수) + 와이드·800px 스모크 육안 승인.
- [ ] **B-THEME-ROLES** (신규 2026-10-14): 테마 교체 없음 (Tokyo Night 유지).
  신 요소 역할 배정만 — `>` primary (accent blue 계열, path `>`와 분리), HUD 팝업 bar (기존 DEPS 게이지), `blocked` (error 적색 유지). Y-2b/c 구현 시 반영.
- [ ] **B-THEME-SWAP** (후속·유보 2026-10-14): 테마 전체 교체는 Y-2 행 이식 완료 후. `theme_shots_compare.html` 10종+alpha에서 선정.

- [ ] **B-STDLIB** (F-STDLIB 유보): os.path 20파일 → pathlib, 파일 단위. 조건: Windows 실기 검증.
- [ ] **B-WIN** (G-8): Windows 플랫폼 분기 검증 — 실기 확인 전까지 유보.
- [ ] **B-G5-TEST**: 쿠키 게이트 단언 테스트 (G5 후보 상태 — 현재 없음).
- [x] **B-GUARD-PROMOTE**: G1·G13 (기존 93·94) + G2~G8·G11·G12 (97~105) 승격 완료. G9·G10은 부록/감시 목록으로 유지.
- [x] **B-DEAD-COLOR**: `LOG_COLOR_QUEUE` (#707070) 미사용 상수 제거 (코드 0건, 완료) — 전수 grep 무참조 확인됨(2026-10-09). theme 정의 + 문서 언급 정리.

---

## 통합 의존성 그래프 (G·I·Y·T·U, 위상순 — 2026-10-14 재작성)

```
G-2 ┬→ G-3F ✓ ┐
    └→ G-3E ✓ ┴→ G-CARD → G-4 → G-RENDER ─→ Y-1 → Y-2 → Y-3 → Y-4 → Y-5 ─→ DOCS
I-1'·I-2' ━┛(G/I 연계)                                        ↑           ↑
T(E-6·§4) ──────────────────────────────────────────────────┘           │
U-5 ────────────────────────────────────────────────────────────────────┘

P · A · T2 ═ 병렬 트랙 (순서 무관) / V · S ═ 코드 안정 후 / B ═ 이월 (순서 무관)
DOCS = E-6 + U-5 (1회 통합)
```

| 간선 | 이유 |
| --- | --- |
| G-3F/E → G-CARD | PICK 진입점 위임 안정 (G-CARD 주의) |
| G-* → G-RENDER | consumers가 다 굳은 뒤 마지막 (이중 손댐 방지) |
| G → G-5 | shell 판정은 분할 완료 후 |
| G/I 연계 | I-1'·I-2'는 G 분할과 연동 (V 레이어 재작업 전제) |
| G-RENDER → Y-4 | 旧 경로 절단은 렌더 추출 후 (중간 이중 운용 금지) |
| Y-1→Y-2→Y-3→Y-4→Y-5 | Phase Y 순서 고정 |
| Y-4 → §4 재확인 | 역독 잔존 3곳이 삭제 대상과 겹침 — moot 가능 |
| T·U → DOCS | E-6 + U-5 1회 통합 마감 |
| V after 안정 | 코드 안정 후 (S 보류 해제 조건) |

## 검증 명령어

```bash
uv run pytest tests/ -q
uv run ruff check minint/ scripts/ tests/
```

---

## 부록: 사고 사례 → 가드레일 (Phase S–W 실측)

> 한 줄 요약: 삭제·이동 전 실측, 비교는 worktree/`git show`, edit 후 import 확인.

1. **чужой stash pop 충돌** (`log_history.py`): bare `pop`이 타 세션 스태시를 끌어옴.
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
| --- | --- | --- | --- |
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

 1. **정규식 일괄 변환 함정** (sub_self keep-set 누락): 도입한 `self._coord`를
    후속 패턴이 재변환해 `self._coord._coord` 20건. 변환 후 `self\._` 잔류 grep 필수.
| 21 | cookies.py core→infra 잔류 | 해소 (2026-10-17) | `minint/infra/ytdlp/cookies.py`로 이관 — 실행 계층(L2)이 소유. 유보 시 안(주입 시 3계층 6+곳 / ui·foundation 이관)보다 작은 diff로 위반 소거. 재발 차단: `tests/test_layering.py::test_core_is_pure`. |

 2. **C-10 triage 분기점**: 행위 전환이 답이 아닌 경우 — import-ban·spec·배치·paint·배선은
    정적 게이트로 유지 (실행 단언 불가·불필요). 무음 pass 54건은 teardown 정석으로 유지.
    sham = 행위 대체가능한데 텍스트 단언한 것만.
 3. **공유 main reset 증발 2회** (16:24·17:06, Phase R 등록 소실 → 재등록):
    병렬 세션 `reset --hard`가 미커밋 todo를 쓸어감. untracked(M0 파일)는 생존.
    → 작업 전 `git log` HEAD 확인 + 편집 후 즉시 커밋. 공유 브랜치 reset 금지.
 4. **stash todo 오염** (stash@{0}에 미커밋 todo 7줄混入):
    → 복원 시 파일별 checkout, todo는 제외 (현재 todo가 상위호환인지 diff 확인).
 5. **M1 패치점 회귀漏れ** (cancel 4건 AttributeError):
    라우팅 이동 후 `_DISPATCH_TABLE`만 보고 `disp._download_vod` 패치를 놓침.
    → 이동 시 `patch(`/`monkeypatch`/`setattr` + 심볼 전수 grep. 테이블·함수·패치 3종.
 6. **edit 경계 실수 재발** (def줄 합침, 즉시 diff로 복원):
    → #4 동형. edit 후 `git diff --stat` 즉시 확인은 생략 불가.
 7. **`ruff --fix` 전 baseline 대조**: stdin 방식(`git show HEAD:f | ruff --stdin-filename`)으로
    신규/기존 분리. 기존 위반은 손대지 않음 (동봉 금지는 아니나 의도적일 때만).
 8. **live_recorder 중복 오판 기각**: TUI 슬롯줄(`is_progress`)은 dispatcher가
    파일에서 제외 (`to_f12 = not is_progress`) — 별도 F12건이 유일 기록이라 정당.
    → #9 동형. 지적 전 버스·생명주기 규칙과 먼저 대조.
 9. **보고서 문언 편차 선언** (Checkpoint `CHZ 0건` vs 표시 약칭 잔류):
    문언-설계 충돌 시 intent(라우팅 심볼 0건) 기록·편차 선언 후 진행. 문자 그대로 강행 금지.
10. **M0 계약 개정 2회** (download 서명·classify stub):
    → 계약 개정 시 테스트·문서 동반 개정 + 커밋 메시지에 명시. stub는 흡수 마일스톤 기재.
11. **발행점 가공 채널 오염** (E-1 캡이 F12까지 절단):
    → 단일 msg 채널 가공은 TUI/F12/file 전 영향. 분리 필요시 이중 필드 (`tui_msg` 선례).
12. **Qt+bus 테스트 flush 규칙**: publish 비동기라 `flush()+processEvents()` 후 단언.
    없으면 StopIteration·텍스트 미반영 혼선 (Flaky 오인 금지).
13. **ctor 시그니처 변경 파손** (EntryPickerController super().**init** 위치인자):
    테스트 18건 연쇄 실패. → 변경 시 `super().__init__` + 서브클래스 + 테스트 생성부 전수 grep.
14. **스크립트 import docstring 함정** (3파일 NameError): docstring 안(0번줄 뒤)에
    꽂힘. → 삽입 후 AST 파싱 검증 필수.
15. **read 표시 들여쓰기 오독** (8 vs 실제 4): edit 연속 실패.
    → `awk RLENGTH`/od 실측 후 수정.
16. **부하 hang 오진 단축** (pick_lifecycle 전수): 단건 통과·전체 hang을
    코드 회귀로 단정하고 추적 소모. 통제실험(worktree HEAD 동일 hang)으로
    환경(메모리 고갈·스레드 경합) 확정. HANDOVER 경고를 믿을 것.
    → 의심 시 worktree 대조 먼저, 코드는 그 다음.
17. **모듈 이전 순환 import** (td↔sites): sites-first 진입 시 td:57 부분초기화
    붕괴. → 패키지 `__init__` PEP 562 lazy (어느 진입 순서도 성립).
    patch 문자열·서브모듈 import·직접 import 3종 전부 검증.
