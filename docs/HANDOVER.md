# HANDOVER.md — Minint 프로젝트 대문 및 내비게이션 인덱스

> 이 문서는 Minint 프로젝트의 전체 구조를 조망하고 필요한 공식 문서로 안내하는 **통합 지도(Index Map)**입니다.  
> v4.0.0 아키텍처 개편에 따라 각 도메인별 세부 명세와 정책은 단일 책임 원칙(SRP)에 의해 `docs/` 하위 전문 문서로 분할 관리됩니다.

- **버전**: `v4.0.0` (기준선: 2026-10-18, split-run · OOM 환경으로 전량 실행 불가 — `a–c 484p / d–f+s 697p / g–i 67p / l* 110p / m–o 106p / q–z 755p / t–v 456p` 합산, ruff clean(touched files; pre-existing I001 잔존))
- **스택**: Python 3.12.14 (`.python-version` 고정) + PySide6 + yt-dlp + streamlink + FFmpeg + Node.js 22+
- **진입점**: `main.py` (`uv run python main.py`)
- **빌드**: PyInstaller (`Minint.spec`)
- **사용자 설정 파일**: `dl_config.json` (`writable_base()`에 저장, UTF-8 / indent=4)
- **의존성 상태 SSOT**: `manifest.json`이 의존성 상태와 마지막 성공 수급 provenance를 보유한다. `dl_config.json`은 사용자 설정만, `provision_manifest.json`은 제거된 레거시 기준이다.

---

## 🗺️ 문서 내비게이션 지도 (Documentation Map)

작업 목적에 따라 아래 해당 전문 문서를 먼저 열람하십시오.

| 도메인 | 대상 문서 | 주요 포함 내용 |
| :--- | :--- | :--- |
| **핵심 아키텍처** | [core_pipeline_architecture.md](architecture/core_pipeline_architecture.md) | 6대 계층 구조, 107개 계층 모듈 현황, 3계층 우회 파이프라인, 렌더링 엔진 정책 |
| **설계 철학 & 방향성** | [design_philosophy.md](architecture/design_philosophy.md) | **필독**: 계층 경계 WHY, 명명 3대 원칙, OCP 구현, 동시성/자가치유, 법적 방어선, 듀얼채널 관측성, 미해소 부채 로드맵 |
| **UI 및 시그널** | [ui_and_signal_map.md](architecture/ui_and_signal_map.md) | 모노스페이스 TUI 표준, 컴포넌트 구조, 기동 시퀀스, Worker↔UI 시그널 계약, `cfg`/`state` 데이터 구조 |
| **이벤트 버스 지도** | [event_bus_map.md](architecture/event_bus_map.md) | 13종 도메인 이벤트 규격, Pub/Sub 이벤트 버스 발행·구독 매핑 및 신호 흐름 |
| **의존성 수급 아키텍처** | [deps_architecture.md](architecture/deps_architecture.md) | 외부 바이너리(FFmpeg, Node.js, yt-dlp) 4단계 공급 파이프라인 및 플랫폼별 격리 전략 |
| **의존성 무결성 흐름** | [deps_integrity_flow.md](architecture/deps_integrity_flow.md) | manifest 기반 의존성 무결성 진단, 자가치유 4대 상태 전이(READY/FIRST_RUN/UPDATE/DAMAGE) 시퀀스 |
| **로깅 정책** | [LOGGING_POLICY.md](guides/LOGGING_POLICY.md) | 단일 태그 8자 조판, 16블록 선두 게이지, F12 `is_progress` 배제, ANAL 2줄 스펙 및 포맷 선택 제자리 갱신, 8대 로깅 철칙, 호출 지점 실측 기준선 SSOT. TAG 정식 집합(`TAG_DISPLAY` 필수 등록) 및 POT 게이트 F12 전용 격리 |
| **개발 가드레일** | [DEVELOPMENT_GUARDRAILS.md](guides/DEVELOPMENT_GUARDRAILS.md) | **필독**: 51개 불변식 전수, 하지 말 것(회귀 방지 사고 사례), 보안/성능 방어선, 파일 규칙 |
| **테스트 & 검증** | [TESTING_GUIDE.md](guides/TESTING_GUIDE.md) | CI 게이트, 스모크 하네스, 플랫폼 교차 검증, 테스트 자산 98개 모듈 현황, 5대 유지보수 원칙 |
| **릴리즈 & CI/CD** | [release-and-cicd.md](guides/release-and-cicd.md) | 버전 관리 절차(SSOT, `bump_version.py`), 체리피킹 원칙, 자동 업데이트, OS별 빌드 체크리스트 |
| **문서 명명 표준** | [document-naming.md](guides/document-naming.md) | `docs/` 및 `tasks/` 파일 명명 규격 및 생명주기 관리 규칙 |
| **plan 문서 작성 규격** | [plan_specification_guide.md](guides/plan_specification_guide.md) | `plan` 문서 파일 명명 규격 및 작성 표준 정의 |
| **커밋 메시지 작성 표준** | [docs/guides/commit-message-guide.md](guides/commit-message-guide.md) | 프로젝트의 모든 커밋 메시지에 대한 작성 표준 |
| **report 문서 작성 규쳑** | [docs/guides/report_specification_guide.md](guides/report_specification_guide.md) | Report 문서의 작성 표준 정의 |
| **라이선스 & 법적 고지** | [LICENSE](../LICENSE) · [THIRDPARTY.md](../THIRDPARTY.md) | 독점 소프트웨어 라이선스, PySide6 LGPL-3.0 §4(d)(1) 준수 고지, `--onedir` 빌드 정책, 제3자 라이선스 매트릭스 |

