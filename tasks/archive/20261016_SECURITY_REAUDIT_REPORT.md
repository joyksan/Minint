# 보안 재감사 리포트 (Security Re-audit Report)

> **[LEGACY — 2026-10-16 종결]** 본 보고서의 지적 전량(S 재감사 잔류 3건 +
> 신규 사각 G-1~G-8)은 `e10dbb38`·`22ee9f5c`로 수리 완료되어 Phase SEC가
> 닫혔다. 현행 보안정책은 `docs/guides/SECURITY_POLICY.md`를 본다.
> 본 문서는 사후 추적용으로만 보존한다.

> **일자**: 2026-10-16, **베이스라인**: `4cbcc094`
> **조사 목적**: 5대축 보안축(S-1~S-8 + S-2b) 잔류 여부 재실측 및 S-1~S-8이 커버하지 못하는 보안 영역(G-1~G-8) 확정
> **방법**: 동일 루브릭 (P0 −15 / P1 −8 / P2 −3 / P3 −1, 바닥 0점). 항목별 file:line 코드 증거 확인.
> **수리 현황**: 보안축 전회 100점(`20261013_5AXIS_FINAL_REPORT.md`) → **이번 95점** (90+ 유지)

---

## 1. 종합 요약 (Executive Summary)

보안 9항목을 현재 코드에 재대조한 결과 7항목 PASS, 2항목 PARTIAL 잔류로 **95점**이다. 잔류는 S-3 SERVER 면제(P2)와 S-7 타임아웃 1곳 누락·S-1 최종방벽 부재(P3 2건)이며, 모두 전회 채점 이후 발생한 회귀가 아니라 **전회가 해제 판정한 설계상 잔류의 재확인**이다. 별도로 S-1~S-8 바깥의 사각 8건(G-1~G-8)을 확정했다. 즉시 수리분은 G-1·G-5·G-7(합계 5줄 내외)이며 나머지는 설계 손질로 별도 계획한다.

### 전수조사 통계 요약

| 분류 | 항목 수 | 심각도 | 상태 |
|---|---|---|---|
| S 재감사 PASS | 7 (S-1·S-2·S-2b·S-4·S-5·S-6·S-8) | — | 유지 (S-1은 P3 관찰 1건) |
| S 재감사 PARTIAL | 2 (S-3·S-7) | P2 1·P3 1 | 잔류 확정 |
| 신규 사각 | 8 (G-1~G-8) | P1 2·P2 4·P3 2 | 확정 (G-1·G-5·G-7 즉시 수리) |
| 인벤토리 | shell=True 0건·CERT_NONE 0건·ZipSlip 방어 유지 | — | PASS |

---

## 2. 판정 기준 및 심각도 (Classification & Severity)

5대축 동일 루브릭을 따른다: P0 −15 / P1 −8 / P2 −3 / P3 −1, 바닥 0점, PARTIAL 전액 감점 유지.

---

## 3. S 재감사 세부 분석 (Detailed Analysis)

### S-1 [P0] 메타데이터 경로 탈출 — PASS (P3 관찰 −1)

* **대상**: `minint/pipeline/target_downloader/naming.py:14-27`, `minint/pipeline/live_recorder_handler.py:61-73`, `minint/sites/chzzk_downloader.py:445-457`
* **실측**: `sanitize_path_part` SSOT가 라이브 title/uploader/id와 치지직 title/cid/chan/date 전부에 적용됨을 확인. `..`·숨김파일은 `strip(" _.")`+폴백으로 차단된다.
* **잔류(P3)**: 조치원안의 최종방벽 `Path(out).resolve().is_relative_to(dl_dir)` 가드가 저장소 전체 0건. 살균 단독 방어이므로 defense-in-depth 관찰로 −1.

### S-2 [P0] TCP eval 백도어 — PASS

* **대상**: `minint/ui/main_window.py:2292-2322`
* **실측**: 이중 게이트(`MININT_ENABLE_PILOT=1` + `not frozen`) 유지, 프로덕션 기본 OFF.

### S-2b [P1] 게이트 뒤 eval 잔류 — PASS

* **대상**: `scripts/app_pilot_hook.py:163-166`
* **실측**: eval 분기 삭제 확인, 실행코드 `eval(` 0건 (残 `prof_tickstorm.py:1` docstring 언급のみ).

### S-3 [P1] 무해시 수급 — PARTIAL (P2 −3)

* **대상**: `minint/infra/provisioning/executor.py:691-711`, `planner.py:294-300`, `components_registry.py:125-145`
* **실측**: BINARY/PYTHON_PKG fail-closed + BtbN `checksums.sha256` 핀은 양호. 단 **SERVER(bgutil)만 명시적 면제** ("소스 체크섬을 배포하지 않는다"). `npm ci --ignore-scripts`(`pot_server_service.py:581`)로 postinstall은 차단되나 소스 자체는 무검증이다.

### S-4 [P1] 쿠키 평문 덤프 — PASS

* **대상**: `minint/infra/ytdlp/pinned_cookies.py:105-163`, `runner_service.py:466`
* **실측**: 점경계 화이트리스트·전용dir 0700/파일 0600·호출마다 덮기+종료시 정리·`/tmp` 경로 소멸·`extract_cookies` 삭제 전부 확인.

### S-5 [P1] bare ffmpeg — PASS

* **대상**: `minint/sites/youtube_vod.py:129-137`, `live_recorder_handler.py:132-138,215-220`
* **실측**: bare `"ffmpeg"` Popen 0건. `ffmpeg_bin()`/`ffprobe_exe()` 절대경로 + `timeout=20` 확인.

