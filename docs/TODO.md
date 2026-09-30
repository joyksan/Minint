# TODO — 미착수 작업의 단일 출처

[HANDOVER §1-16의 보완] 인수인계서에는 **契约(계약)**과 **금지**만 있고,
**하지 않은 일**의 목록이 없었다. "계약은 지켰으니 미착수도 지켰다"는
착시를 막기 위해 이 파일이 그 목록을 단일 출처로 삼는다.

**규칙**: 착수할 때 이 파일에서 항목을 지우고, 끝나면 `CHANGELOG`에 옮긴다.
빈 목록이 되면 파일 자체를 삭제한다 — todo가 남아 있다는 사실 자체가
목적이 아니라, 남은 일을 잊지 않기 위한 수단이므로.

---

## P3-15 — yt-dlp 실행 경로 통일: 패키지 임베드 → 바이너리 (최우선)

> **의사결정 기록**: `docs/decisions/`
> — [ADR-006](../decisions/ADR-006-single-source-of-truth-for-dependency-paths.md) 경로 단일화
> · [ADR-007](../decisions/ADR-007-ytdlp-binary-only-no-embedded-package.md) 바이너리 전용
> · [ADR-008](../decisions/ADR-008-pot-token-plugin-hybrid.md) POT 플러그인 하이브리드
> · [ADR-009](../decisions/ADR-009-remove-manifest-file-deps-is-the-ssot.md) manifest 제거
> · [ADR-010](../decisions/ADR-010-contract-tests-by-destruction-injection.md) 파괴 주입 테스트
> · [미결 사항 전체](../decisions/OPEN-QUESTIONS.md)

### 사용자 확정 (2026-09-29)

> "앱이 쓰고 읽는 모듈은 항상 `writable_base()` 경로의 **바이너리**임. 맥, 윈도우, 둘 다.
> dev랑 프로즌도. (빌드에 동봉 안 함. 네트워크로 수급.)"

이것이 **P3-15의 계약**이다. 아래 모든 항목은 이 한 문장을 구현한다.

### 실측 — 현재 3중 중복

| | 위치 | 실제 역할 |
|---|---|---|
| ① | `.venv/site-packages/yt_dlp` | **실제로 실행** (`YoutubeDL()` 임베드 4곳) |
| ② | `~/.chzzktube/bin/yt-dlp` (2026.08.19) | 버전 조회·갱신 **전용** (`updater.py` 5곳) |
| ③ | `pyproject.toml` `yt-dlp==2026.8.19` | ①의 출처 |

**세 곳이 같은 것을 관리하고, ①과 ②의 버전이 조용히 갈라질 수 있다.**
`installed_version()`은 ②를 읽는데 실제로 도는 건 ①이다 —
**판정 대상과 실행 대상이 다르다.** P3-8이 판정한 바로 그 클래스다.

### 귀결 — 이것을 고치면 함께 사라지는 문제

| | 임베드(현재) | 바이너리(목표) |
|---|---|---|
| 플러그인 경로 | `.venv/site-packages` (`sys.path` 스캔) | `yt-dlp/yt-dlp-plugins/` ✅ **단일 루트** |
| yt-dlp 업데이트 | `uv sync` 별도 경로 필요 | 수급 경로 하나로 통합 |
| 배포판 크기 | yt_dlp 60MB 복사됨 | 제거 |
| "폴더 통일" 요구 | ❌ **충돌** | ✅ **일치** |

→ **P3-15가 선행되어야 P3-11(폴더 구조)의 플러그인 위치 문제가 해소된다.**

### 작업 항목

**P3-15a — 단일 경로 (안전망)** ✅ 2026-09-29 완료 (`f165eb6` → `1487bb5` → `d51298a`)
- [x] yt-dlp을 `bin/` → `yt-dlp/` (ffmpeg·node·bgutil과 같은 컴포넌트 폴더 관례)
- [x] `yt_dlp_path()` 폴백 3단 **전부 제거** — `MIRROR_REGISTRY` 상수 1곳만
- [x] `is_stale()` — manifest 경로가 registry와 다르면 무조건 재수급
- [x] Windows `.exe` 분기 검증 (3플랫폼 전수)
- [x] 조용한 폴백 금지 — ②가 없으면 판정 None

> [사용자 정정 — 내가 틀렸던 지점] "우선순위라는 건 존재해선 안 된다.
> 정해진 곳 딱 한 곳만 조회해야지." `f165eb6`에서 manifest→`bin/`→pylib
> 3단 폴백을 심은 것은 **증상을 고친 것**이었다. 정답이 여럿이면 어느 쪽이
> 옳은지 실행해 봐야만 알 수 있고, 그게 곧 분열이다. 한 곳만 본다.

