# Minint 보안정책 및 보안 아키텍처 (Security Policy & Architecture)

> **독자**: 이 앱을 처음 이어받는 인수인계자.
> **목적**: "이 앱은 어디까지 안전한가, 설계상 어디를 믿고 있는가"를 한 문서로 파악한다.
> **원칙**: 모든 진술은 코드에 근거한다. 모듈명·심볼명으로 지칭하고 줄번호는 적지 않는다(드리프트 방지).
> **상태**: 2026-10-16 재감사 95점 → Phase SEC 전량 해소(`e10dbb38`·`22ee9f5c`) 반영됨.

---

## 1. 보안 수준 한 줄 요약

Minint는 **신뢰할 수 없는 입력(URL·메타데이터·미디어·아카이브·원격 JS)을 다루면서, 신뢰할 수 없는 출처(GitHub·PyPI·nodejs.org·Homebrew)에서 실행 파일을 받아 실행하는** 데스크톱 다운로더다. 그래서 보안정책은 "악성을 받지 않는다"가 아니라 **"받더라도 실행 전에 검증하고, 실행해도 피해를 가두고, 비밀은 디스크·로그에 남기지 않는다"** 다. **샌드박스(격리 실행)는 없다** — §6 한계를 먼저 읽을 것.

## 2. 위협 모델 — 무엇을 막고 무엇을 막지 않는가

| 공격 | 정책 |
|---|---|
| 악성 URL(`file://`·사내망·메타데이터 SSRF) 유입 | 막는다 — 스킴 allowlist + 사설호스트 거부 |
| 방송 제목·채널명의 경로 탈출(`../../`) | 막는다 — 살균 + 최종방벽 이중 |
| 변조·교체된 바이너리 실행 | 막는다 — 해시 fail-closed + TOFU 핀 + 실행 검증 |
| 악성 아카이브(Zip Slip·폭탄) | 막는다 — traversal 차단 + 선언량 상한 |
| 쿠키·프록시 자격증명의 디스크·로그 잔류 | 막는다 — 화이트리스트 + 0600 + 마스킹 + 정리 |
| 타 프로세스의 POT 서버 가로채기·포트 좀비 | 막는다 — 신원 대조 후 adopted, 아니면 거부 |
| 자식 프로세스로의 환경변수 코드 주입 | 막는다 — 스폰 env 살균 |
| 디스크 가득 DoS | 완화한다 — 해제 상한 + 길이 판명 시 프리플라이트 |
| 원격 JS 실행(EJS·PO 챌린지)·ffmpeg hostile 파싱 | **막지 않는다** — §6.1 |
| 로컬 권한 공격자의 manifest·메모리 변조 | **막지 않는다** — §6.2 |
| 첫 수급 시점의 공급망 오염 | **막지 않는다** — §6.3 (TOFU의 전제) |

## 3. 신뢰 경계 (Trust Boundaries)

1. **입력 경계** — 사용자가 붙여넣는 URL, yt-dlp가 돌려주는 메타데이터(title·uploader·id·채널·날짜), 다운로드되는 미디어·아카이브·m3u8. 전부 적대적이라고 가정한다.
2. **공급망 경계** — PyPI·GitHub Releases·nodejs.org·Homebrew bottle·ghcr.io. 전송 중 변조 + 릴리스 자체 오염을 가정하고, **공식 체크섬 파일만** 신뢰한다(GitHub asset `digest` 필드는 존재하지 않으므로 쓰지 않는다).
3. **실행 경계** — `ffmpeg`·`ffprobe`·`node`·`npm`·`tsc`·yt-dlp 바이너리. 격리 캐시(`writable_base`)의 절대경로로만 실행하고, bare 이름 PATH 실행은 금지다.
4. **로컬 경계** —同一 PC의 타 프로세스(포트 점유·env 오염), 앱 상태 디렉터리 쓰기 권한자. 루프백 바인딩 + 신원 대조 + 파일 권한으로 다룬다.
5. **비밀 경계** — 브라우저 쿠키·프록시 자격증명·PO 토큰. 평문 체류 시간·장소·권한을 최소화한다.

## 4. 설계 철학 (원칙)

