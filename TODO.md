# TODO — P3 레거시 잔류 16건 (루트, `tasks/todo.md` 병합 전)

> **전신**: 본 파일 (P3 미착수 단일출처, HANDOVER §1-16 보완 — "하지 않은 일" 목록)
> **병합 예정**: [`tasks/todo.md`](tasks/todo.md) (현행 작업 A/B/C/D/E 목록)
> **근거 문서**: `docs/decisions/archive/016-ytdlp-inprocess-import.md` (ADR-016, ADR-007 supersede) · `docs/guides/DEVELOPMENT_GUARDRAILS.md` §2/§4 · `docs/guides/LOGGING_POLICY.md` §1/§5 · `docs/architecture/design_philosophy.md` §3/§8 · `docs/HANDOVER.md`
> **정책**: `LOGGING_POLICY.md` §5.2 제9원칙 · 가드레일 §3-48/§3-49 (문자열 판정 금지) · 1 Task = 1 커밋
> **기준선**: 2026-10-07 · **현재 스위트**: 1273 passed, 21 skipped · **완료 판정자**: 사용자
> **베이스라인 상태**: P3-15b 직접 import 5곳 제거 확인, `import yt_dlp` 실체 `inprocess.py:177` 1곳만, `pyproject` 의존 제거됨

**규칙**: 착수할 때 이 파일에서 항목을 지우고, 끝나면 `CHANGELOG`에 옮긴다.
빈 목록이 되면 파일 자체를 삭제한다 — todo가 남아 있다는 사실 자체가
목적이 아니라, 남은 일을 잊지 않기 위한 수단이므로.

---

## 의존성 그래프

```
P6 ─→ P4 ─→ P5 ─→ P8
P1 ─→ P2 (runner 잔여 확인)
P9 ─→ P8 (정책결정 선행)
P15 ─→ P11 (ErrorCode 배선이 TUI SSOT의 전제)
무종속: P3 P7 P10 P12 P13 P14 P16
watch: tasks/todo.md의 28·C1·C2·D4 (조건 충족 시)
```

## 작업 순서 (결정)

1. P6 (venv 잔여 정리 — 단일출처 오염원 제거) 2. P1→P2 (runner 잔여 2건)
3. P3 (spec 경고) 4. P4→P5 (플러그인 등록→직접주입 삭제) → P8 (폴더 구조)
5. P9 (이관/재수급 정책결정 — P8의 전제) 6. P15→P11 (에러코드→TUI)
7. 무종속: P7 P10 P12 P13 P14 P16 (순서 자유)

---

## 남은 작업

### 현행 계약 (ADR-016, 2026-10-07 실측)

> 구 계약(ADR-007 "항상 바이너리")은 ADR-016이 supersede. 현행: `writable_base()/yt-dlp/`에
> whl 해제 후 `infra/ytdlp/inprocess.py` **한 곳에서만** `import yt_dlp` (가드레일 §2, HANDOVER §2).
> ffmpeg·node·bgutil은 순수 네이티브라 subprocess 유지. (구 문구·stale 사유는 부록 A.)

## 목록 P — P3 레거시 잔류 (P번호는 본 파일 관리, 착수 전 현행 행번호 재확인)

> **원칙**: 1 Task = 1 커밋, 위에서 아래로. `ChzzkTube`·`~/.chzzktube`·`§12-4x` 표기는 구명칭 (부록 A 대조).

