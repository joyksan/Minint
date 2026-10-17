# 5대축 전수조사 리포트 (5-Axis Full Scan Report)

> **문서 상태 및 일자**: 초안 (미조치, 실측 검증용), 2026-10-12
> **실측 베이스라인 커밋**: `65868c2` (`feat(entry): fixed-disabled rows for live and unreachable`, `main` 브랜치)
> **스냅샷 표기**: 이하 모든 `file:line`·수치는 별도 표기가 없는 한 `@65868c2` 블롭 기준. HEAD(`d044297`) 델타는 §6에 분리 기재(미채점).
> **조사 대상**: `minint/` 전체 (112개 `.py`, 40,691 LOC — 계층 모듈 111개 + `__init__`), `main.py` (57 LOC), `scripts/`, `tests/` (208개 `.py`, 45,421 LOC)
> **조사 목적**: `/review` 스킬(`code-review-and-quality`) 기반 5대축(Correctness / Readability / Architecture / Security / Performance) 엄격 정량평가 및 이전 기준선(`20261008_5AXIS_FULL_SCAN_REPORT.md`) 대비 회귀·잔존 결함 확정
> **수리 현황 및 기준선**: 미수리 (병렬 세션 보호를 위해 순수 Read-Only AST·정적 그래프 실측). 이전 문서상 기준선 `1471 passed, 21 skipped` (`tasks/todo.md`).

---

## 1. 종합 요약 (Executive Summary)

스냅샷 커밋 `65868c2` 기준 전체 코드베이스를 5대 축으로 엄격 정량평가한 결과, **종합 평균 34.6 / 100점**을 기록했다. 즉시 수리가 필요한 **P0 치명적 결함 5건**(Correctness 2, Security 2, Performance 1), **P1 심각 결함 17건**, **P2 구조/성능 부채 20건**, **P3 개선 후보 8건**(총 50건)이 확정되었다.

2026-10-08 전수조사 리포트에서 지적된 핵심 결함(`skip_targets` `UnboundLocalError`, `ctx.failed_targets` 유실, `main.py:38` `ImportError` 삼킴, 라이브 타이틀 경로 탈출, bare `ffmpeg` 실행, 무해시 바이너리 수급)이 여전히 미수리 상태로 남아 있으며, 이후 다중 다운로드 워커 풀 및 배치/ENTRY 플로우 증설 과정에서 프로덕션 `main()` 내 로컬 TCP `eval()` 백도어 상시 기동(`S-2`), `/tmp` 평문 전 도메인 쿠키 고정 덤프(`S-4`), 카드 마감/삭제 시 4연속 전체 `reflow()` 폭풍(`P-1`), 그리고 `main_window.py`의 5,475행 비대화(@65868c2) 및 `DownloadCoordinator`의 역방향 UI 결합(`A-2`, `A-3`)이 신규 유입·악화되었다.

### 1.1 5대 축 정량평가 스코어보드 (Quantitative Scoreboard)

* **채점 산식**: 축별 100점 만점 출발, **P0 −15점 / P1 −8점 / P2 −3점 / P3 −1점** (바닥 0점).
* **추가 엄격 페널티**:
  * **Readability**: 1,000줄 초과 파일(첫 번째 제외)당 **−2점** (추가 4개 파일 = −8점)
  * **Architecture**: 금지된 계층 간 의존 위반 그룹(src 파일 → dst 계층)당 **−2점** (20개 그룹 = −40점)

| 평가 축 (Axis) | 점수 (100점) | P0 (−15) | P1 (−8) | P2 (−3) | P3 (−1) | 추가 페널티 | 핵심 특징 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **1. Correctness** | **16** | 2 | 6 | 2 | 0 | 0 | `finally` 내 `UnboundLocalError`, `failed_targets` 유실, `PAUSED→READY` 전이 누락, URL `in` 매칭 오염 |
| **2. Readability** | **48** | 0 | 2 | 8 | 4 | −8 | 1,000줄 초과 5개(`main_window` 5,475줄 @65868c2), 80줄 초과 함수 71개, 최대 중첩 depth 12, 주석-코드 정반대 드리프트 |
| **3. Architecture** | **11** *(순수 51)* | 0 | 4 | 5 | 2 | −40 | `DownloadCoordinator`의 `win.*` 135회 침투(@65868c2) + `control→ui` 15건 역참조, `core→infra` 정적 역참조 악화 |
| **4. Security** | **39** | 2 | 3 | 2 | 1 | 0 | 프로덕션 로컬 TCP `eval()` 백도어 상시 기동, 라이브 타이틀 경로 탈출, `/tmp` 평문 전 도메인 쿠키 덤프 |
| **5. Performance** | **59** | 1 | 2 | 3 | 1 | 0 | 카드 마감/삭제 시 4연속 전체 `reflow()` + 10Hz 배치 틱 `O(V²)` 스캔, 피커 활성 시 매 `paintEvent` 4,096블록 순회 |
| **합계 / 평균** | **34.6** | **5건** | **17건** | **20건** | **8건** | **−48** | 총 **50건** (P0~P1 즉시/단기 수리 대상 **22건**) |

### 1.2 이전 리포트(`20261008_5AXIS_FULL_SCAN_REPORT.md`) 추적 대조표

| 이전 리포트 항목 (2026-10-08) | 현재 상태 (`65868c2`) | 실측 근거 (`file:line`) |
| :--- | :---: | :--- |
| **[Corr P0]** `ctx.failed_targets` 미존재 크래시 | **STILL OPEN** *(부분 패치)* | `dispatch.py:64-65`에서 동적 주입하나 `dl_context.py:16-95`에 정식 필드 미선언. `flatten.py:183`은 여전히 `failed_targets=[]`로 에러 유실 |
| **[Corr P0]** `skip_targets` 미초기화 `UnboundLocalError` | **STILL OPEN** | `workers/downloader.py:291`에서 `try:` 내부 지연 초기화 그대로 유지. `:283-285` 예외 시 `:418` `finally:`에서 `UnboundLocalError` 후 `finalize` 유실 |
| **[Corr P1]** 빈 `entries` `IndexError` + 치지직 `KeyError` | **PARTIAL** | 치지직 `fmt.get()`은 `analyzer.py:691-702`에서 해결되었으나, `analyzer.py:890-891`의 `info["entries"][0]` 무검증 인덱싱 잔존 |
| **[Corr P1]** `_max_requested_height` 사문화 (POT 승격 불발) | **STILL OPEN** | `youtube_vod.py:495`가 `info.get("v_spec")` 조회(항상 `{}`) + `download_coordinator.py:605`가 `v_spec=None` 전달 |
| **[Arch P1]** `main.py:38` POT 좀비회수 데드코드 | **STILL OPEN** | `main.py:38` `from minint.core import raw_log_handler`가 `ImportError`를 내고 `:44` `except Exception: pass`에 삼켜져 미동작 |
| **[Arch P2]** `core → infra` 역참조 + `watchdog` Qt 의존 | **REGRESSED** | 기존 `importlib` 3건 잔존 + `client_opts.py:141,147`에 정적 `from minint.infra.ytdlp.pinned_cookies` 2건 신규 추가. `watchdog.py:17` PySide6 잔존 |
| **[Arch P2]** GOD 파일 1,000행 cap 초과 (3개) | **REGRESSED** | `main_window` 2,934→**5,475행**(@65868c2; 작성 시점 워킹트리 5,531), `log_console` 1,367→**1,667행**, `media` 1,199→**1,627행** + 신규 `task_card_text`(**1,410행**), `download_coordinator`(**1,244행**) 총 **5개 파일** 초과 |
| **[Sec P0]** 라이브 타이틀 경로 탈출 | **STILL OPEN** | `live_recorder_handler.py:51-62,108-113,680` `_cap_live_basename`이 바이트 길이만 자르고 `/`, `\`, `..` 미살균 |
| **[Sec P1]** bare `ffmpeg` 실행 + 무해시 bgutil/바이너리 실행 | **STILL OPEN** | bare `ffmpeg`/`ffprobe` 8곳 미고정. `verifier.py:41-42,62` `expected_sha256=None`에서도 `chmod 0o755` 후 실행, `pot_server_service.py:602` 무해시 zip 수급 |
| **[Perf P2]** 진행 틱마다 O(B) 전체 `reflow()` | **PARTIAL / REGRESSED** | 단일 진행줄은 `_surgical_progress`로 치환됐으나, 틱 주기가 **10Hz**로 상승하고 카드 마감/삭제 시 **4회 연속 전체 `reflow()`**, 피커 이동마다 전체 `reflow()` 호출 |

---

## 2. 판정 기준 및 심각도 (Classification & Severity)

* **P0 (High/치명적, −15점):** 즉시 수리 대상. 상시 FAIL, 런타임 크래시, 원 예외 마스킹, 로컬 RCE/임의 파일 쓰기 취약점, 정상 사용 중 UI 프레임 정지/폭풍.
* **P1 (High/심각, −8점):** 다음 패치 수리 권장. 사용자 가시 오동작, 핵심 기능(POT 승격/좀비 회수) 사문화, 민감 정보(쿠키) 노출, 금지된 아키텍처 계층 침범 및 God Object 한도 초과.
* **P2 (Medium/중간, −3점):** 정리 대상. 죽은 코드, 문서와 코드의 드리프트, 눈속임 테스트(§3-37 위반), 과도한 함수 길이/중첩 복잡도, 비효율적 중복 연산.
* **P3 (Low/개선, −1점):** 리팩터링 및 위생 개선 후보. 보일러플레이트 위임 래퍼, 폐기 인자 잔류, 마이크로 최적화.

---

## 3. 결함 유형별 세부 분석 (Detailed Analysis by Axis)

### 3.1 Axis 1: Correctness (정확성 — 16 / 100점)

* **전수 AST 실측 지표** (`minint/` 112개 + `main.py` 1개 = 113개 모듈, 40,748 LOC @65868c2 / `tests/` 208개 파일 45,421 LOC):
  * 단일 `pass` 예외 핸들러 (`ast.ExceptHandler` where `body == [ast.Pass]`): **414건** (`noqa: BLE001` **677건**, `noqa: S110` **363건**)
  * Bare `except:`: **0건** / `# type: ignore`: **3건** / Qt `.emit(**kwargs)` 위반(§3-8): **0건**
  * 테스트 내 `inspect.getsource()` / 소스 `.read_text()` 사용(가드레일 §3-37 위반): **42건** / 무단언 스모크 테스트: **8건**