1. **검증 실패는 닫힘(fail-closed)이 기본이다.** `expected_sha256` 없으면 BINARY/PYTHON_PKG는 설치 자체를 거부한다(`executor`). 예외는 소스 배포(bgutil) 하나뿐이며, 그마저 TOFU 핀으로 묶는다. "모르면 통과"는 버그로 취급한다.
2. **검사는 모든 호출이 지나가는 단일 초크에 둔다.** 스킴 게이트(`url_normalizer.normalize_target_url`), 파일명 살균(`naming.sanitize_path_part`), 해제(`archiver.safe_extract`), 스폰 플래그·env(`os_platform`). 호출부마다 따로 검사하지 않는다 — 하나를 놓치면 전부 뚫리기 때문이다.
3. **살균은 하고, 방벽도 친다.** 외부 문자열 정제는 우회될 수 있다고 가정하고, 최종 행위 지점(join·실행· adopted)에 기계적 방벽(`contain_in_dir`·절대경로 핀·`listener_is_own`)을 중복으로 둔다.
4. **검증은 실행이 아니다 — 단, 실행 검증은 최후 수단으로만 쓴다.** 해시·구성원 판정이 1차, `--version` 실실행이 2차다. 그리고 `verify_binary`처럼 **검증을 위해 실행하는 순간, 검증 대상이 악성이면 이미 늦다**는 것을 인정하고, 그 앞단에 해시·TOFU를 둔다.
5. **비밀은 세 가지로만 다룬다: 덜 싣고, 잠그고, 지운다.** 디스크에 내릴 도메인을 화이트리스트로 줄이고(`pinned_cookies`), 파일은 0600·디렉터리는 0700으로 잠그고, 로그는 마스킹하고, 종료·기동 시 정리한다.
6. **로컬 서비스는 adopted하지 않는다.** 살아 있는 서버라도 리스너 신원이 자사가 아니면 쓰지 않는다. "돌아가면 된 것"이 아니라 "내가 띄운 것이면 된 것"이다.
7. **자식에게 물려주는 것은 명시적으로 고른다.** 전체 environ 상속이 기본값이라 위험하므로, 스폰 env는 주입 벡터만 덜어낸 복사본을 쓴다. 기능에 필요한 것(`DYLD_FALLBACK_LIBRARY_PATH` 등)은 남긴다 — 무작정 비우지 않는다.
8. **상한은 everywhere가 아니라 아는 곳에만 둔다.** 길이를 아는 응답·아카이브·프로브에는 상한·타임아웃을 강제하고, 길이를 모르는 스트림에는 강제하지 않는다(거짓 안전을 만들지 않는다).

## 5. 핵심 뼈대 (모듈 지도)

| 영역 | 모듈·심볼 | 계약 |
|---|---|---|
| URL 진입 | `core/url_normalizer.normalize_target_url` | http/https만, 사설호스트 거부. UI 게이트(`control/controller._is_valid_url`)는 도메인까지 본다 |
| 파일명 | `pipeline/target_downloader/naming.sanitize_path_part` + `contain_in_dir` | 금지문자→`_`, `..` 폴백, join 후 디렉터리 내 강제 |
| 수급 해시 | `provisioning/downloader` (항상 해시) | expected 있으면 대조, 없으면 UNVERIFIED 기록 + TOFU 재료 |
| 수급 거부 | `provisioning/executor` fail-closed + TOFU | 무해시 BINARY 설치 거부, SERVER는 버전동일·해시변경 거부 |
| 실행 검증 | `provisioning/verifier` + `manifest.component_intact` | `--version` 실실행 + 구성원 존재·0바이트 판정 |
| 기록 | `provisioning/manifest` + `committer` | 아카이브 해시·마커 해시·출처 기록, manifest 0600 |
| 해제 | `infra/archiver.safe_extract*` | Zip Slip·traversal·심링크·특수파일 차단, 선언량 2GB 상한 |
| POT 서버 | `infra/pot_server_service` + `control/pot_coordinator` | `npm ci --ignore-scripts`, `listener_is_own` adopted 게이트, Job/kill 수명관리 |
| 스폰 | `infra/os_platform.spawn_kwargs`·`daemon_spawn_kwargs`·`sanitized_spawn_env` | 창 억제·세션 분리 + 주입 env 제거. OS 프로브·파일열기는 범위 밖 |
| CLI 로깅 | `infra/ytdlp/runner_service._run` | `--cookies`·`--proxy` 마스킹, URL userinfo 스크럽 |
| 쿠키 | `infra/ytdlp/pinned_cookies` | 4도메인 화이트리스트(점경계), 전용dir 0700·0600, 정리 |
| 코드 로딩 경로 | `foundation/config.yt_dlp_package_dir`·`ytdlp_plugins_dir` | frozen에선 env override 무시 |
| 플러그인 수급 | `MIRROR_REGISTRY["ytdlp_plugins"]` (PyPI whl+sha) | 임시 복사가 아니라 파이프라인 수급 |

