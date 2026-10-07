# 20261008_OVERENGINEERING_AUDIT_REPORT.md — 과잉공학 전수 감사 보고서 통합본 (정확성 제외)

> **문서 상태**: 진단 완료 (수정 착수 전 보고, 4차 통합)
> **작성 일자**: 2026-10-08
> **조사 대상**: `minint/` 전체 + `scripts/` + `pyproject.toml` + `mirrors/` → 계층 심층: `control/` 8모듈(1918줄) + `core/` 14모듈(3104줄) + `core/diagnostics/` 7모듈(2089줄)
> **조사 목적**: 삭제·표준화·단순화로 잘라낼 수 있는 코드·의존성·생성물을 전수 확정 (정확성 심사는 제외하고 과잉공학만 다룸)
> **기준선**: 미조치 (코드 수정 금지 — 이 보고서는 삭제 실행 전 실측 증거 고정용)
> **이력**: 1차 전수 20건 → 2차 control 12건 → 3차 core 20건 → 4차 diagnostics 11건 → 5차 횡단 6항 → 6차 infra 13모듈 → 7차 provisioning 17모듈 → 8차 ytdlp 4모듈 → 9차 pipeline 6모듈 → 10차 downloader 9모듈 → 11차 ui 5모듈 → 12차 components 3·dialogs 7모듈 → 13차 workers 3모듈 → 14차 스킵분 횡단 재심 7건 (이 문서는 14건 통합본이며 중복은 단일화함)

---

## 1. 종합 요약

전수 검색(운영 참조·테스트·문자열/동적 참조 포함)과 계층 심층 12회, 횡단 심층 2회를 통합한 확정 항목은 **중복 제외 약 130건**이다. 가장 큰 항목은 커밋된 생성물 `mirrors/` (~310k줄)이며, 코드 본체는 **중복 제외 약 3,900줄 + 런타임 의존 4개**를 제거할 수 있다. control은 이중 발행·heal 4지선, core는 media 조판 2~4벌·chzzk 3벌·config 경로 6벌, diagnostics는 emit 7종·오류 어휘 2벌·버스 2층, infra는 파사드·리졸버 분산·죽은 업그레이드 사슬, provisioning은 1줄 위임 깊이·emit 4벌·sha 파서 3벌, ytdlp·pipeline·downloader·ui는 이중 실행·어댑터 4벌·죽은 위젯이 축이다. 횡단 6항에서는 레지스트리 죽은 해시 2개와 버스 죽은 표면, W-12 정정(`_sanitize` 1곳만 잔존)이 새로 확정됐다.

### 전수조사 통계 요약 (통합)

| 영역 | 건수 | 대표 예 | 심각도 |
| :--- | ---: | :--- | :---: |
| 커밋된 생성물 | 1 | `mirrors/*.md` 107개 (~310k줄) | P2 |
| 미사용 런타임 의존 | 4 | httpx/dotenv/fastmcp/mcp (+ `qt_pilot_server.py`) | P2 |
| 죽은 코드 (운영 참조 0) | ~15 | tool_log/time_helper/countdown/ProgressManager/getters/parse_progress/batch_percent/cli_raw/pot_manager 심/별칭/snapshot/emit_err/포맷터 | P2 |
| 단일구현 추상화 | ~10 | ProvisioningManager/bridge sync/youtube_live/playlist 1함수/client_opts 위임/gate 함수/bus 접착제 | P3 |
| 중복 헬퍼 | ~15 | sha256 x4/_emit_via_log/_format_speed/비트레이트·코덱·식별자·표엔진/chzzk 3벌/오류어휘 2벌 | P3 |
| 표준라이브러리 대체 | ~10 | cleaner/archiver/paths/glob+os.path/urlsplit/pathlib/datetime | P3 |

계층별 총합: 전수 ~900줄 / control ~250줄 / core ~750줄 / diagnostics ~350줄 / 횡단 신규 ~100줄 / infra 신규 ~350줄 / provisioning 신규 ~300줄 / ytdlp 신규 ~200줄 / pipeline 신규 ~200줄 / downloader 신규 ~250줄 / ui 신규 ~300줄 / components·dialogs 신규 ~250줄 / workers 신규 ~100줄. 계층 감사와 전수·횡단 확정 사이 중복 약 900줄(tool_log·time_helper·getters·ProgressManager·pot_manager·cli_raw·sha·_format_speed·브리지 죽음·emit 중복·runner 파서·youtube_live·countdown·AppState·retire 등)을 제외하면 **순수 코드 약 3,900줄 + mirrors 약 310k줄, 의존 4개**이다.

---

## 2. 판정 기준 및 심각도

- **P0 (치명적):** 즉시 수리 대상 — 이 감사에서 해당 없음 (정확성 제외 선언)
- **P1 (심각):** 사용자 영향 — 해당 없음
- **P2 (중간):** 정리 대상 [죽은 코드, 미사용 의존, 커밋된 생성물]
- **P3 (개선):** 개선 후보 [단일구현 추상화, 중복, 표준라이브러리 대체]

태그: `delete`=죽음/추측성, `stdlib`=표준 대체, `native`=플랫폼이 이미 제공, `yagni`=구현 1개 추상화, `shrink`=같은 로직을 더 짧게, `reuse`=저장소 기존 헬퍼 중복.

---

## 3. 유형별 세부 분석

### 3.1 1차 — 전수 20건 (W-1~W-20)

| # | 대상 | 실측 | 조치 |
|---|---|---|---|
| W-1 | `mirrors/*.md` 107개 | `wc -l` 310092줄, ruff/pyright 제외 — 파생 복사본. CI에서 재생성 가능 | 추적 해제 + gitignore |
| W-2 | httpx/dotenv/fastmcp/mcp | `minint/`에서 import 0건 (urllib·os.environ·디버그 브리지만 사용) | dependencies에서 삭제 |
| W-3 | `scripts/qt_pilot_server.py` 120줄 | fastmcp의 유일한 소비처 | 파일과 의존을 함께 삭제 |
| W-4 | `core/tool_log.py` 134줄 (→K-11과 동일) | 운영 호출 0, 테스트에서만 사용 | 삭제 |
| W-5 | `log_emitter_service` emit 6종 (→D-1에서 확장) | 단일 LogEvent 위의 래퍼 | 팩토리 단일화 |
| W-6 | sha256 64KB 루프 4벌 | manifest/payload/registry/downloader 동형 | `_sha256_file` 단일화 |
| W-7 | `ProvisioningManager` 1줄 위임 3개 | `installer.py:38-48` 전달만 수행 | 직접 호출 |
| W-8 | `bridge.py` 동기 래퍼 + 죽은 루프 함수 | `_get_or_create_event_loop` 호출 0 | 단일 `_run_sync` 유지 |
| W-9 | `parse_progress_line/batch_percent` | 운영 호출 0, 테스트에서만 사용 | 삭제 |
| W-10 | `updater.cli_raw` 일체 | 운영 호출 0 | 인라인 |
| W-11 | `ActionCountdownDialog` | 운영 인스턴스 0, smoke_test에서만 사용 | 파일과 re-export 삭제 |
| W-12 | `_emit_via_log/_format_speed/_sanitize` 2벌 | executor≡committer 등 | 단일화 |
| W-13~15 | cleaner/archiver/paths의 os.path/glob | Path로 대체 가능 | 표준라이브러리 전환 |
| W-16 | `ProgressManager` (→D-4와 동일) | re-export만 존재 | `ProgressBar`만 유지 |
| W-17 | `get_record_by_path/id` (→K-13과 동일) | 저장소 전체에서 호출 0 | getter 삭제 |
| W-18 | `pot_manager.py` 심 (→C-8과 동일) | 운영에서 수입 0 | 삭제, 테스트 import 교체 |
| W-19 | `time_helper.parse_sec` (→K-12와 동일) | 저장소에서 호출 0 | 삭제 |
| W-20 | `youtube_live` 1줄 래퍼 | 직접 import 가능 | 인라인 |

