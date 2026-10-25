# ui_and_signal_map.md — UI 컴포넌트, TUI 표준 및 시그널 계약 맵

> **상위 인덱스**: [HANDOVER.md](../HANDOVER.md)  
> **관련 문서**: [core_pipeline_architecture.md](core_pipeline_architecture.md) │ [LOGGING_POLICY.md](../guides/LOGGING_POLICY.md) │ [DEVELOPMENT_GUARDRAILS.md](../guides/DEVELOPMENT_GUARDRAILS.md)

---

## 1. UI 레이아웃 및 TUI 표준

Minint는 OS 순정 GUI 위젯의 장식적 요소를 배제하고, `fzf`·`lazygit` 감성의 모노스페이스 Flat TUI 레이아웃을 제공합니다.

### 1.1 폰트 엔진 보정 및 DPI 최적화 (SPEC-2026-UI-002)

- `QApplication.setHighDpiScaleFactorRoundingPolicy(PassThrough)`: 125%/150% DPI 배율 반올림 왜곡 방지.
- `Cascadia Mono 10px Medium`:
  - 윈도우 그리드 스냅 힌팅 끄기(`PreferNoHinting`)
  - ClearType 서브픽셀 끄기 및 순수 그레이스케일 안티앨리어싱 강제(`NoSubpixelAntialias | PreferAntialias`)
  - 1px 글리프 틈새 방지 자간 압축(`AbsoluteSpacing 0.0`)
- **렌더링 번짐 및 리사이즈 안정화**: `QTextEdit` 덮어쓰기 시 글자 뭉개짐을 유발하는 `WA_OpaquePaintEvent` 플래그를 완전 제거하고, 창 크기 조절 시 연속 `clear()`로 인한 텍스트 증발을 방지하는 60ms 디바운스 리플로우 적용.

### 1.1-a TUI 3폭(3-width) 계약 (D-4, 2026-10-13 실측)

- **폭 계약**: Cascadia Mono 10px 실측 기준 반각 7px · CJK 10px · 이모지 15px. 이 세 값을 폭 계산의 단일 기준으로 둔다.
- **폴백 순서**: Cascadia Mono → CJK Gothic → Noto Color Emoji(말미 고정). 이모지만 SMP라 앞순위 Gothic이 CJK를 선점하지 않도록 말미에 둔다.
- **폴백 차단 없음**: 미설치 폰트는 tofu(□)로라도 표시한다. 임의 대체로 폭 계약을 깨는 것보다 낫다.
- **계산기는 보수적**: `display_width()`(순수) 기준. CJK는 실측 대비 −42px/표본으로 일찍 자르고(안전), 이모지는 +1px/개 오차가 있으나 cols 예산 절단은 안전 측으로 성립한다.

### 1.2 모노라인 프로그레스 바 (U-4, 22칸 고정폭)

- **글리프 규격** (형태 1종·색 2종):
  - Filled Track: `━` (U+2501, `#E5E5E5`)
  - Indicator Head: `╸` (U+2578, `#00D8B4`) — 진행 중(DOWNLOADING)에만
  - Empty Track: `━` (U+2501, `#383838`, 동형·색 구분)
- 일시중지·실패·대기는 헤드 없이 filled 색만 교체 (warn/빨강/딤).

### 1.3 Flat TUI 3-Layer 구조 (모던 프레임리스)

1. **Configuration Bar (상단)**:
   - 저장 경로와 단축키 배지 (`F1 Path · F2 Open · F3 Settings · F12 Log`).
   - 그 아래 버튼 범례 1줄 (`»:Go P:Pause R:Retry /:Folder L:Log C:Copy O:Format E:Pick S:Save X:Remove`).
   - 대괄호와 파이프를 제거하고 미들 닷(`·`) 분할. 단축키 버튼은 파스텔 톤(`#ce9178`, hover `#ffffff`).
2. **Input & Action Bar (중간)**:
   - 프롬프트(`>`) 기반 URL 입력창. `F4 Load .txt · ESC Clear · ↵ Start`.
   - 수급 중(State 1): 인풋 잠금 및 `> Initializing portable runtime environment... (ESC Cancel)`, 공포감을 유발하는 `FAIL` 태그 노출 금지(`FETCH`/`QUEUE` 4행 고정).
   - 다운로드 중(State 3): `ESC Abort` 전환.