## 6. 한계점 (못 박는다)

### 6.1 샌드박스 없음 — 가장 큰 한계

자식 프로세스는 부모와 **같은 권한·같은 FS·같은 넷**으로 돈다. 프로세스 그룹 분리·Job Object는 좀비 정리용이지 권한 박탈이 아니다. 결과적으로 다음은 열려 있다:

- **원격 JS 실행**: yt-dlp EJS·PO 챌린지 JS가 node에서 그대로 실행된다. 악성 추출기 JS = 로컬 코드 실행과 동치다.
- **ffmpeg hostile 파싱**: 손상 미디어 파서 취약점이 터지면 샌드박스 없이 그대로 노출된다.
- seccomp·Seatbelt·AppContainer·네임스페이스·rlimit는 도입하지 않았다. 크로스플랫폼 유지비가 본체보다 크고, 다운로더 특성상(네트워크+쓰기 필수) 묶을수록 정상 기능이 먼저 죽기 때문이다.

### 6.2 로컬 권한 공격자를 막지 않는다

- `manifest.json`은 서명이 없고 0600 파일 권한에만 의존한다. 같은 사용자 권한 공격자의 변조·TOFU 첫값 오염은 막지 못한다.
- 메모리·런타임 변조, 디버거 부착에 대한 방어가 없다.

### 6.3 첫 수급은 신뢰한다 (TOFU의 전제)

bgutil TOFU 핀은 "첫 설치본이 정상"을 전제한다. 첫 수급 시점의 MITM·미러 오염은 막지 못한다. 완화책은 TLS(기본 검증 유지)와 공식 릴리스 고정뿐이다.

### 6.4 localhost 서비스는 무인증이다

POT 4416·pilot(옵션)은 루프백 바인딩 + 신원 대조까지만 한다.同一 PC任意 프로세스의 요청 자체를 인증하지 않는다.

### 6.5 OS 보호를 끄고 실행한다

macOS quarantine xattr을 제거(`strip_macos_quarantine`)하고 실행한다. Gatekeeper를 끄는 대신 서명·TeamID 확인을 넣지 않았으므로, 이 자리는 BtbN 체크섬 핀 + TOFU가 대신 메운다 — 동등하지 않음을 인정한다.

### 6.6 남은 상한 공백

길이 미상 스트림(미디어 본 다운로드·청크 m3u8)에 용량 상한이 없다. ENOSPC는 loudly 실패하지만, 디스크를 채우는 것 자체는 막지 못한다. DNS 리바인딩(공인 호스트명→사설 IP)도 막지 못한다 — normalize는 리터럴만 본다.

### 6.7 Windows 실기 미검증

보안 경로의 Windows 분기(Job Object·ACL·`CREATE_NO_WINDOW`)는 실기 검증 전까지 유보扱이다.

## 7. 새 코드를 짤 때 (운영 규칙)

1. 새 `subprocess` 스폰을 추가하면 `env=sanitized_spawn_env(...)`를 붙인다. OS 프로브라도 붙이는 쪽이 기본이다.
2. 새 URL 진입점을 만들면 `normalize_target_url`을 경유한다. 직접 fetch 금지.
3. 새 로그에 외부값·경로·토큰을 싣기 전에 마스킹 대상인지 확인한다(`--cookies`·`--proxy`·userinfo 선례).
4. 새 외부 수급을 추가하면 해시 출처(공식 체크섬 파일)를 먼저 확보한다. 없으면 fail-closed + TOFU를 기본 설계로 한다.
5. 새 파일 쓰기(특히 외부 메타데이터 기반 경로)는 `contain_in_dir`을 경유한다.
6. 새 localhost 서비스를 열면 adopted 전 신원 대조를 넣는다.
7. 보안 판정을 바꾸면 `tests/test_sec_residuals.py`에 회귀 테스트를 동반한다.

## 8. 이력

- 2026-10-12: 5대축 전수조사 Security 39점 (S-1~S-8 확정).
- 2026-10-13: 최종 채점 Security 100점.
- 2026-10-16: 보안 재감사 **95점** + 사각 G-1~G-8 확정 → Phase SEC 전량 해소. 본 보고서(`tasks/archive/20261016_SECURITY_REAUDIT_REPORT.md`, legacy 보존).
EOF
