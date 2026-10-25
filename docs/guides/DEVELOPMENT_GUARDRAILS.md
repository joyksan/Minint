# DEVELOPMENT_GUARDRAILS.md — 개발 가드레일 및 불변식

> **상위 인덱스**: [HANDOVER.md](../HANDOVER.md)  
> **관련 문서**: [core_pipeline_architecture.md](../architecture/core_pipeline_architecture.md) │ [ui_and_signal_map.md](../architecture/ui_and_signal_map.md) │ [LOGGING_POLICY.md](LOGGING_POLICY.md) │ [TESTING_GUIDE.md](TESTING_GUIDE.md)

---

## 1. 제약 조건 및 보안/성능 방어선 (Security & Performance Guardrails)

- **Zero-Trust 원칙 (입출력 검증)**: 외부 사용자 입력(URL)이나 의존성 바이너리의 런타임 결과값은 항상 악의적일 수 있다고 간주함. 시스템 바운더리에서의 다운로드 파일명(Sanitization) 검증 및 OS 셸 인젝션 방어 필터링을 필수적으로 적용함.
- **측정 기반 성능 통제 (Throttling)**: 동시 다운로드 처리나 대용량 버퍼 캐싱 시 발생하는 메모리 스파이크와 I/O 병목을 추측으로 최적화하지 않음. 커넥션 풀(Connection Pool)과 청크 대역폭 제한 등을 통한 사전 방어(Throttling) 및 프로파일링 정책을 유지함.

---

## 2. 경로 관련 불변식

- 설정/로그/외부 구성요소의 기본 경로는 `core/config.py`의 상수와 `writable_base()`를 단일 출처로 사용함.
- frozen과 Dev의 경로 차이는 `config.resolve_dirs()`와 각 구성요소 헬퍼에서만 해석함. UI/워커가 직접 절대 경로를 조립하지 않음.
- `MININT_COMPONENTS_DIR`는 배포/테스트 경로 오버라이드용이며, 설정 파일의 `download_path`와는 독립적임.
- 캐시/락/임시 파일은 재시작·실패·stale 판정을 고려해 소유 모듈이 정리함. 수동 삭제는 `server_home()`, `writable_base()` 계약을 먼저 확인함 (구 `components_root()`는 존재하지 않음 — `writable_base()/ffmpeg/` 직접 사용).
- 배포판 자가 증명([v3.13.0]): 빌드가 끝나면 `payload.manifest.json`(경로·크기·SHA-256)을 `dist/Minint/`에 발행하고, 앱은 기동 700ms 뒤 검증한다(1단계 크기 0.03ms, 2단계 네이티브 해시 ~19ms, 실측 end-to-end 22.99ms). **복구는 하지 않는다** — 매니페스트는 진단 + 안전장치이며, 앱 본체를 스스로 되살리는 것은 순환이다. 손상이면 배포판을 다시 받아야 한다. `verify_deployment`는 dev에서 자동으로 `unverified`(조용히 통과) — 개발 중 매 기동 경고를 만들지 않는다. 안내 문구는 영문(`payload corrupt → reinstall (F12)`)이고 `control/integrity_notice.py`가 단일 출처다. 구현 `infra/payload_manifest.py`·`control/integrity_notice.py`, 계약 테스트 `tests/test_payload_manifest.py`·`tests/test_spec_manifest_emission.py`·`tests/test_integrity_notice.py`.
- frozen과 Dev의 의존성 경로는 **동일**하다. `_MEIPASS` 아래 번들을 참조하지 않는다.
- yt-dlp는 바이너리 subprocess가 아니라 파이썬 패키지로 import한다 ([v3.13.2] ADR-016, ADR-007 supersede). `writable_base()/yt-dlp/`(`config.yt_dlp_package_dir()`가 SSOT)에 whl을 해제하고 `sys.path`에 올린다. 근거: PyInstaller onefile은 기동 11.7초(ADR-015). 판정(`dist-info/METADATA`)과 실행(`import yt_dlp`)이 **같은 whl**을 본다 — 갈라질 수 없다. `ffmpeg`·`node`·`bgutil`은 순수 네이티브라 subprocess 유지(0.00~0.02초).
- `import yt_dlp`는 `infra/ytdlp/inprocess.py` 한 곳에서만 ([v3.13.2] ADR-016). 앱 코드가 직접 import하면 그 지점마다 판정·실행 분기가 생기고 venv 사본을 집어삼킬 여지가 생긴다. 계약 테스트: `TestSingleSourceOfTruth`(허용 지점을 로더 `__file__`에서 역으로 얻어 목록이 뒤처지지 않게 한다).
- 의존성 상태는 4가지다 ([v3.13.2] ADR-017, 현재 `infra/provisioning/verdict.py` SSOT). READY / FIRST_RUN / UPDATE / DAMAGE — 배타적이고 판정 순서가 우선순위다. **UPDATE는 `usable`** — 구버전이어도 실행되므로 BLOCK로 내리지 않는다(내리면 사용자가 수백 MB 재수급을 겪는다). UPDATE와 DAMAGE는 **사유가 다르므로** TUI가 구분할 수 있어야 한다. v4.0.0에서는 `manifest.json`을 dependency state SSOT로 삼고 `StartupStateResolver`가 이 외부 상태를 결정한다.
- `is_stale`은 느슨해야 한다 — 구성원을 보지 않는다 ([v3.13.2] ADR-017). Cellar 배치에서 매 기동 20MB를 다시 받는 무한 재수급을 막기 위한 의도다. 구성원 판정은 `_check_deps`의 `component_intact`가 하고 그 실패가 heal을 움직인다. **느슨함은 heal이 메운다.** 계약 테스트: `tests/test_dependency_verdict_ssot.py`.
- 게이트 판정은 `Gate` enum이다 ([v3.13.2] ADR-018). 판정값을 문자열 리터럴로 만들지 않는다 — §3-48(표기가 판정식이 되는 것) 위반이다. `gate`는 저장하지 않고 `state`에서 **계산**한다(따로 저장하면 어긋난 상태가 생긴다). **문자열 변환은 Qt 경계(`update_worker`)에서만** 한다. 계약 테스트: `TestGateIsNeverAString`(타입 불변식).
- yt-dlp 무결성 판정은 마커 5종을 본다 ([v3.13.2] ADR-017). `yt_dlp/` 폴더 하나만 보면 3,000개 파일의 결손을 7/7 통과시킨다(실측). `_MULTI_MARKER_PACKAGE`가 기준이고, 결손 시 **어떤 파일이 없는지** `missing`로 진단한다. `missing_members()`는 판정과 **같은 표**를 쓴다(진단이 판정과 어긋나면 안 된다).
- yt-dlp 실행 가능성은 "시도 후 실패"로 판정한다 ([v3.13.2] ADR-017). 사전 판정(`probe`)은 **사용하지 않는다** — namespace 패키지 때문에 `__init__.py`가 없어도 import가 성공해 "쓸 수 있다"고 잘못 말한다(실측: import=True / 실사용=False). 사전 판정이 틀리면 그 오염이 실행까지 전파된다. `probe()`는 C-DEAD-YT에서 **삭제**됐다 (호출자 0 실측 — F12 진단용 잔재도 호출이 없어 유지 명분이 없음).
- yt-dlp 실행 가능성은 `infra/ytdlp/inprocess.py`가 단독 소유한다 ([v3.13.2] ADR-016). `import yt_dlp`는 그 모듈 **한 곳에서만** 실행한다(`importlib.import_module`). 앱 모듈(ui·core·pipeline·workers)은 `inprocess.py`의 함수(`extract_info`·`download`·`cookies_from_browser`)만 부른다. 직접 import하면 그 지점마다 판정·실행 분기가 생기고 venv 사본을 집어삼킬 여지가 생긴다. 계약 테스트: `TestSingleSourceOfTruth`.
- 진행·완료 판정은 yt-dlp 신호만이 SSOT다 ([v3.13.2] ADR-018). `progress_hooks`의 `d["status"]`("downloading"·"finished"), `postprocessor_hooks`의 `d["status"]`("finished")가 유일한 근거다. `pipeline/progress_emitter.hook`/`pp_hook`이 그것을 `is_progress`로 바꿔 raw 버스에 실어 보낸다. 버스는 `not event.is_progress`만 본다 — **판정하지 않는다.**
- ffmpeg 병합은 yt-dlp이 실행한다 — 앱이 병목으로 돌리지 않는다. 앱은 `ffmpeg_location` 경로만 넘기고 진행 신호는 yt-dlp이 준다. 그래서 ffmpeg 병합에 대한 **앱 측 판정 코드가 없어야 한다.** ffmpeg bottle **다운로드**는 앱이 HTTP로 직접 받으므로 바이트 기반(문자열 아님)이다.
- raw 버스는 판정 상태를 갖지 않는다 ([v3.13.2] ADR-018). 시간 기반 반복 트래커·진행 기억 dict 같은 "이게 완료인가" 추측 장치를 두지 않는다. 추측하면 `pct=100`을 완료로 오인해 **실패를 성공으로 기록**한다 — 실측 근거는 `executor.py:510`(다운로드 **실패**인데 pct=100)과 `:520`("extracting..."인데 pct=100)이다.
- 시그널 수집 레이어는 `pipeline/progress_emitter` 하나다 ([v3.13.2] ADR-018). yt-dlp 신호를 받는 지점이 이미 infra가 아닌 pipeline에 있어 역참조가 없다. 새 레이어를 만들면 같은 판정이 두 곳에 생기고, 그것이 `yt_logger_bridge`(문자열 판정)가 경합이 된 방식이다.
- 수급 계층은 실행 계층을 모른다 ([v3.13.2] ADR-018). `provisioning/committer`가 `ytdlp/inprocess.bootstrap()`을 부르지 않는다 — 같은 경로를 다시 계산해 호출하는 결합이라 경로 진실이 두 곳에 놓였다. 자기 값인 `self.overlay_root`(`config.yt_dlp_package_dir()`로 계산)를 쓴다.
- POT 서버는 **빌드 의존성과 런타임 의존성을 분리해 다룬다** ([v4.0.0] Task 7.2). bgutil 소스 빌드 전 `npm ci`는 `--include=dev`를 명시해 TypeScript compiler 같은 build dependency를 보존해야 하며, `--omit=dev` 후 `tsc` 실행으로 빌드를 시작하지 않는다. 컴파일 성공 후에는 `server/build/main.js` 산출물을 검증한다. 이 순서를 어기면 npm 자체는 정상이어도 `This is not the tsc command you are looking for` 안내 패키지가 실행되어 자가 수급이 실패한다.

---

## 3. 불변식 (코드 수정 시 절대 위반 금지)

- [ ] 0. **표준 status**: `format_log_line`의 status로 허용되는 값: `OK / READY / RUN / DONE / ABORT / FAIL / END / SKIP / WARN / FETCH`(10종). **비표준 사용 금지**: `MISSING` / `?` / 그 외 표준 외 값 사용 금지. **msg 비어있으면 세로줄 누락됨**: `format_log_line`이 falsy msg를 무시하므로 `None`/`""` 대신 명시적 문자열 사용. (단, `FETCH`는 `_do_check`가 빈 문자열을 직접 넘겨 "Zero Redundancy"로 꼬리 구분자를 생략한다.)
  - **`FETCH` 의미 (v3.12.7 편입)**: "아직 없지만 곧 받는다". 첫 실행의 의존성 부재가 이에 해당하며 **흰색**으로 렌더링된다. `FAIL`(빨강)은 "받아야 했는데 못 받았다"=장애로 남는다.
  - **게이트는 `FETCH`도 차단한다**(`report_deps(False)`). 표기만 중립이고 동작은 `FAIL`과 동일 — 첫 실행에 입력을 열어선 안 된다.
