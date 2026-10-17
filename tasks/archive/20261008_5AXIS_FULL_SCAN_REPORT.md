# 5대축 전수조사 리포트 (5-Axis Full Scan)

> **[LEGACY — 2026-10-16 보관]** 후속 재평가(`reports/20261012_5AXIS_FULL_SCAN_REPORT.md`,
> `reports/20261013_5AXIS_REEVAL_REPORT.md`·`reports/20261013_5AXIS_FINAL_REPORT.md`,
> `20261014_5AXIS_RESCORE_REPORT.md`)로 대체되어 종결 보관한다.
> 사후 추적용으로만 보존한다.
>
> 문서 상태: 초안 (미조치, 검증용), 2026-10-08
> 조사 대상: `minint/` 전체 (101개 `.py`), `main.py`, `tests/`
> 조사 목적: 변경분 리뷰를 넘어 5대축(Correctness / Readability / Architecture / Security / Performance) 실측 결함 확정
> 수리 현황 및 기준선: 미수리. 문서상 기준선 `1084 passed, 19 skipped` (HANDOVER v4.0.0). 워킹트리 `M AGENTS.md, M minint/pipeline/classifier_service.py`

## 1. 종합 요약 (Executive Summary)

전수 스캔 결과 즉시 수리 대상 5건(P0 3, P1 2), 구조 부채 4건(P2), 개선 후보 3건(P3). 에러 경로 3곳이 정상계보다 먼저 깨지며(`ctx.failed_targets`, `skip_targets`, 빈 `entries`), 라이브 녹화 경로에 경로 탈출 + bare `ffmpeg` 실행이 잔존한다. `main.py` POT 좀비회수는 데드코드라 미동작이다.

| 분류 | 수 | 심각도 | 핵심 특징 |
| :--- | ---: | :--- | :--- |
| Correctness | 4 | P0 2 / P1 2 | 에러 핸들러 내부에서 `AttributeError`/`UnboundLocalError`로 원인 유실 |
| Architecture | 3 | P1 1 / P2 2 | 데드 부트스트랩, 런타임 DI 위반, GOD 파일 3개 cap 초과 |
| Security | 3 | P0 1 / P1 2 | 타이틀 경로 탈출, bare `ffmpeg`, 무해시 bgutil 수급·실행 |
| Performance | 1 | P2 1 | progress 틱마다 O(B) `reflow()` 전량 재삽입 |
| Readability | 3 | P2 1 / P3 2 | 2934행 GOD, 256행 중첩 def, 디스패처 미사용 |

## 2. 판정 기준 및 심각도 (Classification & Severity)

- **P0 (치명적):** 즉시 수리. 상시 FAIL·크래시·임의 파일쓰기/RCE 가능.
- **P1 (심각):** 다음 패치 수리. 사용자 영향·오동작·문서와 코드 불일치.
- **P2 (중간):** 정리 대상. 죽은 코드·계약 위반·성능 부채.
- **P3 (개선):** 리팩터링 후보.

## 3. 결함 유형별 세부 분석 (Detailed Analysis by Type)

### 3.1 Correctness

**[P0] `ctx.failed_targets` 미존재 — 에러 경로 크래시**
- 대상: `minint/pipeline/target_downloader/youtube_vod.py:415`, `minint/pipeline/target_downloader/chzzk.py:154,194` [P0]
- 증상: VOD 봇차단 재시도 실패·chzzk API/스트림 실패 시 `AttributeError: 'DownloadContext' object has no attribute 'failed_targets'`가 진짜 원인을 덮음. `dispatch.py:103`에서 `dispatch error:`로 둔갑.
- 원인: `dl_context.py:17-106`에 `failed_targets` 필드 없음(`_errors`만 존재). 리스트는 `dispatch.download_target(ctx, item, failed_targets, ...)` 인자로만 존재. 실측: `grep ctx.failed_targets` 3건 전부 오참조.
```python
# youtube_vod.py:415 (현재)
_emit_error_log(ctx, url, f"download failed: {ex}", ctx.failed_targets)
# 조치: 호출자 인자 전달
_emit_error_log(ctx, url, f"download failed: {ex}", failed_targets)
```
- 조치: 3개 호출을 `failed_targets` 인자로 교체. `flatten.py:163`의 `failed_targets=[]` 버림도 함께 해소(호출자 리스트 전달 불가면 `ctx.add_error()`로 일원화).

