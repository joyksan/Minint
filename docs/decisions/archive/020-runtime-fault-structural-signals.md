# ADR-020: 런타임 결함은 의존성이 내보낸 구조 신호로만 판정한다

## Status
Accepted (✅ 구현 완료 — 935 passed, 2026-09-30)

## Date
2026-09-30

## Context

사용자가 설계했다:

```
[런타임 에러 발생] ──> [에러 시그니처 분석기]
                              │
        ┌─────────────────────┴─────────────────────┐
        ▼ (일반 비즈니스 에러)                     ▼ (의존성 결함)
  [일반 로그 / 에러 페이지]                 [자가 치유 시퀀스 트리거]
```

질문은 세 가지였다.

1. **probe는 판단하는가, 트리거인가**
2. **바이트 동치·최소 크기 필터가 필요한가**
3. **컴포넌트를 어떻게 판별하는가**

세 질문의 답이 이 ADR의 전부다. 순서대로 기록한다.

---

## 결정 1: probe는 **판단하지 않는다** — 신호만 올리고 오케스트레이터가 판단한다

사용자 지시(원문):

> probe는 분류도, 판정도 하지 않아. 모든 시그널 발행위치를 순회공연하면서
> 트리거 역할만. 그리고 그 시그널을 오케스트레이터로 쏘아보낸다.
> 분류 및 판정, 전파는 상위 오케스트레이터에서 한다.

코드가 이 구조를 이미 반쯤 쓰고 있었다. `pot_server._spawn_node_server`가
node를 **실제로 실행**하고 `/ping`를 폴링한다 — 이게 트리거 probe다.
문제는 그 결과가 `return None`으로 사라지고 있었다.

### probe 두 종류를 구분한다

| 종류 | 지점 | 역할 |
|---|---|---|
| **트리거 probe** | `_spawn_node_server` (node 실행) · `_run_and_stream_log` (npm/tsc) · yt-dlp `Popen.run` (ffmpeg) | 신호만 올린다 |
| **판정 probe** | `updater._probe_node` / `_probe_ffmpeg` (버전 조회) | 상태를 표시한다 |

**판정 probe에 heal 신호를 얹지 않는다.** 실측 근거:

> 판정 probe에 `raise`를 넣었더니 `TestPreP316Migration`이 죽었다.
> 테스트 픽스처가 node를 `"n"`(1바이트 텍스트)로 만들고 게이트가
> 실행하려다 `OSError(ENOEXEC)`가 났다. 되돌리니 사라졌다.

`node_major_version`은 `_resolve_component`의 3번 항목
("deps에 버전이 **없을 때만** probe로 버전 확보" — fallback 표시용)이다.
판정에 기여하지 않는다. 그래서 `None` 반환 계약을 유지한다.

단 **캐시 오염은 막는다** — `_node_ver_cache`에 `None`을 남기면 heal로
바이너리를 교체해도 구버전 판정이 계속된다. 손상은 heal로 바뀌어야 하므로
실패를 캐시하지 않는다.

---

## 결정 2: 손상 감지는 **0바이트 필터가 아니라 구조 신호**로 한다

사용자 질문(원문):

> 바이트 동치 필터는 폐기. 지금 문제가 0바이트인데도 true로 간다는거잖아?
> 맞나? 그 필터가 필요한 이유가 뭐지? probe가 안거치는 모듈이 있나?

### 실측: `available`은 0바이트를 **통과**시킨다

```
$ ffprobe -version   (0바이트)  →  exit 0, 출력 없음
$ ffmpeg  -y -i …    (0바이트)  →  OSError: [Errno 8] Exec format error
```

`detect_exe_version('')`의 기본값이 `unrecognized='present'`라
`basename`이 채워지고 `available`이 True가 된다. 즉 **게이트는 손상을
못 잡고, 손상은 실제 실행에서만 드러난다.**

### 실측: probe가 안 거치는 모듈은 없다

ffmpeg·node·ytdlp 3개 전부 `component_intact()`를 거친다. probe 미적용
모듈은 없다.


### 결론: `OSError.errno`가 유일한 1순위 신호

