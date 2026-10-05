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

### 1.2 Sleek Dash & Head 프로그레스 바 (프레임리스 16칸 투톤)

- **글리프 규격**:
  - Filled Track: `━` (U+2501, `#E5E5E5`)
  - Indicator Head: `╸` (U+2578, `#00D8B4`)
  - Empty Track: `┈` (U+2508, `#383838`)
- 대괄호 없이 부드럽게 이어지는 16칸 고정폭 투톤 게이지.

### 1.3 Flat TUI 3-Layer 구조 (모던 프레임리스)

1. **Configuration Bar (상단)**:
   - 저장 경로와 단축키 배지 (`F1 Change · F2 Open · F12 Log · F3 Settings`).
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

- **책임**: TUI 규격에 맞춘 메인 콘솔의 **순수 렌더링 엔진**.
- **Single-Line In-Place Status**: `findBlockByNumber()`와 `QTextCursor` 기반으로 $O(1)$ 타깃형 제자리 블록 치환 수행 (기존 `reflow()` O(N) 전면 폐기). 20Hz(50ms) 페인팅 쓰로틀링으로 GUI 프레임 드랍 차단.
- **NoWrap과 Pixel-perfect Clamp**: `QTextEdit`의 자체 자동 줄바꿈을 끄고(`NoWrap`), `fontMetrics().horizontalAdvance()`를 사용해 실제 픽셀 폭 단위로 예산 측정 후 초과 시 `…`으로 정밀 절단함.
  - **절단 방향은 오른쪽(tail)**: 헤더 21자 고정폭이 컬럼 앵커이므로 앞은 절대 자르지 않으며, 잘림 표시 `…`도 끝에 붙음.
  - 헤더/msg 경계는 `TUI_HEADER_CHARS`(21) + `TUI_COLUMN_GAP`(3) = **문자 위치**로 확정.
  - **[v4.0.0][13]** 타임스탬프는 TUI에서 제거되었다(`TUI_TIMESTAMP_CHARS = 0`). TUI는 지금 이 순간을 보여주는 화면이고, 시각은 F12/로그 파일이 담당한다.

### 2.1-a `ui/components/format_picker_overlay.py` (`FormatPickerController`)

- **현재 책임**: 콘솔 버퍼에 포맷 선택 표를 순수 문자열 블록(`component_id="format-picker-table"`)으로 렌더링하고, 키보드/마우스 선택 상태(`video_index`, `audio_index`, `focus_column`)를 관리하며 `format_confirmed(str, str)` / `format_cancelled()` 시그널 계약을 제공한다.
- **현재 표시 방식**: 위젯(`QListWidget`, `QLabel`, `QFrame`, `QVBoxLayout`, `QHBoxLayout`)과 픽셀 렌더링(`paintEvent`, `setGeometry`, `raise_`, `show`)을 완전히 제거. `minint.core.media.format_picker_lines()`가 모노스페이스 고정폭 문자열 표를 생성하고, `ConciseLogConsole.replace_component()`로 제자리 치환한다. 선택 lifecycle 로그(F12 전용)는 `raw_log.raw()`로 발행하며 TUI에는 분석 두 줄만 남긴다.
- **구현 완료**: [`[v4.0.0][12] 픽셀 렌더링 포맷 선택기 플랜`](../../tasks/active/[v4.0.0][12]pixel_rendered_format_picker_plan.md)에 따라 Qt layout/list item 조판을 제거하고 앱 소유 문자열 조판(`format_picker_lines()`) + 콘솔 버퍼 생명주기로 전환. 기존 분석 카드의 4컬럼 포매터(`format_clean_stream_spec()`)는 변경하지 않는다.

### 2.2 `ui/dialogs.py`

- **책임**: 앱 내에서 발생하는 모든 독립된 팝업 대화상자(Dialog) 컬렉션.
- 7개 모달 창의 `setFixedSize` 철폐 후 `setMinimumSize()` 기반 반응형 스케일링 허용.
- `SettingsDialog`는 5대 기능 영역 모듈 빌더로 분할하여 단일 함수 비대화 방지.
- **SSOT 규격**: 안내창은 `TuiNoticeDialog` 규격 준수.

### 2.3 `ui/components/`

