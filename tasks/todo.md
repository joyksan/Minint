# TODO — 잔류: Task 28/C1/D4 watch + R1 부채

## 실측 수정 6차 (2026-10-07 오디오 정렬·원본·표기·스크롤)

- [x] **U26**: 스티키 바텀 — 바닥(+2px)에 붙어 있을 때만 새 로그를 따라감.
  테스트 1건. 가드레일 §49.

- [x] **U22**: 오디오 정렬 코덱 랭크 우선 — `(abr, rank)`가 `(rank, abr)`로.
  opus 128k(251)가 AAC 129k(140)를 이긴다. `audio_quality_key` 단일 출처.
  테스트 1건. 비디오는 `(height, fps, rank, tbr)` 그대로 + sb/mhtml 제외 유지.
- [x] **U23**: 오디오 원본 트랙만 — itag별 최대 접미사 생존 (`-1`, `-20`).
  태그 없이 구조로 판정, 순서 유지, 빈손 폴백. 테스트 1건.
  언어 설정은 YAGNI — 원본-only가 기본이면 풀 문제가 없음.
- [x] **U24**: 포맷 ID 표시 단축 — 베이스 itag (`251-1`→`251` 표시,
  매칭은 풀 ID). `base_format_id`, 카드·표 공통. 테스트 4건 개정+1건.
- [x] **U25**: 선택기 스크롤 점프·추적 — reflow 위치 보존(바닥 점프 제거),
  선택행 뷰포트 추적(밖일 때만 최소 이동). 테스트 2건.
- 답변 메모: 자동더빙(`-0` [id] dubbed-auto)은 일단 선택 자유로 유지.
  단, 기본 선택이 dubbed를 가리킬 수 있으니 다음 실측에서 확인할 것.
  → U23으로 해소 (기본 선택이 원본으로 자동 교정).

## 실측 수정 5차 (2026-10-07 VOD·클립·라이브 실측 후속)

- [x] **U15**: VOD·클립 출력이 CWD(프로젝트 폴더) 낙하 — `_download_chzzk`만
  `download_path` 합류 누락 (라이브는 됨). join + makedirs. 테스트 1건.
- [x] **U16**: VOD 취소 무시 런어웨이 — `_http_download`가 취소 플래그를
  안 봐서 ESC 후에도 백그라운드 수신 지속(400MB+). 매 청크 취소 확인 +
  %/펄스 틱(DL 슬롯) + 취소 시 부분 삭제(`UserCanceledDownload`→dispatch
  ABORT). 테스트 2건. VOD 이슈 4(ESC/URL잠금)는 이 hang의 연쇄 — 해소 전망.
- [x] **U17**: 카드 — KIND를 해상도 뒤로(`▪ 1080p60 VOD …`), 빈 abr/asr
  패딩 붕괴(`AAC-LC` 뒤 14칸 공백 제거), v쪽 acodec 폭 반영, IDs 꼬리공백
  삭제(꼬리공백이 `endswith` spans 검증을 깨서 카드 무색되던 회귀 수정).
  구 레이아웃 기대값 7건 개정.
- [x] **U18**: 분할표 좌우 독립 민트 — 줄별 spans로 열 구간만 칠함
  (선택=민트 고정, `>`=포커스). 클램프 맞춤 절단, reflow 복원.
  `tests/test_pick_highlight.py` 1건 + 판독기 수정.
- [x] **U19**: 포맷표 ACODEC 카드와 통일 — `normalize_audio_codec`을
  `short_codec`에 위임 (`AAC`→`AAC-LC`). 테스트 1건 개정.
- [x] **U20**: 라이브 FFMP 홍수 차단 + 취소분 리먹스 — `frame=`/`Opening`/
  MOOV 버스 제외(TUI는 펄스만, F12도 폭발 해소), 취소 시 temp.ts를
  mp4/mkv로 copy 리먹스(실패 시에만 temp 유지). 테스트 2건.
- [x] **U21**: Select는 저장, 다운로드는 Start — 확정 자동시작 폐지,
  `_picked_format` + Start 적용(URL 불일치 시 auto). 대역 2건. 테스트 2건.
- 답변 메모: 클립 FPS는 API(`encodingOption.fps`)가 안 줘서 `-`가 맞음 —
  코드는 이미 읽는다. VOD `PD_…` 꼬리공백은 U17로 소멸(KIND 전진으로
  정렬 대상 자체가 사라짐).

## 실측 수정 4차 (2026-10-07 치지직 포맷표 — 라이브·클립·VOD)

- [x] **U11**: 포맷 데이터 — m3u8이 CODECS/FRAME-RATE를 버리고 fps=0·
  H264/AAC 하드코딩 + 변형 URI 통째 ID. 파싱 실측 반영, live `hls-{height}p`,
  클립 인코딩명 ID(URL 통째 폐기, 중복은 `-2`), VOD ext/proto 보강.
  기존 `test_chzzk_live.py` ID 기대값은 새 규약으로 개정(일치성 의도 유지).
  테스트 `tests/test_chzzk_formats.py` 4건.
- [x] **U12**: 포맷 행 V+A+proto 기억 — `FormatRow.acodec/proto`,
  analyzer ext/protocol 통과. `tests/test_chzzk_formats.py` 2건.
- [x] **U13**: 결합 단일표 + 동적 열폭 — V+A 한 행이면 `yt-dlp -F`식
  단일표(ID EXT RES FPS TBR PROTO VCODEC ACODEC), 열폭은 행 최장 기준
  (상수는 하한, `PD_…` 통째 표시). 클릭 좌우 판정도 동적 오프셋으로
  동기화, 단일표 클릭은 행 선택. 판정은 행 데이터로(URL 추측 금지).
  테스트 4건.
- [x] **U14**: 선택행 민트 — verbatim 유일 생산자가 pick 표이므로
  `> ` 접두 줄만 민트(`LOG_COLOR_ACCENT`). 재조판 시 추적이라
  키보드·마우스 이동이 그대로 반영. `tests/test_pick_highlight.py` 1건.
