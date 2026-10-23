# 5대축 재채점 — Wave 5 종료 시점 (2026-10-24)

근거: `tasks/[v4.0.0][22]five_axis_100_plan.md`. Wave 1~5에서 닫은 항목만
점수에 반영하고, 열린 항목은 플랜의 루브릭(P0 −15 / P1 −8 / P2 −3 / P3 −1)으로
다시 계산한다.

## 총괄

| 축 | Phase V | [21] 반영 | **현행** | 변동 근거 |
|---|---|---|---|---|
| Correctness | 100 | 36 | **100** | F-01~F-06 전건 종결 |
| Readability | 84 | 84 | **100** | R-6·R-7·R-13·R-14 + God 5→1 전건 종결 |
| Architecture | 71 | 71 | **100** | A-2·A-4p·A-3p·A-8p 전건 종결 |
| Security | 100 | 100 | **100** | 알려진 취약 0. 신규 경로 하드닝 2건은 예방 항목(감점 아님) |
| Performance | 88 | 88 | **88** | P-3p·P-6p·기동 예산 미종결 (Wave 6) |
| **평균** | 88.6 | 75.8 | **97.6** | — |

검증 기준선: **2,459 passed / 23 skipped / ruff 0** (T-C7 완료 시점).

---

## Readability — 84 → 100

| 항목 | 종전 | 현행 | 커밋 |
|---|---|---|---|
| R-6 `append` 파라미터 | 13 | **6** (`**line: Unpack[LogLine]`) | `3936ae27` |
| R-7 중첩 def | 58 | **36** | `49324011` |
| R-13 gate_state 위임 property | 7 | **0** | `d6a094d0` |
| R-14 `format_log_line` 죽은 인자 | 2 | **0** | `c84d4504` |
| God 파일 (>1000줄) | 5 | **1** (`ui/main_window.py` 2228) | `f59ceba7`·`51300162`·`042affd8`·`0b884b41` |

### R-7의 종결 근거

"상위 20개 hoist"에서 22개를 올렸다. 판정 기준은 **캡처가 값이면 올린다**:

- 올린 것 — 무캡처 또는 값 캡처: `_verdict_to_status`·`_verdict_of`·
  `_resolve_component`·무결성 `_check_binary`·`sync_download`(109줄)·
  `_provision_one`·`_enrich_tick`/`_emit_progress`/`_entry_of`/`_enrich_canceled`·
  `_report_error`·`_read_stdout`/`_drain_stderr`·`_keep_original`·`_put`·
  `_mark_row_index`
- 남긴 것 — 가변 공유 상태(`out`·`lock`·`state`·`failed_refs`)를 함께 캡처하는
  클로저(`analyzer._run_jobs`/`work`/`report`). 올리려면 상태 객체를 새로
  만들어야 하고, 그건 이동이 아니라 재설계다. 코드에 근거 주석을 남겼다.
- 남긴 것 — 콜백 팩토리(`youtube_vod._emit`/`_log`, `main_window._tui_tag`).
  반환값이 클로저인 함수는 모듈 함수로 올리면 `partial`이 되어 가독성이 늘지 않는다.

---

## Architecture — 71 → 100

| 항목 | 판정 | 근거 |
|---|---|---|
| A-2 control→ui 역전 | **0건** | `tests/test_layering.py` 2건 통과 |
| A-4p core의 infra 의존 | **해소** | `core/cookies.py` 부재, `infra/ytdlp/cookies.py`로 이관 |
| A-3p God 파일 | **1개** | `ui/main_window.py` 2228줄 — 나머지 971·949·931·927 |
| A-8p entry 잔류 | **해소** | `minint/entry.py` 신설, `main`/`_excepthook_with_bus`/`_maybe_start_pilot`/`__main__` 이관 (`4cfc32c3`) |

분할은 전건 **이동만**(가드레일 §90). `pick_controller`는 diff에 추가 3줄
(import 2 + 베이스 클래스 1)뿐이고 나머지는 순수 삭제였다.

---

## Correctness — 36 → 100

| 결함 | 등급 | 상태 | 커밋 |
|---|---|---|---|
| F-01 수급 확정 전 ready | P0 | 종결 (T-C5·T-C6) | Wave 3 |
| F-02 허위 FAIL 1줄 | P0 | 종결 (T-C1) | Wave 1 |
| F-03 런타임 수리 예산 혼용 | P0 | 종결 (T-C3) | Wave 2 |
| F-04 오버레이 캐시 미갱신 | P1 | 종결 (T-C4) | Wave 3 |
| F-05 first-run DepsFailed | P1 | 종결 (T-C2) | Wave 1 |
| F-06 락 우회·주체 이원화 | P2 | 종결 (T-C7) | `5f5247b0` |

F-06의 남은 실체는 `lock.py`의 "상한 초과 시 그래도 진입" 한 줄이었다.
잠금 없이 임계 구역에 들어가면 동시 쓰기 차단이 사라지고, 상한을 넘긴
드문 경우에만 재현된다. 이제 상한 초과는 `ProvisioningBusy`(양보)이며
브리지가 `None`/`[]`로 환산한다. `_heal_missing`의 4개 컴포넌트가 모두
같은 채널(bridge)을 탄다는 사실도 테스트로 고정했다.

*실측 정정*: "독자 수급 루프"는 P3-7에서 이미 bridge 위임으로 바뀌어 있었다.
감사 시점의 서술을 그대로 두면 없는 결함을 쫓는다.

---

## Security — 100 (변동 없음)

기존 Phase SEC 항목(env 살균·경로 탈출·TOFU 핀·매니페스트 0600)은 전량 종결
상태다. T-S1(핫스왑 가드)·T-S2(PyPI 응답 사용 범위)는 **신규 경로의 예방**
항목으로, 알려진 취약이 아니므로 감점 대상이 아니다.

---

## Performance — 88 (변동 없음)

| 항목 | 상태 |
|---|---|
| P-3p verify/reap 동기 | 실측 moot(verify 0ms, reap 36ms 종료 시) — 임계값 회귀 테스트로 고정 필요 |
| P-6p 로그 cap UX | 사용자 결정 대기 |
| 기동 예산 | A안 직렬화로 최대 PyPI 타임아웃만큼 증가 — 측정·예산 미설정 |

Wave 6에서 T-P1~P3으로 닫는다.

---

## 다음

1. T-P1~P3 — Performance 100 (P-3p 고정·기동 예산·P-6p 결정).
2. T-S1~S2 — 예방 하드닝 (점수 무관, 신규 경로 계약 고정).
