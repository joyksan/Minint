# Format Picker deep 분석 stall 리포트 — 2026-10-07

> **트리거**: `pick_format=True` 상태에서 포맷 선택 표가 뜨지 않고 `analyzing formats...`에서 영구 정지 (사용자 실측 2회).
> **결론 선행**: `_start_pick_flow`의 `deep=True` 재분석이 hang의 직접 원인. light 결과 재사용으로 해소 가능 (이하 근거).

---

## 1. 증상 (사용자 실측, F12 로그)

```
[03:18:53] ANAL OK — 첫 분석 카드 정상 ([399 AV1 3.2M] [251 OPUS 135k] [1080p 30])
[03:18:58] set pick_format=True
[03:19:01] ANAL RUN analyzing formats... + analyzer start
[03:20:15] DL ABORT format pick canceled (사용자 ESC, 74초 무응답 후)
[03:20:19] 정상 분석 1초 만에 카드 마감 (대조군)
[03:20:21] pick 재시도 → 동일 stuck
```

TUI는 `ANAL RUN YT analyzing formats...`에서 멈추고 선택 표는 한 번도 렌더되지 않음.
파일 로그 3146~3148행: deep런 74초간 yt-dlp 출력 **0줄** ("Extracting URL"조차 없음).

## 2. 원인 체인 (코드 실측)

| # | 위치 | 사실 |
| :--- | :--- | :--- |
| 1 | `main_window.py:2072` | `_start_pick_flow`가 `spawn_analyzer(url, cfg, deep=True)` — 유일 호출자 (repo 전수) |
| 2 | `workers/analyzer.py:147-148` | `deep=True`면 `_apply_light_analysis_opts` 스킵 → `skip=[hls,dash]` 없음 |
| 3 | `core/client_opts.py:145-156` | 독스트링이 hang을 예언: 매니페스트 전체 수신, googlevideo 스로틀에서 "analyzing에 영원히 갇히는 원인" |
| 4 | `main_window.py:253` + `:2310` | manifest 수신 중 progress hook → `activity` → 워치독 `heartbeat()` 연장 → 45초 타임아웃 미발화 |
| 5 | `DEVELOPMENT_GUARDRAILS.md` §10 | "AnalyzeWorker는 항상 `youtube:skip=[hls,dash]`" — `deep=True`가 정면 위반 |

## 3. HLS 출처 (수급본 yt-dlp 2026.8.19 원문 대조)

- YouTube player 응답(visionos/web)이 m3u8을 광고 → `Downloading m3u8 information` 후 `PROTO=m3u8` 행.
- 터미널 `yt-dlp -F` (skip 없음)는 즉시 전량 출력 — HLS 수집 자체는 빠를 때도 있음.
- 단 `sb0` (스토리보드 썸네일 뭉치)는 다운로드 불가 → 표에서 제외 대상.

## 4. light 결과로 충분한 근거

- `analyzer.py:392-456`: light도 `info["formats"]` 전체를 v_list/a_list로 구축 (sort+dedupe 후 emit).
  카드 top2만 보이는 것뿐, 표 분량은 03:18:53 시점에 이미 손에 있었음.
- deep 추가분 = HLS/DASH 변형뿐. 사용자 요구: "`yt-dlp -F` 목록 다 뽑아주면 됨, `sb0` 제외".

## 5. 격리 프로브 결과 (2026-10-07 실측 — 예상을 뒤집음)

```
[0.26s] deep=False → 1.1s, formats=29, protos=[https, mhtml]
[1.37s] deep=True  → 1.3s, formats=44, protos=[https, m3u8_native, mhtml]
PROBE DONE, exit=0
```

- **yt-dlp 추출+매니페스트 자체는 1.3초.** hang 아님. deep 추가분 15행(`m3u8_native` 등)도 즉시 반환.
- 단 프로브는 순수 `extract_info`만 — 앱 경로의 `_apply_pot_opts`(PO 토큰) · 쿠키 · EJS · ffmpeg opts 미포함.
- **용의선 변경**: hang은 yt-dlp 바깥 — PO 토큰 준비 / EJS 원격 로드 / `_extract_with_repair` 무음 재수급
  (`log_func=None`으로 다운로드까지 무로그) / 워커 스레드 생명주기 중 하나.
- 다음 프로브: opts를 pot→cookie→ejs 순으로 하나씩 얹는 이분 탐색 + repair 경로 타이밍.

### 5.1 2차 프로브: 앱 opts 전량 포함해도 1.6초 (용의자 추가 제외)

```
[0.26s] ffmpeg/ejs/cookie opts → 각 0.00s
[0.29s] pot opts (web_embedded) → 0.02s
[1.90s] extract RETURN in 1.6s, formats=44
```

