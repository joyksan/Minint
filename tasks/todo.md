# TODO — 과잉공학 제거 (보고서 기반 실행본)

> 원천: `tasks/reports/20261008_OVERENGINEERING_AUDIT_REPORT.md` (14건 통합, 약 130건)
> 구 todo는 `tasks/archive/[v4.0.0]todo_legacy_20261008.md`로 이동.
> 감사: 2026-10-08 실측 대조 (보고서 대체로 真, 조건부 수용은 조건 명시 — 본 문서가 조건 SSOT).
> 원칙: 항목 착수 전 보고서 §5 grep으로 참조 0건 재확인 → 수정 → `pytest` + `ruff` → 커밋.
> 공통 검증: `uv run pytest tests/ -q` + `uv run ruff check`
> 원자성: 1 Task = 1 커밋 (`design_philosophy.md` §6.1). `C-DEAD-*` 묶음은 커밋 단위로 분할.
> 문서 동기화: 코드 변경 시 관련 docs/ (가드레일·LOGGING_POLICY·event_bus_map·TESTING_GUIDE) 같은 커밋에 갱신.
>
> ## 핵심 철학: tech deps를 녹이고, 그 씨앗이 될 만한 것을 미리 정리한다.
> - 구현 의도와 기능을 존중한다 — "중복처럼 보여도" 의도가 있으면 살린다 (G10 판별표).
>   제외는 실패가 아니라 감사 결과다. 단, 제외 판단이 뒤집히면 즉시 번복한다 (C-6·K-17 선례).
> - ## 리스크 수용도 (릴리스 전제): 원자적 실행이면 중 리스크까지 감수한다.
>   - 수용: 항목당 1커밋 + 전량 pytest + ruff. 깨지면 해당 커밋만 revert (bisection 불필요).
>   - 불수용: 무음 데이터 손실형 (경로 오지정 수 GB), 양 OS 미검증 플랫폼 분기, 사용자 가시 회귀 중 복구 불가형.
>   - 경계: 테스트가 깨지면 스위프 가정 오류 — 중단하고 실측한다 (G9 원칙).
>   - 베이스라인: 1458→1459 passed (2026-10-08). 매 커밋 green 유지.

---

## 0. 의존성 그래프 (선행 → 후속, 층을 묶는 애들 중심)

```mermaid
flowchart TD
    %% 독립 (언제든 먼저)
    A[mirrors untrack W-1] --> DONE
    B[의존 4개 삭제 W-2/W-3] --> DONE

    %% Phase 0 게이트 (코드 손대기 전 결정)
    POL0[D-POLICY-TOOLLOG] --> CORETOOL[C-DEAD-CORE tool_log 부분]
    QTS[D-QT-SAFETY 쌍별 판정] --> XBUSX[X-BUS 제거 쌍별]

    %% 버스 계열: 결정 → 배선/삭제 → 단일화
    O3{고아 3종: 배선 or 삭제} --> C3R1[Qt+버스 이중발행 제거 C-3/R-1]
    O3 --> D3[버스 2층 단일화 D-3]
    O2[emit_progress 인라인 O-2]
    O5[내부함수 인라인 O-5]

    %% 상태 계열
    APP[AppState Enum 단일 C-7/X-7] --> U67[U-6 상태 3벌 + U-7 문자열]
    APP --> V8[V-8 이중튜플]
    APP --> T4F[후속: enum 5벌 G-12/K-10]
    F4F[후속: emit 팩토리 D-1/W-5]

    %% 해시 계열
    W6[sha 4벌 W-6/X-2] --> F11[file_digest F-11]

    %% 속도: 의미 확정 → 통일
    X8[executor 의미 확정] --> SPD[W-12/D-6/X-8 통일]

    %% 심 매장: 테스트 수정이 선행
    TST[테스트 6곳 수정] --> SHIM[심·별칭·kwarg 삭제 W-18/C-8~12]

    %% 쿠키: 키 결정 → 주입 단일화
    KEY{키 이름 결정} --> CK[T-3/R-6/Y-4 쿠키 단일화]

    %% 포맷: /b 정책 결정 → 계약 단일화
    POL{/b 정책 결정} --> FMT[T-4/Y-9 포맷 단일화]

    %% 콜백·워치독·오버레이 (3파일 이상)
    CB[R-3/P-2 콜백 단일화]
    WD[F-12/P-3 워치독 단일화]
    OV[Y-5 오버레이 단일화]
    PTH[F-12/K-8 경로 SSOT]

    %% 파사드 이전 (삭제 아님, 순서 무관)
    MIG[F-MIGRATE-PROV F-2 이전]

    %% 레코더·분류·렌더
    REC[P-5/T-2 레코더 단일화]
    CLS[P-4/K 분류 단일화]
    RND[U-10 이중렌더 + O-6 슬롯]

    %% 퇴역 회수
    RET[C-5/U-4 회수 단일화]
```

선행조건 요약표:

| 후속 | 선행 | 이유 |
|---|---|---|
| C-3/R-1 이중발행 제거 | O-3 결정 + D-QT-SAFETY | 버스 미배선 상태에서 Qt를 지우면 신호 소실. 디스패처 미주입 시 동기 호출이라 워커 스레드 UI 접근 위험 — 쌍별 판정, 묶음 금지 |
| C-DEAD-CORE (tool_log 부분) | D-POLICY-TOOLLOG | LOGGING_POLICY §6 개정 없으면 삭제는 정책 위반 |
| C-DEAD-YT (Y-2) | 없음 (조건 내장) | `inprocess.py:34-36` 독스트링 수정 동시. `reset_cache`는 스크립트로 이동 |
| O-2/O-5 | 제외 (U-EMIT) — 빌더 직접 호출 테스트 + 다호출 계약 |
| U-6/U-7/V-8 | AppState 방향 확정 (Enum, 결정됨) | 생산자·소비자·테스트 동시 수정 |
| F-11 | W-6/X-2 | 단일 헬퍼가 있어야 file_digest 적용처가 1곳 |
| W-12/D-6/X-8 | executor 의미 (GB+M/s) 확정 (결정됨) | 절단 버그 회귀 방지 |
| SHIM 삭제 | 테스트 5 import + 1 kwarg 수정 | 삭제 즉시 테스트 깨짐 |
| CK 단일화 | 키 이름 결정 | 두 키 중 하나 선택 필요 |
| FMT 단일화 | `/b` 정책 결정 | 정반대 동작이라 정책 선행 |
| T4F enum 통일 | Phase 3 완료 후 | 5벌이라 설계 후속 |
| F-EMIT-FACTORY | Phase 3 완료 후 | 살아있는 발행자 수십 곳 구조 변경이라 설계 후속 |