- [ ] **P1**: live 녹화 runner 경유 잔여 확인 — 구 `pipeline/live_recorder.py:19` → 현행 `minint/pipeline/live_recorder_handler.py:69` (직접 `import yt_dlp` 금지 주석). 상주 프로세스/러너 경유 재설계 필요 여부 판정. AC: 판정표 ("완료" 또는 신규 Task로 분해) + suite 그린.
- [ ] **P2**: dialogs 쿠키 위임 — 구 `ui/dialogs.py:226` → `ui/dialogs/` 분리 후 현행 행번호 재확인, 쿠키 삭제 → `--cookies-from-browser` 위임. AC: 직접 호출 0건 + suite 그린.
- [ ] **P3**: spec 조용한 실패 제거 — `Minint.spec:7-80` `_plugin_dir()` 실탐색 구조이나 None이면 스킵(경고 없음). `_plugin_dir() is None`일 때 경고. AC: 플러그인 부재 빌드 시 경고 1줄 + suite 그린.
- [ ] **P4**: bgutil 플러그인 수급 등록 — `ComponentSpec` 항목 추가 (`install_rel_path="yt-dlp/yt-dlp-plugins"`). AC: 수급 경로 동작 + suite 그린.
- [ ] **P5**: 직접 HTTP 주입 삭제 — `client_opts._apply_pot_opts` (`minint/core/client_opts.py:166`) · `po_client.fetch_po_token` (`minint/infra/po_client.py:67`) · `pot_server_service.clean_stale_plugin()` (`minint/infra/pot_server_service.py:214`, 호출 `control/pot_coordinator.py:415`). 이벤트 배선은 기존 `pot_retry_pending` 재활용 (새 상태 변수 금지). + 계약 테스트 (클라이언트 추측 코드 0건). AC: 3 함수 삭제 + suite 그린.
- [ ] **P6**: `.venv` 잔여 사본 정리 — `uv sync`로 venv 내 yt-dlp 사본 제거 (ADR-016 주의 — 남아 있으면 단일 출처 깨짐). AC: venv 내 yt_dlp 0건 + `TestSingleSourceOfTruth` 그린.
- [ ] **P7**: 계약 테스트 2건 — **환경 불변식** (Mac/Win × Dev/Frozen 4 조합 동일 경로) · **버전 단일성** (①/② 둘 이상 존재 불가). AC: 2 테스트 그린.
- [ ] **P8**: 폴더 구조 잔여 (P3-11) — `resolver.py:120` bgutil `="bgutil-ytdlp-pot-provider"` → `bgutil/` (ffmpeg `resolver.py:97` 평탄화済, yt-dlp `resolver.py:74` 완료). + `component_intact` 마커 갱신 + trash 삭제 (`downloads/ffmpeg` 21MB · 옛 `bin/yt-dlp` 37MB) + 계약 테스트 (컴포넌트명 == 파일명). AC: 4건 + suite 그린.
- [ ] **P9**: 이관/재수급 정책결정 — 옛 위치 → 새 위치 1회성 마이그레이션 vs `is_stale` registry 대조 자동 재수급. 철학 §8.2 ("구 dependency 파일 migration/fallback 미지원")와 충돌 소지 — 재수급 일원화가 정합. AC: 사용자 결정 1줄 기록 후 P8에 반영.
- [ ] **P10**: 판정 위임 (P3-9) — `bundled_npm_ok` (`node_provider_service.py:229`, 호출 4곳) → `component_intact` 위임. + 계약 테스트 (동일 파일 상태에 두 판정이 같은 답). AC: 중복 판정 0건 + suite 그린.
- [ ] **P11**: TUI 표기 통합 재작성 (P3-10) — 구 4경로표는 단일발행-이원투영 이전 문법. `LOGGING_POLICY.md` §1 (`raw_log.raw(LogEvent)` 단일진입, `spans`, `audit_only`, TUI 영문·≤55자) 기준으로 재작성 + 상태→표시 SSOT + 계약 테스트 (4 경로 동일 `ErrorCode`에 동일 1줄). AC: 재작성 + 테스트 그린. (P15 선행.)
- [ ] **P12**: CI 락 (P3-12) — 3개 job 전부 `uv sync --frozen --group dev` (현행 `.github/workflows/test.yml:69,150,180,201`은 `--frozen` 없음). AC: pyproject/lock 불일치 시 CI 실패 확인.
- [ ] **P13**: 구명칭 정리 (P3-13 재정의) — `PYTHON_PKG`/whl 체계는 ADR-016 현역이므로 "제거"가 아니라 현역 인정 + `pylib_bootstrap`·`.pylib`·`_pylib_root` 구명칭 정리 (현역: `yt_dlp_package_dir()` = `writable_base()/yt-dlp/`). + 계약 테스트. AC: 구명칭 참조 0건 + suite 그린.
- [ ] **P14**: bgutil 2.0.0 (P3-14, 보안) — 상향 + `0.0.0.0` 바인딩 금지 확인 (RCE GHSA-qpv9-8xfj-xx9m). AC: 버전 + 바인딩 테스트.
- [ ] **P15**: DL 에러코드 배선 (P3-17 잔여) — `log_error.classify()`를 DL 발행점에 배선 (`youtube_vod._download_vod` / `dispatch.download_target` / `downloader.run`) + `finalizer_handler.py:55-65` 문자열 폴백 제거 (`AnalysisError.code`만, `failed_targets` 튜플 수용済 `:41-48`) + 분류 3곳 해소 (`log_error.classify` / `ytdlp_runner.classify` / finalizer 키워드). AC: `"bot" in s` 분기 0건 + suite 그린. (P11의 전제.)
- [ ] **P16**: 해시·안내 잔여 (P3-16A + P3-16 남은 것) — `executor`가 추출 직후 설치 파일 해시를 `file_sha256` 별도 기록 → `component_intact` 대조 (비용 0.157s) + bgutil은 `main.js`만 볼지 결정 + macOS `~/Library` 숨김 deps 위치 안내 (P11 연계). AC: 3건 + suite 그린.

