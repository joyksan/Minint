# TESTING_GUIDE.md — 테스트 자산 명세 및 검증 가이드

> **상위 인덱스**: [HANDOVER.md](../HANDOVER.md)  
> **현재 기준선**: 2026-10-18 · macOS · split-run (OOM 환경) · `a–c 484p / d–f+s 697p / g–i 67p / l* 110p / m–o 106p / q–z 755p / t–v 456p` (중복 가능) · ruff clean (touched files; pre-existing I001 잔존)  
> **관련 문서**: [DEVELOPMENT_GUARDRAILS.md](DEVELOPMENT_GUARDRAILS.md) │ [core_pipeline_architecture.md](../architecture/core_pipeline_architecture.md) │ [release-and-cicd.md](release-and-cicd.md)

---

## 1. 검증 워크플로우

- [ ] 0. **CI 게이트** (v4.0.0 갱신, A-MIRRORS에서 Mirrors 제거): `.github/workflows/test.yml`이 push(main)·PR에서 3개 job을 **병렬** 실행한다 — `Compile`(`compileall` 구문) · `Lint`(`uv run ruff check` 0건 래칫) · `Pytest`(offscreen 전체 테스트). 커밋 전 훅이 없으므로 **이 CI가 유일한 게이트**다. `mirrors/`는 추적하지 않는다(`.gitignore`) — 로컬·Drive용 산출물은 `uv run python scripts/sync_mirrors.py`로 재생성한다.
- [ ] 1. **py_compile**: 전체 소스 `uv run python -m compileall -q minint main.py scripts/` 통과 — CI `Compile` job이 수행
- [ ] 2. **smoke_test**: `PYTHONPATH=. uv run python scripts/smoke_test.py` 통과 (Windows PowerShell: `$env:PYTHONPATH="."; uv run python scripts/smoke_test.py`) — **로컬 전용, CI에 넣지 않는다**(v3.13.0 의도적 제외, 패키지 루트 인식을 위해 `PYTHONPATH` 필수). `MainWindow()` 안의 `QTimer.singleShot(500, _start_update_check)`가 발화하면 UpdateWorker가 스폰되어 **CI 러너에서 실제 네트워크 프로비저닝이 시작**되며, 발화 여부가 타이밍에 달린 비결정적 동작이 된다. 내용 자체는 `tests/test_window_initialization.py`(MainWindow 실생성 + 기동 부수효과 계수)와 `tests/test_ui_startup.py`가 이미 커버하므로 pytest의 하위집합이면서 불확실성만 더한다.
- [ ] 3. **기능 확인**: 실제 다운로드/분석/라이브 녹화 1회씩 정상 동작
- [ ] 4. **플랫폼 교차 검증**: 이 앱은 macOS/Windows에서 동작하지만, 개발 머신에서는 **타깃 플랫폼 전용 분기를 직접 실행할 수 없다**.
  - macOS 개발 시 Windows 전용 분기(`winsound`, `CREATE_NO_WINDOW`, `JobObject`, `AppUserModelID`, Windows 브라우저 쿠키 경로, Gyan ffmpeg 수급)는 **import 가드(`try/except`, `platform.system()`) 검증만 가능**하고 실제 동작 검증 불가.
  - Windows 개발 시 macOS 전용 분기(Homebrew ffmpeg, POSIX 신호) 역시 검증 불가.
  - **원칙**: 플랫폼 비의존 코드(분석/다운로드/포맷 로직)는 현재 머신에서 전부 검증. 플랫폼 의존 코드는 반드시 **해당 플랫폼에서 수동 확인** 필요.
  - **수동 테스트 체크리스트 (배포 전)**:
    - [ ] Windows: 종료 확인 다이얼로그 알림음 + 작업표시줄 반짝임, 완료 비프, AppUserModelID 아이콘 그룹핑
    - [ ] Windows: `CREATE_NO_WINDOW` 자식 창 억제, JobObject 프로세스 트리 정리
    - [ ] macOS: Homebrew ffmpeg 수급 경로
    - [ ] 양쪽: `python -c "import main, minint"` 임포트 성공

> 핵심: **"돌아간다" ≠ "양쪽 다 돌아간다"**. CI는 **ubuntu-latest + offscreen** 기준이며, Windows 전용 동작은 릴리즈 전 반드시 Windows 머신에서 직접 확인할 것. (macOS 개발자 로컬에서 pytest를 돌려도 CI 통과가 보장되지는 않는다 — 동일하게 통과할 뿐, 역은 성립하지 않는다.)

