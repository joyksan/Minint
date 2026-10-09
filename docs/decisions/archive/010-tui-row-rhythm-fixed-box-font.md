# ADR-010: TUI 행 리듬은 앱 소유 레이아웃으로 — 폰트안 폐기, 콘솔 유지

## Status
Superseded — Decision 3 (폰트 교체)이 2026-10-09 후속 실측·원칙 대조로 폐기됐다.
현행: 설계 철학 §12 (TUI 행 기하 소유권) + 플랜 [15] LAY-1~4.

## Date
2026-10-09 (초판) / 2026-10-09 후속 개정 (폰트안 폐기, 레이아웃안 채택).

## Context
TUI 패널 행간격이 협소하고, 기호·CJK가 오면 Qt가 행을 벌려 리듬이 깨진다.
HTML 목업(`line-height` 고정)은 균일하지만 실앱(QTextDocument)은 글리프별 재계산.
코드 내 선행 기록: BUG-7 (이모지 폴백 ascent로 14px→20px 팽창 → 폴백 글리프만
측정·축소하는 `_calibrate_emoji_font`로 봉합. 한글·CJK는 1px 차이라 손대지 않음).

외부 검토안 4종 + view-클리핑안 + 1.4 간격안을 실측·원칙 대조했다.

## Decision
1. **QTextEdit 유지.** QListView 이관·QPainter 전면 재작 기각 — spans 색·
   verbatim·클릭 매핑·reflow·버퍼 재구현 비용이 미관 대비 과도.
2. **FixedHeight 박스안 폐기 (실험 ① 사망 + 이번 세션 4경로 재확인).**
   값은 저장되나 렌더가 무시한다 (14.0·24.0·순서변형·sweep 전부 동일).
   `QTextBlockFormat` 튜닝은 종료.
3. **~~CJK 통합 모노스페이스 폰트로 교체~~ → 폐기.**
   폰트로 균일을 맞추면 콘텐츠 변경 시 무한 재검증
   (combining mark·variation selector·CJK ext…). 가드레일 12-a 위반.
4. **행 geometry 앱 소유 (`TuiTextDocumentLayout`, `y = row * ROW_H`).**
   shaping·폴백은 `QTextLayout`에 위임, 좌표만 소유. 선택·편집·클립보드는 Qt 유지.
5. **이모지 축소 유지 (잠정).** 레이아웃 확정 후 삭제 검토 (박스 먼저, 삭제 나중).

## 근거 — 실측·코드

| 요소 | 상태 | 근거 |
|---|---|---|
| 격자 추종 | **이미 됨** | `tui_grid.py:149-155` 블록 rect 순회 (고정 피치 없음). 세로줄이라 행 편차와 무관 |
| `[•]` 동일폭 | **통과** | `inFont True`, `[•]`=`[ ]`=21px |
| FixedHeight 무효 | **확정** | 이번 세션 4경로 (좁은·넉넉 박스 포함) 전부 렌더 무시 |
| QSS line-height | 무효 | 레이아웃 재계산 (기존 기록) |
| CJK 1px / 이모지 6px | 실측済 | BUG-7 코멘트 |
| 70행 tall 표 균일 | **통과** | 파일럿 실배선 스크린샷 (LAY-2a) |
| repaint 예약 | **필수** | `updateBlock`/`update` 미발행 시 화면 멈춤 (LAY-2c) |

## Alternatives Considered

### 대안 A: QListView + uniformItemSizes + Delegate 클리핑
- 기각. 콘솔 전면 재작성. 원자 단위 원칙 위반 수준 덩치.

### 대안 B: 텍스트까지 QPainter 직출력 (터미널 에뮬 방식)
- 기각. 선택·접근성·CJK 폭·줄바꿈 재구현. A와 동일 사유.

### 대안 C: CJK 통합 폰드 (Sarasa / Cascadia CJK)
- 폐기. 관측값은 균일해지나 행 균일을 폰트 선정에 종속시켜 콘텐츠 변경 시
  재검증이 무한히 따른다. §12와 정면충돌.

### 대안 D: 마진 1~2px로 호흡만 (박스 없이)
- 폐기. 키 큰 행은 여전히 튐 — 박스가 포함하므로 별도 코드 불필요.

## Consequences
- `f8d3e07` revert済 (동작 없는 코드 + 저장값 단언 테스트).
- `minint/ui/tui_doc_layout.py` 신설 — LAY-1 (골격·draw·hitTest·배선) 완료.
- `TUI_ROW_H = 24.0` 잠정 (LAY-3b에서 확정).
- `_calibrate_emoji_font` 삭제 검토 대기 (LAY-4).
