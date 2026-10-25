# 20261026 근본 해결 플랜 — 소유권 · 경계 · 삭제

> **상태**: 계획. 코드 수정 없음. 승인 대기.
> **근거**: [`20261026_TECH_DEBT_AUDIT.md`](20261026_TECH_DEBT_AUDIT.md) (`84d64820`)
> **전제**: 릴리스 전, 공유 `main`, 1 Task = 1 커밋, 이동은 순수 이동.
> **금지**: `git add -A`, `git stash`, 동작 변경과 이동을 같은 커밋에 섞기.

---

## 0. 이번에도 땜질이 되지 않으려면

### 0.1 땜질과 근본의 차이

| 발견 | 땜질 (하지 않을 것) | 근본 (할 것) |
|---|---|---|
| 사문 모듈 5개 | 파일만 삭제 | `dead_modules = 0` 래칫 + tombstone 규칙 |
| `MainWindow` 2,423줄 | 믹신 더 쪼개기 | 상태 소유권 이전 + 조립 루트 축소 |
| 위임 39개 | 위임만 삭제 | control이 창이 아니라 타입화된 상태를 받게 |
| lazy 23곳 | `getattr`만 제거 | 실제 창 하네스로 대역 교체 |
| 무음 pass 491 | 로그 한 줄 추가 | 경계 분류 + `guard()` + 래칫 |
| 사설 단언 375 | 테스트만 고치기 | 공개 뷰모델 계약 + 하네스 |
| 산문 22% | 주석 삭제 | ADR 이전 + 1줄 규칙 |
| 지표 게임 | 줄 수 상한 올리기 | 조립 표면 측정으로 교체 |

**한 문장**: 땜질은 **증상을 지우고 원인을 남긴다**. 근본은 **원인을 지우고, 재발을 막는 계측을 남긴다**.

### 0.2 왜 재작성이 아니라 strangler인가

재작성의 비용:

- 2,489개 테스트가 2년치 경계 조건(오프라인 degraded, nightly, READY 순서, TUI 줄 정책, 부분 다운로드, CHZZK 분기)을 고정하고 있다. **이 테스트는 사양서다.**
- 재작성은 그 사양서를 버리고 주석(22% 산문, 일부는 낡음)에서 다시 유도해야 한다.
- 릴리스 전 빅뱅은 롤백 지점이 없다.

strangler의 비용:

- 새 경로와 옛 경로가 일시 공존한다. **단, 각 단계에서 옛 경로를 같은 단계에 삭제한다.**
- 각 단계는 독립적으로 배포 가능하고, 실패 시 그 단계만 되돌린다.

**결정**: strangler. 단, `4dadcc67` 같은 "이름만 바꾸는 strangler"는 금지한다. 그 커밋은 새 경로 없이 파일만 옮겼고, 그래서 위임 39개와 lazy 23곳이 남았다.

### 0.3 "완료"의 정의

한 단계의 완료는 다음 셋이 모두 참일 때다:

1. 새 경로가 프로덕션에서 실제로 호출된다.
2. 옛 경로가 **삭제**됐다 (주석 처리 아님).
3. 해당 래칫이 내려갔다.

이 정의가 없으면 이 플랜도 네 번째 감사 보고서가 된다.

### 0.4 방법론 — 모든 단계에 적용하는 5단계 루프

1. **측정** — 래칫 기준선을 먼저 고정한다. 측정 없는 삭제는 취향이다.
2. **삭제** — 프로덕션 호출자 0을 `grep`(문자열 포함)으로 확인하고 지운다.
3. **이동** — 살아 있는 것은 순수 이동만. 동작 변경과 같은 커밋에 섞지 않는다.
4. **차단** — 같은 병이 재발하지 않도록 래칫·금지 테스트를 남긴다.
5. **검증** — 전체 스위트 4배치 + `ruff` + 수동 스모크(오프라인/온라인/업데이트/다운로드/TXT/라이브).

거시(§2)는 "어디로 갈 것인가"를 정하고, 미시(§3)는 "한 커밋이 무엇을 바꾸는가"를 정한다. 이 루프가 둘을 연결한다.

---

## 1. 진단 — 증상이 아니라 원인