- [ ] 1. **state 전달 (v4.0.0 갱신)**: `DownloadWorker`는 `state_dict=None`으로 생성됨 — **참조 공유 없음**, 신호 기반 상태 사용 (`canceled/skip/paused` Signal + `live_session_stats`). 구 "MediaController.state 참조 그대로 전달·복사 금지" 계약은 폐기됨 (신호 기반으로 전환). `state_dict` 파라미터는 호환용으로만 남음.
- [ ] 2. **단방향 쓰기**: `canceled/skip`는 UI 스레드만 쓰고, 워커는 읽기만. CPython GIL 하에서 원자적.
- [ ] 3. **시그널만 통보**: 워커 → UI 통보는 절대 state가 아니라 Qt 시그널로만. 시그널 emit은 스레드 안전(QueuedConnection).
- [ ] 4. **UI 위젯 직접 조작 금지**: 워커에서 UI 위젯 직접 조작 절대 금지. 반드시 시그널을 통해 View에 요청.
- [ ] 5. **좀비 워커 패턴**: 폐기된 워커는 `_zombie_workers`에 넣고 자연 종료 시 `_reap_zombie()`로 소거. `wait()` 호출 금지.
- [ ] 6. **QSS 단일 출처**: 모든 스타일은 `theme.py`에서만 정의. 인라인 스타일 금지.
- [ ] 7. **의존성 단일 출처**: `pyproject.toml`이 유일한 의존성 정의 파일. 수동 설치 금지.
- [ ] 8. **emit 위치 인자 계약**: PyQt 시그널 emit은 **키워드 인자 절대 금지** (`log_concise.emit(msg, False, True)`). 키워드 인자는 런타임
   `TypeError: pyqtBoundSignal.emit() takes no keyword arguments` → 시그널 미도착 → `running` 잔류로 이어지는 실사고 이력 있음
   (2026-09-06 finalizer/progress_emitter/live_recorder 광역 수리).
- [ ] 9. **extractor_args 병합 규칙**: youtube 추출 옵션 주입은 반드시 `setdefault` 기반 병합(`client_opts` 계열 헬퍼 경유).
   player_client/skip/po_token을 통째로 덮어쓰면 다운로드 일관성(0% 스톨)이 깨진다.
- [ ] 10. **경량 분석/무거운 다운로드 분리**: `AnalyzeWorker`는 항상 `youtube:skip=[hls,dash]`(매니페스트 미열거), `DownloadWorker`는 항상
    매니페스트 재열거. 분석 옵션을 다운로드에 재사용 금지. **포맷 선택 UI 도입 시에도 분석 결과의 v_list/a_list를 다운로드
    포맷으로 직접 신뢰 금지** — 다운로드 경로에서 재열거된 `info` 기준으로 다시 매칭해야 함.
- [ ] 11. **로그 단일 진입 (v3.3.0)**: 모든 로그는 `raw_log.raw(tag, msg, is_status, is_error, to_tui)` 경유. `log_history.log` 직접 호출·`log_bus` 부활·워커 로그 시그널(`line/full/log_concise/log_full`) 신설 금지. history 적재는 raw 내부 1회가 유일 — 구독자(`_render_concise`/`_mirror_event_full`)에서 history 호출 금지.
- [ ] 12. **플래그 라우팅 (v3.3.0, E-3 개정)**: TUI 노출은 `to_tui` 비트, 줄바꿈은 `no_wrap` 플래그로만 결정. 렌더 레이어(`log_console.append`→`_insert_lines`→`_flow_lines`)에서 문자열 콘텐츠 판정(정규식·`is_tui_line`·`startswith` 분기) 부활 금지. 렌더 클램프(`_render_clamp`·`_truncate_tail`·`_fit_spans`)는 E-3에서 삭제 — 초과분은 발행점 캡(E-1)이 자른다. `is_tui_line`은 호환 shim — 호출부 신설 금지.
- [x] 12-a. **TUI 조판 소유권 (v4.0.0)**: 분석 카드의 4컬럼 문자열은 `core.media.format_analysis_card()`이 소유한다. 포맷 선택기 역시 Qt layout, `QListWidget` item geometry, QSS padding/selection을 조판 SSOT로 사용하지 않는다. **구현 완료**: `FormatPickerController(QObject)`가 위젯·픽셀 렌더링 없이 `minint.core.media.format_picker_lines()` 순수 문자열 포매터로 콘솔 버퍼(`component_id="format-picker-table"`)에 제자리 치환(`ConciseLogConsole.replace_component`)한다. 앱 geometry 모델(`format_picker_overlay.py`의 `ColumnSpec`, `compute_*` 함수)이 컬럼·행·hit-test 좌표를 계산하고, Qt는 입력 이벤트 전달만 담당한다.
- [ ] 13. **신호-보고 분리 (v3.3.0)**: `check_done(list)` 등 결과 Signal은 Main이 중계 후 `report_*` 호출. Worker→Coordinator 직결 금지(시그널 교통 정리 — `check_done` 시그니처가 `(bool,str)`이 아니라 직결 시 오동작).
- [ ] 14. **READY 멱등 (v3.3.1 → 2026-10-24 갱신)**: READY 발산은 `StartupState.can_emit_ready()`(= `deps_ok ∧ pot_ready ∧ upgrade_done ∧ ¬ready_emitted`) 게이트 경유 1회. 우회 직접 `ready_emitted.emit` 금지. `pot_ready`는 `report_pot`이 **상태 토큰**("staged"/"ready"/"standby")만 True로 세운다. **`upgrade_done`은 "수급 종료"** — 갱신 대상 없음·`check_done(stale=[])`·오프라인(대조 불가)은 `report_upgrade(True, "")`가 즉시 세우고, 대상이 있으면 워커의 종료 보고가 세운다. **업데이트 중 READY 금지**: v3.5.2의 "stale은 게이트 사유가 아니다"는 v4.0.0 Strict Serial Gateway로 폐기됐다 — 계약은 "모든 의존성이 최신·정합일 때만 ready"(heal/update 동일, nightly 옵션 시 nightly가 최신 기준). `report_deps(True, …)`는 여전히 정본이되 **단독으로 게이트를 열지 않는다**.
- [x] 15. **잔재 정리 (v3.3.0, 2026-10-18 갱신)**: `media`/`chzzk_api`/`cookies`의 `import log_history` 미사용 잔재는 **이미 제거됨** (현행 grep 0건). `log_console`의 `import re`도 **이미 제거됨** (`re.` 사용 0건). 신규 회귀 금지 — `log_history.log` 직접 호출·`log_bus` 부활·워커 로그 시그널(`line/full/log_concise/log_full`) 신설 금지.
- [ ] 16. **L0 순수성 (v3.3.1)**: `po_client`는 표준 라이브러리만 — 상위 계층(pot_server) lazy import·락 파일 역참조 금지. 생존 판정은 순수 HTTP /ping만. 서버 수명주기/좀비 락 회수는 pot_server·POTManager 본연 책임.
- [ ] 17. **상태 토큰 계약 (v3.3.1)**: `POTManager.pot_finished`의 msg는 반드시 `"staged"`/`"ready"`/`"failed"` 토큰 — `StartupCoordinator.report_pot`이 정확 일치로 READY를 판정함. 사람용 상세 메시지("prewarm staged", "pot server bound ...")를 emit하면 **READY가 절대 열리지 않는다**(v3.3.1 이전 실제 결함).
- [ ] 18. **스레드 경계 (v3.3.1)**: raw_log dispatcher(데몬 스레드)에서 GUI 슬롯을 직접 호출하는 회귀 금지 — 반드시 `main._GuiLogBridge` Signal.emit + QueuedConnection으로 GUI 스레드에 위임. raw_log에 Qt 링크 금지(순수 파이썬 유지), 스레드 경계 책임은 수신층(main.py).
- [ ] 19. **POT 서버 단일 스폰 (v3.3.1)**: 서버 기동 진실의 근원은 `POTManager._POTWorker` 단독. `_spawn_existing` 등 스폰 함수는 1회만 호출(조건 평가+핸들 할당 원자화) — 이중 호출로 서버 2회 기동 방지. `pot_provider.POTProviderWorker` 재생성 금지.
- [ ] 20. **기동 폴백 계약 (v3.5.2)**: 15초 폴백(`force_unlock`)은 **READY 발산만** 한다 — POT 프리웜 취소 금지(`POTManager.cancel()`은 closeEvent 종료 정리 전용). 입력 잠금 판정(`get_current_app_state`)에 `_pot_manager.is_busy()`를 넣지 말 것(POT 대기 다운로드는 `toggle_download`의 `_pending_download` 큐가 담당). POT 빌드 서브프로세스(npm ci/tsc)는 반드시 timeout 상한(`_NPM_CI_TIMEOUT`/`_TSC_TIMEOUT`)을 가진다 — 무제한 대기는 `is_busy()`를 고정해 큐를 영구히 잠근다. 15초 폴백 타이머는 **동적**이다 — 실제 수급 하트비트(`UpdateWorker.work_tick` / POT `prewarm`·`starting` 전이)가 오면 `defer_fallback_timer()`가 카운트다운을 되감는다(`QTimer.singleShot` 단발로의 회귀 금지).
- [ ] 21. **하트비트·워치독·재시도 계약 (v3.6.0)**: (가) 하트비트(`work_tick`/`heartbeat`/`pot_work_tick`)는 **무페이로드**만 허용 — 문자열을 실으면 로그 시그널이 되므로 하드 금지. (나) 15초 폴백 발화 전 체인이 실제 동작 중이면 **유예 1회**(`_FALLBACK_GRACE_MS`) 후 재판정한다 — 재판정 없이 직접 발화 금지. (다) gate 대기(`_pending_download`)에는 **120초 2차 워치독**을 반드시 건다 — 만료 시 `cancel()`(트리 킬) + 큐 해제. (라) 봇 체크 재시도는 **URL당 1회**(`_pot_retry_done`) — 재실패 시 FAIL로 마무리, 루프 금지.
- [ ] 23. **입력 검증 게이트 (v3.8.0)**: `MediaController.parse_targets`를 우회해 URL 문자열을 워커에 직접 전달하는 경로 신설 금지. 비URL/미분석 입력은 `_is_valid_url`(스킴 + `dl_platform._DOMAIN_EXTRACTORS` SSOT suffix 매치)로 **배치 단위 차단**하고 `ANAL │ FAIL │ Invalid URL format` 1줄만 남긴다. 분석 실패(`on_analyze_error`) 시 `extracted_data`는 반드시 즉시 초기화함.
- [ ] 24. **워커에서 POTManager 접근 금지 (v3.8.0)**: `POTManager`는 뷰 소유 QObject다 — 워커 스레드에서 싱글톤 같은 존재하지 않는 API로 인스턴스에 접근하는 회귀 금지(`AttributeError` + 스레드 경계 위반). Layer 3 준비는 L0(`po_client.server_ping`)·L1(`pot_server` 스폰/빌드 헬퍼 + 프리웜 락)만 사용하는 `target_downloader._ensure_pot_server_ready()` 단일 경로로만 수행함.
- [ ] 25. **FAIL·완료 로그 단일 발행 (v3.8.0)**: 개별 실패 라인의 발행점은 `finalizer.finalize()` **단 1곳**이다 — `target_downloader` 등에서 즉시 `to_tui=True`로 중복 발행하는 회귀 금지. DL 중간 임시 스트림(`.fNNN`)은 `to_tui=False`로 은닉하고, 최종 결과물 1줄은 `progress_emitter.pp_hook`(postprocessor 훅)만 발행함.
- [ ] 26. **오류 로그 출력 규격 (v3.8.0)**: 모든 DEPS/UPGRADE/POT 오류는 4컬럼 단일 규격(`STAGE │ STATUS │ SCOPE │ MSG`)을 준수하며, `emit_component`/`LogEvent` 경유만 허용한다 (`raw_log.raw` 직접 호출 금지).
  - **TUI 포맷**: `[HH:MM:SS] STAGE │ STATUS │ SCOPE │ <간결 원인> → <시도 중인 해결책 또는 사용자 액션>`
    - TUI 폭 예산(Budget) 보호를 위해 `MSG`는 최대 55자 내외로 제한하며, 불필요한 라벨(`원인:`, `해결:`) 및 비표준 구분자(`::`) 사용을 금지함.
    - 저수준 C/Python 예외 원문(dyld, URLError, 스택 트레이스)은 TUI에 노출하지 않고 F12(상세 로그)/히스토리 버퍼로만 전량 격리 수용함.
  - **예시**:
    - 복구 시도: `[03:07:29] DEPS │ WARN │ FFMP │ binary incompatible → retry mirror (2/3)`
    - 최종 실패: `[03:07:49] SYS  │ FAIL │ MAIN │ all mirrors exhausted → check network (F12)`
    - 권한 오류: `[03:07:50] SYS  │ FAIL │ DIRS │ permission denied → check folder permissions`
  - **일시적 네트워크 재시도·추출 경고 원문은 TUI 노출 금지 (2026-10-10 실측)**:
    - `yt-dlp warning "[youtube] [WinError 10054] ... Retrying (1/3)..."`은 자동 재시도로 같은 초에 복구되고 최종 산출물까지 정상 종료됐음에도 TUI에 "고장"처럼 잔류했다. 한글 OS 메시지 + 원시 소켓 코드가 영문 미니멀(§5.2-5)도 깬다.
    - 추출 단계 저수준 경고(`Unable to download API page: [SSL ...]`, `Only images are available ...` — 병렬 세션 실측, 둘 다 warning 레벨이라 TUI로 샜다)도 동일 격리. 최종 실패면 분류기에 걸려 결론 1줄로 표면화된다(SSL→NETWORK, Only-images→NO_FORMATS).
    - `WinError/WSA/connection reset·aborted·timed out/timed out/TimeoutError/Retrying (n/m)/Unable-to-download/unexpected_eof/only-images` 포함 yt-dlp warning은 `to_tui=False`로 F12/파일에만 보존한다. SSOT는 `infra/ytdlp/logger_bridge._TRANSIENT_TUI_SUPPRESS` 1곳 — 호출부별 정규식 신설 금지.
    - 최종 실패 표면은 `finalizer` 결론 1줄(`network error → retry (F12)`)이 유일하다(§3-65). 중간 재시도·경고줄을 TUI에 올리는 회귀 금지.
  - **구성 요소**:
    - `<간결 원인>`: 기술적 원인 요약 (binary incompatible, all mirrors exhausted, checksum mismatch, permission denied 등)
    - `<진행/액션>`: 현재 자동 복구 시도 상태(`retry mirror (N/M)`) 또는 사용자 유도 조치(`check network (F12)`, `check folder permissions` 등)
  - **금지 사항**:
    - `raw_log.raw` 직접 호출 금지 (반드시 `emit_component` / `LogEvent` 단일 출처 사용)
    - TUI에 플랫폼/라이브러리 원시 예외(`dyld: Symbol not found`, `URLError` 등) 직접 덤프 금지
    - `fallback`, `timeout` 등 내부 엔진 구현 용어 노출 금지
    - 원인만 명시하고 후속 진행/액션을 누락하는 단발성 실패 로그 금지
