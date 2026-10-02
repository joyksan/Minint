# Plan+ | 실시간 모듈 변경 추적

> 생성일: 2026-10-02 (검토 반영 갱신: 2026-10-02 #2)
> 목적: 모듈명 정합성 재정렬 작업 중 **실시간으로 갱신되는** 변경 모듈 목록
> 상태: **승인 완료 (Approved)** — Blocker 해소 후 착수 가능
> 버전: **v4.0.0** (major 버전업 완료 상태 — 본 문서 작성으로 버전 변경 없음)
> 직전 문서: [`tasks/legacy/[v4.0.0]rename_plan(legacy).md`](legacy/[v4.0.0]rename_plan(legacy).md) (21건 완료 기록 — 레거시화)
> 검토 근거: [`tasks/audit_rename_plan.md`](audit_rename_plan.md) · [`tasks/audit2_rename_plan.md`](audit2_rename_plan.md)
> 배치·계층 근거: [`tasks/architecture_module_layout_plan.md`](architecture_module_layout_plan.md)
> 테스트: `uv run pytest tests/ -q` → **Windows 확정 기준선 `937 passed, 8 skipped, 19 failed`** (`b2c2219` 시점)
> 회귀 판정: **`failed == 19` 이면 무회귀** — 판정식은 「검증 결과 › 회귀 판정식 (A안)」 참조
> 참고: 이전 기준선 `962 passed, 2 skipped` 는 **macOS 측정값**이라 Windows 에서 재현되지 않는다.

---

## 📋 작업 개요

### Request

프로젝트 전반의 모듈명을 **파이썬 표준 생태계 정합성 · 네임스페이스 순도 · 아키텍처 명확성** 기준으로 전면 재정렬한다.

검토 의견서 §1에 따라 **Git churn 및 임포트 변경 비용은 일체 고려 대상에서 제외**한다.
import 참조 건수와 무관하게 **원자적 단위(Atomic)** 로 하나씩 수정하여 리스크를 최소화한다.

> *"수정 피로도(Git churn, 임포트 변경 비용)를 일체 고려하지 않으며, 오직 '파이썬 표준 생태계와의 정합성', '네임스페이스 순도', '아키텍처 명확성'만을 최우선 기준으로 삼아 전면 재정렬하기로 결정하였습니다."*
> — `audit_rename_plan.md` §1

### 핵심 원칙 (검토 의견서 §3 확정)

1. **도메인 엔티티 / 자료구조는 단수 순수 명사**
   - 데이터 클래스·스키마·모델 파일에 기계적인 `_model` 접미사를 **금지**한다.
   - `core/media_model.py` ❌ → `core/media.py` ✅ (클래스 내부에서 `Media`로 선언)

2. **패키지-모듈 간 Stuttering 철저 제거**
   - 상위 폴더가 이미 역할을 설명하면 파일명에서 해당 단어를 **배제**한다.
   - `workers/downloader_worker.py` ❌ → `workers/downloader.py` ✅

3. **쓰레기통 명칭 엄단 및 유틸리티의 도메인화**
   - `utils`, `common`, `manager` 단독 파일 생성을 **금지**한다.
   - 유틸리티는 다루는 도메인을 명시한다. 불필요한 `_util` 접미사를 일괄 제거한다.
   - `infra/cleanup_util.py` ❌ → `infra/cleaner.py` ✅ (행위 주체자 명사)
   - `infra/safe_archive_util.py` ❌ → `infra/archiver.py` ✅ (행위 주체 역할)

### 🔬 용어 정의 (감사 기준 보정 — 검토 의견서 §2③)

감사 보고서에서 **Stuttering(중복)** 과 **Suffix Noise(과도한 접미사)** 이 혼재했으므로 판정 기준을 분리한다.

| 용어 | 정의 | 판정 | 정례 |
| --- | --- | --- | --- |
| **Stuttering** | 상위 디렉터리(패키지) 명칭과 모듈 파일명의 단어가 **중복** | 🔴 **위반** | `workers/downloader_worker.py` → `workers/downloader.py` |
| **Suffix Noise** | 패키지명과 겹치지는 않으나 불필요하게 `_model`·`_util`을 붙여 파일명을 장황하게 만듦 | 🔴 **위반** | `core/playlist_model.py` → `core/playlist.py` |
| **역할 표식(Role Marker)** | 폴더명과 겹치지 않으면서 행위를 구분하는 접미사 (`_service`·`_handler`·`_registry`·`_bridge`·`_client`·`_parser`·`_coordinator`) | ✅ **허용** | `core/log_emitter_service.py`, `core/log_handler.py` |

> **판정 요령**: 접미사가 **폴더명과 같은 단어**면 Stuttering 위반(`workers/` + `_worker`),
> 다른 단어면 역할 표식으로 유지 가능(`infra/` + `pot_server_service`).
> `_model` · `_util` · `_worker`(폴더가 `workers`일 때) · `utils` · `common` · `manager` 만 금지 대상이다.

---

## 🔄 현재 진행 상황 (Real-time Module List)

### ✅ **완료 (Committed)** — Phase 1 (소스 9건 + 이동 5건) · Phase 2 (소스 21건)

> 총 **30건의 소스 모듈 리네임**이 커밋 완료 상태이나, **신규칙(§3) 정합성 재심사 결과 14건이 원복·재명명 대상**으로 판정되었다.
> 판정 결과는 각 표의 「감사 판정」 열에 병기한다.

#### 파일 리네임 (Rename) — Phase 1, 소스 모듈 9건

| # | 이전 경로 | 현재 경로 | 감사 판정 | 비고 |
| --- | --- | --- | --- | --- |
| 1 | `core/chzzk_api.py` | `core/chzzk_client.py` | ❓ **미심사** | `_client` 역할 표식 |
| 2 | `core/media.py` | `core/media_model.py` | 🔁 **원복** | `_model` Suffix Noise |
| 3 | `core/yt_logger_bridge.py` | `infra/yt_dlp_logger_bridge.py` | ✅ 유지 | `_bridge` + infra 계층 이동 |
| 4 | `infra/components.py` | `infra/components_registry.py` | ❓ **미심사** | `_registry` 역할 표식 |
| 5 | `infra/node_provider.py` | `infra/node_provider_service.py` | ✅ 유지 | `_service` 역할 표식 |
| 6 | `infra/pot_provider.py` | `infra/pot_provider_service.py` | ✅ 유지 | `_service` 역할 표식 |
| 7 | `pipeline/classifier.py` | `pipeline/classifier_service.py` | ✅ 유지 | `_service` 역할 표식 |
| 8 | `pipeline/target_downloader/utils.py` | `pipeline/target_downloader/_utils.py` | ❓ **검토 필요** | private화 성공, `utils` 명칭 잔존 |
| 9 | `control/gate_state.py` | `control/gate_state_model.py` | 🔁 **원복** | `_model` Suffix Noise |

#### 파일 리네임 (Rename) — Phase 2, 소스 모듈 21건

> 검토 의견서 §4-2 대상. `_model` 7건 + `_util` 6건 = **13건이 접미사 롤백 대상**이며,
> 여기에 Stuttering 1건(`downloader_worker`)을 더해 총 **14건**이 원복·재명명 대상이다.

| # | 커밋 | 이전 경로 | 현재 경로 | 감사 판정 | 비고 |
| --- | --- | --- | --- | --- | --- |
| 1 | `c629cc2` | `core/speed_window.py` | `core/speed_window_util.py` | 🔁 **원복** | `_util` Suffix Noise |
| 2 | `c629cc2` | `core/tool_log.py` | `core/tool_log_util.py` | 🔁 **원복** | `_util` Suffix Noise |
| 3 | `c629cc2` | `infra/safe_archive.py` | `infra/safe_archive_util.py` | 🔀 **재명명** | → `infra/archiver.py` |
| 4 | `5a56ea1` | `core/client_opts.py` | `core/client_opts_model.py` | 🔁 **원복** | `_model` Suffix Noise |
| 5 | `6c28727` | `infra/cleanup.py` | `infra/cleanup_util.py` | 🔀 **재명명** | → `infra/cleaner.py` |
| 6 | `bc050dc` | `infra/payload_manifest.py` | `infra/payload_manifest_model.py` | 🔁 **원복** | `_model` Suffix Noise |
| 7 | `f4df28c` | `core/log_error.py` | `core/log_handler.py` | ✅ **승인** | `_handler` 역할 보존 |
| 8 | `ec2b36d` | `core/log_history.py` | `core/log_history_model.py` | 🔁 **원복** | `_model` Suffix Noise |
| 9 | `4ce7aac` | `infra/paths.py` | `infra/paths_util.py` | 🔁 **원복** | `_util` Suffix Noise |
| 10 | `5ae5cc7` | `core/raw_log.py` | `core/raw_log_handler.py` | ✅ **승인** | `_handler` 역할 보존 |
| 11 | `b0fe67e` | `core/playlist.py` | `core/playlist_model.py` | 🔁 **원복** | `_model` Suffix Noise |
| 12 | `c003f2d` | `pipeline/live_recorder.py` | `pipeline/live_recorder_handler.py` | ✅ 유지 | `_handler` 역할 표식 |
| 13 | `c003f2d` | `pipeline/finalizer.py` | `pipeline/finalizer_handler.py` | ✅ 유지 | `_handler` 역할 표식 |
| 14 | `e9d6727` | `pipeline/dl_context.py` | `pipeline/dl_context_model.py` | 🔁 **원복** | `_model` Suffix Noise |
| 15 | `d4e366a` | `pipeline/progress_emitter.py` | `pipeline/progress_emitter_service.py` | ✅ 유지 | `_service` 역할 표식 |
| 16 | `18679ec` | `workers/downloader.py` | `workers/downloader_worker.py` | 🔁 **원복** | 🔴 **Stuttering 위반** (`workers/`+`_worker`) |
| 17 | `2f79044` | `infra/ytdlp_runner.py` | `infra/yt_dlp_runner_service.py` | ✅ 유지 | `ytdlp`→`yt_dlp` 정규화 + `_service` |
| 18 | `6f2938e` | `infra/pot_server.py` | `infra/pot_server_service.py` | ✅ **승인** | `_service` 역할 보존 |
| 19 | `70fc56f` | `core/log_emitter.py` | `core/log_emitter_service.py` | ✅ **승인** | `_service` 역할 보존 |
| 20 | `cc76514` | `core/utils.py` | `core/utils_util.py` | 🔀 **책임분리** | → `core/text_parser.py` + `core/time_helper.py` |
| 21 | `cc76514` | `core/cookies.py` | `core/cookies_util.py` | 🔁 **원복** | `_util` Suffix Noise |

#### 파일 이동 (Move, scripts) — 5건

| # | 이전 경로 | 새 경로 | 비고 |
| --- | --- | --- | --- |
| 1 | `app_pilot_hook.py` | `scripts/app_pilot_hook.py` | 루트 스크립트 정리 |
| 2 | `bump_version.py` | `scripts/bump_version.py` | 루트 스크립트 정리 |
| 3 | `qt_pilot_server.py` | `scripts/qt_pilot_server.py` | 루트 스크립트 정리 |
| 4 | `smoke_test.py` | `scripts/smoke_test.py` | 루트 스크립트 정리 |
| 5 | `sync_mirrors.py` | `scripts/sync_mirrors.py` | 루트 스크립트 정리 |

#### 파일 삭제 (Deleted) — 3건 + 1 폴더

| # | 파일 | 비고 |
| --- | --- | --- |
| 1 | `f401.json` | 임시/더미 파일 |
| 2 | `f401.txt` | 임시/더미 파일 |
| 3 | `mirrors/` (전체 폴더) | 100+개 미러 문서 자동 생성 폴더 — Git 추적 해제 + 물리 삭제 |
| 4 | `tasks/[v4.0.0]rename_plan.md` → `tasks/legacy/…(legacy).md` | **레거시화** (2026-10-02) |

#### 파일 수정 (Modified) — Phase 1·2 누적

| 구분 | 수량 | 비고 |
| --- | --- | --- |
| 소스 모듈 | 23건 | import 경로 전파, `infra/__init__.py` alias 정의 등 |
| 테스트 모듈 | 28건 | monkeypatch 문자열·파일경로 검사 포함 |

> 대표 수정 대상: `.gitignore`, `chzzktube/infra/__init__.py`, `chzzktube/pipeline/target_downloader/__init__.py`,
> `chzzktube/ui/main_window.py`, `chzzktube/workers/analyze_worker.py`, `tests/conftest.py`,
> `tests/test_v38_contracts.py`, `docs/event_bus_map.md`

---

## 📊 통계

| 구분 | 수량 | 상태 |
| --- | --- | --- |
| **파일 리네임 (Rename) — 소스** | 30건 (Phase 1: 9 · Phase 2: 21) | ✅ Committed |
| **파일 이동 (Move) — scripts** | 5건 | ✅ Committed |
| **파일 수정 (Modified)** | 23건 (소스) + 28건 (테스트) | ✅ Committed |
| **파일 삭제 (Deleted)** | 2건 (임시) + 1폴더 (`mirrors/`) + 1건 (`main.spec`, Step 1) | ✅ / ⏳ |
| **문서 레거시화** | 1건 (`[v4.0.0]rename_plan.md`) | ✅ 2026-10-02 |
| **원복 대상 (Stage A)** | 11건 | ✅ 승인 |
| **재명명 (Stage B)** | 2건 | ✅ 승인 |
| **Stuttering 교정 (Stage C)** | 3건 (기존 1건 + `audit2` 지적 2건 추가) | ✅ 승인 |
| **책임 분리 (Stage D)** | 2건 → 4파일 (D-1 `utils_util` · D-2 `dl_platform`) | ✅ 승인 |
| **안티패턴 해소 (Stage F)** | 1건 | ✅ 승인 |
| **섀도잉 해소 (Stage E)** | 1건 (33건 / 15파일) | ✅ 완료 |
| **계층 이동 (Stage I10)** | 1건 (`watchdog`) — I9 `event_bus` 취소 | ✅ 확정 |
| **Phase 3 총 작업** | **19건** (A11 + B2 + C3 + D2 + E1 + F1 = 20 파일 연산) | ✅ 승인 대기 착수 |
| **미심사 항목** | 3건 → **전건 확정** (H1·H2 유지, H3 Phase 4 이관) | ✅ 종결 |
| **P0 BLOCKER** | 1건 (`config.py` `CLSIDFromString`) | 🔴 착수 전 필수 |

---

## ⚠️ 잔여 과제 (Remaining Tasks)

> Latest commit: `bb65141` — docs: md file rename and update
> 본 문서(`tasks/rename_plan.md`) 작성 시점 working tree 변경 없음 (문서화만 수행).

### 1. ✅ Phase 3 착수 승인 완료 (확정)

2026-10-02 리드 승인 완료. 총 **19건** (Stage A 11 + B 2 + C 3 + D 2 + E 1 = 19 작업 단위).
작업 순서는 아래 「✅ 확정된 작업 순서」 섹션을 따른다.

### 2. ✅ `main.spec` 삭제 확정 (Step 1)

| 항목 | 실측 결과 |
| --- | --- |
| 현재 상태 | Git **추적 중** / 38줄 / 711 bytes |
| 산출물명 | `name='main'` → `main.exe` (실제 배포는 `ChzzkTube.spec` → `ChzzkTube.exe`) |
| `datas` / `hiddenimports` | **모두 `[]`** — yt-dlp·node·ffmpeg 동봉 계약 전무 |
| `console` | `True` — **GUI 앱 아키텍처 위반** |
| 판정 | 초기 자동 생성 잔재 파일. `ChzzkTube.spec`(159줄) 이 실제 빌드 명세 |

> HANDOVER의 "의존성 4종은 배포판에 동봉하지 않는다" 계약과 정면 충돌하며,
> 그대로 두면 잘못된 빌드 산출물이 재현될 위험이 있다.
> **확정 조치: Step 1에서 `git rm main.spec` 실행.**

### 3. 🟡 `scripts/sync_mirrors.py` 모듈 목록 stale (13건)

`MODULE_LIST`가 Phase 1·2 리네임 결과를 **반영하지 않은 채 방치**되었다.
아래 13개 항목은 현재 존재하지 않는 모듈명을 가리킨다(미러 문서 생성 시 `ModuleNotFoundError` 위험).

| # | stale 항목 | 실제 경로 |
| --- | --- | --- |
| 1 | `chzzktube.control.gate_state` | `control/gate_state_model.py` |
| 2 | `chzzktube.core.chzzk_api` | `core/chzzk_client.py` |
| 3 | `chzzktube.core.client_opts` | `core/client_opts_model.py` |
| 4 | `chzzktube.core.media` | `core/media_model.py` |
| 5 | `chzzktube.core.speed_window` | `core/speed_window_util.py` |
| 6 | `chzzktube.core.tool_log` | `core/tool_log_util.py` |
| 7 | `chzzktube.core.yt_logger_bridge` | `infra/yt_dlp_logger_bridge.py` |
| 8 | `chzzktube.infra.components` | `infra/components_registry.py` |
| 9 | `chzzktube.infra.node_provider` | `infra/node_provider_service.py` |
| 10 | `chzzktube.infra.pot_provider` | `infra/pot_provider_service.py` |
| 11 | `chzzktube.infra.safe_archive` | `infra/safe_archive_util.py` |
| 12 | `chzzktube.pipeline.classifier` | `pipeline/classifier_service.py` |
| 13 | `chzzktube.pipeline.target_downloader.utils` | `target_downloader/_utils.py` |

> ⚠️ Phase 3 원복 작업 시 **13건이 추가 롤백**된다(`gate_state_model` → `gate_state` 등).
> Phase 3 완료 후 한 번에 갱신하는 것이 효율적이며, 그전까지는 리스크만 잔존한다.

### 4. 🟡 문서 동기화 (stale reference)

| 파일 | 위치 | 내용 |
| --- | --- | --- |
| `docs/deps_integrity_flow.md` | 514행 | `infra/payload_manifest.py` → 실제 `payload_manifest_model.py` |
| `docs/HANDOVER.md` | 225행 | `infra/payload_manifest.py` · `infra/safe_archive.py` 구명칭 |
| `docs/event_bus_map.md` | 145·309행 | `core/event_bus.py` (계층 이동 시 확정 필요) |
| `docs/CHANGELOG.md` | 23·28·61행 | `core/event_bus.py`, `core/raw_log.py` 구명칭 |

### 5. ✅ 미심사 항목 3건 — 확정 완료 (Stage H 참조)

`audit2_rename_plan.md` 검토로 3건 전부 판정되었다. 상세는 「Stage H」 참조.

| # | 대상 | 확정 |
| --- | --- | --- |
| 1 | `infra/components_registry.py` | ✅ 유지 (`ui/components/` 와의 실재 충돌) |
| 2 | `core/chzzk_client.py` | ✅ 유지 (`_client` 표준 Role Marker) |
| 3 | `pipeline/target_downloader/_utils.py` | ⏸️ Phase 4 이관 (단순 리네임 불가) |

### 6. ✅ `core/dl_platform.py` — Stage D-2로 확정

검토 의견서가 표의 이전 파일명을 `infra/dl_platform.py` 로 오기한 것으로 판명되었다.
실체는 별개 2개이며, 각각 다음과 같이 확정했다.

| 파일 | 정체 | LOC | 확정 |
| --- | --- | --- | --- |
| `infra/platform.py` | OS HAL (`is_windows`, `kill_tree`, `spawn_kwargs`) | 219 | 🔴 → `infra/os_platform.py` (**Stage E**) |
| `core/dl_platform.py` | 사이트 감별 + 콘텐츠 타입 판정 (책임 혼재) | 270 | 🔀 → `core/site_detector.py` + `core/content_type.py` (**Stage D-2**) |

> 검토서 제안의 `site_detector` 단일 파일은 `detect_content_type`(콘텐츠 분류)까지 담지 못해 어휘가 어긋난다.
> 책임 분리를 확정 채택했다. 선택지 A/B/C 중 **A 계승 + 분리**로 종결.

### 7. ✅ CI 린트 규칙 — pre-commit 대신 GitHub Actions로 선회 (Step 7)

| 사실 확인 | 결과 |
| --- | --- |
| `.pre-commit-config.yaml` | ❌ **존재하지 않음** |
| `pyproject.toml` dev 의존성 | `pytest>=8.0` 단 하나 (`ruff` 도 미선언) |
| 기존 파이프라인 | `.github/workflows/test.yml` 존재 |

> "규칙 잠금"은 신규 도구·신규 파이프라인 **도입**이므로 원칙적으로 보류했다.
> 로컬 환경에 `pre-commit` 패키지를 강제하지 않고, **기존 `test.yml` 에 이름 규칙 검사 스텝을 추가**하는 것으로 확정.
> 차단 패턴: `*_model.py` · `*_util.py` · `utils*` · `common.py` · `manager.py` · `_worker.py`(폴더가 `workers`일 때)

### 8. ✅ 확정된 작업 순서 (2026-10-02 리드 승인)

```text
[Step 0]  P0 BLOCKER  core/config.py CLSIDFromString 버그 단독 패치 → ✅ 완료 (b2c2219)
   ↓
[Step 1]  더미 제거      git rm main.spec → ✅ 완료 (cea9d4f)
   ↓
[Step 2]  순수 파일 이동/원복 (코드 본문 무변경 — 파이프라인 검증 루프 안착)
            Stage A (원복 11건)  →  Stage B (재명명 2건)  →  Stage C (Stuttering 3건)
   ↓
[Step 3]  Stage F (안티패턴)  infra/provisioning/manager.py → installer.py
   ↓
[Step 4]  Stage D (코드 편집)  D-1 utils_util 분리 · D-2 dl_platform 분할
   ↓
[Step 5]  Stage E (최대 위험)  infra/platform.py → infra/os_platform.py  ← 단독 커밋
   ↓
[Step 6]  후속 동기화  scripts/sync_mirrors.py MODULE_LIST(13건) · basename 충돌 규칙 · docs/ stale 4건
   ↓
[Step 7]  규칙 잠금      .github/workflows/test.yml 에 파일명 컨벤션 검사 스텝 추가
```

> **순서가 위험도 오름차순인 이유**
> Step 2(A·B·C)는 **파일명만 바뀌고 코드 본문은 무변경**이므로 회귀 위험이 최저다.
> 이 구간에서 rename → pytest 루프의 신뢰성을 먼저 확보하고 나서야
> 코드 내용을 실제로 편집하는 Stage D와 참조 33건의 Stage E에 진입할 수 있다.
> (검토서 §4 는 D를 A보다 앞에 배치했으나 리스크가 역전되어 있어 채택하지 않음)

## ☑️ 원자적 Slice 실행 목록 (Step 2~7)

> 1 Task = 1 커밋. 각 Task 는 완료 시 체크한다. 실패하면 즉시 롤백하고 원인을 문서화한다.

### Phase 2: 순수 파일 이동/원복 — 코드 본문 무변경

#### Slice 2-1: Stage A 원복 (접미사 제거, 11건)

- [x] Task 2-1: `core/media_model.py` → `core/media.py`
  - **Files**: media.py + 참조 8곳 (chzzk_client · dl_platform · live_recorder_handler · progress_emitter_service · main_window · analyze_worker · test_analyze_state · test_media)
  - **Description**: `_model` 접미사를 제거하고 순수 단수 명사로 원복. 코드 본문 무변경.
  - **Acceptance criteria:**
    - [x] 잔여 grep `media_model` 0건 (chzzktube·tests·scripts·spec·docs)
    - [x] `compileall` exit 0
  - **Verification:**
    - [x] Tests: `19 failed / 937 passed / 8 skipped` — Windows 기준선 유지
    - [x] FAILED 집합 비교: 신규 실패 0건

- [x] Task 2-2: `core/playlist_model.py` → `core/playlist.py`
  - **Files**: playlist.py + 참조 3곳 (flatten · analyze_worker · sync_mirrors)
  - **Acceptance criteria:**
    - [x] 잔여 grep `playlist_model` 0건
    - [x] `compileall` exit 0
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (FAILED 집합 비교)

- [x] Task 2-3: `core/client_opts_model.py` → `core/client_opts.py`
  - **Files**: client_opts.py + 참조 7곳
  - **Description**: import 20건 — Stage A 중 최대 참조. monkeypatch 문자열 포함 확인.
  - **Acceptance criteria:**
    - [x] 잔여 grep `client_opts_model` 0건
    - [x] 자기 별칭 `client_opts_model as client_opts` 제거
  - **Verification:**
    - [x] Tests: 신규 실패 0건

- [x] Task 2-4: `core/log_history_model.py` → `core/log_history.py`
  - **Files**: log_history.py + 참조 5곳 (raw_log_handler · main_window · sync_mirrors · test_log_regressions · test_raw_log_pipeline)
  - **Description**: 자기 별칭 `as log_history` 11곳 제거 (교훈 9 spirit).
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건 · `patch.object` 경로 문자열 확인
  - **Verification:**
    - [x] Tests: 신규 실패 0건

- [x] Task 2-5: `pipeline/dl_context_model.py` → `pipeline/dl_context.py`
  - **Files**: dl_context.py + 참조 8곳 (downloader_worker · sync_mirrors · conftest · test 5종)
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건 · `tests/conftest.py` import 확인
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

- [x] Task 2-6: `control/gate_state_model.py` → `control/gate_state.py`
  - **Files**: gate_state.py + 참조 3곳 (action_bar · main_window · test_gate_state)
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

- [x] Task 2-7: `infra/payload_manifest_model.py` → `infra/payload_manifest.py`
  - **Files**: payload_manifest.py + 참조 6곳 (**ChzzkTube.spec 포함** · main_window · sync_mirrors · test 3종)
  - **Description**: 교훈 2 — `.spec` 파일 grep 필수 (이 Task가 유일한 spec 참조 대상).
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건 (ChzzkTube.spec 포함)
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

- [x] Task 2-8: `core/speed_window_util.py` → `core/speed_window.py`
  - **Files**: speed_window.py + 참조 5곳 (downloader_worker · test 4종)
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

- [x] Task 2-9: `core/tool_log_util.py` → `core/tool_log.py`
  - **Files**: tool_log.py + 참조 1곳 (test_tool_log)
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

- [x] Task 2-10: `infra/paths_util.py` → `infra/paths.py`
  - **Files**: paths.py + 참조 15곳 (**Stage A 최대** · `infra/__init__.py` alias 포함 · config · test 6종)
  - **Description**: `infra/__init__.py` 의 `paths_util as paths` alias — 교훈 9에 따라 원복 시 alias 제거 필수.
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건
    - [x] `infra/__init__.py` alias 갱신 (신규칙 위반 잔존 금지)
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

- [x] Task 2-11: `core/cookies_util.py` → `core/cookies.py`
  - **Files**: cookies.py + 참조 3곳 (chzzk_client · dialogs · sync_mirrors)
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

**Checkpoint: Stage A 원복**

- [x] Stage A 11건 전건 완료 (원자적 Task 11개)
- [x] `_model` 접미사 잔존 0건 · `_util` 접미사 잔존 0건 (Stage A 대상)
- [x] rename → pytest 루프 11회 연속 무회귀 (파이프라인 신뢰성 확보)

#### Slice 2-2: Stage B 재명명 (행위 주체자 명사, 2건)

- [x] Task 2-12: `infra/cleanup_util.py` → `infra/cleaner.py`
  - **Files**: cleaner.py + 참조 3곳
  - **Description**: 원복이 아닌 재명명 — `util` 느낌을 탈피해 행위 주체(cleaner)로 전환.
  - **Acceptance criteria:**
    - [x] 잔여 grep `cleanup_util` 0건
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

- [x] Task 2-13: `infra/safe_archive_util.py` → `infra/archiver.py`
  - **Files**: archiver.py + 참조 6곳
  - **Description**: 아카이빙 행위 주체(archiver)로 단순화.
  - **Acceptance criteria:**
    - [x] 잔여 grep `safe_archive_util` 0건
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

#### Slice 2-3: Stage C Stuttering 교정 (3건)

- [x] Task 2-14: `workers/downloader_worker.py` → `workers/downloader.py`
  - **Files**: downloader.py · 클래스 `DownloadWorker` 유지
  - **Acceptance criteria:**
    - [x] 잔여 grep `downloader_worker` 0건 · 클래스명 유지 확인
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

- [x] Task 2-15: `workers/analyze_worker.py` → `workers/analyzer.py`
  - **Files**: analyzer.py · 클래스 `AnalyzeWorker` 유지
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

- [x] Task 2-16: `workers/update_worker.py` → `workers/updater.py`
  - **Files**: updater.py · 클래스 `UpdateWorker` 유지
  - **Description**: ⚠️ **basename 충돌** — `infra/updater.py` 와 이름이 겹친다. Phase 6 Slice 6-2의 `workers_` 접두 규칙으로 처리.
  - **Acceptance criteria:**
    - [x] 잔여 grep 0건
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

**Checkpoint: Phase 2 (Step 2)**

- [x] Stage A+B+C 총 16건 완료
- [x] `_model` · `_util` · `_worker`(workers 폴더) 잔존 0건
- [x] 코드 본문 무변경 (순수 파일 이동 16회 무회귀)

### Phase 3: Stage F 안티패턴 (1건)

#### Slice 3-1: provisioning/manager → installer

- [x] Task 3-1: `infra/provisioning/manager.py` → `infra/provisioning/installer.py`
  - **Files**: installer.py + 참조 · `ProvisioningManager` 클래스명 유지 여부 확인
  - **Description**: `manager` 금지 명칭 → 구체적 행위(`install`) 명시.
  - **Acceptance criteria:**
    - [x] 잔여 grep `provisioning.manager` 0건
    - [x] 쓰레기통 명칭(`manager`) 잔존 0건 (모듈 파일명)
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

**Checkpoint: Phase 3**

- [x] 쓰레기통 명칭(`manager` 모듈) 0건 달성 (Stage F 완료)

### Phase 4: Stage D 책임 분리 — 코드 편집 (2건)

#### Slice 4-1: D-1 utils_util 분리

- [x] Task 4-1: `core/utils_util.py` → `core/text_parser.py` + `core/time_helper.py`
  - **Files**: text_parser.py(신규) · time_helper.py(신규) · utils_util.py(삭제) + 참조
  - **Description**: SRP 분리 — 텍스트 파싱(`clean_ansi` · `get_filename_template`) / 시간 파싱(`parse_sec`). 잔여 `_open_windows_explorer`(3행)는 Stage E와 함께 정리.
  - **Acceptance criteria:**
    - [x] 잔여 grep `utils_util` 0건
    - [x] 두 모듈이 단일 책임 보유 (텍스트 / 시간)
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

#### Slice 4-2: D-2 dl_platform 분할

- [x] Task 4-2: `core/dl_platform.py` → `core/site_detector.py` + `core/content_type.py`
  - **Files**: site_detector.py · content_type.py(신규) + dl_platform.py(삭제) + 참조
  - **Description**: 사이트 감별(`_DOMAIN_EXTRACTORS` · `_dl_platform` · `_short_platform`) / 콘텐츠 타입 판정(`detect_content_type`) 책임 분리.
  - **Acceptance criteria:**
    - [x] 잔여 grep `dl_platform` 0건 (모듈 import 경로 기준)
    - [x] 두 모듈 책임 경계 명확 (`content_type` ↔ `classifier_service` 중복 판정 로직 0건)
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

**Checkpoint: Phase 4**

- [x] Stage D 2건 완료
- [x] 코드 편집 후에도 무회귀

### Phase 5: Stage E 섀도잉 해소 — 최대 위험 (1건)

#### Slice 5-1: infra/platform → os_platform

- [x] Task 5-1: `infra/platform.py` → `infra/os_platform.py`
  - **Files**: os_platform.py + 참조 33건 / 14파일 · `infra/__init__.py` alias
  - **Description**: stdlib `platform` 충돌 완전 방지. **단독 커밋**, 코드 본문 무변경.
  - **Acceptance criteria:**
    - [x] 잔여 grep `infra.platform` 0건
    - [x] `compileall` exit 0 + import 전수 검사 통과
  - **Verification:**
    - [x] Tests: 신규 실패 0건 (19 failed, 937 passed — Windows 기준선 유지)

**Checkpoint: Phase 5**

- [x] stdlib 섀도잉 0건

### Phase 6: 후속 동기화

#### Slice 6-1: sync_mirrors MODULE_LIST 갱신

- [x] Task 6-1: `scripts/sync_mirrors.py` stale 13건 갱신
  - **Files**: sync_mirrors.py
  - **Description**: Phase 1·2 리네임 stale 13건 + Phase 3 원복분 반영.
  - **Acceptance criteria:**
    - [x] MODULE_LIST에 존재하지 않는 모듈 0건
  - **Verification:**
    - [x] 수동 확인 (`uv run python scripts/sync_mirrors.py --check` -> missing 0)

#### Slice 6-2: basename 충돌 규칙 확장

- [x] Task 6-2: `ytdlp_` · `workers_` 접두 규칙 추가
  - **Files**: sync_mirrors.py
  - **Description**: `workers/updater`↔`infra/updater` · `workers/downloader`↔`provisioning/downloader` 충돌 회피.
  - **Acceptance criteria:**
    - [x] 충돌 쌍이 접두로 구분되어 출력
  - **Verification:**
    - [x] 수동 확인 (`workers_*.md` 구분 출력 확인)

#### Slice 6-3: docs stale 링크 갱신

- [x] Task 6-3: `docs/` stale 4건 갱신
  - **Files**: deps_integrity_flow.md · HANDOVER.md · event_bus_map.md · CHANGELOG.md
  - **Acceptance criteria:**
    - [x] 구명칭 참조 0건
  - **Verification:**
    - [x] grep 확인

**Checkpoint: Phase 6**

- [x] 문서 · 도구 동기화 완료

### Phase 7: CI 규칙 잠금

#### Slice 7-1: GitHub Actions 컨벤션 스텝

- [x] Task 7-1: `.github/workflows/test.yml` 파일명 컨벤션 검사 스텝 추가
  - **Files**: test.yml
  - **Description**: 배치 문서 §8의 V1~V5를 **bash/find/grep** 으로 변환해 `ubuntu-latest` 러너에 이식. 차단 패턴: `*_model` · `*_util` · `utils*` · `common` · `manager` · `_worker`(workers 폴더).
  - **Acceptance criteria:**
    - [x] ubuntu-latest 에서 검사 통과
    - [x] 신규 위반 시 CI 실패
  - **Verification:**
    - [x] CI 실행 확인 (로컬 규칙 사전 검증 완료)

**Checkpoint: Phase 7 (최종)**

- [x] 6대 규칙 전수 감사 통과 (미해소 위반 0건)
- [x] Phase 2~7 전체 완료

---
---

## 📋 파일명 재작성 계획 (Module Rename Plan)

### 🔁 Stage A — 원복 (Rollback) 11건

`_model` 7건 + `_util` 4건. 접미사를 제거하고 **Phase 1 이전 명칭으로 복귀**한다.
`git mv` 히스토리는 Phase 1 리네임 커밋과 함께 보존된다.

| # | 현재 경로 | 최종 확정 경로 | 규칙 위반 | import 규모(실측) |
| --- | --- | --- | --- | --- |
| A1 | `core/media_model.py` | `core/media.py` | `_model` | 1 |
| A2 | `core/playlist_model.py` | `core/playlist.py` | `_model` | 2 |
| A3 | `core/client_opts_model.py` | `core/client_opts.py` | `_model` | 20 |
| A4 | `core/log_history_model.py` | `core/log_history.py` | `_model` | 10 |
| A5 | `pipeline/dl_context_model.py` | `pipeline/dl_context.py` | `_model` | 7 |
| A6 | `control/gate_state_model.py` | `control/gate_state.py` | `_model` | 0 |
| A7 | `infra/payload_manifest_model.py` | `infra/payload_manifest.py` | `_model` | 4+ |
| A8 | `core/speed_window_util.py` | `core/speed_window.py` | `_util` | 5 |
| A9 | `core/tool_log_util.py` | `core/tool_log.py` | `_util` | 9 |
| A10 | `infra/paths_util.py` | `infra/paths.py` | `_util` | 12+ |
| A11 | `core/cookies_util.py` | `core/cookies.py` | `_util` | 2 |

### 🔁 Stage B — 재명명 (Re-name) 2건

`_util` 접미사 제거 + 행위 주체자 명사로 전환해 유틸 느낌을 탈피한다.

| # | 현재 경로 | 최종 확정 경로 | 확정 사유 | import 규모(실측) |
| --- | --- | --- | --- | --- |
| B1 | `infra/cleanup_util.py` | `infra/cleaner.py` | 행위 주체자 명사 | 3+ |
| B2 | `infra/safe_archive_util.py` | `infra/archiver.py` | 아카이빙 주체 역할 | 6 |

### 🔁 Stage C — Stuttering 교정 3건

`workers/` 폴더명 + `_worker` 접미사가 **3중 중복**을 만든다.
`audit2_rename_plan.md` 지적으로 Stage C를 1건 → 3건으로 확장한다(기존 계획서 누락분).

| # | 현재 경로 | 최종 확정 경로 | 클래스명 | 확정 사유 |
| --- | --- | --- | --- | --- |
| C1 | `workers/downloader_worker.py` | `workers/downloader.py` | `DownloadWorker` (유지) | `workers/` + `_worker` = Stuttering |
| C2 | `workers/analyze_worker.py` | `workers/analyzer.py` | `AnalyzeWorker` (유지) | 동일 (`from workers.analyzer import AnalyzeWorker`) |
| C3 | `workers/update_worker.py` | `workers/updater.py` | `UpdateWorker` (유지) | 동일 (`from workers.updater import UpdateWorker`) |

> **클래스명은 변경하지 않는다.** 접미사 금지 대상은 **모듈 파일명**이며,
> `DownloadWorker` 라는 클래스명은 Qt `QThread` 계층을 명시적으로 드러내므로 더 정확하다.
> `workers/` 폴더가 이미 `Worker` 를 의미하므로 **파일명에서만** 중복을 제거한다.
>
> ⚠️ **basename 충돌 주의**: `workers/updater.py` ↔ `infra/updater.py`,
> `workers/downloader.py` ↔ `infra/provisioning/downloader.py` 2쌍이 충돌한다.
> `scripts/sync_mirrors.py` 의 치환 규칙(`provisioning_<name>.md`)을 확장해 처리한다(Step 6).

### 🔀 Stage D — 책임 분리 (Split) 2건 → 4파일

#### D-1: `core/utils_util.py` 폐기 → 2파일 (SRP 분리)

| # | 현재 경로 | 최종 확정 경로 | 분리 기준 |
| --- | --- | --- | --- |
| D-1 | `core/utils_util.py` | `core/text_parser.py` | `clean_ansi`, `get_filename_template` (ANSI 이스케이프 제거 · 파일명 템플릿 조합) |
| D-1 | `core/utils_util.py` | `core/time_helper.py` | `parse_sec` (HH:MM:SS → 초 변환) |

> `utils` → `utils_util`은 「모호한 분류에 기계적 접미사를 덧붙인 전형적인 규칙 맹종」의 결과로 기각되었다(검토 의견서 §2②).
> 단순 롤백(`utils.py`)이 아니라 **SRP에 따른 영구 분리**로 처리한다.
> 잔여 함수 `_open_windows_explorer`(3행)도 `infra/os_platform.py` 위임 래퍼이므로 Stage E와 함께 정리한다.

#### D-2: `core/dl_platform.py` 분할 → 2파일 (책임 혼재 해소 — 승인 완료)

`audit2_rename_plan.md` 지적을 수용한다. 기존 명명 `dl_platform` 은 stdlib `platform` 회피용 접두어이며,
실제 파일(270 LOC)은 **서로 다른 3가지 책임**이 혼재한다.

| 책임 | 현재 심볼 | 소재 |
| --- | --- | --- |
| 사이트 감별 | `_DOMAIN_EXTRACTORS` (25개 도메인 매핑), `_dl_platform(url)`, `platform_of_ctx()` | → `core/site_detector.py` |
| TUI 약칭 | `_short_platform()` (표시용 축약 — `log_emitter_service` 가 소비) | → `core/site_detector.py` |
| 콘텐츠 타입 판정 | `detect_content_type()` (clip/vod/live/playlist/video) | → `core/content_type.py` |

| # | 최종 확정 경로 | 담는 책임 |
| --- | --- | --- |
| D-2a | `core/site_detector.py` | 도메인 추출 · 사이트 감별 · TUI 약칭 (`_short_platform`) |
| D-2b | `core/content_type.py` | `detect_content_type` — clip/vod/live/playlist 판정 |

> **`site_detector` 단일 파일로는 부족했다.** `detect_content_type` 은 사이트 감별이 아니라
> 콘텐츠 분류이므로 어휘가 어긋난다. 분리 없이는 의미를 그대로 담을 수 없어 2파일로 확정한다.
>
> `site_detector` 와 `os_platform` 의 어휘 혼선을 원천 차단한다 —
> 전자는 **웹사이트**(chzzk/youtube/twitch), 후자는 **운영체제**(windows/macos) 감지이며 완전히 다른 축이다.
>
> ⚠️ `content_type` 은 `pipeline/classifier_service.py` 와 책임이 인접한다.
> 분할 시 두 모듈의 경계를 먼저 정의하고, 중복 판정 로직이 생기지 않는지 확인한다.

### 🔴 Stage E — 표준 라이브러리 섀도잉 해소 1건

| # | 현재 경로 | 최종 확정 경로 | 확정 사유 |
| --- | --- | --- | --- |
| E1 | `infra/platform.py` | `infra/os_platform.py` | stdlib `platform` 과의 충돌 완전 방지. `infra/` 계층 이동 계획 **전면 취소** |

> ⚠️ **본 건이 본 Phase의 최대 위험 요소다.**
>
> | 측정 방식 | 실측값 |
> | --- | --- |
> | `chzzktube.infra.platform` 모듈 참조 | **32줄 / 14파일** |
> | `infra/platform` 경로 문자열 | 1줄 |
> | **총계** | **33건 / 15파일** |
> | (구 잘못된 수치) 부분문자열 `platform` 매치 | ~~492건 / 74파일~~ ❌ `dl_platform`·`_short_platform`·주석 등 오탐 포함 |
>
> `chzzktube/infra/__init__.py` alias와 다수 monkeypatch 문자열이 관여한다.
> 반드시 **단독 커밋** + compileall + import 전수 검사를 거쳐 진행한다.

### 🔴 Stage F — 안티패턴 해소 1건

| # | 현재 경로 | 최종 확정 경로 | 확정 사유 |
| --- | --- | --- | --- |
| F1 | `infra/provisioning/manager.py` | `infra/provisioning/installer.py` | `manager` 금지 명칭 → 구체적 행위(`install`) 명시 |

### ✅ Stage G — 승인 유지 (재작업 금지) 10건

검토 의견서가 역할을 명시적으로 승인한 건. **작업 대상이 아니다.**

| # | 유지 경로 | 승인 근거 |
| --- | --- | --- |
| G1 | `core/log_emitter_service.py` | 백그라운드 발행 서비스 역할 보존 |
| G2 | `core/log_handler.py` | 에러 로깅 핸들러 역할 보존 |
| G3 | `core/raw_log_handler.py` | 이벤트/로그 핸들러 역할 보존 |
| G4 | `infra/pot_server_service.py` | `_service` 역할 표식 (폴더명 `infra` 와 중복 아님) |
| G5 | `infra/yt_dlp_runner_service.py` | `_service` + `ytdlp`→`yt_dlp` 정규화 |
| G6 | `infra/node_provider_service.py` | `_service` 역할 표식 |
| G7 | `infra/pot_provider_service.py` | `_service` 역할 표식 |
| G8 | `pipeline/classifier_service.py` | `_service` 역할 표식 |
| G9 | `pipeline/progress_emitter_service.py` | `_service` 역할 표식 |
| G10 | `pipeline/live_recorder_handler.py` · `pipeline/finalizer_handler.py` | `_handler` 역할 표식 |
| G11 | `infra/yt_dlp_logger_bridge.py` | `_bridge` + infra 계층 이동 |

### ✅ Stage H — 미심사 항목 확정 (2026-10-02 승인 완료)

`audit2_rename_plan.md` 검토 결과 3건 전부 확정되었다. **판정 근거를 함께 기록한다.**

| # | 현재 경로 | 확정 판정 | 근거 |
| --- | --- | --- | --- |
| H1 | `infra/components_registry.py` | ✅ **현행 유지** | **`chzzktube/ui/components/` 라는 다른 폴더가 이미 존재**한다. `components` 는 코드베이스 전체에서 실제로 충돌하는 이름이라 모호성이 실재한다. 컴포넌트 등록/관리 역할을 명시하는 `_registry` 는 정당한 Role Marker |
| H2 | `core/chzzk_client.py` | ✅ **현행 유지** | 치지직 비공식 API 통신 엔드포인트 객체. `_client` 는 표준 Role Marker이며 `chzzk_api` 보다 통신 주체(Client) 책임이 더 명확하다 |
| H3 | `pipeline/target_downloader/_utils.py` | ⏸️ **Phase 4 이관 (보류)** | private화는 성공했으나 `utils` 명칭 자체가 §3 위반이다. 그러나 121 LOC 내부가 에러 마커 SSOT(35줄)·`_FormatQualityLoss` 예외·워치독 상수·포맷팅·ID 추출이 뒤섞여 있어 **단순 리네임이 불가능**하다. 네이밍 범위를 벗어난 파이프라인 내부 리팩토링이므로 현행 유지하고 Phase 4로 이관 |

> H3의 대안으로 검토서가 제시한 `helper.py` 는 **`utils` 와 동일한 쓰레기통 명칭**이므로 채택하지 않는다.
> `naming_rule.py` / `download_helper.py` 는 실제 코드 내용과 불일치한다.
> 상세 분할 설계는 `tasks/architecture_module_layout_plan.md` §7 및 §11~§13 참조.

### ⏳ Stage I — 레거시 보류 (리드 검토 후 재개)

레거시 `rename_plan.md` 가 제안했으나 **신규칙에 의해 무효가 된** 항목.
검토 의견서가 직접 언급하지 않았으므로 Stage A~H 완료 후 별도 승인을 받아야 한다.

| # | 레거시 제안 | 신규칙 판정 |
| --- | --- | --- |
| I1 | `control/startup_state.py` → `startup_state_model.py` | ❌ **취소** — `_model` 금지. 현 명칭 유지 |
| I2 | `core/log_event.py` → `core/log_event_model.py` | ❌ **취소** — `_model` 금지 |
| I3 | `infra/dep_fault_signal.py` → `infra/dep_fault_signal_model.py` | ❌ **취소** — `_model` 금지 |
| I4 | `control/integrity_notice.py` → `control/integrity_handler.py` | 🔶 유효 — `_handler` 역할 표식 |
| I5 | `control/pot_manager.py` → `control/pot_coordinator.py` | 🔶 유효 — `manager` 금지 해소 |
| I6 | `ui/log_console.py` → `ui/console_panel.py` | 🔶 유효 — 단 `ui/` 가 이미 UI 를 설명하므로 접두 정합성 재검토 |
| I7 | `ui/progress_bar.py` → `ui/progress_panel.py` | 🔶 유효 |
| I8 | `ui/log_mirror.py` → `infra/log_bridge.py` | 🔶 유효 — 계층 이동, `log_` 접두 잔존 재검토 |
| I9 | `core/event_bus.py` → `infra/event_bus.py` | ❌ **취소 (2026-10-02 확정)** — `core → infra` 계층 역류·순환 참조 위험. 전역 브로커이므로 `core/` 잔류. Qt 결합 부채는 Phase 5 T4 이관 (아키텍처 문서 §5.1) |
| I10 | `core/watchdog.py` → `infra/watchdog.py` | 🔶 유효 — 계층 이동 (Phase 4 확정) |
| I11 | `infra/yt_dlp_binary.py` → `infra/provisioning/yt_dlp_binary.py` | ❌ **대체됨** — `infra/ytdlp/binary.py` 로 이관 (아키텍처 문서 §4.2) |
| I12 | `infra/ytdlp_inprocess.py` → `infra/provisioning/yt_dlp_inprocess.py` | ❌ **대체됨** — `infra/ytdlp/inprocess.py` 로 이관 (아키텍처 문서 §4.2) |
| I13 | `ui/dialogs.py` → `ui/dialogs/*.py` 분리 | 🔒 **Phase 5 T2 이관** — 1,321줄 God Module. 파일명 현행 유지 |
| I14 | `ui/components/action_bar.py` → `action_bar_widget.py` | ❌ **취소** — 폴더 `components/` 가 이미 역할을 설명하므로 Stuttering |
| I15 | `ui/components/header_bar.py` → `header_bar_widget.py` | ❌ **취소** — 동일 사유 |

---

## 🧪 검증 결과

### 기준선 ① — macOS 측정값 (직전 확정 `cc76514` 시점, **현재 유효성 없음**)

```text
$ uv run pytest tests/ -q
962 passed, 2 skipped, 1 warning in 20.52s
```

- ⚠️ 1 pre-existing warning (`tests/test_log_console.py` class-scoped fixture)
- ✅ 빌드 검증: `uv run python -m compileall chzzktube` 통과 (exit code 0)
- 🔴 **이 수치는 macOS 에서 측정된 값**이며 (`context.md` 로그가 `/Users/jskim/dev/ChzzkTube`),
  Windows 개발 환경에서는 재현되지 않는다. **회귀 판정 근거로 쓸 수 없다.**

### 기준선 ② — Windows 확정 기준선 (`b2c2219` 시점, **2026-10-02 승인**)

```text
$ uv run pytest tests/ -q
19 failed, 937 passed, 8 skipped, 1 warning in 48.80s
```

| 항목 | 값 |
| --- | --- |
| passed | **937** |
| skipped | **8** |
| failed | **19** (전부 **macOS/Linux 계약 테스트가 Windows 에서 실행**되어 발생) |
| warning | 1 (pre-existing) |
| 확정 커밋 | `b2c2219` fix(core): CLSIDFromString 인자 누락으로 인한 메모리 오염 |

***19건 실패 분류 (전건 사전 존재 — 패치와 무관)**

| 유형 | 건수 | 예 |
| --- | --- | --- |
| 플랫폼 계약 불일치 | 12 | `test_macos_downloads` · `test_linux_uses_local_share` · `test_package_dir_follows_platform_contract` |
| 경로 계약 | 4 | `test_writable_base_platform_contract` · `test_ffmpeg_exe_reads_the_same_root_as_provisioning` |
| 소켓 errno (Windows 코드 10062) | 1 | `test_other_exec_errno_also_qualifies[10062]` |
| 기타 환경 의존 | 2 | `test_ejs_opts_injects_node_runtime` · `test_tar_traversal_is_rejected[tar.xz]` |

> **P0 Blocker 해소 결과**: 크래시가 사라져 테스트 수집이 완주한다.
> 동시에 **이전엔 크래시로 실행조차 못하던 테스트가 드러나면서 19건이 실패로 집계**된다.
> 개별 BEFORE/AFTER 대조로 **신규 실패 0건**을 확인했다(아래).

### 회귀 판정식 (A안 — 2026-10-02 리드 승인)

> 이전 규칙: `962 passed, 2 skipped` 확인 (숫자 변화 = 회귀) → **폐기**
> **신규 규칙: `failed == 19` 이고 `passed == 937` 이면 무회귀로 판정한다.**

```text
1) uv run pytest tests/ -q
2) FAILED 목록을 rename 전후로 수집해 집합 비교   ← 1순위 판정
3) 신규 FAILED가 1건이라도 생기면 회귀           ← 즉시 롤백
4) passed/skipped 총수 변동은 참고 사항 (플랫폼 의존 테스트 존재)
```

> **집합 비교를 1순위로 둔다.** 총수만 보면 "19 → 18" 도 회귀가 될 수 있어
> (기존 실패가 우연히 통과) **개별 테스트 식별자 단위로 비교**해야 한다.

### P0 Blocker 검증 결과 (`b2c2219`)

| 검증 항목 | 결과 |
| --- | --- |
| 근본 원인 확인 | `CLSIDFromString` **인자 2개 중 1개 누락** → 쓰레기 포인터에 16바이트 쓰기 (UB) |
| 1인자 호출 실측 | 크래시 없이 `0`(S_OK) 반환 — **조용한 메모리 오염** (항상 죽는 게 아님) |
| 2인자 호출 실측 | `hr=0`, `path=C:\Users\JinsanKim\Downloads` 정상 |
| 동작 변화 없음 확인 | 패치 전후 `default_download_dir()` 결과 **동일** (`USERPROFILE` 폴백과 KnownFolder 값 일치) |
| 회귀 대조 | BEFORE/AFTER 개별 실행 비교 → **신규 실패 0건** |
| 크래시 | **해소** — pytest 수집 완주 |

> **참고**: 처음 문서에 "부수 결함 2건"(`byref` 타입 불일치·`CoTaskMemFree` 대상 오류)이라 적었으나
> 실측 결과 **둘 다 결함이 아님**을 확인했다. `c_wchar_p` 는 포인터 래퍼이므로
> `byref` 가 `PWSTR*` 자리를 제대로 가리키고, ctypes 는 `c_wchar_p` 를 넘길 때 문자열 주소를
> 그대로 전달해 올바른 COM 블록을 해제한다. **수정하지 않았다.**

### 🔴 P0 Blocker — `core/config.py` `CLSIDFromString` 인자 누락 (해소 완료)

```text
$ uv run pytest tests/ -q
Windows fatal exception: access violation
  chzzktube/core/config.py:153  _windows_known_folder   ← 손상 지점(쓰기 대상)
  chzzktube/core/config.py:150  CLSIDFromString         ← 근본 원인
  chzzktube/core/config.py:115  default_download_dir
  chzzktube/core/config.py:379  default_config
  chzzktube/ui/main_window.py:123  <module>
  tests/test_analysis_timeout.py:23  <module>
```

#### 근본 원인 (A안 채택 — 승인 완료)

`chzzktube/core/config.py:150`

```python
clsid = ole32.CLSIDFromString(guid)   # ❌ 인자 1개만 전달
```

실제 Win32 시그니처는 **`HRESULT CLSIDFromString(LPCOLWSTR lpsz, LPCLSID pclsid)` — 인자 2개 필수**다.
`ctypes`는 `argtypes` 미지정 시 인자 개수를 검증하지 않으므로, 누락된 `pclsid` 자리에 **쓰레기 포인터**가 전달되고
DLL 이 그 자리에 16바이트(GUID 크기)를 쓴다 → **하드웨어 수준 접근 위반**.

파이썬 예외가 아니므로 `except Exception` 으로 **잡을 수 없다**. 이것이 크래시가 `except` 블록을 뚫고 죽는 이유다.

> ⚠️ **배제된 대안**: `argtypes`/`restype` 정의만 추가하면 크래시가 `TypeError` 로 바뀌어 `except` 에 삼켜진다.
> 결과적으로 **Windows KnownFolder 경로가 영구히 무력화**되고 `~/Downloads` 폴백으로 조용히 강등된다.
> 크래시는 사라지지만 동작이 은폐되므로 **승인되지 않음.**

#### 수정 명세 (A안 — GUID 구조체 + out-param 전달)

```python
class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]

clsid = _GUID()
ole32.CLSIDFromString(guid, ctypes.byref(clsid))
buf  = ctypes.c_wchar_p()
hr   = shell32.SHGetKnownFolderPath(
    ctypes.byref(clsid), 0, None, ctypes.byref(buf)
)
if hr != 0:
    return None
path = buf.value
ole32.CoTaskMemFree(buf)   # 반환 문자열 포인터를 해제
return path or None
```

#### 부수 결함 2건 (동일 패치에서 함께 수정)

| # | 위치 | 결함 | 조치 |
| --- | --- | --- | --- |
| 1 | `config.py:154` | 4번째 인자는 `PWSTR*` 인데 `ctypes.byref(c_wchar_p())` 는 타입 불일치 → 반환 포인터가 `buf.value` 에 반영되지 않는 **무음 실패** | `ctypes.POINTER(ctypes.c_wchar_p)` 또는 `argtypes` 로 4번째 인자 타입 명시 |
| 2 | `config.py:159` | `CoTaskMemFree(buf)` 는 빈 `c_wchar_p` 를 해제 → **실제 반환 문자열 메모리 누수** | `CoTaskMemFree(buf.value)` 로 해제 |

#### 영향 범위 및 판정

| 항목 | 판정 |
| --- | --- |
| 도입 커밋 | `d73b1f3` (P3-16, ADR-011) — 리네임과 **무관한 사전 존재 코드 버그** |
| 미발현 이유 | 직전 세션의 962 기준선이 **macOS에서 측정**됨 (`context.md` 로그가 `/Users/jskim/dev/ChzzkTube`). `sys.platform != "win32"` 에서 조기 return |
| 위험 범위 | **프로덕션 Windows 앱에서도 트리거 가능** — import 시점 `default_config()` 이 호출되어 기동 시 크래시 가능 |
| 트리거 지점 | `tests/test_analysis_timeout.py` 가 `main_window` 을 import 하는 순간 (collection 단계) |
| 회피 불가 | `--ignore` 로 해당 파일만 제외해도 다른 테스트가 `main_window` 을 import 하여 동일하게 중단 |

> **착수 규칙**: Phase 3의 **단 1건도 리네임하지 않는다.**
> 본 버그는 **단독 커밋**으로 먼저 패치하고, 기준선을 재확인한 뒤 착수한다.
> → **✅ 완료**: `b2c2219` / Windows 기준선 `937 passed, 8 skipped, 19 failed` (신규 실패 0건)
> 리네임 검증 규칙(교훈 4)이 이 Blocker 때문에 무력화되어서는 안 된다.

### 정적 검증

```text
$ uv run python -m compileall chzzktube     # 통과 (exit code 0)
$ git grep -n -F "<이전 모듈명>" -- chzzktube/ tests/ scripts/ main.py ChzzkTube.spec
  → 결과 0건이어야 함 (잔여 grep)
```

---

## 📝 변경 로그 (실시간)

| 일자 | 변경 내용 | 담당 |
| --- | --- | --- |
| 2026-10-01 | plan_plus.md 생성 | Cline |
| 2026-10-01 | 컨텍스트 복원 완료 (context.md 3,691줄) | Cline |
| 2026-10-01 | Phase A 쓰레기 제거 (mirrors/ · f401.json · f401.txt) | Cline |
| 2026-10-01 | Phase B 루트 스크립트 5종 → `scripts/` 이동 | Cline |
| 2026-10-01 | Phase C 리네임 14건 + import 전파 + 커밋 (`99f2614`, 159 files) | Cline |
| 2026-10-01 | Rename #1-3: speed_window_util, tool_log_util, safe_archive_util | Cline |
| 2026-10-01 | Rename #4: client_opts_model (20 refs) | Cline |
| 2026-10-01 | Rename #5: cleanup_util (교훈 1 — 루트 `main.py` grep) | Cline |
| 2026-10-01 | Rename #6: payload_manifest_model (교훈 2 — `.spec` grep) | Cline |
| 2026-10-01 | Rename #7: log_handler (alias 90+ refs 방어) | Cline |
| 2026-10-01 | Rename #8: log_history_model (patch.object 접근 수정) | Cline |
| 2026-10-01 | Rename #9: paths_util (monkeypatch 문자열 포함) | Cline |
| 2026-10-01 | Rename #10: raw_log_handler (high-risk 98 refs, 60 files) | Cline |
| 2026-10-01 | Rename #11-13: playlist_model, live_recorder_handler, finalizer_handler (교훈 3) | Cline |
| 2026-10-01 | Rename #14-16: dl_context_model, progress_emitter_service, downloader_worker (교훈 4) | Cline |
| 2026-10-01 | Rename #17-19: yt_dlp_runner_service, pot_server_service, log_emitter_service | Cline |
| 2026-10-01 | Rename #20-21: utils_util, cookies_util → 커밋 `cc76514` | Cline |
| 2026-10-02 | 문서 파일명 정리 + `rename_plan.md` 개편 — 커밋 `bb65141` | Cline |
| 2026-10-02 | **신규 모듈 네이밍 규칙 6조 확정** (PEP8 / 섀도잉 / 단복수 / Stuttering / 역할 접미사 / 안티패턴) | 리드 |
| 2026-10-02 | **전수 감사 실시** — 88개 모듈, 위반 17건 적발 | Cline |
| 2026-10-02 | **검토 의견서 수신** (`audit_rename_plan.md`) — §3 원칙 3개 확정, Stuttering/Suffix Noise 용어 분리 | 아키텍처 감사자 |
| 2026-10-02 | `[v4.0.0]rename_plan.md` → `tasks/legacy/[v4.0.0]rename_plan(legacy).md` 레거시화 | Cline |
| 2026-10-02 | **`tasks/rename_plan.md` 신설** — 본 문서 (Phase 3 확정) | Cline |
| 2026-10-02 | **`audit2_rename_plan.md` 검토 반영** — 승인 대기 7건 전건 확정 | 리드 |
| 2026-10-02 | **P0 BLOCKER 정밀 진단** — `config.py:150` `CLSIDFromString` 인자 2개 중 1개 누락(쓰레기 포인터 쓰기 → 하드웨어 AV). 환경 이슈가 아님을 확인. `argtypes` 만으로는 동작 은폐이므로 A안(GUID 구조체) 채택 | Cline |
| 2026-10-02 | **작업 순서 정정 (C안)** — 위험도 오름차순 `A→B→C→F→D→E`. `audit2` 의 D 우선 배치는 리스크 역전으로 불채택 | Cline |
| 2026-10-02 | **Stage E 수치 정정** — `492건/74파일` → **33건/15파일** (부분문자열 오탐 제거) | Cline |
| 2026-10-02 | **Stage C 확장 1→3건** — `analyze_worker`·`update_worker` Stuttering 누락분 반영. 클래스명은 유지 | Cline |
| 2026-10-02 | **Stage D-2 신설** — `dl_platform` → `site_detector` + `content_type` 2파일 분리 | Cline |
| 2026-10-02 | **H1~H3 확정** — `components_registry`·`chzzk_client` 유지, `_utils` 는 Phase 4 이관 | 리드 |
| 2026-10-02 | **`main.spec` 삭제 확정** — `console=True`·`datas=[]` 실측 잔재 파일 | 리드 |
| 2026-10-02 | **pre-commit → CI 선회** — `.pre-commit-config.yaml` 부재 확인, `.github/workflows/test.yml` 스텝 추가로 확정 | 리드 |
| 2026-10-02 | **`architecture_module_layout_plan.md` 신설** — 배치·계층 지적에 대한 별도 아키텍처 판단 | Cline |
| 2026-10-02 | **전수 감사 §14 추가** — 85개 모듈 × 6대 규칙 기계 감사. 위반 22건 전건 해소 확인, 계획 커버리지 85/85 | Cline |
| 2026-10-02 | **Stage I9 `event_bus` 이동 취소** — `core → infra` 계층 역류·순환 참조 위험. 전역 브로커이므로 `core/` 잔류. Qt 결합은 Phase 5 T4 이관 | 리드 |
| 2026-10-02 | **Stage I11/I12 대체** — `provisioning/` 이관 안 폐기, `infra/ytdlp/` 서브패키지로 확정 | 리드 |
| 2026-10-02 | **God Object 3건 Phase 5 이관** — `main_window` 1,936줄 · `dialogs` 1,321줄 · `pot_server_service` 1,069줄. 스코프 크립 방지 | 리드 |
| 2026-10-02 | **분할 Phase 경계 확정** — D-1·D-2는 Phase 3, `_utils` 만 Phase 4 (서브패키지 캡슐화 모듈) | 리드 |
| 2026-10-02 | **`scripts/` 18개 공식 예외** — 배포 런타임 코드 아님. CI 검사 스코프는 `chzzktube/` 한정 | 리드 |
| 2026-10-02 | **P0 Blocker 해소 — 커밋 `b2c2219`** — `CLSIDFromString` 인자 2개 중 1개 누락 수정. 코드 1개만 포함하는 단독 커밋 | Cline |
| 2026-10-02 | **Windows 기준선 확정 (A안 승인)** — `937 passed / 8 skipped / 19 failed`. 이전 `962/2` 는 macOS 측정값이라 폐기. 회귀 판정식은 FAILED 목록 **집합 비교**로 변경 | 리드 |
| 2026-10-02 | **Stage E 수치 오기 정정** — 교훈 규칙 11 의 `492 refs` → `33 refs / 15파일` (본문 Stage E 와 통일) | Cline |
| 2026-10-02 | **§8 쉘 환경 명시** — V1~V5 는 PowerShell 문법이며 CI(ubuntu-latest) 이식 시 bash/find/grep 변환 필수 | Cline |
| 2026-10-02 | **교훈 2건 추가** — #5 플랫폼별 기준선 불일치 · #6 UB는 항상 증명되지 않는다 | Cline |
| 2026-10-02 | **Step 1 완료** — `main.spec` 삭제 (`cea9d4f`) | Cline |
| 2026-10-02 | **Stage A #1 완료** — `media_model` → `media` (`4ae254b`). 신규 실패 0건 | Cline |
| 2026-10-02 | **원자적 Slice 체크박스 부활** — 원본 `Implementation Plan+.md` 양식(`Phase → Slice → Task → Files/Description/Acceptance/Verification` + `Checkpoint`) 적용. 잔여 18건(Task 2-2~7-1)을 원자 단위로 분할 | Cline |
| 2026-10-02 | **Stage A #2** `playlist_model` → `playlist` (`9d0f231`) 신규 실패 0건 | Cline |
| 2026-10-02 | **Stage A #3** `client_opts_model` → `client_opts` (`3d8719e`) 참조 12곳, 자기 별칭 제거 | Cline |
| 2026-10-02 | **Stage A #4** `log_history_model` → `log_history` (`5d9e66d`) 자기 별칭 11곳 제거 | Cline |
| 2026-10-02 | **Stage A #5** `dl_context_model` → `dl_context` 참조 8곳 전파, 신규 실패 0건 | Cline |
| 2026-10-02 | **Stage A #6** `gate_state_model` → `gate_state` 참조 3곳, 자기 별칭 제거, 신규 실패 0건 | Cline |
| 2026-10-02 | **Stage A #7** `payload_manifest_model` → `payload_manifest` 참조 6곳(ChzzkTube.spec 포함), 신규 실패 0건 | Cline |
| 2026-10-02 | **Stage A #8** `speed_window_util` → `speed_window` 참조 5곳 전파, 신규 실패 0건 | Cline |
| 2026-10-02 | **Stage A #9** `tool_log_util` → `tool_log` 참조 1곳 전파, 자기 별칭 제거, 신규 실패 0건 | Cline |
| 2026-10-02 | **Stage A #10** `paths_util` → `paths` 참조 15곳 전파, infra/__init__ alias 갱신, 신규 실패 0건 | Cline |
| 2026-10-02 | **Stage A #11** `cookies_util` → `cookies` 참조 3곳 전파, Stage A 11건 전건 완료(신규 실패 0건) | Cline |
| 2026-10-02 | **Stage B #1** `cleanup_util` → `cleaner` 참조 6곳 전파(main.py 포함), infra/__init__ 갱신, 신규 실패 0건 | Cline |
| 2026-10-02 | **Stage B #2** `safe_archive_util` → `archiver` (`a0bbc79`) 참조 7곳 전파, test_safe_archive 계약 갱신, Stage B 완료 | Antigravity |
| 2026-10-02 | **Stage C #1** `downloader_worker` → `downloader` (`e380696`) 참조 6곳 전파, test_ytdlp_binary_only 계약 갱신, 신규 실패 0건 | Antigravity |
| 2026-10-02 | **Stage C #2** `analyze_worker` → `analyzer` (`e9a1d11`) 참조 9곳 전파, test_ytdlp_binary_only 계약 갱신, 신규 실패 0건 | Antigravity |
| 2026-10-02 | **Stage C #3** `update_worker` → `updater` (`1461a45`) 참조 7곳 전파, test_coordinator 경로 계약 갱신, Stage C 및 Checkpoint Phase 2(16건) 전건 완료 | Antigravity |
| 2026-10-02 | **Stage F #1** `provisioning/manager` → `installer` (`154e728`) 참조 6곳 전파, test_provisioning_stdlib 동적 import 갱신, ProvisioningManager 유지, Phase 3 완료 | Antigravity |
| 2026-10-02 | **Stage D-1** `utils_util` 분리 → `text_parser` + `time_helper` (`f9e3c55`) 참조 8곳 전파, _open_windows_explorer 위임 정리, 신규 실패 0건 | Antigravity |
| 2026-10-02 | **Stage D-2** `dl_platform` 분할 → `site_detector` + `content_type` (`f5f8e74`) 참조 15곳 전파, Phase 4(Stage D 2건) 완료, 신규 실패 0건 | Antigravity |

## 🔴 발견된 교훈 (rename 실행 규칙)

Phase 1·2 (30건) 실행 과정에서 확인된 **재사용 가능한 실행 규칙**이다.
Phase 3 원복 작업에서도 그대로 적용한다.

| # | 교훈 | 규칙 |
| --- | --- | --- |
| 1 | 루트 `main.py` 진입점 import 누락 (cleanup #5) | grep 대상에 **루트 `.py`** 포함 |
| 2 | PyInstaller `.spec` 파일 import 누락 (payload_manifest #6, 5테스트 실패) | grep 대상에 **`*.spec`** 포함 |
| 3 | `__import__("모듈명")` 동적 로드 문자열 (live_recorder #12) | **문자열 동적 import** 도 grep |
| 4 | 파일 경로 문자열 검사 테스트가 **skip 으로 회귀 은폐** (downloader #16, 962→960) | rename 후 passed/skipped **수 변화 모니터링 필수** |
| 5 | **플랫폼별 기준선 불일치** — macOS 기준선(962/2)을 Windows 에서 그대로 쓰면 매번 허위 회귀 | rename 전 **해당 플랫폼 기준선을 먼저 고정**하고 집합 비교로 판정 |
| 6 | **UB는 항상 증명되지 않는다** — 쓰레기 포인터가 우연히 쓰기 가능하면 "성공" 반환 (config.py) | 재현이 안 될 때 "안 남"이 아니라 "안 남을 뿐"으로 의심한다 |
| 5 | infra `__init__.py` 재수출이 모듈 로드 시점 충돌 (circular import) | `_as` 별칭 재수출로 회피 |
| 6 | 단어 경계 없는 일괄 치환 (`tool_log` → `tool_log_util`) 이 다른 토큰을 침범 | `sed` word boundary 사용, 실패 시 `editor` 직접 수정 |
| 7 | `scripts/sync_mirrors.py` MODULE_LIST 갱신 누락 (13건 stale) | grep 대상에 **`scripts/`** 포함 + 문서 생성기 목록 별도 점검 |

> **교훈 4가 현재 무력화 상태**다 (테스트 수집 자체가 중단됨). Phase 3 착수 전 선행 해결 필수.

### 🆕 Phase 3 추가 규칙 (신규칙 파생)

| # | 규칙 | 근거 |
| --- | --- | --- |
| 8 | **원자적 단위 강제** — 1건 rename 마다 독립 커밋. import 규모와 무관하게 분할한다 | 검토 의견서 §1 |
| 9 | **원복 시 alias 금지** — `_as` 별칭으로 새 이름을 방어하지 말고 이전 이름 자체로 되돌린다 | §3 원칙 1 (순수 명사) |
| 10 | **접미사 금지 목록 선행 차단** — 착수 전 lint 규칙을 먼저 걸어 신규 위반을 방지한다 | §5-3 |
| 11 | **Stage E 단독 처리** — `infra/platform.py`(33 refs / 15파일)는 다른 Stage 와 섞지 않는다 | 최대 위험 요소 |

### ✅ 검증 체크리스트 (매 rename 마다)

1. `git mv <이전> <신규>`
2. 패턴 분류하여 import 일괄 치환 (word boundary 준수)
3. **잔여 grep 4종** — `chzzktube/` · `tests/` · `scripts/` + 루트 `*.py` · `*.spec` · `docs/`
4. `uv run python -m compileall chzzktube` → exit 0
5. `uv run pytest tests/ -q` → **Windows 기준선 `failed == 19` / `passed == 937` 확인**
6. **FAILED 목록 집합 비교** → 신규 실패 0건이면 통과 (1순위 판정)
7. `git status` 로 의도치 않은 변경 없는지 확인
8. **1건 = 1커밋**

> ⚠️ **이전 규칙(`962 passed, 2 skipped`)은 macOS 측정값이라 폐기되었다** (2026-10-02 승인).
> Windows 기준선과 판정식은 「검증 결과 › 기준선 ② / 회귀 판정식 (A안)」 참조.

---

## 📖 컨텍스트 분석 (레거시 문서 계승)

### 사용자 의도

> *"모듈간 import 변경은 리스크가 큰 작업이니까 우선 여기서 커밋하고 가자"*
> — `[v4.0.0]context.md`
> *"수정 피로도(Git churn, 임포트 변경 비용)를 일체 고려하지 않으며, 오직 '파이썬 표준 생태계와의 정합성', '네임스페이스 순도', '아키텍처 명확성'만을 최우선 기준으로 삼아 전면 재정렬하기로 결정하였습니다."*
> — `audit_rename_plan.md` §1
> *"import가 많고적음 상관없이. 원자적 단위로 수정해나가면 리스크는 최소화돼"*
> — 신규 네이밍 규칙 도입 시 리드

### 실행 전략 Phase 요약

| Phase | 내용 | 상태 |
| --- | --- | --- |
| Phase A | 쓰레기 파일 정리 (`mirrors/`, `f401.*`) | ✅ 완료 |
| Phase B | 루트 스크립트 5종 → `scripts/` 이동 | ✅ 완료 |
| Phase C | 저위험 모듈 리네임 + import 전파 (9건) | ✅ 완료 |
| Phase 2 | 순차 리네임 (21건, alias 방어) | ✅ 완료 |
| **Phase 3** | **신규칙 정합성 재정렬 (19건)** | ✅ 승인 · P0 해소 후 착수 |
| **Phase 4** | 배치: `core/diagnostics/` · `infra/ytdlp/` 신설 · `watchdog` 이관 · `_utils` 분할 | 🔒 Phase 3 후 |
| **Phase 5** | 기술 부채 6건 (God Object 3 · Qt 결합 · infra 그룹핑) | 🔒 네이밍 범위 밖 |

### 과거 해결 사례 (재사용 가능)

| 문제 | 원인 | 해결 |
| --- | --- | --- |
| Circular import | `infra/__init__.py` 재수출이 모듈 로드 시점 충돌 | `components_registry as components` 형태의 `_as` 별칭 |
| 27개 테스트 수집 에러 | 동적 임포트 미포착 | pytest 실행으로 발견 → grep + sed 수정 |
| `ModuleNotFoundError: gate_state` | `gate_state.py` → `gate_state_model.py` 후 import 누락 | 전체 치환으로 해결 (**Phase 3에서 원복 예정**) |
| `ModuleNotFoundError: chzzk_api` | `chzzk_api.py` → `chzzk_client.py` 후 누락 | `chzzk_client as chzzk_api` 별칭 |
| `ImportError: cannot import name 'utils'` | `utils.py` → `_utils.py` 후 `__init__.py` 재수출 누락 | `_utils as utils` 별칭 추가 |

> ⚠️ 위 표의 **alias 방어책이 Phase 3 원복과 충돌**한다(교훈 9).
> 원복 시점에 alias 를 남겨두면 신규칙 위반 이름이 코드에 계속 살아남으므로 **alias 역추적·제거**를 반드시 병행한다.

---

> 이 파일은 작업 진행 중 **실시간으로 갱신**됩니다.
---