- 답변 메모: VOD `PD_1080P_1920_8000_192`는 neonplayer 표현식별자이지
  코덱 번호가 아님 — 그대로 두는 게 맞음. yt-dlp식 `hls-N` 인덱스는
  yt-dlp 내부 명명이라 커스텀 스캔에서 재현 불가, `hls-{height}p`로
  동등 역할(짧고 유일하고 매칭 불변). yt-dlp 위임은 hang 리스크 있어 보류.

## 실측 수정 3차 (2026-10-07 치지직 전수 SKIP + 라이브 펄스 + 장문 ID)

- [x] **U7**: 치지직 다운로드 전수 SKIP — `_download_chzzk`가 존재하지 않는
  최상위 `stream_url`을 요구. 포맷별 `url` 선택(선택 id 우선·최고화질) +
  `/live/` URL은 VOD API 빈손 시 라이브 핸들러로 확인 후 위임(종료는 스킵).
  테스트 `tests/test_chzzk_download.py` 5건.
- [x] **U8**: 라이브 펄스바 — 바운스 헬퍼를 core로 승격(`make_bouncing_bar`),
  녹화 틱이 DL 슬롯 제자리 갱신 + F12 제외. `tests/test_live_recorder.py` 2건.
- [x] **U9**: 장문 ID 표시 단축 — `short_display_id` (슬래시 앞 라벨·URL 16자),
  다운로드는 원본 ID 매칭 불변. 폭 계산도 단축 기준.
- [x] **U10**: F12 들여쓰기 실측 — 버퍼 11공백 + 뷰 77px 행잉 둘 다 정상 확인.
  스크린샷 0열 개행은 현행 코드에서 재현 불가(장문 ID가 유발선).
  U9로 유발 라인 자체가 1행으로 축소. 양 층 테스트 고정済み.

## 실측 수정 2차 (2026-10-07 사용자 보고 후속, 묶음 처리)

## 실측 수정 (2026-10-07 사용자 보고 3건, 묶음 처리)

- [x] **U1**: 선택기 무음 무시 — 데이터 없이 Format 눌러도 아무 일 없음.
  `no analysis yet — enter URL first` 힌트 1줄 + preflight 실패 보류 누수
  해소(순서 교체). 테스트 `tests/test_pick_reopen.py` 4건.
- [x] **U2**: 버튼 6자 요동 — Start 개명 폐기, Start 고정 + Format↔Select
  상태머신(전부 6자) + 오픈 중 Format 클릭=확정. Enter는 기존 `_submit_pick`
  경유 그대로. 테스트 `tests/test_pick_button_labels.py` 4건.
- [x] **U3**: 메타데이터 요동 — 상수폭이 `HE-AAC v1`·`139-drc`를 못 담음.
  분석별 최대폭(`card_field_widths`) + 호출부 배선, 기본값 불변.
  테스트 `tests/test_card_widths.py` 3건.

> **인수인계 (2026-10-07 세션 종료 시점)**:
> HEAD `33011fd`, suite 1335 passed + 기준선 실패 5건 (신규 0), ruff clean.
> 목록 A·B·D2·D3·E3·E4·R2·R3·R5·R6·R7·A-F5 완료. 남은 코드 작업: C3 (F12 무절단 감사).
> watch: 28 (BtbN 게시 대기) · C1 (VOD 실측 대기) ·
> D4 (선택). 잔여 부채: R1 (pp dict 실측 불가로 유지) · R4 (외부 출력 전용 유지) ·
> R8 (표시용 유지). B8 유지 5건 중 A-F5 해소됨.
> 재개: `tasks/todo.md` 목록 C3부터. 가드레일·정책은 `docs/guides/` 참조.
> **병합 (2026-10-07)**: 루트 `TODO.md` P1–P16 → 목록 F로 편입 완료, 원본은
> `tasks/archive/[v4.0.0]todo_root_p3.md`로 archive화 (폐기 선언, 부록 A/B 스냅샷 유지).
> 신규 12건(F1–F12). P1·P2·P6·P11·P15는 A·B 완료분으로 흡수 (매핑은 "구 스택 대장" 참조).
> **전신**: [`tasks/archive/[v4.0.0]todo.md`](archive/[v4.0.0]todo.md) (T1–T28 상세, baseline 오염 정화 전체 기록)
> **근거 보고서**: `tasks/reports/20261006_POST_BASELINE_DEFECT_AUDIT_REPORT.md` · `tasks/reports/20261006_LOGGING_EMISSION_CENSUS.md` · `tasks/reports/20261006_LOG_EMISSION_POINT_CENSUS.md` · `tasks/reports/20261006_REVERSE_PARSING_CENSUS.md`
> **정책**: `docs/guides/LOGGING_POLICY.md` §1 방법론·§5.2 제9원칙 (커밋 `5102411`)
> **기준선 커밋**: `1db8494` · **현재 스위트**: 1273 passed, 21 skipped · **완료 판정자**: 사용자
> **베이스라인 상태 (2026-10-07)**: HEAD clean, ruff clean, Task 28/C1/C2/D4는 대기·연기 (코드 완료 또는 조건 대기)

## 의존성 그래프

```
B5 ─┬─→ A9 ─→ A10
    └─→ E4 (asr 선행) · B8(B-F6 picker spans)
A1 ─→ A2 ─→ A3 ─→ A8
28/C1/D4 ─→ watch (상류·사용자·선택)
무종속: A4 A5 A6 A7 C3 B1 B2 B3 B4 B6 B7 D2 D3 E3
F7 ─→ F6 (정책결정 선행)
F2 ─→ F3 ─→ F6 (플러그인 등록→직접주입 삭제→폴더 구조)
무종속F: F1 F5 F8 F9 F10 F11 F12 (C3와 동렬)
```

## 작업 순서 (결정)

1. A1→A2→A3 (executor 단일발행 체인) 2. B5 (A9·A10·E4·B8 언블록)
2. A9→A10 4. A4→A5→A7→C3 5. A6→A8
3. B1→B2→B3→B4→B6→B7→B8 7. D2→D3→E3→E4
4. watch: 28·C1·C2·D4 (조건 충족 시)

## 작업 순서 F (P3 레거시, 별도 목차 — 위 순서와 무종속)