### 1.1 마무리 체크포인트

- **링크 깨짐 점검**: 모든 내부 링크(`§`, `§§`, `[링크](#anchor)`) 정상 동작. 앵커(`###`, `####`)와 문서 내 참조(`HANDOVER §x.y`, `CHANGELOG 2026-09-15`) 정합. `mirrors/` 미러는 `scripts/sync_mirrors.py`로 동기화.
- **체리피킹 요약**: PySide6 사용 모듈(`QtCore/Widgets/Gui/Core/DBus` 등)만 포함, 미사용 모듈(WebEngine/Multimedia/3D/Charts 등) `--exclude-module`로 제거. 빌드 크기 ~80-100MB → ~50-60MB (30-40%↓). 사용 모듈은 `grep -rn 'PySide6.Qt'`로 확인 후 갱신.
- **문서 동기화 완료**: `HANDOVER`·`CHANGELOG`·`README` 전체 동기화 완료. `mirrors/`는 추적하지 않으므로 `--check` 대상이 아니다 (로컬 재생성: `uv run python scripts/sync_mirrors.py`).

---

## 2. 테스트 자산 명세

> **v4.0.0 실측 현황**: `tests/` 디렉터리 내 Python 테스트 모듈 98개 운영 중. `scripts/smoke_test.py` 1초 무결점 하네스 포함.

### 2.1 주요 도메인별 테스트 자산 목록 (v4.0.0 기준선 — 2026-10-05 실측)

