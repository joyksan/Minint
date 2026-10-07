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
- 캐시/락/임시 파일은 재시작·실패·stale 판정을 고려해 소유 모듈이 정리함. 수동 삭제는 `server_home()`, `components_root()`, `writable_base()` 계약을 먼저 확인함.
- 배포판 자가 증명([v3.13.0]): 빌드가 끝나면 `payload.manifest.json`(경로·크기·SHA-256)을 `dist/Minint/`에 발행하고, 앱은 기동 700ms 뒤 검증한다(1단계 크기 0.03ms, 2단계 네이티브 해시 ~19ms, 실측 end-to-end 22.99ms). **복구는 하지 않는다** — 매니페스트는 진단 + 안전장치이며, 앱 본체를 스스로 되살리는 것은 순환이다. 손상이면 배포판을 다시 받아야 한다. `verify_deployment`는 dev에서 자동으로 `unverified`(조용히 통과) — 개발 중 매 기동 경고를 만들지 않는다. 안내 문구는 영문(`payload corrupt → reinstall (F12)`)이고 `control/integrity_notice.py`가 단일 출처다. 구현 `infra/payload_manifest.py`·`control/integrity_notice.py`, 계약 테스트 `tests/test_payload_manifest.py`·`tests/test_spec_manifest_emission.py`·`tests/test_integrity_notice.py`.
- frozen과 Dev의 의존성 경로는 **동일**하다. `_MEIPASS` 아래 번들을 참조하지 않는다.
- yt-dlp는 바이너리 subprocess가 아니라 파이썬 패키지로 import한다 ([v3.13.2] ADR-016, ADR-007 supersede). `writable_base()/yt-dlp/`(`config.yt_dlp_package_dir()`가 SSOT)에 whl을 해제하고 `sys.path`에 올린다. 근거: PyInstaller onefile은 기동 11.7초(ADR-015). 판정(`dist-info/METADATA`)과 실행(`import yt_dlp`)이 **같은 whl**을 본다 — 갈라질 수 없다. `ffmpeg`·`node`·`bgutil`은 순수 네이티브라 subprocess 유지(0.00~0.02초).
- `import yt_dlp`는 `infra/ytdlp/inprocess.py` 한 곳에서만 ([v3.13.2] ADR-016). 앱 코드가 직접 import하면 그 지점마다 판정·실행 분기가 생기고 venv 사본을 집어삼킬 여지가 생긴다. 계약 테스트: `TestSingleSourceOfTruth`(허용 지점을 로더 `__file__`에서 역으로 얻어 목록이 뒤처지지 않게 한다).
- 의존성 상태는 4가지다 ([v3.13.2] ADR-017, 현재 `infra/provisioning/verdict.py` SSOT). READY / FIRST_RUN / UPDATE / DAMAGE — 배타적이고 판정 순서가 우선순위다. **UPDATE는 `usable`** — 구버전이어도 실행되므로 BLOCK로 내리지 않는다(내리면 사용자가 수백 MB 재수급을 겪는다). UPDATE와 DAMAGE는 **사유가 다르므로** TUI가 구분할 수 있어야 한다. v4.0.0에서는 `manifest.json`을 dependency state SSOT로 삼고 `StartupStateResolver`가 이 외부 상태를 결정한다.
- `is_stale`은 느슨해야 한다 — 구성원을 보지 않는다 ([v3.13.2] ADR-017). Cellar 배치에서 매 기동 20MB를 다시 받는 무한 재수급을 막기 위한 의도다. 구성원 판정은 `_check_deps`의 `component_intact`가 하고 그 실패가 heal을 움직인다. **느슨함은 heal이 메운다.** 계약 테스트: `tests/test_dependency_verdict_ssot.py`.
- 게이트 판정은 `Gate` enum이다 ([v3.13.2] ADR-018). 판정값을 문자열 리터럴로 만들지 않는다 — §3-48(표기가 판정식이 되는 것) 위반이다. `gate`는 저장하지 않고 `state`에서 **계산**한다(따로 저장하면 어긋난 상태가 생긴다). **문자열 변환은 Qt 경계(`update_worker`)에서만** 한다. 계약 테스트: `TestGateIsNeverAString`(타입 불변식).
- yt-dlp 무결성 판정은 마커 5종을 본다 ([v3.13.2] ADR-017). `yt_dlp/` 폴더 하나만 보면 3,000개 파일의 결손을 7/7 통과시킨다(실측). `_MULTI_MARKER_PACKAGE`가 기준이고, 결손 시 **어떤 파일이 없는지** `missing`로 진단한다. `missing_members()`는 판정과 **같은 표**를 쓴다(진단이 판정과 어긋나면 안 된다).
- yt-dlp 실행 가능성은 "시도 후 실패"로 판정한다 ([v3.13.2] ADR-017). 사전 판정(`probe`)은 **사용하지 않는다** — namespace 패키지 때문에 `__init__.py`가 없어도 import가 성공해 "쓸 수 있다"고 잘못 말한다(실측: import=True / 실사용=False). 사전 판정이 틀리면 그 오염이 실행까지 전파된다. `probe()`는 F12 진단용으로만 남았다.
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
- [ ] 1. **state 딕셔너리 공유**: `MediaController.state`는 `DownloadWorker`에 참조 그대로 전달됨. 복사 금지.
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
- [ ] 12. **플래그 라우팅 (v3.3.0)**: TUI 노출은 `to_tui` 비트, 줄바꿈은 `no_wrap` 플래그로만 결정. 렌더 레이어(`log_console.append`→`_insert_clamped`→`_flow_lines`→`_render_clamp`)에서 문자열 콘텐츠 판정(정규식·`is_tui_line`·`startswith` 분기) 부활 금지. `is_tui_line`은 호환 shim — 호출부 신설 금지.
- [x] 12-a. **TUI 조판 소유권 (v4.0.0)**: 분석 카드의 4컬럼 문자열은 `core.media.format_clean_stream_spec()`이 소유한다. 포맷 선택기 역시 Qt layout, `QListWidget` item geometry, QSS padding/selection을 조판 SSOT로 사용하지 않는다. **구현 완료**: `FormatPickerController(QObject)`가 위젯·픽셀 렌더링 없이 `minint.core.media.format_picker_lines()` 순수 문자열 포매터로 콘솔 버퍼(`component_id="format-picker-table"`)에 제자리 치환(`ConciseLogConsole.replace_component`)한다. 앱 geometry 모델(`format_picker_overlay.py`의 `ColumnSpec`, `compute_*` 함수)이 컬럼·행·hit-test 좌표를 계산하고, Qt는 입력 이벤트 전달만 담당한다.
- [ ] 13. **신호-보고 분리 (v3.3.0)**: `check_done(list)` 등 결과 Signal은 Main이 중계 후 `report_*` 호출. Worker→Coordinator 직결 금지(시그널 교통 정리 — `check_done` 시그니처가 `(bool,str)`이 아니라 직결 시 오동작).
- [ ] 14. **READY 멱등 (v3.3.1 갱신)**: READY 발산은 `StartupState.can_emit_ready()`(= `deps_ok ∧ upgrade_done ∧ pot_ready ∧ ¬ready_emitted`) 게이트 경유 1회. 우회 직접 `ready_emitted.emit` 금지. `pot_ready`는 `report_pot`이 **상태 토큰**("staged"/"ready"/"standby")만 True로 세운다. **`deps_ok`의 의미는 "의존성 검사 단계 완료"** — stale(업데이트 대상) 존재는 게이트 사유가 아니며 `report_deps(True, …)`가 정본이다(v3.5.2 수리: 종전 `not bool(stale)` 보고가 업데이트가 있는 모든 기동을 15초 폴백으로 몰았다).
- [ ] 15. **잔재 정리 (v3.3.0)**: `media/chzzk_api/cookies`의 `import log_history`는 미사용 잔재 — 직접 호출로 회귀 금지, 정리 시 import 행 삭제. `log_console`의 `import re`는 `is_tui_line` 퇴출 후 미사용이므로 제거 후보(타 용도 전수 확인 후).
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
- [ ] 28. **FFmpeg 동적 수급 계약과 아키텍처 매핑 (v3.8.4)**: `components.py`의 FFmpeg 수급은 공급자 API를 매 트랜잭션 재해석한다 — 버전·URL을 하드코딩하지 않음.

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
  - [금지] `err_msg`/`ex_str`에 마커를 `in`으로 찾는 판정. `components.py`의 바이너리 판정(`if "gpl" not in low`)처럼 **입력 데이터**를 다루는 것은 범위 밖이나, **로그 출력을 읽어 행동을 정하는 것**은 금지다.
  - [회귀 방지] `test_error_codes_cover_observed_failures` / `test_classify_keeps_original_for_f12` / `test_cookie_popup_covers_membership_and_age`(문자열 마커가 코드에 없음을 단언)가 고정한다.
