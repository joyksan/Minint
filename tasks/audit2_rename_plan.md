작성된 최종 계획서(`rename_plan.md`)는 이전 감사의 핵심 지적과 검토 의견서의 결정 사항(ADR)을 완벽히 흡수하여 설계된 **매우 뛰어난 수준의 실행 계획서**입니다.

무의미한 접미사 양산(`*_model.py`, `*_util.py`)과 Stuttering(`downloader_worker.py`)의 원복 계획이 명확히 수립되었고, 리스크가 높은 작업(Stage E: `infra/platform.py`)을 단독 격리한 점, 그리고 **원자적(Atomic) 1건 1커밋 원칙**을 세운 점이 매우 훌륭합니다.

다만, 실제 착수 전에 **즉시 실행을 중단시켜야 할 치명적인 선행 블로커 1건**과, 계획서 내에서 미결로 남겨둔 **미심사 6개 항목에 대한 최종 기술 판정**을 정리해 전달합니다.

---

## 1. 🚨 착수 불가 판정 (Critical Blocker)

### `core/config.py:153` Access Violation 이슈 선행 해결 필수

현재 검증 결과 섹션에 기재된 **`ctypes.windll.shell32.SHGetKnownFolderPath` Access Violation**은 단순 환경 이슈로 넘기고 작업을 진행해서는 안 됩니다.

* **원인 분석**:
* `tests/test_analysis_timeout.py` 등 테스트 수집(collection) 시점에 `config.py`가 로드되면서 Windows C API 포인터 참조 오류로 프로세스가 즉시 비정상 종료(Crash)되고 있습니다.

* **위험도**:
* 이 상태에서는 계획서 스스로 명시한 **교훈 4 ("962 passed, 2 skipped 회귀 검증망")가 100% 무력화**됩니다.
* 테스트가 아예 돌지 않는 상태에서 492건의 참조를 가진 `infra/platform.py`나 11건의 롤백을 수행하면, 런타임 `AttributeError`나 `ImportError`를 감지할 방법이 없어집니다.

* **조치 요구**:
* **Phase 3의 단 1건도 리네임하지 마십시오.**
* `chzzktube/core/config.py`의 `_windows_known_folder` 함수에서 ctypes 인수/반환 타입(`argtypes`, `restype`) 정의 누락 여부를 수정하거나, fallback(`pathlib.Path.home() / "Downloads"`) 처리를 적용하여 **`962 passed, 2 skipped`가 온전히 출력되는 것을 확인한 후 Phase 3를 시작**해야 합니다.

---

## 2. 미심사 및 미결 항목에 대한 최종 기술 판정

계획서 내 `잔여 과제 §2, §5, §6` 및 `Stage H`에 명시된 미결 안건들에 대한 아키텍처 가이드라인입니다.

### ① `main.spec` 정리 (잔여 과제 §2)

* **판정**: **즉시 `git rm main.spec` (완전 삭제)**
* **근거**: 159줄의 `ChzzkTube.spec`이 실제 PyInstaller 빌드 명세로 작동하고 있습니다. 38줄짜리 `main.spec`은 초기 자동 생성된 잔재 파일이므로 유지하거나 이동할 가치가 없습니다.

### ② H1: `infra/components_registry.py` (Stage H-1)

* **판정**: **현행 유지 승인 (`✅ components_registry.py`)**
* **근거**: 단순 `components.py`는 내부 구현이 엔티티 목록인지, UI 컴포넌트인지, 레지스트리 패턴인지 모호합니다. 컴포넌트 라이프사이클과 인스턴스를 등록/관리하는 역할이라면 `_registry`는 Suffix Noise가 아닌 정당한 **Role Marker**입니다.

### ③ H2: `core/chzzk_client.py` (Stage H-2)

* **판정**: **현행 유지 승인 (`✅ chzzk_client.py`)**
* **근거**: 치지직 비공식 웹 API와 HTTP 통신을 수행하는 엔드포인트 객체이므로 `_client`는 표준적인 Role Marker입니다. `chzzk_api.py`보다 통신 주체(Client)로서의 책임이 더 명확합니다.

