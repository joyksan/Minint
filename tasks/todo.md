# TODO — 과잉공학 제거 (보고서 기반 실행본)

> 원천: `tasks/reports/20261008_OVERENGINEERING_AUDIT_REPORT.md` (14건 통합, 약 130건)
> 구 todo는 `tasks/archive/[v4.0.0]todo_legacy_20261008.md`로 이동.
> 감사: 2026-10-08 실측 대조 (보고서 대체로 真, 조건부 수용은 조건 명시 — 본 문서가 조건 SSOT).
> 원칙: 항목 착수 전 보고서 §5 grep으로 참조 0건 재확인 → 수정 → `pytest` + `ruff` → 커밋.
> 공통 검증: `uv run pytest tests/ -q` + `uv run ruff check`
> 원자성: 1 Task = 1 커밋 (`design_philosophy.md` §6.1). `C-DEAD-*` 묶음은 커밋 단위로 분할.
> 문서 동기화: 코드 변경 시 관련 docs/ (가드레일·LOGGING_POLICY·event_bus_map·TESTING_GUIDE) 같은 커밋에 갱신.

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
| O-2/O-5 인라인 | 없음 (U-EMIT 내) | 각 단일 호출처로 직접 인라인. D-1 팩토리 작업은 F-EMIT-FACTORY (Phase 4)로 이동 |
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
- [ ] **D-APPSTATE**: Enum 단일 (결정됨, 기록만).
- [x] **D-POLICY-TOOLLOG**: `LOGGING_POLICY.md` §6 (외부툴 래퍼 강제) 개정 or `tool_log` 부활 중 택1. → **결정: §6 삭제** (240bc58 후속). `C-DEAD-CORE` tool_log 삭제 게이트 해제.
- [ ] **D-QT-SAFETY**: X-BUS 쌍별 스레드 안전 판정 (묶음 금지). Qt 구독자 전원 버스 커버 확인 → Qt만 제거. `event_bus_map.md` §3 같은 커밋에 갱신.

## Phase 1 — 무의존 삭제 (순서 무관, 테스트 수정 포함)

- [x] **A-MIRRORS** (W-1): `mirrors/` untrack + `.gitignore` (선행 세션에서 이미 untrack済 — 실측 0 tracked. 당 세션: CI Mirrors job 제거 + TESTING_GUIDE 갱신). 검증: Mirrors job 삭제, orphans 테스트 9 passed.
- [x] **B-DEPS** (W-2/W-3 수정): httpx·dotenv 삭제 (전수 무사용). fastmcp·mcp는 dev 그룹으로 이동 — MCP 파일럿(`main_window.py:2744` 훅 + `qt_pilot_server.py` 9툴) live dev 인프라라 W-3 철회 ([v4.0.0][6] 영구보존 결정과 일치). `qt_pilot_server.py` 유지, THIRDPARTY 갱신. 검증: `uv lock --check` 통과.
- [x] **C-DEAD-CORE** (W-4/W-19/W-17/W-16/W-11): tool_log·time_helper·getters·ProgressManager(`_format_eta` 포함)·countdown 삭제 (W-10 cli_raw 제외 — `test_v38_contracts`·pipeline에서 직접 단언하는 tested 계약. W-9 파서는 별도 이동). `tests/test_tool_log.py`는 tool_log 전용 2건만 제거.
- [x] **C-DEAD-CTRL** (C-8/C-9/C-10/C-11/C-12): 심·별칭 2개·kwarg·getter·snapshot 삭제 (C-11 `show_integrity_dialog` 제외 — control→view 경계라 유지. `_default_emit`만 인라인). 테스트 5파일 `pot_coordinator`로 이전.
- [x] **C-DEAD-PROV** (F-1/F-9/G-2/G-5): 업그레이드 사슬·레지스트리 죽음 4건·`_emit_via_log` 중복본·브리지 죽음 4건 삭제. 제외: F-8 cli_raw·F-9 `_resolve_btbn_ffmpeg`·`_ensure_ffmpeg_macos`·F-13 (`watchdog` accessor만 삭제)·G-6 UPDATE 분기 (유일 운영 호출자 versions 미전달이나 테스트가 분기 직접 커버 — tested 계약 유지)·G-7 (전량 tested — installer `_on_progress` 위임 1줄만 삭제 후 테스트 호출 실측으로 복원).
- [ ] **C-DEAD-YT** (Y-1/Y-2/Y-7/Y-10): CLI 잔재 6건·probe 사슬·죽은 팩토리·가드 2건. Y-2 조건: `probe()` 본체 삭제 (삭제 승인 — 근거 아래). 동시: `inprocess.py:34-36` 독스트링 정리 + 가드레일 §1-29 "F12 진단용 보존" 문구 개정 + `tests/test_ytdlp_binary_only.py:1387,1429` 수정. `reset_cache`는 스크립트로 이동.
- [ ] **C-DEAD-PIPE** (P-7/T-5): 죽음 9+2건 + `youtube_live` 패스스루. 단, P-7 중 `StreamCapability.indeterminate` 제외 — `flatten.py:16` 실사용 (Track B 실측). P-7 나머지 건도 심볼별 재확인 (일괄 삭제 금지).
- [ ] **C-DEAD-UI** (U-1/U-2/U-3/V-1/V-3/V-5/V-6/V-7): 그림자 정의·레거시 메서드·테스트 전용·header 통째·래퍼·상수·countdown.
- [ ] **C-DEAD-WORK** (R-7/R-8): 미호출 3건·잔재 3건.
- [ ] **C-DEAD-X** (O-1/O-3-del/O-4/X-3): 래퍼·(삭제 선택 시) 고아·필드·PotProgress. O-3 배선 선택 시 해당 삭제 제외.

