# [Idea Exploration] v4.0.0 차세대 대규모 리팩토링 및 미래 마일스톤 전수 아이디어 기획서

> **문서 상태**: DRAFT (Idea Refine - Phase 1 전수 집대성 및 Phase 2 진입)  
> **작성 일자**: 2026-10-04  
> **기준선**: v4.0.0 (플랜 [1]~[6] 완결, 986 passed, 린트 0건, 6대 계층 단방향 격리, Zero-Setup 런타임 확립)  
> **참조 문서**:  
>
> - [`docs/architecture/design_philosophy.md`](../../docs/architecture/design_philosophy.md) (설계 철학 및 개발 방향성 SSOT)  
> - [`tasks/reports/20261003_MEDIA_PARSER_RISK_AUDIT_REPORT.md`](../reports/20261003_MEDIA_PARSER_RISK_AUDIT_REPORT.md) (미디어 파서 법적/기술적 감사 보고서)  
> - [`docs/guides/LOGGING_POLICY.md`](../../docs/guides/LOGGING_POLICY.md) (듀얼 채널 로깅 정책)  
> - [`docs/guides/TESTING_GUIDE.md`](../../docs/guides/TESTING_GUIDE.md) (테스트 자산 유지보수 8대 원칙)  

---

## 1. 배경 및 기획 의도

v4.0.0 플랜 [1]~[6]을 거치며 Minint(구 ChzzkTube)는 거대한 기술적 부채를 청산하고 다음과 같은 견고한 기반을 다졌다:

1. **네임스페이스 단일화 및 6대 계층 단방향 흐름 확립**: `ui → control → workers → pipeline → core → infra` 단방향 의존성 격리 및 CI 빌드 게이트 통과.
2. **린터 부채 363건 완전 박멸**: Ruff 0.16.9 기준 `All checks passed!` Zero-Tolerance 유지.
3. **회귀 방패 자산 100% 경화**: `tests/` 스위트 986건 통과, 고아화되었던 5대 핵심 비즈니스 계약 승격, 일회성 프로브 7종 안전 폐기, 하드 슬립 최적화.
4. **Zero-Setup 런타임 및 자가 치유(Self-Healing) 인프라**: `writable_base()` 단일 상태 루트, 4대 외부 의존성(FFmpeg, yt-dlp, Node.js, POT Provider) 무결성 자동 검증 및 복구.

이제 우리는 이 무결점의 기준선 위에서 **"대규모 비즈니스 로직 리팩토링"**이라는 본격적인 마일스톤을 맞이한다.  
본 문서는 단순한 기능 나열에 그치지 않고, 사용자의 피드백과 설계 철학이 상호작용하며 도출된 모든 아이디어, 기술적 과제, 아키텍처 비전, 그리고 미구현 킬러 기능들을 **단 한 줄의 요약 생략도 없이 전수 기록하여 향후 마일스톤들의 영구적인 자양분으로 삼는다.**

---

## 2. 4대 전략적 축에 대한 사용자 정의 및 피드백

### 2.1 타깃 페르소나: "일반 사용자의 미니멀 편의성"과 "파워 아카이버의 정밀 통제" 하이브리드

- **일반 사용자(Casual User)**:
  - 복잡한 옵션을 몰라도 URL만 넣으면 최고 화질로 0-크래시 안전 다운로드 보장.
  - 직관적인 진행 상태와 오류 없는 완료 경험.
- **파워 아카이버(Power Archiver)**:
  - 단 몇 가지 옵션을 활성화하는 것만으로 고급 기능(동시 다운로드, 미디어 압축, 프록시 회전, DPI 우회, 메모리 통제 등)을 자유자재로 다룰 수 있는 확장성.
