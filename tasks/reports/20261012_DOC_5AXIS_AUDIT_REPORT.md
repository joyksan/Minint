# 문서 5대축 전수조사 리포트 (Documentation 5-Axis Full Scan Report)

> **문서 상태 및 일자**: 초안 (미조치, 실측 검증용), 2026-10-12
> **실측 베이스라인 커밋**: `65868c2` (`feat(entry): fixed-disabled rows for live and unreachable`, `main` 브랜치)
> **스냅샷 표기**: 이하 모든 `doc:line`·`file:line`·수치는 별도 표기가 없는 한 `@65868c2` 블롭 기준.
> **조사 대상**: 활성 마크다운 문서 28개 (총 9,548 LOC / 741 KB: 루트 `README.md`, `CHANGELOG.md`, `AGENTS.md`, `THIRDPARTY.md`, `docs/` 17개, `tasks/` 활성 7개) 및 아카이브 링크 타깃
> **조사 목적**: 코드베이스(`65868c2`)와의 1:1 교차 대조를 통한 문서 5대축(Correctness / Readability / Architecture & Link Wiring / Governance & Security Truth / Agent Context Efficiency) 엄격 정량평가, 참조 링크 배선 전수 검증, 거짓 진술·레거시 서술·장황한 서술 적발, 현시점 앱 지향점과 실제 TUI 출력/런타임 동작 명세 확립
> **수리 현황 및 기준선**: 미수리 (병렬 세션 보호를 위해 순수 Read-Only 검증 수행). `.skills/` 하위 33개 경로는 로컬 디스크 실존 확인 완료(`.gitignore:47` 로컬 스킬 디렉터리).

---

## 1. 종합 요약 (Executive Summary)

스냅샷 커밋 `65868c2` 기준으로 저장소 내 모든 활성 문서를 코드베이스와 전수 대조한 결과, **문서 5대 축 종합 평균 점수는 27.2 / 100점**을 기록했다. 구체적 사실 주장 318건을 검증하여 **거짓 진술(코드와 정면 모순) 18건**, **레거시 서술(폐기·피봇된 구버전 유물) 14건**, **깨진 마크다운 링크 12건**, **깨진 인라인 경로·절(`§`) 참조 32건**을 확정했다.

가장 치명적인 문제는 최근 아키텍처 피봇(`9851c82f` 단일 콘솔 뷰포트 복원 및 독립 위젯 퇴출, `1dd6030` 5-워커 동시성 상향, `15d36c2` YT 분석 시 병렬 POT 예열, `5e71a85` 침묵 워치독 전환, `65868c2` 인라인 피커 고정-비활성 행)이 핵심 SSOT 문서(`DEVELOPMENT_GUARDRAILS.md`, `core_pipeline_architecture.md`, `LOGGING_POLICY.md`, `deps_integrity_flow.md`, `README.md`)에 반영되지 않아, **같은 문서 안에서 신·구 규격이 정면 충돌하고 에이전트 온보딩 시 잘못된 코드를 생성하게 만드는 컨텍스트 오염(Context Poisoning)** 이 발생하고 있다는 점이다.

### 1.1 문서 5대 축 정량평가 스코어보드 (Quantitative Scoreboard)

* **채점 산식**: 축별 100점 만점 출발 / **P0 −15점, P1 −8점, P2 −3점, P3 −1점** (바닥 0점).
* **실측 정정 반영**: `docs/guides/AGENT_SKILLS.md`가 참조하는 `.skills/...` 33개 경로는 `.gitignore` 대상이나 로컬 디스크에 전수 실존(Missing 0건)함을 확인하여 깨진 경로 감점에서 제외했다.

| 평가 축 (Documentation Axis) | 점수 (100점) | P0 (−15) | P1 (−8) | P2 (−3) | P3 (−1) | 핵심 특징 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **1. Correctness & Factuality**<br>*(거짓 진술 · 레거시 서술)* | **0**<br>*(원점수 −97)* | 6 | 9 | 11 | 2 | 거짓 진술 18건, 레거시 서술 14건. 폐기된 72px 위젯 카드·4컬럼 `│` 로그·`.exe` yt-dlp·삭제된 모듈 3종을 현행으로 기술 |
| **2. Readability & Anti-Bloat**<br>*(장황한 서술 · 중복 · 거품)* | **37** | 2 | 3 | 2 | 3 | 활성 문서 741KB 중 45~70%가 제거 가능한 거품. 가드레일(64KB)의 디버깅 일기장화, 6개 문서 간 복붙 중복, `:라인번호` 80+곳 하드코딩 |
| **3. Architecture & Link Wiring**<br>*(참조 링크 배선 · SSOT 모순)* | **1** | 3 | 5 | 4 | 2 | 마크다운 링크 12건 깨짐, 인라인 경로/절 참조 32건 불능, 0바이트 ADR 방치 및 번호 충돌, 아카이브 파일명 `U+200E` 오염 |
| **4. Governance & Security Truth**<br>*(보안 선언 vs 실제 코드 괴리)* | **40** | 2 | 3 | 2 | 0 | Zero-Trust·`writable_base()` 독점 선언과 달리 프로덕션 로컬 TCP `eval()` 백도어 기동 및 `/tmp` 전 도메인 평문 쿠키 덤프, `TTL=30s` 허위 명세 |
| **5. Agent Context Efficiency**<br>*(탐색성 · 컨텍스트 오염 방지)* | **58** | 1 | 3 | 1 | 0 | 핵심 5대 온보딩 문서만 150.1KB(~60,000 토큰). 문서 정독 시 퇴출된 클래스·구형 로그 포맷을 사용하게 만드는 Context Poisoning |
| **합계 / 평균** | **27.2** | **14건** | **23건** | **20건** | **7건** | 총 **64건** (즉시 수리 대상 P0 14건 / 단기 수리 대상 P1 23건) |

---

## 2. 판정 기준 및 심각도 (Classification & Severity)

* **P0 (High/치명적, −15점):** 즉시 수리 대상. 코어 아키텍처·불변식에 대한 명백한 거짓 진술, 문서 간 SSOT 정면 모순, 보안/무결성 방어선에 대한 허위 기술, 에이전트가 읽으면 즉시 깨진 코드를 작성하게 되는 컨텍스트 오염.
* **P1 (High/심각, −8점):** 다음 패치 수리 권장. 깨진 마크다운 참조 링크, 삭제·이동된 모듈/플랜 인용, 문서 내 신·구 규격 혼재, 대규모 교차 중복 및 라인 번호 하드코딩 드리프트.
* **P2 (Medium/중간, −3점):** 정리 대상. 모듈 수·테스트 통과 기준선 등 스냅샷 수치 정체, 미이관 완료 지시서(`tasks/directions/`), 파일명 비가시 유니코드(`U+200E`) 및 명명 규칙 위반, 허브 미연결 고아 문서.
* **P3 (Low/개선, −1점):** 오탈자(`명문화한다.ㅎ`, `규쳑`), LLM 인용구 아티팩트(`[cite: 1, 2]`), 경미한 표기 불일치.

---

## 3. 결함 유형별 세부 분석 (Detailed Analysis by Axis)