#### **[C-1] [P0] `try` 블록 내 지역변수 지연 초기화로 인한 `finally:` `UnboundLocalError` 및 `_fin.finalize()` 유실**

* **대상 파일**: `minint/workers/downloader.py:252-253, 291, 418`, `minint/pipeline/live_recorder_handler.py:205-208, 232` [P0]
* **증상 / 결함 내용**: `downloader.py`에서 `self.extract()`(`:283`) 또는 `_td.expand_targets(ctx)`(`:285`)가 예외를 던지면 `:291`의 `skip_targets`가 바인딩되기 전에 `:418` `finally:` 블록으로 진입하여 `UnboundLocalError: cannot access local variable 'skip_targets'`가 발생하고, `:416-420`의 `try/except`에 잡혀 `finalization error` 보고로 전환되며 `_fin.finalize()` 호출이 통째로 유실된다(원 예외 자체는 `:405-409` `except`에서 이미 `_emit_error_log`+`report_error`로 기록되므로 마스킹이 아니라 finalize 유실이 핵심). 동일하게 `live_recorder_handler.py:206`의 `open(thumb_path, "wb")` 실패 시 `:208` `staging`이 정의되지 않아 `:232` `finally:`의 `if os.path.isfile(staging):`에서 `UnboundLocalError`가 발생하나 `:234` `except`에 흡수되어 `return False`로 전환된다.

```python
# minint/workers/downloader.py:283-291, 418
if not self.extracted_data:
    self.extracted_data = self.extract()                  # :283 여기서 예외 발생 시
targets, expand_failed, expand_skipped = _td.expand_targets(ctx)  # :285 또는 여기서 예외 시
...
skip_targets = list(expand_skipped)                       # :291 도달 불가
...
finally:
    _fin.finalize(ctx, self.total_count, failed_targets, success_count,
                  skip_targets=skip_targets, notify=False)  # :418 UnboundLocalError!
```

* **조치 방향**: `downloader.py:253`(`try:` 진입 직전)에 `skip_targets: list = []`를 선언하고, `live_recorder_handler.py:204`에 `staging = ""`를 선행 초기화한다.

#### **[C-2] [P0] `DownloadContext.failed_targets` 정식 필드 누락 및 플레이리스트 전개 에러 유실**

* **대상 파일**: `minint/pipeline/dl_context.py:16-95`, `minint/pipeline/target_downloader/flatten.py:183`, `minint/pipeline/target_downloader/youtube_vod.py:865`, `minint/pipeline/target_downloader/chzzk.py:294, 373` [P0]
* **증상 / 결함 내용**: `DownloadContext` 데이터클래스에 `failed_targets` 필드가 선언되어 있지 않고 `dispatch.py:64-65`에서만 동적 속성으로 주입된다. 이로 인해 `dispatch.download_target()`을 거치지 않고 `_download_vod`나 `_download_chzzk`를 호출하는 경로에서 `AttributeError`가 발생하며, 특히 `flatten.py:183`은 `_emit_error_log(ctx, url, str(ex), failed_targets=[])`처럼 일회용 빈 리스트 `[]`에 실패를 기록하고 버려 플레이리스트 전개 실패가 성공으로 둔갑한다.
* **조치 방향**: `DownloadContext`에 `failed_targets: list = field(default_factory=list)`를 정식 필드로 선언하고, `flatten.py:183`에서 `ctx.failed_targets`(또는 `ctx.add_error`)로 실패를 집계한다.

#### **[C-3] [P1] `SessionState`와 비호환인 `dict` 인덱싱(16곳, 잠재) 및 워커의 역방향 상태 쓰기(§3-2 위반)**

* **대상 파일**: `minint/workers/downloader.py:304, 317-318, 407`, `minint/pipeline/finalizer_handler.py:156, 205, 285, 446, 480`, `minint/pipeline/live_recorder_handler.py:343, 682, 691, 747, 753, 757`, `minint/pipeline/target_downloader/chzzk.py:36, 425` [P1]
* **증상 / 결함 내용**: `DownloadWorker.__init__`(`:119`)은 `state_dict`로 `dict` 또는 `SessionState`를 모두 허용한다고 선언하나, 코드 절반은 `isinstance(state, dict)`로 분기하고(`progress_emitter_service.py:43` 선례) 나머지 16곳은 `state["canceled"]` 또는 `state.get("canceled")`를 직접 호출하여 `SessionState`(`__getitem__`/`get` 없음, `controller.py:44-52`)와 비호환이다. 단 @65868c2 실측상 현행 호출자는 전원 `state_dict=None`(`controller.py:425`, `task_manager.py:93`)을 전달하여 `_live_state` dict 경로만 타므로 즉시 크래시가 아닌 잠재 결함이다. 또한 `downloader.py:318`(`self.state["skip"] = False`)은 워커 스레드에서 공유 상태를 역방향으로 덮어써 가드레일 §3-2(단방향 쓰기 원칙)를 위반한다.
* **조치 방향**: `SessionState`에 읽기 호환 메서드(`__getitem__`, `get`)를 구현하거나 `is_canceled(state)` 헬퍼로 일원화하고, `skip` 플래그 리셋은 코디네이터 단방향 계약으로 이전한다.

#### **[C-4] [P1] `_max_requested_height` 오참조 및 `v_spec=None` 전달로 인한 POT 승격 사문화**

* **대상 파일**: `minint/pipeline/target_downloader/youtube_vod.py:493-511, 845`, `minint/control/download_coordinator.py:605` [P1]
* **증상 / 결함 내용**: `youtube_vod.py:495`의 `_max_requested_height(info)`가 yt-dlp 메타데이터 `info.get("v_spec")`을 조회하나, `v_spec`은 `info`가 아니라 `ctx.v_spec`에 존재하므로 항상 `0`을 반환한다. 게다가 `download_coordinator.py:605`는 `DownloadWorker` 생성 시 `v_spec=None`을 하드코딩하여 전달한다. 결과적으로 `_needs_pot_promotion`은 영구히 `False`가 되어 화질 저하 감지(`_FormatQualityLoss`, `:845`) 및 POT 승격 재시도가 절대 발동하지 않는다.
* **조치 방향**: `_max_requested_height`가 `ctx.v_spec`을 읽도록 수정하고, `download_coordinator.py:605`에서 선택된 `v_spec`을 워커에 전달한다.