- **현재 식별된 미구현 핵심 기술 목록**:
  1. **다중 다운로드(동시 작업 / Priority Queue)**: 단일 파이프라인 블로킹 해소, 복수 미디어 동시 수급.
  2. **프록시 및 네트워크 라우팅(HTTP/SOCKS5)**: IP 밴 방어 및 지역 제한 우회.
  3. **DPI 우회(GoodbyeDPI 계열 또는 SNI 파편화)**: 네트워크 검열 및 특정 스트리밍 CDN 차단 우회.
  4. **미디어 압축(FFmpeg 실시간/후처리 트랜스코딩)**: H.265/AV1 재인코딩, 오디오 정규화, 무손실 압축 옵션.
  5. **저사양 모드(Low-Spec Mode)**: 애니메이션 비활성화, UI 렌더링 주기 완화, 백그라운드 우선순위 낮춤.
  6. **메모리 사용량 실시간 표시**: 롱런 다운로드 시 메모리 누수 방지 모니터링 HUD.
  7. **앱 잠금 / 비밀번호(App Lock)**: 개인 다운로드 내역 및 프라이빗 보관함 보안.
  8. **Chromium 기반 브라우저(Chrome, Edge 등) 쿠키 추출 무력화 대응 (최대 킬러 기능)**:
     - 현재 `yt-dlp`의 `--cookies-from-browser`는 Chromium v127+의 App-Bound Encryption(Windows DPAPI 대체) 보안 강화로 인해 Firefox를 제외하고 무력화됨.
     - Hitomi Downloader 등 유수의 오픈소스 다운로더들도 이 벽에 부딪혀 크롬/엣지 쿠키 연동이 중단된 상태.
     - Minint가 이 암호화 벽을 독자적으로 돌파하거나 별도의 안전한 우회 메커니즘을 제공한다면 **독보적인 시장 경쟁력** 확보.

---

### 2.2 성공의 정의: "내부 건전성 완성"이 1순위, "외형 혁신"은 후속, "기존 UX 무결성"은 불변

- **1순위 (Must-have)**: 코드베이스 내부 건전성 완성 $\rightarrow$ 완벽한 OCP 기반 확장성 확보.
  - UI God Module(`ui/dialogs.py` 1,321 LOC, `ui/main_window.py` 100KB)의 물리적 해체 및 컴포넌트화.
  - `core/event_bus.py`의 Qt 커플링 해소 $\rightarrow$ 순수 파이썬 Framework-Agnostic Core 분리.
  - `minint/pipeline/target_downloader/`의 플랫폼 파서 수평 확장 OCP 완성.
- **후속 과제 (Next Step)**: 외형적 사용자 경험 혁신(비주얼 쉘프, 카드 뷰 등).
- **절대적 제약조건 (Invariant)**:
  - **"현시점 구현되어 있는 UX, UI는 단 1밀리초의 프리징이나 단 1건의 기능 결함 없이 완벽히 동작해야 한다."**
  - 리팩토링 과정에서 기존의 4컬럼 조판 콘솔, F12 감사창, 설정 다이얼로그, 쿠키 선택기, 카운트다운 등의 기능이 절대 깨지지 않아야 함.

---

### 2.3 UI/UX 패러다임: "Dynamic TUI HUD"와 "하이퍼미니멀 내장 미디어 탐색기"의 듀얼 존(Dual-Zone) 혁신

- **콘솔 렌더링의 선례와 유연성 (CHANGELOG v3.12.5)**:
  - 과거 순수 ASCII 기호 문자만으로 화면을 억지로 조판하던 방식은 글리프 폭 왜곡과 해상도 한계에 부딪혔음.
  - v3.12.5에서 확립된 선례처럼, `setHighDpiScaleFactorRoundingPolicy(PassThrough)`, `QFont::PreferNoHinting`, `NoSubpixelAntialias`, `WA_OpaquePaintEvent` 제거, 60ms 디바운스 리플로우, `findBlockByNumber()` O(1) 제자리 블록 치환 등 **"콘솔의 단정한 감성을 살리되 직접 픽셀(px) 계산과 서브픽셀 보정을 통해 렌더링하는 현대적 접근"**을 유연하게 수용.
