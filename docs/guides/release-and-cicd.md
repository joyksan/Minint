# release-and-cicd.md — 버전 관리 및 빌드/배포 절차

> **상위 인덱스**: [HANDOVER.md](../HANDOVER.md)  
> **관련 문서**: [TESTING_GUIDE.md](TESTING_GUIDE.md) │ [DEVELOPMENT_GUARDRAILS.md](DEVELOPMENT_GUARDRAILS.md)

---

## 1. 버전 관리 절차

### 1.1 버전 진실 공급원과 정책

- 앱이 표시하는 버전의 단일 진실 공급원은 `core/config.py`의 `APP_VERSION` (하위 호환 별칭 `_APP_VERSION`)임.
- `chzzktube.__version__`은 패키지 메타데이터로서 `config.APP_VERSION.lstrip("v")`를 동적으로 노출함.
- `pyproject.toml`의 `version`과 `uv.lock`의 루트 프로젝트 버전은 패키지/빌드 메타이며 `config.APP_VERSION`과 1:1로 항상 일치해야 함.
- **버전 정합성 계약 강제**: `tests/test_version_consistency.py` 단위 테스트가 `config.APP_VERSION == "v" + pyproject.toml version == "v" + chzzktube.__version__ == README.md == HANDOVER.md` 불일치를 상시 차단함.
- 비공개 개발은 semver-lite를 따른다.
  - `major`: 공개/외부 인터페이스, 빌드 산출물 계약, 진입점 호환성이 깨질 때
  - `minor`: 기능 추가, 대형 리팩토링, 아키텍처 재편 등 사용자/호출부 관점의 기능 지평이 바뀔 때
  - `patch`: 버그 수정, 로그·색상·판정 문구, 성능 다듬기 등 기능 지평 변화 없는 안정 작업
- 비공개 개발은 patch 단위로 커밋/중간 상태를 구분하고, 외부 공개 또는 배포 마일스톤에서 major/minor 레이블을 의미에 맞게 붙인다.
- 버전 변경 사유는 `CHANGELOG.md` 최신 엔트리에 기록함.

### 1.2 버전 증가 절차

1. 변경 성격에 따라 `major`/`minor`/`patch` 증가를 결정함.
2. 패치 버전 증가 시 `uv run python bump_version.py`를 실행함 — `config.py`의 `APP_VERSION`과 `pyproject.toml`의 `version`이 원자적으로 동시 갱신됨.
3. 마이너/메이저 버전 증가 시에는 `config.py`의 `APP_VERSION` 및 `pyproject.toml`의 `version`을 직접 수동 편집함.
4. `HANDOVER.md` 머리글/개요/최신 변경 이력, `CHANGELOG.md` 최신 엔트리, `README.md`를 갱신함.
5. `uv run python sync_mirrors.py`로 `mirrors/config.md`와 `mirrors/chzzktube_codebase.md`를 재생성함.
6. `uv run pytest tests/test_version_consistency.py`로 5대 버전 정합성 조건을 확인함.
   - `config.APP_VERSION == "v" + pyproject.toml version`
   - `chzzktube.__version__ == pyproject.toml version`
   - `HANDOVER.md`, `CHANGELOG.md`, `README.md`의 현재 버전 표기가 동일
   - `uv run python sync_mirrors.py --check`가 전체 등록 모듈(`MIRROR_MODULES`) 기준으로 변경 0건/누락 0건을 반환

### 1.3 `bump_version.py` 동작 계약

- `bump_version.py`는 `config.py`의 `APP_VERSION`과 `pyproject.toml`의 `version`에서 patch 숫자만 `+1`하여 동시 갱신하는 원자적 동기화 스크립트다.
- 단일 파일만 수정되어 발생하던 버전 불일치 결함을 원천 차단함. 마이너/메이저 버전 점프 시에는 수동 편집 후 `test_version_consistency.py`로 검증할 것.

---

## 2. 빌드 및 배포(CI/CD) 절차

### 2.1 체리피킹 원칙

PySide6 전체 패키지는 수십 MB이므로, **빌드 시 실제 사용하는 Qt 모듈만 포함하고 나머지는 반드시 제거**함. 개발 중 전체 설치는 어쩔 수 없으나, 배포 바이너리는 `--exclude-module`로 최소화함.

- **제거 대상 모듈** (런타임 사용 0, PyInstaller 빌드 시 `--exclude-module` 적용):
  - `PySide6.QtWebEngine`, `PySide6.QtMultimedia`, `PySide6.Qt3D*`, `PySide6.QtCharts`, `PySide6.QtDataVisualization`, `PySide6.QtNetworkAuth`, `PySide6.QtBluetooth`, `PySide6.QtNfc`, `PySide6.QtRemoteObjects`
  - 사용 모듈은 코드 변경 시 `grep -rn 'PySide6.Qt' --include='*.py'`로 확인 후 목록 갱신.
- **효과**: 전체 포함 시 ~80-100MB → 체리피킹 시 ~50-60MB (30-40% 감소).
- **원칙**: "안 쓰는 모듈은 빌드에 넣지 않는다" — 구체 목록보다 **원칙을 우선**하며, 새 Qt 모듈 추가 시 이 섹션의 사용 모듈 목록도 함께 갱신할 것.