#### **[C-5] [P1] `analyzer.py` 빈 `entries` 리스트 무검증 인덱싱 (`IndexError`)**

* **대상 파일**: `minint/workers/analyzer.py:890-891` [P1]
* **증상 / 결함 내용**: `_type != "playlist"`이면서 `"entries": []`(빈 배열)인 추출 결과에서 `if "entries" in info: info = info["entries"][0]`가 실행되어 `IndexError`로 분석이 실패한다.
* **조치 방향**: `if info.get("entries"):`로 조건식을 변경한다.

#### **[C-6] [P1] `main.py:38` 깨진 import 경로로 인한 기동 시 POT 좀비 회수 불발**

* **대상 파일**: `main.py:38-45` (`A-1`과 동일) [P1]
* **증상 / 결함 내용**: `from minint.core import raw_log_handler as raw_log`가 매 기동 시 `ImportError`를 던지고 `:44`의 `except Exception: pass`가 이를 삼켜 `:41`의 `ensure_pot_server_terminated()`가 절대 실행되지 않는다.
* **조치 방향**: `from minint.core.diagnostics import raw_log_handler as raw_log`로 경로를 수정한다.

#### **[C-7] [P1] `TaskManager` 상태 전이 불변식 우회(13곳 @65868c2) 및 부분 실패 배치의 `FINISHED` 오판정**

* **대상 파일**: `minint/control/task_manager.py:251, 322, 362, 376-378, 394, 450, 493, 507-515`, `minint/core/task_model.py:87-90` [P1]
* **증상 / 결함 내용**:
  1. `task_model.py:87`의 `_ALLOWED_TRANSITIONS[TaskState.PAUSED]`에 `TaskState.READY`가 누락되어 `resume_task()`(`task_manager.py:376-378`) 호출 시마다 `InvalidStateTransitionError`가 발생하고 `except InvalidStateTransitionError: task.state = TaskState.READY` 직접 대입으로 우회한다(이러한 강제 대입 우회가 코드베이스 내 13곳(`task_manager.py` 7 + `main_window.py` 6, @65868c2 실측)에 존재하여 전이 타임스탬프 불변식을 파괴함).
  2. `task_manager.py:507`의 `new_state = TaskState.FINISHED if (success_count > 0 or fail_count == 0) else TaskState.FAILED` 조건 때문에, 10건 중 1건만 성공하고 9건이 실패해도, 혹은 집계 이전 단계 크래시로 `success_count == 0, fail_count == 0`이어도 태스크가 `FINISHED`(성공)로 둔갑한다.
* **조치 방향**: `_ALLOWED_TRANSITIONS[TaskState.PAUSED]`에 `TaskState.READY`를 추가하고 강제 대입 우회를 제거하며, 완료 판정을 `fail_count == 0 and success_count > 0`으로 교정한다.

#### **[C-8] [P1] URL 부분 문자열 매칭(`in`)으로 인한 이종 태스크 상태 오염**

* **대상 파일**: `minint/control/download_coordinator.py:75, 326`, `minint/ui/main_window.py:2740, 2884, 2944, 3005, 3150, 4174`, `minint/pipeline/progress_emitter_service.py:228` [P1] (@65868c2 실측 9곳)
* **증상 / 결함 내용**: 태스크 매칭 시 `if t.url == u or (u and (t.url in u or u in t.url)):` 패턴을 사용하여, 채널 홈 URL(`https://www.youtube.com/@foo`)과 탭 URL(`https://www.youtube.com/@foo/videos`) 또는 쿼리 변형 URL이 동시에 큐에 있을 때 서로 부분 문자열 조건이 참이 되어 엉뚱한 태스크 카드의 상태·진행률을 덮어쓴다.
* **조치 방향**: 부분 문자열 `in` 비교를 전면 제거하고 `task_id` 직접 전달 또는 정규화된 URL 완전 일치(`==`)만 사용한다.

#### **[C-9] [P2] 도달 불가능한 무결성 체크 죽은 분기 및 상수 중복 선언**

* **대상 파일**: `minint/ui/main_window.py:2487-2508`, `minint/infra/components_registry.py:291, 306` [P2]
* **증상 / 결함 내용**: `main_window.py:2487`의 `if getattr(self, "_deps_failed", []):` 블록이 `:2491`에서 무조건 `return`하므로, `:2500`의 동일한 `if getattr(self, "_deps_failed", []):` 분기(무결성 실패 로그 발행)는 데드코드다. 또한 `components_registry.py:291, 306`에 `_FFMPEG_BREW_API`가 중복 정의되어 있다.
* **조치 방향**: `:2500-2508`의 알림 로직을 `:2491` `return` 이전으로 병합하고 중복 상수를 제거한다.

#### **[C-10] [P2] 소스 텍스트 파싱 눈속임 테스트(42건, §3-37 위반) 및 414건의 무음 `pass`**

* **대상 파일**: `tests/test_analyze_state.py:249, 272`, `tests/test_coordinator.py:238, 324, 367, 407, 486` 외 35곳 [P2]
* **증상 / 결함 내용**: 행동 검증 대신 `inspect.getsource(...)`나 `Path(...).read_text()`로 문자열 존재 여부만 검사하여 `C-3`, `C-4` 같은 실제 런타임 결함을 통과시키는 거짓 그린(Sham test)이 42건 존재한다.
* **조치 방향**: 가드레일 §3-37에 따라 fake/spy 기반 런타임 행동 단언 테스트로 전환한다.

---

### 3.2 Axis 2: Readability & Simplicity (가독성 및 단순성 — 48 / 100점)

* **전수 AST 정량 지표** (`minint/` 112개 + `main.py` 1개 = 113개 모듈, 40,748 LOC @65868c2):
  * **1,000줄 초과 파일 수**: **5개** (@65868c2: `main_window.py` 5,475줄, `log_console.py` 1,667줄, `media.py` 1,627줄, `task_card_text.py` 1,410줄, `download_coordinator.py` 1,244줄) → **추가 감점 −8점**
  * **80줄 초과 함수 수**: **71개** (300줄 초과 3개, 200~299줄 6개, 100~199줄 31개, 81~99줄 31개)
  * **파라미터 >6개 함수 수**: **21개** (`self`/`cls` 제외; 포함 시 35개, 최다 12개 `DownloadWorker.__init__`)
  * **제어 흐름 중첩 깊이(depth) >4 함수 수**: **61개** (최대 depth **12**: `_on_card_action_requested`, depth **10**: `_on_batch_action`)
  * **함수 내부 중첩 `def` 수**: **59개** (최장 90줄: `provisioning/downloader.py:172 sync_download`)
  * **Top-10 최장 함수**:
    1. `minint/control/download_coordinator.py:227-616` `_start_download` (**390줄**, depth 7)
    2. `minint/pipeline/finalizer_handler.py:144-480` `finalize` (**337줄**, depth 5)
    3. `minint/ui/main_window.py:3318-3629` `_render_concise` (**312줄**, depth 6)
    4. `minint/workers/analyzer.py:637-929` `AnalyzeWorker.run` (**293줄**, depth 5)
    5. `minint/ui/dialogs/settings.py:175-433` `SettingsDialog.init_ui` (**259줄**, depth 3)
    6. `minint/infra/updater.py:304-560` `_check_deps_uncached` (**257줄**, 내부 `def` 6개)
    7. `minint/pipeline/classifier_service.py:228-465` `classify` (**238줄**, depth 5)
    8. `minint/ui/main_window.py:2830-3064` `on_analyze_success` (**235줄**, depth 7)
    9. `minint/pipeline/target_downloader/chzzk.py:17-221` `_http_download` (**205줄**, depth 8)
    10. `minint/pipeline/live_recorder_handler.py:589-782` `record_live_stream` (**194줄**, 내부 `def` 2개)