1. F7 (정책결정) 2. F2→F3→F6 (플러그인→삭제→폴더)
2. 무종속: F1·F5·F8·F9·F10·F11·F12 (C3와 동렬, 순서 자유)

---

## 남은 작업

#### Task 28 (watch): ffmpeg 다이제스트 핀 실측 확인

**상태**: 코드 완료 (원자적 2커밋: 28a 파일명 인식 → 28b record 대조, 테스트 6건). 발화 대기 중.

**기대 동작**: 상류가 같은 버전을 리빌드하면 해당 기동에 TUI·F12 각 1줄씩
`digest changed — updating` 후 재수급. 평시(다이제스트 일치·해시 부재)엔
조용함이 정상. 무장 확인됨 (manifest에 ytdlp·ffmpeg·node 다이제스트 적재,
bgutil은 버전 판정).

**Acceptance criteria:**

- [ ] Manual check: BtbN 신규 빌드 게시 시 `digest changed — updating` 1줄 후 갱신 확인 (상류 게시 시점 의존)

---

## 확정 원칙 (2026-10-07, 사용자 결정)

- TUI = HUD (상태 한 줄), 원인은 F12 (`detail`). 에러도 마찬가지.
- yt-dlp logger 채널: **(a) progress/finished/error만 TUI**, 나머지(`[info]` 작업 내역 등)는 F12.
- F12의 layer/module 컬럼은 디버그 한정 — 최종 단계에 제거. F12 내용은 절단 없이 전부.
- 상태머신은 thin 신호 번역기 (추측 없음). 자가치유→다운로드 루프는 흐름별 머신, 동일 규율.

## 목록 A — 발행 census 기반 (최우선, §번호는 `20261006_LOGGING_EMISSION_CENSUS.md`)

> **원칙**: 1 Task = 1 커밋, 위에서 아래로. 착수 전 각 항의 현행 행번호 재확인 (리포트 행번호는 stale).
> 해소 확인済 (§2.1 역전·§2.3 verify 3중·§2.4/2.5/4.2 _RULES·§2.6 게이지·§2.7 한글)는 목록에 없음.

- [x] **A0 (P0, ex-T29)**: CRASH 6건 — `error.py:84` · `youtube_vod.py:126/162` · `chzzk.py:47/76`
  (`raw(EVENT)` 1인자 + `emit_event(url=)`). AC: 6 경로 직접 호출 TypeError 0 + suite 그린.
  (2026-10-07 실측: 성공 다운로드가 `_emit_vod_success` 크래시로 FAIL 오기록되던 경로 — 수정됨)
- [x] **A1**: executor 다운로드 실패 단일 발행 — `_emit(:682)` + `log_f12_net(:689)` 병행을
  `_emit(detail=error_msg)` 1회로. AC: 해당 경로 실패 시 FAIL 1건 + `detail` 원문 + suite 그린.
  (2026-10-07 커밋 `6ee26a5`, 테스트 `test_executor_single_emit.py`)
- [x] **A2**: executor 설치 실패 단일 발행 — `_emit(:708)` + `log_f12_net(:716)` 병행을 A1과 동형으로.
  AC: A1과 동일. (2026-10-07 커밋 `1e6476e`)
- [x] **A3**: executor `_emit` detail 커버리지 — `detail` 없이 호출되는 `_emit` 전수 감사 후 원문 있는 곳에 부여
  (verify `:750` 선례). AC: 근거 없는 `_emit` 0건 (없으면 "없음"으로 마감).
  (2026-10-07 감사: `:650` settle 크래시에만 원문 있어 `detail` 부여+병행 제거 — 커밋 `dc4ab77`.
  `:695` extracting 진행틱·`:761` OK 마감은 원문 없어 "없음" 마감)
- [x] **A4**: excepthook 버스 병행 — `main_window.py:2559` 미처리 예외를 `raw()` is_error로도 발행
  (excepthook 내 버스 호출 안전성 검증 포함). AC: 고의 예외 기동 시 F12에 traceback + suite 그린.
  (2026-10-07 코드 `6dec2bb`: `_excepthook_with_bus` — 파일 기록 유지 + 단일 발행
  (msg/spans TUI, detail traceback F12/파일) + 3단계 격리 + `__excepthook__` 폴백.
  sham(getsource) 테스트 자제, 실제 호출 3건. 전체 1273 passed + 기준선 5 실패.)
- [x] **A5**: 세션 경계·종료 정리 우회 정리 — `main_window.py:185/667` (세션 시작/종료),
  `:491` (종료 정리 실패). `raw()` audit_only 병행 또는 파일전용 사유 명문화. AC: F12에서 기동~종료 추적 가능.
  (2026-10-07 코드 `1bb5087`: `_mark_session_begin` 파일+F12 병행, 정리 실패 병행,
  session_end 파일전용 사유 명문화. 테스트 2건. 종료 마커는 기존 audit_only 유지.)
- [x] **A6**: 숨김 에러 26건 triage — V2표 "은폐 의심" 전수 심사. 사용자 행동 필요분만 TUI 상태 한 줄
  (+F12 원인, HUD 철학), 나머지는 F12전용 사유 기록. AC: 26건 전수 판정표 + suite 그린.
  (2026-10-07 전수 판정: 26건 전부 F12전용 정당, 코드 변경 0. 사유 — 상위 TUI 보고 7
  (chzzk fail-fast 3·chzzk stream 1·live remux 1·pot outcome 1·deps 게이트 1, V2 1431행은
  raw 아님·report_deps 인자) · 폴백 계속 12 (chzzk detail 1·client_opts·media ts보존·po 2·
  manifest·planner 2·resolver·updater 3) · 내부 스레드 3 (live 252/281/379) · 종료 경로 3
  (TUI 볼 수 없음) · 정상 흐름 1 (pick canceled, 사용자 인지済). TUI 1줄 추가 0건.)
- [x] **A7**: `_RULES` 잔여 — `corrupt`/`truncated` 규칙 추가 (T19 후속). AC: 해당 문구 분류 테스트.
  (2026-10-07 코드 `fab3123`: 새 `ErrorCode.CORRUPT` + 8 마커 + 액션 `retry mirror (1/3)`
  — 결손과 원인·액션이 다르므로 MISSING 편입 아님. 테스트 2건.)