- [ ] 27. **수급 무결성 및 무검증 레거시 폴백 절대 금지 (v3.9.0)**: 외부 의존성(FFmpeg, Node.js 등) 수급 시, 단일 출처의 SHA-256 무결성 검증을 통과하지 못하거나 타깃 아키텍처(Apple Silicon 등)를 네이티브로 지원하지 못하는 레거시 공급원(evermeet.cx, 비공식 미러 등)으로의 묵시적·단계적 폴백 체인 구성을 엄격히 금지함. Primary 공급자(macOS Homebrew Bottle, Windows/Linux BtbN)의 수급 및 `_verify_ffmpeg` 실행 검증에 실패할 경우, 시스템을 오염시키는 임의 바이너리로 도망치지 말고 반드시 `emit_error_standard` 규격을 통한 **명시적 FAIL**로 즉시 파이프라인을 닫고 사용자 개입(F12 안내)을 대기해야 함. '어떻게든 실행되게 만든다'는 명목의 무검증 우회는 시스템 무결성을 파괴하는 악성 퇴행임.

    **v3.12.7 보완 — 컴포넌트별 SHA-256 소스 매트릭스**

    | 컴포넌트 | 해시 소스 | 조회 구현 | 상태 |
    | --- | --- | --- | :---: |
    | yt-dlp | 릴리스 `SHA2-256SUMS` 애셋 | `Planner._fetch_release_sha256()` | ✅ 검증됨 |
    | ffmpeg (macOS) | Homebrew formulae JSON `sha256` | `Planner._fetch_from_homebrew()` | ✅ 검증됨 |
    | ffmpeg (Win/Linux) | BtbN `checksums.sha256` | `_resolve_btbn_ffmpeg()` | ✅ 검증됨 |
    | node | `SHASUMS256.txt` | `Planner._fetch_nodejs_sha256()` | ✅ 검증됨 |
    | **bgutil** | **없음** (GitHub 자동 생성 zipball) | — | ⚠️ **예외** |

    **bgutil 예외 (공식 예외)**: 업스트림이 체크섬 파일을 배포하지 않아 검증이 **구조적으로 불가능**하다.
    이 경우 무검증을 **조용히 통과시키지 않고** F12에 아래를 반드시 남긴다:
  - `planner`: `[bgutil...] UNVERIFIED: no upstream checksum published (GitHub auto-generated zipball) — 실행 검증으로만 확인`
  - `downloader`: `[bgutil] UNVERIFIED: no sha256 source (install relies on execute-verify + is_stale only)`
  - `downloader` 완료 라인: `sha256: UNVERIFIED` (예전의 `none...` 표현 대체)

    방어선은 **후행 검증 2중**이다: ① `Verifier.verify_binary()` 실행 후 버전 문자열 대조
    ② 다음 기동 `manifest.is_stale()`의 파일 실존 + 버전 재확인.
    상류가 체크섬을 배포하게 되면 즉시 `_fetch_release_sha256()` 경로를 태우면 된다.

    **GitHub `digest` 필드는 신뢰하지 않는다** — 릴레이가 채우는 관찰 정보이며,
    공식 체크섬 파일(`SHA2-256SUMS` / `checksums.sha256`)만 단일 진실로 쓴다.
- [ ] 28. **FFmpeg 동적 수급 계약과 아키텍처 매핑 (v3.8.4)**: `components_registry.py`의 FFmpeg 수급은 공급자 API를 매 트랜잭션 재해석한다 — 버전·URL을 하드코딩하지 않음.

    | 항목 | 계약 |
    | --- | --- |
    | Windows/Linux 공급자 | `BtbN/FFmpeg-Builds` `releases/latest` 단일 API |
    | Windows 자산 | `<...>-win64-gpl.zip` / `-winarm64-gpl.zip` (static, non-shared) |
    | Linux 자산 | `<...>-linux64-gpl.tar.xz` / `-linuxarm64-gpl.tar.xz` (static) |
    | 아키텍처 매핑 | `_normalize_arch`: `x86_64`/`amd64` → `amd64`, `aarch64`/`arm64` → `arm64`, 그 외 `ValueError` |
    | 무결성 | GitHub asset `digest` 필드는 **존재하지 않는다** — 별도 `checksums.sha256` 텍스트를 받아 정확한 basename 매칭으로만 SHA-256을 얻는다 |
    | zip 배제 | `.7z`/`.rar`/`.zst`는 7z 의존 회피를 위해 후보에서 제외한다 (`py7zr`류 L0 유입 금지) |
    | macOS 공급자 | `formulae.brew.sh` bottle. SHA-256 필수. `cellar` 메타데이터로는 **선제 거부하지 않고**, 최종 판정은 `_verify_ffmpeg` 실측 실행에 위임 |
    | macOS 정적 폴백 | **존재하지 않음.** evermeet.cx는 Apple Silicon 빌드를 제공하지 않는다 |
    | 전개 | ZIP은 정규화 경로 prefix 검사, tar는 `filter="data"`. `TarError`는 `ValueError`로 정규화 |
    | 설치 | `bin_incoming` → `bin_backup` → `os.replace` 로 교체하고 실패 시 backup 복원. `ffmpeg`·`ffprobe` 둘 다 필요 |
    | 기록 | `_record_provision_plan`이 `ProvisionManifest.load/save` + `ComponentRecord`로 감사 기록 (best-effort) |

    진행 틱은 `_ffmpeg_progress_event`(`component_id="ffmpeg"`, `is_progress=True`)로, 마감은 `_ffmpeg_done_event`(`is_progress=False`)로 발행한다 — 이 두 플래그가 브리지(TUI/F12)의 동일 라인 제자리 갱신을 성립시킨다.
- [ ] 29. **런타임 아카이브 전개 무결성 (Node.js/NPM 참수 금지) (v3.9.0)**: 외부 아카이브 전개 시 단일 실행 파일만 임의 색출해 승격시키는 행위는 의존 라이브러리(`lib/`)가 필요한 런타임에서 전면 금지됨.
  - `ffmpeg`는 중첩 디렉터리(`Cellar/.../bin`) 평탄화 승격 대상이지만, `node`는 실행 셸 스크립트(`bin/npm`)가 참조하는 내부 엔진(`lib/node_modules/npm/`)을 반드시 원본 계층 그대로 보존해야 함.
  - 런타임 모듈 전개 시 디렉터리 루트를 온전히 보존하지 않고 바이너리만 솎아내는 편의적 축약 전개는 엄격히 금지됨.
- [ ] 30. **수급 워커 단일 조회 및 마감 이벤트 TUI 관통 보장 (v3.9.0)**: `UpdateWorker` 및 프로비저닝 파이프라인은 대역폭 낭비와 UI 상태 동결을 방지하기 위해 다음 두 규칙을 강제함.
  - `mgr.ensure_all()` 호출 시 반드시 `stale_only=True`를 강제함. 정상 기동 중 검증 완료된 패키지를 무조건 전수 재다운로드(`stale_only=False`)하여 트래픽을 낭비하는 것을 금지함.
  - `_provision_cb`의 TUI 노출 판정(`show`) 조건에 `status in ("OK", "DONE")`을 반드시 포함함. 성공/마감 이벤트를 오류 상태가 아니라는 이유로 필터링하여 TUI에 `100% RUN` 상태가 화석처럼 고착되는 렌더링 누수를 영구 차단함.
