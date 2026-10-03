<!-- PROJECT LOGO & HERO BANNER (향후 에셋 제작 시 아래 주석 해제) -->
<!--
<div align="center">
  <img src="assets/banner.png" alt="Minint Banner" width="720"/>
</div>
-->

# Minint

<div align="center">

[![Python 3.12](https://img.shields.io/badge/Python-3.12.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/GUI-PySide6-41CD52?logo=qt&logoColor=white)](https://pypi.org/project/PySide6/)
[![yt-dlp](https://img.shields.io/badge/Engine-yt--dlp-FF0000?logo=youtube&logoColor=white)](https://github.com/yt-dlp/yt-dlp)
[![uv](https://img.shields.io/badge/Packaging-uv-DE5FE9?logo=astral&logoColor=white)](https://github.com/astral-sh/uv)
[![CI Gate](https://img.shields.io/badge/CI-Passing-brightgreen.svg)](https://github.com/)
[![License: Proprietary](https://img.shields.io/badge/License-Proprietary-red.svg)](LICENSE)

**YouTube와 치지직(Chzzk) 미디어를 가장 빠르고 안정적으로 추출하는 Hyper-Minimalist Modern Flat TUI 다운로더**  
OS 순정 GUI의 번잡함을 배제하고, `fzf`·`lazygit` 감성의 모노스페이스 콘솔 위에서 3계층 우회 파이프라인으로 고화질 VOD와 실시간 라이브를 완벽하게 수급합니다.

**버전**: `v4.0.0`
</div>

---

## ⚡ Quick Start

`uv` 패키지 관리자를 통해 의존성 격리 환경에서 즉시 실행할 수 있습니다.

```bash
# 저장소 복제 및 실행 (uv 환경 자동 동기화)
git clone https://github.com/your-username/Minint.git
cd Minint
uv run python main.py
```

> **Zero-Setup Runtime**: FFmpeg, Node.js, yt-dlp, PO Token 서버 등 모든 외부 엔진은 앱 첫 실행 시 OS 표준 앱 데이터 경로(macOS `~/Library/Application Support/Minint`, Windows `%LOCALAPPDATA%\Minint`)에 **자동 격리 수급**되므로 시스템 PATH를 오염시키지 않습니다.

---

## ✨ 핵심 특장점 (Key Features)

- **🎨 Modern Monospace Flat TUI**: OS 순정 창 스타일을 걷어내고 Cascadia Mono 기반의 픽셀 퍼펙트 모노스페이스 조판과 16칸 프레임리스 투톤 게이지(`━╸┈`)를 제공합니다.
- **🛡️ 3계층 우회 파이프라인 (Three-Layer Bypass)**: yt-dlp 순정 네이티브 모드를 1차로 활용하며, 연령제한이나 봇 체크 감지 시 자체 Node.js 기반 POT 서버를 조건부 기동하여 4K/60fps 풀포맷 분리 스트림을 뚫어냅니다.
- **⚡ 실시간 스트림 & 클립 무결성 녹화**: 치지직 라이브 및 클립을 FFmpeg 로컬 파이프라인으로 연결하여 스트림 중단 없이 최고 화질로 저장합니다.
- **🔒 Zero-Trust & Single Source of Truth**: 모든 상태와 설정, 외부 바이너리는 OS 표준 앱 데이터 경로의 `Minint` 단일 루트에서 관리되며, 파일 손상 시 자가치유(Self-Healing) 신호 메커니즘이 작동합니다.
- **🎯 TUI & F12 채널 격리**: 일상적인 진행 상황은 미니멀 4컬럼 TUI(`STAGE │ STATUS │ SCOPE │ MSG`)로 간결하게 표시하고, 상세 CLI 명령어와 네트워크 원문은 `F12` 창으로 전량 보존합니다.

---

## 🖥️ 워크플로우 & UI 인터페이스

<!-- DEMO GIF / WEBP (추후 녹화 에셋 추가 시 주석 해제) -->
<!--
<div align="center">
  <img src="assets/demo.gif" alt="Minint Demo" width="700"/>
</div>
-->

### 3단 Flat 레이아웃 구조

```text
┌────────────────────────────────────────────────────────────────────────┐
│  /Downloads/Minint      F1 Change · F2 Open · F12 Log · F3 Settings     │ ← Configuration Bar
├────────────────────────────────────────────────────────────────────────┤
│  > https://www.youtube.com/watch?v=...     F4 Load .txt · ↵ Start · ESC │ ← Input & Action Bar
├────────────────────────────────────────────────────────────────────────┤
│  [13:41:46] SYS    │ OK    │ MAIN  │ Environment ready                  │
│  [13:41:47] ANAL   │ RUN   │ YT    │ analyzing...                       │ ← Live Console Monitor
│  [13:41:49] ANAL   │ OK    │ YT    │ [채널명] 영상 제목                  │   (제자리 갱신 &
│  [13:41:49]        │       │ AVAIL │ [vod] [public]                     │    16블록 선두 게이지)
│  [13:41:50] DL     │ RUN   │ YT    │ ━━━━━━━╸┈┈┈┈┈┈┈┈  65% · 12.4M/s   │
└────────────────────────────────────────────────────────────────────────┘
```

1. **상단 (Configuration Bar)**: 현재 다운로드 경로 확인 및 `F1`~`F3`, `F12` 핫키 내비게이션
2. **중간 (Input & Action Bar)**: 프롬프트(`>`) 기반 URL 입력창 및 배치 파일 로드(`F4`), 즉시 시작(`↵`), 취소(`ESC`)
3. **하단 (Live Console Monitor)**: 20Hz 타깃형 제자리 갱신($O(1)$)으로 깜빡임 없는 프로그레스 바 렌더링

---

## 📚 공식 기술 문서 허브 (Documentation Hub)

Minint는 철저한 단일 책임 원칙(SRP)과 가드레일 하에 운영됩니다. 시스템의 세부 스펙은 아래 문서에서 확인할 수 있습니다.

| 도메인 | 문서 링크 | 핵심 내용 |
| :--- | :--- | :--- |
| **통합 인덱스** | [HANDOVER.md](docs/HANDOVER.md) | 프로젝트 전체 개요, 기술 스택, 폴더 구조 및 내비게이션 맵 |
| **핵심 아키텍처** | [core_pipeline_architecture.md](docs/architecture/core_pipeline_architecture.md) | 6대 계층 구조, 90개 모듈 전수 명세, 3계층 우회 파이프라인 |
| **UI 및 시그널** | [ui_and_signal_map.md](docs/architecture/ui_and_signal_map.md) | TUI 조판 표준, 기동 시퀀스, Worker↔UI 시그널 계약 트리 |
| **로깅 정책** | [LOGGING_POLICY.md](docs/guides/LOGGING_POLICY.md) | 4컬럼 고정 규격, 16블록 선두 게이지, F12 `is_progress` 격리 원칙 |
| **개발 가드레일** | [DEVELOPMENT_GUARDRAILS.md](docs/guides/DEVELOPMENT_GUARDRAILS.md) | **필독**: 51개 시스템 불변식, 회귀 방지(하지 말 것) 실사례 |
| **테스트 가이드** | [TESTING_GUIDE.md](docs/guides/TESTING_GUIDE.md) | CI 파이프라인 게이트, 76개 모듈 테스트 자산 및 5대 유지보수 원칙 |
| **릴리즈 & CI/CD** | [release-and-cicd.md](docs/guides/release-and-cicd.md) | 버전 관리(SSOT), `bump_version.py`, Qt 체리피킹 및 OS별 빌드 절차 |

---

## 💡 세부 설정 및 고급 사용자 가이드

<details>
<summary><b>⚙️ 설정 파일 (`dl_config.json`) 가이드 펼치기</b></summary>

설정 파일은 앱 상태 루트(macOS `~/Library/Application Support/Minint/dl_config.json`, Windows `%LOCALAPPDATA%\Minint\dl_config.json`)에 저장되며, `F3 Settings` 모달 창 또는 직접 수정을 통해 제어할 수 있습니다.

| 키 이름 | 기본값 | 설명 |
| :--- | :--- | :--- |
| `download_path` | `""` | 영상 저장 디렉터리 경로 (비어있을 시 OS 다운로드 기본 폴더) |
| `container` | `"mp4"` | 기본 출력 컨테이너 포맷 (`"mp4"`, `"mkv"`) |
| `max_video_res` | `"none"` | 최대 해상도 제한 (`"none"`, `"1080p"`, `"720p"` 등) |
| `embed_subtitles` | `false` | 자막 스트림 컨테이너 내장 여부 |
| `audio_only` | `false` | 음원만 추출 (`.mp3` / `.m4a` 자동 변환) |
| `fast_download` | `true` | 다중 스레드 청크 분할 고속 다운로드 활성화 |
| `remove_duplicates` | `true` | 이미 다운로드된 파일 존재 시 건너뛰기 |
| `auto_open_folder` | `true` | 다운로드 완료 시 탐색기/Finder 자동 실행 |
| `browser_cookie` | `"auto"` | 멤버십/연령제한 우회용 브라우저 쿠키 소스 (`"auto"`, `"chrome"`, `"edge"`, `"brave"` 등) |
| `update_channel` | `"stable"` | yt-dlp 수급 채널 (`"stable"`, `"nightly"`) |

</details>

<details>
<summary><b>⌨️ 전체 단축키 매핑 (Hotkeys) 펼치기</b></summary>

| 단축키 | 위치 | 동작 |
| :--- | :--- | :--- |
| `F1` | 상단 바 | 다운로드 저장 폴더 선택 대화상자 열기 |
| `F2` | 상단 바 | 현재 설정된 다운로드 완료 폴더를 OS 탐색기에서 열기 |
| `F3` | 상단 바 | 환경설정 다이얼로그(`SettingsDialog`) 호출 |
| `F4` | 입력창 | 텍스트 파일(`.txt`)로부터 다운로드할 URL 일괄 불러오기 |
| `F12` | 전역 | 저수준 CLI/네트워크 원문 감사용 상세 로그(`VerboseLogWindow`) 토글 |
| `Enter` (`↵`) | 입력창 | 입력된 URL에 대한 즉시 분석/다운로드 작업 시작 |
| `ESC` | 입력창 | 입력창 텍스트 지우기 또는 진행 중인 다운로드 작업 취소(`Abort`) |

</details>

<details>
<summary><b>🛠️ 문제 해결 (Troubleshooting & FAQ) 펼치기</b></summary>

#### Q. 첫 실행 시 다운로드가 멈춰 있는 것처럼 보입니다.
- **A**: 첫 실행 시 시스템 격리 저장소(OS 표준 앱 데이터 경로의 `Minint` 폴더)로 FFmpeg, Node.js 런타임, yt-dlp 등의 핵심 바이너리를 자동 프로비저닝합니다. 네트워크 환경에 따라 약 10~30초 소요될 수 있으며, `F12`를 누르면 실시간 다운로드 바이트 및 수급 로그를 확인할 수 있습니다.

#### Q. 1080p 이상의 고화질 스트림이나 멤버십 영상이 다운로드되지 않습니다.
- **A**: `F3` 설정에서 `browser_cookie`를 사용 중인 브라우저(Chrome, Edge 등)로 지정하십시오. 로그인 세션 쿠키가 연동되어 고화질 및 멤버십 전용 스트림이 정상 수급됩니다.

#### Q. 바이너리가 손상되었거나 강제 재설치가 필요합니다.
- **A**: 앱 데이터 폴더(macOS `~/Library/Application Support/Minint/`, Windows `%LOCALAPPDATA%\Minint\`) 내부의 `ffmpeg/`, `node/`, `yt-dlp/` 폴더를 삭제하고 앱을 다시 실행하면, 앱 기동 시 최신 바이너리로 깨끗하게 자동 재수급됩니다.

</details>

<details>
<summary><b>📦 로컬 빌드 및 패키징 (PyInstaller) 펼치기</b></summary>

PySide6 미사용 모듈(WebEngine, 3D 등)을 빌드에서 제외(체리피킹)하여 배포 파일 크기를 35% 이상 절감합니다.

> **⚠️ 빌드 모드 정책**: 이 프로젝트는 **`--onedir` 모드를 고정**으로 사용합니다.  
> 소스 비공개 독점 배포 시 PySide6 LGPL-3.0 §4(d)(1) 준수를 위해 Qt `.dll` 파일이 개별 파일로 존재해야 합니다.  
> `--onefile`로의 전환은 라이선스 정책 위반 위험이 있으므로 금지합니다. 자세한 내용은 [THIRDPARTY.md](THIRDPARTY.md)를 참조하십시오.

```bash
# Windows / macOS --onedir 포터블 빌드 실행
uv run pyinstaller Minint.spec

# 산출물 확인 (--onedir 구조)
# Windows: dist/Minint/Minint.exe  (Qt .dll 파일 동일 디렉터리에 공존)
# macOS:   dist/Minint/Minint.app
```

</details>

---

## 📄 라이선스 (License)

본 프로젝트의 소스코드는 **비공개 독점 소프트웨어**입니다. 저작권자의 사전 서면 동의 없이 복사, 수정, 배포를 금지합니다.

단, 기저 오픈소스 컴포넌트(PySide6 LGPL-3.0, PyInstaller GPL-2.0+Exception 등)에 관한 제3자 라이선스 고지 의무를 성실히 이행합니다.

➡️ 전체 라이선스 분석 및 제3자 고지: **[LICENSE](LICENSE)** · **[THIRDPARTY.md](THIRDPARTY.md)**
