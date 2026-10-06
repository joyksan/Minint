# 의존성 배선 아키텍처 — 앱 ↔ yt-dlp / ffmpeg / pot server

> **목적**: "누가 무엇을 판단하고, 누가 무엇을 실행하며, 판단이 어떻게 전달되는가"를
> 하나의 그림으로 고정한다.
>
> **이 문서가 다루는 것**: 배선(wiring)과 **판정 계층화**.
> 플로우(분기) 상세는 `deps_integrity_flow.md`가 다룬다. 둘은 **겹치지 않는다** —
> 이 문서는 "어느 계층이 무슨 답을 냐는가", 저 문서는 "그 답을 어떻게 분기하는가".
>
> **관련**: ADR-006(경로 SSOT) · ADR-016(in-process) · ADR-017(4상태) ·
> ADR-018(enum 게이트) · ADR-020(런타임 결함 분석기) ·
> v4.0.0 dependency manifest clean break (구현 예정)

---

## 1. 한 장 요약

```text
┌──────────────────────────────────────────────────────────────────┐
│ 앱 (minint.ui / pipeline / control)                            │
│  · 배선을 **호출**한다. 판정하지 않는다.                           │
└───────────────┬──────────────────────────────┬───────────────────┘
                │                              │
      ┌─────────▼─────────┐          ┌─────────▼─────────┐
      │ 기동 시 판정         │          │ 런타임 예외 판정      │
      │ (수급이 필요할 때만)   │          │ (다운로드 중)        │
      └─────────┬─────────┘          └─────────┬─────────┘
                │                              │
      ┌─────────▼──────────────────────────────▼─────────┐
      │  판정 계층 (답만 낸다)                                │
      │   HealthAuditor  디스크 사실 수집                    │
      │   StartupStateResolver  5상태(State) · 3값 Gate 정책  │
      │   dep_fault_signal.analyze()  예외 → 결함 여부        │
      └─────────┬──────────────────────────────────────────┘
                │
      ┌─────────▼──────────────────────────────────────────┐
      │ 실행 계층 (안다·고친다)                              │
      │   DependencyOrchestrator → Provisioner/ManifestRepo │
      │   POTProvisioner → npm ci/tsc (fingerprint 변경 시) │
      │   POTManager → 서버 process lifecycle               │
      └─────────┬──────────────────────────────────────────┘
                │
      ┌─────────▼──────────────────────────────────────────┐
      │ 수급 대상 (모두 컴포넌트 폴더, 깊이 동일)             │
      │   yt-dlp/  ffmpeg/  node/  bgutil-ytdlp-pot-provider/│
      └────────────────────────────────────────────────────┘
```

**핵심 원칙 — 계층은 세 개뿐이고, 위에서 아래로만 흐른다.**

| 계층 | 답하는 질문 | 절대 하지 않는 것 |
|---|---|---|
| **판정** | "지금 어떤 상태인가" | 파일을 고치지 않는다 |
| **실행** | "어떻게 고치는가" | 상태를 판정하지 않는다 |
| **호출** | "언제 부르는가" | 직접 해석·수급하지 않는다 |

---

## 2. 판정 계층화 — 세 개의 서로 다른 질문

세 판정은 **질문이 다르다**. 그래서 합치지 않고 계층으로 나눴다.
(한 함수로 합치면 ADR-017 실측 재현: "설치됨"이 "구버전"과 "손상"이 뭉개진다.)

### L0 — 기동 감사 및 게이트 (v4.0.0)

```
HealthAuditor        디스크 존재·크기·플랫폼 형식 + 구성원 무결성 위임 (ADR-027)
StartupStateResolver  FIRST_RUN → UPDATE → DAMAGE → READY (+ FAILED_LOCK) — State 5값 (verdict.py:60-68)
verdict.Gate         OK/REBUILD/BLOCK 3값 enum — 문자열 금지 (ADR-018, verdict.py:94-96)
manifest.json        의존성 상태 SSOT
```

- **비용 계약**: subprocess 0회, 무거운 import 0회.
- `HealthAuditor`는 상태 의미나 복구를 결정하지 않는다. 그 책임은
  `StartupStateResolver`와 `DependencyOrchestrator`에 있다.
