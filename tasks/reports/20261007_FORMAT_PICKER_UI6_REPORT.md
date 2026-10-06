# Format Picker UI 6문제 원인 분석 — 2026-10-07 (코드 실측, 수정 없음)

> **트리거**: 사용자 실측 스크린샷 2장 (표 렌더 성공 후 상태).
> **방법**: 렌더·입력·조판 경로 코드 대조. 아래 파일:행은 전부 실측.

---

## 1. 마우스 선택 불가 — 입력 배선 자체가 없음

- 표는 콘솔 텍스트일 뿐, 클릭을 행으로 바꾸는 코드가 repo에 없음.
- 기하 모델은 있음 (`format_picker_overlay.py:314` `hit_test`, `:304` `get_row_rect`,
  `:277` `compute_row_y`) — 그러나 호출자가 없음 (grep 무hit).
- `mousePressEvent`/event filter → controller 매핑이 필요. 블록 번호→표 행 오프셋 계산 포함.

## 2. Tab 무응답, Left/Right 미구현 — 포커스 선점 + 미배선

- `main_window.py:1879-1886` Tab 라우팅은 있으나, 포커스가 `url_input`에 있으면 Qt가
  Tab을 포커스 이동으로 소비해 `MainWindow.keyPressEvent`까지 도달하지 않음.
  Up/Down/Enter/Esc는 라인에디트가 소비하지 않아 동작 — Tab만 죽는 이유.
- Left/Right는 라우팅 자체가 없음. 사용자 제안(좌우키 전환)대로 추가하면 해결.
  Tab 살리려면 포커스 정책 변경이 필요하나, 좌우키면 불필요.

## 3. 컬럼 강제 렌더링 — 2개 층이 표 텍스트를 다시 해석함

- (a) `_line_segments` (`log_console.py:1217`): `partition(": ")`, `startswith("[v]"/"[+]"/"[~]")`,
  `" | 용량:" in line` 등으로 색·역할을 추론. 표 행(`> 399 1080p …`)이 이 판정을 탐.
- (b) `TuiGridOverlay` (`tui_grid.py:164-165`, `:236-238`): 비어 있지 않은 **모든** 블록에
  고정 x 세로선을 덧그림. 표 행 제외 개념이 없음 — 표 위 `│`는 여기서 옴.
- 표는 `│`를 텍스트에 넣지 않는 계약(`media.py:361-362`)인데 오버레이가 그려서 계약 파기.
- 수리: verbatim 블록 개념 (이벤트 플래그 → 세그먼트 생략 + 오버레이 행 제외). spans 설계와 합류.

## 4. 헤더 높이 불일치 — 좌우 표 헤더가 같은 줄에 없음

- `format_picker_lines` (`media.py:412-423`): video 제목→video 컬럼→audio 컬럼→공백→audio 제목 순 발행.
  video 헤더 2줄과 audio 헤더가 다른 줄에 있어 좌우 열 제목이 어긋남.
- 수리: 같은 줄 공유로 재구성 — 1행 `video제목 + audio제목`, 2행 `video컬럼 + audio컬럼`.
  높이 불일치가 구조적으로 불가능해짐.

## 5. 오디오 ID 잘림 — 고정폭 5의 한계

- `PICKER_VIDEO_COL_WIDTHS`/`PICKER_AUDIO_COL_WIDTHS` ID 폭이 둘 다 5 (`media.py:297-299`).
- DRC ID 7자 (`250-drc`) → `_fit`이 `250-…`로 절단 (`media.py:308-320`).
- ID는 선택 식별자라 절단 금지. 양쪽 ID 폭 5→8 (`hls-1234`까지 수용).
  기하 모델이 같은 상수를 쓰므로 hit-test 정합 유지, 테스트는 상대폭 assert라 안전.

## 6. Enter 이중 + UX 개편안 (사용자 제안 채택)

- 현행: Enter = 확정 + 다운로드 즉시. 검토 단계 없음.
- 개편: `pick_format` 체크박스·자동 분기 폐지 → 액션바에 Format 버튼 신설.
  `[ F4: Load .txt ]` → `F4 .txt` (대괄호 제거) + 옆에 Format 버튼.
  Enter = 다운로드만, Format 버튼 = 현 분석에 pick flow.
- 영향: `action_bar.py:114-120` 버튼 신설·改名, `settings.py:181/420` 체크박스 제거,
  `config.py:377` 키 정리, `main_window.py:1970` 자동 분기 → 버튼 핸들러.
  테스트 1건 참조 (`test_startup_gate_regressions.py:163` cfg 키 — 정리 시 함께).

## 부기: 전량 표의 파생 위험 (B-F5)

- `_dedupe_by_label` (`client_opts.py:206`)이 표시 라벨로 dedupe — 전량 표에서
  m3u8/https 쌍의 라벨 충돌 시 실제 포맷 소실 가능. pick before fix 권장.