- [ ] 31. **TUI 칼정렬 인덴트 보존 (format_log_line rstrip 원칙) (v3.9.0)**: 콘솔 조판 레이어(`format_log_line`)는 사용자가 의도한 좌측 정렬 공백(예: `"  0%"`)을 임의로 훼손해서는 안 됨.
  - `clean_msg = str(msg).strip()` 사용을 영구 금지하고, 반드시 우측 개행 및 공백만 제거하는 `clean_msg = str(msg).rstrip("\r\n ")`을 적용함.
  - 유니코드 표준 공백(`\u00a0` 포함)을 무차별 제거하여 `0%`와 `100%`의 게이지 시작 좌표가 어긋나는 시각적 지터링을 원천 방지함.
- [ ] 32. **macOS 격리 수급 호스트 승격(Bootstrap) 계약 (v3.9.0)**: Homebrew Bottle이 고정 경로 `LC_LOAD_DYLIB` 및 미설치 dylib 부재로 실행 검증(`_verify_ffmpeg`)에 전멸했을 때, 임의의 미검증 외부 아카이브로 도피하지 않음.
  - 1차: `DYLD_FALLBACK_LIBRARY_PATH`로 아카이브 내 동봉 `lib/`를 주입해 실행 프로브를 완수함.
  - 2차: 최종 실패 시, 호스트 시스템(`/opt/homebrew/bin/ffmpeg` 등)에 이미 존재하는 '정상 실행 검증된 바이너리'를 앱 격리 저장소(`writable_base()/ffmpeg/bin/`)로 원자적 복사(승격)하여 앱 단독 자산화함.
  - 호스트 바이너리 승격 시에도 `_verify_ffmpeg` 검증은 필수이며, 승격 실패 시에만 `emit_error_standard` 규격을 통한 명시적 FAIL로 파이프라인을 닫음.
- [ ] 33. **로그 저장 전량성과 뷰 제자리 갱신의 직교 분리 (v3.9.0)**: "F12/히스토리 전량 기록"과 "진행률 제자리 갱신"은 상호 배타적이지 않다.
  - CLI 명령어 원문(`$ cmd`), HTTP 트랜잭션, 아카이브 전개, 검증 실패 원인 등 저수준 시스템 행위는 영구 스토리지에 무삭제 순차 기록되어야 함.
  - 그러나 GUI 뷰(`VerboseLogWindow`) 및 메모리 링 버퍼(`_full_log_buf`)에서 다운로드 진행률 틱(`is_status=True` 또는 `component_id` 보유)을 단순 개행으로 무차별 적재하는 행위는 엄격히 금지함.
  - F12 창이 열려 있을 때는 `win.append(..., component_id)`를 통한 실시간 제자리 치환을, 창이 닫혀 있을 때는 `_full_log_buf`의 상태 줄 스냅샷 치환을 강제하여 F12 오픈 시 수천 줄의 게이지 잔해가 덤프되는 뷰 폭발을 방지해야 함.
- [ ] 34. **re-export 심볼 보존 및 F401 린트 자동 삭제 금지 (v3.12.4)**: 하위 모듈이 타 계층 심볼(예: `pot_server.py`의 `DEFAULT_HOST`, `DEFAULT_PORT`)을 재수출하는 경우 `__all__`을 명시하여 F401 자동 삭제로 인한 `ImportError` 런타임 크래시를 원천 차단. 호출부는 가급적 원천 모듈(`po_client.py`)을 직접 import.
- [ ] 35. **워커 스레드 예외의 F12 Traceback 강제 발행 (v3.12.4)**: `_POTWorker` 등 QThread의 `run()` 최상위 예외 블록(`except Exception`)에서 예외 문자열만 `outcome`에 격리하고 버스에 남기지 않는 은폐 패턴 절대 금지. 반드시 F12 전용 채널(`log_f12_cli`, `raw_log.raw` 등)로 전체 Traceback을 물리적으로 발행해 진단성 유지.
- [ ] 36. **스폰 인자 딕셔너리 방어적 초기화 (v3.12.4)**: `daemon_spawn_kwargs` 등 플랫폼 HAL에서 옵션(`use_no_window=False`)에 따라 빈 dict가 반환될 수 있으므로, OS 종속 키 조작 시 `kw["creationflags"] |= ...`가 아닌 `kw["creationflags"] = kw.get("creationflags", 0) | ...` 방어적 패턴을 강제하여 `KeyError` 방지.
- [ ] 37. **테스트 하네스의 실제 런타임/시그널 검증 의무 (v3.12.5)**: `inspect.getsource()` 문자열 grep 및 가짜 자작 클래스(`_View`)를 통한 단언 날조(Sham Test) 영구 금지. 프로덕션 객체의 상태 머신과 시그널을 직접 검증해야 함.
- [ ] 38. **스모크 테스트의 비동기 워커 생존 및 논블로킹 해제 계약 (v3.12.5)**: `scripts/smoke_test.py`는 `_startup_coord._state`, `_pot_manager` 바인딩 및 이벤트 펌핑을 통해 백그라운드 크래시를 감지해야 하며, `win.close()`(모달 블로킹) 호출 절대 금지, `cancel()` + `deleteLater()` + `processEvents()`로 1초 내 안전 회수 보장.
- [ ] 39. **오류 로그 새니타이징 및 TUI 컬럼 파괴 방어 (v3.12.5)**: `emit_error_standard` 등 오류 발행 계층은 메시지 내 구분자(`│`) 및 개행(`\r`, `\n`)을 공백(`" "`)으로 치환하여 TUI 4컬럼 조판 규격과 단일 라인 불변식을 절대 훼손하지 않아야 함.
- [ ] 40. **연령제한 풀포맷 분석 및 PO 토큰 위임 보장 (v3.12.6 → F3 개정)**: PO 토큰이 필요할 때 토큰을 공급하는 주체는 **수급 플러그인**이다(ADR-008). 앱은 `extractor_args`에 `po_token`·`visitor_data`를 직접 주입하지 않는다 — 클라이언트 추측이 순정 폴백을 덮어써 연령제한 영상이 360p(포맷 18)로 다운그레이드되던 결함을 구조적으로 차단한다. 연령제한 영상에서 `web_creator` 클라이언트가 GVS PO Token 부재로 다운그레이드되지 않으려면 플러그인 수급(F2)이 살아 있어야 하며, 다운로드 전 분석 단계에서도 실제 1080p, 720p 등 풀포맷(`v_list`)을 확보하여 UI 콤보박스와 로그에 정상 표출해야 함. 구 `_apply_pot_opts` 직접 주입은 F3에서 삭제됨.
- [ ] 41. **POT 서버 프로세스 수명 보존 (v3.12.6)**: `_POTWorker._cleanup`에서 정상 바인딩 성공(`outcome[0] == True` 및 abort 아님) 시에는 `self._server_proc`를 종료하지 않고 `POTManager`로 핸들을 이관하여 상시 유지해야 함. 워커 스레드가 정상 종료될 때 자기가 띄운 서버를 즉시 `kill_tree`하여 토큰 수급 통로를 파괴하는 회귀 절대 금지.
- [ ] 42. **인프로세스 로더 모듈 캐시 불변식 (v3.12.6 → F10 개정)**: 앱 코드에서 `del sys.modules[...]`·`pop`·`clear()`로 모듈 캐시를 파괴하지 않는다. 런타임에 캐시가 파괴되면 `YoutubeDL._ies`가 빈 목록(`[]`)으로 초기화되어 `No suitable extractor found for URL` 치명적 결함이 발생한다(구 `pylib_bootstrap.py` 실측 — 모듈은 F10에서 삭제됐으나 결함 유형은 `inprocess` 로더에도 동일하게 적용된다).
- [ ] 43. **작업 큐 경계 개행 불변식 (v3.13.0 BUG-25 전면 개정)**:
  - **규칙**: `add_concise_task_separator()`는 **분석이 실제로 도는 신호(`run_analysis`) 1곳에서만** `QTextCursor.insertBlock()` 1회 = 개행 한 줄을 삽입한다. **판정은 하지 않는다.**
  - [용어] 이전 "빈 줄(여백)" 표현은 **잘못이었다.** 실제 메커니즘은 개행이며, "여백"으로 읽히면 상시 유지되는 tail padding(`TAIL_PADDING_BLOCKS = 2`)과 혼동된다. "개행"으로 통일한다.
  - [폐기 — v3.12.7의 종료 지점 호출 3곳] `on_analyze_success` / `on_analyze_error` / `on_download_finished`의 개행 호출을 모두 제거했다. 종료 지점은 separator가 **동기**인데 ANAL 결과는 **비동기**(raw_log → 데몬 디스패처 → QueuedConnection)로 도착하므로, "살아있는 analyzing을 덮어쓰지 않도록" 판정이 필요했다. 그 판정이 **결과 줄 수**에 의존해 재생목록(2줄) 사이 개행이 사라졌다.
  - [확정 원칙] 개행 여부는 로그 내용(몇 줄이냐/무엇으로 시작하냐)이 아니라 **로직이 내보내는 신호**로 정한다 (§3-48).
  - [동작 순서] 개행 → `analyzing...`(그 줄에) → 결과(덮어씀). 이 순서만으로 "한 행 = 한 정보"와 "큐당 개행 1줄"이 동시에 성립한다.
  - [실패는 그 작업의 일부] 실패해도 개행을 넣지 않는다. `RUN → FAIL`은 같은 큐다. 실패 뒤의 개행은 **다음 분석 기동 신호**가 넣는다.
  - [멱등성] 직전 버퍼 항목이 이미 구분자면 중복 추가하지 않는다. 이 판정은 로그 내용이 아니라 **버퍼 구조**에서 나온다.
  - [예외 — 제약] 다운로드 진행 중에는 개행을 넣지 않는다(동시 큐 금지). 판정이 아니라 제약이다.
  - [회귀 방지] `test_queue_boundary_has_single_origin`이 `add_concise_task_separator()` 호출이 `main_window.py` 전체에서 **정확히 1곳**임을 고정한다.
- [ ] 44. **POT prewarm 무조건 기동 — 게이트 유일 경로 (v3.12.7)**: `MainWindow._on_update_check_done()`은 deps가 정상 판정되면 `pot_manager.ensure_ready("prewarm")`을 **무조건** 호출해야 한다. `pot_status`나 bgutil 상태로 조건 분기 금지.
  - [왜] READY 게이트 조건 `can_emit_ready()`는 `deps_ok and pot_ready`이고, `pot_ready`를 세우는 **유일한** 경로가 prewarm → `report_pot("staged")`다.
  - [실측 사고] v3.12.7에서 `if pot_status == "OK"` 조건을 넣어 bgutil 빌드 필요(`WARN: build needed`) 상태에서 prewarm을 건너뛰었고, 그 결과 `pot_ready`가 영영 False가 되어 **READY 게이트가 영구히 닫혔다**(deadlock). 빌드 그 자체를 prewarm이 수행하므로 "빌드가 필요하니 보류"는 논리적으로 모순이다.
  - [회귀 방지] `test_pot_prewarm_starts_regardless_of_bgutil_status` / `test_pot_prewarm_not_started_twice`가 이 불변식을 고정한다.