**[P0] `skip_targets` 미초기화 — `finally`에서 `UnboundLocalError`**
- 대상: `minint/workers/downloader.py:209,257` [P0]
- 증상: `extract():201`/`expand_targets():203`가 `:209` 이전에 터지면 `finally :257`의 `skip_targets` 참조가 원예외를 마스킹하고 `finished_all` 회계 파괴.
- 원인: `failed_targets`는 `:185`에서 초기화되나 `skip_targets`는 `try` 내부에서만 초기화.
```python
# downloader.py:185 (조치)
failed_targets = []; skip_targets = []
```

**[P1] 빈 `entries` `IndexError` + chzzk 포맷 `KeyError`**
- 대상: `minint/workers/analyzer.py:377-378`, `:221,226` [P1]
- 증상: `{"entries": []}` 빈 플레일리스트에서 `[0]` 크래시 후 오분류(`except :464`로 흡수). chzzk 부분 포맷(`id/height/bitrate` 누락) 시 `KeyError`로 분석 전체 실패.
- 조치: `entries = info.get("entries") or []; if entries:` 가드. chzzk는 YT 경로(`:385-391`)처럼 `.get` 기본값 사용.

**[P1] `_max_requested_height` dead code — POT 승격 미발동**
- 대상: `minint/pipeline/target_downloader/youtube_vod.py:137-147` [P1]
- 증상: `info.get("v_spec")`는 항상 `{}`(`v_spec`은 `ctx`에만 존재, `dl_context.py:33`). `requested` 항상 0 → `_needs_pot_promotion` 항상 False → `_FormatQualityLoss(:395)` 미발생.
- 조치: `ctx.v_spec` 참조로 1행 수정.

### 3.2 Architecture

**[P1] `main.py:38` POT 좀비회수 데드코드**
- 대상: `main.py:38-45` [P1]
- 증상: `from minint.core import raw_log_handler`는 `ImportError`(`core/__init__.py`는 상수만 정의). `except: pass`로 삼켜져 런처 회수 미동작. 실동작은 `ui/main_window.py:498`에만 존재.
- 조치: 경로를 `minint.core.diagnostics.raw_log_handler`로 수정하거나 블록 삭제 후 `main_window`를 단일 오너로.

**[P2] `core → infra` 런타임 역참조 + `infra → core` 문서 역전**
- 대상: `minint/core/cookies.py:57`, `minint/core/client_opts.py:25,109`, `minint/infra/watchdog.py:17`, `minint/infra/paths.py:8` 등 [P2]
- 증상: 정적 `core→infra` 0건 주장은 맞으나 런타임 `importlib` 3건은 실제 의존. `infra/watchdog.py:17`의 PySide6 import는 headless import 파괴. `infra→core` 상향 import 6건 이상과 `UI→…→Core→Infra` 문서 순서가 서로 역전.
- 조치: `cookies_from_browser`/`ffmpeg_exe`를 부트스트랩 주입으로 반전. `watchdog`은 순수 스레딩 코어 + Qt 어댑터 분리. 문서는 `core/config`+`diagnostics`를 Layer-0 커널로 재분류.

**[P2] GOD 파일 cap 초과**
- 대상: `minint/ui/main_window.py:1` 2934행, `minint/ui/log_console.py:1` 1367행, `minint/core/media.py:1` 1199행 [P2]
- 증상: HANDOVER "1000행 초과 방지"와 불일치. 실측 `wc -l` 기준.
- 조치: `main_window` shutdown/signal 분리, `log_console:1192+` 렌더 헬퍼를 `ui/log_render.py`로, `media` 추출기맵·remux 분리. 증설 전 분해 우선.

### 3.3 Security

**[P0] 라이브 타이틀 경로 탈출**
- 대상: `minint/pipeline/live_recorder_handler.py:78-81,341` [P0]
- 증상: `%(title)s`(uploader 제어, untrusted)를 무살균 `os.path.join(download_path, ...)` 후 `open(out, "wb")`. 타이틀 `../../.bashrc`면 외부 쓰기. `naming.py:18`의 chzzk 살균과 비대칭. VOD는 yt-dlp `outtmpl` 내부 살균이라 해당 없음.
```python
base = sanitize(get_filename_template(ctx.cfg) % info)  # naming.py 정규식 재사용
out_file = os.path.join(ctx.cfg["download_path"], base)
assert os.path.abspath(out_file).startswith(os.path.abspath(ctx.cfg["download_path"]))
```