## Phase 2 — 단일 영역 단일화 (층 내부)

- [ ] **U-EMIT** (D-5 + O-2 + O-5): 죽은 포맷터 4종 (`emit_err`·`format_kv_line`·`format_pick_menu`·`format_analysis_counts`) 삭제 → 인라인 2건. D-1/W-5 팩토리 단일화는 제외 → F-EMIT-FACTORY (Phase 4). (第5종·`format_tree_item`은 착수 시 재확인 — 내부 1곳 사용 실측)
- [ ] **U-HASH** (W-6 + X-2 + F-11): 단일 헬퍼 → file_digest.
- [ ] **U-SPEED** (W-12 + D-6 + X-8 + G): executor 의미로 통일. §3-56 `speed_win.reset()` 호출 + 99.9 클램프 포함 (포맷 통일만으론 미완).
- [ ] **U-ERR** (D-2 + G-4): 오류 어휘·sha 파서·host 승격 단일화.
- [ ] **U-PROV-CHAIN** (G-1/G-3/G-13 + F-2/F-7): 1줄 위임·`_emit` 4벌·파사드·래퍼·1호출자 체인 정리. F-2 파사드분은 F-MIGRATE-PROV로.
- [ ] **U-CTRL-TABLE** (C-1/C-2): heal 4지선·버스 접착제 5개 표 단일화. heal 발화 순서 계약 (WARN→바→READY, event_bus_map §6) 유지.
- [ ] **U-NOTE-GATE** (C-4/C-6): `_note` 행렬 1줄 규칙·gate 함수 7개 메서드화.
- [ ] **U-CLIENT** (K-17/K-18/K-19/K-20): 위임 3종·파서 2벌·1함수 파일·위임 5건 정리. §3-9 `setdefault` 병합 의미 보존.
- [ ] **U-HIST** (D-7): history 우회 제거·`raw()` 단일 진입.
- [ ] **U-RESOLVE** (F-3/F-4/F-5): exe 리졸버·프로브 4벌·다운로드 4경로 단일화.
- [ ] **U-PROBE-G** (G-8/G-10/G-11): 플랫폼 분기·쿼리 조립·지연 import 정리. Windows 분기는 Windows 실기 확인 전까지 유보 (macOS 검증만으로 닫기 금지).
- [ ] **U-YT-VERSION** (Y-6): 버전 3중 판독 SSOT.
- [ ] **U-MEDIA** (K-1~K-7): picker·비트레이트·코덱·표엔진·기술자·ID 단일화.
- [ ] **U-THEME** (U-8/U-9): QSS 2벌·프록시 14개 정리.
- [ ] **U-STDLIB** (W-13~15/F-10/K-14~16/Y-8): pathlib·urlsplit·datetime 일괄.

