# TUI 행 리듬 조사 리포트 (2026-10-09)

> 범위: TUI 패널 줄간격·행높이 편차·폰트·간격. ENTRY 기능과 무관.
> 선행: BUG-7 (이모지), ADR-010 (결정).

## 1. 증상

- 행간격 협소 + 기호·CJK 행 팽창 → 리듬 붕괴 (실앱 스크린샷).
- `[✓]` 해제 시 컬럼 깨짐 — 별건으로 해결済 (`[•]` U+2022, 동일폭 21px 실측).
- 플리 목록 빈공간 — 별건으로 해결済 (`7cd8624`, 실행 빌드 구버전 문제).

## 2. 검토한 외부안 4종 + 변형 2종

| 안 | 판정 | 이유 |
|---|---|---|
| QListView + uniformItemSizes + Delegate | 기각 | 콘솔 전면 재작성. 미관 대비 과도 |
| QPainter 텍스트 직출력 | 기각 | 선택·접근성·줄바꿈 재구현. 동상 |
| 넉넉 FixedHeight (CJK 기준) | 실험 ① | 박스 ≥ 콘텐츠면 재계산 불필요 — 미실측이라 확정 불가 |
| CJK 통합 폰드 (Sarasa / Cascadia CJK) | 채택 방향 | 구조적 해결. 번들·위임 충돌 확인 필요 |
| view 레벨 클리핑 | ADR에 흡수 | = 넉넉 박스의 다른 말 |
| 1.4 간격 | ADR에 흡수 | 박스 = 기준 × 1.4로 별도 코드 없음 |

## 3. 실측 기록

- `[•]`/`[ ]` 동일폭 21px, `inFont True` (Cascadia Mono 내장).
- 이모지 14px → 20px (기존 BUG-7). CJK 약 +1px (기존 판단: 방치).
- 격자는 이미 블록 rect 추종 (`tui_grid.py:149-155`) — 제안자의 "고정 수식" 전제 오판.
- QTextBlockFormat 4종·QSS line-height 무효 (기존 기록).

## 4. 측정 코퍼스

- `https://www.youtube.com/watch?v=02KRAshCGW0w&list=PLGPghxyurUFI&pp=sAgC`
  (watch+list 정상 판정 — URL 버그 아님, ENTRY 40행 오픈 확인).
- 포함 문자: 반각 카타카나(`ｶ` `ﾈ`), 화살표(`→` `⇒`), `×`, `°`, 한중일 혼합.
- watch+list 분석이 플리로 뜬 것은 BUG-27 정상 동작이다.

## 5. 남은 일 (순서)

1. 실험 ①: Tall 코퍼스 박스 전/후 블록 높이 분산 + 이모지·CJK 무결 (잘림 없음).
2. 통과 → 본적용 (`_insert_clamped` 일원화 확인 후). 불통과 → 대안 C.
3. 폰트 선정 (Cascadia Code CJK 입수 시도 → 불가 시 Sarasa Term J) + 번들·Core Text 확인.
4. 중복 시 `_calibrate_emoji_font` 삭제 검토 (박스 먼저, 삭제 나중).