---

## 확정 원칙 (2026-10-07, 코드 실측 + 사용자 결정)

- yt-dlp 단일출처: `import yt_dlp`는 `infra/ytdlp/inprocess.py` 1곳만 (가드레일 §2). 직접 import 금지.
- 수급↔실행 분리: `provisioning/*`가 `ytdlp/inprocess.bootstrap()`을 부르지 않는다 (자기 값 사용, 가드레일 §4).
- 문자열 판정 금지: 로그 출력·에러문자를 읽어 행동 결정 금지 (§3-48/§3-49). 발행 시점에 `LogEvent` 플래그·`ErrorCode`로 끝낸다.
- TUI = HUD (상태 한 줄), 원인은 F12 (`detail`). 에러도 마찬가지.
- 1 Task = 1 커밋.grep 0건이 DoD ("아마 0건"은 DoD 아님, 철학 §6.3).

---

## 완료 대장 (상세 서술은 부록 B, 구버전 원문은 부록 A)

| # | Task | 상태 |
| :--- | :--- | :--- |
| P3-15a | 단일 경로 안전망 (`bin/`→`yt-dlp/`, 폴백 제거, `is_stale` 대조, Win 분기) | ✅ 2026-09-29 (`f165eb6`→`d51298a`) |
| P3-15b-1~5 | 직접 import 5곳 제거 (analyzer/downloader/youtube_vod/flatten/`__init__`) | ✅ 주석 + 전수 스캔 확인 |
| P3-15c | pyproject 의존 제거 + `TestSingleSourceOfTruth` | ✅ |
| P3-15-계약 | 판정=실행 · 폴백금지 · 동봉금지 · (구)AST 검사 | ✅ (현행 기준으로 재정의됨) |
| P3-16B | `writable_base()` OS 표준 경로 (Minint 3종, platformdirs 미도입) | ✅ 2026-09-29 (`cee887c`) |
| P3-16C | 1회성 마이그레이션 (4종 + 설정·로그, 멱등, 5 테스트, 실실행) | ✅ 2026-09-29 |
| P3-16D | `download_path` OS 다운로드 폴더 (KnownFolder/~/Downloads) | ✅ 2026-09-29 |
| P3-17-결함1 | 예외 원문 소실 → `LogEvent.detail` 신설 | ✅ 2026-09-30 |
| P3-17-결함2 | mp4에 VP9/Opus → `container.py` (코덱이 정한다, mkv 폴백) | ✅ 테스트 18건 + mutate 3종 |
| P3-18 | 드롭다운 양식 통일 (eventFilter 해법) | ✅ 2026-09-30 |
| P3-10-1·2 | 진행 하트비트 제자리 갱신 (결함 A~D + mutate 7종) | ✅ `test_progress_inplace_and_terminal.py` 15건 |