> [자가치유 갇힘 — 실측] 경로를 옮기면 옛 사용자는 manifest가 `bin/yt-dlp`를
> 가리켜 `is_stale`이 "최신"으로 통과하고, heal이 아무것도 안 한다.
> 화면엔 멀쩡한데 yt-dlp 없이 기동한다. → registry와 대조하도록 수정.

> [Windows 분기는 원래 안 보였다] registry가 `sys.platform`으로 import 시 구축되므로
> macOS 개발 환경에선 `win32` 분기를 아무도 안 본다. 계약이 "Mac/Win 둘 다"인데
> Win을 검증하지 않으면 Win 첫 기동에서 터진다. → 분기를 재실행해 비교.

> [옛 테스트가 조용히 죽고 있었다] `test_yt_dlp_path_returns_path`가 격리 없이
> 실 `~/.chzzktube`를 봤다. 경로가 바뀌자 "yt-dlp 미설치"로 **skip** — 통과가 아니라
> 아무것도 안 한 것. → fixture 격리로 실제 검증.

**P3-15b — 임베드 7곳 → subprocess 전환 (대)** ← 임포트 4곳이 아니라 **7곳**
- [ ] `workers/analyze_worker.py:12` `YoutubeDL(ydl_opts)` → 바이너리 호출
- [ ] `workers/downloader.py:9` → 동일
- [ ] `pipeline/target_downloader/youtube_vod.py:10` → 동일
- [ ] `pipeline/target_downloader/flatten.py:3` → 동일
- [ ] `pipeline/target_downloader/__init__.py:20` → 동일
- [ ] `pipeline/live_recorder.py:19` → 상주 프로세스로 재설계 (지속 녹화)
- [ ] `ui/dialogs.py:226` 쿠키 삭제 → `--cookies-from-browser` 위임으로 대체
- [ ] `DownloadError` 예외 → stderr 파싱으로 대체 (**오판 위험 — §12-49 준수**)
- [ ] 진행 정보: `progress_hooks` → `--newline`/stdout 파싱 (기존 프로GRESS 규격 유지)

**P3-15c — pyproject에서 yt-dlp 제거**
- [ ] `dependencies`에서 `yt-dlp` 삭제 (③ 제거)
- [ ] `uv.lock` 갱신
- [x] 계약 테스트 — 프로덕션 코드가 `import yt_dlp` **0건** (AST 전수 검사, RED 유지)
- [ ] 근거: ③이 남아 있으면 ①이 계속 살아나 결함이 재발한다

### P3-15의 계약 테스트 (`tests/test_ytdlp_binary_only.py`)

- [x] **판정 = 실행** — manifest 기록 경로를 실행도 따른다
- [x] **조용한 폴백 금지** — ②가 없으면 판정 None (①로 넘어가지 않음)
- [x] **동봉 금지** — `ChzzkTube.spec`에 yt_dlp **패키지** 없음
- [x] **AST 전수 검사** — 목록이 아니라 트리 전체 훑기 (새 임포트 즉시 잡음)
- [ ] **환경 불변식** — Mac/Win × Dev/Frozen 4 조합이 **모두 같은 바이너리 경로**를 본다
- [ ] **버전 단일성** — ①/②가 둘 이상 존재할 수 없음

> [RED 9건은 의도적이다] 15b(임포트 7곳) + 15c(pyproject 1건).
> P3-15b·c의 **완료 신호**이며, `xfail`로 느슨하게 바꾸지 않는다.
> (느슨하게 바꾸면 계약 위반이 영영 드러나지 않는다)

> [AST를 쓰는 이유] grep은 주석·docstring·로그 문자열까지 걸어 "남았다"고 한다.
> 그러면 진짜 결함이 있어도 통과시키고, 주석 하나 때문에 오탐한다.
> `yt_dlp_plugins`(P3-15d)는 정당한 동봉이므로 **제외**한다 — 접두사만 보면
> 올바른 코드를 못 찾는다.

### 위험 (예상보다 큼)

| 위험 | 설명 |
|---|---|
| stderr 파싱 | `DownloadError` 판정을 문자열로 대체하게 된다. **§12-49 위반** — `ErrorCode`로 정규화해야 한다 |
| 쿠키 | 앱이 `yt_dlp.cookies`를 직접 호출한다. 위임으로 바꾸면 브라우저 탐지 책임이 yt-dlp로 이동 |
| 상주 프로세스 | `live_recorder`는 지속 실행이므로 spawn 패턴이 다른 3곳과 다르다 |
| 플러그인 미로딩 | 바이너리 전환 후에도 플러그인은 로더가 필요하다 — P3-15d에서 다룬다 |

---

## P3-15d — POT 토큰: 플러그인 하이브리드 (P3-15b 이후)

### 왜 플러그인가 — 현재 HTTP 직접 주입의 결함 3개

`client_opts._apply_pot_opts`:

1. **클라이언트 추측** — 앱이 `web` vs `web_embedded`를 *브라우저 쿠키 유무로 추정*한다
   (`analyze_worker.py:152`). 실제 체인은 `visionos → tv → web_embedded → web`.
   주석에도 `v3.13.0 client_used 삭제 — 아무 정보도 담지 못했다`로 남아 있다.
2. **visitor_data 수동 주입** — 이미 한 번 깨진 자리(`[결함 2 수리]` 주석)
3. **조용한 실패** — `except: pass` 후 토큰 없이 진행 → 403 → "회전 실패"로 표면화

사용자 직관이 맞았다: **yt-dlp의 PO 요청에는 오판이 없다.** 필요한 순간에 요청한다.

### 실측 — 플러그인 로더는 바이너리에서 정상 작동

`yt_dlp/plugins.py` `default_plugin_paths()`:
```python
yield from _get_package_paths(get_executable_path(),
                               containing_folder='yt-dlp-plugins')
```
→ **exe 옆 `yt-dlp-plugins/`는 공식 경로.** 바이너리(P3-15b)와 결합하면
`.chzzktube/yt-dlp/yt-dlp-plugins/`가 되어 **단일 루트 요구와 일치**한다.
(임베드였다면 `sys.path` 스캔에 의존해야 했고, 그때는 `.venv` 밖이 불가능했다.)

### 분업 — 하나의 책임에 두 주체를 두지 않는다

| 책임 | 주체 | 이유 |
|---|---|---|
| 토큰 획득 (클라이언트·세션바인딩) | **플러그인** | yt-dlp만 정확히 안다 |
| 서버 기동·수명주기 | **앱** (`POTManager`) | 한 곳에서 소유 |
| 장애 감지·보고 | **앱** | 플러그인 안에서 실패하면 소리침 |

`POTManager`는 이미 `pot_status_changed` / `pot_finished` 시그널을 갖고 있다.
**이벤트 배선을 새 기둥 없이 붙일 수 있다.**

### [실측 — 2026-09-29] 플러그인 패키지가 **존재하지 않는다**

착수 전 확인한 결과다. 설계가 전제하는 대상이 아직 없다:

| 확인 항목 | 결과 |
|---|---|
| `pyproject.toml`에 `bgutil-ytdlp-pot-provider` | **없음** |
| `uv.lock`에 같은 | **없음** (grep 0건) |
| `.venv/`의 `yt_dlp_plugins/` | **없음** |
| `ChzzkTube.spec`의 `hiddenimports` | **있음** (3개) |

→ `ChzzkTube.spec`의 `_plugin_dir()`는 **항상 `None`**을 반환하고
`_datas`/`_hiddenimports`에 아무것도 추가하지 않은 채 조용히 넘어간다.
**"플러그인을 동봉한다"는 주석과 실제 빌드 결과가 다르다.**

[현재 POT는 전부 직접 HTTP 주입이다]
`po_client.fetch_po_token()`이 `POST /get_pot`를 직접 부르고
`client_opts._apply_pot_opts`가 클라이언트를 **추측**한다. 플러그인은 없다.

[따라서 P3-15d의 선행 작업]
1. 플러그인 패키지 결정 — 배포 방식(pypi / 수급 zip / 직접 작성)
2. `ComponentSpec` 등록 — `install_rel_path="yt-dlp/yt-dlp-plugins"`
   (exe 옆 = yt-dlp 공식 경로. `yt_dlp/plugins.py` `default_plugin_paths()`)
3. **spec의 조용한 실패를 먼저 막는다** — `_plugin_dir()`가 `None`이면
   경고 출력. "동봉한다"고 주석 달았는데 아무것도 안 넣고 있는 상태가
   P3-1에서 이미 한 번 해치른 유형이다(읽는 코드가 없는 데이터 동봉).

> [왜 이게 먼저인가] `ChzzkTube.spec`이 존재하지 않는 모듈을 `hiddenimports`로
> 지정하고 있다. PyInstaller는 이걸 **오류가 아니라 조용한 무시**로 처리한다.
> 플러그인이 실제로 들어올 때까지 "동봉" 주석은 거짓말이다.

### P3-15d 작업 항목

- [ ] **spec 조용한 실패 제거** — `_plugin_dir() is None`일 때 경고 (선행)
- [ ] bgutil 플러그인 zip(2.0.0) 수급 경로 — `ComponentSpec` 항목 추가
      (`install_rel_path="yt-dlp/yt-dlp-plugins"`, `asset_filters=("bgutil-ytdlp-pot-provider.zip",)`)
- [ ] `client_opts._apply_pot_opts` 삭제 — 클라이언트 추측·visitor_data 수동 주입 제거
- [ ] `po_client.fetch_po_token` — 삭제 (플러그인이 대신 담당)
- [ ] `pot_server.clean_stale_plugin()` **삭제** — 자기 자신을 지우게 된다
- [ ] 이벤트 배선: 플러그인 미로딩 감지 → `POTManager`가 서버 기동 → 1회 재시도
      (기존 `pot_retry_pending` 재활용 — 새 상태 변수 만들지 말 것)