---

## Phase 0 — 결정 6건 (코드 손대기 전)

- [x] **D-ORPHAN**: 고아 3종 배선 or 삭제 결정 → **결정: 배선** (X-BUS에서 쌍별 원자 스왑으로 실행. Qt+버스 동일 사건 이중 발행 실측済 — 단순 구독 추가는 중복 발화, Qt 구독 제거 동시 필수. `report_ready` 폴백 경로는 버스 발행 없음 — 스왑 시 발행 추가 필요).
- [x] **D-COOKIE-KEY**: `browser_cookie/cookie_file_path` vs `cookies/cookies_file` 중 하나 선택. → **결정: 본가** (8abb4ab). 게이트가 `_apply_cookie_opts` 조건을 그대로 읽음.
- [x] **D-FMT**: `/b` 폴백 유지 or 제거 결정. → **결정: (b) VOD `/b` 복원** (`options.py:47` → `"bv*+ba/b"`). PO 실패 360p SABR 등 결합-전용 수신용. 실패는 PO 채널 명시 발행이라 은폐 아님. 치지직은 셀렉터 미사용이라 무관.
- [x] **D-APPSTATE**: Enum 단일 (X-STATE에서 실행 완료).
- [x] **D-POLICY-TOOLLOG**: `LOGGING_POLICY.md` §6 (외부툴 래퍼 강제) 개정 or `tool_log` 부활 중 택1. → **결정: §6 삭제** (240bc58 후속). `C-DEAD-CORE` tool_log 삭제 게이트 해제.
- [x] **D-QT-SAFETY**: X-BUS 쌍별 스레드 안전 판정 (묶음 금지). Qt 구독자 전원 버스 커버 확인 → Qt만 제거. `event_bus_map.md` §3 같은 커밋에 갱신. → **규칙 확정** (D-ORPHAN 3쌍에 적용済: 디스패처 경유 확인). 쌍별 판정은 X-BUS 실행 시.

### 성과 (Phase 0 — 2026-10-08, 커밋 9개)

| 결정 | 커밋 | 실측 |
|---|---|---|
| D-POLICY-TOOLLOG (§6 삭제) | a779469 | +2/−6 |
| D-FMT (b 복원) | e291dfa | ±12, 테스트 107 passed |
| D-ORPHAN (배선, 선행 실행) | 2934b2b, c3d3ebc, 7884b45, 426b33b | +35/−5, 중복 발화 0 |
| D-COOKIE-KEY (본가) | 8abb4ab, defc4b4 | +9/−2, 살아있는 버그 수정 |
| D-APPSTATE | 기록만 (결정済) | — |
| 베이스라인 | 240bc58 | pytest 1460 passed 기준선 |
| 미결 | D-QT-SAFETY 규칙만 (판정은 X-BUS) | — |

## Phase 1 — 무의존 삭제 (순서 무관, 테스트 수정 포함)

- [x] **A-MIRRORS** (W-1): `mirrors/` untrack + `.gitignore` (선행 세션에서 이미 untrack済 — 실측 0 tracked. 당 세션: CI Mirrors job 제거 + TESTING_GUIDE 갱신). 검증: Mirrors job 삭제, orphans 테스트 9 passed.
- [x] **B-DEPS** (W-2/W-3 수정): httpx·dotenv 삭제 (전수 무사용). fastmcp·mcp는 dev 그룹으로 이동 — MCP 파일럿(`main_window.py:2744` 훅 + `qt_pilot_server.py` 9툴) live dev 인프라라 W-3 철회 ([v4.0.0][6] 영구보존 결정과 일치). `qt_pilot_server.py` 유지, THIRDPARTY 갱신. 검증: `uv lock --check` 통과.
- [x] **C-DEAD-CORE** (W-4/W-19/W-17/W-16/W-11): tool_log·time_helper·getters·ProgressManager(`_format_eta` 포함)·countdown 삭제 (W-10 cli_raw 제외 — `test_v38_contracts`·pipeline에서 직접 단언하는 tested 계약. W-9 파서는 별도 이동). `tests/test_tool_log.py`는 tool_log 전용 2건만 제거.
- [x] **C-DEAD-CTRL** (C-8/C-9/C-10/C-11/C-12): 심·별칭 2개·kwarg·getter·snapshot 삭제 (C-11 `show_integrity_dialog` 제외 — control→view 경계라 유지. `_default_emit`만 인라인). 테스트 5파일 `pot_coordinator`로 이전.
- [x] **C-DEAD-PROV** (F-1/F-9/G-2/G-5): 업그레이드 사슬·레지스트리 죽음 4건·`_emit_via_log` 중복본·브리지 죽음 4건 삭제. 제외: F-8 cli_raw·F-9 `_resolve_btbn_ffmpeg`·`_ensure_ffmpeg_macos`·F-13 (`watchdog` accessor만 삭제)·G-6 UPDATE 분기 (유일 운영 호출자 versions 미전달이나 테스트가 분기 직접 커버 — tested 계약 유지)·G-7 (전량 tested — installer `_on_progress` 위임 1줄만 삭제 후 테스트 호출 실측으로 복원).
- [x] **C-DEAD-YT** (Y-2): probe 사슬 삭제 (docstring·가드레일 §1-29·테스트 mock 2곳 동시). Y-7 팩토리는 tool_log 삭제로 완료. 제외: Y-1 전량 (`download`·`extract_cookies`·`is_dep_fault` 전부 tested — 삭제 후 8건 실패로 복원), Y-10 (`_is_progress` 5종 테스트 계약).
- [x] **C-DEAD-PIPE** (P-7/T-5): StreamCapability 헬퍼 5종·양 `is_live`·`_extract_yt_id`·`emit_download_header` 삭제. 제외: `add_error/errors`·`resolve_merge_container` (tested), `youtube_live` (conftest `td._lr` 패치 심 — 삭제 시 테스트 인프라 붕괴).
- [x] **C-DEAD-UI** (U-1/U-2/U-3/V-1/V-5): 그림자 초벌 3건·무호출 메서드 4종·`groupbox_qss`·`header_bar` 통째·래퍼 3종 삭제. 제외: U-3 헬퍼·V-3 (tested), V-6 (alive), V-2 (특정 불가 — components/dialogs에 진성 그림자 0).
- [x] **C-DEAD-WORK** (R-7/R-8): `_reset_loop_state`·`_RAW_VERSION_CMDS`·`YoutubeDL` 별칭 삭제. 제외: `_is_bot_block`·`_RETRY_CLIENTS` (tested), `terminate` (getattr 강제종료 경유 구조적 오버라이드 — 삭제 시 live 프로세스 누수).
- [x] **C-DEAD-X** (O-1/O-4/X-3): 래퍼·PotProgress 발행 중단. 제외: O-3 (배선 완료), O-4 필드 (tested — ctor+읽기 단언).