---

## 0. SSOT 참조 (Single Source of Truth)

중복 기록을 피하기 위해, 아래 사실은 **각 정본 문서 1곳**만 갱신합니다. 다른 문서는 링크로만 참조합니다.

| 사실 | 정본 (SSOT) | 비고 |
| :--- | :--- | :--- |
| 모듈 소유·계층 경계·이관/삭제 이력 | [core_pipeline_architecture.md](architecture/core_pipeline_architecture.md) | `core/` 순수성 가드: `tests/test_layering.py` |
| 코딩 규칙·불변식 (1–106) | [DEVELOPMENT_GUARDRAILS.md](guides/DEVELOPMENT_GUARDRAILS.md) | 가드레일 승격은 실측 1건당 1항 |
| 설계 철학·방향성 | [design_philosophy.md](architecture/design_philosophy.md) | |
| UI·시그널 계약 | [ui_and_signal_map.md](architecture/ui_and_signal_map.md) | |
| 이벤트 버스 규격 | [event_bus_map.md](architecture/event_bus_map.md) | |
| 의존성 수급·무결성 | [deps_architecture.md](architecture/deps_architecture.md) · [deps_integrity_flow.md](architecture/deps_integrity_flow.md) | |
| 테스트 기준선·검증 방법 | [TESTING_GUIDE.md](guides/TESTING_GUIDE.md) | split-run 측정 (OOM 환경) |
| 버전·릴리즈 이력 | [CHANGELOG.md](../CHANGELOG.md) + `scripts/bump_version.py` | |
| 작업 백로그·잔여 항목 | [tasks/todo.md](../tasks/todo.md) | |
| 의존성 상태 | `manifest.json` (런타임) | `dl_config.json`은 사용자 설정만 |

> **원칙**: 수치·규칙·모듈 경로를 다른 문서에 복제하지 말고 위 정본을 링크한다. 갱신은 정본 1곳에서만.

---

## 1. 프로젝트 개요

### 1.1 설계 철학 및 아키텍처 방향성 (Architecture & Readability)

- **Hyper-Minimalist Modern TUI Media Extractor**: OS 순정 GUI 요소를 배제하고, `fzf`·`lazygit` 감성의 모노스페이스 Flat TUI 레이아웃을 유지함.
- **도구의 순수성**: 미디어 추출 본연의 안정성과 속도에 집중함. 우회 로직은 단계적 폴백 원칙을 따름.
- **Zero Redundancy & Clean Termination**: 단일 라인 내 같은 의미의 단어/상태 중복 및 빈 컬럼 방지. 타임스탬프와 컬럼 조판은 말단 렌더러에서 1회만 수행함.
- **파일 및 모듈 크기 제한 (ADR-LOC)**: 단일 파일 1,000라인 초과 방지 및 단일 모듈 600~800 LOC 권장 가이드라인 준수. 인프라 모듈과 비즈니스 도메인의 혼재를 차단함.
- **명시적 디스패처/상태 모델 적용**: `control` 계층의 상태 관리 패턴을 다운로드 파이프라인과 오류 처리 등 시스템 전반으로 확대하여, 단순 if/else 대신 명시적 상태 머신(State Machine) 구조를 유지함.
- **Dependency Inversion (의존성 역전)**: 비즈니스 코어가 세부 구현(Infra, UI)을 참조하지 않는 단방향 계층 흐름 유지.

