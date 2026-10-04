# deps Integrity Logic Flow (가지형)

> **관련 문서**: `deps_architecture.md` — 배선과 **판정 계층화**(L0/L1/L2).
> 이 문서는 **분기 상세**만 다룬다. 둘이 겹치면 구조가 어긋난 신호다.

> **목적**: 기동 시 의존성 정합성 검증의 전체 분기 구조를 문서화한다.
> **포함 요구사항**: ① OS별 분기 ② Fetch/Update 분기 ③ 엣지케이스 로깅
> **v3.12.7 역사적 요약 / v4.0.0 목표 기준**:
>
> - **경로 통합** — 설정·로그·의존성이 `writable_base()`(OS 표준 앱 데이터 경로) 한 곳에 모인다 (dev/frozen 동일)
> - **현재 구현(v3.12.7)** — 의존성 레지스트리를 `dl_config.json`의 `deps` 키로 통합
> - **v4.0.0 목표** — 사용자 설정과 의존성 상태를 분리하고 `manifest.json`을 단일 SSOT로 사용
> - **첫 실행 UX** — 의존성 부재를 `FETCH`(흰색)로 표시, 곧바로 progress bar
> - **성능** — L0 Fast-Path로 `check_deps()` 6,000ms → 40ms, subprocess 0회

## 목차

| § | 제목 | 내용 |
| --- | ------ | ------ |
| 1 | 진입점 & check_deps 플로우 | 게이트 4종 진입점, L0 판정 분기 |
| 2 | verify_deps_integrity 플로우 | 다운로드 직전 preflight 판정 |
| 3 | Provisioning Manager | 미러 체인, OS별 자산 필터 |
| 4 | UpdateWorker & Preflight | 게이트가 네트워크를 기다리지 않는 구조 |
| 5 | Edge Cases & 로깅 체계 | F12 채널 분리, 비정상 경로 로깅 |
| 6 | OS별 분기 상세 | 3OS × 4컴포넌트 매트릭스 |
| 7 | Fetch vs Update 분기 | stale_only 모드 |
| 8 | 앱 상태 경로 | 단일 루트, 마이그레이션, deps SSOT |
| 9 | 캐시 전략 | 살아있는 캐시와 제거된 캐시 |
| 10 | 핵심: L0 Fast-Path | 실측 성능, 게이트 대기 분리 |
| 11 | 컴포넌트 부재 시나리오 | S1~S5 + first run 분기 |
| 12 | SHA-256 검증 매트릭스 | 4종 해시 소스 + bgutil 공식 예외 |

**관련 문서**: HANDOVER §17 (의존성 정합성 로직) · LOGGING_POLICY §1.1 (F12 예외 규칙) ·
HANDOVER §12 불변식 44~47 · §13 하지 말 것

---

## 1. 진입점 & check_deps 플로우

```mermaid
flowchart TD
    %% Entry points
    A[앱 시작] --> B{check_deps 캐시확인 TTL60s}
    A --> C{verify_deps_integrity 캐시확인 TTL30s}
    A --> D[UpdateWorker._do_check 시작시1회]
    A --> E[UpdateWorker._do_upgrade stale감지시]
    A --> F[_preflight_deps_check 다운로드전마다]

    %% check_deps flow
    B -->|Cache HIT| B1[캐시 결과 즉시 반환]
    B -->|Cache MISS| B2[_check_deps_uncached]

    B2 --> B3[Manifest 로드 get_writable_base]
    B3 --> B4{컴포넌트별 검증}

    B4 -->|ytdlp| B5[L0 manifest ytdlp 레코드 install_path 존재?]
    B5 -->|YES| B6[파일 실존 확인 Path.exists]
    B6 -->|YES| B7[OK manifest.version - 조용]
    B6 -->|NO| B8[LOG file gone ERR]
    B8 --> B9[Fallback yt_dlp_path 를 yt_dlp_version - subprocess]
    B9 --> B10{바이너리 존재?}
    B10 -->|YES| B11[OK 실행 버전 LOG fallback hit]
    B10 -->|NO| B12[FAIL LOG fallback miss ERR]
    B5 -->|NO| B13[LOG no manifest record]
    B13 --> B9

    B4 -->|ffmpeg| B14[resolver ffmpeg_exe]
    B14 --> B15{Path.exists?}
    B15 -->|YES| B16[OK manifest.version - 조용]
    B15 -->|NO| B17[FAIL LOG no binary ERR]

    B4 -->|node| B18[node_exe probe_version=False - subprocess 0회]
    B18 --> B19{Path.exists?}
    B19 -->|YES| B20[OK major from manifest - 조용]
    B19 -->|NO| B21[FAIL LOG no runtime ERR]

    B4 -->|bgutil| B22[server_installed_ver 빌드 산출물]
    B22 -->|존재| B23[OK]
    B22 -->|없음| B24[WARN build needed]

    B4 -->|pot| B25[server_ping HTTP - 게이트를 블로킹하는 유일한 I/O]
    B25 -->|YES| B26[OK running]
    B25 -->|NO| B27[pot_readiness readiness 판정]
    B27 -->|READY| B28[SKIP standby]
    B27 -->|NOT READY| B29[SKIP 이유 기록]
```