- [ ] 45. **first-run 판별은 dependency state와 분리된 정책 계층이 소유한다 (v4.0.0 목표)**: `is_first_run()`의 설정 파일 존재 단독 판정을 폐기한다. `HealthAuditor`는 디스크 사실만 수집하고 `StartupStateResolver`가 `manifest.json` 존재·스키마·HealthReport·사용자 설정 상태를 조합한다.
  - `dl_config.json`만 삭제되고 manifest와 의존성이 정상이면 FIRST_RUN이 아니다.
  - manifest와 필수 의존성이 모두 없으면 FIRST_RUN이다.
  - manifest가 있어도 의존성이 누락·손상되면 DAMAGE 또는 UPDATE다.
- [ ] 46. **의존성 판정 status 2중 계약 (v3.12.7)**: `check_deps()`가 미설치를 보고할 때 status는 `_missing_status()`가 결정한다 — first run이면 `FETCH`(흰색, 곧 수급함), 아니면 `FAIL`(빨강, 장애). 판정 결과 자체를 "조용히 OK"로 바꾸지 않는다.
  - 게이트는 `FETCH`도 차단 사유로 삼는다(`deps_failed.emit`의 `("FAIL", "FETCH")`).
  - 표기만 중립이고 **동작은 `FAIL`과 동일**하다 — 첫 실행에 입력을 열어선 안 된다.
  - [금지] first run에서 deps 검사 라인을 TUI에 발행. `FETCH` 라벨 대신 **곧바로 progress bar(수급 진행)** 가 대체한다.
- [ ] 47. **F12 = 원문 창고, 진행률 제외 (v3.12.7)**: `raw_log._dispatch()`의 `to_f12 = not event.is_progress` 분기를 되돌리지 않는다. `is_progress=True` 이벤트는 F12 구독자·`full_events` 링·`log_history` 어디에도 적재하지 않는다.
  - [왜] F12의 존재 이유는 CLI/Network **원문** 보관이다. 의존성은 병렬 다운로드(`max_concurrent=5`)되므로 0.15초 하트비트가 쌓이면 4개 컴포넌트 바가 섞여 어느 것인지 알 수 없고, 정작 "어떤 URL을 받았고 어떤 명령을 돌렸는지"를 가린다.
  - 진행률은 TUI에서 `component_id`로 제자리 갱신되므로 F12에서 잃는 정보가 없다.
  - [금지] 진행률 라인을 F12에 "중복 없이 1줄"만 남기는 것. 버퍼 치환 최적화일 뿐 판독성 결함을 해결하지 못한다.
  - `is_progress=False`인 상태 전이(`ytdlp installed`, `download failed`)는 F12에 **남아야** 한다.
- [ ] 48. **출력된 로그로 판정식 세우기 금지 (v3.13.0 BUG-26)**: TUI에 출력된 로그 문자열을 읽어 앱이 어떤 행동을 결정하는 것을 금지한다. 옵저버·발행-구독·이벤트 기반 아키텍처를 따른다.
  - [원칙] 로그는 **최종 발행물**이다. 사람이 읽는 결과이지 앱이 참조할 상태가 아니다. 판단이 필요하면 **발행자가 그 사실을 플래그로 실어 보낸다.**
    - 큐 경계 → `add_task_separator()`를 분석 기동 신호에서 1회 호출 (§3-43)
    - 헤더 생략 → `LogEvent.is_continuation=True` (core가 표현만 한다)
    - 진행 중 덮어쓰기 → `is_status=True`
  - [금지]
    - `line.startswith("[")` / `"in line"` / `line[19:24].strip() == "FAIL"` 처럼 **출력 문자열을 읽어 행동을 결정**하는 것(렌더·색상화의 내부 계산은 예외)
    - "이전 줄과 태그가 같으면 묶는다" 류의 **묶음/그룹 추론 규칙**을 새로 만드는 것
    - 판정이 필요하면 그 사실을 **`LogEvent` 필드로 선언**하고 뷰는 표현만 한다
  - [회귀 방지] `test_continuation_blanks_header_but_keeps_width`(헤더 생략이 플래그로만 결정됨)와 `test_queue_boundary_has_single_origin`(개행 호출이 1곳)이 이 불변식을 고정한다.
- [ ] 49. **오류는 분류된 사건으로 전파 (v3.13.0 BUG-27)**: `AnalyzeWorker.error_occurred`는 `Signal(str)`가 아니라 **`error_log_handler.AnalysisError`(분류코드 + 원문)** 를 실는다. 소비자는 `err.code`만 읽고 문자열을 파싱하지 않는다.
  - [왜 — 실측] 종전 구조는 `Signal(str)` → 뷰의 `_needs_pot_retry(err_msg)`가 문자열을 다시 읽어 POT 재시도 여부를 정했다. 쿠키 팝업도 `"members-only" in err_msg`로 판단했다. 즉 **발행자가 문자로 뜻을 표현하고 소비자가 재해석**했고, 문구가 바뀌면 판정이 조용히 깨졌다.
  - [해결 — SRP] `core/diagnostics/error_log_handler.py` 신설. 그 모듈의 책임은 세 가지뿐이다: ① `ErrorCode` taxonomy ② 예외 원문 → 코드 매핑(`classify`) ③ 코드 → TUI 1줄(`AnalysisError.summary`). 포맷·버스·F12 저장은 그 모듈의 일이 아니다.
  - [TUI/F12 분리] TUI는 `'<원인> → <조치>'` 한 줄(≤55자), 원문은 `to_tui=False`로 F12에 전량 보존(§3-47). 실측: HTTP 404 줄이 **111자 → 62자**로 줄었다.
  - [금지] `err_msg`/`ex_str`에 마커를 `in`으로 찾는 판정. `components_registry.py`의 바이너리 판정(`if "gpl" not in low`)처럼 **입력 데이터**를 다루는 것은 범위 밖이나, **로그 출력을 읽어 행동을 정하는 것**은 금지다.
  - [회귀 방지] `test_error_codes_cover_observed_failures` / `test_classify_keeps_original_for_f12` / `test_cookie_popup_covers_membership_and_age`(문자열 마커가 코드에 없음을 단언)가 고정한다.
- [ ] 50. **취소 상태 live 공유 (2026-10-07 실측)**: `DownloadWorker.state` property는 매번 새 dict를 반환하지 않는다. `_live_state` 단일 객체를 공유하고 `_on_canceled`/`_on_skip`이 그 객체를 직접 갱신한다. ctx는 그 참조를 든다 — 스냅샷이면 hook 틱이 취소를 영원히 못 본다 (ESC 무반응 실측).
- [ ] 51. **배치 분모 누적합 (2026-10-07 실측)**: `_done_base`에 완료 파일 total을 누적하고 매 틱 `(base+done)/(base+total)`로 합산한다. total 미상 시 직전값 동결, 결과는 `max(pct, _last_pct)` 클램프. 스위치 1틱만 합산하고 이후 per-file로 돌아가는 회귀 금지 (98~99% 동결 실측).
- [ ] 52. **진행 슬롯 닫기 (2026-10-07 실측)**: finalize는 결론 전에 `close_slot`(`is_progress=True`, 줄 없음, F12 미적재)으로 바 슬롯을 제거한다. 성공 바 잔류(99% 동결) 금지. 미추적 슬롯 닫기도 stray 줄 없이 조용해야 한다.
  - [롤백 2026-10-10] 유지(retain) 정책은 다음 작업 시드가 옛 블록을 덮어쓰는 회귀를 냈다 — 추적 유지는 곧 재사용이다. 제거로 원복한다. 배선 점검 결과 close-miss는 새 줄로 안전 폴백하므로 닫기가 유일한 격리 수단이다.
- [ ] 53. **수치 문자열 절단 금지 (2026-10-07 실측)**: 폭 맞추기 위한 앞자리 슬라이스(`s[-8:]`) 금지. 짧으면 `rjust`, 길면 그대로 둔다 — `"0.10 MB/s"`가 `".10 MB/s"`로 mangling되던 결함. 값 정확성이 폭보다 우선한다.
- [ ] 54. **취소 정리 배선 (2026-10-07 실측)**: hook 틱에서 `tmpfilename`/`filename`을 `ctx._last_tmpfile`에 기록하고 항목 시작 시 리셋한다. dispatch 취소 양 경로(`"canceled"` 반환 + `UserCanceledDownload` raise)에서 `_cleanup_canceled_tmp`를 호출한다. VOD만 삭제하고 live(`is_live_hint`) 부분저장은 보존한다. 레거시에도 없던 배선이었음 (단절이 아니라 미구현).
- [ ] 55. **취소줄 단일 소유 (2026-10-07 실측)**: 즉시 피드백 줄은 `abort_download` 1건이 소유하고, finalizer는 `ABORT` 재발행 없이 `batch finished` 결론만 남긴다. 중복 취소줄 금지.
- [ ] 56. **속도는 음수가 아니다 · 게이지는 완료라 말하지 않는다 (2026-10-08 실측 A·B)**: `SpeedWindow` 표본은 **스트림별** 누적바이트다. yt-dlp이 399(2GB) → 251(18MB)로 넘어가면 `downloaded_bytes`가 0으로 돌아가므로, 스트림 전환 시 `speed_win.reset()`을 부르고(reset 호출부 = `emit_progress_tick` — docstring이 약속했으나 실제 호출이 없었다) `speed()`는 음수를 0으로 본다. 실측 `-178412114.77 B/s`. 분모(`total_bytes`)가 없는 스트림에서는 pct를 동결하되 **100%는 남기지 않는다** — 99.9로 클램프(게이지가 다 받았다고 100초간 말하며 2GB가 오던 결함). 완료 표시는 완료 줄의 몫.
- [ ] 57. **표시 ID는 단일 출처 `_display_id()` (2026-10-08 실측 C)**: 카드·표는 같은 포맷에 같은 문자열을 보인다. 숫자 접미사 제거(`base_format_id`)는 표시에서 **금지** — 포맷 표가 그 접미사를 붙여 보여주므로(`251-21`) 카드가 접으면 카드가 표에 없는 ID를 제시한다. 실측 카드 `(401·251)` · 표 `251-21` · 완료줄 `[244+251-21]` 3갈래. 열폭 산출(`_dual_audio_cells`)과 렌더(`_cells`)도 이 함수만 부른다 — 다르면 오디오 열이 접미사 길이만큼 어긋난다. 매칭은 항상 행 원본 ID로.
- [ ] 58. **사용자 데이터로 만든 glob 패턴은 escape 한다 (2026-10-08 실측 D)**: 영상 제목은 `[26.10.01] … [xfjwwR_SNYM]` 처럼 `[]`를 담아 glob이 문자 클래스로 해석하고 0건이 난다 — 취소 후 241MB `.part`가 남았다. `cleanup_temp_files`는 `glob.escape(base) + "*"`. escape 없이 패턴을 조립하면 조용히 아무것도 못 지운다 — 실패가 안 보이는 게 가장 나쁘다.- [ ] 59. **행 기하는 뷰모델이 산출하고 전부 공유한다 (2026-10-09 실측, §12 · 2026-10-17 갱신)**: 행 높이는 `theme.TUI_ROW_H` 단일 상수이고, 행↔y 매핑은 `LogRowModel`/`RowDelegate`(`log_row_view.py`)가 소유한다. `y = row * ROW_H` 직산식이 그 밖에 존재하지 않는다. overlay·hitTest는 매핑 API(`row_at` 등)만 호출한다. (구 `TuiTextDocumentLayout`은 Y-2c4 QListView 이관으로 삭제 — YAGNI.) 위반 시 visual-row 분리(§12.4)가 깨진다.
  - [회귀 방지] `git grep -n "ROW_H" -- minint/ui` (theme 정의 + 레이아웃만), `git grep -n "blockNumber() \*" -- minint/ui` (0건).