### 1.1 일곱 개의 원인

| # | 원인 | 측정된 증상 | 근본 처방 |
|---|---|---|---|
| R1 | **상태 소유권 부재** — 사실이 창·컨트롤러·테스트 대역에 흩어짐 | 창이 사설 속성 59개를 읽고 22개를 씀 · 제어가 창 메서드 37개를 105곳에서 호출 | 도메인 상태 3개로 소유권 이전 |
| R2 | **지표가 파일 줄 수** — 응집도가 아니라 쪼개기를 보상 | 2,423줄 God object → 923줄 + 위임 껍데기 1,500줄 · 위임 58/154 | 조립 표면·위임 비율·교차 계층 측정 |
| R3 | **오류 정책 부재** — 경계와 내부를 구분하지 않음 | `except Exception` 852 · `pass` 491 · BLE001 886 | 경계 4종 + `guard()` + 래칫 |
| R4 | **대체 없는 교체** — 새 렌더를 만들고 옛 것을 남김 | 렌더 3세대 공존 · 사문 5모듈 1,396줄 | tombstone 규칙 + `dead_modules = 0` |
| R5 | **테스트가 구현을 고정** — 대역이 실제 객체를 대체 못 함 | SimpleNamespace 81파일 · 사설 단언 375 · 픽셀 단언 0 | 실제 창 하네스 + 공개 뷰모델 |
| R6 | **산문이 코드 옆에 있음** — 낡으면 거짓말 | 산문 22% · 최대 독스트링 51줄 · 낡은 주석 5건 | ADR 이전 + 1줄 규칙 |
| R7 | **단일 진실 위반** — 같은 사실을 두 곳에 | 상수 중복 11 · `_TICK_INTERVAL` 0.1/1.0 · theme shadow 4 | 중복 상수 스캔 + 소유권 규칙 |

### 1.2 정정 — "84개 속성"은 과장이었다

감사 보고서는 `self._` **참조 이름** 84개를 셌다. 정확히 다시 세면:

- 참조된 이름 **84개** (메서드 포함)
- 단순 대입된 속성 **33개** (그중 13개는 협력자·Qt 위젯)
- 제어 계층이 읽거나 쓰는 **가변 상태 ~20개**

즉 상태 추출 대상은 84개가 아니라 **20개**다. 이 플랜은 20개를 3개 도메인으로 옮긴다. 나머지 64개는 **메서드 51개 + 협력자·위젯 13개**라 건드리지 않는다.

### 1.3 인과 사슬 — 왜 20개가 105곳이 됐나

```
상태가 창에 있음
  → 제어가 창을 통째로 받음 (win: Any)
  → 제어가 창의 사설 메서드 37개를 호출 (105곳)
  → 테스트가 창을 흉내 낼 수 없음
  → SimpleNamespace 대역 (81파일)
  → 프로덕션이 "속성이 없을 수도 있다"고 가정
  → getattr 853 / hasattr 103 / lazy 23
  → 위임 39개 (창이 제어를 다시 감쌈)
  → 파일 줄 수는 줄지만 복잡도는 그대로
```

**고칠 지점은 하나다**: 상태를 창 밖으로 꺼내고, 제어가 창 대신 상태를 받게 한다. 나머지는 그 결과로 사라진다.

---

## 2. 거시 설계 — 목표 아키텍처

### 2.1 의존 방향

```
ui/ (Qt) ──► control/ ──► core/ ──► foundation/
   │            │
   └──► infra/ ◄┘   (경계 어댑터)
```

- `control/`은 `ui/`를 import하지 않는다 (현재 0 — 유지).
- `control/`은 `MainWindow`를 **타입으로 받지 않는다**. 상태와 포트만 받는다.
- `ui/`는 `control/`의 상태·이벤트를 구독하고, 사용자 의도를 명령으로 보낸다.
- `infra/`·`sites/`·`pipeline/`은 네트워크·프로세스·파일 경계다. 상태를 모른다.

### 2.2 상태 소유권 — 3개 도메인

`minint/control/state.py` (신규, ~180줄):