### 3.2 2차 — control 8모듈 12건 (C-1~C-12, 1918줄 → 약 250줄)

- C-1 `pot_coordinator._heal_missing` 4지선 → 표 1개. C-2 버스 접착제 5개 → 표 순회. C-3 Qt+Bus 이중 발행 6쌍 → 버스 단일. C-4 `_note` 5개 플래그 행렬 → `is_error or is_progress or component` 1줄. C-5 `_retire`가 coordinator와 main_window에서 동형 → 공용 헬퍼. C-6 gate 함수 7개 → 메서드화. C-7 `AppState`와 `"X"` 이중 리터럴 10곳 → Enum 단일. C-8 심 (W-18과 동일). C-9 `POTManager/DownloadController` 별칭은 파이썬 참조 0. C-10 `pot_manager=` 전달 0 → 단일 인자. C-11 dialog getter와 `_default_emit`은 단일 호출자 → 인라인. C-12 `snapshot()` 호출 0 → 삭제.
- 스킵(실체 유지): `QtEventBridge`(QueuedConnection 필수), `schedule_retry` 1회 계약, `report_deps/report_pot/_try_emit_ready` 판정권.

### 3.3 3차 — core 14모듈 20건 (K-1~K-20, 3104줄 → 약 750줄)

- K-1 picker 4층 1열 체인 → `format_picker_table` 단일. K-2 비트레이트 4벌 → 1개. K-3 chzzk clip/vod/live 3벌 → 공통 파이프. K-4 코덱 3벌과 overlay 재구현 → 단일. K-5 표엔진 2벌과 행추출 5벌 → 1개. K-6 기술자 3벌(운영은 `_spans`만 사용) → 정리. K-7 식별자 3벌(`base_format_id` 호출 0) → 1개. K-8 config 경로 리졸버 6벌 → 단일 진실 공급원 1개. K-9 고아 버스 4종(운영 구독 0). K-10 `PotState` 4중복 → Enum 단일. K-11~13은 전수 중복(W-4/W-19/W-17). K-14 chzzk 수동 파싱 → urlsplit/pathlib/fromisoformat. K-15 부분문자열 URL 판정 8곳 → hostname 파싱. K-16 glob+os.path 14곳 → pathlib. K-17 client_opts 1호출자 위임 3종과 죽은 코드 → 인라인. K-18 `_get_json` 2벌과 v1/v2 파서 → 합치기. K-19 `playlist.py` 1함수 파일 → 인라인. K-20 위임 5건 → 직접 호출.
- 스킵: `SpeedWindow`(deque+monotonic 정석), `clean_ansi`(대체 없음), `format_bytes`(humanize 신규 의존 금지), CJK 폭(unicodedata 정석), `get_browser_cookies`(실사용 2곳).

### 3.4 4차 — diagnostics 7모듈 11건 (D-1~D-11, 2089줄 → 약 350줄)

- D-1 emit 7종 → 단일 팩토리 (W-5의 확정 확장). D-2 오류 어휘 2벌(24종 대 9종)과 절단 2벌과 이중 정규화 → 1곳. D-3 `_RawDispatcher`와 `EventBus` 2층 → 단일. D-4 `ProgressManager`와 `_format_eta` 호출 0 (W-16과 동일). D-5 죽은 포맷터 5종(`emit_err`/퇴역 문구/정의만 2개/테스트 심 1개). D-6 `_format_speed` 2벌. D-7 history 우회와 매립된 영속화 → `raw()` 단일 진입. D-8 `_sanitize` 충돌 → 개명만(합치지 않음). D-9 진행바 렌더러 2벌 → 단일 조립기. D-10 `safe_log_msg` 운영 참조 0 → 테스트로 이동. D-11 `time.strftime` 1줄 → datetime.
- 스킵: emit 본체 5종(운영 10~40곳), 내부 sanitize/history/raw 경로, `sanitize_module_name`(운영 3곳), subscribe/flush(테스트 직접 사용).

### 3.5 5차 — 횡단 6항 10건 (X-1~X-10, 신규 약 100줄)

단일 계층 보고서만으로는 확정할 수 없어 전수 grep으로 따로 조사한 항목이다. 정의와 소비자가 층을 가로지른다.

- X-1 레지스트리 죽은 해시 2개: `components_registry._sha256`(호출 0)과 `_download`(호출 0, `provisioning/downloader`로 대체됨) → 삭제. `_write_bottle_payload`(호출 1곳)와 pot 메타해시는 실사용이라 유지.
- X-2 파일 해시 2벌: `manifest._sha256_file`(64KB 재읽기)과 `payload._sha256`(1MB 재읽기) → 단일화 (청크 크기는 다이제스트와 무관).
- X-3 완전 고아 `PotProgress` (`pot_coordinator.py:623` 발행 1, 구독 운영·테스트 전부 0) → 발행 중단.
- X-4 고아 3종 `StaleFound/PotStatus/StartupUnlocked` (발행 1~2, 운영 구독 0, 테스트 구독만) → 구독 배선 또는 발행 중단.
- X-5 버스 죽은 표면 `emit_sync/off`와 모듈 래퍼 `emit/on` (운영 0, 테스트만) → 테스트 헬퍼로 이동.
- X-6 심·별칭·호환 인자 일괄 매장 (운영 수입·전달 0, 테스트 5개 import와 1개 kwarg만 수정).
- X-7 `AppState` 이중 리터럴 12곳 → Enum 단일 (값 범위 밖 리터럴 없음, `str` Enum이라 양쪽 호출자 동작).
- X-8 `_format_speed` 2벌 → executor 의미 유지로 통일 (GB 티어와 `M/s` 표기 — `MB/s`는 8폭 절단 버그 실측).
- X-9 진행바 2벌 → pct/bar-frac 계산만 공유, 출력 경로(버스 대 터미널)는 분리 유지.
- X-10 `_sanitize` 충돌 → 병합 금지(영역 다름), 개명만.
- 정정: W-12의 "`_sanitize` 2벌"은 성립하지 않음 — executor/committer 쪽은 이미 제거되어 정의 1곳만 잔존.
- 스킵: `payload/manifest` 살아있는 호출 사슬, `provisioning/downloader` 대체자, 고아 이벤트의 테스트 구독, `QtEventBridge`와 main_window 구독 6곳, `heal_matrix` 렌더러 본체.

### 3.6 6차 — infra 13모듈 13건 (F-1~F-13, 신규 약 350줄)

`provisioning/`·`ytdlp/` 하위는 제외한 최상위 13모듈만 다룬다.