- [x] **A8**: 회귀 계약 일반화 (§4.4 잔여) — 단일 발행 계약을 verify 1건에서 발행자별 카운트로 확대,
  TUI-summarize 무변형 assert, `detail` 55자 절단없음 assert. AC: 3 계약 테스트 그린.
  (2026-10-07 코드 `24e3424`: `tests/test_single_emit_contracts.py` 3건.)
- [x] **A9 (ex-T32, B5 이후)**: `to_tui=True` 53건 원칙 적용 — 에러·게이트·헤더만 명시, 나머지 `None`.
  AC: V2표 대조 + suite 그린.
  (2026-10-07 전수 판정: 현행 51건(주석 2 제외) 중 유지 50 · `None` 전환 1
  (`youtube_vod.py:171` 브리지 강제 — evt 속성 자동판정과 동일 결과이므로 무해).
  유지 사유: 에러 18 · 게이트/헤더/완료선언/진행틱/스킵 32.
  ⚠️ 충돌 1 — T33 2건(`startup_coordinator.py:291`, `updater.py:361`의 `check logs (F12)`)
  은 A10 영역이라 A9에서 손대지 않음. ⚠️ 충돌 2 — 기준선 실패 5건과 AC "suite 그린" 충돌 →
  AC를 "신규 실패 0"으로 해석, 기준선 실패는 별도 처리 필요.
  2026-10-07 코드 `404072b`: 기존 테스트 1건(`test_heal_wiring` 168행)이 강제 자체를
  계약으로 고정해 충돌 → "강제 없음"으로 수정, 삭제·skip 아님. 전체 1268 passed + 기준선 5 실패.)
- [x] **A10 (ex-T33, B5 이후)**: F12 자기지시문 분리 — `check logs (F12)` 계열을 TUI 스팬/전용으로,
  F12엔 원문만. AC: F12 grep `check logs (F12)` 0건.
  (2026-10-07 범위 확정: `check logs (F12)` 20건 중 헬퍼 경유 18건은 `emit_error_standard`
  1곳에서 분리, 직합성 2건(`executor.py:647`, `startup_coordinator.py:343`)은 spans 배선 확장.
  매핑표·`_ERROR_ACTIONS` 정의는 손대지 않음. 설계: msg=cause만(F12/파일) + spans에 action(TUI).)
  (2026-10-07 코드 `e404202`: `format_log_line_for_event`도 spans 합 사용(TUI 전용이므로).
  기존 테스트 4건이 msg 합성 고정 → spans 단언으로 갱신, 삭제·skip 없음.
  전체 1270 passed + 기준선 5 실패, ruff clean.)
- [x] **A11**: 진행 중 취소 배선 — hook 틱에서 `UserCanceledDownload`로 중단 (heal·재시도·에러기록
  우회, ABORT 마감). 취소줄 중복 1회로. suite 그린.
- [x] **A12**: F12 tick 차단 — logger `%` 진행 chat에 `is_progress` (TUI 바가 주인). suite 그린.
- [x] **A13**: 취소 live-state (근본) — worker `state` 스냅샷 반환이 ctx를 옛 dict에 고정해
  hook이 취소를 못 봤다. live dict 공유로 수정. suite 그린.
- [x] **A14**: 합산 분모 누적 — 스위치 1틱만 합산되던 `_done_base` 버그 수정 (매 틱 합산).
  분모는 설계대로 합산이 맞았고, 굳음은 per-file 회귀+최종틱 부재였다. suite 그린.
- [x] **A15**: 슬롯 닫기 — finalize가 결론 전 `close_slot`으로 바 슬롯 제거 (99% 동결 해소).
  `close_slot` 미추적 시 stray 줄 없음 보장. suite 그린.
- [x] **A16**: 속도 앞자리 절단 — `_log_speed`의 `s[-8:]`가 "0.10 MB/s"를 ".10 MB/s"로 mangling.
  8자 초과분은 그대로 둔다. suite 그린.

## 목록 D — 포맷 선택기 deep stall (`20261007_FORMAT_PICKER_DEEP_STALL_REPORT.md`)

- [x] **D1**: pick flow deep 폐기 + 표 렌더 5건 (사용자 실측 5문제) —
  상세 D1-1~D1-8 + E0/E0b (전체 suite 그린).

- [x] **D1-1**: pick flow deep 폐기 — `_start_pick_flow`의 `deep=True` 제거,
  `extracted_data` v_list/a_list 재사용. `sb0` 등 비다운로드 행 제외. AC: pick 표 2초 내 렌더 + suite 그린.
  - [x] D1-2 picker 첫 렌더 버스 폴백 · D1-3 카드 2행 들여쓰기 · D1-4 결론줄 바 제거 ·
    D1-5 skip 판정 · D1-6 결과 1줄 병합 (이상 suite 그린).
- [x] **D2**: heartbeat 절대 상한 — trickle progress 무한 연장 차단 (watchdog deadline).
  AC: 스톨 시 45초+α 내 FAIL 마감 테스트. (2026-10-07 코드 `292e231`:
  `ANALYSIS_DEADLINE_SEC=90`, reset 재무장. 테스트 3건.)
- [x] **D3**: repair 무음 해소 — `_extract_with_repair` 재수급에 F12 한 줄 (개시/마감).
  AC: 재수급 경로 F12 추적 가능 + suite 그린. (2026-10-07 코드 `e500203`, 테스트 2건.)
- [ ] **D4**: 사용 yt-dlp 실체 확정 — [x] 증거 기록 완료 (writable-base 2026.08.19, 선점 없음,
  bootstrap 정상 — 4차 프로브 로그). 영구 가드 테스트는 선택 (필요시 추가).
- [x] **D5**: 분석 세대 가드 (크리티컬) — 기동마다 seq+1, 성공 시 각인. pick 표·카드·선택은
  동일 세대끼리만. 표 열린 채 새 분석 오면 표 데이터 교체. 분석 중 D1 캐시히트 금지.
  suite 그린.