```python
@dataclass
class DownloadState:
    # 마지막 배치 정체성 + 재개/중단/실패 플래그
    last_key: str | None = None
    last_seq: int | None = None
    last_aborted: bool = False
    last_paused: bool = False
    last_failed: bool = False
    epoch: int = 0
    epoch_used: bool = False
    pending: PendingDownload | None = None
    live_stats: LiveStats = field(default_factory=LiveStats)
    stale_updates: set[str] = field(default_factory=set)

@dataclass
class AnalysisState:
    seq: int = 0
    extracted_seq: int = 0
    failed: bool = False
    extracted: ExtractedData = field(default_factory=ExtractedData)
    pick_requested: bool = False   # 분석 후 pick 예약
    pick_active: bool = False      # pick 표 열림
    started_at: float | None = None
    tick_nm: int = 0

@dataclass
class ProvisioningState:
    # StartupState + GateState 병합
    deps_ok: bool = False
    upgrade_done: bool = False
    pot_status: PotState = PotState.IDLE
    pot_ready: bool = False
    ready_emitted: bool = False
    deps_error: str = ""
    freshness: Freshness = Freshness.FRESH
    gate_active: bool = False
    analysis_active: bool = False
    pot_retry: PotRetry = field(default_factory=PotRetry)
    _lock: RLock = field(default_factory=RLock, repr=False)

    def can_emit_ready(self) -> bool: ...   # 단일 진실
    def arm_gate(self) / disarm_gate() / arm_analysis() / disarm_analysis(): ...

@dataclass
class AppState:
    download: DownloadState
    analysis: AnalysisState
    provisioning: ProvisioningState

    def phase(self) -> AppPhase: ...  # STARTUP/IDLE/RUNNING/ANALYZING/PICKING 파생
```

**규칙**:

- 상태는 Qt를 import하지 않는다.
- 상태 변경은 메서드로만 (플래그 직접 대입 금지 — `ProvisioningState`부터).
- 파생 상태(`phase`)는 저장하지 않고 계산한다.
- `TaskManager`는 태스크/배치/큐의 소유자로 유지한다. `DownloadState`는 **세션** 상태만 갖는다 — 이중 진실 금지.
- 기존 `gate_state.AppState` Enum은 `AppPhase`로 개명한다 (컨테이너와 이름 충돌).

### 2.3 제어 흐름 — 단방향

```
[ui] 사용자 입력
  → 상태에 의도 기록 (state.analysis.request_pick())
  → control.coordinator가 상태를 읽고 서비스 호출
  → 결과를 상태에 반영 + 버스 이벤트 발행
  → [ui] 버스/상태 구독 → 렌더
```

- 제어는 위젯을 읽지 않는다. URL·모드 같은 입력은 **명령 인자**로 전달한다 (예: `coordinator.analyze(url, mode)`).
- 제어는 위젯을 직접 갱신하지 않는다. `ViewPort`로만 요청한다.

### 2.4 포트 — 창 전체가 아니라 좁은 인터페이스

`minint/control/ports.py` (신규, ~60줄):

```python
class LogView(Protocol):
    def append_log(self, event: LogEvent) -> None: ...
    def update_ui_state(self) -> None: ...
    def stop_analysis_anim(self) -> None: ...

class CardView(Protocol):
    def refresh_card(self, task_id: str) -> None: ...
    def refresh_batch(self, batch_id: str) -> None: ...
    def open_entry(self, entry_id: str) -> None: ...

class InputView(Protocol):
    def set_url(self, url: str) -> None: ...
    def set_busy(self, busy: bool) -> None: ...
    def show_notice(self, kind: str, text: str) -> None: ...
```

정확한 메서드 목록은 P2-6에서 105개 호출 지점을 분류해 확정한다. 목표는 **37개 → 12개 이하**.

### 2.5 파일 배치 — 전후

| 전 | 후 |
|---|---|
| `ui/main_window.py` 923 + 믹신 1,500 = 2,423 | 조립 루트 ~350 + Qt 슬롯 믹신 ~700 |
| `ui/pick_delegates.py` 181 (위임 39) | 삭제 |
| `control/*.py` `win: Any` | `control/state.py` + `ports.py` + 코디네이터 시그니처 |
| `control/startup_state.py` + `gate_state.py` | `state.py::ProvisioningState` |
| `control/controller.py::SessionState` | `DownloadState` + `AnalysisState`로 분해 |
| `ui/main_window.py` lazy 23곳 | 삭제 (조립 루트에서 1회 생성) |