- [ ] 50. **취소 상태 live 공유 (2026-10-07 실측)**: `DownloadWorker.state` property는 매번 새 dict를 반환하지 않는다. `_live_state` 단일 객체를 공유하고 `_on_canceled`/`_on_skip`이 그 객체를 직접 갱신한다. ctx는 그 참조를 든다 — 스냅샷이면 hook 틱이 취소를 영원히 못 본다 (ESC 무반응 실측).
- [ ] 51. **배치 분모 누적합 (2026-10-07 실측)**: `_done_base`에 완료 파일 total을 누적하고 매 틱 `(base+done)/(base+total)`로 합산한다. total 미상 시 직전값 동결, 결과는 `max(pct, _last_pct)` 클램프. 스위치 1틱만 합산하고 이후 per-file로 돌아가는 회귀 금지 (98~99% 동결 실측).
- [ ] 52. **진행 슬롯 닫기 (2026-10-07 실측)**: finalize는 결론 전에 `close_slot`(`is_progress=True`, 줄 없음, F12 미적재)으로 바 슬롯을 제거한다. 성공 바 잔류(99% 동결) 금지. 미추적 슬롯 닫기도 stray 줄 없이 조용해야 한다.
- [ ] 53. **수치 문자열 절단 금지 (2026-10-07 실측)**: 폭 맞추기 위한 앞자리 슬라이스(`s[-8:]`) 금지. 짧으면 `rjust`, 길면 그대로 둔다 — `"0.10 MB/s"`가 `".10 MB/s"`로 mangling되던 결함. 값 정확성이 폭보다 우선한다.
- [ ] 54. **취소 정리 배선 (2026-10-07 실측)**: hook 틱에서 `tmpfilename`/`filename`을 `ctx._last_tmpfile`에 기록하고 항목 시작 시 리셋한다. dispatch 취소 양 경로(`"canceled"` 반환 + `UserCanceledDownload` raise)에서 `_cleanup_canceled_tmp`를 호출한다. VOD만 삭제하고 live(`is_live_hint`) 부분저장은 보존한다. 레거시에도 없던 배선이었음 (단절이 아니라 미구현).
- [ ] 55. **취소줄 단일 소유 (2026-10-07 실측)**: 즉시 피드백 줄은 `abort_download` 1건이 소유하고, finalizer는 `ABORT` 재발행 없이 `batch finished` 결론만 남긴다. 중복 취소줄 금지.