## 목록 E — 포맷 선택기 UI 6문제 (`20261007_FORMAT_PICKER_UI6_REPORT.md`)

- [x] **E0**: 강제 렌더링 수정 (verbatim 블록) — UI6-3의 렌더 절반. suite 그린.
- [x] **E0b**: 헤더 공용줄 + ID 8폭 (UI6-4·UI6-5) — suite 그린.
- [x] **E0c**: 표 재설계 — 단일 쐐기·(Focus) 폐지·빈 패딩·구분선+키 가이드·TUI 전용 직삽.
  suite 그린. (색 강조는 spans 후속으로 — verbatim 단일색 한계)
- [x] **E2 (UI6-2)**: 좌우키 포커스 전환 + url_input 가로채기 + 표 표시 시 포커스 탈취·URL 잠금
  (Tab 전 화살표 사망의 근본 수정 — 포커스를 본체로 가져오고 URL은 읽기전용). suite 그린.
- [x] **E1 (UI6-1)**: 마우스 선택 — 블록 행번호 표시 + 클릭→행/좌우 매핑 + 카드 연동. suite 그린.
- [x] **E3 (UI6-6)**: UX 개편 — `F4 .txt` 단축 + Format 버튼 신설, `pick_format` 체크박스·자동 분기 폐지,
  Enter=다운로드만. AC: 버튼 실측 + 관련 테스트 정리 + suite 그린.
  (2026-10-07 코드 `1998884`, 테스트 3건.)
- [x] **E4**: 분석 카드 재설계 — `▪ res codec br · codec br (#v/#a) KIND (avail)` 2행.
  선행: analyzer 오디오 asr 담기 → spans(B5) 첫 적용처 → `▪` 폭 실측 → 55자 예산 조정.
  색은 기존 상수 재사용 (`SUCCESS`·`LOG_COLOR_FORMAT_ID`, `#7AA2F7`만 추가 검토).
  AC: 카드 실측 + suite 그린.
  (2026-10-07 확정: A안 고정폭 `▪ 1080p30  AV1  3.2M · OPUS 135k  (399·251)  VOD (public)`,
  asr 슬롯 8칸·ID `(399·251)`/단독 `(251)`. 색 `accent #7AA2F7`·`dim #808592`·
  `subtle #565F89` 신설, ID 라벤더 유지. 코드 `4500020` asr + `c22eb1c` 카드.)

## 목록 C — 채널 규칙 (F12/TUI 분리 확정분)

- [ ] **C1**: yt-dlp logger TUI 게이트 (결정 a) — 코드 완료 (suite 그린).
  남은 AC: VOD 1건 실측 — TUI에 진행·완료·에러만, F12에 전량 (사용자 실측 대기).
- [x] **C2 (사용자 최종 선언 — AC 개정)**: F12 layer/module 컬럼 제거.
  원안 AC(창·파일 둘 다 0건)에서 개정: **창 0건·파일 유지** — 창은 읽는 곳,
  파일은 역추적용. 격자 오버레이 삭제 + 행잉 인덴트 11자.
  테스트 `test_verbose_log_grid.py` 기대값 갱신 (삭제 기능 계약 3건 제거·사유 명시).
- [x] **C3**: F12 무절단 감사 — `msg`/`detail`이 F12·파일에 절단 없이 들어가는지 전수 확인
  (55자 절단은 TUI 렌더 한정). AC: 절단 지점 있으면 A-list로 편입, 없으면 "없음" 마감.
  (2026-10-07 감사: finalizer `reason.detail` 증발 1건 확정 — `emit_error_standard(summary,"")`가
  cause 정규화로 액션/TUI 변형 + `detail=""`로 F12에 코드만 남김. `LogEvent(msg=summary,
  detail=reason.detail)` 단일 발행으로 수정 + `emit_error_standard` 긴 원인 detail 보존
  하드닝. 테스트 `tests/test_c3_f12_no_truncation.py` 2건. 4096 안전캡·`truncate_for_full_log`
  6줄/160자(view)·`sanitize_module_name` 13자는 의도된 TUI/view 계약으로 유지, A-list 편입 없음.)
  (커밋 `bd080f6` 마감.)
- [x] **C4**: 레거시 고정 테스트 정리 — 의도된 동작 변경 뒤에도 구 동작을 고정하는 테스트 전수 정리.
  대상: `tests/test_v38_contracts.py::test_log_f12_cli_emits_prompt_and_truncated_output`
  ("전부 적재되지는 않는다" → 라인 뷰 트림 + `detail` 전량 분리 단언) ·
  `test_cli_helper_applies_ffmpeg_configuration_trim` (160자 절단의 view 한정 명시) ·
  `msg <= 55` 단독 단언 지점의 `detail` 전량 짝 단언 보강.
  AC: 구 동작 고정 서술 0건 + suite 그린. 원칙: `docs/guides/TESTING_GUIDE.md` §3-9
  (삭제·스킵 금지, 기대값 갱신).
  (2026-10-07 코드: 프롬프트 `detail` 전량 단언 + `test_error_long_cause_preserved_in_detail`
  신설. 전수 1353 passed + 기존 Qt 오염 플레이키 2건(신규 0), ruff clean.)

## 목록 B — 역파싱 census 기반 (`20261006_REVERSE_PARSING_CENSUS.md`, 확정 35건)

> F번호 = 보고서 finding ID. Epic 완료 조건: 렌더 판정 정규식/isdigit/고정슬라이스/`in line` 0건 (ingest 제외).

- [x] **B1**: D-F1 프로브 구조화 — `ProbeResult(reachable, state, detail)`, 소비자 4곳.
  AC: `== "ok"` 문자열 게이트 0건 + suite 그린. (2026-10-07 코드 `70e9c67`)
- [x] **B2**: A-F6 35공백 토큰화 (`line[35:]` 절삭 삭제, 데이터 손실) + A-F3 클릭 `userData`화 (오매칭).
  AC: 공백 개수 판정 0건 + 클릭 원자 테스트. (2026-10-07 코드 `91a01de`:
  userData에는 발행자가 아는 파일 경로 직접. 제목줄은 경로를 몰라 제외.)
