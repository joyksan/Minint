# TODO — God-object 분할 + 이월 백로그

> 전신: `tasks/archive/[v4.0.0]todo_overengineering_20261008.md` (Phase 0~4 전부 닫힘, 1471 passed).
> 가드레일 후보 G1–G13은 전신 부록에 — 승격 시 `docs/guides/DEVELOPMENT_GUARDRAILS.md`로.
> 원칙: 전신과 동일 (항목 착수 전 전수 grep → 수정 → `pytest` + `ruff` → 1 Task = 1 커밋, 코드·문서 동시).
> 분할 추가 원칙: **이동만, 로직 변경 금지** — 동작 보존이 깨지면(테스트 실패) 중단하고 실측한다.
>
> ## 리스크 수용도 (릴리스 전제): 원자적 실행이면 중 리스크까지 감수한다.
> - 수용: 항목당 1커밋 + 전량 pytest + ruff. 깨지면 해당 커밋만 revert.
> - 불수용: 무음 데이터 손실형, 양 OS 미검증 플랫폼 분기, 사용자 가시 회귀 중 복구 불가형.
> - 베이스라인: 1471 passed, 21 skipped, ruff clean (2026-10-08).

---

## 0. God-object 실측 (2026-10-08)

| 파일 | 줄 | def | 판정 |
|---|---|---|---|
| `minint/ui/main_window.py` | 2699 | 109 | **분할 대상** — 아래 4 seams + shell |
| `minint/control/pot_coordinator.py` | 762 | — | 후보 (POTManager 수명주기 + heal + 버스 발행 혼재) |
| `minint/core/diagnostics/log_emitter_service.py` | 707 | — | 후보 (포매터 vs 빌더 vs 에러표준 3역할) |
| `minint/workers/analyzer.py` | 482 | — | 보류 (단일 책임: 분석 — 길지만 응집) |
| `minint/control/startup_coordinator.py` | 441 | — | 보류 (기동 판정 단일 책임) |

### MainWindow seams (메서드 기준, 실측)

| Seam | 메서드군 | 규모 |
|---|---|---|
| G-STARTUP | `_start_update_check`·`_on_update_check_done`·`_start_first_run_provisioning`·`_start_repair_provisioning`·`_on_stale_found`·`_on_upgrade_done`·`_on_deps_failed`·`_retire_qthread`·`_drop_retired`·`_verify_payload_integrity`·`_retry_deps`·`_on_startup_unlocked`·`_ensure_gate_state` | ~450줄 |
| G-ANALYZE | `run_analysis`·`_arm/_disarm_analysis_watchdog`·`_on_analysis_timeout`·`_maybe_retry_analysis`·`_run_pending_retry`·`_is_stale_analyze_signal`·`on_analyze_success/error`·`stop_analysis_anim`·`_ensure_pot_for_info`·`_preflight_deps_check`·`_platform_of_url` | ~350줄 |
| G-PICK | `_start_pick_flow`·`_open_pick`·`_close_pick`·`_show_pick_menu`·`_on_pick_click/key`·`_refresh_pick_spec`·`_clear_pick_key_handler`·`_start_ids_for`·`_on_format_confirmed/cancelled`·`_spec_component_id`·`_replace_analysis_stream_spec`·`_submit_pick`·`_cancel_pick` | ~350줄 |
| G-DOWNLOAD | `toggle_download`·`_start_download`·`_wait_pot_if_needed`·`on_download_finished`·`_on_bus_download_finished`·`abort_download`·`_esc_action`·`add_concise_task_separator` | ~250줄 |
| G-SHELL (잔류) | init/setup·액션바 배선·버튼·다이얼로그·keyPress/closeEvent·로그 렌더 위임·버스 구독점 | ~800줄 |

선행 사례: `ConciseLogConsole` (위젯을 받는 합성 클래스), `MediaController(view)` — 합성이지 믹스인이 아니다.

---

## Phase 0 — 결정 1건 (코드 손대기 전)

- [x] **D-GOD-SEAM**: 분리 기제 결정 — 합성(도우미가 `win` 참조, `MediaController` 선례) vs 믹스인.
  Qt 소유권(QObject 부모·시그널)은 MainWindow에 잔류, 로직만 이전이 원칙. 결정 후 G-1~G-4 동일 기제. (합성 `DownloadCoordinator(main_window)` 확정)

## Phase G — MainWindow 분할 (순서: 의존 적은 것부터)

- [x] **G-1 G-DOWNLOAD** (~250줄, 최소): 다운로드 흐름. 경계: `ctrl`·`console`·`action_bar`는 win 경유.
  DoD: 전량 green + 수동 다운로드 1건 (성공·실패 각 1). -> `minint/control/download_coordinator.py` 이관 완료 (538줄 삭감).
- [ ] **G-2 G-ANALYZE** (~350줄): 분석 흐름. 주의: `_analysis_seq`·워치독 소유권 — 소유자는 win, 판정은 이전.
  DoD: `test_analysis_timeout` 전량 + 실네트워크 분석 1건 (ANAL OK 카드).