---

## 부록 B — 완료 항목 상세 서술 보관 (내러티브 원문, 2026-10-07)

### B1. P3-15a 자가수리 기록

> [사용자 정정] "우선순위라는 건 존재해선 안 된다. 정해진 곳 딱 한 곳만 조회해야지."
> `f165eb6` 3단 폴백(manifest→`bin/`→pylib)은 증상 수리였음.
> [자가치유 갇힘] 옛 manifest가 `bin/yt-dlp`를 가리켜 `is_stale`이 "최신" 통과 → registry 대조로 수정.
> [Windows 분기] registry가 `sys.platform` 구축이라 macOS에서 `win32` 분기 미검증 → 재실행 비교.
> [옛 테스트] `test_yt_dlp_path_returns_path`가 실 `~/.chzzktube`를 봐 skip — fixture 격리로 수정.

### B2. P3-10 1·2단계 — 진행 하트비트 제자리 갱신 (2026-09-30)

실기동 캡처 03:03 기준 결함 4건:

| 결함 | 근본 | 수정 |
|---|---|---|
| A 진행 틱이 append | `is_progress`만 있고 `component_id` 없음 | 양 경로에 `component_id="dl_progress"` (단일 출처: `yt_logger_bridge.PROGRESS_COMPONENT_ID`) |
| B 게이지 후퇴 99→82 | `batch_percent()` 호출부 없이 사망, 실제 경로는 파일별 `done/total` | `_normalized_pct()` + 마지막 값 클램프 |
| C FAIL에 100% 게이지 | `finalizer`가 `pct=100` 무조건 설정 | DONE일 때만 100% |
| D 하트비트가 F12에 | `progress_tick`에 `is_progress` 미설정 | `is_progress=True` 추가 |

mutate 검증 7종 (되돌리면 대응 테스트 실패) + 상호 마스킹 발견 (정규화↔클램프 분리 테스트 2건 추가, 허용오차 ±0.1).
실기동: `401 99.2% → 251 99.7%` 후퇴 없음, 틱 5개 → 1줄, F12 틱 200회 → 0건.
824 passed / 1 skipped, Ruff 클린.

### B3. P3-16 실기동 검증 (2026-09-29 스냅샷)

| 항목 | 결과 |
|---|---|
| 기동 → READY | **1초** (재수급 0회) |
| `Path` 표시 | `/Users/jskim/Downloads` |
| deps 판정 | ytdlp/ffmpeg/node/bgutil **전부 OK** |
| POT | `server staged — lazy standby` → URL 입력 시 4416 기동 |
| 4416 응답 | `{"server_uptime":11.5,"version":"2.0.0"}` |
| yt-dlp 분석 | Big Buck Bunny 인식 → `[2160p60] 9.1M` |

> [`staged`] "산출물이 설치 경로에 존재" ≠ "지금 빌드". `lazy standby` = 미기동.
> [`(reused)` 제거 — ADR-012] TUI는 기본값을 알리지 않는다. `server staged` 통일.
> [삭제 금지 주석] `pot_manager.py` 과거 결함 기록 — POT 준비 상태 유일 신호.

### B4. P3-17 결함 서술 (2026-09-30)

결함 1 (P0): `emit_error_standard()`가 표준 외 문자열을 버려 60자 원문 → `'download failed'` 1줄.
수리: `LogEvent.detail` 신설 + F12 배선.
결함 2 (P0): `merge_output_format:"mp4"` 고정 + 순정 yt-dlp가 VP9+Opus 선택 → 재생 불가.
수리: `container.py` — 컨테이너는 코덱이 정한다, mkv 폴백.
미완료 잔여 → P15 (버그 1 TypeError `_needs_pot_promotion` vs `v_spec=None` 조기반환 모순은 원문 보존 후 재현으로 확정할 것).

### B5. P3-18 미해결 기록

- Qt popup 컨테이너 좌우 2px 제거 불가 → 텍스트 시작점으로 흡수.
- 컨테이너 라벨 협폭 잘림 (492px vs 필요 348px — 여유 있음).