3. **Live Console Monitor (하단, `stretch=1`)**:
   - 일반 실행 시 10줄 헬스체크를 단 한 줄의 성공 뱃지(`✔ Environment ready (...)`)로 압축 치환.
   - 하단 콘솔 캔버스를 깨끗하게 비워두며, 세부 파일 경로는 `F12` 상세 로그로 격리.

### 1.4 상태 태그 및 텍스트 컬러 팔레트

- **일반 컬럼 로그**: 시간, 구조 구분선 `│`, `OK`/`RUN`/`READY`/`DONE` 등 상태 태그, 본문 메시지 일체는 순수 화이트(`#ffffff`) 조판 원칙.
- **오류 및 경고**: 심각한 오류(`FAIL`/`ERR`)는 소프트 레드(`#FF5555`), 경고(`WARN`)는 옐로(`#E5C07B`), 환경 준비 뱃지는 민트(`✔` `#00D8B4`).
- **작업 큐 경계 개행 (`add_concise_task_separator`)**: **분석이 실제로 도는 지점(`run_analysis`)에서만** `insertBlock()` 1회 = **개행 한 줄**을 삽입한다 (BUG-25). 판정 없이 호출하며, 실패는 그 작업의 일부이므로 개행을 넣지 않고 다음 분석 기동 신호가 삽입함.

---

## 2. 주요 UI 컴포넌트

### 2.1 `ui/log_console.py` (`ConciseLogConsole`)

- **책임**: TUI 규격에 맞춘 메인 콘솔. **렌더 가상화(Y-2c4/Y-5)** 이후 `ConciseLogConsole`은 발행 → `LogStore` ingest 어댑터이고, 실제 행 렌더는 `QListView` + `LogRowModel` + `RowDelegate`가 담당한다.
- **모델/뷰**: `LogStore`(행 저장소) → `LogRowModel` → `RowDelegate`. **진실은 행 하나뿐이다(D-2, 2026-10-25)** — 엔트리는 발행 시점의 빌드 레시피로만 쓰이고 저장되지 않는다. 같은 엔트리의 행은 `Row.group`이 같고 연속이므로 컴포넌트 제자리 치환은 그룹 경계(`group_bounds`)에서 수행한다. 행 히스토리는 `LogJournal`(sqlite 페이징·무손실 링)이 보장한다.
- **append-only + 제자리 갱신 (E-4/D-2)**: 전면 reflow·버퍼 재조판을 폐기했다. `reflow()`/`on_resize()`는 noop(계약 테스트가 모델-신선도 불변식으로 고정), 진행 틱은 `update_row` → `dataChanged` 1행. 20Hz(50ms) 페인팅 쓰로틀링으로 GUI 프레임 드랍 차단.
- **발행점 캡 (E-1/E-3)**: 초과분은 발행점 cols 캡이 `…`로 자른다. 렌더 클램프(`_render_clamp`·`_truncate_tail`·`_fit_spans`)는 E-3에서 삭제 — 나머지는 위젯 끝에서 클립된다.
  - **카드 우측 고정**: 버튼열 75~100컬럼, L3행 폭 100 (800px 최소 예산). 존재 진실은 `_CardLedger` (E-4'').
  - **[v4.0.0][13]** 타임스탬프는 TUI에서 제거되었다(`TUI_TIMESTAMP_CHARS = 0`). TUI는 지금 이 순간을 보여주는 화면이고, 시각은 F12/로그 파일이 담당한다.

### 2.1-a `ui/components/format_picker_overlay.py` (`FormatPickerController`)

- **현재 책임**: 콘솔 버퍼에 포맷 선택 표를 순수 문자열 블록(`component_id="format-picker-table"`)으로 렌더링하고, 키보드/마우스 선택 상태(`video_index`, `audio_index`, `focus_column`)를 관리하며 `format_confirmed(str, str)` / `format_cancelled()` 시그널 계약을 제공한다.
- **현재 표시 방식**: 위젯(`QListWidget`, `QLabel`, `QFrame`, `QVBoxLayout`, `QHBoxLayout`)과 픽셀 렌더링(`paintEvent`, `setGeometry`, `raise_`, `show`)을 완전히 제거. `minint.core.media.format_picker_lines()`가 모노스페이스 고정폭 문자열 표를 생성하고, `ConciseLogConsole.replace_component()`로 제자리 치환한다. 선택 lifecycle 로그(F12 전용)는 `raw_log.raw()`로 발행하며 TUI에는 분석 두 줄만 남긴다.
- **구현 완료**: [`[v4.0.0][12] 픽셀 렌더링 포맷 선택기 플랜`](../../tasks/active/[v4.0.0][12]pixel_rendered_format_picker_plan.md)에 따라 Qt layout/list item 조판을 제거하고 앱 소유 문자열 조판(`format_picker_lines()`) + 콘솔 버퍼 생명주기로 전환. 기존 분석 카드의 4컬럼 포매터(`format_analysis_card()`)는 변경하지 않는다.
- **P-1b (2026-10-17)**: `replace_component(..., row_ids=...)` — 표가 미니 진행바로 행 수 변동을 겪을 때 클릭 매핑(`row_ids`)을 함께 갱신한다. 구 행 매핑이 stale해지면 클릭이 엉뚱한 행을 가리킨다.

