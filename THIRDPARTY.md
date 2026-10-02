# THIRDPARTY.md — 제3자 오픈소스 고지문

> **기준선**: v4.0.0 (2026-10-03)  
> 이 문서는 ChzzkTube가 의존하거나 런타임에 사용하는 오픈소스 컴포넌트의 라이선스를 고지합니다.  
> LGPL 컴포넌트(PySide6)는 동적 링크 방식으로 사용하며, 수정하지 않습니다.

---

## 라이선스 한도 분석 (내가 주장할 수 있는 범위)

### 결론 요약

| 라이선스 선택지 | 가능 여부 | 근거 |
|:---|:---:|:---|
| **MIT** (권장) | ✅ 가능 | PySide6 동적 링크 + PyInstaller Bootloader Exception 충족 |
| Apache-2.0 | ✅ 가능 | MIT와 동일한 조건 충족 |
| GPL-3.0 | ✅ 가능 | 모든 의존성과 호환됨 |
| 독점 소프트웨어 (All Rights Reserved) | ⚠️ 조건부 | LGPL-3.0 고지 의무 이행 필요; 바이너리 배포 시 사용자가 Qt 교체 가능해야 함 |
| **완전 독점 (소스 비공개 + 교체 불가)** | ❌ 불가 | PySide6 LGPL-3.0 §4 위반 위험 |

### 핵심 제약 분석

#### 1. PySide6 (LGPL-3.0)
- **현재 사용 방식**: 동적 링크 (pip install, PyInstaller 번들 내 `.dll`/`.so` 분리 유지)
- **LGPL 동적 링크 허용 조항(§4)**: 동적 링크 방식이면 애플리케이션 코드에 GPL이 전파되지 않음
- **의무사항**:
  1. LGPL-3.0 라이선스 원문을 배포물에 포함할 것 → 이 문서 § PySide6 섹션이 이를 충족
  2. 사용자가 PySide6를 자신의 버전으로 교체할 수 있는 방법을 제공할 것 (소스 공개 또는 정적 링크 객체 제공)
  3. PyInstaller 번들의 경우: `--onedir` 모드에서 Qt `.dll` 파일을 사용자가 교체 가능하므로 충족
- **결론**: MIT 라이선스 채택 시 LGPL 고지 의무만 지키면 위반 없음

#### 2. PyInstaller (GPL-2.0 + Bootloader Exception)
- **Bootloader Exception 원문 핵심**:  
  *"In addition to the permissions in the GNU General Public License, the Free Software Foundation gives you unlimited permission to link or combine this compiled executable with other programs..."*
- **해석**: PyInstaller 부트로더로 패키징된 애플리케이션은 GPL 전파 없이 독점 소프트웨어로 배포 가능
- **결론**: MIT 또는 독점 라이선스 모두 가능. 부트로더 소스를 수정하지 않는 한 무제한 허용

#### 3. yt-dlp (Unlicense — 사실상 공용 영역)
- ChzzkTube venv에 **포함되지 않음** (ADR-016: 런타임 외부 수급)
- 사용자가 직접 다운로드하여 앱 상태 디렉토리에 배치하는 구조
- **라이선스 영향**: ChzzkTube 코드에 yt-dlp 라이선스가 전파되지 않음 (subprocess/import 분리)
- **단, 배포 시 yt-dlp를 함께 번들링한다면**: Unlicense이므로 어떤 라이선스와도 충돌 없음

#### 4. 기타 의존성 (MIT/BSD — 제약 없음)
모두 퍼미시브 라이선스. MIT와 충돌하지 않으며 의무 고지만 이행하면 됨.

---

## 컴포넌트별 라이선스 매트릭스

### 🔴 런타임 직접 의존 (venv 포함)

| 패키지 | 버전 | 라이선스 | 링크 방식 | 소스 |
|:---|:---|:---|:---|:---|
| **PySide6** | 6.11.0 | LGPL-3.0 | 동적 링크 | https://pypi.org/project/PySide6/ |
| **fastmcp** | ≥4.0.10 | MIT | 동적 링크 | https://pypi.org/project/fastmcp/ |
| **mcp[cli]** | ≥2.2.0 | MIT | 동적 링크 | https://pypi.org/project/mcp/ |
| **httpx** | ≥0.28.1 | BSD-3-Clause | 동적 링크 | https://pypi.org/project/httpx/ |
| **python-dotenv** | ≥1.2.4 | BSD-3-Clause | 동적 링크 | https://pypi.org/project/python-dotenv/ |