### 3.1 Axis 1: Correctness & Factuality (정확성: 거짓 진술 및 레거시 서술 — 0 / 100점)

* **전수 대조 지표**: 검증한 구체적 사실 주장 **318건** 중 **거짓 진술 18건**, **레거시 서술 14건**, **존재하지 않는 모듈·심볼 인용 19건** 적발.

#### **[DC-1] [P0 | 거짓/레거시] 가드레일 #77의 전면 허위화 (폐기된 72px 위젯 카드 및 동시성 2 강제)**
* **대상 문서**: `docs/guides/DEVELOPMENT_GUARDRAILS.md:306-315` [P0]
* **문서 서술**:
  > `#77. 다중 다운로드 워커 풀 및 TaskCardWidget UI 불변식: 동시 다운로드 상한(max_concurrent, 기본 2) ... 4줄 고정 높이 72px 레이아웃 유지(setFixedHeight(72)), 스크롤 영역(TaskListView) 내 안착 ... 기호 버튼: ▷, ❙❙, ↗, ▶, ✕`
* **실제 코드(`65868c2`)**:
  1. `minint/control/task_manager.py:55`는 `max_concurrent: int = 5` (`1dd6030`에서 상향).
  2. `9851c82f` 피봇으로 `TaskListView`/`TaskCardWidget` 독립 위젯은 전면 배제되었고, `minint/ui/task_card_text.py:35-44` 및 `task_card_console.py:26-34`를 통해 단일 `ConciseLogConsole` 뷰포트 내 4줄 텍스트 카드(`card_{id}#l1..l4`, `card_batch_{id}#l1..l4`)로 렌더링된다.
  3. 버튼은 유니코드 기호가 아니라 ASCII 브래킷 **`[>]` / `[P]`, `[R]`, `[/]`, `[=]`, `[url]`, `[fmt]` / `[lst]` / `[sav]`, `[x]`** 이다.
* **조치 방향**: 가드레일 #77을 `max_concurrent=5` 및 콘솔 네이티브 4줄 텍스트 카드·ASCII 히트존 버튼 규격으로 전면 재작성한다.

#### **[DC-2] [P0 | 거짓 진술] `core_pipeline_architecture.md`의 유령 모듈 3종 등재 및 핵심 10개 모듈 누락**
* **대상 문서**: `docs/architecture/core_pipeline_architecture.md:31, 50-188` [P0]
* **문서 서술**: 전체 계층 모듈을 `107개`로 표기하고 `ui/dialogs/countdown.py`(`ActionCountdownDialog`), `control/pot_manager.py`, `core/playlist.py`를 현행 모듈로 설명한다.
* **실제 코드(`65868c2`)**: 위 3개 파일은 **디스크에 존재하지 않는다**(삭제됨). 실제 계층 모듈은 **111개**(UI 21, Control 10, Workers 4, Pipeline 17, Core 21, Infra 38) @`65868c2`이며(HEAD `d044297`에서는 `workers/txt_enrich.py` 추가로 112개·Workers 5), 현행 아키텍처의 핵심인 **`control/task_manager.py`, `control/download_coordinator.py`, `core/task_model.py`, `core/url_normalizer.py`, `infra/ytdlp/pinned_cookies.py`, `ui/task_card_text.py`, `ui/task_card_console.py`, `ui/tui_doc_layout.py`, `ui/components/task_card.py`, `ui/components/task_list_view.py`** 10개 모듈이 통째로 빠져 있다.
* **조치 방향**: 유령 모듈 3종을 즉시 삭제하고(`ui_and_signal_map.md:69`, `event_bus_map.md:16,317` 포함) 111개 실측 모듈 표(@`65868c2`; HEAD는 `txt_enrich.py` 포함 112개)로 갱신한다.

#### **[DC-3] [P0 | 레거시/거짓] 구형 4컬럼 파이프(`│`) 로그, 2줄 TUI 분석 카드, `FormatPickerOverlay` 위젯 서술**
* **대상 문서**: `README.md:68-74`, `docs/guides/LOGGING_POLICY.md:103-105, 234-251, 286-300` [P0]
* **문서 서술**: TUI 콘솔이 `[13:41:46] SYS │ OK │ MAIN │ ...` 4컬럼을 출력하고, URL 분석 시 TUI에 Clean 2-Line(`ANAL │ OK │ YT`)이 찍히며, `pick_format=True`일 때 네이티브 픽셀 오버레이 위젯(`FormatPickerOverlay`)이 독립 렌더링된다고 기술한다.
* **실제 코드(`65868c2`)**:
  1. `log_emitter_service.py:354, 427`: TUI는 타임스탬프·`STAGE`·`STATUS`·`│`를 모두 배제하고 `TAG(9칸) + gap(3칸) + MSG`만 출력한다.
  2. `main_window.py:2304-2371`: 2줄 분석 로그는 `to_tui=False`(F12 전용)로 격하되었고, TUI 화면에는 4줄 태스크 카드(`card_{id}#l1..l4`)가 시드된다.
  3. 포맷/엔트리 선택기는 위젯이 아니라 콘솔 문서 블록 치환(`FormatPickerController`/`EntryPickerController`)으로 동작한다.
* **조치 방향**: `README.md` 및 `LOGGING_POLICY.md` §4·§5.2의 구형 예시와 위젯 설명을 현행 단일 태그 TUI + 4줄 카드 + 인라인 텍스트 피커 규격으로 교체한다.

#### **[DC-4] [P0 | 레거시/거짓] `deps_integrity_flow.md`의 `dl_config.json` `deps` 키 SSOT 및 `yt-dlp.exe` 바이너리 서술**
* **대상 문서**: `docs/architecture/deps_integrity_flow.md:11, 260-274, 315-336` [P0]
* **문서 서술**: "현재 코드에서는 `dl_config.json`의 최상위 `deps` 키가 의존성의 단일 진실이다... 이중 기록", 표 6에서 yt-dlp를 `win64 .exe / universal2 / bin/yt-dlp.exe`로 기술한다.
* **실제 코드(`65868c2`)**: `manifest.json` 단독 SSOT로 완전 전환되었고(`provisioning/manifest.py`), yt-dlp는 전 플랫폼 공통으로 PyPI/GitHub whl 패키지를 `writable_base()/yt-dlp/`에 풀어 인프로세스 import(`infra/ytdlp/inprocess.py`)로 구동한다.
* **조치 방향**: v3.12.7 과도기 서술과 `.exe` 바이너리 표를 삭제하고 현행 `manifest.json` + whl 인프로세스 구조로 갱신한다.

