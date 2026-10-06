# 발행점 to_tui 원값 전수표 (V2) — 2026-10-06

> **전신**: `tasks/reports/20261006_LOG_EMISSION_POINT_CENSUS.md` (가시성 판정본).
> 본표는 호출부 리터럴 기준 (`to_tui=` 인자 원값) 목록에 발행 원문을 붙인 5열 표다.
> **TUI/F12 열**: 디스패처 규칙의 정적 판독 결과 (래퍼 변환은 V1 참조 — 예: `_note` prewarm 숨김은 본표에 미반영).
> `is_progress=True` → F12 미기록 / `audit_only`·DEBUG → TUI 미표시 / `log_f12_*` → TUI 미표시.
> **주석 열**: 규칙 기반 내 판단 (T32 심사 우선순위용 — 최종 판정은 사용자).
> 강제 중 에러·진행틱은 정당, 헤더·요약은 전환 후보 / False 중 에러 은폐·구형 문자열은 심사 대상.
> **방법**: `minint/` 전수 스캔 — `raw(`/`raw_log.raw(`/`log_f12_*(`/`emit_*(`/`append_concise_log(`/`log_func(`/`.emit(`/`log_history.log(` 매치행을 괄호 균형 스캔으로 판정 (`tasks` 스크립트 생성, 수작업 아님).
> **범례**: `●` = 해당 열 리터럴. `식` = 동적 표현식 (`show`, `(st == "FAIL")`, `to_tui` 패스스루 등 — none열에 집계).
> 본표는 실제 발행(`raw`/`log_f12_*`/래퍼호출)만 수록. `emit_*` 생성자·Qt 시그널·`log_func` 브리지는 제외됨.
> `log_f12_*` 호출행은 인자가 없어 none에 집계되나 정의 내부에서 False 고정이므로 실질 F12 전용 (V1 보고서 §1).
> 래퍼 경유(`append_concise_log`→True 강제, `_note` 공식, `_emit` visibility/is_status, `_provision_cb` show)은
> 호출부 리터럴만 본표에 기록하고 변환은 V1 보고서 래퍼 규격 참조.

## 집계 (총 244행 발행 + 우회 4건)

| false 리터럴 | true 리터럴 | none (인자 없음) | 식 (동적) |
| :---: | :---: | :---: | :---: |
| 41 | 49 | 143 | 11 |

## 버스 우회 직접기록 (최우선 문제)

> 단일 진입점(`raw_log.raw`)을 거치지 않고 `log_history`에 직접 쓰는 지점.
> 파일에는 남지만 F12 화면·TUI 투영이 없어 "기록은 있는데 화면에 없는" 로그가 된다.
> 아래 4건이 실제 우회, `raw_log_handler.py` 내부 4건(97/113/164/259)은 디스패처 자체 영속·자기진단이라 정상.

| 우회점 | 내용 | 문제 | 방향 |
| :--- | :--- | :--- | :--- |
| `minint/ui/main_window.py:178` | `log_history.session_begin(APP_NAME, APP_VERSION)` | 기동 시작 마커가 파일 전용 — F12에서 "언제 시작" 확인 불가 | `raw()` audit_only 병행, 또는 세션 경계 파일전용 명문화 |
| `minint/ui/main_window.py:482` | `log_history.log("[pot-lifecycle] shutdown cleanup failed: …", ERROR)` | 종료 정리 실패가 파일에만 — F12 무표시 (종료 경로라 버스 종료 후라 우회한 듯) | 종료 순서 조정 후 버스로, 또는 현행 유지 사유 명시 |
| `minint/ui/main_window.py:626` | `log_history.session_end()` | 종료 마커 파일 전용 — 178과 동형 | 178과 동일 |
| `minint/ui/main_window.py:2314` | `sys.excepthook → log_history.exception("미처리 예외", …)` | 미처리 예외(크래시 원인)가 F12에 안 뜸 — 가장 아픈 우회 | `raw()` is_error 병행 (excepthook 내 버스 호출 안전성 검증 필요) |

## 전수표

## 전수표

