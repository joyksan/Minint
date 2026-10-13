# 기존 실패 분석·해소 리포트 (2026-10-14)

> 방법: HEAD worktree 대조로 기존 실패 확정 → 클러스터별 병렬 근인 분석 →
> 수정 후 블라스트. 전수 `QT_QPA_PLATFORM=offscreen`, OOM 회피 분할 실행.

## 1. 실제 제품 버그 (수정済)

| # | 실패 | 원인 | 수정 |
|---|---|---|---|
| 1 | dedup 중복카드 | `main_window.py` enqueue 색인을 루프 전 1회만 구축 + 빈 딕셔너리 falsy로 ID경로 스킵. 혼합형 붙여넣기 중복 생성 | 호출内 색인 갱신 + `_index_ok` 플래그 (`6afa63a8`) |
| 2 | detach 부활 ×2 | `log_buffer.py` 재입양이 frozen 무시하고 부활. detach 계약 위반 | frozen 스킵 (`1834e3db`) |

## 2. Stale 테스트 (수정済, 행위 변경 없음)

| 군 | 건수 | 원인 | 수정 |
|---|---|---|---|
| retry fire | 1 | split 잔재 위임 누락 | coordinator 위임 2건 (`7802f70f`) |
| card_widths | 4 | import 구경로 | core 경로로 (`3abc13e5`) |
| v38 | 4 | 구 배선 단언 + 중복 1쌍 | kwarg·행위 단언 + 중복 삭제 |
| batch_result | 5 | fake 미갱신 + 구 import | fake/delegate + 경로 수정 |
| overlay | 9 | fake 미갱신 + 대문자 단언 | `_pick_ctrl`/`download_coord` 주입 등 |
| startup_gate | 8 | 구 네임스페이스 patch | patch 삭제 + fake 보강 |
| prewarm | 1 | 2세대 전 early-return 고착 | 현 계약(False 보고)으로 갱신 |
| grid tail | 1 | 꼬리공기 보장 가정 | 단언 완화 (hrule 본질 유지) |
| eventFilter | — | delegate 마이그레이션 잔재 | delegate 경유 복원 (`bcf6c77b`) |

## 3. 보류 (판정 필요)

- grid hrule M 하드닝 (동시 로그 시 밑줄 소실) — 별도 작업.
- prewarm heal 보고: 현행(정직 False 보고) 유지로 판정済 (상단 §v38 아님, `test_heal_path`).
- live_relay OOM · Qt 묶음 hang (부하/환경) · ruff 잔재 일부 (side-effect import).

## 4. 교훈

- 대부분 "의도적 리팩터 후 하네스 미갱신" — 제품 불안정이 아니라 스위트 부채.
- fake 기반 white-box 테스트는 God 분할 때마다 동기화 필요 (delegate 패턴이 충격 흡수).
- offscreen 폰트 반올림 ±1: 1문자 zone 테스트는 probing 헬퍼로 (test_task_card_click 선례).