#### **[R-1] [P1] 주석-코드 정반대 드리프트 및 폐기된 `ytdlp/binary.py` 경로 잔존**

* **대상 파일**: `minint/infra/updater.py:34, 571-574, 712-716`, `minint/infra/provisioning/planner.py:285-295`, `minint/infra/ytdlp/binary.py:1-342` [P1]
* **증상 / 결함 내용**: `updater.py:34` 주석은 `verify_deps_integrity 캐싱 — **제거했다** (ADR-019)`라고 단언하지만 바로 다음 줄에 `_DEPS_INTEGRITY_CACHE` 사전을 선언하고 `:573, :695`에서 캐시 분기를 실행한다. 또한 ADR-016으로 yt-dlp가 whl 인프로세스 방식으로 전환되었음에도 `updater.py:714`와 `planner.py:286`은 폐기된 `ytdlp/binary.py`(342줄)의 바이너리 경로를 참조한다.
* **조치 방향**: 주석과 실제 캐시 불변식을 일치시키고, 프로덕션 내 `ytdlp.binary` 참조 2곳을 정리한 뒤 죽은 `binary.py`를 제거한다.

#### **[R-2] [P1] `main_window.py` G-1 분리 미완으로 인한 `_needs_pot`·`_is_same_batch` 100% 중복 정의**

* **대상 파일**: `minint/ui/main_window.py:118-132, 197-209` vs `minint/control/download_coordinator.py:32-59` [P1]
* **증상 / 결함 내용**: `# [E1 단일화] 3곳에 복사되던 판정식을 단일 진실로 통합한다`라는 주석까지 포함하여 `_needs_pot`과 `_is_same_batch`가 두 파일에 100% 동일하게 복제되어 있다.
* **조치 방향**: 단일 모듈(`download_coordinator` 또는 `core`)에만 정의하고 import하여 재사용한다.

#### **[R-3] [P2] 뷰 렌더러(`_render_concise`, 312줄) 내부에 침투한 도메인 상태머신 전이**

* **대상 파일**: `minint/ui/main_window.py:3318-3629` [P2]
* **증상 / 결함 내용**: 콘솔 로그 렌더 콜백(`_render_concise`)이 `SKIP`/`DONE`/`FAIL`/진행률 이벤트를 파싱해 `DownloadTask` 상태 전이, `os.path.getsize` 파일 크기 측정, 에러 코드 기록, 배치 카드 리프레시를 직접 수행한다.
* **조치 방향**: 상태 전이와 메타데이터 갱신을 `TaskManager` 이벤트 핸들러로 이관하고 뷰는 상태 변경 신호만 구독하도록 분리한다.

#### **[R-4] [P2] 카드/배치 액션 핸들러의 9-분기 `if/elif` 사슬 및 극단적 중첩(depth 12 / 10)**

* **대상 파일**: `minint/ui/main_window.py:1236-1383` (`_on_card_action_requested`), `:1385-1550` (`_on_batch_action`) [P2]
* **조치 방향**: `CardActionCoordinator`(Phase G `G-CARD`)로 분리하고 `ACTION_HANDLERS: dict[str, Callable]` 디스패처 테이블로 평탄화한다.

#### **[R-5] [P2] `_start_download`(390줄) 및 `finalize`(337줄) 초장문 오케스트레이션**

* **대상 파일**: `minint/control/download_coordinator.py:227-616`, `minint/pipeline/finalizer_handler.py:144-480` [P2]
* **조치 방향**: `_start_download`에서 슬롯 계산·초기 카드 시드 헬퍼를 분리하고, `finalize`의 라이브/VOD × 취소/일시중지/실패/완료 8갈래 분기를 `_build_slot_terminal_event()` 순수 헬퍼로 추출한다.

#### **[R-6] [P2] `ConciseLogConsole.append`(124줄)의 13-파라미터 나열 및 중복 변환**

* **대상 파일**: `minint/ui/log_console.py:378-501, 503, 742, 1126` [P2]
* **증상 / 결함 내용**: 13개 인자가 5개 렌더 메서드를 관통하며 수동 전달되고 `:406`과 `:436`에 `clean_msg = str(msg)`가 중복 대입된다.
* **조치 방향**: `ConsoleEntry` dataclass로 렌더 인자를 번들화하고 중복 대입을 제거한다.

#### **[R-7] [P2] 대형 중첩 함수(`nested def` 59개)로 인한 가독성·단위 테스트 저해**

* **대상 파일**: `minint/infra/provisioning/downloader.py:172` (`sync_download` 90줄), `minint/workers/analyzer.py:434` (`_enrich_entries` 내부 6개), `minint/infra/updater.py:304, 563` (내부 10개) [P2]
* **조치 방향**: 클로저 상태 캡처를 명시적 인자로 전환하고 모듈/클래스 수준 private 메서드로 호이스팅한다.

#### **[R-8] [P2] `core/media.py`(1,627줄) 표 조판 클로저 4중 복제 및 `format_picker_overlay.py` 렌더 40줄 복제**

* **대상 파일**: `minint/core/media.py:920-1288`, `minint/ui/components/format_picker_overlay.py:494-552, 837-879` [P2]
* **조치 방향**: `todo.md` I-1' 계획에 따라 표 조판부를 `core/media_tables.py`로 분리하면서 `_TableBuilder`로 통합하고, `render_to_console`은 부모 클래스의 `_mount_table` 템플릿 메서드로 합친다.

#### **[R-9] [P2] `infra/provisioning/` 4개 클래스의 `_emit` 보일러플레이트 복제**

* **대상 파일**: `minint/infra/provisioning/planner.py:73`, `installer.py:113`, `committer.py:92`, `executor.py:483` [P2]
* **조치 방향**: 공통 `emit_provisioning_event()` 헬퍼 1개로 통합한다.

#### **[R-10] [P2] 피봇 이후 고아가 된 위젯 모듈 2종(`task_card.py`, `task_list_view.py`) 및 미사용 `LOG_COLOR_QUEUE` 방치**

* **대상 파일**: `minint/ui/components/task_card.py` (255줄), `minint/ui/components/task_list_view.py` (131줄), `minint/ui/theme.py:232` [P2]
* **조치 방향**: 프로덕션 호출자가 0건인 고아 위젯 2종(386줄)과 `LOG_COLOR_QUEUE` 상수를 제거하고 `main_window.py:1553` docstring을 현행 `ConciseLogConsole` 기준으로 갱신한다.

#### **[R-11 ~ R-14] [P3] 경미한 코드 위생 개선 후보 (4건)**

* **R-11**: `minint/infra/provisioning/executor.py:794-805, 838-849` — 6줄짜리 `# [ADR-016]` 주석 2연속 복붙 제거 및 `tar.gz`/`tar.xz` 분기 통합.
* **R-12**: `minint/ui/task_card_text.py:1-1410` — `todo.md` I-2'에 따라 배치 조판부를 `ui/task_card_batch.py`로 분리.
* **R-13**: `minint/ui/main_window.py:433-539` — `GateState` 호환용 getter/setter property 14개(107줄) 제거 및 `_gate_state` 직접 참조.
* **R-14**: `minint/core/diagnostics/log_emitter_service.py:349-405` — `format_log_line`의 deprecated `spec` 및 미사용 `stage`/`status` 인자 정리.

---

### 3.3 Axis 3: Architecture (아키텍처 및 결합도 — 11 / 100점)

* **계층 간 Import Edge 매트릭스** (`TYPE_CHECKING` 제외, 정적 AST + 런타임 `importlib` 전수 합산):