## 2. verify_deps_integrity 플로우 (L0 Fast-Path, subprocess 없음)

```mermaid
flowchart TD
    C -->|Cache HIT| C1[캐시 결과 0ms]
    C -->|Cache MISS| C2[L0 Fast-Path]
    C2 --> C3[Manifest 로드]
    C3 --> C4{컴포넌트별 검증}

    C4 -->|ytdlp| C5[_check_binary ytdlp]
    C5 -->|YES| C6[PASS]
    C5 -->|NO| C7[Fallback: yt_dlp_path → Path.exists]
    C7 -->|YES| C8[PASS]
    C7 -->|NO| C9[MISSING]

    C4 -->|ffmpeg| C10[_check_binary ffmpeg]
    C10 -->|YES| C11[PASS]
    C10 -->|NO| C12[Fallback: ffmpeg_exe → Path.exists]
    C12 -->|YES| C13[PASS]
    C12 -->|NO| C14[MISSING]

    C4 -->|node| C15[_check_binary node]
    C15 -->|YES| C16[PASS]
    C15 -->|NO| C17[Fallback: node_exe → Path.exists]
    C17 -->|YES| C18[PASS]
    C17 -->|NO| C19[MISSING]

    C4 -->|bgutil| C20[server_installed_ver]
    C20 -->|YES| C21[PASS]
    C20 -->|NO| C22[MISSING]
```

## 3. Provisioning Manager (OS별 분기 · Fetch/Update)

```mermaid
flowchart TD
    subgraph PROV[ProvisioningManager.ensure_all]
        P1[Planner.resolve] --> P2{stale_only?}
        P2 -->|True - Update| P3[manifest.is_stale 파일실존+버전비교]
        P2 -->|False - Fetch| P4[모든 컴포넌트 플랜 생성]

        P3 --> P5{OS별 미러 필터링}
        P4 --> P5
        P5 -->|darwin| P6[github_btb skip - darwin asset 없음]
        P5 -->|win32| P7[.exe/.zip 우선 shared·lgpl 제외]
        P5 -->|linux| P8[.tar.xz static gpl linux64/arm64]

        P6 --> P9[_fetch_latest GitHub API / PyPI]
        P7 --> P9
        P8 --> P9

        P9 --> P10{URL + sha256 확보?}
        P10 -->|YES| P11[ProvisionPlan 생성 is_update 플래그]
        P10 -->|NO| P12[다음 미러 시도 log_f12_net ERROR]
        P12 --> P9

        P11 --> P13[Executor.provision 병렬 다운로드]
        P13 --> P14[_promote_extracted_binaries]

        P14 -->|node| P15[lib/node_modules/npm 보존 chmod+x strip_quarantine]
        P14 -->|bgutil| P16[소스 트리 전개 .version 마커]
        P14 -->|ffmpeg| P17{OS별 분기}
        P17 -->|darwin| P18[호스트 ffmpeg 우선 Homebrew 서명보장]
        P17 -->|win32| P19[아카이브 ffmpeg.exe ffprobe 추출]
        P17 -->|linux| P20[아카이브 ffmpeg chmod+x ldd 검증]

        P18 --> P21[Verifier.verify_binary 실행테스트]
        P19 --> P21
        P20 --> P21

        P21 -->|PASS| P22[Committer.commit manifest 기록 atomic rename]
        P21 -->|FAIL| P23[rollback 기존설치 유지 log_f12_cli ERROR]
        P22 --> P24[Result success=True version 기록]
        P23 --> P24
    end
```