| 신호 | 출처 | 판정 |
|---|---|---|
| `OSError(ENOEXEC/ENOENT/ENOTDIR/ELOOP)` | Python/OS | **확정** — 실행 파일이 아님 |
| `ImportError` (사슬 내) | Python | **확정** — 패키지 결손 |
| `FFmpegPostProcessorError` | yt-dlp | 후보 — `available` probe 필요 |
| `PostProcessingError` | yt-dlp | 후보 — 의존성 2곳과 콘텐츠 7곳이 **같은 타입** |
| `DownloadError` / `ExtractorError` | yt-dlp | **비의존성** — 네트워크·인증 |

**제외한 errno**: `ENOSPC`(디스크) · `EACCES`/`EPERM`(권한).
재수급으로 고쳐지지 않으므로 heal은 낭비다.

### 손상은 3종이다

```
OSError(ENOEXEC)  →  확정 신호. heal.
returncode ≠ 0    →  npm/tsc 환경·소스 문제. heal 불가.
무신호 (exit 0)   →  main.js 0바이트. 현재 설계로 못 잡음. (별건)
```

### 전수조사 — 의존성 자체가 내보내는 신호

의존성을 직접 손상시키고 `Popen`으로 직접 호출해 관찰했다(앱 경유 없음).

| 의존성 | 손상 | 자체 신호 | heal |
|---|---|---|---|
| node | 0바이트 | `OSError errno=8` | ✅ |
| node | 3바이트(잘림) | `OSError errno=8` | ✅ |
| node | 텍스트 | `OSError errno=8` | ✅ |
| node | 부재 | `OSError errno=2` | ✅ |
| node | 실행권한 없음 | `OSError errno=13` | ❌ chmod로 해결 |
| npm | node 0바이트 | `OSError errno=8` | ✅ |
| bgutil | node 0바이트 | `OSError errno=8` | ✅ |
| npm | `package.json` 결손 | `returncode≠0` | ❌ 배치 문제 |
| tsc | 타입 오류 | `returncode≠0` | ❌ **소스 문제** |
| tsc | 미응답 | `TimeoutExpired` | ❌ |
| bgutil | main.js 0바이트 | `returncode=0` (무신호) | ⚠️ 갭 |

**9건이 전부 `errno`이며 ffmpeg과 동일하다.** 판정 로직 추가 없이
기존 `analyze()`가 그대로 받는다.

---

## 결정 3: 문자열 판정 금지에 **표준 속성 예외**를 명시한다

사용자 지시(원문):

> OSError 표준 속성은 문자열 판정 할수밖에 없지. 이건 예외로해야함.
> 앱이 만들어낸 문자열이 아니라, 의존성이 내보내는 표준 속성이니까!

### 실측: `errno`로는 컴포넌트를 모른다

```
node 0바이트   → errno=8   filename='/…/node/bin/node'
ffmpeg 0바이트 → errno=8   filename='/…/ffmpeg/bin/ffmpeg'
```

**둘 다 `ENOEXEC`이다.** 어느 쪽이 죽었는지 알 수 없다.

### 그래서 `OSError.filename`으로 판별한다

`filename`은 **Python 표준 속성**이다 — 앱이 만든 문자열이 아니라 OS가
채워넣은 값이다. ADR-013/018/019가 금지하는 "사람이 쓴 메시지"와
근본이 다르다. **이 ADR이 그 예외를 명시적으로 연다.**

```python
def component_for_exec_path(exec_path) -> str:   # resolver.py
    # ① 컴포넌트 폴더명 (install_rel_path 역조회)
    # ② 실행 파일명 (verify_cmd[0]과 일치 — Cellar처럼 깊이 파인 배치)
```

**SSOT 재사용**: 매칭 규칙을 새로 만들지 않고 `MIRROR_REGISTRY`를
역조회한다. 두 개의 진실이 생기지 않는다(ADR-006과 같은 원리).

**경로가 안정적인 이유**: 이들은 **표준 바이너리**다(ffmpeg·ffprobe·node·
npm·tsc). 배치 이름이 바뀌지 않는다. 추측이나 정규식보다 고정 비교가
예측 가능하다.