- **비용을 지불하지 않는 방법**: `is_file()`은 0바이트를 True로 본다(실측).
  그래서 게이트는 **"쓸 수 있는가"**만 답하고, **"내용이 온전한가"**는
  heal 시점의 `Verifier`에 미룬다. 이 분리가 L0 계약을 지켜준다.

### L1 — 런타임 결함 (예외 발생 시, 0ms ~ 261ms)

```
dep_fault_signal.analyze(ex) → DepSignal(is_dep_fault, component, evidence)
```

- **입력은 예외 객체**다. 메시지 문자열이 아니다.
- **비용 지점은 하나뿐**: 결함 후보가 있을 때만 `ffmpeg_probe()`
  (261ms). 확정 신호는 probe 없이 끝난다.
- **확정 신호 = 구조 신호** (ADR-020):

| 신호 | 출처 | 판정 |
|---|---|---|
| `OSError(ENOEXEC/ENOENT/ENOTDIR/ELOOP)` | Python/OS | **확정** — 실행 파일이 아님 |
| `ImportError` (사슬 내) | Python | **확정** — 패키지 결손 |
| `FFmpegPostProcessorError` | yt-dlp | 후보 — `available` probe 필요 |
| `PostProcessingError` | yt-dlp | 후보 — 의존성 2곳과 콘텐츠 7곳이 **같은 타입** |
| `DownloadError` / `ExtractorError` | yt-dlp | **비의존성** — 네트워크·인증 |

- **제외한 errno**: `ENOSPC`(디스크) · `EACCES`/`EPERM`(권한).
  재수급으로 고쳐지지 않으므로 heal은 낭비다.

### L2 — 수급 직후 검증 (1회, ~190ms)

```
Verifier.verify_binary()      실행 테스트 + 버전 추출
Verifier.verify_python_pkg()  whl 해제 확인 + 버전
Verifier.verify_bgutil()      빌드 산출물 확인
```

- **여기서만 해시·실행을 한다.** 기동마다 하면 190ms+.
- 판정과 대상이 다르다 — 하나가 다른 것을 대체하지 않는다.

---

## 3. 배선 — 컴포넌트별

### 3.1 yt-dlp (in-process 패키지)

```
main.py
  └─ ytdlp_inprocess.bootstrap()      sys.path 선두에 컴포넌트 폴더
                                        (없으면 조용히 — "미설치"와 "설치 실패" 구분)

ytdlp_inprocess  ← **유일한 import 지점** (ADR-016)
  ├─ youtube_dl_class()              판정 = 실행 (같은 whl)
  ├─ package_entry()                 manifest 경로 제공
  ├─ download_error_class()          DownloadError 클래스 반환형
  └─ ffmpeg_availability()           ffmpeg/ffprobe 해석을 yt-dlp에 위임

runner_service (minint/infra/ytdlp/runner_service.py)  실행 경계 — in-process 우선 (A형 분석 / B형 다운로드)
  └─ _wrap_exception() (:314)
       ├─ classify(stderr) (:122)            ← 사람이 읽을 분류 (로그·UI용)
       └─ dep_fault_signal.analyze(ex) (:311) ← heal 판단의 유일한 근거
            → YtdlpError(str(ex), code=..., origin=ex, dep_fault=sig)
```

**단일 출처 계약**: 앱 코드는 `import yt_dlp`를 하지 않는다.

**3중 중복 금지**: 같은 `DownloadError`가 세 갈래에서 나올 수 있다
(`except DownloadError` / `except Exception` / `str(e)`). 문자열은
**표시만**, 판단은 `DepSignal`만 쓴다.

**탐지 실패가 해보다 낫다**: heal이 idempotent하고, heal하지 못한 앱은
계속 죽는다. 그래서 후보 신호는 관측으로 덮고, 확정 신호만 단독으로 믿는다.

### 3.2 ffmpeg / ffprobe

```
components.ffmpeg_exe()      해석기 — 경로가 아니라 "어디에 있어야 하는가"
manifest._SIBLING_PACKAGE    정합성 — ffmpeg + ffprobe 둘 다 (한 패키지)
updater.verify_deps_integrity()  게이트 — 해석기 + component_intact
```