| 도메인 분류 | 모듈 경로 | 성격 | 핵심 검증 대상 및 계약 |
| --- | --- | --- | --- |
| **스모크 하네스** | `scripts/smoke_test.py` | 1 스크립트 | GUI/컴포넌트 인스턴스화, 3종 다이얼로그(`SettingsDialog`, `CookieSelectDialog`, `VerboseLogWindow`), 워커 생존(`_startup_coord._state`, `_pot_manager`), 모달 블로킹 방지 논블로킹 회수 |
| **테스트 공통·정합성** | `tests/conftest.py` | 픽스처 | `qapp`, `mock_config`, `tmp_path`, 격리 환경 설정 |
| | `tests/test_version_consistency.py` | 계약 검증 | 버전 단일 진실 공급원(SSOT) 정합성(config, pyproject, \_\_init\_\_, README, HANDOVER) 검증 |
| **다운로드·파이프라인** | `tests/test_download_pipeline.py` | 통합 | 다운로드 3계층 우회 파이프라인 엔드투엔드 흐름 |
| | `tests/test_download_completion.py` | 상태 머신 | 다운로드 정상 마감, 실패 처리, 후속 콜백 수명주기 |
| | `tests/test_pipeline_regressions.py` | 회귀 방지 | 파이프라인 회귀 방지, 옵션 주입 무결성 |
| | `tests/test_defect1_tv_fallback.py` | 단위/계약 | 유튜브 TV 클라이언트 폴백 및 `_make_ytdl_opts` 순정 단일 `auto` 위임 런타임 빌드 |
| | `tests/test_site_detector.py` | 단위 | 플랫폼(유튜브/치지직) 도메인 식별 및 URL 판별기 계약 |
| | `tests/test_progress_integration.py` | 통합 | 다운로드 진행률 동일 라인 제자리 갱신 및 포스트프로세서 훅 |
| **치지직·라이브 레코더** | `tests/test_chzzk_auth.py` | 단위/계약 | 치지직 인증/쿠키 만료 감지 시 `error_occurred` 시그널 런타임 방출 계약 |
| | `tests/test_chzzk_live.py` | 단위 | 치지직 라이브 상태 판정 및 HLS 스트림 파싱 |
| | `tests/test_chzzk_live_integration.py` | 통합 | 치지직 실시간 스트림 FFmpeg 로컬 경로 전달 및 리먹싱 통합 |
| | `tests/test_live_recorder.py` | 격리 검증 | 라이브 레코더 네임스페이스 격리, 스트림 종료 시 `log_success_info` 런타임 호출 |
| **분석기·게이트** | `tests/test_analysis_retry.py` | 단위/계약 | 비디오 분석 실패 시 지수 백오프 및 재시도 계약 |
| | `tests/test_analysis_timeout.py` | 단위 | 분석 단계 무한 대기 방어 및 타임아웃 처리 |
| | `tests/test_analyze_state.py` | 상태 머신 | `AnalyzeWorker` 상태 머신 및 포맷 선택 분기 |
| | `tests/test_url_gate.py` | 단위 | 사전 URL 유효성 검증 및 비정상 스킴 배치 차단 |
| | `tests/test_gate_state.py` | 상태 머신 | `GateState` 전이 및 의존성/POT 준비 완료 판정 |
| | `tests/test_gate_integration.py` | 통합 | UI 입력 활성화와 게이트 시그널 연동 |
| | `tests/test_gate_watchdog.py` | 타이머 검증 | 120초 게이트 2차 워치독 및 큐 자동 해제 |
| **POT·토큰·서버** | `tests/test_po_client.py` | 단위 | L0 순수 표준 라이브러리 기반 HTTP `/ping` 계약 |
| | `tests/test_pot_manager.py` | 수명주기 | `POTManager` 수명주기, 토큰 캐시, 백그라운드 프리웜 |
| | `tests/test_pot_server_timeout.py` | 예외 방어 | `npm ci` / `tsc` 빌드 타임아웃 방어 및 자원 회수 |
| | `tests/test_deps_bgutil_and_pot_fixes.py` | 통합 | bgutil 릴리스 파싱 및 POT 워커 상태 픽스 계약 |
| **프로비저닝·인프라** | `tests/test_provisioning_stdlib.py` | 통합 | 외부 바이너리(FFmpeg, Node.js) 무결성 검증 및 안전 전개 |
| | `tests/test_ffmpeg_resolver_contract.py` | 계약 검증 | FFmpeg 동적 릴리스 API 매핑 및 SHA-256 검증 |
| | `tests/test_ffmpeg_archive_contract.py` | 계약 검증 | FFmpeg 아카이브 압축 해제 무결성 및 바이너리 승격 |
| | `tests/test_deps_windows_loop.py` | 회귀 방지 | Windows 환경 의존성 무한 루프 방지 및 경로 정규화 |
| **제어기·상태 머신** | `tests/test_coordinator.py` | 상태 머신 | `StartupCoordinator` 의존성 검사, POT 보고, `READY` 발산 멱등성 |
| | `tests/test_fallback_watchdog.py` | 워치독 | `StartupCoordinator` 영구 잠금 계약 및 15초 폴백 워치독 검증 |
| | `tests/test_controller_no_duplicates.py` | 원자성 | `MediaController` 상태 전이(begin, cancel, skip, finish) 원자성 |
| | `tests/test_startup_gate_regressions.py` | 회귀 방지 | 기동 게이트 회귀 방어 및 레이스 컨디션 차단 |
| | `tests/test_context_lifecycle.py` | 수명주기 | 애플리케이션 수명주기 컨텍스트 및 리소스 할당 |
| | `tests/test_cleanup.py` | 자원 회수 | 워커 스레드 종료 및 좀비 프로세스 트리 정리 |
| **TUI·로그·UI** | `tests/test_log_console.py` | 렌더링 | 4컬럼 콘솔 조판, 렌더 클램프, ANSI 컬러 및 스트립 규격 |
| | `tests/test_log_regressions.py` | 회귀 방지 | `raw_log.raw` 단일 진입 및 TUI/F12 라우팅 회귀 방어 |
| | `tests/test_yt_logger_bridge.py` | 브리지 | yt-dlp 내부 로거와 Minint 로그 버스 연동 브리지 |
| | `tests/test_tool_log.py` | 로깅 | 도구 로그 격리 및 무출력 환경 방어 |
| | `tests/test_dialog_notice.py` | UI 무결성 | 설정/공지 다이얼로그 무결성 |
| | `tests/test_window_initialization.py` | UI 바인딩 | `MainWindow` UI 요소 배치 및 시그널 슬롯 바인딩 |
| | `tests/test_ui_startup.py` | 시퀀스 | 기동 이벤트 시퀀스 및 논블로킹 POT 자원 회수 |
| | `tests/test_media.py` | 제어 | 미디어 제어 및 UI 뷰 연동 |
| | `tests/test_utils.py` | 단위 | 공용 유틸리티 함수 무결성 |
| | `tests/test_v38_contracts.py` | 계약 검증 | 로깅 규격, CLI 빈 커맨드 계약, macOS Bottle 검증(플랫폼 가드) |
| **리브랜딩·빌드 계약** | `tests/test_build_spec_contract.py` | 계약 검증 | Minint.spec 빌드 명세 및 외부 번들링 배제 계약 검증 |
| | `tests/test_icon_contract.py` | 계약 검증 | 크로스 플랫폼 앱 아이콘 경로 계약 검증 |
| | `tests/test_sync_mirrors_orphans.py` | 정합성 | 코드베이스 자동 미러링 및 고아 파일 탐지·정리 계약 검증 |

