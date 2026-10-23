<!-- markdownlint-disable MD024 -->

# CHANGELOG.md

Minint 의 버전별 주요 변경사항을 기록한다.

##

추가된 날짜 내림차순으로 작성한다.

### 2026-10-24 — v4.0.0 : 의존성 직렬 게이트 (feat · fix · docs)

#### 추가 (feat)

- **[Deps-21] 수급 진행·결과를 HUD 블록 하나로** (`e1c9a745`): 종전 HUD는 분석 heal 전용이었고 기동 첫수급·갱신 진행은 `deps_<name>` 슬롯으로 **꼬리**에 쌓였다 — 카드가 있는 런타임에서는 카드 아래로 밀려 진행이 보이지 않았다. 첫 진행 이벤트가 브랜드 헤더 아래 HUD를 시드하고, 완료 스탬프는 그 **위**에 컴포넌트당 1줄로 쌓이며, 배치 종료(`on_upgrade_done`)에 바만 사라진다.
- **[Deps-21] UNKNOWN 런타임 재확인** (`6631e3ad`): 최신 조회는 세션당 1회가 원칙이나, 조회 실패는 판정이 아니라 **판정 불가**다. `preflight_deps_check`가 UNKNOWN일 때 `start_update_check`를 1회 띄우고("update check unavailable — rechecking in background") 판정을 되찾는다. 다운로드 중이어도 미루지 않는다(수급은 in-flight 다운로드를 깨지 않는다).

#### 수정 (fix)

- **[Deps-21] nightly 옵션이 실제로 수급되게** (`0b5e9246`): `resolve`가 `spec.channel != channel`로 컴포넌트를 걸렀고 모든 스펙이 `channel="stable"`이었다 — nightly 요청은 **수급 0건**이었고 게이트는 빈 결과를 "할 일 없음"으로 읽어 열렸다. 채널을 **요청**으로 다룬다: `ComponentSpec.channel` 삭제, `nightly_dist_name` 신설(yt-dlp ↔ yt-dlp-nightly), 메모 키 `(name, 요청 채널)`, 기록 채널은 컴포넌트별 유효 채널. nightly→stable 복귀도 수급한다(nightly `2026.10.24.123456` > stable `2026.10.24`이라 `is_stale`이 False를 준다).
- **[Deps-21] ENTER 재시도가 실제로 수급을 다시 돈다** (`5ac6a9f8`): 종전 `retry_deps`는 에러 문구만 지우고 `toggle_download()`로 무결성 재검사만 돌았다 — 같은 지점에서 다시 막혀 아무것도 수급하지 않았고, 사용자는 "restart app" 안내만 반복해서 보았다. `reset_retry_budget()`이 자동 예산을 되돌리고 같은 워커 경로(`start_repair_provisioning`)로 재기동한다. 실패 문구 7곳과 누락 안내창이 "press ENTER to retry"를 말한다.
- **[Deps-21] 미해석 컴포넌트를 '최신'으로 오인하지 않는다** (`5b4df7d6`): `resolve`가 `(plans, unresolved)`를 돌려주고, 미해석은 `ProvisionResult(success=False)`가 된다 — "미러 없음"이 "최신"으로 통과하지 않는다.
- **[Deps-21] 오프라인을 '최신'으로 오인하지 않는다** (`246c3e37`): `outdated_packages`가 `(stale, unknown)`을 돌려주고 READY에 `(update check unavailable)` + 주황으로 고지한다. 판정 불가 ≠ 판정 실패 — 게이트는 열되 조용히 넘어가지 않는다.
- **[Deps-21] 수급 내역을 컴포넌트당 스탬프 1줄로** (`f76531d3`): `ProvisionPlan.previous_version`으로 `{comp} {prev} → {new}` / `{v} installed` / `{v} (reinstalled)`를 만든다. READY는 heal만 합성한다(갱신 내역은 이미 스탬프가 말한다).
- **[Deps-21] 갱신 판정을 게이트 공개 전으로** (`2f24de99`): `check_done`을 PyPI 대조 **뒤에** 발행하고 stale 목록을 실어 보낸다. 종전에는 로컬 감사만 끝나면 게이트가 열려, 갱신 대상이 있는 정상 기동에서도 `environment ready`가 수급 진행 바보다 앞섰다(F-01). `DepsChecked`도 실제 stale을 싣는다.
- **[Deps-21] Strict Serial Gateway** (`394509b4`): `can_emit_ready()`가 `upgrade_done`을 다시 요구한다 — **deps 정합 + 최신 버전 대조 + 수급 종료**가 모두 참일 때만 READY. v3.12.7의 "업그레이드는 READY와 무관" 결정을 뒤집는다. 수리와 갱신은 **한 워커**로 합쳐(`start_repair_provisioning(win, stale)`) 어느 한쪽이 끝난 순간 게이트가 열리는 경로를 없앴고, `_stale_updates`가 주·보조 경로의 중복 기동을 막는다. nightly 채널도 같은 게이트를 탄다(옵션 체크 시 nightly가 최신 기준).


#### 수정 (fix)

- **[Deps-21] 수리 착수 전 `update failed` 선발행** (`99100775`): deps 결손 기동에서 `report_upgrade(False)`가 수급 워커보다 먼저 실행돼 TUI가 실패를 선언한 뒤 `restoring`으로 되돌아갔다. 수리가 시작되면 종료 보고를 `on_upgrade_done`에 단독 위임하고, 시작하지 못한 경우(락·중복)에만 즉시 결론을 낸다.
- **[Deps-21] 런타임 자愈 예산 분리** (`c642158f`): 기동 수리를 한 번 거친 인스턴스는 `repair_attempted`가 True로 남아 다운로드 중 ffmpeg 결함을 영구 거부했다. `runtime_repair_attempted`를 신설해 예산을 분리 — ADR-026의 "기동당 1회" 상한과 실패 시 `FAILED_LOCK`은 유지.
- **[Deps-21] 첫 실행 EventBus `DepsFailed` 차단** (`7a439ae7`): Qt Signal에만 있던 `first_run` 가드가 버스 발행에는 없어, Coordinator 구독 경로로만 `deps fail` 경고가 샜다.
- **[Deps-21] 수급 후 in-process `yt_dlp` 캐시 무효화** (`a4457dc8`): `reset_cache`가 플래그만 뒤집어 `sys.modules`의 옛 모듈을 계속 돌려줬다. 하위 모듈까지 제거하고 `_refresh_overlay`가 커밋 직후 호출 — 재시작 없이 갱신 결과가 반영된다.
- **[Deps-21] PyPI 조회 상한 무효화** (`b0d7f07a`): `with ThreadPoolExecutor` 종료의 `shutdown(wait=True)`가 행(hang)한 조회를 기다려 0.6s 예산이 3.0s가 됐다. daemon 스레드 + `join(timeout+0.5)`로 상한을 강제 (기동 직렬화 대비).
- **라이브 취소가 앱을 SIGKILL하던 결함** (`0cdf2ad7`): `spawn_kwargs()`는 POSIX에서 세션을 분리하지 않는데 `kill_tree`가 무조건 `killpg(getpgid(자식))`을 호출해 **자기 프로세스 그룹**을 죽였다. `test_live_relay`가 2사이클 동안 "OOM"으로 오진된 원인이며, 제품에서는 라이브 녹화 중 ESC 취소 = 앱 자기 종료였다. 자식 pgid == 부모 pgid면 그룹 킬 금지 + `proc.kill()` 폴백, 라이브 녹화는 `daemon_spawn_kwargs()`로 전용 세션 부여. `test_live_relay` 7 passed / 2.18s (수리 전 SIGKILL).
- 테스트 4건 복구 (`90648077`): 절단된 스텁 2건(`test_no_orphan_when_all_current`·`test_verifier_never_touches_sys_path` — 본문이 `class` 직전에서 끊겨 단언이 0이었다), 무단언 인형극 2건(`test_history_is_bounded`·`test_finalizer_uses_analysiserror_code`).
- B023 9건 구조 분리 (`43e19da9`): `test_analysis_timeout`의 루프 본문을 `check()`로 — 지연 호출 시 마지막 반복 변수를 잡는 잠복 결함 제거.

#### 롤백 (revert)

- `53456d03` 무음 `pass` 일괄 "수리" → `aacc604e`: 486건 `logger.debug`를 71파일에 삽입했으나 그중 70개에 `logger`·`import logging`이 없어 **예외 처리 중 `NameError`** (34 failed / 412 errors). `minint/`에 로깅 핸들러 설정이 0건이라 stdlib `debug`는 어디에도 출력되지 않는 죽은 코드였고, `# noqa: S110` 893건이 거짓이 됐다(가드레일 §88). revert 후 동일 배치 484 passed.

#### 린트 (chore)

- ruff 22 → **0** (`43e19da9`): RUF059 8 · B023 9 · RUF015 2 · SIM103 1 · ISC004 1 · F841 1.

#### 문서 (docs)

- `tasks/reports/20261023_5AXIS_PHASE_V_REPORT.md` 신규 — 5축 100/84/71/100/88 (평균 88.6). 무음 `pass` 3스냅샷 재계수로 C-10 종결(미문서화 광역 0건), 인형극 테스트 전수조사(2,298 함수).
- `docs/guides/DEVELOPMENT_GUARDRAILS.md`: 97(killpg 자기 그룹 금지) · 98(일괄 변환 금지) 추가.
- 기준선 SSOT 정정: `TESTING_GUIDE`·`todo` 1471 → **2408 passed / 23 skipped / ruff 0**, todo §0 God-object 표 재실측(main_window 5289→2442).
- `tasks/reports/README.md`: 이전 편집이 남긴 heredoc 꼬리(`EOF`·git 명령 2줄) 제거 + Phase V 정본 등재.

### 2026-10-17 — v4.0.0 : 테스트 정합·P-1b·DOCS (fix · docs)

#### 수정 (fix)

- 피커 표 제자리 치환 시 `row_ids` 동반 갱신 — 미니 진행바로 행 수가 변해도 클릭 매핑이 stale해지지 않는다 (P-1b, `tests/test_multiblock_replace.py`).
- stale 테스트 정합: S-3 해시 게이트·이벤트 15종·G-4 delegate 경로·`_enrich_ctrl` 위임·ffprobe 해소·`reap_bgutil_orphans` 등 (테스트 20여 건).

#### 문서 (docs)

- `docs/architecture/ui_and_signal_map.md`: TUI 3폭(7/10/15px)·폴백 계약, 모델/뷰(QListView+`LogRowModel`+`LogStore`+`LogJournal`) append-only 현행화, 4줄 카드, U-5 표현 통일 결정 (§1.1-a·§2.1·§2.4·§2.5).
- `docs/guides/DEVELOPMENT_GUARDRAILS.md`: 106 — 역독(`block.text()` 비교) 금지 승격. 59·71 — 행 기하 소유자를 `LogRowModel`/`RowDelegate`로 갱신.

#### 아키텍처 (refactor)

- control→ui 역참조 3건 역전 (`8bb75a85`): coordinator가 `win` 주입점(`_refresh_task_card`·`_show_info_message`·`_all_targets_have_cards`)을 duck-typing으로 호출. `test_layering` green.
- `TuiTextDocumentLayout` 삭제 (`703765c5`) — Y-2c4 QListView 이관 후 참조 0 (273줄 + 테스트 231줄).

#### 빌드 (fix)

- `Minint.spec`·`scripts/bump_version.py`가 사라진 `minint.core.config` 대신 `minint.foundation.config`를 참조 — 매니페스트 발행·버전 범프 복구 (`bdb3e907`).

#### 후속 (2026-10-17 2차)

- core→infra 역참조 소거 (`9fc33b55`): `minint/core/cookies.py` → `minint/infra/ytdlp/cookies.py`. 실행(yt-dlp)은 L2가 소유 — 유보안(주입 6+곳 변경)보다 작은 diff. `test_layering::test_core_is_pure`로 재발 차단.
- 배치 L3 계약 정정 (`8d3e5859`): L3는 배치 **집계** pct·speed를 낸다 (bar-only는 entry picker 미니바 규칙) — 테스트를 코드에 맞춤.
- 테스트 누수 제거 (`ea87b0e8`): `test_toggle_skips_download_for_carded_targets`가 `add_task` 기본 `auto_start=True`로 **실 DownloadWorker**를 띄워 회수되지 않고 남았다 → 다음 테스트 중 워커 스레드의 yt-dlp 플러그인 import에서 GC가 돌아 SIGSEGV(exit 139). `auto_start=False` + `running_count==0` 가드. 16회 연속 clean.
- 세대 슬롯 계약 현행화 (`test_batch_bars_render_once_each_in_document`): 종전엔 fake self로 `_is_retired_slot`의 `_dl_epoch` 판정을 무력화해 은퇴 세대 틱까지 그렸다. 실 `MainWindow._render_concise` 경로로 쏘아 "은퇴 세대는 화면에 닿지 않음(R3 부활금지) · 라이브 세대는 1줄 · reflow 후 불변"을 검증.
- F12 서브라인 인덴트 계약 정정 (`24cfaebf`): 테스트가 34자를 하드코딩했으나 tag 폭(5+1+5+1+9=21)+3 = 24자이고, 타임스탬프 11자와 합쳐 1행 **본문 열**에 정렬한다. 상수 대신 정렬 불변식을 단언하도록 고쳐 tag 폭 변화에 견디게 했다 (주석 2곳도 정정).
- verify 실패 단일 발행 픽스처 (`1ba6fd6d`): S-3 fail-closed 도입 후 `expected_sha256=None` 플랜은 verify 분기 전에 `no sha256 source`로 마감돼 테스트가 엉뚱한 detail을 봤다 → 더미 해시를 넣어 실 verify 경로로 진입.
- 배치 재시도 대기 판정 (`f9df1a11`): 테스트가 L3에서 `─` 글리프를 찾았으나 U-4에서 empty 트랙도 `━`로 통일(형태 1종·색 2종) → 대기는 `_batch_bar`의 `role="warn"` + `pulse_step`으로만 읽힌다. 글리프 단언을 계약 단언으로 교체.
- AnalyzeWorker 대역 (`89336565`): `__new__`로 초기화를 건너뛰어 shiboken 베이스가 없었고, 수리 경로가 `heal_started.emit()`을 얻은 뒤 "Signal source has been deleted"로 죽었다 → 정식 생성자(`AnalyzeWorker(url, {}, deep=False)`).
- 순수성 가드 강화: `test_layering`이 core→{infra,control,pipeline,ui,workers} 정적 import **및** `importlib.import_module`/`__import__` 문자열 우회까지 검사. 리뷰가 지적한 "AST-only라 런타임 우회를 못 잡는다" 지적 해소. `scripts/sync_mirrors.py`에서 죽은 `minint.core.chzzk_client` 항목 1건 제거 (mirror 고아 1건 정리).

### 2026-10-16 — v4.0.0 : 카드 정책·헤더 정리·미니바 (feat · fix · policy)

#### 정책 (policy)

- 카드 우선: 헤더 토글은 카드 보유 타깃 기동 안 함, 카드 `>`·R이 유일 기동점 (`209d24f3`, `7cb7b251`).
- 재생▶ 스킵 / R 강제: ▶은 온전품만 스킵, R은 같은 카드에서 강제 재수신·덮어쓰기 (`93dd0838`, `1aed5d0b`, `5d0b813c`).
- 상단 Start·Format 버튼 삭제 — 카드 `>`·O가 담당. 헤더는 입력·분석 진입만 (`7ff67035`).
- F5 일시정지 키 삭제 — 카드 버튼이 유일 경로 (`8907f5e2`).

#### 기능 (feat)

- 엔트리 미니바: 배치 진행 10폭 bar-only 컬럼, absorb+틱(5% 버킷) 구동 (`67ab29c0`, `af0a3a86`).
- HAVE 뱃지: 보유분 미체크 기본 + 분석 단계 빈 미니바 선시 (`baff00f4`).
- 소용량 틱 게이트: 1초 OR Δ5%/0.1초 — 18MB급도 바 움직임 (`7daac464`).
- 배치 L3 복원: 바 · pct · 상태어 + live skip tails (`48f9078c`, `650ca408`).
- 스킵 합산 F12행: 건별 줄 삭제, 확정 전개 중복 제거 (`a9f06eb9`).

#### 수정 (fix)

- 피커 앵커 L4로: 3줄 시절 L3 앵커가 버튼줄을 피커 아래로 밀던 결함 (`5e71acf5`).
- 카드 스폰 전 에러 1줄: `analysis-error` 슬롯 + 3박자 규격, 재시도 주황→최종 빨강 (`f3e1d419`).

#### 헤더 (header)

- F4→L1, X 고정위치·주황·툴팁 제거, 입력창 72폭 (`8f7d397a`, `3176b854`, `907eb20b`).
- L k:v 닷 실험 후 단어 복귀 — QPushButton mid rich text 미지원 실측 (`6255007a`, `b96d376f`, `c4fa3857`).

### 2026-10-15 — v4.0.0 : 렌더 가상화 완성 Y-2c4~Y-5 (feat · refactor)

#### 기능 (feat)

- Y-2c4 QListView 배선 + 모델 클릭/호버/pick (319 passed, `92472429` 계열).
- L4 컷오버: 4줄 카드, L3 바·pct·상태어·[id] + L4 `>` 선두 버튼 (423 passed, `0b77e5c1`).
- Y-5 저널: 트림행 sqlite 보관, 무손실 링 (`591f2be4`).
- BAR_WIDTH 22→24: 버튼대(25) 정렬 (`9a0de1a5`).
- L4 히트박스: 획±1, 파이프 중립 + 텍스트 경계 가드 (`718dbb16`, `0a472cb0`, `ee699674`).

#### 정리 (refactor)

- G-RENDER 닫힘 (껍데기만 잔류 정당, `cbd8b5e5`).
- Y-3 클릭 모델 이식 + 구 GridTextEdit 삭제 209줄 (`19780fbf`, `68f7b1fe`).
- Y-4 구 문서경로 절단 350줄 (`47393a4b`). `log_grid_view.py`·`log_buffer.py` 삭제.

### 2026-10-14 — v4.0.0 : 기존실패 해소·가드레일 승격 (fix · test · docs)

#### 수정 (fix)

- 혼합형 붙여넣기 중복 카드 — enqueue 호출内 색인 갱신 + `_index_ok` (`6afa63a8`).
- detach 부활 — 재입양이 frozen 엔트리 스킵 (`1834e3db`).
- retry 위임 누락 2건 + eventFilter pick delegate 경유 (`7802f70f`, `bcf6c77b`).
- picker hrule 소실 — strip이 표 꼬리 공기 보존 + 삽입점 가드 + prefix 매칭 (`586a9258`, 회귀 `test_grid_hrule_persist.py`).
- ruff 잔재 — m5 죽은 import 2건 삭제 (사이드이펙트 아님 실측), 신규 S110/RUF059 정리.
- 안1 아카이브 (`85e06536`, `613c6244`, `9b262ffa`, `208cd23e`): sqlite 무제한 완료 기록 + FINISHED 자동 기록, enqueue 적중 스킵, 완료 일괄삭제 + 자동제거 토글(기본 OFF). 표시상한 별도 없음 (4096-entry 링이 이미 상한). LRU-200 폐기.

#### 테스트 (test)

- stale ~30건 갱신 (행위 변경 없음): card_widths/v38/batch_result/overlay/startup/prewarm/grid (`3abc13e5`).

#### 문서 (docs)

- 기존실패 분석 리포트 `tasks/reports/20261014_PREEXISTING_FAILURE_ANALYSIS_REPORT.md` (`4539d9c0`).
- 가드레일 78–87 승격 (staging 전량 해소).

### 2026-10-13 — v4.0.0 : 5축 부채 해소 Phase S–W (fix · refactor · perf)

#### 정확성 (Correctness 16→100)

- finalize 유실 종결 (`skip_targets` 선행 초기화 + `failed_targets` 정식 필드 + ctx-None時 최소 ctx 결론).
- SessionState 스냅샷 생성자 흡수 (하류 16곳 무수정 호환).
- POT 승격 부활 (`ctx.v_spec` 판독 + 문자열 높이 파싱 + coordinator 운반).
- 빈 entries 가드, main.py 좀비회수 경로 교정, PAUSED→READY + 완료판정 교정.
- URL 매칭 `same_target` 단일 출처 13곳 (정규화→영상ID, 양방향 오판 해소).
- 데드분기·상수 병합 (C-9).

#### 보안 (Security 39→100)

- 파일명 살균 중앙화 + uploader·id·date 잔류 수리 (S-1).
- 파일럿 게이트 (env OFF) + `eval` 분기 삭제 + frozen 2중 게이트 (S-2/S-2b).
- 쿠키 격리 (전용dir + 0600 + 4도메인 + 양단 정리) + 전역덤프 삭제 (S-4/S-6).
- ffmpeg/ffprobe 핀고정, fail-closed 수급, kill 전 자사대조, read 상한 (S-3/5/7/8).

#### 성능 (Performance 59→88)

- 마감/삭제 reflow 4→1회 (1.4s→0.35s), 틱 단일조판, 피커 surgical (14s→43ms).
- L3 전용 렌더, 로그 상주핸들 + caller 캐시, 핑 관측캐시, 중복색인.

#### 구조 (Architecture 19→69 · Readability 48→92)

- G-2: entry·error·success AnalyzerCoordinator 이관 (main_window 5911→4977).
- 카드/배치 액션 테이블, finalize·start 분할, 결론·틱 흡수 TaskManager 이관.
- media_tables·task_card_batch·log mixin·starter/retrier 분할.
- foundation 승격 (infra→core 0건), live-state SSOT, needs_pot 단일 출처.
- sham 13파일 행위 전환, 고아 위젯 삭제, 가드레일·스킵台帳 22건.

#### 측정

- 34.6 → 59.4 → 89.8 (100/92/69/100/88). 보고서 `tasks/reports/20261013_5AXIS_FINAL_REPORT.md`.

### 2026-10-11 — v4.0.0 : 죽은 행 ID 제목·`[video?]` (feat)

#### 변경

- 죽은 행 제목 정규 ID만 (YT·chzzk 숫자, live 해시 URL 유지).
- 미검증 활성행 `[video?]` 텍스트 구분.

### 2026-10-11 — v4.0.0 : 단말 태그 (feat)

#### 변경

- `[PRIVATE]`/`[N/A]` 낱영상행 한정. 플리행 용기 유지. 색 신설 없음.

### 2026-10-11 — v4.0.0 : 게이트 뱃지 (feat)

#### 변경

- ENTRY `[MEMBERSHIP]`·`[ADULT]` (활성 유지, 색 신설 없음).

### 2026-10-11 — v4.0.0 : 정규화 단일 출처 수렴 (refactor)

#### 변경

- 표시·힌트 3곳 → `resolve` + `was_ever_live`. `upcoming` 패스스루.

### 2026-10-11 — v4.0.0 : 용기 종류 단일 출처 (refactor)

#### 변경

- `normalize_container` — ENTRY 표시 이행. 폴더·개수는 후속.

### 2026-10-11 — v4.0.0 : `is_live` 폴백 제거 (fix)

#### 변경

- 포함관계 판정 — `live_status` 5상태만. 단독 불리언은 근거 아님.

### 2026-10-11 — v4.0.0 : `[LIVE]` 텍스트 (feat)

#### 변경

- 진행중행 `[LIVE]` 민트. 종료 틸(STREAMED·END)과 구분.

### 2026-10-11 — v4.0.0 : `[R]` = stale refresh + 전체 재기동 (feat)

#### 변경

- 완주 후 `[R]` 1회에 스냅샷 교체 + 재기동 연쇄. stale 정의 고정.
  다운 중 잠금은 전 커밋 済み.

### 2026-10-11 — v4.0.0 : 치지직 live행 API 라우팅 + `[END]` (feat)

#### 변경

- live-detail 1콜 → 제목 + OPEN live / CLOSE ended+unreachable.
  `[END]` 틸 텍스트, 제외줄 `ended N` 토큰.

### 2026-10-11 — v4.0.0 : ENTRY STREAMED 승격 (feat)

#### 변경

- probe된 종료행(over·수신 가능)은 ENTRY kind STREAMED (틸).
  live/upcoming/unreachable는 고정-비활성 그대로.

### 2026-10-11 — v4.0.0 : 단독 자동 재시도·발화 데드 수정 (fix)

#### 변경

- **단독 카운트다운** — 배치 없이 FAILED된 재시도 가능분도 `retry in Ns
  (attempt n/3)` 후 자동 재기동. 소진·비대상 코드는 빨강 즉시 유지.
- **발화 데드 수정** — 만료분을 명단에서 빼서 발화가 영원히 안 탐
  (카운트다운 0초 뒤 정지). `> 0` 미소비 명단으로 batch·단독 동시 수리.
- **회귀** — 블라스트 186 passed. ruff clean.

### 2026-10-11 — v4.0.0 : resolve 메모이제이션 (fix)

#### 변경

- gate 반복 resolve 네트워크 중복 제거 — 성공분 TTL 600초, 실패 미캐시.
  삭제 heal·지역 판정 그대로.

### 2026-10-11 — v4.0.0 : 종료 live STREAMED 표기 (feat)

#### 변경

- **STREAMED 틸** `#41A7B3` — VOD 파랑과 LIVE 민트 사이 (사용자 지정,
  치지직·유튜브 공통). 종료 YT live 표시 전용, VOD 폴백 없음.
- **목록 잔류 live행 틸 틴트** — 비활성 dim과 자동 합성.
- **색상 계약 기록** — §10.7 (혼성 팔레트·전용색·신색 지정 규칙).

### 2026-10-11 — v4.0.0 : 예정(upcoming)행 live 동일 취급 (feat)

#### 변경

- 고정-비활성 + 실행 제외 + `upcoming N excluded` 토큰. 재수신은 재분석으로.

### 2026-10-11 — v4.0.0 : TXT enrich 드라이버 (feat)

#### 변경

- **B'안** — 껍데기 즉시 + enrich 후 refresh (재시드 아님). `(0/m)` 선행은
  분모 공짜(줄 수).
- **공유 호출** — `_enrich_entries` 1회 (슬롯·동사 파라미터, 기본값 현행).
  병렬4·취소·재시도·live 표식 상속. TXT 틱 별도 슬롯 + 활성 가드.
- **취소** — 배치 [x]·창 닫기, 대기 없이 플래그만.
- **회귀** — 블라스트 350 passed (간헐 1건 별도 확인). ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : 배치 live·도달 불가 제외 (feat)

#### 변경

- **ENTRY 고정-비활성** — 진행중 live·`unreachable`행 표시 + 체크 불가.
  dim 렌더 재사용, 토글 가드 (`65868c2`).
- **기동 실행 제외** — 목록 유지, 실행만 제외. `· live N 제외` 1줄 + F12.
  전원 제외時 토글 폴백 금지. §10.6 예외 개정 포함 (`9358f08`).
- **틱=해결수 확정** — 미해결은 activity만, 패스 확정줄이 최종 진실 (`65868c2` 합본).
- **회귀** — 블라스트 345 passed (기존 결함 2건 제외). ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : 분석 틱 공존·실패 재시도 (feat)

#### 변경

- **공존 조립** — `analyzing... · (n/m) · Ns` 한 줄. n/m 먼저.
  구조 필드(`progress_n/m`) 운반, 문자열 파싱 없음. 조립 1함수.
- **실패분 1패스** — 미해결만 분모 recount (`retrying... · (0/K)`),
  2회 실패분 `unreachable` 표식 후 목록 잔류. 세션 성공은 완주 기준.
  terminal 분류(삭제·비공개 식별)는 삼킴 2층 뜯기라 보류 — 죽은 영상당
  probe 1회 추가분으로 퉁침.
- **회귀** — 블라스트 338 passed (기존 결함 2건 제외, HEAD 동일).
  ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : enrich 전행 분모·live 표식 (feat)

#### 변경

- **전행 분모** — 길이 확정행 즉시 완료 틱. 다중은 전행 n/m (`6a670ca`).
- **live 표식** — probe 응답 `live_state` 기록, 추가 요청 없음 (`3b870ce`).

### 2026-10-11 — v4.0.0 : 분석時 POT 예열·동시 5 (feat)

#### 변경

- **분석時 예열** — YT 분석 시작 시 추출과 병렬로 `ensure_ready("gate")` 1회.
  ready/busy면 스킵, 실패는 봇체크→게이트 폴백. 체인 무손상, 치지직 제외.
  프로덕션 검증 (1회차 폐기 제거).
- **동시 다운로드 5** — `TaskManager` 기본 3→5. 피크 5×4조각=20 연결.
  막히면 fragment부터 내리고 그 다음 작업 수 (사용자 실측 근거).

### 2026-10-11 — v4.0.0 : 분석 워치독 무출력-침묵 판정 (fix)

#### 변경

- **추출 하트비트** — yt-dlp 로그 콜백마다 activity (`_ActivityBridge`,
  분석 브리지만. probe 스레드용은 wall-box+완료 틱으로 충분).
- **45초 wall → 45초 침묵** — 살아있는 느림(60~100초 추출)은 통과,
  무출력만 참수. 절대 상한 90초 → 900초 (교착 최후방벽, GATE와 동일).
- **회귀** — 블라스트 301 passed. ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : 실패 스폰 제거 (fix)

#### 변경

- **비정상 분석 무스폰** — `_on_analysis_timeout`·`on_analyze_error` 시드
  예약 삭제. FAILED 전이 + bare 1줄만. 카드 스폰은 성공 경로 전용.
- **회귀** — 블라스트 232 passed. ruff 신규 위반 0.
  (`TestAnalyzeErrorCard` 2건은 HEAD 동일 실패 — 기존 결함, 범위 밖).

### 2026-10-11 — v4.0.0 : 봇체크 폴백 제거·정규 링크 재시도 (fix)

#### 변경

- **ID 매칭 폴백 제거** — 구독점 부분일치 삭제. 매칭 없이 bare 인쇄로
  복귀 (추측 금지). 브릿지 error_code 부착도 원복.
- **정규 링크 재시도** — `_maybe_retry_analysis` 진입 시 기존
  `normalize_target_url`로 해소한 링크로 스케줄 (입력 폼 드리프트 방지).
- **회귀** — 3 passed (정규·카드리스·틱). ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : 분석 TUI 계약 (봇체크 L3 흡수·생기) (fix)

#### 변경

- **봇체크 L3 흡수** — logger_bridge BOT_CHECK bare 줄(L5) 폐지.
  카드 있으면 L3 msg에 + 워커 gone이면 재시도까지, 없으면 기존 인쇄.
  (`_render_concise` 흡수 패턴, `error_code` 운반)
- **analyzing 생기** — 폴링 1초마다 슬롯에 경과초 (제자리, 줄 추가 없음).
  enrich (n/N)와 슬롯 공유, 좀비 틱 가드 기존 활용.
- **회귀** — 신규 6 passed. ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : 종료 시 POT 좀비 정리 (fix)

#### 변경

- **종료 킬체인 수리** — `ensure`는 빌드 존재 시 손대지 않아 정상 종료
  때마다 node가 고아로 남았다 (목요일 프로세스 3일 상주 실측).
  추적분은 `cancel()` 무조건, 잔재는 bgutil 커맨드 판명으로만 회수
  (낯선 점유자 보존). 산출물 기준 삭제.
- **회귀** — 신규 5 passed. ruff clean.

### 2026-10-11 — v4.0.0 : gate 외부 점유 회수 (fix)

#### 변경

- **고아 회수** — 이전 세션 node가 포트(4416) 점유 시 probe가 살아있다고
  속아 spawn을 건너뛰고 유령 토큰을 썼다 (실측: 목요일 프로세스 3일 상주).
  gate 진입 시 추적 proc 생존 확인 후 외부 점유를 회수한다. prewarm은 손대지 않음.
- **회귀** — 신규 4 passed. ruff clean.

### 2026-10-11 — v4.0.0 : 게이트 TUI 진실 카드 단일화 (fix)

#### 변경

- **POT 상태줄 은퇴** — probing/starting/ready TUI 상태행 전량 F12로.
  카드 스폰 전후 어긋남·고착·역전의 원인 제거. F12 감사줄 유지.
- **카드 L3가 구독** — 시드 시 게이트 미완이면 probing, ready 이벤트에
  plain ready로 뒤집기. `task.gated/pot_wait` + 진입·실패 정리.
- **회귀** — 신규 11 passed. ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : 카드 L3 게이트 진행 상태기계 (feat)

#### 변경

- **분석 체인 표시** — `analyzing...` → `probing server...` →
  `server running - ready` 상태줄 (카드 스폰 시 정리). probing F12
  격리 번복 — 마감 주체(ready 덮어씀)가 생겨 고착 불가.
- **카드 L3 전이** — READY `ready`, Start-대기 `probing server...`,
  기동-틱전(gated) `server running - downloading...`, 이후 기존 tail.
  `task.gated/pot_wait` 2 플래그 (DOWNLOADING 진입 시 해제, 게이트
  실패 시 정리). 비게이트 `downloading...` 기존 유지.
- **회귀** — 신규 8 passed. ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : 핀고정 쿠키 스냅샷 (fix)

#### 변경

- **데코이 DB 차단** — yt-dlp newest-pickup이 컴포넌트 데코이
  (`Storage/ext/.../Cookies`, 39행)를 고르면 age 인증이 깨졌다.
  `<browser_dir>/Default/Cookies` 최상위 1개만 핀고정.
- **cookies.txt 보급** — 분석·다운로드 호출마다 재생성 (세션 신선도
  유지). 실패하면 레거시 browser 모드로 폴백. 실DB 729행 완전 추출 실측.
- **회귀** — 신규 6 passed. ruff clean.

### 2026-10-11 — v4.0.0 : 완료 잠금 카드 복제 방지 (fix)

#### 변경

- **재입양** — 완료 잠금(`is_progress=False`+인덱스 pop) 후 리프레시가
  같은 component로 새 엔트리를 쌓아 스냅샷이 연속 누적되던 결함.
  가장 마지막 잠금분을 깨워 제자리 갱신한다. 미등록은 그대로 추가.
- **회귀** — 신규 2 passed (수정 없이 실패 확인). ruff clean.

### 2026-10-11 — v4.0.0 : 완료 카드 [/]/[>] macOS 동작 교정 (fix)

#### 변경

- **[/] 폴더 노출** — macOS `open <파일>`은 기본 앱 실행이라
  폴더 대신 영상이 재생됐다. 파일은 `open -R`(선택 노출)로
  (`os_platform.reveal_in_file_manager`).
- **[>] 재생 복구** — `os.startfile`은 Windows 전용이라 macOS에서
  무반응이었다. 크로스플랫폼 `play_file`로 일원화.
- **회귀** — 신규 4 passed. ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : POT 상태 TUI 계약 정리 (fix)

#### 변경

- **probe 내막 F12 전용** — `probing server...` TUI 고착(레거시) 제거.
  gate 모드 `_note`는 무조건 TUI라 raw 직접 발행으로 우회.
- **ready 마감 구독** — F12 `server running, ready`, TUI는 is_status로
  제자리 마감 (`starting...` 덮어씀). staged는 F12 전용 유지.
- **카드 L3 확정형** — READY 카드 `bar · server running - ready · [id]`.
- **불가시 사유 폴백** — error_msg가 zero-width·ANSI 잔해뿐이면
  빈 줄(`DL FAILED:  ·`) 대신 폴백. 가시 문자 기준 판정.
- **회귀** — 신규 5 passed. ruff clean.

### 2026-10-11 — v4.0.0 : 이모지 폴백 Noto 이관·행 리듬 고정 (fix)

#### 변경

- **폴백 교체 (`Noto Color Emoji`, OFL-1.1)** — families 말미(`theme.py`) +
  에셋 번들(`assets/NotoColorEmoji-Regular.ttf`, 25MB) + 시작 시 로드.
  부재면 시스템 cascade로 (기존 동작 유지).
- **선정 기준** — 목표 문자 cmap 커버 + 12px 조판 H≤18 실측 + cascade
  실제 탑재. Apple(20, 시스템)·Twemoji(COLRv0 미렌더→blank)·
  Unifont Upper(FE0E 콘텐츠 변이)·OpenMoji(cascade 거부·동명 충돌)·
  DejaVu/Noto Sans Mono(SMP 미커버) 탈락. 상세는 설계 철학 §12.5.
- **§12.3 개정** — 폰트 선정 거부는 기하 대체안에 한함. 기하 소유권은
  고정박스가 유지하고, 폴백 폰트는 잉크 상한 용도로만 쓴다.
- **회귀** — 신규 2 passed (귀속·H≤18·컬러). blast 713 passed·
  FAILED 8건 변경 전후 동일 집합(기존). ruff 신규 위반 0.

### 2026-10-11 — v4.0.0 : pick 표 클릭/드래그 분리 (fix)

#### 변경

- **press 기록·release 확정** — 데이터행 press는 토글 없이 기록+선택
  앵커만(`super()` 유지). release가 같은 행·미이동일 때만 토글.
  드래그는 텍스트 선택으로, 오토글 해소. 더블클릭은 토글 상쇄.
- **회귀** — 신규 4 passed (지연·단발·드래그 무토글·비데이터 즉시경로).

### 2026-10-11 — v4.0.0 : URL 플레이리스트 의도 해소·차단 안내 (fix)

#### 변경

- **정규화 2층 분리** — RFC 3986 §6 준수: 추적값(`pp`/`si`/`start_radio`/
  `feature`)만 제거하고 기능값(`v`/`list`/`index`/`t`)은 보존한다.
  기존 `list`·`index` 일괄 제거는 의미 변경이라 폐기.
- **의도 해소 (`normalize_target_url`, 멱등)** — 카드 우클릭(`v`+`list`+`pp`)
  은 `playlist?list=` 통째로, 주소창 복사(맨몸)·회차 지정(`index`)·믹스
  (`RD`)는 `v=` 단독으로, `LL`/`WL`은 보존 후 차단한다.
- **사적 목록 차단** — `LL`/`WL`은 단독 폴백 없이 거부한다
  (`"Liked videos" are not supported` 등). 단일 진입은 카드 스폰 전,
  배치·직접 스폰은 워커 문지기가 막는다. 앱 책임이라 F12 원문 없음.
- **안내 전용 실패 (`GUIDANCE_ONLY_CODES`)** — 재시도 버튼이 무의미한
  분석 실패는 `FAILED` 카드 없이 TUI 1줄만 낸다 (사적·`NOT_FOUND`·
  `INVALID_URL`·미분류·연령·인증·`UNAVAILABLE`·방송종료·미상).
  가짜 ID는 `HTTP 400` 판정 추가로 `not found`로 떨어진다.
- **쿠키 팝업 폐지** — 연령·인증 실패의 강제 다이얼로그를 걷고
  `age restricted (set up account cookies)` 안내로 F3 설정을 가리킨다.
- **이중 기동 차단** — Enter(즉시)+디바운스(지연) 에코를 확정 진입에서
  끄고 입력창 재기입은 시그널 잠금으로 한다. TUI 깜빡임·F12 중복 해소.
- **정직한 문구** — 사적/미상을 구분할 수 없어 `private/unknown playlist`
  로 표기한다.
- **회귀** — 영향 영역 193 passed (URL·분류·분석·게이트·치지직 인증).

### 2026-10-11 — v4.0.0 : 오프라인 프리필터, 영속 기록 없음 (feat)

#### 변경

- **다중 전용 스킵** — 배치 항목은 yt-dlp 호출 전에 flat 저장자산 +
  디스크만 대조한다 (추가 요청·영속 기록 없음). 항목당 추출 5연타
  (웹페이지+player API+m3u8+토큰+썸네일, 실측 50건에 약 250 요청)가
  사라진다. 단독 다운로드는 yt-dlp이 그대로 맡는다.
- **동명** — ID가 같아도 제목 코어가 다르면 다른 파일로 진행한다
  (접두·접미·개명, 현 파일명 설정 구조로 벗겨서 대조). 기대 제목이
  없으면(bare URL) 생략, 후보 2개 이상이면 진행.
- **손상** — 헤더 파손·길이 미달(flat 길이 대조)은 `.bad` 격리 후
  진행한다 (격리 없이는 `nooverwrites`가 깨진 파일도 스킵).
  격리 전적 있으면 또 안 치운다. 깊은 깨짐(중간 비트열)은 제외.
- **자막 치유** — 자막 요구 + flat에 있음 + 파일에 없음이면 파일은
  두고 진행한다 (yt-dlp이 기존 파일에 입힌다). flat 모호분은 스킵.
  `.part`만 있으면 이어받기 진행, 완품 있으면 조각 무시.
- **운반** — 분석 entries에 `uploader`·`channel`·자막 유무를 보강하고
  (기존 probe 응답 재활용, 추가 요청 0건), `member_info`로 워커에
  실어 보낸다. 기록 제목도 실명으로 (untitled 해소).
- **회귀** — 신규 40건대. Suite 2129 passed / 33 skipped / ruff 0건.

### 2026-10-11 — v4.0.0 : Start 배치 확장, 좀비 태스크 정리 (fix)

#### 변경

- **배치 확장** — 입력 URL이 목록 배치(playlist/page) 출처면 원 URL
  단일 호출 대신 멤버 URL로 기동한다. 원 URL 통호출은 배치 카드
  동결·멤버 재시도 상실을 냈다 (현장 로그 15:21:29 실측).
  중단 후 재시작은 남은 것만 받는다.
- **고아 정리** — 기동에 안 탄 `DOWNLOADING` 잔류(교체 스폰에 결론을
  가로챈 좀비 워커분)는 `ABORTED`로 닫는다. 영원한 `[P]`·전 버튼
  무반응 방지. `PAUSED`·`FAILED`·`FINISHED`는 손대지 않는다.
- **회귀** — 신규 8건. Suite 2094 passed / 33 skipped / ruff 0건.

### 2026-10-11 — v4.0.0 : 생방송 중 목록 표 보존, ESC 표 우선 (fix)

#### 변경

- **`[sav]` 보존** — 틱·완료·호버·재시도 갱신 18곳이 카드 4행을
  `[lst]`로 덧그려 열린 표와 어긋나던 결함 수정. 전부 소유 표
  상태를 읽어 다시 그린다. 어긋나면 클릭·호버 판정이 죽었다 (실측).
- **ESC** — 표가 열려 있으면 다운로드 중이라도 표 취소가 먼저다.
  ESC 버튼 문구도 `Cancel`을 따른다. 상태머신은 그대로.
- **회귀** — 신규 4건. Suite 2086 passed / 33 skipped / ruff 0건.

### 2026-10-11 — v4.0.0 : 멤버 완료 실시간 전이 (fix)

#### 변경

- **DONE 흡수** — 항목 성공 즉시 멤버를 `FINISHED`+100으로 뒤집는다.
  워커 끝까지 `DOWNLOADING`에 묶여 카드가 `[1/N]`·굳은 속도에서
  멈추던 결함 수정 (디스크는 진행 중인데 화면 정지, 실측).
- **회귀** — 신규 3건 (후속 표 보존분과 함께 Suite 2086 passed).

### 2026-10-11 — v4.0.0 : 봇차단 즉시 전이·원인 표시·자동 재시도 (feat)

#### 변경

- **즉시 전이** — 멤버 실패가 배치 끝까지 `downloading...`에 고착되던
  결함 수정. 실패 즉시 `FAILED` + L3 원인 표시
  (`BATCH FAILED: bot check (retry)`, 진행 중에도 `· bot check`).
- **자동 재시도** — 재시도 가능 실패(`bot check`·`network error`·
  `download failed`)만 최대 3 시도(초기 1 + 2패스), 20초 주황
  카운트다운 + `retrying...` 표시. 수동 조작이 예약 대기를 이긴다.
  예산 소진분은 빨강 `FAILED`로 인계, `[R]` 수동.
- **회귀** — 신규 10건. Suite 2079 passed / 33 skipped / ruff 0건.

### 2026-10-11 — v4.0.0 : F12 스티키 바텀 (fix)

#### 변경

- **스티키 바텀** — F12 `append()`가 새 줄마다 무조건 맨 아래로
  끌어내리던 전도 수정. 바닥에 붙어 있을 때만 따라가고, 위를 보는
  중이면 스크롤 위치를 복원한다 (TUI U26 동형, 허용 오차 8px).
  처음 열 때는 맨 아래로 이동 유지.
- **표시** — 위에 머무는 중엔 하단 상태줄에
  `pinned (scroll down to follow)` 표시. 로그 적재는 계속된다.
- **회귀** — F12 관련 17건 통과 + offscreen 실측(pinned 유지·follow 추적).

### 2026-10-11 — v4.0.0 : 동명 폴더 재사용, `(1)` `(2)` 접미 폐지 (fix)

#### 변경

- **이어받기** — pause 후 재시도·다중 다운로드가 기존 폴더 대신
  `이름 (2)`, `이름 (3)`을 파던 결함 수정. 동명이면 그대로 재사용해
  yt-dlp 부분(`.part`) 재개·완성 스킵(`nooverwrites`)이 동작한다.
  페이지 통째 2단(`상위/중위`)도 동일 규칙. 제목만 같은 서로 다른
  플리는 같은 폴더에 합쳐진다 (사용자 확정).
- **회귀** — 계약 변경 1건 갱신(`test_folder_collision_suffixes`).
  `tests/test_entry_folder.py` 14 passed.

### 2026-10-10 — v4.0.0 : 종료 시 임시파일 sweep (fix, 상태머신 ③)

#### 변경

- **일괄 삭제** — 앱 확정 닫기 때 `*.part` 가족 sweep + OPEN batch
  미완성분(`_last_tmpfile`) 삭제. 패턴은 완성본에 안 걸리고, CLOSED분은
  손대지 않는다. chzzk 직접쓰기 breakpoint는 직접 삭제(기존 중단 정책 동형).
- **회귀** — 신규 1건(적색 확인済). Suite 1785 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 은퇴 슬롯 틱 drop (fix, 상태머신 ②)

#### 변경

- **R3 부활금지** — TUI 입구에서 은퇴 epoch(dl/batch 슬롯) 틱·결론을
  버린다. 밑에 새 줄 붙이는 것도 금지. 같은 batch 재시작(동일 epoch)과
  다른 슬롯·미상은 통과. F12는 진행물을 원래 안 받는다.
- **회귀** — 신규 1건(적색 확인済). Suite 1784 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : batch 닫힘 명문화 (fix, 상태머신 ①)

#### 변경

- **close 판정** — fail 없고 중단 흔적(취소·일시중지)도 없으면 닫는다
  (순수 성공·스킵, URL clear). fail>0은 부분성공 포함 OPEN 유지.
  묵은 worker 마감은 세대 게이트가 먼저 버린다.
- **회귀** — 계약 변경 1건 갱신 + 신규 5건(적색 확인済).
  Suite 1783 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 다운로드 일시중지·이어받기 (feat)

#### 변경

- **일시중지 (F5)** — 취소와 같은 중단점이지만 별도 신호로 구분한다.
  `.part`를 지우지 않으므로 재시작이 중단점에서 이어받는다 (yt-dlp
  네이티브 resume). 바는 그 시점 %에서 `paused`로 동결한다 (중립색).
- **마감** — 끝난 게 아니라 멈춘 것이므로 결론은 `batch paused (...)`.
  같은 URL Start면 같은 슬롯을 이어받는다 (was_paused 재사용).
- **UI (②)** — AppState는 늘리지 않았다. IDLE+플래그+바로 paused가 다
  드러나서 enum ripple이 불필요하다. 같은 URL이면 Start가 `↵ Resume`으로
  바뀌고 (실패-재시도와 겹치면 Resume 우선), URL이 바뀌면 Start 그대로다.
- **범위** — VOD/쇼츠/치지직 직접수신. 병합 중 pause는 병합 끝까지
  기다린다. 라이브는 pausable이 아니라 abort로 우회한다.
- **치지직 Range (③)** — 멈췄던 파일이 있으면 `Range: bytes=N-`를 붙여
  중단점부터 이어받는다. 206이면 뒤에 붙이고(ab), 200이면 처음부터
  다시 받고(wb), 416이면 이미 다 받은 것으로 본다. F12에만 기록한다.
- **회귀** — 신규 20건. Suite 1778 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 치지직 오디오 전용 muxed 폴백 (fix)

#### 변경

- **원인** — 순수 오디오행이 없는 클립을 `audio_only`가 `None`으로
  돌려보내 `no stream url`이 됐다. 720P 안에 AAC 트랙이 있고 후처리가
  `-vn libmp3lame`으로 뽑을 수 있는데도 피커가 문전에서 막았다 (실측).
- **처방** — 순수 오디오행 우선은 유지하고, 없을 때만 오디오 트랙 있는
  최고화질로 받는다. 오디오 트랙 자체가 없을 때만 `None`.
- **회귀** — 기존 1건 새 계약으로 개정 + 1건 추가. Suite 1757 passed.

### 2026-10-10 — v4.0.0 : F12 append-only (fix)

#### 변경

- **덮어쓰기 폐지** — F12 버퍼·다이얼로그의 상태줄 제자리 교체가 찍힌
  줄을 지웠다 (실측: analyzing...가 분석 카드 결과줄을 먹음, TUI엔 있고
  F12엔 없음). Single-Line은 TUI concise 전담, F12는 전량 적재.
  지연 재생도 추가만. `_status_lines`·상태 플래그 정리.
- **회귀** — 계약 변경 테스트 3건 갱신 + 신규 1건
  (`test_f12_archive_keeps_status_followed_lines`, 적색 확인済).
  Suite 1758 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 닫기 후 세대 되돌림 수리 (fix)

#### 변경

- **세대 유지** — `_close_dl_batch` 뒤 새 배치가 0세대로 되돌아 새 틱이
  옛 블록 바를 덮었다. detach는 버퍼만 굳히고 화면 태그는 남기므로
  surgical이 옛 블록을 고친 것 (버퍼는 맞아 리사이즈 때야 바로잡힘).
  첫 배치 판정을 key/seq None에서 사용 여부(`_dl_epoch_used`)로 변경.
- **회귀** — 신규 1건(`test_close_then_new_batch_bar_does_not_stick`,
  적색·녹색 확인済). Suite 1756 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : PP 취소 게이트 (fix)

#### 변경

- **회계 게이트** — 후처리 window(최종 청크 후·PP 중) 취소는 성공 집계
  금지. `pp_hook`은 거부 파일의 stash·F12줄을 생략하고, `_download_vod`
  성공 복귀 시 취소면 `"canceled"`로 돌린다. 결론 ABORT가 빨간 바와 일치.
- **단일 진실** — `is_canceled(ctx)`로 hook 판정식 중복 제거.
  실행 중 ffmpeg 자체는 못 멈춘다(핸들 없음, `ponytail:` 표기).
- **회귀** — 신규 1건(`test_pp_gate_counts_cancel_not_success`).
  Suite 1755 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 오디오 스킵 복구 (fix)

#### 변경

- **final_ext 3줄** — 오디오 전용(mp3/m4a/mkv)이 같은 파일을 매번 다시
  받았다. 소스(.webm)는 변환 후 지워지는데 `nooverwrites`가 소스만 봐서.
  벤더 매커니즘(`final_ext`: 최종 산출물을 먼저 본다)으로 최종본을 보게
  했다. 명중 시 hook 없이 기존 skip 마감. webm(원본 유지)은 해당 없음.
- **안전** — PP 재실행은 자가 스킵(ExtractAudio copy 분기·Remuxer 동형).
  A/B 실측済: `final_ext` 없이 2회차 재수신(mtime 갱신), 있고 3회차 스킵.
- **회귀** — 기존 매트릭스 테스트에 `final_ext` 단언 추가. 전량 통과.

### 2026-10-10 — v4.0.0 : 취소 킬체인 동기화 (fix)

#### 변경

- **동기 킬** — `_set_canceled(True)`가 워커 `_live_state`에 직접 쓴다.
  QueuedConnection은 yt-dlp 블로킹 중 배달 안 돼 "빨간 바 + 저장 계속"이
  됐다. hook이 다음 틱에 즉시 본다. False 때 쓰면 좀비 부활이라 True만.
- **틱 게이트** — 취소 시 `_last_speed` 소거. 동결줄에 속도가 찍히면
  "계속 받는다"로 읽힌다 (라이브 ABORT와 동일 계약).
- **회귀** — 신규 1건(`test_cancel_sync_killchain`). Suite 1754 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 다운로드 생명주기 경쟁상태 3종 해소 (fix)

#### 변경

- **교체 시旧 워커 무력화** — `spawn_worker`가 이전 워커를 직접 취소하고
  취소/스킵 슬롯을 해제한다. `begin_download`의 flag-clear가旧 슬롯에
  닿아 중단됐던 다운로드가 부활하고 옛 틱이 화면을 어지럽혔다.
  `wait()`/`terminate()` 없이 플래그+해제만 한다. 릴레이 자식은
  조용히 정리한다.
- **좀비 종료 통지 차단** — 세대(`_dl_gen`)가 바뀌었으면 뒤늦은 종료는
  UI에 반영하지 않고 F12에만 남긴다. 옛 워커가 새 다운로드의 running을
  끄고 입력창을 비우던 오염을 차단한다 (§68 좀비 침묵).
- **POT 보류 이중 발화 차단** — 보류 소비를 먼저 하고 실행 중이면 폐기한다.
  직접 기동·입력 비움·배치 닫기에서도 stale 보류를 지운다.
  POT 준비와 수동 Start가 겹치면 워커가 2개 떴다.
- **회귀** — 신규 6건(`test_download_races`). Suite 1754 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 치지직 4줄 통일·커버 첨부·자막 정리 (feat, A-5)

#### 변경

- **치지직 4줄 통일** — 진행틱·완결틱 msg를 상태 본체로 (YT 동일 규격), `completed:` 줄 폐지. 클릭 참조는 결론줄로 이관. 제목 3회 노출 해소.
- **오디오 커버 첨부** — VOD `thumbnailImageUrl` 수신 + `attach_audio_thumbnail` (mp3 APIC·mkv attach, yt-dlp 처방 그대로). m4a/webm 스킵, 실패 조용. 첨부식 오프라인 증명済. 라이브는 URL 미확보로 후속.
- **live_chat 자막 제외** — JSON은 변환·임베드 불가라 받지도 않는다 (`all` → `["all", "-live_chat"]`, 문서화 패턴).
- **회귀** — 전량(1747 passed, 33 skipped) 통과 / ruff 0건.

### 2026-10-10 — v4.0.0 : 오디오 전용 풀스택 (Phase A) (feat)

#### 변경

- **분석 카드 오디오 전용행** — `▪ Audio only  KIND · ACODEC abr asr (aid)`, KIND 유지. `▪`·본문 핑크 `#e8a7c3` (ID 라벤더 이사 후 빈 자리 승계). 자동 분석·수동 확정 양쪽 배선.
- **선택기 오디오 단일열** — AUDIO 섹션만 (좌우 고정). 유튜브 라이브는 레코더 불가라 안내 1줄.
- **치지직 V+A 분리** — 합성 진입 오디오 파생(`muxed_src`, 같은 id·URL). neonplayer `audio/mp4` 셋 실측 수신 (128k AAC·48kHz·.m4a) — 진짜 있으면 파생 버림 (단일 트랙 우선). `"none"` 문자열 오판 수정. 합성 비트레이트 날조 금지 (`-`).
- **표시 게이트** — 일반 모드 카드·선택기는 결합표로 복원 (폭 예산). 분석 불변이라 토글 후 목록 유지, 폭은 전체 기준.
- **설정-상태 게이트** — `audio_only`+컨테이너는 IDLE만 변경. 분석済み 토글은 카드 즉시 재렌더. 워커 cfg 스냅샷이라 비행 안전.
- **컨테이너 매핑 최종** — 치지직 오디오: mp3 파일 아니면 mp3-in-mkv (m4a/webm 설정이어도 mkv로). YT: mp3/m4a/webm/mkv. MP3는 고정 192k 폐지하고 VBR(`-q:a 2`). VOD/클립은 다운로드 후 후처리 배선 (실패 시 원본 유지), 라이브는 리먹스. 변환 중엔 `converting to ...` 표시.
- **썸네일** — `writethumbnail` 미설정 무음스킵 수리. PP 순서 반전 수정 (`Metadata`가 커버를 지움 — mp3/m4a 증발 원인). webm 산출물은 PP 미지원이라 주입 생략.
- **드롭다운** — 순서 `mkv → mp3 → mp4a → webm` (webm 맨 아래, 썸네일 불가 못박기), 행 중복 표기 수정, 행별 플랫폼 태그 (오디오 mp3·비디오 mkv/mp4만 양쪽), ✓ 제거.
- **오디오 선택 반영** — 고른 오디오 ID로 다운로드 (기존 bestaudio 고정 폐지). 진입 없으면 비디오 폴백 대신 스킵.
- **회귀** — 전량(1738 passed, 33 skipped) 통과 / ruff 0건.

### 2026-10-10 — v4.0.0 : 실패 처리와 배치 재시도 UX (fix/feat)

#### 변경

- **실패 누적 미주입 수정** — 핸들러가 `ctx.failed_targets`를 참조하는데 필드가 없어 진짜 403이 `dispatch error`로 둔갑. dispatch 진입 시 주입.
- **HTTP 상태 직시** — 실패 전부가 HTTP 에러면 `download failed (Error NNN · check F12)` (yt-dlp·urllib 공통). 추측 요약보다 측정값.
- **결론 retry 문구 전량 제거** — 슬롯이 이미 F12를 가리킨다. 재시도 버튼이 없는데 붙이면 있는 것처럼 읽힌다.
- **단독 ID** — 단독 유튜브 결론·진행줄에 `[영상ID]` 접두 (dot이 아닌 대괄호, 하우스 ID 어휘). 시작~끝 동일 토큰.
- **실패 배치 열림** — 전패면 닫지 않고 같은 슬롯에 재시도 (4줄 유지). 성공·스킵·부분실패는 닫힘. ESC URL 삭제는 명시적 닫기 신호. 열린 실패 + 같은 URL이면 `↵ Start` → `↵ Retry` (둘 다 5자).
- **회귀** — 전량(1738 passed, 33 skipped) 통과 / ruff 0건.

### 2026-10-10 — v4.0.0 : TUI 브랜드 1회 감사 (fix)

#### 변경

- **후속줄 블랭크 6건** — 분석 실패·선택기 실패·스킵 안내(YT 3) + VOD 진행틱·`completed`·라이브 종료 고지(CHZZK 3). 위에 브랜드 줄이 있으므로 후속은 블랭크, 노출 자체는 유지. 타임아웃은 덮어쓰기라 제외.
- **회귀** — 전량(1738 passed, 33 skipped) 통과 / ruff 0건.

### 2026-10-10 — v4.0.0 : 선택기 열폭 다이어트 (fix)

#### 변경

- **구분 공백 3→2칸, 열 하한을 헤더 수준으로** — 구 하한이 109폭을 강제해 viewport 초과 (`48k…` 절단). 하한은 렌더마다 재계산이라 지터 없음. ID 8 유지. 장문 케이스 88폭 안착.
- **회귀** — 전량(1738 passed, 33 skipped) 통과 / ruff 0건.

### 2026-10-10 — v4.0.0 : 로거 격리 (fix)

#### 변경

- **저수준 경고 F12 격리** — WinError 재시도·추출 경고(SSL·Only-images) + 분석 단계 로그. 선택 차단 유지 (전면 차단안은 revert — 경고 표면 보존).
- **회귀** — 전량(1738 passed, 33 skipped) 통과 / ruff 0건.

### 2026-10-10 — v4.0.0 : 치지직 진행 완결 (fix)

#### 변경

- **100% 완결틱** — 마지막 틱과 완료 사이 틈·Content-Length 오차로 87% 동결. 성공 확정 시 100% 마감.
- **일반 webm→mkv** — H.264 비표준이라 mp4 대신 mkv에. cfg 블록 한정 override 후 복원.
- **회귀** — 전량(1738 passed, 33 skipped) 통과 / ruff 0건.

### 2026-10-10 — v4.0.0 : 분석 취소 후 재분석 시 큐 경계 공백 개행 소실 버그 수정 (fix)

#### 변경

- **분석 취소 후 재분석 큐 경계 개행 유지** — 분석 도중 취소(ESC 또는 입력창 초기화/수정) 후 새 URL을 입력해 분석을 재개할 때, 버퍼의 마지막 구분자(`is_separator: True`)가 남아있는 상태에서 `add_task_separator()`가 조기 반환하면서 `_pending_blank` 플래그를 복원하지 못해 다음 `append()`가 문서의 공백 블록을 걷어내버리던 결함 해결.
- **`add_task_separator` / `clear_status_line` / `reflow` 버퍼-문서 동기화** — 버퍼 끝에 구분자가 남아있을 때 `_pending_blank = True`를 확실히 켜도록 보장하여, Start 클릭이나 창 리사이즈로 인한 `reflow()` 호출 전후 모두에서 직전 블록과 분석 결과 사이 정확히 1줄의 공백 개행이 즉각 렌더링되도록 일관성 보장.
- **ESC 취소 시 상태 줄 정리** — `_esc_action`에서 `AppState.ANALYZING` 상태일 때 `clear_status_line()` 및 `update_ui_state()`를 호출하여 미완료 상태 줄을 즉시 지우고 UI를 IDLE로 복구.
- **회귀** — 신규 단위 테스트 4건 추가 포함 전체 테스트 스위트(1646건) 통과 / ruff 0건.

### 2026-10-10 — v4.0.0 : 유튜브·치지직 라이브 파이프라인 단일 통합 및 세션 결론 통계 확정 (feat/fix)

#### 변경

- **유튜브·치지직 라이브 단일 통합** — 단일 URL 분석 시 유튜브(`LIVE_YOUTUBE`) 및 치지직(`LIVE_CHZZK`) 라이브 모두 동일한 `_attach_live_info` 승격과 `live_hint` 판정을 적용하여, 워커가 VOD로 오인해 직접 다운로드로 빠지는 문제를 원천 차단하고 릴레이 녹화 파이프라인으로 완전 일원화.
- **초기 0% 빈 바 플래시 완전 제거** — 라이브 녹화 시작 시 첫 틱 이전에도 빈 bar 0% 대신 시작 첫 프레임부터 `make_bouncing_bar(0) · recording`으로 펄스바를 선제 시딩하여 0% 깜빡임 소멸.
- **결론 슬롯 진행 및 재시작 세이브 카운트 표기 (단어 중복 배제)** — `recording in progress...`의 recording 단어 중복을 없애고 최초 실행 시 `in progress...`로 표기. 한 번이라도 중단되어 부분저장/실패가 발생한 후 재시작 시에는 `restarting... (partial saved: 1)` 형태로 세이브 수치를 즉각 시딩하고, 실제 네트워크 청크를 수신하기 시작하면 `in progress... (partial saved: 1)`로 매끄럽게 전환.
- **라이브 세션 결론 통계 라인 규격 (안 3 확정)** — 중단·재개·완주를 거치는 전체 라이브 세션 동안 `live_session_stats`를 누적 관리하여 확정된 규격으로 출력:
  - 무중단 스트림 종료 완주: `end live stream (success: 1)`
  - 유저 중단 (1회): `finished (partial saved: 1)`
  - 재개 후 다시 중단 (2회): `finished (partial saved: 2)`
  - 실패 섞임: `finished (partial saved: 2 fail: 1)`
  - 중단 후 재개하여 스트림 종료 완주: `end live stream (partial saved: 3 fail: 1)`
  - 스트림 종료 저장 실패: `end live stream (fail: 1)`
- **스펙 라인 해상도·포맷 ID 시각적 위계 개선 (안 1 확정)** — 다운로드 핵심 1순위 정보인 해상도(1080p60 등)를 선명한 고대비 순백(`LOG_COLOR_CARD_LEAD` `#ffffff`)으로 주인공 복원. 분홍색(`#e8a7c3`)으로 튀어 에러/경고로 오인되던 포맷 코드(`(399·251)` 및 선택기 뱃지)는 붉은 기를 완전히 뺀 차분한 뮤트 라벤더(`LOG_COLOR_FORMAT_ID` `#b4a7ff`)로 정돈하여 눈부심과 시각적 간섭을 원천 해소.
- **회귀** — 신규 및 갱신 단위 테스트 66건 통과 / ruff 0건.

### 2026-10-10 — v4.0.0 : 바 세대 교체 — 새 분석은 새 바, 같은 batch는 재사용 (fix)

#### 변경

- **세대 규칙 (사용자 확정)** — 같은 batch(URL 유지) 재시작은
  같은 슬롯을 0부터 재사용하고, URL 재입력(새 분석)은 새 블록에
  새 바를 만든다. 굳히기는 다운로드 기동 시 배치 키(URL)가 바뀔 때만
  한다 — 분석 separator에서는 굳히지 않는다 (도는 배치가 있으면 그
  틱이 새끼줄을 낳는다, 실측). 굳히기는 `detach_batch_slots`가 맡고
  제거가 아니라 동결이라 옛 바·옛 결론이 증거로 남는다.
- **새 분석은 도는 배치를 끊는다** — URL 재입력인데 이전 배치가 계속
  돌면 슬롯이 뒤섞인다 (실측: 44% 바 위에 새 카드). `run_analysis`가
  도는 다운로드를 `abort_download`로 절단하고 구분자를 박는다.
  마무리는 워커가 옛 슬롯 제자리에 한다. 기존 `downloading` attr
  검사는 존재하지 않는 속성이라 항상 False였다 — `running`으로 본다.
- **배치 키는 URL** — Enter 재분석해도 같은 URL이면 같은 슬롯을 쓴다
  (`_analysis_seq`는 키에서 제외). 재시작은 분석이 다시 돌아도 0부터
  재사용, 다른 URL이면 옛 바를 굳히고 새 바를 연다.
- **슬롯 세대 ID (사용자 지시)** — 고정 ID 재사용을 폐기하고 배치마다
  새 ID를 판다 (`dl_progress#N`·`batch-result#N`, 첫 배치는 기본 ID).
  같은 ID를 오래 쓰면 추적 어긋남·레이스로 새 틱이 옛 블록 바를
  제자리에서 덮는다 (4번째→3번째 실측). 워커·틱·마감은 cfg로 운반된
  세대를 쓰고, 같은 batch 재시작은 같은 세대를 유지해 같은 슬롯을
  쓴다. 늦게 도착한 옛 배치 마감도 옛 ID라 옛 블록에 귀속된다.
- **빈 partial 고아 정리** — 취소 시 0바이트 temp는 인코딩할 게 없으니
  줄 없이 조용히 삭제. 내용 있는 partial은 예전대로 리먹스 (접미사
  있어도 정상 — `(1).mp4`·`(2).mp4` 저장 실측).
- **스킵 정직화 (실측)** — 최종 산출물이 있으면 yt-dlp이 로거 한 줄만
  내고 hook을 쏘지 않아 `success: 1`로 둔갑했다. 성공+무hook+무바이트면
  `skip`으로 마감해 `batch finished (success: 0, skip: 1)`이 되고 바도
  스킵 상태를 말한다. 실제 성공은 항상 hook을 동반한다는 불변식을
  mock 2건에 반영했다.
- **회귀** — 신규 7건. Suite 1658 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 라이브 오분류 수정 — 단일 URL에 분석 info 동봉 (fix)

#### 변경

- **라이브 VOD 오분류 해소 (실측)** — 워커가 bare URL을 재분류해
  라이브를 VOD로 떨어뜨렸다. yt-dlp 직접 다운로드로 가 0% 동결·
  abort 무응답(콘솔 ffmpeg 잔류)이 됐다. `_start_download`에서 단일
  URL + 같은 분석 세대의 live info면 분류를 동봉해 릴레이로 보낸다.
  stale info·VOD·복수는 원본 그대로 (동작 불변).
- **시드 브랜드 깜빡임 해소** — 시드부터 블랭크라 YOUTUBE가 나타났다
  사라지지 않는다.
- **회귀** — 신규 4건(`test_live_routing`). Suite 1629 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 배치 4줄 계약·라이브 덮어쓰기 방지 (fix)

#### 변경

- **진행줄 msg 상태화** — 단일이면 제목 금지 (`downloading...`·`merging…`·
  `done`만), 다중이면 `<제목> · <상태>`로 구분. 틱·finished 공통.
- **취소·에러 동결** — 바를 닫지 않고 그 시점 %에 멈춘 채 msg만
  `user canceled`·에러요약(403·WinError 10060 등)으로. 재시작은 같은
  슬롯을 0부터 다시 갱신하고 결론줄도 슬롯이라 함께 갱신된다.
- **라이브 펄스 보존** — 취소·에러에 pct 바로 덮지 않고 바운스를 살린
  채 msg만 `user canceled`·에러로. 즉시 피드백·마감·finalizer 3경로 동일.
- **재녹화 덮어쓰기 방지** — 최종물·temp가 있으면 `(1)`·`(2)` 접미사로
  미사용 번호를 받는다. 이전 부분 녹화물 보존.
- **회귀** — 신규·갱신 10건. Suite 1625 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 라이브 펄스바 유려한 애니메이션·중복 해소 및 부분녹화 넘버링 보존 (feat/fix)

#### 변경

- **부드러운 펄스바 애니메이션 (100ms 갱신)** — 1초(1.0s) 간격이라 뚝뚝 끊기던 라이브 녹화 펄스바를 100ms(0.1s) 독립 타이머 주기로 단축하여 왕복 24스텝이 약 2.4초에 걸쳐 부드럽게 핑퐁. 네트워크 청크 수신 지연과 무관하게 생동감 보장.
- **속도 좌우 중복 및 파일명 중복 제거** — `emit_dl`에 `speed`가 전달되어 선두 게이지와 `msg` 양쪽에 속도가 중복 출력되던 문제를 해결하고, 상단 1행에 이미 제목이 존재하므로 3행에서 파일명/제목을 제거하여 `<BOUNCE_GAUGE> · <SPEED> · recording` 단일 규격으로 정돈.
- **치지직 구식 헤더 TUI 중복 소멸** — `emit_chzzk_header`의 TUI 노출을 비활성화(`to_tui=False`)하여 Clean 2-Line 규격 및 브랜드 1회 원칙 위반 해소.
- **라이브 취소 펄스바 보존 및 재개 0 리셋** — 취소(abort) 시 펄스 바 행을 단순 텍스트로 밀어버리지 않고 바를 유지한 채 `<BOUNCE_GAUGE> · user canceled`로 제자리 확정. 유저가 재시작 시 동일 슬롯에서 step 0부터 다시 펄스 출발.
- **부분 녹화물 (1), (2) 넘버링 덮어쓰기 방지** — 같은 라이브 재개 시 기존 부분 녹화 파일(`broadcast.mp4`)을 덮어쓰지 않고 `broadcast (1).mp4`, `broadcast (2).mp4` 접미사로 자동 분기하여 이전 녹화물 영구 보존.

### 2026-10-10 — v4.0.0 : 분석 큐 경계 렌더 백스톱 (fix)

#### 변경

- **취소 후 재분석 붙음 해소** — 동기 separator와 비동기 analyzing 렌더
  사이에 끼는 reflow·append가 `_pending_blank`를 죽이면 개행이 화면에서
  사라졌다 (버퍼에는 있고 선택기 개폐 시 부활 — 실측 재현).
  opener 이벤트에 `new_queue` 선언을 동봉하고 렌더 시점에 멱등 보충한다
  (마지막 항목 구분자면 스킵 — 정확히 1줄). F12/파일은 무시.
- **회귀** — 신규 2건(`test_analysis_queue`: 실측 재현 + 백스톱 단위).
  Suite 1619 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 진행률 바 민트 헤드 3색 spans 보존 및 펄스바 규격 명세화 (fix/docs)

#### 변경

- **진행률 제자리 갱신 spans 보존 (`_update_progress_line`)** — `log_console.append()`에서
  진행률 갱신(`component_id` & `is_progress=True`) 및 완료 시 `_update_progress_line`으로
  `spans`와 `verdict`를 전달하지 않고 버퍼 엔트리에서도 누락하여, 다운로드 진행 바가
  단일 흰색으로 폴백되던 결함 수정.
- **spans 우선순위 보장** — `_insert_clamped()`에서 `spans`가 유효할 경우 `fg_color` 단일 칠하기보다
  항상 `_line_segments`를 거쳐 3색(`bar_head` `#00D8B4` 민트, `bar_filled` `#E5E5E5`, `bar_empty` `#383838`)이
  정확하게 렌더링되도록 보장.
- **로깅 정책 가이드 갱신 (`LOGGING_POLICY.md`)** — 3.1절에 3색 바 spans 토큰 명세를 명기하고,
  3.2절에 라이브 녹화·의존성 빌드 등에 사용되는 불확정 바운싱 펄스 바(`make_bouncing_bar`) SSOT 사양 추가.

### 2026-10-10 — v4.0.0 : 라이브 0% 동결·좀비·stale 바이트코드 해소 (fix)

#### 변경

- **릴레이 `read1` 전환** — 블로킹 `read(256KB)`가 버퍼가 찰 때까지
  반환하지 않아 저비트레이트·시작 구간 틱·바이트가 멈췄다 (0% 동결,
  가짜 릴레이 재현). `read1`은 가용한 만큼 즉시 반환 (EOF 계약 동일).
- **릴레이 킬 트리화** — bare `kill()` + suppress가 실패를 숨겨 취소 후에도
  ffmpeg가 터미널에서 계속 받았다. `kill_tree` + 생존 확인 + F12 기록.
  Mock 대역은 pid 타입으로 분기 (커널 호출 재귀·전역 패치 함정 회피).
  `kill_live_process`도 동일 경로로 통일.
- **취소 DONE 무음** — 취소분 `live done (0.00 B)` DONE이 ABORT와 겹치던
  것을 `handle_stream_finish` ABORT 단일 표면으로 정리.
- **spans/blank 순서 교정** — continuation 블랭크를 spans 합성보다 먼저
  적용. 어긋나면 헤더가 부활·중복된다.
- **stale 바이트코드 purge** — ChzzkTube 시절 `__pycache__` 61건 제거
  (일부는 현행 소스와 mtime·크기 일치로 그대로 실행되고 있었다).
  바 글리프 진실: 확정 `━`/`╸`/`┈`, 펄스 `─`/`━` — `·` empty는 구 코드.
- **회귀** — 신규 3건(`test_live_relay`). Suite 1615 passed / ruff 0건.

### 2026-10-10 — v4.0.0 : 플레이리스트 내 단독 영상 URL 스마트 정규화 (fix/feat)

#### 변경

- **단독 영상 URL 플레이리스트 컨텍스트 제거 (`strip_playlist_context`)** — 유튜브에서 재생목록 감상 중
  '동영상 URL 복사' 시 포함되는 `&list=...`, `&index=...`, `&start_radio=...` 파라미터를 비디오 ID가 있는
  단독 영상(`youtu.be/<id>`, `/watch?v=<id>`, `/shorts/<id>`, `/live/<id>`)에 한해 자동 제거.
  사용자의 의도와 달리 재생목록 전체가 추출되어 다중 선택기가 뜨는 UX 당황을 해소하고 단독 영상으로 직행.
- **순수 플레이리스트 URL 보존** — 비디오 ID가 없는 순수 플레이리스트 URL(`/playlist?list=...`)은
  그대로 보존되어 전체 재생목록 다중 다운로드 기능이 온전히 작동.
- **통합 파이프라인 정규화** — UI 입력창(`run_analysis`), 컨트롤러 분석 시작(`spawn_analyzer`),
  타겟 파싱(`parse_targets`), 분석 워커(`AnalyzeWorker`) 전역에 일관되게 적용.
- **테스트** — `tests/test_url_normalizer.py` 신규 추가 및 관련 회귀 테스트 전원 통과.

### 2026-10-10 — v4.0.0 : 라이브 0% 동결·좀비·스위트 fail-fast 해소 (fix)

#### 변경

- **릴레이 `read1` 전환** — 블로킹 `read(256KB)`가 버퍼가 찰 때까지
  반환하지 않아 저비트레이트·시작 구간 틱·바이트가 멈췄다 (0% 동결 실측).
  `read1`은 가용한 만큼 즉시 반환 (EOF 계약 동일).
- **릴레이 킬 트리화** — bare `kill()` + suppress가 실패를 숨겨 취소 후에도
  ffmpeg가 터미널에서 계속 받았다. `kill_tree` + 생존 확인 + F12 기록.
  `kill_tree`는 Mock 대역에서 pid 타입으로 분기 (커널 호출 재귀 회피).
  `kill_live_process`도 동일 경로로 통일.
- **취소 DONE 무음** — 취소분 `live done (0.00 B)` DONE이 ABORT와 겹치던
  것을 `handle_stream_finish` ABORT 단일 표면으로 정리.
- **spans/blank 순서 교정** — continuation 블랭크를 spans 합성보다 먼저
  적용. 어긋나면 헤더가 부활·중복된다 (라이브 실측).
- **버스·브릿지 누수 차단** — 창 소멸 시 EventBus 6+6종 해제 +
  디스패처 리셋 + raw_log 브릿지 해제 (`unsubscribe_*` 신설).
  self.destroyed 자기 슬롯은 발화하지 않음이 실측 확정 — reaper 명시 호출.
- **teardown 경합 해소** — 디바운스 stray 워커(타이머 정지),
  기동 singleShot 무력화, conftest reaper 1회 멱등. 풀 스위트 fail-fast
  (`0xC0000409`) 및 QThread abort 소멸.
- **회귀** — 신규 7건(릴레이 3·버스 2·격리 2). Suite 1610 passed /
  33 skipped / ruff 0건.

### 2026-10-10 — v4.0.0 : 포맷·다중선택기 행간 밀집화 + 전체선택 분홍 뱃지 & 안내문 위치 고정 (feat)

#### 변경

- **선택기 내부 빈 줄 제거 및 밀집도 극대화 (feat)** — 포맷 선택기(`_combined_table`, `_dual_table`)의
  내부 빈 줄 4개(헤더 간격, 컬럼-데이터 간격, 가이드 간격) 및 다중다운로드 선택기(`format_entry_table`)의
  빈 줄 3개를 제거하여 정보 밀집도를 극대화. 상단 로그와의 분리를 위한 최상단 빈 줄 1개만 유지.
  헤더 축소(9→6)에 맞춰 클릭/호버 매핑 오프셋(`head = 6`, `row_ids[3] = "all"`) 동기화.
- **다중 선택기 전체선택 체크박스 분홍(`format_id`) 포인트 (feat)** — 다중 선택기 상단의
  `[•] all (n)` 전체선택 체크박스를 포맷 선택기 ID 뱃지와 동일한 분홍색(`format_id`, `#e8a7c3`)으로 점등
  (부분/미선택 시 `format_id_dim` 톤다운). 개별 데이터 행의 체크박스는 민트(`check`)를 유지하여
  상단 요약부와 데이터 목록 간의 시각적 계층을 통일.
- **상단 요약 바 `· Enter: confirm` 가이드 위치 고정 (feat)** — 메타데이터 카드(`card_field_widths`)와
  동일한 방식으로 목록 내 가능한 최장 ID(`vid+aid`) 및 최장 스펙 조합 너비를 동적으로 계산(`_format_summary_max_width`).
  현재 선택된 스펙 요약 뒤에 패딩을 채워 커서 이동이나 코덱 길이에 관계없이 `· Enter: confirm`의 시작 컬럼 위치를 불변으로 고정.
- **테스트 & 프리뷰** — `test_summary_bar_enter_confirm_position_invariant`,
  `test_entry_guide_row_is_dim_with_pink_box` 신규 반영 및 관련 126건 테스트 전원 통과.
  시각적 비교 프리뷰 HTML(`tasks/preview/picker_density_preview.html`) 추가.

### 2026-10-10 — v4.0.0 : 포맷 선택기 Proposal 통일 + YouTube Live 단일 컬럼화 및 오디오 처리 (feat/fix)

#### 변경

- **포맷 선택기 Proposal 디자인 언어 통일 (feat)** — `format_pick_proposal.html` 규약 반영:
  2칸 인덴트, 88자 구분선, 포맷 ID 분홍 뱃지(`[401+251]`, `[hls-1080p]`, `#e8a7c3`),
  활성 섹션 헤더 민트(`▸`, `#4ec9b0`), 딤 컬럼명(`#808592`), 선택행 민트 통일(`pick_sel`),
  영문 중복 가이드 제거. `emit()` 내 `spans` 공백 패딩 자동 보정으로 콘솔 적재 시
  글자별 색상 탈락 버그 원천 차단.
- **YouTube Live 단일 컬럼화 및 오디오 하이픈 유지 (fix)** — YouTube Live(`content_type == "LIVE"`)를
  오디오 auto 껍데기 분할표 대신 단일 컬럼화(Combined Table)로 렌더링.
  yt-dlp 메타데이터상 HLS 오디오 코덱이 미제공(None/unknown)인 경우 임의 추정(AAC 하드코딩) 없이
  정직하게 하이픈(`-`)을 유지하며, 메타데이터에 명시된 오디오 코덱이 존재할 때만 단일 행에 반영.
- **YouTube Live 오디오+비디오 병합 녹화 (fix)** — 사용자가 라이브 포맷(예: 270)을 선택했을 때
  `f"{v_sel}+ba/b"`로 최적 오디오를 함께 질의하고, `requested_formats` 다중 스트림 URL을
  FFmpeg에 각각 `-i`로 전달하여 비디오와 오디오가 온전히 병합된 MPEG-TS로 녹화되도록 보장.
- **테스트** — `test_format_picker_proposal_design.py`, `test_youtube_live_audio.py` 신규 추가
  및 관련 회귀 테스트 전원 통과.

### 2026-10-10 — v4.0.0 : 바 유지 정책 롤백 (fix)

#### 변경

- **유지(retain) 철회** — 성공 바 잔류 정책이 다음 작업 시드의 옛 블록
  덮어쓰기(이전 작업 증거 고침) 회귀를 냈다. finalize는 결론 전
  `close_slot` 제거로 원복한다. 배선 점검: close-miss는 새 줄 폴백이라
  닫기가 유일하게 안전한 격리 수단이다. `retain_slot`·`retain_component`
  흔적 제거, `merging…→done` 슬롯 갱신도 함께 철회 (유지 전제였음).
- **회귀** — 마감 계약 복원 + 콘솔 격리 테스트(`닫힌 슬롯은 다음 시드를
  못 낚는다`). 관련 green.

### 2026-10-10 — v4.0.0 : YouTube 라이브 오디오열 복원 (fix)

#### 변경

- **audio-only 미상 코덱 탈락 해소** — 라이브 HLS 오디오(233/234)는
  `vcodec='none'` + `acodec=None`(yt-dlp -F "unknown")이라 `has_a` 판정에서
  통째로 떨어져 오디오열이 `auto` 빈 껍데기였다. 비디오 없는 포맷은
  오디오 후보로 살리고 스토리보드(`mhtml`/`storyboard` note)만 제외.
  V-only + A 분리형이라 듀얼 페인은 유지 (결합 단일표 오판 금지).
- **미상 코덱 표기 `?`** — `normalize_audio_codec`의 미제공(None/`""`)을
  `?`로 (카드·`cli_format_desc` 하우스 스타일과 통일). `"none"` 문자열
  (오디오 없음, V-only 행)은 `-` 유지. 호출처 2곳이라 영향 없음.
- **리팩터** — run() 내 V/A 분할·정렬(U22/U23)·dedupe를 순수 함수
  `_split_youtube_av`로 추출 (동작 불변, 단위 테스트 직결).
- **회귀** — 신규 3건(`test_youtube_live_audio`). 관련 210건 green.

### 2026-10-10 — v4.0.0 : 작업 블록 브랜드 1회 + F12 3-Tag 인덴트 + 선택기 포커스 해소 + 포맷 프리뷰 (feat/fix)

#### 변경

- **작업 블록 브랜드 1회 (A)** — 하나의 작업에서 opener(분석 타이틀·▪ 배치줄)만
  브랜드 태그를 표출하고, 스펙·진행·경고·결론 등 후속줄은 `is_continuation=True` 선언으로
  TAG를 블랭크 처리하여 TUI 시각적 소음 제거. F12/파일 로그 토큰은 그대로 보존.
  완결된 VOD 100% 바는 완료 증거로 보존하여 결론줄과 함께 4줄 배치 형성.
- **F12 로그 3-Tag 인덴트 정렬 (fix)** — 창 너비 초과 시 자동 줄바꿈(소프트 랩) 및
  개행 본문/detail 서브라인의 들여쓰기가 타임스탬프(11자)에 걸려 태그 열을
  침범하던 결함 해소. `_VerboseLogView.get_hanging_format`의 인덴트를 34자
  (타임스탬프 11 + 3-Tag 20 + 공백 3)로 변경하고, `mirror_event_full`의
  서브라인에 23자 공백을 연결하여 총 34자 본문 시작 열로 정렬 동기화.
- **선택기 닫힘 포커스 복원 정상화 (fix)** — 포맷/재생목록 선택기를 닫을 때
  `_clear_pick_key_handler`가 `url_input.setFocus()`를 강제 호출하여 Qt QLineEdit의
  기본 포커스 동작으로 URL 텍스트 전체가 파랗게 블록 선택(Select All)되던 현상 해소.
  `deselect()` 및 메인 윈도우 본체(`self.setFocus()`)로 포커스를 넘겨, 선택 종료 즉시
  `Enter`로 다운로드를 기동할 수 있도록 사용성 개선.
- **포맷 선택기 프리뷰 디자인 언어 통일 (docs)** — `format_pick_proposal.html`을
  `entry_pick_preview.html` 규약과 동기화. 상단 요약 바 2칸 인덴트, 포맷 ID 분홍색
  (`#e8a7c3`, `LOG_COLOR_FORMAT_ID`), 선택 민트색(`#4ec9b0`) 통일, 활성 열 인디케이터
  (`▸`), 컬럼명 딤(`#808592`), 통합표(Case 2-A) 단일톤 및 중복 영문 가이드 제거.

### 2026-10-09 — v4.0.0 : POT 지연 기동 + Windows 개명 잔재 해소 (feat/fix)

#### 변경

- **POT 선행기동 폐지 (C)** — `_download_vod`의 무조건 기동을 제거.
  public 정상분은 서버 대기 0초, 봇 차단 실패 + 서버 다운일 때만 기동 후
  1회 재시도. 토큰 필요 판단은 yt-dlp POT 프레임워크에 위임 유지
  (PLAYER 정책·GVS lazy·게이트 후 클라이언트 추가 — 벤더 소스 실측).
  gated 영상은 main_window gate가 분석 info로 미리 띄운다. prewarm
  stage-only 정책 불변.
- **POT 진단 TUI 침묵 (A)** — `_ensure_pot_server_ready`의 `_log`를
  F12 전용으로. `starting/waiting/ready` 3줄이 TUI를 오염시키던 위반 해소.
  LogEvent passthrough 보존 (component_id·is_progress 유지).
- **Windows 개명 잔재 7건** — ChzzkTube 시절 stale `__pycache__`가
  엉뚱한 코드(ChzzkTube 경로)로 실행되던 것을 purge (traceback 위장 해소).
  POSIX 고정 단언 3건(`ejs/node`·`ffmpeg_location`·`yt-dlp` 경로)→Path 동등,
  exe 픽스처 2건(`ffmpeg.exe`·`node.exe`·`npm.cmd`), f5 `expanduser`
  격리 (Windows는 HOME 무시 실측), `cz-state` 하드코딩→tmp_path.
  `cz_*` 임시 prefix는 런타임 동작이라 유지.
- **고아 미러 6건 삭제** — 실종 모듈 잔재
  (`dialogs_countdown`·`header_bar`·`playlist`·`pot_manager`·`time_helper`·
  `tool_log`, untracked 생성물).
- **teardown abort 해소** — 디바운스(600ms) 펜딩 타이머가 teardown 펌핑에
  발화해 진짜 AnalyzeWorker를 띄우던 경합을 QThread.start 스파이로 확정.
  conftest autouse 회수 (타이머 정지 + 협력 중단 + 유한 대기, terminate
  금지). closeEvent의 다이얼로그 없는 부분 mirrors.
- **회귀** — 신규 5건(`test_pot_lazy_spawn`). Suite 1588 passed /
  33 skipped / ruff 0건. 잔여 실패 0건 (f5·v38·binary·provisioning·
  mirrors·analysis_retry 전량 해결; QThread abort 소멸).

### 2026-10-09 — v4.0.0 : 주석 과잉 정리 slices 1–6 (refactor)

#### 변경

- **역사·설명 에세이 제거** — 날짜·버전·실측·종전 연대기를 현행 제약 1~2줄로.
  `pot_coordinator` staged 35줄 블록(자기보호 중복 포함) → 2줄 등 7 slice,
  `minint/`+`tests/` 12파일 +83/−464 (net −381). 코드 불변.
- **stale 스펙 정정** — `=21`/`=32`/`4칸`/`5폭` 수식과 `[HH:MM:SS] STAGE │ …`
  포맷 서술을 TAG(8) 현행으로. 테스트 내 오기(`21자` 단언 vs `==8`) 포함.
- **F12 토큰 단일 진실** — 3중복 조립 → `log_emitter.f12_token` 1함수.
  구/신 출력 바이트 동등 assert 통과. dead 분기(`READY if ok else READY`,
  도달 불가 `else: DONE`) 제거.
- **전수 재측정** — 주석 ratio 0.239→0.226, 역사 마커 624→576,
  5연속+ 블록 185→174, `[…]` prefix 551→522 (동일 방법론, 중간 HEAD 이동 포함).
- **회귀** — slice별 targeted green, ruff 0건. 전체 suite 실패 2~3건은 실행마다
  명단이 바뀌는 순서依存 flaky로, 베이스(`b875338`) 대조군에서도 동일 발생.

### 2026-10-09 — v4.0.0 : TUI 태그 정정 + MAIN 블랭크 (fix)

#### 변경

- **F12 토큰 정정** — 앞 항목의 `[STAGE STATUS SCOPE]` 기록과 달리 대괄호 제거 +
  scope 8자화. `TAG_DISPLAY` 공용이라 세 채널이 같은 단어로 grep된다.
  (`[13:49:20] DEPS  FAIL  YT-DLP   download failed`)
- **브랜드색 9→7종** — `NODE` 제외(ENGINE은 흰색 규칙 — 같은 역할 내 색 분열 방지),
  `FACEBOOK` 흰색 강등(SOUP과 Δ28로 변별 불가). 팔레트 실측치 병기.
- **MAIN 블랭크화** — 시스템 고지는 태그 없이 blank + msg만 (`tag_display` 단일 진실,
  TUI·F12·파일 동일). `stage=SYS`는 토큰에 남아 식별 유지.
- **회귀** — Suite 1595 passed / 21 skipped / ruff 0건.

### 2026-10-09 — v4.0.0 : ENTRY 비디오 단위 + 틱 surgical (feat/fix/perf)

#### 변경

- **비디오 단위 다운로드** — 확정 시점 전개분으로 플리를 펼쳐 저장 (`download_urls`).
  Start 때 재전개(43요청) 제거, 결론줄 분모 `▪ n/145`, 타겟별 바 리셋 정상화.
  전개 실패분은 플리 URL 폴백 (구 동작).
- **폴더 2단** — `페이지/플리/파일`. page 없는 경로(단일 플리 등)는 단일 유지.
- **결론줄 선행** — `▪ 0/N`을 루프 전에 발행, 바와 동시 등장. 단일이면 조용.
- **오디오 코덱 선택** — audio on이면 컨테이너 드롭다운이 mp3/m4a/webm으로 갈아낌
  (off 복귀 시 기존 비디오값 복원). mp3·m4a는 `FFmpegExtractAudio` 변환,
  webm은 원본 유지. 종전엔 후처리 분기 자체가 없어 bestaudio 원본(webm)이 그대로 떨어졌다.
- **취소 잔여 정리** — DASH/HLS `-Frag` 조각 + 미병합 `.fNNN` 고아도 삭제. 완성물(`[id].ext`) 보존.
- **좀비 침묵** — 취소된 분석 워커의 비행 중 완료분은 틱 미발행.
  연타 취소→재입력 시 옛 틱이 새 세션 상태 블록을 옛 위치에 고착시켰다 (실측 재현).
- **틱 surgical** — 진행 틱은 문서 1블록만 재렌더 (reflow와 렌더 공유, 실패 시 폴백).
  4000줄 버퍼 틱 242ms → 0.03ms, 10Hz 점유율 ≈0%. 덤으로 `maxlen` 추방·슬롯 제거 때
  진행줄 인덱스 동반 수리 (장시간 세션 덮쓰기 방지).
- **회귀** — 신규·갱신 13건. Suite 1594 passed / 21 skipped / ruff 0건.

### 2026-10-09 — v4.0.0 : TUI 단일 태그 + 브랜드색 (feat)

#### 변경

- **TUI 2컬럼화** — `STAGE │ STATUS │ SCOPE │ MSG` → `TAG │ MSG` (TAG 8자 고정).
  STAGE/STATUS는 분류(색·문장이 이미 말함)라 F12/파일 전용 어휘로 격하.
  식별자(SCOPE)만 남긴다. 헤더 24자 → 11자로 메시지 예산 +13자.
- **TAG 풀네임** — `TAG_DISPLAY` 레지스트리: `YOUTUBE`·`CHZZK`·`TWITCH`·`TIKTOK`·`YT-DLP`·`FFMPEG`·`BGUTIL`….
  `CHZ`/`CHZZK` 중복은 표시층에서 통일, `FFMPE` 절단 버그 해소. F12·파일 토큰도 같은 표시명.
- **브랜드색 9종** — 태그 토큰에만, verdict 중립줄에만.
  에러줄은 태그 브랜드 유지 + 본문 빨강(어디서 났는지 즉시 식별), 복구줄은 전행 주황 덮어쓰기.
- **에러레드 완화** — `#FF5555` → `#E06C75` (대비 6.08 유지, YouTube `#FF0000`과 변별).
- **회귀** — 위치 단정 5→8자 갱신 + TAG/색 신규 계약 6건. Suite 1583 passed.

### 2026-10-09 — v4.0.0 : 로그 어휘 신뢰성 복원 (fix)

#### 변경

- **F12 어휘 토큰** — F12 창·영구 로그에 `[STAGE STATUS SCOPE]`(5자 폭) 전주.
  발행 53%(175/330행)가 F12 전용인데 창에 어휘가 없어 "어느 단계·무슨 상태"를 판단할 수 없었다.
  토큰은 미러가 투영할 때만 붙는다 — 단일 발행-이원 투영 계약 무변경, 발행자 수정 0건.
  (`log_mirror._header_token` 신설 · `raw_log_handler._dispatch` 파일 기록 병행)
- **WARN가 거짓말하던 결함** — `emit_error_warn` 독스트링은 "주황은 status=WARN이 책임진다"고 했지만
  색은 오직 verdict 플래그(`degraded`/`rebuild`)로 정해져 플래그를 안 세우는 WARN는 전부 흰색이었다
  (실측: TUI WARN 14행 중 흰색 9 · 빨강 2). `emit_error_warn`에 `degraded=True`를 세워 태그가 색을 예측하게 한다.
- **어휘 재배정 7건** — 흰색 고지 `WARN` → 사실에 맞는 태그로:
  `ready — input unlocked`→READY · `update cur→latest`→RUN · `blocked — analysis failed`→SKIP ·
  `digest changed`→RUN · `chzzk live offline`→OK · `batch finished`(is_error)→FAIL ·
  `raw_log queue overflow`(is_error)→FAIL.
- **회귀** — `test_verbose_log_grid`·`test_tool_log`의 C2 시절 F12 단정 4건을 새 계약으로 교체.
  Suite 1495 passed / 18 skipped / ruff 0건.

### 2026-10-09 — v4.0.0 : ENTRY 배치 v2 (feat/fix)

#### 변경

- **시간 backfill** — duration 없는 항목 개별 probe, `analyzing... (n/N)` 제자리 갱신.
  실패는 미상으로 계속, ESC 중도 취소 지원 (명시 플래그).
- **중첩 전개 선행 일괄** — YoutubeTab 항목 분석 시 전개, `expanding... (n/N)`.
  확정줄 이중 분모 `▪ 43/43 playlists selected (67 videos)`.
- **선택 총시간** — `▪ 11m · 1/80 videos selected`, 부분은 `≈` (카드 관례).
- **실패 잔류 정리** — 새 분석 기동 시 직전 FAIL 블록 제거, 경계 개행 유지.
- **폴더 감싸기** — 플리/페이지 출처 항상 폴더, 충돌 ` (1)`, 인덱스 prefix 설정 (기본 off).
- **배치 결과 1줄** — `▪ 3/80 downloading... (3 success 0 fail)` 갱신, 개별 제목줄 F12로.
  최신 파일 클릭-열기는 결과 슬롯이 승계.
- **파일별 진행바** — 타겟 전환 시 0 리셋 + 제목 표시 + finished 확정 100.
- **에러 단일 표면** — 작업당 결론 1줄, 개별 ERROR·실패 요약은 F12로.
- **에러 형식 통일** — 전 방출점 `emit_error_standard(원인, 원문)` (원문은 detail 보존).

### 2026-10-09 — v4.0.0 : TUI 행 기하 소유권 이전 (feat/fix)

#### 변경

- **행 높이 고정** — `TuiTextDocumentLayout`이 `y = row * ROW_H(18)` 강제.
  FixedHeight 4경로 사망 확인 후 stock 튜닝 종료. CJK·반각·이모지 전행 균일 (파일럿 실측).
- **폴백 축소 삭제** — `_calibrate_emoji_font`·`detect_emoji`·`_split_runs` 제거
  (약 200줄). 전량 원본 크기 렌더, 풀사이즈 이모지 실측 승인.
- **화면 멈춤 해소** — `updateBlock`/`update` 미발행 시 버퍼만 자라고 클릭·Alt+Tab 때만
  살아났음. 변경 블록 repaint 예약 추가로 해소.
- **드래그 폭포 해소** — `frameBoundingRect` 미구현 NotImplementedError 연쇄를 구현으로 해소.
- **기동 사망 해소** — 생성자에 문서 미전달 시 hover 즉사 + 미조판 줄 C++ 접근 40% 사망.
  eager 조판 + 생성자 전달로 해소 (기동 6/6 생존).

### 2026-10-09 — v4.0.0 : 분석카드 팔레트 B안 + 긴 제목 다운로드 진행 (feat/fix)

#### 분석카드 팔레트 (B안 확정)

- 종류별 색 — pick `.t-*` 어휘를 카드로 확장: VOD 파랑·SHORTS 주황·
  LIVE 민트·Playlist 연보라·CLIP/AUDIO slate 유지.
- ID+괄호 서브톤(`#808592`, 배경 5.26:1 AA) — 라벤더는 Playlist 전용으로
  이관 (`LOG_COLOR_KIND_PLAYLIST`). slate(`#565F89`, 배경 3.14:1)는
  가독성 미달로 기각.
- 가용성 표기(`VOD (public)`) 폐지 — 기본값은 정보가 아니고 제한(멤버십·
  연령)은 쿠키 팝업+에러 로그가 이미 알린다. 판정 로직은 그대로 둔다.
- 계약 테스트 갱신 — ID 색 계량(`test_spec_id_accent`), 역할 분리
  (`test_spec_spans`), `(public)` 기대 4건 삭제. 부수 발견: 구
  `asr_slot` assert는 avail 괄호를 재고 있었다.

#### 긴 제목 ENAMETOOLONG 진행 보장 (fix)

- 120자 한글 제목이 373B로 나가 빨간 FAIL이 떴다 — 자르는 곳이 어디에도
  없었다 (yt-dlp 무trim, `trim_file_name`은 문자 단위라 CJK에 무용).
- `fit_filename_stem` 200B 예산 (UTF-8 경계 절단) — 치지직·라이브는
  접미사(`[id]`)를 보존하고 제목분만 축소.
- YT는 정상 경로 무변경 — 초과 판정(errno 36/63·문구) 시에만 짧은
  템플릿(`%(title).50s [%(id)s]`)으로 1회 재시도한다.
- `tui_specimen.html` 전수 합본 175줄로 갱신 (실측 렌더 경로).
- 후속 조정 — CLIP은 숏폼으로 SHORTS와 동색(주황). 해상도는 VOD 파랑과
  겹쳐 중립 회백(`#b0b6bc`, 배경 9.5:1)으로 분리, 불릿만 파랑 유지.
- ENTRY 쇼츠 주황 — 분류기는 video|Playlist만 내므로 탭 소속 승격
  (`apply_tab_kind`, 개별 URL 추측 아님·BUG-18 회피). pick표 `[shorts]`
  주황, 확정 `▪ n/m shorts selected` 분리 (`entry_confirm_unit`).
- 오디오 원본 추적 — analyzer가 버리던 `language`(+선호도) 유지.
  U23은 선호도 10 우선·max-suffix 폴백. 카드 `(399·251) [ko]`
  (base itag+태그, 미상시 번호 유지). best-audio는 `format_sort lang` 명시.
- ID B안 철회 — 서브톤은 코덱과 동색이라 미적용처럼 보임. 라벤더 복귀
  (ID+괄호+태그). 기능 회귀 없음.
- ID 분홍 확정 — 배경 9.95·값색 1.62·최소ΔE 76. Playlist 연보라 유지.
- 리드(▪·해상도) 스틸 분리 — VOD 파랑과 동색이라 합쳐 보임.
  `#a9b8d0`(배경 9.68·값색 1.67·파랑과 ΔE 65). 중립 회백안은 폐기.
- 카드 `·` 구분자 dim 통일 — asr `·`는 회색인데 v/a 경계만 흰색이라
  한 줄에 두 색이 섞였다 (drc 라인 실측). ID 그룹 내 `·`는 분홍 유지.
- ENTRY 미선택행 톤다운 — 일괄 회색이 아니라 `_dim` 접미사로 동일 hue를
  낮춘다 (dim/subtle·포커스 마커는 유지). 렌더가 base색에서 파생.

#### 프리뷰 현행화 (docs)

- `tui_errors.html` 60줄 — 분류 22종 + 비-코드 원인 + 프로비저닝 +
  free-form + 브리지 원문 + WARN 15종 (전량 실측).
- entry pick 3종 + `format_pick_preview.html` 재생성 (tWez_36Zs6I 실표).
  `format_pick_proposal.html`·`card_pink_proposal.html`은 결정용 초안
  (분홍 채택으로 후자는 소멸).
- `palette.html` 37줄 — 현행 29종 실사용 예시 + 후보 8종 판정.

### 2026-10-09 — v4.0.0 : ENTRY 선택 다운로드 v1 + TUI 회귀 7건 (feat/fix)

#### ENTRY 선택 다운로드 (신규)

- 플리·채널·txt 배치: `Select` 버튼으로 항목 체크리스트 오픈.
  디폴트 전체선택(opt-out), `[video]`/`[Playlist]` 구분, 재생시간 표시.
- 조작: ↑↓ 이동, →선택, ←해제, Space 전체토글, Enter 확정(다운로드 아님),
  ESC 망각. 마우스 클릭 토글 (체크박스 범위만).
- 확정은 저장만 — Start가 확정 subset 다운로드. 세대·URL 바뀌면 무효.
- 확정 후 카드 2행 `▪ 3/11 videos selected` 갱신.
- txt 줄은 종류 판별 후 entries, 무효 줄 조용 제거. 단일 영상은 기존 Format 유지.

#### 변경·수정

- **E** 분석 영구 정지 해소 — 버스 결과(2홉)가 finished(1홉)보다 늦어
  유령 폐기됐다. 자연 종료는 참조만 해제, 상태는 결과 핸들러가 닫음.
- **F** F12 2행부터 강제 들여쓰기 해소 — 버퍼 줄은 독립 항목, 블록 마진 제거.
- **G** heal 로그 `tag` 누락 7곳 — 진짜 403이 `dispatch error: raw() missing...`으로
  덮였다. 이후 403 최종줄은 `bot check → retry with PO token (F12)`.
- **H** 단일 타겟 결론 F12행 — 빨간 3연타(원인+개별+batch) → 2연타.
  취소 ABORT 결론도 동일 (즉시줄이 피드백 담당).
- **I** 플리 카드 2행 — 1행 제목만, 2행 `▪ 총재생시간 · 구성`
  (`▪ 18m 12s · 11 videos`, 섞이면 `▪ 40m · 9 videos · 2 playlists`).
- **J** 24시간 라이브 분석 불가 해소 — 경량 스킵(hls/dash)이 매니페스트 전용
  영상을 전멸시켰다. NO_FORMATS + 스킵 적용 중에만 스킵 해제 1회 재시도.
- **K** 완료줄 클릭 → 파일 노출 배선 (emit만 있고 구독자 없던 반쪽 기능).
- **L** 체크박스 `[•]` (Cascadia 내장, 동일폭 실측) + 민트 + 가이드 subtle +
  호버 손가락 커서 (텍스트 선택 유지).
- **M** 반각 카타카나·한글자모 행 팽창 해소 (네이티브 17~20px 실측 → 축소 범위 편입).
- 파일럿 stub 수리 — hover/press_key/widget_info 구현, `launch_app` 삭제.

### 2026-10-08 — v4.0.0 : 화면기록 실측 4건 — A·B·C·D (fix)

#### 변경

- **A** 음수 속도 해소 — `SpeedWindow` 표본이 **스트림별** 누적바이트라
  399(2GB) → 251(18MB) 전환 순간 `b1-b0`이 -2GB급이 되었다
  (카드에 `-178412114.77 B/s`). 스트림 전환 시 `reset()` 호출
  (`emit_progress_tick`) + `speed()` 음수 0 클램프
- **B** `100%` 고착 해소 — 분모(`total_bytes`) 불명 시 직전값 동결이
  오디오 18MB의 100%를 2GB 비디오에 붙여 100초간 "완료"라면서 표시.
  99.9로 클램프 — 완료 표시는 완료 줄의 몫
- **C** 표시 ID 단일 출처 — 카드 `(401·251)` · 표 `251-21` · 완료줄
  `[244+251-21]` 3갈래. `base_format_id` 접미사 제거를 **표시에서 폐지**
  (표가 접미사를 붙여 보여주므로 카드가 표에 없는 ID를 제시했다).
  `_display_id()`가 카드·표·열폭 산출을 모두 소유
- **D** 취소 정리 glob 이스케이프 — 제목에 `[]`(예: `[26.10.01] … [xfjwwR_SNYM]`)
  가 있으면 glob이 문자 클래스로 해석해 0건 → 취소 후 241MB `.part` 잔류.
  `glob.escape()` 적용

#### 실측 근거

사용자 제공 화면기록 2026-10-07 (23:18:31 / 23:22:59, 147s + 128s).
프레임 추출 → 카드·표·완료줄 3자 표기 비교 → Downloads 폴더 .part 확인.

#### U24 계약 정정 (§3-9)

`base_format_id` 표시 단축(U24)을 **폐지**했다. 근거 "원본 필터 후 itag당
1행이라 접미사가 소음"이 유튜브에는 성립하지 않았다 — 표의 행은 하나인데
**표가 접미사를 붙여 표시**한다. 함수는 치지직 ID 정리에 쓰려면 되살린다.
정정 근거는 `test_card_widths`·`test_spec_spans` docstring에 기록.

#### 검증

- `1460 passed, 21 skipped, 1 warning` / `ruff check` clean
- 가드레일 §56–§58 고정

### 2026-10-07 — v4.0.0 : 잔여 부채 해소 — R1·R4·R8 (fix)

#### 변경

- `classify()` CLI ingest 전용화 (R8) — `classify_cli_stderr` 개명,
  `_wrap_exception`은 타입 코드만 (`DownloadError`/`ExtractorError`→
  `EXTRACTOR_FAIL`, 그 외 `UNKNOWN`). heal은 `dep_fault` 담당 (ADR-020)
- `.fNNN` 파일명 정규식 폐지 (R1) — 병합 결정 지점 명시 (`_merge_expected`,
  입력 구조 `audio_only` 부정, R6 selector 재매칭 금지 준수).
  PP 후크는 결합 info 전용이라 선별 불필요. yt-dlp 2026.8.19 본체 대조
  (`process_info` requested_formats 분기 + `common.py run_wrapper`)
- 사망 문자열 색분기 2건 삭제 (R4) — `[v]`·`| 용량:|` 발행자 0건.
  잔여 외부 분기(`[+]/[~]`, 트리)는 유지 (삭제 시 외부 출력 무색 변경)

#### 이유

감사 잔여 3건. R1은 `.f1080.` 포함 제목 오은닉 위험 제거가 실익.
R8은 문자열 heal 오탐 구조 차단. R4 잔여는 외부 passthrough 전용으로 확정.

#### 검증

- `1447 passed, 21 skipped, 1 warning` / `ruff check` clean
- 가드레일 §52–§54 고정

### 2026-10-07 — v4.0.0 : 실측 6차 — 오디오 정렬·원본·표기·스크롤 (fix)

#### 변경

- 오디오 정렬 코덱 랭크 우선 (U22) — `(abr, rank)` → `(rank, abr)`.
  `audio_quality_key` 단일 출처. opus 128k(251)가 AAC 129k(140)를 이긴다
- 오디오 원본 트랙만 (U23) — itag별 최대 접미사 생존 (`-1`, `-20`).
  태그 없이 구조로 판정, 순서 유지, 빈손 폴백. 언어 설정은 YAGNI
- 포맷 ID 표시 단축 (U24) — 베이스 itag (`251-1`→`251` 표시, 매칭은 풀 ID).
  `base_format_id`, 카드·표 공통
- 선택기 스크롤 점프·추적 (U25) — reflow 위치 보존, 선택행 뷰포트 추적
- 스티키 바텀 (U26) — 바닥(+2px)에 붙어 있을 때만 새 로그를 따라감

#### 이유

사용자 실측: 비트레이트 정렬이 고음질 opus를 묻음, 자동더빙 트랙 노출
(`-0` [id] dubbed-auto), 접미사 소음, 표 이동 시 바닥 점프 + 화면 밖 선택
미추적, 위를 보는 중 백그라운드 로그에 끌려내려감.

#### 검증

- `1445 passed, 21 skipped, 1 warning` / `ruff check` clean
- 가드레일 §46–§51 고정

### 2026-10-07 — v4.0.0 : 실측 4·5차 — 포맷표·카드·취소 (fix)

#### 변경

- 치지직 포맷 데이터 (U11) — m3u8 `CODECS`/`FRAME-RATE` 실측 파싱 (fps=0·H264/AAC
  하드코딩 폐기), live `hls-{height}p`·클립 인코딩명 단축 ID, VOD ext/proto 보강
- 포맷 행 V+A+proto 기억 (U12) — `FormatRow.acodec/proto`, analyzer ext/protocol 통과
- 결합 단일표 + 동적 열폭 (U13) — V+A 한 행이면 `yt-dlp -F`식 단일표
  (ID EXT RES FPS TBR PROTO VCODEC ACODEC), 열폭 행 최장 기준, 클릭 매핑 동기화
- 선택행 민트 (U14) → 좌우 독립 민트 (U18) — 줄별 spans로 열 구간만 칠함
  (선택=민트 고정, `>`=포커스), 클램프 맞춤 절단, reflow 복원
- 카드 KIND 전진 + 빈열 붕괴 (U17) — `▪ 1080p60 VOD … (PD_…)`, 빈 abr/asr 패딩 제거,
  IDs 꼬리공백 삭제 (꼬리공백이 `endswith` spans 검증을 깨서 카드 무색되던 회귀 수정)
- 포맷표 ACODEC 카드 통일 (U19) — `normalize_audio_codec`을 `short_codec`에 위임
- VOD·클립 출력 경로 (U15) — `download_path` 합류 누락 수정 (CWD 낙하)
- `_http_download` 취소·진행·부분삭제 (U16) — 매 청크 취소 확인 (ESC 런어웨이 수정),
  %/펄스 틱 (DL 슬롯), 취소 시 부분 삭제 후 `UserCanceledDownload`→ABORT
- 라이브 FFMP 홍수 차단 + 취소분 리먹스 (U20) — `frame=`/`Opening`/MOOV 버스 제외,
  취소 시 temp.ts를 mp4/mkv로 copy 리먹스
- Select는 저장, 다운로드는 Start (U21) — 확정 자동시작 폐지, `_picked_format` +
  Start 적용 (URL 불일치 시 auto)

#### 이유

사용자 실측 (치지직 live/clip/VOD 3종 + 유튜브 분할표): FPS·ACODEC 공란, 장문 ID,
`auto` 빈 오디오열, `downloading...` 정지·CWD 낙하·취소 무시 런어웨이,
TUI·F12 frame= 홍수 + 펄스 매몰, 취소 temp.ts 잔재, KIND 밀려남, 선택 전염,
Select 자동 다운로드.

#### 검증

- `1439 passed, 21 skipped, 1 warning` / `ruff check` clean
- VOD `PD_…`는 neonplayer 표현식별자 (코덱 아님) — 유지가 정답. 클립 FPS는
  API 미제공이라 `-` 유지. `hls-N` 인덱스는 yt-dlp 내부 명명이라 `hls-{height}p`로
  동등 역할 (짧고 유일하고 매칭 불변)

### 2026-10-07 — v4.0.0 : 실측 2·3차 — 선택기·치지직 다운로드 (fix)

#### 변경

- 선택기 무음·버튼 요동·메타 요동 (U1–U3) — preflight 힌트, Start 고정 +
  Format↔Select 6자 상태머신, 분석별 최대폭 (`card_field_widths`)
- 스폰 규약·버튼 잠금·선택기 상태머신·F12 컬럼 제거 (U4–U6, C2 개정) —
  `_spawn_existing(log_func=)` 정렬, `_open/_close_pick` 단일 전이, F12 창
  layer/module 삭제 (파일 유지)
- 치지직 전수 SKIP 수정 (U7) — 존재하지 않는 최상위 `stream_url` 요구를
  포맷별 `url` 선택으로, `/live/`는 라이브 핸들러 확인 후 위임
- 라이브 펄스바 (U8) — 바운스 헬퍼 core 승격 (`make_bouncing_bar`), 녹화 틱
  DL 슬롯 제자리 갱신 + F12 제외
- 장문 ID 표시 단축 (U9) + F12 들여쓰기 실측 (U10) — 버퍼 11공백 + 뷰 행잉 정상

#### 이유

사용자 실측: Format 무음 무시, 버튼 6자 요동, 메타 요동, 전 다운로드 실패
(스폰 시그니처), 치지직 3종 전수 `no stream url` SKIP.

#### 검증

- `1420 passed, 21 skipped` / `ruff check` clean

### 2026-10-07 — v4.0.0 : 목록 F — PO·bgutil·빌드 계약 (fix)

#### 변경

- 루트 TODO P1–P16 → 목록 F 편입, 원본 archive화 (F 편입)
- PO 토큰 플러그인 수급 등록 (F2) + 직접 주입 삭제 (F3, ADR-008)
- 플러그인 부재 빌드 경고 1줄 (F1) · 환경 불변식·버전 단일성 계약 (F5)
- bgutil 폴더 개명 + 레거시 trash 정리 (F6, 재수급 일원화 — F7 결정)
- npm 판정 manifest 위임 (F8) · CI 4 job frozen+locked (F9)
- 구명칭 정리 (F10) · 루프백 바인딩 계약 (F11)
- 설치 파일 해시 2층 대조 + 안내 조사 (F12) — boot stat-only, full은
  provision 후 + exec 실패 시. bgutil 산출물 포함, build마다 재기록

#### 이유

POT/의존성 discovered work — 플러그인 기생 차단, 빌드 재현성, 스폰 규약.

#### 검증

- suite green / `ruff check` clean (per-commit)

### 2026-10-07 — v4.0.0 : 목록 C·D·E·R 잔여 (fix)

#### 변경

- F12 무절단 감사 (C3) — finalizer detail 단일 발행 보존
- 레거시 고정 테스트 정리 원칙 + C4 — 뷰 트림과 detail 보존 분리
- watchdog 절대 상한 90s (D2) · repair 가시화 (D3)
- Format 버튼 + pick 자동분기 폐지 (E3) · 고정폭 분석 카드 + 역할 4색 (E4,
  오디오 샘플레이트 포함)
- 네트워크 실패 타입 코드 (R2) · 버전 동행 검사 (R3) · 코드 흡수 마커·enum·
  구조 입력 (R5–R7) · 바 spans 글리프 재파싱 제거 (A-F5)

#### 이유

census 잔여 구조화 — watch (28·C1·D4) 와 부채 (R1·R4·R8) 는 유지.

#### 검증

- suite green / `ruff check` clean (per-commit)

### 2026-10-07 — v4.0.0 : 목록 A·B 완수 + 역파싱 잔여 구조화 (fix)

#### 변경

- 목록 A 완수 (A1–A16): executor 단일발행 체인 (A1·A2·A3) · excepthook 버스 병행 (A4) ·
  세션 경계 F12 병행 (A5) · 은폐 의심 26건 전수 정당 (A6, 변경 0) · CORRUPT 분류 (A7) ·
  단일발행 3계약 (A8) · to_tui 원칙 (A9) · F12 자기지시문 분리 (A10)
- 목록 B 완수 (B1–B8): ProbeResult (B1) · 클릭 userData+35공백 토큰 (B2) ·
  finalizer 분류 강제 (B3) · 봇 단일화+ChecksumMismatchError (B4) ·
  spans 첫 구현 (B5) · 구조 취소/카운트/enum (B6) · definitive/hook skip/분리/enum (B7) ·
  죽은 파서 삭제+구조 키 (B8)
- 재조사 (RECENSUS): 기존 35건 해소 확인 + 신규 9건 → R1–R8 백로그
- 잔여 부채: R2 네트워크 코드 · R3 버전 구조 · R5 터미널/봇 코드화 · R6 selector 구조 ·
  R7 YtdlpCode · A-F5 바 spans (유지: R1·R4·R8 + B-F4·B-F6·A-F2)
- D2 watchdog 절대 상한 (90s) · D3 repair 가시화 · E3 Format 버튼+pick 폐지 ·
  E4 A안 고정폭 카드 (▪ + 역할 4색)

#### 이유

- TUI=HUD, F12=원문 창고 분리 확정 (사용자 결정 2026-10-07)
- 완성 문자열 역추론 제거 — 발행 시점 구조 확정으로

#### 검증

- `1319+ passed, 33 skipped` / `ruff check` clean (기준선 실패 5건 별도)
- VOD 1건 실측·카드 육안은 사용자 확인 대기

### 2026-10-07 — v4.0.0 : 포맷 선택기 입력·세대·표 렌더 수정 (fix)

#### 변경

- pick flow deep 폐기 (D1) — `deep=True` 재분석 삭제, light 결과 재사용. 6연속 프로브로
  추출 경로 무죄 확인 (순수 1.3s → 앱 opts 1.6s → 워커 1.8s → 연속 1.4s → QThread 1.8s →
  컨트롤러 1.5s). m3u8 간헐 hang + heartbeat 연장이 굳히는 구조 제거
- 분석 세대 가드 (D5, 크리티컬) — 기동마다 seq+1·성공 시 각인. 표·카드·선택은 동일 세대끼리만.
  표 열린 채 새 분석 오면 표 교체. 분석 중 캐시히트 금지
- picker 입력 3층 — url_input 가로채기 → 포커스 탈취·URL 잠금 → 앱 전역 가로채기
  (Tab 전 화살표 사망의 원인: QLineEdit 커서 이동 선점). 확정/취소/타임아웃에 해제
- 마우스 선택 — 블록 행번호 표시 + 클릭→행/좌우 매핑 + 카드 연동
- 선택-메타 실시간 연동 — 이동키마다 분석 카드 2행을 현재 선택으로 갱신
- 표 재설계 — 단일 쐐기·`(Focus)` 폐지·빈 패딩·구분선+키 가이드·TUI 전용 직삽·공용 헤더·ID 8폭
- verbatim 블록 — 완성 조판은 파싱·그리드 제외 (`LogEvent.verbatim` + 행번호 표시)

#### 이유

실측: 유령 표·0열 침범·결론줄 바·skip 미판정·결과 4줄·세대 혼합(144p 카드에 1080p 선택).

#### 검증

- `1259 passed, 21 skipped, 1 warning` / `ruff check` clean
- pick 표 즉시 표시·키/클릭 실측은 사용자 확인 대기

### 2026-10-07 — v4.0.0 : 다운로드 판정·포맷 선택기 수정 (fix)

#### 변경

- 성공 다운로드 FAIL 오기록 수정 (A0) — `_emit_vod_success` 등 5곳의 `raw(EVENT)` 1인자 호출이
  `TypeError`로 죽으면서 성공이 실패로 집계되던 경로. `raw("dl", evt)` 형태 + `url=` kwarg 제거 + 회귀 3건
- yt-dlp logger TUI 게이트 (C1) — warning/error만 TUI, `[info]` 작업 내역은 F12 전용
- pick flow deep 폐기 (D1) — `deep=True` 재분석 삭제, light 결과 재사용. m3u8 간헐 hang + heartbeat 연장
  구조 제거 (6연속 프로브로 추출 경로 무죄 확인 후). `sb0` 표 제외
- picker 첫 렌더 버스 폴백 (유령 표) · 분석 카드 2행 들여쓰기 · 결론줄 바 제거 (DONE 포함)
- skip 판정 — `nooverwrites` + 스킵 목격/바이트 계약 + dispatch 집계. 기존 파일은 `skip: 1`
- 결과 1줄 병합 — pp 완료줄 F12로, `title [fmt] (size)` 단독. `downloading...`은 바 슬롯 seed로
- verbatim 블록 — 발행 완료 텍스트는 파싱·그리드 제외 (`LogEvent.verbatim`)
- 표 헤더 공용줄 + ID 8폭 (`250-drc` 절단 해소)

#### 이유

실측 5문제: 성공인데 `fail: 1`, tick 40줄 범람, 유령 셀렉터, 0열 침범, 결론줄 바, skip 미판정, 결과 4줄.

#### 검증

- `1244 passed, 21 skipped, 1 warning` / `ruff check` clean
- pick 표 즉시 표시·`skip: 1`·`success: 1`은 사용자 실측 대기

### 2026-10-07 — v4.0.0 : 로그 정책 선언 완성·발행점 전수조사·문서 정합 복구 (docs)

#### 변경

- `LOGGING_POLICY.md` — §1에 생산 시점 세그먼트 발행 방법론 (`(text, style_role)` spans, 파일/F12는 text만, TUI는 역할 매핑) + "TUI는 로그가 아니라 HUD다" (에러도 상태 한 줄, 원인은 `detail`/F12). §5.1 `LogEvent` 스키마에 `spans` 추가, §5.2 8대→9대 철칙 (제9원칙: 렌더러 역추론 금지 — `[251-0 OPUS 129k]` `isdigit()` 탈락 실측 반례), §4 Clean 2-Line 토큰 발행 규칙, §5.2-7 TUI 액션 문구(`check logs (F12)`) 분리
- `LogEvent.spans` 필드 실장 (`core/diagnostics/log_event.py` — `tuple[tuple[str, str], ...] | None`, 위치기반 생성 0건이라 스키마 위치 그대로)
- `design_philosophy.md` — §10 TUI 행에 HUD 규정, 중복 `### 10.1`을 `### 10.2`로 renumber
- `planner.py` digest WARN에 `is_status` 부여 — 재수급 사유(`digest changed — updating`)가 TUI에 닿지 않던 숨김 회귀 수정 + visibility 테스트
- 발행점 원값 3분류 전수표 (`tasks/reports/20261006_EMISSION_POINT_CENSUS_V2.md`) — 244행 발행 + 버스 우회 직접기록 4건 별도 목차 (`main_window` 세션 경계·종료 정리 실패·excepthook). 스크립트 생성, 케이스 버그(`none`/`None`) 1건 실행 추적으로 수정
- 역파싱 전수조사 (`tasks/reports/20261006_REVERSE_PARSING_CENSUS.md`) — 확정 35건 (UI 9 · core 6 · pipeline/workers/control 12 · infra 8), 위치·스니펫·취약점·spans 개선안
- 활성 플랜 정리 — `[12]` Task 7 실측 검증 후 체크+아카이브 (console pivot 확정), `[13]` 7건 정정 후 아카이브 (테스트 파일명·T23 ID·verdict 추기·비대칭 해소·스냅샷 원칙·T22/23 확장). `tasks/active/` 빈 상태. `todo.md`는 T28 1건 + T29–T33 계획 스택
- 아키텍처 5문서 drift 정정 (150+/111-) — `POTCoordinator` 승격 반영, `evaluate()`·15초 폴백·`ui/progress_bar.py` 소멸 서술 제거, EventBus E3/E5/E10-12 발행·구독 뒤집힘 반영, `Gate` 3값·`State` 5값, 모듈표 현행화

#### 이유

F12에서 TUI 냄새 로그 목격 (사용자 실측) — 단일 발행 통일 후 남은 레거시 관행 전수조사. 렌더러가 완성 문자열을 정규식으로 되읽어 `[251-0]` 강조가 깨지는 것을 실측 확인했으므로, 방법론을 문서에 선언하고 위반 35건을 목록화했다. 문서는 코드 진화(orchestrator API, coordinator 승격, EventBus 구독)를 따라가지 못하고 있었다.

#### 검증

- `1235 passed, 21 skipped, 1 warning` / `ruff check` clean
- 포맷피커 59건·로그 진단 23건 targeted 통과, EventBus·POT 심볼 grep 재대조 0건 잔재

### 2026-10-06 — v4.0.0 : bgutil 2단계 정합·죽은 미러 제거·빌드 진행 배선 (fix)

#### 변경

- `Verifier.verify()` 무결성 게이트에서 SERVER 타입 제외 (Task 22, AD-8) — 1단계(소스 배치) 완료 신호에 2단계 산출물(`server/build/main.js`)을 요구해 heal 실패 → startup 중단 → prewarm 미도달이던 사슬 해소. 빌드 산출물 기준은 L0 판정·스폰 전 검사에 유지
- `_detect_missing` 소스/빌드 결손 구분 (Task 23) — 소스만 있고 빌드만 없으면 bridge 재수급 스킵, prewarm 위임. 동일 소스 2회 다운로드 + 바 100→0 리셋 해소
- coordinator ↔ executor `component_id` 통일 (bridge 경유 3종 → `deps_X`) — WARN·마감이 진행 슬롯에서 제자리 확정 (§2.5). ffmpeg 구경로는 bare 유지 (Task 17)
- 죽은 개인 계정 미러 제거 (Task 16) — `github_minint_ffmpeg` (매 기동 404) 삭제 + 거짓 주석 정정. BtbN/homebrew 순서 불변. `test_macos_static_ffmpeg_mirror.py` → `test_ffmpeg_mirror_chain.py` 개명, 제거 고정 테스트로 교체
- `server staged — lazy standby` TUI 제외 (latest 정책) — F12/파일 전용, READY가 준비를 말함
- 서버 빌드 진행 배선 (Task 24) — `_run_and_stream_log`가 자식 출력 키워드 라인을 phase별 슬롯 진행 이벤트로 전달. 마감 2줄(`npm complete`/`build complete`)에 pct/bar 탑재. census/스레드 기계는 오버엔지니어링으로 폐기 (사용자 리팩토링 채택)
- 리팩토링 fallout 수정: npm-cli.js 우선 해석 복원 (NPM_MISSING 회귀 — `bin/npm.cmd`는 정규화 배치에 없음), `proc_registry` 전달 복원 (좀비 회귀, §7.3/Followup-2), `timeout=0` 무한행 수정 (`is not None`), 소켓 락 테스트 마이그레이션 (stale 파일 상태 소멸 — OS 회수로 대체)
- `pot_coordinator.py` 허위 주석 정정 ("bridge로 빌드" → 1단계 소스만, 빌드는 prewarm)

#### 이유

Task 2 게이트가 단일 단계 전제로 설계되어 2단계인 bgutil에 과적용됐다. 문서 선언(1단계 success=True 전제, 빌드 미완 WARN+통과, 빌드는 prewarm 수행)과 충돌해 WARN이어야 할 상태가 FAIL로 닫히고 prewarm에 도달하지 못했다. 기준(빌드 산출물)이 아니라 게이트 적용 범위가 잘못됐으므로 SERVER 타입을 제외하고, 빌드 판정은 문서상 위치(L0 WARN, `needs_build`, 스폰 전 검사)에 남겼다.

#### 검증

- `1190 passed` + 5 failed (전부 베이스라인 사전 실패 — Windows 경로 구분자, 스태시 동일 재현) / `ruff check` clean
- 실측: `server/` 제거 기동 → `provision complete` → prewarm 빌드 → READY 도달 확인
- NPM_MISSING 수정 — 실기계 직접 증명 (`[node.exe, npm-cli.js]` 해석, mock 없음)

### 2026-10-05 — v4.0.0 : 포맷 선택기 콘솔 라이프사이클 컨트롤러 전환 (refactor/ui)

#### 변경

- `FormatPickerOverlay(QWidget)` → `FormatPickerController(QObject)` 완전 전환: `QListWidget`, `QLabel`, `QFrame`, `QVBoxLayout`, `QHBoxLayout` 위젯 트리 제거, `paintEvent`, `setGeometry`, `raise_`, `show` 렌더링 경로 0건
- 포맷 선택 표를 `minint.core.media.format_picker_lines()` 순수 문자열 포매터로 생성: 모노스페이스 고정폭, 구분선 글리프(`│`) 0건, 선택 마커(`>`), 포커스 표시(`(Focus)`) 모두 문자열 계약
- 콘솔 버퍼에 `component_id="format-picker-table"`로 제자리 치환: `ConciseLogConsole.replace_component()` 호출, append가 아닌 in-place 교체
- 키보드 내비게이션(Tab/Shift+Tab/Up/Down/Enter/Escape) → `MainWindow.keyPressEvent`에서 PICKING 상태 시 컨트롤러 라우팅
- geometry 모듈(`ColumnSpec`, `compute_column_x`, `compute_row_y`, `hit_test`)과 정규화 함수(`normalize_video_formats`, `normalize_audio_formats`)는 순수 Python으로 보존 (headless 검증 가능)
- `format_confirmed(str, str)` / `format_cancelled()` 시그널 시그니처 100% 유지, MainWindow 배선(`_show_pick_menu`, `_on_format_confirmed`, `_on_format_cancelled`, `_cancel_pick`, `_submit_pick`) 교체

#### 이유

기존 `FormatPickerOverlay`는 `QListWidget` + QSS + `setGeometry/raise_` 덮어쓰기 구조로, TUI 정설("텍스트는 콘솔 버퍼, 선만 QPainter")과 위배됐다. 위젯이 컬럼 폭·행 높이·선택 배경을 결정해 조판 소유권이 Qt에 있었고, 테스트 6건이 위젯 API(`list_video`, `lbl_active`)에 결합돼 위반을 감지 못 했다. 문자열 조판으로 전환해 앱이 좌표와 내용을 소유하고, Qt는 입력만 전달하도록 경계를 복원했다.

#### 검증

- `tests/test_format_picker_pixel_render.py`: **53 passed** (행 모델, geometry, hit-test, 문자열 계약)
- `tests/test_format_picker_overlay.py`: **6 passed** (상태 모델, 시그널, 키보드 액션, 위젯 속성 없음 검증)
- `tests/test_analyze_state.py`: **10 passed** (분석→선택→확정/취소 흐름)
- `tests/test_gate_integration.py`: **5 passed** (게이트 연동)
- 전체 회귀: **기준선 대비 신규 실패 0건**, `ruff check` 0건
- 위젯 잔여 grep: `QListWidget|QLabel|QFrame|paintEvent|setGeometry|raise_` → 코드 0건 (주석만)

#### 참조 플랜

[`[v4.0.0][12] 픽셀 렌더링 포맷 선택기 플랜`](../../tasks/active/[v4.0.0][12]pixel_rendered_format_picker_plan.md) — Task 1~6 완료, Task 7(문서 동기화) 진행 중

### 2026-10-05 — v4.0.0 : 의존성 자가치유 heal 배선 단절 복구 (fix)

#### 변경

- `HealthAuditor` 디렉터리 구성원 무결성을 `manifest` SSOT에 위임 (ADR-027) — yt-dlp 부분 결손이 `HEALTHY`로 통과하던 과소 감지 해소
- `MainWindow` heal 트리거를 `startup_state()` 재판정에서 `Gate.BLOCK` 소비(`_deps_failed`)로 전환 (ADR-028) — 이중 진실 해소
- Gate.BLOCK TUI 1줄 요약을 적색 `FAIL`에서 주황 `WARN restoring components`로 전환 — 복구중 표기
- `DependencyOrchestrator` repair 생애주기를 TUI 가시화 (aggregate 시작 WARN + 완료 OK, n+2 슬롯)
- `manifest.json` "구현 예정" 표기 정정 (`HANDOVER.md`, `deps_architecture.md`) — 실물은 이미 SSOT 동작 중

#### 이유

선행 플랜 [10]은 상태 머신과 복구 워커를 완성했으나, 둘을 잇는 배선 단 하나가 약한 판정기(`install_path` 하나만 보는 `HealthAuditor`)에 물려 있었다. `yt_dlp/extractor` 삭제 시 DAMAGE는 정확히 감지됐으나 재수급이 일어나지 않고 `DEPS FAIL`만 남았다. 판정 SSOT 단일화 + heal 트리거 소비 전환으로 복구 배선을 이었다.

#### 검증

- `1176 passed, 19 skipped, 1 warning` (기준 1169 + 신규 7, 신규 실패 0건) / `ruff check` 0건
- 단절 증명 테스트 역전 (`test_partial_ytdlp_damage_is_seen_by_both_judges` → DAMAGE 일치)
- 부분 결손 heal E2E (DAMAGE → heal → READY, 1회 상한 FAILED_LOCK)

#### 후속 정정 (2026-10-05, `b6a77b2`)

- WARN 복구중 줄이 빨강으로 렌더되던 결함 수정 — `blocking`→`degraded` 플래그 전환으로 주황(`#e5c07b`) 확정
- heal TUI 8줄 → 3줄 압축: orchestrator aggregate 시작/완료를 F12 전용으로 격리, `report_upgrade` 이중 보고(Qt Signal + EventBus) 제거, READY 한 줄에 수급 요약 합성 (heal·update 한정, 정상 기동은 `Environment ready` 유지)
- `1179 passed, 19 skipped, 1 warning` / `ruff check` 0건

### 2026-10-05 — v4.0.0 : 시스템 폰트 전수 조회 제거 (perf/refactor)

#### 변경

- `QFontDatabase.families()` 호출 제거 (설치 폰트 **251개 전수 조회**, 실측 65ms)
- `EMOJI_FONTS` 상수 삭제 — OS 이모지 폰트 이름 3개
- `_calibrate_emoji_font()` 는 본문 폰트(Cascadia Mono)를 px 만 바꿔 사용
- 회귀 계약 2건 추가 (`test_no_font_database_full_scan`, `test_no_os_font_name_in_code`)

#### 이유

프로젝트 원칙은 "**앱이 문자열과 좌표를 소유하고, Qt 가 최종 픽셀을 그린다**" 인데, `EMOJI_FONTS` 는 OS 폰트 이름을 앱 코드에 박아넣어 그 경계를 넘고 있었다. 폴백 선택은 Qt 몫이다.

두 가지를 계량해 확인했다:

| 항목 | 실측 |
|---|---|
| `families()` 비용 | 65ms 1회, 이후 개당 0.02ms (후속 호출은 캐시) |
| 후보 개수 | 3개 (`Apple Color Emoji`만 설치됨) |
| OS 폰트 명시 vs Cascadia Mono 만 | **픽셀 단위로 동일** — 20.0 / 17.0 / 15.0 / 14.0 |

즉 답이 1개임이 확실한 질문을 251번 확인하던 셈이고, OS 폰트 이름은 어떤 정보도 추가하지 못했다.

#### 부수 발견 — 보정 px 가 7 → 11 로 개선

```
종전: Apple Color Emoji 12px → 20.0 (폴백 개입 없음) → 7px 까지 내려가야 함
현재: 본문 폰트 12px     → 15.0 (Qt 폴백 개입)     → 11px 에서 복구
```

Qt 폴백이 개입하므로 튀는 양이 6px 에서 1px 로 줄었고, calibrate 규칙("기준선을 넘지 않는 최대 px")에 따라 **11px**를 고른다. 7px 대비 **57% 크기**의 이모지가 그려진다. 행 높이 회귀 테스트(`test_emoji_does_not_change_row_height`) 통과로 동작 확인.

#### 검증

- `1169 passed, 19 skipped, 1 warning` / `ruff check` 0건
- OS 폰트 이름 계약은 `tokenize` 로 **코드만** 검사한다 — 주석·docstring 에는 제거 이유를 설명하는 기록이 남아 있고 그것은 사용이 아니다

### 2026-10-05 — v4.0.0 : 스펙 ID 강조색 민트 → 라벤더 (fix)

#### 변경

- `LOG_COLOR_FORMAT_ID = "#b4a7ff"` (라벤더) 신설 — `LOG_COLOR_FETCH`(SUCCESS 민트 재사용) 대체
- 색 선택을 계량 계약으로 고정 — 값색 대비 `1.5 ≤ r < 2.0` 창, 배경 대비 7:1 이상, 팔레트 ΔE 60 이상

#### 이유

- 화면에서 민트 ID가 **노랗게 튀었다**. 사용자 원문: "명확한 분리로 튀는거보다는 흰색이랑 가까운 색인데 id를 식별할 수 있는 색을 원함".
- 두 요구(흰색에 가깝게 / 식별 가능)는 반대 방향이라 계량으로 균형점을 잡았다.

| 후보 | 배경 대비 | 값색 대비 | 값색 ΔE | 팔레트 최소ΔE |
|---|---:|---:|---:|---:|
| 민트 `#00D8B4` (기각) | 10.6:1 | 1.52:1 | 240 | 0 |
| **라벤더 `#b4a7ff` (채택)** | 9.2:1 | **1.76:1** | 87 | **131** |
| 리프 `#a8e6a3` | 13.4:1 | 1.20:1 | 98 | 82 |

- **파스텔의 함정**: 밝기가 값색에 가까우므로 배경 대비는 좋아지지만 값과 구별 거리가 3배 좁아진다. 라벤더는 파스텔 후보 중 값색 대비가 가장 높고 기존 팔레트와도 가장 멀다.

#### 부수 결함

- 종전 ID 색은 `LOG_COLOR_FETCH` = `SUCCESS` **재사용 별칭**이었다. 이름은 "수집 중" 인데 ID 용도로 쓰이고 있어, 다른 코드가 FETCH 를 손보면 ID 색도 따라 변하는 재발 구조였다. 전용 상수로 분리했다.

#### 검증

- 색상 계약 6건 신규 (`TestIdAccentColorContract`) — 상충하는 두 요구를 계량으로 고정
- 색 분해측: 라벤더 세그먼트가 정확히 ID 만, 값색 대비 1.76:1, 배경 대비 9.2:1, 팔레트 5색 모두 ΔE 133 이상
- 전체 회귀 `1167 passed, 19 skipped, 1 warning` / `ruff check` 0건

### 2026-10-05 — v4.0.0 : 스펙 줄 재편 + format_id 청록색 강조 (feat/fix)

#### 변경

- **스펙 줄 형식 전면 재편** — `720p25 · 193k │ AV1 (720p25) │ OPUS (143k) │ VOD (public)` → `[398 AV1 51k]  [251 OPUS 143k]  [720p 25]  VOD  (public)`
- **`format_id` 노출** — 파일명이 `f398.mp4` 형태이므로 어떤 포맷이 쓰이는지 알아야 한다. yt-dlp CLI 관행을 따랐다.
- **ID 청록색 강조** — `LOG_COLOR_FORMAT_ID`(#b4a7ff 라벤더)로 ID만 칠한다. 나머지는 값색 화이트. (민트 → 라벤더 변경은 아래 별도 항목 참조)
- 셀 사이 공백 1칸(`[398 AV1 51k]`), 태그 사이 2칸, 괄호 안 공백 없음

#### 이유

- **해상도 중복**: `720p25` 가 맨 앞과 `AV1 (720p25)` 안에서 두 번 나왔다. 한 번만 남겼다.
- **합산 비트레이트가 무의미**: 종전 `193k` 는 비디오+오디오 합이었다. 두 스트림의 합은 어느 하나의 화질도 말해주지 않는다.
- **단위 오독**: `tbr`(kbps)와 `abr`(kbps) 를 더해 `50.1M` 로 표시했는데, 143kbps 오디오가 143으로 더해졌다. 개별 표기하므로 사라진다.
- **가독성 2단계 지적**: ① 비트레이트 앞에 고정폭 패딩 공백이 쌓임(`AV1    50k`) ② 구분자 2칸이 모노스페이스에서 흩어져 보임. 두 지적 모두 반영해 고정폭을 포기했다.

#### 검증

- 수용조건 15건 통과 (`test_media_spec_v13.py`) + 색상 6건 (`test_spec_id_accent.py`)
- 기존 스펙 계약 5건 갱신 — 구형 파이프 4컬럼 계약은 형식 변경으로 무효화
- 색 분리 계측: 청록 세그먼트가 정확히 `398251` 뿐, 원문 복원 100%
- 전체 회귀 `1161 passed, 19 skipped, 1 warning` / `ruff check` 0건

#### 설계 판단 3건

1. **`tbr` 단위는 kbps** — 처음에 bps 로 가정해 50000을 `50M` 으로 표기했다가 바로잡았다. 실측 근거는 `pipeline/target_downloader/container.py` 의 `616 tbr=4039`(1080p)다.
2. **고정폭 정렬 계약을 포기** — 길이 일치를 맞추려고 넣은 `ljust` 가 공백 더미를 만들었고, 그것이 사용자가 지적한 2차 문제의 원인이었다. 계약 방향을 "길이 일치" 에서 "값이 또렷함" 으로 바꿨다.
3. **ID 는 숫자만 강조** — `audio`·`sb0` 처럼 비숫자 ID 도 있어, 태그 구조 안에서 첫 칸이 `isdigit()` 인 경우만 청록색으로 칠한다.

### 2026-10-05 — v4.0.0 : 포맷 선택 표 순수 문자열 조판 포매터 (feat)

#### 추가

- `core/media.py`에 `format_picker_lines(v_rows, a_rows, focus, sel_v, sel_a)` 추가 — 포맷 선택 표를 `list[str]`로 조판
- `PICKER_VIDEO_COL_WIDTHS` / `PICKER_AUDIO_COL_WIDTHS` / `PICKER_COLUMN_GAP` / `PICKER_MARKER_SLOTS` 폭 상수 신설
- 셀 폭 초과 문자열은 `…` tail 절단 (앞자리는 보존)

#### 이유

- 포맷 선택기는 Qt 위젯에 조판을 위임해 컬럼 폭·행 높이·선 위치를 layout이 결정했다. TUI 정설("앱이 문자열과 좌표를 소유하고 Qt는 픽셀만 출력한다")을 포맷 선택기에서만 어기고 있었다.
- `format_clean_stream_spec()`와 같은 계층에 순수 포매터를 두어 조판 SSOT를 일원화했다. Qt 미사용을 테스트로 강제한다.

#### 검증

- 수용조건 6항목 전수 충족: `list[str]` 반환 / 전 행 94자 균일 / `│` 0건 / `>` 마커 / `(Focus)` 1개 / 빈 입력 `none`·`auto` / Qt 미사용
- 테스트 53건 통과 (`test_format_picker_pixel_render.py`), 기존 계약 6건 무영향
- 전체 회귀 `1140 passed, 19 skipped, 1 warning` (기준선 1129 + 신규 11)
- `ruff check` 0건

#### 구현 중 발견한 결함 3건 (테스트가 계량으로 잡음)

1. **오른쪽 마커 슬롯 미계산** — 좌우 컬럼이 독립 선택 상태인데 총 폭이 좌측만 1회분 셌다 → 데이터 줄이 제목 줄보다 2자 길어짐
2. **셀 간격 누락** — 마커 접두가 셀 간격보다 1자 짧아 좌측 컬럼이 어긋남
3. **오디오 헤더 2자 어긋남** — 헤더가 오른쪽 마커 슬롯을 빠뜨려 헤더 ID(56)와 데이터 ID(58)가 어긋남. 화면에선 헤더가 한 칸 왼쪽으로 밀려 다른 열로 오독된다

모노스페이스에서 이 2~3자 차이가 곧 표 전체의 붕괴이므로, 폭 산식을 `_row_width()` 한 곳에 모았다.

### 2026-10-05 — v4.0.0 : F12 격자선·텍스트 색상 TUI 통일 (fix)

#### 수정

- F12 세로줄 색을 어두운 딤 그레이(`#5f6a72`)에서 TUI와 같은 값색(`#e8eaed`)으로 변경
- F12 텍스트 색을 QSS 기본색(`#cccccc`)에서 TUI 값색(`#e8eaed`)으로 변경 — F12 전용 `F12_CONTENT_QSS` 신설
- 격자 색 하드코딩 리터럴을 `theme.LOG_COLOR_VALUE` 상수 참조로 대체

#### 이유

- F12 선이 TUI보다 "얇다"는 보고가 있었다. **두께는 1px로 동일**했고 `paint()`를 상속하므로 설정도 같았다. 진짜 원인은 **대비**였다 — 명도 234 대 104로 F12이 2.24배 어두웠다.
- 같은 결함의 절반만 고쳐진 상태였다. TUI는 이미 사용자 피드백을 반영해 밝은 색을 쓰고 있었으나 F12에만 구형 어두운 값이 남았다.
- 텍스트 색도 달랐다. F12은 `setForeground()`를 호출하지 않아 QSS 기본색에 의존했다.
- 색 리터럴이 두 곳에 박혀 있어 한쪽만 바뀌는 재발 구조였다. 상수 참조로 차단했다.

#### 검증

- 격자 선: TUI `#e8eaed` = F12 `#e8eaed` (명도 233.8 동일)
- 폰트·두께 동일 확인: `Cascadia Mono 12px`, `char_w=7`, `setWidth(1)+cosmetic`
- 회귀 가드 4건 추가(구형 `#5f6a72`·`#cccccc` 복귀 방지)
- 전체 테스트: `1129 passed, 19 skipped, 1 warning`
- Ruff 검사: 통과

### 2026-10-05 — v4.0.0 : TUI 타임스탬프 제거 및 스펙 줄 단일화 (ui/refactor)

#### 변경

- **TUI 헤더에서 타임스탬프 제거** — `[HH:MM:SS] `를 빼고 `STAGE`가 첫 칸에서 시작한다. 헤더 고정폭 32자 → **21자**(`TUI_TIMESTAMP_CHARS = 0`, `TUI_HEADER_CHARS = 21`). 격자 열 경계도 시작 인덱스 11 → 0으로 함께 갱신했다.
- **F12·로그 파일의 시각은 유지** — 두 조판 경로가 분리되어 있다. TUI는 `log_emitter_service.format_log_line()`, F12는 `log_mirror.mirror_full_log()`이 `time.strftime`를 직접 호출한다.
- 연속 facet(`is_continuation`)은 예외 없이 헤더 21자 전체를 공백으로 비운다. 종전의 "타임스탬프는 남는다" 예외는 시각 제거와 함께 삭제.
- **스펙 줄 SSOT 단일화** — 호출부 0건으로 죽은 `MainWindow._emit_format_logs()`와 그 전용 포매터 `format_stream_summary()` / `format_codec_spec()`를 삭제했다. 자동 분석·수동 선택·셀렉터 실시간 프리뷰가 모두 `format_clean_stream_spec()` 하나를 쓴다.

#### 이유

- TUI는 지금 이 순간을 보여주는 화면이라 절대시각이 불필요했고, progress 틱마다 시각이 바뀌어 컬럼 앵커를 흔들었다.
- 스펙 줄이 3갈래로 갈라져 `format_stream_summary()`가 `[1080p60] · [H264]` 식으로, `format_clean_stream_spec()`이 `1080p60 · 50.1M │ AV1` 식으로 **다르게 출력**되고 있었다.

#### 검증

- TUI 라인 시각 패턴 0건(stage 8 × status 5 = 40개 조합 실측), MSG 시작점 24 고정
- F12 시각 유지 실측: `[07:34:26] PIPE    youtube_vod     downloading`
- 전체 테스트: `1125 passed, 19 skipped, 1 warning` (신규 계약 테스트 4건 추가)
- Ruff 검사: 통과

### 2026-10-05 — v4.0.0 : 포맷 선택기 콘솔 내장 렌더링 (ui)

#### 변경

- 별도 모달 팝업 대신 TUI 콘솔 내부에 포맷 선택 박스를 렌더링
- 분석 결과 두 번째 스트림 명세 행을 선택한 비디오·오디오 포맷으로 제자리 갱신
- `ACTIVE` 접두어 제거 및 비디오/오디오 열 제목을 실제 행 폭과 정렬
- 포맷 선택 취소·확정 라이프사이클 로그는 F12 전용으로 보내 TUI 오류 로그 범람 방지

#### 검증

- 포맷 선택기·콘솔·메인 윈도우 회귀: `25 passed`
- 전체 테스트: `1084 passed, 19 skipped, 1 warning`
- Ruff 검사: 통과

### 2026-10-05 — v4.0.0 : POT 서버 TypeScript 빌드 자가 수급 수정 (fix)

#### 수정

- bgutil POT 서버 빌드 전 `npm ci --omit=dev`를 실행해 TypeScript compiler가 제거되던 문제 수정
- `npm ci --include=dev`로 build dependency를 설치한 뒤 `tsc`를 실행하도록 변경
- npm의 production omit 설정이 있어도 컴파일러 수급 정책이 명시적으로 유지되도록 회귀 테스트 추가
- 해당 build dependency 순서를 `DEVELOPMENT_GUARDRAILS.md` 불변식으로 승격하고, 의존성 자가 치유 플랜을 완료 archive로 이동

#### 검증

- POT/provisioning 회귀: `72 passed`
- 전체 테스트: `1083 passed, 19 skipped, 1 warning`

### 2026-10-05 — v4.0.0 : 종합 self-healing E2E 보호막 추가 (test)

#### 주요 변경

- 0바이트 dependency artifact가 startup damage로 판정되고 복구 후 `READY`로 종료되는 통합 시나리오 추가
- `dl_config.json`이 삭제되어도 `manifest.json`과 설치 artifact가 dependency state를 보존하는 계약 검증
- runtime dependency fault가 중앙 repair budget을 거쳐 성공 시 재시도를 허용하고, 두 번째 fault는 차단되는 계약 검증

#### 검증

- 전체 테스트: `1082 passed, 19 skipped, 1 warning`
- Ruff 검사: 통과

### 2026-10-05 — v4.0.0 : stale dependency version fallback 제거 (infra)

#### 주요 변경

- yt-dlp, Node.js, bgutil POT server의 오래된 하드코딩 버전 fallback 제거
- 최신 버전 조회 실패 시 허위 구버전 다운로드 URL을 만들지 않고 명시적 실패로 종료
- v4 provisioning의 동적 mirror resolver를 버전 결정 경로로 유지하고, `manifest.json`과 중복되는 version catalog 파일은 도입하지 않음

#### 검증

- 동적 버전 및 provisioning 회귀: `127 passed, 1 skipped`
- 전체 테스트: `1079 passed, 19 skipped`
- `minint/` 내 `_FALLBACK_VER` 검색: 0건
- Ruff 검사: 통과

### 2026-10-05 — v4.0.0 : 전역 runtime dependency fault interception (pipeline)

#### 주요 변경

- `DependencyOrchestrator`가 runtime repair callback과 기동당 1회 repair budget, `READY`/`FAILED_LOCK` 종료를 중앙 소유
- YouTube VOD와 URL Analyzer가 구조적 dependency fault만 repair 후 최대 1회 재시도
- YouTube/Chzzk Live가 공유하는 FFmpeg recorder에서 spawn 실패·비정상 종료를 같은 인터셉터 경로로 처리
- 비즈니스 예외는 기존 오류 경로로 전달하고, `RuntimeFaultInterceptor`는 provisioning·process spawn을 직접 수행하지 않음
- 다운로드 컨텍스트에 worker 수명 동안 공유되는 dependency orchestrator를 추가해 pipeline 간 repair budget 중복을 방지

#### 검증

- Task 6.2 targeted: `126 passed, 970 deselected`
- 전체 테스트: `1077 passed, 19 skipped`
- Ruff 검사: 통과

### 2026-10-05 — v4.0.0 : dependency acquisition provenance 영속화 (provisioning)

#### 주요 변경

- `manifest.json`의 컴포넌트 레코드에 마지막 성공 수급 provenance를 원자적으로 함께 저장
- `first_run`, `update`, `heal`, `channel_transition` trigger와 `PROVISION`, `REPAIR`, `RECORD_CHANNEL_SWITCH` action을 구조화
- provisioning 성공 및 nightly→stable channel-only 전환의 source, mirror, channel, 요청/설치 버전, SHA-256과 시각을 기록
- 기존 manifest의 provenance 누락 레코드는 빈 값으로 안전하게 로드하며, 실패 수급은 이전 성공 상태를 덮어쓰지 않음

#### 검증

- 집중 테스트: `20 passed, 3 skipped`
- 전체 테스트: `1072 passed, 19 skipped`
- Ruff 및 `compileall` 검사: 통과

### 2026-10-05 — v4.0.0 : dependency manifest provenance 계약 보강 (plan)

#### 주요 변경

- dependency `manifest.json`이 현재 설치 상태뿐 아니라 컴포넌트별 마지막 성공 수급 provenance를 보존하도록 10번 플랜을 갱신
- `attempted_at`, `succeeded_at`, trigger, action, source, mirror, channel, 요청/설치 버전, SHA-256 기록 계약 추가
- 상세 CLI 출력과 traceback은 manifest가 아닌 F12/영구 로그에 보존하고, 무제한 history 누적은 배제
- Task 6.2의 선행 Task 6.1a로 provenance round-trip·실패 시 기존 상태 보존·원자 저장 계약을 분리
- Task 6.1 완료 기준선과 Phase 진행 상태, `POTCoordinator` 명칭, 현재 회귀 판정식을 플랜에 정렬

### 2026-10-05 — v4.0.0 : 설계 철학 문서 정합성 갱신 (docs/architecture)

#### 주요 변경

- `design_philosophy.md`에 `infra/provisioning/`, `DependencyOrchestrator`, `POTProvisioner`, `RuntimeFaultInterceptor`의 책임 경계를 반영
- `manifest.json` SSOT, HealthAuditor/StartupStateResolver 분리, atomic persistence, `FAILED_LOCK` repair 상한을 현행 자가 치유 불변식으로 명문화
- POT을 앱 관리형 로컬 의존성이자 필요 시 앱이 기동하는 로컬 외부 프로세스로 정의하고, yt-dlp plugin의 포트 기반 클라이언트 경계를 명시
- 실제 디렉터리 구조에 맞춰 부채 표와 테스트 기준선(`1069 passed, 19 skipped`)을 갱신

### 2026-10-05 — v4.0.0 Phase 1 : dependency manifest clean break (provisioning)

#### 주요 변경

- `ProvisionManifest`의 dependency state SSOT를 `manifest.json`으로 확정하고 원자 저장 시 flush/fsync 후 `os.replace()`를 수행
- `dl_config.json`에서 dependency `deps` 상태와 migration/fallback 경로를 제거하여 사용자 설정 전용으로 분리
- startup에서 retired dependency migration 호출을 제거하고 manifest 단일 저장 경로에 맞춰 테스트 fixture와 계약을 정렬
- provisioning plan과 manifest 기록 사이에 stable/nightly channel 메타데이터를 보존
- subprocess 없이 의존성 산출물의 부재·0바이트·Windows PE 헤더를 수집하는 초경량 HealthAuditor 추가
- yt-dlp nightly→stable 전환을 다운로드 없는 `RECORD_CHANNEL_SWITCH`와 실제 `PROVISION_STABLE` action으로 분리
- `is_first_run()` 판정을 `dl_config.json` 존재 여부에서 manifest·artifact 사실 기반 `StartupStateResolver`로 전환
- `DependencyOrchestrator` 상태 머신과 기동당 1회 repair 상한, `FAILED_LOCK` 종단 상태 추가
- 의존성 게이트의 문자열 `"block"` 반환을 `Gate.BLOCK` enum으로 교체하고, 수급 결과 판정을 구조화된 `ComponentUpdateResult`로 전환
- 기동 시 dependency DAMAGE를 감지하면 기존 수급 진행률 경로로 자동 복구를 한 번 시도하고, 실패 시 `FAILED_LOCK`으로 고정
- POT prewarm 누락 감지가 Node 자체 부재, yt-dlp 패키지, bgutil 빌드 산출물까지 포함하도록 보강
- POT 빌드를 source/package-lock/node_modules/build fingerprint로 판정하고, 변경 시에만 `npm ci --omit=dev`와 `tsc`를 실행하도록 분리
- 런타임 바이너리 결함을 구조적으로 감지하는 `RuntimeFaultInterceptor` 추가 및 중앙 orchestrator 에스컬레이션 연결

#### 검증

- 전체 테스트: `1034 passed, 19 skipped`
- Ruff 검사: 통과

### 2026-10-05 — v4.0.0 : 레거시 자가 치유 HUD 제거 (ui/cleanup)

#### 배경

정상적인 POT 서버 사전 준비(`prewarm`/`lazy standby`) 완료 시에도 레거시 `HealingHudWidget`이 `DEPS │ OK │ POT │ pot server ready`를 기동 직후 잠시 표시하여, 실제 의존성 결함 복구가 없는데도 자가 치유 완료 알림이 노출되는 UI 오발행을 제거했다. POT 및 의존성 상태는 기존 TUI/F12 단일 발행·이원 투영 로그 경로로 계속 관측한다.

#### 주요 변경

- **독립 HUD 전면 제거** — `minint/ui/components/healing_hud.py`와 전용 테스트를 삭제하고 `main_window.py`의 HUD 레이아웃·로그 렌더링·EventBus 핸들러 및 구독을 제거
- **레거시 공개 표면 정리** — UI 컴포넌트 패키지 export와 `sync_mirrors.py` 미러 대상에서 `HealingHudWidget` 제거
- **과거 기록 보존** — 구현 배경과 역사적 결정은 CHANGELOG 및 archive 계획 문서에 남기고, 현재 실행 경로만 TUI/F12 관측성으로 일원화

#### 검증

- 전체 테스트: `1050 passed, 2 skipped`
- Ruff 검사: 통과
- 문서 미러 정합성: `changed 0 / missing 0 / orphan 0`
- `minint/` 내 `HealingHudWidget` 및 `healing_hud` 실행 참조: 0건

### 2026-10-04 — v4.0.0 Phase 11 : F12 상세 로그 2선 3칼럼 픽셀 그리드 및 발원지 계층/모듈 관측성 구현 (logging/observability)

#### 배경

F12 상세 로그 창(`VerboseLogWindow`)이 단순 타임스탬프와 메시지 나열(`[HH:MM:SS] msg`)에 머물러 있어 장애 발생 시 코드베이스 내 6대 계층(CORE, INFRA, PIPE, UI, CTRL, WORK, EXT) 중 어느 모듈에서 발행되었는지 즉시 식별하기 어려웠던 관측성 한계를 해소했다. 유니코드 세로선(`│`)의 Qt 폰트 폴백 행 높이 부풀림 균열을 방지하기 위해 Cascadia Mono 기반 QPainter 정수 픽셀 그리드를 F12에도 확장 적용하고, 긴 메시지 및 멀티라인 출력 시에도 세로 구분선과 컬럼을 절대 침범하지 않도록 Qt 표준 내어쓰기(`Hanging Indent`) 조판 아키텍처를 확립했다.

#### 주요 변경

- **무간섭 구조적 메타데이터 자동 주입** — 기존 200여 곳의 비즈니스 로직 수정 없이 `raw_log.raw` 단일 진입점에서 호출자 프레임(`sys._getframe`)의 모듈 경로(`minint.<layer>...`)를 정규 분석하여 `LogEvent.layer`와 `LogEvent.module` 필드를 자동 기입
- **표준 실무 축약어 및 13자 고정폭 압축** — 실무 표준 축약어(`sig`, `lib`, `win`, `coord`, `mnfst` 등) 및 역할 접미사 제거를 적용하여 전 89개 모듈을 13자 이내로 100% 압축 안착, 우측 메시지 영역 폭 극대화
- **Cascadia Mono 폰트 메트릭스 기반 2선 3칼럼 픽셀 그리드 (`VerboseGridOverlay`)** — 폰트 메트릭스를 계산하여 고정 슬롯 17(`Col 1 뒤`), 슬롯 33(`Col 2 뒤`)에 정수 픽셀 세로선 2개를 QPainter로 오버레이 렌더링
- **Qt 표준 내어쓰기 (`QTextBlockFormat` Hanging Indent) 조판** — 위젯 폭 소프트 랩 시 텍스트가 맨 왼쪽(`x=0`)으로 떨어져 세로 그리드를 가로지르던 결함을 근본 해결. 첫 줄은 0px, 줄바꿈되는 모든 후속 줄은 정확히 35자 폭(Col 3 MSG 열 시작선)에서 시작되도록 `leftMargin = 35*w`, `textIndent = -35*w` 블록 포맷 적용
- **가로 스크롤 제거 및 세로선 렌더 잔상 해결** — 가로 스크롤바를 완전 제거(`ScrollBarAlwaysOff`)하여 직관적 세로 스크롤 및 창 리사이즈 반응형 줄바꿈을 보장하고, 오프스크린 이미지 버퍼의 매 프레임 클리어(`fill(transparent)`) 누락 버그를 수리하여 세로선 중복 잔상 결함 완전 박멸
- **서브라인 조판 정돈 및 `↳` 기호 제거** — `LogEvent.detail` 출력 시 줄바꿈 엔터 특수문자로 오인되던 유니코드 화살표(`↳`)를 제거하고 35자 공백 들여쓰기 텍스트로 정돈, `mirror_full_log`의 중복 타임스탬프 버그 수리
- **영구 파일 로그 동기화** — `minint_*.log` 디스크 저장 시에도 `[{layer}/{module}]` 태그를 반영하여 로그 파일 grep 즉시 추적 가능성 확보

#### 검증

- **단위 테스트**: `tests/test_verbose_log_grid.py` 신규 8건 전수 통과 (소프트 랩 픽셀 x좌표 35자 위치 검증, 모듈명 13자 전수 검증 등)
- **전체 회귀 테스트**: `1053 passed, 2 skipped` (신규 통과 3건 추가, 신규 실패 0건)
- **정적 분석 및 컴파일**: Ruff 0건 (Zero Tolerance 유지), `smoke_test.py` ALL PASS
- **문서 미러 정합성**: `sync_mirrors.py` changed 0 / missing 0 / orphan 0

### 2026-10-04 — v4.0.0 Phase 9 : 단일 발행-이원 투영 로깅 아키텍처 및 픽셀 포맷 피커 구현 (logging/ux)

#### 배경

기존 `raw_log_handler.py`의 `to_tui=False` 기본값 편향으로 인해 전체 이벤트 중 27%(81건)가 TUI에서 침묵하던 문제를 해소하고, 상단 헤더·설정창 등 GUI 위젯과 중복되는 정보의 TUI 콘솔 오염을 제거하여 단일 발행-이원 투영 SSOT를 수립했다. 또한 수십 줄의 텍스트 덤프로 콘솔 버퍼를 심각하게 밀어내던 레거시 수동 포맷 선택 방식을 현대적인 Qt 전폭 2열 픽셀 렌더링 오버레이(`FormatPickerOverlay`)로 전환했다.

#### 주요 변경

- **단일 발행-이원 투영 (Single Emit, Dual Projection) 파이프라인** — 발행자는 단일 `LogEvent`만 발행하고, 투영 채널 분기는 이벤트 속성에 따라 버스/디스패처가 자동 판정. F12 및 영구 로그 파일에는 100% 원문(Full Trace, 헤더, 스택 트레이스) 보존
- **TUI 무중복성 (Zero Redundancy in TUI)** — GUI 위젯에 실시간 반영되는 설정 저장, 쿠키 소스, 다운로드 경로 변경, 일괄 TXT 로드, 임시 파일 정리 등은 TUI 발행을 전면 배제하고 F12/파일 전용 감사 로그로 격리
- **분석 완료 로그 Clean 2-Line 규격 정규화** — 대괄호 남발(`[1080p60]`, `[H264]`, `[public]`)과 내부 FourCC 코드를 정리하고 미니멀한 2줄 규격으로 일원화
- **픽셀 렌더링 오버레이 (`FormatPickerOverlay`) 탑재** — TUI 콘솔을 오염시키지 않고 메인 뷰 상단에 전폭 2열 카드 오버레이를 띄워 방향키/엔터/마우스로 직관적인 포맷 선택 UX 제공, 선택 완료 시 닫히며 깔끔한 2줄 요약만 TUI에 남김
- **TUI 비표준 한글 하드코딩 로그 정규화** — `youtube_vod.py`, `chzzk.py`, `dispatch.py`의 비표준 한글 로그 15건을 영문 표준 규격으로 일괄 치환하여 4컬럼 조판 보존
- **도메인 이벤트 배선 완결** — `event_bus.py`의 `AnalyzeResult`, `AnalyzeError`, `AnalyzeActivity`, `PotProgress` 이벤트를 UI와 완전 연결

#### 검증

- **테스트 기준선**: Windows 기준선 `1016 passed, 8 skipped, 19 failed` (신규 26건 추가 통과, FAILED 19건 B0 불변 유지)
- **정적 분석 및 컴파일**: Ruff 0건 (Zero Tolerance 유지), `compileall` exit 0
- **스모크 테스트**: `smoke_test.py` ALL PASS (무결점 종료)
- **문서 미러 정합성**: `sync_mirrors.py --check` changed 0 / missing 0 / orphan 0

### 2026-10-04 — v4.0.0 Phase 8 : UI Action Gateway 및 설정 데드락 해소 (ux/robustness)

#### 배경

기동 단계(`STARTUP`) 또는 외부 의존성(FFmpeg, Node, POT) 오류 발생 시 `btn_settings`가 비활성화되어 오류 복구를 위한 설정창 접근이 영구 봉쇄(UX 데드락)되던 결함을 해결하고, 버튼 비활성화 상태에서도 단축키(<kbd>F1</kbd>, <kbd>F4</kbd>)가 실행되던 배선 괴리를 Action Gateway 가드로 일치화했다. 또한 실행 중 설정 변경이 다운로드 파이프라인에 미치는 오염을 방지하기 위해 Zero-Chatter 원칙에 입각한 무소음 스냅샷 불변성(`copy.deepcopy(cfg)`)을 확립했다.

#### 주요 변경

- **F3 Settings 상시 활성화 및 UX 데드락 해소** — `minint/ui/main_window.py`의 `update_ui_state()`에서 `btn_settings.setEnabled(True)`로 상시 개방하여 기동 중 또는 장애 상황에서도 사용자의 탈출구(Escape Hatch) 보장
- **Action Gateway 단축키-버튼 상태 동기화** — `MainWindow.keyPressEvent`에서 <kbd>F1</kbd>, <kbd>F2</kbd>, <kbd>F3</kbd>, <kbd>F4</kbd> 입력 시 대응 UI 위젯의 `.isEnabled()` 상태를 사전 검사하는 가드를 적용하여 백도어 버그 완전 차단
- **무소음 작업 스냅샷 불변성 격리 (Zero-Chatter)** — `_start_download()` 진입부 및 `DownloadWorker`/`AnalyzeWorker` 초기화 시 `copy.deepcopy(self.cfg)` 스냅샷을 전달하여 진행 중 작업의 설정 오염과 멀티스레드 Race Condition 차단, 불필요한 안내 팝업이나 수다스러운 콘솔 로깅 일체 배제
- **가드레일 문서 정합성 교정** — `DEVELOPMENT_GUARDRAILS.md` 라인 210의 레거시 문구를 `state` 참조 공유(취소/스킵 통신 필수)와 `cfg` deepcopy 스냅샷 격리 규칙으로 명문화
- **단위 테스트 스위트 보강** — `tests/test_ui_button_wiring.py`(4건), `tests/test_settings_unlock_on_startup_error.py`(1건), `tests/test_pipeline_config_isolation.py`(3건) 신설

#### 검증

- **단위 테스트**: 신규 테스트 8건 전수 통과 (`8 passed in 0.72s`)
- **전체 회귀 테스트**: `19 failed, 995 passed` (기준선 B0 19건 불변 유지, 통과 5건 증가)
- **정적 분석 및 컴파일**: Ruff 0건 (Zero Tolerance 유지), `compileall` exit 0
- **스모크 테스트**: `smoke_test.py` ALL PASS (무결점 종료)
- **문서 미러 정합성**: `sync_mirrors.py --check` changed 0 / missing 0 / orphan 0

### 2026-10-04 — v4.0.0 Phase 7 : 아키텍처 정화 및 자가 치유 HUD 실장 (refactor/ui)

#### 배경

v4.0.0 대규모 비즈니스 로직 리팩토링의 1단계로서, 1,321 LOC의 거대 단일 모듈이었던 `ui/dialogs.py`의 God Module 부채를 해소하고, 기반 계층(`core/event_bus.py`)의 PySide6 결합을 정화하여 Framework-Agnostic 순수 파이썬 구조로 전환했다. 또한 `LOGGING_POLICY.md` §3 규격을 준수하는 자가 치유(Self-Healing) 3줄 HUD를 탑재하고, 독립 미디어 탐색기 연동을 위한 데이터 파이프라인 영속화 기반을 마련했다.

#### 주요 변경

- **`ui/dialogs.py` (1,321 LOC) 완전 해체 및 서브패키지화** — 7개 단일 책임 모듈(`custom_combo.py`, `notice.py`, `countdown.py`, `cookie.py`, `deps_provisioning.py`, `verbose_log.py`, `settings.py`)로 분할 신설 및 `__init__.py` Facade로 100% 하위 호환 re-export 유지
- **`core/event_bus.py` Framework-Agnostic 순수 파이썬 정화** — `core/` 계층의 PySide6(QObject/Signal) 직접 결합을 제거하고 표준 라이브러리 기반 Pub/Sub 및 DI 인터페이스로 정화, `control/event_bridge.py`(`QtEventBridge`) 어댑터로 메인 UI 스레드 큐잉 위임
- **네임스페이스 순도 정리 (`pot_manager` → `pot_coordinator`)** — 설계 철학 명명 원칙에 따라 `pot_manager.py`를 `pot_coordinator.py`로 재정의하고 레거시 호환 shim 제공
- **자가 치유 3줄 HUD 실장 (`HealingHudWidget`)** — `LOGGING_POLICY.md` §3(Sleek Dash & Head 16블록 `━`, `╸`, `┈`) 규격을 100% 충족하는 의존성 모듈별 실시간 진행률 HUD 위젯 실장 및 메인 윈도우 레이아웃 연동
- **독립 미디어 탐색기 연동 기초 수립** — 다운로드 성공 시 메타데이터를 `writable_base()/library.json`에 원자적(`os.replace`)으로 영속화하는 `core/media_library.py` 신설, `log_console` 내 다운로드 완료 블록 클릭 감지 훅(`on_log_clicked`) 실장
- **단위 테스트 보강** — `tests/test_event_bus.py`, `tests/test_healing_hud.py`, `tests/test_media_library.py` 등 신설

#### 검증

- **테스트 기준선**: Windows 기준선 `986 passed → 990 passed` (신규 4건 추가 통과, FAILED 19건 B0 불변 유지)
- **정적 분석 및 컴파일**: Ruff 0건 (Zero Tolerance 유지), `compileall` exit 0
- **스모크 테스트**: `smoke_test.py` ALL PASS (무결점 종료)
- **문서 미러 정합성**: `sync_mirrors.py --check` changed 0 / missing 0 / orphan 0

### 2026-10-03 — v4.0.0 Phase 5 : 린터 부채 363건 전수 복구 및 Zero Tolerance 래칫 게이트 신설 (quality)

#### 배경

v4.0.0 대규모 리브랜딩 및 모듈 개편 이후 누적된 린터 부채 363건(`minint/`: 105건, `scripts/`: 103건, `tests/`: 155건)을 정밀 복구 플랜(`[v4.0.0][5]`)에 따라 전수 해소하고, 잠복된 런타임 뇌관(`pot_manager`의 삭제된 `ensure_ffmpeg` 호출, `components_registry`의 `_macos_bottle_keys` 미정의, `heal_matrix.py` 블록 탈락 등)을 근원 수리했다. 또한 회귀 방패 자산(`tests/`, `scripts/`)의 IDE Pylance/Pyright 진단 무결성을 확립하고 CI에 독립 Lint job(Zero Tolerance 래칫)을 구축하여 부채 재발을 원천 차단했다.

#### 주요 변경

- **Ruff 설정 공식 핀 및 기준선 고정** — `pyproject.toml`에 ruff 0.16.9 및 37개 고유 룰셋 핀 (`[tool.ruff]`, `[tool.ruff.lint]`, `[tool.ruff.lint.isort]`)
- **테스트 자산 정돈 (Phase 1, 155건 박멸)** — `tests/` 내 서식/임포트/미사용 변수/스타일 정돈 및 `test_coordinator.py` 상시 참 단언(`PLW0129`)을 실객체 상태/이벤트 단언으로 승격 (Checkpoint 1 달성)
- **도구군 하네스 복원 (Phase 2, 103건 박멸)** — `scripts/heal_matrix.py`의 오삽입 `probe_spawn_race` 분리 및 54줄 판정 블록 들여쓰기 원상 복구(`F821` 44건 즉시 해소), 서브프로세스 호출 `check=False` 명시 (Checkpoint 2 달성)
- **회귀 방패 IDE 정적 무결성 확보 (Phase 3)** — `tests/` 및 `scripts/`의 제너레이터 시그니처, 클래스 중복, 타입 가드 수리 및 `pyproject.toml`에 `[tool.pyright]` 공식 편입으로 IDE Pylance/Pyright 빨간 밑줄 186건 → 0건 완전 박멸 (Checkpoint 3 달성)
- **프로덕션 코드 정돈 (Phase 4, 101건 박멸)** — `minint/` 내 28건 미사용/재정의 임포트 정리, re-export 계약 보존, 임포트 순서(`I001`) 및 `__all__`(`RUF022`) 정렬, 광역 예외 억제 구체화 (Checkpoint 4 달성)
- **P0 런타임 뇌관 제거 (Phase 5, 4건 박멸)** — `runner_service.py` `DepSignal` TYPE_CHECKING 임포트 보강, `pot_manager.py`의 삭제된 `ensure_ffmpeg`를 신규 `bridge.provision_component_sync` 직결 경로로 수리(TDD 레드→그린, 회귀 방지 테스트 2건 추가), `components_registry.py` 죽은 리눅스 수급 코드 삭제 및 `_macos_bottle_keys` 복구, 진행 바 바인딩 순서 정돈 (Checkpoint 5 달성: 린터 전체 0건)
- **CI 독립 Lint 게이트 신설 (Phase 6)** — `.github/workflows/test.yml`에 독립 `Lint` job 신설(0건 초과 시 빌드 실패 Zero Tolerance 영구 잠금), `TESTING_GUIDE.md` 동기화

#### 검증

- **린터 위반 총계**: **363건 → 0건 완전 박멸 (Zero Tolerance 달성)**
- **회귀 방패 IDE 정적 진단**: Pyright / Pylance 오류 **0 errors, 0 warnings**
- **테스트 기준선**: Windows 기준선 `954 passed, 8 skipped, 19 failed` (신규 2건 추가 통과, FAILED 19건 B0 불변 유지)
- **스모크 테스트**: `smoke_test.py` ALL PASS (무결점 종료)
- **전 모듈 import 검증**: 전체 패키지 walk_packages import exit 0
- **문서 미러 정합성**: `sync_mirrors.py --check` changed 0 / missing 0 / orphan 0

### 2026-10-03 — v4.0.0 : 프로젝트 리브랜딩 ChzzkTube → Minint 및 패키지 네임스페이스 개편 (major)

#### 배경

프로젝트 명칭을 독자 브랜드 `Minint`로 전환하고 최상위 패키지 네임스페이스를 `chzzktube`에서 `minint`로 변경했다(`DIR-20261003-REBRAND-01`). 정적·동적 import, OS 경로 계약, 빌드 명세서, 자동화 스크립트, CI 워크플로우까지 일관되게 정렬했다.

#### 주요 변경

- **패키지 루트 이관** — `chzzktube/` → `minint/` (63개 파일, `git mv`), import 네임스페이스 전수 치환
- **OS 경로 계약** — `writable_base()`을 `%LOCALAPPDATA%\Minint`, `~/Library/Application Support/Minint`, `~/.local/share/Minint`로 갱신
- **Windows 계약** — Mutex `Global\Minint_SingleInstanceMutex`, AppUserModelID `minint.desktop.app`
- **빌드** — `ChzzkTube.spec` → `Minint.spec`, 산출물 `Minint.exe`
- **표기 정렬** — 로그 접두사 `minint_`, 환경변수 `MININT_YTDLP_DIR`, UI 타이틀·대화상자 `Minint`
- **자동화·CI** — `scripts/sync_mirrors.py` 헤더 및 미러 77개 재생성, `.github/workflows/test.yml` 8개 지점 갱신
- **레거시 상태 이관 코드 제거** — `migrate_pre_p3_16_state()` 및 `_pre_p3_16_base()` 삭제. 구경로의 설정·의존성은 자동 이관되지 않으며, 기존 사용자는 첫 실행 시 의존성을 재수급한다
- **미러 검사기 고아 탐지 보강** — `sync_mirrors.py`에 `find_orphan_mirrors()` 추가, `--check` 게이트에 편입. 서브패키지 이관으로 생긴 옛 미러 10개 삭제
- **치지직 도메인 보존** — `target_downloader/chzzk.py` 등 치지직 연동 로직 원자 유지

#### 문서 갱신

- `LICENSE` · `THIRDPARTY.md` · `README.md` 제품명 정렬
- `docs/HANDOVER.md`, `docs/guides/*`, `docs/architecture/*` 패키지·경로 갱신

#### 검증

- pytest 977 passed, 2 skipped (macOS) — 이관 테스트 6개 제거, 고아 판정 계약 테스트 9개 추가
- 활성 영역 `git grep -i chzzktube` 0건
- sync_mirrors 96개 모듈 동기화 (changed 0 / missing 0 / orphan 0)

### 2026-10-03 — v4.0.0 Phase 4 : 아키텍처 모듈 배치 개편 (`infra/ytdlp`, `core/diagnostics`, `target_downloader` 3모듈 분할)

#### 배경

v4.0.0의 구조 개편 4단계(`DIR-20261002-ARCH-01`)로서, 단일 디렉터리에 과밀 배치되거나 모듈 명세가 모호했던 진단·인프라·파이프라인 컴포넌트들을 서브패키지로 체계화하고 다목적 유틸리티 모듈(`_utils.py`)을 단일 책임 모듈들로 완전 분할했다.

#### 주요 변경

- **`infra/ytdlp/` 서브패키지 신설 및 yt-dlp 레이어 격리** (Phase 4-A)
  - `infra/yt_dlp_runner_service.py` → `infra/ytdlp/runner_service.py`
  - `infra/ytdlp_binary.py` → `infra/ytdlp/binary.py`
  - `infra/yt_dlp_logger_bridge.py` → `infra/ytdlp/logger_bridge.py`
  - `infra/ytdlp_inprocess.py` → `infra/ytdlp/inprocess.py`
  - `infra/ytdlp/__init__.py` Facade를 통해 공개 심볼(`run_ytdlp`, `get_ytdlp_path`, `YtDlpLoggerBridge`, `inprocess_extract_info` 등) 단일 진입점 제공
  - 하위 호환성을 위해 `infra/ytdlp_binary.py`, `infra/yt_dlp_runner_service.py` 등은 Facade 래퍼로 유지 후 정리

- **`infra/watchdog.py` 인프라 계층 이관** (Phase 4-B)
  - `control/watchdog.py`를 `infra/watchdog.py`로 이동하여 프로세스 감시 및 생명주기 관리 역할 명확화
  - `control/watchdog.py`는 하위 호환 re-export 유지

- **`core/diagnostics/` 서브패키지 신설 및 로깅 진단 계층화** (Phase 4-C)
  - `core/log_event.py` → `core/diagnostics/log_event.py`
  - `core/log_history.py` → `core/diagnostics/log_history.py`
  - `core/raw_log_handler.py` → `core/diagnostics/raw_log_handler.py`
  - `core/log_handler.py` → `core/diagnostics/error_log_handler.py` (명칭 구체화)
  - `core/log_emitter_service.py` → `core/diagnostics/log_emitter_service.py`
  - `core/diagnostics/__init__.py` Facade를 통해 진단 심볼 일괄 re-export
  - `scripts/sync_mirrors.py`에 `diagnostics_` prefix 매핑 규칙 반영

- **`target_downloader/_utils.py` 완전 폐기 및 단일 책임 모듈 분할** (Phase 4-D)
  - `pipeline/target_downloader/_utils.py` 완전 삭제
  - `error.py`: `_FormatQualityLoss`, `_RETRYABLE_BOT_MARKERS`, `_TERMINAL_FAIL_MARKERS`, `_WATCHDOG_HEARTBEAT_INTERVAL`, `_emit_error_log`, `_emit_skip_log`, `_is_retryable_bot_error`
  - `naming.py`: `_chzzk_filename`, `_extract_yt_id`, `_is_youtube_live_url`
  - `options.py`: `_has_configured_cookies` 편입

- **전체 단위 테스트 및 아키텍처 검증 통과**
  - pytest 962 passed, 2 skipped 유지
  - 역참조 0건, stdlib shadowing 0건, sync_mirrors 96개 모듈 완전 동기화 유지

### 2026-10-01 — v4.0.0 : God Object 해체 · EventBus 도입 · Provisioning SSOT · §12-48 준수 (major)

#### 배경

v3.13.3에서 READY 게이트를 상위로 올리고 heal 진행 바를 복구했지만, 여전히
**MainWindow 2,183줄**이 시그널 중계 허브 역할을 하고, Qt Signal이 하드와이어링으로
박혀 있어 아키텍처가 스파게티였다. 또한 ffmpeg 검증이 `components`와 `provisioning`
두 경로로 나뉘고, `_note`에서 문자열 매칭으로 TUI 게이트를 판단하는 등
§12-48 위반이 남아 있었다.

이번 v4.0.0은 **구조 릴리스**다 — 기능 추가는 없고, 아키텍처 부채를 완전히 갚는다.

[EventBus](core/event_bus.py) 신설 · `StartupCoordinator` 기동 소유권 회수 ·
Controller→View 직결 제거 · `Verifier` 단일 검증 진입점 · `_note` 문자열 매칭 제거

#### 주요 변경

- **EventBus 도입** (`core/event_bus.py`)
  - 제어 신호용 Pub/Sub 버스 신설. Qt Signal 하드와이어링(`connect`) 단계적 제거.
  - 13개 이벤트 타입(`DepsChecked`, `PotFinished`, `StartupUnlocked`, `AnalyzeResult` 등)
  - `StartupCoordinator`·`UpdateWorker`·`POTManager`·`Controller`가 EventBus로 보고/구독

- **StartupCoordinator 기동 소유권 회수**
  - `MainWindow`가 쥐고 있던 500ms/700ms/1초 폴링 타이머를 `StartupCoordinator`로 이관
  - `MainWindow`는 `update_check_due`/`integrity_check_due`/`watchdog_poll` 신호만 구독
  - `MainWindow`의 `.connect()` 27건 → 25건 (EventBus 이관 후 감소 중)

- **Controller → View 직결 제거**
  - `Controller.spawn_worker`의 `finished_all.connect(v.on_download_finished)` 제거
  - `DownloadFinished` 이벤트 버스로 발행 → `MainWindow._on_bus_download_finished` 구독
  - `Controller.on_download_finished`의 `self.view.extracted_data` 직접 쓰기 제거

- **Verifier 단일 검증 진입점**
  - `executor._verify_host_ffmpeg`가 `components._verify_ffmpeg` 대신 `Verifier.verify_binary` 위임
  - ffmpeg 검증 경로 단일화 (`components`의 플랫폼별 검증 로직은 deprecated)

- **`_note` §12-48 위반 제거** (`pot_manager.py`)
  - 문자열 매칭(`npm install`, `tsc compiling` 등) → `is_progress`/`component_id` 신호 기반 게이트
  - `_tick` 메서드 및 `_current_phase`/`_phase_start_time` 필드 제거
  - `tick_func=self._tick` 서브프로세스 호출 제거
  - `import time` 제거 (미사용)

- **테스트 현대화 (R2)**
  - 문자열 grep 기반 테스트 → 실행 기반 테스트로 교체
  - `test_heal_uses_progress_bar_not_bare_text`, `test_download_reports_progress_bytes` 변환
  - `test_pot_worker_tick_emits_heartbeat` 제거 (구 구현 테스트)

#### 문서 갱신

- `event_bus_map.md`: EventBus 구조 반영, `main.py` 표기 정정, EventBus 이벤트 13종 추가
- `event_bus_map.md` §5: `core/event_bus.py` 추가, `main.py` 책임 축소, EventBus 발행/구독 추가
- `event_bus_map.md` §3: EventBus 이벤트 13종(E1~E13) 테이블 추가

#### 버전

- `config.APP_VERSION = "v4.0.0"`
- `pyproject.toml` version = `"4.0.0"`

---

### 2026-10-01 — v3.13.3 : READY 게이트 상위 승격 · heal 진행 바 · 누락 WARN 전파 (minor)

#### 주요 변경 사항

- **READY 게이트 단독 판정 권한 승격**: `UpdateWorker`의 조기 READY 발행을 차단하고, `StartupCoordinator`가 의존성(deps) 및 POT 서버 준비 신호를 모두 수신한 후 `Environment ready`를 단독 발행하도록 개선.
- **`ensure_ffmpeg` 성공/실패 계약 정규화**: `FfmpegErr.OK` 명시적 성공 코드를 도입하여 truthy/falsy 판정 오류로 인한 오판정 해소 및 호출부 비교 일원화.
- **Heal 진행 바 배선 및 규격 단일화**: 수급 시 `ProgressBar` 재사용, `phase()` 메서드로 상태 토큰 전환(`starting`/`downloading`/`verifying`/`completed`/`failed`) 지원 및 TUI 진행률 표출 보장.
- **누락 경고(WARN) TUI 노출 흐름 개선**: 의존성 누락 감지(`_detect_missing`)와 복구(`_heal_missing`)를 분리하여 `헤드로그 → 누락 WARN → heal 진행 바 → READY` 순서로 TUI에 정상 표출되도록 정돈.
- **TUI/F12 노이즈 격리**: `Environment ready` 단독 라인 표기 복원, 상세 절대경로 및 복구 내역은 F12 상세 로그로 분리.
- **죽은 신호 정리**: 슬롯 없이 방치되던 `UpdateWorker.work_tick` 시그널 및 발행 코드 완전 제거.

#### 검증 및 문서화

- `pytest` 957 passed (신규 계약 테스트 22개 포함).
- 이벤트 배전반 전수 문서화 반영 (`docs/architecture/event_bus_map.md`).

---

### 2026-09-30 — v3.13.3 : 자가치유 배선 (런타임 오류 감지 및 Probe 구조화) (minor)

#### 주요 변경 사항

- **런타임 의존성 결함 감지 SSOT (ADR-020)**: `except Exception`에서 `errno`가 삼켜지던 문제를 수정하여, 바이너리 손상/실행 불가 시 `OSError(ENOEXEC)` 등 구조적 예외(`_EXEC_BROKEN`)를 상위로 전파하도록 정규화.
- **Probe 책임 분리 및 단계화**: Probe는 자체 판정 없이 신호만 상위 오케스트레이터로 전달하고, 복구는 `bridge`를 통해 단일 창구로 위임 (실행 → `youtube_dl_class()` → `extract_info()` 3단계 검증).
- **컴포넌트 식별 강화**: `OSError.filename` 및 `MIRROR_REGISTRY` 역조회를 통해 손상된 컴포넌트(Node, FFmpeg 등)를 정확히 식별하여 부분 복구 수행.
- **스폰 전 사전 무결성 검증**: `main.js` 크기 사전 확인(`build_artifact_intact()`)을 통해 0바이트 손상 파일에 대한 20초 폴링 대기 제거.
- **`bgutil_server.log` 보존**: 파일 오픈 모드를 `O_APPEND`로 수정하여 다중 기동 시 로그 truncate 유실 방지.
- **바이너리 필수 구성원 검증**: `component_intact` 검증 시 디렉터리뿐만 아니라 실행 파일 자체의 존재를 필수로 확인하여 누락 포착.
- **Heal 결과 구조화 (`Result.code`/`cause`)**: 문자열 기반 실패 판정을 제거하고 `code` 및 `healable` 프로퍼티 기반 기계적 판정 체계 구축.
- **자가치유 검증 드라이버 안착**: `scripts/heal_matrix.py` 신설 (29개 삭제/손상 시나리오 자동 복구 검증).

---

### 2026-09-30 — v3.13.2 : yt-dlp in-process 전환 · 신호 단독 판정 · 의존성 4상태 SSOT (minor)

#### 주요 변경 사항

- **yt-dlp In-Process 패키지 로더 도입 (ADR-016)**: PyInstaller onefile 매 기동 압축 해제 오버헤드를 제거하고 `writable_base()/yt-dlp` whl을 직접 로드하여 YouTube 분석 속도를 14.4초에서 2.5초로 대폭 단축.
- **yt-dlp 진행/완료 판정 SSOT (ADR-019)**: 정규식 파싱(`_DONE_RE`)을 폐기하고 yt-dlp의 `d["status"]`(`downloading`/`finished`) 구조화 신호 기반 판정으로 전면 전환.
- **의존성 판정 4상태 전이 모델 (ADR-017)**: `READY`, `FIRST_RUN`, `UPDATE`, `DAMAGE` 4개 상호 배타적 상태로 정립 (`UPDATE` 상태는 구버전 사용 가능 보장).
- **게이트 판정 Enum화**: 문자열 리터럴 기반 게이트 판정을 `Gate` enum으로 교체하여 타입 안전성 확보.
- **쿠키 및 옵션 전달 보정**: in-process 전환에 맞춰 `extractor_args`, `po_token` 등 누락되던 인자 전달 복원 및 쿠키 객체 정규화 헬퍼 적용.
- **의존성 단일 출처화**: 소스 코드 내 분산되어 있던 `import yt_dlp`를 `infra/ytdlp/inprocess.py` 단일 모듈로 일원화.

---

### 2026-09-30 — v3.13.1 : 진행 제자리 갱신 · 오류 원문 보존 · 컨테이너-코덱 정합성 · UI 일관성 (minor)

#### 주요 변경 사항

- **오류 진단 상세 보존 (F12)**: `LogEvent.detail` 필드를 도입하여 TUI에는 55자 요약을 표시하고, F12 및 로그 파일에는 예외 원문 전문을 온전히 보존.
- **컨테이너-코덱 자동 정합화 (`container.py`)**: 비디오/오디오 코덱(VP9/Opus 등)에 맞는 적합한 컨테이너(MKV/MP4) 자동 선택 및 무분별한 webm 폴백 방지.
- **진행률 제자리 갱신 및 게이지 보정**: 진행 틱에 `component_id`를 배선하여 TUI 행 덮어쓰기 보장, 배치 진행률(`batch_percent`) 계산 정상화.
- **설정창 드롭다운 스타일 통일**: 드롭다운 UI 스타일 표준화(패딩 12px, 테두리, Cascadia Mono 폰트) 및 Qt 이벤트 필터 기반 레이아웃 보정.
- **서브프로세스 종료 예외 로깅**: POT 서버 종료 실패 예외를 삼키지 않고 `log_history`에 명시적 기록.

---

### 2026-09-28 — v3.13.0 : 로그 규격 재설계 · 오류 분류 계층 신설 · 보안 및 무결성 강화 (minor)

#### 주요 변경 사항

- **의존성 판정 SSOT (`component_intact`)**: 상위 디렉터리 존재 여부만 보던 느슨한 검사를 패키지 구성원 필수 검사(`_SIBLING_PACKAGE`, `_COMPONENT_INTEGRITY`)로 강화하여 부분 결손 탐지 보장.
- **게이지 렌더링 규격 단일화**: 로그 게이지 출력을 `GAUGE → PCT → SPEED` 순서로 일원화하고, 렌더러와 발행자 간 책임 분리(발행자는 `LogEvent` 수치 필드만 전송, 렌더러가 조립).
- **디렉터리 컴포넌트 신선도 판정 보정 (`is_stale`)**: 단순 폴더 존재가 아닌 바이너리 온전성을 함께 검증하여 무한 재수급 방지.
- **동시성 다운로드 경로 격리**: `Committer.commit()`이 공유 `downloads/` 디렉터리를 일괄 삭제하던 문제를 수정하여 해당 작업이 생성한 컴포넌트만 격리 삭제.
- **아카이브 추출 보안 강화 (`safe_archive.py`)**: Zip/Tar 압축 해제 시 상위 디렉터리 탈출(`../`) 및 절대 경로를 차단하는 안전 추출 단일 창구 구축.
- **배포판 무결성 검증 (`integrity_notice.py`, `payload_manifest.py`)**: 배포판 파일 해시 매니페스트를 빌드 시 발행하고, 기동 시 네이티브 바이너리 해시 검증 및 변조 시 재설치 안내창 표시.
- **바이너리 원자적 교체 (`_promote_extracted_binaries`)**: node/bgutil 갱신 시 `_incoming` 형제 디렉터리 스테이징 후 atomic rename/교체 기법 적용으로 갱신 중 크래시 시 파일 유실 방지.
- **배포판 불필요 번들링 제거 (`ChzzkTube.spec`)**: 첫 기동 시 네트워크로 수급되는 외부 의존성(yt-dlp, ffmpeg, node, bgutil)의 spec 내 정적 동봉을 전면 제거하여 빌드 크기 및 복잡도 축소.
- **CI 자동화 파이프라인 신설 (`test.yml`)**: GitHub Actions에 Compile, Pytest, Mirrors 3개 검증 잡 구축.
- **TUI 로그 개행 및 헤더 포맷팅 최적화**: 분석 기동 시 로그 덮어쓰기 방지 개행 일원화, 다중 라인 분석 로그의 반복 헤더 생략(`is_continuation`), 헤더 32자 고정폭 유지.
- **오류 분류 전용 모듈 신설 (`core/diagnostics/error_log_handler.py`)**: 20종의 `ErrorCode` 정의 및 문자열 파싱 없는 구조화된 예외 분류 체계 구축.
- **좀비 POT 서버 정리 및 클라이언트 회전 제거**: 미사용 서버 프로세스 강제 회수 킬체인 적용, 불안정한 앱 레벨 클라이언트 회전을 폐기하고 yt-dlp 순정 폴백으로 위임.
- **성능 최적화**: 이모지 감지 알고리즘 최적화로 reflow 시간 86% 단축.

#### 규격 및 검증

- HANDOVER 규격 동기화 (개행 불변식, 출력 기반 판정 금지, 오류 분류 전파 계약).
- 단위 테스트 및 회귀 테스트 통과 확인.

---

### 2026-09-28 — v3.12.7 : 앱 상태 경로 통합·첫 실행 UX 개선·L0 Fast-Path 최적화·F12 재정규·yt-dlp SHA-256 검증 복원 (patch)

#### 배경 및 주요 변경 사항

- **앱 상태 경로 통합 (설정·로그·의존성 단일 루트)**:
  - 이전에는 `CONFIG_DIR`만 실행 모드마다 달라 설정이 `Dev=<repo>/`, frozen=exe옆으로 흩어지고, 의존성은 별도로 `writable_base()`에 위치해 앱 상태가 3곳에 분산됨.
  - 설정(`dl_config.json`)·로그(`logs/`)·의존성(ytdlp/ffmpeg/node/bgutil)을 **전부 `writable_base()` 단일 루트**로 통합. Windows `%LOCALAPPDATA%\ChzzkTube`, macOS/Linux `~/.chzzktube` (Dev/Frozen 동일).
  - `writable_base()`에 `sys.platform == "win32"` 가드 추가 — `LOCALAPPDATA`는 Windows 전용 환경변수이므로 macOS에서 같은 이름의 변수가 우연히 있으면 엉뚱한 경로로 생성되던 결함 수리.
  - 기동 시 1회성 마이그레이션(`migrate_legacy_state()`)으로 옛 위치의 `dl_config.json`·`logs/`를 이관. 대상 존재 시 건드리지 않으며(멱등), 실패해도 예외를 전파하지 않음.
- **의존성 SSOT를 설정 파일로 이관**:
  - `provision_manifest.json`이 이미 "설치 시 검증 완료된 의존성 레지스트리"였으나, 앱 상태를 한 곳에 모으는 취지에 따라 `dl_config.json`의 최상위 `deps` 키로 흡수.
  - `ProvisionManifest.load()`는 `config.deps` 우선, 없을 때만 manifest 파일로 fallback(구버전 호환). `save()`는 앱 상태 루트일 때 이중 기록.
  - `load_config()`의 `download_path` 경로 유효성 검사를 **사용자 설정에만** 적용 — 종전에는 경로가 무효하면 파일 전체를 버려 기계 기록인 `deps`도 함께 사라지던 결함 수리.
- **첫 실행 UX 개선 — 'FAIL 공포감' 제거**:
  - 포터블 앱 첫 실행은 의존성이 없는 것이 **설계 의도**(곧 수급함)인데, `FAIL`+빨강이 3~4줄 쏟아져 "프로그램이 고장 났나?"라는 오해를 유발.
  - **first run 판별은 설정 파일 부재 단독 기준**(`is_first_run()`). deps가 비어 있는 상태는 '설치 실패'와 '미실행'을 구분하지 못하므로 파일 존재로 판별.
  - first run + 미설치 → `FETCH`(흰색) status. 게이트는 `FETCH`도 차단 사유로 삼아 **표기만 중립, 동작은 FAIL과 동일** 유지.
  - first run에서는 deps 검사 라인을 아예 띄우지 않고 **곧바로 progress bar(수급 진행)로 대체** — 무엇이 진행 중인지가 사실로 보인다.
- **L0 Fast-Path 최적화 — 기동 14초 → 2초**:
  - `check_deps()`가 매번 subprocess(yt-dlp/ffmpeg/node `--version`, ~1,500ms × 4)를 띄우던 구조를, manifest에 기록된 검증 결과 + 파일 실존 확인(0회 subprocess)으로 대체.
  - `node_exe(probe_version=False)`로 버전 probe를 옵션화 — 기동 게이트 경로는 0회, 수급·검증 경로는 기존처럼 정확한 버전 필터 유지.
  - `check_deps()`의 60초 캐시 제거. 목적이던 "중복 subprocess 방지"는 L0 최적화로 이미 불필요해졌고, 기동 경로는 판독을 위해 매번 풀 판정한다.
  - 실측: `check_deps()` 6,000ms → **40.6ms**(subprocess 0회), `verify_deps_integrity()` 500ms → **0.4ms**, `installed_version()` 200ms → **0.05ms**.
- **F12 재정규 — 원문 창고 원칙 복원**:
  - F12에 진행률 하트비트가 0.15초 간격으로 누적되며, 4개 컴포넌트가 **병렬 다운로드**되므로 바가 섞여 어느 것인지 판독 불가. 정작 "어떤 URL을 받았고 어떤 명령을 돌렸는지"라는 F12 본래 목적이 가려짐.
  - `raw_log._dispatch()`에서 `is_progress=True` 이벤트를 F12 구독자·`full_events` 링·`log_history`에서 제외. 진행률은 TUI에서 `component_id`로 제자리 갱신되므로 정보 손실 없음.
  - `is_progress=False`인 상태 전이(`ytdlp installed`, `download failed`)는 F12에 유지.
  - `LOGGING_POLICY.md` §1.1에 명시적 예외로 등재.
- **수급 무결성 복원 — yt-dlp SHA-256 검증**:
  - `planner._fetch_from_github()`가 GitHub 경로에서 sha256을 `None`으로 반환해 **3개 컴포넌트(ytdlp/node/bgutil)가 무검증 수급**을 조용히 통과 — HANDOVER §27 위반.
  - yt-dlp 릴리스가 `SHA2-256SUMS` 애셋을 배포함을 실측 확인(1,595 B)하고, `Planner._fetch_release_sha256()`로 조회·파싱 추가. GitHub `digest` 필드는 신뢰하지 않고 공식 체크섬 파일만 사용.
  - bgutil은 소스 체크섬이 없어 검증이 **구조적으로 불가능**하므로(공식 예외) F12에 `UNVERIFIED` 명시 — `planner`·`downloader` 양쪽에 기록. 방어선은 실행 검증(`Verifier.verify_binary`) + 다음 기동 `manifest.is_stale()` 2중.
  - `downloader` 완료 라인의 `sha256: none...` 표현을 `sha256: UNVERIFIED`로 교체.
- **버그 수정**:
  - `planner`의 `f"v{version}"` 하드코딩으로 nodejs.org(버전에 이미 `v` 포함)가 `vv22.23.3`로 로그·manifest 오염 → `_with_v_prefix()` 헬퍼로 정규화.
  - resolver 3종(`yt_dlp_path`/`ffmpeg_exe`/`node_exe`)의 반환 타입 힌트만 `Path | None`이고 실제 반환은 `str`이었던 불일치. `Path` 객체 반환으로 통일해 `.exists()` 호출 크래시를 원천 차단.

- **작업 큐 경계 개행 정정 (불변식 43)**:
  - 이전 불변식은 "미디어 전환 시에만 빈 줄(여백) 1개"라고 적혀 있었으나, 실제 구현은
    (a) 메커니즘이 `insertBlock()` 1회 = **개행 한 줄**이고,
    (b) 호출 지점이 "다운로드 배치 종료마다"여서
    **같은 URL을 3회 연속 다운로드해도 매번 개행이 삽입**되고 있었다. 문서와 구현이 어긋나 있었다.
  - 용어를 "여백" → **"개행"**으로 통일한다. "여백"으로 읽히면 상시 유지되는
    tail padding(`TAIL_PADDING_BLOCKS = 2`)과 혼동되므로 구분 불가.
  - 호출 계약 명시: READY 후 첫 분석 / 다운로드 배치 종료(미디어 동일 무관) /
    분석 오류 종료(다운로드 없이) — **3개 지점 모두 판별 없이 항상 1회 호출**.
  - `add_task_separator()` docstring과 HANDOVER §6·§8·§12 서술을 모두 정정.
  - `_pending_blank` 플래그가 separator와 tail padding을 구분하지 못할 가능성을
    4개 조합(일반↔status 선행, separator 연속 호출 등)으로 실측 검증했으나
    버퍼와 렌더의 개행 수가 일치해 **현재는 결함이 없음**을 확인 (회귀 테스트로 고정).

- **§3.5 진행률 바 규격 정정**:
  - 이전 문서가 실제 구현과 어긋나 있었다 (코드 실측 대조로 확인).
  - `GAUGE` **"고정 10블록" → 16블록**. 예시 글리프 `[██████░░░░]`(제곱 브라켓) →
    실제 `━`(U+2501) · `╸`(U+2578) · `┈`(U+2508) (Sleek Dash & Head 프레임리스).
  - `PCT` **"3폭" → 숫자 3폭 + `%` = 총 4폭** (`0%` / `65%` / `100%`).
  - 각 필드는 값이 없으면 필드와 구분자를 함께 생략하며, 존재할 때만 고정폭을 유지한다.
  - `spec`은 deprecated지만 MSG 선두 `[tag]`로 흡수되어 계속 렌더된다(HANDOVER §3.3) —
    "구문 선행 `[tag]`"는 사라진 게 아니라 MSG 안으로 옮겨졌다.
  - `log_emitter.py`의 관련 주석도 실제값으로 정정하고, 회귀 테스트 12개를 추가해
    폭·글리프·순서가 되돌아가지 않도록 고정한다.

#### 불변식 신규 (HANDOVER §12)

| # | 불변식 |
| --- | --- |
| 44 | POT prewarm 무조건 기동 — 게이트 유일 경로. `pot_status` 조건 분기 금지 (v3.12.7 실측 deadlock) |
| 45 | first-run 판별은 설정 파일 부재 단독 기준 |
| 46 | 의존성 판정 status 2중 계약 (`FETCH`/`FAIL`), 게이트는 `FETCH`도 차단 |
| 47 | F12 = 원문 창고, 진행률 제외 |

#### 회귀 방지 테스트

| 파일 | 케이스 | 검증 대상 |
| --- | --- | --- |
| `test_config_state_paths.py` | 20 | 경로 통합·마이그레이션 멱등·deps SSOT |
| `test_first_run_fetch_ux.py` | 15 | `FETCH` 라벨·흰색 렌더·progress bar 경로 |
| `test_deps_missing_scenarios.py` | 24 | 5개 부재 시나리오(first run/not first run 분기) |
| `test_deps_fallback_logging.py` | 8 | 엣지케이스 로깅·subprocess 0회 |
| `test_task_separator.py` | 7 | 작업 큐 경계 개행 계약 (불변식 43) |
| `test_progress_bar_spec.py` | 12 | §3.5 진행률 바 규격 (폭·글리프·순서) |
| `test_startup_gate_regressions.py` | +2 | prewarm 무조건 기동(불변식 44) |
| `test_progress_integration.py` | 갱신 4 | F12 진행률 제외(불변식 47) |

**테스트 482개 통과.**

---

### 2026-09-27 — v3.12.6 : 연령제한 풀포맷 분석 및 다중 클라이언트 PO 토큰 연계·TUI 텍스트 전면 화이트 롤백·작업 분리선 확립·No Suitable Extractor 버그 수리·미러 생성기 최신화 (patch)

#### 배경 및 주요 변경 사항

- **연령제한 영상 풀포맷(Full Formats) 분석 및 해상도 수동 선택 복원**:
  - YouTube 연령제한 영상(`age-restricted` / `needs_auth`) 분석 시, yt-dlp 순정 `web_creator` 클라이언트가 요구하는 GVS PO 토큰이 누락되어 360p(포맷 18) 1개로 다운그레이드되던 문제를 해결.
  - `_apply_pot_opts`에서 yt-dlp 권장 규격에 맞춰 `web.gvs+TOKEN`, `web_creator.gvs+TOKEN`, `web+TOKEN`, `web_creator+TOKEN`을 동시 주입하고, 온디맨드 서버 스폰을 연계하여 다운로드 전 분석 단계에서도 1080p, 720p 등 21개 풀포맷이 드롭다운과 콘솔에 온전히 노출되도록 개선.
  - `_POTWorker._cleanup`에서 정상 성공 시 `_server_proc`를 즉시 강제 종료해 서버가 죽던 버그를 수리하고, `POTManager`가 프로세스 수명을 보존하도록 개편.
- **TUI 콘솔 텍스트 및 컬럼 전면 화이트(#ffffff) 롤백**:
  - 가독성을 저해하던 청록색/유색 텍스트를 제거하고, 시간, 구조선(`│`), 상태 태그(`OK`, `RUN`, `READY`, `DONE` 등), 본문 메시지 일체를 순수 화이트(#ffffff)로 롤백.
  - 시스템 심각 오류(`FAIL`) 및 경고(`WARN`)만 레드/옐로로 유지하여 시각적 안정감 확립.
- **`No suitable extractor found for URL` 원천 결함 수리**:
  - `pylib_bootstrap.py`의 `del sys.modules[mod_name]`이 기동 후 재호출되어 `yt_dlp` 모듈 캐시를 파괴하고 추출기 목록(`_ies`)을 증폭시키던 치명적 결함을 원천 제거.
  - `po_client.py`의 `extract_video_id` 정규식에 누락되었던 `/live/` 경로 보정 및 채널/플레이리스트 탭 라우팅(`/@handle/featured` 등) 완벽 지원.
- **미디어 간 시각적 분리선(`add_concise_task_separator`) 정책 개선**:
  - **첫 분석 실행 시**: `READY` → `ANAL RUN` 사이에 구분선 1회 추가 (작업 시작 시각화).
  - **단일 미디어 작업 내부**(`ANAL OK` → `DL RUN` → `batch finished`): 구분선 **없음** (불필요한 개행 배제).
  - **분석 실패**(`ANAL FAIL`): 구분선 추가 (작업 실패로 종료 표시).
  - **다운로드 완료**(`DL DONE/FAIL` + `batch finished`): 구분선 추가 (배치 작업 종료 표시).
  - 모의 객체 및 예외 상황에 대비하여 `hasattr` 기반 안전 호출 가드 적용.
- **불필요한 PO 토큰 로깅 억제 및 실무 표준 메타데이터 출력**:
  - 치지직 링크 분석 시 불필요하게 출력되던 `POT` 상태 태그 및 `[-]` 로그를 전면 억제하고, 유튜브 성인인증/멤버십 등 의미 있는 게이트 상태(`[needs_auth]`)만 표출.
  - 채널명 프리픽스(`[채널명] · [제목]`) 및 실무 표준 풀포맷 정보(`[1080p60] · 860k · [AV1] (av01.0.09M.08) · [OPUS]`) 조판 확립.
- **`sync_mirrors.py` 미러 생성기 77개 전체 모듈 누락 방지 최신화**:
  - `yt_dlp_binary.py` 오타 수정, 누락되었던 서브패키지 `__init__` 모듈 전수 등록 및 고유 미러 파일명 매핑 보강.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `core/config.py`, `pyproject.toml`, `README.md` | 버전 `v3.12.6` 갱신 |
| `core/client_opts.py` | `_apply_pot_opts` 온디맨드 스폰 및 다중 클라이언트(web/web_creator) PO 토큰 공급 |
| `control/pot_manager.py` | `_POTWorker._cleanup` 서버 프로세스 보존 및 `POTManager` 수명주기 관리 수리 |
| `ui/log_console.py` | 구조선, 상태 태그, 본문 일체 화이트 롤백 및 작업 구분선 지원 |
| `ui/main_window.py` | 첫 분석 실행 시 `READY`→`ANAL RUN` 구분선, 작업 내부(`ANAL OK`→`DL RUN`) 구분선 제거, 실패/완료 시 구분선 추가 |
| `infra/pylib_bootstrap.py` | `del sys.modules` 모듈 캐시 파괴 버그 제거 |
| `infra/po_client.py` | `extract_video_id`에 `/live/` 정규식 추가 |
| `sync_mirrors.py` | 77개 모듈 전수 등록 및 패키지 init 충돌 방지 매핑 최신화 |
| `tests/test_analyze_state.py` | `_FakeConsole` 및 `_FakeMain`에 `add_concise_task_separator` 스텁 추가 |
| `tests/test_analysis_timeout.py` | `_ArmFake`에 `_first_analysis_after_startup` 플래그 및 `add_concise_task_separator` 스텁 추가 |

#### 검증

- `uv run pytest tests/` -> 400 passed, 3 skipped, 0 failed in 9.96s (100% Green)
- GUI 실기 검증(`verify_age_gui.py`): 연령제한 영상 21개 풀포맷 수급 및 `[1080p60]...` 정상 로그 확인 (`captures/age_full_format_verified.png`)
- `uv run python sync_mirrors.py` -> 77개 미러 전체 동기화 완료

---

### 2026-09-27 — v3.12.5 : TUI 인터랙티브 개편 및 렌더링 최적화(SPEC-2026-UI-002)·Sleek Dash & Head 프로그레스 바·단축키 바 모던화·1줄 성공 뱃지 및 노이즈 격리·DirectWrite 서브픽셀 렌더링 결함 제거·테스트 스위트 전수조사 정비 (patch)

#### 배경 (TUI 인터랙티브 개편 및 렌더링 최적화 SPEC-2026-UI-002)

- **Windows DirectWrite/ClearType 서브픽셀 렌더링 결함 및 텍스트 뭉개짐 원천 해결**:
  - `QApplication` 생성 직전 `setHighDpiScaleFactorRoundingPolicy(PassThrough)` 적용으로 125%/150% 윈도우 배율 픽셀 뭉개짐 방지.
  - 전역 폰트 및 `ConciseLogConsole`에 VSCode 스타일 `QFont` 엔진 설정: `PreferNoHinting`(그리드 스냅 왜곡 해제), `NoSubpixelAntialias | PreferAntialias`(ClearType 무지개색 줄무늬 원천 차단), `Weight.Medium`(맥OS/VSCode Stem Darkening 모사), `AbsoluteSpacing(0.0)`(글리프 1px 틈새 밀착).
  - **`WA_OpaquePaintEvent` 제거**: `QTextEdit` 뷰포트 배경 덮어쓰기 시 픽셀이 겹쳐 찰흙처럼 번지던 원인인 `WA_OpaquePaintEvent=True`를 완전히 제거하여 프로그레스 바 갱신 시 글자가 깨끗하게 다시 그려지도록 교정.
  - **창 리사이즈 텍스트 증발 방지 (디바운스 리플로우)**: 창 크기 조절 시 매 픽셀마다 `te.clear()`가 연속 호출되어 화면이 비어버리던 결함을 60ms 디바운스 타이머(`_resize_timer`)로 안정화.
- **Sleek Dash & Head 프로그레스 바 글리프 사양 및 투톤 컬러 적용 (프레임리스 16칸)**:
  - 투박한 풀 블록(`█`) 및 대괄호(`[ ]`) 대신 볼드 수평선(`━`, U+2501, `#E5E5E5`), 인디케이터 헤드(`╸`, U+2578, `#00D8B4`), 미세 점선 트랙(`┈`, U+2508, `#383838`) 기반 16칸 고정폭 투톤 게이지 구현.
  - `_log_bar(bar_frac, width=16)` 함수 전면 개편 및 프로비저닝 `Executor._fmt_progress`에 투톤 슬릭 바 완전 적용.
- **State 1(첫 실행 포터블 의존성 수급 단계) 공포감 배제 및 완전 구현**:
  - 첫 실행 시 컴포넌트 부재로 인한 붉은색 `DEPS FAIL` 태그 출력을 전면 차단(`to_tui=False`)하여 시스템 오류 오인 방지.
  - 초기 수급 플랜 등록 시 4개 컴포넌트(`yt-dlp`, `ffmpeg`, `node`, `bgutil`)에 대해 `QUEUE` 태그(`┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈  0% · waiting`)를 고정 4행으로 즉시 등록.
  - 다운로드 시 `FETCH` 태그(`━╸┈`)로 제자리 인플레이스 갱신 및 완료 시 `OK` 확정.
  - 수급 중 상단 인풋 필드 딤(Lock) 처리 및 `> Initializing portable runtime environment... (ESC Cancel)` 플레이스홀더 표출.
- **단축키 내비게이션 바 및 하단 액션 바**:
  - 대괄호와 파이프를 제거하고 미들 닷(`·`) 기반 여백 분할 디자인 적용: `F1 Change · F2 Open · F12 Log · F3 Settings`.
  - 사용자의 요청에 따라 키 심볼 및 텍스트를 안정감 있는 기존 파스텔 톤(`#ce9178`, hover `#ffffff`, `#252526`)으로 롤백 복구.
  - 하단 액션: `F4 Load .txt · ESC Clear · ↵ Start`.
  - 다운로드 진행 중(State 3): `ESC Abort` 전환.
- **노이즈 격리 및 단 1줄 성공 요약 뱃지 치환 (State 2 완성)**:
  - 일반 기동 시 쏟아지던 10줄의 헬스체크 및 절대 경로(`AppData\Local\...`)를 F12 상세 로그(`to_tui=False`)로 격리.
  - 메인 콘솔에는 `✔ Environment ready  (ytdlp ... · ffmpeg ... · node ... · pot active)` 단 1줄의 성공 뱃지만 표출하고 하단 캔버스를 깨끗하게 비움.
- **`qt-pilot` MCP 도구를 활용한 실시간 E2E 시각 검증 하네스 연동**:
  - `get_widget_tree`, `capture_ui`, `click_widget` 및 소켓 `resize` 명령을 통해 실시간 화면 캡처, 리사이즈 안정성 및 E2E 기능 검증 완료.

#### 이전 배경 (v3.12.4 → v3.12.5)

- **버전 단일 진실(SSOT) 결함 전면 해소 및 자동 검증망 구축**:
  - `config.APP_VERSION`을 공개 상수로 승격하고, `chzzktube.__version__` 표준 패키지 메타데이터 연동.
  - `bump_version.py`를 개편하여 `config.py`와 `pyproject.toml`의 버전을 원자적으로 동시 갱신하도록 수리 (버전 엇갈림 원천 차단).
  - `tests/test_version_consistency.py` 단위 테스트 5종을 신설하여 `config.APP_VERSION == "v" + pyproject.toml == __version__ == README == HANDOVER` 정합성을 상시 강제.
  - `README.md` 방치된 구버전(`v3.12.1`)을 최신 `v3.12.5`로 완전 동기화.
  - TUI 기동 시 콘솔 첫 줄에 앱 버전 헤더(`[HH:MM:SS] SYS │ OK │ MAIN │ ChzzkTube v3.12.5`) 1줄 발행 및 `SettingsDialog` 푸터에 버전 표시 라벨 추가.
- **레거시 `.pylib` 빈 디렉터리 무단 생성 차단 및 오버레이 격리**:
  - `pylib_bootstrap.py`에서 무조건적인 `os.makedirs`를 제거하여 빈 폴더 생성을 원천 차단하고, 기존 빈 디렉터리 잔재 자동 청소.
  - `tests/test_pylib_overlay.py`의 `writable_base`를 `tmp_path`로 격리하여 사용자 로컬 AppData(`%LOCALAPPDATA%\ChzzkTube`) 오염 방지.
- **테스트 스위트 전수조사 및 결함 정비 (P0~P5 완수, 100% Green 달성)**:
  - `docs/TEST_AUDIT_REPORT.md` 보고서에 도출된 5대 결함 로드맵을 전면 이행하여 상시 실패 8종 수리, 플랫폼 비호환 분기, 눈속임 및 자작 인형극 테스트 전면 퇴출.
  - `pytest tests/` 전체 실행 결과: 392 passed, 3 skipped, 0 failed 달성.
- **`smoke_test.py` 전면 개편 및 논블로킹 1초 무결점 하네스 구축**:
  - `MainWindow` 생성 후 `_startup_coord._state` 및 `_pot_manager` 바인딩 검증 추가.
  - 이벤트 루프 5회 펌핑(`app.processEvents()`)으로 비동기 워커 초기 시그널/크래시 무감지 결함 차단.
  - `SettingsDialog`, `CookieSelectDialog`, `ActionCountdownDialog`, `VerboseLogWindow` 4종 다이얼로그 무결성 검증.
  - `win.close()` 시 발생하는 `ExitConfirmDialog.exec()` 모달 블로킹(무한 대기)을 제거하고 `cancel()`, `deleteLater()`, `processEvents()`로 1초 내 즉시 정상 종료(Exit code 0) 보장.
- **눈속임 소스 텍스트 검사 5종 퇴출 및 실제 런타임/시그널 단위 테스트 전환**:
  - `test_defect1_tv_fallback.py`: 소스코드 `"순정"` 주석 grep을 `_make_ytdl_opts`의 순정 단일 `auto` 위임 옵션 빌드 런타임 검증으로 교체.
  - `test_chzzk_auth.py`: `inspect.getsource` 검사를 실제 `AnalyzeWorker.run()` 구동 및 `ChzzkAuthError` 시 `error_occurred`("chzzk cookie expired") 시그널 방출 런타임 검증으로 교체.
  - `test_live_recorder.py`: `inspect.getsource` 3종을 `callable()`, `_lr` 네임스페이스 격리 검사 및 `handle_stream_finish` 실행 시 `log_success_info` 런타임 호출 검증으로 교체.
  - `test_controller_no_duplicates.py`: 소스 텍스트 메서드 카운트 검사를 실제 `MediaController` 상태 머신(`begin_download`, `request_cancel`, `request_skip`, `on_download_finished`)의 상태 전이 및 시그널 방출 런타임 검증으로 교체.
- **자작 인형극 `test_fallback_watchdog.py` 정상화**:
  - 프로덕션 코드와 무관했던 가짜 `_View` 클래스를 완전히 삭제하고, 실제 `StartupCoordinator`의 `report_deps(False)` 시 영구 잠금 계약(`ready_emitted`, `ui_unlocked` 미방출) 및 `MainWindow` 폴백 타이머 영구 부재 단언으로 전면 재작성.
- **플랫폼 분기 가드 및 Windows FFmpeg 호환성 정상화**:
  - `test_chzzk_live_integration.py`: Windows FFmpeg CLI가 `file:///C:/...` 형태 URI를 파싱하지 못하던 결함을 `str(playlist)` 로컬 경로 전달로 수정하여 정상화.
  - `test_v38_contracts.py`: macOS Homebrew Bottle 테스트 3종에 `@pytest.mark.skipif(sys.platform != "darwin")` 가드를 적용하여 Windows/macOS 교차 환경 무단언 실패 방지.
- **오류 로그 새니타이징 및 규격 정규화**:
  - `log_emitter.py`의 `emit_error_standard`에서 메시지 내 구분자(`│`) 및 개행(`\r`, `\n`)을 공백(`" "`)으로 치환(Sanitize)하여 TUI 4컬럼 파괴 방지.
  - `_normalize_action`에서 미허용 액션 전달 시 빈 문자열 `""`을 반환하도록 정규화.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `core/config.py`, `chzzktube/__init__.py` | `APP_VERSION` 공개 상수 승격, `__version__` 표준 패키지 메타 노출 |
| `bump_version.py` | `config.py`와 `pyproject.toml` 원자적 동시 버전 갱신 지원 |
| `tests/test_version_consistency.py` | 버전 SSOT 5대 정합성 검증 테스트 신설 (5 passed) |
| `ui/main_window.py` | 기동 시 TUI 콘솔 첫 줄에 앱 버전 헤더(`SYS │ OK │ MAIN │ ChzzkTube v3.12.5`) 1줄 발행 |
| `ui/dialogs.py` | `SettingsDialog` 푸터에 앱 버전 표시 라벨 추가 |
| `README.md` | 버전 `v3.12.5` 동기화 |
| `infra/pylib_bootstrap.py` | 빈 `.pylib` 생성 차단 및 빈 디렉터리 잔재 자동 청소 |
| `tests/test_pylib_overlay.py` | `writable_base` 격리(`tmp_path`)로 사용자 환경 오염 방지 |
| `core/log_emitter.py` | `_normalize_action` 미허용 액션 `""` 정규화 및 `emit_error_standard` 구분자/개행 새니타이징 |
| `smoke_test.py` | 비동기 워커 생존 검증, 다이얼로그 4종 검증, 모달 블로킹 방지 논블로킹 회수 |
| `tests/test_chzzk_live_integration.py` | Windows FFmpeg `file:///` URI 비호환 -> `str(playlist)` 로컬 경로 전달 |
| `tests/test_v38_contracts.py` | macOS Bottle 테스트 3종 `@pytest.mark.skipif` 가드 적용 |
| `tests/test_defect1_tv_fallback.py` | `"순정"` 주석 grep -> `_make_ytdl_opts` 단일 auto 위임 옵션 런타임 검증 |
| `tests/test_chzzk_auth.py` | `inspect.getsource` -> 실제 `AnalyzeWorker.run()` 시그널 방출 런타임 검증 |
| `tests/test_live_recorder.py` | `inspect.getsource` 3종 -> `callable()`, `log_success_info` 런타임 호출 검증 |
| `tests/test_controller_no_duplicates.py` | 메서드 카운트 -> `MediaController` 상태 머신 전이 및 시그널 런타임 검증 |
| `tests/test_fallback_watchdog.py` | 가짜 `_View` 삭제 -> 실제 `StartupCoordinator` 영구 잠금 계약 런타임 검증 |
| `tests/test_ui_startup.py` | 하드 슬립(1100ms -> 100ms) 단축 및 `_pot_manager.cancel()` 자원 회수 |
| `docs/TEST_AUDIT_REPORT.md` | P0~P5 조치 완료 현황 및 최종 통계 갱신 |
| `docs/HANDOVER.md` | 버전 SSOT 계약 갱신, test 자산 모듈 리스트 신설, 유지보수 원칙, 불변식 37-39, 하지 말 것 조항 신설 |

#### 검증

- `uv run pytest tests/` -> 392 passed, 3 skipped, 0 failed in 13.5s (100% Green)
- `uv run python smoke_test.py` -> ALL PASS (1초 내 정상 종료)
- `uv run python sync_mirrors.py --check` -> 70개 미러 전체 동기화 완료 (0 changed, 0 missing)
- `uv run python sync_mirrors.py` -> 66개 미러 전체 동기화 완료

---

### 2026-09-26 — v3.12.4 : pot_server DEFAULT_HOST re-export 누락 회귀 복구·POT 워커 크래시 F12 추적 보강·에러 버스 배선 안정화 (patch)

#### 배경 (v3.12.3 → v3.12.4)

- **`a034557` 커밋 F401 정리 후 `pot_server` re-export 누락 회귀 복구**:
  - `a034557` 커밋에서 미사용 import(F401) 자동 정리 중 `chzzktube/infra/pot_server.py`에서 `DEFAULT_HOST` import가 누락되어, `pot_manager.py` 실행 시 `ImportError: cannot import name 'DEFAULT_HOST' from 'chzzktube.infra.pot_server'`가 발생하며 POT 워커가 기동 0.001초 만에 즉시 사망하던 회귀 결함을 복구.
- **`_POTWorker` 예외 은폐 방지 및 F12 크래시 트레이스백 발행**:
  - `_POTWorker.run()`의 `except Exception` 블록에서 예외 발생 시 `self.outcome`에만 문자열을 담고 F12에는 아무런 로그도 남기지 않아 사용자가 원인을 파악할 수 없었던 문제를 해결. 예외 발생 시 전체 Traceback을 F12에 즉시 발행하도록 방어.
- **`StartupCoordinator`와 `test_coordinator.py` 테스트 계약 일원화**:
  - `_on_pot_status("failed")`에서 표준 에러 형식(`server failed → check logs (F12)`)을 발행하여 `test_pot_failed_maps_to_fail_status` 테스트를 통과시키고, `report_pot()`의 중복 발행을 차단하여 TUI에 단 1회만 단일 에러 라인이 노출되도록 보장.
- **`raw_log.log_f12_cli` 빈 커맨드 계약 복원**:
  - `cmd == ""` 입력 시 이벤트를 발행하지 않는 기존 계약을 준수하도록 가드를 복원하여 `test_v38_contracts.py` 회귀 방지.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `infra/pot_server.py` | `DEFAULT_HOST` re-export 복원 (`po_client`로부터 import) |
| `control/pot_manager.py` | `DEFAULT_HOST, DEFAULT_PORT` 직접 참조 및 `_POTWorker.run()` 크래시 시 F12 traceback 기록 |
| `control/startup_coordinator.py` | `_on_pot_status("failed")` 표준 에러 단일 발행, `report_pot()` 중복 제거 |
| `core/raw_log.py` | `log_f12_cli` 빈 문자열 `cmd == ""` 조기 반환 가드 추가 |
| `core/config.py`, `pyproject.toml` | 버전 `v3.12.4` 패치 범프 |
| `tests/test_deps_bgutil_and_pot_fixes.py` | `test_startup_coordinator_no_duplicate_pot_failed` 검증 동기화 |

#### 검증

- `pytest tests/test_deps_bgutil_and_pot_fixes.py tests/test_coordinator.py tests/test_pot_manager.py tests/test_po_client.py tests/test_provisioning_stdlib.py` → 전체 통과
- `gate` 모드 실행 시 `pot server bound (127.0.0.1:4416)` 정상 기동 실측 검증 완료

---

### 2026-09-26 — v3.12.3 : bgutil 의존성 다운로드 게이지 동시 노출·POT 컴파일러 creationflags KeyError 해결·TUI 중복 에러 로그 억제 (patch)

#### 배경 (v3.12.2 → v3.12.3)

- **bgutil 다운로드 게이지 4줄 동시 노출 및 실시간 수치 표시 정상화**:
  - `executor.py`의 `provision()` 시작 시점에 모든 컴포넌트(4개)에 대해 0% 초기 진행 라인을 TUI에 즉시 등록 및 발행하여, 기동 순간부터 4개 의존성 줄이 칼같이 동시에 정렬되어 표시되도록 보장.
  - GitHub zipball의 청크 전송 인코딩(`Transfer-Encoding: chunked`)으로 인해 `Content-Length`가 없을 때(`total <= 0`), `executor.py`의 `_on_progress`가 조기 리턴(`if total <= 0: return`)하여 `bgutil`의 다운로드 진행률 이벤트가 통째로 드롭되던 결함을 제거.
  - `downloader.py` 완료 시점 `effective_total = total if total > 0 else downloaded`로 100% 완료 콜백을 보장하고, 다운로드 종료 후 `bytes_downloaded` 기반으로 `f"{mb:.1f}/{mb:.1f} MB"` 및 100% 게이지 수치를 완벽하게 채워 `[██████████] 100% ·            · bgutil installed`와 같은 공백 버그 원천 차단.
- **POT 서버 staging 실패(`KeyError: 'creationflags'`) 원천 해결**:
  - `platform.py`의 `daemon_spawn_kwargs`에서 `use_no_window=False` 옵션 지정 시 `spawn_kwargs(False)`가 `{}`를 반환하여 Windows 환경에서 `kw["creationflags"] |= ...` 연산 중 `KeyError: 'creationflags'`가 발생하던 결함을 `kw["creationflags"] = kw.get("creationflags", 0) | ...`로 안전하게 수정.
  - 이로 인해 `tsc` 컴파일러 프로세스(`use_no_window=False`로 실행됨)가 스폰 직후 즉시 크래시되어 `main.js`가 빌드되지 못하고 `server failed`로 이어지던 근본 원인을 완벽히 해결.
- **POT server failed 중복 TUI 로그 제거**:
  - `pot_manager.py`가 실패 시 `pot_status_changed.emit("failed")`와 `pot_finished.emit(False, "failed")`를 연달아 발행함에 따라, `startup_coordinator.py`에서 `server failed`와 `server failed → check logs (F12)`가 TUI에 2줄로 중복 찍히던 문제를 해결.
  - `_on_pot_status("failed")`의 TUI 발행을 억제하고, `report_pot()`에서 표준 에러 헬퍼(`emit_error_standard`)로 1회만 단일 발행하도록 정리.
- **F12 상세로그 터미널 및 POT 수명주기 로깅 체계 고도화**:
  - `log_f12_cli`에 `stage`, `scope` 매개변수 및 `cmd=None` / `output=None` 2단계 호출을 지원하여, `$ cmd`가 시작과 완료 시점에 2번 중복 찍히던 문제를 방지.
  - POT CLI 및 네트워크/스폰 로그를 `stage="POT"`, `scope="CLI"/"NET"/"POT"`로 정규화하여 F12 필터링 및 가독성 개선.
  - POT 서버 바인딩 대기(`_wait_port`) 실패 시 `bgutil_server.log`의 tail을 F12에 즉시 덤프하도록 개선하여 디버깅 정보 확보.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `infra/platform.py` | `daemon_spawn_kwargs`에서 `kw.get("creationflags", 0)` 적용으로 `use_no_window=False` 시 `KeyError` 방지 |
| `control/startup_coordinator.py` | `_on_pot_status("failed")` TUI 중복 emit 억제 (단일 에러 표준화) |
| `infra/provisioning/executor.py` | `provision` 진입 시 전체 플랜 0% 즉시 emit, `total <= 0`에서도 진행률 표시, 완료 시 bytes 기반 nm 보정 |
| `infra/provisioning/downloader.py` | 다운로드 마감 시 `effective_total` 보정으로 100% 최종 리포트 보장 |
| `core/raw_log.py` | `log_f12_cli`, `log_f12_net`에 `stage`, `scope` 지원 및 CLI 프롬프트 중복 방지 |
| `control/pot_manager.py` | `_dbg`에서 `stage="POT"`, `scope="POT"` 정규 LogEvent 발행 |
| `infra/pot_server.py` | `_run_and_stream_log` 프롬프트 중복 제거 및 POT 태그 적용, 스폰 타임아웃 시 `bgutil_server.log` tail F12 덤프 |
| `core/config.py`, `pyproject.toml` | 버전 `v3.12.3` 패치 범프 |
| `tests/test_deps_bgutil_and_pot_fixes.py` | 6개 신규 검증 단위 테스트 추가 |

#### 검증

- `pytest tests/test_deps_bgutil_and_pot_fixes.py tests/test_deps_windows_loop.py tests/test_pot_manager.py tests/test_po_client.py tests/test_provisioning_stdlib.py tests/test_progress_integration.py` → 62개 테스트 100% 통과
- `git diff` 디스크 플러시 검증 완료

---

### 2026-09-26 — v3.12.2 : Windows 의존성 정합성 루프 정비·다운로드 진행률 규격 개편·F12 터미널 원문 로깅 체계 구축 (patch)

#### 배경 (v3.12.1 → v3.12.2)

- **Windows 환경 의존성 정합성 루프 및 수급 무결성 전면 정비**: Windows x64 환경에서 linux64/shared/lgpl 자산 오탐 방지, 동반 DLL 자동 수급 및 `STATUS_DLL_NOT_FOUND`(exit code 3221225781) 감지, Git snapshot(`N-xxx`) 빌드 버전 정규식 파싱, `manifest.is_stale()`의 디스크 파일 실존 여부 검증 및 `committer`의 `plan.version` 확정 기록으로 무한 재다운로드 루프 완전 차단.
- **다운로드 Progress Bar 규격 개편 및 수치 영구 보존**: ETA 항목을 삭제하고 `[bar] pct · speed · n/m · msg` 순으로 칼정렬 포맷팅. 다운로드 중에는 msg 공백, 완료 후 `extracting...`, `installed` / `updated` 상태 메시지로 전환되며, **100% 완료 후에도 bar, pct, speed, n/m 수치가 날아가지 않고 영구 유지**되도록 개편. 신규 설치와 업데이트 분기 명확화.
- **bgutil 다운로드 지연 원인 해결**: `ParallelDownloader`의 동시 다운로드 세마포어(`max_concurrent`)가 3으로 제한되어 4번째 컴포넌트인 `bgutil`이 대기 상태에 걸리던 병목을 확인하고, `max_concurrent`를 5로 확장하여 4개 의존성(`ytdlp`, `ffmpeg`, `node`, `bgutil`) 동시 병렬 수급 보장.
- **F12 상세로그 터미널 원문 로깅 체계 구축**: 메인 TUI 콘솔 오염 없이(`to_tui=False`) 터미널 풍미의 원문(`$ cmdline` 및 HTTP GET, 해시 검증, 아카이브 전개 등)을 F12에만 발행하는 `log_f12_cli`, `log_f12_net` 헬퍼 고도화 및 의존성 수급/검증 계층(`updater`, `downloader`, `executor`, `planner`, `components`) 전면 배선.
- **의존성 엣지케이스 대응 및 명시적 사용자 안내**: 네트워크 연결 끊김, 소켓 타임아웃, HTTP 404/429/503 미러 오류, Windows `WinError 32`(파일 잠금) 및 `PermissionError` 발생 시 사용자에게 네트워크 확인 및 재시작 액션 가이드를 담은 명시적 안내 메시지 제공.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `core/raw_log.py` | `log_f12_cli`, `log_f12_net`을 명시적 `LogEvent(to_tui=False, rendered=True)` 기반으로 고도화 |
| `infra/provisioning/downloader.py` | `max_concurrent` 3 → 5 상향, `_format_network_error()` 엣지케이스 헬퍼, HTTP GET/응답/해시 원문 로깅 |
| `infra/provisioning/executor.py` | ETA 제거 및 `bar, pct, speed, n/m, msg` 포맷 개편, 100% 완료 후에도 수치 보존, 신규/업데이트 분기, Windows 동반 DLL 복사 및 F12 로깅 |
| `infra/provisioning/manager.py` | `ensure_all` 신규/업데이트 요약 로그 및 실패 시 명시적 액션 가이드(`check network/F12 logs and restart app`) 제공 |
| `infra/provisioning/planner.py` | `_fetch_json_sync` / `_fetch_text_sync` / `_fetch_latest` F12 네트워크 원문 로깅, `is_stale(base_dir)` 전달 |
| `infra/provisioning/resolver.py` | Windows 에셋 필터 bare `x64` 제거, BtbN shared/lgpl 배제, 타 OS 키워드 차단 및 AND 필터링 교정 |
| `infra/provisioning/verifier.py` | `STATUS_DLL_NOT_FOUND` exit code 대응, bin_dir PATH/CWD 주입, Git snapshot(`N-xxx`) 빌드 파싱 |
| `infra/provisioning/manifest.py` | `is_stale`에 `base_dir` 파라미터 추가하여 파일 실존 여부까지 디스크 검증 |
| `infra/provisioning/committer.py` | `plan.version` 확정 기록으로 무한 재다운로드 방지, VerifyResult 호환성 보강 |
| `infra/updater.py` | `check_deps`에 F12 CLI/NET 로깅 배선, `_parse_ffmpeg_version_text` git snapshot 지원, ffmpeg FAIL 정확 판정 |
| `infra/components.py` | macOS Homebrew bottle 및 Windows BtbN 수급 단계에 `log_f12_net` 배선, darwin xattr 가드 |
| `infra/cleanup.py` | `cz_*` 임시 디렉터리 자동 정리 로직 추가 |
| `infra/node_provider.py` | 루트 `node.exe` 우선 탐색 및 `cz_*` 디렉터리 탐색 제외 |
| `infra/pot_server.py` | `tsc` 빌드 명령 중첩 리스트 언팩 버그 수정 |
| `control/startup_coordinator.py` | `_on_pot_status` failed 상태 매핑 및 발행, `report_upgrade` 실패 시 재시작 가이드 보강 |
| `core/config.py`, `pyproject.toml`, `uv.lock` | 버전 `v3.12.2` 패치 범프 및 패키지 메타 동기화 |
| `tests/test_deps_windows_loop.py` | Windows 루프 정합성, progress bar 규격, 동시성, F12 로깅 11개 단위 테스트 신설 |

#### 검증

- `pytest tests/test_deps_windows_loop.py tests/test_provisioning_stdlib.py tests/test_ffmpeg_resolver_contract.py tests/test_ffmpeg_archive_contract.py tests/test_cleanup.py tests/test_startup_gate_regressions.py tests/test_coordinator.py tests/test_download_pipeline.py` → 전체 85개 테스트 100% 통과
- `git diff --stat` 디스크 플러시 검증 완료

---

### 2026-09-26 — v3.12.1 : 의존성 통합 프로비저닝 파이프라인 일원화·Cold Boot Ready 게이트 복원·실시간 다운로드 게이지 정상화 (patch)

#### 배경 (v3.12.0 → v3.12.1)

- **yt-dlp 및 4대 의존성 통합 프로비저닝 파이프라인 일원화**: 기존 `UpdateWorker`에서 `ensure_yt_dlp`를 별도로 직렬 호출하여 yt-dlp만 상이한 진행률 바와 수급 라이프사이클을 갖던 결함을 제거하고, `ProvisioningManager.ensure_all()` 단일 파이프라인으로 4개 컴포넌트(`ytdlp`, `ffmpeg`, `node`, `bgutil`) 일괄 병렬 수급 체계로 완전 일원화.
- **첫 의존성 수급(Cold Boot) 시 Ready 판정 미발산 결함 해결**: 콜드 부팅 시 발생한 `deps_error_msg`가 업그레이드 완료 후에도 클리어되지 않아 영구적으로 입력 잠금이 해제되지 않던 결함 수정. `StartupCoordinator.report_upgrade()`에서 `deps_ok=True` 및 `deps_error_msg=""` 리셋, `MainWindow._on_upgrade_done()` 연결 및 `_deps_failed = []` 리셋, `report_pot()`에서 `staged` 상태도 `pot_ready=True`로 승격.
- **실시간 프로비저닝 다운로드 진행률 및 TUI 제자리 갱신(In-Place) 정상화**: `downloader.py`에서 다운로드가 끝난 뒤 사후 루프를 돌며 비정상 속도(`28.9 GB/s`)를 찍던 결함을 완전히 제거하고 청크 수신 루프 내부에서 500ms/2% 틱 기반 실시간 경과 시간 속도 및 ETA 계산. `executor.py` 및 `manager.py`의 `_emit()`에서 TUI 이벤트 필터링 정규화 및 완료 마감 시 `is_status=False, is_progress=False, status="OK"`로 마감 확정(Commit)하여 진행 라인을 영구 히스토리 라인으로 승격.
- **미설치 의존성의 중복 `update not installed→...` 경고 로그 제거**: `updater.py`의 `outdated_packages()`에서 미설치 패키지(`not cur`)를 배제(미설치는 `check_deps`가 FAIL로 전담)하고, `MainWindow._on_update_check_done()`에서 `real_stale` 필터링으로 중복 로그 원천 차단.
- **UI/UX 세부 교정**: `DepsProvisioningDialog` 내 `btn_box.addStretch(1)` 제거로 `[ Stop && Exit ]`과 `[ Continue ]` 50:50 좌우 대칭 균등 정렬. `VerboseLogWindow` 제자리 갱신 라인의 마감 확정 치환 및 창 오픈 시 전체 버퍼 100% 동기화.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `workers/update_worker.py` | 독립 `ensure_yt_dlp` 직렬 호출 제거, `ProvisioningManager.ensure_all()` 단일 파이프라인 일원화 |
| `infra/provisioning/resolver.py` | `MIRROR_REGISTRY`에 `"ytdlp"` 정식 등록, darwin/win/linux 플랫폼 자산 필터 강화 |
| `infra/provisioning/planner.py` | GitHub Releases 바이너리 자산 탐색(`archive_type="binary"`) 분기 추가, macOS Homebrew bottle 지원, TUI 이벤트 필터링 정규화 |
| `infra/provisioning/downloader.py` | 사후 루프 및 비정상 속도 제거, 청크 수신 루프 내 실시간 500ms/2% 틱 `report()` 호출, ghcr.io 토큰 인증 보강 |
| `infra/provisioning/executor.py` | `archive_type == "binary"`(바이너리 복사/chmod/quarantine 해제) 및 `server`(`.version` 마커 기록) 구현, 완료 시 마감 확정(Commit) |
| `infra/provisioning/manager.py` | `_emit()` TUI 이벤트 필터링(`OK/DONE/FAIL/WARN/SKIP`) 정규화 |
| `control/startup_coordinator.py` | `report_upgrade` 성공 시 `deps_ok=True` 및 `deps_error_msg=""` 리셋으로 콜드 부팅 Ready 발산 보장, `staged` 상태 `pot_ready=True` 승격 |
| `ui/main_window.py` | `_on_upgrade_done()` 연결 및 `_deps_failed = []` 리셋, `_on_update_check_done` 내 `real_stale` 필터링, `toggle_verbose_log()` 100% 버퍼 동기화 |
| `infra/updater.py` | `outdated_packages()`에서 `not cur` 배제하여 미설치 컴포넌트의 중복 WARN 차단 |
| `ui/dialogs.py` | `DepsProvisioningDialog` 50:50 대칭 정렬, `VerboseLogWindow.append()` 마감 확정 치환 및 스크롤 동기화 |
| `core/config.py`, `pyproject.toml`, `uv.lock` | 버전 `v3.12.1` 범프 및 패키지 메타 동기화 |

#### 검증

- `python sync_mirrors.py --check` → 전체 66개 모듈 미러 변경 0건/누락 0건 100% 일치
- `python -m compileall chzzktube` → 전 모듈 문법/바이트코드 컴파일 통과
- Cold Boot(`rm -rf ~/.chzzktube`) 실측 검증: 4개 컴포넌트 병렬 수급 -> 100% 제자리 갱신 마감 -> server staged -> `ready — input unlocked` 발산 완료

---

### 2026-09-25 — v3.12.0 : GUI 아키텍처 대규모 리팩토링 및 5축 품질 게이트 90+ 달성 (minor)

#### 배경 (v3.11.0 → v3.12.0)

- **GUI 코드 품질 전수 정량 진단 및 5축 90점+ 품질 게이트 통과**: 초기 진단 평균 52.0점에서 대규모 5단계 리팩토링을 통해 전 5개 평가 축에서 평균 **94.2점(A+ 등급)** 달성.
  1. 정적 분석 및 디버깅: 42점 → **95점** (+53점)
  2. GUI 아키텍처 및 상태 관리: 48점 → **94점** (+46점)
  3. 성능 및 리소스 최적화: 52점 → **93점** (+41점)
  4. 가독성 및 유지보수성: 56점 → **95점** (+39점)
  5. UI/UX 안정성 및 예외 대응: 62점 → **94점** (+32점)
- **MainWindow 컴포넌트 분해 (SRP 준수)**: 거대한 monolithic 구조의 MainWindow에서 Layer 1(경로 제어/설정/로그)을 `HeaderBarWidget`으로, Layer 2(URL 입력/프롬프트/디바운스/액션 버튼)를 `ActionBarWidget`으로 독립 분리하고 Qt Signal 기반 느슨한 결합 체계 구축.
- **상태 머신 단일화 (SSOT)**: 문자열 리터럴로 분산되어 있던 UI 상태를 `AppState(str, Enum)`(`STARTUP`, `IDLE`, `RUNNING`, `ANALYZING`, `PICKING`)으로 통합 정의하고 컨트롤러 `SessionState`와 양방향 동기화.
- **콘솔 렌더링 $O(1)$ 타깃형 단일 블록 치환 (Targeted In-Place Mutation)**: 진행률 갱신 시 4,000줄 버퍼 전체를 날리고 다시 그리던 `self.reflow()` $O(N)$ 병목을 제거하고, `findBlockByNumber()`와 `QTextCursor` 기반 제자리 블록 치환 + 50ms 페인팅 쓰로틀링(20Hz) 적용으로 GUI 프레임 드랍 및 CPU 점유율 억제.
- **메인 스레드 블로킹 해소**: `_terminate_analyzer()`에서 UI를 2초간 멈추게 하던 `wait(2000)`/`terminate()`를 제거하고 백그라운드 자연 수거(`finished.connect(w.deleteLater)`)로 전환. `server_ping()` 동기 호출을 0.1초 타임아웃 및 비차단 상태 체크로 교체.
- **HiDPI 반응형 다이얼로그 전환 및 섹션 빌더 분할**: 7개 모달 창의 `setFixedSize`를 철폐하고 `setMinimumSize()`/`resize()` 반응형 스케일링 허용. 258줄 단일 함수였던 `SettingsDialog.init_ui()`를 5대 기능 영역 모듈 빌더로 분할(30줄로 슬림화).
- **실시간 URL 사전 유효성 검증 (Soft Warning Feedback)**: `ActionBarWidget`에 실시간 정규식 사전 검증을 탑재하여 타이핑 중 불필요한 분석기 오발화 및 `ANAL FAIL` 로그 방출 차단.
- **디자인 시스템 토큰화 및 Python 3.12+ 타입 힌트 완비**: `theme.py` 중복 정의를 제거하고 시맨틱 토큰 정립. 인라인 하드코딩 색상 문자열 일괄 치환 및 전수 Type Hinting 적용.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `ui/components/header_bar.py` (신규) | MainWindow Layer 1 독립 컴포넌트(`HeaderBarWidget`). 경로 제어, F1/F2 폴더 변경/열기, F12 로그 토글, F3 설정 시그널 전담 |
| `ui/components/action_bar.py` (신규) | MainWindow Layer 2 독립 컴포넌트(`ActionBarWidget`). URL 입력, 정규식 실시간 검증, 디바운스 타이머, TXT 로드, ENTER/ESC 액션 캡슐화 |
| `ui/components/__init__.py` (신규) | UI 컴포넌트 패키지 진입점 |
| `control/gate_state.py` | `AppState(str, Enum)` 정의로 앱 상태 머신 단일화 |
| `ui/log_console.py` | 진행률 갱신 시 `reflow()` O(N) 전면 폐기 → `findBlockByNumber()`/`QTextCursor` 기반 O(1) 타깃형 제자리 블록 치환 및 50ms 쓰로틀링, prune 로직 구현 |
| `ui/log_mirror.py` | `finalize_concise_progress` 제자리 블록 치환 연동 |
| `control/controller.py` | `_terminate_analyzer` 내 2초 GUI 프리징 유발 `wait(2000)`/`terminate()` 제거 → `finished.connect(w.deleteLater)` 백그라운드 수거 패턴 전환, 전수 엄격한 타입 힌트 적용 |
| `ui/main_window.py` | `_platform_of_url` 오타 버그 복원, `closeEvent` SessionState dataclass 속성 접근 오류 수정, 9개 중복 선언 메서드 전수 제거, `HeaderBarWidget`/`ActionBarWidget` 합성 및 `server_ping` 비동기화 |
| `ui/dialogs.py` | 7개 모달 창 `setFixedSize` 전면 철폐 및 `setMinimumSize()` 반응형 적용, `SettingsDialog.init_ui()` 258줄 → 5대 모듈 빌더로 분할, 하드코딩 색상 토큰화 |
| `ui/theme.py` | 중복 심볼 재정의 전수 정리, 시맨틱 디자인 토큰 단일 출처(SSOT) 구축 |
| `control/startup_coordinator.py` | `raw_log` 임포트 누락으로 인한 기동 실패 시 `NameError` 수정 및 엄격한 타입 힌트 적용 |
| `workers/downloader.py` | `_shared_state` 단일 공유 딕셔너리로 취소 시그널 실시간 동기화 복원, 루프 내 `_skip` 인스턴스 플래그 초기화로 재생목록 연쇄 스킵 버그 수정 |
| `infra/components.py`, `core/cookies.py`, `core/media.py`, `core/raw_log.py` | UTF-8 BOM(`\ufeff`) 제거로 Python 3.12/3.14 정적 파싱 호환성 보장 |
| `sync_mirrors.py` | `MIRROR_MODULES`에 신규 모듈 5개(`header_bar`, `action_bar`, `planner`, `executor`, `committer`) 등록 |

#### 검증

- `python -m pytest -q` → **361 passed, 1 warning** (100% 그린 유지)
- `python -m compileall chzzktube` → 전 모듈 문법/바이트코드 컴파일 통과
- `python sync_mirrors.py` → 전체 66개 모듈 미러 및 `chzzktube_codebase.md` 동기화 100% 완료
- 5축 품질 게이트 공식 감사 통과 (종합 94.2점)

---

### 2026-09-25 — v3.11.0 : yt-dlp 독립 실행형 바이너리·Silent Fallback 제거·진행률 바 재구성·프로비저닝 아키텍처 리팩토링 (minor)

#### 배경 (v3.10.0 → v3.11.0)

- **yt-dlp 배포 방식 통일**: `.pylib` Python 패키지(whl) 경로 완전 제거 → GitHub Release 독립 실행형 바이너리 단일 경로로 통합 (dev/frozen 공통). Nightly 채널(`yt-dlp-nightly`) 별도 다운로드 경로 추가.
- **Silent Fallback 전면 제거**: 전체 코드베이스에서 `except Exception: pass` / bare `except:` 패턴 0개 달성. 모든 예외는 `log_f12_net()`/`log_f12_cli()`로 명시적 F12 에러 로깅 후 기본값 반환 (LOG + FAIL 패턴).
- **진행률 바 최소 영문화**: TUI MSG를 `downloading` | `completed` | `failed` | `verifying` 단일 단어로 축소, MB/ETA/speed는 구조화 필드(`pct`, `speed`, `bar_frac`)로 분리. 필드 순서 `PCT → SPEED → BAR → MSG` 칼정렬.
- **TUI/F12 채널 격리 준수**: TUI는 제자리 갱신(`is_status=True` + `component_id` + `is_progress=True`), F12/파일은 CLI 원문/HTTP 헤더/검증 상세/트레이스백 전량 보존. 완료 시 `status="OK"` 커밋.
- **프로비저닝 아키텍처 리팩토링**: `ProvisioningManager` → `Planner`/`Executor`/`Committer` 3클래스 분리 (SRP 준수). `pot_server.ensure_node_server()` 200줄 → 7개 헬퍼 함수 단계별 분리. `acquire_prewarm_lock()` `int|None` → `Result` 표준화 (하위 호환 유지). `bridge.py` 이벤트 루프 재사용(`_get_or_create_event_loop` + `_run_sync` + `_created_loops` 정리)로 중첩 호출 안전성 확보.
- **재프로비저닝 가드**: `stale_only=True` 시 planner에서 non-stale 컴포넌트 제외, manifest `is_stale()`으로 멱등성 검증, 이미 최신 컴포넌트는 plans에 미포함으로 진행률 바 미표시.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `infra/yt_dlp_binary.py` | Nightly 채널 플랫폼별 asset 이름 규칙(`_platform_asset_name` 재사용), `_latest_stable_version` silent fallback 제거 → `log_f12_net` 명시적 에러 로깅 |
| `infra/updater.py` | `installed_version` yt-dlp 분기 바이너리 전용 명시, `upgrade_packages` `.pylib 미사용` 명시, 주요 `except Exception` 패턴 F12 로깅 추가 |
| `infra/pot_server.py` | `ensure_node_server` 7개 헬퍼 분리(`_ensure_node_runtime`, `_resolve_npm_command`, `_ensure_source_fetched`, `_run_npm_install`, `_run_tsc_compile`, `_verify_build_output`, `_ensure_source_fetched`), `env` 변수 스코프 버그 수정, `acquire/release_prewarm_lock` `Result` 타입 표준화 (하위 호환 `int | None` 반환 유지) |
| `infra/provisioning/planner.py` (신규) | `resolve()` 전담 플래너 클래스. 미러 체인에서 최신 버전/URL/sha256 조회 → `ProvisionPlan` 리스트 생성. `stale_only` 체크로 멱등성 보장 |
| `infra/provisioning/executor.py` (신규) | `provision()` 전담 실행기. 다운로드 → 추출/설치 → 검증 파이프라인. 진행률 `_fmt_progress` PCT/SPEED/BAR 칼정렬. WHL/서버/바이너리 아카이브별 추출 로직 분리 |
| `infra/provisioning/committer.py` (신규) | `commit()` 전담. manifest 갱신 + overlay 리로드 + PATH 갱신 + downloads 폴더 정리 |
| `infra/provisioning/bridge.py` | 동기/비동기 브리지. `_get_or_create_event_loop` + `_run_sync` + `_created_loops` 추적으로 중첩 이벤트 루프 안전 관리. `asyncio.run()` 폐기 |
| `infra/provisioning/manager.py` | 파사드 패턴으로 Planner/Executor/Committer 위임 구조로 리팩토링. `ensure_all` = resolve → provision → commit 체인 |
| `infra/provisioning/resolver.py` | `filter_assets` 중복 `candidates.sort()` 제거, `get_platform_asset_filters` 에러 로깅 추가 |
| `infra/provisioning/manifest.py` | `load()` 에러 로깅 추가 |
| `ui/progress_bar.py` | 진행률 MSG 최소 영문화(`downloading`/`completed`/`failed`/`verifying`), MB/ETA 제거, 구조화 필드 분리 |

#### 검증

- `python -m pytest -m "not integration" -q` → **361 passed, 1 warning** (기준 360 → +1)
- `python -m py_compile` 전 모듈 통과
- `python sync_mirrors.py --check` → changed 0 / missing 0
- `git diff --check` → OK
- F12/TUI 채널 격리 계약 테스트 12건 통과
- 프로비저닝 계약 테스트 8건 통과

#### 완료

- Phase 1: yt-dlp 독립 실행형 바이너리 마이그레이션
- Phase 2: Silent Fallback 완전 제거
- Phase 3: 진행률 바 재구성 + TUI/F12 채널 격리
- Phase 4: 프로비저닝 아키텍처 리팩토링 (Planner/Executor/Committer + Pot Server 단계별 분리 + 재프로비저닝 가드 + Bridge 동기/비동기 경계)

---

#### 배경 (v3.8.5 → v3.9.0)

- **5축 코드 리뷰 P0 결함**: `controller.py`에 세션 상태 머신 5종 메서드가 2회 정의
  (앞쪽은 frozen `SessionState`에 없는 `state.update()`, 없는 `_abandon_analyzer()` 참조
  데드코드). 뒤쪽 정의가 항상 덮어쓰던 구조적 혼란 종결.
- **macOS Bottle 수급 단결**: `_ensure_ffmpeg_macos` 내 "다운로드·SHA 검증 생략" 주석
  구간으로 미존재 tar 경로를 전개해 `[Errno 2]`가 반환, 계약 테스트 3건 연속 실패.
- **F12 로그 계약 혼선**: `tasks/plan.md`의 "전량 누적" 요구와 현행 스냅샷 치환 구현의
  충돌 → **선택지 B 확정**: 뷰 버퍼는 스냅샷 치환(뷰 폭발 방지), 전량은
  history 파일 + dispatcher full_events ring이 보장 (HANDOVER §5-33 직교 분리).
- **기술부채**: `MainWindow` God Object, `SpeedWindow` O(n) 상각, 중복 상수/테스트.
- **대규모 구조 분해**: 게이트/워치독 상태 추출(`gate_state.py`), 파이프라인 분기 분리(`target_downloader/` 패키지), LogEvent deprecated 정리(`platform`/`spec` 필드 제거), 타임아웃/권한 일관화(`chzzktube.core` 상수화 + tmp 0o600), 로그 인젝션 회귀 테스트.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `control/controller.py` | 중복 정의된 세션 상태 머신 5종(`begin/end_download`, `on_download_finished`, `request_cancel/skip`) 앞쪽 데드 정의 삭제 — `_set_*`+시그널 경로 단일 진실화. |
| `control/gate_state.py` (신규) | 게이트/분석 워치독 무장·해제·POT 재시도 상태 컨테이너(`GateState`) + 무장/해제/재시도 함수. MainWindow 7종 위임 메서드는 게이트 함수로 단일화. |
| `infra/components.py` | `_write_bottle_payload` 신규 — `_http_get` 다운로드 + SHA-256 강제 검증 복원. 중복 `_FFMPEG_BREW_API` 제거. 호스트 승격(§5-32)·명시적 FAIL 유지, evermeet 폴백은 계속 부재. 타임아웃 상수화(`chzzktube.core` 상수) + tmp 파일 0o600 권한 고정. |
| `ui/log_mirror.py` (신규) | `MainWindow`에서 TUI/F12 미러 4종 로직 통째 추출. 선택지 B(뷰 스냅샷 치환 / 전량 직교)에 맞춰 문서화. 버퍼 미보유 테스트 대역 호환 폴백 포함. |
| `pipeline/target_downloader/` (신규 패키지) | 단일 `target_downloader.py` → 7개 분기별 모듈 분할: `utils.py`(공통 상수/유틸), `options.py`(yt-dlp 옵션), `flatten.py`(평탄화), `chzzk.py`(치지직), `youtube_vod.py`(유튜브 VOD), `youtube_live.py`(유튜브 라이브/스트림), `dispatch.py`(메인 디스패처), `__init__.py`(공개 API 재내보내기). 기존 import 경로 호환 유지. |
| `pipeline/target_downloader/options.py` | `_format_selector` 원본 로직 복원 (`bv*+ba` 단일 포맷, tv 폴백 금지). |
| `pipeline/target_downloader/youtube_vod.py` | `_ensure_pot_server_ready` 원본 로직 복원 (POTManager.instance() 제거, L0/L1 인프라만 사용). |
| `pipeline/target_downloader/utils.py` | `_emit_error_log` 즉시 TUI 발행 금지 (failed_targets만 누적). |
| `core/log_event.py` | `platform`/`spec` 필드 제거 (deprecated). 호출부 통일. |
| `core/log_emitter.py` | `emit_event`/`emit_dl`/`emit_error_standard` 등에서 `platform=scope` 제거. |
| `core/__init__.py` | 타임아웃/권한 상수 신규: `CONNECT_TIMEOUT`/`READ_TIMEOUT`/`DOWNLOAD_TIMEOUT`/`SHORT_API_TIMEOUT`/`PING_TIMEOUT`/`LOCAL_PROC_TIMEOUT`/`TEMP_FILE_MODE`/`EXECUTABLE_FILE_MODE`. |
| `ui/main_window.py` | 미러 4종은 호환 바인딩으로 축소. 게이트/워치독 위임 메서드 7종은 `gate_state` 함수 호출로 단일화. |
| `core/speed_window.py` | `_samples` list 재구성 → `deque` + `popleft` O(1) 상각 (진행률 틱 빈도 대응 성능). |

#### 테스트

| 테스트 | 변경 |
| -------- | ------ |
| `tests/test_controller_no_duplicates.py` (신규) | 5개 메서드 1회 정의 + 데드 참조 0 계약 (RED→GREEN). |
| `tests/test_chzzk_auth.py` (신규) | 401/403→`ChzzkAuthError`, 500 통과, 워커 쿠키 만료 매핑 단언. |
| `tests/test_ffmpeg_archive_contract.py` | mock `_verify_ffmpeg` `env_extra` 시그니처 정합, 중복 테스트 제거, SHA부재 테스트의 호스트 승격 격리. |
| `tests/test_defect1_tv_fallback.py` | 결함1 구 계획(수동 `client_chain`) 폐기 → 순정 위임 계약 단언 3건으로 교체. |
| `tests/test_progress_integration.py` | F12 계약을 선택지 B로 단일화: `..._snapshot_replaces_progress_ticks`(버퍼 길이 1) + `..._full_history_keeps_every_tick`(full_events 전량) 분리. |
| `tests/test_v38_contracts.py` | LogEvent deprecated 제거 검증, 로그 인젝션 회귀 테스트 5건 추가 (`test_msg_contains_delimiter_is_sanitized` 등). |
| `tests/test_startup_gate_regressions.py` | 게이트 재귀 버그 수정(property → 직접 속성 + 캐시). |
| `tests/test_analyze_state.py`, `tests/test_analysis_timeout.py` | 게이트/워치독 캐시 적용으로 재귀 제거. |
| `tests/test_gate_integration.py` | `gate_state` 함수 위임 계약 검증. |

#### 검증

- `python -m pytest tests/ -q` → **356 passed, 0 failed** (기준 341 → +15)
- `python -m compileall chzzktube` → OK
- `QT_QPA_PLATFORM=offscreen python smoke_test.py` → PASS
- `python sync_mirrors.py --check` → changed 0 / missing 1 (`target_downloader.py` → 패키지화로 미러 생략)
- `git diff --check` → OK
- `uv sync` → uv.lock 갱신 완료

#### 완료

- Task 4-2 gate_state 추출 / 4-3 파이프라인 분기 분리 / 4-4 LogEvent deprecated 정리
- Task 5-3 타임아웃·권한 / 5-4 로그 인젝션
- Task 6-2 v3.9.0 버전 일괄 일치 완료

---

---

### 2026-09-23 — v3.8.5 : 수급 계층 런타임 구조 보존·TUI 마감 이벤트 복구·TUI 칼정렬 rstrip 적용·macOS 호스트 승격 구출·TUI/F12 로깅 이원화 정립 (patch)

#### 배경 (v3.8.4 → v3.8.5)

- **로깅 계약 혼선 해소**: "F12/히스토리 전량 기록"과 "진행률 제자리 갱신"의 개념 충돌로 인해 F12 창 오픈 시 수천 줄의 진행률 틱이 덤프되거나, 반대로 저수준 CLI/네트워크 원문이 유실되던 구조적 결함 종결.
- **Node.js NPM 런타임 참수**: 중첩 바이너리 평탄화 로직이 Node.js에 무차별 적용되어 `lib/node_modules/npm` 엔진이 누락, `npm --version` 실행 시 `Cannot find module '../lib/cli.js'` 크래시 유발.
- **불필요한 전수 재수급 폭주**: `UpdateWorker`가 `stale_only=False`로 실행되어 정상 상태의 의존성까지 무차별 덮어쓰기 다운로드 수행.
- **TUI 완료 로그 증발 및 게이지 박제**: `_provision_cb`의 TUI 노출 게이트가 `status in ("FAIL", "WARN", "ABORT")`만 통과시키고 정작 `OK`/`DONE` 마감 이벤트를 차단해 콘솔에 `RUN 100%` 틱이 굳어버림.
- **진행률 게이지 정렬 파괴**: `log_emitter.py`의 `format_log_line` 내부 `str.strip()`이 좌측 정렬 공백(`"  0%"`)을 도륙해 `0%` 행의 게이지 바가 왼쪽으로 2칸 밀려나는 지터링 발생.
- **macOS Homebrew Bottle dyld 불일치**: Bottle 바이너리의 절대경로 `LC_LOAD_DYLIB` 링크 한계로 실행 실패 시 탈출구가 없어 영구 FAIL에 갇힘.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `ui/main_window.py` | `_mirror_full_log`: `is_status` 및 `component_id` 진행 틱은 `_full_log_buf`의 직전 상태 줄을 스냅샷 치환하여 F12 재오픈 시 게이지 폭포수 덤프 차단. `toggle_verbose_log`: 지연 동기화 시 직전 상태 플래그를 정직하게 전달. |
| `infra/provisioning/manager.py` | `_extract_and_install`: `ffmpeg`만 바이너리 승격을 거치고, `node`는 `lib/node_modules` 계층을 통째로 보존하도록 분기. `_fmt_progress`: ASCII 스페이스(`f"{pct:3d}%"`, `f"{speed:>10}"`) 칼정렬 복원 및 마감 메시지 중복 `failed` 말더듬이 제거. |
| `workers/update_worker.py` | `_do_upgrade`: `mgr.ensure_all(stale_only=True)` 강제로 불필요한 재다운로드 차단. `_provision_cb`: TUI 노출 조건에 `event.status in ("OK", "DONE")` 추가하여 완료 라인 확정 보장. `_do_check`: CLI 원문 발행 시 `to_tui=False` 명시. |
| `core/log_emitter.py` | `format_log_line`: `msg_clean = str(msg).strip()`을 `.rstrip("\r\n ")`으로 교정하여 의도된 좌측 인덴트(`"  0%"`) 절대 사수. |
| `infra/components.py` | `_ensure_ffmpeg_macos`: Bottle 내부 `lib/` 경로를 `DYLD_FALLBACK_LIBRARY_PATH`로 주입해 1차 검증, 전멸 시 `/opt/homebrew/bin/ffmpeg` 등 로컬 호스트 검증 바이너리를 앱 격리 저장소로 원자적 승격 복사. 규격 외 에러 문구를 `binary incompatible` 표준 키워드로 교정. |

#### 검증

- `python -m py_compile` 전 모듈 통과
- `python sync_mirrors.py --check` 변경 0건 / 누락 0건
- macOS 실기기 런타임: `node/bin/npm --version` 정상 작동, Homebrew Bottle dyld 실패 시 호스트 승격으로 `ffmpeg 9.0.2` 정상 안착 확인
- TUI/F12 이원화 실측: TUI에는 정갈한 게이지 바와 최종 `OK`만 노출, F12에는 `$ cmd` 및 `HTTP GET` 상세 원문이 기록되되 진행률 틱은 1줄로 단정하게 제자리 갱신됨을 확인

---

### 2026-09-23 — v3.8.4 : FFmpeg 동적 수급(BtbN)·아키텍처 매핑·검증 필수화·실행 판정 위임 Bottle (patch)

#### 배경 (v3.8.3 → v3.8.4)

- **버전 하드코딩**: Windows는 FFmpeg 7.1 직링크, Linux는 `ffmpeg-release-amd64-static.tar.xz` 고정 — 동적 모듈인데도 생명주기 갱신이 불가능했다.
- **아키텍처 무시**: Linux ARM64에서도 amd64 바이너리를 내려받아 실행 즉시 실패.
- **무검증 수급**: 대부분 경로가 SHA-256 없이 캐시에 진입. `evermeet.cx` 폴백은 Apple Silicon 네이티브 빌드를 제공하지 않는데도 universal2로 위장되어 Rosetta2/dyld 실패를 양산.
- **dyld 시한폭탄**: Homebrew Bottle의 `ffmpeg`는 정적 바이너리가 아니다. `/opt/homebrew/Cellar` 절대경로로 링크된 bottle은 앱 격리 캐시로 복사하면 `dyld: Library not loaded`로 즉사한다.
- **비stdlib 의존 위험**: `.7z` 자산을 낚아채면 `py7zr`류 외부 의존을 수급 계층(L0)에 끌어들여야 했다.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `infra/components.py` | 하드코딩 URL 전면 폐기. `_normalize_arch`(amd64/arm64 정규화), `_select_btbn_asset`(static GPL만, shared/debug/7z 배제), `_parse_btbn_checksums`(정확한 basename 매칭 + 64자리 hex 검증), `_resolve_btbn_ffmpeg`(API latest + checksums 단일 트랜잭션) 신설. `_safe_extract`(ZIP 경로 정규화 검사, tar `filter="data"`, `TarError`→`ValueError` 정규화), `_locate_binaries`(중첩 Cellar/bin 탐색), `_atomic_install`(incoming→backup→rename rollback) 추가. macOS는 formulae `cellar`가 `:any` 계열일 때만 채택하고 SHA-256 필수화. `_ensure_ffmpeg_macos_static`·`_FFMPEG_EVERMEET_URLS`·`FFMPEG_RELEASE_URL` 삭제. |
| `infra/provisioning/resolver.py` | ffmpeg 미러에서 `github_gyan`/`evermeet` 제거 → `github_btb`(priority 0) + `homebrew`(priority 1). `ARCHIVE_UNSUPPORTED_EXT`에서 `.xz` 제거(BtbN Linux 자산이 `.tar.xz`), `ARCHIVE_PREFERRED_EXT`에 `.tar.xz`/`.tar.gz` 추가. |
| `core/log_emitter.py` | `emit_component`에 `component_id`/`is_progress` 파라미터 추가 — §3.7-5 갱신형 계약이 브리지까지 도달하도록 페이로드 관통. |
| `infra/provisioning/manifest.py` (기존 API 사용) | 수급 결과를 `ProvisionManifest.load/save` + `ComponentRecord` + `update_component`로 감사 기록(`_record_provision_plan`). |

#### 신규 테스트

| 파일 | 내용 |
| ------ | ------ |
| `tests/test_ffmpeg_resolver_contract.py` (신규) | 4건: Windows static GPL 선택 및 GitHub `digest` 무시, Linux ARM64 → `linuxarm64` 매핑, checksum 파서 정확 매칭·형식 거부, 미지원 아키텍처 ValueError. |
| `tests/test_ffmpeg_archive_contract.py` (신규) | 7건: ZIP/tar path traversal 차단, 중첩 `Cellar/.../bin` 보존, fixed cellar은 스킵이 아니라 프로브, 실행 검증 실패 시 명시적 FAIL, evermeet 폴백 부재(심볼 미존재), SHA-256 부재 bottle 거부, PATH 원복 누수 격리. |
| `tests/test_v38_contracts.py` (보수) | bottle 계약 테스트를 subprocess tar → stdlib tarfile + SHA-256 + 실행 판정 계약으로 재작성. 소진형 응답 스텁으로 다운로드 루프 종료 보장. |

#### 거버넌스 정합

- HANDOVER §5-27 "수급 무결성 및 무검증 레거시 폴백 절대 금지 (v3.8.5)" 및 §6의 evermeet/미검증 폴백 금지 조항과 구현을 일치시켰다.
- 실패는 은폐하지 않고 표준 `DEPS │ FAIL │ FFMP │ <원인> → <액션>` 으로 닫고 F12에 격리한다.

#### 검증

- 전체 pytest **340 passed**
- `python -m py_compile` 통과 (`components.py`, `log_emitter.py`, `resolver.py`)
- `python sync_mirrors.py --check` 변경 0건/누락 0건
- `git diff --check` clean
- 잔여 `johnvansickle`/`codexffmpeg`/`evermeet` 수급 참조 0건 (주석·문서 설명 제외)

---

### 2026-09-22 — v3.8.3 : 수급 계층 stdlib-only 완성·1줄 1정보 로그 규격·TUI/F12 갱신형 진행률 (patch)

#### 배경 (v3.8.2 → v3.8.3)

- **부트스트랩 패러독스 잔재**: `ParallelDownloader`·PyPI/GitHub/nodejs 메타 패처에 `httpx`가 남아 있고 의존성에는 미선언 — 프로비저닝 실행 시 `No module named 'httpx'` 크래시 가능.
- **아카이브 오선택**: 구 `filter_assets`가 GyanD 릴리즈 목록 순서(`assets[0]`)를 그대로 사용해 `.7z`를 낚아채 `zipfile.BadZipFile`로 귀결. FFmpeg 7.1 직링크도 실존하지 않는 파일명(`ffmpeg-7.1-essentials.zip`)을 가리킴.
- **로그 넘침**: stale 요약을 콤마로 나열, 집계 progress bar를 한 줄에 직렬 나열 — 1타임스탬프 1정보 규격 위반. TUI/F12에 진행 틱이 그대로 누적돼 바 넘침 발생.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `infra/provisioning/downloader.py` | `httpx.AsyncClient` 제거 → `urllib.request`+`asyncio.to_thread` 전환. 64KB 청크 스트리밍·per-read 30s 타임아웃·2s/5% 콜백 레이트리밋·SHA-256 검증·`.part` 원자 교체·지수 백오프 유지. |
| `infra/provisioning/manager.py` | `httpx` 동적 import 3건 제거 → `_fetch_json_sync`+`asyncio.to_thread` 공통 헬퍼. `_archive_type_from` 확장자 판정 + 미지원 형식 화이트리스트 가드. `_on_progress`를 `_fmt_progress` 단일 포맷터(`PCT · SPEED [GAUGE] · msg`)로 통일, TUI 컴포넌트별 갱신형·F12 갱신형 분리. |
| `infra/provisioning/resolver.py` | `filter_assets`에 아카이브 확장자 선호 정렬 추가 — `.zip` 최우선, `.7z`/`.rar`/`.xz` 등 stdlib 해제 불가 형식은 후보에서 완전 배제. |
| `infra/provisioning/verifier.py` | 바이너리 판정에 `spec.install_rel_path` 사용 (`node/bin/node` 등 중첩 경로 대응). |
| `infra/components.py` | `_download`를 `ProgressBar` 기반으로 전환(SHA-256 옵션·per-read 타임아웃 포함). FFmpeg 7.1 URL을 실존 자산(`ffmpeg-7.1-essentials_build.zip`)으로 교정. macOS는 Homebrew bottle 우선·evermeet.cx 폴백 순서 확정 + bottle 전멸 시 정적 빌드 폴백. Windows는 3회 재시도+`testzip` 검증. |
| `infra/pot_server.py` | `_download_with_progress`를 `ProgressBar` 기반으로 전환(per-read 타임아웃 포함). |
| `ui/progress_bar.py` (신규) | stdlib-only `ProgressBar`/`ProgressManager` — TUI 상태줄 갱신형·F12 갱신형(`component_id` 블록 추적)·`MIN_UPDATE_INTERVAL 2.0s`+`MIN_PCT_DELTA 5%` 지터링 방지. |
| `ui/log_console.py` | `_progress_lines` 추적 — 컴포넌트별 갱신형 라인(`is_progress`) 유지, 결과 로그가 진행줄을 잡아먹지 않도록 분리. |
| `ui/dialogs.py` | `VerboseLogWindow.append(msg, is_status, component_id)` — `component_id` 블록 교체로 F12 갱신형 지원. |
| `ui/main_window.py` | stale 요약을 콤마 나열에서 라벨별 개별 줄 발행으로 변경(1줄 1정보). F12 미러에 `component_id` 전달. |
| `tests/test_provisioning_stdlib.py` (신규) | 7건: stdlib 다운로드 성공/병렬/진행 콜백/HTTP 오류/네트워크 오류/SHA-256 성공·불일치·`.part` 정리·메타 패처 성공/실패. |

#### 검증

- 전체 pytest **317 passed**
- `python -m compileall -q chzzktube` 통과
- `python sync_mirrors.py --check` 변경 0건/누락 0건
- `git grep httpx -- chzzktube/` 잔여 참조 0건

---

### 2026-09-22 — v3.8.2 : Path Strategy Pattern으로 .pylib SSOT 완성 — Frozen/Dev 환경 분리 캡슐화 (patch)

#### 배경 (v3.8.1 → v3.8.2)

- **호출부 환경 분기 철폐**: `if is_frozen()` 조건문이 `updater.py`, `provisioning/manager.py` 등 호출부 곳곳에 산재 — 결합도 상승, 테스트 복잡도 증가.
- **단일 경로 리졸버(SSOT) 부재**: Python 오버레이(`.pylib`) 경로가 Dev(`<repo>/.pylib`)와 Frozen(`writable_base()/.pylib`)로 분기돼 있으나, 이를 캡슐화한 단일 진실 공급원(`config.pylib_overlay_path()`)이 없어 호출부가 환경을 알아야 했다.
- **frozen 빌드에서 .pylib 경로 불일치**: frozen 시 `%LOCALAPPDATA%/ChzzkTube/.pylib` 또는 `~/.chzzktube/.pylib`를 사용해야 하나, 기존 코드는 `<repo>/.pylib`를 고정 참조해 동일 코드 경로로 테스트 불가.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `core/config.py` | `is_frozen()` 단일 진실 함수 추가. **`pylib_overlay_path()` SSOT 구현** — 우선순위: 1) `CHZZKTUBE_PYLIB_DIR` 환경변수, 2) Frozen: `writable_base()/.pylib`, 3) Dev: `<repo>/.pylib`. `_pylib_root()`는 하위 호환 별칭으로 유지. |
| `infra/provisioning/manager.py` | `ProvisioningManager.__init__`: `config._pylib_root()` → `config.pylib_overlay_path()` 한 줄로 단순화 (환경 분기 제거). |
| `infra/updater.py` | `_overlay_root()`: 경로 리졸버 위임으로 단순화 (frozen 분기 완전 제거). `installed_version()`: `config.pylib_overlay_path()` 사용. |
| `tests/test_pylib_overlay.py` | Frozen 모드 테스트 2개 추가: `test_pylib_overlay_frozen_mode_uses_writable_base`, `test_pylib_overlay_frozen_mode_env_override_priority`. |
| `docs/HANDOVER.md` | §1.2 경로 계약 테이블에 `.pylib` frozen 경로 추가, `CHZZKTUBE_PYLIB_DIR` 문서화. |

#### 설계 원칙 보강

1. **단일 경로 리졸버(SSOT)**: 호출부는 환경을 모른다 — 오직 `config.pylib_overlay_path()`만 부른다. 환경 분기(if is_frozen)는 경로 리졸버 내부에만 존재.
2. **단일 격리(Single Isolated Runtime)**: 실행체 해석은 `writable_base()` 및 `.pylib` 오버레이만 — 시스템 PATH/패키지 매니저 참조 0건.
3. **순정 우선, POT 승격**: Layer 1~2는 yt-dlp 순정 위임(EJS 솔버 포함), 실패·1080p 미달 시에만 Layer 3 POT 승격. 720p `tv` 타협 폐기.
4. **워커 스레드 경계**: 워커는 뷰 소유 QObject(POTManager)에 접근하지 않고, L0/L1 순수 인프라만 호출.
5. **입력 게이트 2중 방어**: 파싱 단계(배치 전체 차단) + 워커 구동 직전 재검증.
6. **로그 단일 발행**: FAIL은 finalizer 1회, ANAL 마감은 명세 4행, DL 중간 스트림은 은닉.
7. **폴백 완전 제거**: 15초 강제 언락(`force_unlock`) 제거 — deps 수급 실패 시 영구 잠금, 사용자 재시도(ENTER) 대기. 프리웜 중 `defer_fallback_timer` 제거, `_on_pot_activity` 연결 해제.

#### 검증

- 전체 pytest **310 passed** (신규 frozen 모드 테스트 2개 포함)
- `python -m compileall -q chzzktube` 통과
- `sync_mirrors.py --check` 0 변경
- 실측: `sys.frozen` 시뮬레이션 시 `pylib_overlay_path()` → `writable_base()/.pylib`, 환경변수 오버라이드 우선 적용 확인
- 호출부 전역에서 `if is_frozen` 분기 0건 달성

---

### 2026-09-22 — v3.8.1 : 폴백 완전 제거·URL 검증 게이트·표준 에러 헬퍼·POT 상태 수정 (patch)

#### 배경 (v3.8.0 → v3.8.1)

- **폴백 타이머 완전 제거**: 15초 강제 언락(`force_unlock`) 제거 — deps 수급 실패 시 영구 잠금, 사용자 재시도(ENTER) 대기. 프리웜 중 `defer_fallback_timer()` 제거, `_on_pot_activity()` 연결 해제, `force_unlock()` 완전 삭제.
- **URL 검증 게이트 2중 방어**: `MediaController._is_valid_url()` 순수 게이트 신설(스킴 + 도메인 + `_DOMAIN_EXTRACTORS` SSOT suffix 매치). `MediaController.parse_targets`가 비URL 항목 발견 시 `ValueError("Invalid URL format: …")`로 배치 전체 차단. `toggle_download` 1차 게이트 + `_start_download` 2차 방어선.
- **표준 에러 헬퍼 전면 적용**: `emit_error_standard` / `emit_error_warn` 전면 도입 — 포맷 `원인: <기술적 원인> → 해결: <시도 중인 해결책>` 통일. `fallback`/`timeout` 등 내부 용어 노출 금지, dyld/URLError/traceback 등 저수준 예외 TUI 노출 금지.
- **POT 상태 의미 명확화**: `staged`(prewarm 완료, gate 미시작) ≠ `ready`(gate 완료, 토큰 서빙 중). `staged`를 `ready`로 오해하던 버그 수정, `pot_ready`는 `ready`일 때만 True.
- **폴백 타이머 완전 제거**: 15초 강제 언락(`force_unlock`) 제거 — deps 수급 실패 시 영구 잠금, 사용자 재시도(ENTER) 대기. 프리웜 중 `defer_fallback_timer()` 제거, `_on_pot_activity()` 연결 해제, `force_unlock()` 완전 삭제.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `ui/main_window.py` | 폴백 타이머·유예·강제언락 완전 제거. `deps` 실패 시 `[ ENTER: Retry Setup ]` 버튼으로 재시도. `deps` 에러 시 `ENTER`로 재시도. |
| `control/startup_coordinator.py` | `force_unlock()` 완전 삭제. `report_upgrade`/`report_pot` 실패 시 `emit_error_standard` 사용. `staged` ≠ `ready` 구분 적용. `deps_error_msg` 영구 보관으로 재시도 전까지 READY 차단. |
| `control/startup_state.py` | `deps_error_msg` 필드 추가 — 폴백 제거로 에러 상태 영구 보관. `can_emit_ready()`에 `deps_error_msg` 체크 추가. |
| `control/pot_manager.py` | `_note` 호출을 `emit_error_standard`/`emit_error_warn`로 통일. ffmpeg bind fail 시 표준 에러 헬퍼 사용. |
| `pipeline/target_downloader.py` | 즉시 TUI 발행 금지 — `_emit_error_log`는 기록만, finalizer에서 단일 출력. 즉시 TUI 발행 코드 제거. |
| `pipeline/progress_emitter.py` | `log_success_info` 중간 스트림(.fNNN) 은닉(`to_tui=False`). `pp_hook` 신설 — postprocessor 완료 시 최종 결과물 1줄만 발행. |
| `control/startup_coordinator.py` | `report_upgrade`/`report_pot` 실패 시 `emit_error_standard` 사용. `force_unlock` 호출 제거. |
| `control/pot_manager.py` | ffmpeg/binding 실패 시 표준 에러 헬퍼(`emit_error_standard`/`emit_error_warn`) 사용. bind fail 시 표준 에러 헬퍼. |
| `pipeline/target_downloader.py` | 즉시 TUI 발행 금지 — `_emit_error_log`는 기록만, finalizer에서 단일 출력. 즉시 TUI 발행 코드 제거. |
| `pipeline/progress_emitter.py` | `log_success_info` 중간 스트림(.fNNN) 은닉(`to_tui=False`). `pp_hook` 신설 — postprocessor 완료 시 최종 결과물 1줄만 발행. |
| `control/startup_coordinator.py` | `report_upgrade`/`report_pot` 실패 시 `emit_error_standard` 사용. `force_unlock` 호출 제거. |
| `control/pot_manager.py` | ffmpeg/binding 실패 시 표준 에러 헬퍼(`emit_error_standard`/`emit_error_warn`) 사용. bind fail 시 표준 에러 헬퍼. |
| `pipeline/target_downloader.py` | 즉시 TUI 발행 금지 — `_emit_error_log`는 기록만, finalizer에서 단일 출력. 즉시 TUI 발행 코드 제거. |
| `pipeline/progress_emitter.py` | `log_success_info` 중간 스트림(.fNNN) 은닉(`to_tui=False`). `pp_hook` 신설 — postprocessor 완료 시 최종 결과물 1줄만 발행. |
| `control/startup_coordinator.py` | `report_upgrade`/`report_pot` 실패 시 `emit_error_standard` 사용. `force_unlock` 호출 제거. |
| `control/pot_manager.py` | ffmpeg/binding 실패 시 표준 에러 헬퍼(`emit_error_standard`/`emit_error_warn`) 사용. bind fail 시 표준 에러 헬퍼. |
| `pipeline/target_downloader.py` | 즉시 TUI 발행 금지 — `_emit_error_log`는 기록만, finalizer에서 단일 출력. 즉시 TUI 발행 코드 제거. |
| `pipeline/progress_emitter.py` | `log_success_info` 중간 스트림(.fNNN) 은닉(`to_tui=False`). `pp_hook` 신설 — postprocessor 완료 시 최종 결과물 1줄만 발행. |
| `control/startup_coordinator.py` | `report_upgrade`/`report_pot` 실패 시 `emit_error_standard` 사용. `force_unlock` 호출 제거. |
| `control/pot_manager.py` | ffmpeg/binding 실패 시 표준 에러 헬퍼(`emit_error_standard`/`emit_error_warn`) 사용. bind fail 시 표준 에러 헬퍼. |

#### 설계 원칙 보강

1. **단일 격리(Single Isolated Runtime)**: 실행체 해석은 `writable_base()` 및 `.pylib` 오버레이만 — 시스템 PATH/패키지 매니저 참조 0건.
2. **순정 우선, POT 승격**: Layer 1~2는 yt-dlp 순정 위임(EJS 솔버 포함), 실패·1080p 미달 시에만 Layer 3 POT 승격. 720p `tv` 타협 폐기.
3. **워커 스레드 경계**: 워커는 뷰 소유 QObject(POTManager)에 접근하지 않고, L0/L1 순수 인프라만 호출.
4. **입력 게이트 2중 방어**: 파싱 단계(배치 전체 차단) + 워커 구동 직전 재검증.
5. **로그 단일 발행**: FAIL은 finalizer 1회, ANAL 마감은 명세 4행, DL 중간 스트림은 은닉.
6. **폴백 완전 제거**: 15초 강제 언락(`force_unlock`) 제거 — deps 수급 실패 시 영구 잠금, 사용자 재시도(ENTER) 대기. 프리웜 중 `defer_fallback_timer` 제거, `_on_pot_activity` 연결 해제.

#### 검증

- 전체 pytest **304 passed**
- `python -m compileall -q chzzktube` 통과
- 실측: `afqweqasd` 게이트 차단(`Invalid URL format: afqweqasd`) / `https://youtu.be/...` 통과 / 앱 코드 `shutil.which(` 호출 0건 / 격리 캐시 부재 시 `ffmpeg_exe() → None`(시스템 ffmpeg 무시)
- 회귀 계약 테스트 개정: `test_analysis_retry.py`(순정 단일 호출 계약), `test_gate_integration.py`·`test_pipeline_regressions.py`(TUI 포맷·`subscriber_only` 게이트)

---

### 2026-09-20 — v3.8.0 : 단독 환경 격리·입력 게이트·Layer 3 POT 수리·TUI 정제 (minor)

#### 배경 (v3.7.2 → v3.8.0)

- **CLI vs App 동작 불일치**: CLI는 `--cookies`만으로 멤버십·1080p+ 수급되지만 앱은 실패. 근본 원인은 쿠키 감지 시 `player_client`를 `web`으로 강제 고정하던 구 로직(→ PO 토큰 없는 `web` 요청은 이미지 포맷만 반환)이었다. v3.7.2에서 순정 위임은 완료됐으나 잔재가 남아 있었다.
- **시스템 환경 간섭**: `shutil.which`·`brew install`·`apt-get`이 사용자 PC의 구버전 바이너리/오염 플러그인을 참조할 위험.
- **무검증 억지 다운로드**: `afqweqasd` 같은 임의 문자열 입력 시 분석 검증 없이 DownloadWorker가 실행되어 `[generic] Extracting URL` → `DL FAIL` 3~4줄 중복 발행.
- **Layer 3 POT 준비의 잠재 결함**: `target_downloader._download_vod`가 존재하지 않는 `POTManager.instance()`를 호출 — POT 재시도 경로 진입 시 `AttributeError`로 즉사(게다가 POTManager는 뷰 소유 QObject라 워커 스레드 접근은 스레드 경계 위반).

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `infra/node_provider.py` | `node_exe()`·`ensure_node_runtime()`에서 시스템 PATH/`shutil.which("node"\|"npm")` 전면 제거 — 오직 `writable_base()/node` 포터블 + frozen 번들만 판정·수급 |
| `infra/components.py` | `ensure_ffmpeg`의 시스템 ffmpeg 최우선 로직 제거 → 격리 캐시 선검(파손 캐시 제거) 후 정적 바이너리 수급. `brew install`·`apt-get/dnf/pacman` 서브프로세스 철폐(Homebrew bottle은 HTTP 직접 다운로드 유지). `ffmpeg_exe()`의 `shutil.which` 폴백 제거. `_wire_ffmpeg_path` 디버그 로깅 정리 |
| `infra/updater.py` | `_cli_base()`를 실행체 단일 격리로 재작성 — ytdlp/streamlink는 앱 인터프리터 `-m` 실행(오버레이 우선), ffmpeg/node/npm은 격리 캐시 리졸버 단일 참조. `check_deps`도 `components.ffmpeg_exe()`/`pot_provider.node_exe()` 경유로 판정 |
| `infra/pot_server.py` | npm 해석의 `shutil.which("npm")` 폴백 제거 — npm-cli.js → `npm_exe()` 단일 경로, 없으면 명시적 오류 |
| `core/client_opts.py` | `_apply_ffmpeg_opts`가 `components.ffmpeg_exe()`(격리 캐시)만 참조 |
| `pipeline/target_downloader.py` | **[근본 수리]** `_ensure_pot_server_ready()` 신설 — L0 `po_client.server_ping` + L1 `pot_server`의 순수 스폰/빌드 헬퍼(프리웜 락)만 사용해 워커 스레드에서 안전하게 Layer 3 준비. `_FormatQualityLoss`/`_max_requested_height`/`_needs_pot_promotion` 신설 — 1080p 미달 수급 시 720p 타협 없이 POT 승격(사용자 해상도 제한·수동 포맷 선택은 제외). POT 미가용 시 1차 수급본을 파기하지 않고 `hd unavailable — kept Np`로 정직 보고. `_emit_vod_success`로 성공 라인 발행 단일화. `_emit_error_log`는 기록 전용(TUI 즉시 발행 철폐) |
| `pipeline/progress_emitter.py` | `log_success_info`가 중간 임시 스트림(`.f399`/`.f251`)을 TUI에서 은닉(`to_tui=False`). `pp_hook` 신설 — postprocessor 완료 시 최종 결과물 1줄만 발행(중복 방지) |
| `pipeline/finalizer.py` | 개별 실패 라인의 **유일 발행점**으로 확정 — 배치 마감 시 1회 정갈 출력(중복 FAIL 로그 3~4줄 원천 차단) |
| `control/controller.py` | `_is_valid_url()` 순수 게이트 신설(스킴 + 도메인 + `_DOMAIN_EXTRACTORS` SSOT suffix 매치), `parse_targets`가 비URL 항목 발견 시 `ValueError("Invalid URL format: …")`로 배치 전체 차단 |
| `ui/main_window.py` | 게이트 배선(1차 `toggle_download`, 2차 `_start_download` 방어선). `on_analyze_error`에서 `extracted_data` 즉시 초기화(잔여 데이터 억지 다운로드 차단) + 멤버십/연령제한 시 `CookieSelectDialog` 자동 팝업. `stop_analysis_anim`을 ANAL 마감 정갈 명세(complete → 제목·채널 → 가용성 → 대표 포맷)로 재작성. `_emit_format_logs`를 `[codec] · [codec]` 형식으로 정제. 종료 시 다운로드 워커 `wait(1000)` 추가 |
| `core/log_emitter.py` | `analysis_done_msg()` 상수 신설 — ANAL 마감 문구 단일 출처 |

#### 설계 원칙

1. **단일 격리(Single Isolated Runtime)**: 실행체 해석은 `writable_base()` 및 `.pylib` 오버레이만 — 시스템 PATH/패키지 매니저 참조 0건.
2. **순정 우선, POT 승격**: Layer 1~2는 yt-dlp 순정 위임(EJS 솔버 포함), 실패·1080p 미달 시에만 Layer 3 POT 승격. 720p `tv` 타협 폐기.
3. **워커 스레드 경계**: 워커는 뷰 소유 QObject(POTManager)에 접근하지 않고, L0/L1 순수 인프라만 호출.
4. **입력 게이트 2중 방어**: 파싱 단계(배치 전체 차단) + 워커 구동 직전 재검증.
5. **로그 단일 발행**: FAIL은 finalizer 1회, ANAL 마감은 명세 4행, DL 중간 스트림은 은닉.

#### 검증

- 전체 pytest **297 passed** (신규 `test_url_gate.py` 19건 + `test_v38_contracts.py` 27건 포함)
- `python -m compileall -q chzzktube` 통과
- 실측: `afqweqasd` 게이트 차단(`Invalid URL format: afqweqasd`) / `https://youtu.be/...` 통과 / 앱 코드 `shutil.which(` 호출 0건 / 격리 캐시 부재 시 `ffmpeg_exe() → None`(시스템 ffmpeg 무시)
- 회귀 계약 테스트 개정: `test_analysis_retry.py`(순정 단일 호출 계약), `test_gate_integration.py`·`test_pipeline_regressions.py`(TUI 포맷·`subscriber_only` 게이트)

### 2026-09-19 — v3.7.2 : yt-dlp 순정 클라이언트 로테이션 완전 위임 (minor)

- **핵심 변경**: 앱 레벨 수동 클라이언트 로테이션(`_RETRY_CLIENTS`, `client_chain`) 완전 제거 → **yt-dlp 순정 단일 `auto` 호출로 위임**
  - yt-dlp 내부 `_DEFAULT_CLIENTS`(`web_embedded` → `tv_downgraded` → `web_safari` → `mweb` → `tv`...) + EJS 솔버(deno/node) 자동 작동
  - CLI와 100% 동일 동작: `web_embedded` → `tv_downgraded` → JS 챌린지 해결 → 1080p+Opus 확보 검증 완료
  - 수동 폴백 체인(`web_embedded`→`web_safari`→`mweb`→`tv`) 삭제로 코드 ~150줄 감소
- **3계층 파이프라인 재설계**:
  - **Layer 1 (순정 위임)**: `player_client="auto"` 단일 호출 → 공개/멤버십(쿠키有) 1080p+ 즉시 해결
  - **Layer 2 (POT 서버)**: `age_limit>0` 또는 봇체크/포맷상실 감지 시에만 기동
  - **Layer 3 (재시도)**: PO token + visitorData 주입하여 동일 순정 호출 재시도 (1회만)
- **POT 게이트 정단화**: `subscriber_only`(멤버십) 게이트 제거 — Layer 1에서 쿠키+EJS로 해결
  - `main_window._POT_AVAIL_GATED`, `classifier._POT_AVAIL_GATED`에서 `subscriber_only` 삭제
  - `needs_pot = age_limit > 0`만 남김 (연령제한 전용 인터락)
- **수정된 파일**: `client_opts.py`, `analyze_worker.py`, `target_downloader.py`, `live_recorder.py`, `main_window.py`, `classifier.py`

### 2026-09-19 — v3.7.1 : 5대 구조적 결함 수정 (patch)

...

### 2026-09-18 — v3.7.0 : download pipeline contract overhaul (minor)

- **배경**: 다운로드 파이프라인 계약 분산·불일치 누적 — 반환 타입 혼재(str/dict/ClassifiedTarget), VOD 폴백 `tv→web_safari→web`(360p 고착), PO 토큰 `web_embedded` vs `player_client` 불일치(0% stall), terminal failure까지 봇 차단으로 오판(4단계 헛돌기), `skip_targets` 연결 누락, 분석 워커 Mock 잔재, 쿠키 정책 판정 이중화
- **핵심 변경**:
  - `pipeline/classifier.py` 신규: `ContentKind`(LIVE_YOUTUBE/LIVE_CHZZK 분리), `StreamCapability`(TriState None + `could_have_*` 방어 메서드), `CookiePolicyContext`, `ClassifiedTarget`, `ItemClassifier` 순수 분류 엔진
  - `target_downloader.py`: 품질 우선 폴백 `web→web_safari→ios→tv`, terminal fail-fast, PO 토큰 1:1 바인딩(web/web_safari만, ios/tv 미주입), `download_target` 반환값 `True/"skip"/False` 명시, `_flatten`/`_normalize_single_item`/`expand_targets` 모두 `List[ClassifiedTarget]` 반환
  - `finalizer.py`: `skip_targets` 파라미터, `DONE/WARN/FAIL/ABORT` 상태 세분화, `batch finished (success: N, fail: M, skip: K)` 포맷
  - `downloader.py`: `item.url` 접근 통일, `skip_targets` 전달
  - `analyze_worker.py`: 빈 `YoutubeDL` Mock 제거
  - `tests/conftest.py`: `pytest_configure` `.pylib` bootstrap, `yt_dlp.__path__` 동기화, `raw_log` flush fixture
- **설계 원칙**: 단일 계약(SSOT) — `has_video/has_audio=None` 보존, `could_have_*()` 안전 질의 / 품질 우선 폴백 / PO 토큰 정합성 / terminal fail-fast / Skip 집계 / 쿠키 정책 SSOT(`_apply_cookie_opts` ≡ `_has_configured_cookies`)
- **검증**: pytest **239 passed**, compileall OK, 실측: 멤버십/연령제한/삭제 → `DL │ SKIP │ YT │ [age/member gated]`, 최종 요약 `skip` 카운트

---

### 2026-09-18 — v3.6.4 : analysis dead-end fix — EJS JS runtime + cookie-aware rotation + TUI notice dialog

- **근본 원인**: yt-dlp의 기본 JS 런타임은 `deno`(PATH 탐색)뿐이고 앱이 PATH 밖(`~/.chzzktube/node`)에 자체 수급한 포터블 Node.js를 탐색하지 못해 n-challenge(EJS) 해결이 불가능 → "No video formats found" 회전 실패로 이어졌다.
- `client_opts._apply_ejs_opts` — `node_provider.node_exe()`로 탐색한 포터블 node를 `js_runtimes={'node': {'path': ...}}`로 명시 주입(분석/라이브/다운로드 4 경로 커버). node 없으면 기본(deno) 유지.
- `analyze_worker` — 회전 후보 `ios`(쿠키 미지원 → yt-dlp 스킵 즉사) → `["tv", "web_safari"]`(쿠키 호환)로 교체; bot-block 판정에 "no video formats found"/"requested format is not available" 포함해 회전 완주.
- `analyze_worker` — 최종 analysis error를 60자로 절약(TUI MSG 컬럼 예산); `[youtube] <id>:` 접두와 보고서 꼬리(`; please report…`, `Use --list-formats`) 절삭.
- `target_downloader` — "Requested format is not available" 분류에 `is` 누락 교정 + no-video-formats → `format missing`.
- `ui/dialogs.py` — `TuiNoticeDialog`(280×125·칠흑·중앙정렬·OK/View 2버튼) 신설; `show_info_message`를 위임해 쿠키 완료/초기화/브라우저 오류 안내도 동일 규격. 쿠키 흐름 사용자 문자열 한국어→영어(§5).
- 검증: 문제 URL 실측(일반 31포맷, 멤버십 `0VxDq_vzXcg` 9포맷 `&t=&pp=` 포함) + pytest **239 passed** + offscreen UI 스모크(중앙정렬/2버튼/RESULT_ALT 코드).
- 커밋: `8408103`(근본수정) `0b42775`(분류 교정) `95c179f`(분기 보강) `dd24cd1`(UI 통일)

---

### 2026-09-17 — v3.6.3 : architecture contract restoration (P0–P2 audit)

- **워치독 단일 진실**: gate QTimer 폐지(`_gate_watchdog_active` 플래그), fallback `_fallback_timer` 단일 판정(`_fallback_watchdog` 삭제), analysis watchdog 3 spawn-site arm/disarm(§5-21: 성공/실패/타임아웃/Esc/클리어 disarm; polling은 disarmed 워치독 skip).
- `DownloadContext` — `_last_tick_t/_live_proc/_meta_logged` 필드 선언.
- `DownloadWorker.run` finally → `_fin.finalize(ctx, …, notify=False)` → `finished_all.emit` 정확히 한 번(분석/충전/다운로드/파이널라이즈/로그/예외 전부 생존).
- `live_recorder` — stdout-relay 단일 소유권: FFmpeg `pipe:1` → Python이 TS 기록(임시본 replace-on-success, 실패/취소 시 TS 유지, empty→False).
- `analyze_worker` — `ctrl.spawn_analyzer()` 명시 재시도, streamlink 5-arg TypeError 수정, `ANALYSIS_TIMEOUT_SEC` import 정리.
- Chzzk live v2 API: `_analyze_chzzk_live_v2`(v2/channels/{hash}/live-detail → `livePlaybackJson` HLS) + numeric-id v1 fallback; 32-hex 채널 해시는 channel id(v1 404 루트케이즈), `status=OPEN`+`live.status=STARTED`→PROGRESS.
- `playlist.normalize_youtube_channel_url` — `releases|live|community|membership|podcasts` 보존, `/videos` 강제-rewrite 회귀 방지.
- URL sweep(16 URLs) 분석/라우팅 레벨 검증(Chzzk clip/VOD API OK; YouTube VOD/live/shorts/playlist/watch+list/channel tabs OK; 멤버십 전용은 쿠키 필요 — 기대 동작).
- 검증: pytest **227 passed**, `test_coordinator.py` 20× 반복 무실패, py_compile·`git diff --check` clean.
- 커밋: `ab03548`(중간 체크포인트·31파일) `d8b0ad4`(chzzk live 브랜치 + Context 동기화) `1c7d9f8`(POT gate 단일 워치독) `6bc49d1`(fallback timer single authority) `4dd88b3`(analysis watchdog arm/disarm) `6f3cad7`(chzzk v2 live-detail path) `59cf630`(채널 탭 정규화 + 라우팅 경계)

- `infra/platform.py` 신설 — 크로스플랫폼 HAL 단일 격리 계층
  - `is_windows()` / `is_macos()` — `sys.platform` 단일 판정 출처
  - `spawn_kwargs()` / `daemon_spawn_kwargs()` — 용도별 스폰 인자 분리 (Win: `CREATE_NO_WINDOW` / `CREATE_NEW_PROCESS_GROUP`, POSIX: `start_new_session=True`)
  - `flash_window(hwnd:int)` / `set_app_user_model_id()` / `play_beep()` / `reveal_in_file_manager()` / `exe_suffix()` — Qt 역의존 제로
  - `attach_to_parent_lifecycle()` / `kill_tree()` — Job Object / `killpg` 격리 (pot_server에서 이관)
  - 호출부 8개 모듈(`tool_log`, `node_provider`, `pot_server`, `updater`, `live_recorder`, `utils`, `main_window`, `components`) 완전 치환

- `core/watchdog.py` 신설 — 단일 진실 시간(`time.monotonic`) 기반 구독형 워치독
  - 상수 단일 출처: `FALLBACK_TIMEOUT_SEC=15`, `FALLBACK_GRACE_SEC=3`, `GATE_TIMEOUT_SEC=120`, `ANALYSIS_TIMEOUT_SEC=45`
  - `LivenessWatchdog` — `threading.Lock` + 주입 가능 `clock`으로 스레드 안전·테스트 가능
  - `heartbeat()` / `check_timeout()` / `reset()` / `elapsed()` / `remaining()` 상태 기계

- 워커/메인 배선 완전 전환
  - `AnalyzeWorker`: `QTimer` 맹인 타이머 **완전 제거** → `progress_hook`로 `heartbeat()` 연장
  - `DownloadWorker`: `_download_watchdog` + 타겟 전후 `heartbeat()`로 게이트/분석 타임아웃 연장
  - `MainWindow`: `_poll_watchdogs` 1초 폴링으로 3종 워치독(`fallback`/`gate`/`analysis`) 감시
  - 기존 `heartbeat`/`work_tick`/`pot_work_tick` 시그널명 유지 (§5-13 교통정리 준수)

#### 검증

- 전체 pytest **176 passed 0 failed** · smoke PASS · `sync_mirrors.py --check` 0건 · py_compile OK
- 버전 3중 정합: `config._APP_VERSION="v3.6.2"` / `pyproject.toml version="3.6.2"` / `uv.lock chzzktube==3.6.2`

---

### 2026-09-16 — v3.6.1 : 아키텍처 다이어그램(mermaid) 추가 — 문서 전용 패치

- `docs/architecture.md` 말미에 mermaid 3종 append: ① 전체 계층도(flowchart) ② 기동 시퀀스(sequenceDiagram) ③ 상태·워치독 관계(stateDiagram-v2)
- 소스 변경 없음(문서 패치) — §1.1.2에 따라 patch 버전 증가 및 3중 정합 유지
- 검증: `python -m pytest tests -q` (176 passed 0 failed) · smoke PASS · `sync_mirrors.py --check` 0건

---

### 2026-09-16 — v3.6.0 : 게이트 하드닝 — POT 트리 종료·2차 워치독·유예·deps FAIL·PO 재시도 (minor 업)

#### 후속 과제 전량 해소 (v3.5.2 §8.3 잔여 6건)

- **#1 POT 빌드 내부 하트비트**: `_communicate_with_ticks` — `communicate()` 무출력 대기를 tick_interval 주기로 반복 대기해 빌드 진행 하트비트 발화. 배선 `ensure_node_server` → `_POTWorker._tick` → `POTManager.pot_work_tick` → `defer_fallback_timer`. npm ci 장기 실행이 더 이상 "멈춤"으로 오인되지 않는다.
- **#2 POT 서브프로세스 트리 종료**: `kill_tree()` 신설 — Windows Job Object(`TerminateJobObject` + 핸들 부착·반납) / POSIX 프로세스 그룹(`start_new_session` 리더). `_POTWorker.request_interruption`·`_cleanup`의 자식 정리 사각지대를 트리 종료로 교정(`_child_procs` 레지스트리 실체화).
- **#3 gate hang 2차 워치독**: `_gate_watchdog`(120s) — READY 이후 `_pending_download` 대기 중 만기 시 `cancel()`(트리 킬) + `SYS │ WARN │ POT` + 큐 해제.
- **#4 위양성 폴백 분리**: `defer→grace` — 만기 시 체인이 실제 동작 중(POT/UpdateWorker running)이면 3s 유예 1회 후 재판정하고, F12 대기 원인을 `_log_gate_pending`으로 기록(TUI 예산 보존).
- **#5 deps FAIL 게이트 승격**: `UpdateWorker.deps_failed = Signal(list)` 신설 — `check_done(list)` 페이로드는 untouched(§5-13 교통 정리 유지), Main이 중계 후 `report_deps(False, "deps fail: …")`. stale(업데이트 대상)과 실제 FAIL을 분리.
- **#6 PO 서버 실패 시 재시도**: 분석 실패가 봇 체크/PO 토큰 마커(`_BOT_CHECK_MARKERS`)면 `ensure_ready("gate")` 후 URL당 1회 재분석 자동 큐잉 — `_pot_retry_done` 집합으로 무한 루프 차단, `textChanged` 디바운스로 재진입.

#### 검증

- 신규 회귀 9건: `test_pot_manager` 2건(하트비트·레지스트리) · `test_startup_gate_regressions` 7건(게이트 워치독 2·유예 2·deps 승격 1·재시도 판별 1·1회 한계 1)
- 전체 pytest **176 passed 0 failed** · smoke PASS · `sync_mirrors.py --check` 0건 · py_compile OK · 버전 3중 정합(`v3.6.0` / `3.6.0` / `3.6.0`)

---

### 2026-09-16 — v3.5.2 : READY 폴백 결함 3건 수리 — deps 게이트 의미 분리·크래시 시그널 분기·POT 프리웜 보존

#### 문제 (관측: 평범한 기동에서 "ready — input unlocked (fallback timeout)"이 출력)

- **P1 deps 게이트 의미 오용**: `_on_update_check_done`이 `report_deps(not bool(stale), …)`로 보고 → 업데이트가 감지된 **모든 기동**에서 `deps_ok=False` 고정 → `can_emit_ready()`가 사실상 영구 False → 정상 READY 대신 15초 폴백 문구로만 입력이 열리고, 그 15초 동안 입력이 잠겼다.
- **P2 upgrade 크래시 시 시그널 오발행**: `UpdateWorker.run()`의 except가 모드와 무관하게 `check_done`을 발화 → upgrade 워커의 `check_done`은 구독자 0(연결 지점은 `upgrade_done`) → `upgrade_done` 영구 미발화 → READY 게이트가 잠김.
- **P3 폴백이 프리웜을 종료**: `force_unlock()`이 `POTManager.cancel()`을 호출 → `_POTWorker._child_procs`는 append 0건이라 npm/tsc 자식을 죽이지 못한 채 QThread만 terminate → 고아 프로세스 잔존 + `prewarm-lock` 점유로 다음 기동 프리웜이 "prewarm skipped — build busy" 실패.
- **P3b 상태 논리 혼동**: `get_current_app_state()`가 `is_busy()`를 STARTUP 사유로 삼아, 프리웜 진행 중 `toggle_download`의 대기 분기("queued — waiting for pot server")가 **도달 불가 사문 코드**였다(ENTER 무반응).
- **P3c 무제한 서브프로세스**: `_run_and_stream_log`의 `communicate()`에 timeout 부재 → npm ci/tsc 무응답 시 프리웜 워커가 영구 점유 → `is_busy()` 고정 → POT 게이트 다운로드가 대기에서 풀리지 않는다.
- **P5 15초 단발 타이머의 맹점**: `QTimer.singleShot(15000, …)`는 대규모 수급(ffmpeg·node·pip 다운로드)이 진행 중인지 멈춘 것인지 구분하지 못했다 — 정상 진행 중에도 폴백이 발화해 문구가 오표기됐다.

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `main_window.py` | `report_deps(True, …)` — deps 게이트를 "검사 단계 완료"로 의미 정정(P1). `get_current_app_state()`에서 `is_busy()` 제거 — 입력 잠금은 `_startup_completed`만 판정(P3b), POT 대기 분기 부활 |
| `update_worker.py` | 크래시 종료 시그널을 모드별로 분기(`upgrade` → `upgrade_done(False, "worker crash")`, check → `check_done([])`) + 중복 `import traceback` 제거(P2) |
| `startup_coordinator.py` | `force_unlock()`에서 `_pot.cancel()` 제거 — 폴백은 READY 발산만 담당, 프리웜은 백그라운드 존속(P3) |
| `pot_server.py` | `_run_and_stream_log(…, timeout=None)` + `TimeoutExpired → _kill(proc) → -1`. `_NPM_CI_TIMEOUT=600`·`_TSC_TIMEOUT=300` 적용(P3c) |
| `main_window.py`·`update_worker.py` | [P5] 15초 폴백을 인스턴스 타이머(`_fallback_timer`)로 승격 + `defer_fallback_timer()` 동적 워치독. `UpdateWorker.work_tick`(문자열 없는 하트비트) → pip·ffmpeg·node 수급 진행 중 카운트다운 되감기, POT `prewarm`/`starting`은 `_on_pot_activity` 경유 연장 |

#### 검증

- 신규 회귀 테스트 18건: `test_coordinator.py` 3건(deps 게이트 의미 1·폴백 프리웜 보존 2) · `test_startup_gate_regressions.py` 11건(신규) · `test_pot_server_timeout.py` 4건(신규)
- stale 테스트 정정: `test_download_pipeline.py::test_truncate_for_full_log` — HEAD `e156623` worktree 실측으로 **기존 실패**를 분리 확인한 뒤, 소스 정본(`configuration:` 블록 제거)에 맞춰 기대값을 재작성
- 전체 pytest **167 passed 0 failed**
- `python sync_mirrors.py --check` 0건 · `smoke_test` PASS · py_compile OK · 버전 3중 정합(`v3.5.2` / `3.5.2` / `3.5.2`)

---

### 2026-09-15 - v3.5.1 : UI/다이얼로그 전면 규격 교정 및 모던 TUI 개편

- `ExitConfirmDialog`: 폭 축소(360×130 → 280×125) 및 경고 텍스트 중앙 정렬(`AlignCenter`) 적용으로 비례 안정화.
- `SettingsDialog`: 구형 프레임(`QGroupBox`) 전면 철거, 1px TUI 라인(`_tui_sep`)과 아스키 섹션 헤더(`// SECTION`) 기반 하이퍼미니멀 스타일로 재구축.
- `SettingsDialog`: 윈도우 크기 최적화(660×680 fixed) 및 2열 체크박스 그리드 여백 확보로 텍스트 잘림 현상 방지.
- `SettingsDialog`: 하단 풋터 액션 바(`[ Close: Esc ]`)를 스크롤 영역 외부로 격리 분리하여 하단 패딩 및 조형미 확보.
- `SettingsDialog`: `save_cfg` 및 `update_ui_state` 자체 위임 메서드를 추가하여 부모 창 의존성 완화(독립 실행 및 테스트 안전성 확보).
- 코드 클린업: `dialogs.py` 내 미사용 레거시 임포트(`QGroupBox`, `QThread`, `Signal`, `updater`) 영구 제거.

### 2026-09-15 — v3.5.0 : 레이아웃 리팩터링·pip 오버레이·크래시 수리·표준 준수·검증 강화 (minor 업)

#### 레이아웃 리팩터링 (B2 아키텍처)

- **chzzktube 단일 패키지 + 계층 분리**: 루트 39개 평탄 모듈 → `chzzktube/{ui,control,workers,pipeline,core,infra}` 6계층 구조로 재편
- **main.py 씬 런처**: 루트 `main.py`(씬 런처, ~30줄) → `chzzktube.ui.main_window.main()` 호출. `python main.py` / PyInstaller `Analysis(['main.py'])` 계약 유지
- **자원 이동**: `icon.ico`·`CascadiaMono*.ttf` → `assets/`, 문서 → `docs/`, 미러 → `mirrors/`, `src/` 잔재 제거

#### pip 업데이트 모델 전면 개편 (v3.4.1 핵심)

- **프로젝트 로컬 오버레이 `.pylib/`**: 인앱 업데이터가 `venv/site-packages`(uv 소유)를 절대 수정하지 않고 `<repo>/.pylib/`에 whl 해제
- **부트스트랩**: `chzzktube.infra.pylib_bootstrap.bootstrap()`이 `sys.path` 선두에 `.pylib/` 삽입, `main.py` 최상단 + `main()` 내부에서 `python -m` 직행도 커버
- **오버레이 우선순위**: `sys.path` 선두 → 오버레이 복사가 venv(락핀)보다 항상 우선. `importlib.metadata` 판독도 오버레이가 이김
- **해제 정규화**: `_extract_pylib_whl(whl, root, prefix)`로 yt-dlp/streamlink 공용화. **[버그 수정]** whl(zip)엔 디렉터리 엔트리 없어 `endswith(".dist-info/")` 판정이 항상 None → 구 dist-info 정리 스킵되던 버그 수정(파일 경로 첫 세그먼트 파싱)
- **가시성**: 기동 시 `DEPS │ OK │ PYLIB │ overlay: <path> [dist-info…]` 1줄로 어느 복사본이 이겼는지 표기

#### 크래시·버그 수리

- **_POTWorker SIGABRT**: `finished_signal` 큐잉이 `run()` 반환 전 도착 → `_on_worker_finished`가 즉시 `self._worker=None`으로 참조 해제 → 워커 스레드가 자기 파괴(SIGABRT). **수리**: `_retire/_retiring` 수명 보증 도입 — `finished`(run() 완전 반환 후 발화)까지 참조 보관 후 `deleteLater` 정리. 3개 경로(일반·pending-gate 조기 반환·cancel) 모두 적용
- **Sans Serif 폰트 별칭 탐색 제거**: `QApplication` 폰트 미지정 시 Qt 제네릭 `Sans Serif` 별칭 탐색(~100ms). `app.setFont(QFont("Cascadia Mono", 11))`로 고정
- **streamlink 무한 업데이트 루프**: `_frozen_upgrade_streamlink`가 whl을 `site-packages/streamlink/`(코드 안)에 풀어 `importlib.metadata`가 구 `dist-info` 읽음 → 매 기동 stale 판정. whl을 site-packages 루트에 풀고 구 dist-info 정리·캐시 무효화로 해결
- **POT 토큰 정합**: `_on_worker_finished`가 gate 성공 시 `"staged"`로 오보고하던 잠재 버그 → 실제 `_mode`(`"ready"`) emit
- **빈 scope 제거**: `main_window.py` 빈 `scope=""` → 플랫폼(`"YT"/"CHZ"`) 또는 `"MAIN"`으로 보정 (4컬럼 파괴 방지)
- **stage 대문자 통일**: `pot_manager.py` stage 태그 `"pot"`→`"POT"`, `"pot-DEBUG"`→`"POT-DEBUG"` (4컬럼 표준 준수)

#### 표준·테스트 강화

- **빈 scope 제거 + stage 대문자**: LogEvent 4필드(STAGE/STATUS/SCOPE/MSG) 표준 완전 준수
- **회귀 테스트 추가**: `test_pylib_overlay.py`(경로 계약·bootstrap·dist-info 정리·손상 whl) · `test_pot_manager.py`(토큰 정합 2건) · `test_coordinator.py`(raw 버스 배선 2건)
- **`pot_status_changed` 시그널 배선**: Coordinator가 토글 메시지를 raw 버스에 태워 TUI/F12/history 기록

#### 검증

- 전체 pytest **149 passed** (신규 12건) · smoke PASS · sync_mirrors 42 모듈 `changed 0/missing 0` · cocoa 실기동 EXIT_CODE=0 · 오버레이 우선순위 실증(overlay 99.0.0 > venv 8.6.0)

---

### 2026-09-13 — v3.4.0 패치 2 : 파이프라인 P0 크래시 수리 + LEGACY_AUDIT 정리

- **P0-1 finalizer**: `_dl_platform` import 누락 — 모든 배치 완료/취소 시 NameError → `finished_all` 미발화 → UI 영구 락업
- **P0-2 downloader**: SKIP 틱 `_dl_platform` NameError
- **P0-3 target_downloader**: 정의 없는 `_chzzk_filename` — 치지직 다운로드 전부 실패. `get_filename_template` 계약을 치지직 메타(channel_name/date/clip_id·video_no·live_id/fmt.height)로 치환해 복구
- **P1-A3 pot_manager**: 프리웜 `rebuild=have_build` 반전 수리 — 매 기동 npm ci+tsc 강제(§1.3 경량 prewarm 위반)를 스테일 감지 기반으로 교정
- **P1-A4 라이브 계약**: live_recorder가 DownloadContext에 부착하는 proc를 worker가 보지 못하는 불일치 수리 — `DownloadWorker._ctx` 보관 + `kill_live_process()`가 양쪽 핸들 킬, closeEvent 분기 활성화
- **P2**: `_note/_dbg` 발행 시 `[:120]` 절단 제거(LOGGING_POLICY §3/§4), 미사용 import 2건(main·progress_emitter), `POTProviderWorker` 별칭 제거, `pot_server` 중복 상수 제거, `media/chzzk_api/cookies` 죽은 `import log_history` 제거, 루트 잔재 9종 git rm(`1,` `_qtprobe.exit` `err/out.txt` `listing/locate_out.txt` `arch_dump.txt` `D2Coding-Regular.ttf` `requirements.txt`), HANDOVER §3 레이어 표기 갱신
- **P3**: `needs_pot` 3중 판정식 → `_needs_pot(info)` 단일화, F12 재오픈 증분 동기화(`_full_log_win_n`), `emit_live_header` 데드 함수 제거
- **잔여 P3 수리**: README의 미실물 pre-commit 주장 → CI 실측 문구 교체(D3) · CI paths-ignore 오탈자 `sync-drive.yml`→`sync-to-drive.yml`(D4) · log_console D2Coding 주석 → Cascadia Mono(D5) · `dl_state` 레거시 별칭 폐기 + smoke_test `ctrl.state` 갱신(E2) · HANDOVER updater "stdlib only" 표기 정밀화(lazy import 명시, E3)
- **검증**: 전체 pytest 137 passed(신규 `tests/test_pipeline_regressions.py` 11건) · smoke_test PASS · `sync_mirrors.py --check` 0건 · py_compile OK

### 2026-09-13 — v3.4.0 패치 : 분석 상태 머신 회귀 수리 — ENTER 잠금 해제·URL 클리어 크래시 제거

- **ENTER 잠금 근본 원인 수리**: `on_analyze_success`/`on_analyze_error`가 `ctrl.state["analyzing"]`을 해제하지 않아 State-Button Matrix(`get_current_app_state`)가 `ANALYZING`에 영구 고정 → `toggle_download`가 `state != "IDLE"`에서 조기 반환 → 분석 완료 후 ENTER·입력 잠금
- **죽은 호출 교체**: `on_url_changed` URL 클리어 분기가 MVC 이관(94f1ee4)에서 삭제된 `_abandon_analyze_worker()`를 호출(AttributeError) — `ctrl._abandon_analyzer()`로 교체
- **회귀 테스트**: `tests/test_analyze_state.py` 신규 5건 — 분석 성공/실패 IDLE 복귀·ENTER 재개, 포맷 고르기 PICKING 비가림, 완료 후 유령 시그널 폐기, URL 클리어 크래시
- **검증**: 전체 pytest 126 passed · `sync_mirrors.py --check` 변경 0건 · py_compile OK

### 2026-09-13 — v3.4.0 : 4컬럼 로그 규격 — SPEC/PLATFORM 폐지·SCOPE 통합·메타데이터 태그화

- **로그 포맷 표준화**: 메인 TUI를 `[HH:MM:SS] STAGE │ STATUS │ SCOPE │ MSG` 4컬럼으로 통합. `PLATFORM`과 `SPEC`을 별도 컬럼으로 유지하지 않고 발생지/대상은 `SCOPE`, 미디어·버전 정보는 MSG 앞 태그(`[1080p30]`, `[v2026.8.19]`)로 이동
- **고정 폭·중복 제거**: STAGE/STATUS/SCOPE는 5자 고정, 진행률은 3자리 퍼센트·8자리 속도·10블록 게이지로 렌더링. 빈 MSG의 말단 구분자와 같은 의미의 중복 상태 문구를 제거
- **구조화 계약 갱신**: `LogEvent.platform`은 `scope` 호환 별칭으로 남기고 신규 발행점은 `scope`만 사용. `SPEC` 전달 시 MSG 태그로 흡수하며 `WAIT`는 독립 STATUS를 만들지 않고 `RUN`으로 통합
- **문서·미러 정합성**: HANDOVER/LOGGING_POLICY/README의 v3.4.0 규격을 현행 소스와 동기화하고, 변경 Python 소스에 대응하는 `mirrors/*.md` 및 합본 미러를 재생성
- **검증**: 전체 Python 컴파일, 미러 `--check`, 관련 회귀 테스트 및 전체 테스트 스위트 통과

### 2026-09-12 — v3.3.1 : 계층 모숭 정리 — L0 순수화·좀비 제거·Qt 스레드 경계 분리

- **기동 게이트 신뢰 복구**: `StartupState.pot_ready` 플래그 — READY는 prewarm/gate **실완료 토큰**으로만 개방. `POTManager.pot_finished` msg를 상태 토큰(`"staged"`/`"ready"`/`"failed"`)으로 발행(사람용 msg 발행 시 READY 미개방 결함 수정), `use_existing()` 신설(기존 서버 응답 시 `_pending_download` 영구 큐잉 방지), `_on_pot_finished`의 `is_ready()` 재확인 후 회수 재개
- **raw 버스 백프레셔**: dispatcher bounded queue(MAX_QUEUE=2048) — 발행 스레드는 put만, 포화 시 UI mirror 드롭 + history 요약 1건, 구독자 콜백은 lock 밖에서 호출, `flush()` queue.join 연동
- **yt-dlp `\r` 처리**: `YtLoggerBridge` 캐리지 조립 버퍼 — 청크 분할 이월·다중 `\r` 최신 스냅샷만 발행·2Hz 스로틀. F12 버퍼 `deque(maxlen=4096)`
- **L2 수리 (live_recorder)**: 증발한 `prepare_live_paths` 모듈 함수 구현, `worker.handle_stream_finish`/`worker.log_success_info` 인스턴스 메서드 착각 호출을 모듈 함수 계약으로 교정 — 라이브 진입·종료 AttributeError 제거, `_lr` 자기 참조 별칭 제거
- **L0 순수화 (po_client)**: `server_ping`의 pot_server lazy import(락 파일 PID 염탐) 완전 철거 — 순수 HTTP /ping만 판정(TCP+200=이벤트 루프 생존 증거), 좀비 락 회수는 pot_server 본연 책임으로 이관. `import os` 누락 NameError 은폐 결함 근원 제거
- **좀비 제거**: `worker_context.py` 삭제(DownloadContext와 이중 계약, 런타임 사용 0건), `pot_provider.POTProviderWorker` 제거(POTManager._POTWorker 중복, facade는 재수출 단독)
- **Qt 스레드 경계**: main `_GuiLogBridge(QObject)` + QueuedConnection — raw_log 순수 파이썬 유지(헤드리스 테스트 무수정), GUI 슬롯(`_render_concise`/`_mirror_event_full`)은 메인 스레드에서만 실행. 배경 스레드 QTextEdit 직접 접근 차단
- **기타 수리**: pot_provider `_spawn_existing` 이중 호출 원자화(서버 2회 기동 방지), main `_emit_format_logs` 복원(분석 성공 V-FMT/A-FMT 코덱 로그), startup_coordinator 죽은 `_stage_complete` 제거, raw_log 죽은 `MAX_LINE_CHARS` 제거
- **검증**: py_compile 전체 + pytest **111 passed** (test_live_recorder 신규 5건, overflow 타이밍 레이스 제거) + 브리지 스레드 경계 프로브(슬롯 전부 MainThread 실증)

### 2026-09-12 — v3.3.0 : 로그 버스 단일화 — raw 단일 경로·플래그 라우팅·레거시 제거

- **버스 단일화**: `raw_log.raw(tag, msg, to_tui)` 단일 진입 확정 — `log_bus.py` 삭제, `log_history.log` 직접 호출 10곳 버스 reroute(`to_tui=False`), 워커 로그 시그널 0건 실측
- **플래그 라우팅**: TUI 노출=`to_tui` 비트, 줄바꿈=`no_wrap` 플래그 — `_flow_lines` 콘텐츠 판정(`is_tui_line`) 렌더 퇴출(호환 shim 강등), resize reflow도 버퍼 플래그로 유지
- **근원 라벨링**: 분석 성공 등 발행점에서 LogEvent 동봉 — `_render_concise`가 컬럼화, `append_concise_log`는 bus shim(호출부 20곳 무수정), `append_full_log` 제거
- **기동 게이트 문서화**: DEPS→upgrade→prewarm→READY 체인, POT prewarm/gate `_pending_gate` 승격, `can_emit_ready()` 멱등식 — HANDOVER §5 불변식 11~15 편입, §3 아키텍처 40개 모듈 실측 최신화
- **검증**: py_compile 전체 + pytest 86 passed (신규 `TestFlowLinesNoWrapFlag` 6건 + v3.3.0 계약 불일치 7건 수리)

### 2026-09-10 — v3.2.0 : F12 중복 제거·raw 로그 버스·POT stale 감지 + 프리웜 자동 리프레시

- **아키텍처**: raw 로그 버스(`raw_log.py`) 신설 — 모든 동작 로그 concise(메인 TUI)/F12/역사 3채널 팬아웃, 필터링은 각 모듈
- **PO 서버**: POT DEPS 판정을 liveness → readiness(pot_readiness)로 전환, 미기공 정상 `FAIL not running` 오경보 제거
- **프리웜**: 파이프라인 idle 단계에서 stale 빌드 감지 + 자동 리프레시(체크 스탈 + want_refresh + 자동 rebuild) → lazy "언제든 작동 가능한 준비 상태" 유지
- **F12 가독성**: CLI 원문(`ffmpeg -version` configuration:) 장문/다수 절단(`max_lines=6, max_width=160`) 적용, F12 중복 이중적재 제거
- **로깅**: POT/가드/락 획득·해제 경로를 raw 태그(`pot-readiness`, `prewarm-lock`, `pot-gate`, `POT-FAIL` 등)로 기록
- **계층/시그널**: 워커가 포그라운드/히스토리 직접 emit 금지 — L0 `log_func` 콜백 + raw 버스 단일 경유
- **테스트**: PID-liveness·상호배제·stale 회수·readiness stale·check_deps 단일 호출·cli_raw 절단·raw 팬아웃 추가 (전체 80 passed)

### 2026-09-09 — v3.1.2 : 전체 아키텍처/모듈/테스트/CI 실측 최신화

- 대규모 리팩토링 후 시그널 파이프라인 정리, 계층 역전 해소(client_opts/updater → po_client L0 직접 참조)
- dataclass 다운로드 컨텍스트(`dl_context.py`) 도입, 포터블 번들 탈피 + Node.js 외부 참조 전환
- 모듈 분리: analyze_worker/yt_logger_bridge/po_client/update_worker/po_client 등 34개 모듈 체계 정비
- 바람직하지 않은 중복 EMIT·상태 오판 제거, 짧지만 정합적인 진행률/콘솔 레이팅 유지

### 2026-09-08 — v3.1.0 : Qt/PySide6 정리, 로깅 표준화, Cascadia Mono 11px

- Flat TUI 3-Layer 구조로 전환, 모노스페이스 폰트 통일
- 당시 고정 칼럼 로그 규격([HH:MM:SS] STAGE │ STATUS │ PLATFORM │ SPEC │ MSG) + 파스텔 톤 에러 컬러 (v3.4.0에서 4컬럼으로 개정)
- MSG 영문 미니멀화 (1~3단어 CLI 태그), live 콘솔 모니터 stretch=1 분리

## 구 HANDOVER 히스토리 이관

> **v3.5.0부터 [CHANGELOG.md](../CHANGELOG.md)로 단일화** — 상세 수정 내역은 [CHANGELOG.md](../CHANGELOG.md) 참조.
> v3.5.2(2026-09-16) — READY 폴백 결함 3건 수리: deps 게이트 의미 분리(P1) · 업그레이드 크래시 시그널 분기(P2) · POT 프리웜 보존 + 서브프로세스 상한(P3·P3b·P3c).
> v3.6.0(2026-09-16) — 게이트 하드닝 후속 6건 전량 해소: POT 내부 하트비트(#1)·트리 종료(#2)·gate 2차 워치독(#3)·폴백 유예(#4)·deps FAIL 승격(#5)·PO 재시도(#6).
> v3.6.1(2026-09-16) — 아키텍처 다이어그램(mermaid 3종) 추가: 전체 계층도·기동 시퀀스·상태·워치독 관계(문서 패치, 소스 변경 없음).
> v3.6.3(2026-09-17) — 기동 초기화 단일화 + 분석 워치독 계약 복구: 폴링 내 UI 재초기화 제거(위젯·타이머 매초 교체, 업데이트 확인 반복 예약, URL당 1회 재시도 이력 소거 수리) · 분석 워치독 뷰 단독 소유(무페이로드 activity, 강제 terminate 제거) · Infra→UI 역참조와 죽은 타이머 참조 정리 · 테스트 세션 QApplication 단일화(tests/conftest.py).
> v3.6.4(2026-09-18) — analysis dead-end fix: EJS JS 런타임(앱 포터블 Node 주입)·쿠키 호환 회전(tv/web_safari, ios 배제)·analysis error 60자 절약·TuiNoticeDialog + 쿠키 흐름 영어 문자열.
> v3.7.0(2026-09-18) — download pipeline contract overhaul: ClassifiedTarget 단일 계약, VOD 품질 우선 폴백(web→web_safari→ios→tv), PO 토큰 1:1 바인딩, skip 집계, conftest .pylib bootstrap, analyze_worker Mock 제거, 쿠키 정책 SSOT 정렬.
> v3.7.2(2026-09-19) — yt-dlp 순정 클라이언트 로테이션 완전 위임: 앱 레벨 수동 백 체인 제거, 3계층 파이프라인 재설계, POT 게이트 정단화(subscriber_only 제외).
> v3.8.0(2026-09-20) — 단독 환경 격리·입력 게이트·Layer 3 POT 수리·TUI 정제: 시스템 PATH(`shutil.which`)·OS 패키지 매니저(brew/apt) 참조 전면 철폐(전용 `writable_base()`·`.pylib` 단일 경로), URL 검증 게이트 2중 방어(비URL 배치 차단), `POTManager.instance()` 부재 결함을 워커 안전 L0/L1 인프라 호출로 근본 수리 + 1080p 미달 승격 판정 신설, FAIL 단일 발행(finalizer)·중간 `.fNNN` 스트림 TUI 은닉·ANAL 마감 정갈 명세.
> v3.8.1(2026-09-22) — 폴백 완전 제거·URL 검증 게이트·표준 에러 헬퍼·POT 상태 수정: 15초 강제 언락(`force_unlock`) 제거, `MediaController._is_valid_url()` 순수 게이트 신설, `emit_error_standard`/`emit_error_warn` 전면 도입, `staged` ≠ `ready` 상태 의미 명확화.
> v3.8.2(2026-09-22) — Path Strategy Pattern으로 .pylib SSOT 완성: `config.pylib_overlay_path()` 단일 경로 리졸버로 Frozen/Dev 환경 분리 캡슐화, 호출부 `if is_frozen()` 분기 0건 달성, frozen 시 `writable_base()/.pylib`(`%LOCALAPPDATA%/ChzzkTube/.pylib` 또는 `~/.chzzktube/.pylib`) 사용.
> v3.8.3(2026-09-22) — 수급 계층 stdlib-only 완성·1줄 1정보 로그 규격·TUI/F12 갱신형 진행률: `httpx` 잔여 완전 제거(`ParallelDownloader`·PyPI/GitHub/nodejs 메타 패처를 `urllib`+`asyncio.to_thread`로 전환), `filter_assets` `.zip` 강제 선택·`.7z` 배제 + `archive_type` 화이트리스트 가드, FFmpeg 7.1 URL 교정, Verifier `install_rel_path` 판정, `ProgressBar` 신규(TUI 컴포넌트별 갱신형·F12 누적→갱신형·§3.5 포맷터), stale 요약 개별 줄화·집계 직렬 나열 제거.
> v3.8.3-p1(2026-09-22) — 진행률 viewer 회귀 수리: `MainWindow` 브리지 슬롯(`_render_concise`/`_mirror_event_full`)이 `component_id`/`is_progress`를 유지하도록 교정, 진행 라인 완료 시 TUI 히스토리에 유지, F12/`_full_log_buf`에 진행 틱 전량 기록(is_status 여부와 무관). `raw_log.raw()` 단일 진입점이 `component_id`/`is_progress`를 전파하도록 확장. `tests/test_progress_integration.py` 신규 추가 (10개 케이스). (patch)
> v3.11.0(2026-09-25) — yt-dlp 독립 실행형 바이너리 마이그레이션 · Silent Fallback 완전 제거 · 진행률 바 최소 영문화 · 프로비저닝 아키텍처 리팩토링(Planner/Executor/Committer 분리).
> v3.12.0(2026-09-25) — GUI 아키텍처 대규모 리팩토링 및 5축 품질 게이트 90+ 달성: MainWindow SRP 분해(HeaderBarWidget, ActionBarWidget 분리) · AppState Enum 단일화 · 콘솔 O(1) 인플레이스 블록 치환(Targeted Mutation) 및 20Hz 쓰로틀링 · Dialog HiDPI 반응형 전환 및 SettingsDialog 5대 섹션 빌더 분할 · 실시간 URL 사전 검증 Soft Warning 피드백 · theme.py 시맨틱 디자인 토큰화 · 엄격한 전수 Type Hints 완비 (361 tests 100% pass).

#### 문제 (전수조사·사용자 검증 실측)

- **P0 3건**: finalizer/downloader `_dl_platform` import 누락(배치 마감·SKIP에서 NameError → `finished_all` 미발화 → UI 락업), target_downloader `_chzzk_filename` 정의 부재(치지직 다운로드 전멸). 126건 테스트가 놓친 이유는 finalizer/downloader/치지직 경로 테스트 0건(커버리지 갭)
- **A3**: 프리웜 `rebuild=have_build` — 빌드 존재 시 매 기동 npm ci+tsc 강제("디스크 스테이징만" 위반)
- **A4**: 라이브 proc는 DownloadContext에 부착되는데 worker/`kill_live_process`가 이를 보지 못함
- **C1**: `_note/_dbg` 발행 시 `[:120]` 절단 — LOGGING_POLICY §3/§4 위반

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `finalizer.py`/`downloader.py` | `from dl_platform import _dl_platform` 복원(P0-1/3) |
| `target_downloader.py` | `_chzzk_filename(ch_info, fmt, cfg)` 신설 — 치지직 메타를 filename prefix/suffix 계약으로 치환, .mp4 고정(P0-2) |
| `pot_manager.py` | prewarm rebuild을 스테일 감지 기반으로 교정(A3)·`_note/_dbg` 절단 제거(C1)·`POTProviderWorker` 별칭 제거(B3) |
| `downloader.py` | `_ctx` 보관 + `kill_live_process()` — worker·ctx proc 양쪽 킬(A4) |
| `progress_emitter.py` | 미사용 client_opts import 제거(B2)·`emit_live_header` 데드 함수 제거(B5) |
| `main.py` | `import pot_provider` 제거(B1)·`_needs_pot(info)` 단일화(E1)·F12 재오픈 증분 동기화(A5) |
| `pot_server.py` | `_TAG_ZIP`/`_SERVER_FALLBACK_VER` 중복 정의 제거(B4) |
| `media.py`/`chzzk_api.py`/`cookies.py` | 죽은 `import log_history` 제거 |
| 루트 | `1,` `_qtprobe.exit` `err/out.txt` `listing/locate_out.txt` `arch_dump.txt` `D2Coding-Regular.ttf` `requirements.txt` 제거(D1/D2) + `.gitignore` 보강 |
| `tests/test_pipeline_regressions.py` | 신규 11건(마감 NameError·치지직 파일명·needs_pot·원문 보존·kill 계약·F12 인덱스·죽은 심볼 가드) |
| `HANDOVER.md` | §3 레이어 표기 갱신(B7) — pot_provider는 facade(L0), 워커 아님 |
| `log_console.py` | D2Coding 주석 → Cascadia Mono(D5) |
| `smoke_test.py`/`controller.py`/`README.md`/`.github/workflows/ci.yml` | smoke `ctrl.state` 갱신(E2)·MVC docstring 정리·README CI 문구 교체(D3)·CI paths-ignore 오탈자 수리(D4) |

#### 검증

- 전체 pytest 137 passed / smoke_test PASS / `sync_mirrors.py --check` 0건 / py_compile OK

---

### 2026-09-18 — v3.7.0 : download pipeline contract overhaul (minor)

#### 배경 (v3.6.4 → v3.7.0)

다운로드 파이프라인의 핵심 계약들이 분산·불일치 상태로 누적되어 있었다:

- `_flatten`/`expand_targets` 반환 타입이 `List[str]` / `List[dict]` / `List[ClassifiedTarget]`로 섞임
- `_download_vod` 클라이언트 폴백이 `tv→web_safari→web`(저화질 우선)으로 동작 → 360p 고착
- PO 토큰 `web_embedded`와 실제 `player_client`(`web`/`tv` 등) 불일치 → 0% stall
- terminal failure(비공개/삭제)까지 봇 차단으로 오판해 4단계 전량 헛돌기
- `skip_targets`가 워커→파이프라인→finalizer 연결 누락으로 미집계
- 분석 워커에 `YoutubeDL` Mock 클래스 잔재 → 테스트 환경과 실 배포 환경 괴리
- 쿠키 정책 판정(`_apply_cookie_opts` vs `_has_configured_cookies`) 불일치

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `pipeline/classifier.py` | **신규** — `ContentKind(VOD/CLIP/LIVE_YOUTUBE/LIVE_CHZZK/PLAYLIST/UNKNOWN)`, `StreamCapability(has_video\|audio: bool\|None + could_have_* 방어 메서드)`, `CookiePolicyContext`, `ClassifiedTarget`, `ItemClassifier` 순수 분류 엔진 |
| `pipeline/target_downloader.py` | `_make_ytdl_opts(forced_client=)`, `_download_vod` 품질 우선 체인 `web→web_safari→ios→tv`, terminal fail-fast, PO 토큰 1:1 바인딩(web/web_safari만, ios/tv 미주입), `_classify_item(dict/str/ClassifiedTarget)` 정규화, `_flatten`·`_normalize_single_item`·`expand_targets` 모두 `List[ClassifiedTarget]` 반환, `download_target` 반환값 `True/"skip"/False` 명시 |
| `pipeline/finalizer.py` | `skip_targets` 파라미터 추가, `DONE/WARN/FAIL/ABORT` 상태 세분화, `batch finished (success: N, fail: M, skip: K)` 포맷 |
| `workers/downloader.py` | `item.url` 속성 접근 통일, `skip_targets` 전달, 시스템 skip `"skip"` 반환 시 집계 |
| `workers/analyze_worker.py` | 빈 `YoutubeDL` Mock 클래스 제거, 실 `yt_dlp` import 경로 단순화 |
| `tests/conftest.py` | `pytest_configure` 훅으로 `.pylib` bootstrap 강제, `yt_dlp.__path__` 동기화, `raw_log` flush fixture, `live` fixture 복원 |
| `tests/test_window_initialization.py` | 서브프로세스 `PYTHONPATH=.pylib` 주입 |

#### 설계 원칙

1. **단일 계약(SSOT)**: 파이프라인 전체가 `ClassifiedTarget` 하나만 공유 — `has_video/has_audio=None`(미정) 상태를 거짓말 없이 보존, 하류에서 `could_have_video()` 등으로 안전 질의
2. **품질 우선 폴백**: `auto` 모드일 때 `web(최고화질) → web_safari → ios → tv(최후 안전망)` 순으로만 회전, 명시적 client 설정은 단일 시도
3. **PO 토큰 정합성**: `player_client`와 `po_token=<client>.gvs+TOKEN`을 매 시도에서 동일하게 바인딩, `auto`면 `web_embedded`로 토큰 요청
4. **에러 분류**: terminal failure(`private`/`unavailable`/`terminated`/`copyright`/`members-only`) 즉시 중단, 봇 차단/챌린지/403만 다음 client로
5. **Skip 집계**: 이미지 전용(`image-only`), 인증 필요하지만 쿠키 없음(`age/member gated`), 사용자 skip을 `skip_targets`에 수집 → 최종 요약에 `skip: K` 표시
6. **쿠키 정책 SSOT**: `_apply_cookie_opts`(실제 주입)와 `_has_configured_cookies`(사전 판정)가 **동일한 조건 분기** 공유 — `cookie_file` 모드에서 파일 없으면 양쪽 다 False

#### 검증

- 전체 pytest **239 passed**
- `python -m compileall -q chzzktube` 통과
- `git diff --check` clean
- 실측: 멤버십 전용/연령 제한/삭제 영상 → `DL │ SKIP │ YT │ [age/member gated]` 출력, 최종 요약 `skip` 카운트 포함

---

### 2026-09-18 — v3.6.4 : analysis dead-end fix: EJS JS 런타임(앱 포터블 Node 주입)·쿠키 호환 회전(tv/web_safari, ios 배제)·analysis error 60자 절약·TuiNoticeDialog + 쿠키 흐름 영어 문자열

### 2026-09-13 — v3.4.0 패치 : 분석 상태 머신 회귀 수리 — ENTER 잠금·URL 클리어 크래시

#### 문제 (파이프라인 전수조사 실측)

- **ENTER 잠금**: `controller.spawn_analyzer`가 `state["analyzing"]=True`를 세팅한 뒤 성공/실패 어디에서도 `False`로 되돌리지 않았다(`_abandon_analyzer` 유기 경로에만 존재). `a18639b`(State-Button Matrix)부터 `get_current_app_state`가 `ANALYZING`을 하드 차단하고 `toggle_download`가 `state != "IDLE"`에서 조기 반환 → 분석 완료 직후 입력·ENTER 영구 잠금. `_is_stale_analyze_signal` docstring("분석 상태가 아니면(유기·완료) 모든 큐잉된 시그널 폐기")과도 모순된 누락
- **URL 클리어 크래시**: `on_url_changed`의 클리어 분기가 MVC 이관(94f1ee4)에서 사라진 `_abandon_analyze_worker()`를 호출 — AttributeError로 뒤의 `clear_status_line`/`_discard_analysis_result` 로직 미실행

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `main.py` | `on_analyze_success`/`on_analyze_error`에 `ctrl.state["analyzing"]=False`(stale 검사 통과 직후) / `on_url_changed` 클리어 → `ctrl._abandon_analyzer()` |
| `tests/test_analyze_state.py` | 신규 회귀 테스트 5건 (ENTER 재개·IDLE 복귀·PICKING 비가림·유령 시그널 폐기·URL 클리어) |
| `mirrors/` | main.py 변경 반영 재생성 |

#### 검증

- 전체 pytest 126 passed (신규 5건 포함)
- `python sync_mirrors.py --check` — 변경 0건
- `py_compile` OK · 재현 스크립트로 수정 전 ANALYZING 고정 → 수정 후 IDLE + 다운로드 시작 확인

### 2026-09-13 — v3.4.0 4컬럼 로그 규격 — SPEC/PLATFORM 폐지·SCOPE 통합·메타데이터 태그화

#### 변경

- **TUI 계약**: 메인 로그를 `[HH:MM:SS] STAGE │ STATUS │ SCOPE │ MSG`로 단일화. `PLATFORM`과 `SPEC` 컬럼을 폐지하고 발생지/대상은 `SCOPE`, 해상도·코덱·버전은 MSG 앞 태그로 보존
- **렌더링**: STAGE/STATUS/SCOPE 5자 고정, 진행률은 `PCT → SPEED → GAUGE → MSG`, 빈 MSG에는 말단 구분자를 붙이지 않음
- **구조화 로그**: `LogEvent.scope`를 정식 필드로 고정. `platform`은 하위 호환 별칭, `spec` 전달값은 렌더러에서 MSG 태그로 흡수
- **문서화**: HANDOVER·LOGGING_POLICY·README의 v3.4.0 규격을 현행 소스와 맞추고, §1.1 버전 관리 절차와 §1.2 경로 계약을 추가하며 Python 미러를 재생성

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `log_event.py` | `scope` 정식화·`platform` 호환 별칭·`spec` MSG 태그 계약 |
| `log_console.py` | 4컬럼 고정 폭·진행률 지터 방지·빈 MSG 구분자 제거 |
| `main.py`/`downloader.py`/`media.py` | 5컬럼 포맷·중복 SPEC/SPEED 제거·4컬럼 렌더러 호출 |
| `components.py`/`cookies.py`/`chzzk_api.py`/`finalizer.py`/`live_recorder.py`/`progress_emitter.py`/`update_worker.py` | SCOPE/MSG 태그·4컬럼 이벤트 계약 정합성 수리 |
| `tool_log.py`/`tests/test_tool_log.py` | v3.4.0 검증에 사용된 subprocess 로그 펌프와 회귀 테스트 유지 |
| `HANDOVER.md`/`LOGGING_POLICY.md`/`README.md` | v3.4.0 4컬럼 규격 문서화 |
| `mirrors/` | 변경 Python 소스와 전체 코드 합본 재생성 |

#### 검증

- 전체 Python `compileall` 통과
- `python sync_mirrors.py --check` — 모든 지정 미러 최신 상태
- 관련 로그/파이프라인 회귀 테스트 및 전체 pytest 스위트 통과
- `git diff --check` 통과

### 2026-09-12 — v3.3.1 계층 모숭 정리 — L0 순수화·좀비 제거·Qt 스레드 경계 분리

#### 문제 (5계층 전수조사 실측)

- **L0 계층 사칭**: po_client가 "stdlib only L0" 주장과 달리 `server_ping`에서 pot_server lazy import(락 파일 PID 염탐) — pot_server는 최상단에서 po_client 역참조하는 상호 순환. 게다가 `import os` 누락으로 PID 검증이 `except Exception: pass`에 삼켜져 NameError로 무력화
- **L1 이중 계약**: `WorkerContext(worker_context.py)` — DownloadContext와 동일 목적, 런타임 사용 0건 죽은 코드
- **L2 시한폭탄**: live_recorder에 `prepare_live_paths` 부재(`_lr.prepare_live_paths` AttributeError), `worker.handle_stream_finish`/`worker.log_success_info` 인스턴스 메서드 착각 호출 — 라이브 진입·종료 즉시 크래시
- **L3 Qt 스레드 위반**: raw_log dispatcher(데몬 스레드)가 `_render_concise`/`_mirror_event_full`을 직접 호출 — QTextEdit 배경 스레드 조작(세그폴트 위험), main 구주석은 "QueuedConnection 경유 GUI 스레드 실행" 주장과 모순
- **L4 좀비 인터페이스**: `pot_provider.POTProviderWorker` — POTManager._POTWorker와 중복, 런타임 사용 0건. `_spawn_existing` 이중 호출로 서버 2회 기동 시도
- **기동 게이트**: `pot_finished` msg에 사람용 상세("prewarm staged")를 담아 `report_pot` 정확 일치와 불일치 → **런타임에서 READY가 절대 열리지 않음**. 기존 서버 응답 시 `_pending_download` 영구 큐잉

#### 해결

- **L0**: po_client — 역참조 완전 철거, 순수 HTTP /ping만 판정(TCP 성공+200=이벤트 루프 생존 증거). 좀비 락 회수는 pot_server 기동 시 본연 책임
- **L1**: worker_context.py 삭제 + sync_mirrors 대상 제거
- **L2**: `prepare_live_paths` 모듈 함수 구현, `handle_stream_finish(worker,…)`/`log_success_info(worker,…)` 모듈 함수 계약 교정, `_lr` 자기 참조 별칭 제거, target_downloader `ctx.log_success_info` → `_pe.log_success_info(ctx, real)`
- **L3**: main `_GuiLogBridge(QObject)` + QueuedConnection — raw_log 순수 파이썬 유지(109 헤드리스 테스트 무수정), GUI 슬롯은 메인 스레드에서만 실행. 프로브로 스레드 경계 실증(워커 emit → pre processEvents 0 → post 2, 슬롯 전부 MainThread)
- **L4**: POTProviderWorker 클래스 제거(177→76행 facade), `_spawn_existing` 단일 호출 원자화
- **게이트**: `pot_finished` msg를 상태 토큰("staged"/"ready"/"failed")으로, `StartupState.pot_ready` 플래그, `use_existing()` 신설, `_on_pot_finished`의 `is_ready()` 재확인 후 `_pending_download` 회수

#### 모듈 변경

| 모듈 | 변경 |
| ------ | ------ |
| `po_client.py` | server_ping 순수 HTTP화(91행) — 역참조 0·import os 제거·상수 보존 |
| `live_recorder.py` | prepare_live_paths 신설 + 모듈 함수 계약 3곳 수리 + `_lr` 별칭 제거 (229행) |
| `target_downloader.py` | `ctx.log_success_info` → `_pe.log_success_info(ctx, real)` 1곳 |
| `pot_provider.py` | POTProviderWorker 제거 — 재수출 facade 단독 (177→76행) |
| `worker_context.py` | 삭제 (git rm) + mirrors 목록 제거 |
| `main.py` | `_GuiLogBridge(QObject)` 신설 + QueuedConnection 구독 전환 (1366행) |
| `pot_manager.py` | pot_finished 토큰 발행 + use_existing + is_ready/use_existing 계약 (247행) |
| `startup_coordinator.py` | report_pot 상태 토큰 판정 + 죽은 `_stage_complete` 제거 |
| `startup_state.py` | pot_ready 플래그 + can_emit_ready 갱신 |
| `raw_log.py` | _record_overflow 요약 이벤트 + flush queue.join (bounded queue) |
| `yt_logger_bridge.py` | \r 캐리지 조립 버퍼(이월·최신 스냅샷) + 2Hz 스로틀 |
| `tests/` | test_live_recorder 신규 5건, overflow 타이밍 레이스 제거, 좀비 테스트 정리 |

#### 검증

- py_compile 전체 + **pytest 111 passed** (전체 스위트) + `git diff --check` 클린
- 브리지 스레드 경계 프로브: 워커 emit → pre processEvents 0 / post 2 / 슬롯 전부 MainThread
- facade 재수출 무결성 실측(node_exe/pot_readiness/_spawn_existing/ensure_node_server 등), `POTProviderWorker` 부재 확인

### 2026-09-12 — v3.3.0 로그 버스 단일화 — raw 단일 경로·플래그 라우팅·레거시 제거

| 모듈 | 변경 |
| ------ | ------ |
| `config.py` | `_APP_VERSION` v3.2.1 → v3.3.0 (minor 점프 — 아키텍처 재편. semver-lite `y` 릴리즈) |
| `raw_log.py` | `raw(tag, msg, is_status, is_error, to_tui)` 단일 진입 확정 — 문자열→LogEvent 정규화(`rendered=True`), history 내부 1회 적재(`level=ERROR↔INFO`) |
| `main.py` | 버스 구독 2점(`subscribe_concise/full`) · `_render_concise` 컬럼화+`no_wrap=True` · `append_concise_log`=bus shim(호출부 20곳 무수정) · `append_full_log` 제거 · 분석 성공 `format_log_line` 직접 호출→`raw("anal", LogEvent)` · 직접 `log_history.log` 3곳 bus reroute |
| `log_console.py` | `append(…, no_wrap)`→`_buffer{…, no_wrap}`→`_insert_clamped`→`_flow_lines(raw, no_wrap)` 플래그 체인 · `is_tui_line` 렌더 퇴출(호환 shim 강등) |
| `chzzk_api.py`/`cookies.py`/`media.py` | 직접 `log_history.log` 7곳 → `raw_log.raw(…, to_tui=False)` (F12+history 전용) |
| `log_bus.py` | 삭제(`git rm`) — `import log_bus` 참조 0건 확인 |
| `sync_mirrors.py` | 미러 출력처 루트 `*.md` → `mirrors/*.md` 이전 + `mirrors/chzzktube_codebase.md` 합본 번들 신규 · `fix_target`/`log_event`/`worker_context` 대상 추가(→ `fix_target`은 일회용 스크립트 정리로同日 제거, 39개 확정) |
| `README.md` | 주의사항 로그 서술 현행 계약으로 교체 (단일 진입·전량·`to_tui` 팬아웃) |
| `CHANGELOG.md` | v3.3.0 엔트리 5 bullets 추가 |
| `HANDOVER.md` | 머리글 v3.3.0 · §3 40개 모듈 실측표 · §4 v3.3.0 시그널 계약 신설(구 블록 `<details>` 보존) · §5 불변식 11~15 편입 · 본 §9 v3.3.0 행 |
| `tests/test_log_console.py` | `TestFlowLinesNoWrapFlag` 6건 신규 (no_wrap passthrough·트리 유지·plain wrap·shim 구조판정·기본값 wrap) |
| `tests/test_coordinator.py` | 죽은 `append_full_log` Mock 제거 |

#### 검증

- ✅ py_compile 전체 OK
- ✅ pytest 86 passed (전체) — v3.3.0 계약 불일치 테스트 7건 수리 포함:
  `TestEmitDl`/`TestEmitErr`/`test_context_passed_to_pipeline`은 `emit_dl`/`emit_err`가 `str`이 아닌 `LogEvent`를 반환하므로 `_rendered()`(`format_log_line_for_event`) 경유로 전환,
  `test_raw_bus_fanout`은 폐기된 병렬-분리 계약(`full_only` kwarg) 대신 포함관계 계약(to_tui 1비트)으로 전면 교체.
  원인: `0cf6b51` v3.3.0 리팩토링이 코드 계약만 바꾸고 테스트를 안 고친 채 머지됨.
- 행위 변화 1건: 미리 포맷된 LogEvent 문자열(pick 메뉴 등)은 wrap 대신 한 줄 유지 + `_render_clamp` `…` 절단. bare 문자열은 기존대로 wrap

### 2026-09-09 — pot_provider SRP 3-웨이 분리 + dataclass 컨텍스트 추출 + 통합 테스트 + CI

| 모듈 | 변경 |
| ------ | ------ |
| `po_client.py` | **신규 L0 leaf** — PO Token HTTP 클라이언트 (`fetch_po_token`/`extract_video_id`/`probe_server`) |
| `node_provider.py` | **신규 L0 leaf** — Node.js 런타임 수급 (`ensure_node_runtime`/`node_exe`/`npm_exe`) |
| `pot_server.py` | **신규** — bgutil 서버 빌드/기동 (`ensure_node_server`/`built_server_js`/`_spawn_node_server`) |
| `pot_provider.py` | **facade** — 3개 모듈 재수출 + `POTProviderWorker(QThread)` 유지 (935→230라인) |
| `dl_context.py` | **신규** — `DownloadContext` dataclass로 파이프라인 계약 명시화 |
| `analyze_worker.py` | **신규** — AnalyzeWorker(QThread) 분리 (path 분리) |
| `update_worker.py` | **신규** — UpdateWorker + `_RAW_VERSION_CMDS` 분리 |
| `yt_logger_bridge.py` | **신규** — 공용 YtLoggerBridge 어댑터 분리 |
| `downloader.py` | DownloadWorker만 유지, 미사용 임포트 제거 |
| `dialogs.py` | UpdateWorker 블록 제거 (846→686줄) |
| `target_downloader.py` | 오류 사유 영문 1-3단어 태그화 |
| `progress_emitter.py` | emit_dl/emit_err 재수출 단일화 |
| `log_console.py` | emit_dl/emit_err 단일 출처 추가 |
| `HANDOVER.md` | §3 아키텍처 34개 모듈 실측 최신화, §5 시그널 계약 갱신, §3.5 포맷 표준 추가 |
| `tests/test_download_pipeline.py` | **신규 12개 테스트** — ctx 흐름/포맷/facade 검증 |
| `.github/workflows/ci.yml` | **신규 CI** — push/PR 시 pytest 자동 실행 |

#### 검증

- ✅ py_compile 34개 모듈 OK
- ✅ pytest 68 passed (56 기존 + 12 신규)
- ✅ 런타임 READY 1건 유지 (3회 연속)
- ✅ 계층 역전 0: client_opts/updater → po_client 직접 참조

### 2026-09-07 — DEPS 로그 2분기 원문화 + 실행체 통일 + Nightly 채널 활성화

| 모듈 | 변경 |
|------|------|
| `dialogs.py` | UpdateWorker 시그널 계약 정리 — line=(msg,is_status,is_error), **full=(raw,is_status)**. _do_check F12 재편: deps[] 요약 제거, 실제 CLI 원문($ yt-dlp --version → 2026.08.19)만 적재. _provision_cb TUI 미러 제거 → 마지막 메시지부 raw(is_status 전달). **VerboseLogWindow.append is_status — F12 갱신형(마지막 줄 덮어쓰기)**. channel/check_updates 파라미터 신설 |
| `main.py` | full 수신 append_full_log/is_status →_mirror_full_log(진행률은 버퍼 미적재, F12 열려있으면 마지막 줄 갱신). UpdateWorker 생성에 channel=cfg[update_channel], check_updates=cfg[auto_update_check] 전달. **_on_auto_upgrade_done에서 _startup_completed=True** — 기존엔 POT 종료시에만 세팅돼 자동갱신 후 15초 폴백까지 입력 잠금 |

| `updater.py` | **check_deps nightly 인지** — yt-dlp-nightly 는 dist 명이 달라 im.version(yt-dlp) 실패 → nightly 설치물 폴백 표기(2026.9.x (nightly)). outdated_packages(channel) **다운그레이드 감지** — stable 채널+nightly 잔존 → 강제 stale, stale 튜플 pypi_name 고정으로 upgrade_packages None 언팩 방지. cli_raw/_cli_base/_cli_env/npm_exe 신설 — 셸에서 친 것과 동일한 CLI 원문 캡처._ffmpeg_version Windows creationflags |
| `pot_provider.py` |_note 의 tui_to_raw F12 미러 2곳 제거 — F12 는 pot 실제 CLI 원문(tsc/npm)만. npm_exe 신설(node 런타임 옆 npm 스크립트) |
| `log_console.py` | tui_to_raw 제거(미사용 정리). append 진행률 갱신형 계약 주석 명시(한 행=한 정보) |
| `progress_emitter.py` / `live_recorder.py` | DL/LIVE 틱 is_status=True — 매 틱 새 줄 위반 수리(§6 In-Place) |
| `components.py` | **bundled_npm_ok 크로스플랫폼** — macOS/Linux tarball(bin/../lib/node_modules/npm) 검사 추가. Windows 전용 경로만 봐서 정상 npm을 broken 오판 → **매 시작 재다운로드 루프**였던 근본 원인 수리 |
| `config.py` | update_channel / auto_update_check 기본값 |
| `HANDOVER.md` | §8.4 빌드 시 해야 할 일(OS별 체크리스트) 신설, §8.2 버전 확인 2분기 구조 반영 |
| 검증 | py_compile 6모듈 · smoke PASS · UpdateWorker 시뮬(stale 없음→간결 침묵) · F12 갱신형 실측(40%→80% 한 줄) · outdated_packages 4시나리오(nightly 설치 판정/stable 다운그레이드/nightly 업그레이드/최신 무표기) · mirrors sync |

### 2026-09-07 — DEPS 자동 수급 완전 통합 + 비표준 status 일괄 제거

| 항목 | 변경 |
| ------ | ------ |
| `§5 0번` | **표준 status 규칙 신설**: `OK / READY / RUN / DONE / ABORT / FAIL / END / SKIP / WARN` 허용, `MISSING` / `?` 금지. msg falsy 시 세로줄 누락 경고. DEPS 실패 → `FAIL` + msg 명시. |
| `§8.2` | **Dev/Frozen 완전 통합**: frozen 분기 제거. `UpdateWorker`가 모든 deps(PyPI + ffmpeg + node) 처리. Dev = Frozen 디버깅 가능. |
| `updater.py` | `check_deps()`: `"MISSING"` → `FAIL`, `"?"` → `FAIL`, `None` → `"not found"`. docstring에서 비표준 status 표기 제거. `outdated_packages()`: `"?"` → `"unknown"`. |
| `main.py` | frozen 분기 제거(`sys.frozen` → `_start_pot_provider()` only). `UpdateWorker(upgrade=True)`이 항상 실행. |
| `dialogs.py` | `_do_upgrade()` 확장: PyPI(yt-dlp/streamlink) + `components.ensure_ffmpeg()` + `pot_provider.ensure_node_runtime()`. 3단계 자동 수급. |
| `dialogs.md` | 동기화. |
| 검증 | py_compile OK — main.py / dialogs.py / updater.py |

### 2026-09-06 — HANDOVER 최신화 (아키텍처·환경·데이터 구조 실측 반영)

| 항목 | 변경 |
| ------ | ------ |
| §1 개요 | macOS/Windows/Linux 정정, 스택에 Node.js(PO Token) 추가 |
| §2 실행환경 | bgutil-ytdlp-pot-provider 행 제거(의존성 퇴출 반영), 콘솔 폰트 D2Coding→CascadiaMono 정정(레거시 잔재 명기), pyinstaller build 그룹·log_history·smoke_test 행 추가 |
| §3 아키텍처 | 모듈 라인 수 실측 갱신(main 1042 · downloader 451 등), 인프라 모듈 표 추가(pot_provider/components/log_history/smoke_test/sync_mirrors) |
| §4 데이터 | default_config 23키, 데드 키 10종 명기, 시그널 계약 실제 서명·result_ready 형상 반영 |
| §5·§6 | **emit 위치 인자 계약**·**extractor_args setdefault 병합**·**경량/무거운 경로 분리** 불변식 8~10 추가 + TUI 규격 우회·분석 결과 direct 신뢰 금지 항목 추가 |

### 2026-09-06 — URL 분석 스톨 해소(경량 분석) + emit 키워드 TypeError 광역 수리 + 분석 요약 표시

| 모듈 | 변경 |
| ------ | ------ |
| `client_opts.py` | `_apply_light_analysis_opts()` 신설 — `youtube:skip=[hls,dash]`로 매니페스트 열거 생략. "Downloading m3u8 information" 단계(googlevideo 셔드 스로틀에서 영구 멈춤)를 원천 차단 |
| `downloader.py` | `AnalyzeWorker._extract_youtube`에 경량 분석 적용 — 분석은 플레이어 응답의 직접 URL 포맷(v/a 개수·메타)만 취하고 무거운 우회(클라이언트 폴백·PO 토큰·매니페스트 재열거)는 다운로드 전용으로 분리 |
| `target_downloader.py` | `_flatten`/`_is_youtube_live_url`에도 경량 분석 적용 (라이브 감지는 `is_live` 플래그 기반이라 영향 없음). `expand_targets` emit 키워드 인자 TypeError 수리 |
| `main.py` | `stop_analysis_anim`의 미정의 `formatted_url` **NameError 수리** (치명: 분석 성공 시마다 크래시) → `last_content_block_text()` 실측 텍스트로 대체. 분석 완료 로그에 채널명·제목 요약(`_format_analysis_summary`) 추가 |
| `finalizer.py` | `log_concise.emit(... is_status=..., is_error=...)` 키워드 인자 TypeError 3곳 → 위치 인자. **미수리 시 다운로드 완료/취소마다 finished_all 미발신 → running 영구 잔류로 UI 잠금** |
| `live_recorder.py` / `progress_emitter.py` | 동일 emit 키워드 인자 TypeError 9곳 위치 인자로 수리 |
| 검증 | py_compile 0 · smoke PASS · 오프스크린에서 분석 완료 로그/철회 가드 일치/cancel→finished_all 실측 · 셸 재현(URL 1.6s 완주, m3u8 단계 미진입) |

### 2026-09-06 — PACKAGES 언패킹 불일치 치명적 버그 수리

| 모듈 | 변경 |
| ------ | ------ |
| `dialogs.py` | `UpdateWorker._do_check()`의 `for label, pypi_name in updater.PACKAGES` → `for label, pypi_name, _ in updater.PACKAGES` 수리. **원인: `updater.PACKAGES`가 3튜플(label, pypi_name, pypi_nightly)로 변경되었으나 언패킹 코드가 2튜플 그대로였음 → `ValueError: too many values to unpack`으로 앱 시작 시 UpdateWorker 크래시 → "Error calling Python override of QThread::run()"** |
| `dialogs.md` | 문서 동기화 |
| 검증 | thread_error.log 미생성 확인, ast.parse 구문 검사 통과 |

### 2026-09-06 — DEPS 체크 누락 3건 수리 (ffmpeg/node/potserver) + Dev/포터블 통합

| 모듈 | 변경 |
| ------ | ------ |
| `updater.py` | `check_deps()` 신설 — yt-dlp/streamlink(PyPI) + ffmpeg/node(`shutil.which`) + pot(`server_ping`)를 단일 리스트로 반환. `upgrade_packages()` Dev/Frozen 통합 — Dev에서도 `pip` 대신 직접 다운로드 경로 사용 (디버깅 일관성, 포터블 빌드와 동일 코드 경로) |
| `pot_provider.py` | `server_ping()` 신설 — `http://127.0.0.1:4416/ping` HTTP 핑 체크 |
| `dialogs.py` | `UpdateWorker._do_check()` 단순화 — `updater.check_deps()` 결과만 emit, outdated 검출은 `outdated_packages()` 위임 |
| 미러 | `sync_mirrors.py` 일괄 갱신 (5건) |
| 검증 | ast.parse 통과 — dialogs/updater/pot_provider |

### 2026-09-07 — DEPS 로그 표시 지연 수리 (체크 시간 9~15초 → 3~5초)

| 모듈 | 변경 |
| ------ | ------ |
| `updater.py` | `latest_version()` 타임아웃 2초→1.5초, ThreadPoolExecutor 버퍼 1초→0.5초로 단축. PyPI JSON API는 충분히 빠르므로 1.5초면 충분. DNS hang 방어(레벨)는 유지. |
| `pot_provider.py` | `server_ping()` 타임아웃 3초→1초로 단축. PO 서버는 로컬(127.0.0.1)이므로 1초면 충분. |
| 효과 | DEPS 로그 5개 항목 (ytdlp, streamlink, ffmpeg, node, pot) emit 시간 단축: 기존 직렬 합산 9~15초 → 수정 후 3~5초. 사용자가 보고한 "ready 후 10초 지연" 원인. |
| 검증 | ast.parse 통과 — updater/pot_provider |

### 2026-09-07 — 분석 스레드(HANG) 타임아웃 가드: QTimer watchdog

| 모듈 | 변경 |
|------|------|
| `downloader.py` | **AnalyzeWorker 분석 타임아웃 가드 추가** — yt-dlp가 `Downloading visionos player API JSON` 단계에서 영구 HANG 시 GUI 전체가 멈지는 문제 근본 예방. `_ANALYSIS_TIMEOUT_MS = 45000` 상수 + `QTimer`(single-shot, main thread event loop 기반) + `_on_analysis_timeout()` 핸들러. `run()` 시작 시 `start()`, 내부 `try/finally`에서 `stop()`. 타임아웃 시 `self.terminate()` + `error_occurred.emit("Analysis timed out after 45s.")` |

**설계 의도**: QTimer는 `__init__` 시점(main thread)에서 생성되므로 main thread event loop에 affinity를 가짐. `run()`은 worker thread에서 동기 실행되지만, main thread GUI loop가 살아 있으므로 45초 후 `timeout` 시그널이 정상 발화 → `QThread.terminate()`로 강제 종료. `finally`에서 `QTimer.stop()`은 thread-safe. `_abandon_analyzer()`는 Zombie Pattern(`disconnect` + `finished.connect(reap)`) → `wait()` 호출 없음으로 GIL deadlock 회피 |

### 2026-09-06 — DEPS/POT/분석 스톨 3연쇄 수리 + 구 getpot 플러그인 퇴출

| 모듈 | 변경 |
| ------ | ------ |
| `components.py` | 누락된 `_exe_suffix()` 정의 복구 — ffmpeg 검색 NameError 수리 |
| `pot_provider.py` | tsc 실행 전 산출물(build/main.js) 부재 + `tsconfig.tsbuildinfo` 잔존 시 캐시 삭제 — incremental emit 스킵(exit 0 무산출) 함정 수리 |
| `downloader.py` | **yt-dlp 외부 플러그인 전면 차단**(`yt_dlp.plugins.plugin_dirs.value = []`) — 구 getpot bgutil 플러그인 기생 제거. DownloadWorker 예외 emit 키워드 인자 TypeError 수리 |
| `target_downloader.py` | `worker.hook` AttributeError → `functools.partial(_pe.hook, worker)`. 누락 `_pe` import 추가. `_make_ytdl_opts`에 `url` 미전달 NameError 수리. `_emit_error_log` emit 키워드 인자 수리 |
| `main.py` | closeEvent의 `ctrl.worker` → `ctrl.worker_dl` (매 종료 시 AttributeError). START 버튼의 "analyzing..." 오표기 → "downloading..." |
| `smoke_test.py` | 리다이렉트 시 cp949 UnicodeEncodeError 방지 — stdout/stderr UTF-8 강제 |
| `pyproject.toml` / `uv.lock` | `bgutil-ytdlp-pot-provider==1.3.2` 의존성 제거 (`uv remove`) — 자체 Node PO 서버로 완전 이전 완수. %APPDATA% getpot 플러그인 잔재 삭제 |
| 검증 | 실측: 분석 3.6s (v_list=25, maxh=2160), 서버 스폰 → /ping 200, py_compile 0, smoke PASS |

### 2026-09-05 — 퍼사드 + 전략 패턴 리팩토링

| 모듈 | 변경 |
| ------ | ------ |
| `components.py` | `ensure_ffmpeg()` 퍼사드 + `_exe_suffix()`/`_ensure_ffmpeg_by_platform()` 전략 패턴 |
| `downloader.py` | Thin Wrapper 15개 삭제 → `run()`에서 직접 모듈 함수 호출. `_reset_loop_state()` 통합 |
| `target_downloader.py` | 예외 처리 5개 유형 세분화. `_emit_error_log()` 헬퍼 추가 |
| `live_recorder.py` | Thin wrapper 참조 → 직접 모듈 함수 호출 |
| `controller.py` | `on_download_finished()` 추가 (View → Controller 상태 로직 이관) |
| `.gitattributes` | EOL 정규화 (Python/Markdown → LF, 배치 → CRLF) |

| `sync_mirrors.py` | `startup_coordinator` 모듈 추가 |

### 2026-09-08 — PyQt6/PySide6 정리 + StartupCoordinator + 로깅 표준화

#### 문제

- PyQt6가 함께 설치되어 있어 Qt 심볼 충돌 발생 (`/objc[...]: Symbol not found: __ZN14QObjectPrivateC2E...`)
- READY 로그가 콘솔에 표시되지 않음 — 근본 원인 3중 버그:
  1. `UpdateWorker.check_done = Signal(list)`를 Coordinator `report_deps(ok, msg)`에 직결 → **시그니처 불일치로 stale→upgrade 기동 체인 사망** → `upgrade` 단계가 영원히 미완료 → READY 게이트 통과 불가
  2. `_on_update_check_done` not-stale 분기에 결론 라인(`deps ok`) 출력 누락
  3. `threading.Lock`을 `report_*` → `_try_emit_ready` 경로에서 재획득 → **deadlock** (RLock으로 수리)
- 로깅 포맷 불일치 → 8칼럼 → 5칼럼 통합 필요

#### 해결

| 모듈 | 변경 |
| ------ | ------ |
| **의존성** | PyQt6/PyQt6-Qt6/PyQt6_sip 제거 → PySide6 단일화 |
| `startup_coordinator.py` | **신규 생성** — 시작 시퀀스 완료 추적 전용 조정자. `report_deps/report_upgrade/report_pot/report_ready` 게이트 + `_ready_emitted` 1회 발산 + `RLock` 재진입. DEPS 5줄·결론 라인은 기존 경로(`_component_line`/`_on_update_check_done`)가 담당하므로 **이중 출력 금지** (플래그만 세팅), 히스토리는 `append_concise_log` 위임 |
| `main.py` | `check_done` → `_on_update_check_done` 복원(결론 라인 출력 + upgrade 워커 기동 + `report_deps` 보고). `upgrade_done` → `report_upgrade`. `_force_unlock_input` → `report_ready` 위임. 죽은 코드 `_on_auto_upgrade_done`/`_on_pot_provider_finished` 제거 |
| `log_console.py` | `format_log_line()`: `SPEED │ PCT │ BAR` → `MSG` 통합 (고정 5칼럼 구조) |
| `progress_emitter.py` | 다운로드 진행 틱에서 제목 제거 (ANAL 단계에 이미 표시됨) |
| `sync_mirrors.py` | `startup_coordinator` MIRROR_MODULES 추가 |
| `HANDOVER.md` | 당시 로그 표준 문서화 (STAGE·STATUS·PLATFORM·SPEC·MSG 5컬럼; v3.4.0에서 4컬럼으로 개정) |

#### 시그널 교통 정리 (최종 계약)

```text
UpdateWorker.check_done(list) ──> _on_update_check_done  (결론 라인 + upgrade 기동 + report_deps)
UpdateWorker.upgrade_done(bool,str) ──> Coordinator.report_upgrade (변화 시 결론 1줄)
POTProviderWorker.finished ──> Coordinator.report_pot (플래그만)
QTimer 15s ──> _force_unlock_input ──> Coordinator.report_ready (강제)
Coordinator: deps+upgrade(+pot if started) 완료 → READY 1회 + separator + 입력 개방
```

#### 검증

- ✅ 단위 시퀀스 3종 (변화없음/변화있음/중복방지) ALL PASS
- ✅ Smoke test PASS
- ✅ 런타임 실측: DEPS 5줄 → `deps ok` 결론 → `SYS │ READY │ SYS │ - │ ready` **정확히 1건**
- ✅ READY 로그: `[HH:MM:SS] SYS │ READY │ SYS │ - │ ready`

### 2026-09-09 — 구조적 트레이드오프 5건 수술 + 모듈 분리

#### 문제

- 계층 역전: `client_opts`(L0)·`updater`(L0)가 `pot_provider`(L1 worker)를 역참조
- 다운로더 팩토리: `downloader.py`가 3개 클래스(YtLoggerBridge/AnalyzeWorker/DownloadWorker)를 500줄에 담음
- dialogs.py 응집도 낮음: UpdateWorker(QThread) + 대화상자 3종 동거
- worker grab-bag: 추출 파이프라인 함수들이 `worker` 덩어리 객체를 첫 인자로 받음
- MSG 규격 위반: target_downloader 오류 사유가 한국어 서술형

#### 해결

| 모듈 | 변경 |
| ------ | ------ |
| `po_client.py` | **신규 생성** — PO Token 서버 HTTP 클라이언트 L0 leaf. `server_ping/probe_server/fetch_po_token/extract_video_id/DEFAULT_HOST/POT` 이동. pot_provider는 재수출(내부호환), `client_opts/updater/target_downloader`는 po_client 직접 참조 |
| `analyze_worker.py` | **신규 생성** — AnalyzeWorker 분리. controller 배선 변경 |
| `yt_logger_bridge.py` | **신규 생성** — YtLoggerBridge 공용 어댑터 분리 (Analyze/Download 공유) |
| `downloader.py` | DownloadWorker만 유지, 미사용 임포트(`import live_recorder as _lr`) 제거 |
| `update_worker.py` | **신규 생성** — UpdateWorker + `_RAW_VERSION_CMDS` 분리. main 배선 변경 |
| `dialogs.py` | UpdateWorker 블록 제거 (846줄 → 686줄) |
| `target_downloader.py` | 오류 사유 전건 영문 1-3단어 태그화 (`age/bot restricted`, `format missing` 등) |
| `sync_mirrors.py` | 신규 4모듈 MIRROR_MODULES 추가 (총 34개) |

#### 검증

- ✅ py_compile 전체 OK, smoke PASS, 런타임 READY 1건 유지
- ✅ 계층 역전 해소: client_opts/updater/target_downloader → po_client(L0) 직접 참조
- ✅ 다운로더 팩토리 분리: 3-way 독립 모듈

#### 남은 트레이드오프

- **worker grab-bag (D)**: ✅ dataclass 컨텍스트 추출 완료 — `dl_context.py`의 `DownloadContext` dataclass로 파이프라인 계약 명시화. `DownloadWorker.extract()`에서 컨텍스트 생성, 파이프라인 모듈(`target_downloader`, `progress_emitter`, `finalizer`)은 `ctx`만 받음. 타입 힌트로 IDE 지원·정적 검증 가능.

- **pot_provider SRP 분리**: ✅ 3-웨이 분리 완료
  - `node_provider.py` (Node.js 런타임 수급 — node_exe/npm_exe/node_ok/ensure_node_runtime)
  - `pot_server.py` (bgutil 서버 빌드/기동 — ensure_node_server/_spawn_existing/built_server_js)
  - `po_client.py` (PO Token HTTP 클라이언트 — L0 leaf, 이미 분리 완료)
  - `pot_provider.py`는 3개 모듈을 재수출하는 facade + `POTProviderWorker(QThread)` 유지
  - `ensure_node_runtime`이 `pot_server._download_with_progress`에 순환 참조 없이 접근하도록 함수 레벨 import 사용

- **통합 테스트 추가**: ✅ `tests/test_download_pipeline.py` 신규 (12개 테스트)
  - `TestDownloadContext`: dataclass 기본 속성·오류 수집 검증
  - `TestEmitDl`/`emit_err`: 포맷 규격 검증
  - `TestPotProviderFacade`: 재수출 검증 (node_provider/pot_server/po_client)
  - `TestContextPipelineFlow`: ctx가 파이프라인 함수에 흐르는 흐름 검증

### 2026-09-09 — 구조적 트레이드오프 5건 수술 + 모듈 분리 + dataclass 컨텍스트 추출

#### 문제

- 계층 역전: `client_opts`(L0)·`updater`(L0)가 `pot_provider`(L1 worker)를 역참조
- 다운로더 팩토리: `downloader.py`가 3개 클래스(YtLoggerBridge/AnalyzeWorker/DownloadWorker)를 500줄에 담음
- dialogs.py 응집도 낮음: UpdateWorker(QThread) + 대화상자 3종 동거
- worker grab-bag: 추출 파이프라인 함수들이 `worker` 덩어리 객체를 첫 인자로 받음
- MSG 규격 위반: target_downloader 오류 사유가 한국어 서술형

#### 해결

| 모듈 | 변경 |
| ------ | ------ |
| `dl_context.py` | **신규 생성** — `DownloadContext` dataclass로 파이프라인 계약 명시화. `DownloadWorker.extract()`에서 컨텍스트 생성, 파이프라인 모듈은 `ctx`만 받음. |
| `po_client.py` | **신규 생성** — PO Token 서버 HTTP 클라이언트 L0 leaf. `server_ping/probe_server/fetch_po_token/extract_video_id/DEFAULT_HOST/PORT` 이동. pot_provider는 재수출(내부호환), `client_opts/updater/target_downloader`는 po_client 직접 참조 |
| `analyze_worker.py` | **신규 생성** — AnalyzeWorker 분리. controller 배선 변경 |
| `yt_logger_bridge.py` | **신규 생성** — YtLoggerBridge 공용 어댑터 분리 (Analyze/Download 공유) |
| `downloader.py` | DownloadWorker만 유지, 미사용 임포트(`import live_recorder as _lr`) 제거 |
| `update_worker.py` | **신규 생성** — UpdateWorker + `_RAW_VERSION_CMDS` 분리. main 배선 변경 |
| `dialogs.py` | UpdateWorker 블록 제거 (846줄 → 686줄) |
| `target_downloader.py` | 오류 사유 전건 영문 1-3단어 태그화 (`age/bot restricted`, `format missing` 등) |
| `sync_mirrors.py` | 신규 4모듈 MIRROR_MODULES 추가 (총 34개) |

#### 검증

- ✅ py_compile 34개 모듈 OK, smoke PASS, 런타임 READY 1건 유지
- ✅ 계층 역전 해소: client_opts/updater/target_downloader → po_client(L0) 직접 참조
- ✅ 다운로더 팩토리 분리: 3-way 독립 모듈
- ✅ dataclass 컨텍스트로 파이프라인 계약 명시화
- ✅ pot_provider SRP 3-웨이 분리 + facade 재수출 검증
- ✅ pytest 68 passed (56 existing + 12 new integration tests)

#### 남은 과제

| 모듈 | 변경 |
|------|------|
| `target_downloader.py` | `_is_youtube_live_url()` 경량 프리체크 도입 |

### 2026-09-04 — MVC 4계층 완성 + Node.js 외부 참조

| 모듈 | 변경 |
| ------ | ------ |
| `controller.py` | `DownloadController` → `MediaController(QObject)`. `spawn_analyzer()` 추가 |
| `main.py` | AnalyzeWorker 직접 관리 제거 → Controller 시그널 포워딩 |
| `pot_provider.py` | Node.js 22 번들 → 외부 참조 전환 |
| `components.py` | `_ensure_ffmpeg_linux()` 신설 |

### 2026-09-03 — TUI 레이아웃 + 로그 미니멀화 + 유령 로그 수리

| 모듈 | 변경 |
| ------ | ------ |
| `theme.py` | Cascadia Mono 11px 통일, Flat 레이아웃 |
| `progress_emitter.py` | MSG 영어 1-3단어로 축소 |
| `main.py` | `_is_stale_analyze_signal()` 신설. 디바운스 500ms→900ms |
| `log_console.py` | `is_tui_line()` 개선 (SPEC/SPEED 분리 인식) |

### 2026-09-02 — PO Token 서버 번들 + 0% 스톨 픽스

| 모듈 | 변경 |
|------|------|
| `pot_provider.py` | PO Token 서버 번들, `ensure_node_runtime()` 개선 |
| `client_opts.py` | `_apply_pot_opts()` 추가, `throttledratelimit` 100KB/s |

### 2026-09-10 — F12 중복 제거·raw 로그 버스·POT stale 감지 + 자동 리프레시

#### 문제

- F12 raw 로그에 POT readiness 로그 2중 출력 — `check_deps` 내 자체 판정 + 프리웜 별도 `pot_readiness(log_func)` 중복 호출
- `pot_provider._note/_dbg`가 `self.log_full.emit` 직접 호출 → raw 버스 구독과 이중 적재. "모든 동작은 raw 스택에 쌓여야 한다"는 원칙이 흐트러짐
- POT DEPS가 liveness(`server_ping`)만 판정 → 미기공 정상(lazy standby)이 `FAIL not running`으로 오해석
- 프리웜이 stale 빌드를 감지해도 자동 리프레시 없이 방치 → lazy가 "언제든 작동 가능한 준비 상태"를 유지하지 못함

#### 해결

| 모듈 | 변경 |
| ------ | ------ |
| `raw_log.py` | **신규 생성** — raw(tag, msg) 단일 진입 → concise(메인 TUI)/full(F12)/history 3채널 팬아웃. 구독 전 호출도 history 적재(유실 방지). TUI 컬럼 라인은 화면에도, 나머지는 F12/history 전용 |
| `pot_server.py(🤖 touched)` | `pot_readiness(log_func, check_stale=False, want_refresh=False)` 확장 — `latest_server_ver(timeout=3)` GitHub API로 로컬 `.version` vs 최신 태그 비교, stale 시 `False/stale` 표기. `want_refresh=True`면 "작동 가능한 준비됨"으로 간주 (reason에 `(refresh pending)` 표기) |
| `pot_provider.py(🤖 touched)` | `POTProviderWorker.__init__(prewarm=False)` 모드 유지하되, prewarm 분기 `acquire/release_prewarm_lock(log_func)` 콜백 + detect stale 시 `rebuild=True`로 `ensure_node_server` 재실행 (자동 리프레시). `_note/_dbg` 직접 `log_full.emit` 제거 → raw 단일 경유 |
| `update_worker.py(🤖 touched)` | `check_deps(log_func=lambda...)` 콜백으로 `_do_check` 내 별도 `_pot_readiness` 중복 호출 제거. CLI 원문 `cli_raw(label, *args, max_lines=6, max_width=160)` 절단 적용하여 ffmpeg `configuration:` 500자 원문 오버 제한 |
| `updater.py(🤖 touched)` | `check_deps(log_func=None)` 시그니처 확장 + cli_raw max_lines/max_width |
| `main.py(🤖 touched)` | `_maybe_prewarm_pot`(`check_stale=True, want_refresh=True`) → stale 시 "starting refresh"로 분기. `_on_prewarm_finished/_on_pot_finished` raw 적재. `_ensure_pot_for_info` `raw("pot-gate")` 판정 로그 |
| `analyze_worker.py(🤖 touched)` | 게이트 판정 시 `raw("pot-gate", gated=... age_limit=... availability=...)` |
| `HANDOVER.md(🤖 touched)` | 마지막 갱신 v3.1.2+ 표기, §6 하지 말 것 위반사례 5건 추가(로그 수동 흩뿌리기·워커가 포그라운드 import·laziness 고정·시그널 이중 emit·smoke 미통과 커밋), 아키텍처 맵 최신화 |
| `tests/test_download_pipeline.py(🤖 touched)` | PID-liveness·live 홀더 비회수·콜백·raw 팬아웃·readiness stale·check_deps 단일 호출·cli_raw 절단 테스트 12개 추가 (전체 80건) |
| `sync_mirrors.py(🤖 touched)` | MIRROR_MODULES에 `raw_log` 추가, 6개 `.md` 갱신 |

#### 검증

- py_compile raw_log/pot_server/pot_provider/main/update_worker/updater/analyze_worker/tests: OK
- pytest 전체: 80 passed (pipeline 24건 포함)
- smoke_test: PASS (MainWindow + SettingsDialog)
- 런타임: `raw_log` 구독 정상, log_full 직접호출 없어져 F12 중복 해소, F12 `configuration:` 줄 160자+털 절단

#### 남은 과제

- stale 감지 시 네트워크 3초 — preflight timeout 예산. 실패 시 판정 유지(stale 미확인≠FAIL)는 유지
- 프리웜 자동 리프레시는 "잠긴 사이 사전 제거 기능"에 대해 게이트/다운로드 시점 실패 처리와 별개 — 프리웜은 최신 빌드 확보 우선 (📖 HANDOVER §1.3)

---

### 2026-09-11 — F12 크래시 근절·raw 로그 버스 시그널 브리지·pot 서버 스폰 최적화·버튼 동작 검토

#### 문제

- F12 로그창 열자마자 렉/크래시 — `raw_log.raw()`가 **Qt 시그널이 아닌 직접 함수 호출**로 워커 스레드에서 UI 위젯(QTextEdit) 직접 조작 → GUI 스레드와 동시 접근으로 레이스→크래시
- READY 이후에도 DEPS 로그 계속 출력(prewarm 단계 로그가 메인 콘솔로 유입) — prewarm 로그가 F12 전용(full_only)로 격리되지 않음
- `pot_provider._note/_dbg`가 `self.line.emit` + `raw_log.raw()` 이중 전송 → 메인에 2회, F12에도 TUI 컬럼 유출
- `_spawn_existing`가 `self.log_full.emit` 직접 넘김 → F12 중복 적재
- pot 서버 스폰 45초 대기는 prewarm으로 기존 빌드 재사용 시에도 발생 — `_wait_port` 45초 폴링이 선행돼야 함
- 분석/다운로드 중 pot 서버 가동 시 F1~F4/ESC/ENTER 버튼 동작 미정 — enter 입력 시 큐 꼬임으로 앱 정지
- `DownloadContext`에 `log_concise` 속성 없음 → 다운로드 실패 (`'DownloadContext' object has no attribute 'log_concise'`)

#### 해결

| 모듈 | 변경 |
| ------ | ------ |
| `raw_log.py` | **시그널 브리지 전면 재작성** — `_RawHub(QObject)`에 `concise/full` 시그널, `subscribe_*`가 `_hub.*.connect(fn)`로 연결. `raw()`는 `log_history.log()` + `Signal.emit`만 수행 → QueuedConnection으로 GUI 스레드 안전 보장. `full_only` 파라미터 추가(TUI→concise 전용, non-TUI→full 전용, `full_only=True`→F12 전용) |
| `pot_provider.py` | `_note`/`_dbg` **raw 단일 경유**로 통합. prewarm 모드 `full_only=True` + TUI 래핑 벗겨서 F12에 순수 메시지만. ffmpeg ensure prewarm에서 스킵(DEPS 단계에서 이미 확보). `_spawn_existing` 인자 `self.log_full.emit` → `self._dbg`로 통일. prewarm에서 ffmpeg ensure 스킵. `_spawn_existing` 인자 `log_full.emit` → `_dbg`로 교체 |
| `pot_server.py` | `pot_readiness`에 `check_stale`/`want_refresh` 확장. `latest_server_ver(timeout=3)` 3초 타임아웃으로 GitHub API 호출. stale+want_refresh 시 ready=True로 자동 리프레시 유도 |
| `update_worker.py` | `check_deps(log_func=...)` 단일 호출로 중복 standby 제거. `cli_raw(max_lines=6, max_width=160)` 절단 적용 |
| `main.py` | `_maybe_prewarm_pot(check_stale=True, want_refresh=True)` stale 시 "starting refresh". `_on_pot_finished` raw 적재. `_ensure_pot_for_info` `raw("pot-gate")` 판정 로그 |
| `analyze_worker.py` | 게이트 판정 시 `raw("pot-gate", gated=..., age_limit=..., availability=...)` |
| `DownloadContext` | `log_concise` 속성 추가 (progress_emitter 연동용) |
| `HANDOVER.md` | 마지막 갱신 v3.2+ 표기, §6 하지 말 것 위반사례 추가, 아키텍처 맵 최신화 |
| `tests/test_download_pipeline.py` | raw 팬아웃·stale 감지·cli_raw 절단·락 콜백 등 12개 테스트 추가 (전체 80건) |
| `dl_context.py(🤖 touched)` | `advance_target()` 신규 추가 — 타겟 진행 상태 단일 지점 갱신·속도계 초기화 |
| `downloader.py(🤖 touched)` | `_emit_chzzk_header` 스텁 제거, `_reset_loop_state()` 단순화, `run()` 루프 `ctx.advance_target()`로 이중 대입 해소, `_live_proc` 추가·`terminate()/kill_live_process()`로 라이브 녹화 프로세스 정리 |
| `target_downloader.py(🤖 touched)` | `ctx._emit_chzzk_header()` → `_pe.emit_chzzk_header()` 모듈 함수 직접 호출로 단일화 |
| `main.py(🤖 touched)` | Phase 2 완료: `_maybe_prewarm_pot`, `_on_prewarm_finished`, `_on_pot_finished`, `_start_pot_provider`, `_ensure_pot_for_info` 전부 LogEvent + Channel 전환 |
| `pot_provider.py(🤖 touched)` | Phase 2 완료: `_dbg`, `_note`, POT-FAIL 전부 LogEvent + Channel 전환 |
| `update_worker.py(🤖 touched)` | Phase 2 완료: `raw_log.raw("pot-readiness", ...)` → LogEvent + Channel.FULL 전환 |
| `log_event.py(🤖 touched)` | `to_log_line()` 메서드 추가 — `format_log_line` 시그니처와 안전 바인딩, `slots=True` 적용 |
| `raw_log.py(🤖 touched)` | 다형성 브리지 — 시그니처 `(object, bool, bool)`/`(object, str)` 변경, 문자열→LogEvent 자동 승격, `_emit_event()` 정리 |
| `log_console.py(🤖 touched)` | `format_log_line_for_event()` 신규 — LogEvent → TUI 컬럼 문자열 |
| `pot_server.py(🤖 touched)` | `kill_process_on_port()` 신규 — 크로스플랫폼 좀비 프로세스 강제 종료 |
| `po_client.py(🤖 touched)` | `server_ping()` PID 생존 확인 추가 |
| `live_recorder.py(🤖 touched)` | `_live_proc` 저장 |
| `downloader.py(🤖 touched)` | `_live_proc`, `terminate()/kill_live_process()` 추가 |

#### 검증

- py_compile raw_log/pot_server/pot_provider/main/update_worker/updater/analyze_worker/tests: OK
- pytest 전체: 80 passed
- smoke_test: PASS (MainWindow + SettingsDialog)
- 런타임: `raw_log` 구독 정상, log_full 직접호출 없어져 F12 중복 해소, F12 `configuration:` 줄 160자+털 절단
- `dl_context.py` / `downloader.py` / `target_downloader.py` / `main.py` / `pot_provider.py` / `pot_server.py` / `po_client.py` / `live_recorder.py` py_compile OK, pytest 80 passed

#### 남은 과제

- pot 서버 스폰 대기 시간 단축(45초 → 기존 빌드 재사용 시 즉시 바인딩 가능하도록)
- 분석/다운로드 중 pot 서버 가동 시 버튼(F1~F4/ESC/ENTER) 동작 정의 및 큐 꼬임 방지

---

## 2026-09-10 — POT 서버 시동 raw_log 전수 기록 + 좀비 프로세스 식별 가능하게 보강

### 문제

`[prewarm] skip — server already running` 한 줄만 출력되고 **서버 시동/재사용 관련 모든 정보가 raw_log로 누출되지 않음** → 좀비 프로세스 여부 판별 불가

### 해결

| 모듈 | 변경 |
| ------ | ------ |
| `main.py` | `_maybe_prewarm_pot`: server_ping True 시 PID 정보(raw_log에 포함) 기록 |
| `main.py` | `_start_pot_provider`: 시동 시작/완료/실패 전부 raw_log 기록 |
| `main.py` | `_on_pot_finished`: outcome 메시지 raw_log 기록 |
| `main.py` | `_on_prewarm_finished`: outcome 메시지 raw_log 기록 |
| `po_client.py` | `server_ping()`에 PID 생존 확인 추가 (락 홀더 PID 죽으면 False 반환) |
| `pot_server.py` | `kill_process_on_port()` 신규 — 크로스플랫폼 좀비 프로세스 강제 종료 |
| `pot_provider.py` | `POTProviderWorker`에 `_server_proc` 저장, `terminate()/kill_server_process()` 추가 |
| `live_recorder.py` | `record_live_stream()` 워커에 `_live_proc` 저장 |
| `downloader.py` | `DownloadWorker`에 `_live_proc`, `terminate()/kill_live_process()` 추가 |
| `main.py` | `closeEvent`에서 POT/라이브 워커의 프로세스 정리 추가 |

### raw_log 기록 예시 (시동 성공 시)

```text
[HH:MM:SS] [pot] starting POT server provider...
[HH:MM:SS] [pot] POT server worker started
[HH:MM:SS] [pot] gate finished ok=ok outcome=ok
[HH:MM:SS] [pot] msg=pot server bound (127.0.0.1:4416)
[HH:MM:SS] [pot-gate] gated=True age_limit=18 availability=needs_auth
```

### raw_log 기록 예시 (prewarm skip 시 — 정상 재사용)

```text
[HH:MM:SS] [prewarm] skip — server already running (pid=12345)
```

→ PID가 실제 프로세스인지 `ps`/터미널로 확인 가능

---

## 10. 참고 문서

- `CHANGELOG.md` — 버전별 변경 사항
- `README.md` — 프로젝트 소개
- `CLAUDE.md` — (폐지: 규약은 `.clinerules`로 통합)

---

## 2026-09-12 — 로그 버스 단일화 v3.3.0 (raw_log 단일 경로·플래그 라우팅·레거시 제거)

### 이번 작업 변경분 (검증: py_compile 전체 + pytest 32 passed)

- `raw_log.py` — `raw(tag, msg, is_status, is_error, to_tui)` 단일 진입 확정. 문자열은 LogEvent로 정규화(`rendered=True`), history는 raw 내부에서 정확히 1회 적재(`level=ERROR↔INFO`), `_hub.full.emit`(F12 전량) + `to_tui` 시 `_hub.concise.emit`(TUI 선택).
- `main.py` — 버스 구독 2점(`subscribe_concise(_render_concise)` / `subscribe_full(_mirror_event_full)`). `_render_concise`가 LogEvent→컬럼 문자열 변환 + `no_wrap=True` 동봉 후 `console.append`. `append_concise_log`는 bus shim으로 전환(호출부 20곳 무수정). `append_full_log` 제거(호출부 0). 분석 성공 경로는 `format_log_line` 직접 호출 → `raw("anal", LogEvent(ANAL/OK…), to_tui=True)` 근원 라벨링. `chzzk_api/cookies/media/shutdown`의 직접 `log_history.log` 10곳 → bus reroute(`to_tui=False`, F12+history 전용).
- `log_console.py` — `append(…, no_wrap)` → `_buffer{…, no_wrap}` → `_insert_clamped` → `_flow_lines(raw, no_wrap)` 플래그 체인. `_flow_lines`에서 콘텐츠 판정(`is_tui_line`) 퇴출, `is_tui_line`은 호환 shim으로 강등(호출부 0).
- `log_bus.py` — 삭제(`git rm`, staged `D`). `import log_bus` 참조 0건 확인 후 폐기.
- `tests/` — `test_log_console.py`에 `TestFlowLinesNoWrapFlag` 6건 추가. `test_coordinator.py` fixture의 죽은 `append_full_log` Mock 제거.
- 행위 변화 1건: 미리 포맷된 LogEvent 문자열(pick 메뉴 등)은 wrap 대신 한 줄 유지 + `_render_clamp` `…` 절단. bare 문자열(yt-dlp 원본 등)은 기존대로 wrap.

### DEPS (POT server 포함) 시그널 계약·호출 구조 (2026-09-12 실측)

- 기동 시퀀스: `Main._start_update_check` → `UpdateWorker(check)` → `check_done(list)` → `Main._on_update_check_done`(결론 1줄 + `report_deps` + upgrade 워커 기동 + `ensure_ready("prewarm")`) → `UpdateWorker(upgrade)` → `upgrade_done(bool,str)` → `Coord.report_upgrade` → READY 게이트.
- `check_done(list)`는 시그니처가 `(bool,str)`이 아니므로 Coordinator 직결 금지 — Main이 중계한다(교통 정리 불변식).
- POT 수명주기: `POTManager.ensure_ready(mode)` 단일 스폰 가드. `prewarm`(staging, to_tui=False) 실행 중 `gate` 요청 → `_pending_gate=True`, prewarm 완료 후 gate 자동 재기동. Signal 2종: `pot_status_changed(starting/staging/staged/failed)` + `pot_finished(bool,str)` → Coordinator `_on_pot_finished` → `report_pot` → READY 게이트 입력.
- POT 게이트(다운로드 시): `Main._ensure_pot_for_info(info)` — `age_limit>0` 또는 `availability∈{needs_auth,premium_only,subscriber_only,private}` → `raw("pot-gate", gated/age_limit/availability, to_tui=True)` 판정 로그 + `ensure_ready("gate")`. 기동 중이면 `_pending_download` 큐잉.
- READY 게이트: `StartupState.can_emit_ready() = deps_ok ∧ upgrade_done ∧ pot_status∈{running,standby,staged} ∧ ¬ready_emitted` (멱등 1회). 15초 폴백 `force_unlock → report_ready("ready — input unlocked (fallback timeout)")` — POT 프리웜 취소 금지(폴백은 READY 발산만), 입력 개방은 `_startup_completed`만 판정(v3.5.2).

### 회귀 방지 불변식 (v3.3.0 — §5에 11~15로 본편입, 아래는 초안)

- 1. **로그 단일 진입**: 모든 로그는 `raw_log.raw()` 경유. `log_history.log` 직접 호출·`log_bus` 부활·워커 로그 시그널(`line/full/log_concise/log_full`) 신설 금지. history 적재는 raw 내부 1회가 유일.
- 1. **플래그 라우팅**: TUI 노출은 `to_tui` 비트, 줄바꿈은 `no_wrap` 플래그로만 결정. 렌더 레이어에서 문자열 콘텐츠 판정(정규식·`is_tui_line`·`startswith` 분기) 부활 금지.

- 1. **신호-보고 분리**: `check_done(list)` 등 결과 Signal은 Main이 중계 후 `report_*` 호출. Worker→Coordinator 직결 금지(시그널 교통 정리).
- 1. **READY 멱등**: READY 발산은 `StartupState.can_emit_ready()` 게이트 경유 1회. 우회 직접 `ready_emitted.emit` 금지.
- 1. **잔재 정리**: `media/chzzk_api/cookies`의 `import log_history`는 미사용 잔재 — 직접 호출로 회귀 금지, 정리 시 import 행 삭제. `log_console.import re` 미사용 확인 후 제거 후보.

### 프로젝트 전체 아키텍처 트리 (2026-09-25 v3.12.0 실측)

```text
L4 View (Qt 위젯 보유)
├── main_window.py ......... MainWindow — 루트 오케스트레이터 및 하위 컴포넌트 합성
├── components/ ............ UI 모듈 컴포넌트 패키지 (신규)
│   ├── header_bar.py ...... HeaderBarWidget — 경로 제어, F1/F2 폴더 변경/열기, F12 전체 로그, F3 설정
│   └── action_bar.py ...... ActionBarWidget — URL 입력, 정규식 검증, 디바운스, TXT 로드, ENTER/ESC 액션
├── dialogs.py ............. ExitConfirmDialog / SettingsDialog / VerboseLogWindow (HiDPI 반응형, 5대 섹션 빌더)
├── log_console.py ......... ConciseLogConsole — findBlockByNumber + QTextCursor O(1) 인플레이스 블록 치환
├── log_mirror.py .......... MainWindow 미러 브리지 (F12/TUI 분리)
├── progress_bar.py ........ 컴포넌트별 갱신형 프로그레스 바
└── theme.py ............... QSS/색상 시맨틱 디자인 토큰 단일 출처 (SSOT)
L3 Control (QObject/Signal — Qt 소유)
├── controller.py .......... MediaController — 세션 상태 머신, 워커 수명주기 관리, QThread 비차단 수거
├── gate_state.py .......... GateState + AppState(str, Enum) 상태 머신 단일화
├── startup_coordinator.py . 기동 게이트 — report_* + View행 Signal 3종 + raw("startup")
├── startup_state.py ....... READY 게이트 단일 진실(can_emit_ready)
├── pot_manager.py ......... POT 수명주기 — ensure_ready(prewarm/gate) + Signal 2종
├── downloader.py .......... DownloadWorker — _shared_state 취소 동기화 + _skip 리셋
├── analyze_worker.py ...... AnalyzeWorker — result_ready/error_occurred + pot-gate 판정
└── update_worker.py ....... UpdateWorker — check_done/upgrade_done + deps raw 발행
L2 Service / Infra (순수 비즈니스 로직 및 외부 연동)
├── pipeline/ .............. 다운로드 파이프라인
│   ├── classifier.py ...... ClassifiedTarget 분류기
│   ├── dl_context.py ...... 컨텍스트 데이터클래스
│   ├── finalizer.py ....... 다운로드 배치 마감 요약
│   ├── live_recorder.py ... ffmpeg 라이브 녹화
│   ├── progress_emitter.py  LogEvent 빌더
│   └── target_downloader/ . 플랫폼별 다운로더 분기 패키지 (dispatch/chzzk/youtube_vod/youtube_live)
├── provisioning/ .......... 의존성 프로비저닝 (SRP 3분할)
│   ├── planner.py ......... 의존성 최신 버전/해시 계획 수립
│   ├── executor.py ........ 다운로드/검증/설치 실행
│   ├── committer.py ....... 매니페스트/오버레이 커밋
│   └── bridge.py .......... 동기/비동기 이벤트 루프 브리지
├── pot_server.py .......... bgutil Node.js 서버 수명주기 (단계별 헬퍼 분리)
├── po_client.py ........... bgutil HTTP 순수 통신 계층
├── node_provider.py ....... Node.js 22+ 런타임 수급
├── yt_dlp_binary.py ....... 독립 실행형 바이너리 수급 및 관리
├── components.py .......... FFmpeg 자동 수급/관리
├── updater.py ............. 의존성 무결성 검증 및 갱신
└── yt_logger_bridge.py .... yt-dlp logger 어댑터
L1 Model / Core (순수 — Qt 금지)
├── log_event.py ........... LogEvent 데이터클래스
├── raw_log.py ............. 단일 진입 raw() — 정규화·history 1회·full/concise 허브
├── config.py .............. _APP_VERSION + dl_config.json 설정 관리
├── dl_platform.py ......... URL 도메인 판정
├── media.py ............... 코덱/포맷/remux 처리
├── chzzk_api.py ........... 치지직 API 통신
├── cookies.py ............. 브라우저 쿠키 추출
├── playlist.py ............ 재생목록 URL 정규화
└── speed_window.py ........ O(1) 다운로드 속도 측정 덱(deque)
L0 Leaf (진입점·도구·테스트)
├── main.py ................ 앱 진입점
├── sync_mirrors.py ........ 소스코드 마크다운 미러 동기화 스크립트
├── bump_version.py ........ 버전 증가 보조 도구
├── smoke_test.py .......... 스모크 테스트
└── tests/ ................. 회귀/계약 테스트 스위트 (361 tests)
```

### 시그널 방향 트리 (로그 시그널 0 — 결과/게이트 시그널만 잔존)

```text
워커(QThread) — 결과 전달 전용 Signal
├── UpdateWorker: check_done(list)→Main._on_update_check_done / upgrade_done(bool,str)→Coord.report_upgrade
├── AnalyzeWorker: result_ready(dict)/error_occurred(str)→Controller 중계→Main 슬롯
├── DownloadWorker: finished_all / POTProviderWorker: finished_signal(bool,str)→POTManager
└── yt-dlp logger: YtLoggerBridge — 시그널 없이 raw("ytdlp") 버스 직행
raw 버스(raw_log.py, Qt Signal 브리지 2점 — 워커→GUI 스레드 전환)
├── _hub.concise(LogEvent,is_status,is_error) → Main._render_concise → console.append(no_wrap=True)
└── _hub.full(LogEvent,is_status) → Main._mirror_event_full → _mirror_full_log(F12 버퍼+stamp)
기동 게이트(StartupCoordinator — View행 Signal 3종)
├── ready_emitted(str,bool,str) + ui_unlocked() → Main (READY 1회, StartupState 멱등 가드)
├── pot_status_changed(str) → Coordinator _on_pot_status passthrough → View
└── POTManager: pot_status_changed(starting/staging/staged/failed) + pot_finished(bool,str)
    → Coordinator _on_pot_finished → report_pot → READY 게이트 입력
보고 진입점(함수 호출 — Signal 아님)
└── Main._on_update_check_done → Coord.report_deps / Main → Coord.report_ready/force_unlock(15s 폴백)
```