- F-1 죽은 업그레이드 사슬: `upgrade_packages/_frozen_upgrade_ytdlp/_download_to/_get_pypi_whl_url/_overlay_root/_refresh_overlay_sys_path` (운영 0, 일부 테스트 0) → 삭제.
- F-2 `pot_provider_service.py` 30심볼 re-export 파사드 (파사드 경로 운영 생존 5개만) → 리프 직접 import.
- F-3 exe 리졸버 분산: `_ffmpeg_root/_node_root/server_home` 3벌과 `exe_suffix` 5벌과 `_NO_WINDOW` 별칭과 `_npm_command` 재구현 → `os_platform` 단일 진실.
- F-4 버전 프로브 4벌과 `_ver_tuple/_norm` 이중 비교 → 단일 `probe_version`.
- F-5 체크섬·다운로드 4경로(죽음 3 + `urlretrieve` 레거시)와 sha 파서 3벌과 매니페스트 2벌 → `provisioning/downloader`와 단일 sha 파서.
- F-6 `dep_fault_signal.analyze`와 `orchestrator.handle_runtime_fault` 이중 판정 → 판정은 orchestrator 단일, analyze는 분류만.
- F-7 전달 래퍼 5종 (`_safe_extract`/kill_tree 포워더/`_kill`/`assign_to_job_object`/`_exe_suffix`) → 직접 import·인라인.
- F-8 `cli_raw` 사슬 (W-10과 동일) → 삭제.
- F-9 레지스트리 죽음·레거시 5건 (`_logcb/_sha256/_fetch_url` 호출 0, `_resolve_btbn_ffmpeg/_ensure_ffmpeg_macos` 테스트 전용) → 삭제.
- F-10 `cleaner`의 `glob+os.path` 20곳과 함수 내 import, `paths/archiver/os_platform` 잔재 → `pathlib` 일괄 전환.
- F-11 수동 `hashlib` 청크 루프 → `hashlib.file_digest` (3.11 이상).
- F-12 `get_writable_base` 대 `config.writable_base` 2벌, `watchdog` 대 Qt 타이머·수동 monotonic 3벌 → 각 단일.
- F-13 미사용 accessor·빌드 전용 (`watchdog.elapsed/remaining`, `extract_video_id/read_server_log_tail` 테스트 전용, `build/save_manifest` 빌드 스크립트 전용) → 정리.
- 스킵(infra): `_extract_from_whl/_extract_pylib_whl`(executor 실호출), `_PulseBarUpdater`(출력 스펙 상이 → O-7에서 확정), `_EXEC_BROKEN` 공유 상수, `archiver` 수동 `infolist`(3.12에 `filter=` 없음), `pot_server`의 `os.path` 25곳(전환과 묶어야 함).

### 3.7 7차 — provisioning 17모듈 13건 (G-1~G-13, 신규 약 300줄)

`__init__.py` 제외 17모듈. 수급 파이프라인의 심장부라 위임 깊이까지 실측했다.

- G-1 `Manager.resolve/provision/commit` 1줄 위임 (깊이+1, 로직 0). 최대 깊이 5 (`updater→ensure_all→_ensure_all_locked→Manager 1줄→실체→다운로더`) → 실체 직접 호출.
- G-2 `Committer._emit_via_log` (호출 0, `Executor._emit_via_log`와 동형) → 삭제.
- G-3 `_emit` 4벌(발산 조건 분기)과 `FETCH/FFMP` 5곳 kwargs 어댑터와 `_to_scope` 표 2벌 → 단일화.
- G-4 sha 파서 3벌(하나는 `lstrip("*")` 누락)과 host-ffmpeg 후보·승격 2벌 → 단일 파서·단일 승격.
- G-5 완전 죽음 4건 (`_created_loops` 쓰기만, `_get_or_create_event_loop`·`transition_ytdlp_to_stable`·`manifest.remove_component` 호출 0) → 삭제.
- G-6 `state_resolver` UPDATE 분기 (유일 운영 호출자가 versions 전달 0) → 분기 삭제 또는 호출 배선.
- G-7 테스트 전용 7건 (`resolve_all_sync`/파사드 `_on_progress`/`orchestrator.run`/`lock.is_busy`/`download_all`/`get_history`/`Verdict.usable·is_outdated`) → 계약 유지분만 남기기.
- G-8 `sys.platform` 분기 잔재 (executor 6곳 등) → `os_platform` HAL (`is_linux()` 1개 추가).
- G-9 수동 sha 루프 2곳 → `hashlib.file_digest` (스트리밍 다운로드는 제외).
- G-10 수동 쿼리 조립과 ghcr 토큰 2벌 → `urlencode` 단일화.
- G-11 함수 내 지연 import 8건 → 최상단으로 (순환 있는 것만 유지).
- G-12 5-enum 중복 (`State/Gate/ComponentHealth/LifecycleState/PotState`) → 층 단일 작업이 아니라 횡단 후속, 당장은 브리지 주석에 SSOT 표기.
- G-13 1호출자 체인 (`_fetch_text/json_sync`, `_fetch_from_*` 4종 등) → 접기.
- 스킵: `POTProvisioner.ensure`·`Verifier.verify*`·`_fetch_*` 생사슬(실호출), `_run_sync`(유일 실행자), 지터 백오프(표준 원시 없음), 스트리밍 해시(`file_digest` 불가), 순환 회피 지연 import.

- 스킵(provisioning): `POTProvisioner.ensure`·`Verifier.verify*`·`_fetch_*` 생사슬(실호출), `_run_sync`(유일 실행자), 지터 백오프(표준 원시 없음), 스트리밍 해시(`file_digest` 불가), 순환 회피 지연 import.

### 3.8 8차 — ytdlp 4모듈 10건 (Y-1~Y-10, 신규 약 150줄)

- Y-1 CLI 시대 잔재 6건 (`runner.download/extract_cookies` 운영 0, `parse_progress_line/batch_percent/_to_bytes` 테스트만, `YtdlpError.is_dep_fault` 운영 0) → 삭제. in-process가 본선.
- Y-2 `inprocess.probe/ProbeResult/_declared_version` 사슬 (판정 사용 0, ADR-017 폐기) → 삭제. `reset_cache`는 스크립트 전용이라 스크립트로 이동.
- Y-3 이중 실행 (`runner.extract_info` 대 `inprocess.extract_info/download`, 호출 2:1:1) → 진입 단일화.
- Y-4 쿠키 5벌과 키 철자 3종, `_has_configured_cookies` 미스매치 → 단일 주입.
- Y-5 sys.path 오버레이 3벌 (`inprocess.bootstrap`/`committer._refresh_overlay`/whl 직후) → 단일 `ensure_overlay()`.
- Y-6 버전 3중 판독 → `verifier.verify_python_pkg`를 SSOT로.
- Y-7 팩토리 역전 (`make_ytdlp_logger` 운영 0 대 직접 인스턴스 2곳) → 팩토리 삭제·직접경로 유지.
- Y-8 `glob+os.path`·`_exe_suffix`·`platform.system()` 잔재 → `pathlib`·`os_platform`.
- Y-9 포맷 정렬 3권위 (`-S` 전달 대 media rank 대 selector 문자열, `/b` 정반대) → 정렬 1곳.
- Y-10 의도적 가드 2건 (항상 False/`NotImplementedError`, 테스트만) → 계약 주석으로.
- 스킵: `runner.extract_info` 본체·in-process 실경로·`YtLoggerBridge` 주입 계약·`binary.upgrade` 종단.

### 3.9 9차 — pipeline 6모듈 9건 (P-1~P-9, 신규 약 300줄)

`target_downloader/` 하위 제외 최상위 6모듈.

- P-1 `DownloadContext` 선언 18필드 대 동적 속성 12곳 → 선언에 올리거나 얇게.
- P-2 진행 어댑터 4벌 (`youtube_vod._emit`/`_bridge_log`/updater 람다/chzzk 틱) → 단일 `_emit_progress`.
- P-3 워치독 4속성 스윕 2벌과 단일 1벌과 수동 monotonic → 단일 heartbeat.
- P-4 분류 2벌 (`classifier` 대 `content_type.detect*`) → 하나로.
- P-5 라이브/VOD 이중 루프 (스레드 2개 대 동기 루프) → 단일 레코더.
- P-6 폴트 어댑터 3벌 (싱크 1곳) → 단일 `intercept(repair)`.
- P-7 죽음 9건 (`StreamCapability` 헬퍼 5·`ClassifiedTarget.is_live`·`ctx.add_error/errors`·`emit_download_header`, 호출 0) → 삭제.
- P-8 이중 완료 (notify 플래그·직접 emit·버스·ABORT 2줄) → 완료 1곳.
- P-9 `youtube_live` 3줄 패스스루 (W-20과 동일) → 직접 import.
- 스킵: `hook/pp_hook/emit_progress_tick`·`intercept` 본체·`record_live_stream`·`finalize` 본체·`ItemClassifier` (실호출).