- **경로 SSOT** (ADR-006): `bin/` 하드코딩 금지. Homebrew bottle의
  Cellar 깊이까지 `os.walk`로 찾으므로, 판정 기준도 **구성원 관계**로
  맞춰야 한다(`_SIBLING_PACKAGE` + `_COMPONENT_INTEGRITY`).
- **역전 방지**: resolver는 찾는데 판정은 실패하는 상태가 생긴다.
  두 기준이 어긋나지 않는지 `_deploy_root()`가 대표 표식으로 맞춘다.
- **probe 미적용 모듈은 없다**: ffmpeg·node·ytdlp 3개 전부
  `component_intact()`를 거친다. 그래서 게이트는 이 한 표만 보면 된다.

### 3.3 pot server (bgutil) — 2단계 구조

```
단계 1  source:  bridge provision_component_sync → bgutil-ytdlp-pot-provider/  (소스 수급만)
단계 2  build:   prewarm POTProvisioner.ensure() (infra/provisioning/pot_provisioner.py)
                 └─ npm ci + tsc  →  server/build/main.js
```

**왜 2단계인가 (실측)**: 1단계만 성공하면 `success=True`인데
`server/build/main.js`가 없다. heal 단독으로는 2단계가 자동 실행되지 않는다.
그래서 `heal_matrix`와 `youtube_vod` 모두 2단계를 명시적으로 잇는다.

---

## 4. 런타임 heal 배선 (ADR-020)

```
yt-dlp 실행
  └─ OSError(ENOEXEC)                    ← 0바이트 ffmpeg의 유일한 신호
     └─ DownloadError(exc_info=원본)     ← yt-dlp이 구조적으로 보존
        └─ runner_service._wrap_exception
           └─ YtdlpError(dep_fault=sig — dep_fault_signal.analyze 결과)
              └─ youtube_vod._try_download
                 └─ _heal_dependency(ex)
                    ├─ analyze(ex).is_dep_fault == False → heal 안 함
                    └─ True → _provision_sync()  ── bridge 위임
                                  ├─ force=True   (결함 확인됨)
                                  └─ log_func     (진행률 → 버스)
                    └─ 재시도 **1회만**
```

### 왜 `OSError`가 유일한 확정 신호인가 (실측)

```
$ ffprobe -version   (0바이트)  →  exit 0, 출력 없음
$ ffmpeg  -y -i …    (0바이트)  →  OSError: [Errno 8] Exec format error
```

`available`은 0바이트를 **True로 통과**시킨다 —
`detect_exe_version('')`의 `unrecognized='present'`(default) 때문이다.
게이트는 손상을 못 잡고, 손상은 **실제 실행에서만** 드러난다.

`subprocess.Popen`은 이 예외를 `FFmpegPostProcessorError`로
**변환하지 않는다** (dep_fault_signal.py:84). 그래서 `OSError`는
유일하게 손상에 특화된 구조 신호다.

### 오탐 방지 (heal은 수십 MB를 다시 받는다)

| 메시지/신호 | heal |
|---|---|
| `"이 영상에 ffmpeg 워터마크가 있다"` | ❌ 타입이 Business |
| `"Video unavailable for legal reasons"` | ❌ |
| `OSError(ENOSPC)` | ❌ 재수급으로 안 고쳐짐 |
| `OSError(ENOEXEC)` | ✅ |

**문자열은 읽지 않는다.** `analyze()`는 예외 타입·errno·사슬만 본다.

### 재시도가 1회뿐인 이유

heal이 실패한 상태에서 재시도는 같은 실패를 반복할 뿐이다. 그동안
사용자는 다운로드가 진행되는 줄 알고 기다린다. 2회째가 실패하면
원래 예외를 그대로 올려 상위(안내/스킵)가 원인을 보여준다.

### 큐는 왜 멈추는가

다운로드 스레드가 heal을 동기 호출하므로 heal 동안 그 스레드는
블록된다. 큐는 "이 영상이 실패했다"만 알고 heal을 모른다 — 그래서
별도 정지 플래그가 불필요하다. heal이 비동기로 바뀌면 revisit한다.

---