## 4. UpdateWorker & Preflight — 게이트 순서

READY 게이트는 `check_done`에서 열린다. **PyPI 조회는 그 뒤에 수행된다.**
게이트가 요구하는 것은 "검사를 끝냈는가"뿐이므로, 갱신 판단에 네트워크가 개입하면 안 된다.

```mermaid
flowchart TD
    D[UpdateWorker._do_check] --> D1[check_deps log_func으로 POT readiness]
    D1 --> D2[결과 TUI 5줄 발행 DEPS OK/FAIL/SKIP]
    D2 --> D3[deps_failed emit FAIL 목록]
    D3 --> D4[check_done emit 빈 리스트]
    D4 --> D5[READY 게이트 열림 - 여기까지 네트워크 없음]
    D5 --> D6[outdated_packages PyPI 조회 - 게이트 이후]
    D6 --> D7{stale 존재?}
    D7 -->|YES| D8[stale_found emit]
    D7 -->|NO| D9[stale_found emit 빈 리스트]
    D8 --> D10[MainWindow _on_stale_found]
    D10 --> D11[upgrade 워커 기동 - 백그라운드]
    D9 --> D12[종료 - 사용자 대기 없음]

    E[UpdateWorker._do_upgrade] --> E1[ensure_all stale_only=True]
    E1 --> PROV

    F[_preflight_deps_check] --> F1[verify_deps_integrity 호출]
    F1 --> F2{OK?}
    F2 -->|YES| F3[True 반환 - 분석/다운로드 진행]
    F2 -->|NO| F4[TuiNoticeDialog missing목록 재시작 안내]
```

### 게이트 분리 전/후

| | 이전 | 현재 |
| --- | ------ | ------ |
| `check_done` 인자 | `stale` (PyPI 조회 결과) | `[]` (인자 미사용) |
| 게이트를 막는 것 | 로컬 판정 **+ 네트워크** | 로컬 판정만 |
| 갱신 판단 위치 | 게이트 내부 | `_on_stale_found` (게이트 이후) |
| blackhole 시 ready | **~2초 지연** | **~40ms** |

**이동한 것**: `outdated_packages()` 호출과 `check_done` emit의 순서.
**남긴 것**: `deps_failed`는 여전히 게이트 차단 사유다 (Followup-5 계약).
`not installed`는 stale이 아니므로 갱신 워커를 띄우지 않는다.

---

## 5. Edge Cases & 로깅 체계 (포함 요구사항 ③)

### check_deps가 실제로 남기는 로그 (F12 전용)

| 상황 | 처리 | 로그 채널 |
| ------ | ------ | ----------- |
| manifest에 컴포넌트 기록 없음 | fallback probe 실행 | `log_f12_net` INFO |
| manifest 기록 있으나 파일 소실 | fallback probe 실행 | `log_f12_net` **ERROR** |
| ffmpeg/node resolver 예외 | FAIL 처리 | `log_f12_net` **ERROR** |
| 파일은 있으나 manifest 버전 없음 | 바이너리 직접 probe | `log_f12_net` INFO |
| yt-dlp fallback probe 실패 | FAIL 처리 | `log_f12_net` **ERROR** |
| **정상 경로 (모든 컴포넌트 정상)** | **조용 — 로그 없음** | (발생 안 함) |

> **설계 원칙**: 성공은 기본값이다. F12 로그는 diagnosing 용도이므로
> 비정상 경로에만 남긴다. 정상 경로에 로그를 남기면 TTL(60초)마다 잡음만 늘어난다.

### 프로비저닝 단계

| 상황 | 처리 | 로그 채널 |
| ------ | ------ | ----------- |
| 미러 실패 | 다음 미러 자동 폴백 | `log_f12_net ERROR` |
| SHA256 불일치 | 다운로드 폐기, 다음 미러 재시도 | `log_f12_net ERROR` |
| npm ci / tsc 타임아웃 | `kill_tree` 프로세스 트리 정리 | `log_f12_cli timeout` |
| 실행 검증 실패 | rollback, 기존 버전 유지 | `log_f12_cli ERROR` |
| manifest 없음/손상 | 기본값으로 재생성 | `raw_log.raw WARN` |
| 파일 권한 오류 | `chmod +x` 재시도 | `log_f12_cli` |
| 동시 수급 충돌 | `prewarm_lock` 파일 락 | `log_f12_cli` |

