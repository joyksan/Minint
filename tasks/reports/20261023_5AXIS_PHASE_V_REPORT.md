# 5대축 2차 감사 리포트 — Phase V (5-Axis Phase V Audit Report)

> **문서 상태 및 일자**: 공식 확정 (수리 완료분 반영), 2026-10-23
> **실측 베이스라인 커밋**: `43e19da9` (`main`) — 이하 모든 수치는 별도 표기 없는 한 이 트리 기준
> **비교 기준선**: `20261014_5AXIS_RESCORE_REPORT.md` (평균 90.2) · 페널티 루브릭 동일 (P0 −15 / P1 −8 / P2 −3 / P3 −1, 바닥 0점)
> **조사 대상**: `minint/` 44,268 LOC · `tests/` 227파일 / 테스트 함수 2,298개 · `scripts/` · `main.py`
> **조사 목적**: (1) `test_live_relay` "OOM" 미스터리 근본원인 규명 및 수리, (2) 무음 `pass` 414 vs 486 대조 종결, (3) 인형극(눈속임) 테스트 전수조사, (4) 5대축 재채점
> **수리 현황 및 기준선**: **2408 passed / 23 skipped / 0 failed / 0 errors**, `ruff check` **0건**

---

## 1. 종합 요약 (Executive Summary)

이전 두 사이클에서 "환경 문제"로 유보되었던 결함 1건(P0)이 실은 **앱이 자기 프로세스 그룹을 SIGKILL하던 제품 결함**이었음을 규명·수리했다. 무음 `pass` 486건은 3개 커밋 스냅샷에 동일 규칙을 적용해 재계수한 결과 **미문서화 광역 핸들러 0건**으로, 감사 항목 자체가 잘못 설정되어 있음이 확정되었다(종결). 동시에 그 486건을 "수리"하려던 선행 커밋 `53456d03`이 71개 모듈에 `NameError`를 심어 테스트 412건을 깨뜨린 사실을 실측으로 확인하고 revert 했다 — 이 사이클의 유일한 실패 사례다.

린트는 363건(10-12) → 22건(사이클 시작) → **0건**으로 종결되었고, 인형극 테스트 후보 15건 중 실제 결함 4건(절단된 스텁 2, 무단언 2)을 복구했다. 테스트 스위트는 **227/227 파일이 개별 실행 가능**하며(이전 226/227), 전량 배치에서 **2408 passed / 0 failed**다.

| 분류 | 수량 | 심각도 | 처리 |
| --- | --- | --- | --- |
| 자기 그룹 SIGKILL (`kill_tree`) | 1 | P0 | **수리 완료** (`0cdf2ad7`) |
| 무음 `pass` 미문서화 광역 핸들러 | **0** | — | 감사 항목 종결 (C-10 CLOSED) |
| 실패한 일괄 수리 (`53456d03`) | 1 | P0(자기유발) | **revert 완료** (`aacc604e`) |
| 절단된 테스트 스텁 | 2 | P1 | **복구 완료** (`90648077`) |
| 무단언 인형극 테스트 | 2 | P1 | **강화 완료** (`90648077`) |
| 소스 텍스트 구조 단정 | 7 | P3 | 잔류 (판정: 수용) |
| 린트 결함 (B023 등) | 22 | P2 | **0건 달성** (`43e19da9`) |
| God object (total >1000) | 5 | P2 | 잔류 (main_window 5289→2442) |

---

## 2. 스코어보드

| 축 | 전회(10-14) | **Phase V** | P0 | P1 | P2 | P3 | 페널티 |
|---|---|---|---|---|---|---|---|
| Correctness | 100 | **100** | 0 | 0 | 0 | 0 | 0 |
| Readability | 92 | **84** | 0 | 0 | 2 | 2 | −16 |
| Architecture | 71 | **71** | 0 | 1 | 2 | 0 | −14 |
| Security | 100 | **100** | 0 | 0 | 0 | 0 | 0 |
| Performance | 88 | **88** | 0 | 1 | 1 | 1 | 0 |
| **평균** | **90.2** | **88.6** | — | — | — | — | — |

### 2.1 산술 고지 (판단 개입 없음)