### 2.6 만들지 않는 것 (YAGNI)

- 새 프레임워크·DI 컨테이너·서비스 로케이터 — `AppState`를 명시적으로 넘긴다.
- 리듀서·이벤트 소싱 — 상태 메서드로 충분하다.
- 새 믹신 — 믹신은 문제의 일부다.
- 4번째 상태 도메인 — 뷰 전용 상태는 창에 둔다.
- 전체 재작성 — §0.2.

---

## 3. 미시 설계 — 단계별 작업

표기: **[R]** 릴리스 필수, **[P]** 포스트 릴리스.

### Phase 0 — 결함 고정 + 계측 [R] (6 커밋)

목표: 삭제 전에 결함을 고정하고, 이후 모든 단계를 측정 가능하게 만든다.

| # | 작업 | 파일:줄 | 검증 |
|---|---|---|---|
| P0-1 | TXT 드롭 배선 | `ui/main_window.py:438-439` → `pick_txt_from_path` | 신호 emit → 경로가 입력에 도달 |
| P0-2 | 워치독 하트비트 반환값 사용 | `pipeline/live_recorder_handler.py:760-761` | 가짜 시계로 5초 후 1회 발화 |
| P0-3 | 유령 export 제거 | `infra/ytdlp/__init__.py:24` | `__all__` 전건 import 테스트 |
| P0-4 | 새 지표 10종 + 기준선 | `scripts/quality_metrics.py`, `quality_baseline.json`, `tests/test_quality_metrics.py` | 기준선 이중 잠금 |
| P0-5 | 아키텍처 테스트 | `tests/test_architecture.py` (신규) | import 그래프·교차 계층·사문·위임 비율 |
| P0-6 | 공개 API 테스트 | `tests/test_public_api.py` (신규) | 모든 `__all__` 이름 import 가능 |

**롤백**: 각 커밋 독립. P0-4/5/6은 코드 동작 무관.

### Phase 1 — 사문 삭제 [R] (15 커밋, ~1,990줄)

목표: 프로덕션 호출자 0이 검증된 것만 삭제한다. 동작 변경 0.

| # | 작업 | 줄 | 동반 삭제 |
|---|---|---:|---|
| P1-1 | `ui/tui_grid.py` | 384 | `sync_mirrors` 항목 |
| P1-2 | `ui/card_rows.py` | 142 | `tests/test_card_rows.py` 92 |
| P1-3 | `ui/log_render.py:45-183` (Mixin 3클래스) | 138 | 관련 테스트 |
| P1-4 | `infra/provisioning/channel_transition.py` | 92 | `tests/test_channel_transition.py` 91 |
| P1-5 | `media/fetch.py` | 80 | `tests/test_m5_extensibility.py` M5b |
| P1-6 | `ui/row_interact.py:106-156` 5함수 | 37 | `tests/test_row_interact.py` 75 |
| P1-7 | `format_picker_overlay.py:253-406` 기하 | 161 | `TestGeometryModel` 113 |
| P1-8 | `infra/ytdlp/binary.py` 설치기 | 190 | 관련 테스트 |
| P1-9 | `infra/updater.py` CLI 프로브 | 102 | 관련 테스트 |
| P1-10 | `sites/youtube_vod.py` `_already_have_final` | 38 | 관련 테스트 |
| P1-11 | `naming.resolve_folder_collision` | 14 | 관련 테스트 |
| P1-12 | `sites/protocol.py` `classify` | 18 | 관련 테스트 |
| P1-13 | `core/media_library.py` + 쓰기 훅 | 121 | 테스트 + `sync_mirrors` |
| P1-14 | 죽은 배선 (시그널 6·게이트 절반·refresh 2·theme shadow·shim) | ~190 | 관련 테스트 |
| P1-15 | 빈 파사드 + 단일 구현 추상화 (`core/__init__`, `provisioning/__init__`, `target_downloader/__init__`, executor 위임 래퍼, classifier 3상태 필드) | ~285 | 소비자 0 확인 |

