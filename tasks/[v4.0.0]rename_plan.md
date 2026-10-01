# Plan+ | 실시간 모듈 변경 추적

> 생성일: 2026-10-01  
> 목적: 프로젝트 정리 및 모듈명 재작성 작업 중 **실시간으로 갱신되는** 변경 모듈 목록  
> 상태: 진행 중 (In Progress)  
> 테스트: `uv run pytest tests/ -q` → 962 passed, 2 skipped, 1 warning (pre-existing)

---

## 📋 작업 개요

### Request
프로젝트 폴더 대청소 (쓰레기/더미 파일 제거, 폴더 체계적 재배치) 및 4계층 아키텍처 + 실무 네이밍 규칙에 맞게 **~100개 모듈의 이름 재작성**.

### 핵심 원칙
1. **PEP 8 표준**: `snake_case` (소문자 + 언더스코어), CamelCase/하이피스 금지
2. **실무 유형별 접미사**: `*_panel.py`, `*_dialog.py`, `*_widget.py`, `*_parser.py`, `*_service.py`, `*_model.py`, `*_manager.py`, `*_coordinator.py`, `*_client.py`, `*_util.py`, `*_helper.py`
3. **금기 사항 (Anti-Patterns)**:
   - 파이썬 내장 모듈명 선점 금지 (`json.py`, `os.py`, `sys.py`, `requests.py` 등)
   - 복수형(Plural) 이름 지양 (단수형 사용)
      - 폴더명과 파일명 중복 금지

---

## 🔄 현재 진행 상황 (Real-time Module List)

### ✅ **완료 (Committed + Uncommitted)**

#### 파일 리네임 (Rename) — 14건
| # | 변경 유형 | 이전 경로 | 새 경로 | 비고 |
|---|---|---|---|---|
| 1 | Rename | `chzzktube/core/chzzk_api.py` | `chzzktube/core/chzzk_client.py` | `*_client.py` |
| 2 | Rename | `chzzktube/core/media.py` | `chzzktube/core/media_model.py` | `*_model.py` |
| 3 | Rename | `chzzktube/core/yt_logger_bridge.py` | `chzzktube/infra/yt_dlp_logger_bridge.py` | infra 계층 이동 |
| 4 | Rename | `chzzktube/infra/components.py` | `chzzktube/infra/components_registry.py` | `*_registry.py` |
| 5 | Rename | `chzzktube/infra/node_provider.py` | `chzzktube/infra/node_provider_service.py` | `*_service.py` |
| 6 | Rename | `chzzktube/infra/pot_provider.py` | `chzzktube/infra/pot_provider_service.py` | `*_service.py` |
| 7 | Rename | `chzzktube/pipeline/classifier.py` | `chzzktube/pipeline/classifier_service.py` | `*_service.py` |
| 8 | Rename | `chzzktube/pipeline/target_downloader/utils.py` | `chzzktube/pipeline/target_downloader/_utils.py` | private 모듈 |
| 9 | Rename (scripts) | `app_pilot_hook.py` | `scripts/app_pilot_hook.py` | 스크립트 폴더 정리 |
| 10 | Rename (scripts) | `bump_version.py` | `scripts/bump_version.py` | 스크립트 폴더 정리 |
| 11 | Rename (scripts) | `qt_pilot_server.py` | `scripts/qt_pilot_server.py` | 스크립트 폴더 정리 |
| 12 | Rename (scripts) | `smoke_test.py` | `scripts/smoke_test.py` | 스크립트 폴더 정리 |
| 13 | Rename (scripts) | `sync_mirrors.py` | `scripts/sync_mirrors.py` | 스크립트 폴더 정리 |
| 14 | Rename | `chzzktube/control/gate_state.py` | `chzzktube/control/gate_state_model.py` | `*_model.py` |