| 출발 \ 도착 | `ui` | `control` | `workers` | `pipeline` | `core` | `infra` | 위반 그룹 수 (src파일→dst계층) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`main.py`** | 1 | 0 | 0 | 0 | **2** | **3** | 2그룹 (`main.py` → `core`, `infra` 직접 침투) |
| **`ui/`** (21) | 79 | 9 | **1** | **7** | 77 | **14** | 3그룹 (계층 스킵: `workers` 1, `pipeline` 1, `infra` 3파일) |
| **`control/`** (10) | **16** | 4 | 3 | **6** | 48 | 28 | 3그룹 (**금지 `control→ui` 2파일**, 스킵 `control→pipeline` 1파일) |
| **`workers/`** (4) | 0 | 0 | 0 | 8 | 28 | 13 | 0그룹 |
| **`pipeline/`** (17) | 0 | 0 | 0 | 48 | 53 | 17 | 0그룹 |
| **`core/`** (21) | 0 | 0 | 0 | 0 | 48 | **5** | 2그룹 (**금지 `core→infra` 2파일**: `client_opts`, `cookies`) |
| **`infra/`** (38) | 0 | 0 | 0 | 0 | **69** | 146 | 10그룹 (상향 `infra→core` 23파일 / 10개 서브패키지 그룹) |

*(총 20개 위반 그룹 × −2점 = **−40점**; `infra→core` 문서 역전을 제외한 순수 하향 위반 10개 그룹만 적용 시에도 −20점)*

#### **[A-1] [P1] 부트스트랩 POT 좀비 회수 데드코드 방치 (`main.py:38-45`, `C-6`과 동일)**

* **조치 방향**: `from minint.core.diagnostics import raw_log_handler`로 교정하거나 `main_window.py:627` 단일 오너로 통합.

#### **[A-2] [P1] `DownloadCoordinator`의 역방향 UI 의존(`control → ui` 15건) 및 극단적 Feature Envy (`win.*` 135회 @65868c2)**

* **대상 파일**: `minint/control/download_coordinator.py:360, 471, 504, 517, 549, 592, 612, 638, 761, 968, 1035, 1074, 1114, 1138, 1194` [P1]
* **증상 / 결함 내용**: Phase G-1 분리 시 `MainWindow`의 다운로드 메서드를 물리적으로만 `control/`로 옮기면서 상태 소유권과 뷰 호출을 분리하지 않았다. 그 결과 `download_coordinator.py`가 `minint.ui.task_card_console` 및 `task_card_text`를 **15회 역방향 import**하고, `win.<attr>`을 **135회(@65868c2 실측, 고유 속성·메서드 41개)** 직접 읽고 쓰며, `minint.pipeline.*`도 6회 직접 import한다. 복잡도가 제거되지 않고 양방향 강결합으로 재배치(Relocated Complexity)되었다.
* **조치 방향**: 다운로드 세션 상태(`_dl_epoch`, `_last_dl_*`, `_pending_download`)를 `DownloadCoordinator` 고유 필드로 완전 이관하고, `task_card_console` 직접 호출은 `EventBus` 이벤트 또는 View Protocol 콜백으로 의존성을 역전시킨다.

#### **[A-3] [P1] ADR-LOC(1,000행 강제 한도) 5개 모듈 돌파 및 `MainWindow` 초거대 God Object화**

* **대상 파일**: `minint/ui/main_window.py` (5,475행 / 143메서드 @65868c2), `minint/ui/log_console.py` (1,667행), `minint/core/media.py` (1,627행), `minint/ui/task_card_text.py` (1,410행), `minint/control/download_coordinator.py` (1,244행) [P1]
* **조치 방향**: `todo.md` Phase I(`media_tables.py`, `task_card_batch.py`) 및 Phase G 분할을 수행하되, `win` 속성 침투 없이 독립 상태 모델을 먼저 분리한다.

#### **[A-4] [P1] `core → infra` 정적(2건)·런타임 `importlib`(3건) 역참조**

* **대상 파일**: `minint/core/client_opts.py:25, 141, 147, 172`, `minint/core/cookies.py:57` [P1]
* **증상 / 결함 내용**: 기존 `importlib.import_module` 우회 3건에 더해, `client_opts.py:141, 147`에 `from minint.infra.ytdlp.pinned_cookies import snapshot_pinned_cookies, snapshot_path` 정적 역참조 2건이 추가되어 Core 순수성(§1.1)이 깨졌다.
* **조치 방향**: 바이너리 경로 및 쿠키 스냅샷 생성은 `pipeline/` 또는 `infra/`에서 선행 수행하고, `core/client_opts.py`에는 해석된 경로 문자열만 인자로 주입한다.

#### **[A-5] [P2] `infra → core` 대량 의존(69건)과 아키텍처 문서 간 계층 정의 역전**

* **대상 파일**: `docs/architecture/core_pipeline_architecture.md:30-35` vs `minint/infra/*` (23개 파일) [P2]
* **조치 방향**: `core_pipeline_architecture.md`의 계층 다이어그램을 `design_philosophy.md` §1.1과 일치하도록 `Core (Layer 0: Foundation/Kernel) ← Infra (Layer 1: External Adapters)`로 정정한다.

#### **[A-6] [P2] `infra/watchdog.py:17`의 `PySide6.QtCore` 직접 상속**

* **대상 파일**: `minint/infra/watchdog.py:17, 31` [P2]
* **조치 방향**: `LivenessWatchdog`에서 `QObject`/`Slot`을 제거하여 순수 Python 클래스로 격리한다.

#### **[A-7] [P2] `EventBus` 미사용 이벤트(`PotState`) 잔존 및 `event_bus_map.md` 드리프트**

* **대상 파일**: `minint/core/event_bus.py:92`, `docs/architecture/event_bus_map.md:257-263` [P2]
* **증상 / 결함 내용**: `PotState`는 발행 0건·구독 0건인 데드 이벤트이며, 문서는 삭제된 `PotProgress`를 기재하고 실제 구독 중인 `StaleFound`, `PotStatus`, `StartupUnlocked`를 "미구독"으로 오기재하고 있다.
* **조치 방향**: `PotState`를 삭제하고 `event_bus_map.md`를 실측 기준으로 동기화한다.

#### **[A-8] [P2] `MainWindow`의 하위 계층 직접 침투 (`ui → workers/pipeline/infra` 22건)**

* **대상 파일**: `minint/ui/main_window.py:52-58, 73, 627, 1023, 3855...`, `minint/ui/dialogs/cookie.py:13`, `minint/ui/theme.py:33` [P2]
* **조치 방향**: `UpdateWorker`·`DependencyOrchestrator` 구동을 `StartupCoordinator`로 이관하고 `batch_id_from_slot`은 `core/`로 이동한다.

#### **[A-9] [P2] `control/integrity_notice.py:119`의 UI 역참조 및 런타임 순환 참조**

* **대상 파일**: `minint/control/integrity_notice.py:119`, `minint/ui/dialogs/settings.py:82` [P2]
* **증상 / 결함 내용**: `main_window → integrity_notice → ui.dialogs → settings → main_window(AppState)` 런타임 순환 고리를 형성한다.
* **조치 방향**: `AppState`를 `control/gate_state.py`(또는 `core/`)로 이동하고 다이얼로그 호출을 UI 계층으로 올린다.

#### **[A-10 ~ A-11] [P3] 방어적 위임 래퍼 중복(11곳) 및 `pot_provider_service.py` 파사드 잔존**

* **A-10**: `minint/ui/main_window.py:1811, 1817, 1823, 3932...` — `getattr(self, "download_coord", None) or DownloadCoordinator(self)` 11곳 중복을 단일 프로퍼티로 통합.
* **A-11**: `minint/infra/pot_provider_service.py:1-29` — 단순 재수출 파사드를 제거하고 호출부 4곳을 원천 모듈로 직결.

---

### 3.4 Axis 4: Security (보안 및 하드닝 — 39 / 100점)

* **전수 보안 인벤토리 집계**:
  * **Subprocess / OS 실행 총 30건** (`shell=True` **0건**, 앱 고정 경로 8건, bare 미디어 바이너리 5건, bare OS 유틸리티 16건, 스크립트 1건)
  * **네트워크 다운로드 총 22건** (바이너리·코드 수급 4건 중 Homebrew bottle 1건만 SHA256 fail-closed, **나머지 3건은 무해시/fail-open**)
  * **아카이브 / SQLite / TLS**: `infra/archiver.py`를 통한 Zip/Tar Slip 방어 양호, `pinned_cookies.py` SQLite 쿼리 안전, TLS 검증 우회(`CERT_NONE`) 0건.

#### **[S-1] [P0] 라이브·폴더 메타데이터 미살균 경로 탈출 (Arbitrary File Write)**

