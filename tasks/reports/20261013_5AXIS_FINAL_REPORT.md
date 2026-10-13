# 5대축 최종 채점 리포트 (Final Scoring Report)

> **일자**: 2026-10-13, **베이스라인**: `c570e22` + 병렬 세션 커밋 3건 포함 트리
> **방법**: 동일 루브릭 (P0 −15 / P1 −8 / P2 −3 / P3 −1, 바닥 0점).
> 페널티는 자동 census로 재계수 (방법론 하단). PARTIAL은 전액 감점 유지.

---

## 1. 스코어보드

| 축 | 전회(59.4時) | **최종** | P0 | P1 | P2 | P3 | 페널티 |
|---|---|---|---|---|---|---|---|
| Correctness | 94 | **100** | 0 | 0 | 0 | 0 | 0 |
| Readability | 56 | **92** | 0 | 0 | 2 | 2 | −0 |
| Architecture | 19 | **69** | 0 | 1 | 3 | 0 | −14 |
| Security | 69 | **100** | 0 | 0 | 0 | 0 | 0 |
| Performance | 59 | **88** | 0 | 1 | 1 | 1 | 0 |
| **평균** | **59.4** | **89.8** | — | — | — | — | — |

34.6 → 59.4 → **89.8** (+55.2).

## 2. 축별 판정

- **Correctness 100**: C-9 병합, C-10 sham 13파일 전환/삭제 + 정적게이트 선언 + pass 54건 판정.
- **Readability 92**: R-1/2/3/4/5/8/9/10/11/12 해제. 잔류: R-6·R-7 (P2), R-13·R-14 (P3).
  1000줄 초과 = main_window만 → 페널티 −8→0.
- **Architecture 69**: 순수 83 (A-2, A-3p, A-4p, A-8p 잔류) − 14.
  A-5 해제 (infra→core 0건), A-6/A-7/A-9/A-10/A-11 해제.
  잔류 그룹 7개: control→ui ×4 (coordinator 3종은 seam 경유, M1b에서 해소),
  core→infra ×1 (cookies), main(entry) 2.
- **Security 100**: S-2b 삭제, S-3/5/6/7/8 전량 해제.
- **Performance 88**: P-1/2/4/5 해제. 잔류: P-3p (reap/verify 유보),
  P-6p (cap UX절충), P-7 (미세).

## 3. 페널티 계수법 변경 고지

원 보고서 20그룹 중 ui→하위 3그룹은 개정 §1.1이 허용(ui는 전 계층 참조)하므로
계수 제외. infra→core 10그룹은 foundation 이전으로 소멸. 신규 3그룹
(starter/retrier/analyze_coordinator→ui)은 seam 경유로 명시 계상했다.
`census 스크립트` (import 정규식, static+lazy) 로 재현 가능.

## 4. 90+ 잔여 경로

- **Arch 69→90**: M1b (DownloadCoordinator 디커플링, control→ui 4→0) +
  main_window God 분할 (Phase G). −14→−2, 순수 83→91. 별도 프로그램.
- **Perf 88→90**: P-6 cap (UX 변경 수반 — 사용자 결정 필요) 또는 P-3
  비동기화 (유령방지 회귀 리스크). 둘 다 의도적 유보, 점수보다 안전 우선.
- 평균 90은 Arch M1b 단일 항목으로 도달 (89.8→90.2 산술).

## 5. 세션 무결성注

공유 main 브랜치에서 병렬 세션이 `reset --hard` 후 rebase (16:05, reflog 확인).
당 세션 커밋은 해시만 변경되고 내용은 보존됨을 전수 확인 (모듈 존재·
import· foundation 참조 스윕).教訓: 공유 브랜치 + reset 금지, 작업 전
`git log` HEAD 확인을 가드레일에 추가 (台帳 #12).