- **미디어 파서 프로그램의 본질적 핵심: 자체 내장 미디어 탐색기 (Built-in Media Explorer / Shelf)**:
  - "미디어 파서 프로그램의 핵심은 단순히 파일을 내려받는 것에 그치지 않고, **그 자체로 완벽한 파일 탐색기(Explorer) 역할**을 수행해야 한다."
  - 외부 윈도우 탐색기(`explorer.exe`)에 일일이 의존하지 않고, 자체 다운로드 히스토리를 기반으로 과거에 저장한 영상들을 지체 없이 검색하고, 재생하고, 관리할 수 있어야 함.
  - **Hitomi Downloader의 뼈아픈 한계 분석 및 차별화 포인트**:
    - Hitomi Downloader 역시 히스토리를 제공하지만, **하나의 긴 스크롤에 시간 순서대로 무한히 쌓이는 1열 리스트 방식**임.
    - 과거 다운로드 항목을 찾으려면 기억을 더듬어 키워드를 검색하거나 끝없이 스크롤을 내려야 하는 극심한 탐색 피로도를 유발함.
    - **Minint의 핵심 차별화 전략**:
      - 윈도우 탐색기처럼 **다양한 표시 형식(Multi-View Modes)**을 네이티브 지원:
        - ① **그리드 뷰 (Large Thumbnail Grid View)**: 16:9 고화질 썸네일, 방송자 아바타, 듀레이션, 플랫폼 뱃지 위주의 시각적 탐색.
        - ② **디테일 리스트 뷰 (Compact Details List View)**: 제목, 채널, 다운로드 일시, 해상도/코덱, 용량 위주의 고밀도 정보 뷰 (컬럼별 실시간 정렬 및 필터링).
      - 키워드 인스턴트 필터, 플랫폼별(치지직/유튜브/SOOP) 원클릭 탭 필터링, 원클릭 기본 플레이어 재생, 파일 무결성 재검증 지원.
- **TUI HUD와 독립 전용 탐색기 창의 분리 및 동적 딥링크(Dynamic Deep-Link) 철학**:
  - **메인 윈도우 (Ultra-Compact TUI Console)**:
    - 탐색기를 메인 창 옆에 억지로 붙여서 창이 비대해지거나 TUI의 단정함이 훼손되는 것을 원천 차단.
    - 메인 창은 오직 순수한 "해커 감성의 미니멀 TUI 콘솔"로 컴팩트하게 유지하여 가벼움과 심미성을 100% 보존.
  - **독립 전용 미디어 탐색기 창 (Dedicated Media Explorer Window, `F4` / `E`)**:
    - 별도의 독립 윈도우(`MediaExplorerWindow`)로 기동되어, 사용자가 원할 때 대화면으로 넓혀 4~6열 대형 그리드 뷰나 와이드 디테일 테이블 뷰를 쾌적하게 활용 (듀얼 모니터 완벽 지원).
  - **두 창 간의 마법 같은 동적 딥링크(Inter-Window Dynamic Link & Focus)**:
    - 메인 TUI 콘솔의 작업 로그(진행 중인 행 또는 `[DONE]` 완료 라인)를 클릭/더블클릭하면:
      1. 미디어 탐색기 창이 아직 닫혀 있다면 즉시 자동 팝업.
      2. 이미 열려 있다면 최상단으로 포커스(Raise & Activate).
      3. 탐색기 목록에서 **해당 미디어 카드/행으로 즉각 부드러운 스크롤 이동 및 포커스 하이라이트(Highlight Ring)** 처리!
    - 물리적으로는 분리되어 있어도, 논리적으로는 단일 세션 상태 머신으로 완벽히 동기화되어 외부 윈도우 탐색기 이상의 유기적인 조작감을 제공.

---

