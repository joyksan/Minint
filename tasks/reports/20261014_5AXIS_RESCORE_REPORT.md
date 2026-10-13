# 5대축 리스코어 리포트 (2026-10-14, X-1·X-2·TUI 반영)

> **베이스라인**: `20261013_5AXIS_FINAL_REPORT.md` (89.8).
> **방법**: 동일 루브릭 (P0 −15 / P1 −8 / P2 −3 / P3 −1, 바닥 0점).
> 자동 census 재계수 + 테스트 증거. PARTIAL 전액 감점 유지 (FINAL §1 규칙).

---

## 1. 스코어보드

| 축 | 전회 | **이번** | 근거 |
|---|---|---|---|
| Correctness | 100 | **100** | 전 스위트 녹색 (신규 실패 0, 기존 실패만) |
| Readability | 92 | **92** | R 잔류 항목 미접촉. 삭제는 데드코드 한정 |
| Architecture | 69 | **71** | M1b 해소 — FINAL §4 함의값 (아래 §3) |
| Security | 100 | **100** | 보안 경로 미접촉 |
| Performance | 88 | **88** | P-7 삭제·P-3p 실측은 미계상 (아래 §3) |
| **평균** | **89.8** | **90.2** | FINAL §4 예측과 일치 |

## 2. 판정 근거 (자동 census)

| 항목 | 전회 | 이번 | 증거 |
|---|---|---|---|
| control→ui import (A-2/M1b) | 15건·4그룹 | **0건** | `test_layering` AST census 통과 |
| EventBus 타입 수 | 12 (문서 stale 13) | **13** | `@dataclass` 계수 + E14 TaskCardEvent |
| main_window | 5,099줄 | **3,658줄** | X-2a/b (−28%) |
| TUI 발행 (E-2) | 10Hz | **1Hz+dedup** | 505 hook → 46+46 실측 |
| P-7 루프 | 존재 | **삭제** | E-3 (코드 소멸 확인) |
| P-3p | 유보 | **실측 moot** | verify 0ms·reap 36ms(종료시) |

## 3. 산술 고지 (판단 개입 없음)

- **평균 90.2**는 FINAL §4의 예측값 그대로다 ("Arch M1b 단일 항목으로
  89.8→90.2"). X-1a/b가 M1b (control→ui 4그룹→0)를 census 증명으로 인도했다.
- **Architecture 71**은 위 평균식의 함의값이다 (他축 고정 시 451−380=71).
  A-3p God PARTIAL·A-4p cookies·entry 잔류는 그대로이므로, 축 단독 재계산이
  아닌 보고서 예측 경로를 따른다.
- **Performance 88 유지**는 보수적 처리다: P-7 삭제·P-3p 실측 moot는
  항목 가중치표 없이는 가산하지 않는다 (상향 여지로 기록만).
- P-6p 사용자 게이트 유지. main(entry) 2 미접촉.

## 4. 방법론 고지

- FINAL §3의 "13종" 표기는 당시 12종의 stale이었다. 이번에 13종으로 바로잡음
  (E7 삭제 행 유지 + E14 신설).
- `test_layering.py`가 control→ui census를 영속 계약으로 고정 (회귀 시 즉시 실패).
- FAILED-set은 전회와 동일 (신규 0건): gap 3건 해소는 별도 가산 없이 기록만.
- God −28% (A-3p) · P-7/P-3p는 PARTIAL·가중치 규칙상 미계상 (상향 여지).