#### 파일 수정 (Modified) — 23건 (소스)
| # | 파일 | 비고 |
|---|---|---|
| 1 | `.gitignore` | 정리 후 불필요한 파일 제외 |
| 2 | `chzzktube/control/pot_manager.py` | 모듈명 참조 업데이트 |
| 3 | `chzzktube/core/client_opts.py` | |
| 4 | `chzzktube/core/dl_platform.py` | |
| 5 | `chzzktube/core/tool_log.py` | |
| 6 | `chzzktube/infra/__init__.py` | |
| 7 | `chzzktube/infra/dep_fault_signal.py` | |
| 8 | `chzzktube/infra/pot_server.py` | |
| 9 | `chzzktube/infra/provisioning/planner.py` | |
| 10 | `chzzktube/infra/updater.py` | |
| 11 | `chzzktube/pipeline/live_recorder.py` | |
| 12 | `chzzktube/pipeline/progress_emitter.py` | |
| 13 | `chzzktube/pipeline/target_downloader/__init__.py` | |
| 14 | `chzzktube/pipeline/target_downloader/chzzk.py` | |
| 15 | `chzzktube/pipeline/target_downloader/dispatch.py` | |
| 16 | `chzzktube/pipeline/target_downloader/flatten.py` | |
| 17 | `chzzktube/pipeline/target_downloader/options.py` | |
| 18 | `chzzktube/pipeline/target_downloader/youtube_vod.py` | |
| 19 | `chzzktube/ui/components/action_bar.py` | |
| 20 | `chzzktube/ui/main_window.py` | |
| 21 | `chzzktube/workers/analyze_worker.py` | |
| 22 | `chzzktube/workers/downloader.py` | |
| 23 | `docs/event_bus_map.md` | 문서 동기화 |

#### 파일 삭제 (Deleted) — 100+건
| # | 파일 | 비고 |
|---|---|---|
| 1 | `f401.json` | 임시/더미 파일 |
| 2 | `f401.txt` | 임시/더미 파일 |
| 3 | `mirrors/` (전체 폴더) | 100+개 미러 문서 자동 생성 폴더 — 정리 완료 |

#### 테스트 파일 수정 (Modified) — 28건
| # | 테스트 파일 | 비고 |
|---|---|---|
| 1 | `tests/conftest.py` | |
| 2 | `tests/test_analysis_retry.py` | |
| 3 | `tests/test_analyze_state.py` | |
| 4 | `tests/test_bug2_done_re_hls.py` | |
| 5 | `tests/test_build_spec_contract.py` | |
| 6 | `tests/test_chzzk_auth.py` | |
| 7 | `tests/test_chzzk_live.py` | |
| 8 | `tests/test_chzzk_live_integration.py` | |
| 9 | `tests/test_context_lifecycle.py` | |
| 10 | `tests/test_coordinator.py` | |
| 11 | `tests/test_defect1_tv_fallback.py` | |
| 12 | `tests/test_deps_fallback_logging.py` | |
| 13 | `tests/test_deps_missing_scenarios.py` | |
| 14 | `tests/test_deps_windows_loop.py` | |
| 15 | `tests/test_dl_errorcode_wiring.py` | |
| 16 | `tests/test_dl_platform.py` | |
| 17 | `tests/test_download_pipeline.py` | |
| 18 | `tests/test_ffmpeg_archive_contract.py` | |
| 19 | `tests/test_ffmpeg_resolver_contract.py` | |
| 20 | `tests/test_first_run_fetch_ux.py` | |
| 21 | `tests/test_gate_state.py` | |
| 22 | `tests/test_media.py` | |
| 23 | `tests/test_progress_inplace_and_terminal.py` | |
| 24 | `tests/test_provisioning_stdlib.py` | |
| 25 | `tests/test_safe_archive_single_source.py` | `components_registry` 경로 수정 |
| 26 | `tests/test_v38_contracts.py` | |
| 27 | `tests/test_yt_logger_bridge.py` | |
| 28 | `tests/test_ytdlp_binary_only.py` | |

---

## 📊 통계

| 구분 | 수량 |
|---|---|
| **파일 리네임 (Rename)** | 14건 |
| **파일 수정 (Modified)** | 23건 (소스) + 28건 (테스트) |
| **파일 삭제 (Deleted)** | 100+건 (mirrors/ 폴더) + 3건 (임시 파일) |
| **총 변경 파일** | ~157건 (git diff --stat 기준) |

