# [검토서] chzzktube 모듈 네이밍 감사 결과에 대한 아키텍처 및 정합성 검토 의견서

* **수신**: 프로젝트 아키텍처 감사자 (Auditor)
* **발신**: 프로젝트 테크니컬 리드 / 개발팀
* **일자**: 2026-10-02
* **안건**: Plan v4.0.0 모듈 리네임 21건 및 대기 작업에 대한 감사 결과 검토와 최종 명명 규격 확정

---

## 1. 총평 및 기본 방침

감사자가 지적한 문제의식(기계적 접미사 부여로 인한 네이밍 오염, 파이썬 표준 라이브러리 섀도잉 위험, 쓰레기통 네이밍 잔존)을 **전폭적으로 수용**합니다.

본 프로젝트는 **'수정 피로도(Git churn, 임포트 변경 비용)'를 일체 고려하지 않으며, 오직 '파이썬 표준 생태계와의 정합성', '네임스페이스 순도', '아키텍처 명확성'만을 최우선 기준으로 삼아 전면 재정렬**하기로 결정하였습니다.

이에 감사자의 의견을 면밀히 검토하고, 감사 기준 중 일부 용어 정의 및 판정 기준을 한 단계 더 정밀하게 보정하여 최종 조치 방안을 확정했습니다.

---

## 2. 핵심 쟁점별 기술 검토 및 판정

### ① 표준 라이브러리 충돌(Stdlib Shadowing) 및 모호성 적발: [전부 인용 및 즉시 조치]

* **`infra/platform.py` (🔴 지적 100% 수용)**
* **검토**: 파이썬 내장 모듈 `platform`(OS, 아키텍처 감지)과 완전히 일치하여, 시스템 호출 및 서드파티 라이브러리 동작 시 심각한 섀도잉 문제를 유발합니다.
* **조치**: 해당 모듈명을 사용하지 않으며, 역할에 맞춰 **`infra/system_env.py`** 또는 `infra/os_platform.py`로 명확히 분리합니다.

* **`core/config.py` (✅ 지적 100% 수용)**
* **검토**: 파이썬 표준 라이브러리에는 `config` 모듈이 존재하지 않으며(`configparser` 존재), 애플리케이션 최상위 설정 명칭으로 `config.py`는 업계 표준 관례입니다.
* **조치**: 현행 `core/config.py`를 정당한 명칭으로 승인 및 유지합니다.

* **`infra/provisioning/manager.py` (🔴 지적 100% 수용)**
* **검토**: 104 LOC 분량의 외부 의존성(yt-dlp 등) 설치/배치 모듈에 포괄적 명칭인 `manager`를 붙인 것은 명백한 안티패턴(Smell)입니다.
* **조치**: 구체적인 책임을 드러내는 **`infra/provisioning/installer.py`** 또는 `infra/provisioning/fetcher.py`로 세분화합니다.

### ② `core/utils_util.py` 극단적 네이밍: [인용 및 책임 분해 조치]

* **검토**:
* `utils`라는 모호한 분류에 기계적 규칙으로 `_util`을 덧붙인 전형적인 규칙 맹종의 결과물입니다.
* 해당 파일의 내부 구현이 "텍스트 및 시간 파싱"에 집중되어 있다는 감사자의 분석이 정확합니다.

* **조치**:
* 단순 롤백(`utils.py`)을 거부하고, 단일 책임 원칙(SRP)에 따라 도메인별 모듈로 영구 분리합니다.
* 텍스트 파싱 로직 ➔ **`core/text_parser.py`**
* 시간/타임스탬프 계산 로직 ➔ **`core/time_helper.py`** (또는 `core/time_util.py`)

### ③ 'Stuttering(말더듬)' 개념 정립 및 감사 기준 상호 보정

감사자의 결론과 방향성은 타당하나, 지적 논리에서 Stuttering(중복)과 Suffix Noise(과도한 접미사 소음)의 개념이 혼재되어 있어 아래와 같이 기준을 통일하고자 합니다.

* **개념 분리**:

1. **Stuttering (진짜 네임스페이스 중복)**: 상위 디렉터리(패키지) 명칭과 모듈 파일명의 단어가 중복되는 현상.

* 예: `workers/downloader_worker.py` (`workers/` + `_worker`) ➔ **Stuttering 위반**
* 감사 보고서에서 이를 "역할 명확해서 유지"로 통과시켰으나, 진정한 Stuttering 관점에서는 `workers/downloader.py`가 정답입니다. (`from workers.downloader import Downloader`로 충분)

1. **Suffix Noise (접미사 인플레이션)**: 패키지명과 겹치지는 않으나, 불필요하게 `_model`, `_util`을 붙여 파일명을 장황하게 만드는 현상.