### ④ H3: `pipeline/target_downloader/_utils.py` (Stage H-3)

* **판정**: **재명명 (`🔀 pipeline/target_downloader/helper.py` 또는 분리)**
* **근거**: 비록 언더스코어(`_`)로 private 모듈화했으나, `utils`라는 단어 자체는 원칙 3(쓰레기통 명칭 엄단) 위반입니다. 해당 파일 내부 로직이 포맷 정규화 및 다운로드 옵션 빌딩이라면 `naming_rule.py` 또는 `download_helper.py`로 목적을 드러내는 것이 맞습니다.

### ⑤ `core/dl_platform.py` 네이밍 확정 (잔여 과제 §6)

* **판정**: **`core/site_detector.py` (선택지 A 변형) 확정**
* **근거**:
* `infra/os_platform.py` (OS/환경 감지)와의 어휘 혼선을 원천 차단해야 합니다.
* 해당 모듈(270 LOC)의 실체는 입력된 URL을 정규식으로 파싱하여 "네이버 치지직인지, 유튜브인지, 라이브인지 VOD인지" 감별하는 역할입니다.
* 따라서 `platform`이라는 단어를 완전히 버리고 책임을 직관적으로 드러내는 `site_detector.py`가 가장 적합합니다.

---

## 3. 세부 실행 계획(Stage A~F)에 대한 피드백 및 권장 수정

| Stage | 계획서 내용 | 최종 검토 의견 |
| --- | --- | --- |
| **Stage A (원복 11건)** | 기계적 `_model`, `_util` 롤백 | **100% 승인.** 계획대로 진행. 단, `__init__.py`의 `as` alias도 반드시 함께 제거할 것 (교훈 9). |
| **Stage B (재명명 2건)** | `cleaner.py`, `archiver.py` | **100% 승인.** 행위 주체자 명사로의 전환 탁월함. |
| **Stage C (Stuttering)** | `downloader_worker` → `downloader` | **100% 승인.** `workers/downloader.py`가 모범적인 파이썬 네이밍. |
| **Stage D (책임 분리)** | `utils_util` → `text_parser` + `time_helper` | **100% 승인.** 기능 단위 분할 계획이 매우 명확함. |
| **Stage E (섀도잉 해소)** | `infra/platform` → `infra/os_platform` | **최고 위험.** 492개 참조 및 `monkeypatch` 문자열 존재. 반드시 단독 커밋으로 처리하고, `os_platform.py` 변경 직후 compileall 및 import 전수 검사 필수. |
| **Stage F (안티패턴)** | `manager.py` → `installer.py` | **100% 승인.** 프로비저닝 설치 주체로 명확화. |

---

## 4. 최종 승인 조건 및 작업 순서 요약

다음 시퀀스로 작업을 진행할 것을 권고합니다:

```text
[Step 0] BLOCKER 해결: config.py ctypes Access Violation 패치 → pytest 962 통과 확인
   ↓
[Step 1] 더미 제거: git rm main.spec
   ↓
[Step 2] Stage D (책임 분리): core/utils_util.py → text_parser.py + time_helper.py (오염 제거)
   ↓
[Step 3] Stage A, B, C (원복 및 Stuttering 교정 14건): 원자적 단위(1건 1커밋) 순차 실행
   ↓
[Step 4] Stage F (안티패턴 해소): infra/provisioning/installer.py
   ↓
[Step 5] Stage E (최대 위험: stdlib 섀도잉): infra/platform.py → infra/os_platform.py
   ↓
[Step 6] 후속 동기화: scripts/sync_mirrors.py MODULE_LIST 및 docs/ stale 링크 갱신
   ↓
[Step 7] 규칙 잠금: pre-commit 훅에 *_model.py, *_util.py, utils_util 차단 정규식 추가

```

**Step 0(Access Violation 해결)이 완료되는 즉시 Phase 3 본 작업을 시작해도 좋습니다.** 계획서의 완성도가 매우 높으므로 위 절차대로 안전하게 진행하시면 됩니다.