- [x] **B3**: C-F2 finalizer 7-way → `classify()` — `failed_targets`를 `(url, AnalysisError)` 강제,
  `str` 유입 시 fail 계약 테스트. AC: `"bot" in s` 분기 0건 (T31→다운로드 머신의 전제).
  (2026-10-07 코드 `9b3c81b`)
- [x] **B4**: C-F1+C-F5 봇 마커 단일화 (`classify_bot_block` 1곳) + D-F4 `ChecksumMismatchError` 전용 예외.
  AC: 중복 마커 0건 + except 체인 테스트. (2026-10-07 코드 `548b5c8`)
- [x] **B5**: A-F1+B-F1 spans 첫 구현 — `format_clean_stream_spec_spans()` + `_spec_id_segments` 매핑 전환
  (정규식·isdigit 삭제). AC: `[251-0]` 라벤더 점등 실측 + suite 그린. (A9·A10의 전제)
  (2026-10-07 커밋 `ae278fe`: 생산 토큰+str join 래퍼, mirror 정합·console buffer/reflow/replace
  배선, 발행 2곳 spans, 구 파서·`import re` 삭제. 기준선 실패 5건은 B5 무관 — 별도 기록 필요)
- [x] **B6**: 소규모 1 — C-F3 `Result.code`, C-F4 `UserCanceled`, C-F6 `changed: int`, C-F7 `PotStatus` enum.
  AC: 문자열 역추론 4건 제거 + suite 그린. (2026-10-07 코드 `8e981fe`:
  C-F3는 code 통로+checksum 구조까지, 나머지 문자열 폴백은 잔여로 기록.)
- [x] **B7**: 소규모 2 — D-F2 `definitive` 플래그, D-F3 `missing_runtime`, D-F5 skip hook 이관,
  D-F6 함수 분리, D-F8 `ResultCode` enum. AC: 동형 5건 제거 + suite 그린.
  (2026-10-07 코드 `1c795bf`)
- [x] **B8**: 소규모 3 — 삭제 4 (B-F3·C-F8·C-F12·A-F4) · 구조화 10 (B-F2·B-F5·C-F10·C-F11·
  A-F7·A-F8·A-F9·D-F2/D-F3/D-F5/D-F6/D-F8은 B7) · 유지 3 (B-F4 위치계약·B-F6 파싱없음·
  C-F9 ingest·A-F2 외부출력·A-F5 자기출력). AC: 잔여 역파싱 0건 + suite 그린.
  (2026-10-07 코드 `499d734` + A-F5 `33011fd`: 바 spans 합성으로 글리프 스캔 삭제.
  유지 4건으로 축소 (B-F4·B-F6·A-F2 + R1).)
  (2026-10-07 감사 반영: C-F9 "ingest" 분류 기각 → 구조 필드 미활용 부채로 정정,
  아래 잔여 부채 등록. A-F5 "표현" 논리 기각·유지 인정. B-F4 SCOPE 불변식 확인 —
  `platform_short` 영문 대문자 2–4자 + 고정 집합, CJK 유입 경로 없음.)

## 잔여 부채 (2026-10-07 감사·B6/B8 잔여)

- [ ] **R1**: C-F9 `.fNNN` 구조화 — hook dict (`requested_formats` 등)로 조각 판정,
  파일명 정규식 폐지. 제목에 `.f1080.` 포함 시 TUI 누락 위험. AC: 정규식 0건 + suite 그린.
  (2026-10-07 판단: pp hook dict에 조각 여부 구조 신호 없음 — 실측 없이는 불가, 유지.)
- [x] **R2**: C-F3 후속 — download 실패 코드 확대 (checksum + 네트워크 계열 타입 매핑).
  install/verify/crash는 분류 불가로 None 유지 (문자열 추측 금지).
  (2026-10-07 코드 `e24954f`, 테스트 2건.)
- [x] **R3**: C-F10 버전/경로 분리 — `check_deps` 5-tuple (version 동봉),
  `summarize_env_versions` 구조 판독 (구 4-tuple 호환 폴백 1곳).
  (2026-10-07 코드 `aa8b6e1`, 테스트 2건.)
- [ ] **R4**: U1+U2 — `_line_segments` 문자열 색 분기 구조화 (재조사 2026-10-07).
  (2026-10-07 판단: 내부 발행 prefix 0건 — 분기는 외부 출력 전용.
  A-F2 확정과 동일 사유로 유지. 삭제 시 외부 출력 무색 변경.)
- [x] **R5**: P1+P2 — 터미널/봇 잔여 마커 단일화 (`_RULES` 흡수: PRIVATE→UNAVAILABLE,
  BOT_CHECK에 403). `_is_retryable_bot_error` classify 기반. (테스트 3건.)
- [x] **R6**: P3 — selector 구조 판정 (`v_sel`/`res` 직접, `xbv` 오판 해소). (테스트 3건.)
- [x] **R7**: I1 — `YtdlpCode` enum (str 상속, 값·비교 호환). (테스트 3건.)
- [ ] **R8**: I2 — `classify()` CLI ingest 전용화. (2026-10-07 판단: `_wrap_exception`
  내 호출은 표시용 분류이며 heal은 `dep_fault` 담당 — 주석 명시済. 타입만으로
  동등 분류 불가라 유지.)
- **재조사 보고서**: `tasks/reports/20261007_REVERSE_PARSING_RECENSUS_REPORT.md`
  (기존 35건 해소 확인 + 신규 9건, 2026-10-07).

## 목록 F — P3 레거시 (`[v4.0.0]todo_root_p3.md` P1–P16 병합, 2026-10-07 실측)

> F번호 = 루트 TODO P번호 매핑. P1·P2·P6·P11·P15는 A·B 완료분 흡수 (아래 "구 스택 대장" 참조).
> 착수 전 각 항의 현행 행번호 재확인.

