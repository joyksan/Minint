# Architecture 재계수 — T-A1 (2026-10-24)

근거: `tasks/[v4.0.0][22]five_axis_100_plan.md` §5. 71점의 잔여 페널티 구성이
리포트마다 달라 목표를 세울 수 없어, 현행 코드에서 네 항목을 다시 판정한다.

## A-2 — control→ui 역전: **해소 (0건)**

`tests/test_layering.py` 2건 통과 (`control→ui` 0, `core→{infra,control,pipeline,ui,workers}` 0).
seam(M1b) 경유로 정리된 뒤 재유입 없음.

## A-4p — core의 infra 의존(cookies): **해소**

`minint/core/cookies.py` 부재. `minint/infra/ytdlp/cookies.py`에 존재(2026-10-17 이관).
`test_layering::test_core_is_pure`가 재유입을 막는다.

## A-3p — God 파일(>1000줄): **잔류 5개**

| 파일 | 줄 |
|---|---|
| `minint/ui/main_window.py` | 2454 |
| `minint/ui/pick_controller.py` | 1729 |
| `minint/control/analyze_coordinator.py` | 1296 |
| `minint/core/media_tables.py` | 1283 |
| `minint/workers/analyzer.py` | 1026 |

T-R4~R6(분할) 후 `main_window` 1개만 남는다 → T-A3의 "God ≤1" 충족.

**[종결 2026-10-24]** 분할 완료 — `main_window` 2228줄 1개. 나머지는
971(`media_tables`)·949(`analyze_coordinator`)·931(`pick_controller`)·927(`updater`).

## A-8p — entry 잔류: **실재 (P3)**

정의가 어느 문서에도 없어 census를 새로 뜬다. "entry" = 앱 부트스트랩(진입).

| 증거 | 실측 |
|---|---|
| 진입점 개수 | **2** — `main.py`(57줄) + `minint/ui/main_window.py:2453`의 `if __name__ == "__main__"` |
| 부트스트랩 소유자 | **UI 계층** — `main()`(47줄)·`_excepthook_with_bus`(33줄)·`_maybe_start_pilot`(31줄)가 `ui/main_window.py`에 있음 |
| UI가 끌어오는 하위 계층 | `main()` 안에서 `minint.infra.os_platform` import (창 단위 계층이 OS 설정을 소유) |

조합 루트(`main.py`)는 모든 계층을 import해도 되지만, 그 반대로 **UI 모듈이
부트스트랩과 두 번째 `__main__`을 소유**하는 것은 계층 소유권 위반이다.
P3(동작 영향 0, 구조만) — T-A2에서 `main.py`로 이동해 종결한다.