### 2.2 `ui/dialogs/` (패키지)

- **책임**: 앱 내에서 발생하는 모든 독립된 팝업 대화상자(Dialog) 컬렉션 — 단일 파일이 아닌 패키지(`__init__.py`, `cookie.py`, `countdown.py`, `custom_combo.py`, `deps_provisioning.py`, `notice.py`, `settings.py`, `verbose_log.py`).
- 7개 모달 창의 `setFixedSize` 철폐 후 `setMinimumSize()` 기반 반응형 스케일링 허용.
- `SettingsDialog`(`settings.py`)는 5대 기능 영역 모듈 빌더로 분할하여 단일 함수 비대화 방지.
- **SSOT 규격**: 안내창은 `TuiNoticeDialog`(`notice.py`) 규격 준수.

### 2.3 `ui/components/`

- **ActionBar**: URL 입력창, 실시간 정규식 사전 검증(Soft Warning), 디바운스, 다운로드/분석 액션 트리거 담당.
  (`HeaderBar`는 C-DEAD-UI에서 삭제 — main_window가 헤더를 인라인 구축.)

### 2.4 컨트롤러 분리 (X-2a/b) + 4줄 카드 (L4)

- **`ui/pick_controller.py` (`PickController`)**: ENTRY/포맷 선택기 로직 네임스페이스. 상태는 win 소유, `MainWindow` 동명 메서드는 얇은 delegate (`download_coord` 선례와 동일).
- **`ui/enrich_controller.py` (`EnrichController`)**: TXT enrich 워커 수명주기. 동일 패턴.
- **4줄 카드 (L4 컷오버, 2026-10-15)**: L1 제목 · L2 스펙(+실패/재시도 경고존) · L3 바·pct·상태어·`[id]` · L4 `>` 선두 버튼 (`> | R | / | L | C | O | X`). 클릭 zone도 75~100 고정. (구 3줄 카드안은 대체됨.)
- **존재 원장**: `_CardLedger` (`ui/task_card_console.py`) — refresh/finalize/remove 판정이 콘솔 렌더 인덱스가 아니라 원장을 본다.

### 2.5 TUI 표현 통일 결정 (U-5, 2026-10-13)

`tasks/preview/expression_unification.html` census(30: 제안14·요결정9·유지7) 중 결정충돌 4건은 handover 승인으로 **HTML keep을 폐기**하고 아래로 확정했다.

- **B8 (STATUS 신설) 기각**: 상태 열을 새로 만들지 않는다. 본문 `FAILED` 통일, `STATUS FAIL` 유지.
- **A6 (미니바) 확정**: **entry picker** 미니바 10폭 bar-only 열 (`format_picker_overlay.py` / `media_tables.py` `_MINI_W=10`). absorb + 틱(5% 버킷) 구동. 배치 카드 L3과 무관 — L3는 pct·speed를 출력한다.
- **C6 (EXT 폴백) 확정**: 확장자 폴백 규칙 유지.
- **D8 (에러 flatten)**: HTML-D8(화살표 keep)과 handover-D8(flatten)은 별개 작업으로 양립. flatten은 신규 항목.
- **B2**: 코드 변경 없음 (본문 FAILED 통일, STATUS FAIL 유지).
- **[19] 팔레트/폰트**: Tokyo Night 유지 — 역할 이관(B-THEME-ROLES)은 보류, 테마 교체 없음.

---

## 3. 기동 시퀀스 및 상태 머신 흐름

