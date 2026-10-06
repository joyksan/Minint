# 발행점 to_tui 원값 전수표 (V2) — 2026-10-06

> **전신**: `tasks/reports/20261006_LOG_EMISSION_POINT_CENSUS.md` (가시성 판정본).
> 본표는 호출부 리터럴 기준 (`to_tui=` 인자 원값) 4열 목록이다.
> **방법**: `minint/` 전수 스캔 — `raw(`/`raw_log.raw(`/`log_f12_*(`/`emit_*(`/`append_concise_log(`/`log_func(`/`.emit(`/`log_history.log(` 매치행을 괄호 균형 스캔으로 판정 (`tasks` 스크립트 생성, 수작업 아님).
> **범례**: `●` = 해당 열 리터럴. `식` = 동적 표현식 (`show`, `(st == "FAIL")`, `to_tui` 패스스루 등 — none열에 집계).
> 빈칸 = N/A (생성자·릴레이·Qt 시그널·히스토리 직접기록 — `to_tui` 속성 없음).
> `log_f12_*` 호출행은 인자가 없어 none에 집계되나 정의 내부에서 False 고정이므로 실질 F12 전용 (V1 보고서 §1).
> 래퍼 경유(`append_concise_log`→True 강제, `_note` 공식, `_emit` visibility/is_status, `_provision_cb` show)은
> 호출부 리터럴만 본표에 기록하고 변환은 V1 보고서 래퍼 규격 참조.

## 집계 (총 420행)

| false 리터럴 | true 리터럴 | none (인자 없음) | 식 (동적) | N/A (빈칸) |
| :---: | :---: | :---: | :---: | :---: |
| 41 | 49 | 143 | 11 | 176 |

## 전수표