- [x] **F1** (ex-P3): spec 조용한 실패 제거 — `Minint.spec:7-80` `_plugin_dir()` None이면 스킵(경고 없음). None일 때 경고 1줄. AC: 플러그인 부재 빌드 시 경고 + suite 그린.
  (2026-10-07 코드: `else` 분기 경고 1줄 + 계약 테스트 `TestPluginMissingWarns` 1건 — 탐색 2종 차단 후 spec 실실행으로 경고 관찰. `.spec`은 CI ruff 검사 범위 밖, 기존 12건과 동일.)
- [x] **F2** (ex-P4): bgutil 플러그인 수급 등록 — `ComponentSpec` 항목 추가 (`install_rel_path="yt-dlp/yt-dlp-plugins"`). AC: 수급 경로 동작 + suite 그린. (F3의 전제)
  (2026-10-07 코드: `"ytdlp_plugins"` 스펙(PyPI whl, sha256 동봉) + `dist_name`·`top_package`
  필드 + `config.ytdlp_plugins_dir()` + planner/verifier/executor/manifest/bootstrap/committer
  배선. SCOPE 집합 변경 없음(YTDL 재사용). 계약 테스트 `tests/test_f2_plugin_supply.py`
  7건. 전수 1361 passed + 기존 Qt 오염 플레이키 2건(신규 0), ruff clean.)
- [x] **F3** (ex-P5): 직접 HTTP 주입 삭제 — `client_opts._apply_pot_opts` (`core/client_opts.py:166`) · `po_client.fetch_po_token` (`infra/po_client.py:91`) · `pot_server_service.clean_stale_plugin()` (`infra/pot_server_service.py:232`, 호출 `control/pot_coordinator.py:415`). 이벤트 배선은 `pot_retry_pending` 재활용. + 계약 테스트 (추측 코드 0건). AC: 3 함수 삭제 + suite 그린.
  (2026-10-07 코드: 3 함수 + facade 재수출 + `inject_pot` 배선 삭제. 서버 기동(`_ensure_pot_server_ready`)
  은 유지 — 플러그인은 GET/POST만 하고 띄우지 않는다(ADR-008). 재시도 배선은 기존
  `pot_retry_pending` 그대로 재활용(신규 상태 변수 0). 계약 테스트 `tests/test_f3_pot_delegation.py`
  6건(AST 부재 4 + 행위 무주입 2). 구 `_extract_yt_id`·`extract_video_id`는 테스트 잔존 유틸로 유지.
  가드레일 §40·❌ 항목 위임 서술로 갱신. 전수 1364 passed + 기존 Qt 오염 플레이키 2건(신규 0).)
- [x] **F5** (ex-P7): 계약 테스트 2건 — 환경 불변식 (Mac/Win × Dev/Frozen 동일 경로) · 버전 단일성 (venv/상태본 2중 존재 불가). AC: 2 테스트 그린.
  (2026-10-07 코드: `tests/test_f5_env_and_version_contracts.py` 2건.
  부수 실측: `uv run pytest`는 base 인터프리터로 suite를 돌리고
  `.venv/bin/pytest` shebang은 구 `ChzzkTube` 경로라 repo 기준 스캔으로
  결정화. base 공용 사본은 범위 밖(오버레이 선두 + 직접 읽기로 무력화).
  전수 1374 passed + 기존 Qt 오염 플레이키 2건(신규 0), ruff clean.)
- [x] **F6** (ex-P8): 폴더 구조 잔여 — `resolver.py:120` bgutil `="bgutil-ytdlp-pot-provider"` → `bgutil/` (ffmpeg `resolver.py:97` 평탄화済). + `component_intact` 마커 갱신 + trash 삭제 + 계약 테스트. AC: 4건 + suite 그린. (F7·F3 이후)
  (2026-10-07 코드: install_rel_path 개명 1곳(상류·아카이브명은 불변).
  표식은 상대 경로라 루트 변경과 무관 — 유지. trash는 `purge_legacy_trash`
  (구 bgutil 174M은 새 위치 수급 성공 시에만, 정적 잔재 best-effort, 진행 중
  파일 보호). 계약 테스트 `tests/test_f6_folder_structure.py` 8건.
  고정 테스트 2곳 §3-9 갱신(1187 registry 추종·역조회 신 배치).
  전수 1372 passed + 기존 Qt 오염 플레이키 2건(신규 0), ruff clean.)
- [x] **F7** (ex-P9): 이관/재수급 정책결정 — 옛 위치 1회성 마이그레이션 vs `is_stale` 재수급. 철학 §8.2 (구 파일 migration 미지원)상 재수급 일원화가 정합. AC: 사용자 결정 1줄 → F6 반영.
  (2026-10-07 사용자 결정: **재수급 일원화** — 옛 `bgutil-ytdlp-pot-provider/`는 버리고 새 `bgutil/`에 재수급, 마이그레이션 분기 금지.)
- [x] **F8** (ex-P10): 판정 위임 — `bundled_npm_ok` (`node_provider_service.py:229`, 호출 4곳) → `component_intact` 위임. AC: 중복 판정 0건 + suite 그린.
  (2026-10-07 코드: 정의·facade 재수출 삭제, 호출 4곳 `component_intact("node", …)`로
  교체 + 결손명 F12 명시. 계약 테스트 `tests/test_f8_npm_verdict.py` 4건(부재 2 + 종단 2).
  고정 테스트 §3-9 갱신. 전수 1380 passed + skip 21, ruff clean.)
- [x] **F9** (ex-P12): CI 락 — 3개 job 전부 `uv sync --frozen --group dev` (현행 `test.yml:69,150,180,201`은 `--frozen` 없음). AC: 불일치 시 CI 실패 확인.
  (2026-10-07 코드: 4 job 전부 `--frozen --locked`. 실측: `--frozen`만으로는
  stale lock에 exit 0(잠긴 버전 설치)이라 경보가 안 된다 — `--locked` 병기로
  불일치 실패를 보장. 현 lock 정합(`uv lock --check` 통과) + 최소 프로젝트
  드리프트 실증(exit 1) + YAML 유효 + 로컬 `--locked` sync exit 0.)