### TUI 상태 (사용자가 보는 것)

| 상황 | 상태 | 게이트 |
| ------ | ------ | -------- |
| 미설치 컴포넌트 | `FAIL: not installed` | **차단** (`report_deps(False)`) |
| bgutil 빌드 미완 | `WARN: build needed` | 통과 (lazy standby) |
| node missing | `bgutil FAIL: node missing` | 통과 (pot만 미기동) |
| pot 서버 미기동 | `SKIP: standby` (readiness 판정) | 통과 |
| `not installed`가 stale로 집계 | 갱신 대상 제외 | 통과 (워커 미기동) |
| manifest stale | 버전 불일치 시에만 재빌드 | 통과 |
| check_deps 캐시 HIT | 그대로 반환 | 통과 |

### 로깅 채널 분리 원칙

- **`log_f12_net`**: HTTP 요청, 미러 체인, L0 분기 근거, 다운로드 실패 → F12 전용
- **`log_f12_cli`**: CLI 실행 원문(`$ cmd` + stdout/stderr), 타임아웃, 검증 → F12 전용
- **`emit_component`**: TUI 요약 1줄 (DEPS/OK/FAIL/RUN/DONE/WARN)
- **`raw_log.raw`**: 상세 이력 (F12·파일 전량 보존)

---

## 6. OS별 분기 상세 (포함 요구사항 ①)

| OS | yt-dlp | ffmpeg | node | bgutil |
| ---- | -------- | -------- | ------ | -------- |
| **macOS (darwin)** | GitHub release universal2 | Homebrew bottle 우선 → 실패 시 BtbN 불가(asset 없음) | Homebrew / GitHub darwin | GitHub zipball |
| **Windows (win32)** | GitHub release win64 `.exe` | BtbN win64 static GPL `.zip` | GitHub win64 `.zip` | GitHub zipball |
| **Linux** | GitHub release linux_x64 | BtbN linux64 static GPL `.tar.xz` | GitHub linux64 `.tar.xz` | GitHub zipball |

### OS 분기가 발생하는 코드 지점

| 위치 | 분기 |
| ------ | ------ |
| `planner._fetch_latest` | darwin → `github_btb` 미러 skip |
| `resolver.filter_assets` | win32 → `.exe`/`.zip`, linux → `.tar.xz` |
| `executor._promote_extracted_binaries` | darwin → 호스트 ffmpeg 승격, 그 외 → 아카이브 추출 |
| `executor` chmod | `sys.platform != "win32"`일 때만 `chmod 0o755` |
| `platform.strip_macos_quarantine` | darwin 전용 `xattr -dr com.apple.quarantine` |
| `resolver` install_rel_path | win32 → `bin/yt-dlp.exe`, 그 외 → `bin/yt-dlp` |

---

## 7. Fetch vs Update 분기 (포함 요구사항 ②)

| 모드 | 호출 | 조건 | 동작 |
| ------ | ------ | ------ | ------ |
| **Fetch** | `ensure_all(stale_only=False)` | 최초 설치 / 강제 재수급 | 모든 컴포넌트 플랜 생성 → 병렬 다운로드 |
| **Update** | `ensure_all(stale_only=True)` | `_do_upgrade` (stale 감지 기동) | `manifest.is_stale()` 통과분만 플랜 생성 |
| **No-op** | `check_deps()` 캐시 HIT | TTL 60초 내 재호출 | subprocess 0회, 캐시 반환 |
| **Preflight** | `verify_deps_integrity()` | 분석/다운로드 직전 | L0 스캔 → 실패 시 다이얼로그 |

- `is_update` 플래그가 `True`면 TUI 진행률 바 표시, `False`면 조용히 skip
- `stale_only=True`에서 이미 최신인 컴포넌트는 `plans`에 미포함 → 진행률 바 미표시

---

## 8. 앱 상태 경로 (v3.12.7 현재 구현 / v4.0.0 목표)

설정·로그·의존성이 **하나의 루트**에 모인다. dev/frozen 동일.