---

## 3. 테스트 및 진단 자산 유지보수 9대 원칙

1. **100% Green 및 프로세스 종료 코드(Exit Code) 정합성 원칙**:
   - 모든 커밋과 PR은 `uv run pytest tests/` 및 `PYTHONPATH=. uv run python scripts/smoke_test.py` (Exit Code 0) 100% 통과를 유지해야 함.
   - 단 하나의 테스트 실패도 방치하거나 무단 비활성화(`@pytest.mark.skip` 무단 남발)하지 않는다.
   - **모든 독립 실행 스크립트(`scripts/`)는 단 하나의 결함이라도 탐지되면 반드시 `sys.exit(1)`을 반환**해야 한다. 결함을 화면에 출력하고도 프로세스가 `exit 0`으로 끝나는 무음 성공(Silent False-Green)을 영구 금지한다.

2. **런타임 및 시그널 직접 검증 원칙 (눈속임 테스트 영구 금지)**:
   - 소스코드 텍스트나 주석을 `inspect.getsource()` 또는 `read_text()`로 매칭하는 문자열 검사는 테스트가 아니다 (가드레일 §3-37).
   - 프로덕션 클래스와 전혀 무관한 자작 가짜 클래스(`class _View`)로 단언을 조작하는 인형극을 금지한다.
   - 반드시 실제 프로덕션 클래스의 인스턴스를 생성하고, 상태 머신 전이 및 Qt 시그널(`Signal.emit`) 방출을 실측 검증해야 한다.

3. **크로스 플랫폼 실행 및 인코딩 무결성 원칙**:
   - macOS 전용(Homebrew Bottle, Apple Silicon 전용 경로 등) 또는 Windows 전용(`CREATE_NO_WINDOW`, `JobObject`, 레지스트리 등) 로직을 테스트할 때는 반드시 `@pytest.mark.skipif(sys.platform != "...", reason="...")`를 명시한다.
   - 스크립트 내에서 타 OS 전용 CLI(예: macOS/Linux의 `lsof`, `kill -9`)를 무단 호출하지 않고, 플랫폼 독립적 추상화나 OS 분기 처리를 갖춘다.
   - **표준 입출력 인코딩 안전성 보장**: Windows 콘솔(CP949) 환경에서 유니코드(em-dash `—`, 특수 이모지 등) 출력 시 `UnicodeEncodeError`로 크래시되지 않도록 `sys.stdout.reconfigure(encoding="utf-8")`를 명시하거나 ASCII/CP949 호환 출력을 강제한다.

4. **스모크 하네스 비동기 생존 및 논블로킹 회수 원칙**:
   - `scripts/smoke_test.py`는 단순한 윈도우 인스턴스 생성을 넘어, 비동기 워커(`_startup_coord._state`, `_pot_manager`)가 크래시 없이 살아있는지 바인딩을 확인하고 이벤트 루프를 5회 이상 펌핑(`processEvents()`)해야 한다.
   - 테스트 종료 시 `MainWindow.close()`를 호출하여 `ExitConfirmDialog.exec()` 모달 창이 떠서 하네스가 영구 블로킹되는 일이 없도록, 워커 `cancel()` + `deleteLater()` + `processEvents()`로 1초 이내에 깨끗하게 리소스를 회수하고 프로세스를 종료한다 (가드레일 §3-38).

5. **하드 슬립 지양 및 결정론적 동기화 원칙**:
   - 테스트 코드 및 스크립트 내에 임의의 긴 `time.sleep()`(예: 1초 이상)을 배치하여 러너의 실행 속도를 늦추지 않는다.
   - Qt 이벤트 루프 펌핑(`QApplication.processEvents()`), `qtbot.waitUntil()`, 또는 명시적 조건 폴링 루프(타임아웃 상한 포함)를 활용하여 비동기 작업 완료를 결정론적으로 대기한다.