---

## 4. 하지 말 것 (회귀 방지)

- [ ] ❌ **yt-dlp/ffmpeg의 진행·완료를 문자열로 판정하는 것** (ADR-018). `[download] 100%`이나 `Merging formats into`를 정규식으로 읽어 이벤트를 만들어내면 판정이 두 개가 된다. yt-dlp 신호(`progress_hooks`/`postprocessor_hooks`의 `d["status"]`)만 쓴다 — `pipeline/progress_emitter`가 이미 처리한다.
  - 특히 `pct=100`은 **완료가 아니다**: `executor.py:510`은 다운로드 **실패**에, `:520`은 "extracting..."에 100을 붙인다. 100만 보고 완료라 단정하면 **실패를 성공으로 기록한다.**
- [ ] ❌ **raw 버스에 판정 상태를 두는 것** (ADR-018). 반복 트래커·진행 기억 dict 같은 "이게 완료인가" 추측을 넣지 않는다. 버스는 `not event.is_progress`만 본다 — 전달이지 판단이 아니다.
- [ ] ❌ **시그널 수집 레이어를 새로 만드는 것** (ADR-018). `pipeline/progress_emitter`가 이미 그 계층이다. yt-dlp 신호를 infra가 아니라 pipeline이 받는 구조이므로 역참조가 없다. 레이어를 추가하면 중복 출처가 된다.
- [ ] ❌ **앱 모듈에서 `import yt_dlp` 하기** (ADR-016). `infra/ytdlp/inprocess.py`만 한다. 직접 import하면 그 지점마다 실행 분기가 생기고 venv 사본을 집어삼킬 수 있다.
- [ ] ❌ **수급 계층에서 실행 계층을 부르기** (ADR-018). `provisioning/*`가 `ytdlp/inprocess.bootstrap()`을 부르면 같은 경로를 두 곳이 계산해 진실이 갈라진다. 자기 값(`self.overlay_root`)을 쓴다.
- [ ] ❌ **ffmpeg 병합을 앱이 직접 실행하며 진행을 추적하게 만들기** — yt-dlp이 병합을 실행하고 신호를 준다. 앱은 `ffmpeg_location`만 넘긴다.
- [ ] ❌ `state` 딕셔너리를 복사해서 워커에 넘기는 것 (`state`는 canceled/skip 제어 통신용 참조 공유 필수. 단, `cfg`는 배치 작업 안정성을 위해 시작 시점 deepcopy 스냅샷으로 격리)
- [ ] ❌ `smoke_test` 통과 없이 리팩토링 커밋하는 것
- [ ] ❌ `mirrors/*.md` 미러를 손으로 고치는 것 (항상 `.py`가 원본 — `python scripts/sync_mirrors.py`로 재생성)
- [ ] ❌ GUI 없는 CI 가정으로 Qt 코드를 임포트만으로 검증 끝이라 착각하는 것 — `smoke_test(offscreen)`를 돌릴 것
- [ ] ❌ 로그 채널을 각 호출점이 수동으로 흩뿌리기 — raw 버스(`raw_log.py`) 단일 진입만 유지. F12/메인/역사 팬아웃은 버스, 필터링은 각 모듈
- [ ] ❌ POT 워커가 포그라운드/히스토리를 직접 import 하는 것 — L0 `log_func` 콜백으로 연결 (계층 역전 방지)
- [ ] ❌ laziness를 굳히는 것 — "언제든 작동 가능한 준비 상태" 유지를 위해 stale 빌드를 FAIL로 닫지 말고 자동 리프레시로 따라간다
- [ ] ❌ 시그널 다중 emit/중복 판정 — F12 2중 공판, standby 2중 출력의 직접적 원인 (판정+로그는 단일 호출로 끝낼 것)
- [ ] ❌ Thin Wrapper 메서드 생성 (단순 위임은 모듈 함수 직접 호출로 대체)
- [ ] ❌ `except Exception`으로 모든 예외 뭉뚱그리기 (세분화된 예외 처리 적용)
- [ ] ❌ 상태 변수 개별 초기화 (초기화 메서드로 통합)
- [ ] ❌ View에서 비즈니스 로직 수행 (Controller로 이관)
- [ ] ❌ `log_console.emit_event/format_log_line`을 거치지 않고 컬럼 로그 문자열(`[HH:MM:SS] STAGE │ ...`)을 직접 조립하는 것 — TUI 규격 단일 출처 위반
- [ ] ❌ `.emit(..., is_status=..., is_error=...)` 키워드 인자 시그니처로 되돌리는 것 (커밋 전 `grep -n 'is_status=' '*.py'` 스팟체크)
- [ ] ❌ 분석(경량) 결과의 v_list/a_list를 '실제 다운로드 가능 포맷'으로 간주해 다운로드 포맷 선택에 그대로 쓰는 것
- [ ] ❌ **무검증·레거시 수급처(evermeet, SHA-256 미제공 소스 등)로의 폴백 체인 신설**: "실패 시 기존 정적 빌드 시도" 따위의 안일한 타협으로 검증되지 않은 바이너리나 Rosetta2 의존 바이너리를 앱 캐시에 유입시키는 행위 전면 금지. 실패는 숨겨야 할 흉측한 결함이 아니라, 격리하고 보고해야 할 시스템 계약임.
- [ ] ❌ **판정값을 문자열 리터럴로 만드는 것** (ADR-018). `"ok"`/`"block"`을 직접 반환하면 §3-48 위반(표기가 판정식이 된다)이 된다. `Gate` enum을 쓰고, 문자열 변환은 Qt 경계에서만 한다. 게이트를 새 항목을 추가할 때 **테스트가 그 경로를 안 돌 수 있다** — 실제로 pytest는 전부 통과했는데 앱이 죽었다. `TestGateIsNeverAString`로 타입 불변식을 지킨다.
- [ ] ❌ **`is_stale`에서 구성원(`component_intact`)을 보는 것** (ADR-017). Cellar 배치에서 매 기동 20MB를 다시 받는 **무한 재수급**이 된다. 느슨함은 heal이 메운다 — 구성원 판정은 `_check_deps`가 한다.
- [ ] ❌ **UPDATE를 BLOCK로 내리는 것** (ADR-017). 구버전이어도 **실행된다.** BLOCK가 되면 사용자가 수백 MB의 불필요한 재수급을 겪는다. `usable`과 `needs_provision`은 다른 질문이다.
- [ ] ❌ **`probe()` 같은 사전 판정을 실행 분기에 다시 넣는 것** (ADR-017). namespace 패키지 때문에 `__init__.py`가 없어도 import가 성공해 "쓸 수 있다"고 잘못 말한다. 사전 판정이 틀리면 그 오염이 실행까지 전파된다. **시도 후 실패**로 판정한다.
- [ ] ❌ **yt-dlp 실행 경로를 "macOS 서명 문제"로 설명하기** (ADR-015). 반증됐다 — xattr 제거·재서명·TMPDIR 변경이 전부 무변화(±0.2초)였다. 진짜 원인은 PyInstaller onefile 부팅이며, 서명 인증서는 이 지연에 0초 기여하지 않는다.
- [ ] ❌ **Homebrew Bottle 검증 실패 시 미검증 아카이브로 도피하는 것**: Bottle 실행 실패(dylib 불일치 등)가 발생했을 때 레거시 정적 빌드로 땜질하지 말고, 즉시 표준 에러 규격으로 실패 원인을 명시하고 프로세스를 중단할 것.
- [ ] ❌ **Node.js 압축 해제 시 `lib/` 폴더를 유기하는 행위**: Node.js 아카이브를 `ffmpeg`와 동일하게 취급하여 `bin/`만 쏙 빼오고 `lib/node_modules/`를 소각해 `Cannot find module '../lib/cli.js'`를 유발하는 행위 전면 금지.
- [ ] ❌ **의존성 정상 판정 후 전수 재다운로드 폭주(`stale_only=False`)**: 앞단 DEPS 검사가 통과했음에도 무조건 전체를 다시 받아 디스크와 대역폭을 낭비하는 게으른 호출 금지.
- [ ] ❌ **TUI 이벤트 게이트에서 `OK`/`DONE` 상태 차단**: `_provision_cb` 등 로그 브리지에서 에러/상태 틱만 통과시키고 정작 완료 마감(`OK`) 이벤트를 드롭시켜 TUI에 미완료 게이지 바를 방치하는 것.
- [ ] ❌ **`format_log_line`에서 무자비한 `.strip()`으로 좌측 패딩 제거**: 메시지 좌측 공백을 파괴하여 자릿수 고정(`0%` vs `100%`)을 무너뜨리는 무신경한 문자열 정리 금지.
- [ ] ❌ **출력된 TUI 로그 문자열을 읽어 앱의 행동을 결정하는 것** (§3-48): `startswith`/`in line`/슬롯 비교로 '이전 줄이 상태 줄인가', '이 줄이 연속 facet인가'를 판정해 개행을 넣거나 헤더를 지우는 행위 금지. 로그는 **최종 발행물**이며 사람이 읽는 결과다. 판단이 필요하면 **발행자가 `LogEvent` 플래그로 선언**한다(`is_continuation`, `is_status`). 실측 사고 3연속(§3-48) 전부 이 원인이었다.
- [ ] ❌ **오류 메시지 문자열로 행동을 결정하는 것** (§3-49): `err_msg`/`ex_str`에 마커를 `in`으로 찾아 POT 재시도·쿠키 팝업·분류 등을 정하는 행위 금지. 분류는 **발행 시점**에 끝내고(`error_log_handler.classify`), 소비자는 `ErrorCode`로만 분기한다. TUI는 요약(≤55자), 원문은 F12로.
- [ ] ❌ **표준 에러 헬퍼에 임의 문자열을 넘겨 `unknown error`로 뭉개는 것**: `emit_error_warn` 등에 정규화 규격에 없는 문장을 던져 TUI를 오염시키지 말고, 허용된 표준 키워드(`binary incompatible` 등)만 엄격히 사용할 것.
- [ ] ❌ **'전량 기록'을 핑계로 F12 뷰에 수천 줄의 진행 틱을 개행 누적하는 것**: 디스크 파일 기록과 GUI 뷰 렌더링을 혼동하여 F12 창을 쓸모없는 게이지 바 폭포수로 마비시키는 행위 전면 금지.
- [ ] ❌ **'제자리 갱신'을 핑계로 CLI/네트워크 감사 원문을 파일에서 누락하는 것**: 화면을 정돈하겠답시고 `$ cmd` 실행문이나 HTTP 요청 원문 자체를 발행 단계에서 드롭시키는 행위 금지.

