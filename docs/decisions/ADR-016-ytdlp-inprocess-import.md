# ADR-016: yt-dlp는 파이썬 패키지로 import한다 (in-process)

## Status
Accepted (✅ 구현 완료 — 분석 14.4초 → 2.5초, 2026-09-30)

## Date
2026-09-30

## Context

[ADR-015](ADR-015-ytdlp-onefile-boot-not-signing.md)가 11.7초 지연의 원인을
규명했다. 남은 질문은 "그러면 무엇을 할 것인가"였다.

사용자가 히토미 다운로더의 방식을 제시했다:

> onefile 패키징 모델을 사용하면서도 subprocess로 외부 원파일 yt-dlp.exe를
> 실행하지 않고, writable_base에 저장된 yt-dlp 파이썬 패키지를 내부적으로
> 로드(Import)하여 호출 병목을 피한다. ffmpeg이나 aria2c 같은 순수 네이티브
> 바이너리만 subprocess로 직접 분리한다.

이 제안은 [ADR-007](../README.md)의 사용자 확정 계약
("yt-dlp는 바이너리 subprocess로만 실행")을 **정면으로 뒤집는다.**
그래서 사용자 승인을 먼저 받고 진행했다.

## 실측 — 무엇이 가능하게 만드는가

| 실행 방식 | 시간 |
|---|---|
| onefile subprocess (기존) | **14.4초** |
| in-process import | **2.5초** |

**5.8배.** 포맷 57개 동일 추출.

### 결정적 전제 조건 3가지

1. **순수 Python** — yt_dlp는 네이티브 확장 **0개** (실측).
   C 확장이 있었다면 ABI 태그가 갈라져 이 전략이 성립하지 않는다.
   배포물은 `py3-none-any` whl이라 **플랫폼·ABI 무관**하다.
2. **기존 인프라 재사용** — `ComponentType.PYTHON_PKG`(resolver.py:15)와
   `verify_python_pkg`(verifier.py)가 이미 yt-dlp용 주석과 함께 존재했다.
   `pylib_bootstrap`도 완전히 구현돼 있었고, "yt-dlp가 바이너리로 전환됐으므로"
   비활성화되어 있을 뿐이었다. **만들 것이 아니라 되살릴 것이었다.**
3. **판정 = 실행** — ADR-007이 없애려던 3중 중복(판정=바이너리/실행=패키지)을
   **같은 whl**로 통일한다. 같은 폴더에서 나오므로 갈라질 수가 없다.

## Decision

1. **yt-dlp를 `writable_base()/yt-dlp/`에 whl로 해제해 import한다.**
   - macOS   : `~/Library/Application Support/ChzzkTube/yt-dlp/`
   - Windows : `%LOCALAPPDATA%/ChzzkTube/yt-dlp/`
   - 컴포넌트 폴더(f ffmpeg·node·bgutil)와 **같은 깊이** — 경로만으로 성격을
     추론할 수 있어야 한다.
2. **ffmpeg·node·bgutil은 subprocess 유지** — 순수 네이티브라 이미 0.00~0.02초다.
   바꿀 이유가 없으면 바꾸지 않는다.
3. **진입점은 `main.py` 최상단**에서 `sys.path`에 주입한다.
4. **subprocess는 마이그레이션 안전망으로만** 남긴다. `.pylib`이 비면 쓴다.
5. **판정 로직을 앱 코드에 두지 않는다.** `import yt_dlp`는
   `infra/ytdlp_inprocess.py` **한 곳에서만** 한다.

## Contract Violation (P3-15b 미완료분 제거)

ADR-007이 "임베드 금지"라고 적었지만 **4개 파일에 `import yt_dlp`가 그대로
살아 있었다** — youtube_vod, live_recorder, dialogs, core/cookies. 이것은
venv의 yt_dlp를 집어삼켜 **판정과 실행이 갈라지는 구조**였다.
전부 인프라로 라우팅했다.

계약 테스트를 "금지"에서 "**단일 출처**"로 재정의했다. 허용 지점은
하드코딩 목록 대신 로더의 `__file__`에서 역으로 얻는다 — 로더가 바뀌어도
테스트가 자동으로 따라가므로 목록이 뒤처지지 않는다.

## 부수 수리 — 유실 옵션 복구

`opts_to_args()`의 `_SCALAR`/`_FLAGS` 변환표에 없는 키는 **조용히 버려졌다.**
그래서 `extractor_args`(PO 토큰·매니페스트 스킵)·`js_runtimes`(EJS)·
`ffmpeg_location`이 **전부 no-op**이었다. in-process 경로는 이들을
**그대로 전달**하므로 복구된다.

특히 `po_token`·`visitor_data`는 `_APP_ONLY`에도 없어서 **유실**이었다
(폐기가 아니라 버림이라 F12에도 안 남음). 서명 옵션을 넣었다고 믿는
구조였고, 차단된 영상의 증상을 설명하지 못했다.

## 자가치유

`probe()`가 3단계로 판정한다 — `NOT_INSTALLED` / `CORRUPT`(부분 해제) /
`IMPORT_FAILED`. **성공은 캐시하고 실패는 캐시하지 않는다** — 재수급 직후
같은 프로세스에서 복구돼야 하기 때문이다.

sha256은 수급 계층(`Verifier`)의 몫으로 남겼다. 로더에서 중복하면 두 개의
진실이 생긴다(ADR-006과 같은 원리).

## Consequences

**좋음**
- 분석 14.4초 → 2.5초 (5.8배)
- 판정 = 실행 단일 출처 (3중 중복 제거)
- PO 토큰·EJS 옵션이 실제로 전달됨 (유실 복구)
- ABI 무관 — 어디서 빌드해도 동작

**주의 — 2차 경로의 대가**
subprocess로 떨어지면 PO 토큰·EJS가 전달되지 않는다(`opts_to_args` 경유).
그래서 F12에 근거를 남긴다 — 조용히 느려지는 것이 보이는 것보다 낫다.

**주의 — `.venv` 잔여**
pyproject에서 yt-dlp 의존을 제거했으므로 `uv sync`로 venv를 정리해야 한다.
남아 있으면 venv 사본이 sys.path에 남아 단일 출처가 깨질 수 있다.

## Related
- ADR-007: yt-dlp binary-only 계약 (← 이번 ADR이 supersede)
- ADR-015: 11.7초 지연의 원인 규명 (onefile 부팅)
- ADR-017: 4상태 판정 SSOT (probe 폐기 포함)