- [ ] **G-3 G-PICK** (~350줄): 포맷 고르기 흐름. 주의: `_format_picker_controller` 수명 — win이 소유.
  DoD: pick 테스트 전량 + 수동 pick 1건.
- [ ] **G-4 G-STARTUP** (~450줄, 최대): 기동·수급 오케스트레이션. 주의: `update_worker`·`_pot_manager` 생성 주체.
  DoD: 기동 테스트 전량 + 앱 재기동 수동 확인 (READY·F12).
- [ ] **G-5 G-SHELL 확정**: 잔류 ~800줄이 shell인지 제2 god인지 판정. shell이면 완료 선언, 아니면 G-6 분기.

---

## Phase P — 핵심 기능 플랜 연계 (v4.0.0)

- [x] **Plan [17] 다중 다운로드 WorkerPool & 백엔드 오케스트레이션**:
  - `TaskManager` 워커 풀 & 동시성 제어기 (`minint/control/task_manager.py`)
  - `DownloadTask` 불변 도메인 모델 (`minint/core/task_model.py`)
  - `DownloadCoordinator` 분리 및 연동
  - **피봇 완결**: 독립 위젯 전면 배제 및 `ConciseLogConsole` 단일 뷰포트 복원 완료 (`9851c82f`).
- [ ] **Plan [18] TUI History Explorer & SQLite Archive**:
  - `HistoryStore` 무의존성 고속 SQLite 스토리지 (`minint/core/history_store.py`)
  - `HistoryLayoutEngine` 3-패널 모노스페이스 텍스트 조판 (아스키 `│` 배제, 공백 분할)
  - `TuiGridOverlay` QPainter 정수 픽셀 세로선 연동
  - 단일 뷰포트 `ViewMode` 전환 (`STREAM` ↔ `EXPLORER`, `F5`) 및 키보드/마우스 히트테스트 원터치 액션 (`Enter`/`O`/`R`/`Del`)

## Phase H — 후보 판정 (G-5 후)

- [ ] **H-1**: `pot_coordinator.py` (762) — 수명주기/heal/버스 3역할 분리 여부.
- [ ] **H-2**: `log_emitter_service.py` (707) — 포매터/빌더/에러표준 3역할 분리 여부.
- [ ] 제외 가능 — "길지만 응집"이면 잘라내지 않는다 (G10 층위 API 패턴).

## Phase I — 1000줄 초과 분할 (2026-10-09 실측)

- [ ] **I-1**: `core/media.py` (1286) — seams: ①코덱/랭크/itag ②분석 카드 ③포맷 표 ④ENTRY 표 ⑤파일 처리. ③④ 표 조판 묶어 3분할. 주의: 테스트가 `minint.core.media` 직접 참조 — re-export 정리 병행.
- [ ] **I-2**: `ui/log_console.py` (1271) — seams: GridTextEdit(+userData/hover) / ConciseLogConsole / 순수헬퍼(예산·절단·spans, Qt 의존이라 ui 잔류).
- [ ] 제외 — `scripts/heal_matrix.py` (1671): 단일 목적 E2E 드라이버, 정책 범위 `minint/` 한정.

---

## 이월 백로그 (전신에서 — 순서 무관)