- [x] **F10** (ex-P13): 구명칭 정리 — `PYTHON_PKG`/whl은 ADR-016 현역 인정, `pylib_bootstrap`·`.pylib`·`_pylib_root` 구명칭만 정리 (현역: `yt_dlp_package_dir()`). AC: 구명칭 0건 + suite 그린.
  (2026-10-07 실측: 살아 있는 식별자 0건(파일·import·속성 전수) —
  부활 방벽 테스트·heal_matrix stale probe는 의도적 음성 대조라 유지.
  정리분: 가드레일 §42·❌ 위임 서술 갱신, `.gitignore`·`sync_mirrors` 제외 해제,
  루트 `.pylib/` 잔재 12MB 제거, 미러 재동기화. 역사 서술·CHANGELOG 불변.
  전수 1380 passed + skip 21, ruff clean.)
- [x] **F11** (ex-P14): bgutil 2.0.0 (보안) — 상향 + `0.0.0.0` 바인딩 금지 확인. AC: 버전 + 바인딩 테스트.
  (2026-10-07 실측: 상류 최신 2.0.1 == 수급 2.0.1 — 상향할 것 없음. 상류 원문
  확인: 기본 바인딩 `::1`+`127.0.0.1` 전용, 앱 스폰은 host 인자 없음.
  계약 테스트 `tests/test_f11_bgutil_binding.py` 4건(스폰 2·루프백 2).
  전수 1384 passed + skip 21, ruff clean.)
- [x] **F12** (ex-P16): 해시·안내 잔여 — `executor` 추출 직후 설치 파일 해시 `file_sha256` 별도 기록 (현행 0건) → `component_intact` 대조 + bgutil 범위 결정 + macOS `~/Library` 숨김 안내. AC: 3건 + suite 그린.
  (2026-10-07 코드: (a) 2층 — 기동 존재+0바이트 stat(바이너리 한정, 빈 `__init__`
  합법 유지), 수급 직후 1회 기록(`ComponentRecord.file_sha256`), 실행 실패 시
  `verify_content` 대조(heal 진입 F12 1줄). (b) bgutil 빌드 산출물 빌드 직후
  기록·재빌드 갱신. (c) 경로 필요 시점 조사 리포트
  `tasks/reports/20261007_RW_PATH_GUIDANCE_SURVEY.md` — 공백 2곳(P1 로그 파일
  경로·P2 서버 로그) 확인, 배치는 후속 결정. 계약 테스트 11건.
  전수 1395 passed + skip 21, ruff clean.)

## 구 스택 대장 (T29–T33 → 상기로 흡수)

T29→A0 · T30 완료(V2표) · T31→목록 B · T32→A9 · T33→A10.

## 구 스택 대장 P (루트 TODO → 목록 F/A·B 흡수)

P1 (live runner 확인) → 해소 (`live_recorder_handler.py:69` 금지 주석, 직접 import 0건) ·
P2 (dialogs 쿠키 위임) → 해소 (`dialogs/cookie.py:74` inprocess 경유) ·
P6 (venv 정리) → 해소 (venv 내 yt_dlp 0건) ·
P11 (P3-10 TUI) → A9·A10·C3 흡수 · P15 (에러코드 배선) → B3·B4·R2·R5 흡수
(`finalizer_handler.py:41-52` AnalysisError 강제, `error.py:42,70`·`analyzer.py:493` classify 배선済).
P3→F1 · P4→F2 · P5→F3 · P7→F5 · P8→F6 · P9→F7 · P10→F8 · P12→F9 · P13→F10 · P14→F11 · P16→F12.

---

## 완료 대장 (상세는 전신 문서)

| # | Task | 상태 |
| :--- | :--- | :--- |
| T1 | Windows node 배치 정규화 | ✅ 코드+실측 |
| T2 | verify `component_intact` 게이트 (단일 단계 한정, AD-8) | ✅ 코드+실측 |
| T3 | 무한 재수급 카운트 상한 금지·원인 노출 | ✅ 코드+실측 |
| T4 | heal E2E (dawin 크로스플랫폼 수정 포함) | ✅ 1 passed |
| T5 | prewarm 무조건 호출 | ✅ 코드+M2 실측 |
| T6 | heal 중 `report_upgrade` 차단 | ✅ 코드+로그 실측 |
| T7 | 실패 테스트 되돌리기 | ✅ |
| T8 | 죽은 코드·분기 정리 (Q1 유지) | ✅ 132 passed |
| T9 | 거짓 문구·WARN 중복 단일화 | ✅ restoring 1회 실측 |
| T10 | `design_philosophy.md` §10.1 정정 | ✅ 3문서 일치 |
| T11 | Himari 파일 제거 | ✅ 참조 0건 |
| T12 | ADR-029 정식 문서화 | ✅ |
| T13 | `first_run` 단일화 | ✅ 60 passed |
| T14 | plan 문서 실측 정정 | ✅ |
| T15 | sham test 정리 (실행·AST 교체) | ✅ 118 passed |
| T16 | 개인 미러 제거 (homebrew 유지) | ✅ 107 passed |
| T17 | macOS DYLD 주입 (실 Mach-O 회귀) | ✅ 3 passed |
| T18 | verify 실패 단일 발행 | ✅ 실파이프라인 실측 |
| T19 | `_RULES` 교정 | ✅ 13 passed |
| T20 | 게이지 필드화 | ✅ 게이지 글리프 0건 |
| T21 | 기동 전수 기록 | ✅ 감사 통과 |
| T22 | bgutil 2단계 게이트 제외 | ✅ M1 실측 |
| T23 | 중복 수급 제거·ID 통일 | ✅ 다운로드 1회 실측 |
| T24 | 펄스 바 (바운스 육안 확정) | ✅ 사용자 육안 |
| T25 | sha256 전달 복구 | ✅ live 검증값 |
| T26 | 자식 출력 이중 발행 제거 | ✅ 13 passed |
| T27 | 완료順 settle (화석 슬롯·거짓 `$` 후속 수정 포함) | ✅ M0 overlap 실측 |
| T28 | ffmpeg 다이제스트 핀 | ✅ 코드, manual 대기중 (↑) |

**추가 마감 (todo 외 사용자 지시)**: TUI 성공 슬롯 제거 · READY 동사(fetch/heal/update) · verify CLI 실스폰 전용 — 전부 커밋됨, suite 그린.