---

## 부록 A — 구 버전 서술 보관 (2026-10-07 현행화 시점)

> 이 부록은 본문 현행화 전 원문을 보관한다. 규칙: 본문은 현행을 말하고,
> 과거 스냅샷이 필요하면 여기만 본다.

### A1. P3-15 계약 (바이너리 subprocess 전제)

구 서술:
> "앱이 쓰고 읽는 모듈은 항상 `writable_base()` 경로의 **바이너리**임. 맥, 윈도우, 둘 다.
> dev랑 프로즌도. (빌드에 동봉 안 함. 네트워크로 수급.)"

왜 stale인지: ADR-007(바이너리 subprocess) 시절 계약. ADR-016이 사용자 승인 하에 supersede —
in-process whl import가 14.4초 → 2.5초(5.8배) 실측으로 채택됨 (`docs/decisions/archive/016-ytdlp-inprocess-import.md`).
현행 SSOT는 가드레일 §2 + `HANDOVER.md:62`.

바뀐 부분: 계약을 "바이너리" → "`writable_base()/yt-dlp/` whl + `inprocess.py` 1곳 import,
ffmpeg·node·bgutil은 subprocess 유지"로 재정의.

### A2. P3-15 실측 3중 중복표

구 서술: ① `.venv/site-packages/yt_dlp` = 실제 실행 / ② `~/.chzzktube/bin/yt-dlp` = 버전 조회·갱신 전용 /
③ `pyproject.toml yt-dlp==2026.8.19` = ①의 출처. "판정(②)과 실행(①)이 다르다."

왜 stale인지: ② 경로가 `writable_base()/yt-dlp/`로 이동했고 ③ 의존은 제거됨. ①은 실행 주체가 아니라
잔여 사본(정리 대상). 판정=실행 단일출처는 ADR-016이 같은 whl로 해소.

바뀐 부분: 표를 현행 3행(① 잔여/② 단일출처/③ 제거됨)으로 교체.

### A3. P3-15b "임베드 7곳 → subprocess 전환" 목록

구 서술: `workers/analyze_worker.py:12`, `workers/downloader.py:9`,
`pipeline/target_downloader/youtube_vod.py:10`, `flatten.py:3`, `__init__.py:20`,
`pipeline/live_recorder.py:19`, `ui/dialogs.py:226` → 바이너리 호출. `DownloadError` → stderr 파싱,
`progress_hooks` → `--newline`/stdout 파싱.

왜 stale인지: (1) 방향이 뒤집힘 — 현행은 subprocess가 아니라 in-process runner 경유
(`progress_emitter` 경유, 새 수집 레이어 신설 금지 — 가드레일 §4).
(2) 파일명 변경: `analyze_worker.py` → `analyzer.py`, `live_recorder.py` → `live_recorder_handler.py`,
`ui/dialogs.py` → `ui/dialogs/` 분리, `pot_server` → `pot_server_service` (철학 §3 명명 원칙).
(3) "stderr 파싱"은 §3-49(구 §12-49) 위반 소지 — `AnalysisError.code` 분기가 정답.

바뀐 부분: 목록을 현행 경로 + 완료/잔여 상태로 재작성. 5곳 완료, live_recorder·dialogs 쿠키·
ErrorCode 배선·progress_emitter 경유만 잔여.

### A4. P3-15c "AST 전수 검사, `import yt_dlp` 0건, RED 유지"

구 서술: 계약 테스트 = 프로덕션 코드 `import yt_dlp` 0건(AST 전수, RED 유지). RED 9건(15b 7 + 15c 1)은 의도적.

왜 stale인지: 계약이 "금지"에서 "**단일 출처**(`inprocess.py` 1곳)"로 재정의됨 (ADR-016 계약위반 절).
파일 `tests/test_ytdlp_binary_only.py`는 남아있으나 내용은 `TestSingleSourceOfTruth`
(로더 `__file__` 역추적). "AST 0건" 서술은 TESTING_GUIDE 원칙2/8(소스 텍스트 매칭은 테스트 아님)과도 긴장.
"RED 9건"은 바이너리 전제 카운트라 무효.