- [ ] 60. **레이아웃 생성자에 문서를 넘긴다 (2026-10-09 실측)**: `QAbstractTextDocumentLayout(doc)` — QObject 부모로 넘기면 `document()`가 null로 남아 기반 헬퍼(`blockWithMarkerAt`)가 null 문서에서 `firstBlock()`을 밟아 hover 즉시 사망한다 (lldb 확정). Python 래퍼는 배선처가 보관하고 (`console._row_layout`), 폭 클로저는 weakref로 끊는다 (순환 teardown 크래시).
- [ ] 61. **변경은 repaint를 예약한다 (2026-10-09 실측)**: `documentChanged`에서 바뀐 블록은 `updateBlock`, 삭제가 있으면 전체 `update`를 발행한다. 안 보내면 repaint 자체가 예약되지 않아 버퍼만 자라고 클릭·Alt+Tab 강제 repaint 때만 살아난다 (stock은 발행하므로 F12만 정상으로 보이는 비대칭). 줄 조판도 eager — C++ 소비자(cursor rect 등)가 미조판 줄을 밟으면 기동 40% 세그폴트. 조판 세션 중 draw 호출도 세그폴트 (endLayout 후 그리기).
- [ ] 62. **terminate() 금지 — 협력 종료 3종 세트 (2026-10-09 실측, 2026-10-24 갱신)**: `wait(2000)`은 GUI를 묶고, `terminate()`는 네트워크 I/O 중 스레드를 죽여 인터프리터 데드락(앱 프리징)을 일으킨다. **2026-10-24 재실측: pthread_cancel된 스레드가 GIL을 쥔 채 사라지면 GIL이 영원히 반환되지 않아 전 스레드가 `take_gil`에서 멈춘다** — 증상은 "느려짐"이 아니라 영구 정지이고, 간헐성은 terminate 타이밍이 GIL 보유 구간과 겹칠 때만 터지기 때문이다(`pot_coordinator.cancel()`이 이 조항을 위반해 pytest 배치가 2~3회당 1회 멈췄다 → `26a3d0f4`). #5 좀비 패턴에 협력 수단을 더한다: ① 명시 `_canceled` 플래그 (`requestInterruption`은 미기동 스레드에 안 박힘 — 실측), ② probe당 30초 벽시계 (daemon 스레드, 초과분 미상 처리), ③ finished 때 좀비 회수(`TaskManager._cleanup_zombies()` / `controller._zombie_analyzers`) + 현행 워커 보존(sender 확인). 종료 시에만 유한 대기. (구 `_reap_zombie()` 명칭은 리팩토링으로 사라짐.) **오버라이드 금지**: `_POTWorker.terminate()`·`DownloadWorker.terminate()`는 죽은 껍데기라 삭제했고, 마지막 실사용처였던 `scripts/smoke_test.py`는 `cancel()`+`wait(2000)`으로 바꿨다 — 이제 저장소에 `terminate()` 호출도 오버라이드도 0건이다.
- [ ] 63. **긴 루프는 매 항목 heartbeat (2026-10-09 실측)**: 45초 워치독은 정지 판정이지 작업 상한이 아니다. heartbeat 없이 51개 probe를 돌리면 진행 중인데 "no progress" 오탐으로 죽는다. 루프 1회전당 `activity.emit()` 1회가 계약.
- [ ] 64. **진행바는 타겟별 + 비행 중 99.9 + finished 100 (2026-10-09)**: 타겟 전환에 0 리셋 (배치 누적 폐기 — 배치는 결과줄 몫), 타겟 내 단조, 분모 불명 동결 + 99.9 상한 (가짜 100 방지), 100은 finished 확정 틱이 찍는다. 바줄 제목 + 파일 전환 즉시 0 리셋 (전 파일 100 dwell 제거).
- [ ] 65. **작업당 에러 표면 1개 + 방출점 전수 통일 (2026-10-09)**: 개별 ERROR·실패 요약은 F12로, 결론 1줄(`batch finished … → retry (F12)`)이 유일 표면. 모든 방출점은 `emit_error_standard(원인, 원문)` — 원문은 detail 보존, TUI는 원인→액션만. F-string 원문 덤프(`f"... error: {e}"`) 금지.
- [ ] 66. **틱은 1블록만 고친다, reflow는 폴백 (2026-10-09 실측 S1)**: 4000줄 버퍼에서 틱당 reflow는 242ms(10Hz면 코어 24%) — 선형이라 세션이 길수록 악화된다. 진행줄은 userData component_id로 블록을 찾아 1블록만 재렌더한다. 렌더 함수는 reflow와 공유(`_render_entry`) — 두 경로가 어긋나는 순간 BUG-22류가 부활하므로 별도 렌더 금지. 개행 msg·미발견·예외는 reflow 폴백 + 블록수 tripwire. **2026-10-25 재실측 (모델 기반 콘솔)**: 60인 배치·4,096행에서 틱 1회 23.94ms였다 — `_live_row_index`가 행마다 `QModelIndex`를 만들어 `data()`를 왕복했기 때문이다(조회 1회 5.62ms). `LogRowModel._rows` 직접 순회로 바꿔 **1.29ms/tick (18.6x)**, 조회 0.14ms. 예산 테스트 `test_live_row_lookup_is_under_budget_at_full_buffer`(2ms). 잔여 측정: `append` 3.54ms/line at 4,096행 — `scrollToBottom()`의 동기 레이아웃 비용이며 실사용 유입률(수십 line/s)보다 여유가 커 미수정.
- [ ] 67. **엔트리는 행 그룹이다 — 병렬 버퍼 금지 (2026-10-09 실측 S1, 2026-10-25 D-2 완료)**: 엔트리 deque(`_buffer`)와 행 모델을 나란히 두면 추방·필터 때 두 진실이 어긋난다 — 실측(cap=6): 엔트리 13 vs 행 6, `_sync_rows_for_entry`가 범위를 벗어나 조용히 no-op, 새 틱이 화면에서 사라졌다. 이제 **행만 저장한다**: 같은 엔트리의 행은 `Row.group`이 같고 연속이며, 엔트리 단위 수술은 `group_bounds`/`group_runs`로 경계를 잡고 `_replace_group()` 단일 출처로 재빌드한다. 엔트리 dict는 발행 시점의 빌드 레시피일 뿐 보관하지 않는다 — 보관하면 그 순간 복사본 truth가 된다. (구 `_buffer`·`_row_counts`·`_entry_index_of_component`·`_sync_rows_for_entry`는 삭제 — 계약은 `test_task_separator.py`·`test_buffer_bound.py`가 고정.) 행 모델을 감싸는 별도 저장소 클래스도 두지 않는다 — 콘솔이 `LogRowModel`을 직접 소유한다 (구 `LogStore`·`LogJournal` 삭제, 2026-10-26).
- [ ] 68. **좀비는 침묵한다 (2026-10-09 실측)**: 취소된 워커의 비행 중 완료분은 발행 금지 — `report()` 진입부 가드 + 시작 전 취소면 `(0/N)`도 금지. 늦은 틱이 새 세션 줄에 끼면 상태 블록 bookkeeping이 옛 위치에 고착된다 (연타 취소→재입력 재현). heartbeat 침묵도 동일 — 좀비가 새 세션 워치독을 연장하면 오탐을 막을 수 없다.
- [ ] 69. **audio_only는 추출 후처리로 완성된다 (2026-10-09 실측)**: `bestaudio` 선택만으로는 원본(webm/opus)이 그대로 떨어진다. `FFmpegExtractAudio`를 컨테이너 선택과 연동한다 (mp3·m4a 변환, webm 원본 유지, 구 값은 mp3 폴백). UI 약속("extract MP3")과 후처리 분기는 같은 커밋에서 — 약속만 있고 분기가 없는 상태가 실측 결함이었다.
- [ ] 70. **작업 블록 브랜드 1회 (2026-10-09 실측)**: 하나의 작업은 브랜드 태그를 한 번만 낸다. opener(분석 타이틀·▪ 배치줄)가 브랜드를 맡고 스펙·진행·경고·결론 후속줄은 `is_continuation=True` 선언으로 TAG를 비운다. 렌더러가 이전 줄을 읽어 묶는 추론 금지 (§12-48) — 판정은 발행자가 한다. F12/파일 토큰은 유지.
  - [회귀 방지] `test_brand_once`(opener 유지·후속 블랭크·F12 유지·라이브 틱 유지).
  - [함정] 진행 슬롯은 같은 블록을 덮어쓰므로 시드 1회만 비워도 되지만, 틱 합성줄도 동일하게 비운다 — 슬롯 재생성 시 태그가 부활하는 것을 차단한다.
- [ ] 71. **행은 1개 = 1줄, 텍스트는 줄을 나누지 않는다 (2026-10-10 실측 · 2026-10-17 갱신)**: 행 높이는 `theme.TUI_ROW_H` 고정이고, `RowDelegate`가 행당 정확히 1줄을 그린다(QListView는 텍스트를 wrap하지 않는다). 좁은 viewport에서 줄이 2개 이상으로 쪼개지면 후속 줄이 다음 행 TAG 영역에 겹쳐 글리프가 깨진다(녹음 2026-10-10 032448.mp4 — 리사이즈 드래그 중 YOUTUBE 장제목 줄 겹침, 구 QTextDocument 레이아웃 협폭 1블록 3줄 실측).
  - [구 경로] `TuiTextDocumentLayout`(Y-2c4에서 삭제)은 블록 `textOption`에 NoWrap을 직접 박아 줄 나눔을 막았다. 모델/뷰 이관 후에는 이 문제가 구조적으로 사라진다 — 위젯이 텍스트를 wrap하지 않는다.
  - 넘침분 표시는 뷰의 일이 아니다 — 초과분은 발행점 캡(E-1)이 자르고, 나머지는 위젯 끝에서 클립되며, F12/파일이 원문을 보존한다.
  - [회귀 방지] `tests/test_log_row_view.py`(delegate `sizeHint` 높이 == `TUI_ROW_H`, paint 스모크).