### 2.4 자가 치유(Self-Healing) 인프라의 가시화: `LOGGING_POLICY.md` §3 준수 "3줄 프로그레스 바" 공식

- **조판 규격 SSOT 준수**:
  - `docs/guides/LOGGING_POLICY.md` 제3장(진행률 바 조판 규격)에 명시된 **"Sleek Dash & Head 프레임리스 16블록"** 표준을 엄격히 준수:

    ```text
    <GAUGE> · <PCT>% · <SPEED> · <NM> · <MSG>
    ```

  - `GAUGE`: Filled `━` (U+2501, `#E5E5E5`) · Head `╸` (U+2578, `#00D8B4`) · Empty `┈` (U+2508, `#383838`)
  - `PCT`: 4폭 우측 정렬 (`65%`)
  - `NM`: DEPS 수급량 (`47.6/47.6 MB`)
- **3줄 가시화 공식**:

  ```text
  [1줄] 경고 (Warning)  : //⚠ POT Provider 손상 감지 (0-byte main.js 아티팩트)//
  [2줄] 진행 (Progress) : ━━━━━━━━━━╸━━━━┈ · 65% · 12.4M/s ·  47.6/47.6 MB · bgutil 서버 빌드 중...
  [3줄] 완료 (Success)  : //✓ 자가 치유 완료 (POT Server 데몬 127.0.0.1:4416 기동 준비됨)//
  ```

- **스케일링 규칙**:
  - 사용자 내용 추가 : 경고와 완료 메시지 규격은 이미 코드에 작성되어 있음(영문 미니멀). 새로 작성하지 말고 그대로 사용. 로그 추가가 필요할 경우 관행을 따라 엄격하게 작성할 것
  - 치유 대상이 1개 모듈이면 3줄.
  - 치유 대상이 N개 모듈로 증가 시 진행률 바와 메시지가 N개 라인으로 병렬 증설되어 독립적으로 제자리 갱신(`is_status=True`).
  - 완료 시 단정한 카운트다운 후 메인 HUD 일상 모드로 부드럽게 복귀.

---

## 3. 7대 마일스톤 후보 전수 상세 명세 (Divergent Variations)

사용자 피드백을 통해 보강된 7가지 세부 변주 아이디어의 전체 내역이다.

---

### 🎯 Variation 1: `ui/dialogs.py` 완전 해체 및 컴포넌트 주도 Presentation 계층 구축

- **배경 및 부채**:
  - `ui/dialogs.py`가 1,321 LOC로 설계 철학 §4.1(1,000줄 강제 한도)을 위반하는 최악의 God Module로 남아 있음.
  - `ui/main_window.py` 역시 100KB에 달하며 UI 이벤트 처리, 비즈니스 호출, 상태 바인딩이 뒤엉켜 있음.
- **해결 아키텍처**:
  - `ui/dialogs/` 서브패키지 신설:
    - `ui/dialogs/settings.py` (설정 다이얼로그)
    - `ui/dialogs/cookie_select.py` (쿠키 추출 및 선택 다이얼로그)
    - `ui/dialogs/countdown.py` (액션 카운트다운 다이얼로그)
    - `ui/dialogs/verbose_log.py` (F12 저수준 감사 창)
  - `ui/presentation/` (또는 Controller 슬라이스):
    - UI 렌더링 코드와 백엔드 호출 사이를 매개하는 프레젠테이션 컨트롤러 분리.
    - 메인 윈도우는 오직 위젯 배치와 레이아웃 조립만 담당.

---

### 🚀 Variation 2: 다중 타깃 동시 다운로드 큐 & 배치 오케스트레이터

- **배경 및 사용자 니즈**:
  - 현재 Minint는 1회에 1개 URL만 순차 처리할 수 있어, 여러 클립이나 재생목록을 연속 다운로드할 때 병목 발생.
  - 파워 아카이버를 위한 동시 다운로드(Concurreny N) 및 우선순위 큐 필요.
