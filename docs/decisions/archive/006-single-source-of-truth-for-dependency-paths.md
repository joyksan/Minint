# ADR-006: 의존성 경로는 "정해진 한 곳만" 조회한다 (폴백 금지)

## Status
Accepted

## Date
2026-09-29

## Context
`~/.chzzktube/`에 deps를 어디에 둘지 여러 갈래가 동시에 존재했다. 실측 조사:

| 대상 | 이전 방식 | 문제 |
|---|---|---|
| yt-dlp | `bin/` 하드코딩 + manifest | P3-11 폴더 이동 즉시 분열 |
| ffmpeg | `bin/` 실패 → `os.walk` 재귀 탐색 | 깊은 경로(Cellar) 섞이면 엉뚱한 바이너리 |
| node | `node/` → `bin/` → `os.walk` 후보 누적 | 임시 디렉터리에 낡은 node가 남으면 그게 선택 |
| npm | 후보 4개 `any()` | "하나라도 있으면 OK" — 무결성 판정과 정반대 |
| bgutil | 폴더명 2개 파일에 하드코딩 | 하나만 고치면 조용히 갈라짐 |
| bgutil 산출물 | `manifest` + `built_server_js`(build/dist) | 판정과 실행이 다른 기준 |

사용자 정정: **"우선순위라는 건 존재해선 안 된다. 정해진 곳 딱 한 곳만
조회해야지. 안그럼 꼬여."**

동시에 `is_stale`(manifest SSOT)과 `check_deps`(exists)가 같은 파일 상태에 대해
서로 다른 답을 내는 분열이 이미 P3-8에서 해쳐 있었다(ffprobe만 지우면
is_stale=True / check_deps=OK). 우선순위 조회는 **정답이 여러 개**라는 뜻이고,
그만큼 "어느 쪽이 옳은지"를 실행해 봐야만 알 수 있다.

사용자가 또 경고했다: **"지금은 경로 일원화 작업(폴백 절대금지)이고,
폴더이름만 읽고 판정하게 만드는게 아니다."**

## Decision
1. **`MIRROR_REGISTRY`(resolver.py)가 설치 경로의 유일한 진리원.**
   - yt-dlp을 `bin/yt-dlp` → `yt-dlp/yt-dlp`로 이동 (ffmpeg/node/bgutil과 같은 관례)
   - `yt_dlp_path()`는 폴백 3단(manifest → bin/ → pylib) 전부 제거, registry만 조회
2. **`component_intact`(manifest.py)가 무결성의 유일한 진리원.**
   - `is_stale` = "셋을까?" (느슨하게), `component_intact` = "쓸 수 있는가?" (정확하게)
3. **폴백 = 재귀 탐색 = 금지.** `os.walk`로 "어디서든 찾으면 된다"는 코드는
   자기치유를 비활성화한다 — 파일 하나만 지워도 "다른 데서 찾으면 되니까"로 넘어가서
   **무결성 결함이 조용히 사라진다.**
4. **경로 출처를 registry 하나로 모은다.** `_ffmpeg_root()`, `_node_root()`,
   `server_home()`, `server_log_path()`가 각각 registry를 따른다.

## Alternatives Considered

### 대안 A: 우선순위 조회 유지 (manifest 우선, bin/ 폴백)
- 장점: 기존 환경 호환, 옛 설치본에서도 동작
- **거부**: 정답이 둘 이상이다. P3-11에서 하나만 고치면 "정상인데 실행 실패"가 된다.
  yt-dlp에서 이미 한 번 겪은 분열의 재현. 내가 실제로 이 way를 먼저 심었다가
  사용자가 정정했다(f165eb6 → d51298a).

### 대안 B: manifest가 진리원이고 실행도 manifest를 따른다
- 장점: 수급 위치가 그대로 기록됨
- **거부**: manifest 파일이 **이미 죽어 있었다**(ADR-009). SSOT는
  `dl_config.json`의 `deps`였다. 두 파일 값이 같아서 manifest가 SSOT처럼
  보였고, 나는 그 가정 위에 작업을 쌓았다 — 실측으로 잡았다.

### 대안 C: 폴더명만 읽고 존재하면 통과
- **거부**: 사용자가 명시적으로 경고. 무결성은 `component_intact`가 실체를 본다.
  **경로 일원화 ≠ 판정 완화.** 이 구분을 테스트에도 명시했다.

## Consequences
- 4개 의존성 모두 실행·판정·수급이 같은 상수를 본다
- 실기동 확인: ffmpeg/node/npm/yt-dlp/bgutil 모두 registry 경로와 일치
- P3-11(폴더 구조 완전 통일)의 선행 조건이 satisfied
- 주의: `MIRROR_REGISTRY`의 **키**(`ytdlp`/`bgutil`)는 앱 내부 식별자이고
  `install_rel_path`가 실제 경로다. 키와 경로를 혼동하지 말 것.

## 검증
`tests/test_ytdlp_binary_only.py` — 27 passed. registry 불일치·폴백·재귀 탐색을
**AST**로 고정한다. 문자열 grep은 주석·docstring·로그 문자열까지 걸어
오탐하거나 진짜 결함을 통과시킨다(실제로 둘 다 겪었다).