| 발행점(모듈:행) | false | true | none |
| :--- | :---: | :---: | :---: |
| minint/control/controller.py:108 |  |  |  |
| minint/control/controller.py:113 |  |  |  |
| minint/control/controller.py:118 |  |  |  |
| minint/control/controller.py:151 |  |  |  |
| minint/control/controller.py:162 |  |  |  |
| minint/control/controller.py:171 |  |  |  |
| minint/control/controller.py:294 |  |  |  |
| minint/control/event_bridge.py:26 |  |  |  |
| minint/control/event_bridge.py:27 |  |  |  |
| minint/control/integrity_notice.py:49 |  |  | 식 |
| minint/control/integrity_notice.py:102 |  |  |  |
| minint/control/pot_coordinator.py:87 |  |  |  |
| minint/control/pot_coordinator.py:96 | ● |  |  |
| minint/control/pot_coordinator.py:97 |  |  | ● |
| minint/control/pot_coordinator.py:116 |  |  |  |
| minint/control/pot_coordinator.py:195 |  |  | 식 |
| minint/control/pot_coordinator.py:201 | ● |  |  |
| minint/control/pot_coordinator.py:265 |  |  |  |
| minint/control/pot_coordinator.py:270 |  |  |  |
| minint/control/pot_coordinator.py:283 |  |  |  |
| minint/control/pot_coordinator.py:290 |  |  |  |
| minint/control/pot_coordinator.py:306 |  |  |  |
| minint/control/pot_coordinator.py:313 |  |  |  |
| minint/control/pot_coordinator.py:339 |  |  |  |
| minint/control/pot_coordinator.py:359 |  |  |  |
| minint/control/pot_coordinator.py:397 |  |  |  |
| minint/control/pot_coordinator.py:406 |  |  |  |
| minint/control/pot_coordinator.py:411 |  |  |  |
| minint/control/pot_coordinator.py:536 |  |  |  |
| minint/control/pot_coordinator.py:550 |  |  |  |
| minint/control/pot_coordinator.py:618 |  |  |  |
| minint/control/pot_coordinator.py:627 |  |  |  |
| minint/control/pot_coordinator.py:663 |  |  |  |
| minint/control/pot_coordinator.py:667 |  |  |  |
| minint/control/pot_coordinator.py:703 |  |  |  |
| minint/control/pot_coordinator.py:709 |  |  |  |
| minint/control/pot_coordinator.py:717 |  |  |  |
| minint/control/pot_coordinator.py:718 |  |  |  |
| minint/control/startup_coordinator.py:30 |  |  | ● |
| minint/control/startup_coordinator.py:170 |  | ● |  |
| minint/control/startup_coordinator.py:172 |  |  |  |
| minint/control/startup_coordinator.py:183 |  | ● |  |
| minint/control/startup_coordinator.py:288 |  | ● |  |
| minint/control/startup_coordinator.py:290 |  |  |  |
| minint/control/startup_coordinator.py:326 |  |  |  |
| minint/control/startup_coordinator.py:327 |  |  |  |
| minint/control/startup_coordinator.py:335 |  |  |  |
| minint/control/startup_coordinator.py:346 |  |  | 식 |
| minint/control/startup_coordinator.py:348 |  |  |  |
| minint/control/startup_coordinator.py:396 |  |  | ● |
| minint/control/startup_coordinator.py:397 |  |  |  |
| minint/control/startup_coordinator.py:398 |  |  |  |
| minint/control/startup_coordinator.py:404 |  |  |  |
| minint/core/chzzk_client.py:87 | ● |  |  |
| minint/core/chzzk_client.py:147 | ● |  |  |
| minint/core/chzzk_client.py:240 | ● |  |  |
| minint/core/chzzk_client.py:456 | ● |  |  |
| minint/core/chzzk_client.py:480 |  | ● |  |
| minint/core/client_opts.py:29 | ● |  |  |
| minint/core/diagnostics/log_emitter_service.py:673 |  |  |  |
| minint/core/diagnostics/log_event.py:5 |  |  | ● |
| minint/core/diagnostics/progress_bar.py:151 |  |  |  |
| minint/core/diagnostics/progress_bar.py:162 |  |  | 식 |
| minint/core/diagnostics/progress_bar.py:164 |  |  |  |
| minint/core/diagnostics/raw_log_handler.py:4 |  |  | ● |
| minint/core/diagnostics/raw_log_handler.py:7 |  |  | ● |
| minint/core/diagnostics/raw_log_handler.py:97 |  |  |  |
| minint/core/diagnostics/raw_log_handler.py:113 |  |  |  |
| minint/core/diagnostics/raw_log_handler.py:164 |  |  |  |
| minint/core/diagnostics/raw_log_handler.py:259 |  |  |  |
| minint/core/diagnostics/raw_log_handler.py:393 | ● |  |  |
| minint/core/diagnostics/raw_log_handler.py:411 | ● |  |  |
| minint/core/diagnostics/raw_log_handler.py:430 | ● |  |  |
| minint/core/event_bus.py:18 |  |  |  |
| minint/core/event_bus.py:210 |  |  |  |
| minint/core/media.py:675 | ● |  |  |
| minint/core/tool_log.py:105 |  |  | 식 |
| minint/infra/cleaner.py:96 |  |  | ● |
| minint/infra/components_registry.py:562 |  |  | ● |
| minint/infra/components_registry.py:563 |  |  |  |
| minint/infra/components_registry.py:578 |  |  | ● |
| minint/infra/components_registry.py:579 |  |  | ● |
| minint/infra/components_registry.py:600 |  |  | ● |
| minint/infra/components_registry.py:624 |  |  | ● |
| minint/infra/components_registry.py:625 |  |  |  |
| minint/infra/components_registry.py:631 |  |  | ● |
| minint/infra/components_registry.py:643 |  |  |  |
| minint/infra/components_registry.py:665 |  |  | ● |
| minint/infra/components_registry.py:668 |  |  |  |
| minint/infra/components_registry.py:674 |  |  | ● |
| minint/infra/components_registry.py:757 |  |  | ● |
| minint/infra/components_registry.py:764 |  |  | ● |
| minint/infra/dep_fault_signal.py:127 |  |  | ● |
| minint/infra/dep_fault_signal.py:343 |  |  | ● |
| minint/infra/dep_fault_signal.py:356 |  |  | ● |
| minint/infra/dep_fault_signal.py:371 |  |  | ● |
| minint/infra/node_provider_service.py:57 |  |  | ● |
| minint/infra/node_provider_service.py:79 |  |  | ● |
| minint/infra/node_provider_service.py:86 |  |  | ● |
| minint/infra/node_provider_service.py:112 |  |  | ● |
| minint/infra/node_provider_service.py:286 |  |  |  |
| minint/infra/node_provider_service.py:288 |  |  |  |
| minint/infra/node_provider_service.py:293 |  |  |  |
| minint/infra/node_provider_service.py:306 |  |  |  |
| minint/infra/node_provider_service.py:310 |  |  |  |
| minint/infra/node_provider_service.py:312 |  |  |  |
| minint/infra/node_provider_service.py:315 |  |  |  |
| minint/infra/node_provider_service.py:318 |  |  |  |
| minint/infra/node_provider_service.py:329 |  |  |  |
| minint/infra/node_provider_service.py:332 |  |  |  |
| minint/infra/node_provider_service.py:338 |  |  |  |
| minint/infra/po_client.py:56 | ● |  |  |
| minint/infra/po_client.py:92 | ● |  |  |
| minint/infra/pot_server_service.py:171 |  |  |  |
| minint/infra/pot_server_service.py:175 |  |  |  |
| minint/infra/pot_server_service.py:185 |  |  |  |
| minint/infra/pot_server_service.py:276 |  |  |  |
| minint/infra/pot_server_service.py:296 |  |  |  |
| minint/infra/pot_server_service.py:302 |  |  |  |
| minint/infra/pot_server_service.py:314 |  |  |  |
| minint/infra/pot_server_service.py:360 |  |  |  |
| minint/infra/pot_server_service.py:384 |  |  | ● |
| minint/infra/pot_server_service.py:424 |  |  | ● |
| minint/infra/pot_server_service.py:536 |  |  | ● |
| minint/infra/pot_server_service.py:636 |  |  |  |
| minint/infra/provisioning/committer.py:34 |  |  |  |
| minint/infra/provisioning/committer.py:37 |  |  | 식 |
| minint/infra/provisioning/downloader.py:108 |  |  | ● |
| minint/infra/provisioning/downloader.py:150 |  |  | ● |
| minint/infra/provisioning/downloader.py:168 |  |  | ● |
| minint/infra/provisioning/downloader.py:210 |  |  | ● |
| minint/infra/provisioning/downloader.py:222 |  |  | ● |
| minint/infra/provisioning/downloader.py:226 |  |  | ● |
| minint/infra/provisioning/downloader.py:239 |  |  | ● |
| minint/infra/provisioning/executor.py:114 |  |  | ● |
| minint/infra/provisioning/executor.py:272 |  |  | ● |
| minint/infra/provisioning/executor.py:344 |  |  | ● |
| minint/infra/provisioning/executor.py:360 |  |  | ● |
| minint/infra/provisioning/executor.py:390 |  |  | ● |
| minint/infra/provisioning/executor.py:410 |  |  | ● |
| minint/infra/provisioning/executor.py:456 |  |  |  |
| minint/infra/provisioning/executor.py:469 |  | ● |  |
| minint/infra/provisioning/executor.py:488 |  |  |  |
| minint/infra/provisioning/executor.py:505 |  |  | 식 |
| minint/infra/provisioning/executor.py:597 |  |  |  |
| minint/infra/provisioning/executor.py:607 |  | ● |  |
| minint/infra/provisioning/executor.py:625 |  |  | ● |
| minint/infra/provisioning/executor.py:645 |  |  | ● |
| minint/infra/provisioning/executor.py:689 |  |  | ● |
| minint/infra/provisioning/executor.py:698 |  |  | ● |
| minint/infra/provisioning/executor.py:716 |  |  | ● |
| minint/infra/provisioning/executor.py:755 |  |  | ● |
| minint/infra/provisioning/executor.py:767 |  |  | ● |
| minint/infra/provisioning/executor.py:809 |  |  | ● |
| minint/infra/provisioning/installer.py:4 |  |  | ● |
| minint/infra/provisioning/installer.py:129 |  |  | ● |
| minint/infra/provisioning/installer.py:130 |  |  |  |
| minint/infra/provisioning/installer.py:136 |  |  | 식 |
| minint/infra/provisioning/lock.py:75 |  |  | ● |
| minint/infra/provisioning/lock.py:91 |  |  | ● |
| minint/infra/provisioning/manifest.py:442 | ● |  |  |
| minint/infra/provisioning/orchestrator.py:118 |  |  |  |
| minint/infra/provisioning/orchestrator.py:134 | ● |  |  |
| minint/infra/provisioning/orchestrator.py:136 |  |  |  |
| minint/infra/provisioning/planner.py:72 |  |  |  |
| minint/infra/provisioning/planner.py:78 |  |  | 식 |
| minint/infra/provisioning/planner.py:91 |  |  | ● |
| minint/infra/provisioning/planner.py:97 |  |  | ● |
| minint/infra/provisioning/planner.py:106 |  |  | ● |
| minint/infra/provisioning/planner.py:112 |  |  | ● |
| minint/infra/provisioning/planner.py:126 |  |  | ● |
| minint/infra/provisioning/planner.py:141 |  |  | ● |
| minint/infra/provisioning/planner.py:149 |  |  | ● |
| minint/infra/provisioning/planner.py:152 | ● |  |  |
| minint/infra/provisioning/planner.py:153 |  |  | ● |
| minint/infra/provisioning/planner.py:270 |  |  | ● |
| minint/infra/provisioning/planner.py:368 | ● |  |  |
| minint/infra/provisioning/resolver.py:193 | ● |  |  |
| minint/infra/provisioning/verifier.py:78 |  |  | ● |
| minint/infra/provisioning/verifier.py:109 |  |  | ● |
| minint/infra/provisioning/verifier.py:115 |  |  | ● |
| minint/infra/updater.py:149 |  |  | ● |
| minint/infra/updater.py:192 | ● |  |  |
| minint/infra/updater.py:209 | ● |  |  |
| minint/infra/updater.py:219 | ● |  |  |
| minint/infra/updater.py:259 |  |  | ● |
| minint/infra/updater.py:345 |  |  | ● |
| minint/infra/updater.py:349 |  |  | ● |
| minint/infra/updater.py:357 |  |  | ● |
| minint/infra/updater.py:429 |  |  | ● |
| minint/infra/updater.py:432 |  |  | ● |
| minint/infra/updater.py:443 |  |  | ● |
| minint/infra/updater.py:604 |  |  | ● |
| minint/infra/updater.py:638 |  |  | ● |
| minint/infra/updater.py:682 |  |  | ● |
| minint/infra/updater.py:690 |  |  | ● |
| minint/infra/updater.py:698 |  |  | ● |
| minint/infra/updater.py:712 |  |  | ● |
| minint/infra/updater.py:804 |  |  | ● |
| minint/infra/updater.py:817 |  |  | ● |
| minint/infra/updater.py:831 |  |  | ● |
| minint/infra/updater.py:849 |  |  | ● |
| minint/infra/updater.py:898 |  |  | ● |
| minint/infra/updater.py:918 |  |  | ● |
| minint/infra/updater.py:933 |  |  | ● |
| minint/infra/ytdlp/binary.py:88 |  |  | ● |
| minint/infra/ytdlp/binary.py:94 |  |  | ● |
| minint/infra/ytdlp/binary.py:96 |  |  |  |
| minint/infra/ytdlp/binary.py:116 |  |  |  |
| minint/infra/ytdlp/binary.py:118 |  |  | ● |
| minint/infra/ytdlp/binary.py:120 |  |  |  |
| minint/infra/ytdlp/binary.py:123 |  |  | ● |
| minint/infra/ytdlp/binary.py:125 |  |  |  |
| minint/infra/ytdlp/binary.py:202 |  |  | ● |
| minint/infra/ytdlp/binary.py:209 |  |  | ● |
| minint/infra/ytdlp/binary.py:216 |  |  | ● |
| minint/infra/ytdlp/binary.py:232 |  |  |  |
| minint/infra/ytdlp/binary.py:236 |  |  |  |
| minint/infra/ytdlp/binary.py:253 |  |  |  |
| minint/infra/ytdlp/binary.py:275 |  |  |  |
| minint/infra/ytdlp/binary.py:279 |  |  |  |
| minint/infra/ytdlp/binary.py:283 |  |  |  |
| minint/infra/ytdlp/inprocess.py:86 |  |  | ● |
| minint/infra/ytdlp/inprocess.py:169 |  |  | ● |
| minint/infra/ytdlp/inprocess.py:173 |  |  | ● |
| minint/infra/ytdlp/logger_bridge.py:114 |  |  | ● |
| minint/infra/ytdlp/logger_bridge.py:138 |  | ● |  |
| minint/infra/ytdlp/runner_service.py:141 |  |  | ● |
| minint/infra/ytdlp/runner_service.py:154 |  |  | ● |
| minint/infra/ytdlp/runner_service.py:159 |  |  | ● |
| minint/infra/ytdlp/runner_service.py:339 |  |  | ● |
| minint/infra/ytdlp/runner_service.py:379 |  |  | ● |
| minint/infra/ytdlp/runner_service.py:543 |  |  | ● |
| minint/infra/ytdlp/runner_service.py:556 |  |  | ● |
| minint/pipeline/finalizer_handler.py:35 |  | ● |  |
| minint/pipeline/finalizer_handler.py:37 |  |  |  |
| minint/pipeline/finalizer_handler.py:56 |  | ● |  |
| minint/pipeline/finalizer_handler.py:74 |  | ● |  |
| minint/pipeline/finalizer_handler.py:108 |  | ● |  |
| minint/pipeline/finalizer_handler.py:110 |  |  |  |
| minint/pipeline/finalizer_handler.py:122 |  |  |  |
| minint/pipeline/live_recorder_handler.py:122 | ● |  |  |
| minint/pipeline/live_recorder_handler.py:124 |  |  |  |
| minint/pipeline/live_recorder_handler.py:142 |  | ● |  |
| minint/pipeline/live_recorder_handler.py:146 |  | ● |  |
| minint/pipeline/live_recorder_handler.py:150 |  | ● |  |
| minint/pipeline/live_recorder_handler.py:160 |  | ● |  |
| minint/pipeline/live_recorder_handler.py:162 |  |  |  |
| minint/pipeline/live_recorder_handler.py:252 | ● |  |  |
| minint/pipeline/live_recorder_handler.py:274 |  |  | ● |
| minint/pipeline/live_recorder_handler.py:281 | ● |  |  |
| minint/pipeline/live_recorder_handler.py:319 |  | ● |  |
| minint/pipeline/live_recorder_handler.py:321 |  |  |  |
| minint/pipeline/live_recorder_handler.py:349 |  | ● |  |
| minint/pipeline/live_recorder_handler.py:351 |  |  |  |
| minint/pipeline/live_recorder_handler.py:379 | ● |  |  |
| minint/pipeline/progress_emitter_service.py:119 | ● |  |  |
| minint/pipeline/progress_emitter_service.py:149 |  | ● |  |
| minint/pipeline/progress_emitter_service.py:151 |  |  |  |
| minint/pipeline/progress_emitter_service.py:181 |  |  | 식 |
| minint/pipeline/progress_emitter_service.py:183 |  |  |  |
| minint/pipeline/progress_emitter_service.py:215 |  | ● |  |
| minint/pipeline/progress_emitter_service.py:217 |  |  |  |
| minint/pipeline/progress_emitter_service.py:241 |  | ● |  |
| minint/pipeline/progress_emitter_service.py:243 |  |  |  |
| minint/pipeline/progress_emitter_service.py:256 |  | ● |  |
| minint/pipeline/progress_emitter_service.py:264 |  | ● |  |
| minint/pipeline/progress_emitter_service.py:266 |  |  |  |
| minint/pipeline/target_downloader/chzzk.py:47 | ● |  |  |
| minint/pipeline/target_downloader/chzzk.py:74 |  | ● |  |
| minint/pipeline/target_downloader/chzzk.py:75 |  |  |  |
| minint/pipeline/target_downloader/error.py:84 |  | ● |  |
| minint/pipeline/target_downloader/error.py:85 |  |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:63 |  | ● |  |
| minint/pipeline/target_downloader/youtube_vod.py:65 |  |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:125 |  | ● |  |
| minint/pipeline/target_downloader/youtube_vod.py:126 |  |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:157 |  |  | ● |
| minint/pipeline/target_downloader/youtube_vod.py:162 |  | ● |  |
| minint/pipeline/target_downloader/youtube_vod.py:208 |  |  | ● |
| minint/pipeline/target_downloader/youtube_vod.py:212 |  | ● |  |
| minint/pipeline/target_downloader/youtube_vod.py:213 |  |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:220 |  | ● |  |
| minint/pipeline/target_downloader/youtube_vod.py:221 |  |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:229 |  |  | ● |
| minint/pipeline/target_downloader/youtube_vod.py:234 |  |  | ● |
| minint/pipeline/target_downloader/youtube_vod.py:235 |  | ● |  |
| minint/pipeline/target_downloader/youtube_vod.py:236 |  |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:240 |  | ● |  |
| minint/pipeline/target_downloader/youtube_vod.py:241 |  |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:247 |  |  | ● |
| minint/pipeline/target_downloader/youtube_vod.py:250 |  | ● |  |
| minint/pipeline/target_downloader/youtube_vod.py:251 |  |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:255 |  | ● |  |
| minint/pipeline/target_downloader/youtube_vod.py:256 |  |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:319 |  |  | ● |
| minint/pipeline/target_downloader/youtube_vod.py:323 |  |  | ● |
| minint/pipeline/target_downloader/youtube_vod.py:370 | ● |  |  |
| minint/pipeline/target_downloader/youtube_vod.py:371 |  |  |  |
| minint/ui/components/action_bar.py:146 |  |  |  |
| minint/ui/components/action_bar.py:192 |  |  |  |
| minint/ui/components/action_bar.py:221 |  |  |  |
| minint/ui/components/action_bar.py:233 |  |  |  |
| minint/ui/components/action_bar.py:243 |  |  |  |
| minint/ui/components/format_picker_overlay.py:473 |  |  |  |
| minint/ui/components/format_picker_overlay.py:477 |  |  |  |
| minint/ui/components/header_bar.py:116 |  |  |  |
| minint/ui/components/header_bar.py:117 |  |  |  |
| minint/ui/components/header_bar.py:124 |  |  |  |
| minint/ui/dialogs/settings.py:476 |  |  | ● |
| minint/ui/dialogs/settings.py:496 |  |  | ● |
| minint/ui/dialogs/settings.py:525 |  |  | ● |
| minint/ui/log_console.py:171 |  |  |  |
| minint/ui/log_console.py:339 |  |  | ● |
| minint/ui/main_window.py:267 |  | ● |  |
| minint/ui/main_window.py:473 | ● |  |  |
| minint/ui/main_window.py:482 |  |  |  |
| minint/ui/main_window.py:556 | ● |  |  |
| minint/ui/main_window.py:573 | ● |  |  |
| minint/ui/main_window.py:591 | ● |  |  |
| minint/ui/main_window.py:615 |  |  | ● |
| minint/ui/main_window.py:835 |  |  | ● |
| minint/ui/main_window.py:840 |  |  | ● |
| minint/ui/main_window.py:841 |  |  |  |
| minint/ui/main_window.py:849 |  |  | ● |
| minint/ui/main_window.py:850 |  |  |  |
| minint/ui/main_window.py:893 |  |  | ● |
| minint/ui/main_window.py:983 | ● |  |  |
| minint/ui/main_window.py:986 |  |  | ● |
| minint/ui/main_window.py:987 |  |  |  |
| minint/ui/main_window.py:998 |  |  | ● |
| minint/ui/main_window.py:999 |  |  |  |
| minint/ui/main_window.py:1090 |  |  | ● |
| minint/ui/main_window.py:1091 |  |  |  |
| minint/ui/main_window.py:1160 |  | ● |  |
| minint/ui/main_window.py:1179 |  | ● |  |
| minint/ui/main_window.py:1379 |  |  | ● |
| minint/ui/main_window.py:1380 |  |  |  |
| minint/ui/main_window.py:1431 | ● |  |  |
| minint/ui/main_window.py:1433 |  |  |  |
| minint/ui/main_window.py:1535 |  |  | ● |
| minint/ui/main_window.py:1536 |  |  |  |
| minint/ui/main_window.py:1561 |  |  | ● |
| minint/ui/main_window.py:1562 |  |  |  |
| minint/ui/main_window.py:1579 |  |  | ● |
| minint/ui/main_window.py:1580 |  |  |  |
| minint/ui/main_window.py:1667 |  |  | ● |
| minint/ui/main_window.py:1668 |  |  |  |
| minint/ui/main_window.py:1674 | ● |  |  |
| minint/ui/main_window.py:1690 |  |  | ● |
| minint/ui/main_window.py:1721 |  |  | ● |
| minint/ui/main_window.py:1722 |  |  |  |
| minint/ui/main_window.py:1818 |  | ● |  |
| minint/ui/main_window.py:1820 |  | ● |  |
| minint/ui/main_window.py:1831 |  |  |  |
| minint/ui/main_window.py:1925 |  |  | ● |
| minint/ui/main_window.py:1926 |  |  |  |
| minint/ui/main_window.py:1961 |  |  | ● |
| minint/ui/main_window.py:1962 |  |  |  |
| minint/ui/main_window.py:1978 |  |  | ● |
| minint/ui/main_window.py:1979 |  |  |  |
| minint/ui/main_window.py:1988 |  |  | ● |
| minint/ui/main_window.py:1989 |  |  |  |
| minint/ui/main_window.py:2002 |  |  | ● |
| minint/ui/main_window.py:2003 |  |  |  |
| minint/ui/main_window.py:2013 |  |  | ● |
| minint/ui/main_window.py:2014 |  |  |  |
| minint/ui/main_window.py:2047 |  |  | ● |
| minint/ui/main_window.py:2048 |  |  |  |
| minint/ui/main_window.py:2058 |  | ● |  |
| minint/ui/main_window.py:2080 |  | ● |  |
| minint/ui/main_window.py:2126 | ● |  |  |
| minint/ui/main_window.py:2151 | ● |  |  |
| minint/ui/main_window.py:2188 |  | ● |  |
| minint/ui/main_window.py:2218 |  |  | ● |
| minint/ui/main_window.py:2219 |  |  |  |
| minint/workers/analyzer.py:110 |  |  |  |
| minint/workers/analyzer.py:143 |  |  |  |
| minint/workers/analyzer.py:209 |  |  | ● |
| minint/workers/analyzer.py:211 |  |  |  |
| minint/workers/analyzer.py:287 |  |  |  |
| minint/workers/analyzer.py:291 |  |  |  |
| minint/workers/analyzer.py:295 |  |  |  |
| minint/workers/analyzer.py:370 |  |  |  |
| minint/workers/analyzer.py:458 |  |  |  |
| minint/workers/analyzer.py:467 |  |  |  |
| minint/workers/analyzer.py:487 |  |  |  |
| minint/workers/downloader.py:184 |  | ● |  |
| minint/workers/downloader.py:213 |  | ● |  |
| minint/workers/downloader.py:215 |  |  |  |
| minint/workers/downloader.py:246 |  |  |  |
| minint/workers/downloader.py:256 |  | ● |  |
| minint/workers/downloader.py:258 |  |  |  |
| minint/workers/updater.py:66 |  | ● |  |
| minint/workers/updater.py:69 |  |  |  |
| minint/workers/updater.py:71 |  |  |  |
| minint/workers/updater.py:76 | ● |  |  |
| minint/workers/updater.py:114 |  | ● |  |
| minint/workers/updater.py:124 | ● |  |  |
| minint/workers/updater.py:126 |  |  |  |
| minint/workers/updater.py:151 |  | ● |  |
| minint/workers/updater.py:153 |  |  |  |
| minint/workers/updater.py:162 |  | ● |  |
| minint/workers/updater.py:164 |  |  |  |
| minint/workers/updater.py:224 | ● |  |  |
| minint/workers/updater.py:248 |  |  |  |
| minint/workers/updater.py:249 |  |  |  |
| minint/workers/updater.py:257 |  |  |  |
| minint/workers/updater.py:258 |  |  |  |
| minint/workers/updater.py:267 |  |  | ● |
| minint/workers/updater.py:269 |  |  | ● |
| minint/workers/updater.py:272 |  |  |  |
| minint/workers/updater.py:276 |  |  |  |
| minint/workers/updater.py:318 |  |  | 식 |
| minint/workers/updater.py:343 |  |  | ● |
| minint/workers/updater.py:344 |  |  |  |
| minint/workers/updater.py:353 | ● |  |  |
| minint/workers/updater.py:361 |  | ● |  |
| minint/workers/updater.py:369 |  |  |  |
| minint/workers/updater.py:374 |  |  |  |