- [ ] 72. **버퍼 구분자와 화면 개행 플래그 동기화 불변식 (2026-10-10 실측, 2026-10-18 갱신)**:
  - **증상**: 분석 도중 취소(ESC 또는 URL 입력창 초기화/수정) 후 다시 URL을 입력해 분석을 시작하면 직전 작업과 새 분석 결과 사이의 공백 개행(1줄)이 사라지고, Start 버튼을 누르거나 창 리사이즈 등으로 `reflow()`가 돌면 개행이 뒤늦게 되살아남 (실측: `SYS RUN MAIN Environment ready` 바로 아래에 `CHZZK [한동숙]`이 공백 없이 붙음).
  - **원인 (버퍼 SSOT와 뷰 플래그 불일치)**: 취소 시 미완료 상태 줄이 걷히며 버퍼 꼬리에 미소비된 구분자(`is_separator: True`)가 고아로 남고, 재분석 시 `add_concise_task_separator()`가 중복 삽입을 막기 위해 조기 반환하면서 후속 개행 보존 플래그를 켜지 않음 → `append()`가 문서 끝의 구분자 공백 블록까지 전부 여백으로 간주하고 지워버림. 버퍼에는 구분자가 온전히 남아 있어 `reflow()` 시 뒤늦게 개행이 나타남.
    - [구현 갱신 2026-10-25] `_pending_blank`/`keep_blank`/`_strip_tail_padding`/`TAIL_PADDING_BLOCKS`는 이미 삭제됐고, D-2로 엔트리 버퍼까지 사라졌다. 현행 계약은 `add_task_separator()` + `_record_entry()` 하나뿐이며, "끝이 구분자면 추가하지 않는다"는 판정은 행 꼬리(`rows()[-1].sep`)로 한다. `reflow()`는 noop이므로 "리플로우가 개행을 되살린다"는 증상 자체가 구조적으로 불가능하다. 계약은 `tests/test_task_separator.py`(38 passed)가 고정.
  - **불변식 및 해결 규칙**:
    1. `add_concise_task_separator()`는 버퍼 끝이 이미 구분자인 경우 버퍼 중복 추가는 건너뛰되, **반드시 후속 `append()`가 개행 1줄을 보존**하도록 보장한다.
    2. `reflow()` 완료 시점 및 `clear_status_line()` / `remove_last_blocks()` 직후에도 버퍼 끝이 구분자라면 동기 렌더와 비동기 리플로우의 상태를 완전 동기화한다.
    3. `_esc_action`에서 `AppState.ANALYZING` 상태일 때 워커 중단뿐 아니라 `console.clear_status_line()` 및 `update_ui_state()`를 즉시 호출하여 콘솔의 잔류 진행 줄과 UI 상태를 깔끔하게 정리한다.
  - [회귀 방지] `tests/test_task_separator.py` (`test_cancel_and_reanalysis_preserves_separator`, `test_drop_trailing_failures_then_reanalysis_preserves_separator`, `test_multiple_cancels_leave_single_separator`, `test_reflow_between_separator_and_append_preserves_blank`).
- [ ] 73. **미분석/취소 URL Start 체이닝 및 분석 데이터 격리 (2026-10-10 실측)**:
  - **증상**: URL 입력 후 분석 도중 취소(ESC)하면 URL 입력창에는 URL이 그대로 남아있으나, 이때 Start 버튼을 누르면 분석 2줄(채널/제목, 해상도/코덱 카드)이 누락된 채 곧바로 다운로드 진행 바(`progress bar`)가 등장하며, 직전 취소 세션의 stale한 `extracted_data`가 `_attach_live_info`에 잘못 전달될 위험이 발생.
  - **원인**:
    1. `toggle_download`는 `state == AppState.IDLE` 여부만 검사하고 `MediaController.parse_targets(raw_in)` 직후 곧바로 `_start_download()`로 직행함. 백그라운드 워커의 상태(`AppState`)와 입력 URL의 메타데이터 분석 준비 상태(Readiness)가 일치하지 않음.
    2. 다운로드 진입부(`_start_download`)는 "도착 시 이미 분석 완료(분석済)"를 전제하고 AppState를 확인하지 않으며, `_attach_live_info`는 `extracted_data`에 의존함.
    3. 취소(`_esc_action`) 시 `extracted_data`와 `base_anim_url`이 초기화되지 않아 미완료 잔여물이 다음 세션에 누출될 수 있었음.
  - **불변식 및 해결 규칙 (방안 A)**:
    1. **Start 체이닝**: `toggle_download()`에서 ENTRY 확정 subset이 아닌 신규/수동 입력 타겟(`parse_targets`)으로 단일 URL이 진입했을 때, 해당 URL이 분석되지 않았거나(`_is_url_analyzed(url) == False`) 취소된 상태라면 깡통 다운로드로 직행하지 않고 `run_analysis()`를 먼저 체이닝하여 반환한다. 분석 카드 2줄이 정상 출력되고 메타데이터가 확보된 후 사용자가 다운로드를 진행한다.
    2. **분석 데이터 완전 격리 (Single Source of Truth)**:
       - `_esc_action()` 및 `on_url_changed()`(입력 클리어 시)에서 `extracted_data = {"info": None, "v_list": [], "a_list": []}`, `base_anim_url = ""`로 리셋하여 stale 데이터의 교차 오염을 원천 차단한다.
       - `run_analysis()` 진입 시에도 `extracted_data`와 `_analysis_failed`를 깨끗이 초기화한다.
       - `_terminate_analyzer()` 호출 시 워커 참조가 없더라도 `_set_analyzing(False)`를 보장하여 analyzing 상태 잔류를 방지한다.
    3. **하위 호환 및 테스트 목 보호**: 테스트 대역(`_DlFake`, `_toggle_fake`) 깨짐 방지를 위해 `hasattr(self, "run_analysis") and callable(self.run_analysis)` 가드를 적용한다.
  - [회귀 방지] `tests/test_analyze_state.py` (`test_toggle_download_chains_analysis_if_not_analyzed`, `test_toggle_download_chains_analysis_if_canceled`, `test_toggle_download_proceeds_when_analyzed`, `test_url_clear_isolates_extracted_data_and_base_url`).
- [ ] 74. **배치 세대 분리와 진행 바 슬롯 재활용 경계 불변식 (2026-10-10 실측)**:
  - **증상**: 동일한 URL을 재입력하여 분석(Enter/포맷 변경) 후 줄바꿈되어 새 카드가 출력된 새 배치에서 Start를 눌렀을 때, 새 배치 아래에 바가 생성되지 않고 직전 배치의 바(`dl_progress`)를 덮어쓰거나 0%로 재활용함 (실측: 1번째 144p 완료 바 위에 2번째 144p 또는 3번째 2160p 틱이 덮어쓰여 2·3번째 배치는 바가 소실됨).
  - **원인**:
    - `_start_download`가 슬롯 굳히기(`detach_batch_slots`) 및 세대 ID 생성(`_dl_epoch += 1`) 여부를 오직 URL 튜플 동등성(`_key != _last_dl_key`)으로만 판정함.
    - URL이 동일하면 재분석(`_analysis_seq`/`_extracted_seq` 증가) 및 줄바꿈 여부와 상관없이 이전 배치의 `_dl_epoch`를 재사용하여 이전 배치의 화면 슬롯을 제자리에서 덮어씀.
  - **불변식 및 해결 규칙**:
    1. **배치 경계 정의**: 한 번의 앱 내 URL 입력 및 분석(`run_analysis`)으로 시작된 작업 단위가 하나의 batch다. 분석이 끝나고 줄바꿈하여 새로 등장한 batch는 무조건 새로운 id의 bar(`_dl_epoch` 증가 + `detach_batch_slots`)를 가져야 한다.
    2. **바 재활용 예외 조건 (단 2가지)**:
       - **예외 1 (녹화 중단 후 재개)**: URL을 유지한 채 라이브 녹화가 중단(`abort_download`, `_last_dl_aborted=True`)된 후, 새 분석 없이 동일 URL로 Start를 눌러 재개하는 경우에만 기존 슬롯(`_dl_epoch` 유지, detach 안 함)을 재활용한다.
       - **예외 2 (다중 다운로드)**: 플레이리스트/배치 타겟은 단일 `spawn_worker` 실행 내에서 동일 `_slot_epoch`를 공유하여 항목별로 바를 재활용한다.
    3. **판정식**:
       `is_same_batch = (_last_dl_key is not None and _key == _last_dl_key and current_seq == _last_dl_seq and _last_dl_aborted)`
       동일 세션 재개가 아니면 무조건 이전 슬롯을 굳히고(`detach_batch_slots`) 새 ID(`_dl_epoch += 1`)를 발급한다.
  - [회귀 방지] `tests/test_analysis_queue.py` (`test_new_analysis_gets_new_bar_even_for_same_url`, `test_aborted_batch_restart_reuses_bar_slot`, `test_four_batches_keep_own_bars`).
- [ ] 75. **다운로드 생명주기 경쟁상태 3종 (2026-10-10 실측)**:
  F12(발행분)와 버퍼(적재분)가 둘 다 맞아도 화면이 틀릴 수 있다 —
  원인은 렌더가 아니라 생명주기 경합이었다. 슬롯 ID·분리 로직은 무죄였고,
  워커 교체·비동기 보류가 범인이었다.
  1. **교체 시旧 무력화**: `spawn_worker`는 이전 워커가 살아 있으면 직접
     취소(`_live_state["canceled"]=True`) + 취소/스킵 슬롯 해제한다.
     `begin_download`의 flag-clear가旧 슬롯에 닿으면 중단됐던 다운로드가
     부활하고 옛 틱이 화면을 어지럽힌다. `wait()`/`terminate()` 금지(§62).
     릴레이 자식은 조용히 정리한다.
  2. **좀비 종료 세대 판정**: `finished` 통지는 현 세대(`_dl_gen`)가 아니면
     UI에 반영하지 않고 F12에만 남긴다 (§68 좀비 침묵). 옛 워커의 뒤늦은
     종료가 새 다운로드의 running을 끄고 입력창을 비우던 오염을 차단한다.
  3. **비동기 보류 단일성**: POT 보류는 소비를 발화보다 먼저 하고, 실행
     중이면 폐기한다(F12 기록). 직접 기동·입력 비움·배치 닫기에서도 stale
     보류를 지운다. POT 준비 신호와 수동 Start가 겹치면 워커가 2개 떴다.
  - [회귀 방지] `tests/test_download_races.py` 6건 — 교체 무력화·좀비 종료
    차단·보류 실행중폐기·IDLE 발화·직접기동 정리·입력비움 정리.
- [ ] 76. **디버깅 안티패턴 3종 (2026-10-10 자인)**:
  회귀를 테스트로만 막지 말고 문서로도 막는다. 아래는 실측 결함을
  장기 미발견하게 만든 디버깅 습관이다.
  1. **발행·적재만 관측**: F12(발행분)+버퍼(적재분)가 맞아도 생명주기·렌더층은
     안 보인다. 화면 증상은 문서 텍스트(`toPlainText`)와 픽셀까지 단언하고,
     추측 전에 F12 진단 한 줄을 먼저 박는다 (확정 후 삭제).
  2. **상호작용을 mock으로 지운 테스트**: `spawn`을 mock하면 워커가 두 개
     뜰 수 없고, ID를 손으로 박으면 운반 체인을 안 탄다. 층별 green이
     합쳐지면 깨지는 버그는 교체·발화 순서 자체를 재현하는 테스트로만 잡힌다.
  3. **조용한 실패와 이론 방어**: `except: pass`·조용한 `return`은 F12 진단을
     불가능하게 만든다. 증거가 이론에 안 맞으면 타임라인 포렌식으로 면죄하지
     말고 재현 경로를 찾는다.
  - [회귀 방지] 본 문서 + `tests/test_download_races.py` —
    테스트가 깨지면 문서를 먼저 읽는다.