- [ ] **B-STDLIB** (F-STDLIB 유보): os.path 20파일 → pathlib, 파일 단위. 조건: Windows 실기 검증.
- [ ] **B-WIN** (G-8): Windows 플랫폼 분기 검증 — 실기 확인 전까지 유보.
- [ ] **B-G5-TEST**: 쿠키 게이트 단언 테스트 (G5 후보 상태 — 현재 없음).
- [ ] **B-GUARD-PROMOTE**: G1–G13 후보 승격 심사 (전신 부록 참조). 실측 1건당 1항 원칙 유지.
- [ ] **B-DEAD-COLOR**: `LOG_COLOR_QUEUE` (#707070) 미사용 상수 제거 — 전수 grep 무참조 확인됨(2026-10-09). theme 정의 + 문서 언급 정리.

---

## 검증 명령어

```bash
uv run pytest tests/ -q
uv run ruff check minint/ scripts/ tests/
```

---

## Phase A — 오디오만 다운로드 풀스택 (2026-10-10 사용자 지정)

> 배경: `audio_only`+`container(mp3/m4a/webm)` 풀스택은 YouTube-VOD 전용으로만
> 배선돼 있음 (`options.py`+`client_opts.py:54-61`). YouTube-LIVE는 미배선,
> 치지직-LIVE는 `-vn`만 되고 컨테이너가 mp4로 강제됨, 라이브 썸네일 코드 없음
> (2026-10-10 전수 grep 실측). 원칙: 항목 착수 전 전수 grep → 수정 →
> `pytest` + `ruff` → 1 Task = 1 커밋.

- [x] **A-0 카드 문구·색 결정 (코드 손대기 전)**: 오디오만 모드 카드 2행은
  `▪ Audio only  KIND · ACODEC abr asr (aid)` — `Audio only` 전용 색상은
  **핑크 `#e8a7c3` 확정** (2026-10-10, ID 라벤더 이사 후 빈 자리 승계 —
  사용자 지정, `tasks/preview/palette.html` adopted 등록).
  **`▪` 리드도 함께 핑크** — KIND(VOD 파랑 등)는 기존 색 유지.
  KIND(VOD/LIVE/CLIP/SHORTS…)는 유지 — 미디어 종류 구분자라 생략 금지.
- [x] **A-1 분석 카드 오디오 전용행** (`core/media.py:413` `format_analysis_card_spans`):
  `audio_only`면 비디오 스펙(res·vcodec·vbr) 슬롯을 내리고 `Audio only KIND · …`
  행을 조판. `audio_only` 플래그 운반 경로(analyzer → main_window → card 호출부)
  착수 전 전수 grep. DoD: 카드 테스트 + 수동 분석 1건(오디오행目視).
- [x] **A-2 선택기 오디오 목록만** (YouTube-LIVE는 제외 — 레코더 구조상 불가):
  오디오만 모드에서 포맷 선택기는 AUDIO 열만 표시. VIDEO 열 제거 시
  `picker_audio_start`·클릭 매핑·`row_ids` 동반 수정 여부 grep. DoD: pick 테스트 전량.
- [x] **A-3 치지직 V+A 분리 목록** (비디오·클립·라이브): 현재 결합형(V+A 한 행)을
  v/a 분리 목록으로 만든다. 분석기(`analyze_chzzk_*`)가 무엇을 주는지 착수 전
  전수 grep — 분리 정보가 없으면 목록 생성 불가이므로 A-3가 전체 선행 조건.
  DoD: 분리 목록 단위 테스트 + 수동 pick 1건.
- [x] **A-4 치지직 라이브 오디오 컨테이너 추종** → **mp3 단일로 확정**
  (2026-10-10 사용자 결정: 치지직 오디오는 "mp3로만", 폴백 없음).
  VOD/클립/라이브 전부 다운로드 후 libmp3lame VBR(`-q:a 2`) 후처리.
  컨테이너 설정은 YouTube 경로 전용이다.
  순서대로 — ① `naming.py:53` `.mp4` 하드코딩 해제 ② `prepare_live_paths:145-147`·
  `_remux:170-172` mp4/mkv 게이트에 오디오 컨테이너 허용 ③ `-c copy` 대신
  컨테이너별 오디오 트랜스코딩. **코덱 삼체제 확정** (2026-10-10):
  `mp3 → MP3(libmp3lame)·.mp3` / `m4a·mp4a → AAC·.m4a` (둘 다 현행 유지,
  재인코딩이라 소스 불문) / `webm → OPUS·.webm` (opus 소스는 passthrough,
  아니면 libopus 트랜스코딩 — 현행 "변환 없음"이면 AAC 소스가 `.m4a`로 새는
  결함이 있어 폴백으로 바로잡는다) / **`mkv → 원본복사·.mkv` (2026-10-10 수정 —
  마트료시카는 AAC·OPUS·MP3를 다 담아 변환이 필요 없다. "Original audio"
  라벨과 일치. `AUDIO_CONTAINER_OPTIONS`에 mkv 추가 + 썸네일 PP는 mkv branch
  정식 지원)**.
  치지직 VOD
  (`chzzk.py:149-199`, 원본 직수신)도 범위 포함 여부 A-3 실측 후 결정.
  DoD: 컨테이너별 실파일 1건씩 + 코덱 프로브 확인.
- [x] **A-5 썸네일 합성 — VOD** (완료): `EmbedThumbnail`만 주입하고 `writethumbnail`
  미설정이라 PP가 "no thumbnails on disk" 무음 스킵이었다 (벤더 소스 실측).
  `writethumbnail=True` 병행으로 수리 (임베드 후 잔류 파일은 PP가 삭제).
  치지직 VOD는 `thumbnailImageUrl` 수신 + 수동 첨부 (mp3/mkv만).
- [x] **A-4b VOD/클립 오디오 추출 배선** (완료): `_download_chzzk`에 다운로드 후
  변환 단계 — mp3 파일 아니면 mp3-in-mkv 둘 중 하나 (m4a/webm 설정이어도
  mkv로). VOD mp3(`-q:a 2` VBR)와 같은 품질 정책. 실패 시 원본 유지.
- [ ] **A-5b 썸네일 합성 — 라이브/치지직** (후속): `thumb_url` 데드 파라미터에
  물을 썸네일 URL 원천이 없다 (치지직 API 무키, YT라이브 오디오 경로 제외).
  원천 확보(네트워크 실측) 후 수동 ffmpeg 첨부 설계. DoD: 산출물 내장 확인 1건.
- [ ] **비목표**: YouTube-LIVE 오디오만 (레코더가 `-c copy` TS 고정 — 별도 설계 필요),
  결합표(`yt-dlp -F` 순서) 열 변경.