```text
[기동 시퀀스 — DEPS → (수리) → prewarm → READY]
MainWindow._start_update_check (Coordinator update_check_due 신호 수신)
 └─ UpdateWorker(upgrade=False) 기동 ─→ check_done ──→ Main._on_update_check_done
      ├─ DEPS 결론 1줄 raw("deps", emit_component) + Coord.report_deps(ok, ..., summary=env_summary)
      ├─ deps 손상 시: DependencyOrchestrator.begin_repair() → 수리 프로비저닝
      │    → UpdateWorker(upgrade).upgrade_done → Main._on_upgrade_done
      │       → DependencyOrchestrator.complete_repair(ok) + Coord.report_upgrade(ok, summary, kind)
      │       (EventBus UpgradeDone → Coordinator.on_bus_upgrade_done 병행 구독)
      └─ deps 정상 시: POTCoordinator.ensure_ready("prewarm") 조건부 즉시 기동
           (수리 경로에서는 upgrade 완료 후 _on_upgrade_done에서 순차 기동)
      ※ stale_found → Main._on_stale_found가 백그라운드 갱신 워커 별도 기동(PyPI 조회 분리)

[DependencyOrchestrator 실 API — evaluate() 없음]
run(startup_state, repair) / begin_repair(startup_state) /
handle_runtime_fault(fault, repair) / complete_repair(success)
(infra/provisioning/orchestrator.py:33,55,86,100 — EVALUATING→PROVISIONING/REPAIRING→HEALTHY→READY/FAILED_LOCK)

[POT 서버 수명주기 — POTCoordinator 단일 진실 (_POTWorker 유일 스폰)]
POTCoordinator.ensure_ready(mode="gate")    # 기본값 "gate"; _POTWorker(mode="prewarm") 기본값 "prewarm"
 ├─ "prewarm" (deps 정상 직후 조건부, main_window :1326 / 수리 완료 후 :1424): 빌드 스테이징만 — Popen 없음
 │    └─ ok → _mode="staged" → pot_finished(True, "staged", env_summary) ─→ report_pot → pot_ready=True
 │         (staged도 ready 승격 — HANDOVER §9.4, startup_coordinator.py:295)
 ├─ "gate" (다운로드 게이트, main_window :991/:1570/:2052): 연령제한·프라이빗만 서버 기동
 │    ├─ prewarm 실행 중 요청 → _pending_gate=True → 완료 후 QTimer.singleShot(0, _start_pending_gate) 자동 재기동
 │    ├─ 기존 서버 응답 시: server_ping()==True → use_existing() → 스폰 없이 즉시 ready 승격
 │    │    (probe 원형: po_client.probe_server(host, port, timeout) → (state, detail) 튜플,
 │    │     state ∈ {"ok","conflict","down"} — 문자열 동등 비교 아님)
 │    └─ 실패 → _mode="failed" → pot_finished(False, "failed")
 └─ gate 성공 시 _mode="ready" (prewarm의 "staged"와 구분 — 토큰 정합)

[READY 게이트 — StartupState 멱등 1회]
can_emit_ready() = deps_ok ∧ pot_ready ∧ upgrade_done ∧ ¬ready_emitted ∧ ¬deps_error_msg
(startup_state.py:49 — [v4.0.0 Strict Serial Gateway 2026-10-24] upgrade_done = "수급 종료".
 v3.12.7의 "업그레이드는 게이트와 무관"은 폐기: 갱신 대상이 있는 기동에서 READY가
 수급 진행 바보다 먼저 나갔다(F-01). deps 정합 + 최신 대조 + 수급 종료가 모두 참일 때만 ready.
 갱신 대상 없음 / check_done(stale=[]) / offline(대조 불가) → report_upgrade(True,"")가 즉시 세운다.
 수급 실패는 deps_error_msg로 계속 막는다 — FAIL 잔류, 폴백 없음.)
  ├─ 충족 시: raw("startup", READY, to_tui=True) 1건 + ui_unlocked() → 입력 잠금 해제
  └─ 폴백 없음 [v3.8.1]: 15초 강제 언락 회로(Main._force_unlock_input/force_unlock/report_ready 강제 경로)
      완전 제거 — main_window.py:283-286 타이머 예약 코드 주석 처리. deps 수급 실패 시
      영구 잠금 유지, 사용자 재시도(ENTER) 대기. is_ready()는 ready_emitted 조회 전용(:64).
      [T-C13] 그 ENTER는 **수급 재기동**이다: `repair_attempted`·`runtime_repair_attempted`를
      리셋한 뒤 같은 워커 경로(`start_repair_provisioning`)를 다시 돈다. 예산은 **자동**
      시도 상한이며 수동 재시도를 잠그지 않는다 — 실패 문구도 "press ENTER to retry"다.
      진행 중(PROVISIONING/REPAIRING)에는 재시도가 **아무 일도 하지 않는다**: 예산 리셋도
      begin_repair도 하지 않는다 — 두 배치가 겹치면 이전 워커가 _retire_qthread로 살아남아
      같은 의존성을 두 번 받는다. 결론은 돌고 있는 배치가 낸다.

[ENTER 라우팅 — 한 키, 세 역할 (keyPressEvent, 위에서부터 첫 일치)]
 1. PICKING  → `_format_picker_controller.on_enter()` (표 확정, 다운로드 아님)
 2. deps_error_msg 있음 → `retry_deps()` (기동·런타임 동일, 수급 재기동)
 3. `_startup_completed` ∧ url_input 포커스 → `toggle_download()`
 4. 그 외 → super() (무동작 — 다른 조작 중 오타 방지)
 잠금 표면(ActionBarWidget.update_state): STARTUP이면 url_input·btn_enter 비활성.
 실패 중에는 btn_enter만 살린다 — 라벨 "Enter Retry"(11자, "Enter Start"와 같은 폭,
 모노스페이스라 바가 흔들리지 않는다), 클릭·returnPressed는 `_on_download_requested`
 단일 라우터를 거쳐 같은 판정(실패면 retry_deps, 아니면 toggle_download)을 쓴다.
  └─ [T-C14] offline(UNKNOWN)은 재확인 자격이 있다: 다음 `preflight_deps_check`가
      `start_update_check`를 1회 띄우고("update check unavailable — rechecking in background")
      판정을 되찾는다. 세션당 1회·UNKNOWN 한정. 다운로드 중이어도 미루지 않는다
      (수급은 in-flight 다운로드를 깨지 않는다). ready_emitted는 그대로라 재발산 없음.

[다운로드 게이트 — PO 필요 영상 (연령제한·프라이빗)]
toggle_download: needs_pot = _needs_pot(info) (age_limit>0 ∨ availability∈{needs_auth,premium_only,...})
 ├─ POTCoordinator.is_busy() → _pending_download 큐잉 + "queued — waiting for POT server"
 ├─ server_ping()==True  → use_existing() → 즉시 진행
 ├─ is_ready()==False    → _pending_download 큐잉 → pot_finished(ok, ...) 시 Main._on_pot_finished가
 │                         is_ready() 재확인 후 회수 → _start_download 재개
 └─ PO 토큰: yt-dlp POT plugin이 획득 (게이트 완료 보장 후 워커에서 실행)
```