### v3.12.7 추가 (실측 사고 기반)

- [ ] ❌ **`_on_update_check_done`에 `pot_status`/`bgutil` 상태로 prewarm 조건 분기**: "빌드 필요(WARN)니까 prewarm 보류"는 논리적으로 모순이다. **prewarm이 바로 그 빌드를 수행하는 경로**이므로, 조건을 걸면 `pot_ready`가 영영 False가 되어 READY 게이트가 영구히 닫힌다(deadlock). deps가 정상 판정되면 prewarm은 **무조건** 시작한다. 게이트를 여는 유일한 경로를 조건으로 막지 말 것.
- [ ] ❌ **first run에서 deps 검사 라인(`not installed`)을 TUI에 발행**: 첫 실행은 의존성이 없는 것이 **설계 의도**(곧 수급함)다. `FAIL`+빨강은 "고장났다"는 오해를 만들고, `FETCH` 라벨로도 판독되지 않으므로 **곧바로 progress bar(수급 진행)로 대체**한다.
- [ ] ❌ **first run 판별을 사용자 설정 파일만으로**: 사용자가 `dl_config.json`만 초기화해도 dependency state가 보존되어야 한다. v4.0.0에서는 `manifest.json`과 HealthReport를 함께 해석하는 `StartupStateResolver`가 유일한 정책 진입점이다.
- [ ] ❌ **`CONFIG_DIR`를 저장소 루트/exe 옆에 다시 분리**: v3.12.7 이전에는 실행 모드마다 설정 경로가 달랐다(Dev=저장소 루트, frozen=exe 옆). 설정·로그·의존성은 모두 `writable_base()` **단일 루트**로 통합되었다. 분리하면 "내 설정이 어디 갔지"가 모드마다 달라진다.
- [ ] ❌ **`log_f12_net`을 정상 경로마다 남기는 것**: F12 로그는 diagnosing 용도이므로 **비정상 경로만** 기록한다. 성공이 기본값인 경로에 로그를 남기면 TTL(60초)마다 잡음만 늘어난다.
- [ ] ❌ **버전 문자열에 `f"v{version}"` 하드코딩**: 미러마다 형식이 다르다(nodejs.org은 이미 `v` 포함 → `vv22.23.3`). `_with_v_prefix()`로 정규화할 것.
- [ ] ❌ **`expected_sha256`이 `None`인 상태를 조용히 통과**: 해시 소스가 없으면 F12에 `UNVERIFIED`를 명시하고, 소스가 존재하는 컴포넌트(yt-dlp `SHA2-256SUMS` 등)는 반드시 조회한다.
- [ ] ❌ **원본 코드를 확인하지 않고 기존 로직에 조건 추가**: prewarm 무조건 호출을 조건부로 바꾼 회귀가 실제로 발생했다(READY 게이트 영구 봉쇄). 게이트 경로를 수정할 때는 **그 경로의 공급자가 무엇인지** 먼저 읽을 것(`git show HEAD:`로 원본 확인).
- [ ] ❌ **F401 린트 자동 수정 후 런타임 import 테스트 없이 커밋**: re-export 전용 심볼이 Ruff/린터의 unused import 제거(`--fix`)로 삭제되어 실행 시 `ImportError` 크래시를 유발하는 참사 방지.
- [ ] ❌ **QThread `run()` 예외 은폐 및 무음 크래시**: 워커 스레드의 최상위 예외 핸들러에서 에러를 내부 변수(`outcome`)에만 담고 F12 로깅 없이 조용히 종료하여 디버깅을 불가능하게 만드는 것.
- [ ] ❌ **플랫폼 스폰 딕셔너리의 무방비 키 접근 (`kw['creationflags']`)**: 플랫폼별 옵션에 따라 키가 존재하지 않을 수 있으므로 `.get()` 없이 직접 인덱싱하여 `KeyError`로 자식 프로세스 생성을 무너뜨리는 것.
- [ ] ❌ **테스트에서 `inspect.getsource()`로 소스코드/주석 문자열 매칭하기**: 주석 한 글자 바꾸거나 리팩토링할 때 깨지거나 반대로 코드가 망가져도 주석만 남아 통과하는 가짜 테스트(Sham test) 전면 금지.
- [ ] ❌ **자작 가짜 객체(`class _View`)로 단언을 조작하는 인형극 테스트**: 프로덕션 클래스와 무관한 인스턴스를 주입해 무조건 통과하도록 만든 눈속임 테스트 작성 금지.
- [ ] ❌ **스모크/자동화 테스트에서 `MainWindow.close()`를 직접 호출하는 것**: `ExitConfirmDialog`의 `.exec()` 모달 루프가 발동하여 CI/테스트 하네스가 영구 블로킹(타임아웃)되는 참사 방지.
- [ ] ❌ **플랫폼 분기 가드(`@pytest.mark.skipif`) 없이 타깃 OS 전용 코드를 무단 단언하는 것**: macOS 전용 Bottle, Windows 전용 레지스트리/소리 등을 교차 환경에서 가드 없이 돌려 빌드를 깨뜨리는 행위 금지.
- [ ] ❌ **로그 메시지에 구분자(`│`)나 개행(`\n`, `\r`)을 방치하여 TUI 컬럼을 폭파하는 것**: 에러 메시지 원문을 그대로 밀어넣어 4컬럼 조판 구조를 깨뜨리는 부주의한 로깅 금지.
- [ ] ❌ **앱이 `extractor_args`에 `po_token`을 직접 주입하는 것** (F3 개정 — 구 `_apply_pot_opts` 단일 토큰 항목): yt-dlp의 `web_creator` 클라이언트는 전용 GVS PO Token을 요구하므로, 앱의 추측 주입은 포맷 누락을 유발하고 순정 폴백을 덮어쓴다. 토큰 공급은 수급 플러그인에 위임한다(ADR-008).
- [ ] ❌ **`_POTWorker._cleanup`에서 정상 가동된 `_server_proc`를 즉시 사살하는 것**: 서버 바인딩 성공 후 스레드가 종료될 때 프로세스를 함께 죽여 토큰 패칭을 영구 불능으로 만드는 회귀 금지.
- [ ] ❌ **모듈 캐시를 `del sys.modules`로 날려 `No suitable extractor` 오류를 내는 것** (F10 개정 — 구 `pylib_bootstrap` 항목): 모듈 딕셔너리를 임의 삭제하여 yt-dlp 추출기 레지스트리를 0개로 증발시키는 행위 금지. 인프로세스 로더(`inprocess`)의 import 상태가 단일 진실이다.
- [ ] ❌ **치지직 등 불필요한 플랫폼에 `POT [-]` 로그를 남발하거나 단일 작업 내 빈 줄을 남발하는 것**: 미디어 전환 시에만 1줄 분리(`add_concise_task_separator`)하고, PO 토큰이 불필요한 플랫폼은 POT 로깅을 전면 생략할 것.
- [ ] ❌ **TUI 로그 콘솔 텍스트에 청록색 등 유색 텍스트를 무단 사용하여 가독성을 훼손하는 것**: 순수 화이트(#ffffff) 기본 조판 원칙을 위배하고 시스템 심각 오류(레드), 경고(옐로) 외의 본문 텍스트에 임의의 색상을 입히는 행위 금지.
- [ ] ❌ **렌더러가 `│` 개수·위치를 세어 컬럼을 강제 복원 렌더링하는 것** (2026-10-07): 깨진 줄을 렌더러가 정규식·슬라이스로 재조립하면 판정이 두 곳에 생긴다. 깨진 입력은 발행측에서 고치고, 렌더러는 `LogEvent` 필드·`spans`만 투영한다. 기능 확장 시 텍스트 인식으로 세로줄 맞추던 관행의 종결.
- [ ] ❌ **`state` property가 매번 새 dict 스냅샷을 반환하는 것** (2026-10-07): ctx가 옛 dict에 고정돼 hook이 취소를 못 본다 (ESC 무반응 실측). live dict 단일 객체 공유만 허용.
- [ ] ❌ **스위치 1틱만 합산하고 이후 per-file로 돌아가는 것** (2026-10-07): 클램프에 98~99%로 굳는다. `_done_base` 매 틱 합산만 허용.
- [ ] ❌ **슬롯 닫기 없이 finalize 결론을 내는 것** (2026-10-07): 성공 바가 99% 동결 잔류한다. 결론 전 `close_slot` 필수.
- [ ] ❌ **수치 문자열 앞자리를 슬라이스로 자르는 것** (2026-10-07): `s[-8:]`가 `"0.10 MB/s"`를 `".10 MB/s"`로 mangling. 짧으면 `rjust`, 길면 그대로.
- [ ] ❌ **tmp 추적 없이 취소 정리를 기대하는 것** (2026-10-07): hook 틱 `tmpfilename` 기록·항목 리셋·양 경로 cleanup 없이 `.part` 잔류를 방치 금지. live 부분저장 삭제도 금지.
- [ ] ❌ **abort와 finalizer에서 취소줄을 이중 발행하는 것** (2026-10-07): `abort_download` 1건만, finalizer는 결론만.
- [ ] ❌ **logger `%` 진행 tick을 F12에 적재하는 것** (2026-10-07): TUI 바가 주인. `%` tick에 `is_progress` 필수 (§3-47).

---

## 5. 파일 규칙

| 카테고리 | 규칙 |
| ---------- | ------ |
| **Python** | 모든 `.py` 파일 UTF-8, LF. 입출력 명시적 `encoding="utf-8"` |
| **JSON** | `dl_config.json` UTF-8 / indent-4 |
| **Markdown** | `.md` 파일 LF 유지 |
| **바이너리** | 이미지/폰트/실행 파일은 `.gitattributes`에서 binary 지정 |
| **문서 미러** | `.py`가 원본, `mirrors/*.md` + `mirrors/minint_codebase.md` 합본은 `python scripts/sync_mirrors.py` 자동 생성. 손수정 금지 |
- [ ] 46. **오디오 화질 정렬 단일 출처 (v4.0.0 실측 U22)**: 오디오 정렬 키는 `core.media.audio_quality_key` — `(코덱 랭크, abr)` 순서다. 비트레이트 선행(`(abr, rank)`)으로의 회귀 금지 — 압축 효율이 좋은 코덱(opus 128k)이 AAC 129k에 지던 전도 실측. analyzer는 키를 갖다 쓰기만 하고 순서를 재정의하지 않는다. 비디오 `(height, fps, rank, tbr)`는 불변.
- [ ] 47. **원본 오디오 필터 (v4.0.0 실측 U23)**: yt-dlp은 원본 태그를 주지 않는다. 판정은 구조로만 — `^(\d+)-(\d+)$` itag별 **최대 접미사** 생존(`-1`, `-20`). `MORE INFO` 문자열(`dubbed`/`original`) 판독 금지 (§12-48 렌더 문자열 역추론). 대시 없는 구형 ID·비숫자 접미사(`251-drc`)는 단일 취급. 필터가 빈손이면 원본 목록 유지 (빈 표 금지). 입력 순서 유지 (정렬 결과 보존).
- [ ] 48. **표시 ID ≠ 매칭 ID (v4.0.0 실측 U24)**: `base_format_id`(`251-1`→`251`)는 **표시 전용**. 다운로드·선택 매칭은 풀 ID(`FormatRow.id`, dict `format_id`)로만 한다. 표시를 짧게 했다고 매칭 키를 자르는 회귀 금지. 카드·표는 같은 헬퍼를 쓴다.
- [ ] 49. **스크롤 3원칙 (v4.0.0 실측 U25–U26)**: 스크롤의 주인은 사용자다. (가) append는 **스티키 바텀** — 진입 시점 바닥+2px 안에 있을 때만 새 바닥을 따라간다. 위를 보고 있으면 백그라운드 로그가 끌고 내려가는 회귀 금지. (나) reflow는 **위치 보존** — 재조판·창 조절이 스크롤바를 바닥에 박는 회귀 금지 (새 로그 점프는 append 담당). (다) 선택행 **추적** — pick 표 이동 후 행이 뷰포트 밖일 때만 최소 이동. 안에 있으면 no-op. 마우스 클릭(항상 가시행)은 점프 없음.
- [ ] 50. **Select/Start 분리 (v4.0.0 실측 U21)**: 포맷 확정(`_on_format_confirmed`)은 `_picked_format` 저장만 하고 다운로드를 시작하지 않는다. Start(`toggle_download`)는 저장 선택을 **URL 일치 시에만** 적용하고, 바뀌었으면 `auto`. 확정 시점에 다운로드 호출을 붙이는 회귀 금지.
- [ ] 51. **치치직 HTTP 다운로드 3원칙 (v4.0.0 실측 U15–U16)**: (가) 출력은 `download_path` 합류 — CWD 낙하 금지. (나) 매 청크 취소 확인 — ESC 무시 런어웨이(400MB+ 실측) 회귀 금지. 취소 시 부분 파일 삭제 후 `UserCanceledDownload`로 dispatch ABORT 마감에 맡긴다. (다) 진행 틱 — Content-Length 있으면 %, 없으면 바운스 펄스, DL 슬롯 제자리(`component_id` + `is_progress`).
- [ ] 52. **classify()는 CLI stderr ingest 전용 (R8)**: `classify_cli_stderr`는 subprocess stderr 문자열이 유일한 근거인 CLI 경로에서만 호출한다. in-process 경로(`_wrap_exception`)는 예외 타입으로만 코드를 매긴다 (`DownloadError`/`ExtractorError`→`EXTRACTOR_FAIL`, 그 외 `UNKNOWN`). heal 판단은 `dep_fault`가 담당하고 코드를 믿지 않는다 (ADR-020). 함수명에 `cli`를 박아 경계를 이름으로 강제한다.
- [ ] 53. **조각 판정에 파일명 정규식 금지 (R1)**: `.fNNN` infix는 yt-dlp `process_info`의 requested_formats 분기가 박는 렌더 결과라 읽으면 역추론이다. 병합 여부는 병합 결정 지점(`_download_vod` → `_merge_expected`, 입력 구조 `audio_only` 부정)이 명시하고 hook이 전달한다. PP 후크(`run_wrapper` → `run_all_pps`)는 결합 info(최종 경로)로만 발화하므로 조각 선별 자체가 불필요 — `.f1080.` 포함 최종물 오은닉도 함께 해소된다.
- [ ] 54. **_line_segments에 새 문자열 색분기 추가 금지 (R4)**: 색은 발행 시점 spans로만. 렌더 문자열 되읽기(`startswith`·`in`·길이 판정) 신설 금지. 기존 외부 출력 분기(`[+]/[~]`, 트리 `├/└/│`)는 외부 passthrough 전용으로 유지 — 삭제·변경하면 외부 출력이 무색으로 바뀌는 가시 변경이라 사용자 확인이 필요하다.