### 3.10 10차 — downloader 9모듈 8건 (T-1~T-8, 신규 약 200줄)

- T-1 이중 진입 (`dispatch` 테이블 대 if-chain, CLIP/VOD는 조회만) → 하나로.
- T-2 라이브 레코더 2벌 (chzzk 대 live_recorder, 파이프·경로·워치독 동형) → 단일 레코더.
- T-3 인증 게이트 2벌 (강등 대 스킵, 같은 조건)과 쿠키 키 불일치 → 단일 게이트·단일 키.
- T-4 포맷 계약 3벌과 selector 정반대 → 단일 계약.
- T-5 죽음 2건 (`_extract_yt_id` 참조 0, `resolve_merge_container` 운영 0) → 삭제.
- T-6 얇은 래퍼 5종과 `youtube_live` 패스스루 → 접기.
- T-7 에러 분류 래퍼와 상수 2벌과 하트비트 상수 2벌(값 동일) → 단일화.
- T-8 파일명 계약 2벌 (수동 f-string 대 yt-dlp 템플릿) → 단일 계약.
- 스킵: `download_target/expand_targets/_make_ytdl_opts` 본선, emit 로그 2종, chzzk 실경로, naming sanitize(영역 다름), VOD 실경로.

### 3.11 11차 — ui 5모듈 10건 (U-1~U-10, 신규 약 250줄)

`dialogs/`·`components/` 하위 제외 최상위 5모듈.

- U-1 그림자 중복 정의 3건 (last-wins라 첫 본문 실행 불가) → 삭제.
- U-2 호출 0 메서드 7건 (버스 대체 레거시) → 삭제.
- U-3 콘솔 헬퍼 3건 (운영 0, 테스트만)과 `groupbox_qss` (참조 0) → 테스트로 이동·삭제.
- U-4 스레드 회수 3벌 (12줄 동형) → 단일 헬퍼.
- U-5 진행 슬롯 API 3벌 (차이는 추적 여부뿐) → 단일 슬롯.
- U-6 상태 3진실 (`ctrl.state` 대 `AppState` 대 문자열) → `SessionState` 단일.
- U-7 원시 문자열 10곳 → X-7과 묶어 Enum 단일.
- U-8 theme 자기중복 (QSS 2벌 정의·동형 블록·hex 20곳) → 단일 정의·상수.
- U-9 게이트 프록시 14개 → 직접 접근.
- U-10 TUI·F12 이중 렌더 (슬롯·절단·`is_status` 2벌) → 렌더 1곳·투영 2곳.
- 스킵: `update_ui_state` 본체·실경로 렌더·`log_mirror` 정본·이중 투영 자체·God-object 분할(구조 작업이라 범위 밖).

### 3.12 12차 — components 3·dialogs 7모듈 10건 (V-1~V-10, 신규 약 200줄)

- V-1 `header_bar.py` 통째로 (인스턴스화 0, main_window 인라인 재구축) → 삭제.
- V-2 호출 0 메서드·그림자 정의 (U-2와 동일 10건, components·dialogs 범위 재확인) → 삭제.
- V-3 픽셀 기하학 테스트 전용 8건 (운영 0) → 테스트로 이동.
- V-4 코덱 포크 (`normalize_video_codec` 대 `short_codec`, hevc 드리프트) → 위임.
- V-5 얇은 래퍼 4건 (`action_bar.text/setText/clear`, 쓰기 전용 setter) → 삭제.
- V-6 죽음 상수·별칭 4건 (`RESULT_OK` 등) → 삭제.
- V-7 `countdown.py` 통째로 (W-11과 동일, smoke 전용) → 삭제.
- V-8 이중 튜플 11곳과 태그 3벌 → X-7·C-7과 묶어 단일.
- V-9 설정 다이얼로그 내부 전용 15 메서드 → 유지 (Qt·시그널 구동).
- V-10 `custom_combo` Qt 오버라이드 5종 → 유지 (프레임워크 호출).
- 스킵: `ActionBarWidget/update_state`·`FormatPickerController` 본체·실장착 다이얼로그·F12 실경로·Qt 오버라이드 전부.

### 3.13 13차 — workers 3모듈 8건 (R-1~R-8, 신규 약 100줄)

- R-1 이중 발행 3쌍 (Qt 4신호와 버스 4종 병렬, Qt 트리플 연결 포함) → 버스 단일.
- R-2 폴트 어댑터 3벌과 성공 판정 3벌 → 단일 `intercept`.
- R-3 프로비전 콜백 3벌 (kwargs unpack 동형) → 단일 `_emit`.
- R-4 컨텍스트 이중 리셋과 1객체 4이름 워치독과 Signal 혼입 → 단일 리셋·단일 이름.
- R-5 완료 3홉 (notify 플래그·직접 emit·버스) → 완료 1곳.
- R-6 정렬·행조립 2벌과 쿠키 주입 4곳·키 불일치 → 단일 조립·단일 키.
- R-7 죽음 3건 (`_is_bot_block`·`_reset_loop_state`·`DownloadWorker.terminate`, 호출 0) → 삭제.
- R-8 죽은 잔재 3건 (`_RAW_VERSION_CMDS`·`YoutubeDL` 별칭·`_RETRY_CLIENTS` 미사용) → 삭제.
- 스킵: 3대 워커 본체·실경로 메서드·`kill_live_process`·`cancel/run` 실연결.

### 3.14 14차 — 스킵분 횡단 재심 7건 (O-1~O-7, 신규 약 100줄)

스킵 사유가 의존성 그래프였던 것만 재조사했다. 완전 정당한 항목(`QtEventBridge`, 재시도 계약, READY 판정권, `SpeedWindow`, `clean_ansi`, `format_bytes`, CJK 폭, 실호출 본체, 순환 회피 import, 지터 백오프, God-object 분할)은 손대지 않았다.

- O-1 `MainWindow.format_target_url` 래퍼 (호출 0, core 본체는 직접 호출 1곳) → 삭제.
- O-2 `emit_progress` (유일 호출 `ProgressBar._emit`) → D-1 팩토리 작업과 묶어 인라인.
- O-3 고아 3종 배선 또는 삭제: `StaleFound→_on_stale_found`(어댑터 1+`on()` 1), `PotStatus→_on_pot_status`(어댑터 1+`on()` 1, Qt 중복 주의), `StartupUnlocked→_on_startup_unlocked`(어댑터 1+`on()` 1). 삭제 시 emit 4곳·클래스 3개·테스트 2곳·문서 3행 정리. Qt 병렬이 동일 페이로드라 둘 다 안전.
- O-4 `ChecksumMismatchError` 4필드 (읽기 0) → 필드 삭제·메시지 유지.
- O-5 단일 파일 내부 전용 6건 → 호출처 인라인 (D-2 작업과 묶음).
- O-6 `_status_lines` 대 `_progress_lines` (같은 제자리 계약) → 판정 1곳.
- O-7 `_PulseBarUpdater` (인스턴스화 1곳) → `ProgressBar` pulse 모드로 흡수.

---

## 4. 정비 및 정상화 로드맵