### 성과 (Phase 1 — 2026-10-08, 커밋 10개, 전량 1458 passed)

| 항목 | 커밋 | diff | 비고 |
|---|---|---|---|
| A-MIRRORS | 3f046c4 | +5/−24 | untrack済 확인, CI job 제거 |
| B-DEPS | dc6f4b8 | +11/−68 | W-3 철회 → dev 이전 |
| C-DEAD-CORE | 08cedfb | +7/−339 | W-10 제외 (충돌) |
| W-9 파서 이동 | 31031bb | +124/−118 | tests/helpers로 |
| C-DEAD-CTRL | 70c2c37 | +25/−71 | show_integrity_dialog 유지 |
| C-DEAD-PROV | 03de410 | +58/−279 | 제외 6건, 테스트 런타임 교체 1건 |
| C-DEAD-YT | e291fc6 | +80/−101 | Y-1 삭제 후 복원 |
| C-DEAD-PIPE | 7053b4a | +4/−67 | youtube_live 유지 |
| C-DEAD-UI | 82e4d2e | +16/−248 | header_bar + 문서 3종 |
| C-DEAD-WORK/X | 4bc33a6 | +12/−49 | terminate 유지 |

- 코드 순감: 약 −1020줄 (삭제 1364 − 추가 342, git 실측. 추가분은 테스트 이전·개정이 대부분).
- 제외된 보고서 항목: 15건 (전부 tested 계약 — 부록 G1 참조).
- 내 실수 3건 자정: `_on_progress`·`__init__` 범위 밖·데코레이터 잔류 (본문에 기록).

## Phase 2 — 단일 영역 단일화 (층 내부)

- [x] **U-EMIT** (D-5): 죽은 포맷터 2종 (`format_kv_line`·`format_analysis_counts`) 삭제. 제외: `emit_err`·`format_pick_menu` (tested), O-2 (gauge/english 테스트가 빌더 직접 호출), O-5 (전원 repo-wide 다호출 + §3-53 계약 docstring — 인라인 이득 0).
- [x] **U-HASH** (W-6 + X-2 + F-11): `manifest._sha256_file` 단일화 (`file_digest`) → payload가 import. 스트리밍 해시 제외.
- [x] **U-SPEED** (W-12 + D-6 + X-8 + G): `core.speed_window.format_speed` 단일화 (executor 의미 `M/s`). reset·99.9 클램프·음수 방어는 실측済 (이미 구현됨).
- [x] **U-ERR** (G-4): sha 파서 3벌 → `_parse_btbn_checksums` 단일화 (lstrip 공백 해소). 제외: D-2 전량 (38 문자열 호출처 + action allowlist 필터링이 살아있음 — 이중 아님), host 승격 2벌 (provisioning 파이프라인 vs bottle 폴백, 양쪽 live·tested).
- [x] **U-PROV-CHAIN** (F-7): `updater._exe_suffix` 중복본 삭제 (registry 본은 `os_platform` 위임). 제외: G-1 퍼사드 (bridge 4호출 + lock 소유 — 제거 시 결합 증가), `_emit` 4벌 (committer 최소·installer/planner 동일·executor 확장 — 병합 시 drift 위험, e2e 커버), `_safe_extract` (단일출처 위임 계약), pot_server `_kill` (파사드 재수출 — F-MIGRATE-PROV로) · `assign_to_job_object` (tested) · sync 쌍생 (live 패턴).
- [x] **U-CTRL-TABLE** (C-1/C-2): 제외 — C-1 4지선은 컴포넌트별 상이 로직 (순서 계약 포함, 표 강제 시 추상화 부채), C-2 핸들러 5종 본문 상이 (등록 5줄 표 순회는 이득 0). 살릴 것 없음. → F-HEAL-TABLE (Phase 4) 이관: 내부언어 통일 후 표 단일화.
- [x] **U-NOTE-GATE** (C-4/C-6): C-4 제외 (이미 단일식 — 보고서 1줄안은 prewarm 회귀). C-6 실행済 (ba2f08f): GateState 메서드화 — Qt-무의존 유지 확인 후 번복.
- [x] **U-CLIENT** (K-19 + K-17): playlist 인라인 + `_apply_client_opts` tombstone 삭제 (b189284). live 크래시 (`forced=None` TypeError) 수리. 대체 장치: 저장소 전역 AST 금기 테스트 + f3 출력 계약.
- [x] **U-HIST** (D-7): 제외 — main shutdown 직접 기록 + dispatcher 실패 기록은 의도적 우회 (버스 사망 시 기록 경로). 단일 진입 강제 시 종료 로그 상실.
- [x] **U-RESOLVE** (F-3/F-4/F-5): 제외 — F-3은 경로 SSOT가 `config.writable_base()` (`~/Library/Application Support/Minint`·`%LOCALAPPDATA%/Minint`)라 `os_platform` 수렴과 충돌, F-4는 tested verdict 경로, F-5는 live fetcher + live 단일 호출 (urlretrieve 교체 시 진행·재시도 의미 변경).
- [x] **U-PROBE-G** (G-10): ghcr 토큰 2벌 → registry 단일화. 제외: G-8 (macOS에서 Windows 분기 검증 불가 — 유보), G-11 (stdlib 지연 import 이동은 효과 0).
- [x] **U-YT-VERSION** (Y-6): 제외 — exe 버전 vs 패키지 버전은 서로 다른 산출물 (updater.py:100 주석 명시). 단일화 시 판정 합침.
- [x] **U-MEDIA** (K-1~K-7): 제외 — 전량 실측 반증. picker는 층위 API (호출자 존재), ID는 §3-57 준수済 (`base`는 retention 테스트가 유지 명령), bitrate는 단위 계약 상이, codec overlay는 기하 민감 상이, spans는 단일.
- [x] **U-THEME** (U-8/U-9): 제외 — U-8은 특정 불가 (팔레트 상수가 이미 단일출처, 87 hex는 정의+참조), U-9 프록시는 테스트 호환층 (fallback 주석 명시).
- [x] **U-STDLIB** (W-13~15/F-10/K-14~16/Y-8): 제외 (당장은) — 176곳·16파일 일괄 전환은 위험. → F-STDLIB (Phase 4) 이관: 파일 단위 점진 전환 + 양 OS 검증.

### 성과 (Phase 2 — 2026-10-08, 커밋 9개, 전량 1459 passed)