- [ ] **플러그인은 최적화이지 전제조건이 아니다** — 로딩 실패 시 앱은 살아야 한다
- [ ] 계약 테스트 — 클라이언트 추측 코드가 코드베이스에 0건

### 미결 (P3-15b와 함께 결정)

- [ ] 플러그인 부재 시 폴백: 현재 HTTP 경로를 남길지, 아니면 실패를 명시할지
- [ ] HTTP 서버 기동을 플러그인이 할지 앱이 할지 (README상 (a) HTTP는 서버를
      **앱이 띄워야 한다**. 플러그인은 4416에 GET만 한다)

---

## 착수 순서 · 인덱스

**P3-15(a 전수·단일경로 → 15b 임베드 제거 → 15c 의존 제거 → 15d 플러그인) → P3-11(폴더 구조) → P3-9(판정 SSOT) → P3-10(TUI 4경로) → P3-13(죽은 분기) → P3-12(CI 락) → P3-14(보안)**

[P3-15가 최우선인 이유 — 사용자 확정]
사용자가 "앱이 쓰고 읽는 모듈은 항상 `writable_base()`의 바이너리"를 계약으로
명시했다. 현재는 패키지 임베드 + 바이너리 버전관리 + pyproject 의존성이
**3중 중복**이고, 판정 대상(②)과 실행 대상(①)이 다르다.
이것을 먼저 끊어야 후속 작업이 안전해진다 — 특히 `import yt_dlp` 0건(P3-15c)이
전제조건인 P3-15d와 P3-11이 같은 파일을 건드린다.

[P3-15d가 P3-11에 선행인 이유] 플러그인 설치 위치가 `yt-dlp/yt-dlp-plugins/`로
확정돼야 폴더 구조를 확정할 수 있다. 반대로 폴더를 먼저 정하면 재작업된다.

---

## P3-16 — 앱 상태 루트 OS 표준화 + 기동 시 해시 검증 (ADR-011)

> 결정: [ADR-011](../decisions/ADR-011-os-standard-path-and-startup-hash-verification.md)

### 실측으로 확인한 전제

| 항목 | 상태 |
|---|---|
| 업스트림 해시 파싱 (yt-dlp/node/pypi) | **이미 있음** — `planner.py:284/329/224` |
| 스트리밍 해시 계산 + 불일치 거부 | **이미 있음** — `downloader.py:143, 199-205` |
| 해시 없음(`UNVERIFIED`) 표시 | **이미 있음** — `downloader.py:208-213` |
| deps에 sha256 기록 | **이미 있음** — `committer.py:66` |
| **기동 시 재검증** | **없음** ← 이것만 추가 |

검증: 디스크 `0f192b7e…` = deps `0f192b7e…` **일치 True**

### 작업 항목

**A. 기동 시 해시 검증 — ⚠️ [보류] 실측 5 참조**
- [x] 함정 확인: 기록 해시 = **아카이브**의 해시 (3/4 컴포넌트)
      `ytdlp` 기록 0f192b7e = 실제 0f192b7e ✅ / ffmpeg c8006779 ≠ c08f5692 ❌
      / node 23b25245 ≠ 68f4d07c ❌
- [x] 계약 테스트 `TestComponentHashVerification` — 재사용 시 3종 FAIL 방지
- [ ] **선행 작업**: `executor`가 추출 직후 **설치 파일의 해시**를 deps에
      `file_sha256`로 별도 기록 (`sha256`은 "아카이브 해시"로 의미 유지)
- [ ] 그다음에 `component_intact`에 대조 추가 (비용 0.157s — 감당 가능)
- [ ] bgutil은 디렉터리다 — `main.js`만 볼지 전체를 볼지 결정

> [왜 보류인가] `component_intact` docstring의 이전 판단이 **옳았다**.
> "해시는 Verifier가 수급 직후 1회 수행한다. 두 판정의 대상이 다르다."
> 나는 비용(190ms)만 재측정하고 켜려 했는데, 비용 문제가 아니라
> **대조 대상이 존재하지 않았다** — 기록은 아카이브, 대상은 추출물.