- **해결 아키텍처**:
  - `pipeline/queue/` 도메인 신설:
    - `task_queue.py`: FIFO 및 사용자 우선순위(Priority) 작업 큐.
    - `worker_pool.py`: 사용자 설정에 따른 동시 워커 스레드 N개 관리(기본 2개, 최대 6개).
  - TUI 멀티플렉싱:
    - 4컬럼 콘솔 하단에 각 워커별 서브 프로그레스 라인을 동적으로 슬라이싱하여 표출.

---

### 🛡️ Variation 3: Framework-Agnostic 순수 파이썬 Core 분리 & Qt 종속성 격리

- **배경 및 아키텍처 결함**:
  - `minint/core/event_bus.py`가 PySide6 `QtCore.QObject`를 직접 상속받고 있어, 최하위 기반 계층이어야 할 `core/`가 거대한 GUI 프레임워크에 묶여 있음.
  - 설계 철학 §1.1(계층 경계)에 위배되며, CLI나 헤드리스 환경에서의 재사용성을 가로막음.
- **해결 아키텍처**:
  - `core/event_bus.py`를 표준 라이브러리 기반의 순수 파이썬 이벤트 브로커(Publish-Subscribe 패턴)로 전면 재작성.
  - Qt의 메인 스레드 이벤트 루프 연동은 `control/` 또는 `ui/` 계층의 `QtEventBridge` 어댑터가 담당.
  - `core/`와 `pipeline/` 전체가 GUI 라이브러리 없이 독립적으로 단위 테스트 및 실행 가능한 무결점 상태 달성.

---

### 🌐 Variation 4: 플러그형 멀티 플랫폼 미디어 엔진 (SOOP / Twitch / X)

- **배경 및 확장성**:
  - 현재 `pipeline/target_downloader/`는 치지직(`chzzk.py`)과 유튜브(`youtube_vod.py`, `youtube_live.py`)에 특화되어 있음.
  - 스트리밍 생태계의 판도 변화로 아프리카TV(SOOP) 및 트위치 클립/VOD, X(Twitter) 미디어 수급 요구 증대.
- **해결 아키텍처**:
  - `site_detector.py`의 `_DOMAIN_EXTRACTORS`를 OCP 기반 플러그인 팩토리로 확장.
  - `pipeline/target_downloader/extractors/` 체계:
    - `extractor_base.py` (인터페이스 계약)
    - `chzzk_extractor.py`
    - `youtube_extractor.py`
    - `soop_extractor.py` (신규: SOOP 라이브 HLS 및 다시보기 VOD 파싱)
    - `twitch_extractor.py` (신규: 트위치 HLS 프록시 및 클립 파싱)
  - 새 플랫폼이 추가되어도 오케스트레이터 코드 수정 0건 보장.

---

### 🖥️ Variation 5: 미니멀 TUI + 카드형 미디어 쉘프(Shelf) 하이브리드 UX

- **배경 및 접근성**:
  - 텍스트 콘솔만으로는 일반 사용자가 분석된 방송 정보나 다운로드 결과를 한눈에 체감하기 어려움.
- **해결 아키텍처**:
  - **상단 메타데이터 프리뷰 패널**:
    - URL 입력 즉시 비동기 분석 $\rightarrow$ 썸네일, 스트리머명, 방송 제목, 화질 목록이 카드 형태로 렌더링.
  - **중앙 하이브리드 TUI 로그**:
    - 기존의 정갈한 미니멀 TUI 콘솔 유지.
  - **하단 미디어 쉘프 (완료 보관함 서랍)**:
    - 접이식 서랍(Drawer) 형태로 완료된 파일 목록 표시, 더블클릭 시 재생, 우클릭 폴더 열기.

---

### 🔍 Variation 6: 실시간 인프라 헬스 HUD & 비주얼 자가 치유 인디케이터