- 코드 순감: 약 −67줄 (삭제 279 − 추가 212, git 실측). Phase 1 (−1020)과 대비 —
  Phase 2는 삭제보다 단일화·번복·구조보장이라 순감이 작다. 늘어난 줄은 메서드화·금기 테스트 (좋은 줄).

| 항목 | 커밋 | 내용 |
|---|---|---|
| U-EMIT | 16132c1 | 포맷터 2종 삭제. O-2/O-5 제외 |
| U-HASH | 926c311 | file_digest 단일화 |
| U-SPEED | 0fb630b | format_speed 단일화 (core) |
| U-ERR | c6192d9 | sha 파서 단일화. D-2/host 제외 |
| U-PROV-CHAIN + U-PROBE-G | 5bdde2f, 4c8f6bf | exe_suffix 중복·ghcr 토큰 단일화 |
| U-CLIENT | ae19e7c | playlist 인라인 (amend 포함) |
| 제외 9건 | — | CTRL-TABLE·NOTE-GATE·HIST·RESOLVE·YT-VERSION·MEDIA·THEME·STDLIB (+CLIENT/HIST 일부) |

- Phase 2 교훈: "중복처럼 보이는 것" 중 live·tested·계약이 절반. 제외율이 곧 감사 품질.
- G10 추가 예정: 제외 사유 패턴 (단위 계약 상이·기하 민감·SSOT 충돌·검증 불가).

## Phase 3 — 횡단 단일화 (그래프 순서 준수)

- [x] **A-1** (`upgrade_done` Qt — X-BUS-2 잔여): 유지 (분업, 이중 아님). Qt `_on_upgrade_done`은 View 소유물만 다룬다
  (orchestrator `complete_repair`·`_deps_failed` 리셋·prewarm 순차 실행 — coord는 orchestrator를 import조차 안 함).
  버스로 이관하려면 Coordinator가 View 워커를 만져야 해서 Layer 역전. dedup 가드(`report_upgrade` 동일 summary 억제)는
  이중 보고의 방벽이라 유지 이유가 됨 — 장부 1회·View 동작 1회로 현재 정상.
- [x] **X-BUS** (O-3 → C-3/R-1): Qt→EventBus 흡수 10쌍 절단 (X-BUS-2, 커밋 6개 — 하단 성과표). 잔여 1쌍(`upgrade_done`)은 A-1에서 유지 결정.
  유지 (역할 분업, 버스 쌍둥이와 소비자 다름): `pot_finished`→Main pending 큐, `check_done`→게이트 개방+FIRST_RUN, `deps_failed`→수리 오케스트레이션, `pot_work_tick` (버스 대응 없음), `finished_signal` (내부 수명), `canceled/skip_changed` (생성자 인자 구독 — `.connect()` grep 맹점, G13).
  제외: D-3 (raw_log 로그 버스 × EventBus 제어 버스 합병 — §12-48이 분리를 명령. 당초 "§12-48 위반"이라 잘못 인용하고 제외했으나 근거가 정반대였음. 합병 금지는 맞고 인용이 틀렸으니 인용 정정).
- [x] **X-STATE** (C-7/X-7 → U-6/U-7/V-8): AppState Enum 단일 (str-Enum 동등성으로 무사 전환). U-6 제외 (SessionState는 다운로드 세션 — 도메인 상이).
- [x] **X-RETIRE** (C-5/U-4): 제외 — 양쪽 가드가 문맥별로 다름 (main 이중등록 방지 vs coord 더블 대응). 강제 단일화 시 한쪽 가드 상실 (§3-5 좀비 패턴 — 손대지 않음).
- [x] **X-CALLBACK** (R-3/P-2): 제외 — 어댑터는 서명·계층·빈도 상이 (워커 콜백 vs 틱 경로). kwargs 폴백 6줄 합병 시 pipeline↔workers 결합 + 틱 경로 간접화. 이득 15줄.
- [x] **F-MIGRATE-PROV** (F-2): 제외 — 파사드 폭이 테스트 계약 (`TestPotProviderFacade` 3종 + v38, 재수출 동일성 단언). 30개 중 23개 무사용이나 계약이 폭을 고정. (+ `_kill` 재수출 정리 — 사용처 0)
- [x] **X-CTX** (P-1): 동적 속성 10종 선언화. 제외: R-4 (리셋 지점 특정 불가 + 워치독 4이름은 역할 문서화), R-5 (finalize 직접 호출이 테스트 진입점 — 홉마다 소비자 상이).
- [x] **X-PATH-WD** (F-12/K-8/P-3): 제외 — `get_writable_base`는 ensure-makedirs 계약 포함 (config 순수 계산과 상이), live pacing loop는 timeout 워치독과 역할 상이.
- [x] **X-COOKIE** (D-COOKIE-KEY → T-3/R-6/Y-4): 키 결정 완료 (본가). 주입은 `_apply_cookie_opts` 단일済, 게이트 2곳은 단계 상이 (분류시 vs 다운로드시) — 유지.
- [x] **X-FMT** (D-FMT → T-4/Y-9/P-5/T-2): VOD `/b` 복원 완료. 확인済: `-S` 설정자 없음 (충돌 없음), rank는 표시 단계 vs selector는 선택 단계 (층 분리), 레코더는 `record_live_stream` 공유済.
- [x] **X-OVL** (Y-5): 확인済 — sys.path 조작은 `bootstrap` 단일 (committer는 self 값 사용). 작업 없음.
- [x] **X-CLS** (P-4): 제외 — string 사전선별 vs enum 항목분류, 단계 상이. 양쪽 tested.
- [x] **X-RND** (U-10/O-6/D-9/X-9/O-7): 제외 — 전량 설계. 이중 투영이 아키텍처 (§1), 슬롯 dict는 뷰 분리, PulseBar는 tested 단일 경로, 조립기는 ProgressBar 단일済.
- [x] **X-DISP** (T-1/T-6): 지연 포워더 3종 → 최상단 import (순환 없음 실측). 제외: T-1 테이블/if 이중 (2차원 분기 불가피, BUG-20 문서화).
- [x] **X-ERR** (T-7): 하트비트 상수 2벌 동등 테스트로 고정 (값 동일, 순환 import 회피). 래퍼는 error/skip 상이 — 유지.
- [x] **X-NAME** (T-8): 제외 — YouTube는 yt-dlp 템플릿, 치지직은 API 메타 수동 조립 (원천 상이, 계약만 공유).
- [x] **X-RUN** (Y-3): live 진입을 runner로 단일화 (inprocess 우선+subprocess 폴백 공유).
- [x] **X-CODEC** (V-4): 제외 — overlay video 정규화는 short_codec과 기본값·절단 상이 (기하 민감). audio는 위임済.
- [x] **X-SAN** (D-8/X-10): 확인済 — `_sanitize` 정의 1곳 (충돌 없음). 개명 불필요.