* 예: `core/playlist_model.py`, `core/cookies_util.py`
* 이는 Stuttering이라기보다는 Pythonic 간결성 원칙 위반(Java/C#식 작명 오염)입니다.

---

## 3. 확정된 모듈 명명 원칙 (Architecture Decision Record)

수정 피로도를 고려하지 않고, 프로젝트 전반에 일관되게 적용할 3대 원칙을 수립합니다.

1. **도메인 엔티티/자료구조는 단수 순수 명사 원칙**

* 데이터 클래스, 스키마, 모델 파일에 기계적인 `_model` 접미사를 금지합니다.
* `media.py`, `playlist.py`, `dl_context.py` 등으로 간결하게 작성하고, 클래스 내부에서 `Media`, `Playlist`로 선언합니다.

1. **패키지-모듈 간 Stuttering 철저 제거**

* 상위 폴더가 이미 역할을 설명하는 경우 파일명에서 해당 단어를 배제합니다.
* `workers/downloader_worker.py` ➔ **`workers/downloader.py`**

1. **'쓰레기통 명칭' 엄단 및 유틸리티의 도메인화**

* `utils`, `common`, `manager` 단독 파일 생성을 금지합니다.
* 유틸리티는 다루는 대상(도메인)을 명시합니다 (`cookies.py`, `paths.py`, `safe_archive.py`). 불필요한 `_util` 접미사를 일괄 제거합니다.

---

## 4. 리네임 대상 전수 재검토 및 확정 조치표

감사자가 판정한 21건 및 쟁점 파일들에 대해 확정한 최종 파일명입니다.

| 대상 이전 파일 | 이전 리네임(Plan) | 감사자 의견 | **최종 확정 파일명** | 확정 사유 |
| --- | --- | --- | --- | --- |
| `core/media.py` | `core/media_model.py` | ⚠️ stutter 지적 | **`core/media.py`** (원복) | 도메인 엔티티는 순수 명사 사용. 접미사 노이즈 제거 |
| `core/playlist.py` | `core/playlist_model.py` | ⚠️ stutter 지적 | **`core/playlist.py`** (원복) | 엔티티 명사형 유지 |
| `core/client_opts.py` | `core/client_opts_model.py` | ⚠️ stutter 지적 | **`core/client_opts.py`** (원복) | 설정/옵션 엔티티 명사형 유지 |
| `pipeline/dl_context.py` | `pipeline/dl_context_model.py` | ⚠️ stutter 지적 | **`pipeline/dl_context.py`** (원복) | 파이프라인 컨텍스트 명사형 유지 |
| `control/gate_state.py` | `control/gate_state_model.py` | ⚠️ stutter 지적 | **`control/gate_state.py`** (원복) | 상태 모델 명사형 유지 |
| `infra/payload_manifest.py` | `infra/payload_manifest_model.py` | ⚠️ stutter 지적 | **`infra/payload_manifest.py`** (원복) | 매니페스트 명사형 유지 |
| `core/log_history.py` | `core/log_history_model.py` | ⚠️ stutter 지적 | **`core/log_history.py`** (원복) | 순수 모델 명사 유지 |
| `core/speed_window.py` | `core/speed_window_util.py` | ⚠️️ stutter 지적 | **`core/speed_window.py`** (원복) | 윈도우 계산 로직 단독 모듈로 충분 |
| `core/tool_log.py` | `core/tool_log_util.py` | ⚠️ stutter 지적 | **`core/tool_log.py`** (원복) | 툴 로깅 기능 순수 명사화 |
| `core/cookies.py` | `core/cookies_util.py` | ⚠️ stutter 지적 | **`core/cookies.py`** (원복) | 쿠키 처리 도메인 명문화 |
| `infra/cleanup.py` | `infra/cleanup_util.py` | ⚠️ stutter 지적 | **`infra/cleaner.py`** (신규) | 행위 주체자(명사)로 변경하여 유틸 느낌 탈피 |
| `infra/safe_archive.py` | `infra/safe_archive_util.py` | ⚠️ stutter 지적 | **`infra/archiver.py`** (신규) | 아카이빙 주체 역할로 단순화 |
| `infra/paths.py` | `infra/paths_util.py` | ⚠️ stutter 지적 | **`infra/paths.py`** (원복) | 경로 헬퍼 모듈의 표준적 명칭 |
| `core/utils.py` | `core/utils_util.py` | 🔴 위반 적발 | `core/text_parser.py`<br>

<br>`core/time_helper.py` | 책임 분리 및 파일 쪼개기 실행 |
| `workers/downloader.py` | `workers/downloader_worker.py` | ✅ 유지 판정 | **`workers/downloader.py`** (원복) | 패키지-파일명 Stuttering 엄격 제거 |
| `core/raw_log.py` | `core/raw_log_handler.py` | ✅ 유지 판정 | **`core/raw_log_handler.py`** (승인) | 이벤트/로그 핸들러로서의 명확한 역할 보존 |
| `core/log_error.py` | `core/log_handler.py` | ✅ 유지 판정 | **`core/log_handler.py`** (승인) | 에러 로깅 핸들러 역할 보존 |
| `core/log_emitter.py` | `core/log_emitter_service.py` | ✅ 유지 판정 | **`core/log_emitter_service.py`** (승인) | 백그라운드 발행 서비스 역할 보존 |
| `infra/dl_platform.py` | `infra/platform.py` (예정) | 🔴 섀도잉 적발 | **`infra/os_platform.py`** (신규) | 내장 `platform` 충돌 완전 방지 |
| `infra/provisioning/manager.py` | (미변경 상태) | 🔴 안티패턴 | **`infra/provisioning/installer.py`** | 모호한 manager 배제, 구체적 행위 명시 |

---

## 5. 향후 작업 계획 (Next Action)

1. **1단계: 결함 즉시 차단**

* `core/utils_util.py`를 즉시 폐기하고 기능별 모듈 분리 작업 착수.
* `infra/platform.py`로의 리네임 계획을 즉시 전면 취소하고 `infra/os_platform.py`로 대체.

1. **2단계: 기계적 접미사 전면 롤백 및 정규화**

* 21건 중 `*_model.py` 및 `*_util.py`로 변경되었던 13건을 위의 [최종 확정 파일명] 기준으로 재작업.
* `workers/downloader_worker.py`의 Stuttering 교정 (`workers/downloader.py`).

1. **3단계: CI 린트 규칙 강화**

* `pre-commit` 훅에 `utils_util`, `*_model.py`, `*_util.py`와 같은 과도한 접미사 패턴을 감지하여 차단하는 커스텀 정규식 추가.