| 대상 | 경로 (macOS / Linux) | 경로 (Windows) |
| ------ | --------------------- | ---------------- |
| 앱 상태 루트 | `~/Library/Application Support/Minint` (macOS), `~/.local/share/Minint` (Linux) | `%LOCALAPPDATA%\Minint` |
| 사용자 설정 | `<root>/dl_config.json` | 동일 |
| 의존성 상태 SSOT (v4.0.0 목표) | `<root>/manifest.json` | 동일 |
| 로그 | `<root>/logs/` | 동일 |
| 의존성 (ytdlp/ffmpeg/node) | `<root>/bin` `ffmpeg/` `node/` | 동일 |
| bgutil 서버 | `<root>/bgutil-ytdlp-pot-provider/` | 동일 |
| 수급 manifest (현재 레거시) | `<root>/provision_manifest.json` | 구현 전환 시 제거 |

### 현재 구현의 마이그레이션 (기동 시 1회, 멱등)

| 함수 | 하는 일 |
|------|---------|
| `migrate_legacy_state()` | dev=<repo>·frozen=exe옆 → 앱 상태 루트로 `dl_config.json`·`logs/` 이관 |
| `migrate_manifest_to_state()` | `provision_manifest.json`의 컴포넌트를 `dl_config.json`의 `deps` 키로 흡수 |

두 마이그레이션 모두 **대상 파일이 이미 있으면 건드리지 않는다**(멱등).
실패해도 예외를 전파하지 않는다 — 기동을 막지 않는다.

### 현재 구현의 deps 레지스트리 — 역사적 SSOT

현재 코드에서는 `dl_config.json`의 최상위 `deps` 키가 **의존성의 단일 진실**이다.
이는 v4.0.0 목표인 `manifest.json` clean break로 대체될 레거시 계약이다.

| 동작 | 경로 |
| ------ | ------ |
| `ProvisionManifest.load()` | `config.deps` 우선 → 없으면 manifest 파일(구버전 호환) |
| `ProvisionManifest.save()` | manifest 파일 + `config.deps` **이중 기록** |
| `updater._check_deps_uncached()` | `ProvisionManifest.load()` 경유 → config deps |

**이중 기록인 이유**: 현재 구현은 구 manifest와 config를 함께 다루는 과도기 계약이다.
v4.0.0 구현에서는 migration/fallback 없이 `manifest.json`만 읽고 쓴다.

**격리 계약**: `save()`는 `base_dir`가 실제 앱 상태 루트일 때만 config를 건드린다.
테스트가 `tmp_path`로 저장하면 manifest 파일에만 쓰이므로 사용자 설정이 오염되지 않는다.

### 사용자 설정 로드 규칙

`load_config()`의 경로 유효성 검사(`download_path`)는 **사용자 설정에만** 적용된다.
현재 구현에서는 `deps`가 기계 기록이므로 경로와 무관하게 항상 로드된다.
v4.0.0에서는 동일 책임을 `manifest.json`이 가진다.
(기존 동작으로는 `download_path`가 무효할 때 파일 전체를 버려 `deps`도 사라졌다)

---

## 9. 캐시 전략

| 캐시 | 위치 | TTL | 용도 |
| ------ | ------ | ----- | ------ |
| `_FIRST_RUN` | `updater` 모듈 전역 | 프로세스 생존 | first-run 판별 (기동 시 1회) |
| `_DEPS_INTEGRITY_CACHE` | 모듈 전역 | 30초 | `verify_deps_integrity` (preflight) |
| `_node_ver_cache` | `node_provider` | 프로세스 생존 | `node_major_version` 결과 |
| `deps` 키 (현재 레거시) | `<root>/dl_config.json` | 디스크 영구 | v4.0.0에서 `manifest.json`으로 대체 |
| `manifest.json` (v4.0.0 목표) | `<root>/manifest.json` | 디스크 영구 | 설치 버전/채널/경로/무결성 SSOT |

> `check_deps`의 60초 캐시(`_CHECK_DEPS_CACHE`)는 **제거되었다.**
> 목적이던 "중복 subprocess 방지"는 L0 최적화로 이미 불필요해졌고(0회),
> 기동 경로는 판독을 위해 매번 풀 판정한다. 실효 이점이 없어 삭제했다.

---

## 10. 핵심: L0 Fast-Path

```text
┌────────────────────────────────────────────────────────────────┐
│  이전: subprocess 실행 → stdout 파싱 → 결과   (수백ms ~ 수초)   │
│  현재: Manifest.load() + Path.exists() → 판정     (~40ms)      │
└────────────────────────────────────────────────────────────────┘
```