---

## ⚠️ 잔여 과제 (Remaining Tasks)

> Latest task: cc765143febf304e10146407f2a6c05eabca7a8a
> 다음은 control 계층입니다. `integrity_notice`, `startup_state`, `pot_manager`의 refcount를 확인합니다:

### 1. `main.spec` 정리
- 현재 `??` (untracked) 상태로 남아있음
- `scripts/` 폴더로 이동하거나, 빌드 시스템에 통합할지 결정 필요

### 2. 네이밍 검증 마감 (38건 예정된 리네임)
- 위 표 참조 — Phase별로 진행 예정 (UI 패널 → Control → Core → Infra → Pipeline → Workers 순)

### 4. 문서 동기화

### 3. 임포트 루트 정리
- ✅ `from chzzktube.infra.components` → `chzzktube.infra.components_registry` 변경 완료 (소스 코드)
- ✅ `from chzzktube.core.chzzk_api` → `chzzktube.core.chzzk_client` 변경 완료 (소스 코드)
- ✅ `from chzzktube.core.media` → `chzzktube.core.media_model` 변경 완료 (소스 코드)
- ✅ `from chzzktube.pipeline.classifier` → `chzzktube.pipeline.classifier_service` 변경 완료 (소스 코드)
- ✅ `from chzzktube.infra.node_provider` → `chzzktube.infra.node_provider_service` 변경 완료 (소스 코드)
- ✅ `from chzzktube.infra.pot_provider` → `chzzktube.infra.pot_provider_service` 변경 완료 (소스 코드)
- ✅ `from chzzktube.core.yt_logger_bridge` → `chzzktube.infra.yt_dlp_logger_bridge` 변경 완료 (소스 코드)
- ⚠️ `docs/deps_integrity_flow.md:514`에 stale reference 남음 (문서만, 코드 아님)

---

## 📋 파일명 재작성 계획 (Module Rename Plan)

### ✅ **완료된 리네임 (14건)**
| # | 이전 경로 | 새 경로 | 상태 |
|---|---|---|---|
| 1 | `core/chzzk_api.py` | `core/chzzk_client.py` | ✅ Staged |
| 2 | `core/media.py` | `core/media_model.py` | ✅ Staged |
| 3 | `core/yt_logger_bridge.py` | `infra/yt_dlp_logger_bridge.py` | ✅ Staged |
| 4 | `infra/components.py` | `infra/components_registry.py` | ✅ Staged |
| 5 | `infra/node_provider.py` | `infra/node_provider_service.py` | ✅ Staged |
| 6 | `infra/pot_provider.py` | `infra/pot_provider_service.py` | ✅ Staged |
| 7 | `pipeline/classifier.py` | `pipeline/classifier_service.py` | ✅ Staged |
| 8 | `target_downloader/utils.py` | `target_downloader/_utils.py` | ✅ Staged |
| 9 | `control/gate_state.py` | `control/gate_state_model.py` | ✅ Staged |
| 10 | `app_pilot_hook.py` | `scripts/app_pilot_hook.py` | ✅ Staged |
| 11 | `bump_version.py` | `scripts/bump_version.py` | ✅ Staged |
| 12 | `qt_pilot_server.py` | `scripts/qt_pilot_server.py` | ✅ Staged |
| 13 | `smoke_test.py` | `scripts/smoke_test.py` | ✅ Staged |
| 14 | `sync_mirrors.py` | `scripts/sync_mirrors.py` | ✅ Staged |