### S-6 [P2] TOCTOU·쿠키로깅 — PASS

* **대상**: `live_recorder_handler.py:240-249`, `runner_service.py:166-175`
* **실측**: 동디렉토리 `mkstemp`(0600) + `--cookies ***` 마스킹 확인.

### S-7 [P2] 킬·타임아웃 — PARTIAL (P3 −1)

* **대상**: `minint/infra/pot_server_service.py:254-323,339-361`
* **실측**: 전역 `timeout=` + `_is_own_server_cmd` bgutil 대조 양호. 단 **1곳 누락**: `reap_bgutil_orphans`의 `ps` 호출(`:347-349`)에 `timeout` 없음.

### S-8 [P3] 응답 상한 — PASS (관찰)

* **대상**: `sites/chzzk_api.py:12-22`, `live_recorder_handler.py:231-235`, `media/fetch.py:15`, `pot_server_service.py:652-659`
* **실측**: API/m3u8 5MB·썸네일 10MB·미디어 50MB·POT 100MB 확인. `_fetch_btbn_checksums`(`components_registry.py:141-145`)만 무제한 read이나 수KB 텍스트+timeout이라 감점 제외·관찰 기록.

### 스코어보드

| 축 | 전회 | **이번** | 내역 |
|---|---|---|---|
| Security | 100 | **95** | S-3 P2(−3) + S-1 P3(−1) + S-7 P3(−1) |

---

## 4. 신규 사각 G-1~G-8 (Gap Analysis)

S-1~S-8은 "실행·파일·쿠키·프로세스·응답크기" 축에 집중되어 아래 8영역이 비어 있다.

| ID | 영역 | 급 | 근거 | 조치 |
|---|---|---|---|---|
| G-1 | 입력 URL 스킴 allowlist 부재 | P1 | `url_normalizer.py:102-108` 비유튜브 원본 통과. UI 게이트(`controller.py:20-41`)는 http/https+알려진 도메인을 강제하나, `normalize` 직접 호출 4곳(`analyzer.py:278` 등)은 스킴 무제한 | **즉시**: `normalize` 단일 초크에 스킴 게이트 |
| G-2 | manifest 무서명 신뢰 | P1 | `manifest.py:427-452`가 같은 manifest 안 해시와 대조(자기참조). 변조 시 heal이 `verify_binary`(`verifier.py:62-71`, 검증=실행)로 악성 바이너리 직접 실행 | 별도: 0600+소유자 확인 (서명은 과함) |
| G-3 | localhost 무인증 서비스 | P2 | POT 4416(`po_client.py:19-20`) 상시 무인증. pilot은 게이트 뒤이나 켜지면 무제한 | 별도: 포트 토큰·랜덤 포트 |
| G-4 | 원격 JS 실행 무격리 | P2 | EJS/PO 챌린지 JS를 node에서 실행. S-3은 출처만 보고 실행 격리는 없음 | 별도: 샌드박스 계획 |
| G-5 | 플러그인 경로 env override | P2 | `config.py:373-375` `MININT_YTDLP_PLUGINS_DIR`로 코드 로딩 경로 변경 가능 (frozen 포함). `MININT_YTDLP_DIR`(`:352-354`) 동일 패턴 | **즉시**: frozen 무시 (S-2b 패턴) |
| G-6 | Gatekeeper 무력화 후 실행 | P2 | `os_platform.py:91-101` quarantine 제거 후 버전문자열 검증만. 서명·TeamID 확인 없음 | 별도 |
| G-7 | 프록시 자격증명 평문 로깅 | P3 | 마스킹이 `--cookies` 전용(`runner_service.py:166-178`). `--proxy`(`:222`) 값은 F12 평문 | **즉시**: 마스킹 목록에 `--proxy` 추가 |
| G-8 | 디스크·해제 폭탄 상한 없음 | P3 | 본 다운로드(`downloader.py:215-223`)·플리 항목 수·해제 크기 무제한 (S-8은 응답 read만) | 별도: 상한+여유공간 확인 |

---

## 5. 정비 로드맵 (Action Items)

| 우선순위 | 작업 | 대상 | 상태 |
|---|---|---|---|
| 즉시(합산 5줄) | G-1 스킴 게이트 + 회귀 테스트 | `core/url_normalizer.py`, `tests/test_url_normalizer.py` | 대기 |
| 즉시(합산 5줄) | G-5 frozen env 무시 + 회귀 테스트 | `foundation/config.py` (2곳) | 대기 |
| 즉시(합산 5줄) | G-7 `--proxy` 마스킹 + 회귀 테스트 | `infra/ytdlp/runner_service.py` | 대기 |
| P3 2건 | S-1 최종가드 2곳·S-7 `timeout=5` 1곳 | `live_recorder_handler.py`, `chzzk_downloader.py`, `pot_server_service.py` | 대기 |
| 설계 | S-3 bgutil 릴리스핀·G-2·G-3·G-4·G-6·G-8 | 별도 계획 | 대기 |

---

## 6. 최종 검증 결과 (Final Verification)

* 스코어보드: Security **95점** (90+ 유지). 산식: 100 − 3(S-3 P2) − 1(S-1 P3) − 1(S-7 P3).
* 잔류 3건은 전회 이후 회귀가 아닌 전회 해제 판정의 설계상 잔류 재확인이다.
* G-1·G-5·G-7 수리 후 별도 검증 결과를 후속 커밋에 기록한다.