Manifest는 설치/업그레이드 시 `Verifier.verify_binary()`로 **실행 검증까지 통과한 뒤** 기록됩니다.
따라서 이후 기동에서는 manifest 버전을 신뢰하고 **파일 실존 여부만** 확인하면 충분합니다.

**`node_exe(probe_version=False)` 계약**: 버전 필터가 `node --version` subprocess를
띄우지 않도록 옵션화했다. 기동 게이트 경로는 `False`(subprocess 0회),
수급·검증 경로는 기본값 `True`(정확한 버전 필터)를 쓴다.

### 실측 결과 (macOS, 정상 manifest, 2026-09-28)

| 함수 | 이전 | 현재 | subprocess |
| ------ | ------ | ------ | ----------- |
| `check_deps()` cold | 6,000 ms | **40.6 ms** | **0회** |
| `check_deps()` cached | 6,000 ms | **0.0 ms** | 0회 |
| `verify_deps_integrity()` cold | 500 ms | **0.4 ms** | **0회** |
| `installed_version()` | 200 ms | **0.05 ms** | 0회 |
| `ProvisionManifest.load()` | — | 0.034 ms | — |

### 게이트 대기와 그 밖의 지연은 분리된다

READY 게이트는 `check_done` 시점에 열린다. 그 시점까지는 **네트워크를 쓰지 않는다.**

| 구간 | 지연 | 게이트를 막는가? |
| ------ | ------ | ----------------- |
| `check_deps()` (로컬 판정) | ~40 ms | 예 — 이게 게이트 비용 |
| `outdated_packages()` (PyPI) | 130 ms (정상) ~ 2,000 ms (blackhole) | **아니오 — 게이트 이후** |
| 수급 워커 (stale 감지 시) | 가변 | 아니오 — 백그라운드 |

> 이전 구현은 `outdated_packages()`를 `check_done` **앞**에 두어, 네트워크가
> blackhole이면 2초가 게이트를 막았다. 게이트가 요구하는 것은
> "검사를 끝냈는가"뿐이므로 갱신 판단(`stale_found`)은 게이트 이후로 옮겼다.

### 잔여 40ms의 정체

`check_deps()`에 남은 ~40ms는 subprocess가 아니라 **파일 I/O**다
(`ProvisionManifest.load` 0.034ms + `Path.exists()` × N + `os.walk`).
`server_ping()`은 이미 살아있는 POT 서버를 상대로 하므로 실측 0.7ms다.

---

## 11. 컴포넌트 부재 시나리오 검증

물리적으로 모듈/바이너리가 사라졌을 때의 격리 경계 계약.
`tests/test_deps_missing_scenarios.py` (24개) + `tests/test_first_run_fetch_ux.py` (15개) 가 이를 검증한다.

### first run 여부에 따른 status 분기

v4.0.0에서는 `is_first_run()`을 폐기한다. `HealthAuditor`가 디스크 사실을
수집하고 `StartupStateResolver`가 manifest·HealthReport·설정 상태를 조합해
FIRST_RUN/READY/UPDATE/DAMAGE를 결정한다. `dl_config.json`만 삭제되고
manifest와 의존성이 정상이면 FIRST_RUN이 아니다.

| 상황 | first run | not first run | 색상 |
| ------ | :---------: | :--------------: | :----: |
| 의존성 미설치 | **FETCH** | **FAIL** | 흰색 / 빨강 |
| bgutil 빌드 미완 | WARN | WARN | 노랑 |
| pot 미기동 | SKIP | SKIP | 흰색 |
| 게이트 | **차단** | **차단** | — |

> **게이트는 `FETCH`도 차단한다.** 표기만 중립이고 동작은 `FAIL`과 동일하다.
> 첫 실행에 입력을 열어선 안 된다 — 의존성이 없으니까.

### 첫 실행 TUI (설정 파일 없음)

```
[00:12:03] DEPS │ RUN   │ SETUP │ first launch - fetching dependencies
[00:12:03] DEPS │ YTDL  45% ·  2.1M/s ━━━━━━━━╸┈┈┈┈ fetching
[00:12:03] DEPS │ FFMP  12% ·  8.4M/s ━━╸┈┈┈┈┈┈┈┈ fetching
[00:12:03] DEPS │ NODE  88% · 12.4M/s ━━━━━━━━━━╸┈ downloading
```