바뀐 부분: "0건" → "1곳만"으로 재정의하고 테스트 실체를 명시. `uv.lock` 갱신 항목은
"`.venv` 잔여 사본 정리"로 교체.

### A5. P3-15d spec·플러그인 실측 (2026-09-29)

구 서술: "`ChzzkTube.spec`의 `_plugin_dir()`는 항상 `None`, hiddenimports 3개, 조용한 무시.
`pot_server.clean_stale_plugin()` 삭제."

왜 stale인지: 스펙이 `Minint.spec`으로 개명했고 `_plugin_dir()` 실탐색 + 조건부 추가 구조
(`Minint.spec:7-80`). None시 경고 없음은 여전하므로 항목 자체는 유효. 모듈명 변경
(`pot_server` → `pot_server_service`).

바뀐 부분: 스펙명·행번호·모듈명 현행화 + "`_apply_pot_opts`/`fetch_po_token`/`clean_stale_plugin` 현존 확인" 追記.

### A6. P3-16 B/C·실기동 검증의 구 경로 표기

구 서술: `~/Library/Application Support/ChzzkTube/`, `~/.local/share/ChzzkTube/`,
`%LOCALAPPDATA%\ChzzkTube\`, `migrate_pre_p3_16_state()` — `~/.chzzktube` → OS 표준 경로,
"`~/.chzzktube`를 지우고 새 경로에서 처음 실행".

왜 stale인지: 리브랜딩(v4.0.0)으로 코드가 Minint 경로로 전환됨 (`config.py:49-51`).
마이그레이션 함수는 `migrate_legacy_state()`로 개명 (`config.py:234`).
검증 로그의 `~/.chzzktube`는 당시 스냅샷이라 사실관계는 맞고 표기만 구명칭.

바뀐 부분: 완료 섹션 경로를 Minint로 교체, 함수명 현행화, 검증 절에 스냅샷注記.

### A7. P3-11 구 경로·"나머지 3개"·이관 문구

구 서술: "`~/.chzzktube/`에 난립", "`resolver.py` 나머지 3개 수정", "1회성 마이그레이션
(옛 위치 → 새 위치, `migrate_legacy_state` 패턴)", "감시 대상은 `~/.chzzktube/`(`%LOCALAPPDATA%\ChzzkTube`)".

왜 stale인지: (1) 경로 구명칭. (2) "나머지 3개" 중 ffmpeg는 평탄화済
(`resolver.py:97` `="ffmpeg"`), 잔여는 bgutil 1건 (`resolver.py:120`).
(3) 옛위치 이관은 철학 §8.2 "구 dependency 파일 migration/fallback 미지원"과 충돌 소지 —
`is_stale` 재수급이 정합.

바뀐 부분: 경로 정정 + 잔여 1건으로 축소 + 이관/재수급 정책결정 항목으로 전환.

### A8. P3-13 "전부 제거", P3-17 "§12-48", P3-10 구 문법

구 서술: P3-13 "`PYTHON_PKG` 제거, whl 분기 제거, `.pylib` 전체 제거".
P3-17 "`finalizer.py` 문자열 판정식 8개 제거, §12-48 위반", "`failed_targets` `(url,str)`→`(url,AnalysisError)`".
P3-10 4경로 표 + "§12-49 준수".

왜 stale인지: (1) P3-13 — ADR-016이 `PYTHON_PKG`/whl 체계를 현역으로 부활.
(2) 번호체계가 §3-48/§3-49로 변경 (가드레일). (3) `failed_targets`는 `(url, AnalysisError)` 수용済
(`finalizer_handler.py:41-48`) — 문자열 폴백(`:55-65`) 제거만 잔여.
(4) P3-10 표는 단일발행-이원투영 이전 문법 (`LOGGING_POLICY.md` §1).

바뀐 부분: P3-13을 "현역 인정 + 구명칭 정리"로 재정의. P3-17 번호 정정 + 반완성 표기.
P3-10에 재작성 필요注記.