| 우선순위 | 작업 항목 | 대상 모듈 | 조치 상태 | 정비 내용 |
| :---: | :--- | :--- | :--- | :--- |
| P2 | 생성물 추적 해제 | `mirrors/` + `.gitignore` + CI | 대기 | 약 310k줄 제거, `--check` 유지 |
| P2 | 런타임 의존 4개 삭제 | `pyproject.toml` + pilot 서버 | 대기 | `uv lock --check` 통과 |
| P2 | 죽은 코드 삭제 | tool_log/time_helper/countdown/ProgressManager/getters/runner 파서/cli_raw/심/별칭/snapshot/emit_err/포맷터 | 대기 | 중복 제외 약 600줄 |
| P3 | 파사드/래퍼 축소 | installer/bridge/youtube_live/gate/bus 접착제/playlist/client_opts | 대기 | 약 300줄 |
| P3 | 중복 단일화 | sha256/emit/속도/조판/chzzk/경로/오류어휘/버스 | 대기 | 약 900줄 |
| P3 | 표준라이브러리 전환 | cleaner/archiver/paths/urlsplit/pathlib/datetime | 대기 | glob/os.path 제거 |
| P2 | 횡단 죽음 삭제 | 레지스트리 해시 2개/PotProgress/심·별칭 | 대기 | 약 100줄, 테스트 6곳 수정 |
| P2 | infra 죽음·파사드 삭제 | 업그레이드 사슬/pot_provider 파사드/래퍼 5종/레지스트리 5건/accessor | 대기 | 약 250줄 |
| P3 | infra 단일화 | exe 리졸버/프로브/다운로드·sha/판정/SSOT/file_digest/pathlib | 대기 | 약 100줄 |
| P2 | provisioning 죽음 삭제 | 파사드 `_on_progress`/브리지 죽음/UPDATE 분기/`_emit_via_log` 중복본 | 대기 | 약 120줄 |
| P3 | provisioning 단일화 | 1줄 위임 3개/emit 4벌/sha 파서/host 승격/enum 5벌 | 대기 | 약 180줄 |
| P2 | ytdlp·pipeline 죽음 삭제 | CLI 잔재/probe 사슬/죽음 9+2건/팩토리 역전 | 대기 | 약 150줄 |
| P3 | 실행·분류·어댑터 단일화 | 이중 실행/쿠키/오버레이/어댑터 4벌/분류 2벌/게이트 | 대기 | 약 350줄 |
| P2 | ui·위젯 죽음 삭제 | 그림자 정의/레거시 메서드/header 통째/countdown | 대기 | 약 250줄 |
| P3 | ui 상태·슬롯·테마 단일화 | 회수 3벌/슬롯 3벌/상태 3벌/QSS 2벌/이중 렌더 | 대기 | 약 200줄 |
| P2 | workers 죽음 삭제 | 미호출 3건·잔재 3건 | 대기 | 약 40줄 |
| P3 | workers 발행·어댑터 단일화 | 이중 발행/폴트·콜백 3벌/리셋·완료·조립 | 대기 | 약 60줄 |
| P2 | 스킵 재심 확정분 | 래퍼·고아 배선/삭제·필드·내부함수·슬롯·pulse | 대기 | 약 100줄 |

---

## 5. 최종 검증 결과

미조치 보고서이므로 검증은 명령어 모음으로 갈음한다 (조치 후 갱신 예정):

```bash
# 0. 참조 0건 재확인 (삭제 전 필수)
rg -n "import httpx|from httpx|load_dotenv|from dotenv|from fastmcp|from mcp" minint/ ; echo $?
rg -n "from minint.core.tool_log|from minint.core.time_helper|ActionCountdownDialog\(|ProgressManager\(|get_record_by_path|parse_progress_line|batch_percent|cli_raw|from minint.control.pot_manager|DownloadController[^ ]|pot_manager=|\.snapshot\(\)|emit_err\(|safe_log_msg|format_kv_line|format_pick_menu|format_analysis_counts" minint/ main.py scripts/

# 1. 삭제 후 회귀
uv run pytest tests/ -q
uv run ruff check

# 2. 생성물 재생성 확인
uv run python scripts/sync_mirrors.py --check

# 3. 규모 재확인
wc -l minint/control/*.py minint/core/*.py minint/core/diagnostics/*.py minint/infra/*.py

# 4. 횡단 6항 재확인
grep -rn "PotProgress\|ProgressManager(\|DownloadController\|pot_manager=" minint/ main.py scripts/ tests/  # PotProgress 발행 1곳만, 구독 0
grep -rn "def _sha256\|def _download" minint/infra/components_registry.py  # 호출처 대조용

# 5. infra 재확인
grep -rn "upgrade_packages\|_download_to\|_get_pypi_whl_url\|_refresh_overlay_sys_path\|_fetch_url\|assign_to_job_object\|read_server_log_tail" minint/ main.py scripts/  # 운영 0건

# 6. provisioning 재확인
grep -rn "_created_loops\|_get_or_create_event_loop\|transition_ytdlp_to_stable\|resolve_all_sync\|_emit_via_log" minint/ main.py scripts/  # 운영 호출처 대조용

# 7. ytdlp·pipeline·downloader·ui 재확인
grep -rn "parse_progress_line\|batch_percent\|runner\.download(\|make_ytdlp_logger\|inprocess\.probe(" minint/ main.py scripts/  # 정의·주석만
grep -rn "_extract_yt_id\|resolve_merge_container\|HeaderBarWidget\|groupbox_qss\|RESULT_OK" minint/ main.py scripts/  # 운영 0건
wc -l minint/pipeline/*.py minint/pipeline/target_downloader/*.py minint/ui/*.py minint/ui/components/*.py minint/ui/dialogs/*.py

# 8. workers 재확인
grep -rn "_is_bot_block\|_reset_loop_state\|worker_dl\.terminate\|_RAW_VERSION_CMDS" minint/ main.py scripts/  # 정의·주석만

# 9. 스킵 재심 재확인
grep -rn "self\.format_target_url\|emit_progress(\|exc\.expected\|exc\.computed" minint/ main.py scripts/  # O-1·O-2·O-4 대조용
```

**조치 후 지표 (예정)**: `pytest` 전량 통과, `ruff` 0건, `mirrors/` 미추적 상태에서 CI `--check` 통과.

---

## 부록. ponytail 원문 목록 (중복 표기 유지)

### W. 전수 20건

1. delete `mirrors/*.md` 파생 복사본 107개 (약 310k줄). CI에서 생성하고 gitignore에 추가. [mirrors/]
2. delete 미사용 런타임 의존 httpx/dotenv/fastmcp/mcp (`minint/`에서 import 0건). dependencies에서 제거. [pyproject.toml:7-18]
3. delete fastmcp의 유일한 소비자인 `scripts/qt_pilot_server.py` 120줄. 의존과 함께 파일 삭제. [scripts/qt_pilot_server.py:5]
4. delete 운영 호출 0건인 `minint/core/tool_log.py` 134줄 (테스트 전용). 사용처에 urllib/subprocess 인라인. [minint/core/tool_log.py:43] (=K-11)
5. shrink `emit_event/emit_dl/emit_progress/emit_component/emit_error_*` 빌더 6종. 단일 LogEvent 팩토리로. [minint/core/diagnostics/log_emitter_service.py:500] (→D-1에서 확장)
6. reuse 64KB 청크 sha256 루프 4벌. 단일 `minint/infra/hash_util._sha256_file`로. [minint/infra/provisioning/manifest.py:413 / payload_manifest.py:83 / components_registry.py:155 / downloader.py:223]
7. yagni 1줄 위임 3개인 `ProvisioningManager`. Planner/Executor/Committer를 직접 호출. [minint/infra/provisioning/installer.py:38]
8. yagni 동기 래퍼와 죽은 `_get_or_create_event_loop/_created_loops`. 죽은 부분 삭제 후 단일 `_run_sync` 유지. [minint/infra/provisioning/bridge.py:15]
9. delete 테스트 전용인 `parse_progress_line/batch_percent` (약 80줄). 테스트 명세로 유지하거나 tests/helpers로 이동. [minint/infra/ytdlp/runner_service.py:460]
10. delete 운영 호출 0건인 `cli_raw/_cli_base/_cli_env` (약 80줄). `subprocess.run --version` 인라인. [minint/infra/updater.py:701]
11. delete 운영 인스턴스 0건인 `ActionCountdownDialog` (smoke_test 전용). 파일과 re-export 삭제. [minint/ui/dialogs/countdown.py:7]
12. reuse 12줄짜리 `_emit_via_log` 2벌과 `_format_speed` 2벌과 `_sanitize` 2벌. 각각 단일 헬퍼로. [minint/infra/provisioning/executor.py:521 / committer.py:104]
13. stdlib `glob+os.path.join/isfile/isdir/os.remove`. `Path.glob/is_file/unlink(missing_ok=True)`로. [minint/infra/cleaner.py:5]
14. stdlib 수동 parents/isabs 검사. `Path.is_relative_to()/is_absolute()`로. [minint/infra/archiver.py:72]
15. stdlib `os.makedirs/dirname`. `Path.mkdir(parents=True)/Path.parent`로. [minint/infra/paths.py:14]
16. delete 운영 사용자 0명인 `ProgressManager` (re-export 전용). `ProgressBar`만 유지. [minint/core/diagnostics/progress_bar.py:188] (=D-4)
17. delete 저장소 전체 참조 0건인 `get_record_by_path/get_record_by_id`. `MediaRecord/add_record` 유지. [minint/core/media_library.py:114] (=K-13 일부)
18. delete 운영 수입처 0곳인 21줄 re-export 심 `pot_manager.py`. 직접 `pot_coordinator`를 import하고 테스트 5곳 수정. [minint/control/pot_manager.py:8] (=C-8)
19. delete 운영 참조 0건인 15줄 `parse_sec`. `datetime.strptime/fromisoformat` 인라인. [minint/core/time_helper.py:4] (=K-12)
20. yagni 1줄 지연 import 래퍼 `youtube_live.py`와 `__init__` 별칭. 직접 import. [minint/pipeline/target_downloader/youtube_live.py:12]