### ⏳ **예정된 리네임 (Pending)**
| # | 이전 경로 | 새 경로 | 계층 접미사 규칙 |
|---|---|---|---|
| 1 | `ui/log_console.py` | `ui/console_panel.py` | `*_panel.py` |
| 2 | `ui/progress_bar.py` | `ui/progress_panel.py` | `*_panel.py` |
| 3 | `ui/log_mirror.py` | `infra/log_bridge.py` | `*_bridge.py` (infra 이동) |
| 4 | `ui/components/action_bar.py` | `ui/components/action_bar_widget.py` | `*_widget.py` |
| 5 | `ui/components/header_bar.py` | `ui/components/header_bar_widget.py` | `*_widget.py` |
| 6 | `ui/dialogs.py` | `ui/dialogs/*.py` (분리) | `*_dialog.py` (Phase 3에서) |
| 7 | `control/integrity_notice.py` | `control/integrity_handler.py` | `*_handler.py` |
| 8 | `control/startup_state.py` | `control/startup_state_model.py` | `*_model.py` |
| 9 | `control/pot_manager.py` | `control/pot_coordinator.py` | `*_coordinator.py` |
| 10 | `core/client_opts.py` | `core/client_opts_model.py` | `*_model.py` |
| 11 | `core/cookies.py` | `core/cookies_util.py` | `*_util.py` |
| 12 | `core/dl_platform.py` | `infra/platform.py` | `*_util.py` (infra 이동) |
| 13 | `core/event_bus.py` | `infra/event_bus.py` | `*_service.py` (infra 이동) |
| 14 | `core/log_emitter.py` | `core/log_emitter_service.py` | `*_service.py` |
| 15 | `core/log_error.py` | `core/log_handler.py` | `*_handler.py` |
| 16 | `core/log_event.py` | `core/log_event_model.py` | `*_model.py` |
| 17 | `core/log_history.py` | `core/log_history_model.py` | `*_model.py` |
| 18 | `core/raw_log.py` | `core/raw_log_handler.py` | `*_handler.py` |
| 19 | `core/speed_window.py` | `core/speed_window_util.py` | `*_util.py` |
| 20 | `core/tool_log.py` | `core/tool_log_util.py` | `*_util.py` |
| 21 | `core/utils.py` | `core/utils_util.py` | `*_util.py` |
| 22 | `core/watchdog.py` | `infra/watchdog.py` | `*_service.py` (infra 이동) |
| 23 | `infra/cleanup.py` | `infra/cleanup_util.py` | `*_util.py` |
| 24 | `infra/dep_fault_signal.py` | `infra/dep_fault_signal_model.py` | `*_model.py` |
| 25 | `infra/paths.py` | `infra/paths_util.py` | `*_util.py` |
| 26 | `infra/payload_manifest.py` | `infra/payload_manifest_model.py` | `*_model.py` |
| 27 | `infra/platform.py` | `infra/platform_util.py` | `*_util.py` |
| 28 | `infra/po_client.py` | `infra/po_client.py` | `*_client.py` (유지) |
| 29 | `infra/pot_server.py` | `infra/pot_server_service.py` | `*_service.py` |
| 30 | `infra/safe_archive.py` | `infra/safe_archive_util.py` | `*_util.py` |
| 31 | `infra/ytdlp_binary.py` | `infra/provisioning/yt_dlp_binary.py` | provisioning/ 이동 |
| 32 | `infra/ytdlp_inprocess.py` | `infra/provisioning/yt_dlp_inprocess.py` | provisioning/ 이동 |
| 33 | `infra/ytdlp_runner.py` | `infra/yt_dlp_runner_service.py` | `*_service.py` |
| 34 | `pipeline/dl_context.py` | `pipeline/dl_context_model.py` | `*_model.py` |
| 35 | `pipeline/finalizer.py` | `pipeline/finalizer_handler.py` | `*_handler.py` |
| 36 | `pipeline/live_recorder.py` | `pipeline/live_recorder_handler.py` | `*_handler.py` |
| 37 | `pipeline/progress_emitter.py` | `pipeline/progress_emitter_service.py` | `*_service.py` |
| 38 | `workers/downloader.py` | `workers/downloader_worker.py` | `*_worker.py` |

---

## 📊 통계 (실시간)