#### **[DC-5] [P0 | 거짓/자가모순] `release-and-cicd.md` 내 yt-dlp 패키징 방식 이중 거짓 진술**
* **대상 문서**: `docs/guides/release-and-cicd.md:29-34, 61-62, 87` [P0]
* **문서 서술**: 62행에서는 "독립 실행형 바이너리(yt-dlp) 단일 경로 사용"이라 적고, 25줄 뒤인 87행에서는 "yt-dlp: 독립 exe 아님 — PYZ 내부 모듈 임베드"라고 정반대로 적었으며, 29-34행에서는 삭제된 `mirrors/` 디렉터리 `--check` 게이트를 필수 절차로 안내한다.
* **실제 코드(`65868c2`)**: 62행과 87행 **둘 다 거짓**이다. `Minint.spec` 및 `pyproject.toml:9-15`에서 yt-dlp는 PYZ에 임베드되지 않으며 독립 exe도 아니다(런타임 whl 수급 + `sys.path` 마운트).
* **조치 방향**: 62행·87행을 "런타임 whl 수급 및 `writable_base()/yt-dlp/` 인프로세스 import (ADR-016)"로 통일하고 폐기된 `mirrors/` 절차를 제거한다.

#### **[DC-6] [P0 | 거짓 진술] POT 서버 기동 시점 및 연령제한 쿠키 팝업 흐름 불일치**
* **대상 문서**: `docs/architecture/core_pipeline_architecture.md:195-226`, `docs/architecture/ui_and_signal_map.md:101-129` [P0]
* **문서 서술**: Layer 2 POT 서버는 Layer 1 분석이 실패하거나 다운로드 게이트 진입 시에만 기동되며, 연령제한 시 쿠키 설정 다이얼로그가 팝업된다고 서술한다.
* **실제 코드(`65868c2`)**: `main_window.py:2233-2243`(`15d36c2`, T-9)에서 YouTube URL 분석 시작(`run_analysis`) 즉시 추출과 병렬로 `_pot_manager.ensure_ready("gate")`를 호출해 선제 예열하며, 강제 쿠키 팝업은 폐지되고 1줄 안내 로그(`GUIDANCE_ONLY_CODES`)로 대체되었다.
* **조치 방향**: 아키텍처 파이프라인 및 시퀀스 다이어그램에 YT 분석 시작 시 병렬 POT 예열 및 쿠키 팝업 폐지를 반영한다.

#### **[DC-7 ~ DC-15] [P1] 주요 사실 불일치 및 구버전 서술 (9건)**
* **DC-7 (`docs/HANDOVER.md:7`)**: v3.10.0에서 완전 제거된 `+ streamlink`가 프로젝트 대문 기술 스택에 여전히 기재됨.
* **DC-8 (`event_bus_map.md:36, 251-278`, `core_pipeline_architecture.md:46`, `HANDOVER.md:24`)**: EventBus 이벤트를 **13종**(`E7 PotProgress` 포함)으로 기술하나, 실제 `core/event_bus.py:135-148`에는 `PotProgress`가 삭제되어 **12종**만 존재함.
* **DC-9 (`design_philosophy.md:485, 500`)**: 이미 해결 완료된 "`core/event_bus.py` Qt Signal 직접 의존 해소"를 미해결 부채로 서술함.
* **DC-10 (`ui_and_signal_map.md:14-19, 57-58`)**: 폰트를 `10px Medium` / `PreferNoHinting`으로, 헤더 폭을 `TUI_HEADER_CHARS = 21`로 기술하나, 실제 `theme.py:20-85` 및 `log_event.py:66-71`(@`65868c2`)은 **`12px`(Win DemiBold / macOS Normal + `Noto Color Emoji`)**, **`TUI_COLUMN_WIDTH = 9`, `TUI_COLUMN_GAP = 3`, `TUI_HEADER_CHARS = 9` (`0 + 9`; 코드 내 `# = 8` 주석 자체가 stale, `TUI_PREFIX` 심볼은 코드베이스에 없음 — 12는 `9 + 3` 유도값)** 임.
* **DC-11 (`DEVELOPMENT_GUARDRAILS.md:64, 70-71`, `TESTING_GUIDE.md:62, 72`)**: 이미 삭제된 15초 강제 언락 폴백 타이머(`force_unlock`)와 `upgrade_done` 게이트 조건, 120초 워치독을 현행으로 기술함(실제는 폴백 타이머 생성/기동이 주석처리되어 런타임 비활성(`main_window.py:415-416`), `FALLBACK_TIMEOUT_SEC = 15.0` 상수 및 `UpgradeDone` EventBus 배선(`startup_coordinator.py:235-304`)은 잔존, 게이트 워치독 900초, 분석 워치독 **45초 침묵 + 900초 상한**).
* **DC-12 (`LOGGING_POLICY.md:34, 337`, `DEVELOPMENT_GUARDRAILS.md:120, 154, 204`, `design_philosophy.md:127`)**: 리네임 이전 구 파일명(`core/raw_log.py`, `provisioning_lock.py`, `components.py`, `pot_server.py`, `yt_dlp_logger_bridge.py`, `pipeline/progress_emitter`) 인용.
* **DC-13 (`ui_and_signal_map.md:65`, `LOGGING_POLICY.md:5`, `design_philosophy.md:4, 560`)**: 빈 폴더 `tasks/active/` 또는 순번 누락 아카이브 파일명을 가리키는 깨진 링크(`DA-6`과 연동).
* **DC-14 (`event_bus_map.md:13, 32-36, 257-263`)**: `main_window.py`를 `2,170줄`로 표기(실제 `5,475줄` @`65868c2`)하고, 실제 구독 중인 `StaleFound`(`main_window.py:345`), `PotStatus`(`startup_coordinator.py:266`), `StartupUnlocked`(`main_window.py:347`)를 "미구독"으로 오기재함.
* **DC-15 (`tasks/[v4.0.0][18]tui_history_explorer_and_sqlite_archive_plan.md:26, 29, 79`)**: 가드레일 §2가 절대 금지하는 홈 디렉터리 점폴더(`~/.minint/history.db`)를 저장 경로로 명시하고 `file:///c:/dev/Minint/...` Windows 로컬 경로를 하드코딩함.

#### **[DC-16 ~ DC-18] [P2 & P3] 수치 드리프트 및 경미한 결함**
* **DC-16 [P2]**: 계층 모듈 수(`README` 90개 vs `HANDOVER` 107개 vs 실제 **111개** @`65868c2`), 테스트 파일 수(`README` 76개 vs `HANDOVER` 98개 vs 실제 **208개** @`65868c2`), 통과 기준선(`1084 passed` vs `1471 passed`), `todo.md:19` `main_window.py` 줄 수(`5289` vs 실제 `5475` @`65868c2`) 불일치.
* **DC-17 [P2]**: `README.md:105-118` 설정 키 표가 `default_config()` 21개 키 중 10개만 기재(`concurrent_fragments: 4`, `embed_thumbnail` 등 11개 누락).
* **DC-18 [P3]**: `design_philosophy.md:7`(`명문화한다.ㅎ`), `HANDOVER.md:34`(`작성 규쳑`) 오타 및 `plan_specification_guide.md` 내 `[cite: N]` 아티팩트 24건.

---

### 3.2 Axis 2: Readability, Conciseness & Anti-Bloat (가독성 및 간결성 — 37 / 100점)

* **활성 문서 볼륨 및 거품(Bloat) 정량 계측** (상위 10개 무거운 문서):