* **대상 파일**: `minint/pipeline/live_recorder_handler.py:51-62, 108-113, 680`, `minint/pipeline/target_downloader/naming.py:20-61` [P0]
* **증상 / 공격 시나리오**: `_cap_live_basename`이 `fit_filename_stem`으로 바이트 길이만 자르고 경로 구분자(`/`, `\`)나 `..`를 살균하지 않은 채 `template % {**info, "title": title}`로 파일명을 조립한다. 업로더가 방송 제목이나 채널명에 `../../.bashrc` 등을 포함하면 `download_path` 상위로 탈출하여 `:680`의 `open(out_file, "wb")`가 임의 파일을 덮어쓴다. `naming.py:20`의 치지직 `title`은 `re.sub(r'[\\/:*?"<>|]+', "_", ...)`로 살균되나, `cid`/`chan`(`:21-27`)은 미살균이고 `.`이 블랙리스트에 없어 `..`가 통과한다. 라이브 본체(`live_recorder_handler`)는 무살균이므로 P0 판정은 유지된다.

```python
# minint/pipeline/live_recorder_handler.py:58-62, 108-111
title = fit_filename_stem(str(info.get("title") or "live"), ...)
return template % {**info, "title": title}
out_file = os.path.join(ctx.cfg["download_path"], _cap_live_basename(get_filename_template(ctx.cfg), info))
```

* **조치 방향**: 모든 외부 메타데이터 필드(`title`, `uploader`, `id`, `channel_name`, `cid`)에 금지문자 정규식 살균(`re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", val)`) 및 `..` 제거를 적용하고, `Path(out_file).resolve().is_relative_to(Path(dl_dir).resolve())` 검증을 강제한다.

#### **[S-2] [P0] 프로덕션 `main()` 내 무인증 로컬 TCP `eval()` 백도어 상시 기동 (Local RCE)**

* **대상 파일**: `minint/ui/main_window.py:5450-5461`(@65868c2), `scripts/app_pilot_hook.py:38-43, 89-92, 163-167` [P0]
* **증상 / 공격 시나리오**: `main_window.py:5450-5461`(@65868c2)의 `main()` 함수가 환경변수 가드 없이 기동 시 무조건 `QtPilotHook(win)`을 로드하여 `127.0.0.1:49152` TCP 포트를 리슨한다. `app_pilot_hook.py:163-167`은 수신된 JSON의 `action == "eval"`에 대해 무인증으로 `eval(code, env)`를 실행하므로, 동일 PC의 비특권 프로세스나 브라우저/로컬 스크립트가 포트 49152로 패킷을 보내 즉시 임의 코드를 실행(RCE)할 수 있다.

```python
# minint/ui/main_window.py:5450-5451 (@65868c2)
from app_pilot_hook import QtPilotHook
win._pilot_hook = QtPilotHook(win)
# scripts/app_pilot_hook.py:163,167 (@65868c2·HEAD 동일)
elif action == "eval":
    res = eval(code, env)
```

* **조치 방향**: 프로덕션 `main()`에서 기본 로드를 즉시 제거(`os.environ.get("MININT_ENABLE_PILOT") == "1" and not config.is_frozen()` 이중 가드)하고, `app_pilot_hook.py`에서 `eval` 액션을 삭제한다.

#### **[S-3] [P1] 무해시(Fail-Open) 바이너리·소스 수급 및 `npm ci` 스크립트 실행**

* **대상 파일**: `minint/infra/provisioning/downloader.py:173, 238-246`, `minint/infra/provisioning/verifier.py:41-42, 62-71`, `minint/infra/pot_server_service.py:540, 602`, `minint/infra/ytdlp/binary.py:101, 262-273` [P1]
* **증상 / 공격 시나리오**: `downloader.py`와 `verifier.py`는 `expected_sha256`이 `None`일 때 해시 검증을 건너뛰고(fail-open) `chmod 0o755` 후 바이너리를 즉시 실행한다. 또한 `pot_server_service.py:602`는 `bgutil` 소스 zip을 타임아웃·해시 검증 없이 `urlretrieve`로 받은 뒤 `--ignore-scripts` 없이 `npm ci`를 실행하여 악성 `postinstall` 스크립트 실행에 노출된다.
* **조치 방향**: `expected_sha256` 누락 시 즉시 거부(fail-closed)하고, `bgutil` 릴리스 아카이브 SHA-256 핀 고정 및 `npm ci --ignore-scripts`를 강제한다.

#### **[S-4] [P1] 공유 임시 디렉터리(`/tmp/minint-cookies-pinned.txt`) 내 전 도메인 브라우저 쿠키 평문 고정 덤프**

* **대상 파일**: `minint/infra/ytdlp/pinned_cookies.py:105-110, 141, 159-178` [P1]
* **증상 / 공격 시나리오**: macOS Keychain / Windows DPAPI로 복호화한 Chrome의 **모든 사이트 쿠키**(금융·포털·세션 토큰 포함, `SELECT host_key, name, value, encrypted_value ... FROM cookies`)를 도메인 필터링 없이 공유 임시폴더 고정 경로(`/tmp/minint-cookies-pinned.txt`)에 기본 umask(`0o644`)로 평문 저장하며 앱 종료 후에도 삭제하지 않는다.
* **조치 방향**: 저장 경로를 `writable_base()` 하위 전용 디렉터리(`0o700`)로 이동하고 `os.open(..., 0o600)` 권한을 강제하며, SQL 쿼리에 대상 도메인 화이트리스트(`youtube.com`, `google.com`, `naver.com`) 필터와 종료 시 삭제(cleanup)를 적용한다.

#### **[S-5] [P1] Bare `ffmpeg`/`ffprobe` PATH 의존 실행(8곳) 및 `media.py` 타임아웃 누락**

* **대상 파일**: `minint/pipeline/live_recorder_handler.py:114, 210, 217, 300, 302`, `minint/pipeline/target_downloader/chzzk.py:420`, `minint/core/media.py:1557, 1560`, `minint/pipeline/target_downloader/youtube_vod.py:130-135` [P1]
* **조치 방향**: 모든 호출부를 `components_registry.ffmpeg_exe()`(및 형제 `ffprobe`) 절대 경로로 고정하고 `core/media.py:1560`에 `timeout=120`을 부여한다.

#### **[S-6] [P2] 임시 파일 파생 경로 TOCTOU 및 CLI `--cookies` 경로 로깅**

* **대상 파일**: `minint/pipeline/live_recorder_handler.py:203-209`, `minint/infra/ytdlp/runner_service.py:164, 467-478` [P2]
* **조치 방향**: `staging = thumb_path + f".{ext}"` 대신 `TemporaryDirectory(dir=os.path.dirname(audio_path))` 내부 경로를 사용하고, CLI 명령 로깅 시 `--cookies` 인자 값을 마스킹한다.

#### **[S-7] [P2] 시스템 유틸리티 서브프로세스 6곳 `timeout` 누락 및 프로세스명 대조 없는 `os.kill(pid, 9)`**

* **대상 파일**: `minint/infra/pot_server_service.py:259, 266, 274, 279, 301, 309`, `minint/infra/os_platform.py:96` [P2]
* **조치 방향**: `lsof`·`netstat`·`taskkill`·`ps`·`xattr` 호출에 `timeout=5`를 부여하고, `kill_process_on_port(:279)` 수행 전 커맨드라인(`bgutil`/`node`) 일치 여부를 확인한다.

#### **[S-8] [P3] 외부 HTTP 응답 `resp.read()` 크기 상한 부재**

* **대상 파일**: `minint/pipeline/live_recorder_handler.py:199-200`, `minint/core/chzzk_client.py:43, 51, 349` [P3]
* **조치 방향**: `resp.read(MAX_BYTES + 1)`로 응답 크기 상한(썸네일 10MB, API/m3u8 5MB)을 적용한다.

---

### 3.5 Axis 5: Performance (성능 및 반응성 — 59 / 100점)

* **Hot-Path 인벤토리**:
  * **주기적 타이머 / 틱**: `QTimer` 10개소 + 워커 진행률 방출 주기 **10Hz (0.1s)** (`progress_emitter_service.py:135`, `live_recorder_handler.py:44`) → 동시 5워커 구동 시 GUI 스레드로 **초당 50회** 시그널 유입.
  * **GUI 스레드 동기 블로킹 호출**: 총 **11개소** (`server_ping` 1.0s, `probe_server` 최대 3.0s, `verify_deployment` 전체 바이너리 SHA-256 해싱, `_DEPS_INTEGRITY_TTL = 0.0` 무캐시 파일 stat, `QThread.wait` 7곳 등).

#### **[P-1] [P0] 카드 마감/삭제·피커 이동 시 전체 `reflow()` 폭풍 및 10Hz 배치 틱 `O(V²)` 중복 연산**

* **대상 파일**: `minint/ui/log_console.py:423-434, 548-561, 691-705`, `minint/ui/task_card_console.py:36-55, 81-88, 173-201`, `minint/ui/task_card_text.py:487, 580-607, 658-704` [P0]
* **증상 / 비용 산정** (가정: 동시 5워커 × 10Hz = 초당 50틱, 콘솔 버퍼 4,000줄, 배치 항목 V=200개):
  1. **마감/삭제 4연속 `reflow()`**: `finalize_task_card` 또는 `remove_task_card` 호출 시 `#l1..#l4` 4개 줄을 루프로 돌며 매 줄마다 `log_console.py:433` / `:700`(@65868c2 실측)에서 전체 `reflow()`를 호출한다. 카드 1개 마감/삭제에 `4 × 4,000 = 16,000`개 블록 재생성 및 `horizontalAdvance` 폭 계산이 폭발한다.
  2. **피커 이동 전체 `reflow()`**: 포맷/엔트리 피커에서 화살표 키를 1회 누를 때마다 `replace_component?(:560)`가 무조건 전체 `reflow()`(4,000블록 재삽입)를 실행한다.
  3. **10Hz 배치 틱 중복 조판 및 `O(V²)` 스캔**: `refresh_batch_card`가 매 틱 `render_batch_card`를 2회 호출(`task_card_console.py:37` + `batch_card_spans:487` 내부)하여 `_batch_progress`를 틱당 4회(초당 200회 × 200항목 = 초당 40,000회 멤버 스캔) 실행하고, `_batch_selected_videos:589`의 `u not in out` 선형 검색으로 틱당 `O(V²)`(40,000회 문자열 비교)을 수행한다.

```python
# minint/ui/log_console.py:423-434 (@65868c2, `reflow()` 호출은 :433)
if index in self._progress_lines.values() and not is_progress:
    self._progress_lines = {k: v for k, v in self._progress_lines.items() if v != index}
    self.reflow()  # #l1..#l4 마감 루프에서 4회 연속 전체 문서 재구축!
    return
```

* **조치 방향**:
  1. `log_console.py:423-434`의 진행줄 마감 및 줄 수가 동일한 `replace_component?(:548)`는 `reflow()` 대신 `_surgical_progress`와 동일한 `QTextCursor` 블록 제자리 치환으로 처리하고, 다중 줄 삭제는 일괄 제거 후 `reflow()`를 1회만 호출하는 배치 API(`remove_components(ids)`)로 전환한다.
  2. 배치 진행 틱에서는 단일 카드(`update_task_bar`)와 동일하게 `#l3` 1줄만 갱신하고, `_batch_selected_videos:589`의 중복 검사를 `seen: set[str]`으로 교체한다.

#### **[P-2] [P1] `TuiGridOverlay.paint`에서 피커 오픈 시 매 `paintEvent`마다 문서 전체(4,096블록) 순회 및 뷰포트 전체 `QImage` 합성**

* **대상 파일**: `minint/ui/tui_grid.py:182-235, 315-356` [P1]
* **증상 / 비용 산정**: 피커 활성 상태에서 `_matched_picker_run?(:194)`이 가시 영역이 아닌 `doc.begin()`부터 문서 끝(최대 4,096블록)까지 매 `paintEvent`(초당 50회 → 초당 200,000블록)마다 순회하며, 매번 뷰포트 크기의 오프스크린 `QImage` 버퍼(약 2.8MB)를 투명 초기화 후 전체 블릿한다.
* **조치 방향**: `_matched_picker_run` 순회 범위를 `_first_visible_block()`~뷰포트 하단으로 제한하고, 오프스크린 `QImage` 대신 위젯 `QPainter`에 클리핑 영역만 직접 그린다.

#### **[P-3] [P1] GUI 스레드 동기 네트워크 핑(최대 1~3초 정지), 배포판 전체 SHA-256 해싱 및 무캐시 무결성 검사**

* **대상 파일**: `minint/control/download_coordinator.py:883`, `minint/control/pot_coordinator.py:549`, `minint/ui/main_window.py:1992, 2424`, `minint/infra/updater.py:49` [P1]
* **조치 방향**: `verify_deployment()`를 백그라운드 워커로 분리하고, `_wait_pot_if_needed()`의 동기 `server_ping()`을 상태 플래그 조회 또는 워커 스레드 내부 호출로 이동하며, `_DEPS_INTEGRITY_TTL`에 이벤트 기반 캐시 무효화를 도입한다.

#### **[P-4] [P2] 단일 태스크 10Hz 진행 틱마다 4줄 전체 이중 조판 및 `_task_col_widths` 3중 재계산**

* **대상 파일**: `minint/ui/task_card_console.py:158-170`, `minint/ui/task_card_text.py:466-484, 1024-1055` [P2]
* **조치 방향**: `#l3` 전용 렌더러 `render_task_l3(task)`를 분리하여 진행 틱에서 L1·L2·L4 및 포맷 폭 재계산을 건너뛴다.

#### **[P-5] [P2] 매 로그 이벤트마다 `os.makedirs` + 파일 `open`/`close` 및 `sys._getframe` 스택 역추적**

* **대상 파일**: `minint/core/diagnostics/log_history.py:29-44`, `minint/core/diagnostics/raw_log_handler.py:38-82, 353-358` [P2]
* **조치 방향**: `log_history.py`에서 영속 파일 핸들(`buffering=1`)을 유지하고, `_resolve_caller_metadata`에 코드 객체(`f_code`) 캐시를 도입한다.

#### **[P-6] [P2] `TaskManager` 완료 태스크 무제한 누적, `O(N×M)` URL 중복 검사 및 타임아웃 프로브 스레드 누수**

* **대상 파일**: `minint/control/task_manager.py:65-70`, `minint/ui/main_window.py:1633-1639`, `minint/workers/analyzer.py:606-635` [P2]
* **조치 방향**: `TaskManager`에 URL/video_id 해시 인덱스(`set[str]`)와 완료 태스크 보관 상한을 두고, `_probe_one` 추출기에 취소 훅을 연결한다.

#### **[P-7] [P3] `_elide_line` 문자 단위 `horizontalAdvance` 루프 및 핫패스 미컴파일 정규식**

* **대상 파일**: `minint/ui/log_console.py:1460-1481`, `minint/infra/po_client.py:93`, `minint/ui/components/action_bar.py:228-229` [P3]
* **조치 방향**: `fm.elidedText(text, Qt.TextElideMode.ElideRight, budget_px)`로 대체하고 정규식을 모듈 상수로 사전 컴파일한다.

---

## 4. 정비 및 정상화 로드맵 (Action Items / Next Steps)

| 우선순위 | ID | 작업 항목 (과제명) | 대상 모듈 | 조치 상태 | 목표 결과 |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **P0** | `S-2` | 프로덕션 `main()` 내 `QtPilotHook` 상시 기동 차단 및 `eval` 제거 | `ui/main_window.py`, `scripts/app_pilot_hook.py` | 대기 | 로컬 TCP 49152 RCE 백도어 즉시 제거 |
| **P0** | `S-1` | 라이브/치지직 파일명·폴더명 메타데이터 살균 및 `is_relative_to` 가드 | `pipeline/live_recorder_handler.py`, `naming.py` | 대기 | `..` 및 구분자 탈출 원천 차단 |
| **P0** | `C-1` | `try` 진입 전 `skip_targets = []` 및 `staging = ""` 초기화 | `workers/downloader.py`, `live_recorder_handler.py` | 대기 | `finally` 내 `UnboundLocalError` 0건 |
| **P0** | `C-2` | `DownloadContext.failed_targets` 정식 필드 선언 및 `flatten.py` 연결 | `pipeline/dl_context.py`, `flatten.py` | 대기 | 플레이리스트 전개 실패 유실 0건 |
| **P0** | `P-1` | 카드 마감/삭제·피커 교체 시 제자리 블록 치환 전환 및 배치 틱 `#l3` 단일 갱신 | `ui/log_console.py`, `task_card_console.py`, `task_card_text.py` | 대기 | 마감/피커 이동 시 전체 `reflow()` 0회, `O(V)` 스캔 |
| **P1** | `S-4` | 브라우저 쿠키 스냅샷 `0o600` 전용 경로 격리 + 도메인 화이트리스트 + 종료 삭제 | `infra/ytdlp/pinned_cookies.py` | 대기 | 공유 `/tmp` 전 도메인 평문 쿠키 노출 0건 |
| **P1** | `S-3`, `S-5` | 바이너리 수급 fail-closed(`expected_sha256` 필수), `npm ci --ignore-scripts`, `ffmpeg_exe()` 고정 | `provisioning/downloader.py`, `verifier.py`, `pot_server_service.py`, `media.py` 외 | 대기 | 무해시 실행 0건, bare `ffmpeg` 0건 |
| **P1** | `C-3`~`C-8`, `A-1` | `SessionState` 인덱싱 호환, `ctx.v_spec` 복원, 빈 `entries` 가드, `main.py:38` 수리, `PAUSED→READY` 전이 등록, URL `in` 매칭 제거 | `downloader.py`, `youtube_vod.py`, `analyzer.py`, `main.py`, `task_model.py`, `task_manager.py` | 대기 | 에러/상태 전이/POT 승격 정상 동작 |
| **P1** | `A-2`~`A-4`, `R-1`~`R-2` | `DownloadCoordinator`의 `control→ui` 역참조/중복 함수 제거, `core→infra` 의존성 역전, `updater.py` 주석·데드 `binary.py` 정리 | `download_coordinator.py`, `main_window.py`, `client_opts.py`, `updater.py` | 대기 | 금지 계층 역참조 0건, 중복 함수 제거 |
| **P1** | `P-2`, `P-3` | `TuiGridOverlay` 가시 블록 한정 순회 및 GUI 스레드 동기 핑/해싱 백그라운드 분리 | `ui/tui_grid.py`, `download_coordinator.py`, `main_window.py` | 대기 | GUI 스레드 블로킹 0건, `paintEvent` O(visible) |
| **P2** | `R-3`~`R-10`, `A-5`~`A-9`, `P-4`~`P-6` | Phase G/I God-object 분할, `_render_concise` 상태전이 분리, 고아 위젯 삭제, `render_task_l3` 분리, `log_history` 핸들 유지 | `main_window.py`, `media.py`, `task_card_text.py`, `log_console.py`, `docs/architecture/*` | 대기 | 전 파일 1,000행 이하, 아키텍처 문서 정합성 확보 |

---

## 5. 최종 검증 결과 (Final Verification)

본 문서는 병렬 세션 진행 중 수행된 **순수 Read-Only 실측 감사 리포트**이므로 코드 수정 전 기준선 지표를 기록한다.

* **실측 베이스라인 커밋**: `65868c2` (`HEAD -> main`, `origin/main` 대비 ahead 31)
* **코드베이스 규모**: `minint/` 112개 `.py` (40,691 LOC), `main.py` (57 LOC), `tests/` 208개 `.py` (45,421 LOC) — 전부 @`65868c2` 블롭 실측
* **정적/AST 확정 지표**:
  * 5대 축 종합 점수: **34.6 / 100** (Correctness 16, Readability 48, Architecture 11, Security 39, Performance 59)
  * 1,000줄 초과 모듈: **5개** (@65868c2: `main_window.py` 5,475 / `log_console.py` 1,667 / `media.py` 1,627 / `task_card_text.py` 1,410 / `download_coordinator.py` 1,244)
  * 금지된 계층 역참조: `control → ui` **16건**, `core → infra` **5건**, `infra/watchdog.py` PySide6 **1건**
  * 단일 `pass` 예외 삼킴: **414건** / 소스 텍스트 파싱 테스트(§3-37 위반): **42건**
* **수리 후 재측정 통과 기준 (DoD)**:
  1. `uv run pytest tests/ -q` 전량 통과 + `uv run ruff check minint/ scripts/ tests/` clean.
  2. P0 5건(`S-1`, `S-2`, `C-1`, `C-2`, `P-1`) 및 P1 17건 조치 후 5대 축 재평가 시 전 축 **80점 이상** 달성.

---

## 6. HEAD 델타 추적 (Baseline 이후 신규 유입 — 미채점)

> **스냅샷**: `65868c2` → `d044297` 사이 5커밋(`f345c9d` TXT enrich, `539e2ce` entry upcoming, `695e0a5` todo, `d94838d` streamed teal, `d044297` resolve memo). 아래는 별도 실측(@`695e0a5`, `task_card_text`·`log_console`은 +1~2줄 드리프트 감안)으로 확정한 **미채점 항목**이며, §1~§5의 점수·카운트에는 반영하지 않았다. 다음 재평가 시 채점 편입.

| ID | 심각도 | 결함 요약 | 대상 (`file:line`) | 상태 |
| :--- | :---: | :--- | :--- | :---: |
| `A-1` | P1 | TXT enrich 재시작 시 stale partial이 신 결과를 덮어씀 (세대 가드 없음, `finished_enrich` 미disconnect) | `workers/txt_enrich.py:55-57`, `ui/main_window.py:2335, 2338, 2384-2395` (@`695e0a5`) | 대기 |
| `A-2` | P1 | TXT 워커 close 미대기 — flag-only 정지, `_txt_enrichers`를 shutdown reap(`:773-808`)에 미포함 → 닫힌 창 late emit / `QThread destroyed while running` 패턴 | `ui/main_window.py:706-711, 773-808, 2405` (@`695e0a5`) | 대기 |
| `A-3` | P2 | TXT enrich가 GUI 공유 entry dict를 풀 스레드 4곳에서 무락 변이 (`threading.Lock`은 카운터만 보호) | `ui/main_window.py:2333`, `workers/analyzer.py:539-554, 590-602` (@`695e0a5`) | 대기 |
| `A-4` | P2 | live/upcoming/dead 실행 제외가 `main_window` 단일 핸들러에만 존재 — 코디네이터 입양 경로는 무필터로 우회 (+ 중첩 전개內 live는 주석으로 자인하고 그대로 수신) | `ui/main_window.py:~1449-1495`, `control/download_coordinator.py:465-482` (@`d044297` 블롭), `ui/task_card_text.py:580-607` (@`695e0a5`) | 대기 |
| `A-5` | P2 | 제외 키가 raw URL 완전일치라 정규화 변형(trailing-slash, 쿼리 순서, `youtu.be`↔`watch`)이 통과 (`C-8`의 역방향 실패) | `ui/main_window.py:~1455-1480` (@`695e0a5`) | 대기 |
| `A-6` | P2 | TXT enrich 착탄 후 entry 피커 `_disabled`가 stale — `refresh_batch_card`는 카드 줄만 갱신 | `ui/components/format_picker_overlay.py:715-730, 826-831` (@`695e0a5`) | 대기 |
| `A-7` | — | 인벤토리 델타(정보): Workers 4→**5** (`workers/txt_enrich.py` 신규 59줄), 계층 모듈 111→**112개** @HEAD. §3.3 매트릭스의 `workers/ (4)`는 @`65868c2` 기준 유지 | `minint/workers/txt_enrich.py` | 반영 예정 |
| `A-8` | P3 | `kind="streamed"`(`d94838d`, 종료 live) 표시 화이트리스트 미등록 2곳 — `analysis_done_msg`·`main_window.py:4578` anal 로그에서 기본 분기로 폴백 (라우팅 `is_live_hint=False`는 T-7 의도대로 VOD 경로) | `core/diagnostics/log_emitter_service.py:88`, `ui/main_window.py:4578` (@`d044297`) | 대기 |