## 5. 이벤트 배선 — HANDOVER §5-21 단일 경로

```
ProvisioningManager
  └─ log_func(LogEvent, **kw)
       └─ _provision_log_func()   ← youtube_vod
            └─ raw_log.raw(evt, to_tui=True, is_progress=…, component_id=…)
                 └─ bus → TUI(제자리 덮어쓰기) + F12(창고)
```

- **`is_progress` / `component_id`를 보존해야 한다.** 문자열로 뭉개면
  진행률 바가 사라진다 — heal 중 사용자가 멈춘 줄 안다.
- **진단 원문**은 `log_f12_net()` (TUI 오염 없음).
- **Qt 시그널은 쓰지 않는다.** 로그는 버스로만.

`_provision_log_func`는 `update_worker._do_upgrade`의 패턴과 같다.
heal 경로가 둘 생기면 한쪽만 고쳐지는 사고가 난다 — 실제로 잠금 지점이
두 곳이라 경합이 발생한 기록이 `manager.ensure_all` 주석에 있다.

**판단과 로그를 분리한다**: 상황(무엇을 왜 하는가) → `log_func`;
진단(왜 그렇게 판단했는가) → `log_f12_net`. 사용자가 "왜 다시 받았어요"
물으면 두 곳을 읽으면 답이 나와야 한다.

---

## 6. 지켜야 하는 불변식

| # | 불변식 | 지킨 곳 |
|---|---|---|
| 1 | 앱 코드가 `import yt_dlp`를 하지 않는다 | `ytdlp_inprocess` 단일 출처 |
| 2 | 판정과 실행이 **같은 whl**을 본다 | ADR-016 (갈라질 수 없다) |
| 3 | 경로 SSOT는 `config.writable_base()` (core/config.py:45; `infra/paths.get_writable_base()`는 makedirs 래퍼) | ADR-006 |
| 4 | 게이트는 문자열이 아니라 enum | ADR-018 |
| 5 | heal 판단은 문자열이 아니라 `DepSignal` | ADR-020 |
| 6 | L0은 subprocess·import를 하지 않는다 | `deps_integrity_flow.md` §10 |
| 7 | heal 경로가 둘이면 안 된다 | `bridge` 위임 |
| 8 | 잠금 지점은 두 곳 모두 | `manager` + `bridge` |

---

## 7. 이 문서가 **하지** 않는 것

- **분기 상세** — `deps_integrity_flow.md` §1~§12
- **OS별 매트릭스** — 같은 문서 §6
- **F12 채널 규칙** — `LOGGING_POLICY.md`
- **결정 근거** — `docs/decisions/ADR-0XX-*.md`
- **hash 검증 매트릭스** — `deps_integrity_flow.md` §12

문서가 겹치면 그건 구조가 어긋난 신호다. ADR로 남긴다.

---

## 8. 알려진 한계 (정직하게)

| 한계 | 이유 | 대가 |
|---|---|---|
| 게이트가 0바이트를 못 잡는다 | L0 비용 계약 (0.4ms) | L1 `OSError`가 대신 잡음 |
| `:360` `FFmpegPostProcessorError`는 heal 대상 아님 | 같은 타입이 `:225`(미설치)와 공유 | 손상은 게이트/L2가 잡음 |
| bgutil 바이트는 비재현 | `tsc` 산출물이라 같은 입력에도 다를 수 있음 | 크기·존재만 봄 |
| heal 중 스레드 블로킹 | 동기 위임이 의도된 구조 | heal이 비동기면 revisit |
| ADR 번호 중복 (ADR-018 2건) | **해결** (2026-09-30) | ytdlp-signal은 **019**로 재번호 |

- **잠금이 두 곳**이어야 한다 (실측: `FileNotFoundError: downloads/node`):
  ① `manager.ensure_all()` — 전체 수급
  ② `bridge.provision_component_sync()` — 단일 컴포넌트 heal
  하나만 잠그면 다른 쪽이 겹친다.

- **P3-15a**: 무결성 판정(`_COMPONENT_INTEGRITY["bgutil"]`)과
  실행(`built_server_js`)이 **같은 기준**을 따라야 한다. 다르면
  "정상"인데 기동하거나 그 반대다.