## Phase 3 — 횡단 단일화 (그래프 순서 준수)

- [ ] **X-BUS** (O-3 → C-3/R-1/D-3): 고아 배선/삭제 → 이중발행 제거 → 버스 2층 단일화. D-QT-SAFETY 게이트, 쌍별 (묶음 금지), `event_bus_map.md` §3 같은 커밋에 갱신.
- [ ] **X-STATE** (C-7/X-7 → U-6/U-7/V-8): AppState Enum 단일 → 상태 3벌·문자열·튜플 정리. 승자 = `_display_id` (§3-57, base 접미사 제거 금지).
- [ ] **X-RETIRE** (C-5/U-4): 회수 3벌 단일 헬퍼.
- [ ] **X-CALLBACK** (R-3/P-2): 프로비전 콜백·폴트 어댑터 단일화.
- [ ] **F-MIGRATE-PROV** (F-2): `pot_provider_service` 파사드 → 리프 직접 import. caller 8곳 (`updater.py` 5곳, `planner.py:493,498`, `pot_coordinator.py:258`) 이전이 본체. 삭제 아님. 순서 무관.
- [ ] **X-CTX** (P-1/R-4/R-5): 컨텍스트 선언·리셋·완료 단일화.
- [ ] **X-PATH-WD** (F-12/K-8/P-3): 경로 SSOT·워치독 단일화.
- [ ] **X-COOKIE** (D-COOKIE-KEY → T-3/R-6/Y-4): 키 결정 → 주입 단일화.
- [ ] **X-FMT** (D-FMT → T-4/Y-9/P-5/T-2): VOD `/b` 복원 완료 (D-FMT b). 잔여: 경로별 계약 명시화 (VOD `/b` 있음·라이브 `/b` 있음 — 정반대 해소) + 포맷·레코더 중복 제거.
- [ ] **X-OVL** (Y-5): 오버레이 3벌 단일화.
- [ ] **X-CLS** (P-4): 분류 2벌 단일화.
- [ ] **X-RND** (U-10/O-6/D-9/X-9/O-7): 이중 렌더·슬롯·진행바·pulse 흡수. `test_queue_boundary_has_single_origin` DoD 포함 (§3-43/§3-52).
- [ ] **X-DISP** (T-1/T-6): dispatch 이중 진입·래퍼 5종 정리.
- [ ] **X-ERR** (T-7): 에러 래퍼·상수 2벌 단일화.
- [ ] **X-NAME** (T-8): 파일명 계약 2벌 단일화.
- [ ] **X-RUN** (Y-3): 이중 실행 진입 단일화.
- [ ] **X-CODEC** (V-4): 코덱 포크 위임 (hevc 드리프트 해소).
- [ ] **X-SAN** (D-8/X-10): sanitize 개명 (병합 금지).

## Phase 4 — 후속 (설계 필요)

- [ ] **F-ENUM** (G-12/K-10): 판정 enum 5벌 통일 (Phase 3 완료 후).
- [ ] **F-EMIT-FACTORY** (D-1/W-5): emit 5종 단일 팩토리. 살아있는 발행자 수십 곳 구조 변경이라 설계 필요 (Phase 3 완료 후).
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
| O-1 | C-DEAD-X | O-5 | U-EMIT |
| O-2 | U-EMIT | O-6 | X-RND |
| O-3 | X-BUS | O-7 | X-RND |
| O-4 | C-DEAD-X | | |