**검증**: 각 커밋 후 `pytest` 해당 파일 + `ruff` + `quality_metrics`.
**중단 조건**: 사문이 아닌 테스트가 깨지면 그 심볼은 라이브다 — 그 커밋만 되돌리고 재분류.

### Phase 2 — 상태 소유권 [R] (8 커밋, 순감 ~300줄)

목표: 창에서 상태를 꺼내고, 제어가 창 대신 상태를 받게 한다. **순수 이동 + 시그니처 변경만**, 동작 변경 0.

| # | 작업 | 파일 | 검증 |
|---|---|---|---|
| P2-0 | 실제 창 하네스 | `tests/harness.py` (신규) | `make_window()`가 네트워크 없이 기동 |
| P2-1 | `state.py` 3도메인 + `AppPhase` | `control/state.py` (신규) | READY 진리표 테스트 |
| P2-2 | `ProvisioningState` 병합 | `startup_state.py` + `gate_state.py` → `state.py` | `StartupCoordinator`가 주입받음 |
| P2-3 | `AnalysisState` 이전 | `main_window.py` + `analyze_coordinator.py` + `analysis_aux.py` | lazy 23곳 삭제 |
| P2-4 | `DownloadState` 이전 | `download_coordinator.py` + `download_starter.py` + `download_retrier.py` | 플래그 9개 이전 |
| P2-5 | 코디네이터 시그니처 | `control/*.py` | `grep 'win: Any'` → 0 |
| P2-6 | 포트 3종 + 창 구현 | `control/ports.py` (신규) | 105 호출 지점 분류 |
| P2-7 | 위임 삭제 | `ui/pick_delegates.py` | 위임 비율 <10% |

**이동 규칙**:

- 필드는 먼저 `MainWindow`의 property로 노출하고, 제어를 `state.*`로 옮긴 뒤, property를 삭제한다.
- 각 커밋은 "순수 이동" — 테스트 결과가 바뀌면 이동이 아니다. 별도 커밋으로 분리한다.
- `_ensure_gate_state()`는 `return self.state.provisioning` 한 줄이 된다 (마이그레이션 본문 삭제).

**P2-0이 P2-3보다 먼저인 이유**: lazy 23곳은 테스트 대역(`SimpleNamespace`)이 `analyze_coord`를 안 갖기 때문에 존재한다. 하네스 없이 지우면 테스트가 깨진다. **생산 분리와 테스트 분리는 같은 작업이다.**

### Phase 2.5 — 중복 축소 [P] (4 커밋, ~250줄)

| # | 작업 | 파일 | 절감 |
|---|---|---|---:|
| P2.5-1 | 카드 갱신 6× 접기 | `ui/concise_render.py:88-320` | ~80 |
| P2.5-2 | abort/pause ctx 접기 | `control/download_coordinator.py:279-346,395-445` | ~35 |
| P2.5-3 | 버스 emit 6형제 접기 | `control/controller.py:227-272` | ~35 |
| P2.5-4 | 디스패치·배치 해석·대기 3× 접기 | `ui/card_view.py`, `ui/entry_flow.py`, `ui/window_lifecycle.py` | ~100 |

**주의**: 이 단계는 행위 변경 위험이 가장 크다. 각 항목마다 기존 테스트가 통과하는지 확인하고, 통과하지 않으면 그 차이가 곧 숨은 분기다.

### Phase 3 — 오류 정책 [P] (6 커밋)

목표: "조용한 실패"를 정책으로 금지한다.

| # | 작업 | 파일 | 검증 |
|---|---|---|---|
| P3-1 | `Boundary` 4종 + `guard()` | `foundation/errors.py` (신규) | 로그·카운터·재던짐 옵션 |
| P3-2 | `control/` 무음 pass 교체 | 117 무음 pass (195 except 중) | 모듈별 1커밋 |
| P3-3 | `ui/` 무음 pass 교체 | 최대 집합 | 클러스터별 1커밋 |
| P3-4 | `pipeline/`·`sites/`·`infra/` | 나머지 | 〃 |
| P3-5 | 래칫 | `silent_pass_count` 491 → <50 | AST 스캔 |
| P3-6 | 금지 테스트 | `tests/test_error_policy.py` | `guard()` 밖 bare pass 금지 |