### 2.2 자동 업데이트 정책 (Nightly Channel)

모든 빌드 환경에서 동일하게 yt-dlp 자동 업데이트를 지원함. 네트워크 의존은 이 앱에서 본질적이다 (웹 미디어 추출기).

- **Stable 채널** (기본): GitHub 릴리스 기준 안정 버전 수급
- **Nightly 채널** (선택): GitHub nightly-builds 기준 최신 우회 로직 수급
- **업데이트 방식 (Dev/Frozen 통합)**: 모든 환경에서 `writable_base()`를 사용하는 단일 다운로드 경로 사용. (`pip install` 및 Python 패키지 의존 완전 폐기)
  - 독립 실행형 바이너리(yt-dlp) 단일 경로 사용. GitHub Releases 직접 다운로드 (Stable/Nightly 모두 동일 방식)
  - 이유: Dev와 포터블이 동일한 코드 경로를 타야 디버깅 가능. 환경이 분기되면 사용자 기기에서만 발생하는 버그를 재현하지 못함.
  - **포터블 원칙 정합성**: 바이너리(yt-dlp, node, ffmpeg, PO 서버) 모두 `writable_base()`에 설치되어 실행 폴더 밖을 오염시키지 않음.
- **버전 확인**: `updater.check_deps` 단일화. F12는 raw 원문 전용, 메인은 TUI 컬럼 가공으로 이중 출력 방지. Nightly 채널은 설정 UI에서 실제 반영되며 다운그레이드 감지 포함.
- **업데이트 실패 시**: 기존 버전 유지, 다음 실행 시 재시도.
- **bgutil (PO 토큰 서버)**: GitHub 태그 릴리즈에서 자동 수급, `pot_provider`가 별도 관리.

### 2.3 완료된 확장 과제

- ✅ **PO 서버 실패 시 재시도** (v3.6.0 #6 완료): 봇 체크 마커 감지 시 `ensure_ready("gate")` 후 URL당 1회 재분석 큐잉 — `_pot_retry_done`으로 루프 차단
- ✅ **POT 서브프로세스 트리 종료** (v3.6.0 #2 완료): `kill_tree()` — Windows Job Object(`TerminateJobObject`) / POSIX 프로세스 그룹(`start_new_session`)
- ✅ **POT gate hang 2차 워치독** (v3.6.0 #3 완료): `_gate_watchdog`(120s) — 만료 시 `cancel()`(트리 킬) + 대기 큐 해제
- ✅ **위양성 폴백 분리** (v3.6.0 #4 완료): 체인 동작 중이면 3초 유예 1회 후 재판정 + `_log_gate_pending` 원인 기록
- ✅ **deps FAIL의 게이트 승격** (v3.6.0 #5 완료): `UpdateWorker.deps_failed = Signal(list)` 신설 — `check_done` untouched, Main 중계 후 `report_deps(False)` 승격
- ✅ **POT 빌드 내부 하트비트** (v3.6.0 #1 완료): `_communicate_with_ticks` + `pot_work_tick` 릴레이 — npm ci 장기 실행을 수급 진행으로 인식
- ✅ **설정 UI**: 업데이트 채널 (Stable/Night) 선택 다이얼로그 — 완료
- ✅ **streamlink 직접 다운로드**: 포터블 빌드에서 streamlink whl 직접 수급 — 완료

### 2.4 빌드 시 해야 할 일 (OS별 체크리스트)

포터블 빌드는 OS별로 각각 수행한다. (v3.13.0: 이전에는 "spec 이 node 를 번들하므로 교차 빌드 불가"였으나 **그 번들이 죽은 코드라서** 해제됐다 — `node_exe()`는 `writable_base()/node`만 본다. 제약의 잔재를 `tests/test_build_spec_contract.py`가 되돌리면 즉시 걸린다.)

| 확인 항목 | 내용 | 미충족 시 동작 |
| --- | --- | --- |
| node 번들 | **번들하지 않는다** (v3.13.0). `_MEIPASS` 참조 코드 없음 | 첫 실행 시 포터블 캐시(node/) 네트워크 수급 |
| ffmpeg | 번들하지 않음 | 최초 실행 시 플랫폼별 수급(win=zip, mac=bottle, linux=static) |
| yt-dlp / streamlink | **독립 exe 아님** — PYZ 내부 모듈 임베드. CLI 실행 불가 | 검사=importlib.metadata 폴백, 업데이트=whl 직접 교체(_frozen_upgrade_*) |
| bgutil 서버 | **번들하지 않는다** (v3.13.0). `server_home()`는 `writable_base()`만 본다 | 최초 실행 시 GitHub 릴리스에서 수급 |
| icon | 크로스 플랫폼 지원 — Windows: `win/icon.ico`, macOS: `mac/icon.icns`, 공용: `icon.png` | 플랫폼별 아이콘 자동 적용 |

실행체 해석은 `infra/updater.py` / `infra/provisioning/` / `infra/ytdlp/`로 단일화되어 있으며, dev와 frozen의 차이는 이 계층에만 존재한다 — 검사·갱신·설치·로그 파이프라인은 동일 코드를 탄다.