**[P1] bare `ffmpeg` PATH 의존 + 무해시 실행**
- 대상: `live_recorder_handler.py:84,111`, `target_downloader/chzzk.py:223`, `core/media.py:1110`, `infra/pot_server_service.py:533-559`, `infra/provisioning/downloader.py:239-246` [P1]
- 증상: 3곳 `["ffmpeg", ...]`는 PATH 선행 배치 시 임의 실행. `components_registry.ffmpeg_exe()` 핀 이미 존재하나 미사용. bgutil zip은 SHA 없이 `urlretrieve`→`npm ci`→실행. `expected_sha256=None`이어도 `chmod +x` 후 실행(`verifier.py:41,62`).
- 조치: `cmd = [str(ffmpeg_exe() or "ffmpeg"), ...]` 1행씩 교체 + `media.py:1113`에 `timeout` 부여. bgutil은 버전별 SHA 핀 후 fail-closed. `verify_binary`는 해시 없는 바이너리 실행 거부.

### 3.4 Performance

**[P2] progress 틱마다 O(B) 전체 리렌더**
- 대상: `minint/ui/log_console.py:570-598,983-1029`, `pipeline/progress_emitter_service.py:80` [P2]
- 증상: `_update_progress_line` 말미 무조건 `reflow()` → `te.clear()` + 최대 4096행 재삽입(`horizontalAdvance`+`insertText` 동반). VOD 0.5s·라이브 1.0s 틱마다 세션 길이에 비례. "20Hz O(1)" 주장은 실측 불일치(20Hz 타이머 없음, 실제 2Hz/1Hz).
- 조치: `component_id` 슬롯 단일 블록 갱신으로 교체. `tui_grid.py:207` 블록워크 캐시, `log_history.py:29` fd·`makedirs` 상위는 후속.

### 3.5 Readability (P3)

- `infra/updater.py:301` 256행+내부def 4개 → 모듈 함수로 호이스팅.
- `ui/log_console.py:362` 119행 12kwargs + `str(msg)` 중복 → `_append_progress_*` 분리, `LogLine` 번들.
- `infra/provisioning/executor.py:790,819` tar.gz/xz 동일 본문 + ADR 주석 중복 → `_ARCHIVE_OPS`/`_HANDLERS` 디스패처.

## 4. 정비 로드맵 (Action Items / Next Steps)

| 우선순위 | 작업 항목 | 대상 모듈 | 상태 | 결과 |
| :--- | :--- | :--- | :--- | :--- |
| P0 | `ctx.failed_targets` → 인자 전달 | `youtube_vod`, `chzzk`, `flatten` | 대기 | - |
| P0 | `skip_targets` 초기화 상단 이동 | `workers/downloader` | 대기 | - |
| P0 | 타이틀 살균+containment assert | `live_recorder_handler` | 대기 | - |
| P1 | 빈 entries 가드+chzzk `.get` | `workers/analyzer` | 대기 | - |
| P1 | `ctx.v_spec` 1행 수정 | `youtube_vod` | 대기 | - |
| P1 | POT reap 경로 수정/삭제 | `main.py` | 대기 | - |
| P1 | bare ffmpeg → `ffmpeg_exe()` | `live_recorder`, `chzzk`, `media` | 대기 | - |
| P1 | bgutil SHA 핀+해시없음 실행거부 | `pot_server_service`, `verifier` | 대기 | - |
| P2 | progress 슬롯 갱신 | `log_console` | 대기 | - |
| P2 | GOD 분할·DI 반전·문서 재분류 | `main_window`, `core`, `docs` | 대기 | - |

## 5. 최종 검증 결과 (Final Verification)

미조치 리포트이므로 검증은 실측 확정 단계에 한정한다.

- `grep -rn "ctx.failed_targets" minint/` → 3건 확정 (`youtube_vod:415`, `chzzk:154,194`)
- `wc -l` → `main_window 2934`, `log_console 1367`, `media 1199`, `main.py 57`
- `ls minint/*/*.py minint/*/*/*.py | wc -l` → 101
- 수리 후 재측정 항목: `pytest` 전체 통과수, 위 grep 0건, `wc -l` cap 이내, bgutil SHA 검증 로그.