| 순위 | 문서 경로 | 줄(LOC) | 단어(Words) | 크기(Bytes) | 추정 거품율 (제거 가능 분량) |
| :-: | :--- | ---: | ---: | ---: | :--- |
| 1 | `CHANGELOG.md` | 3,788 | 35,838 | 321,871 | **40% (~1,500줄)** — 릴리스 요약 대신 커밋별 디버깅 일기 누적 |
| 2 | `docs/guides/DEVELOPMENT_GUARDRAILS.md` | 318 | 6,458 | **64,277** | **70% (~220줄 / ~45KB)** — 줄당 202B의 장문 포스트모템 일기 77건 |
| 3 | `docs/architecture/design_philosophy.md` | 597 | 3,593 | 33,438 | **45% (~270줄)** — 타 문서 복제 및 폰트 실측 일기(§12) |
| 4 | `docs/architecture/event_bus_map.md` | 406 | 2,868 | 29,189 | **55% (~220줄)** — ASCII+Mermaid 중복, 취소선 폐기 시그널 11건, §8 일기 |
| 5 | `docs/guides/LOGGING_POLICY.md` | 358 | 3,382 | 28,000 | **45% (~160줄)** — 가드레일 중복 및 §7.2 교정 완료 이력표 |
| 6 | `tasks/ideas/deps_self_healing_..._idea.md` | 428 | 2,663 | 27,924 | **75% (~320줄)** — 이미 완료된 과제의 수사적 에세이 |
| 7 | `docs/architecture/deps_integrity_flow.md` | 590 | 3,453 | 27,843 | **50% (~295줄)** — v3.12.7 구버전 레거시 설명 및 중복 해시 매트릭스 |
| 8 | `tasks/todo.md` | 216 | 2,240 | 17,236 | **35% (~75줄)** — 완료된 `[x]` 과제의 장문 사연 누적 |
| 9 | `docs/architecture/core_pipeline_architecture.md` | 235 | 2,191 | 19,235 | **60% (~140줄)** — 107개 전 파일 나열표(환경 캐시) 및 중복 계층도 |
| 10 | `tasks/ideas/v4_refactoring_..._idea.md` | 246 | 2,049 | 18,833 | **70% (~170줄)** — 자화자찬 미사여구 및 완료된 과제(Variation 1~6) |