의존성 검사 라인(`not installed`)을 **발행하지 않는다.** 곧바로 progress bar로
대체된다 — 무엇이 진행 중인지가 사실로 보이므로 "고장났다"는 오해가 생기지 않는다.

### 재기동 TUI (설정 파일 있음)

```
[00:12:03] DEPS │ OK    │ YTDL  │ 2026.08.19
[00:12:03] DEPS │ OK    │ FFMP  │ 9.0.2
[00:12:03] DEPS │ OK    │ NODE  │ v22
[00:12:03] DEPS │ OK    │ BGUT  │ built
[00:12:03] DEPS │ OK    │ POT   │ running
```

### 수급 실패 TUI (설정 파일 있음 + 수급 실패)

```
[00:12:03] DEPS │ WARN  │ FFMP  │ update 9.0.1→9.0.2
[00:12:03] DEPS │ FAIL  │ YTDL  │ checksum mismatch → retry mirror (1/3)
```

**장애는 중립화하지 않는다.** 첫 실행이 아닌데 없는 것은 실제 장애다.

### 시나리오 매트릭스 (not first run 기준)

| 시나리오 | ytdlp | ffmpeg | node | bgutil | pot | 게이트 |
| --------- | :-----: | :------: | :----: | :------: | :---: | :------: |
| **S1 전량 제거** | FAIL | FAIL | FAIL | FAIL<br>`node missing` | SKIP | **차단** |
| **S2 일부 제거**<br>(ffmpeg+node) | OK | FAIL | FAIL | FAIL<br>`node missing` | SKIP | **차단** |
| **S2b ffmpeg만** | OK | FAIL | OK | WARN<br>`build needed` | SKIP | **차단** |
| **S3 POT만 제거** | OK | OK | OK | WARN<br>`build needed` | SKIP | **통과** |
| **S4 yt-dlp만** | FAIL | OK | OK | WARN | SKIP | **차단** |
| **S5 manifest 기록 +<br>파일 소실** | FAIL | OK | OK | WARN | SKIP | **차단** |

> S1~S5는 모두 "이미 실행한 앱" 기준이다. 같은 부재 상태라도 first run이면
> FETCH로 올라간다 (위 표의 first run 분기 참조).

### 발견된 계약

**1. 라벨은 절대 사라지지 않는다**

컴포넌트가 없어도 `check_deps()`는 5개 라벨을 항상 반환한다.
TUI가 5줄을 기대하므로, 라벨 유실은 곧 화면 깨진다.

**2. node → bgutil 전파는 있다. ffmpeg → bgutil 전파는 없다**

`node`는 bgutil 서버의 실행 prerequisites다. node가 없으면
bgutil은 `WARN: build needed`(지연 가능)가 아니라 **`FAIL: node missing`**으로
올라간다 — WARN으로 숨기면 빌드 시도 자체가 불필요하게 반복된다.
반면 `ffmpeg`는 bgutil과 무관하므로 전파되지 않는다.

**3. POT 부재는 게이트를 막지 않는다**

S3이 이 앱의 핵심 UX 계약이다. POT(PO Token)는 n-challenge solving에만
쓰이므로 없어도 앱은 뜨고, 일반 채널 분석·다운로드가 가능하다.

| 판정 | 값 | 의미 |
| ------ | ----- | ------ |
| `pot` | `OK` | 서버 살아있음 |
| `pot` | `SKIP` | 미기동/standby — **통과** |
| `bgutil` | `WARN: build needed` | 빌드 필요 — **통과** (prewarm이 나중에 수행) |
| `bgutil` | `FAIL: node missing` | node 선행조건 충족 실패 — **차단** |

**4. 정상 경로는 조용하다, 부재 경로는 시끄럽다**

S1(전량 제거)에서 `subprocess.run`이 0회 호출됨을 확인했다 —
프로브 대상이 없으면 probe도 없다. 동시에 F12에는 3개 컴포넌트
근거 로그가 남는다. 실패는 조용하면 안 되고, 성공은 시끄러우면 안 된다.

**5. verify_deps_integrity()는 예외를 전파하지 않는다**

다운로드 직전 마지막 방어선이라, resolver가 `OSError`를 던져도
`(ok: bool, missing: list[str])` 계약으로 안전 수렴한다.
missing 사유는 사용자 대면에 그대로 나가므로 `traceback`이나
`object at 0x...` 같은 표현이 섞이지 않는다 (S5로 단언).

