# ADR-011: 앱 상태 루트를 OS 표준 경로로 이전한다 + 기동 시 해시 검증

## Status
Accepted (경로 이전 구현 예정 · **기동 시 해시 대조는 보류 — 아래 실측**)

## Date
2026-09-29

## Context

### 실측 1 — 해시 검증 시스템은 이미 90% 있다

제안된 "📦 해결 패턴 2: 업스트림 해시 파일 위임"은 **대부분 이미 구현**되어 있다.

| 단계 | 구현 위치 | 상태 |
|---|---|---|
| ① 업스트림 해시 파일 파싱 | `planner.py:284` `_fetch_release_sha256` (GitHub `SHA2-256SUMS`) | ✅ |
| ① node 체크섬 | `planner.py:329` `_fetch_nodejs_sha256` (SHASUMS256.txt) | ✅ |
| ① pypi 다이제스트 | `planner.py:224` `digests.sha256` | ✅ |
| ② 스트리밍 해시 계산 | `downloader.py:143` `hashlib.sha256()` | ✅ |
| ③ 불일치 거부 | `downloader.py:199-205` `SHA256 mismatch` → 실패 | ✅ |
| ④ 해시 없음 표시 | `downloader.py:208-213` `UNVERIFIED` | ✅ |
| ⑤ 레코드에 기록 | `committer.py:66` → `ComponentRecord.sha256` | ✅ |
| **⑥ 기동 시 재검증** | — | ❌ **없음** |

**실측 증거** (2026-09-29):
```
디스크 실제 : 0f192b7ec147ab6288885d6351d9ab67367640029b4377576ef46dd79cf7b202
deps 기록  : 0f192b7ec147ab6288885d6351d9ab67367640029b4377576ef46dd79cf7b202
일치       : True
```
다운로드 시점의 해시 검증이 실제로 돌아가고, deps에 진짜 값이 기록돼 있다.
**남은 것은 ⑥ 하나뿐** — 기동 시 그 해시를 다시 대조하는 것.

### 실측 2 — 기동 시 전량 해시 비용은 감당이 된다

제안의 `pre_flight_check`는 매 기동 전체 바이너리를 해시한다. 측정:

```
yt-dlp        37.1MB  0.036s  0f192b7ec147ab62
ffmpeg         0.4MB  0.001s  c08f5692a92f78fb
ffprobe        0.3MB  0.001s  2be7de29a21542e8
node         112.9MB  0.119s  68f4d07ca49e0500
합계                 0.157s
```

**157ms.** 대비군으로 같은 기기에서 `yt-dlp --version`은 **11.5초**다 (ADR-009).
해시 검증은 73배 빠르고, **파일에 대한 증거**를 준다. subprocess probe보다 압도적이다.

### 실측 3 — 현재 경로는 홈 디렉터리다

```
config.writable_base() = /Users/jskim/.chzzktube
```
macOS 표준 쓰기 경로는 `~/Library/Application Support/<AppName>/` 이다.
`~/.chzzktube`는 **표준을 벗어나 있다** — 앱을 지울 때 눈에 안 띄고,
백업 도구가 모르고, 다른 앱과 충돌할 수 있다.

```
Windows: %LOCALAPPDATA%\ChzzkTube    ← 이미 표준
macOS  : ~/.chzzktube                 ← 편차
Linux  : ~/.chzzktube                 ← 편차
```

`platformdirs`는 **설치되어 있지 않다** (`ModuleNotFoundError`).

## 실측 4 — `download_path` 기본값이 `~/.chzzktube` (동작 변화)

```
download_path    = /Users/jskim/.chzzktube     ← 기본값이 옛 경로!
cookie_file_path = (비어 있음)
CONFIG_FILE      = /Users/jskim/.chzzktube/dl_config.json
```

**이것이 마이그레이션에서 유일한 진짜 위험이다.**
`deps`의 `install_path`는 **상대경로**라 옮겨도 자동으로 따라가지만,
`download_path`는 **절대경로**다. 이를 함께 옮기면 사용자가 받을 영속 파일
(다운로드한 영상 등)이 새 폴더로 이동한다 — 의도하지 않은 데이터 이동이다.

`load_config()`도 이 경로를 게이트로 쓴다:
```python
if user_keys.get("download_path") and os.path.exists(user_keys["download_path"]):
    cfg.update(user_keys)
```
**경로가 없으면 사용자 설정 전체가 통째로 버려진다.** 경로를 옮기면서
실수로 이 조건을 깨면 사용자의 모든 설정(자막 언어, 동시 다운로드 수 등)이
사라진다. 설정 손실은 deps 재수급보다 훨씬 비싸다.