### 성과 (Phase 3 — 2026-10-08, 커밋 9개 + 문서 2개, 전량 1463 passed)

| 항목 | 커밋 | 내용 |
|---|---|---|
| X-BUS (1차) | 9806a85 | Qt 직결 제거 (main 3곳). updater 4중주 유지 판단은 성급했음 — 버스 대응 미확인 |
| X-CTX | 79a6aed | ctx 동적 속성 선언화 |
| X-DISP/X-RUN/X-ERR | ac698fc | runner 단일화·포워더 import·상수 동등 |
| X-STATE | 72271ff | AppState Enum 단일 |
| X-BUS-2 #1-3 | 1a71705 | controller 분석 릴레이 3종 삭제 (프로덕션 구독자 0) |
| X-BUS-2 #4-5 | 5097f6d | POT `missing_detected`/`pot_status_changed` 삭제 |
| X-BUS-2 #6/#8/#9 | 67233c2 | coord `ready_emitted`/`ui_unlocked`/`pot_status_changed` 삭제 |
| X-BUS-2 #7 | a6a5fa5 | `stale_found` 삭제 (무발행 — D-ORPHAN이 버스 이관済) |
| X-BUS-2 #10 | da92353 | `analyzing_changed` 삭제. `canceled/skip_changed`은 생성자 인자 구독이라 생존 |
| B2 배선 | b17f18e | `log_clicked` 구독자 연결 (emit만 있고 배선 없던 반쪽 기능) |
| 확인済 5건 | — | X-FMT·X-OVL·X-SAN (+X-COOKIE 키) — 작업 없음 |
| 제외 10건 | — | RETIRE·CALLBACK·PATH-WD·NAME·CLS·RND·CODEC (+CTX/R-4·R-5·F-MIGRATE·YT transmissive) |

- Phase 3 교훈: 횡단 항목은 절반이 "이미 됐거나 설계" — 확인 자체가 성과. 무리한 단일화가 아키텍처(§1 이중투영·§12-48 분리)를 깰 뻔한 곳 3곳 (D-3·RND·CLS).
- X-BUS-2 교훈: "구독자 0" 판정을 `.connect()` grep으로만 내리면 인자 전달 구독을 놓친다 (G13). 버스 대응 확인 없이 "버스 무대응"이라 적지 않는다 (9806a85 성급 판단).
- 절단 중 수정한 가짜 테스트 4건: 유기-끊김 미검증 (`test_abandon_analysis_disconnects_activity` — 이제 버스 관측으로 실제 검증), 자기신호 자작 (`test_pot_worker_missing_detected_signal_emitted` — 감지 결과 직접 검증), 소스 grep (`test_coordinator.py:255,260` — G4 위반 잔류), 음의 단언만 (`test_deps_error_keeps_input_locked` — 양의 계약 `test_ready_unlocks_input_via_bus` 추가).
- X-BUS-2 회귀 (2026-10-08 당일 수리): 분석 릴레이 제거 후 "analyzing..." 영구 정지. 원인 race —
  버스 결과(브릿지 2홉)가 finished(1홉)보다 항상 늦어 `_on_analyzer_finished`가 analyzing을 먼저 닫고
  늦은 결과가 유령 폐기됐다. 릴레이 시절엔 빠른 경로가 먼저 처리해서 가려져 있었음.
  수리: 자연 종료는 참조만 해제, 상태 전이는 결과/에러 핸들러 단독 소유 (둘 다 없으면 워치독이 backstop).

## Phase 4 — 후속 (설계 필요)

- [x] **F-ENUM** (G-12/K-10): 제외 — 5 enum은 중복이 아니라 도메인별 판정 어휘 (수리 수명주기·디스크 사실·의존성 상태·게이트 판정·POT 모드).
  값 겹침(ready/healthy)은 문자열 우연 — 합치면 verdict.py ADR-018 위반 (판정 어휘 오염). G10 "단위 계약 상이" 패턴.
  K-10 후반 PotState 단일화는 이미 완료. 보고서 interim 지시(SSOT 표기)는 2줄로 이행 (2d2e2cf).
- [x] **F-EMIT-FACTORY** (D-1/W-5): 제외 — 단일 팩토리는 이미 존재한다 (`LogEvent` 자체).
  7 빌더는 각자 한 줄짜리 기본값 커링 (stage DL 고정·FAIL 고정 등)이라 합치면 15-param kwargs 수프 1개가
  65 호출처 재작성을 요구한다. 삭제가 아니라 추가다. 빌더별 시그니처가 곧 호출 계약 (C-4 "이미 단일식" 패턴).
- [x] **F-ERR-MIGRATE** (D-2 이관): 제외 — typed 이전은 구조적으로 완료済.
  finalizer가 `(url, AnalysisError)`를 TypeError로 강제하고, 모든 DL 문자열은 경계에서 `classify()`로 분류된다.
  잔여 `str(ex)`는 classify 입력(그게 classify의 존재 이유)과 표시용 detail이지 판정식이 아니다.
  38 호출처 중 판정에 문자열을 쓰는 곳 0건 (URL·코덱 매칭은 외부 데이터 판별 — 영역 밖).
- [x] **F-HEAL-TABLE** (C-1 이관): 제외 — 전제 미충족 (U-CTRL-TABLE 판단 유지).
  4지선(node/ytdlp/bgutil/ffmpeg)은 수급 함수·슬롯 ID·실패 문구·ffmpeg enum 특칙까지 전부 상이.
  표로 옮기면 람다 4행 + 조건 분기가 그대로 들어가 읽기만 나빠진다. 내부언어 통일이 먼저라 했지만
  provisioning 파이프라인은 컴포넌트별 상이 로직 그대로 — 전제 불성립.
- [x] **F-STDLIB** (U-STDLIB 이관): 유보 — macOS에서 Windows 경로 검증 불가 (G-8과 동일 사유, G10 "검증 불가" 패턴).
  os.path 20파일은 양 OS에서 동작 중이고, pathlib 전환 이득(가독성)보다 경로 의미 변경 리스크가 크다.
  조건: Windows 실기 + 파일 단위 (빅뱅 금지 유지). 제외가 아니라 유보 — 정당한 현대화라 언젠가는 한다.
- [ ] God-object 분할은 범위 밖 — 기록만 (구조 작업).

---

## 검증 명령어 (단계별)