**B. `writable_base()` OS 표준 경로** ✅ 2026-09-29 완료 (`cee887c`)
- [x] macOS: `~/Library/Application Support/ChzzkTube/`
- [x] Linux: `~/.local/share/ChzzkTube/`
- [x] Windows: `%LOCALAPPDATA%\ChzzkTube\` (변경 없음)
- [x] `platformdirs` **미도입** — stdlib 직접 구현 (의존성 0개 계약)
- [x] 계약 테스트 — 3개 OS 경로 + LOCALAPPDATA 오염 방지 (8 passed)

**C. 1회성 마이그레이션** ✅ 2026-09-29 완료
- [x] `migrate_pre_p3_16_state()` — `~/.chzzktube` → OS 표준 경로
- [x] 의존성 4종 폴더 + `dl_config.json` + `logs/` + `bgutil_server.log`
- [x] `deps.install_path` 상대경로 → 자동 따라감 (수정 불필요)
- [x] `os.rename` 우선, EXDEV 시에만 복사 (395M 실복사 방지 — 실측 0.11s)
- [x] 멱등 — 목적지에 있으면 손대지 않음
- [x] 계약 테스트 5건 (이관·멱등·덮어쓰기금지·deps 재해석)
- [x] **실제 실행 완료**: 4개 의존성 전부 OK, 재수급 0회

**D. `download_path` 기본값 → OS 다운로드 폴더** ✅ 2026-09-29 완료 (`cee887c`)
- [x] macOS `~/Downloads` / Linux `xdg-user-dir DOWNLOAD` → `~/Downloads`
- [x] Windows `FOLDERID_Downloads`(KnownFolder API, ctypes)
      → 실패 시 `%USERPROFILE%\Downloads`
- [x] **사용자가 경로를 바꿨다면 건드리지 않는다** (기존 값 유지)

### 실기동 검증 (2026-09-29) ✅

`~/.chzzktube`를 지우고 새 경로에서 처음 실행한 뒤 qt-pilot으로 확인:

| 항목 | 결과 |
|---|---|
| 기동 → READY | **1초** (재수급 0회) |
| `Path` 표시 | `/Users/jskim/Downloads` ← D 완료 확인 |
| deps 판정 | ytdlp/ffmpeg/node/bgutil **전부 OK** |
| POT | `server staged — lazy standby` → URL 입력 시 4416 기동 |
| 4416 응답 | `{"server_uptime":11.5,"version":"2.0.0"}` |
| yt-dlp 분석 | Big Buck Bunny 인식 → `[2160p60] 9.1M` |

> [`staged`의 의미] "산출물이 **설치 경로에 존재한다**"는 뜻이지
> "지금 막 빌드했다"는 뜻이 아니다. `lazy standby` = 아직 프로세스를
> 띄우지 않았다(필요 시 기동).
>
> [`(reused)`는 제거했다 — ADR-012, 사용자 정정]
> "사용자에게 오해가 간다. 이미 작성된 빌드를 사용하는게 default이기 때문에
> 설명이 필요없다. 첫실행 혹은 빌드시에는 이미 충분히 안내가 되고 있으니까."
> → TUI는 **기본값을 알리지 않는다.** `server staged` 하나로 통일
> (`startup_coordinator.py:123`과 문구가 같아졌다).
>
> [주의 — 삭제 금지 주석] `pot_manager.py`에 남은 과거 결함 기록:
> 이 줄은 POT 준비 상태의 **유일한 신호**다. 종전 `had_build`로 걸어
> 재사용 경로에서 **조용히 사라진 적이 있다.** 표시 대상(빌드 여부)을
> 줄이는 것과 **표시 조건(항상 출력)을 바꾸는 것은 별개**다.

### 남은 것
- [ ] macOS에서 `~/Library`는 기본 숨김 — deps 위치 안내 필요 (P3-10)

### 위험

| 위험 | 설명 |
|---|---|
| 설정 손실 | `load_config()`의 `download_path` 게이트 — 경로 실수로 설정 전체 소실 |
| 사용자에게 안 보임 | macOS는 `~/Library`가 기본 숨김. deps 위치를 TUI에서 안내해야 함 (P3-10) |
| 해시 비용 | 157ms — 4개 의존성 전량. 느린 HDD에서 더 걸릴 수 있음 |

### 선행 조건
- P3-9(판정 SSOT)와 함께 처리하면 판정 경로가 완전히 정리된다
- 경로 출처가 이미 `MIRROR_REGISTRY` 하나로 모인 상태(ADR-006)이므로
  **기준 경로 변경 비용이 현재 시점에서 최소**다

---

## P3-9 — 판정 분기 1개 정리

`bundled_npm_ok`(node_provider)가 **4개 후보 레이아웃**을 직접 검사한다.
`component_intact`는 **패키지 구성원 관계**로 판정한다. 같은 사실
(node 런타임이 온전한가)을 두 곳이 각자 다르게 본다 — P3-8이 지운
"판정 경로가 여러 개"가 판정 SSOT **밖**에 하나 남은 상태.

- [ ] `bundled_npm_ok`를 `component_intact`로 위임 (판정 로직 중복 제거)
- [ ] 계약 테스트 — 같은 파일 상태에 대해 두 판정이 같은 답을 낸다
- [ ] 근거: P3-8에서 확정된 역할 분리(`is_stale` = "셋을까", `component_intact` = "쓸 수 있는가")를
      여기에도 적용. npm 후보 4개는 **`_deploy_root` 한 곳**으로 대체 가능

## P3-10 — 4개 경로의 TUI 표기 통합

같은 상태를 네 경로가 네 가지 말로 한다:

| 경로 | 현재 |
|---|---|
| 최초 실행 | deps 검사 라인 대신 progress bar |
| 자가 치유 | `node repaired` |
| 업데이트 | `update failed` |
| DEPS 판정 | `FAIL` + 사유 |

사용자가 실측으로 목격: `node repaired`(스모크 해제)와 `update failed`(heal)가
**동시에** TUI에 표시 — 서로 다른 경로가 같은 사실을 각자 말하고 있다.

- [ ] 상태 → 표시 SSOT (`log_error`/`ErrorCode` 패턴 그대로 확장)
- [ ] 계약 테스트 — 4개 경로가 같은 `ErrorCode`에 같은 1줄을 낸다
- [ ] 금지: 문자열 마커(`in err_msg`)로 상태 추측 (§12-49) — 발행 시점에 끝낼 것

### P3-10 1·2단계 완료 — 진행 하트비트 제자리 갱신 (2026-09-30)

[1단계 — 커밋 5f2c110] F12 진행 틱 범람 차단 + `is_progress=True`

[2단계 — 이번 작업] 1단계가 남긴 TUI 결함 4건. 실기동 캡처 03:03 기준:

```
[03:03:29] DL RUN YTDL [download] 0.0% of 3.35MiB at Unknown B/s ETA Unknown  ← 히스토리에 박힘
[03:03:30] DL FAIL YT ______ · 100% · batch finished (success: 0, fail: 1)     ← 실패인데 100%
```

| 결함 | 근본 | 수정 |
|---|---|---|
| A 진행 틱이 append | `is_progress`만 있고 `component_id` 없음 → `log_console`의 `component_id and is_progress` 갱신 분기를 **못 탐** | 양 경로에 `component_id="dl_progress"` (단일 출처: `yt_logger_bridge.PROGRESS_COMPONENT_ID`) |
| B 게이지 후퇴 99→82 | `batch_percent()`가 **호출부 없이 죽어 있었음.** 실제 경로 `emit_progress_tick`은 파일별 `done/total` | `_normalized_pct()` 추가 — `batch_percent(prev=…)` 연결 + 마지막 값 클램프 |
| C FAIL에 100% 게이지 | `finalizer`가 `pct=100, bar_frac=1.0`을 무조건 설정 | DONE일 때만 100%, FAIL/ABORT/WARN은 `None` |
| D 하트비트가 F12에 | `progress_tick`에 `is_progress` 미설정 → `to_tui=False`는 TUI만 막고 F12는 열림 | `is_progress=True` 추가 |

[mutate 검증 — 각 수리를 되돌려 대응 테스트가 실패하는지 확인]

| 되돌린 것 | 실패한 테스트 |
|---|---|
| `finalizer`의 `status == "DONE"` → `True` | `test_non_success_terminal_state_has_no_gauge` 3건 |
| `component_id` 제거 (progress_emitter) | `test_progress_hook_tick_carries_component_id` |
| `component_id` 제거 (yt_logger_bridge) | `test_yt_bridge_tick_carries_component_id` |
| 하트비트 `is_progress` 제거 | `test_heartbeat_is_excluded_from_f12` |
| 클램프 제거 | `test_never_decreases_even_with_inconsistent_totals` |
| `switched=False` (정규화 제거) | `test_normalizer_itself_uses_previous_file` |
| `switched=True` (이중 계상) | `test_same_file_does_not_double_count` |

[발견 — 상호 마스킹(mutual masking)]

처음엔 경유 테스트(`emit_progress_tick` → pct 확인)만으로는 **정규화와 클램프를
구분할 수 없었다.** 정규화를 죽이고 클램프만 남겨도 게이지가 99.2에서 멈출
뿐이라 "후퇴하지 않는다"는 단언이 그대로 통과했다(게이지가 82로 떨어지지
않으니까). 반대도 같았다.

→ `_normalized_pct()`를 **직접** 호출하는 테스트 2건을 추가해
`_last_pct=0`이라 클램프가 개입하지 않는 상태에서 각각을 검증한다.
허용 오차도 99.2±0.5 → **±0.1**로 조였다(이중 계상값 99.6이 ±0.5에서 통과해
버렸으므로). **두 해법이 서로를 가리면 각각의 회귀를 못 잡는다**는 사실이
여기서 드러났다.

[실기동 검증]

- 게이지: `401 99.2% → 251 99.7%` (후퇴 없음)
- TUI: 틱 5개 → 진행 라인 **1줄** (수정 전엔 매 틱 append)
- F12: 틱 200회 → F12 수신 **0건**, TUI 200건
- 실패 마감: `DL FAIL YT batch finished (success: 0, fail: 1)` (100% 제거)
- 성공 마감(무회귀): `DL DONE YT ━━━ 100% · batch finished (success: 2)`

검증: 824 passed / 1 skipped (회귀 0), 변경 파일 Ruff 클린.
기존 실패 9건은 P3-15b/15c의 의도적 RED 시그널(변경 전과 동일).

[테스트] `tests/test_progress_inplace_and_terminal.py` 15건

## P3-17 — 예외 원문 보존 + 컨테이너/코덱 정합성 (2026-09-30 완료)

[ADR-013](../decisions/ADR-013-download-verdict-by-code-not-string.md) 참조.

### 결함 1 — 예외 원문 소실 (P0, 진단 가능성)

유저가 "다운로드 실패: 진짜 문제"로 올린 버그의 **진단 불가능 원인**.
F12에 남은 게 딱 한 줄이었다:

```
[2026-09-30 03:38:33] [ERROR] [raw] download failed → check logs (F12)
```

`emit_error_standard()`가 `action`을 정규화하며 **표준에 없는 문자열을
빈 문자열로 버렸다.** 실측: 60자 원문 → `'download failed'` 한 줄.

수리: `LogEvent.detail` 필드 신설 + `raw_log`/`log_mirror` F12 배선.
실측 검증: 파일 로그에 원문 60자 온전히 기록됨(grep 확인).

### 결함 2 — mp4에 VP9/Opus (P0, 산출물 손상)

ffprobe 실측: `format=mp4 | video=vp9 | audio=opus`.
`merge_output_format:"mp4"`가 고정인데 순정 yt-dlp가 VP9+Opus(WebM 규격)를
고른 뒤 mp4에 밀어넣었다 → **재생 불가** (유저: "영상 재생이 안돼").

수리: `container.py` 신설 — 컨테이너는 **코덱이 정한다.** 폴백은 mkv까지.
테스트 18건 + mutate 3종(배선/VP9/Opus) 검증.

### 미완료 — ErrorCode 배선 (다음 세션)

사용자 결정: "DL 경로에 EventBus 도입 — 문자열 판정식 제거".

- [ ] `log_error.classify()`를 DL 발행점에 배선
      (`youtube_vod._download_vod` / `dispatch.download_target` / `downloader.run`)
- [ ] `failed_targets` 원소 타입 `(url, str)` → `(url, AnalysisError)`
- [ ] **`finalizer.py`의 문자열 판정식 8개 제거** — `if "bot" in reason_lower` 등.
      §12-48 위반의 잔재. `.code`로만 분기하게 바꾼다
- [ ] 분류 로직 3곳 분산 해소
      (`log_error.classify` / `ytdlp_runner.classify` / `finalizer` 키워드)

### 미완료 — 버그 1 근본 재확인 (P0)

파일 2개가 **완성**됐는데 `download failed`가 떴다. 진짜 원인은 **아직
미확정**. 재현은 되나 모순이 있다:

- `_needs_pot_promotion`이 `height=None` 포맷에서 TypeError → **재현됨**
  (`'>=' not supported between NoneType and int`)
- 그런데 `_start_download`가 `v_spec=None`을 넘겨 `requested=0` → 조기 반환이라
  raise가 **안 된다**

→ 원문 보존으로 이제 실기동 재현이 가능하다. **P3-17의 원문부터 재현**해
어떤 예외인지 확정할 것.

## P3-18 — UI 드롭다운 양식 통일 (2026-09-30 완료)

[ADR-014](../decisions/ADR-014-qt-widgets-rewire-last.md) 참조.
컨테이너 드롭다운에 코덱 설명을 넣으면서 시작했지만 유저가 "양식 통일"
을 지시해 **설정창 전체 드롭다운**에 적용했다.

- 좌측 여백 12px / 닷 좌우 2칸(라벨과 동일) / 모서리 각지게
- 선택 = 청록 **1px 테두리 상자**(배경색 아님) / ✓ 체크 없음
- 행 높이 24px(콤보 박스와 동일) / 폰트 Cascadia Mono 12px **3종 통일**
- 자막: 체크박스가 유일 진실 — 해제 시 드롭다운 **잠금** + `Sub: None` 고정 표기
  (메뉴에 안 뜸, 값 `ko`는 보존되어 체크 되돌리면 복원)
- 색상: `Path` / `>` 프롬프트 청록 통일

**6차례 실패한 발견** (ADR-014에 상세): Qt가 배선을 마지막에 덮어쓴다.
결정적 해법은 `eventFilter` — `showPopup` 동기·타이머로는 전부 실패했고,
`LayoutRequest/Show/Resize` 신호만 먹혔다.

### 미해결 (기록)

- 좌우 2px는 Qt popup 컨테이너 프레임이라 제거 불가. 텍스트 시작점으로 흡수.
- 컨테이너 드롭다운 라벨이 콤보 폭보다 길면 좁은 화면에서 잘림
  (현재 폭 492px vs 라벨 필요 348px — 여유 있음, 더 좁아지면 문제)

## P3-11 — 의존성 폴더 구조 통일

현재 `~/.chzzktube/`에 **폴더명이 다른 같은 파일**이 난립한다:

| 컴포넌트 | 현재 | 목표 |
|---|---|---|
| ffmpeg | `ffmpeg/bin/{ffmpeg,ffprobe}` | `ffmpeg/{ffmpeg,ffprobe}` |
| yt-dlp | `bin/yt-dlp` | `yt-dlp/yt-dlp` |
| node | `node/{bin,lib}` | **유지** (tarball 구조 — 예외) |
| bgutil | `bgutil-ytdlp-pot-provider/` | `bgutil/` |
| (쓰레기) | `downloads/ffmpeg` 21MB | **삭제** |
| (쓰레기) | `bin/yt-dlp` 37MB (P3-15a 이동 후 잔여) | **삭제** |

[선행 조건] **P3-15가 먼저다.** yt-dlp가 `bin/yt-dlp` → `yt-dlp/yt-dlp`로
옮겨야 하고, 플러그인은 그 아래 `yt-dlp-plugins/`에 들어간다
(`yt_dlp/plugins.py`의 `get_executable_path()` + `yt-dlp-plugins` 경로).
이 순서를 뒤집으면 폴더 구조를 두 번 다시 세운다.

- [x] `resolver.py`의 yt-dlp `install_rel_path` (`bin/` → `yt-dlp/`) — **P3-15a에서 선행 완료** (`d51298a`)
- [ ] `resolver.py`의 나머지 3개 수정 (ffmpeg `bin/` 평탄화, bgutil → `bgutil/`)
- [ ] `component_intact`의 `_ROOT_MARKER`/`_COMPONENT_INTEGRITY` 갱신
- [ ] 1회성 마이그레이션 (옛 위치 → 새 위치, `migrate_legacy_state` 패턴)
      — **yt-dlp는 `is_stale`의 registry 대조로 자동 재수급된다** (`d51298a`)
      - 실측 2026-09-29: 앱 기동 시 `yt-dlp/yt-dlp`로 재수급·실행 확인 (`2026.08.19`)
      - ⚠️ **옛 `bin/yt-dlp` 37MB가 남아 있다** — 아래 "쓰레기 삭제"와 함께 정리
- [ ] 계약 테스트 — 4개 컴포넌트 모두 폴더명이 컴포넌트명 == 파일명
- [ ] 감시 대상은 `~/.chzzktube/`(Windows `%LOCALAPPDATA%\ChzzkTube`) **단일 루트** — 이미 성립

## P3-12 — CI 락파일 강제

`uv.lock`은 커밋돼 있지만 CI가 `uv sync --group dev`로 **락파일을 갱신하며** 설치한다.
락파일이 있어도 SSOT가 아니다. pyproject이 바뀌면 CI 결과가 조용히 달라진다.

- [ ] `uv sync --frozen --group dev` (3개 job 전부)
- [ ] `--frozen`이 `uv.lock`과 `pyproject.toml` 불일치를 CI에서 실패시킬 것
- [ ] 근거: 보안 체크리스트 "One authoritative lockfile committed; CI uses that
      manager's frozen/immutable install" — 앞부분만 현재 충족

## P3-13 — `PYTHON_PKG` / `.pylib` 죽은 분기 정리

v3.11.0에서 yt-dlp를 `.pylib` whl 경로에서 **바이너리로 전환**했다. 그런데:

- `resolver.ComponentType.PYTHON_PKG`가 남아 있음 (설치기는 `binary`와 동일 취급)
- `executor.py:591`에 `whl` 해제 분기가 남아 있음
- `pylib_bootstrap.bootstrap()`은 디렉터리가 비면 즉시 `return ""` — 사실상 죽음
- `committer._refresh_overlay()` / `planner.py:63`은 여전히 이 경로를 참조

죽은 분기를 **죽은 채 두면** 다음 사람이 "whl 경로를 지원하네" 오독한다.

- [ ] `ComponentType.PYTHON_PKG` 제거 또는 명시적 deprecated 처리
- [ ] `executor`의 `whl` 분기 제거
- [ ] `pylib_bootstrap` · `.pylib` 참조 전체 제거
- [ ] 계약 테스트 — 죽은 분기 0건 (`PYTHON_PKG`·`whl`·`_pylib_root`)

## P3-14 — bgutil 1.3.2 → 2.0.0 (보안)

```
RCE (GHSA-qpv9-8xfj-xx9m) — 0.0.0.0 바인딩 서버
→ 2.0.0에서 localhost 바인딩으로 수정
```

- [ ] 2.0.0으로 상향 + `0.0.0.0` 바인딩 금지 확인
- [ ] 근거: 2.0.0 릴리스 노트. 로컬 네트워크 장치 MITM으로 임의 코드 실행 가능