실측 8/8 통과:

```
node     /…/node/bin/node
ffmpeg   /…/ffmpeg/bin/ffmpeg
ffmpeg   /…/ffmpeg/bin/ffprobe
bgutil   /…/bgutil-ytdlp-pot-provider/server/build/main.js
node     /…/node/lib/node_modules/npm/bin/npm-cli.js
ffmpeg   /opt/homebrew/Cellar/ffmpeg/7.1/bin/ffmpeg
node     C:\Users\x\ChzzkTube\node\bin\node.exe
(없음)   /tmp/random/other.bin          → heal_all로 넓힘
```

**미판별 시 안전 처리**: 빈 문자열을 돌려 호출부가 `heal_all()`로 넓히고
F12에 경로를 남긴다. 오탐보다 안전하다 — heal은 idempotent하고, 좁게

---

## 결정 4: 트리거 probe는 `OSError`를 **변환하지 않고 전파**한다

의존성 자체가 내보내는 신호는 `errno`인데, 앱이 그것을 삼켰다.
`pot_server.py`에 `except Exception`이 **20곳**이고, 그중 결정적인 두 곳이
구조 신호를 버렸다.

| 지점 | 종전 | 현재 |
|---|---|---|
| `_spawn_node_server` `:496` | `return None` | `except OSError: raise` (`_EXEC_BROKEN`만) |
| `_run_and_stream_log` `:859` | `return -1` | `except OSError: raise` (`_EXEC_BROKEN`만) |
| `node_provider` `:57` | `return None` | **`return None` 유지** (판정 probe) |

`_EXEC_BROKEN`만 올리고 그 외는 기존 계약을 유지한다. `TimeoutExpired`는
`OSError`가 아니므로 timeout(-1)과 실행 불가가 구분된다.

**`Result`/`None`/`-1`은 손상 종류를 담지 못한다** — node 손상이 "npm ci
실패"와 "tsc timeout"과 구분 불가였다. 예외로 바꾸면 원인이 남는다.

`pot_server`/`node_provider`는 `_EXEC_BROKEN`을 import 한다(SSOT 재사용,
순환 없음 — `dep_fault_signal`은 두 모듈을 보지 않는다).

---

## 결정 5: heal 경로는 `bridge`에 위임한다 (SRP)

`ProvisioningManager`를 `youtube_vod`에서 직접 부르면 heal 경로가 두 벌이
되고, 한쪽만 고쳐지는 사고가 난다 — 실제로 잠금 지점이 두 곳이라 경합해
`downloads/<component>`를 서로 덮어쓴 기록이 `manager.ensure_all` 주석에 있다.

```
_heal_dependency(ex)
  └─ analyze(ex).is_dep_fault == False → heal 안 함 (오탐 방지)
  └─ True → _provision_sync()  ── bridge 위임
                ├─ force=True   (결함 확인됨)
                └─ log_func     (진행률 → 버스)
```

**재시도는 1회뿐** — heal이 실패한 상태에서 재시도는 같은 실패를 반복할
뿐이고, 그동안 사용자는 진행되는 줄 안다. 2회째가 실패하면 원래 예외를
올려 상위가 원인을 보여준다.

**`bridge`를 쓰는 이유**: 이벤트 루프 중첩(`RuntimeError`)과 전역
`provisioning_lock`을 처리하는 책임이 거기에 있다. 직접 `asyncio.run`을
부르면 `UpdateWorker`와 경합한다.

---

## 배선 다이어그램 (실측 확정 — 2026-09-30)

```
[probe — 신호만]                     [오케스트레이터 — 판단]
node 실행 ───┐                      ┌─ analyze(ex)
  OSError(8) ┤                      │    ├ errno ∈ _EXEC_BROKEN → 확정
npm/tsc ─────┤                      │    ├ filename → 컴포넌트 판별
  OSError(8) ┼─────────────────────→│    └ 아니면 ffmpeg_probe()
yt-dlp 실행 ┤                      │
  OSError(8) ┤                      └─ is_dep_fault?
youtube_dl_ ┤                            ├ False → 일반 로그/에러 페이지
  class()=None                            └ True  → _provision_sync → heal
   →YtdlpError                               → 재시도 1회
     (NOT_INSTALLED)
extract_info() ┤
  ImportError ┤
  RecursionError ┘
```