---

## 2. 기술 스택 및 디펜던시

| 항목 | 상태 / 규격 |
| :--- | :--- |
| **Python** | 3.12.14 (pyenv, `.python-version` 고정) |
| **패키지 관리** | `uv` (단일 진실 공급원: `pyproject.toml` / `uv.lock`) |
| **GUI 프레임워크** | PySide6 6.11.0 (LGPL-3.0, 동적 링크 — 소스 비공개 독점 배포 시 `--onedir` 필수) |
| **빌드** | PyInstaller `--onedir` 고정 ([LGPL §4(d)(1) 준수 전제조건](../THIRDPARTY.md)) |
| **FFmpeg** | 런타임 자동 수급 — `writable_base()/ffmpeg` 단일 경로 사용 (macOS Homebrew Bottle, Windows/Linux BtbN) |
| **Node.js 22+** | PO Token 서버 구동용 — 포터블 다운로드 단독 수급 |
| **yt-dlp** | `writable_base()/yt-dlp/`에 whl 해제 후 인프로세스 import (ADR-016) |
| **콘솔 폰트** | `CascadiaMono-VariableFont_wght.ttf` (프로젝트 루트, `theme.py` 단일 출처) |
| **히스토리 로그** | `<writable_base>/logs/minint_YYYY-MM-DD.log` (날짜별 append, 30일 보존, Thread-safe) |
| **스모크 하네스** | `smoke_test.py` — `QT_QPA_PLATFORM=offscreen` 지원, 1초 무결점 비동기 검증 |
| **라이선스** | 독점 소프트웨어 ([LICENSE](../LICENSE) · [THIRDPARTY.md](../THIRDPARTY.md)) |

---

## 3. 폴더 구조 및 경로 계약

### 3.1 기본 디렉터리 (Dev/Frozen 통일)

설정·로그·의존성은 모두 `writable_base()` **단일 루트**로 통합 관리됩니다.

| 경로/상수 | 소스(Dev) | PyInstaller (Frozen) | 용도 |
| :--- | :--- | :--- | :--- |
| `BASE_DIR` | 프로젝트 루트 | `sys._MEIPASS` | 번들 리소스·모듈 탐색 |
| `CONFIG_DIR` | `writable_base()` | `writable_base()` | `dl_config.json` 저장 (**동일**) |
| `CONFIG_FILE` | `<writable_base>/dl_config.json` | 동일 | UTF-8, indent=4 사용자 설정 파일 |
| `LOG_DIR` | `<writable_base>/logs/` | 동일 | 일자별 실행 로그 파일 보관 |
| `ICON_PATH` | `<BASE_DIR>/assets/icons/win/icon.ico` (macOS: `mac/icon.icns`) | 동일 (frozen 번들) | 창 아이콘 (플랫폼 자동 판별) |
| `writable_base()` | OS 표준 앱 데이터 경로 (`.../Minint`) | Windows: `%LOCALAPPDATA%/Minint`, macOS: `~/Library/Application Support/Minint`, Linux: `~/.local/share/Minint` | **앱 상태 단일 루트** (설정·로그·의존성) |

### 3.2 런타임 캐시 및 외부 구성요소 (`writable_base()` 하위)

| 디렉터리 / 파일 | 소유 및 용도 |
| :--- | :--- |
| `ffmpeg/bin/` | FFmpeg 실행 파일 및 `ffprobe` 배치 캐시 |
| `node/` | Node.js 22+ 포터블 런타임 및 npm 무결성 디렉터리 |
| `bgutil-ytdlp-pot-provider/` | PO Token 서버 소스 및 빌드 아티팩트 |
| `yt-dlp/` | yt-dlp whl 패키지 전개 디렉터리 (인프로세스 import 대상) |
| `dl_config.json` | 사용자 설정 SSOT. 의존성 상태는 `manifest.json`으로 분리 |
| `manifest.json` | 의존성 설치 상태·버전·채널·무결성 SSOT |
| `logs/` | 회귀 진단 및 디버깅을 위한 영구 로그 파일 |

> 상세한 경로 불변식과 원자적 파일 교체 정책은 [DEVELOPMENT_GUARDRAILS.md](guides/DEVELOPMENT_GUARDRAILS.md)를 참조하십시오.