### 테스트 픽스처에서 드러난 구조적 사실

시나리오를 만들다 두 가지 구조를 발견했다. 둘 다 **테스트를 어렵게 만드는
결함**이며, 모듈 경계에 대한 계약으로 문서화한다.

**(a) `pot_provider_service`는 값 복사 파사드다**

```python
# minint/infra/pot_provider_service.py
from minint.infra.node_provider_service import node_exe   # 심볼을 복사
```

`updater.py`가 `pot_provider_service.node_exe(...)`로 호출하므로
`node_provider_service`를 monkeypatch해도 파사드에 반영되지 않는다.
**실제 호출 지점(pot_provider_service)을 패치해야 한다.**

**(b) ytdlp는 L0 우선이라 resolver 부재가 드러나지 않는다**

`_check_binary("ytdlp")`가 manifest 기록으로 먼저 OK를 반환하므로
`yt_dlp_path()`가 None이어도 fallback에 도달하지 않는다.
"yt-dlp 제거"를 재현하려면 **manifest 기록도 함께 제거**해야 한다.

→ 이 두 가지는 monkeypatch로 우회했다. 제품 결함은 아니지만,
프레임워크 레벨에서 파사드를 참조 투과로 바꾸거나
`updater.py`가 원본 모듈을 직접 import하도록 정리할 여지가 있다.

---

## 12. SHA-256 검증 매트릭스 (v3.12.7)

`Planner`가 반환하는 `expected_sha256`의 출처와 상태.

| 컴포넌트 | 해시 소스 | 조회 구현 | 상태 |
| ----------- | ---------- | ----------- | :----: |
| yt-dlp | 릴리스 `SHA2-256SUMS` 애셋 | `Planner._fetch_release_sha256()` | ✅ 검증 |
| ffmpeg (macOS) | Homebrew formulae JSON `sha256` | `Planner._fetch_from_homebrew()` | ✅ 검증 |
| ffmpeg (Win/Linux) | BtbN `checksums.sha256` | `_resolve_btbn_ffmpeg()` | ✅ 검증 |
| node | `SHASUMS256.txt` | `Planner._fetch_nodejs_sha256()` | ✅ 검증 |
| **bgutil** | **없음** (GitHub 자동 zipball) | — | ⚠️ **공식 예외** |

### 12.1 검증 흐름

```text
Planner._fetch_latest()  →  미러별 (version, url, sha256, mirror, type)
                                    ↓
Downloader.sync_download()
    hasher = sha256() if task.expected_sha256 else None   ← 갈림점
    ↓
  해시 있음 → 스트림 해싱 → 불일치 시 ValueError (다운로드 폐기)
  해시 없음 → hasher=None → 해싱 생략 → F12에 UNVERIFIED 기록
```

### 12.2 무검증 시 방어선

해시 소스가 없는 컴포넌트(bgutil)는 **후행 검증 2중**으로 방어한다.

| 단계 | 검증 | 시점 |
|------|------|------|
| ① | `Verifier.verify_binary()` 실행 후 버전 문자열 대조 | 수급 완료 즉시 |
| ② | `manifest.is_stale()` 파일 실존 + 버전 재확인 | 다음 기동 |

### 12.3 F12 로그

```
HTTP GET .../SHA2-256SUMS                                          ← yt-dlp 해시 소스 조회
resolved yt-dlp: v2026.08.19 via github_ytdl
downloaded ytdlp (35.4 MB, sha256: 0f192b7ec147ab62)                ← 검증됨

[bgutil-ytdlp-pot-provider] UNVERIFIED: no upstream checksum published
    (GitHub auto-generated zipball) — 실행 검증으로만 확인
[bgutil] UNVERIFIED: no sha256 source
    (install relies on execute-verify + is_stale only)
downloaded bgutil (0.1 MB, sha256: UNVERIFIED)                      ← 예외 명시
```

**GitHub `digest` 필드는 신뢰하지 않는다** — 릴레이가 채우는 관찰 정보이며,
공식 체크섬 파일(`SHA2-256SUMS` / `checksums.sha256`)만 단일 진실로 쓴다.
상류가 bgutil 체크섬을 배포하면 즉시 `_fetch_release_sha256()` 경로를 태우면 된다.

서버가 기동 전이라면 `timeout=1`초까지 걸릴 수 있다 — 아래 §5 참조.