---

## 4. Worker ↔ UI 시그널 계약 (로그 시그널 0건 원칙)

워커 스레드는 GUI 위젯을 직접 조작하지 않으며, 텍스트 로그 시그널(`log_concise`, `log_full` 등)을 일절 발행하지 않습니다. 결과 및 상태 전이 신호만 시그널로 방출하고 로그는 `raw_log` 단일 버스로 흘러갑니다.

### 4.1 워커별 시그널 명세

- **`AnalyzeWorker(target_url, cfg)`**:
  - `result_ready(dict)`: 성공 — `{info, v_list, a_list, is_chzzk:False}` 또는 치지직/재생목록 딕셔너리
  - `error_occurred(AnalysisError)`: 실패 — 분류 코드(`err.code`) 및 원문 포함 객체
  - 로그: `raw_log.raw()` 버스 직행
- **`DownloadWorker(targets, cfg, state_dict, ...)`**:
  - `finished_all(int, int)`: `(성공 수, 실패 수)` — **유일 잔존 Signal**
  - 로그: `progress_emitter_service` 및 `finalizer_handler`를 거쳐 `raw_log.raw()` 버스 직행
- **`UpdateWorker(parent, upgrade, ...)`**:
  - `check_done(list)`: `[stale ...]` — `MainWindow._on_update_check_done`이 중계
  - `stale_found(list)`: PyPI 조회 분리 발행 — `MainWindow._on_stale_found`가 백그라운드 갱신 워커 기동
  - `deps_failed(list)`: DEPS 검사 FAIL 목록 — `MainWindow._on_deps_failed`가 게이트 판정 반영
  - `upgrade_done(bool, str)`: `(ok, summary)` — `MainWindow._on_upgrade_done` 경유
    (`DependencyOrchestrator.complete_repair` + `StartupCoordinator.report_upgrade(ok, summary, kind)` 호출;
    EventBus `UpgradeDone` → Coordinator 직접 구독 병행 — Coordinator 직결 아님)