| 발행점(모듈:행) | false | true | none | TUI 출력 | F12 출력 | 주석 |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| minint/control/integrity_notice.py:49 |  |  | 식 | 조건부 ▸ event | event | 패스스루 — 하류 종속 |
| minint/control/pot_coordinator.py:96 | ● |  |  | (미표시) | f"POT worker crashed: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/control/pot_coordinator.py:97 |  |  | ● | (미표시 · F12전용) | f"POT worker exception:\n{tb}" | F12 전용 — 정의내부 고정 |
| minint/control/pot_coordinator.py:195 |  |  | 식 | 조건부 ▸ event | event | _note 공식 — mode/신호별 동적 |
| minint/control/pot_coordinator.py:201 | ● |  |  | (미표시) | event | 문자열 F12행 — LogEvent 전환 후보 |
| minint/control/startup_coordinator.py:30 |  |  | ● | - Coordinator → raw 버스: raw() (TUI=to_tui + F12 + history 전량) | - Coordinator → raw 버스: raw() (TUI=to_tui + F12 + history 전량) | 문자열 자동 — F12 격리중 |
| minint/control/startup_coordinator.py:170 |  | ● |  | emit_error_warn("DEPS", scope, cause, "restoring...", component_id=f"deps_{name}") | emit_error_warn("DEPS", scope, cause, "restoring...", component_id=f"deps_{name}") | 강제 표시 — T32 건별 심사 |
| minint/control/startup_coordinator.py:183 |  | ● |  | msg | msg | 에러 강제 — 정당 |
| minint/control/startup_coordinator.py:288 |  | ● |  | emit_error_standard("SYS", "MAIN", "update failed", "check logs (F12)") | emit_error_standard("SYS", "MAIN", "update failed", "check logs (F12)") | 자기지시문 포함 — T33 분리 대상 |
| minint/control/startup_coordinator.py:346 |  |  | 식 | 조건부 ▸ emit_event("POT", st, "POT", msg, is_error=(st == "FAIL")) | emit_event("POT", st, "POT", msg, is_error=(st == "FAIL")) | 조건부 강제 — 정당 후보 |
| minint/control/startup_coordinator.py:396 |  |  | ● | (미표시 · F12전용) | f"env ready ({self._env_summary})" | F12 전용 — 정의내부 고정 |
| minint/core/chzzk_client.py:87 | ● |  |  | (미표시) | f"chzzk clip detail api failed (clip {clip_id}): {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/chzzk_client.py:147 | ● |  |  | (미표시) | f"chzzk clip play-info api failed (clip {clip_id}): {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/chzzk_client.py:240 | ● |  |  | (미표시) | f"chzzk vod api failed (video/{video_no}): {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/chzzk_client.py:456 | ● |  |  | (미표시) | f"chzzk live api failed (live/{live_id}): {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/chzzk_client.py:480 |  | ● |  | f"chzzk live offline ({live_status}) - live/{live_id_out}" | f"chzzk live offline ({live_status}) - live/{live_id_out}" | 에러 강제 — 정당 |
| minint/core/client_opts.py:29 | ● |  |  | (미표시) | f"ffmpeg resolver failed: {type(e).__name__}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/diagnostics/log_event.py:5 |  |  | ● | - 발행자는 행동 근원(raw() 호출점)에서 LogEvent를 동봉해 전송한다. | - 발행자는 행동 근원(raw() 호출점)에서 LogEvent를 동봉해 전송한다. | 문자열 자동 — F12 격리중 |
| minint/core/diagnostics/progress_bar.py:162 |  |  | 식 | 조건부 ▸ event | event | 조건부 강제 — 정당 후보 |
| minint/core/diagnostics/raw_log_handler.py:4 |  |  | ● | msg | msg | 문자열 자동 — F12 격리중 |
| minint/core/diagnostics/raw_log_handler.py:7 |  |  | ● | - 라우팅: 채널은 발행자(raw() 호출점)가 결정한다 — 콘텐츠 정규식 판정 제로. | - 라우팅: 채널은 발행자(raw() 호출점)가 결정한다 — 콘텐츠 정규식 판정 제로. | 문자열 자동 — F12 격리중 |
| minint/core/diagnostics/raw_log_handler.py:393 | ● |  |  | (미표시) | f"$ {cmd}" | 감사 전용 — 정상 |
| minint/core/diagnostics/raw_log_handler.py:411 | ● |  |  | (미표시) | line | 감사 전용 — 정상 |
| minint/core/diagnostics/raw_log_handler.py:430 | ● |  |  | (미표시) | str(msg) | 감사 전용 — 정상 |
| minint/core/media.py:675 | ● |  |  | (미표시) | f"live remux failed - ts kept ({os.path.basename(ts_path)}): " f"{type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/core/tool_log.py:105 |  |  | 식 | 조건부 ▸ line | line | 조건부 강제 — 정당 후보 |
| minint/infra/cleaner.py:96 |  |  | ● | (미표시 · audit) | f"purged {purged_count} temporary artifacts" | 감사 전용 — 정상 |
| minint/infra/components_registry.py:562 |  |  | ● | (미표시 · F12전용) | f"HTTP GET {_FFMPEG_BREW_API}" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:578 |  |  | ● | (미표시 · F12전용) | f"resolved bottle: {key} (sha256: {sha256})" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:579 |  |  | ● | (미표시 · F12전용) | f"HTTP GET {url}" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:600 |  |  | ● | (미표시 · F12전용) | f"tar -xzf ffmpeg.tar.gz -C {td}/x" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:624 |  |  | ● | (미표시 · F12전용) | f"ffmpeg [{key}] execution test failed (dyld incompatible)" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:631 |  |  | ● | (미표시 · F12전용) | f"verified ffmpeg binary -> {bin_dir}/ffmpeg" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:665 |  |  | ● | (미표시 · F12전용) | f"bootstrapped from host ({host_bin.parent})" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:674 |  |  | ● | (미표시 · F12전용) | f"Homebrew formula resolve failed: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:757 |  |  | ● | (미표시 · F12전용) | f"{ffmpeg_path} -version" | F12 전용 — 정의내부 고정 |
| minint/infra/components_registry.py:764 |  |  | ● | (미표시 · F12전용) | f"{ffmpeg_path} -version" | F12 전용 — 정의내부 고정 |
| minint/infra/dep_fault_signal.py:127 |  |  | ● | (미표시 · F12전용) | f"[dep-fault] unrecognized exec path, widening to heal_all: {exec_path}" | F12 전용 — 정의내부 고정 |
| minint/infra/dep_fault_signal.py:343 |  |  | ● | (미표시 · F12전용) | f"dep fault (definitive): {cand.component} — {cand.reason} " f"(evidence: {cand.evidence})" | F12 전용 — 정의내부 고정 |
| minint/infra/dep_fault_signal.py:356 |  |  | ● | (미표시 · F12전용) | f"dep-fault candidate rejected by probe: {evidence}" | F12 전용 — 정의내부 고정 |
| minint/infra/dep_fault_signal.py:371 |  |  | ● | (미표시 · F12전용) | f"dep fault: {comp} — {reason} (evidence: {evidence})" | F12 전용 — 정의내부 고정 |
| minint/infra/node_provider_service.py:57 |  |  | ● | (미표시 · F12전용) | f"{node_path} --version" | F12 전용 — 정의내부 고정 |
| minint/infra/node_provider_service.py:79 |  |  | ● | (미표시 · F12전용) | f"{node_path} --version" | F12 전용 — 정의내부 고정 |
| minint/infra/node_provider_service.py:86 |  |  | ● | (미표시 · F12전용) | f"{node_path} --version" | F12 전용 — 정의내부 고정 |
| minint/infra/node_provider_service.py:112 |  |  | ● | (미표시 · F12전용) | f"nodejs.org dist fetch failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/po_client.py:56 | ● |  |  | (미표시) | f"probe_server error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/po_client.py:92 | ● |  |  | (미표시) | f"fetch_po_token error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/pot_server_service.py:384 |  |  | ● | (미표시 · F12전용) | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/pot_server_service.py:424 |  |  | ● | (미표시 · F12전용) | None | F12 전용 — 정의내부 고정 |
| minint/infra/pot_server_service.py:536 |  |  | ● | (미표시 · F12전용) | f"GET {url} -> {zpath}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/committer.py:37 |  |  | 식 | 조건부 ▸ evt | evt | 조건부 강제 — 정당 후보 |
| minint/infra/provisioning/downloader.py:108 |  |  | ● | (미표시 · F12전용) | f"download attempt {attempt + 1}/{self.max_retries} failed for {task.component}: {exc}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:150 |  |  | ● | (미표시 · F12전용) | f"HTTP GET {task.url}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:168 |  |  | ● | (미표시 · F12전용) | f"HTTP {status_code} for {task.component} (Content-Length: {total} bytes)" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:210 |  |  | ● | (미표시 · F12전용) | f"SHA256 mismatch for {task.component}: got {computed_sha256}, expected {task.expected_sha256}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:222 |  |  | ● | (미표시 · F12전용) | f"[{task.component}] UNVERIFIED: no sha256 source " f"(install relies on execute-verify + is_stale only)" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:226 |  |  | ● | (미표시 · F12전용) | f"downloaded {task.component} -> {task.dest} " f"({downloaded / (1024 * 1024):.1f} MB, " f"sha256: {computed_sha256[:16] if computed_sha256 else 'UNVERIFIED'})" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/downloader.py:239 |  |  | ● | (미표시 · F12전용) | f"download stream error for {task.component}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:114 |  |  | ● | (미표시 · F12전용) | f"promote: ambiguous top-level dirs {[d.name for d in dirs]} " f"for {component_name} — installing temp_dir as-is" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:272 |  |  | ● | (미표시 · F12전용) | f"host ffmpeg verification error ({host_bin}): {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:344 |  |  | ● | (미표시 · F12전용) | f"host ffmpeg found but execution verification FAILED " f"({host_bin}) — not promoting, falling back to archive payload" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:360 |  |  | ● | (미표시 · F12전용) | f"host promotion (verified): {host_bin} -> {dest_ffmpeg} " f"(ffprobe={'copied' if host_probe.is_file() else 'absent'})" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:390 |  |  | ● | (미표시 · F12전용) | f"copied companion DLL: {dll_file.name} -> {dest_dll}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:410 |  |  | ● | (미표시 · F12전용) | f"preserved {len(dylibs)} bundled dylib(s): {lib_dir} -> {dest_lib}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:469 |  | ● |  | event | (미기록 · progress) | 진행틱 강제 — TUI 전용 정당 |
| minint/infra/provisioning/executor.py:505 |  |  | 식 | 조건부 ▸ evt | evt | 패스스루 — 하류 종속 |
| minint/infra/provisioning/executor.py:607 |  | ● |  | init_event | (미기록 · progress) | 진행틱 강제 — TUI 전용 정당 |
| minint/infra/provisioning/executor.py:625 |  |  | ● | (미표시 · F12전용) | f"queue download: {plan.component} -> {plan.download_url}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:645 |  |  | ● | (미표시 · F12전용) | f"settle crashed for {comp}: {type(e).__name__}: {e}\n" f"{traceback.format_exc()}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:689 |  |  | ● | (미표시 · F12전용) | f"download failed for {plan.component}: {error_msg}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:698 |  |  | ● | (미표시 · F12전용) | f"extracting {plan.component} ({plan.archive_type}) -> {plan.install_path}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:716 |  |  | ● | (미표시 · F12전용) | f"install failed for {plan.component}: {installed_path}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:755 |  |  | ● | (미표시 · F12전용) | f"verified {plan.component} binary -> {v_res.version or plan.version}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:767 |  |  | ● | (미표시 · F12전용) | f"provision complete: {plan.component} ({action_desc}) -> {plan.version}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/executor.py:809 |  |  | ● | (미표시 · F12전용) | "failed to write .version marker for " f"{plan.component}: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/installer.py:4 |  |  | ● | - 모든 앱 동작은 raw_log.raw() → LogEvent 단일 경로 | - 모든 앱 동작은 raw_log.raw() → LogEvent 단일 경로 | 문자열 자동 — F12 격리중 |
| minint/infra/provisioning/installer.py:129 |  |  | ● | """raw_log 버스 단일 경유 — 발행자만 raw_log.raw() 호출 (이중 적재 방지).""" | """raw_log 버스 단일 경유 — 발행자만 raw_log.raw() 호출 (이중 적재 방지).""" | 문자열 자동 — F12 격리중 |
| minint/infra/provisioning/installer.py:136 |  |  | 식 | 조건부 ▸ evt | evt | 패스스루 — 하류 종속 |
| minint/infra/provisioning/lock.py:75 |  |  | ● | (미표시 · audit) | f"provisioning lock contention waited {waited:.1f}s" | 감사 전용 — 정상 |
| minint/infra/provisioning/lock.py:91 |  |  | ● | (미표시 · audit) | f"provisioning lock wait exceeded {timeout:.0f}s — proceeding anyway" | 감사 전용 — 정상 |
| minint/infra/provisioning/manifest.py:442 | ● |  |  | (미표시) | f"manifest load error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/provisioning/orchestrator.py:134 | ● |  |  | (미표시) | emit_component("DEPS", status, "HEAL", message) | F12 전용 — 정당 여부 심사 |
| minint/infra/provisioning/planner.py:78 |  |  | 식 | 조건부 ▸ evt | evt | 패스스루 — 하류 종속 |
| minint/infra/provisioning/planner.py:91 |  |  | ● | (미표시 · F12전용) | f"HTTP GET {url}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:97 |  |  | ● | (미표시 · F12전용) | f"HTTP GET failed ({url}): {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:106 |  |  | ● | (미표시 · F12전용) | f"HTTP GET {url}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:112 |  |  | ● | (미표시 · F12전용) | f"HTTP GET failed ({url}): {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:126 |  |  | ● | (미표시 · F12전용) | f"skip mirror on darwin (no macOS asset): {mirror.name}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:141 |  |  | ● | (미표시 · F12전용) | f"resolved {spec.name}: {_with_v_prefix(result[0])} " f"via {result[3]} -> {result[1]}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:149 |  |  | ● | (미표시 · F12전용) | f"mirror {mirror.name} yielded nothing for {spec.name} — trying next" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:152 | ● |  |  | (미표시) | f"_fetch_latest mirror {mirror.name} error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/provisioning/planner.py:153 |  |  | ● | (미표시 · F12전용) | f"mirror {mirror.name} query error for {spec.name}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:270 |  |  | ● | (미표시 · F12전용) | f"[{spec.name}] UNVERIFIED: no upstream checksum published " f"(GitHub auto-generated zipball) — verify by execution only" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/planner.py:368 | ● |  |  | (미표시) | f"_fetch_nodejs_sha256 error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/provisioning/resolver.py:193 | ● |  |  | (미표시) | f"get_platform_asset_filters error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/provisioning/verifier.py:78 |  |  | ● | (미표시 · F12전용) | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/verifier.py:109 |  |  | ● | (미표시 · F12전용) | f"{binary_path} {' '.join(spec.verify_cmd[1:])}" | F12 전용 — 정의내부 고정 |
| minint/infra/provisioning/verifier.py:115 |  |  | ● | (미표시 · F12전용) | f"{binary_path} {' '.join(spec.verify_cmd[1:])}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:149 |  |  | ● | (미표시 · F12전용) | "[ytdlp] no deps record or file gone -> reporting NOT INSTALLED " "(no --version probe: 11.5s on this host, answers nothing here)" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:192 | ● |  |  | (미표시) | f"latest_version PyPI fetch error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/updater.py:209 | ● |  |  | (미표시) | f"is_outdated version compare error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/updater.py:219 | ● |  |  | (미표시) | f"is_version_equal version compare error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/infra/updater.py:259 |  |  | ● | msg | msg | 문자열 자동 — F12 격리중 |
| minint/infra/updater.py:345 |  |  | ● | (미표시 · F12전용) | f"[{v.component}] file gone ({v.install_path})" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:349 |  |  | ● | (미표시 · F12전용) | f"[{v.component}] DAMAGE — missing: {v.missing}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:357 |  |  | ● | (미표시 · F12전용) | f"[{v.component}] FIRST_RUN — no manifest record" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:429 |  |  | ● | (미표시 · F12전용) | f"[{label}] resolver error: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:432 |  |  | ● | (미표시 · F12전용) | f"[{label}] not found in app cache" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:443 |  |  | ● | (미표시 · F12전용) | f"[{label}] manifest record missing -> probe for version" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:604 |  |  | ● | (미표시 · F12전용) | f"{name} resolve failed: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:638 |  |  | ● | (미표시 · F12전용) | f"{_label} component_intact=False at {_exe} — 기준표 불일치" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:682 |  |  | ● | (미표시 · F12전용) | f"ffmpeg exe resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:690 |  |  | ● | (미표시 · F12전용) | f"node exe resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:698 |  |  | ● | (미표시 · F12전용) | f"npm exe resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:712 |  |  | ● | (미표시 · F12전용) | f"npm PATH resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:804 |  |  | ● | (미표시 · F12전용) | f"ffmpeg version parse failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:817 |  |  | ● | (미표시 · F12전용) | f"download failed: {url} [{type(e).__name__}]" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:831 |  |  | ● | (미표시 · F12전용) | f"pypi whl lookup failed: {pypi_name} [{type(e).__name__}]" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:849 |  |  | ● | (미표시 · F12전용) | f"whl extract failed: {whl_path} [{type(e).__name__}]" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:898 |  |  | ● | (미표시 · F12전용) | f"overlay extract failed: {whl_path} [{type(e).__name__}]" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:918 |  |  | ● | (미표시 · F12전용) | f"overlay root resolve failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/updater.py:933 |  |  | ● | (미표시 · F12전용) | f"overlay sys.path refresh failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:88 |  |  | ● | (미표시 · F12전용) | f"GitHub API failed for latest yt-dlp version: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:94 |  |  | ● | (미표시 · F12전용) | f"GET {url} -> {dest}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:118 |  |  | ● | (미표시 · F12전용) | f"Saved {dest} ({dest.stat().st_size / 1048576:.1f} MB)" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:123 |  |  | ● | (미표시 · F12전용) | f"Download failed: {url} ({e})" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:202 |  |  | ● | (미표시 · F12전용) | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:209 |  |  | ● | (미표시 · F12전용) | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/binary.py:216 |  |  | ● | (미표시 · F12전용) | cmd_str | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/inprocess.py:86 |  |  | ● | (미표시 · F12전용) | f"[ytdlp-inproc] pkg dir failed: {type(e).__name__}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/inprocess.py:169 |  |  | ● | (미표시 · F12전용) | "[ytdlp-inproc] package dir empty or missing" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/inprocess.py:173 |  |  | ● | (미표시 · F12전용) | "[ytdlp-inproc] bootstrap failed (no overlay on sys.path)" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/logger_bridge.py:114 |  |  | ● | clean_msg | clean_msg | 자동(관대) — TUI 노출중 |
| minint/infra/ytdlp/logger_bridge.py:138 |  | ● |  | f"skip - exists ({os.path.basename(fname)})" | f"skip - exists ({os.path.basename(fname)})" | 강제 표시 — T32 건별 심사 |
| minint/infra/ytdlp/runner_service.py:141 |  |  | ● | (미표시 · F12전용) | " ".join(cmd[:3]) + " ..." | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:154 |  |  | ● | (미표시 · F12전용) | " ".join(cmd[:3]) | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:159 |  |  | ● | (미표시 · F12전용) | f"[ytdlp] exit={r.returncode} code={code}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:339 |  |  | ● | (미표시 · F12전용) | f"[ytdlp] dependency fault detected: {sig.component} " f"({sig.reason}) evidence={sig.evidence}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:379 |  |  | ● | (미표시 · F12전용) | f"[ytdlp] in-process unavailable ({e}) -> subprocess fallback " "(PO token & EJS opts NOT forwarded)" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:543 |  |  | ● | (미표시 · F12전용) | f"[ytdlp] cookie temp file failed: {e}" | F12 전용 — 정의내부 고정 |
| minint/infra/ytdlp/runner_service.py:556 |  |  | ● | (미표시 · F12전용) | f"[ytdlp] cookie extract failed: {e.code}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/finalizer_handler.py:35 |  | ● |  | "download canceled by user") | "download canceled by user") | 강제 표시 — T32 건별 심사 |
| minint/pipeline/finalizer_handler.py:56 |  | ● |  | emit_error_standard("DL", platform_of_ctx(ctx), summary, "") | emit_error_standard("DL", platform_of_ctx(ctx), summary, "") | 강제 표시 — T32 건별 심사 |
| minint/pipeline/finalizer_handler.py:74 |  | ● |  | emit_error_standard("DL", platform_of_ctx(ctx), cause, action) | emit_error_standard("DL", platform_of_ctx(ctx), cause, action) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/finalizer_handler.py:108 |  | ● |  | msg | msg | 진행틱 강제 — TUI 전용 정당 |
| minint/pipeline/live_recorder_handler.py:122 | ● |  |  | (미표시) | f"live remux failed — {ex}; source retained: {out_file}" | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/live_recorder_handler.py:142 |  | ● |  | f"partial recording retained: {temp_file}") | f"partial recording retained: {temp_file}") | 강제 표시 — T32 건별 심사 |
| minint/pipeline/live_recorder_handler.py:146 |  | ● |  | "empty or missing recording" | "empty or missing recording" | 에러 강제 — 정당 |
| minint/pipeline/live_recorder_handler.py:150 |  | ● |  | f"exit code {proc_code}; source retained: {temp_file}" | f"exit code {proc_code}; source retained: {temp_file}" | 에러 강제 — 정당 |
| minint/pipeline/live_recorder_handler.py:160 |  | ● |  | f"saved · {os.path.basename(out_path)} ({format_bytes(size)})" | f"saved · {os.path.basename(out_path)} ({format_bytes(size)})" | 진행틱 강제 — TUI 전용 정당 |
| minint/pipeline/live_recorder_handler.py:252 | ● |  |  | (미표시) | f"_read_stdout error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/live_recorder_handler.py:274 |  |  | ● | raw.decode("utf-8", "replace").strip() | raw.decode("utf-8", "replace").strip() | stderr 펌프 TUI 노출 — 누수 확정 |
| minint/pipeline/live_recorder_handler.py:281 | ● |  |  | (미표시) | f"_drain_stderr error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/live_recorder_handler.py:319 |  | ● |  | f"recording · {fname}" | f"recording · {fname}" | 강제 표시 — T32 건별 심사 |
| minint/pipeline/live_recorder_handler.py:349 |  | ● |  | f"{log_tag} fail — {type(ex).__name__}: {ex}" | f"{log_tag} fail — {type(ex).__name__}: {ex}" | 에러 강제 — 정당 |
| minint/pipeline/live_recorder_handler.py:379 | ● |  |  | (미표시) | f"_try_watchdog_heartbeat error: {type(e).__name__}: {e}" | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/progress_emitter_service.py:119 | ● |  |  | (미표시) | (미기록 · progress) | 문자열 F12행 — LogEvent 전환 후보 |
| minint/pipeline/progress_emitter_service.py:149 |  | ● |  | "" | (미기록 · progress) | 진행틱 강제 — TUI 전용 정당 |
| minint/pipeline/progress_emitter_service.py:181 |  |  | 식 | 조건부 ▸ emit_event("DL", "OK", channel, msg) | emit_event("DL", "OK", channel, msg) | 조건부 강제 — 정당 후보 |
| minint/pipeline/progress_emitter_service.py:215 |  | ● |  | f"{os.path.basename(final)} ({format_bytes(size)})" | f"{os.path.basename(final)} ({format_bytes(size)})" | 강제 표시 — T32 건별 심사 |
| minint/pipeline/progress_emitter_service.py:241 |  | ● |  | emit_event("DL", "RUN", platform_of_ctx(ctx), msg) | emit_event("DL", "RUN", platform_of_ctx(ctx), msg) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/progress_emitter_service.py:256 |  | ● |  | emit_event("DL", "RUN", "CHZ", msg) | emit_event("DL", "RUN", "CHZ", msg) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/progress_emitter_service.py:264 |  | ● |  | f"live done ({format_bytes(total_bytes)})" | f"live done ({format_bytes(total_bytes)})" | 진행틱 강제 — TUI 전용 정당 |
| minint/pipeline/target_downloader/chzzk.py:47 | ● |  |  | (미표시) | emit_event("DL", "FAIL", "CHZZK", f"http stream error: {ex}") | 에러인데 F12전용 — 은폐 의심 |
| minint/pipeline/target_downloader/chzzk.py:74 |  | ● |  | emit_event("DL", "OK", "CHZZK", f"completed: {os.path.basename(out_path)}", url=url) | emit_event("DL", "OK", "CHZZK", f"completed: {os.path.basename(out_path)}", url=url) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/target_downloader/error.py:84 |  | ● |  | emit_event("DL", "SKIP", _dl_platform(item.url), reason, url=item.url) | emit_event("DL", "SKIP", _dl_platform(item.url), reason, url=item.url) | 스킵 강제 — 정당 후보 |
| minint/pipeline/target_downloader/youtube_vod.py:63 |  | ● |  | emit_event("DL", "RUN", "POT", str(msg)[:80]) | emit_event("DL", "RUN", "POT", str(msg)[:80]) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/target_downloader/youtube_vod.py:125 |  | ● |  | emit_event("DL", "OK", "YT", f"{title} [{fmt}]", url=ctx.current_url) | emit_event("DL", "OK", "YT", f"{title} [{fmt}]", url=ctx.current_url) | 강제 표시 — T32 건별 심사 |
| minint/pipeline/target_downloader/youtube_vod.py:157 |  |  | ● | `raw_log.raw()`에 넘겨야 `is_progress`/`component_id`가 보존되어 | `raw_log.raw()`에 넘겨야 `is_progress`/`component_id`가 보존되어 | 문자열 자동 — F12 격리중 |
| minint/pipeline/target_downloader/youtube_vod.py:162 |  | ● |  | to_tui=True | to_tui=True | True강제 브리지 — 과노출 소지 |
| minint/pipeline/target_downloader/youtube_vod.py:208 |  |  | ● | (미표시 · F12전용) | f"[heal] {label} provisioning raised: {type(e).__name__}: {e}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:212 |  | ● |  | emit_event("DL", "FAIL", "HEAL", f"{label} heal failed", is_error=True) | emit_event("DL", "FAIL", "HEAL", f"{label} heal failed", is_error=True) | 에러 강제 — 정당 |
| minint/pipeline/target_downloader/youtube_vod.py:220 |  | ● |  | emit_event("DL", "OK", "HEAL", f"{label} already intact") | emit_event("DL", "OK", "HEAL", f"{label} already intact") | heal 요약 강제 — 정당 후보 |
| minint/pipeline/target_downloader/youtube_vod.py:229 |  |  | ● | (미표시 · F12전용) | f"[heal] {getattr(r, 'component', '?')}: " f"success={getattr(r, 'success', None)} err={getattr(r, 'error', None)}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:234 |  |  | ● | (미표시 · F12전용) | "[heal] all provisioning returned no success" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:235 |  | ● |  | emit_event("DL", "FAIL", "HEAL", "all provisioning failed", is_error=True) | emit_event("DL", "FAIL", "HEAL", "all provisioning failed", is_error=True) | 에러 강제 — 정당 |
| minint/pipeline/target_downloader/youtube_vod.py:240 |  | ● |  | emit_event("DL", "OK", "HEAL", f"provisioning ready ({len(ok)})") | emit_event("DL", "OK", "HEAL", f"provisioning ready ({len(ok)})") | heal 요약 강제 — 정당 후보 |
| minint/pipeline/target_downloader/youtube_vod.py:247 |  |  | ● | (미표시 · F12전용) | f"[heal] {label} failed: {getattr(result, 'error', '?')}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:250 |  | ● |  | emit_event("DL", "FAIL", "HEAL", f"{label} heal failed", is_error=True) | emit_event("DL", "FAIL", "HEAL", f"{label} heal failed", is_error=True) | 에러 강제 — 정당 |
| minint/pipeline/target_downloader/youtube_vod.py:255 |  | ● |  | emit_event("DL", "OK", "HEAL", f"{label} ready") | emit_event("DL", "OK", "HEAL", f"{label} ready") | heal 요약 강제 — 정당 후보 |
| minint/pipeline/target_downloader/youtube_vod.py:319 |  |  | ● | (미표시 · F12전용) | "[heal] retrying download once after dependency heal" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:323 |  |  | ● | (미표시 · F12전용) | f"[heal] retry failed: {type(retry_ex).__name__}: {retry_ex}" | F12 전용 — 정의내부 고정 |
| minint/pipeline/target_downloader/youtube_vod.py:370 | ● |  |  | (미표시) | emit_event("DL", "WARN", "YT", "bot blocked — fallback exhausted") | F12 전용 — 정당 여부 심사 |
| minint/ui/dialogs/settings.py:476 |  |  | ● | (미표시 · audit) | f"cookie source active: {src_name}" | 감사 전용 — 정상 |
| minint/ui/dialogs/settings.py:496 |  |  | ● | (미표시 · audit) | "cookie cleared" | 감사 전용 — 정상 |
| minint/ui/dialogs/settings.py:525 |  |  | ● | (미표시 · audit) | f"set {key}={value}" | 감사 전용 — 정상 |
| minint/ui/log_console.py:339 |  |  | ● | [줄바꿈 계약] 줄바꿈 결정은 발행자(raw() 경유 LogEvent → 구독자) 측의 | [줄바꿈 계약] 줄바꿈 결정은 발행자(raw() 경유 LogEvent → 구독자) 측의 | 문자열 자동 — F12 격리중 |
| minint/ui/main_window.py:267 |  | ● |  | f"{APP_NAME} {APP_VERSION}" | f"{APP_NAME} {APP_VERSION}" | 강제 표시 — T32 건별 심사 |
| minint/ui/main_window.py:473 | ● |  |  | (미표시) | str(m) | 문자열 F12행 — LogEvent 전환 후보 |
| minint/ui/main_window.py:556 | ● |  |  | (미표시) | "shutdown: download worker not stopped (1s) — cancelling then exiting" | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:573 | ● |  |  | (미표시) | "shutdown: orphaned analyze worker (1.5s) — forcing exit" | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:591 | ● |  |  | (미표시) | f"shutdown: startup worker ({name}) not stopped (1.5s) — forcing exit" | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:615 |  |  | ● | (미표시 · audit) | "application shutdown completed" | 감사 전용 — 정상 |
| minint/ui/main_window.py:835 |  |  | ● | (미표시 · audit) | f"loaded {len(lines)} urls from {os.path.basename(path)}" | 감사 전용 — 정상 |
| minint/ui/main_window.py:840 |  |  | ● | emit_event("BATCH", "FAIL", "TXT", "failed to read txt file") | emit_event("BATCH", "FAIL", "TXT", "failed to read txt file") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:849 |  |  | ● | emit_event("DL", "ABORT", "-", "download canceled by user") | emit_event("DL", "ABORT", "-", "download canceled by user") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:893 |  |  | ● | (미표시 · audit) | f"download dir set: {self.cfg['download_path']}" | 감사 전용 — 정상 |
| minint/ui/main_window.py:983 | ● |  |  | (미표시) | event | 문자열 F12행 — LogEvent 전환 후보 |
| minint/ui/main_window.py:986 |  |  | ● | emit_event("POT", "RUN", "POT", "starting...") | emit_event("POT", "RUN", "POT", "starting...") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:998 |  |  | ● | emit_event("DEPS", "FAIL", "DEPS", f"deps missing: {', '.join(missing)}") | emit_event("DEPS", "FAIL", "DEPS", f"deps missing: {', '.join(missing)}") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1090 |  |  | ● | emit_event( "ANAL", "RUN", self._platform_of_url(url) if hasattr(self, "_platform_of_url") else "YT", log_emitter.analysis_start_msg(kind), ) | emit_event( "ANAL", "RUN", self._platform_of_url(url) if hasattr(self, "_platform_of_url") else "YT", log_emitter.analysis_start_msg(kind), ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1160 |  | ● |  | meta_msg | meta_msg | 에러 강제 — 정당 |
| minint/ui/main_window.py:1179 |  | ● |  | summary_2nd_line | summary_2nd_line | 에러 강제 — 정당 |
| minint/ui/main_window.py:1379 |  |  | ● | emit_event( "DEPS", "WARN", label.upper(), f"update {cur}→{latest}" ) | emit_event( "DEPS", "WARN", label.upper(), f"update {cur}→{latest}" ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1431 | ● |  |  | (미표시) | emit_event("DEPS", "FAIL", "MAIN", "deps fail: " + ", ".join(self._deps_failed)) | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:1535 |  |  | ● | emit_event( "ANAL", "FAIL", self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT", f"analysis timeout ({ANALYSIS_TIMEOUT_SEC:.0f}s) - no progre… | emit_event( "ANAL", "FAIL", self._platform_of_url() if hasattr(self, "_platform_of_url") else "YT", f"analysis timeout ({ANALYSIS_TIMEOUT_SEC:.0f}s) - no progre… | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1561 |  |  | ● | emit_event("POT", "RUN", "POT", "bot-check detected — starting pot server, retrying once") | emit_event("POT", "RUN", "POT", "bot-check detected — starting pot server, retrying once") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1579 |  |  | ● | emit_event("POT", "RUN", "YT", "retrying analysis with po token") | emit_event("POT", "RUN", "YT", "retrying analysis with po token") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1667 |  |  | ● | emit_event("ANAL", "FAIL", platform_tag, err.summary()) | emit_event("ANAL", "FAIL", platform_tag, err.summary()) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1674 | ● |  |  | (미표시) | err.detail | 문자열 F12행 — LogEvent 전환 후보 |
| minint/ui/main_window.py:1690 |  |  | ● | (미표시 · audit) | f"cookie source active: {dlg.selected_type}" | 감사 전용 — 정상 |
| minint/ui/main_window.py:1721 |  |  | ● | emit_event("ANAL", "FAIL", "-", f"Invalid URL format — {e}" if "Invalid URL" not in str(e) else str(e)) | emit_event("ANAL", "FAIL", "-", f"Invalid URL format — {e}" if "Invalid URL" not in str(e) else str(e)) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1818 |  | ● |  | msg | msg | 강제 표시 — T32 건별 심사 |
| minint/ui/main_window.py:1820 |  | ● |  | msg | msg | 에러 강제 — 정당 |
| minint/ui/main_window.py:1925 |  |  | ● | emit_event( "DL", "WARN", "MAIN", "blocked — analysis failed, fix the URL first" ) | emit_event( "DL", "WARN", "MAIN", "blocked — analysis failed, fix the URL first" ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1961 |  |  | ● | emit_event("ANAL", "FAIL", "-", f"Invalid URL format — {e}" if "Invalid URL" not in str(e) else str(e)) | emit_event("ANAL", "FAIL", "-", f"Invalid URL format — {e}" if "Invalid URL" not in str(e) else str(e)) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1978 |  |  | ● | emit_event("SYS", "RUN", "POT", "queued — waiting for pot server") | emit_event("SYS", "RUN", "POT", "queued — waiting for pot server") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:1988 |  |  | ● | emit_event("SYS", "RUN", "POT", "queued — waiting for pot server") | emit_event("SYS", "RUN", "POT", "queued — waiting for pot server") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:2002 |  |  | ● | emit_event( "ANAL", "FAIL", "-", f"Invalid URL format: {bad[0][:40]}", ) | emit_event( "ANAL", "FAIL", "-", f"Invalid URL format: {bad[0][:40]}", ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:2013 |  |  | ● | emit_event( "DL", "RUN", self._platform_of_url(first_url) if hasattr(self, "_platform_of_url") else "YT", "downloading...", ) | emit_event( "DL", "RUN", self._platform_of_url(first_url) if hasattr(self, "_platform_of_url") else "YT", "downloading...", ) | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:2047 |  |  | ● | emit_event("POT", "RUN", "POT", "starting server...") | emit_event("POT", "RUN", "POT", "starting server...") | 자동(관대) — TUI 노출중 |
| minint/ui/main_window.py:2058 |  | ● |  | "analyzing formats..." | "analyzing formats..." | 강제 표시 — T32 건별 심사 |
| minint/ui/main_window.py:2080 |  | ● |  | "no formats for pick" | "no formats for pick" | 에러 강제 — 정당 |
| minint/ui/main_window.py:2126 | ● |  |  | (미표시) | f"picked {v_id} · {a_id}" | F12 전용 — 정당 여부 심사 |
| minint/ui/main_window.py:2151 | ● |  |  | (미표시) | "format pick canceled" | 에러인데 F12전용 — 은폐 의심 |
| minint/ui/main_window.py:2188 |  | ● |  | summary | summary | 강제 표시 — T32 건별 심사 |
| minint/ui/main_window.py:2218 |  |  | ● | emit_event("DL", "SKIP", "MAIN", "skip requested") | emit_event("DL", "SKIP", "MAIN", "skip requested") | 자동(관대) — TUI 노출중 |
| minint/workers/analyzer.py:209 |  |  | ● | f"--- [format analysis start] {self.target_url} ---" | f"--- [format analysis start] {self.target_url} ---" | 문자열 자동 — F12 격리중 |
| minint/workers/downloader.py:184 |  | ● |  | emit_error_standard("DL", _dl_platform(""), "download failed", message) | emit_error_standard("DL", _dl_platform(""), "download failed", message) | 강제 표시 — T32 건별 심사 |
| minint/workers/downloader.py:213 |  | ● |  | f"skipped ({idx}/{self.total_count})") | f"skipped ({idx}/{self.total_count})") | 강제 표시 — T32 건별 심사 |
| minint/workers/downloader.py:256 |  | ● |  | emit_error_warn("DL", "FFMP", "live recorder killed", "worker terminated") | emit_error_warn("DL", "FFMP", "live recorder killed", "worker terminated") | 강제 표시 — T32 건별 심사 |
| minint/workers/updater.py:66 |  | ● |  | f"worker crash: {e}" | f"worker crash: {e}" | 에러 강제 — 정당 |
| minint/workers/updater.py:76 | ● |  |  | (미표시) | str(m)) | F12 전용 — 정당 여부 심사 |
| minint/workers/updater.py:114 |  | ● |  | "first launch - fetching dependencies" | "first launch - fetching dependencies" | 강제 표시 — T32 건별 심사 |
| minint/workers/updater.py:124 | ● |  |  | (미표시) | emit_component( "DEPS", status, scope_map.get(label, label), ver, # [Qt 경계] enum → boolean 플래그. 여기서 한 번만 # 내려보내고, 아래로는 문자열 판정이 흐르지 않는다. blocking=(gate is Gate.B… | F12 전용 — 정당 여부 심사 |
| minint/workers/updater.py:151 |  | ● |  | emit_component( "DEPS", "WARN", "SETUP", f"restoring components — {', '.join(blocking)}", degraded=True, ) | emit_component( "DEPS", "WARN", "SETUP", f"restoring components — {', '.join(blocking)}", degraded=True, ) | 강제 표시 — T32 건별 심사 |
| minint/workers/updater.py:162 |  | ● |  | emit_component( "DEPS", "WARN", "SETUP", f"components need rebuild — {', '.join(rebuild)}", rebuild=True, ) | emit_component( "DEPS", "WARN", "SETUP", f"components need rebuild — {', '.join(rebuild)}", rebuild=True, ) | 강제 표시 — T32 건별 심사 |
| minint/workers/updater.py:224 | ● |  |  | (미표시) | f"deps verified{f' ({summary_str})' if summary_str else ''}" | F12 전용 — 정당 여부 심사 |
| minint/workers/updater.py:267 |  |  | ● | f"[stale] {label} {cur} -> {latest}" | f"[stale] {label} {cur} -> {latest}" | 문자열 자동 — F12 격리중 |
| minint/workers/updater.py:269 |  |  | ● | "pypi update check: disabled (auto_update_check=off)" | "pypi update check: disabled (auto_update_check=off)" | 문자열 자동 — F12 격리중 |
| minint/workers/updater.py:318 |  |  | 식 | 조건부 ▸ event | event | visibility 동적 — 정책 준수 |
| minint/workers/updater.py:343 |  |  | ● | f"provisioning error: {e}\n{traceback.format_exc()}" | f"provisioning error: {e}\n{traceback.format_exc()}" | 문자열 자동 — F12 격리중 |
| minint/workers/updater.py:353 | ● |  |  | (미표시) | f"{len(ok)} provisioned components ready" f"{f' ({changed} changed)' if changed else ''}" | 문자열 F12행 — LogEvent 전환 후보 |
| minint/workers/updater.py:361 |  | ● |  | emit_error_standard("DEPS", r.component.upper(), r.error or "unknown", "check logs (F12)") | emit_error_standard("DEPS", r.component.upper(), r.error or "unknown", "check logs (F12)") | 자기지시문 포함 — T33 분리 대상 |