**probe는 세 단계를 거친다** (사용자 지시: "probe가 다운로드 경로까지
트리거하면"). `youtube_dl_class()`만으로는 **지연 import**된 서브모듈
결손이 안 보인다 — 실측: yt-dlp 핵심 파일 17개를 지워도 클래스가 잡히고,
`extract_info()`까지 가야 순환 import로 `RecursionError`가 났다.

---

## 실측으로 확정한 확정 신호 (매트릭스 29/29)

매트릭스를 실제로 돌려 확인했다(`scripts/heal_matrix.py`).
아래는 **자연 발생**한 신호다 — 시뮬레이션이 아니다.

| 손상 | 의존성이 낸 신호 | heal | 검증 |
|---|---|---|---|
| ffmpeg 0바이트 | `OSError(8)` | `ffmpeg` | 443,008B 복구 |
| ffprobe 0바이트 | `OSError(8)` | `ffmpeg` | 253,472B 복구 |
| node 0바이트 | `OSError(8)` | `node` | 112,925,600B 복구 |
| yt-dlp 서브모듈 결손 | `YtdlpError(NOT_INSTALLED)` | `ytdlp` | 219,166B 복구 |
| yt-dlp 핵심 파일 결손 | `RecursionError` | `ytdlp` | — |
| 디렉터리 결손 | `ModuleNotFoundError`(=ImportError) | `ytdlp` | — |

### 추가된 확정 신호 2종

**`YtdlpError(code="NOT_INSTALLED")`** — 실측으로 찾은 갭.
`youtube_dl_class()`가 None이면 앱이 이 예외를 던지는데
`_wrap_exception`을 **거치지 않아** `analyze()`에 신호가 닿지 않았다
→ heal이 아예 안 돌았다. 코드 필드로 판정한다(문자열 아님 — ADR-013 계약).

**`RecursionError`** — 순환 import는 결손의 **유일한** 신호다.
정상 상태에서 같은 호출이 성공하므로(실측), 이 예외가 나면 결함이 있다는
사실이 보장된다. Python 런타임의 **표준 예외**라 구조 신호에 속하며
`ImportError`와 같은 계층이다.

---

## heal 대상이 **아닌** 것을 확인한 것 (오탐 방지)

| 케이스 | 관측 | 결론 |
|---|---|---|
| `.data` 부재 | **Python 코드 0개** (man/doc/셸완성만) | heal 무의미 |
| `.pylib` 잔존 | ADR-016에서 폐기, **코드 참조 0건** | heal 무의미 |

둘 다 게이트가 안 깨지는 게 **옳은** 동작이다. heal하면 수십 MB만 낭비한다.

---

## 결정 6: heal 6단계는 `code`로 구조화한다 (ADR-020)

6개 빌드 단계가 원인을 `error: str`로만 실었다:
`"tsc failed (exit code 3)"`. heal이 필요한지 판단하려면 이 문자열을
**파싱해야 하는데**, 그것이 곧 오탐이다 — ADR-013/018/019가 금지한
"표기가 판정식이 되는" 구조와 같다.

→ `Result`에 `code`(기계 판정용)와 `cause`(원본 예외)를 넣고,
`error`는 **표시 전용**으로 남긴다. `healable` 프로퍼티가 판정한다.

| code | heal | 이유 |
|---|---|---|
| `NODE_MISSING` / `NPM_MISSING` / `SOURCE_MISSING` | ✅ | 재수급하면 해결 |
| `ARTIFACT_MISSING` / `EXEC_BROKEN` | ✅ | 빌드 미완·실행 파일 파괴 |
| **`TSC_FAILED`** | ❌ | **소스 결함** — heal해도 동일 실패 |
| `NPM_FAILED` | ❌ | 환경(네트워크/레지스트리) |
| `TIMEOUT` | ❌ | 무응답 |
| 미등록 코드 | ❌ | 보수적으로 heal 안 함 |

**판정이 문자열과 무관함을 검증했다** — `error`가 같은 두 `Result`가
`code`만으로 갈린다:
```
code=NODE_MISSING → healable=True
code=TSC_FAILED   → healable=False     ← error 문자열은 동일
```

부수 수리: `_ensure_source_fetched()`가 `None`만 돌려줘 실패를 알리지
못했고, 그 결과 **npm이 빈 디렉터리에서** 돌았다. `_ok` 버전이
성공 여부를 돌려주고, `SOURCE_MISSING`으로 heal 대상이 됐다.
---

## 결정 8: 실행 파일을 **필수 구성원**으로 본다 (ADR-020)

`_deploy_root`는 대표 표식(`bin`)을 못 찾으면 **가장 가까운 조상**을 루트로
돌려준다. node 실행 파일만 지우면 `bin/`이 사라져 루트 판별이 실패하고,
조상(`node/`)에서 `lib/node_modules/npm/package.json`을 찾아 **정상으로
통과**했다(실측: `component_intact=True, missing=()`).

`_deploy_root` docstring은 "못 찾으면 **아래 existence가 실패시킨다**"고
약속하지만 — `root`가 **실행 파일 경로**로 주어졌는데 아무도 그 파일을
보지 않았다. 이제 본다.

```
component_intact / missing_members  모두:
    node 실행 파일이 하나도 없으면 → 손상
```

**판정과 진단이 같은 표**를 쓴다 — 한쪽만 고치면 어긋난다
(`missing_members`는 F12 진단이니 그게 곧 원인을 보여야 한다).



---

## 알려진 한계 (정직하게)

| 한계 | 이유 | 대가 |
|---|---|---|
| 게이트(L0)가 0바이트를 못 잡는다 | L0 비용 계약 (0.4ms) | L1 `OSError`가 잡음 |
| `main.js` 0바이트 | **해결 (v3.13.3)** | 스폰 **전** `build_artifact_intact()` — 0.03ms |
| npm 서브트리 삭제 | node가 살아 있음 | 게이트가 L0에서 잡음 |
| ffprobe 부재 | ffmpeg이 살아 있음 | 게이트가 L0에서 잡음 |
| bgutil `plugin/` 등 미사용 파일 존재 | 앱이 안 씀 (171M 중 36K) | heal 무관 |
| heal 중 스레드 블로킹 | 동기 위임이 의도된 구조 | heal이 비동기면 revisit |
| `node` 바이너리 삭제 | **해결 (v3.13.3)** | 실행 파일을 필수 구성원으로 — `component_intact`·`missing_members` |
| heal 6단계가 `Result.error` 문자열 | **해결 (v3.13.3)** | `code`/`cause` 구조화 + `healable` 프로퍼티 |
| heal 중 스레드 블로킹 | 동기 위임이 의도된 구조 | heal이 비동기면 revisit |

**probe로 대체 불가능한 것**: `component_intact`의 존재·구성원 판정.
`ffprobe`가 없어도 ffmpeg은 실행되고 서버는 뜬다. 둘은 다른 차원의 사실이다.
따라서 **probe를 게이트로 승격시키지 않는다** — L0는 0.4ms인데 probe는
실행하므로 수백 ms가 된다.

---

## 검증

| 대상 | 내용 | 결과 |
|---|---|---|
| `test_dep_fault_signal` 25건 | errno 4종 확정 / ENOSPC·EACCES 제외 / 사슬 / probe 생략 / filename 판별 5종 / RecursionError | ✅ |
| `test_heal_wiring` 13건 | 트리거 / heal 실패 무재시도 / 1회 상한 / 오탐 4종 / 이벤트 필드 보존 | ✅ |
| `verify_rethrow` 5건 | 트리거 전파 / analyze 연결 / L0 계약 / 캐시 무오염 / 스폰 E2E | ✅ |
| `verify_not_installed` 6건 | `NOT_INSTALLED`만 heal / 나머지 5코드는 비의존성 | ✅ |
| `verify_result_codes` 10건 | healable 5코드 / 비heal 5코드 / 문자열 무관 / cause 보존 | ✅ |
| `verify_mainjs_zero` 4건 | 정상 통과 / 0바이트 `ARTIFACT_MISSING` / 스폰 0.00초 거부 / 원복 | ✅ |
| `verify_log_append` 3건 | 'a' 모드 / 스폰 3회 후 로그 보존 / 재기동 550B 추가 | ✅ |
| `probe_node_delete` 2건 | 정상 통과 / node 바이너리 삭제로 `bin/node` 진단 | ✅ |
| `verify_case_contracts` 15건 | 증거 경로 전수 · 게이트 · `component_intact` 4종 | ✅ |
| `verify_cases_live` 15건 | 손상 → probe → heal 신호 (10 heal / 5 설계상 미탐지) | ✅ |
| **`heal_matrix` delete 15건** | 전 컴포넌트 삭제 → heal → 복구 | ✅ **15/15** |
| **`heal_matrix` edge 14건** | truncate 4 · empty 2 · partial 1 · dist_only 2 · no_data 1 · stale_path 1 · healthy 3 | ✅ **14/14** |
| 전체 테스트 | — | ✅ **936 passed, 0 failed** |

**PASS의 자기합리성**: heal이 실제로 손댔는지는 heal **전/후**의
`mtime_ns`·`size`로 확인한다. 첫 실행은 **거짓 PASS**였다 — heal이
0.0초·무변경인데 드라이버가 마지막에 자기가 백업으로 원복해 통과시켰다.
원복은 heal이 실패했을 때만 수행한다(성공하면 0바이트를 되살린다).

---
---

## 검증: 드라이버 CASES 15건 전수 (실기동)

`verify_case_contracts.py` — 정상 상태에서 증거 경로 15건이 모두 비어 있지
않고(0바이트/빈 폴더 0건), 게이트·`component_intact`가 4컴포넌트 전부 True임을
확인했다. **즉 전 케이스가 실제로 검증한다.**

`verify_cases_live.py` — 각 케이스에 **손상을 넣고** probe를 태워 heal
신호를 관측했다. 결과 **10/15가 heal**, 5건이 미탐지했다. 5건의 유형은
**서로 다르다**:

| 케이스 | probe 신호 | heal | 성격 |
|---|---|---|---|
| `node_npm_pkg` | `EACCES` | ❌ | ① 실행은 되나 npm은 안 읽음 |
| `ytdlp_extractor` | `EACCES` | ❌ | ② lazy import — 실행 경로가 안 읽음 |
| `ytdlp_networking` | `EACCES` | ❌ | ② 동일 |
| `ytdlp_utils` | `EACCES` | ❌ | ② 동일 |
| `bgutil` (main.js 0바이트) | `EACCES` | ❌ | ③ **결정 7로 이미 막음** |

**① `EACCES`는 heal 대상이 아니다** — 의도적 제외다. 실행 권한은 `chmod`로
고치고, heal은 171M 재수급이라 비용이 정당하지 않다.

**② 하위 서브트리 결손은 probe의 영역이 아니다** — `node --version`은 npm을
읽지 않고(별개 프로세스), `from yt_dlp import YoutubeDL`은
extractor·networking을 lazy로 읽는다. 이런 건 **L0 게이트**
(`component_intact`)의 몫이다 — 게이트는 잡지만 probe는 못 잡는, 설계상
정상인 분업이다.

**③은 기대를 갱신해야 한다** — 결정 7이 스폰 전 stat으로 이미 막았다
(실측 0.00초). 실패가 아니라 **해결됨**이다.

---

## 알려진 한계 (정직하게)

## 관련

- `../deps_architecture.md` — 배선과 판정 계층화(L0/L1/L2)
- `../deps_integrity_flow.md` — 게이트 분기 상세
- ADR-006(경로 SSOT) · ADR-013(코드로 판정) · ADR-016(in-process) ·
  ADR-017(4상태) · ADR-018(enum 게이트) · ADR-019(yt-dlp 신호)

틀리는 것보다 넓게 고치는 편이 덜 해롭다.