### C. control 12건

1. shrink 4갈래 `_heal_missing`. 단일 표로. [minint/control/pot_coordinator.py:255]
2. shrink `on_bus_*` 5개와 `subscribe_bus`. 단일 표 순회로. [minint/control/startup_coordinator.py:213]
3. shrink Qt 시그널과 EventBus 병렬 발행. 버스 발행만 남기기. [minint/control/controller.py:134 / minint/control/pot_coordinator.py:649]
4. shrink `_note`의 TUI 라우팅 행렬. `to_tui = is_error or is_progress or is_component_event`로. [minint/control/pot_coordinator.py:154]
5. reuse POTCoordinator와 MainWindow에 중복된 `_retire/_drop_retired`. 단일 헬퍼로. [minint/control/pot_coordinator.py:582]
6. shrink 독립 함수 7개를 `GateState` 메서드로 접기. [minint/control/gate_state.py:46]
7. shrink `AppState`와 문자열의 이중 리터럴. `AppState` 비교만 남기기. [minint/control/gate_state.py:18]
8. delete `pot_manager.py` 심 (=W-18). [minint/control/pot_manager.py:8]
9. delete 참조 0건인 `POTManager/DownloadController` 별칭. [minint/control/pot_coordinator.py:770]
10. yagni 전달 0건인 `pot_manager=` 호환 인자. 단일 인자로. [minint/control/startup_coordinator.py:57]
11. yagni 단일 호출자 dialog getter와 `_default_emit` 래퍼. 인라인. [minint/control/integrity_notice.py:47]
12. delete 호출 0건인 `StartupState.snapshot()`. [minint/control/startup_state.py:68]

### K. core 20건

1. shrink picker 4층 체인. 단일 `format_picker_table` 진입으로. [minint/core/media.py:669]
2. reuse 비트레이트 4벌. 단일 헬퍼로. [minint/core/media.py:190]
3. shrink chzzk clip/vod/live 3벌. 단일 디스패치로. [minint/core/chzzk_client.py:63]
4. reuse 코덱 3벌과 overlay 재구현. 단일 `short_codec`으로. [minint/core/media.py:909]
5. shrink 표엔진 2벌과 행추출 5벌. 하나의 엔진으로. [minint/core/media.py:328]
6. shrink 기술자 3벌 (운영은 `_spans`만 사용). [minint/core/media.py:922]
7. reuse 식별자 3벌 (`base_format_id` 호출 0건). 단일 `_display_id`로. [minint/core/media.py:233]
8. shrink 경로 리졸버 6벌. 단일 진실 공급원으로. [minint/core/config.py:45]
9. delete 운영 구독 0건인 고아 버스 이벤트 4종. [minint/core/event_bus.py:48]
10. shrink 4중복 `PotState`. 단일 Enum으로. [minint/core/event_bus.py:71]
11. delete `tool_log.py` 전체 (=W-4). [minint/core/tool_log.py:22]
12. delete `parse_sec` (=W-19). [minint/core/time_helper.py:4]
13. delete 라이브러리 getter (=W-17 일부). [minint/core/media_library.py:114]
14. stdlib chzzk 수동 URL/날짜/확장자 파싱. urlsplit/pathlib/fromisoformat으로. [minint/core/chzzk_client.py:41]
15. stdlib 부분문자열 URL 판정 8곳. hostname 파싱 헬퍼로. [minint/core/site_detector.py:64]
16. stdlib glob+os.path 14곳. pathlib로. [minint/core/media.py:1059]
17. yagni client_opts 1호출자 패스스루와 죽은 코드. 인라인. [minint/core/client_opts.py:84]
18. reuse `_get_json` 2벌과 라이브 파서. 단일 파서로. [minint/core/chzzk_client.py:40]
19. yagni 1함수 파일 `playlist.py`. 인라인. [minint/core/playlist.py:6]
20. yagni 얇은 위임 5건. 직접 호출로. [minint/core/site_detector.py:36]

### D. diagnostics 11건

1. shrink emit 빌더 7종. 단일 팩토리로. [minint/core/diagnostics/log_emitter_service.py:500]
2. reuse 오류 어휘 2벌과 절단 2벌과 이중 정규화. 단일 위치로. [minint/core/diagnostics/error_log_handler.py:77]
3. yagni 병렬 버스 2벌. 단일 버스로. [minint/core/diagnostics/raw_log_handler.py:121]
4. delete 호출 0건인 `ProgressManager`와 `_format_eta` (=W-16). [minint/core/diagnostics/progress_bar.py:188]
5. delete 죽은 포맷터 5종. [minint/core/diagnostics/log_emitter_service.py:521]
6. reuse `_format_speed` 2벌. 단일 함수로. [minint/core/diagnostics/progress_bar.py:167]
7. shrink history 우회와 매립된 영속화. 단일 `raw()` 진입으로. [minint/core/diagnostics/log_history.py:29]
8. shrink `_sanitize` 이름 충돌. 개명만 하고 합치지 않기. [minint/core/diagnostics/log_emitter_service.py:619]
9. reuse 진행바 렌더러 2벌. 단일 조립기로. [minint/core/diagnostics/progress_bar.py:10]
10. delete 운영 참조 0건인 `safe_log_msg`. 테스트로 이동. [minint/core/diagnostics/log_event.py:204]
11. stdlib `time.strftime` 1줄. datetime으로. [minint/core/diagnostics/log_event.py:138]

### X. 횡단 6항 10건

1. delete 레지스트리 죽은 해시 `components_registry._sha256` (호출 0)과 `_download` (호출 0, 대체됨). [minint/infra/components_registry.py:155]
2. reuse 파일 해시 2벌 `manifest._sha256_file`과 `payload._sha256`. 단일 함수로. [minint/infra/provisioning/manifest.py:413]
3. delete 완전 고아 `PotProgress` (발행 1, 구독 0). 발행 중단. [minint/core/event_bus.py:95]
4. yagni 고아 3종 `StaleFound/PotStatus/StartupUnlocked` (운영 구독 0). 배선 또는 삭제. [minint/core/event_bus.py:48]
5. yagni 버스 죽은 표면 `emit_sync/off`와 모듈 래퍼. 테스트로 이동. [minint/core/event_bus.py:200]
6. delete 심·별칭·호환 인자 일괄 (운영 0, 테스트 6곳 수정). [minint/control/pot_manager.py:8]
7. shrink `AppState` 이중 리터럴 12곳. Enum 단일로. [minint/ui/components/action_bar.py:291]
8. reuse `_format_speed` 2벌. executor 의미 유지로 통일. [minint/infra/provisioning/executor.py:539]
9. reuse 진행바 2벌. 계산만 공유하고 출력 분리 유지. [minint/core/diagnostics/progress_bar.py:10]
10. shrink `_sanitize` 충돌. 개명만 하고 합치지 않기. [minint/core/diagnostics/log_emitter_service.py:619]