```bash
# 항목 착수 전 (삭제 필수)
grep -rn "<심볼>" minint/ main.py scripts/ tests/  # 보고서 §5 참조

# 단계 완료 후
uv run pytest tests/ -q
uv run ruff check
uv run python scripts/sync_mirrors.py --check  # Phase 1 후
```

---

## 부록. 보고서→todo 전수 매핑 (130건, 중복은 대표 작업에 병기)

### W (전수 20)

| # | todo | # | todo |
|---|---|---|---|
| W-1 | A-MIRRORS | W-11 | C-DEAD-CORE |
| W-2/W-3 | B-DEPS | W-12 | U-SPEED |
| W-4 | C-DEAD-CORE (=K-11) | W-13~15 | U-STDLIB |
| W-5 | F-EMIT-FACTORY | W-16 | C-DEAD-CORE (=D-4) |
| W-6 | U-HASH | W-17 | C-DEAD-CORE (=K-13) |
| W-7 | U-PROV-CHAIN | W-18 | C-DEAD-CTRL (=C-8) |
| W-8 | U-PROV-CHAIN (G-5도) | W-19 | C-DEAD-CORE (=K-12) |
| W-9 | C-DEAD-CORE | W-20 | C-DEAD-PIPE |

### C (control 12)

| # | todo | # | todo |
|---|---|---|---|
| C-1/C-2 | U-CTRL-TABLE | C-7 | X-STATE |
| C-3 | X-BUS | C-8 | C-DEAD-CTRL (=W-18) |
| C-4/C-6 | U-NOTE-GATE | C-9/C-10/C-12 | C-DEAD-CTRL |
| C-5 | X-RETIRE | C-11 | C-DEAD-CTRL |

### K (core 20)

| # | todo | # | todo |
|---|---|---|---|
| K-1~K-7 | U-MEDIA | K-14~K-16 | U-STDLIB |
| K-8 | X-PATH-WD | K-17~K-20 | U-CLIENT |
| K-9 | X-BUS (O-3) | K-11/K-12/K-13 | C-DEAD-CORE |
| K-10 | F-ENUM | | |

### D (diagnostics 11)

| # | todo | # | todo |
|---|---|---|---|
| D-1 | F-EMIT-FACTORY | D-7 | U-HIST |
| D-2 | U-ERR | D-8 | X-SAN |
| D-3 | X-BUS | D-9 | X-RND |
| D-4 | C-DEAD-CORE (=W-16) | D-10 | C-DEAD-CORE |
| D-5 | U-EMIT | D-11 | U-STDLIB |
| D-6 | U-SPEED | | |

### X (횡단 10)

| # | todo | # | todo |
|---|---|---|---|
| X-1/X-2 | U-HASH | X-6 | C-DEAD-CTRL |
| X-3 | C-DEAD-X | X-7 | X-STATE |
| X-4 | X-BUS (O-3) | X-8 | U-SPEED |
| X-5 | X-BUS | X-9 | X-RND |
| | | X-10 | X-SAN |

### F (infra 13)

| # | todo | # | todo |
|---|---|---|---|
| F-1/F-9 | C-DEAD-PROV | F-10 | U-STDLIB |
| F-8/F-13 | 제외 (tested) | | |
| F-2 | F-MIGRATE-PROV | F-11 | U-HASH |
| F-7 | U-PROV-CHAIN | | |
| F-3/F-4/F-5 | U-RESOLVE | F-12 | X-PATH-WD |
| F-6 | X-CALLBACK (F-6도) | | |

F-6은 X-CALLBACK에 포함 (orchestrator 판정 단일화).

### G (provisioning 13)

| # | todo | # | todo |
|---|---|---|---|
| G-1/G-3/G-13 | U-PROV-CHAIN | G-7 | 제외 (tested) |
| G-2/G-5 | C-DEAD-PROV | G-8/G-10/G-11 | U-PROBE-G |
| G-6 | 제외 (tested, UPDATE 분기) | | |
| G-4 | U-ERR | G-12 | F-ENUM |
| | | G-9 | U-HASH (file_digest) |

### H/Y (ytdlp 10)

| # | todo | # | todo |
|---|---|---|---|
| Y-1/Y-2/Y-7/Y-10 | C-DEAD-YT | Y-6 | U-YT-VERSION |
| Y-3 | X-RUN | Y-8 | U-STDLIB |
| Y-4 | X-COOKIE | Y-9 | X-FMT |
| Y-5 | X-OVL | | |

### I/P (pipeline 9)

| # | todo | # | todo |
|---|---|---|---|
| P-1/P-8 | X-CTX | P-5 | X-FMT |
| P-2/P-6 | X-CALLBACK | P-7/P-9 | C-DEAD-PIPE |
| P-3 | X-PATH-WD | P-4 | X-CLS |

### J/T (downloader 8)

| # | todo | # | todo |
|---|---|---|---|
| T-1/T-6 | X-DISP | T-5 | C-DEAD-PIPE |
| T-2 | X-FMT | T-7 | X-ERR |
| T-3 | X-COOKIE | T-8 | X-NAME |
| T-4 | X-FMT | | |

### L/U (ui 10)

| # | todo | # | todo |
|---|---|---|---|
| U-1/U-2/U-3 | C-DEAD-UI | U-7 | X-STATE |
| U-4 | X-RETIRE | U-8/U-9 | U-THEME |
| U-5 | X-RND | U-10 | X-RND |
| U-6 | X-STATE | | |

### M/V (components·dialogs 10)

| # | todo | # | todo |
|---|---|---|---|
| V-1/V-7 | C-DEAD-UI | V-6 | C-DEAD-UI |
| V-2 | C-DEAD-UI (=U-2) | V-8 | X-STATE |
| V-3 | C-DEAD-UI | V-9/V-10 | 유지 (작업 없음) |
| V-4 | X-CODEC | V-5 | C-DEAD-UI |

### N/R (workers 8)

| # | todo | # | todo |
|---|---|---|---|
| R-1 | X-BUS | R-5 | X-CTX |
| R-2/R-3 | X-CALLBACK | R-6 | X-COOKIE |
| R-4 | X-CTX | R-7/R-8 | C-DEAD-WORK |

### O (스킵 재심 7)

| # | todo | # | todo |
|---|---|---|---|
| O-1 | C-DEAD-X | O-5 | 제외 (U-EMIT) |
| O-2 | 제외 (U-EMIT) | O-6 | X-RND |
| O-3 | X-BUS | O-7 | X-RND |
| O-4 | C-DEAD-X | | |

---

## 부록. Guardrail 후보 — 스위프 실측에서 발굴 (2026-10-08~)