## 실측 5 — ⚠️ 기동 시 해시 대조는 **불가능**하다 (컴포넌트 3/4)

`deps`에 기록된 `sha256`가 **어느 파일의 해시인지** 확인하지 않고 대조를
추가하려 했다. 확인한 결과 — **대조하면 4종 중 3종이 영영 FAIL한다:**

```
ytdlp    기록=0f192b7ec147ab62  실제=0f192b7ec147ab62  일치
ffmpeg   기록=c8006779a2919e92  실제=c08f5692a92f78fb  불일치
node     기록=23b25245dcfb9af7  실제=68f4d07ca49e0500  불일치
```

**이유** — `downloader.py`가 해시를 계산하는 대상은 **다운로드한 아카이브**다.
그리고 디스크에 남는 것은 **압축을 푼 파일**이다.

| 컴포넌트 | 받는 것 | 기록되는 해시 | 디스크의 파일 |
|---|---|---|---|
| yt-dlp | 바이너리 직접 | 바이너리의 해시 | **같은 파일** → 대조 가능 |
| ffmpeg | zip/tar | **아카이브**의 해시 | 추출된 `bin/ffmpeg` → **대조 불가** |
| node | tar.gz | **아카이브**의 해시 | 추출된 `bin/node` → **대조 불가** |
| bgutil | zip | **아카이브**의 해시 | 추출된 소스 트리 → **대조 불가** |

[왜 지금 발견했어야 했나]
`component_intact` docstring에 이미 이 판단이 적혀 있었다:
> "해시·실행 검증은 여기 없다… 해시는 `Verifier`가 **수급 직후** 1회 수행한다.
> 두 판정의 대상이 다르다 — 하나가 다른 것을 대체하는 게 아니다."

**이전 판단이 옳았다.** 나는 비용(190ms)만 재측정하고 "이제 싸니 켜자"로
넘어갈 뻔했다. 하지만 비용 문제가 아니었다 — **대조 대상이 존재하지 않는다**는
것이 문제였다. 기록은 아카이브, 대상은 추출물. 해시를 바꿔야 한다.

[그래서 하는 일]
- **경로 이전(B/C/D)은 그대로 진행한다.** 해시와 무관하다.
- **기동 시 해시 대조(A)는 보류한다.** 대조 대상이 생길 때까지.
- 대조 대상을 만들려면: 수급 직후 `executor`가 추출을 마친 시점에
  **설치된 파일의 해시를 deps에 별도 기록**해야 한다
  (`file_sha256` 같은 별도 필드 — `sha256`은 "아카이브 해시"로 의미를 유지).

[계약 테스트로 고정]
`TestComponentHashVerification`가 "압축 컴포넌트의 기록 해시 ≠ 설치 파일 해시"를
고정한다. 나중에 아카이브 해시를 재사용하려는 사람이 3종 FAIL을 만나게 되는 걸 막는다.

## Decision
1. **[보류] 기동 시 해시 대조(⑥).** 대조 대상이 없다 — 실측 5 참조.
   선행 조건: `executor`가 추출 직후 **설치된 파일의 해시**를 deps에
   별도 필드(`file_sha256`)로 기록해야 한다. 그때까지 해시는
   "수급 직후 1회"(`Verifier`)에만 존재한다.
