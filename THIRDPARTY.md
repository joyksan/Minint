# THIRDPARTY.md — 제3자 오픈소스 고지문

> **기준선**: v4.0.0 (2026-10-03)  
> 이 문서는 ChzzkTube가 의존하거나 런타임에 사용하는 오픈소스 컴포넌트의 라이선스를 고지합니다.  
> LGPL 컴포넌트(PySide6)는 동적 링크 방식으로 사용하며, 수정하지 않습니다.  
> **빌드 방식**: PyInstaller `--onedir` 모드 고정 (소스 비공개 독점 배포 LGPL 준수 전제조건)

---

## 라이선스 한도 분석 (내가 주장할 수 있는 범위)

### 결론 요약

| 라이선스 선택지 | 가능 여부 | 근거 |
|:---|:---:|:---|
| **독점 소프트웨어 (All Rights Reserved)** ← **현재 채택** | ✅ 가능 | `--onedir` 빌드로 LGPL §4(d)(1) 충족 + PyInstaller Bootloader Exception |
| MIT / Apache-2.0 | ✅ 가능 | 퍼미시브, 모든 의존성과 호환 |
| GPL-3.0 | ✅ 가능 | 모든 의존성과 호환됨 |
| **독점 + `--onefile`** | ❌ 불가 | Qt `.dll` 교체 불가 → LGPL §4(d)(1) 위반 위험 |
| **독점 + 소스 비공개 + `--onefile` + Qt 교체 권리 미부여** | ❌ 불가 | PySide6 LGPL-3.0 §4 명백한 위반 |

> [!IMPORTANT]
> **`--onefile` 빌드는 이 프로젝트에서 금지된 설계 방향이다.**  
> 소스 비공개 독점 배포를 유지하려면 `--onedir` 모드를 반드시 고수해야 한다.  
> `--onefile`로 전환 시 LGPL §4(d)(1) 위반을 피하려면 소스 공개 또는 상업용 Qt 라이선스 구매가 필요하다.

### 핵심 제약 분석

#### 1. PySide6 (LGPL-3.0)
- **현재 사용 방식**: 동적 링크 (pip install, PyInstaller 번들 내 `.dll`/`.so` 분리 유지)
- **빌드 모드**: `--onedir` — Qt `.dll` 파일이 애플리케이션 디렉터리에 개별 파일로 존재
- **LGPL §4(d)(1) 이행**: 사용자가 Qt 라이브러리를 직접 교체 가능한 구조 → **의무 충족**
- **의무사항**:
  1. LGPL-3.0 라이선스 고지문 배포물에 포함 → `LICENSE` 파일의 Third-Party Notices 섹션이 충족
  2. 사용자의 Qt 라이브러리 교체 권리 보장 → `--onedir`의 개별 `.dll` 구조가 충족
  3. PySide6 라이브러리 자체를 수정하지 않을 것 → 미수정 확인
- **결론**: `--onedir` 유지 시 소스 비공개 독점 배포 가능

#### 2. PyInstaller (GPL-2.0 + Bootloader Exception)
- **Bootloader Exception 원문 핵심**:  
  *"In addition to the permissions in the GNU General Public License, the Free Software Foundation gives you unlimited permission to link or combine this compiled executable with other programs..."*
- **해석**: PyInstaller 부트로더로 패키징된 애플리케이션은 GPL 전파 없이 독점 소프트웨어로 배포 가능
- **결론**: 독점 라이선스 가능. 부트로더 소스를 수정하지 않는 한 `--onedir`/`--onefile` 모두 무제한 허용 (단, `--onefile`은 PySide6 LGPL 문제로 별도 제약)

#### 3. yt-dlp (Unlicense — 사실상 공용 영역)
- ChzzkTube venv에 **포함되지 않음** (ADR-016: 런타임 외부 수급)
- 사용자가 직접 다운로드하여 앱 상태 디렉토리에 배치하는 구조
- **라이선스 영향**: ChzzkTube 코드에 yt-dlp 라이선스가 전파되지 않음 (subprocess/import 분리)
- **단, 배포 시 yt-dlp를 함께 번들링한다면**: Unlicense이므로 어떤 라이선스와도 충돌 없음

#### 4. 기타 의존성 (MIT/BSD — 제약 없음)
모두 퍼미시브 라이선스. 독점 라이선스와 충돌하지 않으며 의무 고지만 이행하면 됨.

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

배포 바이너리(PyInstaller `--onedir` 번들)를 공개 배포할 때 충족해야 할 의무:

- [ ] 이 `THIRDPARTY.md` 파일을 배포물에 포함
- [ ] `LICENSE` 파일(Proprietary + Third-Party Notices)을 배포물에 포함
- [ ] PySide6 LGPL-3.0 원문 고지 (`LICENSE` 파일의 PYSIDE6 섹션 또는 링크 제공)
- [x] **`--onedir` 모드 고정**: Qt `.dll`/`.so` 파일이 애플리케이션 디렉터리 내 개별 파일로 존재하는지 확인 (LGPL §4(d)(1) 필수 전제조건)
- [ ] FFmpeg를 함께 배포하는 경우: 해당 빌드의 라이선스(LGPL/GPL 여부) 별도 고지

> [!CAUTION]
> **`--onefile` 빌드로 전환하는 순간 이 체크리스트는 무력화된다.**  
> `--onefile`은 Qt `.dll`을 단일 실행 파일 내부에 압축 내장하므로 사용자의 교체 권리가 기술적으로 박탈된다.  
> 전환이 필요할 경우 반드시 라이선스 정책 재검토 후 진행할 것.

---

*이 문서는 법적 조언이 아닙니다. 상업적 배포 또는 법적 확실성이 필요한 경우 라이선스 전문가의 검토를 권장합니다.*