### G. provisioning 17모듈 13건

1. yagni 1줄 위임 `Manager.resolve/provision/commit` 3개. 실체 직접 호출로. [minint/infra/provisioning/installer.py:38]
2. delete 호출 0건인 `Committer._emit_via_log` 중복본. [minint/infra/provisioning/committer.py:104]
3. reuse `_emit` 4벌과 어댑터 5곳과 `_to_scope` 표 2벌. 단일화로. [minint/infra/provisioning/executor.py:483]
4. reuse sha 파서 3벌과 host-ffmpeg 승격 2벌. 단일로. [minint/infra/provisioning/planner.py:302]
5. delete 완전 죽음 4건 (루프 집합·이벤트루프·전이·컴포넌트 제거). [minint/infra/provisioning/bridge.py:15]
6. shrink 도달 불가 UPDATE 분기. 삭제 또는 배선. [minint/infra/provisioning/state_resolver.py:32]
7. yagni 테스트 전용 표면 7건. 계약 유지분만 남기기. [minint/infra/provisioning/bridge.py:102]
8. stdlib `sys.platform` 분기 잔재. HAL로. [minint/infra/provisioning/executor.py:233]
9. stdlib 수동 sha 루프. `hashlib.file_digest`로. [minint/infra/provisioning/manifest.py:413]
10. stdlib 수동 쿼리 조립. `urlencode`로. [minint/infra/provisioning/downloader.py:149]
11. shrink 함수 내 지연 import 8건. 최상단으로. [minint/infra/provisioning/verifier.py:96]
12. shrink 판정 enum 5벌. 횡단 후속으로. [minint/infra/provisioning/verdict.py:60]
13. yagni 1호출자 체인. 접기. [minint/infra/provisioning/planner.py:87]

### H. ytdlp 4모듈 10건

1. delete CLI 잔재 6건. in-process가 본선. [minint/infra/ytdlp/runner_service.py:539]
2. delete `probe` 사슬 (폐기 선언). `reset_cache`는 스크립트로. [minint/infra/ytdlp/inprocess.py:210]
3. yagni 이중 실행 3곳. 진입 단일화. [minint/infra/ytdlp/runner_service.py:377]
4. reuse 쿠키 5벌과 키 3종. 단일 주입으로. [minint/infra/ytdlp/inprocess.py:391]
5. reuse 오버레이 3벌. 단일 함수로. [minint/infra/ytdlp/inprocess.py:94]
6. reuse 버전 3중 판독. SSOT로. [minint/infra/ytdlp/binary.py:164]
7. shrink 팩토리 역전. 팩토리 삭제. [minint/core/tool_log.py:43]
8. stdlib 잔재 일괄 전환. [minint/infra/ytdlp/inprocess.py:78]
9. shrink 정렬 3권위. 1곳으로. [minint/infra/ytdlp/runner_service.py:200]
10. delete 의도적 가드 2건. 계약 주석으로. [minint/infra/ytdlp/logger_bridge.py:60]

### I. pipeline 6모듈 9건

1. shrink 선언·실사용 분리 컨텍스트. [minint/pipeline/dl_context.py:17]
2. reuse 어댑터 4벌. 단일로. [minint/pipeline/target_downloader/youtube_vod.py:167]
3. reuse 하트비트 3벌. 단일로. [minint/pipeline/live_recorder_handler.py:418]
4. shrink 분류 2벌. 하나로. [minint/pipeline/classifier_service.py:122]
5. shrink 이중 루프. 단일 레코더로. [minint/pipeline/live_recorder_handler.py:292]
6. yagni 어댑터 3벌. 단일로. [minint/pipeline/fault_interceptor.py:30]
7. delete 죽음 9건. [minint/pipeline/classifier_service.py:38]
8. shrink 이중 완료. 1곳으로. [minint/pipeline/finalizer_handler.py:19]
9. yagni 패스스루 (=W-20). [minint/pipeline/target_downloader/youtube_live.py:15]

### J. downloader 9모듈 8건

1. shrink 이중 진입. 하나로. [minint/pipeline/target_downloader/dispatch.py:15]
2. reuse 레코더 2벌. 단일로. [minint/pipeline/target_downloader/chzzk.py:198]
3. shrink 게이트 2벌과 키 불일치. 단일로. [minint/pipeline/target_downloader/flatten.py:76]
4. reuse 포맷 계약 3벌. 단일로. [minint/pipeline/target_downloader/options.py:27]
5. delete 죽음 2건. [minint/pipeline/target_downloader/naming.py:49]
6. yagni 래퍼 5종. 접기. [minint/pipeline/target_downloader/flatten.py:59]
7. reuse 래퍼·상수 2벌. 단일로. [minint/pipeline/target_downloader/error.py:26]
8. shrink 파일명 2벌. 단일로. [minint/pipeline/target_downloader/naming.py:29]

### L. ui 5모듈 10건

1. delete 그림자 정의 3건. [minint/ui/main_window.py:456]
2. delete 레거시 메서드 7건. [minint/ui/main_window.py:861]
3. delete 테스트 전용 3건과 죽은 상수. [minint/ui/log_console.py:1063]
4. reuse 회수 3벌. 단일로. [minint/ui/main_window.py:1317]
5. reuse 슬롯 API 3벌. 단일로. [minint/ui/log_mirror.py:11]
6. shrink 상태 3벌. 단일로. [minint/ui/main_window.py:1560]
7. shrink 문자열 10곳. Enum으로. [minint/ui/main_window.py:906]
8. shrink QSS 자기중복. 단일로. [minint/ui/theme.py:148]
9. yagni 프록시 14개. 직접 접근으로. [minint/ui/main_window.py:338]
10. shrink 이중 렌더. 단일 파이프로. [minint/ui/main_window.py:853]

### M. components 3·dialogs 7모듈 10건

1. delete `header_bar.py` 통째로. [minint/ui/components/header_bar.py:35]
2. delete 호출 0 메서드·그림자 (U-2와 동일). [minint/ui/main_window.py:861]
3. delete 픽셀 기하학 테스트 전용 8건. [minint/ui/components/format_picker_overlay.py:49]
4. reuse 코덱 포크. 위임으로. [minint/ui/components/format_picker_overlay.py:167]
5. delete 래퍼 4건. [minint/ui/components/action_bar.py:183]
6. delete 죽은 상수 4건. [minint/ui/dialogs/notice.py:93]
7. delete `countdown.py` 통째로 (=W-11). [minint/ui/dialogs/countdown.py:7]
8. shrink 이중 튜플·태그 3벌. [minint/ui/components/action_bar.py:291]
9. yagni 설정 내부 15 메서드 — 유지. [minint/ui/dialogs/settings.py:54]
10. yagni Qt 오버라이드 5종 — 유지. [minint/ui/dialogs/custom_combo.py:54]

### N. workers 3모듈 8건

1. shrink 이중 발행 3쌍. 버스 단일로. [minint/workers/updater.py:226]
2. reuse 폴트 어댑터 3벌. 단일로. [minint/workers/analyzer.py:175]
3. reuse 프로비전 콜백 3벌. 단일로. [minint/workers/updater.py:258]
4. shrink 이중 리셋·4이름 워치독. 단일로. [minint/workers/downloader.py:181]
5. shrink 완료 3홉. 1곳으로. [minint/workers/downloader.py:260]
6. reuse 조립 2벌·주입 4곳. 단일로. [minint/workers/analyzer.py:230]
7. delete 호출 0인 3건. [minint/workers/analyzer.py:88]
8. delete 잔재 3건. [minint/workers/updater.py:28]

