# ADR-008: POT 토큰은 플러그인 하이브리드로 얻는다 (앱이 서버를 소유)

## Status
Accepted (구현 미착수 — 선행 조사 완료)

## Date
2026-09-29

## Context
현재 POT(PoToken)를 얻는 방식은 `client_opts._apply_pot_opts` + `po_client`의
**직접 HTTP 주입**이다. 이 방식의 결함 3개:

1. **클라이언트 추측** — 앱이 쿠키 유무로 `web` vs `web_embedded`를 *추측*한다.
   실제 체인은 `visionos → tv → web_embedded → web`. 주석에도
   "client_used 삭제 — 아무 정보도 담지 못했다"로 남아 있다.
2. **visitor_data 수동 주입** — 이미 한 번 깨진 자리.
3. **조용한 실패** — `except: pass` 후 토큰 없이 진행 → 403 → "회전 실패"로 표면화.

사용자 직관이 맞았다: **yt-dlp의 PO 요청에는 오판이 없다.** 필요한 순간에 요청한다.

설계자가 혼동했던 지점(초기 기록): "`bgutil-ytdlp-pot-provider`가 없다"고 단정했다.
**틀렸다.** `~/.chzzktube/bgutil-ytdlp-pot-provider/plugin/yt_dlp_plugins/extractor/`에
실재한다(수급 대상이므로 pip에 있을 이유가 없다 — `pyproject`에 없다는 것만 보고
판정한 것이 실수였다).

`getpot_bgutil_http.py`를 읽으니 책임 분담이 명확해진다:
- `@register_provider`로 등록, `DEFAULT_BASE_URL = 'http://127.0.0.1:4416'`
- `_check_server_availability` — 60초 캐시로 `/ping` 확인
- **서버를 띄우지 않는다.** GET/POST만 한다.

## Decision
하이브리드 — **플러그인은 최적화이지 전제조건이 아니다.**

| 책임 | 주체 | 이유 |
|---|---|---|
| 토큰 획득(클라이언트·세션바인딩) | **플러그인** | yt-dlp만 정확히 안다 |
| 서버 기동·수명주기 | **앱**(`POTManager`) | 한 곳에서 소유 |
| 장애 감지·보고 | **앱** | 플러그인 안에서 실패하면 소리침 |

`POTManager`는 이미 `pot_status_changed` / `pot_finished` 시그널을 갖고 있다 —
**새 기둥 없이** 이벤트 배선을 붙일 수 있다.

플러그인은 yt-dlp 공식 경로인 exe 옆 `yt-dlp/yt-dlp-plugins/`에 배치한다
(`yt_dlp/plugins.py` `default_plugin_paths()` → `_get_package_paths(
get_executable_path(), containing_folder='yt-dlp-plugins')`).
단일 루트 요구와 일치한다. 임베드였다면 `sys.path` 스캔에 의존해야 했고
그때는 `.venv` 밖이 불가능했다.

## Alternatives Considered

### 대안 A: HTTP 직접 주입 유지
- **거부**: 클라이언트 추측·visitor_data 수동 주입·조용한 실패가 그대로 남는다.

### 대안 B: 플러그인이 서버까지 띄운다
- **거부**: 서버 수명이 플러그인 안에 갇히고, yt-dlp 프로세스 종료와 함께
  서버도 죽는다. 앱이 소유해야 관측 가능하다.
  (README상 플러그인은 4416에 GET만 하는 구조)

### 대안 C: plugin 패키지를 PyInstaller에 동봉
- **거부**: "빌드에 동봉하지 않는다"는 계약. 게다가
  `ChzzkTube.spec`의 `_plugin_dir()`는 **현재 항상 `None`**을 반환하고
  조용히 넘어간다 — "플러그인을 동봉한다"는 주석과 실제 빌드 결과가 다르다.
  P3-1에서 이미 한 번 해치른 유형(읽는 코드가 없는 데이터 동봉)이므로
  플러그인이 실제로 들어오기 전까지 이 주석은 거짓말이다.

## Consequences
- `client_opts._apply_pot_opts` 삭제 (클라이언트 추측·visitor_data 주입 제거)
- `po_client.fetch_po_token` 삭제 (플러그인이 대신)
- `pot_server.clean_stale_plugin()` **삭제** — 자기 자신을 지우게 된다
- **이중 주입 위험**: 지금 `po_client`이 직접 HTTP를 부르고 있다. 플러그인을
  배선하면 같은 서버에 두 경로가 붙는다 → 토큰 충돌
- Windows 검증 필요: `pyproject`·`uv.lock`·`.venv` 어디에도 플러그인 없음.
  exe 옆 경로에 실제로 로드되는지는 **아직 실행으로 검증하지 않았다**

## 미결 (P3-15b와 함께 결정)
- [ ] 플러그인 부재 시 폴백: HTTP 경로를 남길지, 실패를 명시할지
- [ ] 플러그인 미로딩 감지 → `POTManager`가 서버 기동 → 1회 재시도
      (기존 `pot_retry_pending` 재활용 — 새 상태 변수 만들지 말 것)
- [ ] 플러그인 배포 방식: 수급 zip(`ComponentSpec` 항목 추가) / 직접 작성
- [ ] spec의 조용한 실패 제거 — `_plugin_dir() is None`일 때 경고 (선행)
- [ ] 계약 테스트 — 클라이언트 추측 코드가 코드베이스에 0건

## 실측 기록
앱 첫 실행 후 ready 상태에서 확인한 사실:
- `plugin/yt_dlp_plugins/extractor/` — 소스 3파일 존재 (`getpot_bgutil{,_http,_script}.py`)
- `server/build/main.js` — **빌드 산출물이 존재한다** (5536B).
  이전에 "없다"고 보고한 건 앱을 실행하기 전 상태였다.
- 플러그인은 **exe 옆이 아닌 bgutil 저장소 안에 있다.** 배선이 아직 없다.