- PO 토큰·쿠키·EJS·ffmpeg opts 전부 무죄. 추출 경로는 완전히 결백.
- 남은 용의자 2곳: ① `_extract_with_repair` 무음 재수급 (예외→`log_func=None` provisioning,
  base_timeout 120s×3회 재시도라 수 분 침묵 가능) ② 03:19 당시 일시 장애 + heartbeat 연장.
- 워치독 폴링은 기동 후에도 상시 동작 (`startup_coordinator.py:114-117` 타이머,
  `stop_startup`에서만 정지) — 타임아웃 미발화는 폴링 정지가 아니라 heartbeat 연장 때문.
- 3차 프로브: `AnalyzeWorker.run()` 전체 동기 재현 (repair 경로 포함). 실행 중.

### 5.2 3차 프로브: 워커 전체도 1.8초 OK (재현 불가 확정)

```
[0.20s] activity tick ×2
[1.95s] result_ready v=29 a=7, worker.run() RETURN in 1.8s, verdict: OK
```

- 추출·repair·v_list 구축·emit 전 경로 무죄. 03:19 hang은 **일시 장애** (당시 스로틀/서버 장김) + heartbeat 연장이 굳힌 것.
- 재현 불가. 그러나 구조 결함 4건은 프로브와 무관하게 실재하므로 수리 대상:
  1. **冗余 deep 재분석**: light 결과가 이미 표 전체 분량. pick flow는 `extracted_data` 재사용 (deep 폐기).
  2. **heartbeat 무한 연장**: trickle progress면 45초가 영원히 리셋. 절대 상한(deadline) 필요.
  3. **무음 재수급**: repair provisioning이 `log_func=None`으로 수 분 침묵 가능. 최소 F12 한 줄 필요.
  4. **`sb0` 제외 + dedupe 충돌**: 전량 표에서 라벨 충돌 확률 상승 (B-F5). `sb0` 등 비다운로드 행 제외.

### 5.3 4차 프로브: 동일 프로세스 light→deep 연속도 정상 (재사용 가설 기각)

```
[1.41s] first-light RETURN in 1.3s formats=29
[2.85s] second-deep RETURN in 1.4s formats=44
```

### 5.4 yt-dlp 실체 판별 (D4, 무죄)

- 선점 import 없음 (`sys.modules` clean), 앱 코드 직접 `import yt_dlp` 0건 (주석만).
- `inprocess.load()` → writable-base `…/Minint/yt-dlp/yt_dlp/__init__.py`, version 2026.08.19.
- `sys.path[0]` = 자가수급본 (bootstrap 정상). `.venv`/`.pylib` 꼬임 아님.

### 5.5 최종 결론: m3u8 간헐 hang + 무방비 deep 경로

### 5.6 5차 프로브: QThread + 실설정도 1.83초 (스레드 가설 기각)

```
[0.18s] worker.start() (QThread, 실앱 동일, pick_format=True)
[1.83s] result_ready v=29 a=7, worker finished
```

### 5.7 6차 프로브: 컨트롤러 spawn 경로 전체 (실행 중)

- 동일 터미널 `yt-dlp -F`가 한 번은 즉시 전량, 한 번은 `Downloading m3u8 information`에서 정지.
  m3u8 수집 자체가 간헐 hang (googlevideo 스로틀) — 재현성 없음이 증거.
- 앱 deep 경로는 그 간헐 구간에 방어 없음: stage 타임아웃 사용자에게 안 보임 + trickle heartbeat가
  45초 워치독 연장 + `log_func=None` 재수급 침묵. 걸리면 74초 침묵 확정.
- light는 skip이라 면역. 그래서 "가끔 죽는 pick"이 됨.
- 수리 = D1 (deep 폐기, light 재사용) + D2 (절대 상한) + D3 (재수급 가시화). D4는 증거 기록으로 마감.

## 6. 수리 방향 (미결정 — 사용자 선택 대기)

- (a) `_start_pick_flow`에서 deep 제거, `extracted_data` 재사용. HLS 전용 포맷은 표에서 빠짐.
- (b) 표는 light로 즉시 + deep은 백그라운드 보강. 복잡.
- 공통: `sb0` 등 비다운로드 행 제외, `_dedupe_by_label` 소실 점검 (B-F5 — 전량 표에서 충돌 확률 상승).

## 7. 관련 확정 원칙 (2026-10-07)

- TUI = HUD, F12 = 원인. yt-dlp logger는 (a) progress/finished/error만 TUI.
- F12 layer/module은 디버그 한정, 최종 제거. F12 무절단.
- 상태머신은 thin 신호 번역기. 흐름별 머신, 동일 규율.