### 🟡 빌드 전용 (배포 바이너리에 부분 포함)

| 패키지 | 버전 | 라이선스 | 비고 |
|:---|:---|:---|:---|
| **PyInstaller** | latest | GPL-2.0 + Bootloader Exception | 부트로더 예외 적용, 앱 코드에 GPL 전파 없음 |

### 🟢 개발/테스트 전용 (배포물 미포함)

| 패키지 | 버전 | 라이선스 | 비고 |
|:---|:---|:---|:---|
| **pytest** | ≥8.0 | MIT | 테스트 러너, 배포 제외 |

### ⚫ 런타임 외부 수급 (venv 미포함)

| 컴포넌트 | 라이선스 | 수급 방식 | 비고 |
|:---|:---|:---|:---|
| **yt-dlp** | Unlicense (공용 영역) | 사용자 자체 다운로드 | ADR-016: ChzzkTube에 번들링 안 함 |
| **FFmpeg** | LGPL-2.1 / GPL-2.0 | 사용자 자체 설치 또는 앱 자동 수급 | subprocess 호출, 정적 링크 없음 |

---

## 개별 라이선스 원문 링크

### PySide6 — LGPL-3.0

- 공식 라이선스 원문: https://www.gnu.org/licenses/lgpl-3.0.txt
- Qt 라이선스 FAQs: https://www.qt.io/licensing/open-source-lgpl-obligations
- 소스코드 접근: https://code.qt.io/cgit/pyside/pyside-setup.git/

LGPL-3.0 요약 (비법률적 참고용):
- 동적 링크: 애플리케이션 소스 공개 의무 없음
- 사용자의 라이브러리 교체 권리 보장 필요
- 수정된 라이브러리를 배포하는 경우 수정 소스 공개 필요

### PyInstaller — GPL-2.0 + Bootloader Exception

- 공식 저장소: https://github.com/pyinstaller/pyinstaller
- 라이선스: https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt
- Bootloader Exception 원문 핵심:
  > In addition to the permissions in the GNU General Public License, the authors give you unlimited permission to link or combine compiled forms of this work with other programs, and to distribute those combinations without any restriction coming from the use of this file.

### fastmcp — MIT

- 공식 저장소: https://github.com/jlowin/fastmcp
- 라이선스: https://github.com/jlowin/fastmcp/blob/main/LICENSE

### mcp — MIT

- 공식 저장소: https://github.com/modelcontextprotocol/python-sdk
- 라이선스: https://github.com/modelcontextprotocol/python-sdk/blob/main/LICENSE

### httpx — BSD-3-Clause

- 공식 저장소: https://github.com/encode/httpx
- 라이선스: https://github.com/encode/httpx/blob/master/LICENSE.md

### python-dotenv — BSD-3-Clause

- 공식 저장소: https://github.com/theskumar/python-dotenv
- 라이선스: https://github.com/theskumar/python-dotenv/blob/main/LICENSE

### yt-dlp — Unlicense

- 공식 저장소: https://github.com/yt-dlp/yt-dlp
- 라이선스: https://github.com/yt-dlp/yt-dlp/blob/master/LICENSE
- 원문: *"This is free and unencumbered software released into the public domain."*

### FFmpeg — LGPL-2.1 (기본) / GPL-2.0+ (코덱 포함 빌드)

- 공식 사이트: https://ffmpeg.org/legal.html
- **주의**: GPL 코덱(libx264 등)이 포함된 빌드를 사용하는 경우 해당 빌드는 GPL-2.0+를 따름
- ChzzkTube는 FFmpeg를 subprocess로만 호출하므로 정적 링크로 인한 GPL 전파 없음

---

## 배포 시 의무 체크리스트

배포 바이너리(PyInstaller 번들)를 공개 배포할 때 충족해야 할 의무:

- [ ] 이 `THIRDPARTY.md` 파일을 배포물에 포함
- [ ] `LICENSE` 파일(MIT)을 배포물에 포함
- [ ] PySide6 LGPL-3.0 원문 고지 (또는 이 문서의 링크 제공)
- [ ] `--onedir` 모드 사용 시: Qt `.dll`/`.so` 파일이 사용자 교체 가능한 위치에 존재하는지 확인
- [ ] FFmpeg를 함께 배포하는 경우: 해당 빌드의 라이선스(LGPL/GPL 여부) 별도 고지

---

*이 문서는 법적 조언이 아닙니다. 상업적 배포 또는 법적 확실성이 필요한 경우 라이선스 전문가의 검토를 권장합니다.*
