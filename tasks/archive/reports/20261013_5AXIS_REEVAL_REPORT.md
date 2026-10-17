# 5대축 재평가 리포트 (5-Axis Re-evaluation Report)

> **일자**: 2026-10-13
> **베이스라인**: `e50549f` (Phase S + Phase V 검증분 전량 반영 후)
> **비교 대상**: `tasks/archive/reports/20261012_5AXIS_FULL_SCAN_REPORT.md` (@65868c2, 종합 34.6)
> **방법**: 동일 루브릭 (P0 −15 / P1 −8 / P2 −3 / P3 −1, 바닥 0점) + 동일 추가 페널티.
> PARTIAL은 결함 잔류로 전액 감점 (원 보고서와 동일 엄격 기준).
> 5축 병렬 실측 (코드 증거 기반, 항목별 file:line 확인).

---

## 1. 스코어보드

| 축 | 전회 | **이번** | P0 | P1 | P2 | P3 | 추가 페널티 |
|---|---|---|---|---|---|---|---|
| 1. Correctness | 16 | **94** | 0 | 0 | 2 | 0 | 0 |
| 2. Readability | 48 | **56** | 0 | 1 | 8 | 4 | −8 |
| 3. Architecture | 11 | **19** | 0 | 3 | 5 | 2 | −40 |
| 4. Security | 39 | **69** | 0 | 3 | 2 | 1 | 0 |
| 5. Performance | 59 | **59** | 1 | 2 | 3 | 1 | 0 |
| **평균** | **34.6** | **59.4** | 1 | 9 | 20 | 8 | −48 |

P0 5→1, P1 17→9. 잔류 P0 1건은 P-1 (PARTIAL 유지 — 아래 §5).

---

## 2. Correctness: 16 → 94

C-1~C-8 전량 FIXED (C-8 잔재 1곳 `main_window.py:5429`도 이번 회차에 `same_target`으로 전환 후 재확인 — 잔류 `in` 매칭 0건).
C-9 (데드분기·상수복제), C-10 (sham 테스트·무음 pass) OPEN — Phase V 백로그 유지.

**기각 1건**: `dispatch.py:65`의 `ctx.failed_targets` 덮어쓰기가 flatten 기록을
버린다는 지적 — 의도된 설계다. flatten 실패분은 단일 재시도로 이어지고
**재시도 결과로만 집계**해야 중복집계(1건→2건)를 피한다. outcome 버그 없음.

---

## 3. Readability: 48 → 56

R-2 FIXED (`needs_pot`→`task_model` 단일 출처, `_is_same_batch` 사본 삭제,
동일성 테스트). R-13 PARTIAL (GateState 호환 14→7, 잔류). 나머지 OPEN.

1000줄 초과 5개 파일 전부 증가 (괄호 안 전회):
`main_window` 5911 (5475), `log_console` 1714 (1667), `media` 1654 (1627),
`task_card_text` 1447 (1410), `download_coordinator` 1361 (1244).
페널티 −8 유지이나 증가 자체는 페널티 내 악화 — G-2 분할이 구조 해법.

---

## 4. Architecture: 11 → 19 (순수 59 − 40)

A-1 FIXED. A-7/A-11 PARTIAL (770). A-2 (`win.` 135→142), A-8 (22→25),
A-3 (5개 파일 전량 증가) 수치상 악화 — 기존 그룹 내 증가, **신규 위반 그룹 없음**.
이번 회차 추가 import (`needs_pot`·`same_target`)는 control/ui→core로
정상 방향이다. 페널티 −40 유지 (그룹 재계수 생략, 가정 명시).

---

## 5. Security: 39 → 69

S-1 FIXED (이번 회차 residual 추가 수리: uploader·id·chzzk date 살균).
S-4 FIXED (화이트리스트 점경계·0600·전용dir·양단 정리 전부 실측 확인,
旧 `/tmp` 경로 코드상 소멸).
S-2: P0 정의("상시 기동")는 해소 → FIXED. 단 `eval` 자체가 게이트 뒤에
잔류하므로 **S-2b P1 (−8) 신규計上** (삭제 요구는 세션 도구 필요로 기각,
사유 기록). S-3/S-5 (P1), S-6/S-7 (P2), S-8 (P3) OPEN.
`runner_service extract_cookies` 전역 덤프 경로는 호출부 0건 latent로 기록만.

---

## 6. Performance: 59 → 59 (구성 변화)

P-1 PARTIAL: 마감/삭제 폭풍은 실측 해소 (4000줄 기준 1.4s·4회 → 0.35s·1회,
`finalize_lines`/`remove_components` + 회귀 테스트). 그러나 항목 내
피커 `replace_component` 매-keypress 전체 reflow와 배치틱 이중 조판·O(V²)이
잔류하므로 P0 감점 유지 — 보수적 판정. P-1b (피커 surgical) Phase V 이월済み.
P-2~P-7 OPEN.

민감도注: 잔류를 P-1b (P2相当) 로 분리計上하면 71. headline은 엄격 기준 59.

---

## 7. 이번 회차 세션 신규 항목

| ID | 내용 | 상태 |
|---|---|---|
| S-2b (P1) | 게이트 뒤 `eval` 잔류 | OPEN (意図적 유지, env 명시 시에만 노출) |
| P-1b | 피커 multi-block surgical | Phase V 백로그 |
| C-8 잔재 | `first_url` 매칭 1곳 | FIXED (`e50549f`) |
| S-1 잔재 | uploader·id·date 미살균 | FIXED (`92b7d31`) |

신규 도입 결함: 확인된 것 없음 (C-2 alias·S-4 재검증 통과).

## 8. 남은 일 (Phase V)

C-9, C-10(sham 전수·414건), R-1/R-3~R-14, A-2~A-11 (G-2·레이어 재작업 연계),
S-2b/S-3/S-5~S-8, P-1b/P-2~P-7, 문서 정비. 80점대 진입 조건.