| 구분 | 수량 | 상태 |
|---|---|---|
| **파일 리네임 (Rename) — 완료** | 14건 | Staged ✅ |
| **파일 리네임 (Rename) — 예정** | 38건 | Pending ⏳ |
| **파일 수정 (Modified)** | 23건 (소스) + 28건 (테스트) | Working tree |
| **파일 삭제 (Staged)** | 100+건 (mirrors/) + 3건 (임시 파일) | Staged ✅ |
| **총 Stage 변경** | ~145건 | `git diff --stat HEAD` |

---

## 🧪 검증 결과

```
$ uv run pytest tests/ -q
962 passed, 2 skipped, 1 warning in 20.52s
```

- ✅ 모든 테스트 통과 (962 passed, 2 skipped)
- ⚠️ 1 pre-existing warning (`test_log_console.py` class-scoped fixture)
- ✅ 빌드 검증: `uv run python -m compileall chzzktube` 통과 (exit code 0)

---

## 📝 변경 로그 (실시간)

| 시간 | 변경 내용 | 담당 |
|---|---|---|
| 2026-10-01 | plan_plus.md 생성 | Cline |
| 2026-10-01 | 컨텍스트 복원 완료 (context.md 4628줄) | Cline |
| 2026-10-01 | 테스트 검증: 962 passed, 2 skipped | Cline |
| 2026-10-01 | 잔여 과제 수정: 임포트 정리 완료 표시, 예정된 리네임 38건 추가, 통계 갱신 | Cline |
| 2026-10-01 | plan_plus.md → rename.md로 이름 변경 | Cline |
| 2026-10-01 | 모든 변경사항 커밋 완료 (commit 99f2614) — 159 files changed | Cline |
| 2026-10-01 | 커밋 후 테스트 재검증: 962 passed, 2 skipped | Cline |
| 2026-10-01 | Rename #1: speed_window.py → speed_window_util.py (5 refs) ✅ | Cline |
| 2026-10-01 | Rename #2: tool_log.py → tool_log_util.py (2 refs, sed word boundary 문제 → editor 직접 수정) ✅ | Cline |
| 2026-10-01 | Rename #3: safe_archive.py → safe_archive_util.py (6 refs, test 파일명 검사 코드 수정) ✅ | Cline |
| 2026-10-01 | Rename #4: client_opts.py → client_opts_model.py (20 refs, 테스트 파일명 문자열 경로 수정) ✅ | Cline |
| 2026-10-01 | Rename #5: cleanup.py → cleanup_util.py (3 refs + infra __init__ alias + **main.py 진입점 교훈**) ✅ | Cline |
| 2026-10-01 | Phase 2 rename #5 커밋 완료 (8 files changed, 100%) — 교훈: 루트 main.py까지 grep 필수 | Cline |
| 2026-10-01 | Rename #6: payload_manifest.py → payload_manifest_model.py ✅ + 커밋 — 교훈 2: .spec 파일 grep 필수 | Cline |
| 2026-10-01 | Rename #7: log_error.py → log_handler.py ✅ + 커밋 (alias 90+ 참조 방어, 13 files changed) | Cline |
| 2026-10-01 | Rename #8: log_history.py → log_history_model.py ✅ + 커밋 (patch.object 접근 수정) | Cline |
| 2026-10-01 | Rename #9: paths.py → paths_util.py ✅ + 커밋 (17 files, monkeypatch 문자열 포함) | Cline |
| 2026-10-01 | Rename #10: raw_log.py → raw_log_handler.py ✅ + 커밋 (high-risk 98 refs, 60 files changed) | Cline |
| 2026-10-01 | Rename #11-13: playlist_model, live_recorder_handler, finalizer_handler ✅ + 커밋 — 교훈 3: __import__() 문자열 | Cline |
| 2026-10-01 | Rename #14-16: dl_context_model, progress_emitter_service, downloader_worker ✅ + 커밋 — 교훈 4: skip 회귀 은폐 | Cline |

### 🔴 발견된 교훈 (rename 실행 규칙)

