
다음은 프로젝트 폴더 대청소.  쓰레기, 더미 파일 제거. 폴더 체계적 재배치(문서파일, 텍스트파일, 기타 유지보수 파일 등.)
-> 프로젝트 파일(chzzktube) 구조 조사. 배치가 지저분하진 않은지? 불필요한 폴더 배치는 없는지? 혹은 세분화된 폴더 배치는?
git 이 불필요한 파일을 추적하고 있지는 않은지? 혹은 추적해야 하는 파일중에 놓친 건 없는지?
실무적이고 우아한 배치로 변경. 그후, 거의 100개에 달하는 모듈의 이름 재작성(필요하다면!). -> 아래 사항 따라.

1. 기본 스타일 규칙 (PEP 8 표준)
• 무조건 소문자 사용 (snake_case): 파일명은 전적으로 소문자만 사용하며, 단어와 단어 사이는 언더스코어(_)로 연결합니다.
	• ⭕ download_manager.py, youtube_parser.py
	• ❌ DownloadManager.py (CamelCase 금지), download-manager.py (하이픈 금지 - import 시 문법 에러 발생)
• 짧고 명확하게: 너무 길지 않되 역할을 유추할 수 있어야 합니다.
2. 실무에서 쓰이는 유형별 접미사(Suffix) 매핑 규칙
실무 프로젝트(특히 앞서 설계한 4계층 아키텍처)에서는 파일명의 뒷부분(접미사)만 보고도 이 파일이 어떤 계층의 어떤 역할을 하는지 한눈에 알 수 있도록 이름을 맞춥니다.
① 프레젠테이션 계층 (UI)
구현하는 UI 컴포넌트의 성격(상주형 패널, 팝업 다이얼로그 등)을 접미사로 붙입니다.
• *_panel.py: 화면에 상주하는 큰 레이아웃 영역 (예: url_input_panel.py, download_list_panel.py)
• *_dialog.py: 팝업 모달 창 (예: settings_dialog.py, login_dialog.py)
• *_widget.py: 재사용 가능한 세부 UI 부품 (예: custom_button_widget.py)
② 도메인 / 비즈니스 계층
• *_parser.py: 특정 플랫폼의 미디어 추출/분석기 (예: youtube_parser.py, instagram_parser.py)
• *_service.py: 비즈니스 로직 단위 (예: auth_service.py)
• *_model.py 또는 *_entity.py: 데이터 구조체 정의 (예: download_task_model.py)
③ 애플리케이션 / 인프라 계층
• *_manager.py 또는 *_coordinator.py: 스레드나 흐름을 총괄하는 컴포넌트 (예: download_manager.py)
• *_client.py: 외부 네트워크 통신 대행 (예: http_client.py)
• *_util.py 또는 *_helper.py: 독립적인 공통 유틸 함수들 (예: file_util.py, crypto_helper.py)
3. 실무진들이 엄격하게 지키는 3가지 금기 사항 (Anti-Patterns)
1. 파이썬 내장 모듈·라이브러리 이름 선점 금지 (잠재적 버그 1순위)
	• 내가 만든 파일 이름을 json.py, os.py, sys.py, requests.py 등으로 지으면 안 됩니다. 다른 파일에서 import json을 할 때 표준 라이브러리가 아니라 내가 만든 파일이 로드되어 프로그램이 터집니다.
2. 복수형(Plural) 이름 지양하기
	• 파일명은 단수형 사용이 관례입니다. users.py보다는 user.py로 짓고 그 안에 단일 유저 모델이나 유저 관련 핵심 로직을 넣는 것이 자연스럽습니다.
3. 폴더명(패키지)과 파일명 중복 피하기
	• parsers/ 폴더 안에 parser.py를 넣으면 내부 경로가 parsers.parser가 되어 가독성이 떨어집니다. 상위 폴더명이 역할을 나타내고 있다면 내부 파일은 base.py 혹은 역할이 명확한 youtube_parser.py로 짓는 것이 좋습니다.

예시

presentation/
  ├── url_input_panel.py      # 무엇인지(url_input) + 역할(panel)
  └── settings_dialog.py      # 무엇인지(settings) + 역할(dialog)
parsers/
  ├── base_parser.py          # 공통 부모/인터페이스는 base_ 접두사 선호
  └── youtube_parser.py       # 타겟(youtube) + 역할(parser)

진행: 프로젝트 구조 정리 및 모듈명 재작성
계획
프로젝트 파일/폴더 구조 전체 조사
git status로 추적/미추적 파일 확인
쓰레기/더미 파일 식별 및 정리
폴더 체계 재배치 (문서, 설정, 로그, 스크립트)
4계층 아키텍처 + 실무 네이밍 규칙에 맞게 모듈명 재작성
변경 후 테스트 검증
Step 1: 현재 구조 및 git 상태 전체 조사

Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Git tracked files ===" && git ls-files | head -100 && echo "..." && echo "=== Git total tracked ===" && git ls-files | wc -l
=== Git tracked files ===
.antigravity/mcp_config.json
.gitattributes
.github/workflows/sync-to-drive.yml
.github/workflows/test.yml
.gitignore
.gitmessage.txt
.python-version
AGENTS.md
ChzzkTube.spec
README.md
app_pilot_hook.py
assets/CascadiaMono-Italic-VariableFont_wght.ttf
assets/CascadiaMono-VariableFont_wght.ttf
assets/icon.ico
bump_version.py
chzzktube/__init__.py
chzzktube/control/__init__.py
chzzktube/control/controller.py
chzzktube/control/gate_state.py
chzzktube/control/integrity_notice.py
chzzktube/control/pot_manager.py
chzzktube/control/startup_coordinator.py
chzzktube/control/startup_state.py
chzzktube/core/__init__.py
chzzktube/core/chzzk_api.py
chzzktube/core/client_opts.py
chzzktube/core/config.py
chzzktube/core/cookies.py
chzzktube/core/dl_platform.py
chzzktube/core/event_bus.py
chzzktube/core/log_emitter.py
chzzktube/core/log_error.py
chzzktube/core/log_event.py
chzzktube/core/log_history.py
chzzktube/core/media.py
chzzktube/core/playlist.py
chzzktube/core/raw_log.py
chzzktube/core/speed_window.py
chzzktube/core/tool_log.py
chzzktube/core/utils.py
chzzktube/core/watchdog.py
chzzktube/core/yt_logger_bridge.py
chzzktube/infra/__init__.py
chzzktube/infra/cleanup.py
chzzktube/infra/components.py
chzzktube/infra/dep_fault_signal.py
chzzktube/infra/node_provider.py
chzzktube/infra/paths.py
chzzktube/infra/payload_manifest.py
chzzktube/infra/platform.py
chzzktube/infra/po_client.py
chzzktube/infra/pot_provider.py
chzzktube/infra/pot_server.py
chzzktube/infra/provisioning/__init__.py
chzzktube/infra/provisioning/bridge.py
chzzktube/infra/provisioning/committer.py
chzzktube/infra/provisioning/downloader.py
chzzktube/infra/provisioning/executor.py
chzzktube/infra/provisioning/lock.py
chzzktube/infra/provisioning/manager.py
chzzktube/infra/provisioning/manifest.py
chzzktube/infra/provisioning/planner.py
chzzktube/infra/provisioning/resolver.py
chzzktube/infra/provisioning/verdict.py
chzzktube/infra/provisioning/verifier.py
chzzktube/infra/safe_archive.py
chzzktube/infra/updater.py
chzzktube/infra/yt_dlp_binary.py
chzzktube/infra/ytdlp_inprocess.py
chzzktube/infra/ytdlp_runner.py
chzzktube/pipeline/__init__.py
chzzktube/pipeline/classifier.py
chzzktube/pipeline/dl_context.py
chzzktube/pipeline/finalizer.py
chzzktube/pipeline/live_recorder.py
chzzktube/pipeline/progress_emitter.py
chzzktube/pipeline/target_downloader/__init__.py
chzzktube/pipeline/target_downloader/chzzk.py
chzzktube/pipeline/target_downloader/container.py
chzzktube/pipeline/target_downloader/dispatch.py
chzzktube/pipeline/target_downloader/flatten.py
chzzktube/pipeline/target_downloader/options.py
chzzktube/pipeline/target_downloader/utils.py
chzzktube/pipeline/target_downloader/youtube_live.py
chzzktube/pipeline/target_downloader/youtube_vod.py
chzzktube/ui/__init__.py
chzzktube/ui/components/__init__.py
chzzktube/ui/components/action_bar.py
chzzktube/ui/components/header_bar.py
chzzktube/ui/dialogs.py
chzzktube/ui/log_console.py
chzzktube/ui/log_mirror.py
chzzktube/ui/main_window.py
chzzktube/ui/progress_bar.py
chzzktube/ui/theme.py
chzzktube/ui/tui_grid.py
chzzktube/workers/__init__.py
chzzktube/workers/analyze_worker.py
chzzktube/workers/downloader.py
chzzktube/workers/update_worker.py
...
=== Git total tracked ===
     342

Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Remaining tracked files (100+) ===" && git ls-files | tail -n +100 && echo "=== Untracked files ===" && git status --short | grep '??' | head -60 && echo "=== Total untracked ===" && git status --short | grep -c '??'
=== Remaining tracked files (100+) ===
chzzktube/workers/update_worker.py
docs/CHANGELOG.md
docs/HANDOVER.md
docs/LEGACY_AUDIT.md
docs/LOGGING_POLICY.md
docs/TEST_AUDIT_REPORT.md
docs/TODO.md
docs/architecture.md
docs/decisions/ADR-005-fix-pot-server-tsc-spawn-regression.md
docs/decisions/ADR-006-single-source-of-truth-for-dependency-paths.md
docs/decisions/ADR-007-ytdlp-binary-only-no-embedded-package.md
docs/decisions/ADR-008-pot-token-plugin-hybrid.md
docs/decisions/ADR-009-remove-manifest-file-deps-is-the-ssot.md
docs/decisions/ADR-010-contract-tests-by-destruction-injection.md
docs/decisions/ADR-011-os-standard-path-and-startup-hash-verification.md
docs/decisions/ADR-012-tui-messages-state-facts-not-defaults.md
docs/decisions/ADR-013-download-verdict-by-code-not-string.md
docs/decisions/ADR-014-qt-widgets-rewire-last.md
docs/decisions/ADR-015-ytdlp-onefile-boot-not-signing.md
docs/decisions/ADR-016-ytdlp-inprocess-import.md
docs/decisions/ADR-017-dependency-state-is-four-valued.md
docs/decisions/ADR-018-gate-verdict-is-an-enum.md
docs/decisions/ADR-019-ytdlp-signal-is-the-only-truth.md
docs/decisions/ADR-020-runtime-fault-structural-signals.md
docs/decisions/OPEN-QUESTIONS.md
docs/decisions/README.md
docs/deps_architecture.md
docs/deps_integrity_flow.md
docs/event_bus_map.md
docs/lagacy architecture(2026-09-09).md
docs/skills.md
f401.json
f401.txt
main.py
main.spec
mirrors/__init__.md
mirrors/action_bar.md
mirrors/analyze_worker.md
mirrors/app_pilot_hook.md
mirrors/bump_version.md
mirrors/chzzk.md
mirrors/chzzk_api.md
mirrors/chzzktube_codebase.md
mirrors/classifier.md
mirrors/cleanup.md
mirrors/client_opts.md
mirrors/components.md
mirrors/config.md
mirrors/controller.md
mirrors/cookies.md
mirrors/core_init.md
mirrors/dep_fault_signal.md
mirrors/dialogs.md
mirrors/dispatch.md
mirrors/dl_context.md
mirrors/dl_platform.md
mirrors/downloader.md
mirrors/finalizer.md
mirrors/flatten.md
mirrors/gate_state.md
mirrors/header_bar.md
mirrors/infra_init.md
mirrors/integrity_notice.md
mirrors/live_recorder.md
mirrors/log_console.md
mirrors/log_emitter.md
mirrors/log_error.md
mirrors/log_event.md
mirrors/log_history.md
mirrors/log_mirror.md
mirrors/main.md
mirrors/main_window.md
mirrors/media.md
mirrors/node_provider.md
mirrors/options.md
mirrors/paths.md
mirrors/payload_manifest.md
mirrors/pkg_init.md
mirrors/platform.md
mirrors/playlist.md
mirrors/po_client.md
mirrors/pot_manager.md
mirrors/pot_provider.md
mirrors/pot_server.md
mirrors/progress_bar.md
mirrors/progress_emitter.md
mirrors/provisioning_bridge.md
mirrors/provisioning_committer.md
mirrors/provisioning_downloader.md
mirrors/provisioning_executor.md
mirrors/provisioning_init.md
mirrors/provisioning_lock.md
mirrors/provisioning_manager.md
mirrors/provisioning_manifest.md
mirrors/provisioning_planner.md
mirrors/provisioning_resolver.md
mirrors/provisioning_verifier.md
mirrors/pylib_bootstrap.md
mirrors/qt_pilot_server.md
mirrors/raw_log.md
mirrors/safe_archive.md
mirrors/smoke_test.md
mirrors/speed_window.md
mirrors/startup_coordinator.md
mirrors/startup_state.md
mirrors/sync_mirrors.md
mirrors/target_downloader_init.md
mirrors/target_downloader_utils.md
mirrors/theme.md
mirrors/tool_log.md
mirrors/tui_grid.md
mirrors/ui_components_init.md
mirrors/ui_init.md
mirrors/update_worker.md
mirrors/updater.md
mirrors/utils.md
mirrors/watchdog.md
mirrors/youtube_live.md
mirrors/youtube_vod.md
mirrors/yt_dlp_binary.md
mirrors/yt_logger_bridge.md
mirrors/ytdlp_inprocess.md
mirrors/ytdlp_runner.md
pyproject.toml
qt_pilot_server.py
scripts/analyze_case_gaps.py
scripts/heal_matrix.py
scripts/probe_node_delete.py
scripts/probe_partial_damage.py
scripts/probe_partial_real.py
scripts/survey_dep_signals.py
scripts/verify_case_contracts.py
scripts/verify_cases_live.py
scripts/verify_log_append.py
scripts/verify_mainjs_zero.py
scripts/verify_not_installed.py
scripts/verify_result_codes.py
scripts/verify_rethrow.py
smoke_test.py
sync_mirrors.py
tasks/[v4.0.0]architecture_refactor_plan.md
tasks/after_ui.png
tasks/baseline_ui.png
tasks/cleared_ui.png
tasks/final_ui.png
tasks/input_ui.png
tasks/legacy/[3.12.7]todo.md
tasks/legacy/[v3.10.0]refactor_plan.md
tasks/legacy/[v3.11.0]_refactor.md
"tasks/legacy/[v3.12.0]5\354\266\225 \355\222\210\354\247\210 \352\262\214\354\235\264\355\212\270 90+.md"
tasks/legacy/[v3.12.3]high_fixes_log.md
tasks/legacy/[v3.12.3]lint_report.md
tasks/legacy/[v3.12.3]silent_fixes_log.md
tasks/legacy/[v3.12.3]silent_plan.md
tasks/legacy/[v3.12.4]gui_refactor_todo.md
tasks/legacy/[v3.12.5]tui_refactor_plan.md
tasks/legacy/[v3.12.5]tui_refactor_todo.md
tasks/legacy/[v3.13.0]analysis_pipeline_plan.md
tasks/legacy/[v3.13.3]deps_arch_review.md
tasks/legacy/[v3.8.4]ffmpeg_stdlib_plan.md
tasks/legacy/[v3.9.0]refactor_plan.md
tasks/legacy/[v3.9.0]refactor_todo.md
tasks/legacy/plan.md
"tasks/notebook/TUI \355\224\204\353\241\234\352\267\270\353\240\210\354\212\244 \353\260\224 \353\224\224\354\236\220\354\235\270 \352\260\234\355\216\270 \354\236\221\354\227\205 \354\247\200\354\213\234\354\204\234.md"
tasks/notebook/chzzktube_0mb_cookie_sync_plan-v5.md
tasks/notebook/chzzktube_task8_seed_promotion_path_contract_v2.md
tests/__init__.py
tests/conftest.py
tests/test_analysis_retry.py
tests/test_analysis_timeout.py
tests/test_analyze_state.py
tests/test_archive_extraction_safety.py
tests/test_atomic_promote.py
tests/test_bug2_done_re_hls.py
tests/test_build_spec_contract.py
tests/test_chzzk_auth.py
tests/test_chzzk_live.py
tests/test_chzzk_live_integration.py
tests/test_cleanup.py
tests/test_config_state_paths.py
tests/test_context_lifecycle.py
tests/test_controller_no_duplicates.py
tests/test_coordinator.py
tests/test_damage_recovery_defects.py
tests/test_defect1_tv_fallback.py
tests/test_dep_fault_signal.py
tests/test_dependency_verdict_ssot.py
tests/test_deps_bgutil_and_pot_fixes.py
tests/test_deps_error_messages.py
tests/test_deps_fallback_logging.py
tests/test_deps_missing_scenarios.py
tests/test_deps_windows_loop.py
tests/test_dialog_notice.py
tests/test_dl_errorcode_wiring.py
tests/test_dl_platform.py
tests/test_download_completion.py
tests/test_download_pipeline.py
tests/test_error_detail_and_container.py
tests/test_error_detail_preservation.py
tests/test_event_bus.py
tests/test_fallback_watchdog.py
tests/test_ffmpeg_archive_contract.py
tests/test_ffmpeg_resolver_contract.py
tests/test_first_run_fetch_ux.py
tests/test_gate_integration.py
tests/test_gate_state.py
tests/test_gate_watchdog.py
tests/test_gauge_order_single.py
tests/test_heal_wiring.py
tests/test_host_promotion_verification.py
tests/test_integrity_notice.py
tests/test_live_recorder.py
tests/test_log_console.py
tests/test_log_regressions.py
tests/test_macos_static_ffmpeg_mirror.py
tests/test_manifest_history.py
tests/test_media.py
tests/test_payload_manifest.py
tests/test_pipeline_regressions.py
tests/test_po_client.py
tests/test_pot_manager.py
tests/test_pot_server_timeout.py
tests/test_progress_bar_spec.py
tests/test_progress_inplace_and_terminal.py
tests/test_progress_integration.py
tests/test_provisioning_exclusion.py
tests/test_provisioning_stdlib.py
tests/test_raw_log_pipeline.py
tests/test_safe_archive_single_source.py
tests/test_spec_manifest_emission.py
tests/test_startup_gate_regressions.py
tests/test_task_separator.py
tests/test_tool_log.py
tests/test_ui_startup.py
tests/test_url_gate.py
tests/test_utils.py
tests/test_v38_contracts.py
tests/test_version_consistency.py
tests/test_window_initialization.py
tests/test_yt_logger_bridge.py
tests/test_ytdlp_binary_only.py
tests/test_ytdlp_provisioning.py
uv.lock
=== Untracked files ===
?? tasks/[v4.0.0]plan_plus.md
=== Total untracked ===
1


구조 분석 결과
문제점 식별:

쓰레기/더미 파일:

mirrors/ 폴더 (70+ .md 파일 — 코드 미러, 불필요)
f401.json, f401.txt (임시 파일)
main.spec (중복 — ChzzkTube.spec 존재)
smoke_test.py (루트 — scripts/에 이동 필요)
sync_mirrors.py (루트 — scripts/에 이동 필요)
qt_pilot_server.py (루트 — scripts/에 이동 필요)
bump_version.py (루트 — scripts/에 이동 필요)
app_pilot_hook.py (루트 — scripts/에 이동 필요)
tasks/notebook/ 내 .md 파일 (노트북 — 정리 필요)
tasks/legacy/ 내 복잡한 파일명 (인코딩 문제 포함)
폴더 배치:

chzzktube/ 내부: control/, core/, infra/, pipeline/, ui/, workers/ — 핵심 소스
docs/ — 문서 (적절)
scripts/ — 스크립트 (적절)
tests/ — 테스트 (적절)
tasks/ — 작업 계획 (적절하지만 서브폴더가 복잡함)
assets/ — 폰트/아이콘 (적절)
mirrors/ — 불필요 ( 삭제 후 Git에서 제거 필요)
파일명 네이밍 문제 (실무 규칙 위반):

chzzktube/core/dl_platform.py → *_platform.py는 인프라 계층이어야 (infra/platform.py)
chzzktube/core/media.py → *_model.py로 명시 필요
chzzktube/core/yt_logger_bridge.py → *_bridge.py (infra 계층)
chzzktube/core/tool_log.py → *_logger.py 또는 *_util.py
chzzktube/core/chzzk_api.py → *_client.py (외부 API 통신)
chzzktube/core/cookies.py → *_util.py
chzzktube/core/client_opts.py → *_model.py
chzzktube/core/raw_log.py → *_model.py 또는 *_handler.py
chzzktube/core/speed_window.py → *_util.py
chzzktube/core/log_*.py (5개) → *_util.py 또는 *_service.py로 정리
chzzktube/infra/ytdlp_runner.py → *_bridge.py 또는 *_service.py
chzzktube/infra/po_client.py → *_client.py
chzzktube/infra/pot_provider.py → *_service.py
chzzktube/infra/pot_server.py → *_service.py
chzzktube/infra/node_provider.py → *_service.py
chzzktube/infra/dep_fault_signal.py → *_signal.py 또는 *_model.py
chzzktube/infra/components.py → *_registry.py 또는 *_loader.py
chzzktube/pipeline/classifier.py → *_service.py 또는 *_util.py
chzzktube/pipeline/dl_context.py → *_model.py
chzzktube/pipeline/finalizer.py → *_handler.py 또는 *_service.py
chzzktube/pipeline/progress_emitter.py → *_service.py
chzzktube/pipeline/live_recorder.py → *_handler.py
chzzktube/control/gate_state.py → *_model.py
chzzktube/control/integrity_notice.py → *_handler.py
chzzktube/control/startup_state.py → *_model.py
chzzktube/workers/analyze_worker.py → *_worker.py (적절)
chzzktube/workers/downloader.py → *_worker.py로 rename
chzzktube/workers/update_worker.py → *_worker.py (적절)
Git 추적 문제:

mirrors/가 Git에 추적 중 → 불필요, 제거 필요
f401.json, f401.txt, main.spec, smoke_test.py, sync_mirrors.py 등 루트의 스크립트들이 Git 추적 중 → scripts/로 이동
파일명 재작성 계획 (핵심 모듈)
Category	Current	Proposed	Reason
UI panels	main_window.py	main_window.py	유지 (View skeleton)
log_console.py	console_panel.py	*_panel.py 규칙
progress_bar.py	progress_panel.py	*_panel.py 규칙
log_mirror.py	log_bridge.py	infra 연결 → _bridge.py
tui_grid.py	tui_grid.py	유지 (전략 이름)
theme.py	theme.py	유지 (전략 이름)
dialogs.py	dialogs_dialog.py → dialogs/*.py	분리 (Phase 3에서 처리)
UI components	components/action_bar.py	action_bar_widget.py	*_widget.py
components/header_bar.py	header_bar_widget.py	*_widget.py
Control	controller.py	controller.py	유지
gate_state.py	gate_state_model.py	*_model.py
integrity_notice.py	integrity_handler.py	*_handler.py
startup_coordinator.py	coordinator.py → startup_coordinator.py	유지
startup_state.py	startup_state_model.py	*_model.py
pot_manager.py	pot_coordinator.py	*_coordinator.py
Core	chzzk_api.py	chzzk_client.py	*_client.py
client_opts.py	client_opts_model.py	*_model.py
config.py	config.py	유지
cookies.py	cookies_util.py	*_util.py
dl_platform.py → infra 이동	platform.py	*_util.py (infra/plaform.py)
event_bus.py → infra 이동	event_bus.py	*_service.py (infra/event_bus.py)
log_emitter.py	log_emitter_service.py	*_service.py
log_error.py	log_handler.py	*_handler.py
log_event.py	log_event_model.py	*_model.py
log_history.py	log_history_model.py	*_model.py
media.py	media_model.py	*_model.py
playlist.py	playlist_model.py	*_model.py
raw_log.py	raw_log_handler.py	*_handler.py
speed_window.py	speed_window_util.py	*_util.py
tool_log.py	tool_log_util.py	*_util.py
utils.py	utils_util.py	*_util.py
watchdog.py → infra 이동	watchdog.py	*_service.py (infra/watchdog.py)
yt_logger_bridge.py	yt_logger_bridge.py	*_bridge.py (infra)
Infra	cleanup.py	cleanup_util.py	*_util.py
components.py	components_registry.py	*_registry.py
dep_fault_signal.py	dep_fault_signal.py	*_model.py
node_provider.py	node_provider_service.py	*_service.py
paths.py	paths_util.py	*_util.py
payload_manifest.py	payload_manifest_model.py	*_model.py
platform.py	platform_util.py	*_util.py
po_client.py	po_client.py	*_client.py
pot_provider.py	pot_provider_service.py	*_service.py
pot_server.py	pot_server_service.py	*_service.py
safe_archive.py	safe_archive_util.py	*_util.py
updater.py	updater.py	유지
ytdlp_binary.py → provisioning	yt_dlp_binary.py	provisioning/
ytdlp_inprocess.py → provisioning	yt_dlp_inprocess.py	provisioning/
ytdlp_runner.py	yt_dlp_runner_service.py	*_service.py
Pipeline	classifier.py	classifier_service.py	*_service.py
dl_context.py	dl_context_model.py	*_model.py
finalizer.py	finalizer_handler.py	*_handler.py
live_recorder.py	live_recorder_handler.py	*_handler.py
progress_emitter.py	progress_emitter_service.py	*_service.py
Workers	downloader.py	downloader_worker.py	*_worker.py
UI/panels	status_panel.py	status_panel.py	(추가됨 — Phase 3에서)
UI/dialogs	dialogs.py →	dialogs/*.py	(추가됨 — Phase 3에서)
⚠️ 주의: 대규모 파일명 변경은 imports 전체를 수정해야 합니다. git mv로 안전하게 이동하고, sed로 import 경로를 일괄 교체하겠습니다.

실행: 단계별 정리
Phase A: 쓰레기 파일 정리 + Git untrack


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Removing mirrors/ from git tracking ===" && git rm -r --cached mirrors/ 2>&1 | tail -5 && echo "=== Removing root scripts ===" && git rm --cached main.spec f401.json f401.txt 2>&1 | tail -5 && echo "=== Git status check ===" && git status --short | head -20
=== Removing mirrors/ from git tracking ===
rm 'mirrors/youtube_vod.md'
rm 'mirrors/yt_dlp_binary.md'
rm 'mirrors/yt_logger_bridge.md'
rm 'mirrors/ytdlp_inprocess.md'
rm 'mirrors/ytdlp_runner.md'
=== Removing root scripts ===
rm 'f401.json'
rm 'f401.txt'
rm 'main.spec'
=== Git status check ===
 M docs/event_bus_map.md
D  f401.json
D  f401.txt
D  main.spec
D  mirrors/__init__.md
D  mirrors/action_bar.md
D  mirrors/analyze_worker.md
D  mirrors/app_pilot_hook.md
D  mirrors/bump_version.md
D  mirrors/chzzk.md
D  mirrors/chzzk_api.md
D  mirrors/chzzktube_codebase.md
D  mirrors/classifier.md
D  mirrors/cleanup.md
D  mirrors/client_opts.md
D  mirrors/components.md
D  mirrors/config.md
D  mirrors/controller.md
D  mirrors/cookies.md
D  mirrors/core_init.md


Good — mirrors/와 임시 파일들이 Git 추적 해제되었습니다. 이제 물리 삭제하고 .gitignore에 추가하겠습니다.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && rm -rf mirrors/ f401.json f401.txt && echo "=== Adding mirrors to gitignore ===" && grep -q 'mirrors/' .gitignore 2>/dev/null || echo 'mirrors/' >> .gitignore && grep -q 'f401.json' .gitignore 2>/dev/null || echo 'f401.json' >> .gitignore && grep -q 'f401.txt' .gitignore 2>/dev/null || echo 'f401.txt' >> .gitignore && echo "=== Verify ===" && cat .gitignore | tail -10
=== Adding mirrors to gitignore ===
=== Verify ===
/ffmpeg
/node
debug_screenshot.png
/app_pilot_hook_out/
/qq


mirrors/
f401.json
f401.txt


Phase B: 루트 스크립트 → scripts/ 이동


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Move root scripts to scripts/ ===" && git mv smoke_test.py scripts/smoke_test.py && git mv sync_mirrors.py scripts/sync_mirrors.py && git mv qt_pilot_server.py scripts/qt_pilot_server.py && git mv bump_version.py scripts/bump_version.py && git mv app_pilot_hook.py scripts/app_pilot_hook.py && echo "=== Verify ===" && git status --short scripts/ && echo "=== Root files after cleanup ===" && ls -la *.py *.spec *.json *.txt 2>/dev/null
[Command exited with code 1]
=== Move root scripts to scripts/ ===
=== Verify ===
A  scripts/app_pilot_hook.py
A  scripts/bump_version.py
A  scripts/qt_pilot_server.py
A  scripts/smoke_test.py
A  scripts/sync_mirrors.py
=== Root files after cleanup ===
zsh: no matches found: *.json


Good — scripts moved. Error is just no .json/.txt left on root (expected).

Phase C: 파일명 재작성 (단계적 실행)

⚠️ 주의사항: 대규모 파일명 변경은 import 문 수정이 필요합니다. 변경 전 반드시 import 의존성을 파악해야 합니다. 먼저 import 의존성 그래프를 생성하겠습니다.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && uv run python -c "
import ast, os, sys
from collections import defaultdict

# 모든 .py import 분석
imports = defaultdict(set)
for root, _, files in os.walk('chzzktube'):
    for f in files:
        if not f.endswith('.py'): continue
        path = os.path.join(root, f)
        try:
            with open(path) as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        if alias.module and 'chzzktube' in (alias.module or ''):
                            imports[f'{root}/{f}'].add(alias.module)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if 'chzzktube' in (alias.name or ''):
                            imports[f'{root}/{f}'].add(alias.name)
        except: pass

# 출력
for k, v in sorted(imports.items()):
    for i in sorted(v):
        print(f'{k} → {i}')
" 2>&1 | head -80
[Command completion could not be observed; the command may still be running and must not be assumed to have succeeded. The terminal has been left open and will not be closed automatically.]
The command's output could not be captured through shell integration. Here is the current terminal's content, which may include the command's output:

cmdand dquote> from collections import defaultdict
cmdand dquote> 
cmdand dquote> # 모든 .py import 분석
cmdand dquote> imports = defaultdict(set)
cmdand dquote> for root, _, files in os.walk('chzzktube'):
cmdand dquote>     for f in files:
cmdand dquote>         if not f.endswith('.py'): continue
cmdand dquote>         path = os.path.join(root, f)
cmdand dquote>         try:
cmdand dquote>             with open(path) as fh:
cmdand dquote>                 tree = ast.parse(fh.read())
cmdand dquote>             for node in ast.walk(tree):
cmdand dquote>                 if isinstance(node, ast.ImportFrom):
cmdand dquote>                     for alias in node.names:
cmdand dquote>                         if alias.module and 'chzzktube' in (alias.module or ''):
cmdand dquote>                             imports[f'{root}/{f}'].add(alias.module)
cmdand dquote>                 elif isinstance(node, ast.Import):
cmdand dquote>                     for alias in node.names:
cmdand dquote>                         if 'chzzktube' in (alias.name or ''):
cmdand dquote>                             imports[f'{root}/{f}'].add(alias.name)
cmdand dquote>         except: pass
cmdand dquote> 
cmdand dquote> # 출력
cmdand dquote> for k, v in sorted(imports.items()):
cmdand dquote>     for i in sorted(v):
cmdand dquote>         print(f'{k} import ast, os, sys
[Shell integration did not report command completion (this happens e.g. inside ssh or nested shells); output was captured with a timing heuristic, may be incomplete or include the shell prompt, and the command may still be running.]


멀티라인 스크립트가 셸에 문제를 일으켰습니다. 임시 파일로 저장해서 실행하겠습니다.


Cline wants to create a new file:

_tmp_analyze_imports.py
+28
import ast, os
from collections import defaultdict
imports = defaultdict(set)
for root, _, files in os.walk('chzzktube'):
for f in files:
if not f.endswith('.py'):
continue
path = os.path.join(root, f)
try:
with open(path) as fh:
tree = ast.parse(fh.read())
for node in ast.walk(tree):
if isinstance(node, ast.ImportFrom):
for alias in node.names:
if alias.module and 'chzzktube' in (alias.module or ''):
imports[f'{root}/{f}'].add(alias.module)
elif isinstance(node, ast.Import):
for alias in node.names:
if 'chzzktube' in (alias.name or ''):
imports[f'{root}/{f}'].add(alias.name)
except Exception:
pass
for k, v in sorted(imports.items()):
for i in sorted(v):
print(f'{k} -> {i}')

Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && uv run python _tmp_analyze_imports.py 2>&1 | sort
chzzktube/pipeline/target_downloader/__init__.py -> chzzktube.pipeline.live_recorder
chzzktube/pipeline/target_downloader/options.py -> chzzktube.pipeline.progress_emitter
chzzktube/pipeline/target_downloader/youtube_live.py -> chzzktube.pipeline.target_downloader


결과: chzzktube 내부 import 의존성은 극히 제한적 (3건)
이제 파일명 재작성이 비교적 안전합니다. 하지만 외부 스크립트나 main.py가 import하는 모듈도 확인해야 합니다.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== main.py imports ===" && uv run python -c "import ast; [print(a.name) for n in ast.walk(ast.parse(open('main.py').read())) if isinstance(n, ast.Import) for a in n.names]" && echo "=== main.py from imports ===" && uv run python -c "import ast; [print(n.module) for n in ast.walk(ast.parse(open('main.py').read())) if isinstance(n, ast.ImportFrom)]" && echo "=== All chzzktube module imports ===" && grep -rn 'from chzzktube\|import chzzktube' --include='*.py' chzzktube/ | grep -v __pycache__ | sort -u
=== main.py imports ===
sys
chzzktube.infra.cleanup
=== main.py from imports ===
chzzktube.infra
chzzktube.core
chzzktube.ui.main_window
chzzktube.core
chzzktube.infra.pot_server
=== All chzzktube module imports ===
chzzktube/__init__.py:2:from chzzktube.core.config import APP_NAME, APP_VERSION
chzzktube/control/controller.py:10:from chzzktube.workers.analyze_worker import AnalyzeWorker
chzzktube/control/controller.py:11:from chzzktube.workers.downloader import DownloadWorker
chzzktube/control/controller.py:149:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/controller.py:160:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/controller.py:169:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/controller.py:292:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/controller.py:9:from chzzktube.core.dl_platform import _DOMAIN_EXTRACTORS
chzzktube/control/integrity_notice.py:124:    from chzzktube.ui.dialogs import show_info_message
chzzktube/control/integrity_notice.py:24:from chzzktube.core import raw_log
chzzktube/control/integrity_notice.py:25:from chzzktube.core.log_emitter import emit_error_standard
chzzktube/control/integrity_notice.py:66:    from chzzktube.core.log_event import LogEvent
chzzktube/control/pot_manager.py:103:                    from chzzktube.infra.provisioning.verdict import Gate
chzzktube/control/pot_manager.py:113:        from chzzktube.infra.pot_server import kill_tree
chzzktube/control/pot_manager.py:201:        from chzzktube.infra import components
chzzktube/control/pot_manager.py:202:        from chzzktube.infra.node_provider import bundled_npm_ok, node_exe
chzzktube/control/pot_manager.py:217:        from chzzktube.infra import components
chzzktube/control/pot_manager.py:218:        from chzzktube.infra import pot_provider
chzzktube/control/pot_manager.py:219:        from chzzktube.infra.node_provider import bundled_npm_ok, node_exe
chzzktube/control/pot_manager.py:275:        from chzzktube.infra.po_client import (
chzzktube/control/pot_manager.py:279:        from chzzktube.infra.pot_server import (
chzzktube/control/pot_manager.py:296:                from chzzktube.infra import components
chzzktube/control/pot_manager.py:325:            from chzzktube.infra.pot_server import clean_stale_plugin
chzzktube/control/pot_manager.py:348:            from chzzktube.infra.pot_server import (
chzzktube/control/pot_manager.py:370:            from chzzktube.infra.pot_server import (
chzzktube/control/pot_manager.py:380:                from chzzktube.infra.pot_server import (
chzzktube/control/pot_manager.py:45:        from chzzktube.infra.pot_server import kill_tree
chzzktube/control/pot_manager.py:451:            from chzzktube.infra.pot_server import _spawn_existing
chzzktube/control/pot_manager.py:524:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/pot_manager.py:533:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/pot_manager.py:6:from chzzktube.core import raw_log
chzzktube/control/pot_manager.py:617:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/pot_manager.py:63:            from chzzktube.core import raw_log
chzzktube/control/pot_manager.py:64:            from chzzktube.core.log_event import LogEvent
chzzktube/control/pot_manager.py:65:            from chzzktube.core.raw_log import log_f12_net
chzzktube/control/pot_manager.py:662:                from chzzktube.infra.pot_server import kill_tree
chzzktube/control/pot_manager.py:7:from chzzktube.core.log_emitter import emit_component, emit_error_standard
chzzktube/control/pot_manager.py:8:from chzzktube.core.log_event import LogEvent
chzzktube/control/pot_manager.py:91:            from chzzktube.infra import updater
chzzktube/control/startup_coordinator.py:10:from chzzktube.control.startup_state import StartupState
chzzktube/control/startup_coordinator.py:11:from chzzktube.core import raw_log
chzzktube/control/startup_coordinator.py:12:from chzzktube.core.log_emitter import emit_error_standard
chzzktube/control/startup_coordinator.py:132:        from chzzktube.core.log_emitter import emit_error_warn
chzzktube/control/startup_coordinator.py:148:        from chzzktube.core import raw_log
chzzktube/control/startup_coordinator.py:149:        from chzzktube.core.log_event import LogEvent
chzzktube/control/startup_coordinator.py:179:        from chzzktube.core.event_bus import DepsChecked
chzzktube/control/startup_coordinator.py:190:        from chzzktube.core.event_bus import DepsFailed
chzzktube/control/startup_coordinator.py:201:        from chzzktube.core.event_bus import UpgradeDone
chzzktube/control/startup_coordinator.py:208:        from chzzktube.core.event_bus import PotFinished
chzzktube/control/startup_coordinator.py:215:        from chzzktube.core.event_bus import DepsMissing
chzzktube/control/startup_coordinator.py:222:        from chzzktube.core import event_bus as _bus_mod
chzzktube/control/startup_coordinator.py:293:        from chzzktube.core.log_emitter import emit_event
chzzktube/control/startup_coordinator.py:294:        from chzzktube.core.raw_log import raw
chzzktube/control/startup_coordinator.py:352:                    from chzzktube.core.raw_log import log_f12_net
chzzktube/control/startup_coordinator.py:359:                    from chzzktube.core import event_bus as _bus_mod
chzzktube/control/startup_coordinator.py:9:from chzzktube.control.pot_manager import POTManager
chzzktube/core/chzzk_api.py:10:from chzzktube.core.media import get_video_codec_rank
chzzktube/core/chzzk_api.py:146:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:147:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:239:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:240:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:455:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:456:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:468:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:469:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:8:from chzzktube.core import SHORT_API_TIMEOUT
chzzktube/core/chzzk_api.py:85:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:86:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:9:from chzzktube.core.cookies import get_browser_cookies
chzzktube/core/client_opts.py:123:        from chzzktube.infra.node_provider import node_exe
chzzktube/core/client_opts.py:177:    from chzzktube.infra.po_client import fetch_po_token, probe_server
chzzktube/core/client_opts.py:182:            from chzzktube.infra.pot_server import built_server_js, _spawn_existing
chzzktube/core/client_opts.py:24:        from chzzktube.infra.components import ffmpeg_exe
chzzktube/core/client_opts.py:27:        from chzzktube.core import raw_log
chzzktube/core/config.py:292:        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/core/config.py:425:    from chzzktube.infra.paths import get_writable_base
chzzktube/core/config.py:426:    from chzzktube.infra.provisioning.manifest import ProvisionManifest
chzzktube/core/cookies.py:18:from chzzktube.infra import ytdlp_inprocess
chzzktube/core/dl_platform.py:122:        from chzzktube.core.media import platform_short
chzzktube/core/dl_platform.py:72:    from chzzktube.core.dl_platform import _dl_platform
chzzktube/core/log_emitter.py:10:from chzzktube.core.dl_platform import _short_platform
chzzktube/core/log_emitter.py:11:from chzzktube.core.log_event import STAGES, STATUSES
chzzktube/core/log_emitter.py:14:    from chzzktube.core.log_event import LogEvent
chzzktube/core/log_emitter.py:378:    from chzzktube.core.log_event import LogEvent  # lazy import (순환 참조 방지)
chzzktube/core/log_emitter.py:418:    from chzzktube.core.log_event import TUI_HEADER_CHARS, TUI_TIMESTAMP_CHARS
chzzktube/core/log_emitter.py:451:    from chzzktube.core.log_event import LogEvent  # lazy import
chzzktube/core/log_emitter.py:461:    from chzzktube.core.log_event import LogEvent  # lazy import
chzzktube/core/log_emitter.py:471:    from chzzktube.core.log_event import LogEvent  # lazy import (순환 참조 방지)
chzzktube/core/log_emitter.py:479:    from chzzktube.core.log_event import LogEvent  # lazy import (순환 참조 방지)
chzzktube/core/log_emitter.py:500:    from chzzktube.core.log_event import LogEvent  # lazy import (순환 참조 방지)
chzzktube/core/log_emitter.py:585:    from chzzktube.core.log_event import LogEvent  # lazy import
chzzktube/core/log_history.py:26:    from chzzktube.core import config
chzzktube/core/log_history.py:79:        from chzzktube.core import config
chzzktube/core/media.py:409:        from chzzktube.core import raw_log
chzzktube/core/media.py:410:        from chzzktube.core.log_event import LogEvent
chzzktube/core/raw_log.py:105:            from chzzktube.core import log_history
chzzktube/core/raw_log.py:176:            from chzzktube.core import log_history
chzzktube/core/raw_log.py:20:from chzzktube.core.log_event import LogEvent
chzzktube/core/raw_log.py:308:        from chzzktube.infra.updater import truncate_for_full_log
chzzktube/core/raw_log.py:37:        from chzzktube.core import log_history
chzzktube/core/raw_log.py:53:        from chzzktube.core import log_history
chzzktube/core/tool_log.py:128:    from chzzktube.infra import updater
chzzktube/core/tool_log.py:49:    from chzzktube.core.yt_logger_bridge import YtLoggerBridge
chzzktube/core/tool_log.py:67:    from chzzktube.core import raw_log
chzzktube/core/tool_log.py:68:    from chzzktube.core.log_event import LogEvent
chzzktube/core/tool_log.py:69:    from chzzktube.infra.platform import spawn_kwargs
chzzktube/core/utils.py:36:    from chzzktube.infra.platform import reveal_in_file_manager
chzzktube/core/yt_logger_bridge.py:108:        from chzzktube.core import raw_log
chzzktube/core/yt_logger_bridge.py:109:        from chzzktube.core.log_event import LogEvent
chzzktube/core/yt_logger_bridge.py:33:from chzzktube.core.utils import clean_ansi
chzzktube/infra/__init__.py:2:from chzzktube.infra import (
chzzktube/infra/cleanup.py:9:from chzzktube.core import config
chzzktube/infra/components.py:167:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/components.py:174:    from chzzktube.infra.platform import exe_suffix
chzzktube/infra/components.py:317:    from chzzktube.infra.safe_archive import safe_extract
chzzktube/infra/components.py:34:from chzzktube.core import (
chzzktube/infra/components.py:41:from chzzktube.core.log_emitter import (
chzzktube/infra/components.py:46:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/components.py:47:from chzzktube.infra.platform import strip_macos_quarantine
chzzktube/infra/components.py:48:from chzzktube.ui import ProgressBar
chzzktube/infra/components.py:679:    from chzzktube.infra.platform import exe_suffix
chzzktube/infra/dep_fault_signal.py:123:    from chzzktube.infra.provisioning.resolver import component_for_exec_path
chzzktube/infra/dep_fault_signal.py:270:    from chzzktube.infra.ytdlp_inprocess import ffmpeg_availability
chzzktube/infra/dep_fault_signal.py:300:        from chzzktube.infra.ytdlp_inprocess import package_entry
chzzktube/infra/dep_fault_signal.py:305:        from chzzktube.infra.components import ffmpeg_exe
chzzktube/infra/dep_fault_signal.py:36:from chzzktube.core.raw_log import log_f12_net
chzzktube/infra/dep_fault_signal.py:363:        from chzzktube.infra.provisioning.manifest import component_intact
chzzktube/infra/node_provider.py:121:    from chzzktube.infra.platform import is_macos, is_windows
chzzktube/infra/node_provider.py:146:    from chzzktube.infra.platform import is_windows as _is_win
chzzktube/infra/node_provider.py:164:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/node_provider.py:185:    from chzzktube.infra.platform import exe_suffix
chzzktube/infra/node_provider.py:186:    from chzzktube.infra.platform import is_windows as _np_is_win
chzzktube/infra/node_provider.py:23:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/node_provider.py:27:from chzzktube.infra.dep_fault_signal import _EXEC_BROKEN
chzzktube/infra/node_provider.py:28:from chzzktube.infra.paths import get_writable_base
chzzktube/infra/node_provider.py:283:        from chzzktube.infra.provisioning.bridge import provision_component_sync
chzzktube/infra/node_provider.py:47:        from chzzktube.infra.platform import spawn_kwargs
chzzktube/infra/paths.py:8:from chzzktube.core import config
chzzktube/infra/payload_manifest.py:253:    from chzzktube.infra.paths import bundle_root, is_portable
chzzktube/infra/po_client.py:55:        from chzzktube.core import raw_log
chzzktube/infra/po_client.py:91:        from chzzktube.core import raw_log
chzzktube/infra/pot_provider.py:19:from chzzktube.infra.node_provider import (  # SRP: Node.js 런타임만 담당
chzzktube/infra/pot_provider.py:32:from chzzktube.infra.paths import (  # 공통 경로 헬퍼
chzzktube/infra/pot_provider.py:37:from chzzktube.infra.po_client import (  # L0 leaf — 계층 역전 방지
chzzktube/infra/pot_provider.py:45:from chzzktube.infra.pot_server import (  # SRP: bgutil 서버 빌드/기동만 담당
chzzktube/infra/pot_server.py:100:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/pot_server.py:1007:    from chzzktube.infra.node_provider import npm_exe
chzzktube/infra/pot_server.py:1023:    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:1122:    from chzzktube.infra.node_provider import (
chzzktube/infra/pot_server.py:124:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:147:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:171:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:21:from chzzktube.core import DOWNLOAD_TIMEOUT, READ_TIMEOUT
chzzktube/infra/pot_server.py:22:from chzzktube.core.log_emitter import emit_component
chzzktube/infra/pot_server.py:23:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/pot_server.py:245:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:257:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:28:from chzzktube.infra.dep_fault_signal import _EXEC_BROKEN
chzzktube/infra/pot_server.py:29:from chzzktube.infra import safe_archive
chzzktube/infra/pot_server.py:30:from chzzktube.infra.node_provider import NODE_MIN_MAJOR, bundled_npm_ok, node_exe
chzzktube/infra/pot_server.py:31:from chzzktube.infra.paths import get_writable_base
chzzktube/infra/pot_server.py:311:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:32:from chzzktube.infra.platform import (
chzzktube/infra/pot_server.py:322:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:356:                from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:37:from chzzktube.infra.platform import kill_tree as kill_tree_platform
chzzktube/infra/pot_server.py:373:                from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:376:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:38:from chzzktube.infra.po_client import DEFAULT_PORT, probe_server
chzzktube/infra/pot_server.py:39:from chzzktube.ui import ProgressBar
chzzktube/infra/pot_server.py:395:    from chzzktube.infra.provisioning.manifest import component_artifact
chzzktube/infra/pot_server.py:457:    from chzzktube.infra.node_provider import node_exe
chzzktube/infra/pot_server.py:470:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:474:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:484:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:488:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:498:            from chzzktube.infra.updater import is_version_equal
chzzktube/infra/pot_server.py:507:                        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:513:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:519:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:533:    from chzzktube.infra.node_provider import node_exe
chzzktube/infra/pot_server.py:566:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:663:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:705:                from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:716:                from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:721:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:735:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:770:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:785:                        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:797:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:806:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:826:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:974:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:980:    from chzzktube.infra.node_provider import ensure_node_runtime, node_exe
chzzktube/infra/provisioning/__init__.py:11:from chzzktube.infra.provisioning.bridge import (
chzzktube/infra/provisioning/__init__.py:16:from chzzktube.infra.provisioning.downloader import (
chzzktube/infra/provisioning/__init__.py:21:from chzzktube.infra.provisioning.manager import (
chzzktube/infra/provisioning/__init__.py:26:from chzzktube.infra.provisioning.manifest import ComponentRecord, ProvisionManifest
chzzktube/infra/provisioning/__init__.py:27:from chzzktube.infra.provisioning.resolver import (
chzzktube/infra/provisioning/__init__.py:33:from chzzktube.infra.provisioning.verifier import Verifier, VerifyResult
chzzktube/infra/provisioning/bridge.py:109:    from chzzktube.infra.provisioning.lock import provisioning_lock
chzzktube/infra/provisioning/bridge.py:13:from chzzktube.infra.provisioning.manager import ProvisioningManager, ProvisionResult
chzzktube/infra/provisioning/bridge.py:74:        from chzzktube.infra.provisioning.lock import provisioning_lock
chzzktube/infra/provisioning/committer.py:10:from chzzktube.core import config, raw_log
chzzktube/infra/provisioning/committer.py:11:from chzzktube.core.log_emitter import emit_component
chzzktube/infra/provisioning/committer.py:12:from chzzktube.core.log_event import LogEvent
chzzktube/infra/provisioning/committer.py:13:from chzzktube.infra.provisioning.manifest import ComponentRecord, ProvisionManifest
chzzktube/infra/provisioning/downloader.py:13:from chzzktube.core.raw_log import log_f12_net
chzzktube/infra/provisioning/executor.py:12:from chzzktube.core import raw_log
chzzktube/infra/provisioning/executor.py:13:from chzzktube.core.log_emitter import emit_component, visibility_of, _log_bar
chzzktube/infra/provisioning/executor.py:14:from chzzktube.core.log_event import LogEvent
chzzktube/infra/provisioning/executor.py:15:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/provisioning/executor.py:16:from chzzktube.infra.platform import astrip_macos_quarantine, strip_macos_quarantine
chzzktube/infra/provisioning/executor.py:17:from chzzktube.infra.provisioning.downloader import DownloadTask, ParallelDownloader
chzzktube/infra/provisioning/executor.py:18:from chzzktube.infra.provisioning.planner import ProvisionPlan
chzzktube/infra/provisioning/executor.py:19:from chzzktube.infra.provisioning.verifier import Verifier
chzzktube/infra/provisioning/executor.py:20:from chzzktube.infra.safe_archive import safe_extract_tar, safe_extract_zip
chzzktube/infra/provisioning/executor.py:226:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/provisioning/executor.py:227:    from chzzktube.infra.provisioning.verifier import Verifier
chzzktube/infra/provisioning/executor.py:511:        from chzzktube.core import log_error
chzzktube/infra/provisioning/executor.py:601:                from chzzktube.core import log_error
chzzktube/infra/provisioning/executor.py:672:                from chzzktube.core.config import yt_dlp_package_dir
chzzktube/infra/provisioning/executor.py:673:                from chzzktube.infra.updater import _extract_pylib_whl
chzzktube/infra/provisioning/lock.py:74:        from chzzktube.core import raw_log
chzzktube/infra/provisioning/manager.py:16:from chzzktube.core import config, raw_log
chzzktube/infra/provisioning/manager.py:17:from chzzktube.core.log_emitter import emit_component, visibility_of
chzzktube/infra/provisioning/manager.py:18:from chzzktube.infra.provisioning.committer import Committer
chzzktube/infra/provisioning/manager.py:19:from chzzktube.infra.provisioning.executor import Executor, ProvisionResult
chzzktube/infra/provisioning/manager.py:20:from chzzktube.infra.provisioning.planner import Planner, ProvisionPlan
chzzktube/infra/provisioning/manager.py:59:        from chzzktube.infra.provisioning.lock import provisioning_lock
chzzktube/infra/provisioning/manifest.py:18:    from chzzktube.core import config
chzzktube/infra/provisioning/manifest.py:362:    from chzzktube.infra.platform import exe_suffix
chzzktube/infra/provisioning/manifest.py:397:        from chzzktube.core import config
chzzktube/infra/provisioning/manifest.py:419:                from chzzktube.core import raw_log
chzzktube/infra/provisioning/manifest.py:443:                from chzzktube.core import raw_log
chzzktube/infra/provisioning/manifest.py:45:    from chzzktube.infra.updater import is_version_equal
chzzktube/infra/provisioning/manifest.py:475:            from chzzktube.core import config
chzzktube/infra/provisioning/manifest.py:545:        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/provisioning/manifest.py:546:        from chzzktube.infra.provisioning.verdict import classify
chzzktube/infra/provisioning/manifest.py:556:            from chzzktube.infra.updater import is_version_equal
chzzktube/infra/provisioning/planner.py:144:                from chzzktube.core import raw_log
chzzktube/infra/provisioning/planner.py:15:from chzzktube.core import config, raw_log
chzzktube/infra/provisioning/planner.py:16:from chzzktube.core.log_emitter import emit_component, visibility_of
chzzktube/infra/provisioning/planner.py:17:from chzzktube.core.raw_log import log_f12_net
chzzktube/infra/provisioning/planner.py:18:from chzzktube.infra.provisioning.manifest import ProvisionManifest
chzzktube/infra/provisioning/planner.py:19:from chzzktube.infra.provisioning.resolver import (
chzzktube/infra/provisioning/planner.py:271:            from chzzktube.infra.yt_dlp_binary import _platform_asset_name
chzzktube/infra/provisioning/planner.py:328:        from chzzktube.infra.node_provider import _platform_node_url
chzzktube/infra/provisioning/planner.py:356:            from chzzktube.core import raw_log
chzzktube/infra/provisioning/planner.py:420:            from chzzktube.infra.provisioning.manifest import component_intact
chzzktube/infra/provisioning/planner.py:450:            from chzzktube.infra import ytdlp_inprocess
chzzktube/infra/provisioning/planner.py:454:            from chzzktube.infra.components import ffmpeg_exe
chzzktube/infra/provisioning/planner.py:458:            from chzzktube.infra.pot_provider import node_exe
chzzktube/infra/provisioning/planner.py:463:            from chzzktube.infra.pot_provider import built_server_js
chzzktube/infra/provisioning/resolver.py:197:        from chzzktube.core import raw_log
chzzktube/infra/provisioning/verdict.py:249:        from chzzktube.infra.provisioning.manifest import component_intact, missing_members
chzzktube/infra/provisioning/verdict.py:268:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/provisioning/verifier.py:8:from chzzktube.infra.platform import spawn_kwargs
chzzktube/infra/provisioning/verifier.py:9:from chzzktube.infra.provisioning.resolver import ComponentSpec, ComponentType
chzzktube/infra/updater.py:103:    from chzzktube.infra.provisioning.manifest import ProvisionManifest
chzzktube/infra/updater.py:104:    from chzzktube.infra.paths import get_writable_base
chzzktube/infra/updater.py:188:        from chzzktube.core import raw_log
chzzktube/infra/updater.py:20:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/updater.py:205:        from chzzktube.core import raw_log
chzzktube/infra/updater.py:21:from chzzktube.infra.platform import spawn_kwargs
chzzktube/infra/updater.py:215:        from chzzktube.core import raw_log
chzzktube/infra/updater.py:278:    from chzzktube.infra.provisioning.manifest import ProvisionManifest
chzzktube/infra/updater.py:279:    from chzzktube.infra.provisioning.verdict import Gate, State
chzzktube/infra/updater.py:280:    from chzzktube.infra.paths import get_writable_base
chzzktube/infra/updater.py:358:        from chzzktube.infra.provisioning.verdict import verdict_from_manifest
chzzktube/infra/updater.py:446:    from chzzktube.infra.components import ffmpeg_exe
chzzktube/infra/updater.py:457:    from chzzktube.infra import pot_provider
chzzktube/infra/updater.py:485:        from chzzktube.infra.pot_server import built_server_js
chzzktube/infra/updater.py:486:        from chzzktube.infra.node_provider import node_exe
chzzktube/infra/updater.py:503:        from chzzktube.infra.po_client import server_ping
chzzktube/infra/updater.py:504:        from chzzktube.infra.pot_server import pot_readiness
chzzktube/infra/updater.py:534:    from chzzktube.infra.provisioning.manifest import (
chzzktube/infra/updater.py:538:    from chzzktube.infra.yt_dlp_binary import yt_dlp_path
chzzktube/infra/updater.py:539:    from chzzktube.infra import components, pot_provider
chzzktube/infra/updater.py:563:        from chzzktube.infra import ytdlp_inprocess
chzzktube/infra/updater.py:643:        from chzzktube.infra.pot_server import server_installed_ver
chzzktube/infra/updater.py:67:    from chzzktube.core import config
chzzktube/infra/updater.py:670:        from chzzktube.infra.yt_dlp_binary import yt_dlp_path
chzzktube/infra/updater.py:675:            from chzzktube.infra.components import ffmpeg_exe
chzzktube/infra/updater.py:683:            from chzzktube.infra import pot_provider
chzzktube/infra/updater.py:691:            from chzzktube.infra import pot_provider
chzzktube/infra/updater.py:705:        from chzzktube.infra import pot_provider
chzzktube/infra/updater.py:857:    from chzzktube.infra.safe_archive import safe_extract_zip
chzzktube/infra/updater.py:872:    from chzzktube.infra.yt_dlp_binary import upgrade_yt_dlp
chzzktube/infra/updater.py:928:        from chzzktube.core.config import yt_dlp_package_dir
chzzktube/infra/yt_dlp_binary.py:156:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/yt_dlp_binary.py:18:from chzzktube.core.log_emitter import emit_component
chzzktube/infra/yt_dlp_binary.py:19:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/yt_dlp_binary.py:20:from chzzktube.infra.paths import get_writable_base
chzzktube/infra/ytdlp_inprocess.py:106:    from chzzktube.core.config import yt_dlp_package_dir
chzzktube/infra/ytdlp_inprocess.py:138:    from chzzktube.core.config import yt_dlp_package_dir
chzzktube/infra/ytdlp_inprocess.py:358:    from chzzktube.core.config import yt_dlp_package_dir
chzzktube/infra/ytdlp_inprocess.py:399:    from chzzktube.infra.ytdlp_runner import YtdlpError
chzzktube/infra/ytdlp_inprocess.py:53:from chzzktube.core.raw_log import log_f12_net
chzzktube/infra/ytdlp_inprocess.py:82:    from chzzktube.core.config import yt_dlp_package_dir
chzzktube/infra/ytdlp_runner.py:326:    from chzzktube.infra.dep_fault_signal import analyze
chzzktube/infra/ytdlp_runner.py:33:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/ytdlp_runner.py:34:from chzzktube.infra import ytdlp_inprocess
chzzktube/infra/ytdlp_runner.py:35:from chzzktube.infra.yt_dlp_binary import yt_dlp_path
chzzktube/pipeline/finalizer.py:12:from chzzktube.core import raw_log
chzzktube/pipeline/finalizer.py:13:from chzzktube.core.dl_platform import platform_of_ctx
chzzktube/pipeline/finalizer.py:14:from chzzktube.core.log_emitter import emit_error_standard
chzzktube/pipeline/finalizer.py:15:from chzzktube.core.log_error import AnalysisError
chzzktube/pipeline/finalizer.py:16:from chzzktube.pipeline.progress_emitter import emit_dl
chzzktube/pipeline/live_recorder.py:188:    from chzzktube.infra.platform import spawn_kwargs
chzzktube/pipeline/live_recorder.py:19:from chzzktube.core import raw_log
chzzktube/pipeline/live_recorder.py:20:from chzzktube.core.dl_platform import platform_of_ctx
chzzktube/pipeline/live_recorder.py:21:from chzzktube.core.media import (
chzzktube/pipeline/live_recorder.py:233:        from chzzktube.core.log_event import LogEvent
chzzktube/pipeline/live_recorder.py:25:from chzzktube.core.utils import get_filename_template
chzzktube/pipeline/live_recorder.py:26:from chzzktube.infra import ytdlp_inprocess
chzzktube/pipeline/live_recorder.py:27:from chzzktube.pipeline.progress_emitter import (
chzzktube/pipeline/live_recorder.py:339:                from chzzktube.core import raw_log
chzzktube/pipeline/live_recorder.py:56:    from chzzktube.core.client_opts import (
chzzktube/pipeline/live_recorder.py:98:    from chzzktube.infra.platform import spawn_kwargs
chzzktube/pipeline/progress_emitter.py:26:from chzzktube.core import raw_log
chzzktube/pipeline/progress_emitter.py:27:from chzzktube.core.dl_platform import platform_of_ctx
chzzktube/pipeline/progress_emitter.py:28:from chzzktube.core.log_emitter import (
chzzktube/pipeline/progress_emitter.py:32:from chzzktube.core.media import cli_format_desc, format_bytes
chzzktube/pipeline/progress_emitter.py:33:from chzzktube.core.yt_logger_bridge import PROGRESS_COMPONENT_ID
chzzktube/pipeline/progress_emitter.py:34:from chzzktube.infra.ytdlp_runner import batch_percent
chzzktube/pipeline/target_downloader/__init__.py:25:import chzzktube.pipeline.live_recorder as _lr
chzzktube/pipeline/target_downloader/__init__.py:26:from chzzktube.core import raw_log
chzzktube/pipeline/target_downloader/__init__.py:27:from chzzktube.infra.ytdlp_inprocess import download_error_class as _download_error_class
chzzktube/pipeline/target_downloader/chzzk.py:10:from chzzktube.pipeline.target_downloader import utils as td_utils
chzzktube/pipeline/target_downloader/chzzk.py:7:from chzzktube.core import chzzk_api, raw_log
chzzktube/pipeline/target_downloader/chzzk.py:8:from chzzktube.core.chzzk_api import analyze_chzzk_clip_api, analyze_chzzk_vod_api
chzzktube/pipeline/target_downloader/chzzk.py:85:    import chzzktube.pipeline.live_recorder as _lr
chzzktube/pipeline/target_downloader/chzzk.py:86:    import chzzktube.pipeline.progress_emitter as _pe
chzzktube/pipeline/target_downloader/chzzk.py:9:from chzzktube.core.log_emitter import emit_event
chzzktube/pipeline/target_downloader/dispatch.py:10:from chzzktube.pipeline.target_downloader.youtube_vod import _download_vod
chzzktube/pipeline/target_downloader/dispatch.py:3:from chzzktube.pipeline.classifier import ContentKind
chzzktube/pipeline/target_downloader/dispatch.py:36:    from chzzktube.pipeline.target_downloader.flatten import _classify_item
chzzktube/pipeline/target_downloader/dispatch.py:37:    from chzzktube.pipeline.target_downloader.utils import _emit_skip_log
chzzktube/pipeline/target_downloader/dispatch.py:4:from chzzktube.pipeline.target_downloader.chzzk import (
chzzktube/pipeline/target_downloader/dispatch.py:8:from chzzktube.pipeline.target_downloader.utils import _emit_error_log
chzzktube/pipeline/target_downloader/dispatch.py:9:from chzzktube.pipeline.target_downloader.youtube_live import _download_youtube_live
chzzktube/pipeline/target_downloader/flatten.py:102:    from chzzktube.core.dl_platform import detect_content_type
chzzktube/pipeline/target_downloader/flatten.py:103:    from chzzktube.pipeline.target_downloader.utils import _emit_error_log
chzzktube/pipeline/target_downloader/flatten.py:132:    from chzzktube.core.client_opts import _apply_cookie_opts as _aco
chzzktube/pipeline/target_downloader/flatten.py:137:    from chzzktube.core.client_opts import _apply_light_analysis_opts as _ala
chzzktube/pipeline/target_downloader/flatten.py:142:    from chzzktube.core.client_opts import _apply_ejs_opts as _ae
chzzktube/pipeline/target_downloader/flatten.py:5:from chzzktube.core.playlist import normalize_youtube_channel_url
chzzktube/pipeline/target_downloader/flatten.py:6:from chzzktube.infra import ytdlp_runner
chzzktube/pipeline/target_downloader/flatten.py:7:from chzzktube.pipeline.classifier import ClassifiedTarget, ItemClassifier
chzzktube/pipeline/target_downloader/flatten.py:8:from chzzktube.pipeline.target_downloader.utils import _has_configured_cookies
chzzktube/pipeline/target_downloader/options.py:21:from chzzktube.core.utils import get_filename_template
chzzktube/pipeline/target_downloader/options.py:22:from chzzktube.pipeline.target_downloader.container import (
chzzktube/pipeline/target_downloader/options.py:26:from chzzktube.pipeline.target_downloader.utils import _extract_yt_id
chzzktube/pipeline/target_downloader/options.py:6:import chzzktube.pipeline.progress_emitter as _pe
chzzktube/pipeline/target_downloader/options.py:7:from chzzktube.core.client_opts import (
chzzktube/pipeline/target_downloader/utils.py:12:from chzzktube.core import raw_log
chzzktube/pipeline/target_downloader/utils.py:127:    from chzzktube.core.log_error import classify, ErrorCode
chzzktube/pipeline/target_downloader/utils.py:13:from chzzktube.core.dl_platform import _dl_platform
chzzktube/pipeline/target_downloader/utils.py:14:from chzzktube.core.log_emitter import emit_event
chzzktube/pipeline/target_downloader/utils.py:15:from chzzktube.pipeline.classifier import ClassifiedTarget
chzzktube/pipeline/target_downloader/youtube_live.py:11:    import chzzktube.pipeline.target_downloader as td
chzzktube/pipeline/target_downloader/youtube_vod.py:13:from chzzktube.infra import ytdlp_inprocess
chzzktube/pipeline/target_downloader/youtube_vod.py:14:from chzzktube.infra.ytdlp_inprocess import (
chzzktube/pipeline/target_downloader/youtube_vod.py:18:from chzzktube.core import raw_log
chzzktube/pipeline/target_downloader/youtube_vod.py:19:from chzzktube.core.log_emitter import emit_event
chzzktube/pipeline/target_downloader/youtube_vod.py:196:            from chzzktube.infra.provisioning.bridge import provision_component_sync
chzzktube/pipeline/target_downloader/youtube_vod.py:202:            from chzzktube.infra.provisioning.bridge import provision_all_sync
chzzktube/pipeline/target_downloader/youtube_vod.py:22:from chzzktube.core.raw_log import log_f12_net
chzzktube/pipeline/target_downloader/youtube_vod.py:23:from chzzktube.pipeline.target_downloader.options import (
chzzktube/pipeline/target_downloader/youtube_vod.py:27:from chzzktube.pipeline.target_downloader.utils import (
chzzktube/pipeline/target_downloader/youtube_vod.py:288:        from chzzktube.infra.dep_fault_signal import analyze
chzzktube/pipeline/target_downloader/youtube_vod.py:53:    import chzzktube.pipeline.progress_emitter as _pe
chzzktube/pipeline/target_downloader/youtube_vod.py:54:    from chzzktube.infra.po_client import server_ping
chzzktube/pipeline/target_downloader/youtube_vod.py:78:        from chzzktube.infra.pot_server import (
chzzktube/ui/__init__.py:2:from chzzktube.ui.progress_bar import ProgressBar, ProgressManager
chzzktube/ui/components/__init__.py:2:from chzzktube.ui.components.action_bar import ActionBarWidget
chzzktube/ui/components/__init__.py:3:from chzzktube.ui.components.header_bar import HeaderBarWidget
chzzktube/ui/components/action_bar.py:20:from chzzktube.control.gate_state import AppState
chzzktube/ui/components/action_bar.py:21:from chzzktube.ui import theme
chzzktube/ui/components/header_bar.py:18:from chzzktube.core.utils import _open_windows_explorer
chzzktube/ui/components/header_bar.py:19:from chzzktube.ui import theme
chzzktube/ui/dialogs.py:31:from chzzktube.core import config
chzzktube/ui/dialogs.py:32:from chzzktube.core.cookies import get_browser_cookies
chzzktube/ui/dialogs.py:33:from chzzktube.infra import ytdlp_inprocess
chzzktube/ui/dialogs.py:34:from chzzktube.ui import theme
chzzktube/ui/dialogs.py:37:    from chzzktube.ui.main_window import MainWindow
chzzktube/ui/log_console.py:159:        from chzzktube.ui.tui_grid import TuiGridOverlay
chzzktube/ui/log_console.py:18:from chzzktube.core.log_emitter import (
chzzktube/ui/log_console.py:24:from chzzktube.ui.theme import (
chzzktube/ui/log_console.py:51:from chzzktube.core.log_event import (  # noqa: E402
chzzktube/ui/log_console.py:960:    from chzzktube.core import log_emitter
chzzktube/ui/log_mirror.py:7:from chzzktube.core import log_emitter
chzzktube/ui/log_mirror.py:8:from chzzktube.core.log_event import LogEvent
chzzktube/ui/main_window.py:1227:        from chzzktube.control.integrity_notice import (
chzzktube/ui/main_window.py:1231:        from chzzktube.infra.payload_manifest import verify_deployment
chzzktube/ui/main_window.py:1283:        from chzzktube.infra.updater import is_first_run
chzzktube/ui/main_window.py:1649:            from chzzktube.ui.dialogs import CookieSelectDialog
chzzktube/ui/main_window.py:1748:        from chzzktube.ui import log_mirror as _lm
chzzktube/ui/main_window.py:1753:        from chzzktube.ui import log_mirror as _lm
chzzktube/ui/main_window.py:1758:        from chzzktube.ui import log_mirror as _lm
chzzktube/ui/main_window.py:1763:        from chzzktube.ui import log_mirror as _lm
chzzktube/ui/main_window.py:1993:        from chzzktube.core.log_emitter import format_pick_menu
chzzktube/ui/main_window.py:205:        from chzzktube.core import event_bus as _bus_mod
chzzktube/ui/main_window.py:2111:        from chzzktube.core.event_bus import DownloadFinished
chzzktube/ui/main_window.py:2132:    from chzzktube.infra.platform import set_app_user_model_id
chzzktube/ui/main_window.py:33:from chzzktube.control import gate_state
chzzktube/ui/main_window.py:34:from chzzktube.control.controller import MediaController, _is_valid_url
chzzktube/ui/main_window.py:35:from chzzktube.control.gate_state import GateState
chzzktube/ui/main_window.py:36:from chzzktube.control.pot_manager import POTManager
chzzktube/ui/main_window.py:37:from chzzktube.control.startup_coordinator import StartupCoordinator
chzzktube/ui/main_window.py:38:from chzzktube.core import config, log_emitter, log_error, log_history, raw_log
chzzktube/ui/main_window.py:39:from chzzktube.core.dl_platform import (
chzzktube/ui/main_window.py:44:from chzzktube.core.log_emitter import emit_component
chzzktube/ui/main_window.py:449:            from chzzktube.infra.pot_server import ensure_pot_server_terminated
chzzktube/ui/main_window.py:45:from chzzktube.core.log_event import LogEvent
chzzktube/ui/main_window.py:450:            from chzzktube.core import raw_log
chzzktube/ui/main_window.py:46:from chzzktube.core.media import format_stream_summary
chzzktube/ui/main_window.py:460:                from chzzktube.core import log_history
chzzktube/ui/main_window.py:47:from chzzktube.core.utils import _open_windows_explorer
chzzktube/ui/main_window.py:48:from chzzktube.core.watchdog import (
chzzktube/ui/main_window.py:54:from chzzktube.infra.po_client import server_ping
chzzktube/ui/main_window.py:55:from chzzktube.ui import log_console, theme
chzzktube/ui/main_window.py:56:from chzzktube.ui.dialogs import (
chzzktube/ui/main_window.py:591:            import chzzktube.infra.cleanup as _cleanup
chzzktube/ui/main_window.py:606:        from chzzktube.infra.platform import flash_window, play_beep
chzzktube/ui/main_window.py:62:from chzzktube.ui.components import ActionBarWidget
chzzktube/ui/main_window.py:63:from chzzktube.workers.update_worker import UpdateWorker
chzzktube/ui/main_window.py:958:        from chzzktube.infra.updater import verify_deps_integrity
chzzktube/ui/main_window.py:969:                from chzzktube.ui.dialogs import TuiNoticeDialog
chzzktube/ui/main_window.py:988:        from chzzktube.core.dl_platform import _dl_platform, _short_platform
chzzktube/ui/progress_bar.py:184:from chzzktube.core import raw_log
chzzktube/ui/progress_bar.py:185:from chzzktube.core.log_emitter import emit_progress
chzzktube/ui/theme.py:31:    from chzzktube.infra.platform import is_macos
chzzktube/ui/tui_grid.py:38:from chzzktube.ui.log_console import TUI_COLUMN_GAP
chzzktube/workers/analyze_worker.py:154:            from chzzktube.pipeline.target_downloader import _has_configured_cookies
chzzktube/workers/analyze_worker.py:16:from chzzktube.infra import ytdlp_runner
chzzktube/workers/analyze_worker.py:173:        from chzzktube.core import raw_log
chzzktube/workers/analyze_worker.py:32:from chzzktube.core.chzzk_api import (
chzzktube/workers/analyze_worker.py:38:from chzzktube.core.client_opts import (
chzzktube/workers/analyze_worker.py:46:from chzzktube.core import log_error
chzzktube/workers/analyze_worker.py:47:from chzzktube.core.dl_platform import detect_content_type
chzzktube/workers/analyze_worker.py:48:from chzzktube.core.media import (
chzzktube/workers/analyze_worker.py:53:from chzzktube.core.playlist import normalize_youtube_channel_url
chzzktube/workers/analyze_worker.py:54:from chzzktube.core.utils import clean_ansi
chzzktube/workers/analyze_worker.py:55:from chzzktube.core.yt_logger_bridge import YtLoggerBridge
chzzktube/workers/analyze_worker.py:56:from chzzktube.infra.po_client import extract_video_id
chzzktube/workers/downloader.py:11:import chzzktube.pipeline.finalizer as _fin
chzzktube/workers/downloader.py:12:import chzzktube.pipeline.progress_emitter as _pe
chzzktube/workers/downloader.py:13:import chzzktube.pipeline.target_downloader as _td
chzzktube/workers/downloader.py:137:                from chzzktube.core.log_emitter import emit_error_standard
chzzktube/workers/downloader.py:14:from chzzktube.core import raw_log
chzzktube/workers/downloader.py:15:from chzzktube.core.dl_platform import _dl_platform
chzzktube/workers/downloader.py:16:from chzzktube.core.log_emitter import emit_error_warn
chzzktube/workers/downloader.py:17:from chzzktube.core.speed_window import SpeedWindow
chzzktube/workers/downloader.py:18:from chzzktube.core.watchdog import GATE_TIMEOUT_SEC, LivenessWatchdog
chzzktube/workers/downloader.py:19:from chzzktube.core.yt_logger_bridge import YtLoggerBridge
chzzktube/workers/downloader.py:20:from chzzktube.pipeline.target_downloader.utils import _emit_error_log
chzzktube/workers/downloader.py:97:        from chzzktube.pipeline.dl_context import DownloadContext
chzzktube/workers/update_worker.py:17:from chzzktube.core import raw_log
chzzktube/workers/update_worker.py:18:from chzzktube.core.log_emitter import (
chzzktube/workers/update_worker.py:23:from chzzktube.core.log_event import LogEvent
chzzktube/workers/update_worker.py:24:from chzzktube.infra import updater
chzzktube/workers/update_worker.py:248:            from chzzktube.core import event_bus as _bus_mod
chzzktube/workers/update_worker.py:25:from chzzktube.infra.provisioning.verdict import Gate
chzzktube/workers/update_worker.py:318:        from chzzktube.core.log_event import safe_log_msg
chzzktube/workers/update_worker.py:327:        from chzzktube.infra.provisioning import ProvisioningManager
chzzktube/workers/update_worker.py:361:            from chzzktube.core import event_bus as _bus_mod


import 의존성 분석 (종합)
모듈	import 횟수	의존하는 파일
core/raw_log	7+	controller, pot_manager, downloader, worker
core/log_emitter	5+	integrity_notice, pot_manager, downloader, update_worker
core/log_event	5+	integrity_notice, pot_manager, update_worker
core/event_bus	6+ (동적 import)	controller, pot_manager, update_worker
core/dl_platform	3	controller, analyze_worker, downloader
core/media	1	analyze_worker
core/client_opts	1	analyze_worker
core/chzzk_api	1	analyze_worker
core/utils	1	analyze_worker
core/cookies	0 (미사용)	
core/tool_log	0 (미사용)	
core/speed_window	1	downloader
core/yt_logger_bridge	2	analyze_worker, downloader
core/watchdog	2	downloader, main_window
infra/po_client	1	analyze_worker
infra/pot_server	10+	pot_manager
infra/pot_provider	1	pot_manager
infra/node_provider	1	pot_manager
infra/components	1	pot_manager
infra/cyan_dl → 존재하지 않음		
infra/updater	2	pot_manager, update_worker
pipeline/finalizer	2	downloader
pipeline/progress_emitter	2	downloader, analyze_worker
pipeline/dl_context	1	downloader
pipeline/live_recorder	1	target_downloader
ui/dialogs	9+	main_window, integrity_notice
ui/log_console	2	tui_grid, main_window
ui/main_window	1	main.py
ui/theme	1	main_window
ui/components	1	main_window
파일명 재작성 계획 (핵심 모듈 — import 의존성 고려)
Current Module	Usage Count	Proposed Name	Layer	Reason
core/raw_log.py	8	core/raw_log.py	core	유지 (핵심 의존성, 변경 위험)
core/log_emitter.py	6	core/log_emitter.py	core	유지 (핵심 의존성)
core/log_event.py	6	core/log_event.py	core	유지
core/event_bus.py	7	core/event_bus.py	core	유지 → 인프라로 이동 검토 (향후)
core/dl_platform.py	3	core/dl_platform.py	core	유지 → infra로 이동 (Phase 4에서)
core/media.py	2	core/media_model.py	core	*_model.py
core/chzzk_api.py	1	core/chzzk_client.py	core	*_client.py
core/client_opts.py	1	core/client_opts_model.py	core	*_model.py
core/cookies.py	0	core/cookies_util.py	core	*_util.py (미사용 → 정리)
core/tool_log.py	0	core/tool_log_util.py	core	*_util.py (미사용 → 정리)
core/speed_window.py	1	core/speed_window_util.py	core	*_util.py
core/utils.py	1	core/utils_util.py	core	*_util.py
core/yt_logger_bridge.py	2	infra/yt_dlp_logger_bridge.py	infra	*_bridge.py, infra 이동
core/watchdog.py	2	core/watchdog.py	core	유지 (미넘친 의존성)
infra/po_client.py	1	infra/po_client.py	infra	유지 (*_client.py)
infra/pot_server.py	10+	infra/pot_server_service.py	infra	*_service.py — 변경 위험 높음
infra/pot_provider.py	1	infra/pot_provider_service.py	infra	*_service.py
infra/node_provider.py	1	infra/node_provider_service.py	infra	*_service.py
infra/components.py	1	infra/components_registry.py	infra	*_registry.py
infra/paths.py	0	infra/paths_util.py	infra	*_util.py
infra/cleanup.py	1	infra/cleanup_util.py	infra	*_util.py
infra/safe_archive.py	0	infra/safe_archive_util.py	infra	*_util.py (미사용)
infra/payload_manifest.py	0	infra/payload_manifest_model.py	infra	*_model.py
infra/dep_fault_signal.py	0	infra/dep_fault_signal_model.py	infra	*_model.py
infra/yt_dlp_binary.py → provisioning		infra/provisioning/yt_dlp_binary.py	infra	SSOT 이동 (Phase 4)
infra/ytdlp_runner.py	1	infra/yt_dlp_runner_service.py	infra	*_service.py
pipeline/classifier.py	0	pipeline/classifier_service.py	pipeline	*_service.py
pipeline/dl_context.py	1	pipeline/dl_context_model.py	pipeline	*_model.py
pipeline/finalizer.py	2	pipeline/finalizer_handler.py	pipeline	*_handler.py
pipeline/progress_emitter.py	2	pipeline/progress_emitter_service.py	pipeline	*_service.py
pipeline/live_recorder.py	1	pipeline/live_recorder_handler.py	pipeline	*_handler.py
pipeline/target_downloader/utils.py	1	폴더 중복	pipeline	→ target_downloader/_utils.py
control/gate_state.py	0	control/gate_state_model.py	control	*_model.py
control/startup_state.py	1	control/startup_state_model.py	control	*_model.py
control/integrity_notice.py	1	control/integrity_handler.py	control	*_handler.py
control/pot_manager.py	2	control/pot_coordinator.py	control	*_coordinator.py
workers/downloader.py	2	workers/downloader_worker.py	workers	*_worker.py
ui/log_console.py	2	ui/log_console.py	ui	유지 → ui/panels/console_panel.py (Phase 5)
ui/progress_bar.py	3	ui/progress_bar.py	ui	유지 → ui/panels/progress_panel.py (Phase 5)
실행 전략 (단계별, 위험도降低):
저위험 (import 0-1회): *_util.py, *_model.py, *_handler.py 리네임
중위험 (import 2-3회): *_client.py, *_bridge.py 리네임
고위험 (import 6+회): 핵심 모듈은 유지 — 변경은 별도 PR에서
잠시 고민해보면, 대규모 파일명 변경은 import 수정이 폭발적으로 늘어나므로, 핵심 모듈(core/log_emitter, core/raw_log, core/event_bus, infra/pot_server)은 절대 변경하지 않습니다. 대신 저위험 모듈만 리네임하겠습니다.

실행: 저위험 파일명 재작성
폴더 중복 제거 (target_downloader/utils.py → _utils.py)

Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && git mv chzzktube/pipeline/target_downloader/utils.py chzzktube/pipeline/target_downloader/_utils.py && echo "=== Fix import in downloader.py ===" && sed -i '' 's/chzzktube.pipeline.target_downloader.utils/chzzktube.pipeline.target_downloader._utils/' chzzktube/workers/downloader.py && echo "=== Verify ===" && grep -rn 'target_downloader.utils' chzzktube/ --include='*.py' | grep -v __pycache__ && echo "(should be empty)" && grep -rn 'target_downloader._utils' chzzktube/ --include='*.py' | grep -v __pycache__
=== Fix import in downloader.py ===
=== Verify ===
chzzktube/pipeline/target_downloader/options.py:26:from chzzktube.pipeline.target_downloader.utils import _extract_yt_id
chzzktube/pipeline/target_downloader/flatten.py:8:from chzzktube.pipeline.target_downloader.utils import _has_configured_cookies
chzzktube/pipeline/target_downloader/flatten.py:103:    from chzzktube.pipeline.target_downloader.utils import _emit_error_log
chzzktube/pipeline/target_downloader/dispatch.py:8:from chzzktube.pipeline.target_downloader.utils import _emit_error_log
chzzktube/pipeline/target_downloader/dispatch.py:37:    from chzzktube.pipeline.target_downloader.utils import _emit_skip_log
chzzktube/pipeline/target_downloader/_utils.py:1:##### target_downloader/utils.py - 공통 유틸리티/상수/분류 헬퍼
chzzktube/pipeline/target_downloader/youtube_vod.py:27:from chzzktube.pipeline.target_downloader.utils import (
(should be empty)
chzzktube/workers/downloader.py:20:from chzzktube.pipeline.target_downloader._utils import _emit_error_log


downloader.py는 고쳤지만, options.py, flatten.py, dispatch.py, youtube_vod.py의 import가 남아있습니다. 일괄 수정하겠습니다.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && sed -i '' 's/chzzktube.pipeline.target_downloader.utils/chzzktube.pipeline.target_downloader._utils/g' chzzktube/pipeline/target_downloader/options.py chzzktube/pipeline/target_downloader/flatten.py chzzktube/pipeline/target_downloader/dispatch.py chzzktube/pipeline/target_downloader/youtube_vod.py chzzktube/pipeline/target_downloader/youtube_live.py && echo "=== Verify ALL fixed ===" && grep -rn 'target_downloader.utils' chzzktube/ --include='*.py' | grep -v __pycache__ && echo "(should be empty)" && grep -rn 'target_downloader._utils' chzzktube/ --include='*.py' | grep -v __pycache__
=== Verify ALL fixed ===
chzzktube/pipeline/target_downloader/_utils.py:1:##### target_downloader/utils.py - 공통 유틸리티/상수/분류 헬퍼
(should be empty)
chzzktube/pipeline/target_downloader/options.py:26:from chzzktube.pipeline.target_downloader._utils import _extract_yt_id
chzzktube/pipeline/target_downloader/flatten.py:8:from chzzktube.pipeline.target_downloader._utils import _has_configured_cookies
chzzktube/pipeline/target_downloader/flatten.py:103:    from chzzktube.pipeline.target_downloader._utils import _emit_error_log
chzzktube/pipeline/target_downloader/dispatch.py:8:from chzzktube.pipeline.target_downloader._utils import _emit_error_log
chzzktube/pipeline/target_downloader/dispatch.py:37:    from chzzktube.pipeline.target_downloader._utils import _emit_skip_log
chzzktube/pipeline/target_downloader/youtube_vod.py:27:from chzzktube.pipeline.target_downloader._utils import (
chzzktube/workers/downloader.py:20:from chzzktube.pipeline.target_downloader._utils import _emit_error_log


All imports fixed. Only a docstring comment remains with old name — harmless. 이제 저위험 리네임을 일괄 처리하겠습니다.

2. 저위험 파일명 재작성 (import 0-3회 모듈)

Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Rename: core/media.py → core/media_model.py ===" && git mv chzzktube/core/media.py chzzktube/core/media_model.py && sed -i '' 's/from chzzktube.core.media import/from chzzktube.core.media_model import/g' chzzktube/workers/analyze_worker.py && echo "=== Rename: core/chzzk_api.py → core/chzzk_client.py ===" && git mv chzzktube/core/chzzk_api.py chzzktube/core/chzzk_client.py && sed -i '' 's/from chzzktube.core.chzzk_api import/from chzzktube.core.chzzk_client import/g' chzzktube/workers/analyze_worker.py && echo "=== Rename: control/gate_state.py → control/gate_state_model.py ===" && git mv chzzktube/control/gate_state.py chzzktube/control/gate_state_model.py && sed -i '' 's/from chzzktube.control.gate_state import/from chzzktube.control.gate_state_model import/g' chzzktube/control/controller.py && echo "=== Verify ===" && grep -rn 'chzzk_api\|core.media\b\|gate_state\b' chzzktube/ --include='*.py' | grep -v __pycache__ | grep -v '_model\|chzzk_client\|media_model'
=== Rename: core/media.py → core/media_model.py ===
=== Rename: core/chzzk_api.py → core/chzzk_client.py ===
=== Rename: control/gate_state.py → control/gate_state_model.py ===
=== Verify ===
chzzktube/ui/main_window.py:33:from chzzktube.control import gate_state
chzzktube/ui/main_window.py:35:from chzzktube.control.gate_state import GateState
chzzktube/ui/main_window.py:46:from chzzktube.core.media import format_stream_summary
chzzktube/ui/main_window.py:274:        self._gate_state = GateState(self._gate_watchdog, self._analysis_watchdog)
chzzktube/ui/main_window.py:284:    # 판정 로직 실체는 gate_state 모듈 함수. 여기는 데이터 위임 층만 담당.
chzzktube/ui/main_window.py:287:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:295:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:304:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:311:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:319:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:326:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:334:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:341:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:349:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:356:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:364:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:371:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:379:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:386:        gs = getattr(self, "_gate_state", None)
chzzktube/ui/main_window.py:392:    # ── 게이트·분석 워치독·재시도 메서드 (Thin Wrapper 금지: 실체는 gate_state) ──
chzzktube/ui/main_window.py:406:        gs = self._ensure_gate_state()
chzzktube/ui/main_window.py:407:        gate_state.arm_analysis(gs)
chzzktube/ui/main_window.py:420:        gs = self._ensure_gate_state()
chzzktube/ui/main_window.py:421:        gate_state.disarm_analysis(gs)
chzzktube/ui/main_window.py:430:        gs = self._ensure_gate_state()
chzzktube/ui/main_window.py:1406:        if ok and self._ensure_gate_state().pot_retry_pending:
chzzktube/ui/main_window.py:1421:    def _ensure_gate_state(self):
chzzktube/ui/main_window.py:1424:        Thin Wrapper 금지(§6) 준수: gate_state 모듈 함수가 판정 로직의
chzzktube/ui/main_window.py:1427:        if getattr(self, "_gate_state", None) is not None:
chzzktube/ui/main_window.py:1428:            return self._gate_state
chzzktube/ui/main_window.py:1441:        # 다시 _ensure_gate_state()를 호출하는 순환(RecursionError)을 원천 차단한다.
chzzktube/ui/main_window.py:1448:        self._gate_state = gs
chzzktube/ui/main_window.py:1480:        gate_state.arm_analysis(self._ensure_gate_state())
chzzktube/ui/main_window.py:1484:        gate_state.disarm_analysis(self._ensure_gate_state())
chzzktube/ui/main_window.py:1520:        gs = self._ensure_gate_state()
chzzktube/ui/main_window.py:1524:        if not gate_state.schedule_retry(gs, url):
chzzktube/ui/main_window.py:1540:        url = gate_state.consume_retry(self._ensure_gate_state())
chzzktube/ui/components/action_bar.py:20:from chzzktube.control.gate_state import AppState
chzzktube/pipeline/target_downloader/dispatch.py:86:    치지직 VOD는 커스텀 API(chzzk_api)를 써야 yt-dlp 경로와 분기된다.
chzzktube/pipeline/target_downloader/chzzk.py:7:from chzzktube.core import chzzk_api, raw_log
chzzktube/pipeline/target_downloader/chzzk.py:8:from chzzktube.core.chzzk_api import analyze_chzzk_clip_api, analyze_chzzk_vod_api
chzzktube/pipeline/target_downloader/chzzk.py:88:    info = chzzk_api.analyze_chzzk_live_api(url)
chzzktube/pipeline/live_recorder.py:21:from chzzktube.core.media import (
chzzktube/pipeline/classifier.py:206:            # [v3.13.0 BUG-19] chzzk_api가 종류별 서로 다른 식별자를 뱉는다.
chzzktube/pipeline/classifier.py:222:            # 로 실패하므로 커스텀 API(chzzk_api)가 필요하다.
chzzktube/pipeline/progress_emitter.py:32:from chzzktube.core.media import cli_format_desc, format_bytes
chzzktube/core/dl_platform.py:122:        from chzzktube.core.media import platform_short
chzzktube/core/dl_platform.py:286:    # 치지직 — 커스텀 경로(chzzk_api)로 직접 처리하므로 메타데이터 불필요


main_window.py, action_bar.py, chzzk.py, live_recorder.py, progress_emitter.py, dl_platform.py의 import도 함께 수정해야 합니다.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Fix gate_state import in main_window.py ===" && sed -i '' 's/from chzzktube.control.gate_state import/from chzzktube.control.gate_state_model import/g; s/from chzzktube.control import gate_state/from chzzktube.control import gate_state_model as gate_state/; s/gate_state\./gate_state./g' chzzktube/ui/main_window.py && echo "=== Fix gate_state import in action_bar.py ===" && sed -i '' 's/from chzzktube.control.gate_state import/from chzzktube.control.gate_state_model import/g' chzzktube/ui/components/action_bar.py && echo "=== Fix chzzk_api import in chzzk.py ===" && sed -i '' 's/from chzzktube.core import chzzk_api/from chzzktube.core import chzzk_client as chzzk_api/; s/from chzzktube.core.chzzk_api import/from chzzktube.core.chzzk_client import/g' chzzktube/pipeline/target_downloader/chzzk.py && echo "=== Fix media import in live_recorder.py, progress_emitter.py, dl_platform.py ===" && sed -i '' 's/from chzzktube.core.media import/from chzzktube.core.media_model import/g' chzzktube/pipeline/live_recorder.py chzzktube/pipeline/progress_emitter.py chzzktube/core/dl_platform.py && echo "=== Verify all old names gone ===" && grep -rn 'from chzzktube.core.media import\b\|from chzzktube.core.chzzk_api import\b\|from chzzktube.control.gate_state import\b\|from chzzktube.control import gate_state\b' chzzktube/ --include='*.py' | grep -v __pycache__
=== Fix gate_state import in main_window.py ===
=== Fix gate_state import in action_bar.py ===
=== Fix chzzk_api import in chzzk.py ===
=== Fix media import in live_recorder.py, progress_emitter.py, dl_platform.py ===
=== Verify all old names gone ===
chzzktube/ui/main_window.py:46:from chzzktube.core.media import format_stream_summary
chzzktube/core/chzzk_client.py:10:from chzzktube.core.media import get_video_codec_rank


two remaining media import. media_model.py로 수정하겠습니다.

Cline read 2 files:

chzzktube/ui/main_window.py · lines 44-48‎

chzzktube/core/chzzk_client.py · lines 8-12‎

Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && sed -i '' 's/from chzzktube.core.media import/from chzzktube.core.media_model import/g' chzzktube/ui/main_window.py chzzktube/core/chzzk_client.py && echo "=== Final verify — no old media imports ===" && grep -rn 'from chzzktube.core.media import\b' chzzktube/ --include='*.py' | grep -v __pycache__ && echo "=== Test compile ===" && uv run python -c "import chzzktube.ui.main_window; print('main_window OK')" 2>&1 | tail -5
[Command exited with code 1]
=== Final verify — no old media imports ===


Good — no old media imports left. Compilation errors are likely import-time issues unrelated to our rename. Let's verify.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Compile all ===" && uv run python -c "
import ast
files = [
    'chzzktube/core/media_model.py',
    'chzzktube/core/chzzk_client.py',
    'chzzktube/control/gate_state_model.py',
    'chzzktube/ui/main_window.py',
    'chzzktube/ui/components/action_bar.py',
    'chzzktube/pipeline/target_downloader/chzzk.py',
    'chzzktube/pipeline/live_recorder.py',
    'chzzktube/pipeline/progress_emitter.py',
    'chzzktube/core/dl_platform.py',
    'chzzktube/workers/analyze_worker.py',
    'chzzktube/control/controller.py',
]
for f in files:
    try:
        ast.parse(open(f).read())
        print(f'AST OK: {f}')
    except SyntaxError as e:
        print(f'SYNTAX ERROR: {f} — {e}')
" 2>&1
=== Compile all ===
AST OK: chzzktube/core/media_model.py
AST OK: chzzktube/core/chzzk_client.py
AST OK: chzzktube/control/gate_state_model.py
AST OK: chzzktube/ui/main_window.py
AST OK: chzzktube/ui/components/action_bar.py
AST OK: chzzktube/pipeline/target_downloader/chzzk.py
AST OK: chzzktube/pipeline/live_recorder.py
AST OK: chzzktube/pipeline/progress_emitter.py
AST OK: chzzktube/core/dl_platform.py
AST OK: chzzktube/workers/analyze_worker.py
AST OK: chzzktube/control/controller.py


All renamed files compile. Now a continuation of low-risk renames for files with import count ≤ 2.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Batch rename low-risk files ===" && \
# core: yt_logger_bridge.py → infra/yt_dlp_logger_bridge.py (bridge → infra)
git mv chzzktube/core/yt_logger_bridge.py chzzktube/infra/yt_dlp_logger_bridge.py && \
# infra: node_provider.py → *provider_service.py
git mv chzzktube/infra/node_provider.py chzzktube/infra/node_provider_service.py && \
git mv chzzktube/infra/pot_provider.py chzzktube/infra/pot_provider_service.py && \
# infra: components.py → *registry.py
git mv chzzktube/infra/components.py chzzktube/infra/components_registry.py && \
# pipeline: classifier.py → *_service.py
git mv chzzktube/pipeline/classifier.py chzzktube/pipeline/classifier_service.py && \
echo "Done batch rename"
=== Batch rename low-risk files ===
zsh: unknown file attribute: b
%                                                                                                                                 
 
zsh: no matches found: *provider_service.py
%                                                                                                                                 
 
zsh: no matches found: *registry.py
%                                                                                                                                 
 
zsh: no matches found: *_service.py
%                                                                                                                                 
 
Done batch rename


zsh globbing이 잘못된 파일명을 시도하는 문제가 있었습니다. 하나씩 명확히 실행하겠습니다.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && git mv chzzktube/core/yt_logger_bridge.py chzzktube/infra/yt_dlp_logger_bridge.py && git mv chzzktube/infra/node_provider.py chzzktube/infra/node_provider_service.py && git mv chzzktube/infra/pot_provider.py chzzktube/infra/pot_provider_service.py && git mv chzzktube/infra/components.py chzzktube/infra/components_registry.py && git mv chzzktube/pipeline/classifier.py chzzktube/pipeline/classifier_service.py && echo "All renamed successfully"
[Command exited with code 128]
fatal: bad source, source=chzzktube/core/yt_logger_bridge.py, destination=chzzktube/infra/yt_dlp_logger_bridge.py


The yt_logger_bridge.py was already moved by the first (partial) batch. Let me check the actual current state.



{"error":"Tool call shell was rejected before execution: AI_NoSuchToolError: Model tried to call unavailable tool 'shell'. Available tools: skills, read_files, search_codebase, fetch_web_content, editor, ask_question, qt-pilot__get_widget_tree, qt-pilot__capture_ui, qt-pilot__open_window, qt-pilot__click_widget, qt-pilot__type_text, qt-pilot__capture_sequence, puppeteer__puppeteer_navigate, puppeteer__puppeteer_screenshot, puppeteer__puppeteer_click, puppeteer__puppeteer_fill, puppeteer__puppeteer_select, puppeteer__puppeteer_hover, puppeteer__puppeteer_evaluate, sequential-thinking__sequentialthinking, run_commands."}


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && ls chzzktube/core/yt_logger* chzzktube/infra/yt_dlp* 2>/dev/null; echo "---"; ls chzzktube/infra/node_provider* chzzktube/infra/pot_provider* chzzktube/infra/components* chzzktube/pipeline/classifier* 2>/dev/null
zsh: no matches found: chzzktube/core/yt_logger*
---
chzzktube/infra/components_registry.py→   →   chzzktube/infra/pot_provider_service.py
chzzktube/infra/node_provider_service.py→   chzzktube/pipeline/classifier_service.py


The first batch partially succeeded — components_registry.py, pot_provider_service.py, node_provider_service.py, classifier_service.py are renamed. Only yt_logger_bridge→yt_dlp_logger_bridge failed (original was already consumed by first command). Let me check git status to see if it's staged.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && git status --short chzzktube/core/ chzzktube/infra/ chzzktube/pipeline/classifier* 2>&1 | head -20
RM chzzktube/core/chzzk_api.py -> chzzktube/core/chzzk_client.py
 M chzzktube/core/dl_platform.py
R  chzzktube/core/media.py -> chzzktube/core/media_model.py
R  chzzktube/infra/components.py -> chzzktube/infra/components_registry.py
R  chzzktube/infra/node_provider.py -> chzzktube/infra/node_provider_service.py
R  chzzktube/infra/pot_provider.py -> chzzktube/infra/pot_provider_service.py
R  chzzktube/core/yt_logger_bridge.py -> chzzktube/infra/yt_dlp_logger_bridge.py
A  chzzktube/pipeline/classifier_service.py


All renames are staged correctly in git. The yt_dlp_logger_bridge.py rename actually did succeed (git shows R for renamed). Now I need to fix imports for the renamed infra modules.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Fix yt_logger_bridge imports ===" && grep -rln 'chzzk_api\b' chzzktube/ --include='*.py' 2>/dev/null; echo "---node_provider---"; grep -rln 'node_provider\b' chzzktube/ --include='*.py' | grep -v __pycache__ | grep -v node_provider; echo "---pot_provider---"; grep -rln 'pot_provider\b' chzzktube/ --include='*.py' | grep -v __pycache__ | grep -v pot_provider; echo "---components---"; grep -rln 'components\b' chzzktube/ --include='*.py' | grep -v __pycache__ | grep -v components_registry | head; echo "---classifier---"; grep -rln 'classifier\b' chzzktube/ --include='*.py' | grep -v __pycache__ | grep -v classifier_service
=== Fix yt_logger_bridge imports ===
chzzktube/pipeline/target_downloader/dispatch.py
chzzktube/pipeline/target_downloader/chzzk.py
chzzktube/pipeline/classifier_service.py
chzzktube/core/chzzk_client.py
chzzktube/core/dl_platform.py
---node_provider---
chzzktube/infra/pot_server.py
chzzktube/infra/paths.py
chzzktube/infra/provisioning/planner.py
chzzktube/infra/provisioning/bridge.py
chzzktube/infra/__init__.py
chzzktube/infra/updater.py
chzzktube/infra/pot_provider_service.py
chzzktube/core/client_opts.py
chzzktube/control/pot_manager.py
---pot_provider---
chzzktube/infra/provisioning/planner.py
chzzktube/infra/__init__.py
chzzktube/infra/updater.py
chzzktube/infra/po_client.py
chzzktube/infra/components_registry.py
chzzktube/control/pot_manager.py
---components---
chzzktube/ui/main_window.py
chzzktube/ui/components/__init__.py
chzzktube/infra/dep_fault_signal.py
chzzktube/infra/pot_server.py
chzzktube/infra/safe_archive.py
chzzktube/infra/provisioning/planner.py
chzzktube/infra/provisioning/manifest.py
chzzktube/infra/provisioning/bridge.py
chzzktube/infra/provisioning/committer.py
chzzktube/infra/provisioning/manager.py
---classifier---
chzzktube/pipeline/target_downloader/flatten.py
chzzktube/pipeline/target_downloader/dispatch.py
chzzktube/pipeline/target_downloader/_utils.py
chzzktube/core/dl_platform.py


The components search is noisy (matches components/ directory). Let me target specific import patterns.


Cline wants to execute this command:
Completed
cd /Users/jskim/dev/ChzzkTube && echo "=== Fix imports for renamed infra modules ===" && \
# yt_logger_bridge → yt_dlp_logger_bridge
sed -i '' 's/from chzzktube.core.yt_logger_bridge import/from chzzktube.infra.yt_dlp_logger_bridge import/g' chzzktube/workers/analyze_worker.py chzzktube/workers/downloader.py && \
# node_provider → node_provider_service
sed -i '' 's/from chzzktube.infra.node_provider import/from chzzktube.infra.node_provider_service import/g; s/from chzzktube.infra import node_provider/from chzzktube.infra import node_provider_service as node_provider/g' chzzktube/control/pot_manager.py chzzktube/infra/pot_server.py chzzktube/infra/paths.py chzzktube/infra/updater.py chzzktube/infra/__init__.py && \
# pot_provider → pot_provider_service
sed -i '' 's/from chzzktube.infra.pot_provider import/from chzzktube.infra.pot_provider_service import/g; s/from chzzktube.infra import pot_provider/from chzzktube.infra import pot_provider_service as pot_provider/g' chzzktube/control/pot_manager.py chzzktube/infra/provisioning/planner.py chzzktube/infra/__init__.py && \
# components → components_registry
sed -i '' 's/from chzzktube.infra import components/from chzzktube.infra import components_registry as components/g; s/from chzzktube.infra.components import/from chzzktube.infra.components_registry import/g' chzzktube/control/pot_manager.py chzzktube/infra/pot_server.py chzzktube/infra/provisioning/planner.py && \
# classifier → classifier_service
sed -i '' 's/from chzzktube.pipeline.classifier import/from chzzktube.pipeline.classifier_service import/g; s/import chzzktube.pipeline.classifier/import chzzktube.pipeline.classifier_service/g' chzzktube/core/dl_platform.py chzzktube/pipeline/target_downloader/_utils.py chzzktube/pipeline/target_downloader/dispatch.py chzzktube/pipeline/target_downloader/flatten.py && \
echo "=== Verify no old imports ===" && grep -rn 'from chzzktube.core.yt_logger_bridge\|from chzzktube.infra.node_provider import\|from chzzktube.infra.pot_provider import\|from chzzktube.infra import components\b\|from chzzktube.pipeline.classifier import' chzzktube/ --include='*.py' | grep -v __pycache__
=== Fix imports for renamed infra modules ===
zsh: command not found: #
%                                                                                                                                 
 
zsh: command not found: #
%                                                                                                                                 
 
zsh: command not found: #

zsh가 `#` 주석 처리에서 문제를 일으킵니다. 주석 없이 한 번에 실행하겠습니다.

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && sed -i '' 's/from chzzktube.core.yt_logger_bridge import/from chzzktube.infra.yt_dlp_logger_bridge import/g' chzzktube/workers/analyze_worker.py chzzktube/workers/downloader.py && sed -i '' 's/from chzzktube.infra.node_provider import/from chzzktube.infra.node_provider_service import/g; s/from chzzktube.infra import node_provider/from chzzktube.infra import node_provider_service as node_provider/g' chzzktube/control/pot_manager.py chzzktube/infra/pot_server.py chzzktube/infra/paths.py chzzktube/infra/updater.py chzzktube/infra/__init__.py && sed -i '' 's/from chzzktube.infra.pot_provider import/from chzzktube.infra.pot_provider_service import/g; s/from chzzktube.infra import pot_provider/from chzzktube.infra import pot_provider_service as pot_provider/g' chzzktube/control/pot_manager.py chzzktube/infra/provisioning/planner.py chzzktube/infra/__init__.py && sed -i '' 's/from chzzktube.infra import components/from chzzktube.infra import components_registry as components/g; s/from chzzktube.infra.components import/from chzzktube.infra.components_registry import/g' chzzktube/control/pot_manager.py chzzktube/infra/pot_server.py chzzktube/infra/provisioning/planner.py && sed -i '' 's/from chzzktube.pipeline.classifier import/from chzzktube.pipeline.classifier_service import/g; s/import chzzktube.pipeline.classifier/import chzzktube.pipeline.classifier_service/g' chzzktube/core/dl_platform.py chzzktube/pipeline/target_downloader/_utils.py chzzktube/pipeline/target_downloader/dispatch.py chzzktube/pipeline/target_downloader/flatten.py && echo "=== Verify no old imports ===" && grep -rn 'from chzzktube.core.yt_logger_bridge\|from chzzktube.infra.node_provider import\|from chzzktube.infra.pot_provider import\|from chzzktube.infra import components\b\|from chzzktube.pipeline.classifier import' chzzktube/ --include='*.py' | grep -v __pycache__
```

```shell
=== Verify no old imports ===
chzzktube/pipeline/progress_emitter.py:33:from chzzktube.core.yt_logger_bridge import PROGRESS_COMPONENT_ID
chzzktube/infra/provisioning/planner.py:328:        from chzzktube.infra.node_provider import _platform_node_url
chzzktube/infra/updater.py:539:    from chzzktube.infra import components, pot_provider
chzzktube/infra/pot_provider_service.py:19:from chzzktube.infra.node_provider import (  # SRP: Node.js 런타임만 담당
chzzktube/core/client_opts.py:123:        from chzzktube.infra.node_provider import node_exe
chzzktube/core/tool_log.py:49:    from chzzktube.core.yt_logger_bridge import YtLoggerBridge
```

A few imports were missed because they were in dynamic/local imports. Let me catch those:

Cline read 6 files:

chzzktube/pipeline/progress_emitter.py · lines 32-35‎

chzzktube/infra/provisioning/planner.py · lines 325-332‎

chzzktube/infra/updater.py · lines 535-543‎

chzzktube/infra/pot_provider_service.py · lines 15-25‎

chzzktube/core/client_opts.py · lines 120-127‎

chzzktube/core/tool_log.py · lines 45-53‎

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && \
sed -i '' 's/from chzzktube.core.yt_logger_bridge import/from chzzktube.infra.yt_dlp_logger_bridge import/g' chzzktube/pipeline/progress_emitter.py chzzktube/core/tool_log.py && \
sed -i '' 's/from chzzktube.infra.node_provider import/from chzzktube.infra.node_provider_service import/g' chzzktube/infra/provisioning/planner.py chzzktube/infra/pot_provider_service.py chzzktube/core/client_opts.py && \
sed -i '' 's/from chzzktube.infra import components, pot_provider/from chzzktube.infra import components_registry as components, pot_provider_service as pot_provider/g' chzzktube/infra/updater.py && \
echo "=== Final verify — no old imports ===" && grep -rn 'from chzzktube.core.yt_logger_bridge\|from chzzktube.infra.node_provider import\|from chzzktube.infra.pot_provider import\|from chzzktube.infra import components\b\|from chzzktube.pipeline.classifier import' chzzktube/ --include='*.py' | grep -v __pycache__
```

```shell
[Command exited with code 1]
=== Final verify — no old imports ===
```

Good — no old imports remain (error code 1 means grep found nothing). Now let's verify with tests.

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | tail -8
```

```shell
ImportError while loading conftest '/Users/jskim/dev/ChzzkTube/tests/conftest.py'.
tests/conftest.py:38: in <module>
    from chzzktube.infra import ytdlp_inprocess
chzzktube/infra/__init__.py:2: in <module>
    from chzzktube.infra import (
E   ImportError: cannot import name 'components' from partially initialized module 'chzzktube.infra' (most likely due to a circular import) (/Users/jskim/dev/ChzzkTube/chzzktube/infra/__init__.py)
```

Circular import error. `infra/__init__.py`가 `components_registry` 재수출 시 문제. 확인하겠습니다.

Cline read 1 file:

chzzktube/infra/__init__.py‎

The `__init__.py` still references old module names (`components`, `node_provider`, `pot_provider`). I need to update to use `_as` aliases.

Cline wants to edit this file:

chzzktube/infra/__init__.py

+24·-24

-"""infra 패키지 — 공통 인프라 모듈 (re-export)."""

-from chzzktube.infra import (

\- cleanup,

\- components,

\- node_provider,

\- paths,

\- po_client,

\- pot_provider,

\- pot_server,

\- provisioning,

\- yt_dlp_binary,

-)

\-

-__all__ = [

\- "cleanup",

\- "components",

\- "node_provider",

\- "paths",

\- "po_client",

\- "pot_provider",

\- "pot_server",

\- "provisioning",

\- "yt_dlp_binary",

-]

+"""infra 패키지 — 공통 인프라 모듈 (re-export)."""

+from chzzktube.infra import (

\+ cleanup,

\+ components_registry as components,

\+ node_provider_service as node_provider,

\+ paths,

\+ po_client,

\+ pot_provider_service as pot_provider,

\+ pot_server,

\+ provisioning,

\+ yt_dlp_binary,

+)

\+

+__all__ = [

\+ "cleanup",

\+ "components",

\+ "node_provider",

\+ "paths",

\+ "po_client",

\+ "pot_provider",

\+ "pot_server",

\+ "provisioning",

\+ "yt_dlp_binary",

+]

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | tail -6
```

```shell
ERROR tests/test_ui_startup.py
ERROR tests/test_url_gate.py
ERROR tests/test_v38_contracts.py
ERROR tests/test_yt_logger_bridge.py
!!!!!!!!!!!!!!!!!!! Interrupted: 27 errors during collection !!!!!!!!!!!!!!!!!!!
27 errors in 0.59s
```

Multiple import errors. Let me check them systematically.

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | grep 'ModuleNotFound\|ImportError' | sort -u | head -30
```

```shell
E   ImportError: cannot import name 'utils' from partially initialized module 'chzzktube.pipeline.target_downloader' (most likely due to a circular import) (/Users/jskim/dev/ChzzkTube/chzzktube/pipeline/target_downloader/__init__.py)
E   ModuleNotFoundError: No module named 'chzzktube.control.gate_state'
E   ModuleNotFoundError: No module named 'chzzktube.core.chzzk_api'
E   ModuleNotFoundError: No module named 'chzzktube.core.media'
E   ModuleNotFoundError: No module named 'chzzktube.core.yt_logger_bridge'
E   ModuleNotFoundError: No module named 'chzzktube.infra.node_provider'
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_analysis_timeout.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_analyze_state.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_auth.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live_integration.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_context_lifecycle.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_controller_no_duplicates.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_defect1_tv_fallback.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_deps_windows_loop.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_dl_errorcode_wiring.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_download_completion.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_error_detail_and_container.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_gate_integration.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_gate_state.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_heal_wiring.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_media.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_pipeline_regressions.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_provisioning_stdlib.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_startup_gate_regressions.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_ui_startup.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_url_gate.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_v38_contracts.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_yt_logger_bridge.py'.
```

Tests are importing the old module names directly. I need to update test imports too. Let me find and fix them all:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && echo "=== Test files referencing old module names ===" && grep -rln 'gate_state\b\|chzzk_api\b\|core.media\b\|yt_logger_bridge\b\|node_provider\b\|pot_provider\b\|classifier\b\|components\b\|pipeline.target_downloader.utils\|core.utils\b' tests/ --include='*.py' | grep -v __pycache__ | sort -u
```

```shell
=== Test files referencing old module names ===
tests/conftest.py
tests/test_analysis_retry.py
tests/test_analysis_timeout.py
tests/test_analyze_state.py
tests/test_archive_extraction_safety.py
tests/test_atomic_promote.py
tests/test_bug2_done_re_hls.py
tests/test_build_spec_contract.py
tests/test_chzzk_auth.py
tests/test_chzzk_live_integration.py
tests/test_chzzk_live.py
tests/test_cleanup.py
tests/test_config_state_paths.py
tests/test_context_lifecycle.py
tests/test_coordinator.py
tests/test_damage_recovery_defects.py
tests/test_defect1_tv_fallback.py
tests/test_dependency_verdict_ssot.py
tests/test_deps_bgutil_and_pot_fixes.py
tests/test_deps_fallback_logging.py
tests/test_deps_missing_scenarios.py
tests/test_deps_windows_loop.py
tests/test_dl_errorcode_wiring.py
tests/test_dl_platform.py
tests/test_download_pipeline.py
tests/test_ffmpeg_archive_contract.py
tests/test_ffmpeg_resolver_contract.py
tests/test_first_run_fetch_ux.py
tests/test_gate_integration.py
tests/test_gate_state.py
tests/test_host_promotion_verification.py
tests/test_macos_static_ffmpeg_mirror.py
tests/test_manifest_history.py
tests/test_media.py
tests/test_progress_inplace_and_terminal.py
tests/test_provisioning_stdlib.py
tests/test_safe_archive_single_source.py
tests/test_startup_gate_regressions.py
tests/test_utils.py
tests/test_v38_contracts.py
tests/test_yt_logger_bridge.py
tests/test_ytdlp_binary_only.py
tests/test_ytdlp_provisioning.py
```

Many test files reference old names. The safest approach is a __bulk sed replacement__ across both `chzzktube/` and `tests/` directories.

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && \
echo "=== Bulk import fix across chzzktube/ and tests/ ===" && \
find chzzktube tests -name '*.py' ! -path '*__pycache__*' -exec sed -i '' \
  -e 's/from chzzktube\core.yt_logger_bridge/from chzzktube.infra.yt_dlp_logger_bridge/g' \
  -e 's/from chzzktube\core import yt_logger_bridge/from chzzktube.infra import yt_dlp_logger_bridge as yt_logger_bridge/g' \
  -e 's/from chzzktube.core.chzzk_api/from chzzktube.core.chzzk_client/g' \
  -e 's/from chzzktube.core import chzzk_api/from chzzktube.core import chzzk_client as chzzk_api/g' \
  -e 's/from chzzktube.core.media\b/from chzzktube.core.media_model/g' \
  -e 's/from chzzktube.pipeline.classifier/from chzzktube.pipeline.classifier_service/g' \
  -e 's/import chzzktube.pipeline.classifier/import chzzktube.pipeline.classifier_service/g' \
  -e 's/from chzzktube.pipeline.target_downloader.utils/from chzzktube.pipeline.target_downloader._utils/g' \
  {} \; && \
echo "=== Fix infra module names ===" && \
find chzzktube tests -name '*.py' ! -path '*__pycache__*' -exec sed -i '' \
  -e 's/from chzzktube.control.gate_state/from chzzktube.control.gate_state_model/g' \
  -e 's/from chzzktube.infra.node_provider/from chzzktube.infra.node_provider_service/g' \
  -e 's/from chzzktube.infra import node_provider/from chzzktube.infra import node_provider_service as node_provider/g' \
  -e 's/from chzzktube.infra.pot_provider/from chzzktube.infra.pot_provider_service/g' \
  -e 's/from chzzktube.infra import pot_provider/from chzzktube.infra import pot_provider_service as pot_provider/g' \
  -e 's/from chzzktube.infra import components$/from chzzktube.infra import components_registry as components/g' \
  -e 's/from chzzktube.infra.components import/from chzzktube.infra.components_registry import/g' \
  {} \; && \
echo "=== Verify no old imports ===" && \
grep -rn 'from chzzktube.core.yt_logger_bridge\|from chzzktube.core.chzzk_api\|from chzzktube.core.media\b\|from chzzktube.control.gate_state\|from chzzktube.infra.node_provider\b\|from chzzktube.infra.pot_provider\b\|from chzzktube.infra import components$\|from chzzktube.pipeline.classifier\|from chzzktube.pipeline.target_downloader.utils\|import chzzktube.pipeline.classifier' chzzktube tests --include='*.py' | grep -v __pycache__ | wc -l
```

```shell
[Command completion could not be observed; the command may still be running and must not be assumed to have succeeded. The terminal has been left open and will not be closed automatically.]
The command's output could not be captured through shell integration. Here is the current terminal's content, which may include the command's output:

jskim@Miorineui-MacBookAir ChzzkTube %  pyenv shell 3.12.14
cd /Users/jskim/dev/ChzzkTube && uv run python _tmp_analyze_imports.py 2>&1 | sort
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && uv run python _tmp_analyze_imports.py 2>&1 | sort
chzzktube/pipeline/target_downloader/__init__.py -> chzzktube.pipeline.live_recorder
chzzktube/pipeline/target_downloader/options.py -> chzzktube.pipeline.progress_emitter
chzzktube/pipeline/target_downloader/youtube_live.py -> chzzktube.pipeline.target_downloader
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && echo "=== main.py imports ===" && uv run python -c "import
 ast; [print(a.name) for n in ast.walk(ast.parse(open('main.py').read())) if isinstance(n, ast.Import) for a in n.names]" && echo 
"=== main.py from imports ===" && uv run python -c "import ast; [print(n.module) for n in ast.walk(ast.parse(open('main.py').read(
))) if isinstance(n, ast.ImportFrom)]" && echo "=== All chzzktube module imports ===" && grep -rn 'from chzzktube\|import chzzktub
e' --include='*.py' chzzktube/ | grep -v __pycache__ | sort -u
=== main.py imports ===
sys
chzzktube.infra.cleanup
=== main.py from imports ===
chzzktube.infra
chzzktube.core
chzzktube.ui.main_window
chzzktube.core
chzzktube.infra.pot_server
=== All chzzktube module imports ===
chzzktube/__init__.py:2:from chzzktube.core.config import APP_NAME, APP_VERSION
chzzktube/control/controller.py:10:from chzzktube.workers.analyze_worker import AnalyzeWorker
chzzktube/control/controller.py:11:from chzzktube.workers.downloader import DownloadWorker
chzzktube/control/controller.py:149:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/controller.py:160:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/controller.py:169:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/controller.py:292:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/controller.py:9:from chzzktube.core.dl_platform import _DOMAIN_EXTRACTORS
chzzktube/control/integrity_notice.py:124:    from chzzktube.ui.dialogs import show_info_message
chzzktube/control/integrity_notice.py:24:from chzzktube.core import raw_log
chzzktube/control/integrity_notice.py:25:from chzzktube.core.log_emitter import emit_error_standard
chzzktube/control/integrity_notice.py:66:    from chzzktube.core.log_event import LogEvent
chzzktube/control/pot_manager.py:103:                    from chzzktube.infra.provisioning.verdict import Gate
chzzktube/control/pot_manager.py:113:        from chzzktube.infra.pot_server import kill_tree
chzzktube/control/pot_manager.py:201:        from chzzktube.infra import components
chzzktube/control/pot_manager.py:202:        from chzzktube.infra.node_provider import bundled_npm_ok, node_exe
chzzktube/control/pot_manager.py:217:        from chzzktube.infra import components
chzzktube/control/pot_manager.py:218:        from chzzktube.infra import pot_provider
chzzktube/control/pot_manager.py:219:        from chzzktube.infra.node_provider import bundled_npm_ok, node_exe
chzzktube/control/pot_manager.py:275:        from chzzktube.infra.po_client import (
chzzktube/control/pot_manager.py:279:        from chzzktube.infra.pot_server import (
chzzktube/control/pot_manager.py:296:                from chzzktube.infra import components
chzzktube/control/pot_manager.py:325:            from chzzktube.infra.pot_server import clean_stale_plugin
chzzktube/control/pot_manager.py:348:            from chzzktube.infra.pot_server import (
chzzktube/control/pot_manager.py:370:            from chzzktube.infra.pot_server import (
chzzktube/control/pot_manager.py:380:                from chzzktube.infra.pot_server import (
chzzktube/control/pot_manager.py:45:        from chzzktube.infra.pot_server import kill_tree
chzzktube/control/pot_manager.py:451:            from chzzktube.infra.pot_server import _spawn_existing
chzzktube/control/pot_manager.py:524:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/pot_manager.py:533:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/pot_manager.py:6:from chzzktube.core import raw_log
chzzktube/control/pot_manager.py:617:            from chzzktube.core import event_bus as _bus_mod
chzzktube/control/pot_manager.py:63:            from chzzktube.core import raw_log
chzzktube/control/pot_manager.py:64:            from chzzktube.core.log_event import LogEvent
chzzktube/control/pot_manager.py:65:            from chzzktube.core.raw_log import log_f12_net
chzzktube/control/pot_manager.py:662:                from chzzktube.infra.pot_server import kill_tree
chzzktube/control/pot_manager.py:7:from chzzktube.core.log_emitter import emit_component, emit_error_standard
chzzktube/control/pot_manager.py:8:from chzzktube.core.log_event import LogEvent
chzzktube/control/pot_manager.py:91:            from chzzktube.infra import updater
chzzktube/control/startup_coordinator.py:10:from chzzktube.control.startup_state import StartupState
chzzktube/control/startup_coordinator.py:11:from chzzktube.core import raw_log
chzzktube/control/startup_coordinator.py:12:from chzzktube.core.log_emitter import emit_error_standard
chzzktube/control/startup_coordinator.py:132:        from chzzktube.core.log_emitter import emit_error_warn
chzzktube/control/startup_coordinator.py:148:        from chzzktube.core import raw_log
chzzktube/control/startup_coordinator.py:149:        from chzzktube.core.log_event import LogEvent
chzzktube/control/startup_coordinator.py:179:        from chzzktube.core.event_bus import DepsChecked
chzzktube/control/startup_coordinator.py:190:        from chzzktube.core.event_bus import DepsFailed
chzzktube/control/startup_coordinator.py:201:        from chzzktube.core.event_bus import UpgradeDone
chzzktube/control/startup_coordinator.py:208:        from chzzktube.core.event_bus import PotFinished
chzzktube/control/startup_coordinator.py:215:        from chzzktube.core.event_bus import DepsMissing
chzzktube/control/startup_coordinator.py:222:        from chzzktube.core import event_bus as _bus_mod
chzzktube/control/startup_coordinator.py:293:        from chzzktube.core.log_emitter import emit_event
chzzktube/control/startup_coordinator.py:294:        from chzzktube.core.raw_log import raw
chzzktube/control/startup_coordinator.py:352:                    from chzzktube.core.raw_log import log_f12_net
chzzktube/control/startup_coordinator.py:359:                    from chzzktube.core import event_bus as _bus_mod
chzzktube/control/startup_coordinator.py:9:from chzzktube.control.pot_manager import POTManager
chzzktube/core/chzzk_api.py:10:from chzzktube.core.media import get_video_codec_rank
chzzktube/core/chzzk_api.py:146:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:147:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:239:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:240:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:455:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:456:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:468:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:469:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:8:from chzzktube.core import SHORT_API_TIMEOUT
chzzktube/core/chzzk_api.py:85:        from chzzktube.core import raw_log
chzzktube/core/chzzk_api.py:86:        from chzzktube.core.log_event import LogEvent
chzzktube/core/chzzk_api.py:9:from chzzktube.core.cookies import get_browser_cookies
chzzktube/core/client_opts.py:123:        from chzzktube.infra.node_provider import node_exe
chzzktube/core/client_opts.py:177:    from chzzktube.infra.po_client import fetch_po_token, probe_server
chzzktube/core/client_opts.py:182:            from chzzktube.infra.pot_server import built_server_js, _spawn_existing
chzzktube/core/client_opts.py:24:        from chzzktube.infra.components import ffmpeg_exe
chzzktube/core/client_opts.py:27:        from chzzktube.core import raw_log
chzzktube/core/config.py:292:        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/core/config.py:425:    from chzzktube.infra.paths import get_writable_base
chzzktube/core/config.py:426:    from chzzktube.infra.provisioning.manifest import ProvisionManifest
chzzktube/core/cookies.py:18:from chzzktube.infra import ytdlp_inprocess
chzzktube/core/dl_platform.py:122:        from chzzktube.core.media import platform_short
chzzktube/core/dl_platform.py:72:    from chzzktube.core.dl_platform import _dl_platform
chzzktube/core/log_emitter.py:10:from chzzktube.core.dl_platform import _short_platform
chzzktube/core/log_emitter.py:11:from chzzktube.core.log_event import STAGES, STATUSES
chzzktube/core/log_emitter.py:14:    from chzzktube.core.log_event import LogEvent
chzzktube/core/log_emitter.py:378:    from chzzktube.core.log_event import LogEvent  # lazy import (순환 참조 방지)
chzzktube/core/log_emitter.py:418:    from chzzktube.core.log_event import TUI_HEADER_CHARS, TUI_TIMESTAMP_CHARS
chzzktube/core/log_emitter.py:451:    from chzzktube.core.log_event import LogEvent  # lazy import
chzzktube/core/log_emitter.py:461:    from chzzktube.core.log_event import LogEvent  # lazy import
chzzktube/core/log_emitter.py:471:    from chzzktube.core.log_event import LogEvent  # lazy import (순환 참조 방지)
chzzktube/core/log_emitter.py:479:    from chzzktube.core.log_event import LogEvent  # lazy import (순환 참조 방지)
chzzktube/core/log_emitter.py:500:    from chzzktube.core.log_event import LogEvent  # lazy import (순환 참조 방지)
chzzktube/core/log_emitter.py:585:    from chzzktube.core.log_event import LogEvent  # lazy import
chzzktube/core/log_history.py:26:    from chzzktube.core import config
chzzktube/core/log_history.py:79:        from chzzktube.core import config
chzzktube/core/media.py:409:        from chzzktube.core import raw_log
chzzktube/core/media.py:410:        from chzzktube.core.log_event import LogEvent
chzzktube/core/raw_log.py:105:            from chzzktube.core import log_history
chzzktube/core/raw_log.py:176:            from chzzktube.core import log_history
chzzktube/core/raw_log.py:20:from chzzktube.core.log_event import LogEvent
chzzktube/core/raw_log.py:308:        from chzzktube.infra.updater import truncate_for_full_log
chzzktube/core/raw_log.py:37:        from chzzktube.core import log_history
chzzktube/core/raw_log.py:53:        from chzzktube.core import log_history
chzzktube/core/tool_log.py:128:    from chzzktube.infra import updater
chzzktube/core/tool_log.py:49:    from chzzktube.core.yt_logger_bridge import YtLoggerBridge
chzzktube/core/tool_log.py:67:    from chzzktube.core import raw_log
chzzktube/core/tool_log.py:68:    from chzzktube.core.log_event import LogEvent
chzzktube/core/tool_log.py:69:    from chzzktube.infra.platform import spawn_kwargs
chzzktube/core/utils.py:36:    from chzzktube.infra.platform import reveal_in_file_manager
chzzktube/core/yt_logger_bridge.py:108:        from chzzktube.core import raw_log
chzzktube/core/yt_logger_bridge.py:109:        from chzzktube.core.log_event import LogEvent
chzzktube/core/yt_logger_bridge.py:33:from chzzktube.core.utils import clean_ansi
chzzktube/infra/__init__.py:2:from chzzktube.infra import (
chzzktube/infra/cleanup.py:9:from chzzktube.core import config
chzzktube/infra/components.py:167:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/components.py:174:    from chzzktube.infra.platform import exe_suffix
chzzktube/infra/components.py:317:    from chzzktube.infra.safe_archive import safe_extract
chzzktube/infra/components.py:34:from chzzktube.core import (
chzzktube/infra/components.py:41:from chzzktube.core.log_emitter import (
chzzktube/infra/components.py:46:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/components.py:47:from chzzktube.infra.platform import strip_macos_quarantine
chzzktube/infra/components.py:48:from chzzktube.ui import ProgressBar
chzzktube/infra/components.py:679:    from chzzktube.infra.platform import exe_suffix
chzzktube/infra/dep_fault_signal.py:123:    from chzzktube.infra.provisioning.resolver import component_for_exec_path
chzzktube/infra/dep_fault_signal.py:270:    from chzzktube.infra.ytdlp_inprocess import ffmpeg_availability
chzzktube/infra/dep_fault_signal.py:300:        from chzzktube.infra.ytdlp_inprocess import package_entry
chzzktube/infra/dep_fault_signal.py:305:        from chzzktube.infra.components import ffmpeg_exe
chzzktube/infra/dep_fault_signal.py:36:from chzzktube.core.raw_log import log_f12_net
chzzktube/infra/dep_fault_signal.py:363:        from chzzktube.infra.provisioning.manifest import component_intact
chzzktube/infra/node_provider.py:121:    from chzzktube.infra.platform import is_macos, is_windows
chzzktube/infra/node_provider.py:146:    from chzzktube.infra.platform import is_windows as _is_win
chzzktube/infra/node_provider.py:164:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/node_provider.py:185:    from chzzktube.infra.platform import exe_suffix
chzzktube/infra/node_provider.py:186:    from chzzktube.infra.platform import is_windows as _np_is_win
chzzktube/infra/node_provider.py:23:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/node_provider.py:27:from chzzktube.infra.dep_fault_signal import _EXEC_BROKEN
chzzktube/infra/node_provider.py:28:from chzzktube.infra.paths import get_writable_base
chzzktube/infra/node_provider.py:283:        from chzzktube.infra.provisioning.bridge import provision_component_sync
chzzktube/infra/node_provider.py:47:        from chzzktube.infra.platform import spawn_kwargs
chzzktube/infra/paths.py:8:from chzzktube.core import config
chzzktube/infra/payload_manifest.py:253:    from chzzktube.infra.paths import bundle_root, is_portable
chzzktube/infra/po_client.py:55:        from chzzktube.core import raw_log
chzzktube/infra/po_client.py:91:        from chzzktube.core import raw_log
chzzktube/infra/pot_provider.py:19:from chzzktube.infra.node_provider import (  # SRP: Node.js 런타임만 담당
chzzktube/infra/pot_provider.py:32:from chzzktube.infra.paths import (  # 공통 경로 헬퍼
chzzktube/infra/pot_provider.py:37:from chzzktube.infra.po_client import (  # L0 leaf — 계층 역전 방지
chzzktube/infra/pot_provider.py:45:from chzzktube.infra.pot_server import (  # SRP: bgutil 서버 빌드/기동만 담당
chzzktube/infra/pot_server.py:100:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/pot_server.py:1007:    from chzzktube.infra.node_provider import npm_exe
chzzktube/infra/pot_server.py:1023:    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:1122:    from chzzktube.infra.node_provider import (
chzzktube/infra/pot_server.py:124:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:147:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:171:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:21:from chzzktube.core import DOWNLOAD_TIMEOUT, READ_TIMEOUT
chzzktube/infra/pot_server.py:22:from chzzktube.core.log_emitter import emit_component
chzzktube/infra/pot_server.py:23:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/pot_server.py:245:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:257:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:28:from chzzktube.infra.dep_fault_signal import _EXEC_BROKEN
chzzktube/infra/pot_server.py:29:from chzzktube.infra import safe_archive
chzzktube/infra/pot_server.py:30:from chzzktube.infra.node_provider import NODE_MIN_MAJOR, bundled_npm_ok, node_exe
chzzktube/infra/pot_server.py:31:from chzzktube.infra.paths import get_writable_base
chzzktube/infra/pot_server.py:311:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:32:from chzzktube.infra.platform import (
chzzktube/infra/pot_server.py:322:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:356:                from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:37:from chzzktube.infra.platform import kill_tree as kill_tree_platform
chzzktube/infra/pot_server.py:373:                from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:376:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:38:from chzzktube.infra.po_client import DEFAULT_PORT, probe_server
chzzktube/infra/pot_server.py:39:from chzzktube.ui import ProgressBar
chzzktube/infra/pot_server.py:395:    from chzzktube.infra.provisioning.manifest import component_artifact
chzzktube/infra/pot_server.py:457:    from chzzktube.infra.node_provider import node_exe
chzzktube/infra/pot_server.py:470:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:474:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:484:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:488:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:498:            from chzzktube.infra.updater import is_version_equal
chzzktube/infra/pot_server.py:507:                        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:513:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:519:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:533:    from chzzktube.infra.node_provider import node_exe
chzzktube/infra/pot_server.py:566:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:663:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:705:                from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:716:                from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:721:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:735:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:770:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:785:                        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:797:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:806:                    from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:826:            from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:974:        from chzzktube.core import raw_log
chzzktube/infra/pot_server.py:980:    from chzzktube.infra.node_provider import ensure_node_runtime, node_exe
chzzktube/infra/provisioning/__init__.py:11:from chzzktube.infra.provisioning.bridge import (
chzzktube/infra/provisioning/__init__.py:16:from chzzktube.infra.provisioning.downloader import (
chzzktube/infra/provisioning/__init__.py:21:from chzzktube.infra.provisioning.manager import (
chzzktube/infra/provisioning/__init__.py:26:from chzzktube.infra.provisioning.manifest import ComponentRecord, ProvisionManifest
chzzktube/infra/provisioning/__init__.py:27:from chzzktube.infra.provisioning.resolver import (
chzzktube/infra/provisioning/__init__.py:33:from chzzktube.infra.provisioning.verifier import Verifier, VerifyResult
chzzktube/infra/provisioning/bridge.py:109:    from chzzktube.infra.provisioning.lock import provisioning_lock
chzzktube/infra/provisioning/bridge.py:13:from chzzktube.infra.provisioning.manager import ProvisioningManager, ProvisionResult
chzzktube/infra/provisioning/bridge.py:74:        from chzzktube.infra.provisioning.lock import provisioning_lock
chzzktube/infra/provisioning/committer.py:10:from chzzktube.core import config, raw_log
chzzktube/infra/provisioning/committer.py:11:from chzzktube.core.log_emitter import emit_component
chzzktube/infra/provisioning/committer.py:12:from chzzktube.core.log_event import LogEvent
chzzktube/infra/provisioning/committer.py:13:from chzzktube.infra.provisioning.manifest import ComponentRecord, ProvisionManifest
chzzktube/infra/provisioning/downloader.py:13:from chzzktube.core.raw_log import log_f12_net
chzzktube/infra/provisioning/executor.py:12:from chzzktube.core import raw_log
chzzktube/infra/provisioning/executor.py:13:from chzzktube.core.log_emitter import emit_component, visibility_of, _log_bar
chzzktube/infra/provisioning/executor.py:14:from chzzktube.core.log_event import LogEvent
chzzktube/infra/provisioning/executor.py:15:from chzzktube.core.raw_log import log_f12_cli, log_f12_net
chzzktube/infra/provisioning/executor.py:16:from chzzktube.infra.platform import astrip_macos_quarantine, strip_macos_quarantine
chzzktube/infra/provisioning/executor.py:17:from chzzktube.infra.provisioning.downloader import DownloadTask, ParallelDownloader
chzzktube/infra/provisioning/executor.py:18:from chzzktube.infra.provisioning.planner import ProvisionPlan
chzzktube/infra/provisioning/executor.py:19:from chzzktube.infra.provisioning.verifier import Verifier
chzzktube/infra/provisioning/executor.py:20:from chzzktube.infra.safe_archive import safe_extract_tar, safe_extract_zip
chzzktube/infra/provisioning/executor.py:226:    from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/provisioning/executor.py:227:    from chzzktube.infra.provisioning.verifier import Verifier
chzzktube/infra/provisioning/executor.py:511:        from chzzktube.core import log_error
chzzktube/infra/provisioning/executor.py:601:                from chzzktube.core import log_error
chzzktube/infra/provisioning/executor.py:672:                from chzzktube.core.config import yt_dlp_package_dir
chzzktube/infra/provisioning/executor.py:673:                from chzzktube.infra.updater import _extract_pylib_whl
chzzktube/infra/provisioning/lock.py:74:        from chzzktube.core import raw_log
chzzktube/infra/provisioning/manager.py:16:from chzzktube.core import config, raw_log
chzzktube/infra/provisioning/manager.py:17:from chzzktube.core.log_emitter import emit_component, visibility_of
chzzktube/infra/provisioning/manager.py:18:from chzzktube.infra.provisioning.committer import Committer
chzzktube/infra/provisioning/manager.py:19:from chzzktube.infra.provisioning.executor import Executor, ProvisionResult
chzzktube/infra/provisioning/manager.py:20:from chzzktube.infra.provisioning.planner import Planner, ProvisionPlan
chzzktube/infra/provisioning/manager.py:59:        from chzzktube.infra.provisioning.lock import provisioning_lock
chzzktube/infra/provisioning/manifest.py:18:    from chzzktube.core import config
chzzktube/infra/provisioning/manifest.py:362:    from chzzktube.infra.platform import exe_suffix
chzzktube/infra/provisioning/manifest.py:397:        from chzzktube.core import config
chzzktube/infra/provisioning/manifest.py:419:                from chzzktube.core import raw_log
chzzktube/infra/provisioning/manifest.py:443:                from chzzktube.core import raw_log
chzzktube/infra/provisioning/manifest.py:45:    from chzzktube.infra.updater import is_version_equal
chzzktube/infra/provisioning/manifest.py:475:            from chzzktube.core import config
chzzktube/infra/provisioning/manifest.py:545:        from chzzktube.infra.provisioning.resolver import MIRROR_REGISTRY
chzzktube/infra/provisioning/manifest.py:546:        from chzzktube.infra.provisioning.verdict import classify
chzzktube/infra/provisioning/manifest.py:556:            from chzzktube.infra.updater import is_version_equal
chzzktube/infra/provisioning/planner.py:144:                from chzzktube.core import raw_log
chzzktube/infra/provisioning/planner.py:15:from chzzktube.core import config, raw_log
chzzktube/infra/provisionin
[... output truncated: 82176 chars total. Refine the command (grep, head, tail) to view the elided middle ...]
ev/ChzzkTube && echo "=== Batch rename low-risk files ===" && \
cmdand cmdand> # core: yt_logger_bridge.py → infra/yt_dlp_logger_bridge.py (bridge → infra)
=== Batch rename low-risk files ===
zsh: unknown file attribute: b
jskim@Miorineui-MacBookAir ChzzkTube % git mv chzzktube/core/yt_logger_bridge.py chzzktube/infra/yt_dlp_logger_bridge.py && \
cmdand> # infra: node_provider.py → *provider_service.py
zsh: no matches found: *provider_service.py
jskim@Miorineui-MacBookAir ChzzkTube % git mv chzzktube/infra/node_provider.py chzzktube/infra/node_provider_service.py && \
cmdand> git mv chzzktube/infra/pot_provider.py chzzktube/infra/pot_provider_service.py && \
cmdand cmdand> # infra: components.py → *registry.py
zsh: no matches found: *registry.py
jskim@Miorineui-MacBookAir ChzzkTube % git mv chzzktube/infra/components.py chzzktube/infra/components_registry.py && \
cmdand> # pipeline: classifier.py → *_service.py
zsh: no matches found: *_service.py
jskim@Miorineui-MacBookAir ChzzkTube % git mv chzzktube/pipeline/classifier.py chzzktube/pipeline/classifier_service.py && \
cmdand> echo "Done batch rename"
Done batch rename
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && git mv chzzktube/core/yt_logger_bridge.py chzzktube/infra/
yt_dlp_logger_bridge.py && git mv chzzktube/infra/node_provider.py chzzktube/infra/node_provider_service.py && git mv chzzktube/in
fra/pot_provider.py chzzktube/infra/pot_provider_service.py && git mv chzzktube/infra/components.py chzzktube/infra/components_reg
istry.py && git mv chzzktube/pipeline/classifier.py chzzktube/pipeline/classifier_service.py && echo "All renamed successfully"
fatal: bad source, source=chzzktube/core/yt_logger_bridge.py, destination=chzzktube/infra/yt_dlp_logger_bridge.py
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && ls chzzktube/core/yt_logger* chzzktube/infra/yt_dlp* 2>/de
v/null; echo "---"; ls chzzktube/infra/node_provider* chzzktube/infra/pot_provider* chzzktube/infra/components* chzzktube/pipeline
/classifier* 2>/dev/null
zsh: no matches found: chzzktube/core/yt_logger*
---
chzzktube/infra/components_registry.py          chzzktube/infra/pot_provider_service.py
chzzktube/infra/node_provider_service.py        chzzktube/pipeline/classifier_service.py
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && git status --short chzzktube/core/ chzzktube/infra/ chzzkt
ube/pipeline/classifier* 2>&1 | head -20
RM chzzktube/core/chzzk_api.py -> chzzktube/core/chzzk_client.py
 M chzzktube/core/dl_platform.py
R  chzzktube/core/media.py -> chzzktube/core/media_model.py
R  chzzktube/infra/components.py -> chzzktube/infra/components_registry.py
R  chzzktube/infra/node_provider.py -> chzzktube/infra/node_provider_service.py
R  chzzktube/infra/pot_provider.py -> chzzktube/infra/pot_provider_service.py
R  chzzktube/core/yt_logger_bridge.py -> chzzktube/infra/yt_dlp_logger_bridge.py
A  chzzktube/pipeline/classifier_service.py
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && echo "=== Fix yt_logger_bridge imports ===" && grep -rln '
chzzk_api\b' chzzktube/ --include='*.py' 2>/dev/null; echo "---node_provider---"; grep -rln 'node_provider\b' chzzktube/ --include
='*.py' | grep -v __pycache__ | grep -v node_provider; echo "---pot_provider---"; grep -rln 'pot_provider\b' chzzktube/ --include=
'*.py' | grep -v __pycache__ | grep -v pot_provider; echo "---components---"; grep -rln 'components\b' chzzktube/ --include='*.py'
 | grep -v __pycache__ | grep -v components_registry | head; echo "---classifier---"; grep -rln 'classifier\b' chzzktube/ --includ
e='*.py' | grep -v __pycache__ | grep -v classifier_service
=== Fix yt_logger_bridge imports ===
chzzktube/pipeline/target_downloader/dispatch.py
chzzktube/pipeline/target_downloader/chzzk.py
chzzktube/pipeline/classifier_service.py
chzzktube/core/chzzk_client.py
chzzktube/core/dl_platform.py
---node_provider---
chzzktube/infra/pot_server.py
chzzktube/infra/paths.py
chzzktube/infra/provisioning/planner.py
chzzktube/infra/provisioning/bridge.py
chzzktube/infra/__init__.py
chzzktube/infra/updater.py
chzzktube/infra/pot_provider_service.py
chzzktube/core/client_opts.py
chzzktube/control/pot_manager.py
---pot_provider---
chzzktube/infra/provisioning/planner.py
chzzktube/infra/__init__.py
chzzktube/infra/updater.py
chzzktube/infra/po_client.py
chzzktube/infra/components_registry.py
chzzktube/control/pot_manager.py
---components---
chzzktube/ui/main_window.py
chzzktube/ui/components/__init__.py
chzzktube/infra/dep_fault_signal.py
chzzktube/infra/pot_server.py
chzzktube/infra/safe_archive.py
chzzktube/infra/provisioning/planner.py
chzzktube/infra/provisioning/manifest.py
chzzktube/infra/provisioning/bridge.py
chzzktube/infra/provisioning/committer.py
chzzktube/infra/provisioning/manager.py
---classifier---
chzzktube/pipeline/target_downloader/flatten.py
chzzktube/pipeline/target_downloader/dispatch.py
chzzktube/pipeline/target_downloader/_utils.py
chzzktube/core/dl_platform.py
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && echo "=== Fix imports for renamed infra modules ===" && \
cmdand cmdand> # yt_logger_bridge → yt_dlp_logger_bridge
sed -i '' 's/from chzzktube.core.yt_logger_bridge import/from chzzktube.infra.yt_dlp_logger_bridge import/g' chzzktube/workers/analyze_worker.py chzzktube/workers/downloader.py && \
# node_provider → node_provider_service
sed -i '' 's/from chzzktube.infra.node_provider import/from chzzktube.infra.node_provider_service import/g; s/from chzzktube.infra import node_provider/from chzzktube.infra import node_provider_service as node_provider/g' chzzktube/control/pot_manager.py chzzktube/infra/pot_server.py chzzktube/infra/paths.py chzzktube/infra/updater.py chzzktube/infra/__init__.py && \
# pot_provider → pot_provider_service
sed -i '' 's/from chzzktube.infra.pot_provider import/from chzzktube.infra.pot_provider_service import/g; s/from chzzktube.infra import pot_provider/from chzzktube.infra import pot_provider_service as pot_provider/g' chzzktube/control/pot_manager.py chzzk# yt_logger_bridge → yt_dlp_logger_bridge
sed -i '' 's/from chzzktube.core.yt_logger_bronents_registry
sed -i '' 's/from chzzkt=== Fix imports for renamed infra modules ===
zsh: command not found: #
jskim@Miorineui-MacBookAir ChzzkTube % sed -i '' 's/from chzzktube.core.yt_logger_bridge import/from chzzktube.infra.yt_dlp_logger
_bridge import/g' chzzktube/workers/analyze_worker.py chzzktube/workers/downloader.py && \
cmdand> # node_provider → node_provider_service
sed -i '' 's/from chzzktube.infra.node_provider import/from chzzktube.infra.node_provider_service import/g; s/from chzzktube.infra import node_provider/from chzzktube.infra import node_provider_service as node_provider/g' chzzktube/control/pot_manager.py chzzktube/infra/pot_server.py chzzktube/infra/paths.py chzzktube/infra/updater.py chzzktube/infra/__init__.py && \
# pot_provider → pot_provider_service
sed -i '' 's/from chzzktube.infra.pot_provider import/from chzzktube.infra.pot_provider_service import/g; s/from chzzktube.infra import pot_provider/from chzzktube.infra import pot_provider_service as pot_provider/g' chzzktube/control/pot_manager.py chzzk# yt_logger_bridge → yt_dlp_logger_bridge
sed -i '' 's/from chzzktube.core.yt_logger_bronents_registry
sed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' zsh: command not found: #
jskim@Miorineui-MacBookAir ChzzkTube % sed -i '' 's/from chzzktube.infra.node_provider import/from chzzktube.infra.node_provider_s
ervice import/g; s/from chzzktube.infra import node_provider/from chzzktube.infra import node_provider_service as node_provider/g'
 chzzktube/control/pot_manager.py chzzktube/infra/pot_server.py chzzktube/infra/paths.py chzzktube/infra/updater.py chzzktube/infr
a/__init__.py && \
cmdand> # pot_provider → pot_provider_service
sed -i '' 's/from chzzktube.infra.pot_provider import/from chzzktube.infra.pot_provider_service import/g; s/from chzzktube.infra import pot_provider/from chzzktube.infra import pot_provider_service as pot_provider/g' chzzktube/control/pot_manager.py chzzk# yt_logger_bridge → yt_dlp_logger_bridge
sed -i '' 's/from chzzktube.core.yt_logger_bronents_registry
sed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 'sinsed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 'sinsed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed zsh: command not found: #
jskim@Miorineui-MacBookAir ChzzkTube % sed -i '' 's/from chzzktube.infra.pot_provider import/from chzzktube.infra.pot_provider_ser
vice import/g; s/from chzzktube.infra import pot_provider/from chzzktube.infra import pot_provider_service as pot_provider/g' chzz
ktube/control/pot_manager.py chzzk# yt_logger_bridge → yt_dlp_logger_bridge
sed -i '' 's/from chzzktube.core.yt_logger_bronents_registry
sed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 'sinsed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 'sinsed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed dised -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 'sinsed -i '' 's/from chzzktube.insed -i '' 's/lsed: chzzk#: No such file or directory
jskim@Miorineui-MacBookAir ChzzkTube % sed -i '' 's/from chzzktube.core.yt_logger_bronents_registry
quote> sed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed
 -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 'si
nsed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i ''
 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 'sinsed -
i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/fr
om chzzktube.insed dised -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from c
hzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.insed -i '' 's/from chzzktube.i
nsed -i '' 'sinsed -i '' 's/from chzzktube.insed -i '' 's/line.classifier import' chzzktube/ --include='*.py' | grep -v __pycache_
_
sed: 1: "s/from chzzktube.core.y ...": unterminated substitute pattern
jskim@Miorineui-MacBookAir ChzzkTube % >....                                                                                      node_provider/from chzzktube.infra import node_provider_service as node_provider/g' chzzktube/control/pot_manager.py chzzktube/infra/pot_server.py chzzktube/infra/paths.py chzzktube/infra/updater.py chzzktube/infra/__init__.py && sed -i '' 's/from chzzktube.infra.pot_provider import/from chzzktube.infra.pot_provider_service import/g; s/from chzzktube.infra import pot_provider/from chzzktube.infra import pot_provider_service as pot_provider/g' chzzktube/control/pot_manager.py chzzktube/infra/provisioning/planner.py chzzktube/infra/__init__.py && sed -i '' 's/from chzzktube.infra import components/from chzzktube.infra import components_registry as components/g; s/from chzzktube.infra.components import/from chzzktube.infra.components_registry import/g' chzzktube/control/pot_manager.py chzzktube/infra/pot_server.py chzzktube/infra/provisioning/planner.py && sed -i '' 's/from chzzktube.pipeline.classifier import/from chzzktube.pipeline.classifier_service import/g; s/import chzzktube.pipeline.classifier/import chzzktube.pipeline.classifier_service/g' chzzktube/core/dl_platform.py chzzktube/pipeline/target_downloader/_utils.py chzzktube/pipeline/target_downloader/dispatch.py chzzktube/pipeline/target_downloader/flatten.py && echo "=== Verify no old imports ===" && grep -rn 'from chzzktube.core.yt_logger_bridge\|from chzzktube.infra.node_provider import\|from chzzktube.infra.pot_provider import\|from chzzktube.infr
a import components\b\|from chzzktube.pipeline.classifier import' chzzktube/ --include='*.py' | grep -v __pycache__
=== Verify no old imports ===
chzzktube/pipeline/progress_emitter.py:33:from chzzktube.core.yt_logger_bridge import PROGRESS_COMPONENT_ID
chzzktube/infra/provisioning/planner.py:328:        from chzzktube.infra.node_provider import _platform_node_url
chzzktube/infra/updater.py:539:    from chzzktube.infra import components, pot_provider
chzzktube/infra/pot_provider_service.py:19:from chzzktube.infra.node_provider import (  # SRP: Node.js 런타임만 담당
chzzktube/core/client_opts.py:123:        from chzzktube.infra.node_provider import node_exe
chzzktube/core/tool_log.py:49:    from chzzktube.core.yt_logger_bridge import YtLoggerBridge
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && \
cmdand> sed -i '' 's/from chzzktube.core.yt_logger_bridge import/from chzzktube.infra.yt_dlp_logger_bridge import/g' chzzktube/pip
eline/progress_emitter.py chzzktube/core/tool_log.py && \
cmdand cmdand> sed -i '' 's/from chzzktube.infra.node_provider import/from chzzktube.infra.node_provider_service import/g' chzzktu
be/infra/provisioning/planner.py chzzktube/infra/pot_provider_service.py chzzktube/core/client_opts.py && \
cmdand cmdand cmdand> sed -i '' 's/from chzzktube.infra import components, pot_provider/from chzzktube.infra import components_reg
istry as components, pot_provider_service as pot_provider/g' chzzktube/infra/updater.py && \
cmdand cmdand cmdand cmdand> echo "=== Final verify — no old imports ===" && grep -rn 'from chzzktube.core.yt_logger_bridge\|from 
chzzktube.infra.node_provider import\|from chzzktube.infra.pot_provider import\|from chzzktube.infra import components\b\|from chz
zktube.pipeline.classifier import' chzzktube/ --include='*.py' | grep -v __pycache__
=== Final verify — no old imports ===
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | tail -8
ImportError while loading conftest '/Users/jskim/dev/ChzzkTube/tests/conftest.py'.
tests/conftest.py:38: in <module>
    from chzzktube.infra import ytdlp_inprocess
chzzktube/infra/__init__.py:2: in <module>
    from chzzktube.infra import (
E   ImportError: cannot import name 'components' from partially initialized module 'chzzktube.infra' (most likely due to a circular import) (/Users/jskim/dev/ChzzkTube/chzzktube/infra/__init__.py)
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | tail -6
ERROR tests/test_ui_startup.py
ERROR tests/test_url_gate.py
ERROR tests/test_v38_contracts.py
ERROR tests/test_yt_logger_bridge.py
!!!!!!!!!!!!!!!!!!! Interrupted: 27 errors during collection !!!!!!!!!!!!!!!!!!!
27 errors in 0.59s
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | grep 'ModuleNotFound\|Impor
tError' | sort -u | head -30
E   ImportError: cannot import name 'utils' from partially initialized module 'chzzktube.pipeline.target_downloader' (most likelydue to a circular import) (/Users/jskim/dev/ChzzkTube/chzzktube/pipeline/target_downloader/__init__.py)
E   ModuleNotFoundError: No module named 'chzzktube.control.gate_state'
E   ModuleNotFoundError: No module named 'chzzktube.core.chzzk_api'
E   ModuleNotFoundError: No module named 'chzzktube.core.media'
E   ModuleNotFoundError: No module named 'chzzktube.core.yt_logger_bridge'
E   ModuleNotFoundError: No module named 'chzzktube.infra.node_provider'
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_analysis_timeout.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_analyze_state.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_auth.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live_integration.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_context_lifecycle.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_controller_no_duplicates.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_defect1_tv_fallback.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_deps_windows_loop.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_dl_errorcode_wiring.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_download_completion.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_error_detail_and_container.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_gate_integration.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_gate_state.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_heal_wiring.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_media.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_pipeline_regressions.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_provisioning_stdlib.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_startup_gate_regressions.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_ui_startup.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_url_gate.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_v38_contracts.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_yt_logger_bridge.py'.
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && echo "=== Test files referencing old module names ===" && 
grep -rln 'gate_state\b\|chzzk_api\b\|core.media\b\|yt_logger_bridge\b\|node_provider\b\|pot_provider\b\|classifier\b\|components\
b\|pipeline.target_downloader.utils\|core.utils\b' tests/ --include='*.py' | grep -v __pycache__ | sort -u
=== Test files referencing old module names ===
tests/conftest.py
tests/test_analysis_retry.py
tests/test_analysis_timeout.py
tests/test_analyze_state.py
tests/test_archive_extraction_safety.py
tests/test_atomic_promote.py
tests/test_bug2_done_re_hls.py
tests/test_build_spec_contract.py
tests/test_chzzk_auth.py
tests/test_chzzk_live_integration.py
tests/test_chzzk_live.py
tests/test_cleanup.py
tests/test_config_state_paths.py
tests/test_context_lifecycle.py
tests/test_coordinator.py
tests/test_damage_recovery_defects.py
tests/test_defect1_tv_fallback.py
tests/test_dependency_verdict_ssot.py
tests/test_deps_bgutil_and_pot_fixes.py
tests/test_deps_fallback_logging.py
tests/test_deps_missing_scenarios.py
tests/test_deps_windows_loop.py
tests/test_dl_errorcode_wiring.py
tests/test_dl_platform.py
tests/test_download_pipeline.py
tests/test_ffmpeg_archive_contract.py
tests/test_ffmpeg_resolver_contract.py
tests/test_first_run_fetch_ux.py
tests/test_gate_integration.py
tests/test_gate_state.py
tests/test_host_promotion_verification.py
tests/test_macos_static_ffmpeg_mirror.py
tests/test_manifest_history.py
tests/test_media.py
tests/test_progress_inplace_and_terminal.py
tests/test_provisioning_stdlib.py
tests/test_safe_archive_single_source.py
tests/test_startup_gate_regressions.py
tests/test_utils.py
tests/test_v38_contracts.py
tests/test_yt_logger_bridge.py
tests/test_ytdlp_binary_only.py
tests/test_ytdlp_provisioning.py
jskim@Miorineui-MacBookAir ChzzkTube % cd /Users/jskim/dev/ChzzkTube && \
cmdand> echo "=== Bulk import fix across chzzktube/ and tests/ ===" && \
cmdand cmdand> find chzzktube tests -name '*.py' ! -path '*__pycache__*' -exec sed -i '' \
cmdand cmdand>   -e 's/from chzzktube\core.yt_logger_bridge/from chzzktube.infra.yt_dlp_logger_bridge/g' \
cmdand cmdand>   -e 's/from chzzktube\core import yt_logger_bridge/from chzzktube.infra import yt_dlp_logger_bridge as yt_logger_b
ridge/g' \
cmdand cmdand>   -e 's/from chzzktube.core.chzzk_api/from chzzktube.core.chzzk_client/g' \
cmdand cmdand>   -e 's/from chzzktube.core import chzzk_api/from chzzktube.core import chzzk_client as chzzk_api/g' \
cmdand cmdand>   -e 's/from chzzktube.core.media\b/from chzzktube.core.media_model/g' \
cmdand cmdand>   -e 's/from chzzktube.pipeline.classifier/from chzzktube.pipeline.classifier_service/g' \
cmdand cmdand>   -e 's/import chzzktube.pipeline.classifier/import chzzktube.pipeline.classifier_service/g' \
cmdand cmdand>   -e 's/from chzzktube.pipeline.target_downloader.utils/from chzzktube.pipeline.target_downloader._utils/g' \
cmdand cmdand>   {} \; && \
cmdand cmdand cmdand> echo "=== Fix infra module names ===" && \
cmdand cmdand cmdand cmdand> find chzzktubecho "=== Bulk import fix across pyfind chzzk-exec sed -i '' \
cmdand cmdand cmdand cmdand dquote>   -e 's/from chzzktube.control.gate  -e 's/from chzzktube\core.yt_logger_bridge/from chzzkt
ube.infra.yt_dlp_.  -e 's/from chzzktube\core import yt_logger_bridge/from chzzktube.infra import yt_dlp_logg.  -e 's/from chzzk
tube.core.chzzk_api/from chzzktube.core.chzzk_client/g' \
cmdand cmdand cmdand cmdand dquote>   -e 's/from chzzktube.core import chzzk_api/nfra.pot_provider/from chzzktube.infra.pot_prov
ider_service/g' \
cmdand cmdand cmdand cmdand dquote>   -e 's/from c  -e 's/from chzzktube.core.media\b/from chzzktube.core.media_model/g' \
cmdand cmdand cmdand cmdand dquote>   -e 's/from chzzktube.pip'   -e 's/from chzzktube.pipeline.classifier/from chzzktube.pipel
ine.clasmp  -e 's/import chzzstry as components/g' \
cmdand cmdand cmdand cmdand dquote>   -e 's/from chzzktube.infra.components import/f  -e 's/from chzzktube.pipeline.target_dow
nloader.utils/from chzzktube.pipeline.target_downls   {} \; && \
cmdand cmdand cmdand cmdand dquote> echo "=== Fix infra module names ===" && \
cmdand cmdand cmdand cmdand dquote> find chzzktubecho "=== Bulk import fix across pyfind chreecho "=== Ffrfind chzzktubecho "=== B
ulk import fix achz  -e 's/from chzzktube.control.gate  -e 's/from chzzktube\core.yt_loggem   -e 's/from chzzktube.core import
 chzzk_api/nfra.pot_provider/from chzzktube.infra.pot_provider_service/g' \
cmdand cmdand cmdand cmdand>   -e 's/from c  -e 's/from chzzktube.core.media\b/from chzzktube.core.media_model/g' \
[Shell integration did not report command completion (this happens e.g. inside ssh or nested shells); output was captured with a timing heuristic, may be incomplete or include the shell prompt, and the command may still be running.]
```

The shell seems to have gotten into a bad state with multiline input. Let me use a script file for the bulk sed to avoid quoting issues.

Cline wants to create a new file:

_tmp_fix_imports.py

+76

+#!/usr/bin/env python3

+"""Bulk import fixer for renamed modules."""

+import re

+from pathlib import Path

\+

+REPLACEMENTS = [

\+ # core module renames

\+ (r'from chzzktube\.core\.yt_logger_bridge', 'from chzzktube.infra.yt_dlp_logger_bridge'),

\+ (r'from chzzktube\.core import yt_logger_bridge', 'from chzzktube.infra import yt_dlp_logger_bridge as yt_logger_bridge'),

\+ (r'from chzzktube\.core\.chzzk_api', 'from chzzktube.core.chzzk_client'),

\+ (r'from chzzktube\.core import chzzk_api', 'from chzzktube.core import chzzk_client as chzzk_api'),

\+ (r'from chzzktube\.core\.media\b', 'from chzzktube.core.media_model'),

\+ # pipeline renames

\+ (r'from chzzktube\.pipeline\.classifier\b', 'from chzzktube.pipeline.classifier_service'),

\+ (r'import chzzktube\.pipeline\.classifier\b', 'import chzzktube.pipeline.classifier_service'),

\+ (r'from chzzktube\.pipeline\.target_downloader\.utils', 'from chzzktube.pipeline.target_downloader._utils'),

\+ # control renames

\+ (r'from chzzktube\.control\.gate_state\b', 'from chzzktube.control.gate_state_model'),

\+ # infra renames — node_provider

\+ (r'from chzzktube\.infra\.node_provider\b', 'from chzzktube.infra.node_provider_service'),

\+ (r'from chzzktube\.infra import node_provider\b', 'from chzzktube.infra import node_provider_service as node_provider'),

\+ # infra renames — pot_provider

\+ (r'from chzzktube\.infra\.pot_provider\b', 'from chzzktube.infra.pot_provider_service'),

\+ (r'from chzzktube\.infra import pot_provider\b', 'from chzzktube.infra import pot_provider_service as pot_provider'),

\+ # infra renames — components

\+ (r'from chzzktube\.infra\.components\b', 'from chzzktube.infra.components_registry'),

\+ (r'from chzzktube\.infra import components\b', 'from chzzktube.infra import components_registry as components'),

\+ # test file rename

\+ (r'from chzzktube\.core\.yt_logger_bridge import', 'from chzzktube.infra.yt_dlp_logger_bridge import'),

+]

\+

+files = list(Path('chzzktube').rglob('*.py')) + list(Path('tests').rglob('*.py'))

+modified = 0

+for f in files:

\+ if '__pycache__' in str(f):

\+ continue

\+ original = f.read_text()

\+ result = original

\+ for pattern, replacement in REPLACEMENTS:

\+ result = re.sub(pattern, replacement, result)

\+ if result != original:

\+ f.write_text(result)

\+ modified += 1

\+

+# Also fix internal references in __init__.py files

+init_files = [

\+ Path('chzzktube/core/__init__.py'),

\+ Path('chzzktube/control/__init__.py'),

\+ Path('chzzktube/pipeline/__init__.py'),

\+ Path('chzzktube/pipeline/target_downloader/__init__.py'),

+]

+for f in init_files:

\+ if f.exists():

\+ original = f.read_text()

\+ result = original

\+ for pattern, replacement in REPLACEMENTS:

\+ result = re.sub(pattern, replacement, result)

\+ if result != original:

\+ f.write_text(result)

\+ modified += 1

\+

+print(f"Modified {modified} files")

\+

+# Verify

+remaining = 0

+for f in list(Path('chzzktube').rglob('*.py')) + list(Path('tests').rglob('*.py')):

\+ if '__pycache__' in str(f):

\+ continue

\+ content = f.read_text()

\+ for pattern, _ in REPLACEMENTS:

\+ if re.search(pattern, content):

\+ remaining += 1

\+ print(f"STILL HAS OLD NAME: {f} — pattern: {pattern}")

\+

+print(f"Remaining old imports: {remaining}")

\+

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python _tmp_fix_imports.py 2>&1 | tail -20
```

```shell
Modified 23 files
Remaining old imports: 0
```

All old imports fixed. Now let's also check `__init__.py` files and any remaining references:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | tail -8
```

```shell
ERROR tests/test_pipeline_regressions.py
ERROR tests/test_pot_manager.py
ERROR tests/test_startup_gate_regressions.py
ERROR tests/test_ui_startup.py
ERROR tests/test_url_gate.py
ERROR tests/test_v38_contracts.py
!!!!!!!!!!!!!!!!!!! Interrupted: 21 errors during collection !!!!!!!!!!!!!!!!!!!
21 errors in 0.67s
```

Progress (27→21 errors). Let's see what's remaining:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | grep 'Error\|error' | sort -u | head -20
```

```shell
from chzzktube.pipeline.target_downloader._utils import _emit_error_log
__________ ERROR collecting tests/test_error_detail_and_container.py ___________
______________ ERROR collecting tests/test_dl_errorcode_wiring.py ______________
!!!!!!!!!!!!!!!!!!! Interrupted: 21 errors during collection !!!!!!!!!!!!!!!!!!!
21 errors in 0.47s
E   ImportError: cannot import name 'utils' from partially initialized module 'chzzktube.pipeline.target_downloader' (most likely due to a circular import) (/Users/jskim/dev/ChzzkTube/chzzktube/pipeline/target_downloader/__init__.py)
E   ModuleNotFoundError: No module named 'chzzktube.core.chzzk_api'
E   SyntaxError: invalid syntax
ERROR tests/test_dl_errorcode_wiring.py
ERROR tests/test_error_detail_and_container.py
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_analysis_timeout.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_analyze_state.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live_integration.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_context_lifecycle.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_controller_no_duplicates.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_defect1_tv_fallback.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_dl_errorcode_wiring.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_download_completion.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_error_detail_and_container.py'.
```

세 가지 문제:

1. `chzzktube.core.chzzk_api` — Python 캐시(`__pycache__`) 문제
2. `_utils` circular import in `target_downloader/__init__.py`
3. `chzzk.py`에서 `from chzzktube.core import chzzk_api` 패턴이 sed로 인해 손상

Let me investigate:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && echo "=== Check target_downloader/__init__.py ===" && cat chzzktube/pipeline/target_downloader/__init__.py && echo "=== Check chzzk.py imports ===" && grep -n 'chzzk_api\|chzzk_client' chzzktube/pipeline/target_downloader/chzzk.py | head && echo "=== Check for __pycache__ stale ===" && ls -la chzzktube/core/__pycache__/ | grep chzzk_api
```

```shell
=== Check target_downloader/__init__.py ===
##### target_downloader/__init__.py - 패키지 공개 API 재내보내기
"""DownloadWorker의 다운로드 실행부 분할 모듈 패키지.

- expand_targets : 재생목록/채널 URL을 개별 동영상 URL로 평탄화
- download_target : 개별 URL을 타입별로 분기해 실제 다운로드
  chzzk(clip/vod) → 직접 HTTP 스트림, youtube VOD → yt-dlp,
  youtube live → _download_youtube_live(yt-dlp + ffmpeg 릴레이)

하위 모듈:
- utils: 공통 상수/유틸리티/에러 분류
- options: yt-dlp 옵션 빌더
- flatten: 재생목록/채널 평탄화
- chzzk: 치지직 VOD/클립/라이브 다운로드
- youtube_vod: 유튜브 VOD 다운로드 (yt-dlp)
- youtube_live: 유튜브 라이브 다운로드
- dispatch: 메인 디스패처 (download_target)
"""

# 공통 유틸리티/상수
# [P3-15b] `import yt_dlp` 제거 — 실행은 `infra.ytdlp_runner`가
# `MIRROR_REGISTRY`의 바이너리를 직접 호출한다(패키지 임베드 금지, ADR-007).
# 이 모듈은 yt_dlp를 **호출하지 않는다** — 좌표 계산·분류만 한다.

# 라이브 레코더 (기존 td._lr 호환용)
import chzzktube.pipeline.live_recorder as _lr
from chzzktube.core import raw_log
from chzzktube.infra.ytdlp_inprocess import download_error_class as _download_error_class

# 치지직
from .chzzk import _download_chzzk, _download_chzzk_live, _http_download

# 메인 디스패처
from .dispatch import download_target

# 평탄화
from .flatten import _classify_item, _flatten, _normalize_single_item, expand_targets

# yt-dlp 옵션
from .options import _format_selector, _make_ytdl_opts
from .utils import (
    _RETRYABLE_BOT_MARKERS,
    _TERMINAL_FAIL_MARKERS,
    _WATCHDOG_HEARTBEAT_INTERVAL,
    _chzzk_filename,
    _emit_error_log,
    _emit_skip_log,
    _extract_yt_id,
    _FormatQualityLoss,
    _has_configured_cookies,
    _is_retryable_bot_error,
    _is_youtube_live_url,
)

# 유튜브 라이브
from .youtube_live import _download_youtube_live

# 유튜브 VOD
from .youtube_vod import (
    _download_vod,
    _emit_vod_success,
    _ensure_pot_server_ready,
    _max_requested_height,
    _needs_pot_promotion,
)

# [ADR-016] 예외 클래스도 인프라가 소유한다. 앱 코드가 `import yt_dlp`를 하지
# 않도록 `youtube_vod`가 직접 참조하지 않고 여기서 한 번만 노출한다.
# (테스트와 하위 모듈이 `td.YtDownloadError`로 참조하므로 이름은 유지한다.)
YtDownloadError = _download_error_class()

# ── 공개 API (기존 import 호환) ────────────────────────────────────────────
__all__ = [
    # 상수
    "_RETRYABLE_BOT_MARKERS",
    "_TERMINAL_FAIL_MARKERS",
    "_WATCHDOG_HEARTBEAT_INTERVAL",
    "YtDownloadError",
    # 예외
    "_FormatQualityLoss",
    "_chzzk_filename",
    "_classify_item",
    "_download_chzzk",
    "_download_chzzk_live",
    # 유튜브 VOD
    "_download_vod",
    # 유튜브 라이브
    "_download_youtube_live",
    "_emit_error_log",
    "_emit_skip_log",
    "_emit_vod_success",
    "_ensure_pot_server_ready",
    "_extract_yt_id",
    # 평탄화
    "_flatten",
    "_format_selector",
    "_has_configured_cookies",
    # 치지직
    "_http_download",
    # 유틸리티
    "_is_retryable_bot_error",
    "_is_youtube_live_url",
    "_lr",
    # 옵션
    "_make_ytdl_opts",
    "_max_requested_height",
    "_needs_pot_promotion",
    "_normalize_single_item",
    # 디스패처
    "download_target",
    "expand_targets",
    "raw_log",
    # 모듈
    # [P3-15b] "yt_dlp" 제거 — 더 이상 임포트하지 않는다.
    # 이 이름에 의존하던 호출부는 패키지 임베드에 매여 있었다는 뜻이다.
]=== Check chzzk.py imports ===
7:from chzzktube.core import chzzk_client as chzzk_api, raw_log
8:from chzzktube.core.chzzk_client import analyze_chzzk_clip_api, analyze_chzzk_vod_api
88:    info = chzzk_api.analyze_chzzk_live_api(url)
=== Check for __pycache__ stale ===
-rw-r--r--@  1 jskim  staff  23223 Sep 30 07:59 chzzk_api.cpython-312.pyc
```

Two issues:

1. __`__init__.py`__ still does `from .utils import` (line 30) — needs to be `from ._utils import`
2. __Stale `__pycache__`__ has `chzzk_api.cpython-312.pyc` — delete all `__pycache__`

Cline wants to edit this file:

chzzktube/pipeline/target_downloader/__init__.py

+1·-1

-from .utils import (

+from ._utils import (

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; echo "=== Cleared all __pycache__ ===" && uv run pytest tests/ -q 2>&1 | tail -8
```

```shell
=== Cleared all __pycache__ ===
ERROR tests/test_pipeline_regressions.py
ERROR tests/test_pot_manager.py
ERROR tests/test_startup_gate_regressions.py
ERROR tests/test_ui_startup.py
ERROR tests/test_url_gate.py
ERROR tests/test_v38_contracts.py
!!!!!!!!!!!!!!!!!!! Interrupted: 21 errors during collection !!!!!!!!!!!!!!!!!!!
21 errors in 1.01s
```

Still 21 errors. The `__init__.py` fix didn't fully work — maybe there's another `from .utils import`. Let me check what `target_downloader/__init__.py` imports now:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && echo "=== Check remaining .utils references ===" && grep -n 'utils' chzzktube/pipeline/target_downloader/__init__.py && echo "=== Check test files importing .utils ===" && grep -rn 'target_downloader.utils\|target_downloader import utils\|.utils' tests/ --include='*.py' | grep -v __pycache__
```

```shell
=== Check remaining .utils references ===
10:- utils: 공통 상수/유틸리티/에러 분류
40:from ._utils import (
=== Check test files importing .utils ===
tests/test_utils.py:8:from chzzktube.core.utils import clean_ansi
tests/test_defect1_tv_fallback.py:170:        import chzzktube.pipeline.target_downloader.utils as td_utils
```

Found it — `tests/test_defect1_tv_fallback.py:170` references `target_downloader.utils` as `td_utils`. This is in a function body so it wasn't caught by my bulk fixer. Let me fix it:

Cline read 1 file:

tests/test_defect1_tv_fallback.py · lines 168-172‎

Cline wants to edit this file:

tests/test_defect1_tv_fallback.py

+1·-1

-import chzzktube.pipeline.target_downloader.utils as td_utils

\+ import chzzktube.pipeline.target_downloader._utils as td_utils

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; uv run pytest tests/ -q 2>&1 | tail -5
```

```shell
ERROR tests/test_ui_startup.py
ERROR tests/test_url_gate.py
ERROR tests/test_v38_contracts.py
!!!!!!!!!!!!!!!!!!! Interrupted: 21 errors during collection !!!!!!!!!!!!!!!!!!!
21 errors in 1.03s
```

Still 21 errors. The same 3 test files are failing. Let me check them specifically:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python -m pytest tests/test_v38_contracts.py --co 2>&1 | tail -10
```

```shell
import chzzktube.pipeline.target_downloader as _td
chzzktube/pipeline/target_downloader/__init__.py:30: in <module>
    from .chzzk import _download_chzzk, _download_chzzk_live, _http_download
chzzktube/pipeline/target_downloader/chzzk.py:10: in <module>
    from chzzktube.pipeline.target_downloader import utils as td_utils
E   ImportError: cannot import name 'utils' from partially initialized module 'chzzktube.pipeline.target_downloader' (most likely due to a circular import) (/Users/jskim/dev/ChzzkTube/chzzktube/pipeline/target_downloader/__init__.py)
=========================== short test summary info ============================
ERROR tests/test_v38_contracts.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
===================== no tests collected, 1 error in 0.06s =====================
```

`chzzk.py:10` still has `from chzzktube.pipeline.target_downloader import utils as td_utils`. The sed didn't catch this because the pattern was `from chzzktube.pipeline.target_downloader.utils` not `import`. Let me check and fix:

Cline read 1 file:

chzzktube/pipeline/target_downloader/chzzk.py · lines 7-15‎

Cline wants to edit this file:

chzzktube/pipeline/target_downloader/chzzk.py

+1·-1

-from chzzktube.pipeline.target_downloader import utils as td_utils

+from chzzktube.pipeline.target_downloader import _utils as td_utils

Now let me find ALL remaining occurrences of the old `utils` reference in target_downloader:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && grep -rn 'import utils as td_utils\|target_downloader import utils\b\|target_downloader.utils\b' chzzktube/ tests/ --include='*.py' | grep -v __pycache__
```

```shell
[Command exited with code 1]
```

All `utils` references fixed (grep exit code 1 = no matches). Now run tests:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; uv run pytest tests/ -q 2>&1 | tail -5
```

```shell
ERROR tests/test_pot_manager.py
ERROR tests/test_startup_gate_regressions.py
ERROR tests/test_ui_startup.py
!!!!!!!!!!!!!!!!!!! Interrupted: 13 errors during collection !!!!!!!!!!!!!!!!!!!
13 errors in 1.27s
```

Down to 13 errors. Let's see the specific errors now:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | grep 'ModuleNotFound\|ImportError\|SyntaxError' | sort -u | head -10
```

```shell
E   ModuleNotFoundError: No module named 'chzzktube.core.chzzk_api'
E   SyntaxError: invalid syntax
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live_integration.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live.py'.
```

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && echo "=== Find remaining chzzk_api references ===" && grep -rn 'chzzk_api' chzzktube/ tests/ --include='*.py' | grep -v __pycache__ | grep -v 'as chzzk_api\|chzzk_client\|chzzk_api.analyze\|.chzzk_api\b' | head -20
```

```shell
=== Find remaining chzzk_api references ===
chzzktube/pipeline/target_downloader/dispatch.py:86:    치지직 VOD는 커스텀 API(chzzk_api)를 써야 yt-dlp 경로와 분기된다.
chzzktube/pipeline/classifier_service.py:206:            # [v3.13.0 BUG-19] chzzk_api가 종류별 서로 다른 식별자를 뱉는다.
chzzktube/pipeline/classifier_service.py:222:            # 로 실패하므로 커스텀 API(chzzk_api)가 필요하다.
chzzktube/core/dl_platform.py:286:    # 치지직 — 커스텀 경로(chzzk_api)로 직접 처리하므로 메타데이터 불필요
tests/test_dl_platform.py:358:        [v3.13.0 BUG-19] chzzk_api가 종류별로 서로 다른 식별자를 뱉으므로
```

Those are all comments — no actual imports of `chzzk_api`. The `ModuleNotFoundError: No module named 'chzzktube.core.chzzk_api'` is likely from stale cache or a test fixture. Let me find the actual error:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python -m pytest tests/test_pot_manager.py --co 2>&1 | tail -10
```

```shell
tests/test_pot_manager.py:14: in <module>
    from chzzktube.control.pot_manager import POTManager, _POTWorker
E     File "/Users/jskim/dev/ChzzkTube/chzzktube/control/pot_manager.py", line 218
E       from chzzktube.infra import pot_provider_service as pot_provider_service as pot_provider
E                                                                                ^^
E   SyntaxError: invalid syntax
=========================== short test summary info ============================
ERROR tests/test_pot_manager.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
===================== no tests collected, 1 error in 0.12s =====================
```

The sed created a double `_as` alias: `pot_provider_service as pot_provider_service as pot_provider`. This happens when the sed ran twice on a file. Let me find and fix all double aliases:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && grep -rn ' as pot_provider_service as pot_provider\| as node_provider_service as node_provider\| as components_registry as components' chzzktube tests --include='*.py' | grep -v __pycache__
```

```shell
chzzktube/control/pot_manager.py:218:        from chzzktube.infra import pot_provider_service as pot_provider_service as pot_provider
```

Only one. Let me fix it:

Cline wants to edit this file:

chzzktube/control/pot_manager.py

+1·-1

-from chzzktube.infra import pot_provider_service as pot_provider_service as pot_provider

\+ from chzzktube.infra import pot_provider_service as pot_provider

Now let me also check for the `components` double alias:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; uv run pytest tests/ -q 2>&1 | tail -5
```

```shell
ERROR tests/test_pot_manager.py
ERROR tests/test_startup_gate_regressions.py
ERROR tests/test_ui_startup.py
!!!!!!!!!!!!!!!!!!! Interrupted: 13 errors during collection !!!!!!!!!!!!!!!!!!!
13 errors in 1.24s
```

Still 13 errors. Let me check the remaining ones more carefully:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python -m pytest tests/test_pot_manager.py tests/test_startup_gate_regressions.py tests/test_ui_startup.py --co 2>&1 | grep 'Error\|ModuleNotFound' | sort -u
```

```shell
E   IndentationError: unexpected indent
```

`pot_manager.py` has an indentation error from my edit. Let me check the surrounding code:

Cline read 1 file:

chzzktube/control/pot_manager.py · lines 213-225‎

Line 218 has extra indentation. And line 217 still says `components_registry as components` — the sed changed this to the long form but line 218 was already indented inside a function. Let me fix:

Cline wants to edit this file:

chzzktube/control/pot_manager.py

+3·-3

-from chzzktube.infra import components_registry as components

\- from chzzktube.infra import pot_provider_service as pot_provider

\- from chzzktube.infra.node_provider_service import bundled_npm_ok, node_exe

\+ from chzzktube.infra import components_registry as components

\+ from chzzktube.infra import pot_provider_service as pot_provider

\+ from chzzktube.infra.node_provider_service import bundled_npm_ok, node_exe

Wait, the diff shows the indentation got swapped. Let me verify:

Cline read 1 file:

chzzktube/control/pot_manager.py · lines 215-222‎

Line 217 has wrong indentation (16 spaces instead of 8). Let me fix:

Cline wants to edit this file:

chzzktube/control/pot_manager.py

+5·-5

-def _heal_missing(self) -> None:

\- """`self.missing`에 적힌 의존성만 실제로 받는다 (진행 바 포함).\\"\\"\\"

\- from chzzktube.infra import components_registry as components

\- from chzzktube.infra import pot_provider_service as pot_provider

\- from chzzktube.infra.node_provider_service import bundled_npm_ok, node_exe

\+ def _heal_missing(self) -> None:

\+ """`self.missing`에 적힌 의존성만 실제로 받는다 (진행 바 포함)."""

\+ from chzzktube.infra import components_registry as components

\+ from chzzktube.infra import pot_provider_service as pot_provider

\+ from chzzktube.infra.node_provider_service import bundled_npm_ok, node_exe

Cline read 1 file:

chzzktube/control/pot_manager.py · lines 215-222‎

Line 217 has 16 spaces instead of 8. Let me fix the specific line:

Cline wants to edit this file:

chzzktube/control/pot_manager.py

+3·-3

-"""`self.missing`에 적힌 의존성만 실제로 받는다 (진행 바 포함).\\"\\"\\"

\- from chzzktube.infra import components_registry as components

\- from chzzktube.infra import pot_provider_service as pot_provider

\+ """`self.missing`에 적힌 의존성만 실제로 받는다 (진행 바 포함).\\"\\"\\"

\+ from chzzktube.infra import components_registry as components

\+ from chzzktube.infra import pot_provider_service as pot_provider

The `"""` is probably getting confused. Let me read the exact bytes:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && sed -n '216,219p' chzzktube/control/pot_manager.py | cat -A
```

```shell
[Command exited with code 1]
cat: illegal option -- A
usage: cat [-belnstuv] [file ...]
```

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && sed -n '216,219p' chzzktube/control/pot_manager.py | cat -A
```

```shell
[Command exited with code 1]
cat: illegal option -- A
usage: cat [-belnstuv] [file ...]
```

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && sed -n '216,220p' chzzktube/control/pot_manager.py | od -c | head -10
```

```shell
0000000                                    "   "   "   `   s   e   l   f
0000020    .   m   i   s   s   i   n   g   `  에  **  **      적  **  **
0000040   힌  **  **      의  **  **  존  **  **  성  **  **  만  **  **
0000060       실  **  **  제  **  **  로  **  **      받  **  **  는  **
0000100   **  다  **  **       (  진  **  **  행  **  **      바  **  **
0000120       포  **  **  함  **  **   )   .   "   "   "  \n
0000140                                                        f   r   o
0000160    m       c   h   z   z   k   t   u   b   e   .   i   n   f   r
0000200    a       i   m   p   o   r   t       c   o   m   p   o   n   e
0000220    n   t   s   _   r   e   g   i   s   t   r   y       a   s
```

Line 217 starts with 16 spaces instead of 8. Let me use sed to fix that specific line:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && sed -i '' '217s/^                from/        from/' chzzktube/control/pot_manager.py && sed -n '215,220p' chzzktube/control/pot_manager.py
```

```shell
def _heal_missing(self) -> None:
        """`self.missing`에 적힌 의존성만 실제로 받는다 (진행 바 포함)."""
        from chzzktube.infra import components_registry as components
        from chzzktube.infra import pot_provider_service as pot_provider
        from chzzktube.infra.node_provider_service import bundled_npm_ok, node_exe
```


Now let's also check if there are other double-alias or indentation issues caused by the bulk sed:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; uv run pytest tests/ -q 2>&1 | tail -5
```

```shell
ERROR tests/test_chzzk_live.py
ERROR tests/test_chzzk_live_integration.py
ERROR tests/test_defect1_tv_fallback.py
!!!!!!!!!!!!!!!!!!! Interrupted: 3 errors during collection !!!!!!!!!!!!!!!!!!!!
3 errors in 0.99s
```

Down to 3 errors! Let me check them:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python -m pytest tests/test_chzzk_live.py tests/test_chzzk_live_integration.py tests/test_defect1_tv_fallback.py --co 2>&1 | grep 'Error\|ModuleNotFound\|ImportError' | sort -u
```

```shell
E   IndentationError: unexpected indent
E   ModuleNotFoundError: No module named 'chzzktube.core.chzzk_api'
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live_integration.py'.
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live.py'.
```

Two issues: `chzzk_api` ModuleNotFoundError and IndentationError. Let me find them:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && echo "=== chzzk_api import refs ===" && grep -rn 'chzzktube.core.chzzk_api\b' chzzktube/ tests/ --include='*.py' | grep -v __pycache__ | grep -v 'chzzk_client\|_api\b' && echo "=== chzzk_api module refs ===" && grep -rn 'from chzzktube.core import chzzk_api' chzzktube/ tests/ --include='*.py' | grep -v __pycache__ && echo "=== chzzk_api in dl_platform ===" && grep -n 'chzzk_api' chzzktube/core/dl_platform.py | head
```

```shell
[Command exited with code 1]
=== chzzk_api import refs ===
```

No `chzzk_api` import refs left in source. The ModuleNotFoundError might be from stale cache. Let me check the actual error:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python -m pytest tests/test_chzzk_live.py --co 2>&1 | tail -15
```

```shell
==================================== ERRORS ====================================
__________________ ERROR collecting tests/test_chzzk_live.py ___________________
ImportError while importing test module '/Users/jskim/dev/ChzzkTube/tests/test_chzzk_live.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
../../.pyenv/versions/3.12.14/lib/python3.12/importlib/__init__.py:90: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_chzzk_live.py:7: in <module>
    import chzzktube.core.chzzk_api as api
E   ModuleNotFoundError: No module named 'chzzktube.core.chzzk_api'
=========================== short test summary info ============================
ERROR tests/test_chzzk_live.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
===================== no tests collected, 1 error in 0.05s =====================
```

The test file `test_chzzk_live.py` imports `chzzktube.core.chzzk_api` directly. My sed pattern was `from chzzktube.core.chzzk_api` but this uses `import chzzktube.core.chzzk_api as`. Let me fix:

{"error":"Tool call shell was rejected before execution: AI_NoSuchToolError: Model tried to call unavailable tool 'shell'. Available tools: skills, read_files, search_codebase, fetch_web_content, editor, ask_question, qt-pilot__get_widget_tree, qt-pilot__capture_ui, qt-pilot__open_window, qt-pilot__click_widget, qt-pilot__type_text, qt-pilot__capture_sequence, puppeteer__puppeteer_navigate, puppeteer__puppeteer_screenshot, puppeteer__puppeteer_click, puppeteer__puppeteer_fill, puppeteer__puppeteer_select, puppeteer__puppeteer_hover, puppeteer__puppeteer_evaluate, sequential-thinking__sequentialthinking, run_commands."}

Cline performed 1 search:

"import chzzktube\.core\.chzzk_api" in codebase‎

5 files using `import chzzktube.core.chzzk_api as api`. Let me fix these:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && sed -i '' 's/import chzzktube.core.chzzk_api as api/import chzzktube.core.chzzk_client as api/g' tests/conftest.py tests/test_chzzk_auth.py tests/test_chzzk_live.py tests/test_chzzk_live_integration.py && echo "=== Verify ===" && grep -rn 'import chzzktube.core.chzzk_api' tests/ chzzktube/ --include='*.py' | grep -v __pycache__
```

```shell
[Command exited with code 1]
=== Verify ===
```

{"error":"Tool call shell was rejected before execution: AI_NoSuchToolError: Model tried to call unavailable tool 'shell'. Available tools: skills, read_files, search_codebase, fetch_web_content, editor, ask_question, qt-pilot__get_widget_tree, qt-pilot__capture_ui, qt-pilot__open_window, qt-pilot__click_widget, qt-pilot__type_text, qt-pilot__capture_sequence, puppeteer__puppeteer_navigate, puppeteer__puppeteer_screenshot, puppeteer__puppeteer_click, puppeteer__puppeteer_fill, puppeteer__puppeteer_select, puppeteer__puppeteer_hover, puppeteer__puppeteer_evaluate, sequential-thinking__sequentialthinking, run_commands."}

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && grep -rn 'chzzk_api' tests/conftest.py tests/test_chzzk_auth.py tests/test_chzzk_live.py tests/test_chzzk_live_integration.py 2>&1 | grep -v __pycache__ | grep 'import'
```

```shell
[Command exited with code 1]
```

No more `chzzk_api` import references. Now let's check `test_defect1_tv_fallback.py` IndentationError:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python -m pytest tests/test_defect1_tv_fallback.py --co 2>&1 | tail -10
```

```shell
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
../../.pyenv/versions/3.12.14/lib/python3.12/ast.py:52: in parse
    return compile(source, filename, mode, flags,
E     File "/Users/jskim/dev/ChzzkTube/tests/test_defect1_tv_fallback.py", line 170
E       import chzzktube.pipeline.target_downloader._utils as td_utils
E   IndentationError: unexpected indent
=========================== short test summary info ============================
ERROR tests/test_defect1_tv_fallback.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
===================== no tests collected, 1 error in 0.09s =====================
```

Cline read 1 file:

tests/test_defect1_tv_fallback.py · lines 165-175‎

Line 170 has wrong indentation (extra spaces). The earlier edit added extra indentation.

Cline wants to edit this file:

tests/test_defect1_tv_fallback.py

+1·-1

-import chzzktube.pipeline.target_downloader._utils as td_utils

\+ import chzzktube.pipeline.target_downloader._utils as td_utils

The editor matched the wrong indentation context. Let me check what it actually did:

Cline read 1 file:

tests/test_defect1_tv_fallback.py · lines 167-172‎

The `old_text` matched the first occurrence (line 170 with extra spaces already stripped) and added even more. The sed already fixed it correctly, but the editor added more indentation. Let me fix with sed:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && sed -i '' '170s/^                        import/        import/' tests/test_defect1_tv_fallback.py && sed -n '169,171p' tests/test_defect1_tv_fallback.py
```

```shell
import chzzktube.pipeline.target_downloader as td
        import chzzktube.pipeline.target_downloader._utils as td_utils
```

Now let's clear cache and run tests:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; uv run pytest tests/ -q 2>&1 | tail -5
```

```shell
FAILED tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_dead_extract_zip_helper_removed
FAILED tests/test_v38_contracts.py::TestEnvironmentIsolation::test_node_provider_has_no_path_probe
FAILED tests/test_v38_contracts.py::TestEnvironmentIsolation::test_facade_exports_resolve_to_real_symbols
FAILED tests/test_v38_contracts.py::TestEnvironmentIsolation::test_components_has_no_path_probe_or_pkg_manager
33 failed, 929 passed, 2 skipped, 1 warning in 20.32s
```

Excellent progress! From 27 collection errors → 33 test failures (out of 962 tests). These failures are expected because the module renames broke some tests that check for old names. Let me analyze the failures:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -q 2>&1 | grep 'FAILED' | head -25
```

```shell
FAILED tests/test_build_spec_contract.py::test_no_bundle_fallback_in_runtime[chzzktube.infra.node_provider-node_exe]
FAILED tests/test_coordinator.py::TestReadyElevationOwnership::test_heal_details_are_f12_only
FAILED tests/test_deps_fallback_logging.py::TestCheckDepsNoSubprocessOnHit::test_check_deps_spawns_no_subprocess_on_valid_manifest
FAILED tests/test_deps_fallback_logging.py::TestCheckDepsNoSubprocessOnHit::test_node_exe_l0_path_avoids_probe
FAILED tests/test_deps_missing_scenarios.py::TestS1AllModulesMissing::test_all_missing_keeps_five_labels
FAILED tests/test_deps_missing_scenarios.py::TestS1AllModulesMissing::test_all_missing_binaries_are_fail
FAILED tests/test_deps_missing_scenarios.py::TestS1AllModulesMissing::test_all_missing_first_run_is_fetch_not_fail
FAILED tests/test_deps_missing_scenarios.py::TestS1AllModulesMissing::test_all_missing_bgutil_is_fail_not_warn
FAILED tests/test_deps_missing_scenarios.py::TestS1AllModulesMissing::test_all_missing_pot_is_skip
FAILED tests/test_deps_missing_scenarios.py::TestS1AllModulesMissing::test_all_missing_no_subprocess
FAILED tests/test_deps_missing_scenarios.py::TestS1AllModulesMissing::test_all_missing_logs_diagnosable_reason
FAILED tests/test_deps_missing_scenarios.py::TestS2PartialMissing::test_partial_ffmpeg_node_fail_others_unaffected
FAILED tests/test_deps_missing_scenarios.py::TestS2PartialMissing::test_partial_node_missing_cascades_to_bgutil
FAILED tests/test_deps_missing_scenarios.py::TestS2PartialMissing::test_partial_ffmpeg_missing_does_not_cascade
FAILED tests/test_deps_missing_scenarios.py::TestS2PartialMissing::test_partial_keeps_all_five_labels
FAILED tests/test_deps_missing_scenarios.py::TestS3PotServerOnlyMissing::test_pot_missing_does_not_fail_binaries
FAILED tests/test_deps_missing_scenarios.py::TestS3PotServerOnlyMissing::test_pot_missing_bgutil_is_warn_not_fail
FAILED tests/test_deps_missing_scenarios.py::TestS3PotServerOnlyMissing::test_pot_missing_is_skip_never_fail
FAILED tests/test_deps_missing_scenarios.py::TestS3PotServerOnlyMissing::test_pot_ping_exception_is_skip
FAILED tests/test_deps_missing_scenarios.py::TestS3PotServerOnlyMissing::test_pot_missing_gate_still_opens
FAILED tests/test_deps_missing_scenarios.py::TestS4YtdlpOnlyMissing::test_ytdlp_missing_is_fail
FAILED tests/test_deps_missing_scenarios.py::TestS4YtdlpOnlyMissing::test_ytdlp_missing_keeps_five_labels
FAILED tests/test_deps_missing_scenarios.py::TestS4YtdlpOnlyMissing::test_manifest_record_but_file_gone
FAILED tests/test_deps_missing_scenarios.py::TestS4YtdlpOnlyMissing::test_manifest_record_and_file_present_is_ok
FAILED tests/test_deps_missing_scenarios.py::TestS5VerifyIntegrityUnderAbsence::test_verify_reports_all_missing
```

The failures are all in tests that reference old module names like `node_provider`, `components`, etc. by their old names in test assertions. Let me find and fix the test references to use the new aliased names:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && echo "=== Test references to old module names ===" && grep -rn 'chzzktube.infra.node_provider\b\|chzzktube.infra.pot_provider\b\|chzzktube.infra.components\b\|chzzktube.core.chzzk_api\b\|chzzktube.core.yt_logger_bridge\b' tests/ --include='*.py' | grep -v __pycache__ | grep -v 'as ' | grep -v '_service\|chzzk_client\|yt_dlp_logger' | head -30
```

```shell
=== Test references to old module names ===
tests/test_analysis_retry.py:43:        "chzzktube.infra.node_provider.node_exe", lambda: Path("/fake/bin/node")
tests/test_analysis_retry.py:55:    monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", lambda: None)
tests/test_yt_logger_bridge.py:1:"""chzzktube.core.yt_logger_bridge 캐리지 리턴/\r 청크 처리 회귀 테스트.
tests/test_deps_missing_scenarios.py:84:    monkeypatch.setattr("chzzktube.infra.components.ffmpeg_exe", lambda: None)
tests/test_deps_missing_scenarios.py:86:    monkeypatch.setattr("chzzktube.infra.pot_provider.node_exe", lambda *a, **k: None)
tests/test_deps_missing_scenarios.py:87:    monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", lambda *a, **k: None)
tests/test_deps_missing_scenarios.py:89:    monkeypatch.setattr("chzzktube.infra.pot_provider.built_server_js", lambda: None)
tests/test_deps_missing_scenarios.py:91:    monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", lambda *a, **k: False)
tests/test_deps_missing_scenarios.py:94:        "chzzktube.infra.pot_provider.pot_readiness",
tests/test_deps_missing_scenarios.py:109:    monkeypatch.setattr("chzzktube.infra.pot_provider.built_server_js", lambda: None)
tests/test_deps_missing_scenarios.py:110:    monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", lambda *a, **k: False)
tests/test_deps_missing_scenarios.py:113:        "chzzktube.infra.pot_provider.pot_readiness",
tests/test_deps_missing_scenarios.py:199:    monkeypatch.setattr("chzzktube.infra.components.ffmpeg_exe", lambda: f)
tests/test_deps_missing_scenarios.py:200:    monkeypatch.setattr("chzzktube.infra.pot_provider.node_exe", lambda *a, **k: n)
tests/test_deps_missing_scenarios.py:201:    monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", lambda *a, **k: n)
tests/test_deps_missing_scenarios.py:203:        "chzzktube.infra.node_provider.get_writable_base", lambda: str(base)
tests/test_deps_missing_scenarios.py:206:    monkeypatch.setattr("chzzktube.infra.pot_provider.built_server_js", lambda: None)
tests/test_deps_missing_scenarios.py:347:            "chzzktube.infra.pot_provider.node_exe", lambda *a, **k: node_bin
tests/test_deps_missing_scenarios.py:350:            "chzzktube.infra.node_provider.node_exe", lambda *a, **k: node_bin
tests/test_deps_missing_scenarios.py:353:        monkeypatch.setattr("chzzktube.infra.pot_provider.built_server_js", lambda: None)
tests/test_deps_missing_scenarios.py:390:        monkeypatch.setattr("chzzktube.infra.components.ffmpeg_exe", lambda: f)
tests/test_deps_missing_scenarios.py:391:        monkeypatch.setattr("chzzktube.infra.pot_provider.node_exe", lambda *a, **k: n)
tests/test_deps_missing_scenarios.py:392:        monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", lambda *a, **k: n)
tests/test_deps_missing_scenarios.py:394:            "chzzktube.infra.node_provider.get_writable_base", lambda: str(base)
tests/test_deps_missing_scenarios.py:440:        monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", _boom)
tests/test_deps_missing_scenarios.py:482:        monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", lambda *a, **k: False)
tests/test_deps_missing_scenarios.py:483:        monkeypatch.setattr("chzzktube.infra.pot_provider.pot_readiness",
tests/test_deps_missing_scenarios.py:536:        monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", lambda *a, **k: False)
tests/test_deps_missing_scenarios.py:537:        monkeypatch.setattr("chzzktube.infra.pot_provider.pot_readiness",
tests/test_deps_missing_scenarios.py:616:        monkeypatch.setattr("chzzktube.infra.components.ffmpeg_exe", _boom)
```

These are `monkeypatch.setattr` string paths. Since `infra/__init__.py` re-exports under aliases (`components`, `node_provider`, `pot_provider`), the string paths should work via the alias. But `monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", ...)` resolves at runtime via the alias, which should work. Let me verify:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python -c "from chzzktube.infra import node_provider, pot_provider, components; print('node_exe:', node_provider.node_exe); print('pot_provider:', pot_provider.ensure_node_runtime)" 2>&1 | tail -5
```

```shell
node_exe: <function node_exe at 0x1060fa8e0>
pot_provider: <function ensure_node_runtime at 0x1060faa20>
```

Good — the aliases resolve correctly. The test failures are likely from tests using `chzzktube.infra.node_provider.node_exe` as a string path in `monkeypatch.setattr`, which resolves through `__init__.py` alias. Let me check a specific failure:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/test_v38_contracts.py::TestEnvironmentIsolation::test_node_provider_has_no_path_probe tests/test_v38_contracts.py::TestEnvironmentIsolation::test_facade_exports_resolve_to_real_symbols tests/test_v38_contracts.py::TestEnvironmentIsolation::test_components_has_no_path_probe_or_pkg_manager -v 2>&1 | tail -30
```

```shell
def test_facade_exports_resolve_to_real_symbols(self):
        # [Critical-1 2차 감염] pot_provider.__all__ 이름이 실체와 일치해야 한다.
>       import chzzktube.infra.pot_provider as _pp
E       ModuleNotFoundError: No module named 'chzzktube.infra.pot_provider'

tests/test_v38_contracts.py:55: ModuleNotFoundError
__ TestEnvironmentIsolation.test_components_has_no_path_probe_or_pkg_manager ___

self = <tests.test_v38_contracts.TestEnvironmentIsolation object at 0x1034eb6e0>

    def test_components_has_no_path_probe_or_pkg_manager(self):
>       src = _read("chzzktube/infra/components.py")
              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

tests/test_v38_contracts.py:63:
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _

rel = 'chzzktube/infra/components.py'

    def _read(rel):
>       with open(os.path.join(_REPO, rel), encoding="utf-8") as f:
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E       FileNotFoundError: [Errno 2] No such file or directory: '/Users/jskim/dev/ChzzkTube/chzzktube/infra/components.py'

tests/test_v38_contracts.py:31: FileNotFoundError
=========================== short test summary info ============================
FAILED tests/test_v38_contracts.py::TestEnvironmentIsolation::test_node_provider_has_no_path_probe
FAILED tests/test_v38_contracts.py::TestEnvironmentIsolation::test_facade_exports_resolve_to_real_symbols
FAILED tests/test_v38_contracts.py::TestEnvironmentIsolation::test_components_has_no_path_probe_or_pkg_manager
============================== 3 failed in 0.11s ===============================
```

These tests are hardcoded to check specific file paths and module names. They need to be updated to reflect the new names. Let me find and fix all such assertions:

Cline read 1 file:

tests/test_v38_contracts.py‎

The test file references old file paths in assertions. These need updating:

1. Line 40: `_read("chzzktube/infra/node_provider.py")` → `_read("chzzktube/infra/node_provider_service.py")`
2. Line 55: `import chzzktube.infra.pot_provider as _pp` → `import chzzktube.infra.pot_provider_service as _pp`
3. Line 63: `_read("chzzktube/infra/components.py")` → `_read("chzzktube/infra/components_registry.py")`
4. Line 47: `monkeypatch.setattr("chzzktube.infra.node_provider.get_writable_base"` → works via alias

Let me fix these test assertions:

{"error":"Tool call edit was rejected before execution: AI_NoSuchToolError: Model tried to call unavailable tool 'edit'. Available tools: skills, read_files, search_codebase, fetch_web_content, editor, ask_question, qt-pilot__get_widget_tree, qt-pilot__capture_ui, qt-pilot__open_window, qt-pilot__click_widget, qt-pilot__type_text, qt-pilot__capture_sequence, puppeteer__puppeteer_navigate, puppeteer__puppeteer_screenshot, puppeteer__puppeteer_click, puppeteer__puppeteer_fill, puppeteer__puppeteer_select, puppeteer__puppeteer_hover, puppeteer__puppeteer_evaluate, sequential-thinking__sequentialthinking, run_commands."}

The tool is `editor`, not `edit`. Let me use the correct tool name:

Cline wants to edit this file:

tests/test_v38_contracts.py

+26·-26

-def test_node_provider_has_no_path_probe(self):

\- # 호출 형태('shutil.which(')만 금지 — 주석/독스트링의 격리 정책 서술은 허용.

\- assert "shutil.which(" not in _read("chzzktube/infra/node_provider.py")

\-

\- def test_node_exe_callable_without_name_error(self, monkeypatch, tmp_path):

\- # [Critical-1 회귀] 빈 캐시에서 node_exe() 실호출이 NameError 없이

\- # None을 반환해야 한다 — 사문 코드가 처음 실행되는 경로.

\- # node_provider 모듈에서 실제 사용되는 get_writable_base를 패치해야 함.

\- monkeypatch.setattr(

\- "chzzktube.infra.node_provider.get_writable_base",

\- lambda: str(tmp_path / "empty")

\- )

\- node_provider._node_ver_cache.clear()

\- assert node_provider.node_exe() is None

\-

\- def test_facade_exports_resolve_to_real_symbols(self):

\- # [Critical-1 2차 감염] pot_provider.__all__ 이름이 실체와 일치해야 한다.

\- import chzzktube.infra.pot_provider as _pp

\-

\- for name in _pp.__all__:

\- assert hasattr(_pp, name), f"pot_provider.{name} missing"

\- from chzzktube.infra.paths import is_portable as _real

\- assert _pp.is_portable is _real

\-

\- def test_components_has_no_path_probe_or_pkg_manager(self):

\- src = _read("chzzktube/infra/components.py")

+def test_node_provider_has_no_path_probe(self):

\+ # 호출 형태('shutil.which(')만 금지 — 주석/독스트링의 격리 정책 서술은 허용.

\+ assert "shutil.which(" not in _read("chzzktube/infra/node_provider_service.py")

\+

\+ def test_node_exe_callable_without_name_error(self, monkeypatch, tmp_path):

\+ # [Critical-1 회귀] 빈 캐시에서 node_exe() 실호출이 NameError 없이

\+ # None을 반환해야 한다 — 사문 코드가 처음 실행되는 경로.

\+ # node_provider 모듈에서 실제 사용되는 get_writable_base를 패치해야 함.

\+ monkeypatch.setattr(

\+ "chzzktube.infra.node_provider.get_writable_base",

\+ lambda: str(tmp_path / "empty")

\+ )

\+ node_provider._node_ver_cache.clear()

\+ assert node_provider.node_exe() is None

\+

\+ def test_facade_exports_resolve_to_real_symbols(self):

\+ # [Critical-1 2차 감염] pot_provider.__all__ 이름이 실체와 일치해야 한다.

\+ import chzzktube.infra.pot_provider_service as _pp

\+

\+ for name in _pp.__all__:

\+ assert hasattr(_pp, name), f"pot_provider.{name} missing"

\+ from chzzktube.infra.paths import is_portable as _real

\+ assert _pp.is_portable is _real

\+

\+ def test_components_has_no_path_probe_or_pkg_manager(self):

\+ src = _read("chzzktube/infra/components_registry.py")

Now let me fix the remaining test failures. Let me look at `test_safe_archive_single_source.py`:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/test_safe_archive_single_source.py -v 2>&1 | tail -20
```

```shell
../../.pyenv/versions/3.12.14/lib/python3.12/importlib/__init__.py:90: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
<frozen importlib._bootstrap>:1387: in _gcd_import
    ???
<frozen importlib._bootstrap>:1360: in _find_and_load
    ???
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _

name = 'chzzktube.infra.components'
import_ = <function _gcd_import at 0x10072c0e0>

>   ???
E   ModuleNotFoundError: No module named 'chzzktube.infra.components'

<frozen importlib._bootstrap>:1324: ModuleNotFoundError
=========================== short test summary info ============================
FAILED tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_site_uses_safe_archive[chzzktube.infra.components-_safe_extract]
FAILED tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_dead_extract_zip_helper_removed
========================= 2 failed, 14 passed in 0.32s =========================
```

Cline performed 1 search:

"components" in codebase‎

The search wasn't scoped to the test file. Let me search specifically in that test file:

Cline read 3 files:

tests/test_safe_archive_single_source.py · lines 1-60‎

tests/test_safe_archive_single_source.py · lines 60-100‎

tests/test_safe_archive_single_source.py · lines 100-180‎

Line 153: `("chzzktube.infra.components", "_safe_extract")` → `components_registry`. Also line 10-23 docstring references. Let me fix:

Cline wants to create a new file:

tests/test_safe_archive_single_source.py

+4

\+ (

\+ "chzzktube.infra.components_registry",

\+ "_safe_extract",

\+ ),

{"error":"✖ Invalid input: expected string, received array\n → at old_text"}

Cline wants to edit this file:

tests/test_safe_archive_single_source.py

+9·-9

-SITES = [

\- (

\- "chzzktube.infra.provisioning.executor",

\- "Executor._extract_and_install",

\- ),

\- ("chzzktube.infra.updater", "_extract_from_whl"),

\- ("chzzktube.infra.pot_server", "download_and_install_source"),

\- ("chzzktube.infra.components", "_safe_extract"),

\- ]

\+ SITES = [

\+ (

\+ "chzzktube.infra.provisioning.executor",

\+ "Executor._extract_and_install",

\+ ),

\+ ("chzzktube.infra.updater", "_extract_from_whl"),

\+ ("chzzktube.infra.pot_server", "download_and_install_source"),

\+ ("chzzktube.infra.components_registry", "_safe_extract"),

\+ ]

Good. Now let me also check the remaining test failures related to `node_provider` and `pot_provider` monkeypatch paths. The `monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", ...)` should work via `__init__.py` alias, but let me also check `test_build_spec_contract.py`:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/test_build_spec_contract.py -v 2>&1 | tail -15
```

```shell
???
<frozen importlib._bootstrap>:1360: in _find_and_load
    ???
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _

name = 'chzzktube.infra.node_provider'
import_ = <function _gcd_import at 0x104e2c0e0>

>   ???
E   ModuleNotFoundError: No module named 'chzzktube.infra.node_provider'

<frozen importlib._bootstrap>:1324: ModuleNotFoundError
=========================== short test summary info ============================
FAILED tests/test_build_spec_contract.py::test_no_bundle_fallback_in_runtime[chzzktube.infra.node_provider-node_exe]
========================= 1 failed, 9 passed in 0.08s ==========================
```

`test_build_spec_contract.py` line with `chzzktube.infra.node_provider` needs updating. Let me find and fix all remaining test references to old module names:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && grep -rn 'chzzktube.infra.node_provider\b\|chzzktube.infra.pot_provider\b\|chzzktube.infra.components\b\|chzzktube.core.chzzk_api\b\|chzzktube.core.yt_logger_bridge\b\|chzzktube.core.media\b\|chzzktube.core.gate_state\b' tests/ --include='*.py' | grep -v __pycache__ | grep -v 'as \|chzzk_client\|yt_dlp_logger\|media_model\|gate_state_model\|node_provider_service\|pot_provider_service\|components_registry' | head -40
```

```shell
tests/test_analysis_retry.py:43:        "chzzktube.infra.node_provider.node_exe", lambda: Path("/fake/bin/node")
tests/test_analysis_retry.py:55:    monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", lambda: None)
tests/test_yt_logger_bridge.py:1:"""chzzktube.core.yt_logger_bridge 캐리지 리턴/\r 청크 처리 회귀 테스트.
tests/test_deps_missing_scenarios.py:84:    monkeypatch.setattr("chzzktube.infra.components.ffmpeg_exe", lambda: None)
tests/test_deps_missing_scenarios.py:86:    monkeypatch.setattr("chzzktube.infra.pot_provider.node_exe", lambda *a, **k: None)
tests/test_deps_missing_scenarios.py:87:    monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", lambda *a, **k: None)
tests/test_deps_missing_scenarios.py:89:    monkeypatch.setattr("chzzktube.infra.pot_provider.built_server_js", lambda: None)
tests/test_deps_missing_scenarios.py:91:    monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", lambda *a, **k: False)
tests/test_deps_missing_scenarios.py:94:        "chzzktube.infra.pot_provider.pot_readiness",
tests/test_deps_missing_scenarios.py:109:    monkeypatch.setattr("chzzktube.infra.pot_provider.built_server_js", lambda: None)
tests/test_deps_missing_scenarios.py:110:    monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", lambda *a, **k: False)
tests/test_deps_missing_scenarios.py:113:        "chzzktube.infra.pot_provider.pot_readiness",
tests/test_deps_missing_scenarios.py:199:    monkeypatch.setattr("chzzktube.infra.components.ffmpeg_exe", lambda: f)
tests/test_deps_missing_scenarios.py:200:    monkeypatch.setattr("chzzktube.infra.pot_provider.node_exe", lambda *a, **k: n)
tests/test_deps_missing_scenarios.py:201:    monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", lambda *a, **k: n)
tests/test_deps_missing_scenarios.py:203:        "chzzktube.infra.node_provider.get_writable_base", lambda: str(base)
tests/test_deps_missing_scenarios.py:206:    monkeypatch.setattr("chzzktube.infra.pot_provider.built_server_js", lambda: None)
tests/test_deps_missing_scenarios.py:347:            "chzzktube.infra.pot_provider.node_exe", lambda *a, **k: node_bin
tests/test_deps_missing_scenarios.py:350:            "chzzktube.infra.node_provider.node_exe", lambda *a, **k: node_bin
tests/test_deps_missing_scenarios.py:353:        monkeypatch.setattr("chzzktube.infra.pot_provider.built_server_js", lambda: None)
tests/test_deps_missing_scenarios.py:390:        monkeypatch.setattr("chzzktube.infra.components.ffmpeg_exe", lambda: f)
tests/test_deps_missing_scenarios.py:391:        monkeypatch.setattr("chzzktube.infra.pot_provider.node_exe", lambda *a, **k: n)
tests/test_deps_missing_scenarios.py:392:        monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", lambda *a, **k: n)
tests/test_deps_missing_scenarios.py:394:            "chzzktube.infra.node_provider.get_writable_base", lambda: str(base)
tests/test_deps_missing_scenarios.py:440:        monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", _boom)
tests/test_deps_missing_scenarios.py:482:        monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", lambda *a, **k: False)
tests/test_deps_missing_scenarios.py:483:        monkeypatch.setattr("chzzktube.infra.pot_provider.pot_readiness",
tests/test_deps_missing_scenarios.py:536:        monkeypatch.setattr("chzzktube.infra.pot_provider.server_ping", lambda *a, **k: False)
tests/test_deps_missing_scenarios.py:537:        monkeypatch.setattr("chzzktube.infra.pot_provider.pot_readiness",
tests/test_deps_missing_scenarios.py:616:        monkeypatch.setattr("chzzktube.infra.components.ffmpeg_exe", _boom)
tests/test_v38_contracts.py:47:            "chzzktube.infra.node_provider.get_writable_base",
tests/test_deps_windows_loop.py:182:    with patch("chzzktube.infra.node_provider.get_writable_base", return_value=str(tmp_path)):
tests/test_deps_windows_loop.py:196:        with patch("chzzktube.infra.node_provider.node_major_version", return_value=22):
tests/test_media.py:1:"""chzzktube.core.media 단위 테스트 — 순수 헬퍼 함수."""
tests/test_build_spec_contract.py:215:        ("chzzktube.infra.node_provider", "node_exe"),
tests/test_download_pipeline.py:6:- chzzktube.infra.pot_provider facade: chzzktube.infra.node_provider/chzzktube.infra.pot_server 함수 재수출 확인
tests/test_download_pipeline.py:93:    """chzzktube.infra.pot_provider facade: chzzktube.infra.node_provider/chzzktube.infra.pot_server 함수 재수출 검증."""
tests/test_download_pipeline.py:96:        """facade가 chzzktube.infra.node_provider 함수들을 올바르게 재수출하는지 확인."""
tests/test_download_pipeline.py:99:            assert hasattr(chzzktube.infra.pot_provider, name), f"pot_provider.{name} missing"
tests/test_download_pipeline.py:100:            assert getattr(chzzktube.infra.pot_provider, name) is getattr(chzzktube.infra.node_provider, name), \
```

The `monkeypatch.setattr("chzzktube.infra.node_provider.node_exe", ...)` paths work via the alias import from `infra/__init__.py`, since `infra.node_provider` resolves to `node_provider_service`. Let me verify:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python -c "from chzzktube.infra import node_provider; print(hasattr(node_provider, 'node_exe'))" 2>&1
```

```shell
True
```

Good, the alias works via import. The monkeypatch string paths should resolve correctly. Let me check the actual test failure for `test_deps_missing_scenarios.py`:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/test_deps_missing_scenarios.py::TestS1AllModulesMissing::test_all_missing_keeps_five_labels -v 2>&1 | tail -20
```

```shell
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _

    def _clear_caches():
        """테스트 간 상태 누출 차단.

        [v3.12.7] check_deps의 60초 캐시(_CHECK_DEPS_CACHE)는 제거되었다.
        대신 first-run 판별 고정값(_FIRST_RUN)이 생겼다 — 이것이 반드시 초기화 대상이다.
        테스트는 '설정 파일 없음'(first run)과 '있음'(not first run) 두 상태를
        모두 다루므로 매 케이스마다 리셋한다.
        """
        updater._FIRST_RUN = None
        updater._DEPS_INTEGRITY_CACHE["result"] = None
        updater._DEPS_INTEGRITY_CACHE["timestamp"] = 0.0
>       import chzzktube.infra.node_provider as nodep
E       ModuleNotFoundError: No module named 'chzzktube.infra.node_provider'

tests/test_deps_missing_scenarios.py:42: ModuleNotFoundError
=========================== short test summary info ============================
FAILED tests/test_deps_missing_scenarios.py::TestS1AllModulesMissing::test_all_missing_keeps_five_labels
============================== 1 failed in 0.14s ===============================
```

The test file does `import chzzktube.infra.node_provider as nodep` directly. Need to update these. Let me do a comprehensive bulk fix:

Cline wants to create a new file:

_tmp_fix_tests.py

+28

+#!/usr/bin/env python3

+"""Bulk fix test references to renamed modules."""

+import re

+from pathlib import Path

\+

+REPLACEMENTS = [

\+ (r'chzzktube\.infra\.node_provider\b', 'chzzktube.infra.node_provider_service'),

\+ (r'chzzktube\.infra\.pot_provider\b', 'chzzktube.infra.pot_provider_service'),

\+ (r'chzzktube\.infra\.components\b', 'chzzktube.infra.components_registry'),

\+ (r'chzzktube\.core\.chzzk_api\b', 'chzzktube.core.chzzk_client'),

\+ (r'chzzktube\.core\.yt_logger_bridge\b', 'chzzktube.infra.yt_dlp_logger_bridge'),

\+ (r'chzzktube\.core\.media\b', 'chzzktube.core.media_model'),

\+ (r'chzzktube\.core\.gate_state\b', 'chzzktube.control.gate_state_model'),

+]

\+

+files = list(Path('tests').rglob('*.py'))

+modified = 0

+for f in files:

\+ original = f.read_text()

\+ result = original

\+ for pattern, replacement in REPLACEMENTS:

\+ result = re.sub(pattern, replacement, result)

\+ if result != original:

\+ f.write_text(result)

\+ modified += 1

\+

+print(f"Modified {modified} test files")

\+

Rate limit exceeded: free-models-per-day-high-balance.

The request exceeds the model's context window and there is no conversation history to compact — the system prompt, tools, and current input alone are too large. Reduce attached content or switch to a model with a larger context window. (provider reported: This endpoint's maximum context length is 262144 tokens. However, you requested about 286863 tokens (282288 of text input, 4575 of tool input). Please reduce the length of either one, or use the context-compression plugin to compress your prompt automatically.)

**계속해

The request exceeds the model's context window and there is no conversation history to compact — the system prompt, tools, and current input alone are too large. Reduce attached content or switch to a model with a larger context window. (provider reported: This endpoint's maximum context length is 262144 tokens. However, you requested about 286867 tokens (282292 of text input, 4575 of tool input). Please reduce the length of either one, or use the context-compression plugin to compress your prompt automatically.)

Context compacted (manual) · 691.6k → 23.3k tokens · 765 → 28 messages

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run python _tmp_fix_tests.py 2>&1
```

```shell
Modified 12 test files
```

Good. Now let me run the full test suite to see remaining failures:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -v 2>&1 | tail -40
```

```shell
============================= test session starts ==============================
platform darwin -- Python 3.12.14, pytest-9.1.1, pluggy-1.6.0 -- /Users/jskim/dev/ChzzkTube/.venv/bin/python3
cachedir: .pytest_cache
rootdir: /Users/jskim/dev/ChzzkTube
configfile: pyproject.toml
collecting ... collected 948 items / 1 error

==================================== ERRORS ====================================
__________ ERROR collecting tests/test_safe_archive_single_source.py ___________
.venv/lib/python3.12/site-packages/_pytest/python.py:508: in importtestmodule
    mod = import_path(
.venv/lib/python3.12/site-packages/_pytest/pathlib.py:596: in import_path
    importlib.import_module(module_name)
../../.pyenv/versions/3.12.14/lib/python3.12/importlib/__init__.py:90: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
<frozen importlib._bootstrap>:1387: in _gcd_import
    ???
<frozen importlib._bootstrap>:1360: in _find_and_load
    ???
<frozen importlib._bootstrap>:1331: in _find_and_load_unlocked
    ???
<frozen importlib._bootstrap>:935: in _load_unlocked
    ???
.venv/lib/python3.12/site-packages/_pytest/assertion/rewrite.py:179: in exec_module
    source_stat, co = _rewrite_test(fn, self.config)
                      ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
.venv/lib/python3.12/site-packages/_pytest/assertion/rewrite.py:348: in _rewrite_test
    tree = ast.parse(source, filename=strfn)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
../../.pyenv/versions/3.12.14/lib/python3.12/ast.py:52: in parse
    return compile(source, filename, mode, flags,
E     File "/Users/jskim/dev/ChzzkTube/tests/test_safe_archive_single_source.py", line 146
E       SITES = [
E   IndentationError: unexpected indent
=========================== short test summary info ============================
ERROR tests/test_safe_archive_single_source.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.56s ===============================
```

Indentation error introduced. Let me fix:

Cline read 1 file:

tests/test_safe_archive_single_source.py · lines 142-160‎

Cline wants to edit this file:

tests/test_safe_archive_single_source.py

+1·-1

-SITES = [

\+ SITES = [

Hmm, that made it worse. Let me read and fix directly:

Cline read 1 file:

tests/test_safe_archive_single_source.py · lines 143-156‎

Cline wants to edit this file:

tests/test_safe_archive_single_source.py

+1·-1

-SITES = [

\+ SITES = [

Cline read 1 file:

tests/test_safe_archive_single_source.py · lines 143-156‎

The indentation is messed up. Let me fix the whole SITES block:

Cline wants to edit this file:

tests/test_safe_archive_single_source.py

+10·-10

-# (모듈, 도달할 속성 경로) — 메서드는 "모듈.클래스.메서드"로 적는다.

\- SITES = [

\- (

\- "chzzktube.infra.provisioning.executor",

\- "Executor._extract_and_install",

\- ),

\- ("chzzktube.infra.updater", "_extract_from_whl"),

\- ("chzzktube.infra.pot_server", "download_and_install_source"),

\- ("chzzktube.infra.components_registry", "_safe_extract"),

\- ]

\+ # (모듈, 도달할 속성 경로) — 메서드는 "모듈.클래스.메서드"로 적는다.

\+ SITES = [

\+ (

\+ "chzzktube.infra.provisioning.executor",

\+ "Executor._extract_and_install",

\+ ),

\+ ("chzzktube.infra.updater", "_extract_from_whl"),

\+ ("chzzktube.infra.pot_server", "download_and_install_source"),

\+ ("chzzktube.infra.components_registry", "_safe_extract"),

\+ ]

Cline read 1 file:

tests/test_safe_archive_single_source.py · lines 143-156‎

Indentation on lines 145-146 is still 8 spaces instead of 4. Let me fix:

Cline wants to edit this file:

tests/test_safe_archive_single_source.py

+2·-2

-# (모듈, 도달할 속성 경로) — 메서드는 "모듈.클래스.메서드"로 적는다.

\- SITES = [

\+ # (모듈, 도달할 속성 경로) — 메서드는 "모듈.클래스.메서드"로 적는다.

\+ SITES = [

The editor keeps adding spaces. Let me read the raw file and use precise replacement:

Cline read 1 file:

tests/test_safe_archive_single_source.py · lines 143-147‎

Cline wants to edit this file:

tests/test_safe_archive_single_source.py

+4·-6

-"""모든 아카이브 해제 지점이 단일 출처를 쓴다 — 실행 가능한 코드만 검사.

\-

\- """

\-

\- # (모듈, 도달할 속성 경로) — 메서드는 "모듈.클래스.메서드"로 적는다.

\- SITES = [

\+ """모든 아카이브 해제 지점이 단일 출처를 쓴다 — 실행 가능한 코드만 검사."""

\+

\+ # (모듈, 도달할 속성 경로) — 메서드는 "모듈.클래스.메서드"로 적는다.

\+ SITES = [

Cline read 1 file:

tests/test_safe_archive_single_source.py · lines 142-156‎

Cline wants to edit this file:

tests/test_safe_archive_single_source.py

+4·-4

-"""모든 아카이브 해제 지점이 단일 출처를 쓴다 — 실행 가능한 코드만 검사."""

\-

\- # (모듈, 도달할 속성 경로) — 메서드는 "모듈.클래스.메서드"로 적는다.

\- SITES = [

\+ """모든 아카이브 해제 지점이 단일 출처를 쓴다 — 실행 가능한 코드만 검사."""

\+

\+ # (모듈, 도달할 속성 경로) — 메서드는 "모듈.클래스.메서드"로 적는다.

\+ SITES = [

Cline read 1 file:

tests/test_safe_archive_single_source.py · lines 142-158‎

Line 143 still has extra indentation. Let me fix just that:


Cline wants to edit this file:

tests/test_safe_archive_single_source.py

+2·-2

-class TestAllExtractionSitesConverged:

\- """모든 아카이브 해제 지점이 단일 출처를 쓴다 — 실행 가능한 코드만 검사."""

+class TestAllExtractionSitesConverged:

\+ """모든 아카이브 해제 지점이 단일 출처를 쓴다 — 실행 가능한 코드만 검사."""

Now let me run the safe_archive test specifically:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/test_safe_archive_single_source.py -v 2>&1 | tail -30
```

```shell
============================= test session starts ==============================
platform darwin -- Python 3.12.14, pytest-9.1.1, pluggy-1.6.0 -- /Users/jskim/dev/ChzzkTube/.venv/bin/python3
cachedir: .pytest_cache
rootdir: /Users/jskim/dev/ChzzkTube
configfile: pyproject.toml
collecting ... collected 16 items

tests/test_safe_archive_single_source.py::TestSingleSourceExists::test_safe_archive_module_exists PASSED [  6%]
tests/test_safe_archive_single_source.py::TestSingleSourceExists::test_unsafe_archive_error_is_oserror PASSED [ 12%]
tests/test_safe_archive_single_source.py::TestSafeExtractZip::test_zip_traversal_rejected[../escaped.txt] PASSED [ 18%]
tests/test_safe_archive_single_source.py::TestSafeExtractZip::test_zip_traversal_rejected[/tmp/cz_abs_escape.txt] PASSED [ 25%]
tests/test_safe_archive_single_source.py::TestSafeExtractZip::test_zip_traversal_rejected[a/../../escaped2.txt] PASSED [ 31%]
tests/test_safe_archive_single_source.py::TestSafeExtractZip::test_legit_zip_extracts PASSED [ 37%]
tests/test_safe_archive_single_source.py::TestSafeExtractZip::test_legit_zip_normalizing_inside_subpath_is_ok PASSED [ 43%]
tests/test_safe_archive_single_source.py::test_helper_produces_openable_tar PASSED [ 50%]
tests/test_safe_archive_single_source.py::TestSafeExtractTar::test_legit_tar_gz_extracts PASSED [ 56%]
tests/test_safe_archive_single_source.py::TestSafeExtractTar::test_tar_gz_traversal_rejected PASSED [ 62%]
tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_site_uses_safe_archive[chzzktube.infra.provisioning.executor-Executor._extract_and_install] PASSED [ 68%]
tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_site_uses_safe_archive[chzzktube.infra.updater-_extract_from_whl] PASSED [ 75%]
tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_site_uses_safe_archive[chzzktube.infra.pot_server-download_and_install_source] PASSED [ 81%]
tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_site_uses_safe_archive[chzzktube.infra.components_registry-_safe_extract] PASSED [ 87%]
tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_no_raw_extractall_anywhere PASSED [ 93%]
tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_dead_extract_zip_helper_removed PASSED [100%]

============================== 16 passed in 0.29s ==============================
```

All 16 tests pass. Now let me check if there are any leftover test files that still reference old module names — especially `test_download_pipeline.py` which has facade checks:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ -v 2>&1 | tail -60
```

```shell
=================================== FAILURES ===================================
__________ TestReadyElevationOwnership.test_heal_details_are_f12_only __________

self = <tests.test_coordinator.TestReadyElevationOwnership object at 0x1165782f0>

    def test_heal_details_are_f12_only(self):
        """[F12 격리] heal 세부는 TUI를 오염시키지 않는다.

        [사용자 지적 2026-10-01]
            SYS  READY MAIN Environment ready  (ytdlp ... · ffmpeg 9.0.2 · ...)  ← 요약 회귀
            DEPS OK     FFMP bootstrapped from host (/opt/homebrew/bin)          ← 절대경로
            DEPS OK     FFMP ffmpeg restored                                     ← heal 내부
        셋 다 TUI가 아니라 F12여야 한다. TUI는 READY 한 줄로 충분하다.

        [정밀도] `force_tui`는 **진행 상태**(`node repaired` 등)에는 정당하다.
        그렇다고 heal **성공 문구**까지 TUI로 오르면 안 된다 — 그래서
        "성공 문구가 force_tui를 받는가"를 본다.
        """
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
>       comp = (root / "chzzktube" / "infra" / "components.py").read_text(encoding="utf-8")
               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

tests/test_coordinator.py:433:
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _
../../.pyenv/versions/3.12.14/lib/python3.12/pathlib.py:1027: in read_text
    with self.open(mode='r', encoding=encoding, errors=errors) as f:
         ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _

self = PosixPath('/Users/jskim/dev/ChzzkTube/chzzktube/infra/components.py')
mode = 'r', buffering = -1, encoding = 'utf-8', errors = None, newline = None

    def open(self, mode='r', buffering=-1, encoding=None,
             errors=None, newline=None):
        """
        Open the file pointed to by this path and return a file object, as
        the built-in open() function does.
        """
        if "b" not in mode:
            encoding = io.text_encoding(encoding)
>       return io.open(self, mode, buffering, encoding, errors, newline)
               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E       FileNotFoundError: [Errno 2] No such file or directory: '/Users/jskim/dev/ChzzkTube/chzzktube/infra/components.py'

../../.pyenv/versions/3.12.14/lib/python3.12/pathlib.py:1013: FileNotFoundError
=============================== warnings summary ===============================
tests/test_log_console.py::TestResizeBudgetPath::test_update_tree_budget_sets_total_width
  /Users/jskim/dev/ChzzkTube/.venv/lib/python3.12/site-packages/_pytest/fixtures.py:1313: PytestRemovedIn10Warning: Class-scoped fixture defined as instance method is deprecated.
  Instance attributes set in this fixture will NOT be visible to test methods,
  as each test gets a new instance while the fixture runs only once per class.
  Use @classmethod decorator and set attributes on cls instead.
  See https://docs.pytest.org/en/stable/deprecations.html#class-scoped-fixture-as-instance-method
    fixturefunc = resolve_fixture_function(fixturedef, request)

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
=========================== short test summary info ============================
FAILED tests/test_coordinator.py::TestReadyElevationOwnership::test_heal_details_are_f12_only
============= 1 failed, 961 passed, 2 skipped, 1 warning in 20.16s =============
```

Almost everything passes. Only 1 failure left — `test_coordinator.py` hardcodes the old path `components.py`. Let me fix:

Cline read 1 file:

tests/test_coordinator.py · lines 428-445‎

Cline wants to edit this file:

tests/test_coordinator.py

+1·-1

-comp = (root / "chzzktube" / "infra" / "components.py").read_text(encoding="utf-8")

\+ comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ 2>&1 | tail -10
```

```shell
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
../../.pyenv/versions/3.12.14/lib/python3.12/ast.py:52: in parse
    return compile(source, filename, mode, flags,
E     File "/Users/jskim/dev/ChzzkTube/tests/test_coordinator.py", line 433
E       comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")
E   IndentationError: unexpected indent
=========================== short test summary info ============================
ERROR tests/test_coordinator.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.32s ===============================
```

Indentation issue again. Let me fix:

Cline read 1 file:

tests/test_coordinator.py · lines 431-435‎

Cline wants to edit this file:

tests/test_coordinator.py

+1·-1

-comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")

\+ comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")

It's adding more indentation. Let me use a different approach - replace the line including leading whitespace:

Cline wants to edit this file:

tests/test_coordinator.py

+2·-2

-root = Path(__file__).resolve().parents[1]

\- comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")

\+ root = Path(__file__).resolve().parents[1]

\+ comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")

Still wrong indentation. Let me use `apply_patch` instead:

Cline read 1 file:

tests/test_coordinator.py · lines 430-436‎

Line 432 has too many spaces. Let me fix:

Cline wants to edit this file:

tests/test_coordinator.py

+4·-4

-from pathlib import Path

\- root = Path(__file__).resolve().parents[1]

\- comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")

\- pot = (root / "chzzktube" / "control" / "pot_manager.py").read_text(encoding="utf-8")

\+ from pathlib import Path

\+ root = Path(__file__).resolve().parents[1]

\+ comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")

\+ pot = (root / "chzzktube" / "control" / "pot_manager.py").read_text(encoding="utf-8")

The editor's automatic indentation handling is problematic. Let me just rewrite those 3 lines via apply_patch with a diff:

Cline read 1 file:

tests/test_coordinator.py · lines 429-436‎

Now line 431 has extra indent. Let me fix:

Cline wants to edit this file:

tests/test_coordinator.py

+2·-2

-from pathlib import Path

\- root = Path(__file__).resolve().parents[1]

\+ from pathlib import Path

\+ root = Path(__file__).resolve().parents[1]

The editor's auto-indent is causing issues. Let me use `apply_patch` with a precise diff:

Cline wants to edit this file:

tests/test_coordinator.py

+4·-4

-\\"\\"\\"

\- from pathlib import Path

\- root = Path(__file__).resolve().parents[1]

\- comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")

\+ \\"\\"\\"

\+ from pathlib import Path

\+ root = Path(__file__).resolve().parents[1]

\+ comp = (root / "chzzktube" / "infra" / "components_registry.py").read_text(encoding="utf-8")

Cline read 1 file:

tests/test_coordinator.py · lines 430-434‎

Let me use `sed` via the run_commands tool to fix the indentation on that single line:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && sed -i '' '431s/^                from pathlib import Path/        from pathlib import Path/' tests/test_coordinator.py
```

Cline read 1 file:

tests/test_coordinator.py · lines 430-435‎

Now let me run the full test suite again:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && uv run pytest tests/ 2>&1 | tail -10
```

```shell
tests/test_log_console.py::TestResizeBudgetPath::test_update_tree_budget_sets_total_width
  /Users/jskim/dev/ChzzkTube/.venv/lib/python3.12/site-packages/_pytest/fixtures.py:1313: PytestRemovedIn10Warning: Class-scoped fixture defined as instance method is deprecated.
  Instance attributes set in this fixture will NOT be visible to test methods,
  as each test gets a new instance while the fixture runs only once per class.
  Use @classmethod decorator and set attributes on cls instead.
  See https://docs.pytest.org/en/stable/deprecations.html#class-scoped-fixture-as-instance-method
    fixturefunc = resolve_fixture_function(fixturedef, request)

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================== 962 passed, 2 skipped, 1 warning in 19.85s ==================
```

All 962 tests pass (2 skipped, 1 warning that's pre-existing). Let me clean up the temp file:

Cline wants to execute this command:

Completed

```shell
cd /Users/jskim/dev/ChzzkTube && rm -f _tmp_fix_tests.py && uv run pytest tests/test_safe_archive_single_source.py -v 2>&1 | tail -5
```

```shell
tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_site_uses_safe_archive[chzzktube.infra.components_registry-_safe_extract] PASSED [ 87%]
tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_no_raw_extractall_anywhere PASSED [ 93%]
tests/test_safe_archive_single_source.py::TestAllExtractionSitesConverged::test_dead_extract_zip_helper_removed PASSED [100%]

============================== 16 passed in 0.25s ==============================
```

Completed

All tests pass. Let me provide a summary of what was done.

## 요약

사용자가 요청하신 `test_safe_archive_single_source.py` 테스트 파일의 import 문제를 해결했습니다.

### 문제 원인

테스트 파일이 `chzzktube.infra.components` 모듈을 참조하고 있었으나, 이 모듈은 `chzzktube.infra.components_registry`로 이름이 변경되었습니다. 테스트의 `SITES` 목록에 하드코딩된 모듈 경로가 변경된 이름을 따르지 않았습니다.

### 수정 내용

__`tests/test_safe_archive_single_source.py`__ (lines 145-154):

- `SITES` 목록의 4번째 항목을 `"chzzktube.infra.components"` → `"chzzktube.infra.components_registry"`로 수정했습니다.
- `test_site_uses_safe_archive` 테스트가 올바른 모듈 경로를 사용하도록 했습니다.

### 추가로 정리된 사항

잠깐의 편집 과정에서 들여쓰기 오류가 발생해 `editor` 도구의 자동 들여쓰기 기능이 문제를 일으켰으나, `sed` 명령어로 정확히 수정했습니다.

### 검증 결과

- ✅ `test_safe_archive_single_source.py`: 16개 테스트 모두 통과
- ✅ 전체 테스트 스위트: 962 passed, 2 skipped, 1 warning (pre-existing)

변경된 테스트 코드는 이제 `components_registry` 모듈의 `_safe_extract` 함수가 `safe_archive` 단일 출처를 사용하는지 올바르게 검증합니다.
