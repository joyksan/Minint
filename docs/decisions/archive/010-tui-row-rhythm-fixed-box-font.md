# ADR-010: TUI 행 리듬은 CJK 통합 폰트로 — 박스 접근 폐기, 콘솔 유지

## Status
Accepted (폰트 선정 대기) — FixedHeight 박스안은 실험 ①에서 사망 확인 후 revert.

## Date
2026-10-09 (실험 ① 결과 반영)

## Context
TUI 패널 행간격이 협소하고, 기호·CJK가 오면 Qt가 행을 벌려 리듬이 깨진다.
HTML 목업(`line-height` 고정)은 균일하지만 실앱(QTextDocument)은 글리프별 재계산.
코드 내 선행 기록: BUG-7 (이모지 폴백 ascent로 14px→20px 팽창 → 폴백 글리프만
측정·축소하는 `_calibrate_emoji_font`로 봉합. 한글·CJK는 1px 차이라 손대지 않음).

외부 검토안 4종 + view-클리핑안 + 1.4 간격안을 실측·원칙 대조했다.

## Decision
1. **QTextEdit 유지.** QListView 이관·QPainter 전면 재작 기각 — spans 색·
   verbatim·클릭 매핑·reflow·버퍼 재구현 비용이 미관 대비 과도.
2. **FixedHeight 박스안 폐기 (실험 ① 사망).** 세 경로 전수 실측:
   - merge/setBlockFormat 후: 저장만 되고 렌더 무시 (19.6 저장 → 15.0 렌더)
   - insertBlock 시점: 동일 무효 (natural/box15/box19.6 전부 `[14.0, 20.0, 15.0]`)
   - offscreen b15/b20 스크린샷 차이는 박스 효과가 아니라 폰트 타이밍 artifact.
   - 결론: 이 Qt 빌드에서 행 높이는 콘텐츠 메트릭만 따른다. 강제 수단 없음.
   - `f8d3e07` revert済 (동작 없는 코드 + 저장값 단언 테스트).
3. **CJK 통합 모노스페이스 폰트로 교체 — 유일한 구조적 해결.**
   레이아웃이 콘텐츠만 따르므로, 메트릭이 통일된 폰트면 전행 동일 높이가
   연산 결과로 나온다. 1순위 Cascadia Code CJK, 차선 Sarasa Term J (둘 다 OFL).
4. **간격 1.4는 폰트 교체 후 재논의.** 마진·박스 강제 수단 전멸.
   폰트 교체로 균일해진 뒤에도 빽빽하면, 그때 호흡 수단을 찾는다.
5. **이모지 축소 유지.** 박스가 죽어서 대체 수단이 없음. CJK 본문 축소 금지는 유지.

## 근거 — 실측·코드

| 요소 | 상태 | 근거 |
|---|---|---|
| 격자 추종 | **이미 됨** | `tui_grid.py:149-155` 블록 rect 순회 (고정 피치 없음). 세로줄이라 행 편차와 무관 |
| `[•]` 동일폭 | **통과** | `inFont True`, `[•]`=`[ ]`=21px |
| FixedHeight 무효 기록 | 조건부 | 박스 14px < 콘텐츠라 재계산 당연 — generous 박스는 미실측 (실험 ①) |
| QSS line-height | 무효 | 레이아웃 재계산 (기존 기록) |
| CJK 1px / 이모지 6px | 실측済 | BUG-7 코멘트 |

## Alternatives Considered

### 대안 A: QListView + uniformItemSizes + Delegate 클리핑
- 기각. 콘솔 전면 재작성. 원자 단위 원칙 위반 수준 덩치.

### 대안 B: 텍스트까지 QPainter 직출력 (터미널 에뮬 방식)
- 기각. 선택·접근성·CJK 폭·줄바꿈 재구현. A와 동일 사유.

### 대안 C: 넉넉 FixedHeight 없이 현행 유지 + 범인 축소만
- 후순위. 폰트 교체 없이 축소 나열이 늘어나고, 미지 스크립트에 무력.

### 대안 D: 마진 1~2px로 호흡만 (박스 없이)
- 폐기. 키 큰 행은 여전히 튐 — 박스가 포함하므로 별도 코드 불필요.

## Consequences
- 실험 ① (네이티브, pilot hook eval): natural `[14.0, 20.0, 15.0]`,
  box15/box19.6 동일 → FixedHeight 전경로 무효 확정.
- offscreen b15/b20 스크린샷 차이는 박스 효과가 아님 (artifact — 판단 오염 주의).
- 본적용 없이 revert. 렌더 높이 강제 수단은 이 빌드에 없음.
- 남은 길: 폰트 교체 (메트릭 통일) + 이모지 축소 유지.
