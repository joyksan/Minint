# 발행점 to_tui 원값 전수표 (V2) — 2026-10-06

> **전신**: `tasks/reports/20261006_LOG_EMISSION_POINT_CENSUS.md` (가시성 판정본).
> 본표는 호출부 리터럴 기준 (`to_tui=` 인자 원값) 목록에 발행 원문을 붙인 5열 표다.
> **원문 열**: `msg=` 값 > `emit_*` 생성자 전체 > 2번째 인자(raw)/1번째 인자(그 외) > 최장 문자열 > 소스 행 순으로 추출 (160자 절단, `｜` 치환).
> **주석 열**: 규칙 기반 내 판단 (T32 심사 우선순위용 — 최종 판정은 사용자).
> 강제 중 에러·진행틱은 정당, 헤더·요약은 전환 후보 / False 중 에러 은폐·구형 문자열은 심사 대상.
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

| 발행점(모듈:행) | false | true | none | 원문 | 주석 |
| :--- | :---: | :---: | :---: | :--- | :--- |
| minint/control/controller.py:108 |  |  |  | val | Qt 시그널 전달 — 버스 아님 |
| minint/control/controller.py:113 |  |  |  | val | Qt 시그널 전달 — 버스 아님 |
| minint/control/controller.py:118 |  |  |  | val | Qt 시그널 전달 — 버스 아님 |
| minint/control/controller.py:151 |  |  |  | _bus_mod.AnalyzeResult( payload=dict(payload or {}) ) | Qt 시그널 전달 — 버스 아님 |
| minint/control/controller.py:162 |  |  |  | _bus_mod.AnalyzeError(error=error) | Qt 시그널 전달 — 버스 아님 |
| minint/control/controller.py:171 |  |  |  | _bus_mod.AnalyzeActivity() | Qt 시그널 전달 — 버스 아님 |
| minint/control/controller.py:294 |  |  |  | _bus_mod.DownloadFinished( success_count=int(success_count), fail_count=int(fail_count) ) | Qt 시그널 전달 — 버스 아님 |
| minint/control/event_bridge.py:26 |  |  |  | """EventBus.emit()에서 호출되는 디스패처 콜백 엔트리포인트.""" | Qt 시그널 전달 — 버스 아님 |
| minint/control/event_bridge.py:27 |  |  |  | deliver_fn | Qt 시그널 전달 — 버스 아님 |
| minint/control/integrity_notice.py:49 |  |  | 식 | event | 패스스루 — 하류 종속 |
| minint/control/integrity_notice.py:102 |  |  |  | "SYS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:87 |  |  |  | list(self.missing) | Qt 시그널 전달 — 버스 아님 |
| minint/control/pot_coordinator.py:96 | ● |  |  | f"POT worker crashed: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/control/pot_coordinator.py:97 |  |  | ● | f"POT worker exception:\n{tb}" | F12 전용 — 정의내부 고정 |
| minint/control/pot_coordinator.py:116 |  |  |  | self.outcome[0] | Qt 시그널 전달 — 버스 아님 |
| minint/control/pot_coordinator.py:195 |  |  | 식 | event | _note 공식 — mode/신호별 동적 |
| minint/control/pot_coordinator.py:201 | ● |  |  | event | 문자열 F12행 — LogEvent 전환 후보 |
| minint/control/pot_coordinator.py:265 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:270 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:283 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:290 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:306 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:313 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:339 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:359 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:397 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:406 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:411 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:536 |  |  |  | "POT" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:550 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/pot_coordinator.py:618 |  |  |  | _bus_mod.DepsMissing(names=tuple(names or ())) | Qt 시그널 전달 — 버스 아님 |
| minint/control/pot_coordinator.py:627 |  |  |  | _bus_mod.PotProgress() | Qt 시그널 전달 — 버스 아님 |
| minint/control/pot_coordinator.py:663 |  |  |  | "starting" if mode == "gate" else "prewarm" | Qt 시그널 전달 — 버스 아님 |
| minint/control/pot_coordinator.py:667 |  |  |  | _bus_mod.PotStatus(status="starting" if mode == "gate" else "prewarm") | Qt 시그널 전달 — 버스 아님 |
| minint/control/pot_coordinator.py:703 |  |  |  | self._mode if ok else "failed" | Qt 시그널 전달 — 버스 아님 |
| minint/control/pot_coordinator.py:709 |  |  |  | ok | Qt 시그널 전달 — 버스 아님 |
| minint/control/pot_coordinator.py:717 |  |  |  | _bus_mod.PotStatus(status=self._mode if ok else "failed") | Qt 시그널 전달 — 버스 아님 |
| minint/control/pot_coordinator.py:718 |  |  |  | self._mode if ok else "failed" | Qt 시그널 전달 — 버스 아님 |
| minint/control/startup_coordinator.py:30 |  |  | ● | - Coordinator → raw 버스: raw() (TUI=to_tui + F12 + history 전량) | 문자열 자동 — F12 격리중 |
| minint/control/startup_coordinator.py:170 |  | ● |  | emit_error_warn("DEPS", scope, cause, "restoring...", component_id=f"deps_{name}") | 강제 표시 — T32 건별 심사 |
| minint/control/startup_coordinator.py:172 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/control/startup_coordinator.py:183 |  | ● |  | msg | 에러 강제 — 정당 |
| minint/control/startup_coordinator.py:288 |  | ● |  | emit_error_standard("SYS", "MAIN", "update failed", "check logs (F12)") | 자기지시문 포함 — T33 분리 대상 |
| minint/control/startup_coordinator.py:290 |  |  |  | "SYS" | 이벤트 생성자 — 미발행 |
| minint/control/startup_coordinator.py:326 |  |  |  | "SYS" | Qt 시그널 전달 — 버스 아님 |
| minint/control/startup_coordinator.py:327 |  |  |  | self.ui_unlocked.emit() | Qt 시그널 전달 — 버스 아님 |
| minint/control/startup_coordinator.py:335 |  |  |  | status | Qt 시그널 전달 — 버스 아님 |
| minint/control/startup_coordinator.py:346 |  |  | 식 | emit_event("POT", st, "POT", msg, is_error=(st == "FAIL")) | 조건부 강제 — 정당 후보 |
| minint/control/startup_coordinator.py:348 |  |  |  | "POT" | 이벤트 생성자 — 미발행 |
| minint/control/startup_coordinator.py:396 |  |  | ● | f"env ready ({self._env_summary})" | F12 전용 — 정의내부 고정 |
| minint/control/startup_coordinator.py:397 |  |  |  | "SYS" | Qt 시그널 전달 — 버스 아님 |
| minint/control/startup_coordinator.py:398 |  |  |  | self.ui_unlocked.emit() | Qt 시그널 전달 — 버스 아님 |
| minint/control/startup_coordinator.py:404 |  |  |  | _bus_mod.StartupUnlocked() | Qt 시그널 전달 — 버스 아님 |
| minint/core/chzzk_client.py:87 | ● |  |  | f"chzzk clip detail api failed (clip {clip_id}): {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/chzzk_client.py:147 | ● |  |  | f"chzzk clip play-info api failed (clip {clip_id}): {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/chzzk_client.py:240 | ● |  |  | f"chzzk vod api failed (video/{video_no}): {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/chzzk_client.py:456 | ● |  |  | f"chzzk live api failed (live/{live_id}): {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/chzzk_client.py:480 |  | ● |  | f"chzzk live offline ({live_status}) - live/{live_id_out}" | 에러 강제 — 정당 |
| minint/core/client_opts.py:29 | ● |  |  | f"ffmpeg resolver failed: {type(e).__name__}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/diagnostics/log_emitter_service.py:673 |  |  |  | stage | 이벤트 생성자 — 미발행 |
| minint/core/diagnostics/log_event.py:5 |  |  | ● | - 발행자는 행동 근원(raw() 호출점)에서 LogEvent를 동봉해 전송한다. | 문자열 자동 — F12 격리중 |
| minint/core/diagnostics/progress_bar.py:151 |  |  |  | msg | 이벤트 생성자 — 미발행 |
| minint/core/diagnostics/progress_bar.py:162 |  |  | 식 | event | 조건부 강제 — 정당 후보 |
| minint/core/diagnostics/progress_bar.py:164 |  |  |  | event | 브리지 중계 — 하류 종속 |
| minint/core/diagnostics/raw_log_handler.py:4 |  |  | ● | msg | 문자열 자동 — F12 격리중 |
| minint/core/diagnostics/raw_log_handler.py:7 |  |  | ● | - 라우팅: 채널은 발행자(raw() 호출점)가 결정한다 — 콘텐츠 정규식 판정 제로. | 문자열 자동 — F12 격리중 |
| minint/core/diagnostics/raw_log_handler.py:97 |  |  |  | {str(getattr(event, 'msg', ''))[:160]}", level="ERROR", ) | 파일 직접기록 — 버스 미경유 |
| minint/core/diagnostics/raw_log_handler.py:113 |  |  |  | f"[raw-log] {kind} raised: {type(err).__name__}: {err}" | 파일 직접기록 — 버스 미경유 |
| minint/core/diagnostics/raw_log_handler.py:164 |  |  |  | f"[raw-log] {_HISTORY_SUMMARY}" | 파일 직접기록 — 버스 미경유 |
| minint/core/diagnostics/raw_log_handler.py:259 |  |  |  | f"[{getattr(event, 'tag', 'raw')}] [{layer}/{module}] {body}" | 파일 직접기록 — 버스 미경유 |
| minint/core/diagnostics/raw_log_handler.py:393 | ● |  |  | f"$ {cmd}" | 감사 전용 — 정상 |
| minint/core/diagnostics/raw_log_handler.py:411 | ● |  |  | line | 감사 전용 — 정상 |
| minint/core/diagnostics/raw_log_handler.py:430 | ● |  |  | str(msg) | 감사 전용 — 정상 |
| minint/core/event_bus.py:18 |  |  |  | DepsChecked(ok=True, summary="...") | Qt 시그널 전달 — 버스 아님 |
| minint/core/event_bus.py:210 |  |  |  | event | Qt 시그널 전달 — 버스 아님 |
| minint/core/media.py:675 | ● |  |  | f"live remux failed - ts kept ({os.path.basename(ts_path)}): " f"{type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/tool_log.py:105 |  |  | 식 | line | 조건부 강제 — 정당 후보 |
| minint/infra/cleaner.py:96 |  |  | ● | f"purged {purged_count} temporary artifacts" | 감사 전용 — 정상 |
| minint/infra/components_registry.py:562 |  |  | ● | f"HTTP GET {_FFMPEG_BREW_API}" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:563 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/infra/components_registry.py:578 |  |  | ● | f"resolved bottle: {key} (sha256: {sha256})" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:579 |  |  | ● | f"HTTP GET {url}" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:600 |  |  | ● | f"tar -xzf ffmpeg.tar.gz -C {td}/x" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:624 |  |  | ● | f"ffmpeg [{key}] execution test failed (dyld incompatible)" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:625 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/infra/components_registry.py:631 |  |  | ● | f"verified ffmpeg binary -> {bin_dir}/ffmpeg" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:643 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/infra/components_registry.py:665 |  |  | ● | f"bootstrapped from host ({host_bin.parent})" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:668 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/infra/components_registry.py:674 |  |  | ● | f"Homebrew formula resolve failed: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:757 |  |  | ● | f"{ffmpeg_path} -version" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:764 |  |  | ● | f"{ffmpeg_path} -version" | F12 전용 — 정의내부 고정 |
| minint/infra/dep_fault_signal.py:127 |  |  | ● | f"[dep-fault] unrecognized exec path, widening to heal_all: {exec_path}" | F12 전용 — 정의내부 고정 |
| minint/infra/dep_fault_signal.py:343 |  |  | ● | f"dep fault (definitive): {cand.component} — {cand.reason} " f"(evidence: {cand.evidence})" | F12 전용 — 정의내부 고정 |
| minint/infra/dep_fault_signal.py:356 |  |  | ● | f"dep-fault candidate rejected by probe: {evidence}" | F12 전용 — 정의내부 고정 |
| minint/infra/dep_fault_signal.py:371 |  |  | ● | f"dep fault: {comp} — {reason} (evidence: {evidence})" | F12 전용 — 정의내부 고정 |
| minint/infra/node_provider_service.py:57 |  |  | ● | f"{node_path} --version" | F12 전용 — 정의내부 고정 |
| minint/infra/node_provider_service.py:79 |  |  | ● | f"{node_path} --version" | F12 전용 — 정의내부 고정 |
| minint/infra/node_provider_service.py:86 |  |  | ● | f"{node_path} --version" | F12 전용 — 정의내부 고정 |
| minint/infra/node_provider_service.py:112 |  |  | ● | f"nodejs.org dist fetch failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/node_provider_service.py:286 |  |  |  | "[~] node ok but bundled npm broken — reinstalling runtime." | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:288 |  |  |  | f"Node.js v{cur_major} is below bgutil requirement " f"(Node >= {NODE_MIN_MAJOR}) — reconfiguring to latest runtime." | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:293 |  |  |  | "node.js >= 22 missing — downloading portable runtime" | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:306 |  |  |  | msg | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:310 |  |  |  | msg | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:312 |  |  |  | msg | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:315 |  |  |  | f"Node.js provisioning failed: {result.error if result else 'unavailable'}" | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:318 |  |  |  | f"Node.js provisioning failed: {e}" | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:329 |  |  |  | f"portable Node.js v{new_major} ready." | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:332 |  |  |  | f"Node.js v{new_major} meets requirement (Node >= {NODE_MIN_MAJOR}) " "but bundled npm is missing or broken" | 브리지 중계 — 하류 종속 |
| minint/infra/node_provider_service.py:338 |  |  |  | f"Node.js still below requirement (>= {NODE_MIN_MAJOR}) after configure" | 브리지 중계 — 하류 종속 |
| minint/infra/po_client.py:56 | ● |  |  | f"probe_server error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/po_client.py:92 | ● |  |  | f"fetch_po_token error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/pot_server_service.py:171 |  |  |  | "[pot-readiness] not ready: node missing" | 브리지 중계 — 하류 종속 |
| minint/infra/pot_server_service.py:175 |  |  |  | "[pot-readiness] not ready: no build" | 브리지 중계 — 하류 종속 |
| minint/infra/pot_server_service.py:185 |  |  |  | "[pot-readiness] standby" | 브리지 중계 — 하류 종속 |
| minint/infra/pot_server_service.py:276 |  |  |  | f"[pot] terminated zombie process holding port {port}" | 브리지 중계 — 하류 종속 |
| minint/infra/pot_server_service.py:296 |  |  |  | "[prewarm-lock] acquired" | 브리지 중계 — 하류 종속 |
| minint/infra/pot_server_service.py:302 |  |  |  | "[prewarm-lock] busy — timeout" | 브리지 중계 — 하류 종속 |
| minint/infra/pot_server_service.py:314 |  |  |  | "[prewarm-lock] released" | 브리지 중계 — 하류 종속 |
| minint/infra/pot_server_service.py:360 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/infra/pot_server_service.py:384 |  |  | ● | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/pot_server_service.py:424 |  |  | ● | None | F12 전용 — 정의내부 고정 |
| minint/infra/pot_server_service.py:536 |  |  | ● | f"GET {url} -> {zpath}" | F12 전용 — 정의내부 고정 |
| minint/infra/pot_server_service.py:636 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/infra/provisioning/committer.py:34 |  |  |  | stage | 이벤트 생성자 — 미발행 |
| minint/infra/provisioning/committer.py:37 |  |  | 식 | evt | 조건부 강제 — 정당 후보 |
| minint/infra/provisioning/downloader.py:108 |  |  | ● | f"download attempt {attempt + 1}/{self.max_retries} failed for {task.component}: {exc}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:150 |  |  | ● | f"HTTP GET {task.url}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:168 |  |  | ● | f"HTTP {status_code} for {task.component} (Content-Length: {total} bytes)" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:210 |  |  | ● | f"SHA256 mismatch for {task.component}: got {computed_sha256}, expected {task.expected_sha256}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:222 |  |  | ● | f"[{task.component}] UNVERIFIED: no sha256 source " f"(install relies on execute-verify + is_stale only)" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:226 |  |  | ● | f"downloaded {task.component} -> {task.dest} " f"({downloaded / (1024 * 1024):.1f} MB, " f"sha256: {computed_sha256[:16] if computed_sha256 else 'UNVERIFIED'})" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:239 |  |  | ● | f"download stream error for {task.component}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:114 |  |  | ● | f"promote: ambiguous top-level dirs {[d.name for d in dirs]} " f"for {component_name} — installing temp_dir as-is" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:272 |  |  | ● | f"host ffmpeg verification error ({host_bin}): {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:344 |  |  | ● | f"host ffmpeg found but execution verification FAILED " f"({host_bin}) — not promoting, falling back to archive payload" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:360 |  |  | ● | f"host promotion (verified): {host_bin} -> {dest_ffmpeg} " f"(ffprobe={'copied' if host_probe.is_file() else 'absent'})" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:390 |  |  | ● | f"copied companion DLL: {dll_file.name} -> {dest_dll}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:410 |  |  | ● | f"preserved {len(dylibs)} bundled dylib(s): {lib_dir} -> {dest_lib}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:456 |  |  |  | "") | 이벤트 생성자 — 미발행 |
| minint/infra/provisioning/executor.py:469 |  | ● |  | event | 진행틱 강제 — TUI 전용 정당 |
| minint/infra/provisioning/executor.py:488 |  |  |  | stage | 이벤트 생성자 — 미발행 |
| minint/infra/provisioning/executor.py:505 |  |  | 식 | evt | 패스스루 — 하류 종속 |
| minint/infra/provisioning/executor.py:597 |  |  |  | "waiting") | 이벤트 생성자 — 미발행 |
| minint/infra/provisioning/executor.py:607 |  | ● |  | init_event | 진행틱 강제 — TUI 전용 정당 |
| minint/infra/provisioning/executor.py:625 |  |  | ● | f"queue download: {plan.component} -> {plan.download_url}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:645 |  |  | ● | f"settle crashed for {comp}: {type(e).__name__}: {e}\n" f"{traceback.format_exc()}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:689 |  |  | ● | f"download failed for {plan.component}: {error_msg}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:698 |  |  | ● | f"extracting {plan.component} ({plan.archive_type}) -> {plan.install_path}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:716 |  |  | ● | f"install failed for {plan.component}: {installed_path}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:755 |  |  | ● | f"verified {plan.component} binary -> {v_res.version or plan.version}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:767 |  |  | ● | f"provision complete: {plan.component} ({action_desc}) -> {plan.version}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:809 |  |  | ● | "failed to write .version marker for " f"{plan.component}: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/installer.py:4 |  |  | ● | - 모든 앱 동작은 raw_log.raw() → LogEvent 단일 경로 | 문자열 자동 — F12 격리중 |
| minint/infra/provisioning/installer.py:129 |  |  | ● | """raw_log 버스 단일 경유 — 발행자만 raw_log.raw() 호출 (이중 적재 방지).""" | 문자열 자동 — F12 격리중 |
| minint/infra/provisioning/installer.py:130 |  |  |  | stage | 이벤트 생성자 — 미발행 |
| minint/infra/provisioning/installer.py:136 |  |  | 식 | evt | 패스스루 — 하류 종속 |
| minint/infra/provisioning/lock.py:75 |  |  | ● | f"provisioning lock contention waited {waited:.1f}s" | 감사 전용 — 정상 |
| minint/infra/provisioning/lock.py:91 |  |  | ● | f"provisioning lock wait exceeded {timeout:.0f}s — proceeding anyway" | 감사 전용 — 정상 |
| minint/infra/provisioning/manifest.py:442 | ● |  |  | f"manifest load error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/provisioning/orchestrator.py:118 |  |  |  | state | Qt 시그널 전달 — 버스 아님 |
| minint/infra/provisioning/orchestrator.py:134 | ● |  |  | emit_component("DEPS", status, "HEAL", message) | F12 전용 — 정당 여부 심사 |
| minint/infra/provisioning/orchestrator.py:136 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/infra/provisioning/planner.py:72 |  |  |  | stage | 이벤트 생성자 — 미발행 |
| minint/infra/provisioning/planner.py:78 |  |  | 식 | evt | 패스스루 — 하류 종속 |
| minint/infra/provisioning/planner.py:91 |  |  | ● | f"HTTP GET {url}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:97 |  |  | ● | f"HTTP GET failed ({url}): {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:106 |  |  | ● | f"HTTP GET {url}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:112 |  |  | ● | f"HTTP GET failed ({url}): {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:126 |  |  | ● | f"skip mirror on darwin (no macOS asset): {mirror.name}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:141 |  |  | ● | f"resolved {spec.name}: {_with_v_prefix(result[0])} " f"via {result[3]} -> {result[1]}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:149 |  |  | ● | f"mirror {mirror.name} yielded nothing for {spec.name} — trying next" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:152 | ● |  |  | f"_fetch_latest mirror {mirror.name} error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/provisioning/planner.py:153 |  |  | ● | f"mirror {mirror.name} query error for {spec.name}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:270 |  |  | ● | f"[{spec.name}] UNVERIFIED: no upstream checksum published " f"(GitHub auto-generated zipball) — verify by execution only" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:368 | ● |  |  | f"_fetch_nodejs_sha256 error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/provisioning/resolver.py:193 | ● |  |  | f"get_platform_asset_filters error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/provisioning/verifier.py:78 |  |  | ● | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/verifier.py:109 |  |  | ● | f"{binary_path} {' '.join(spec.verify_cmd[1:])}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/verifier.py:115 |  |  | ● | f"{binary_path} {' '.join(spec.verify_cmd[1:])}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:149 |  |  | ● | "[ytdlp] no deps record or file gone -> reporting NOT INSTALLED " "(no --version probe: 11.5s on this host, answers nothing here)" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:192 | ● |  |  | f"latest_version PyPI fetch error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/updater.py:209 | ● |  |  | f"is_outdated version compare error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/updater.py:219 | ● |  |  | f"is_version_equal version compare error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/updater.py:259 |  |  | ● | msg | 문자열 자동 — F12 격리중 |
| minint/infra/updater.py:345 |  |  | ● | f"[{v.component}] file gone ({v.install_path})" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:349 |  |  | ● | f"[{v.component}] DAMAGE — missing: {v.missing}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:357 |  |  | ● | f"[{v.component}] FIRST_RUN — no manifest record" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:429 |  |  | ● | f"[{label}] resolver error: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:432 |  |  | ● | f"[{label}] not found in app cache" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:443 |  |  | ● | f"[{label}] manifest record missing -> probe for version" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:604 |  |  | ● | f"{name} resolve failed: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:638 |  |  | ● | f"{_label} component_intact=False at {_exe} — 기준표 불일치" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:682 |  |  | ● | f"ffmpeg exe resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:690 |  |  | ● | f"node exe resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:698 |  |  | ● | f"npm exe resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:712 |  |  | ● | f"npm PATH resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:804 |  |  | ● | f"ffmpeg version parse failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:817 |  |  | ● | f"download failed: {url} [{type(e).__name__}]" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:831 |  |  | ● | f"pypi whl lookup failed: {pypi_name} [{type(e).__name__}]" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:849 |  |  | ● | f"whl extract failed: {whl_path} [{type(e).__name__}]" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:898 |  |  | ● | f"overlay extract failed: {whl_path} [{type(e).__name__}]" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:918 |  |  | ● | f"overlay root resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:933 |  |  | ● | f"overlay sys.path refresh failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:88 |  |  | ● | f"GitHub API failed for latest yt-dlp version: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:94 |  |  | ● | f"GET {url} -> {dest}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:96 |  |  |  | emit_component("DEPS", "RUN", "YTDL", f"{label or os.path.basename(url)} downloading...")) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/binary.py:116 |  |  |  | emit_component("DEPS", "RUN", "YTDL", f"{label} {pct}%")) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/binary.py:118 |  |  | ● | f"Saved {dest} ({dest.stat().st_size / 1048576:.1f} MB)" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:120 |  |  |  | emit_component("DEPS", "OK", "YTDL", f"{label} done ({dest.stat().st_size / 1048576:.1f} MB)")) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/binary.py:123 |  |  | ● | f"Download failed: {url} ({e})" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:125 |  |  |  | emit_component("DEPS", "FAIL", "YTDL", f"{label} download failed: {e}", is_error=True)) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/binary.py:202 |  |  | ● | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:209 |  |  | ● | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:216 |  |  | ● | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:232 |  |  |  | emit_component("DEPS", "OK", "YTDL", "yt-dlp already available")) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/binary.py:236 |  |  |  | emit_component("DEPS", "RUN", "YTDL", "yt-dlp missing or outdated — downloading...")) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/binary.py:253 |  |  |  | emit_component( "DEPS", "FAIL", "YTDL", "latest yt-dlp version could not be resolved", is_error=True, )) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/binary.py:275 |  |  |  | emit_component("DEPS", "OK", "YTDL", f"yt-dlp installed at {dest}")) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/binary.py:279 |  |  |  | emit_component("DEPS", "FAIL", "YTDL", "installed binary version check failed", is_error=True)) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/binary.py:283 |  |  |  | emit_component("DEPS", "FAIL", "YTDL", f"install failed: {e}", is_error=True)) | 브리지 중계 — 하류 종속 |
| minint/infra/ytdlp/inprocess.py:86 |  |  | ● | f"[ytdlp-inproc] pkg dir failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/inprocess.py:169 |  |  | ● | "[ytdlp-inproc] package dir empty or missing" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/inprocess.py:173 |  |  | ● | "[ytdlp-inproc] bootstrap failed (no overlay on sys.path)" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/logger_bridge.py:114 |  |  | ● | clean_msg | 자동(관대) — TUI 노출중 |
| minint/infra/ytdlp/logger_bridge.py:138 |  | ● |  | f"skip - exists ({os.path.basename(fname)})" | 강제 표시 — T32 건별 심사 |
| minint/infra/ytdlp/runner_service.py:141 |  |  | ● | " ".join(cmd[:3]) + " ..." | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:154 |  |  | ● | " ".join(cmd[:3]) | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:159 |  |  | ● | f"[ytdlp] exit={r.returncode} code={code}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:339 |  |  | ● | f"[ytdlp] dependency fault detected: {sig.component} " f"({sig.reason}) evidence={sig.evidence}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:379 |  |  | ● | f"[ytdlp] in-process unavailable ({e}) -> subprocess fallback " "(PO token & EJS opts NOT forwarded)" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:543 |  |  | ● | f"[ytdlp] cookie temp file failed: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:556 |  |  | ● | f"[ytdlp] cookie extract failed: {e.code}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/finalizer_handler.py:35 |  | ● |  | "download canceled by user") | 강제 표시 — T32 건별 심사 |
| minint/pipeline/finalizer_handler.py:37 |  |  |  | "download canceled by user") | 이벤트 생성자 — 미발행 |
| minint/pipeline/finalizer_handler.py:56 |  | ● |  | emit_error_standard("DL", platform_of_ctx(ctx), summary, "") | 강제 표시 — T32 건별 심사 |
| minint/pipeline/finalizer_handler.py:74 |  | ● |  | emit_error_standard("DL", platform_of_ctx(ctx), cause, action) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/finalizer_handler.py:108 |  | ● |  | msg | 진행틱 강제 — TUI 전용 정당 |
| minint/pipeline/finalizer_handler.py:110 |  |  |  | msg | 이벤트 생성자 — 미발행 |
| minint/pipeline/finalizer_handler.py:122 |  |  |  | success_count | Qt 시그널 전달 — 버스 아님 |
| minint/pipeline/live_recorder_handler.py:122 | ● |  |  | f"live remux failed — {ex}; source retained: {out_file}" | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/live_recorder_handler.py:124 |  |  |  | f"live remux failed — {ex}; source retained: {out_file}" | 이벤트 생성자 — 미발행 |
| minint/pipeline/live_recorder_handler.py:142 |  | ● |  | f"partial recording retained: {temp_file}") | 강제 표시 — T32 건별 심사 |
| minint/pipeline/live_recorder_handler.py:146 |  | ● |  | "empty or missing recording" | 에러 강제 — 정당 |
| minint/pipeline/live_recorder_handler.py:150 |  | ● |  | f"exit code {proc_code}; source retained: {temp_file}" | 에러 강제 — 정당 |
| minint/pipeline/live_recorder_handler.py:160 |  | ● |  | f"saved · {os.path.basename(out_path)} ({format_bytes(size)})" | 진행틱 강제 — TUI 전용 정당 |
| minint/pipeline/live_recorder_handler.py:162 |  |  |  | f"saved · {os.path.basename(out_path)} ({format_bytes(size)})" | 이벤트 생성자 — 미발행 |
| minint/pipeline/live_recorder_handler.py:252 | ● |  |  | f"_read_stdout error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/live_recorder_handler.py:274 |  |  | ● | raw.decode("utf-8", "replace").strip() | stderr 펌프 TUI 노출 — 누수 확정 |
| minint/pipeline/live_recorder_handler.py:281 | ● |  |  | f"_drain_stderr error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/live_recorder_handler.py:319 |  | ● |  | f"recording · {fname}" | 강제 표시 — T32 건별 심사 |
| minint/pipeline/live_recorder_handler.py:321 |  |  |  | f"recording · {fname}" | 이벤트 생성자 — 미발행 |
| minint/pipeline/live_recorder_handler.py:349 |  | ● |  | f"{log_tag} fail — {type(ex).__name__}: {ex}" | 에러 강제 — 정당 |
| minint/pipeline/live_recorder_handler.py:351 |  |  |  | f"{log_tag} fail — {type(ex).__name__}: {ex}" | 이벤트 생성자 — 미발행 |
| minint/pipeline/live_recorder_handler.py:379 | ● |  |  | f"_try_watchdog_heartbeat error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/progress_emitter_service.py:119 | ● |  |  | "progress_tick" | 문자열 F12행 — LogEvent 전환 후보 |
| minint/pipeline/progress_emitter_service.py:149 |  | ● |  | "" | 진행틱 강제 — TUI 전용 정당 |
| minint/pipeline/progress_emitter_service.py:151 |  |  |  | "" | 이벤트 생성자 — 미발행 |
| minint/pipeline/progress_emitter_service.py:181 |  |  | 식 | emit_event("DL", "OK", channel, msg) | 조건부 강제 — 정당 후보 |
| minint/pipeline/progress_emitter_service.py:183 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/progress_emitter_service.py:215 |  | ● |  | f"{os.path.basename(final)} ({format_bytes(size)})" | 강제 표시 — T32 건별 심사 |
| minint/pipeline/progress_emitter_service.py:217 |  |  |  | f"{os.path.basename(final)} ({format_bytes(size)})" | 이벤트 생성자 — 미발행 |
| minint/pipeline/progress_emitter_service.py:241 |  | ● |  | emit_event("DL", "RUN", platform_of_ctx(ctx), msg) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/progress_emitter_service.py:243 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/progress_emitter_service.py:256 |  | ● |  | emit_event("DL", "RUN", "CHZ", msg) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/progress_emitter_service.py:264 |  | ● |  | f"live done ({format_bytes(total_bytes)})" | 진행틱 강제 — TUI 전용 정당 |
| minint/pipeline/progress_emitter_service.py:266 |  |  |  | f"live done ({format_bytes(total_bytes)})" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/chzzk.py:47 | ● |  |  | emit_event("DL", "FAIL", "CHZZK", f"http stream error: {ex}") | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/target_downloader/chzzk.py:74 |  | ● |  | emit_event("DL", "OK", "CHZZK", f"completed: {os.path.basename(out_path)}", url=url) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/target_downloader/chzzk.py:75 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/error.py:84 |  | ● |  | emit_event("DL", "SKIP", _dl_platform(item.url), reason, url=item.url) | 스킵 강제 — 정당 후보 |
| minint/pipeline/target_downloader/error.py:85 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/youtube_vod.py:63 |  | ● |  | emit_event("DL", "RUN", "POT", str(msg)[:80]) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/target_downloader/youtube_vod.py:65 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/youtube_vod.py:125 |  | ● |  | emit_event("DL", "OK", "YT", f"{title} [{fmt}]", url=ctx.current_url) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/target_downloader/youtube_vod.py:126 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/youtube_vod.py:157 |  |  | ● | `raw_log.raw()`에 넘겨야 `is_progress`/`component_id`가 보존되어 | 문자열 자동 — F12 격리중 |
| minint/pipeline/target_downloader/youtube_vod.py:162 |  | ● |  | to_tui=True | True강제 브리지 — 과노출 소지 |
| minint/pipeline/target_downloader/youtube_vod.py:208 |  |  | ● | f"[heal] {label} provisioning raised: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:212 |  | ● |  | emit_event("DL", "FAIL", "HEAL", f"{label} heal failed", is_error=True) | 에러 강제 — 정당 |
| minint/pipeline/target_downloader/youtube_vod.py:213 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/youtube_vod.py:220 |  | ● |  | emit_event("DL", "OK", "HEAL", f"{label} already intact") | heal 요약 강제 — 정당 후보 |
| minint/pipeline/target_downloader/youtube_vod.py:221 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/youtube_vod.py:229 |  |  | ● | f"[heal] {getattr(r, 'component', '?')}: " f"success={getattr(r, 'success', None)} err={getattr(r, 'error', None)}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:234 |  |  | ● | "[heal] all provisioning returned no success" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:235 |  | ● |  | emit_event("DL", "FAIL", "HEAL", "all provisioning failed", is_error=True) | 에러 강제 — 정당 |
| minint/pipeline/target_downloader/youtube_vod.py:236 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/youtube_vod.py:240 |  | ● |  | emit_event("DL", "OK", "HEAL", f"provisioning ready ({len(ok)})") | heal 요약 강제 — 정당 후보 |
| minint/pipeline/target_downloader/youtube_vod.py:241 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/youtube_vod.py:247 |  |  | ● | f"[heal] {label} failed: {getattr(result, 'error', '?')}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:250 |  | ● |  | emit_event("DL", "FAIL", "HEAL", f"{label} heal failed", is_error=True) | 에러 강제 — 정당 |
| minint/pipeline/target_downloader/youtube_vod.py:251 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/youtube_vod.py:255 |  | ● |  | emit_event("DL", "OK", "HEAL", f"{label} ready") | heal 요약 강제 — 정당 후보 |
| minint/pipeline/target_downloader/youtube_vod.py:256 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/pipeline/target_downloader/youtube_vod.py:319 |  |  | ● | "[heal] retrying download once after dependency heal" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:323 |  |  | ● | f"[heal] retry failed: {type(retry_ex).__name__}: {retry_ex}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:370 | ● |  |  | emit_event("DL", "WARN", "YT", "bot blocked — fallback exhausted") | F12 전용 — 정당 여부 심사 |
| minint/pipeline/target_downloader/youtube_vod.py:371 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/ui/components/action_bar.py:146 |  |  |  | self.esc_requested.emit() | Qt 시그널 전달 — 버스 아님 |
| minint/ui/components/action_bar.py:192 |  |  |  | clean | Qt 시그널 전달 — 버스 아님 |
| minint/ui/components/action_bar.py:221 |  |  |  | text | Qt 시그널 전달 — 버스 아님 |
| minint/ui/components/action_bar.py:233 |  |  |  | norm_path | Qt 시그널 전달 — 버스 아님 |
| minint/ui/components/action_bar.py:243 |  |  |  | os.path.normpath(path) | Qt 시그널 전달 — 버스 아님 |
| minint/ui/components/format_picker_overlay.py:473 |  |  |  | self.selected_video_id | Qt 시그널 전달 — 버스 아님 |
| minint/ui/components/format_picker_overlay.py:477 |  |  |  | self.format_cancelled.emit() | Qt 시그널 전달 — 버스 아님 |
| minint/ui/components/header_bar.py:116 |  |  |  | norm_folder | Qt 시그널 전달 — 버스 아님 |
| minint/ui/components/header_bar.py:117 |  |  |  | self.change_folder_requested.emit() | Qt 시그널 전달 — 버스 아님 |
| minint/ui/components/header_bar.py:124 |  |  |  | self.open_folder_requested.emit() | Qt 시그널 전달 — 버스 아님 |
| minint/ui/dialogs/settings.py:476 |  |  | ● | f"cookie source active: {src_name}" | 감사 전용 — 정상 |
| minint/ui/dialogs/settings.py:496 |  |  | ● | "cookie cleared" | 감사 전용 — 정상 |
| minint/ui/dialogs/settings.py:525 |  |  | ● | f"set {key}={value}" | 감사 전용 — 정상 |
| minint/ui/log_console.py:171 |  |  |  | line_text | 클릭 경로 역추출 — A-F3 |
| minint/ui/log_console.py:339 |  |  | ● | [줄바꿈 계약] 줄바꿈 결정은 발행자(raw() 경유 LogEvent → 구독자) 측의 | 문자열 자동 — F12 격리중 |
| minint/ui/main_window.py:267 |  | ● |  | f"{APP_NAME} {APP_VERSION}" | 강제 표시 — T32 건별 심사 |
| minint/ui/main_window.py:473 | ● |  |  | str(m) | 문자열 F12행 — LogEvent 전환 후보 |
| minint/ui/main_window.py:482 |  |  |  | f"[pot-lifecycle] shutdown cleanup failed: {type(e).__name__}: {e}" | 파일 직접기록 — 버스 미경유 |
| minint/ui/main_window.py:556 | ● |  |  | "shutdown: download worker not stopped (1s) — cancelling then exiting" | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:573 | ● |  |  | "shutdown: orphaned analyze worker (1.5s) — forcing exit" | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:591 | ● |  |  | f"shutdown: startup worker ({name}) not stopped (1.5s) — forcing exit" | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:615 |  |  | ● | "application shutdown completed" | 감사 전용 — 정상 |
| minint/ui/main_window.py:835 |  |  | ● | f"loaded {len(lines)} urls from {os.path.basename(path)}" | 감사 전용 — 정상 |
| minint/ui/main_window.py:840 |  |  | ● | emit_event("BATCH", "FAIL", "TXT", "failed to read txt file") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:841 |  |  |  | "BATCH" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:849 |  |  | ● | emit_event("DL", "ABORT", "-", "download canceled by user") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:850 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:893 |  |  | ● | f"download dir set: {self.cfg['download_path']}" | 감사 전용 — 정상 |
| minint/ui/main_window.py:983 | ● |  |  | event | 문자열 F12행 — LogEvent 전환 후보 |
| minint/ui/main_window.py:986 |  |  | ● | emit_event("POT", "RUN", "POT", "starting...") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:987 |  |  |  | "POT" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:998 |  |  | ● | emit_event("DEPS", "FAIL", "DEPS", f"deps missing: {', '.join(missing)}") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:999 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1090 |  |  | ● | emit_event( "ANAL", "RUN", self._platform_of_url(url) if hasattr(self, "_platform_of_url") else "YT", log_emitter.analysis_start_msg(kind), ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1091 |  |  |  | "ANAL" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1160 |  | ● |  | meta_msg | 에러 강제 — 정당 |
| minint/ui/main_window.py:1179 |  | ● |  | summary_2nd_line | 에러 강제 — 정당 |
| minint/ui/main_window.py:1379 |  |  | ● | emit_event( "DEPS", "WARN", label.upper(), f"update {cur}→{latest}" ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1380 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1431 | ● |  |  | emit_event("DEPS", "FAIL", "MAIN", "deps fail: " + ", ".join(self._deps_failed)) | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:1433 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1535 |  |  | ● | emit_event( "ANAL", "FAIL", self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT", f"analysis timeout ({ANALYSIS_TIMEOUT_SEC:.0f}s) - no progre… | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1536 |  |  |  | "ANAL" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1561 |  |  | ● | emit_event("POT", "RUN", "POT", "bot-check detected — starting pot server, retrying once") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1562 |  |  |  | "POT" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1579 |  |  | ● | emit_event("POT", "RUN", "YT", "retrying analysis with po token") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1580 |  |  |  | "POT" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1667 |  |  | ● | emit_event("ANAL", "FAIL", platform_tag, err.summary()) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1668 |  |  |  | "ANAL" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1674 | ● |  |  | err.detail | 문자열 F12행 — LogEvent 전환 후보 |
| minint/ui/main_window.py:1690 |  |  | ● | f"cookie source active: {dlg.selected_type}" | 감사 전용 — 정상 |
| minint/ui/main_window.py:1721 |  |  | ● | emit_event("ANAL", "FAIL", "-", f"Invalid URL format — {e}" if "Invalid URL" not in str(e) else str(e)) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1722 |  |  |  | "ANAL" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1818 |  | ● |  | msg | 강제 표시 — T32 건별 심사 |
| minint/ui/main_window.py:1820 |  | ● |  | msg | 에러 강제 — 정당 |
| minint/ui/main_window.py:1831 |  |  |  | "SYS" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1925 |  |  | ● | emit_event( "DL", "WARN", "MAIN", "blocked — analysis failed, fix the URL first" ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1926 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1961 |  |  | ● | emit_event("ANAL", "FAIL", "-", f"Invalid URL format — {e}" if "Invalid URL" not in str(e) else str(e)) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1962 |  |  |  | "ANAL" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1978 |  |  | ● | emit_event("SYS", "RUN", "POT", "queued — waiting for pot server") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1979 |  |  |  | "SYS" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:1988 |  |  | ● | emit_event("SYS", "RUN", "POT", "queued — waiting for pot server") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1989 |  |  |  | "SYS" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:2002 |  |  | ● | emit_event( "ANAL", "FAIL", "-", f"Invalid URL format: {bad[0][:40]}", ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:2003 |  |  |  | "ANAL" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:2013 |  |  | ● | emit_event( "DL", "RUN", self._platform_of_url(first_url) if hasattr(self, "_platform_of_url") else "YT", "downloading...", ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:2014 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:2047 |  |  | ● | emit_event("POT", "RUN", "POT", "starting server...") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:2048 |  |  |  | "POT" | 이벤트 생성자 — 미발행 |
| minint/ui/main_window.py:2058 |  | ● |  | "analyzing formats..." | 강제 표시 — T32 건별 심사 |
| minint/ui/main_window.py:2080 |  | ● |  | "no formats for pick" | 에러 강제 — 정당 |
| minint/ui/main_window.py:2126 | ● |  |  | f"picked {v_id} · {a_id}" | F12 전용 — 정당 여부 심사 |
| minint/ui/main_window.py:2151 | ● |  |  | "format pick canceled" | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:2188 |  | ● |  | summary | 강제 표시 — T32 건별 심사 |
| minint/ui/main_window.py:2218 |  |  | ● | emit_event("DL", "SKIP", "MAIN", "skip requested") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:2219 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/workers/analyzer.py:110 |  |  |  | self.activity.emit() | Qt 시그널 전달 — 버스 아님 |
| minint/workers/analyzer.py:143 |  |  |  | self.activity.emit() | Qt 시그널 전달 — 버스 아님 |
| minint/workers/analyzer.py:209 |  |  | ● | f"--- [format analysis start] {self.target_url} ---" | 문자열 자동 — F12 격리중 |
| minint/workers/analyzer.py:211 |  |  |  | self.activity.emit() | Qt 시그널 전달 — 버스 아님 |
| minint/workers/analyzer.py:287 |  |  |  | log_error.AnalysisError( log_error.ErrorCode.BROADCAST_ENDED, f"live_status={live_status}") | Qt 시그널 전달 — 버스 아님 |
| minint/workers/analyzer.py:291 |  |  |  | log_error.AnalysisError( log_error.ErrorCode.AUTH_EXPIRED, "chzzk stream fail (cookie)") | Qt 시그널 전달 — 버스 아님 |
| minint/workers/analyzer.py:295 |  |  |  | {"info": ch_info | Qt 시그널 전달 — 버스 아님 |
| minint/workers/analyzer.py:370 |  |  |  | { "is_playlist": True | Qt 시그널 전달 — 버스 아님 |
| minint/workers/analyzer.py:458 |  |  |  | { "info": info | Qt 시그널 전달 — 버스 아님 |
| minint/workers/analyzer.py:467 |  |  |  | log_error.AnalysisError( log_error.ErrorCode.NO_FORMATS, "media info: no streams") | Qt 시그널 전달 — 버스 아님 |
| minint/workers/analyzer.py:487 |  |  |  | err | Qt 시그널 전달 — 버스 아님 |
| minint/workers/downloader.py:184 |  | ● |  | emit_error_standard("DL", _dl_platform(""), "download failed", message) | 강제 표시 — T32 건별 심사 |
| minint/workers/downloader.py:213 |  | ● |  | f"skipped ({idx}/{self.total_count})") | 강제 표시 — T32 건별 심사 |
| minint/workers/downloader.py:215 |  |  |  | f"skipped ({idx}/{self.total_count})") | 이벤트 생성자 — 미발행 |
| minint/workers/downloader.py:246 |  |  |  | success_count | Qt 시그널 전달 — 버스 아님 |
| minint/workers/downloader.py:256 |  | ● |  | emit_error_warn("DL", "FFMP", "live recorder killed", "worker terminated") | 강제 표시 — T32 건별 심사 |
| minint/workers/downloader.py:258 |  |  |  | "DL" | 이벤트 생성자 — 미발행 |
| minint/workers/updater.py:66 |  | ● |  | f"worker crash: {e}" | 에러 강제 — 정당 |
| minint/workers/updater.py:69 |  |  |  | False | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:71 |  |  |  | [] | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:76 | ● |  |  | str(m)) | F12 전용 — 정당 여부 심사 |
| minint/workers/updater.py:114 |  | ● |  | "first launch - fetching dependencies" | 강제 표시 — T32 건별 심사 |
| minint/workers/updater.py:124 | ● |  |  | emit_component( "DEPS", status, scope_map.get(label, label), ver, # [Qt 경계] enum → boolean 플래그. 여기서 한 번만 # 내려보내고, 아래로는 문자열 판정이 흐르지 않는다. blocking=(gate is Gate.B… | F12 전용 — 정당 여부 심사 |
| minint/workers/updater.py:126 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/workers/updater.py:151 |  | ● |  | emit_component( "DEPS", "WARN", "SETUP", f"restoring components — {', '.join(blocking)}", degraded=True, ) | 강제 표시 — T32 건별 심사 |
| minint/workers/updater.py:153 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/workers/updater.py:162 |  | ● |  | emit_component( "DEPS", "WARN", "SETUP", f"components need rebuild — {', '.join(rebuild)}", rebuild=True, ) | 강제 표시 — T32 건별 심사 |
| minint/workers/updater.py:164 |  |  |  | "DEPS" | 이벤트 생성자 — 미발행 |
| minint/workers/updater.py:224 | ● |  |  | f"deps verified{f' ({summary_str})' if summary_str else ''}" | F12 전용 — 정당 여부 심사 |
| minint/workers/updater.py:248 |  |  |  | gate_failures | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:249 |  |  |  | [] | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:257 |  |  |  | _bus_mod.DepsFailed(labels=tuple(gate_failures)) | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:258 |  |  |  | _bus_mod.DepsChecked( stale=(), env_summary=self.env_summary ) | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:267 |  |  | ● | f"[stale] {label} {cur} -> {latest}" | 문자열 자동 — F12 격리중 |
| minint/workers/updater.py:269 |  |  | ● | "pypi update check: disabled (auto_update_check=off)" | 문자열 자동 — F12 격리중 |
| minint/workers/updater.py:272 |  |  |  | stale | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:276 |  |  |  | _bus_mod.StaleFound(stale=tuple(stale)) | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:318 |  |  | 식 | event | visibility 동적 — 정책 준수 |
| minint/workers/updater.py:343 |  |  | ● | f"provisioning error: {e}\n{traceback.format_exc()}" | 문자열 자동 — F12 격리중 |
| minint/workers/updater.py:344 |  |  |  | False | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:353 | ● |  |  | f"{len(ok)} provisioned components ready" f"{f' ({changed} changed)' if changed else ''}" | 문자열 F12행 — LogEvent 전환 후보 |
| minint/workers/updater.py:361 |  | ● |  | emit_error_standard("DEPS", r.component.upper(), r.error or "unknown", "check logs (F12)") | 자기지시문 포함 — T33 분리 대상 |
| minint/workers/updater.py:369 |  |  |  | ok_overall | Qt 시그널 전달 — 버스 아님 |
| minint/workers/updater.py:374 |  |  |  | _bus_mod.UpgradeDone(ok=bool(ok_overall), summary=summary) | Qt 시그널 전달 — 버스 아님 |
