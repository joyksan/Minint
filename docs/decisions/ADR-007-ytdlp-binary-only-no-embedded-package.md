# ADR-007: yt-dlp는 바이너리 subprocess로만 실행한다 (패키지 임베드 금지)

## Status
Accepted (구현 진행 중 — 15b/15c 남음)

## Date
2026-09-29

## Context
사용자가 계약을 명시했다:
> "앱이 쓰고 읽는 모듈은 항상 `writable_base()` 경로의 **바이너리**임.
> 맥, 윈도우, 둘 다. dev랑 프로즌도. (빌드에 동봉 안 함. 네트워크로 수급.)"

실측 결과 3중 중복이 있었다:
1. `.venv/site-packages/yt_dlp` — **실제로 실행** (`YoutubeDL()` 임베드)
2. `~/.chzzktube/bin/yt-dlp` — 버전 조회·수급만
3. `pyproject.toml` `yt-dlp==2026.8.19` — ①의 출처

**판정은 ②를 보고 실행은 ①을 한다.** ①과 ②의 버전이 갈라져도 아무도 모른다.

`ChzzkTube.spec`이 이미 "의존성 4종은 배포판에 동봉하지 않는다"를 선언하고 있었고,
node·bgutil은 이 계약을 지키고 있었다. **yt-dlp만 지키지 않았다.**

## Decision
1. **모든 환경에서 `.chzzktube/yt-dlp/yt-dlp` 바이너리만 실행/판정한다.**
2. **`.venv`의 `yt_dlp` 패키지 임베드를 금지한다** (P3-15b)
3. **`pyproject.toml`의 yt-dlp 의존을 제거한다** (P3-15c)
4. **빌드에 동봉하지 않고** 네트워크로 수급한다
5. 예외: `yt_dlp_plugins`(POT Provider 플러그인)는 exe 옆
   `yt-dlp/yt-dlp-plugins/`에 배치 — yt-dlp 공식 로더 경로

## Alternatives Considered

### 대안 A: 임베드 유지 + 바이너리는 갱신/표시용
- 장점: 코드 변경 최소, 프로세스 spawn 없음
- **거부**: 계약 위반. 그리고 ②가 아무도 쓰지 않는 죽은 데이터가 된다.
  실제로 `ensure_yt_dlp`/`yt_dlp_ok`/`upgrade_yt_dlp`가 **dead code**였다.

### 대안 B: 앱 내장 번들에 yt-dlp 동봉
- **거부**: 계약 위반("빌드에 동봉 안 함"). spec이 이미 이 결정을 내렸다.

### 대안 C: 진행 정보를 `progress_hooks` → `--newline` stdout 파싱
- 채택. `PROGRESS` 이벤트 규격을 유지해야 해 파싱이 필요하지만, 계약상 불가피.
  yt-dlp 공식 진행 출력(`[download]  12.3% of ...`)을 파싱한다.

## Consequences
- yt-dlp가 실제로 실행하는 코드는 `binary_only` 7곳 (P3-15b 대상):
  `workers/analyze_worker`, `workers/downloader`,
  `pipeline/target_downloader/{__init__,youtube_vod,flatten}`,
  `pipeline/live_recorder`, `ui/dialogs`
- **live_recorder는 상주 프로세스**라 spawn 패턴이 다르다 — 별도 설계 필요
- 쿠키 추출은 `--cookies-from-browser`로 위임 (브라우저 탐지 책임이 yt-dlp로 이동)
- `DownloadError` 예외 → stderr 파싱으로 대체해야 한다. **문자열 추측 금지**,
  `ErrorCode`로 정규화할 것 (기존 오류 분류 규칙 준수)

## 미결
- [ ] subprocess 계약(생성/종료/에러 전달) 세부 설계
- [ ] live_recorder 상주 프로세스 계약
- [ ] POT 플러그인이 yt-dlp에 붙을 때 경로(ADR-010 참조)

## 검증
`tests/test_ytdlp_binary_only.py`의 `TestNoEmbeddedImportRemains`가
**현재 9건을 RED로 유지**한다 — P3-15b/c의 완료 신호이며 xfail로
느슨하게 바꾸지 않는다. 느슨하게 만들면 계약 위반이 영영 드러나지 않는다.