2. **`writable_base()`를 OS 표준 경로로 이전한다.**
   - macOS: `~/Library/Application Support/ChzzkTube/`
   - Linux: `~/.local/share/ChzzkTube/`
   - Windows: `%LOCALAPPDATA%\ChzzkTube\` (변경 없음)
3. **1회성 마이그레이션** — 옛 `~/.chzzktube`의 내용을 새 경로로 옮긴다.
4. **`platformdirs`를 도입하지 않는다.** stdlib로 직접 구현한다.
   의존성 0개가 이 앱의 계약(빌드 동봉 금지)이고, 경로 규칙은 3줄이다.
5. **`download_path` 기본값을 OS별 기본 다운로드 폴더로 바꾼다.** (사용자 결정 2026-09-29)

   | OS | 값 | 근거 |
   |---|---|---|
   | macOS | `~/Downloads` | Finder 표준 |
   | Windows | Known Folder `FOLDERID_Downloads` (ctypes) → 실패 시 `%USERPROFILE%\Downloads` | 로케일·사용자 변경에 따라 이름이 달라짐 |
   | Linux | `xdg-user-dir DOWNLOAD` → 실패 시 `~/Downloads` | XDG 표준 |

   [왜 앱 상태 루트가 아니라 OS 폴더인가]
   앱 상태(deps·로그·설정)는 **앱이 소유**하지만, 다운로드한 영상은
   **사용자가 소유**한다. 앱 데이터를 지우면 영상도 함께 사라진다.

   [Windows를 `%USERPROFILE%\Downloads`로 하드코딩하지 않는 이유]
   Windows의 "다운로드" 폴더는 **사용자가 이름을 바꿀 수 있고 로케일에 따라
   달라진다**(예: "Downloads" / "내 다운로드"). `KnownFolder` API가
   `FOLDERID_Downloads`로 실제 경로를 준다. 하드코딩하면 그 사용자는
   존재하지 않는 폴더를 받는다.

6. **기존 마이그레이션 인프라를 확장한다.** `migrate_legacy_state()`가 이미
   `dl_config.json`과 `logs/`를 옮긴다. 여기에 **의존성 4종 폴더**를 추가한다.
   `deps`의 `install_path`는 **상대경로**라 함께 옮기면 자동으로 따라간다.

   [마이그레이션 대상 크기 — 실측]
   ```
   node                       187M
   bgutil-ytdlp-pot-provider  171M
   yt-dlp                      35M
   ffmpeg                    684K
   logs                      132K
   --------------------------
   합계                       395M
   ```
   같은 볼륨 내 `os.rename`은 **메타데이터만 갱신**되고 데이터는 복사되지 않는다.
   395M를 실제로 복사하는 일이 아니다. (EXDEV 시에만 폴백 복사)

## Alternatives Considered

### 대안 A: `platformdirs` 패키지 도입
- 장점: OS별 규칙을 검증된 라이브러리가 처리
- **거부**: 순수 파이썬이지만 새로운 의존성이다. 계약이 "빌드에 동봉하지 않는다"이므로
  stdlib 구현이 정합적이다. 규칙 3줄을 위해 의존성을 늘리지 않는다.

### 대안 B: macOS 표준 경로 안에서 `.chzzktube`를 그대로 쓴다
  (`~/Library/Application Support/.chzzktube/`)
- **거부**: 점선 접두 디렉터리는 숨김 의도로 읽히는데, 표준 디렉터리에
  숨김 이름을 붙이면 사용자가 찾을 수 없다. 목적(보이는 앱 데이터)에 어긋난다.

### 대안 C: 파일 크기 Fast-fail만 하고 해시는 안 한다 (제안 스크립트의 1단계만)
- 장점: 더 빠름
- **거부**: 37MB는 36ms뿐이다. 조기 종료 이득보다 **변조 감지**가 값이 높다.
  비용 157ms로 증거를 살 수 있다.

### 대안 D: 경로를 지금 바꾸지 않는다
- **거부**: ADR-006에서 경로 출처를 `MIRROR_REGISTRY` 하나로 모은 상태다.
  지금이 가장 싼 시점이다 — 이후에 바꾸면 마이그레이션이 복잡해진다.

## Consequences
- `~/.chzzktube`가 사라진다. 이전 데이터는 `~/Library/Application Support/ChzzkTube/`
- 사용자 설정(다운로드 경로 등)에 **절대경로가 저장되어 있으면** 함께 옮겨야 한다
  — `dl_config.json`의 `download_path`가 그럴 수 있다. **마이그레이션에서 확인 필요**
- `logs/` 보존 규칙(사용자 확정)에 경로만 바뀐다
- macOS에서는 Finder에 `~/Library`이 기본 숨김이라 **사용자가 deps를 못 본다.**
  P3-10(TUI 통합)에서 "의존성 위치 안내"를 제공해야 한다

## 미결
- [ ] `download_path`가 구 경로를 가리키는 경우의 처리 (사용자에게 재선택?)
- [ ] 해시 검증 실패 시의 TUI 표기 (P3-10과 함께)
- [ ] bgutil은 디렉터리(수십 MB)다 — 산출물 `main.js`만 해시할지 전체를 할지
- [ ] 마이그레이션 실패 시 롤백 정책

## 관련
- ADR-006: 경로 출처를 registry 하나로 모은 덕분에 **기준 경로 변경 비용이 최소**다
- ADR-009: deps가 레코드 SSOT이므로 해시 기록 위치가 이미 정해져 있다