- [ ] 77. **WorkerPool 다중 다운로드 동시성 및 TaskCard 불변식 (v4.0.0)**:
  - **TaskManager 동시성 격리**:
    - 동시 다운로드 상한(`max_concurrent`, 기본 2) 제어 및 독립 큐잉.
    - 각 `DownloadTask`는 고유 ID를 가지며 워커(`DownloadWorker`)와 1:1 매핑. 개별 abort/pause/진행률 갱신 신호는 타 태스크와 완전히 격리됨.
    - 작업 완료/취소 시 좀비 수거(`_reap_zombie`) 및 대기열(`QUEUED`) 자동 소비.
  - **TaskCard UI 불변식 (U-4 개정)**:
    - 3줄 고정 카드 (L1 제목 · L2 스펙+경고존 · L3 바+지표+우측 고정 버튼), `TASK_CARD_H = 3 * TUI_ROW_H`.
    - S-4 파이프 버튼 (`» | R | / | L | C | O·E·S | X`), 버튼열 75~100컬럼 고정 — 클릭 zone도 고정 오프셋.
    - 존재 진실은 `_CardLedger` — 콘솔 렌더 인덱스(`_progress_lines`)로 카드 생사를 판정 금지.
  - [회귀 방지] `tests/test_task_model.py`, `tests/test_task_manager.py`, `tests/test_task_card_widget.py`, `tests/test_task_list_view.py`, `tests/test_task_manager_integration.py`, `tests/test_ui_button_wiring.py`, `tests/test_multi_download_concurrency.py`.
- [ ] 78. **이동 후 패치점 전수 (M1 실측)**: 심볼 이동 시 `patch(`/`monkeypatch`/`setattr` + 심볼 grep으로 패치점 전수 갱신. 테이블·함수·테스트더블 3종. 위반 시 조용한 회귀.
- [ ] 79. **발행점 가공 삼중 확인 (E-1 실측)**: msg 가공 시 TUI/F12/file 영향 확인. 분리 필요시 이중 필드. 위반 시 forensic 유실.
- [ ] 80. **동일 내용 연속 억제 (안내 중복 실측)**: 메모리 키 비교, 문서 역독 금지, F12는 매회 보존, 리셋점(새 시도·성공) 명시. 위반 시 TUI 스팸.
- [ ] 81. **파일 직접 기록 금지 (POT 중복 실측)**: dispatcher가 기록하므로 직접 기록은 버스 사망 백업으로만. 위반 시 파일 중복.
- [ ] 82. **폭 함수 단일 출처**: 의미 동일 폭 함수 발견 시 즉시 단일화. 위반 시 드리프트.
- [ ] 83. **ruff 신규 위반 금지**: `--fix` 전 worktree-HEAD baseline 대조. 기존분 방치, 신규분만 수정. 위반 시 무관 churn.
- [ ] 84. **계층 미등록 디렉터리 주의**: census 미집계 디렉터리(`sites/` 등)는 역참조 은폐 가능 — lazy 잔류 명시. 위반 시 은폐.
- [ ] 85. **계약 stub 일자 명시**: stub는 흡수 마일스톤과 함께 기재. 위반 시 죽은 계약 방치.
- [ ] 86. **보고서 문언 편차 선언**: 문자-설계 충돌 시 intent 기록 후 진행.
- [ ] 87. **슬롯 이벤트 파일 제외 인지** (`to_f12 = not is_progress`): 진행줄 파일 부재는 결함 아님. 중복 발행으로 "해결" 금지.
- [ ] 88. **noqa 정직 (2026-10-14 실측)**: `noqa`는 실제 발화 코드만. S110은 except 본문이 `pass`일 때만, 대입·호출이면 BLE001만. `--fix`는 수정 파일·수정 행 범위로만 (전역 실행이 46건 noqa를 뜯은 실측). 위반 시 억제 주석이 거짓말을 한다.
- [ ] 89. **기계 이전 3원칙 (2026-10-14 실측)**: sig 재조립은 원문 round-trip assert, 삽입 즉시 `ast.parse`, fake seam 메서드는 delegate 경유 (coordinator 직접 호출이 fake override를 우회 — overlay 2건 실측). 위반 시 `)):`·`self.self`류 파손 + 조용한 테스트 우회.
- [ ] 90. **def 블록 절단 시 사이 코드 확인 (2026-10-14 실측)**: def→다음-def 절단은 사이 import·`__all__`·상수를 함께 삼킨다 (mid-file import 실측 유실). 절단 후 `git diff`에서 def외 삭제분 전수 확인. 위반 시 import 유실 + self-import.
- [ ] 91. **뷰 콜백에서 이벤트펌프 금지 (2026-10-14 실측)**: 모델 시그널 핸들러 내 `processEvents()`는 중첩 delivery로 순서 역전(틱→시드)을 유발한다. 레이아웃 강제는 `executeDelayedItemsLayout` + 직접 스크롤. 위반 시 시간 역행 렌더.
- [ ] 92. **테마 SSOT (2026-10-16 실측)**: 색 hex 리터럴은 `theme.py`에만. 나머지 코드·QSS는 상수 경유 (`test_theme_ssot.py`가 `minint/{ui,core,control,foundation}` 전수 검사). 위반 시 테마 교체 때마다 전수 손댐.
- [ ] 93. **삭제 전 신호 소비 3면 검사 (G13 승격, 2026-10-16 실측)**: 정의·emit·`.connect()`에 더해 인자 전달(`signal=` 인자)까지 grep + 삭제 후 런타임 테스트 존재. 하나라도 걸리면 삭제 금지 (취소 플래그·릴레이 오판 선례).
- [ ] 94. **테스트 단언 심볼은 삭제 제외 (G1 승격, 2026-10-16 실측)**: 삭제 전 `tests/` 포함 전수 grep. 테스트가 직접 단언·호출하면 계약 유지 (`render_buttons` 유지·`render_batch_buttons` 삭제 선례).
- [ ] 95. **카드 스폰 전 에러는 슬롯 1줄 (2026-10-16 실측)**: bare append 금지. `analysis-error`·`update-verdict` 슬롯 덮어쓰기로 연타 스팸 구조 차단. 위반 시 동일 문구 N줄 누적.
- [ ] 96. **bare stash 금지 (2026-10-16 사고)**: HEAD 비교는 `git show HEAD:path`·worktree로. 빈 트리 `stash`+`pop`이 `stash@{0}`을 건드려 3파일 충돌 (실측). 위반 시 타 세션 유실.
- [ ] 97. **killpg는 자기 그룹 금지 (2026-10-23 실측)**: `os.killpg` 전 `getpgid(자식) != getpgid(0)` 확인. `spawn_kwargs()`는 POSIX에서 세션을 분리하지 않으므로(`daemon_spawn_kwargs()`가 분리), 무조건 그룹 킬은 **앱 자신**을 SIGKILL한다 — 라이브 취소가 앱을 죽였고 "테스트 OOM"으로 2사이클 오진됐다. 위반 시 취소 1회 = 프로세스 그룹 전멸.
- [ ] 98. **일괄 변환 금지 (2026-10-23 실측)**: N건 일괄 패턴 삽입 전 표본 3건을 실제 실행으로 검증하고, 삽입 심볼이 정의된 파일인지 확인한다. 486건 `logger.debug` 삽입이 `logger` 미정의 71파일에 `NameError`를 심어 테스트 412건을 깨뜨렸고, stdlib 로거는 미설정이라 전량 죽은 코드였다 (`53456d03` → revert `aacc604e`). 위반 시 "수리"가 회귀보다 나쁜 상태를 만든다.





- [ ] 97. **Qt+버스 이중 발행은 쌍별 원자 스왑 (G2 승격, 2026-10-08 실측)**: 버스 구독 추가와 Qt 구독 제거를 다른 커밋에 나누지 않는다. 발행 없는 경로에 구독만 붙이지 않는다. 위반 시 TUI 중복 2줄.
- [ ] 98. **호출자 탐색에 tests/ 포함 (G3 승격, 2026-10-08 실측)**: 보고서 grep 범위에 tests/를 항상 포함한다. 테스트 호출자는 살아있는 호출자다. 모듈 삭제 커밋은 sync_mirrors.py 실행 후 pytest. 위반 시 고아 미러·회귀.
- [ ] 99. **소스-grep 단언 금지 (G4 승격, 2026-10-08 실측)**: `Path(...).read_text()` 매칭으로 심볼 존재를 단언하지 않는다. 의도가 동작 보장이면 동작을 실행한다. 위반 시 삭제 후 실패·복원.
- [ ] 100. **설정 키는 주입자와 판정자가 동일 (G5 승격, 2026-10-08 실측)**: 게이트 조건에 쓰는 설정 키는 주입 헬퍼와 동일한 키다. 키 추가 시 주입·게이트·기본값·UI를 같은 커밋에. 위반 시 설정된 쿠키가 "없음"으로 탈락.
- [ ] 101. **/b 폴백 정책은 경로별 선언 (G6 승격, 2026-10-08 실측)**: VOD 기본 `bv*+ba/b`, 라이브 `bv*+ba/b`. 변경 시 D-FMT 재결정. 위반 시 라이브/치지직 경로 회귀.
- [ ] 102. **MCP 파일럿(dev 인프라) 보존 (G7 승격, 2026-10-08 실측)**: `scripts/qt_pilot_server.py` + fastmcp/mcp dev 그룹 삭제 금지. 이유: GUI 자동화 유일 경로. 위반 시 자동화 경로 소실.
- [ ] 103. **mirrors/ 추적 금지 (G8 승격, 2026-10-08 실측)**: mirrors/ 커밋 금지. 로컬 산출물은 sync_mirrors.py 재생성. 위반 시 test_repo_mirrors_are_clean 실패.
- [ ] 104. **금지 사항은 주석이 아닌 테스트로 (G11 승격, 2026-10-08 실측)**: 금지 사항은 주석이 아니라 테스트로 막는다. tombstone은 구조 보장(테스트 2층)이 있을 때만 삭제한다. 위반 시 거짓 주석이 버그를 숨김.
- [ ] 105. **frozen 배포는 --onedir (G12 승격, 2026-10-08 결정)**: frozen 배포는 --onedir. onefile 매실행 전개 + 라이센스 문제 해소. 위반 시 11.7초 기동·번들 라이센스.
- [ ] 106. **역독(출력 파싱) 금지 (E-6 승격, 2026-10-13 전수조사)**: `block.text()` 내용 비교로 사실 판정·매칭·색 결정을 하지 않는다. 신규 `block.text()` 비교는 결함 취급.
  - **허용**: userData(`component_id`·`row_index`·`_MediaRef`) 판독, `positionInBlock` 오프셋, 빈줄 여부(`.text()` 진위만).
  - **현재 상태**: Y-3 모델-zone 이식으로 구 `main_window.py` 버튼행 신선도 가드 3곳은 소멸했다. 잔여 `.text()`는 빈줄 검사(`tui_grid.py`)와 표시 문자열 전달뿐 — 사실 판정 아님.
  - **구조적 방어 (D-6)**: 철회·덮어쓰기가 사라지면 역방향 조회가 필요 자체가 없다. 문서 스캔 재발명 금지.
  - 위반 시 클릭이 조용히 죽고(오프셋 불일치) 색·매칭이 화면과 어긋난다.