> 목적: 스위프 중 발견된 회귀 방지 규칙 후보를 모아, 추후 `docs/guides/DEVELOPMENT_GUARDRAILS.md`
> 불변식 / 하지말것 항목으로 승격한다. 회귀 방지는 **테스트 + 문서화된 계약·정책**으로만 한다.
> 상태: `후보` (실측됨, 미승격) / `승격` (가드레일에 반영됨).
> 추가 원칙: 후보 추가는 실측 1건당 1항. 근거 없는 일반론 금지.

### G1. 테스트가 단언하는 심볼은 dead-code 삭제 대상에서 제외 (후보)

- 실측: `cli_raw`·`_cli_base`(test_v38_contracts·test_download_pipeline),
  `_resolve_btbn_ffmpeg`·`_ensure_ffmpeg_macos`(ffmpeg 계약 3종),
  `extract_video_id`(test_po_client), `read_server_log_tail`(test_pot_server_timeout),
  `build/save_manifest`(test_payload_manifest), UPDATE 분기(test_startup_state_resolver),
  G-7 API군(provisioning exclusion·stdlib·history·e2e),
  `_is_progress`·`_emit_progress`(logger bridge 5종), `orchestrator.run`(e2e).
  보고서가 "운영 호출 0"이라 삭제 지정했으나 전부 tested 계약이었음 (C-DEAD-CORE·C-DEAD-PROV·C-DEAD-YT).
- 승격안 (불변식): "삭제 전 `tests/` 호출자를 포함해 전수 grep한다. 테스트가 직접
  단언하면 삭제가 아니라 계약 유지다. 기대값 변경은 TESTING_GUIDE 원칙 9로만."
- [선례 — 존재 단언을 부재 단언으로 뒤집기] `_RETRY_CLIENTS == []` 핀이 삭제를
  막으면서 "폐기"를 주장하는 모순 → `not hasattr` 단언으로 뒤집고 상수 삭제
  (be60ebe). 부활 방지는 강화됨 (이름 금기 + `test_no_client_chain_symbol` 코드 스캔).
  원칙: "폐기를 기록할 때는 존재가 아니라 부재를 단언한다. 빈 껍데기 상수를
  테스트 핑계로 남기지 않는다."

### G2. Qt+버스 이중 발행은 쌍별 원자 스왑으로만 제거 (후보, D-QT-SAFETY와 동일)

- 실측: 고아 3종 전부 Qt+버스 동일 사건 이중 발행 (updater.py:250-254,
  pot_coordinator.py:663-667/709-717, startup_coordinator.py:415-421).
  단순 구독 추가는 TUI 중복 2줄. `report_ready` 폴백 경로는 버스 발행 자체가 없었음.
- 승격안 (하지말것): "버스 구독 추가와 Qt 구독 제거를 다른 커밋에 나누지 않는다.
  발행 없는 경로에 구독만 붙이지 않는다."
- 회귀 테스트: `test_event_bus.py` Task 6.2, `test_coordinator.py` TestPotStatusBusWiring.

### G3. 호출자 탐색은 `tests/`를 포함한다 (후보)

- 실측: `installer._on_progress`를 `minint/`에서만 찾아 1줄 위임이라 삭제 →
  `test_progress_integration.py:163`이 직접 호출 중이라 2건 실패 후 복원 (C-DEAD-PROV).
- 승격안 (원칙): "보고서 §5 grep 범위에 `tests/`를 항상 포함한다. 테스트 호출자는
  살아있는 호출자다."
- [추가 — 모듈 삭제 시] 모듈 파일 삭제 커밋은 `sync_mirrors.py` 실행 후 pytest
  (고아 미러가 `test_repo_mirrors_are_clean`을 깨뜨린다). 실패 상태 커밋 금지.

### G4. 죽은 코드의 소스-grep 테스트는 런타임 테스트로 교체 (후보)

- 실측: `test_download_reports_progress_bytes`가 `_download` 존재를 `read_text`로
  단언 (TESTING_GUIDE 원칙 2 위반 패턴). 삭제 후 실패 → 로컬 HTTP 실측으로 교체.
- 승격안 (하지말것): "`Path(...).read_text()` 매칭으로 존재를 단언하지 않는다.
  의도가 '동작 보장'이면 동작을 실행한다."

### G5. 설정 키 가문은 주입자와 판정자가 같은 키를 읽는다 (후보)

- 실측: 쿠키 주입(`_apply_cookie_opts`)은 본가 키, 게이트(`_has_configured_cookies`)는
  분가 키를 읽어 설정된 쿠키를 "없음"으로 탈락 (D-COOKIE-KEY, 8abb4ab).
- 승격안 (불변식): "게이트 조건에 쓰는 설정 키는 주입 헬퍼와 동일한 키다.
  키 추가 시 주입·게이트·기본값·UI를 같은 커밋에."
- 회귀 테스트: 게이트 단언 테스트 (추가 예정 — 현재 없음, 후보 상태).

### G6. `/b` 폴백 정책은 경로별로 선언한다 (후보, D-FMT와 동일)

- 실측: VOD 제거 vs 라이브 유지가 "정반대"가 아니라 경로별 최적해.
  치지직은 셀렉터 미사용이라 무관. PO 실패 360p SABR은 고지된 degraded 수신.
- 승격안 (정책): "VOD 기본 `bv*+ba/b`, 라이브 `bv*+ba/b`. 변경 시 D-FMT 재결정."
- 회귀 테스트: `test_defect1_tv_fallback.py::TestFormatSelector`.

### G7. MCP 파일럿은 dev 인프라로 보존한다 (후보, B-DEPS와 동일)

- 실측: 앱 훅(`main_window.py:2744`) + FastMCP 서버 9툴. [v4.0.0][6] 영구보존 결정과
  보고서 W-3 삭제 지정이 충돌 → dev 그룹 이전으로 해결 (dc6f4b8).
- 승격안 (정책): "`scripts/qt_pilot_server.py` + fastmcp/mcp dev 그룹은 삭제 금지.
  이유: GUI 자동화 유일 경로."
- 회귀 테스트: `uv lock --check` + fastmcp import 확인.

### G8. `mirrors/`는 추적하지 않는다 (후보, A-MIRRORS와 동일)

- 실측: 이미 untrack+ignore済. `--check` CI 게이트는 fresh runner에서 항상 실패하므로 제거.
  Drive 동기화는 파일시스템 읽기라 무관.
- 승격안 (정책): "`mirrors/` 커밋 금지. 로컬 산출물은 `sync_mirrors.py` 재생성."
- 회귀 테스트: `test_sync_mirrors_orphans.py` (tmp 격리 + 미생성 스킵).