#### **[DR-1] [P0] `DEVELOPMENT_GUARDRAILS.md` (64.3KB): 포스트모템 일기장화(Sediment) 및 자기 복제**
* **대상 문서**: `docs/guides/DEVELOPMENT_GUARDRAILS.md:21-36, 42-319` [P0]
* **증상 / 결함 내용**: 318줄이지만 줄당 평균 202바이트에 달하는 64.3KB 거대 문서다.
  1. `:24`와 `:30`이 불과 6줄 간격으로 동일한 `infra/ytdlp/inprocess.py` 단독 소유 규칙을 중복 서술하고, §2(`:21-36`)와 §3(`:42-319`)이 다시 겹친다.
  2. #43, #48, #49, #71~#76 등 대다수 항목이 불변식 규칙이 아니라 당시 버그의 `[증상] → [원인 1, 2, 3, 4] → [롤백 사연]`을 수십 줄씩 적은 디버깅 일기다.
  3. 과거 규칙(#14→#20→#21→#44 기동 게이트 변천사, #51 배치 누적합 vs #64 배치 누적 폐기)을 삭제하지 않고 끝에 계속 덧붙여 신·구 규칙이 충돌한다.
* **조치 방향**: 모든 `[증상]`·`[원인]`·`[사고 경위]` 서사를 제거하고 **긍정형 불변식 1~2문장 + 검증 테스트명**만 남겨 15KB(≤120줄) 이내로 압축한다.

#### **[DR-2] [P0] 아키텍처·가이드 6개 문서 간 대규모 교차 복붙 (SSOT 붕괴)**
* **대상 문서**: `HANDOVER.md`, `design_philosophy.md`, `DEVELOPMENT_GUARDRAILS.md`, `LOGGING_POLICY.md`, `core_pipeline_architecture.md`, `deps_integrity_flow.md` [P0]
* **증상 / 결함 내용**: ① 6대 계층도(3곳), ② `is_progress` F12 배제 규칙(4곳), ③ SHA-256 해시 소스 매트릭스(2곳), ④ `writable_base()` 경로 표(3곳), ⑤ 포맷 선택기 문자열 조판 설명(4곳)이 여러 문서에 복붙되어 있어 한 곳을 바꿀 때 나머지 문서들이 구버전으로 남는 드리프트의 근본 원인이 되고 있다.
* **조치 방향**: 개념당 **단일 정본(SSOT) 1곳**만 남기고 타 문서는 1줄 마크다운 링크 포인터로 대체한다.

#### **[DR-3 ~ DR-5] [P1] 라인 번호 하드코딩(80+곳), 완료 이력 방치, 다이어그램 이중 수록**
* **DR-3 (`event_bus_map.md:13-18, 215-292`, `core_pipeline_architecture.md:50-188`)**: `file.py:123` 형태의 라인 번호 하드코딩이 80곳 이상 존재하며, 코드가 자라나자 `event_bus_map.md:280`에 *"주의: 코드 성장으로 `main_window.py` +13~+109 오차가 있을 수 있다"* 는 변명 주석을 달았다(실제 오차는 +3,360줄). → 라인 번호와 전 파일 나열표를 제거하고 `클래스.메서드` 심볼 참조로 전환.
* **DR-4 (`deps_integrity_flow.md:315-350`, `LOGGING_POLICY.md:340-359`)**: 레퍼런스 문서 내부에 v3.12.7 과도기 설명과 이미 완료된 "한글 로그 15건 교정 이력표(§7.2)"가 남아 있음. → 즉시 삭제.
* **DR-5 (`event_bus_map.md:51-186, 219-247, 379-407`)**: 동일한 배전반 구조도를 52줄 ASCII 아트와 81줄 Mermaid 다이어그램으로 연속 중복 수록했고, 취소선(`~~`)이 그어진 폐기 시그널 11건과 §8 초안 오타 수정 일기(30줄)를 보존하고 있음. → 단일 다이어그램 및 현역 시그널만 남기고 55% 감량.

#### **[DR-6, DR-8 ~ DR-11] [P2 & P3] 수사적 거품, 미이관 지시서, 빈 파일 및 오탈자**
* **DR-6 [P2] (`tasks/ideas/*.md`, `README.md`)**: "무결점의 기준선", "마법 같은 동적 딥링크", "참담했다", "영구적인 자양분" 등 과장된 수사적 표현과 이미 완료된 리팩터링 아이디어 674줄 방치.
* **DR-8 [P2] (`tasks/directions/DIR-20261002-ARCH-01.md`, `DIR-20261003-REBRAND-01.md`)**: 완료된 리브랜딩(`chzzktube`→`minint`) 및 아키텍처 이관 지시서 2건(316줄)이 `tasks/archive/`로 이동되지 않고 활성 폴더에 잔류.
* **DR-9 ~ DR-11 [P3]**: `docs/decisions/001-decisions-name.md` 0바이트 빈 파일 방치, `plan_specification_guide.md` 내 `[cite: 1, 2, 3]` 24건 노출, `design_philosophy.md:7`(`명문화한다.ㅎ`) 및 `HANDOVER.md:34`(`작성 규쳑`) 오타.

---

### 3.3 Axis 3: Architecture, Link Wiring & SSOT Coherence (참조 링크 배선 및 문서 일관성 — 1 / 100점)

#### **3.3.1 참조 문서 링크 배선 센서스 (Link Wiring Census)**

| 측정 항목 | 건수 | 세부 내역 |
| :--- | ---: | :--- |
| **검사한 활성 `.md` 문서 수** | 28개 | 루트 4개 + `docs/` 17개 + `tasks/` 활성 7개 |
| **총 마크다운 링크 `[text](target)`** | 108개 | 외부 URL 6개 + 로컬 파일/앵커 링크 **102개** |
| **깨진 마크다운 파일 링크** | **12건** | `design_philosophy`(2), `ui_and_signal_map`(1), `LOGGING_POLICY`(1), `plan_specification_guide`(2), `Plan [18]`(2), `document-naming` 예시(2), `CHANGELOG`(3 — 1건은 `ui_and_signal_map`과 동일 타깃) |
| **깨진 `#anchor` 및 사라진 `HANDOVER §` 절 참조** | **6건** | `TESTING_GUIDE.md:29` `[링크](#anchor)` 1건 + 분할 전 `HANDOVER §5, §9.4, §12, §13, §17` 참조 5건 |
| **깨진 인라인 백틱 경로 참조** | **26건** | 삭제된 모듈(`countdown.py`, `pot_manager.py`, `playlist.py`), 리네임 전 구 경로(`core/raw_log.py`, `pipeline/progress_emitter` 등), 이동된 `palette.html`, `DIR-*` 내부 구 경로 (`.skills/` 33건은 로컬 디스크 실존 확인으로 정상 분류) |
| **비가시 유니코드(`U+200E`) 오염 파일명** | **2개** | `tasks/archive/` 내 `\xe2\x80\x8e` (Left-to-Right Mark) 포함 파일 2개 |
| **대문 허브(`README`/`HANDOVER`) 미연결 고아 문서** | **10개** | `CHANGELOG.md`, `AGENTS.md`, `001-decisions-name.md`, `AGENT_SKILLS.md`, `tasks/todo.md`, `Plan [18]`, `DIR-*` 2개, `ideas/*` 2개 |

#### **3.3.2 깨진 마크다운 링크 및 주요 오배선 전수 표**

| # | 출발 문서 (`source_doc:line`) | 참조 타깃 (`target`) | 상태 | 원인 및 수리 경로 |
| :-: | :--- | :--- | :---: | :--- |
| 1 | `docs/architecture/design_philosophy.md:4` | `../../tasks/archive/[v4.0.0]architecture_module_layout_plan.md` | **BROKEN** | 순번 누락 → `[v4.0.0][2]architecture_module_layout_plan.md` |
| 2 | `docs/architecture/design_philosophy.md:4, 560` | `../../tasks/archive/[v4.0.0]rename_plan.md` | **BROKEN** | 순번 누락 → `[v4.0.0][1]rename_plan.md` |
| 3 | `docs/architecture/ui_and_signal_map.md:65` | `../../tasks/active/[v4.0.0][12]pixel_rendered_format_picker_plan.md` | **BROKEN** | `tasks/active/` 비어 있음 → `../../tasks/archive/[v4.0.0][12]...` |
| 4 | `docs/guides/LOGGING_POLICY.md:5` | `../../tasks/active/[v4.0.0][12]pixel_rendered_format_picker_plan.md` | **BROKEN** | 아카이브 이동 → `../../tasks/archive/[v4.0.0][12]...` |
| 5 | `docs/guides/LOGGING_POLICY.md:5` | `tasks/active/[v4.0.0][15]tui_row_layout_plan.md` | **BROKEN** | 상대경로 오류+아카이브 이동 → `../../tasks/archive/[v4.0.0][15]...` |
| 6 | `docs/guides/TESTING_GUIDE.md:29` | `#anchor` (`[링크](#anchor)`) | **BROKEN_ANCHOR** | 설명용 문구가 백틱 없이 노출되어 실제 깨진 앵커 생성 |
| 7~8 | `docs/guides/plan_specification_guide.md:30, 31` | `cite: 2` (`[예: ...](cite: 2)`) | **BROKEN** | LLM 인용 아티팩트가 마크다운 링크로 오파싱됨 |
| 9~10 | `tasks/[v4.0.0][18]tui_history_..._plan.md:26, 29` | `file:///c:/dev/Minint/minint/ui/...` | **BROKEN** | 타 OS(`c:/`) 절대경로 하드코딩 → `../minint/ui/...` |
| 11 | `CHANGELOG.md:1345` | `../../tasks/active/[v4.0.0][12]...` | **BROKEN** | 루트 상위로 탈출(`../../`) + 아카이브 이동 → `tasks/archive/...` |
| 12 | `CHANGELOG.md:1884, 3041` | `core/event_bus.py`, `../CHANGELOG.md` | **BROKEN** | `minint/core/event_bus.py` 누락 및 루트 상위(`../`) 참조 |
| 13 | `deps_architecture.md:233`, `deps_integrity_flow.md:33-34`, `ui_and_signal_map.md:105` | `HANDOVER §5-21`, `§9.4`, `§12`, `§13`, `§17` | **BROKEN_SEC** | `HANDOVER.md`는 §1~§3만 존재 (분할 전 구 절 번호 잔류) |
| 14 | `tasks/todo.md:143` | `` `tasks/preview/palette.html` `` | **BROKEN_PATH** | 실제 위치는 `tasks/preview/archive/palette.html` |

#### **3.3.3 아키텍처·SSOT 상호 모순 결함 (DA-1 ~ DA-15)**
* **[DA-1 | P0] 의존성 장부 SSOT 정면 모순**: `HANDOVER.md:11, 93-94` 및 `deps_architecture.md:70`은 `manifest.json` 단독 SSOT를 선언하나, `deps_integrity_flow.md:11-12, 317-327`은 `dl_config.json`의 `deps` 키가 단일 진실이라고 정반대로 기술함.
* **[DA-2 | P0] 계층 의존 방향 및 L0~L5 번호 체계 상호 모순**:
  1. `core_pipeline_architecture.md:43`은 `Pipeline → Core → Infra`(Core가 Infra를 참조)로 그렸으나, `design_philosophy.md:26-27, 35-38`은 "`core/`는 최하위 계층으로 `infra/` 참조가 CI 종료코드 1로 금지되며 `infra/`가 `core/`를 참조한다"고 정반대로 정의함.
  2. `core_pipeline_architecture.md`는 `L5(UI)~L0(Infra)` 6계층 번호를 쓰나, `event_bus_map.md:52-102`는 `L4(UI), L3(Control&Workers), L2(Pipeline/Infra), L1(Core), L0(Entry)` 5계층 번호를 써서 계층 번호가 문서마다 다름.
* **[DA-3 | P0] ADR 체계 붕괴 및 번호 충돌 (`ADR-016`, `ADR-018`)**:
  1. `docs/decisions/001-decisions-name.md`는 **0바이트 빈 파일**이고 실제 ADR 18개는 모두 `docs/decisions/archive/`에 치워져 있으나, 현역 문서와 코드는 이를 현역 계약으로 인용함.
  2. 아카이브의 `016`번 파일은 `016-log-architecture-consolidation.md`(로그 통합)인데, `HANDOVER.md`·`DEVELOPMENT_GUARDRAILS.md`·코드는 `ADR-016`을 "yt-dlp whl 인프로세스 전환"으로 인용해 번호가 충돌함.
  3. `decisions/archive/README.md:24-29`는 "`ADR-018` 중복을 해결해 `ytdlp-signal-is-the-only-truth`를 **ADR-019**로 재번호했다"고 명시하나, `DEVELOPMENT_GUARDRAILS.md:31-35`는 여전히 구 번호인 `ADR-018`로 인용함.
* **[DA-4 ~ DA-9 | P1]**: EventBus 13종 vs 12종 모순(`DA-4`), 아카이브/이동 플랜 깨진 링크 5건(`DA-6`), 구 `HANDOVER §5~§17` 절 번호 잔류 5건(`DA-7`), 유령 모듈 참조 및 모듈 수 불일치(`DA-8`), 가이드/플랜/CHANGELOG 깨진 링크 7건(`DA-9`).
* **[DA-10 ~ DA-15 | P2 & P3]**:
  * **DA-10 [P2]**: `tasks/archive/[v4.0.0]‎-20261002-Implementation Plan+.md` 및 `[v4.0.0]-‎2026‎10‎02-architecture_refactor_plan.md` 파일명에 비가시 제어문자 `U+200E`(`\xe2\x80\x8e`) 포함.
  * **DA-11 [P2]**: `document-naming.md`가 루트 `TODO.md`를 규정하나 실제는 `tasks/todo.md`이며, `plan_specification_guide.md`·`report_specification_guide.md`가 `lower_snake_case` 금지 규칙을 위반하고 `tasks/reports/` 내 7개 파일이 `_REPORT.md` 접미사 규칙을 위반함.
  * **DA-12 ~ DA-15 [P2/P3]**: 허브 미연결 고아 문서 10개(`DA-12`), `DIR-*` 내부 깨진 경로(`DA-13`), 오탈자(`DA-14`), `HANDOVER.md:27` "8대 로깅 철칙" vs `LOGGING_POLICY.md:254` "9대 철칙" 불일치(`DA-15`).

---

### 3.4 Axis 4: Security, Policy & Guardrail Governance (문서 보안·가드레일 실효성 — 40 / 100점)

* **[DS-1 | P0] 로컬 TCP `eval()` 백도어 무문서화 및 방어선 허위 기술**
  * **문서(`design_philosophy.md:399-403`, `DEVELOPMENT_GUARDRAILS.md:10`)**: 로컬 공격 표면 최소화와 Zero-Trust를 선언.
  * **실제(`main_window.py:5504-5519`, `scripts/app_pilot_hook.py:37-44, 163-170`)**: 환경변수 가드 없이 기동 시 무조건 `127.0.0.1:49152` 소켓(`QtPilotHook`)을 바인딩하고 무인증 JSON `{"action":"eval","code":"..."}`를 `eval()`로 실행함.
* **[DS-2 | P0] `writable_base()` 독점 불변식 선언 vs `/tmp` 전 도메인 평문 쿠키 덤프**
  * **문서(`DEVELOPMENT_GUARDRAILS.md:17, 20`, `design_philosophy.md:348`)**: `writable_base()` 외부 파일 생성 금지 및 생성 모듈의 정리 책임을 명시.
  * **실제(`infra/ytdlp/pinned_cookies.py:105-110, 159-178`)**: 공유 임시폴더 `/tmp/minint-cookies-pinned.txt`에 Chrome `cookies` 테이블 전체 도메인 행을 복호화해 평문(`0o644`)으로 덤프하며 삭제하지 않음.
* **[DS-3 | P1] `verify_deps_integrity` 30초 TTL 캐시 허위 명세 (`deps_integrity_flow.md:43, 89-91, 346`)**: 문서는 30초 TTL 캐시가 작동한다고 서술하나 실제 `updater.py:49`는 `_DEPS_INTEGRITY_TTL = 0.0`임.
* **[DS-4 | P1] 무검증 zip 다운로드 우회 경로 미기재 (`DEVELOPMENT_GUARDRAILS.md:96-119`, `deps_architecture.md:104-110`)**: `pot_server_service.py:591-603`이 `ParallelDownloader`와 `UNVERIFIED` 감사 로그를 우회해 `urllib.request.urlretrieve`로 무해시 zip을 직접 내려받음.
* **[DS-5 | P1] 가드레일 불변식 자가 위배 방치 (`DEVELOPMENT_GUARDRAILS.md:45, 91`)**: 불변식 #1(`state` dict 직접 참조 전달) 및 #77(72px 위젯 카드, `max_concurrent=2`)이 현행 코드와 정면 충돌함.
* **[DS-6 ~ DS-7 | P2]**: 과잉공학 감사에서 도출된 가드레일 후보 G1~G13 미승격 방치(`todo.md:4, 118`), 아카이브/ADR 문서 내 로컬 사용자 실명 경로(`/Users/jskim/...`) 다수 노출.

---

### 3.5 Axis 5: Agent Navigation & Context Efficiency (문서 탐색성 및 토큰 효율성 — 58 / 100점)

* **온보딩 컨텍스트 예산 실측**:
  * 필수 5대 문서(`HANDOVER.md` 8.6KB + `DEVELOPMENT_GUARDRAILS.md` 62.8KB + `design_philosophy.md` 32.7KB + `LOGGING_POLICY.md` 27.3KB + `core_pipeline_architecture.md` 18.8KB) = **1,605줄 / 150.1 KB (약 55,000~62,000 토큰)**.
  * 아키텍처·테스트 보조 문서(`ui_and_signal_map.md`, `event_bus_map.md`, `TESTING_GUIDE.md`, `deps_*`) 포함 시 **240.9 KB (~90,000 토큰)** 소모.
* **[DP-1 | P0] 퇴출 위젯·전환된 오버레이·4컬럼 로그의 정본 안내로 인한 Context Poisoning (`DEVELOPMENT_GUARDRAILS.md:91-100, 306-315`, `LOGGING_POLICY.md:232-251`)**: 에이전트가 문서를 신뢰할 경우 피봇으로 퇴출된 `TaskCardWidget`·`TaskListView`(모듈은 고아 상태로 실존)나 QWidget에서 QObject 컨트롤러로 전환된 `FormatPickerOverlay`(@`65868c2` 모듈 실존, `format_picker_overlay.py:367, 702, 904` alias)나 `ANAL │ OK │ YT` 파이프 포맷으로 코드를 작성하게 됨.
* **[DP-3 | P1] 계층 다이어그램 화살표 누락 및 10개 신규 핵심 모듈 미등재 (`design_philosophy.md:16-31`, `core_pipeline_architecture.md:50-188`)**: `Workers → Pipeline` 화살표가 빠져 있고 `task_manager.py`, `download_coordinator.py`, `task_card_text.py` 등 현행 핵심 모듈 위치를 문서에서 찾을 수 없음.
* **[DP-4 | P1] 로깅 컬럼·시그니처 문서 내 다중 충돌 (`LOGGING_POLICY.md:94-103 vs 237-246`, `DEVELOPMENT_GUARDRAILS.md:76-82`)**: 한 문서 안에서 "`STAGE/STATUS`와 `│` 폐지"와 "4컬럼 `│` 포맷 강제"가 동시에 존재함.
* **[DP-5 | P1] 온보딩 토큰 과소비(150.1KB) 및 시계열 패치 일기 누적으로 인한 규칙 탐색 실패**.
* **[DP-6 | P2] 대문(`HANDOVER.md:6`)·테스트 가이드(`TESTING_GUIDE.md:4`) 기준선 스냅샷 정체 (`2026-10-05 · 1084 passed`)**.

---

## 4. 현시점 앱 지향점(Vision) vs 실제 출력 및 동작(`65868c2`) 정밀 명세

모든 아키텍처·가이드·가드레일 문서를 현행화할 때 **유일한 기준(SSOT)** 으로 삼아야 할 `65868c2` 시점의 지향점과 실제 출력 규격이다.

### 4.1 현시점 앱의 5대 지향점 (Target Vision at v4.0.0)
1. **단일 뷰포트 네이티브 TUI (`ConciseLogConsole`)**: 독립 위젯(`TaskCardWidget`, `TaskListView`)과 네이티브 픽셀 오버레이(`FormatPickerOverlay`)를 전면 배제하고, 단일 `GridTextEdit` 문서 버퍼 위에서 `TuiTextDocumentLayout`(`ROW_H=18.0px`, `1 block = 1 row`)과 `TuiGridOverlay`(QPainter 정수 픽셀 세로선, 텍스트 내 `│` 문자 배제)만으로 일반 로그·4줄 태스크 카드·인라인 선택기를 단일 뷰포트에 통합한다.
2. **5-워커 병렬 오케스트레이션 (`TaskManager` + `DownloadCoordinator`)**: `DownloadTask`·`BatchGroup` 모델을 통해 최대 **5개 워커(`max_concurrent=5`)** 동시 다운로드를 구동하며(yt-dlp fragment 4개 × 5워커 = 피크 20 연결), 진행률은 10Hz 주기로 콘솔 내 4줄 카드(`#l1..#l4`)에 제자리(In-place) 갱신한다.
3. **Zero-Setup & Self-Healing 인프로세스 런타임**: `writable_base()` 하위에 `manifest.json` 단일 장부로 `ffmpeg`, `deno`, `node`, `bgutil` 및 **`yt-dlp` whl 인프로세스 패키지(`inprocess.py`)** 를 자가 수급·검증하며, YouTube URL 분석 시작(`run_analysis`)과 동시에 백그라운드에서 POT 서버를 선제 예열(`ensure_ready("gate")`)한다.
4. **§10.6 입력 충실성(Input Fidelity) 및 무침묵 투명성**: 대량 TXT/플레이리스트 분석 시 임의 절단 없이 1패스(`analyzing...`) 후 실패분만 2패스(`retrying...`)로 재시도하며, 벽시계 참수 대신 **45초 무출력 침묵(silence) 워치독 + 900초 절대 상한**을 적용한다. 배치 목록 내 진행 중 `live`와 최종 실패 `unreachable` 항목은 인라인 목록에 노출하되 **고정-비활성(선택 불가)** 으로 보호한다.
5. **차기 확장 (Plan [18])**: 단일 뷰포트에서 `F5` 키로 실시간 스트림(`ViewMode.STREAM`)과 `<writable_base()>/history.db` SQLite WAL 기반 3-패널 아카이브 탐색기(`ViewMode.EXPLORER`)를 즉시 전환한다.

### 4.2 실제 TUI 콘솔 출력 조판 및 런타임 동작 (`65868c2` 코드 실측)

| 출력 요소 | 실제 코드 조판 포맷 및 동작 (`65868c2`) | 관련 모듈 (`file:line`) | 구 문서의 오기재 내용 |
| :--- | :--- | :--- | :--- |
| **일반 콘솔 로그 (1줄)** | `{TAG:<9s}   {MSG}`<br>(`TUI_COLUMN_WIDTH=9` + `TUI_COLUMN_GAP=3` = **`TUI_PREFIX` 12칸**). 타임스탬프·`STAGE`·`STATUS`·`│` 문자는 TUI에 출력하지 않으며(F12 전용), 세로 구분선은 `TuiGridOverlay`가 픽셀로 그림. | `log_event.py:66-71`<br>`log_emitter_service.py:354, 427`<br>`tui_grid.py` | `[HH:MM:SS] STAGE │ STATUS │ SCOPE │ MSG` 4컬럼 파이프 출력 (`README`, `LOGGING_POLICY`) |
| **Enrich 진행률 틱** | `analysis-progress` 단일 슬롯 제자리 치환:<br>• 1패스: `YT          analyzing... · (n/N) · {k} failed · {secs}s`<br>• 2패스(실패 `K`건만): `YT          retrying... · (n/K) · {k} failed · {secs}s` | `workers/analyzer.py:467-584` (`82f4544`, `6a670ca`) | 미문서화 (구 단일 분석 스텝만 기재) |
| **단일 태스크 카드 (`card_{id}#l1..#l4`)** | • `#l1`: `{PLATFORM:9s}   [{author}] · {title}`<br>• `#l2`(일반): `            ▪ {res} {KIND} {VCODEC} {VBR} · {ACODEC} {ABR} · {ASR} ({v}+{a})`<br>• `#l2`(오디오 전용): `            ▪ Audio only {KIND} {ACODEC} {ABR} {ASR} ({a})` (`▪ Audio only ` 전체 핑크 `#e8a7c3`, `{KIND}`는 고유색 유지)<br>• `#l3`: `            {22칸 게이지 ━/╸/┈} {pct:>3d}% · {speed} · {eta} · {status} · [{id}]`<br>• `#l4`: `            [>] [R] [/] [=] [url] [fmt] [x]` | `ui/task_card_text.py:29, 200-220, 311-314`<br>`ui/task_card_console.py` | `TaskCardWidget` 72px 위젯, 16칸 게이지, 기호 버튼 `▷ ❙❙ ↗ ▶ ✕` 또는 `[run]/[pau]` (`DEVELOPMENT_GUARDRAILS` #77, `LOGGING_POLICY`) |
| **배치 카드 (`card_batch_{id}#l1..#l4`)** | • `#l1`: `{PLATFORM:10s}  {batch.title}`<br>• `#l2`(대기): `{KIND:10s}    ▪ {total} {videos\|Playlists\|Shorts} · {nsel} selected · {dur}`<br>• `#l2`(진행): `            [{pos}/{total}] {current_member_title}`<br>• `#l3`: 단일 카드와 동일한 22칸 게이지 진행줄<br>• `#l4`: `            [>] [R] [/] [=] [url] [lst] [x]` (피커 오픈 시 `[lst]`→녹색 **`[sav]`**) | `ui/task_card_text.py:487-704`<br>`ui/task_card_console.py:36-90` | 미문서화 (구 2줄 `ANAL │ OK` 로그로 오기재) |
| **인라인 Format / Entry Picker** | 카드 `#l4` 직하단에 `format-picker-table` / `entry-picker-table` 블록 삽입:<br>• 정상 행: `   [✓] 01 [video] 04:12  정상 영상 제목`<br>• **고정-비활성 행(`65868c2`, `live` / `unreachable`)**: `   [ ] 02 [video] --:--  라이브 또는 접근불가 제목` (`_dim` 회색 스팬, 클릭·`Space`·`→`·전체선택 토글 영구 차단) | `ui/components/format_picker_overlay.py:367-904` (`FormatPickerController` :367, `EntryPickerController` :702-900 — 구 인용 `entry_picker_text.py`는 미존재 파일로 깨진 인용이었음) | 독립 픽셀 위젯 `FormatPickerOverlay`가 뜬다고 서술 (`LOGGING_POLICY:250`) |

---

## 5. 문서 정비 및 정상화 로드맵 (Action Items / Next Steps)

| 우선순위 | ID | 작업 항목 (과제명) | 대상 문서 | 조치 상태 | 목표 결과 |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **P0** | `DC-1`, `DR-1`, `DS-5` | 가드레일 #77 현행화(`max_concurrent=5`, 4줄 텍스트 카드, ASCII 버튼) 및 77개 디버깅 일기 서사 70% 압축 | `docs/guides/DEVELOPMENT_GUARDRAILS.md` | 대기 | 64KB → 15KB 이하, 현행 코드와 100% 정합 |
| **P0** | `DC-2`, `DA-2`, `DP-3` | 유령 모듈 3종 삭제, 신규 핵심 모듈 10종 등재(111개 모듈 @`65868c2`), 계층 의존 방향(`Pipeline → Infra → Core`) 및 번호 통일 | `docs/architecture/core_pipeline_architecture.md`, `design_philosophy.md`, `event_bus_map.md` | 대기 | 유령 모듈 0건, 계층 방향 모순 0건 |
| **P0** | `DC-3`, `DP-1`, `DP-4` | 구형 4컬럼 `│` 로그·2줄 분석 카드·`FormatPickerOverlay` 위젯 서술 제거 및 현행 12칸 프리픽스 + 4줄 카드(22칸 바) 명세 반영 | `docs/guides/LOGGING_POLICY.md`, `README.md` | 대기 | Context Poisoning 0건, 실제 출력과 일치 |
| **P0** | `DC-4`, `DC-5`, `DA-1`, `DS-3` | `dl_config.json` `deps` 레거시·`yt-dlp.exe`·PYZ 임베드·30초 TTL 허위 서술 제거 및 `manifest.json` + whl 인프로세스 통일 | `docs/architecture/deps_integrity_flow.md`, `docs/guides/release-and-cicd.md` | 대기 | 의존성/빌드 SSOT 모순 0건 |
| **P0** | `DA-3` | 0바이트 `001-decisions-name.md` 삭제, ADR 번호 충돌(`ADR-016`, `ADR-018`→`019`) 교정 및 아카이브 경로 배선 | `docs/decisions/`, `DEVELOPMENT_GUARDRAILS.md`, `deps_architecture.md` | 대기 | 빈 파일 0건, ADR 참조 무결성 확보 |
| **P1** | `DA-6`, `DA-7`, `DA-9`, `DC-12` | 깨진 마크다운 링크 12건, 구 `HANDOVER §5~§17` 절 참조 5건, 리네임 전 구 파일명 인용 9건 일괄 수리 | `design_philosophy.md`, `ui_and_signal_map.md`, `LOGGING_POLICY.md`, `TESTING_GUIDE.md`, `plan_specification_guide.md`, `CHANGELOG.md` | 대기 | 깨진 링크 및 깨진 앵커 **0건** |
| **P1** | `DC-6`~`DC-11`, `DC-14`, `DC-15` | `streamlink` 제거, EventBus 12종 및 구독 상태(`StaleFound` 등) 정정, `12px` 폰트/`TUI_HEADER_CHARS=9` 반영, 45s 침묵 워치독/POT 예열 반영, Plan [18] `writable_base()` 경로 수정 | `HANDOVER.md`, `event_bus_map.md`, `ui_and_signal_map.md`, `tasks/[v4.0.0][18]...plan.md` | 대기 | 상수·시그널·경로 불일치 0건 |
| **P1** | `DR-2`~`DR-5` | 6개 문서 간 교차 복붙 섹션을 단일 SSOT 링크로 치환, `:라인번호` 하드코딩 제거, `event_bus_map` 이중 다이어그램/폐기 시그널 정리 | `docs/architecture/*.md`, `docs/guides/*.md` | 대기 | 온보딩 컨텍스트 150KB → 60KB 이하 감량 |
| **P2** | `DA-10`~`DA-13`, `DR-6`, `DR-8`, `DC-16` | 아카이브 파일명 `U+200E` 제거, 완료된 `DIR-*`/`ideas/*` 아카이브 이관, `palette.html` 경로 수정, 모듈(111)/테스트(205) 기준선 갱신 | `tasks/archive/`, `tasks/directions/`, `tasks/ideas/`, `tasks/todo.md`, `document-naming.md` | 대기 | 비가시 문자 0건, 활성 폴더 위생 확보 |
| **P3** | `DC-18`, `DR-10`, `DA-14`, `DA-15` | 오탈자(`명문화한다.ㅎ`, `규쳑`), `[cite: N]` 24건 제거, "9대 로깅 철칙" 숫자 통일 | `design_philosophy.md`, `HANDOVER.md`, `plan_specification_guide.md` | 대기 | 오탈자 및 LLM 아티팩트 0건 |

---

## 6. 최종 검증 결과 (Final Verification)

본 문서는 병렬 세션 진행 중 수행된 **순수 Read-Only 문서 전수 감사 리포트**이므로 수정 전 기준선 지표를 기록한다.

* **실측 베이스라인 커밋**: `65868c2` (`HEAD -> main`)
* **검사 범위**: 활성 마크다운 문서 28개 (9,548 LOC, 741,015 Bytes), 마크다운 링크 108개, 인라인 백틱 경로 441개(로컬 `.skills/` 33개 실존 확인 포함), 사실 주장 318건.
* **확정 지표**:
  * 문서 5대 축 종합 점수: **27.2 / 100** (Correctness 0, Readability 37, Architecture & Link Wiring 1, Governance & Security Truth 40, Agent Context Efficiency 58)
  * 깨진 마크다운 링크: **12건** / 깨진 `#anchor` 및 구 `HANDOVER §` 절 참조: **6건** / 깨진 인라인 모듈·파일 경로: **26건** (`.skills/` 33건은 정상)
* **수리 후 재측정 통과 기준 (DoD)**:
  1. 마크다운 링크 및 인라인 경로 검증 스크립트 실행 시 **Broken Link = 0, Broken Path = 0, Invisible Unicode = 0**.
  2. 핵심 온보딩 5대 문서 합계 크기 **≤ 60 KB** 달성 및 5대 축 재평가 시 전 축 **85점 이상** 달성.