### O. 스킵 재심 7건

1. delete 호출 0인 래퍼. [minint/ui/main_window.py:968]
2. yagni 1호출자 빌더. 인라인. [minint/core/diagnostics/log_emitter_service.py:529]
3. yagni 고아 3종. 배선 또는 삭제. [minint/core/event_bus.py:48]
4. shrink 쓰기 전용 4필드. 삭제. [minint/infra/provisioning/downloader.py:43]
5. yagni 1호출자 내부함수 6건. 인라인. [minint/core/diagnostics/log_emitter_service.py:602]
6. shrink 상태 슬롯 2벌. 단일로. [minint/ui/dialogs/verbose_log.py:112]
7. yagni 단일 사용자 스레드. 모드로 흡수. [minint/infra/pot_server_service.py:330]

### F. infra 13모듈 13건

1. delete 죽은 업그레이드 사슬 `upgrade_packages` 일체. [minint/infra/updater.py:977]
2. delete 30심볼 re-export 파사드 `pot_provider_service.py`. 리프 직접 import로. [minint/infra/pot_provider_service.py:1]
3. reuse exe 리졸버 3벌과 `exe_suffix` 5벌과 `_NO_WINDOW` 별칭. `os_platform` 단일로. [minint/infra/components_registry.py:167]
4. reuse 버전 프로브 4벌과 이중 비교. 단일 `probe_version`으로. [minint/infra/updater.py:823]
5. reuse 다운로드 4경로와 sha 파서 3벌과 매니페스트 2벌. 단일 경로로. [minint/infra/components_registry.py:82]
6. shrink 이중 복구 판정 `analyze`와 `handle_runtime_fault`. 판정 단일로. [minint/infra/dep_fault_signal.py:311]
7. yagni 전달 래퍼 5종. 직접 import·인라인. [minint/infra/components_registry.py:309]
8. delete `cli_raw` 사슬 (=W-10). [minint/infra/updater.py:760]
9. delete 레지스트리 죽음·레거시 5건. [minint/infra/components_registry.py:57]
10. stdlib `glob+os.path` 20곳과 잔재. `pathlib` 일괄 전환. [minint/infra/cleaner.py:5]
11. stdlib 수동 `hashlib` 청크 루프. `hashlib.file_digest`로. [minint/infra/payload_manifest.py:83]
12. shrink 경로·워치독 이중 진실. 각 단일로. [minint/infra/paths.py:11]
13. delete 미사용 accessor와 빌드 전용. [minint/infra/watchdog.py:87]

---

## 스킵 목록 (전수 — 실체 있어서 유지한 것)

### control 발췌

- `QtEventBridge` — QueuedConnection 스레드 안전, 플랫폼 필수. [minint/control/event_bridge.py:14]
- `schedule_retry/clear_retry/consume_retry` — URL당 1회 dedup 계약, 실제 로직. [minint/control/gate_state.py:78]
- `report_deps/report_pot/_try_emit_ready` — READY 단일 발산 판정권. [minint/control/startup_coordinator.py:195]

### core 발췌

- `SpeedWindow` — `deque+monotonic` 정석, time-window에 maxlen 대안 없음. [minint/core/speed_window.py:11]
- `clean_ansi` — 표준 대체 없음, `re` 사용 정석. [minint/core/text_parser.py:8]
- `format_bytes` — 표준 없음 (`humanize`는 신규 의존이라 금지). [minint/core/media.py:1040]
- `_display_width/_pad_to` — `unicodedata.east_asian_width` 사용 정석. [minint/core/media.py:290]
- `get_browser_cookies` — 호출 2곳 실사용 중. [minint/core/cookies.py:91]

### diagnostics 발췌

- emit 본체 5종 — 운영 10~40곳 실사용. [minint/core/diagnostics/log_emitter_service.py:500]
- `emit_progress` — 내부 전용이나 `ProgressBar._emit` 살아있는 경로. [minint/core/diagnostics/log_emitter_service.py:529] (→O-2에서 인라인 확정)
- `_sanitize/_truncate_msg/_normalize_*`/`strip_boilerplate` — `emit_error_standard/classify` 내부 실경로. (→O-5에서 인라인 확정)
- `sanitize_module_name` — 운영 3곳 실사용. [minint/core/diagnostics/log_event.py:53]
- `log_history` 일체와 raw 내부 핸들러, `subscribe_concise/subscribe_full/flush/shutdown` — 내부 실경로 또는 테스트 직접 사용.
- `format_tree_item/format_target_url` — 내부 1곳 또는 main_window 래퍼. (래퍼는 →O-1에서 삭제 확정)

### 횡단 발췌

- `payload/manifest` 살아있는 호출 사슬과 `provisioning/downloader` 대체자.
- 고아 이벤트의 테스트 구독 — 배선 결정 전까지 유지. (→O-3에서 배선/삭제 확정)
- `QtEventBridge`와 main_window 구독 6곳 — 살아있는 양쪽 끝점.
- `heal_matrix` 렌더러 본체 — 스크립트 전용 출력, 버스화 대상 아님.

### infra 발췌

- `_extract_from_whl/_extract_pylib_whl` — executor 실호출 살아있음. [minint/infra/updater.py:873]
- `_PulseBarUpdater` — 1호출자이나 출력 스펙이 `ProgressBar`와 상이. [minint/infra/pot_server_service.py:330] (→O-7에서 pulse 모드 흡수 확정)
- `_EXEC_BROKEN` errno 집합 — 3파일 공유 상수, 실사용 중. [minint/infra/dep_fault_signal.py:103]
- `archiver` 수동 `infolist+copyfileobj` — 3.12에 `filter=` 없어서 정당. [minint/infra/archiver.py:95]
- `pot_server`의 `os.path` 25곳 — 동작 코드이므로 F-10 전환과 묶어야 함.

### provisioning 발췌

- `POTProvisioner.ensure`·`Verifier.verify*`·`Planner._fetch_*` 생사슬 — 실호출 살아있음.
- `_run_sync` — 3개 래퍼의 유일한 실행자. [minint/infra/provisioning/bridge.py:34]
- `Downloader._download_with_retry` 지터 백오프 — 표준에 재시도 원시 없음, 신규 의존 금지.
- 스트리밍 다운로드 해시 — `file_digest` 불가 (파일 객체 필요).
- `ChecksumMismatchError` 필드 — 쓰기 전용이나 타입 자체는 살아있음.
- 순환 회피 지연 import — 끌어올리면 순환 재발.

### ytdlp·pipeline·downloader 발췌

- `runner.extract_info` 본체·in-process 실경로·`YtLoggerBridge` 주입 계약·`binary.upgrade` 종단.
- `hook/intercept/record_live_stream/finalize/ItemClassifier` 본체 (실호출).
- `download_target/expand_targets` 본선, emit 로그 2종, VOD 실경로.

### ui·components·dialogs 발췌

- `update_ui_state` 본체·실경로 렌더·`log_mirror` 정본·이중 투영 자체 (의도된 설계).
- `ActionBarWidget/FormatPickerController`/실장착 다이얼로그·F12 실경로·Qt 오버라이드 전부.
- 설정 내부 15 메서드·콤보 오버라이드 5종 — 프레임워크 구동이라 유지.

### workers 발췌

- 3대 워커 본체·실경로 메서드·`kill_live_process`·`cancel/run` 실연결 — 유지.

순증감 (중복 제외): 제거 가능 약 314k줄 (mirrors 약 310k + 코드 약 3,900줄), 제거 가능 의존 4개 (httpx, python-dotenv, fastmcp, mcp).