### G9. Phase 2-4 충돌 예정 테스트 감시 목록 (후보)

- 건전한 핀이지만 향후 단일화와 충돌 예정 — 착수 시 기대값 갱신 대상 (삭제·스킵 금지):
  - `test_module_exists` (hasattr download/extract_cookies) ↔ X-RUN 진입 단일화
  - emit 계약군 (emit-once·`test_single_emit_contracts`) ↔ U-EMIT 팩토리 (F-EMIT-FACTORY)
  - `summarize_env_versions` 5-tuple ↔ U-ERR 어휘 통일
  - 게이지 순서군 (`test_gauge_order_single`·bar spans) ↔ X-RND 렌더 단일화
- 원칙: "충돌 시 테스트를 우회하지 않고 새 계약에 맞게 갱신한다 (TESTING_GUIDE 원칙 9).
  목록에 없는 테스트가 깨지면 스위프 가정 오류 — 중단하고 실측한다."

### G10. 제외 사유 패턴집 — "중복처럼 보이는 것" 판별표 (후보, Phase 2 실측)

> 제외는 실패가 아니라 감사 결과다. 동일 패턴이 Phase 3-4에 나오면 이 표로 1차 판정한다.
> 단, 제외 판단이 뒤집히면 즉시 번복한다 (C-6·K-17 선례 — tombstone 행은 철회됨).

| 패턴 | 예시 | 판정 |
|---|---|---|
| 단위 계약 상이 | bitrate kbps vs bps, sha raise vs None | 제외 (합치면 의미 변경) |
| 기하·폭 민감 | overlay codec 위임, 8폭 속도 | 제외 (테스트+시각 회귀) |
| SSOT 충돌 | F-3 경로 (config §2), Y-6 exe vs 패키지 | 제외 (가드레일 우선) |
| 검증 불가 | G-8 Windows 분기, 16파일 경로 일괄 | 제외·유보 (실기 확인 전까지) |
| 의도적 tombstone | ~~`_apply_client_opts` 0호출 테스트~~ (철회 — Q5 구조 해법으로 대체) | 구조 보장으로 대체 (G11) |
| 이미 해소済 | C-4 단일식, §3-56 reset·클램프 | 완료 표시 (재작업 금지) |
| 층위 API | picker lines/table/block | 제외 (호출자 존재) |

### G11. 순정 위임 구조 보장 방법론 (후보, Q5 실측)

> "호출하지 마" 주석 + 0호출 테스트는 깨지기 쉬운 규율이다 (live 크래시 실측:
> live_recorder가 2-param no-op에 `forced=None` 전달 → YouTube 라이브 전멸).
> 구조로 막는다:

1. **저장소 전역 AST 금기 테스트** (`test_no_client_guess_repo_wide`):
   `player_client(s)`·`client_chain`·`forced_client`·구 체인명이 실행 코드에 있으면 실패.
   주석·문자열은 허용. tombstone보다 강력 — 이름 자체가 부활 불가.
2. **출력 계약 테스트** (`test_no_client_guessing_keys`, f3): 최종 opts에
   `player_client` 키 부재 단언. 진입 경로가 바뀌어도 최종 산출물이 보장된다.
3. **tombstone 삭제**: 1+2가 있으면 no-op 헬퍼·거짓 주석("계약 테스트가 단언한다")은
   제거. 거짓말하는 주석이 진짜 버그(`forced` TypeError)를 숨겼다.
- 승격안 (불변식): "금지 사항은 주석이 아니라 테스트로 막는다. tombstone은
  구조 보장(test 2층)이 있을 때만 삭제한다."

### G12. frozen 배포는 --onedir (결정 기록, 라이센스 관련)

- `onefile` 72MB 매실행 전개 (ADR-015 11.7초) + 번들 라이센스 문제를 `--onedir`로 해소.
- 영향: frozen 경로 레이아웃 전제 (`_MEIPASS` 미사용은 유지). 수급·검증 경로는
  `writable_base()` 기준이라 무관. F-3·U-RESOLVE 재개 시 onedir 레이아웃 기준으로 설계.
- 회귀 테스트: `test_build_spec_contract.py` (번들 명세 계약).

### G13. "구독자 0" 판정은 `.connect()` grep으로만 내리지 않는다 (후보, X-BUS-2 실측)

- 실측: `canceled_changed`/`skip_changed`가 `.connect()` 구독자 0으로 보여 삭제 후보에 올랐으나,
  실제 소비자는 `spawn_worker`의 **생성자 인자 전달** (`controller.py:272-273` → DownloadWorker가 내부에서 connect).
  지웠으면 ESC 즉시 무반응 (과거 사고: property 스냅샷이 취소 플래그를 못 봄).
  같은 맹점으로 `analyze_activity` 릴레이 emit 0건을 "죽음"으로 오판할 뻔했음 (실상은 워커→릴레이→버스의 살아있는 다리).
- 승격안 (원칙): "신호 삭제 전 ① 정의·emit·`.connect()`·**인자 전달(`signal=`/`_signal` 인자)** 전수 grep,
  ② 삭제 후 해당 경로의 런타임 테스트 존재 확인. 둘 중 하나라도 걸리면 삭제 금지."
- 회귀 테스트: `test_cancel_signal_reaches_download_worker_live_state` (인자 구독 경로 고정 —
  `.connect()` grep으로 안 보이는 경로라 테스트가 유일한 방벽).
- G1·G3의 상위: G1(테스트 단언)=G3(테스트 호출자 포함)에 이어 세 번째 맹점. 셋을 묶어
  "삭제 전 전수 grep 범위 = `minint/` + `main.py` + `scripts/` + `tests/` + 인자 전달"로 승격 권장.

| 패턴 | 예시 | 판정 |
|---|---|---|
| 단위 계약 상이 | bitrate kbps vs bps, sha raise vs None | 제외 (합치면 의미 변경) |
| 기하·폭 민감 | overlay codec 위임, 8폭 속도 | 제외 (테스트+시각 회귀) |
| SSOT 충돌 | F-3 경로 (config §2), Y-6 exe vs 패키지 | 제외 (가드레일 우선) |
| 검증 불가 | G-8 Windows 분기, 16파일 경로 일괄 | 제외·유보 (실기 확인 전까지) |
| 의도적 tombstone | `_apply_client_opts` 0호출 테스트 | 제외 (회귀 방지 장치) |
| 이미 해소済 | C-4 단일식, §3-56 reset·클램프 | 완료 표시 (재작업 금지) |
| 층위 API | picker lines/table/block | 제외 (호출자 존재) |