**경계 4종**:

- `UI_SLOT` — Qt 슬롯. 예외가 이벤트 루프를 죽이면 안 됨. 로그 + 계속.
- `NETWORK` — 재시도 가능. 로그 + 분류된 오류 반환.
- `PROCESS` — 자식 프로세스. 로그 + 종료 코드.
- `PERSISTENCE` — 파일. 로그 + 원자적 롤백.

**금지**: 내부 상태 기계·파서·정규화에서의 `except Exception: pass`. 이건 버그 마스크다.

### Phase 4 — 테스트 아키텍처 [R: 1-3, P: 4-8] (8 커밋)

| # | 작업 | 대상 | 검증 |
|---|---|---|---|
| P4-1 [R] | `LogRowModel` 공개 계약 | `text_lines()`/`rows()` 169 참조 | 모델 단언으로 이전 |
| P4-2 [R] | 픽셀 테스트 1개 | `RowDelegate.paint` | 알려진 행 → 잉크 좌표 |
| P4-3 [R] | READY 계약 행렬 | `ProvisioningState.can_emit_ready` | deps×upgrade×pot×freshness×channel |
| P4-4 [P] | 스킵 테스트 삭제 | 287줄 / 21개 | — |
| P4-5 [P] | 픽스처 통합 | `qapp` 11중복, `win` 9중복 | `conftest.py` 단일 |
| P4-6 [P] | 소스 grep 계약 → 행위 | ~120줄 / 20개 | §104 준수 |
| P4-7 [P] | `test_ytdlp_binary_only.py` 축소 | 1,821 → ~1,100 | 중복 5클래스 통합 |
| P4-8 [P] | 사설 단언 축소 | 375 → <100 | 공개 상태·모델로 |

**가장 가치 있는 새 테스트**: 픽셀 1개. 지금은 `paint`가 `pass`여도 2,489개가 초록이다.

### Phase 5 — 산문 이전 [P] (3 커밋)

| # | 작업 | 대상 |
|---|---|---|
| P5-1 | ADR 4건 | 렌더 3세대, ytdlp 수급, provisioning, 로그 |
| P5-2 | 1줄 독스트링 | 최대 51줄(`verdict.py`) → 10줄 이하 |
| P5-3 | 래칫 | `prose_ratio_max` 50% → ≤25% |

### Phase 6 — 봉인 [R] (3 커밋)

| # | 작업 |
|---|---|
| P6-1 | 마이그레이션 property·shim 삭제 |
| P6-2 | CI에 아키텍처 스코어보드 + 가드레일 갱신 |
| P6-3 | 전체 스위트 4배치 + 수동 스모크 (오프라인/온라인/업데이트/다운로드/TXT/라이브) |

---

## 4. 새 래칫 — 재발 방지

| 지표 | 정의 | 현재 | 목표 | 단계 |
|---|---|---:|---:|---|
| `max_composed_methods` | `MainWindow` MRO에서 `minint.*`가 정의한 호출 가능 멤버 수 | 150 | ≤80 | P2 |
| `forwarder_ratio` | 본문이 단일 `return 호출`인 메서드 / 전체 | 38.7% | <10% | P2 |
| `private_attr_cross_layer` | `control/`의 `win._x` 참조 수 | 146 | 0 | P2 |
| `silent_pass_count` | 본문이 `pass`뿐인 except 핸들러 | 493 | <50 | P3 |
| `dead_modules` | 다른 모듈이 import하지 않는 모듈 | 4 | 0 | P1 |
| `duplicate_constants` | 같은 이름·다른 값·같은 패키지의 다른 모듈 | 2 | 0 | P1 |
| `shadowed_constants` | 같은 모듈에서 두 번 대입되어 첫 값이 도달 불가 | 4 | 0 | P1 |
| `prose_ratio_max` | 파일별 (독스트링+주석)/전체 줄 최대 | 55.8% | ≤25% | P5 |
| `private_attr_assertions` | 테스트 `assert` 안의 비공개 속성 접근 수 | 373 | <100 | P4 |
| `source_grep_assertions` | `src`/`source` 변수·`getsource` 기반 문자열 단언 수 | 23 | 0 | P4 |