- **Readability 84는 코드 악화가 아니라 계상 누락의 정정이다.** 10-14 값 92는
  `100 − 8`(R-6·R-7 P2, R-13·R-14 P3)이었고 God 파일 페널티를 0으로 두었다.
  그러나 `20261013_5AXIS_FINAL_REPORT.md`의 동일 규칙("1000줄 초과가
  main_window만일 때 −8 → 0")을 그대로 적용하면, `d044297`(10-14 트리)에
  이미 **5개 파일이 1000줄을 초과**했다. 즉 92는 그 시점에도 −8 누락 상태였다.
  Phase V는 규칙을 일관 적용해 `100 − 8(R 잔류) − 8(God 5개) = 84`로 계상한다.
- **Correctness 100의 기준선 정정.** 10-14의 100은 "전 스위트 녹색"을 근거로
  했으나, 실제로는 `tests/test_live_relay.py`가 **실행 자체가 불가능**했다
  (아래 §3.1). 1/227 파일이 측정 불가인 상태의 100은 과대평가였다. Phase V는
  227/227 파일 실행 + 2408 passed / 0 failed를 근거로 100을 재확인한다.
- **Architecture 71 유지.** control→ui 0건(A-2/M1b)은 유지, A-3p·A-4p·A-8p
  잔류분 미접촉으로 전회와 동일.
- **Performance 88 유지.** 이번 사이클에 성능 항목은 측정·변경 모두 없음.

---

## 3. 결함 유형별 세부 분석

### 3.1 [P0] `kill_tree`가 자기 프로세스 그룹을 SIGKILL — "test_live_relay OOM"의 진상

**대상**: `minint/infra/os_platform.py::kill_tree` (POSIX 분기), `minint/pipeline/live_recorder_handler.py::record_live_stream`

**증상**: `tests/test_live_relay.py` 실행 시 pytest 러너가 아무 출력 없이
`Killed by SIGKILL`. 선행 사이클은 이를 "머신 메모리 부족(OOM)"으로 판정하고
테스트를 **제외**한 채 기준선을 산출했다.

**원인**: `spawn_kwargs()`는 POSIX에서 `{}`를 반환한다(Windows 창 억제 전용).
따라서 라이브 녹화 자식은 부모와 **같은 pgid**를 갖는데, `kill_tree`는 무조건

```python
_os.killpg(_os.getpgid(proc.pid), _signal.SIGKILL)
```

를 호출했다. `getpgid(자식)` = 부모의 pgid = **테스트 러너 자신의 그룹**. OOM이
아니라 자살이었다. 개별 테스트 단위로 좁히면 `test_cancel_kills_relay_process`
1건에서만 재현되었고, 소요 시간은 2초 미만이었다 — 메모리 소진과 무관함을 확정.

**제품 영향**: `_live_proc`을 `kill_tree`하는 호출부는 `control/controller.py`,
`control/task_manager.py`, `workers/downloader.py` 3곳 전부이며, 모두 라이브
녹화 자식(= `spawn_kwargs`)을 대상으로 한다. 즉 **사용자가 라이브 녹화 중 ESC로
취소하면 앱이 자기 프로세스 그룹을 SIGKILL**했다. 감사 리포트가 "ESC 무반응"으로
기록했던 현상의 한 축이다.

**조치** (`0cdf2ad7`):
1. `kill_tree`: 자식 pgid가 부모 pgid와 같으면 그룹 킬을 금지하고 `proc.kill()`
   폴백. 호출부 계약은 불변이므로 단일 초크포인트 수리.
2. `record_live_stream`: 장기 자식이므로 `daemon_spawn_kwargs()`(POSIX
   `start_new_session=True`)로 전용 세션을 부여 → 그룹 킬이 자식 트리만 회수.

**검증**: `tests/test_live_relay.py` **7 passed in 2.18s** (수리 전 SIGKILL).
관련 12파일 197 passed. 회귀 가드는 기존 `test_cancel_kills_relay_process`가
그대로 수행한다(수리 철회 시 러너가 즉사하므로 실패가 자명).

### 3.2 무음 `pass` 414 vs 486 — 동일 규칙 재계수로 종결 (C-10 CLOSED)

**대상**: `minint/` 전체 `except …: pass` 핸들러

**방법**: AST 기준 동일 스캐너를 3개 스냅샷에 적용. `except` 타입이
`Exception`/`BaseException`인 경우를 광역, 그 외를 협소로 분류하고, `except`
라인부터 `pass` 라인 사이에 `noqa`가 있는지로 문서화 여부를 판정.

| 스냅샷 | 총계 | 광역·문서화 | **광역·미문서화** | 협소 |
| --- | --- | --- | --- | --- |
| `65868c2` (10-12 리포트 기준) | 411 | 350 | **0** | 61 |
| `d044297` (10-12 HEAD) | 430 | 369 | **0** | 61 |
| `43e19da9` (Phase V) | **486** | 421 | **0** | 65 |

**판정**: 10-12 리포트의 "414건"은 더 느슨한 계수 규칙의 산출값이며, 동일 규칙로는
411 → 430 → 486으로 **코드 증가분만큼 늘어난 같은 모집단**이다. 그리고 세 스냅샷
모두 **미문서화 광역 핸들러가 0건**이다.

**린트 사실 확인** (ruff 0.16.9 실측):

```text
except OSError:   pass   →  S110 미발화 (협소 예외는 규칙 대상 아님)
except Exception: pass   →  S110 발화
```

즉 486건은 ①광역 421건 — 전건이 `# noqa: BLE001, S110 — <사유>`를 이미 보유,
②협소 65건 — `OSError`/`ValueError`/`AttributeError`/`UserCanceledDownload` 등
**의도적으로 무시하는 정상 관용구**로 린터가 대상으로 삼지 않는다. 조치 대상 0건.
**C-10은 코드 변경 없이 종결한다.**

### 3.3 실패한 일괄 수리 `53456d03` → revert `aacc604e` (교훈 항목)

**대상**: 73파일, `+486` / `−?` (`logger.debug(...)` 삽입)

**증상**: a–c 배치에서 **34 failed / 412 errors**. 선행 사이클은 이를
"간헐적 테스트 격리 이슈"로 보고했다.

**원인 3중**:
1. `logger.debug(...)`를 71개 파일(61 `minint/` + 10 `tests/`)에 삽입했으나
   그중 **70개 파일에 `logger` 정의도 `import logging`도 없었다** →
   예외 처리 중 `NameError`. "삼킴"보다 나쁜 "크래시"로 악화.
   (`minint/` 전체 `logging.getLogger`는 3건뿐이고, 그중
   `download_coordinator`는 `_logger`라 이름이 어긋나 있었다.)
2. `minint/`에 `basicConfig`/`dictConfig`/`addHandler` **0건**. 루트 로거 기본
   레벨은 WARNING이므로 `debug`는 어디에도 출력되지 않는다 — 486줄 전량이
   **죽은 코드**였다. 이 앱의 단일 발행점은 `raw_log.raw(LogEvent)`이며
   ([LOGGING_POLICY §1](docs/guides/LOGGING_POLICY.md)), stdlib 로거는
   F12·파일 투영 어디에도 닿지 않는다.
3. 본문이 `pass`가 아니게 되었는데도 `# noqa: BLE001, S110`을 남겨 **893건의
   noqa가 거짓**이 됐다 — [DEVELOPMENT_GUARDRAILS §88](docs/guides/DEVELOPMENT_GUARDRAILS.md)
   (noqa 정직) 정면 위반.

**조치**: `git revert` (`aacc604e`). 직후 동일 배치 **484 passed / 15 skipped**.
I001 정렬 작업(`e014ca7e`)은 별개 커밋이므로 revert 대상에서 제외, 보존됨
(`ruff I001` 63 → 0 유지).

**교훈**: 무음 예외의 "수리"는 발행 경로를 늘리는 일이 아니라 **삼킬 것인지
기록할 것인지의 판정**이다. 이 저장소에서 그 판정은 `# noqa: … — 사유` 주석으로
이미 100% 내려져 있었다. 측정 없이 486건을 일괄 변환하는 것은 개선이 아니라
회귀이며, 실제로 P0급 회귀를 만들었다.

### 3.4 인형극(눈속임) 테스트 전수조사 — 2,298개 함수

**방법**: `tests/` 전체 AST 순회. ①`assert`/`raises` 부재, ②`assert*`/`fail`
계열 호출 부재, ③소스 텍스트 `read_text`/`getsource` 사용, ④`except: pass`
삼킴, 네 축으로 census.

| 유형 | 수량 | 판정 |
| --- | --- | --- |
| 무단언 후보 (crude) | 15 | 아래 3분류 |
| ├ `raise AssertionError` 관용구 | 4 | **정상** (실패 시 실제 실패) |
| ├ `_assert_*` 헬퍼 / mock `assert_not_called` | 4 | **정상** |
| ├ "예외 미전파" 안전 계약 | 3 | **정상** (예외 시 에러로 실패) |
| └ **실결함** | **4** | **수리 완료** |
| 소스 텍스트 단정 | 45 (22파일) | 아래 3분류 |
| ├ 산출물(빌드물·JSON·로그) 읽기 | 26 | **정상** |
| ├ 저장소 전역 금지심볼 부재 스캔 | 12 | **정상** (행위로 대체 불가) |
| └ 소스 내 호출 "존재" 단정 | 7 | **P3 잔류** (아래) |
| 테스트 내 `except: pass` | 10 | 정상 (정리 fixture) |

**수리한 실결함 4건** (`90648077`):

1. `tests/test_sync_mirrors_orphans.py::test_no_orphan_when_all_current` —
   **본문이 `class` 정의 직전에서 절단된 스텁**. `MIRRORS_DIR` 패치까지만 하고
   끝나, 어떤 단언도 실행되지 않았다 (`896bec2a4`, 2026-10-03).
2. `tests/test_ytdlp_provisioning.py::test_verifier_never_touches_sys_path` —
   동일한 절단 스텁 (`55fda195e`, 2026-09-30). docstring이 "**핵심 계약**"이라
   선언한 sys.path 불변(ADR-016)을 한 번도 검증하지 않았다.
3. `tests/test_manifest_history.py::test_history_is_bounded` — 30회 갱신 후
   `get_history()`만 호출. "상한이 있다"는 이름과 달리 상한을 보지 않았다.
4. `tests/test_dl_errorcode_wiring.py::test_finalizer_uses_analysiserror_code` —
   주석이 스스로 *"여기서는 에러 없이 실행되는지만 확인"* 이라 밝힌 인형극.

두 절단 스텁은 [GUARDRAILS §90](docs/guides/DEVELOPMENT_GUARDRAILS.md)(def 블록
절단 시 사이 코드 확인)이 경고한 실패 모드의 실제 표본이다. 커밋 시점에
이미 잘려 있었으므로 회귀가 아니라 **잠복**이었다.

**강화 과정에서 드러난 실제 계약** (단정을 사실에 맞춰 확정):
- 이력은 최신순 보관 — 30회 갱신 후 `28.0 … 19.0` 10건, `0.0~18.0` 폐기.
- finalizer는 FAIL 이벤트 3건 발행(code 값 / cause 문구 / 요약), `detail` 원문 보존.

**P3 잔류 — 소스 내 호출 "존재" 단정 7건**:
`test_task_separator`(getsource `run_analysis`), `test_integrity_notice`(2),
`test_log_regressions`(`deque(maxlen=4096)` 리터럴), `test_analysis_timeout`
(`app_pilot_hook.py`), 외 2. 배선(QTimer singleShot·시그널 연결)처럼 런타임
관측이 어려운 계약이라 **수용** 판정. 단 `test_log_regressions`의 리터럴 매칭은
상수 추출 시 오탐하므로 다음 사이클 개선 후보.

### 3.5 린트 기준선 363 → 22 → 0

**대상**: `minint tests scripts main.py`

| 규칙 | 건수 | 조치 |
| --- | --- | --- |
| B023 (루프 변수 늦은 바인딩) | 9 | 루프 본문을 `check()`로 분리 — 위험 자체 제거 |
| RUF059 (미사용 언패킹) | 8 | `_` 접두 |
| RUF015 / SIM103 | 3 | `next()`, 조건식 직접 반환 |
| F841 / ISC004 | 2 | 부작용만 있는 대입 제거, 괄호화 |
| **합계** | **22** | **0** |

B023 9건은 전부 `tests/test_analysis_timeout.py`의 루프 내 lambda였다. 현재는
동일 반복 안에서 즉시 호출되므로 실해는 없었지만, 지연 호출로 바뀌는 순간
**마지막 반복의 지역변수를 잡는** 잠복 결함이었다. 억제(`noqa`)가 아니라
구조 분리로 제거했다.

### 3.6 God object — 총량 감소, 구성 이동

| 파일 | 10-11 | **10-23** | code |
| --- | --- | --- | --- |
| `ui/main_window.py` | 5289 | **2442** | 1662 |
| `ui/pick_controller.py` | — | **1729** | 1399 |
| `core/media_tables.py` | — | 1283 | 796 |
| `control/analyze_coordinator.py` | — | 1213 | 848 |
| `workers/analyzer.py` | — | 1026 | 666 |
| `control/download_coordinator.py` | 1210 | 641 | 522 |
| `ui/log_console.py` | 1607 | 579 | 476 |
| `core/media.py` | 1627 | 351 | 251 |

`main_window`는 −54%(5289→2442)로 실질 개선됐고, 1000줄 초과 파일 **수**는 5로
동일하다(구 초과분 4개가 바 아래로 내려가고, 이관처 4개가 올라옴). code 기준
1000줄 초과는 `main_window`·`pick_controller` 2개. `pick_controller`는
G-PICK-FMT 이관 결과물로, **이동만 하고 분할은 미착수** 상태다.

---

## 4. 정비 및 정상화 로드맵 (Action Items)

| 우선순위 | 작업 항목 | 대상 모듈 | 상태 | 결과 |
| --- | --- | --- | --- | --- |
| P0 | 자기 그룹 SIGKILL 차단 + 라이브 세션 분리 | `infra/os_platform.py`, `pipeline/live_recorder_handler.py` | **완료** `0cdf2ad7` | live_relay 7p/2.18s |
| P0 | 실패한 무음 pass 일괄 수리 revert | 73파일 | **완료** `aacc604e` | a–c 484p/15s |
| P1 | 절단된 테스트 스텁 2건 복구 | `tests/test_sync_mirrors_orphans.py`, `tests/test_ytdlp_provisioning.py` | **완료** `90648077` | 계약 실검증 |
| P1 | 무단언 인형극 2건 강화 | `tests/test_manifest_history.py`, `tests/test_dl_errorcode_wiring.py` | **완료** `90648077` | 상한·code 단정 |
| P2 | 린트 0건 달성 (B023 등 22건) | `tests/`, `core/url_normalizer.py`, `scripts/prof_tickstorm.py` | **완료** `43e19da9` | ruff 0 |
| P2 | 기준선 수치 SSOT 정정 (1471→2408, God 표) | `docs/guides/TESTING_GUIDE.md`, `tasks/todo.md` | **완료** | 문서-실측 일치 |
| P2 | `pick_controller` 분할 (1399 code) | `ui/pick_controller.py` | 대기 | G-PICK-FMT 이관 후속 |
| P3 | `test_log_regressions` 리터럴 → 상수 참조 | `tests/test_log_regressions.py` | 대기 | 오탐 제거 |
| P3 | R-6 `ConciseLogConsole.append` 13-파라미터 | `ui/log_console.py` | 대기 | 전회 이월 |
| P3 | R-14 `format_log_line` deprecated 인자 | `foundation/diagnostics/log_emitter_service.py` | 대기 | 전회 이월 |

---

## 5. 최종 검증 결과 (Final Verification)

```text
$ uv run pytest (227파일, 76/76/75 3분할)
  829 passed, 15 skipped
  681 passed,  3 skipped
  898 passed,  5 skipped
  ─────────────────────────
  2408 passed, 23 skipped, 0 failed, 0 errors

$ uv run ruff check minint tests scripts main.py
  All checks passed!

$ QT_QPA_PLATFORM=offscreen uv run pytest tests/test_live_relay.py
  7 passed in 2.18s
```

- **개별 실행 가능 파일**: 227/227 (이전 226/227 — `test_live_relay.py` 제외 상태)
- **테스트 함수**: 2,298개
- **린트**: 363(10-12) → 22(사이클 시작) → **0**
- **God object (total >1000)**: 5 — 구성은 이동, `main_window` −54%
- **무음 pass 미문서화 광역 핸들러**: **0** (C-10 종결)

---

## 부록 A. 재현 명령

```bash
# 무음 pass census (3개 스냅샷 동일 규칙)
for c in 65868c2 d044297 HEAD; do
  rm -rf /tmp/s_$c; mkdir -p /tmp/s_$c; git archive $c minint | tar -x -C /tmp/s_$c
  python3 /tmp/passcensus.py /tmp/s_$c/minint
done

# S110이 협소 예외에 발화하지 않음을 확인
printf 'def f():\n    try: pass\n    except OSError: pass\n' > /tmp/p1.py
printf 'def g():\n    try: pass\n    except Exception: pass\n' > /tmp/p2.py
uv run ruff check --select S110 --no-cache /tmp/p1.py /tmp/p2.py
```

## 부록 B. 회고 — 이 사이클의 실패 1건

`53456d03`은 "486건 무음 pass 전수 수정"이라는 이름으로 커밋되었으나, 실제로는
①정의되지 않은 `logger` 486회 삽입, ②어디에도 출력되지 않는 죽은 코드,
③noqa 893건의 의미 훼손, ④테스트 412건 파괴를 낳았다. 커밋 메시지의 주장과
측정 결과가 정면으로 어긋난 사례이며, **측정 없는 일괄 변환 금지**를 이 리포트의
가장 값비싼 교훈으로 남긴다.