| # | 교훈 | 규칙 |
|---|---|---|
| 1 | 루트 `main.py` 진입점 import 누락 (cleanup #5에서 발견) | grep 대상에 루트 `.py` 포함 |
| 2 | PyInstaller `.spec` 파일 import 누락 (payload_manifest #6에서 5테스트 실패) | grep 대상에 `*.spec` 포함 |
| 3 | `__import__("모듈명")` 동적 로드 문자열 (live_recorder #12에서 발견) | 문자열 동적 import도 grep |
| 4 | 파일 경로 문자열 검사 테스트가 **skip으로 회귀 은폐** (downloader #16에서 962→960 발견) | rename 후 passed/skipped 수 변화 모니터링 필수 |

### 검증 체크리스트 (매 rename마다)

1. `git mv` → 패턴 분류 sed → 잔여 grep
2. `uv run pytest tests/ -q` → **962 passed, 2 skipped** 확인 (숫자 변화 = 의심)
3. 커밋 (변경 파일 단위)
| 2026-10-01 | Phase 2 rename #4 커밋 완료 (9 files changed, 100%) | Cline |

> 이 파일은 작업 진행 중 **실시간으로 갱신**됩니다.

---

## 📖 컨텍스트 분석 (context.md 0-1400열)

### 핵심 원칙 (사용자 의도)
> "모듈간 import 변경은 리스크가 큰 작업이니까 우선 여기서 커밋하고 가자"

- **0절**: 프로젝트 폴더 대청소 + 모듈명 재작정 요청
- **실무 네이밍 규칙**: `snake_case`, 계층별 접미사(`*_panel.py`, `*_dialog.py`, `*_model.py`, `*_service.py`, `*_client.py`, `*_util.py`, `*_handler.py`, `*_worker.py` 등)
- **3대 금기**: (1) 내장 모듈명 선점 금지, (2) 복수형 지양, (3) 폴더명·파일명 중복 금지

### 실행 전략 (context.md에서 추출한 검증된 접근법)

#### Phase A: 쓰레기 파일 정리
1. `git rm -r --cached mirrors/` — Git 추적 해제 (물리 삭제 별도)
2. `rm -rf mirrors/ f401.json f401.txt` — 물리 삭제
3. `.gitignore`에 `mirrors/`, `f401.json`, `f401.txt` 추가

#### Phase B: 스크립트 폴더 정리
- 루트 스크립트 5종 (`app_pilot_hook.py`, `bump_version.py`, `qt_pilot_server.py`, `smoke_test.py`, `sync_mirrors.py`) → `scripts/` 이동
- `main.spec`는 중복(`ChzzkTube.spec` 존재) — Git untrack 필요

#### Phase C: 모듈 리네임 + Import 전파 (위험 관리)
1. **Low-risk 우선**: import count ≤ 2인 파일부터 시작
2. **`git mv`**로 안전하게 파일 이동 (Git 히스토리 보존)
3. **`sed`**로 import 경로 일괄 교체 (정적 + 동적 임포트 모두)
4. **`__init__.py` 재수출**은 `_as` 별칭으로 안전하게 (circular import 방지)

### ⚠️ 발생한 문제와 해결 (context.md 1400-2100열)

| 문제 | 원인 | 해결 |
|---|---|---|
| **Circular import** | `infra/__init__.py` 재수출이 모듈 로드 시점 충돌 | `components_registry as components` 형태의 `_as` 별칭 사용 |
| **27개 테스트 수집 에러** | 동적 임포트(`from X import Y` in function) 미포착 | `pytest` 실행으로 발견 → 1개씩 grep + sed 수정 |
| `ModuleNotFoundError: gate_state` | `gate_state.py` → `gate_state_model.py` 리네임 후 import 누락 | `gate_state import` → `gate_state_model import` 전체 수정 |
| `ModuleNotFoundError: chzzk_api` | `chzzk_api.py` → `chzzk_client.py` 리네임 후 import 누락 | `chzzk_api` → `chzzk_client as chzzk_api` 별칭 사용 |
| `ImportError: cannot import name 'utils'` | `utils.py` → `_utils.py` 리네임 후 `__init__.py` 재수출 누락 | `target_downloader/__init__.py`에서 `_utils as utils` 별칭 추가 |

---

## 🔧 Phase 2: 파일명 재작정 (진행 중)

### 진행 중인 리네임 (Low-risk 우선순위)

| # | 변경 전 | 변경 후 | Import Count | 상태 |
|---|---|---|---|---|
| 1 | `core/speed_window.py` | `core/speed_window_util.py` | 5 | ✅ 완료 (962 passed) |
| 2 | `core/tool_log.py` | `core/tool_log_util.py` | 9 | ✅ 완료 (sed word boundary → editor 수정) |
| 3 | `infra/safe_archive.py` | `infra/safe_archive_util.py` | 6 | ✅ 완료 (테스트 파일명 검사 수정) |
| 4 | `core/client_opts.py` | `core/client_opts_model.py` | 20 | ✅ 완료 (테스트 경로 문자열 수정) |
| 5 | `infra/cleanup.py` | `infra/cleanup_util.py` | 3+ | ✅ 완료 (infra/__init__ alias + main.py 진입점) |
| 6 | `infra/payload_manifest.py` | `infra/payload_manifest_model.py` | 4+ | ✅ 완료 (spec 파일 import 교훈 2) |
| 7 | `core/log_error.py` | `core/log_handler.py` | 90+ | ✅ 완료 (as log_error alias로 소비자 코드 불변) |
| 8 | `core/log_history.py` | `core/log_history_model.py` | 10 | ✅ 완료 (alias + patch.object 접근 수정) |
| 9 | `infra/paths.py` | `infra/paths_util.py` | 12+ | ✅ 완료 (__init__ alias + monkeypatch 문자열) |
| 10 | `core/raw_log.py` | `core/raw_log_handler.py` | 98 | ✅ 완료 (50 files, 패턴 분류 sed, monkeypatch 수정) |
| 11 | `core/playlist.py` | `core/playlist_model.py` | 2 | ✅ 완료 (단순 from import) |
| 12 | `pipeline/live_recorder.py` | `pipeline/live_recorder_handler.py` | 3 | ✅ 완료 (동적 __import__ 문자열 교훈 3) |
| 13 | `pipeline/finalizer.py` | `pipeline/finalizer_handler.py` | 6 | ✅ 완료 (테스트 파일 경로 문자열 수정) |
| 14 | `pipeline/dl_context.py` | `pipeline/dl_context_model.py` | 7 | ✅ 완료 (단순 from import) |
| 15 | `pipeline/progress_emitter.py` | `pipeline/progress_emitter_service.py` | 11 | ✅ 완료 (hasattr 속성 접근 수정) |
| 16 | `workers/downloader.py` | `workers/downloader_worker.py` | 9 | ✅ 완료 (**교훈 4**: skip 회귀 은폐 발견→수정) |
| 17 | `infra/ytdlp_runner.py` | `infra/yt_dlp_runner_service.py` | 13 | ✅ 완료 (alias로 monkeypatch 계약 보존) |
| 18 | `infra/pot_server.py` | `infra/pot_server_service.py` | 38 | ✅ 완료 (__init__ circular 회피 + 속성 접근 수정) |
| 19 | `core/log_emitter.py` | `core/log_emitter_service.py` | 60 | ✅ 완료 (high-risk, 패턴 3종 alias) |
| 20 | `core/utils.py` | `core/utils_util.py` | 7 | ✅ 완료 (단순 from import) |
| 21 | `core/cookies.py` | `core/cookies_util.py` | 2 | ✅ 완료 (단순 from import) |

### 진행 전략
1. **Low-risk부터**: import count ≤ 5인 파일부터 순차 진행
2. **매 rename마다**: `git mv` → `sed` import 교체 → `pytest` 검증
3. **High-risk는 별칭 방어**: `raw_log.py` 같이 import가 98건인 경우, `__init__.py` 재수출에 `_as` 별칭 추가로 점진적 전환

> 이 파일은 작업 진행 중 **실시간으로 갱신**됩니다.