> 2026-10-26 D-2 이후 실측. 초안의 154/37.7/200/491/5/50/375/~20은
> D-2 이전 근사치였다. `dead_modules`의 5번째(`core/media_library.py`)는
> import는 되지만 읽히지 않는 write-only라 P1-13에서 별도로 삭제한다.

**규칙**:

- 기준선은 `tests/test_quality_metrics.py`의 `RECORDED`와 JSON 두 곳에 있다 (이중 잠금).
- 개선하면 같은 커밋에서 내린다. 올리려면 리뷰 근거.
- **합성 점수를 만들지 않는다** — 원시 측정값만. "왜 87인가"를 방어할 수 없기 때문.

**측정 방법**:

- `max_composed_methods`: 런타임 introspection. `MainWindow`의 `dir()`에서 `getattr(...).__module__`이 `minint.`로 시작하는 호출 가능 멤버만 센다.
- `forwarder_ratio`: AST. 클래스별로 본문(독스트링 제외)이 단일 `Return(Call|Attribute)` 또는 단일 `Expr(Call)`인 메서드 비율.
- `private_attr_cross_layer`: `minint/control/*.py`에서 `\bwin\._[a-z]` 정규식 매치 수.
- `silent_pass_count`: AST `ExceptHandler`의 본문이 `[Pass]` 또는 `[Continue]`인 수.
- `dead_modules`: AST import 그래프. 엔트리 포인트(`__main__`) 제외.
- `duplicate_constants`: 같은 패키지 내 모듈 수준 대문자 상수, 이름 같고 `literal_eval` 값 다름.
- `shadowed_constants`: 한 모듈에서 같은 이름이 두 번 대입되고 첫 대입의 이름 참조가 0.
- `prose_ratio_max`: 파일별 `(docstring 줄 + 주석 줄) / code 줄` 최대.
- `private_attr_assertions`: `tests/`에서 `assert` 문 안의 `\._[a-z]` 매치 수.
- `source_grep_assertions`: `tests/`에서 `assert "..." in <source>` 패턴 수.

> 감사 보고서의 "중복 상수 11건"은 별칭(`main_window.APP_NAME = config._APP_NAME`)과 같은 파일 shadow를 포함한 넓은 셈이다. 래칫은 **쪼개기로 못 낮추는** 두 지표(`duplicate_constants` 2, `shadowed_constants` 4)로 나눈다. 별칭 5건은 의도적 재수출이므로 P1-15에서 파사드와 함께 정리한다.

---

## 5. 계약 보존 — READY·오프라인·nightly·TUI

상태 추출이 깨뜨리면 안 되는 것들. P2-1과 P4-3에서 진리표로 고정한다.

| 조건 | READY | 표시 |
|---|---|---|
| deps 정합 + 최신 + 수급 종료 + POT ready | ✅ | 정상 |
| 수급 중 (deps/update/pot 어느 하나라도 미완) | ❌ | 진행 바 |
| 오프라인, 무결성 검증됨 | ✅ (degraded) | 주황 1줄 |
| 오프라인, 무결성 깨짐 | ❌ | 잠금 |
| nightly 선택 | stable과 동일 계약 | — |
| 업데이트 중 | ❌ (모든 의존성 최신·정합 전) | 진행 바 |

**단일 진실**: `ProvisioningState.can_emit_ready()`. `StartupCoordinator`만 호출한다.
**금지**: 문자열 요약(`summary`)을 읽어 READY를 판정하는 것 — 구조 필드(`changed`/`failed`/`unknown`)만.

TUI 줄 정책(버전 아래 HUD, 완료 시 바 소멸, heal은 ready 줄에 부착, update는 ready 위 1줄)은 **렌더 계층 소유**로 유지한다. 상태 추출은 이 정책을 건드리지 않는다.

---

## 6. 위험과 롤백