- **HeaderBar**: 경로 제어, 설정, 로그 토글 등 1계층 UI 담당.
- **ActionBar**: URL 입력창, 실시간 정규식 사전 검증(Soft Warning), 디바운스, 다운로드/분석 액션 트리거 담당.

---

## 3. 기동 시퀀스 및 상태 머신 흐름

```text
[기동 시퀀스 — DEPS → upgrade → prewarm → READY]
main.py (MainWindow)
 └─ _start_update_check → DependencyOrchestrator.evaluate()
      └─ check_done(list) ──→ Main._on_update_check_done 중계 (Coordinator 직결 금지)
           ├─ DEPS 결론 1줄 raw("deps", emit_component) + Coord.report_deps(ok)
           ├─ UpdateWorker(upgrade) 기동 ─→ upgrade_done(bool,str) → Coord.report_upgrade(ok)
           └─ POTManager.ensure_ready("prewarm")   # 기동 즉시 — 디스크 스테이징, 스폰 없음

[POT 서버 수명주기 — POTManager 단일 진실 (_POTWorker 유일 스폰)]
POTManager.ensure_ready(mode)                 # 스폰 가드: 실행 중 워커 있으면 중복 스폰 없음
 ├─ "prewarm" (기동 직후): 빌드 스테이징만 — Popen 없음, RAM 0MB·포트 미점유
 │    └─ ok → _mode="staged" → pot_finished(True, "staged") ─→ report_pot → pot_ready=True
 ├─ "gate" (분석/다운로드 게이트): 연령제한·프라이빗만 서버 기동
 │    ├─ prewarm 실행 중 요청 → _pending_gate=True → 완료 후 QTimer singleShot gate 자동 재기동
 │    ├─ probe_server()=="ok" → 기존 서버 바인드 → pot_finished(True, "ready")
 │    └─ 실패 → _mode="failed" → pot_finished(False, "failed")
 └─ use_existing()  # server_ping()==True(기존 서버 응답) → 스폰 없이 즉시 ready 승격

[READY 게이트 — StartupState 멱등 1회]
can_emit_ready() = deps_ok ∧ upgrade_done ∧ pot_ready ∧ ¬ready_emitted
 ├─ 충족 시: raw("startup", READY, to_tui=True) 1건 + ui_unlocked() → 입력 잠금 해제
 └─ 15초 폴백: Main._force_unlock_input → force_unlock() → report_ready()

[다운로드 게이트 — PO 필요 영상 (연령제한·프라이빗)]
toggle_download: needs_pot = age_limit>0 ∨ availability∈{needs_auth,premium_only,subscriber_only,private}
 ├─ POTManager.is_busy() → _pending_download 큐잉 + "queued — waiting for POT server"
 ├─ server_ping()==True  → use_existing() → 즉시 진행
 ├─ is_ready()==False    → _pending_download 큐잉 → pot_finished(ok, "ready") 시 Main._on_pot_finished가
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
  - `upgrade_done(bool, str)`: `(ok, summary)` — `StartupCoordinator.report_upgrade`로 직결
- **`POTManager`**:
  - `pot_status_changed(str)`: `starting` / `staging` / `staged` / `failed` → Coordinator passthrough → View
  - `pot_finished(bool, str)`: `(ok, 상태 토큰)` — 상태 토큰(`"staged"`, `"ready"`, `"failed"`)만 사용 (사람용 문구 발행 금지)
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
                      [main._GuiLogBridge (QObject)]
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
- 스레드 경계 책임은 수신층(`main.py`의 `_GuiLogBridge`)이 전담합니다.

---

## 5. 핵심 데이터 구조

### 5.1 `state` 딕셔너리 (단방향 공유)

```python
{"running": bool, "canceled": bool, "skip": bool, "analyzing": bool}
```

- `MediaController.state`는 `DownloadWorker`에 참조 그대로 전달됨 (복사 금지).
- **단방향 쓰기**: `canceled`와 `skip`은 UI 스레드만 쓰고, 워커 스레드는 읽기만 수행 (CPython GIL 하에서 원자적 동작).

### 5.2 `cfg` (설정 딕셔너리)

- `core/config.py`의 `default_config()` 21개 키가 단일 진실 공급원임.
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