- **`POTCoordinator`** (`control/pot_coordinator.py:557` — View의 `_pot_manager`가 보유):
  - `pot_status_changed(str)`: `starting` / `prewarm` / `staged` / `ready` / `failed` → Coordinator passthrough → View
  - `pot_finished(bool, str, str)`: `(ok, 상태 토큰, env_summary)` — 상태 토큰(`"staged"`, `"ready"`, `"failed"`)만 사용 (사람용 문구 발행 금지)
  - 서버 process lifecycle과 readiness만 소유한다. 소스 수급·`npm ci`·`tsc`는 `POTProvisioner`가 담당한다.
- **`StartupCoordinator`**:
  - `ready_emitted(str, bool, str)`: `(stage, is_status, msg)` — READY 1회 발산
  - `pot_status_changed(str)`: View 행 중계
  - `ui_unlocked()`: 입력창 활성화 시그널

### 4.2 스레드 경계와 로그 브리지 (`_GuiLogBridge`)

```text
[워커/파이프라인/UI] ───> raw_log.raw(tag, LogEvent, to_tui)
                             │
                             ▼ (Bounded Queue: MAX_QUEUE=2048)
                      [Dispatcher 데몬 스레드]
                             │  (File I/O + Ring Buffer 적재)
                             ▼ Signal.emit
                      [ui/main_window._GuiLogBridge (QObject)]
                             │
            ┌────────────────┴────────────────┐
            ▼ QueuedConnection                ▼ QueuedConnection
  tui_signal(event, status, error)   full_signal(event, is_err)
            │                                 │
            ▼                                 ▼
   Main._render_concise              Main._mirror_event_full
     (TUI 콘솔 렌더링)                  (F12 뷰 버퍼 적재)
```

- `raw_log`는 표준 라이브러리만 사용하여 Qt에 비의존적입니다.
- 스레드 경계 책임은 수신층(`minint/ui/main_window.py:134`의 `_GuiLogBridge`, 마운트 :807)이 전담합니다.
  루트 `main.py`는 씬 런처(진입점 + `ytdlp.inprocess.bootstrap()` 경로 주입)이며 브리지를 소유하지 않습니다.

---

## 5. 핵심 데이터 구조

### 5.1 `state` 딕셔너리 (단방향 공유)

```python
{"running": bool, "canceled": bool, "skip": bool, "analyzing": bool}
```

- `MediaController.state`는 `DownloadWorker`에 참조 그대로 전달됨 (복사 금지).
- **단방향 쓰기**: `canceled`와 `skip`은 UI 스레드만 쓰고, 워커 스레드는 읽기만 수행 (CPython GIL 하에서 원자적 동작).

### 5.2 `cfg` (설정 딕셔너리)

- `foundation/config.py`의 `default_config()` 21개 키가 단일 진실 공급원임.
- 런타임에는 `default_config()`에 `dl_config.json` 파일의 값을 병합(`cfg.update()`)하여 사용.

**주요 설정 키**:
- `download_path`: 저장 디렉터리 경로
- `container`: 컨테이너 포맷 (`"mp4"`, `"mkv"` 등)
- `embed_subtitles`: 자막 임베딩 여부
- `audio_only`: 음원 전용 추출 여부
- `fast_download`: 병렬/고속 다운로드 옵션
- `remove_duplicates`: 중복 다운로드 건너뛰기
- `auto_open_folder`: 완료 시 폴더 열기
- `completion_action`: 다운로드 완료 후 동작 (`"none"`, `"shutdown"` 등)
- `play_sound`: 완료 알림음 재생 여부
- `max_video_res`: 최대 해상도 제한 (`"none"`, `"1080p"` 등)
- `filename_prefix`: 파일명 접두사
- `filename_suffix`: 파일명 접미사 (`"id"`, `"none"`)
- `browser_cookie`: 브라우저 쿠키 소스 (`"auto"`, `"chrome"` 등)
- `cookie_file_path`: 수동 쿠키 파일 경로