6. **비파괴적 프로빙 및 샌드박스 원복(Idempotent Sandboxing) 원칙**:
   - 프로브 스크립트가 결함 재현이나 heal 검증을 위해 손상 시뮬레이션을 수행할 때 **실제 프로덕션 의존성 자산(설치된 바이너리, 패키지 파일)을 영구 훼손(0바이트 방치 등)해서는 안 된다**.
   - 반드시 `tempfile.TemporaryDirectory` 격리 샌드박스를 사용하거나, 실제 자산을 조작할 경우 `try...finally` 블록에서 100% 무조건 원상 복구를 보장해야 한다.

7. **방어적 사전조건 및 실행 가능성 가드(Precondition Guard) 원칙**:
   - 로컬에 빌드 산출물(예: `build/main.js`)이나 바이너리가 부재할 때 `NoneType` 속성 접근 등으로 크래시하지 않아야 한다.
   - 사전 조건을 확인하여 정돈된 안내와 함께 SKIP(`exit 0`) 또는 FAIL(`exit 1`)로 명확히 마감해야 한다.

8. **구조화된 결과 직접 단언 원칙 (Anti-Log-Parsing Assertion)**:
   - 가드레일 §3-48(로그 표기 파싱 금지)을 준수하여, 로그 출력 문자열(`"0바이트" in log`, `"[OK]"` 등)을 파싱하여 통과/실패를 판정하지 않는다.
   - 함수나 컴포넌트가 반환하는 구조화된 객체(`ProvisionResult`, `DepSignal`), 열거형(`Gate`), 에러 코드(`ErrorCode`) 자체를 직접 단언해야 한다.

9. **레거시 고정 테스트 정리 원칙 (Legacy-Pinning Test Update)**:
   - 의도된 동작 변경(정책·가드레일 개정, C-리스트 감사 확정) 시 기존 테스트가 구 동작을 고정하고 있으면, 테스트를 우회·삭제·스킵하지 않고 **기대값을 새 계약에 맞게 갱신**한다 (선례: A9·A10의 기존 테스트 4건 spans 단언 갱신, 강제 삭제·skip 없음).
   - 전형적인 레거시 고정 패턴: F12 라인 이벤트 절단을 "원문 전량 손실"로 단언(`"전부 적재되지는 않는다"`), 뷰 트림(`truncate_for_full_log` 6줄/160자)을 파일 전량 손실로 서술, `msg <= 55`만 단언하고 `detail` 전량 단언 누락. 갱신 시에는 절단 대상(뷰)과 보존 대상(`detail`·파일)을 분리 단언한다 — TUI `msg`는 예산 내, F12 `detail`은 원문 전체.
   - 갱신 근거는 반드시 실측(실패 재현·감사 로그)으로 남기고, 해당 Task 항목에 테스트 파일·케이스명을 명시한다.

---

## 4. 스크립트(`scripts/`) 자산 결함 평가 6대 매트릭스

앱 직접 실행 없이 프로브/하네스로 핵심 로직을 점검하는 스크립트 자산 전수 평가 시 아래 6대 축을 기준으로 결함을 채점/분류한다:

| 평가 축 (Axis) | 핵심 검증 기준 | 위반 판정 기준 |
| :--- | :--- | :--- |
| **[C1] 실행 및 인코딩 무결성** | `uv run python scripts/<script>.py` 단독 실행 시 크래시 없이 끝까지 실행되는가? | Windows 콘솔 `UnicodeEncodeError`, 문법/타입 에러 즉시 실패 |
| **[C2] 크로스 플랫폼 이식성** | Windows 및 macOS 양 환경에서 안전하게 동작하는가? | `lsof`, POSIX signal 등 특정 OS 전용 CLI 하드코딩 시 실패 |
| **[C3] 단언 순수성 (Anti-Sham)** | 실제 런타임 객체와 계약을 검증하는가? | `read_text()`/`inspect.getsource()` 소스코드 검색 또는 가짜 뷰 조작 시 실패 |
| **[C4] 종료 코드 정합성** | 결함 발견 시 정확한 exit code를 반환하는가? | 결함 탐지에도 `exit 0`으로 종료되는 무음 성공(Silent Pass) 실패 |
| **[C5] 샌드박스 및 비파괴성** | 실행 후 로컬 환경을 오염시키지 않는가? | 파일 0바이트 방치, 좀비 프로세스 방치, 원복 실패 시 실패 |
| **[C6] 방어적 사전조건 가드** | 의존 자산 부재 시 우아하게 처리되는가? | 산출물 부재 시 `AttributeError`/`TypeError` 크래시 시 실패 |