- **배경 및 피드백**:
  - 사용자 승인: "치유대상 모듈당 3줄(경고 $\rightarrow$ 프로그레스 바 $\rightarrow$ 완료)로 심플하고 명확하게 가시화."
- **해결 아키텍처**:
  - `ui/components/healing_overlay.py` (또는 인라인 콘솔 패널):
    - 기동 시 또는 런타임 결함 발생 시 평상시 TUI 화면 상단에 3줄 블록 자동 렌더링.
    - 다중 모듈 결함 시 슬롯 N개로 동적 확장.
    - 복구 완료 후 1.5초 뒤 부드럽게 페이드아웃 또는 메인 TUI로 전환.
  - 헤더바 4대 인프라 뱃지:
    - `[FFmpeg: OK] [yt-dlp: OK] [Node: OK] [POT: STANDBY]` 형태의 미니멀 텍스트 뱃지 상시 표출.

---

### 🔐 Variation 7: Chromium v127+ App-Bound 쿠키 암호화 돌파 및 BYO 볼트 (핵심 경쟁력)

- **배경 및 시장 결함**:
  - Chrome 127부터 도입된 Windows App-Bound Encryption은 시스템 DPAPI 키를 SYSTEM 권한 서비스로 보호하여 일반 사용자 프로세스(yt-dlp 등)의 무단 복호화를 원천 차단함.
  - 이로 인해 전 세계 대부분의 다운로더(Hitomi Downloader 등)가 크롬/엣지 쿠키 추출 기능을 상실함.
- **해결 전략 (3대 돌파 방안)**:
  - **전략 A (브라우저 디버깅 포트 기반 덤프)**:
    - Chrome/Edge를 원격 디버깅 포트(`--remote-debugging-port`)로 임시 구동하여 Chrome DevTools Protocol(CDP)의 `Network.getCookies` API를 통해 합법적이고 안전하게 세션 쿠키 수급.
  - **전략 B (사용자 전용 초경량 브라우저 확장 프로그램 연동)**:
    - 로컬 소켓과 통신하는 Minint 공식 익스텐션을 통해 원클릭으로 활성 탭 쿠키를 안전하게 전송받는 BYO 인터페이스.
  - **전략 C (DPAPI-Bound 권한 우회/엘리베이션 연구 또는 Firefox 원클릭 포워딩)**:
    - Firefox(해당 보안 미적용) 또는 백업 프로필 기반의 안전한 추출 경로 지원.
- **설계 철학 부합도**: 설계 철학 §9 (법적 컴플라이언스 및 BYO 인터페이스 분리)를 준수하며 최고의 기술적 차별성 확보.

---

## 4. 토론 및 수렴 (Evaluate & Converge 방향성)

사용자 피드백에 따라 마일스톤의 우선순위는 다음과 같이 수렴된다:

1. **최우선 과제 (Phase 1 마일스톤)**: **내부 건전성 완성 및 자가치유 가시화**
   - Variation 1 (`ui/dialogs.py` 해체) + Variation 3 (`core` Qt 결합 해소) + Variation 6 (자가치유 3줄 프로그레스 바 HUD).
2. **차순위 과제 (Phase 2 마일스톤)**: **도메인 파이프라인 확장 및 킬러 기능 탑재**
   - Variation 4 (SOOP/트위치 멀티 플랫폼 OCP) + Variation 7 (Chromium 쿠키 암호화 돌파 & 프록시/DPI).
3. **완성 과제 (Phase 3 마일스톤)**: **동시성 큐 및 하이브리드 프리뷰 UX 완성**
   - Variation 2 (다중 동시 다운로드 큐) + Variation 5 (미니멀 TUI + 하이브리드 프리뷰 쉘프).

이 전수 기획 내역은 향후 모든 마일스톤 수립 시 설계 철학과 일치하는 영구적인 SSOT 자양분으로 기능한다.