| 위험 | 완화 |
|---|---|
| 사문이 동적 참조(Qt 메타오브젝트·문자열)로 살아 있음 | 삭제 전 `grep`(문자열 포함) + 전체 스위트 + `__all__` 확인 |
| 상태 이동이 신호 순서를 바꿈 | 순수 이동 커밋과 동작 변경 커밋 분리. 테스트 결과가 바뀌면 중단 |
| 하네스가 테스트를 느리게 함 | 세션 `qapp` 재사용, `offscreen`, 4배치 실행 |
| 공유 `main` 충돌 | 한 단계씩, 파일 단위 커밋, `git add -A` 금지 |
| 새 지표가 새 게임 대상이 됨 | 조립 표면·교차 계층처럼 **쪼개기로 못 낮추는** 지표만 |
| 오류 정책 일괄 수정이 동작을 바꿈 | `guard()`는 제어 흐름을 바꾸지 않음(로그+계속). 모듈별 1커밋 |

**중단 조건** (하나라도 발생하면 그 단계 중단):

1. 사문 삭제 후 비-사문 테스트 실패 → 라이브 심볼.
2. 상태 이동 후 테스트 결과 변화 → 순수 이동 아님.
3. 래칫을 내리려고 동작을 바꿔야 함 → 지표가 틀림.
4. READY 진리표의 어떤 행이라도 바뀜 → 계약 위반.

---

## 7. 순서와 규모

```
P0 ─► P1 ─► P2 ─► P6
              ├─► P4-1/2/3 ─► P6
              └─► P2.5 ─► P3 ─► P4-4..8 ─► P5
```

| 단계 | 커밋 | 삭제/절감 | 위험 | 트랙 |
|---|---:|---:|---|---|
| P0 | 6 | — | 낮음 | R |
| P1 | 15 | ~1,990 | 낮음 | R |
| P2 | 8 | 순감 ~300 | 중 | R |
| P2.5 | 4 | ~250 | 높음 | P |
| P3 | 6 | ~0 (정책) | 중 | P |
| P4 | 8 | ~1,890 | 낮음 | R/P |
| P5 | 3 | ~0 (이전) | 낮음 | P |
| P6 | 3 | — | 낮음 | R |
| **합계** | **53** | **~4,430 + heal_matrix 1,671** | | |

**릴리스 트랙 (필수)**: P0 → P1 → P2 → P4-1/2/3 → P6. **35커밋.**
**포스트 릴리스**: P2.5, P3, P4-4~8, P5.

P3를 릴리스 후로 미루는 이유: 오류 정책은 491개 핸들러를 건드리는 기계적 대량 수정이라, 릴리스 직전에 하면 회귀 원인 귀속이 어렵다. 대신 P0에서 `silent_pass_count` 래칫을 걸어 **증가만 막고**, 릴리스 후 내린다.

---

## 8. 하지 않을 것

- 전체 재작성 — 2,489개 테스트가 사양서다.
- 새 의존성·DI 컨테이너·서비스 로케이터.
- 리듀서·이벤트 소싱·CQRS.
- 새 믹신 — 믹신은 문제의 일부다.
- "이동만" 하는 분할 — `4dadcc67`의 재판.
- 주석 일괄 삭제 — 정보는 ADR로 이전한다.
- `except: pass` 일괄 변경 — 경계 분류 없이 하면 2026-10-14 리버트의 재판.

---

## 9. 첫 3커밋

승인 즉시 다음 순서로 시작한다:

1. `fix(ui): TXT 드롭 경로가 파일 선택 대화상자로 새던 배선 수정` + 회귀 테스트
2. `fix(pipeline): 라이브 워치독 하트비트가 리셋에 먹히던 결함 수정` + 가짜 시계 테스트
3. `test(arch): 조립 표면·교차 계층·사문·무음 pass 래칫 기준선 고정`

이 3커밋이 끝나면 나머지 모든 단계는 **측정 가능한 상태**에서 시작한다.

---

## 10. 승인 요청

1. **릴리스 트랙(35커밋)** vs **전체 트랙(53커밋)** — P3 오류 정책을 릴리스 전에 포함할지.
2. **`heal_matrix.py` 1,671줄** — `tasks/todo.md`의 "제외·유보 (재론 금지)"를 재검토할지. CI 미실행·테스트 0·문서에서 과거형 증거로만 등장한다.
