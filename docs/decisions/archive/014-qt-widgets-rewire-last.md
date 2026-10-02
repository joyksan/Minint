# ADR-014: Qt 위젯은 배선을 의심한다 (드롭다운 정렬 6차례)

## Status
Accepted

## Date
2026-09-30

## Context
컨테이너 컨테이너 드롭다운에 "지원 코덱"을 넣으면서 시작된 UI 작업이
드롭다운 **양식 통일**로 확장됐습니다. 유저 요구는 정확했습니다:
> "이거 양식 말하는거임. 드롭다운 폭도 이 박스랑 똑같이 하고, 모서리는
> 둥글게 하지말고 각지게 해"

그 과정에서 **6차례** 어긋남을 잡았습니다. 매번 "이것만 고치면 끝"인 줄
알았고, 매번 다른 지점이 남아 있었습니다.

## Decision

### 1. delegate는 목록 행만 그린다

가장 충격적인 발견이었습니다. 실측 계측:

```
disabled 상태에서 delegate.paint 호출 횟수: 0
enabled  상태에서 delegate.paint 호출 횟수: 0
```

**Qt는 닫힌 콤보 박스의 라벨을 delegate로 그리지 않는다.** QComboBox가
직접 그리고 delegate는 **목록 행에만** 쓴다. 그래서 `option.widget`으로
"닫힌 라벨 vs 목록 행"을 구별하려는 시도는 **구조적으로 불가능**하다.

→ 닫힌 라벨 교체는 `CustomComboBox.paintEvent`를 가로채서 한다.

### 2. Qt는 배선을最后一次에 덮어쓴다

`showPopup`가 끝나면 Qt가 view를 **마지막으로** 재배치한다. 그래서:

| 방법 | 결과 |
|---|---|
| `setMinimumWidth/MaximumWidth` | 무시됨 (내용 폭으로 덮어씀) |
| `setFixedWidth` | 덮어씀 |
| `popup.setFixedWidth` | 덮어씀 |
| 동기 `setGeometry` | 덮어씀 |
| `QTimer.singleShot(0)` | 덮어씀 |
| **`eventFilter`(LayoutRequest/Show/Resize)** | **먹힘** ✅ |

`QComboBoxPrivateContainer`는 **보이는 순간**에 자식을 배치한다. 그 신호를
받아 한 번 더 맞추는 경로가 유일하게 실제로 작동했다.

### 3. 세로 좌표는 Qt의 판단을 존중한다

`popup.move()`가 **세로까지** 덮어쓰니 **드롭다운이 위로 날아갔다**
(콤보 bottom 76 → popup 42, 34px 역행). Qt는 화면 하단 근처 콤보면 목록을
위쪽으로 펼치는데(아래 공간이 없으므로), 우리가 그 좌표를 덮어썼다.

→ **좌우만 맞춘다. 세로는 절대 건드리지 않는다.**

### 4. nudge는 `moveTop`으로 직접 옮긴다

`adjusted(l, t, r, b)`는 **네 변을 모두** 이동시켜 rect가 커지고,
`drawText(AlignVCenter)`가 그 중앙에 그리므로 nudge가 **0이 된다**:

```
QRect(0,24,400,24) + nudge -1/-2/-4 → 중앙 모두 35px (변화 없음)
```

상단만 옮겨도 `0`과 `-1`이 동일했다(2px 단위 양자화). rect 높이는 유지한
채 **y 좌표만 직접 이동**해야 값마다 1:1로 반응한다:

```python
if nudge_y:
    text_rect.moveTop(text_rect.top() + nudge_y)
```

> **부호 주의**: `moveTop`은 **양수 = 아래쪽**이다. "위로 올린다"는 표현과
> 반대라 주석에 남겼다.

### 5. 닷 정렬은 글자 수로 간격을 준다

px 하드코딩은 고정폭 폰트에서 깨진다. Cascadia Mono는 전 글자 7px라
`gap=6(px)`이 글자보다 짧아서 최장 이름(`webm`)의 닷이 겹쳐 **사라졌다**.
→ 간격 단위를 **글자 수**로 바꿨다.

## Consequences

**설정**
```python
_ITEM_LEFT_PAD   = 12   # 목록 좌측 여백
_ITEM_NUDGE_X    = -1   # 목록 텍스트 좌 → 1px
_ITEM_NUDGE_Y    = -1   # 목록 세로 → 라벨 위치에 정렬
_ITEM_ROW_H      = 24   # 콤보 박스 높이와 동일
_DOT_GAP_CHARS   = 2    # 닷 좌우 2칸 (라벨 `  ·  ` 와 동일)
```

**교육적 가치** — Qt 같은 프레임워크가 관리하는 영역에서 **신호를 개별적으로
고치려는 시도는 실패한다.** 재계산/재배치 경로를 먼저 찾아야 한다. 그리고
**측량이 없으면 "고쳤겠다"와 "고쳤다"를 구분할 수 없다.** nudge가 안 먹히는
것도, 컨테이너 행이 사라진 것도, 화면 캡처 없이 delta를 계산한 것까지
모두 계측이 먼저였다.

**한계 (기록)**
- 좌우 2px(`_POPUP_FRAME`)는 Qt popup 컨테이너 프레임이라 못 없앤다.
  텍스트 시작점만흡수해 시각적 어긋남을 없앴다.
- 높이는 항목 수 × 행 높이로 잡아야 Qt가 view를 content보다 작게 만들지
  않는다. 그랬던 적에 마지막 항목이 화면 밖으로 밀려 "항목을 빼먹었다"는
  인상이 났다(실제론 잘린 것).

## Related
- [P3-10 2단계](TODO.md#p3-10) — 진행 하트비트 제자리 갱신 (동일 delegate 인프라)
