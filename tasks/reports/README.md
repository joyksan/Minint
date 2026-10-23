# tasks/reports/ — 감사·진단 리포트 인덱스

> **정리 원칙**: 본 디렉터리는 **현재 유효한 리포트**만 둔다. 더 이상 유효하지 않은(후속 리포트에 흡수된) 것은 `tasks/archive/reports/`로 이관한다. 새 리포트는 [`docs/guides/report_specification_guide.md`](../../docs/guides/report_specification_guide.md) 규격을 따른다.
>
> **토픽 그룹**: 아래는 주제별 분류. 같은 주제의 리포트가 여러 개일 때는 **가장 최신 것**을 정본으로 삼는다.

## 아키텍처 / 설계

| 파일 | 주제 |
|---|---|
| 20261003_ARCH_REVIEW_REPORT.md | 아키텍처 리뷰 |
| 20261003_MEDIA_PARSER_RISK_AUDIT_REPORT.md | 미디어 파서 위험 감사 |
| 20261003_REBRAND_BASELINE_REPORT.md | 리브랜드 베이스라인 |
| 20261008_OVERENGINEERING_AUDIT_REPORT.md | 과잉설계 감사 (ponytail-review 계열) |
| 20261013_SITE_MEDIA_EXTENSIBILITY_REDESIGN_REPORT.md | 사이트 미디어 확장성 재설계 |

## 의존성 수급

| 파일 | 주제 |
|---|---|
| 20261004_DEPS_SELF_HEALING_AUDIT_REPORT.md | 의존성 자가치유 감사 |
| 20261004_DEPS_SELF_HEALING_PLAN_AUDIT_REPORT.md | 의존성 자가치유 플랜 감사 |
| 20261005_DEPS_HEAL_WIRING_BREAK_REPORT.md | 의존성 치유 배선 단절 진단 |
| 20261023_DEPENDENCY_PROVISIONING_AUDIT_REPORT.md | **의존성 수급 결함 및 TUI 표기 정합성 감사 (정본)** — 6대 결함 규명·엄격 직렬화 게이트 |

## 로깅 / 진단

| 파일 | 주제 |
|---|---|
| 20261004_APP_LOGGING_SYSTEM_AUDIT_REPORT.md | 앱 로깅 시스템 감사 |
| 20261006_LOGGING_EMISSION_CENSUS.md | 로깅 발행 census |
| 20261006_EMISSION_POINT_CENSUS_V2.md | 발행점 census V2 (V1 흡수) |
| 20261006_POST_BASELINE_DEFECT_AUDIT_REPORT.md | 베이스라인 이후 결함 감사 |
| 20261007_RW_PATH_GUIDANCE_SURVEY.md | 경로 안내 조사 |

## TUI / UI

| 파일 | 주제 |
|---|---|
| 20261004_UI_BUTTON_AND_SHORTCUT_WIRING_AUDIT_REPORT.md | UI 버튼·단축키 배선 감사 |
| 20261007_FORMAT_PICKER_DEEP_STALL_REPORT.md | 포맷 선택기 stall 진단 |
| 20261007_FORMAT_PICKER_UI6_REPORT.md | 포맷 선택기 UI6 |
| 20261009_TUI_LOG_REPORT_REVIEW.md | TUI 로그 리포트 리뷰 |
| 20261009_TUI_ROW_HEIGHT_REPORT.md | TUI 행 높이 리포트 |

## 테스트 / 품질

| 파일 | 주제 |
|---|---|
| 20261004_TEST_ASSET_AND_SCRIPTS_AUDIT_REPORT.md | 테스트 자산·스크립트 감사 |
| 20261014_PREEXISTING_FAILURE_ANALYSIS_REPORT.md | 기존 실패 분석 |

## 5축 채점

| 파일 | 주제 |
|---|---|
| 20261012_DOC_5AXIS_AUDIT_REPORT.md | 5축 문서 감사 |
| 20261013_5AXIS_FINAL_REPORT.md | 5축 최종 리포트 (full scan 흡수) |
| 20261014_5AXIS_RESCORE_REPORT.md | 5축 재채점 (reeval 흡수) |
| 20261023_5AXIS_PHASE_V_REPORT.md | **5축 2차 감사 (정본)** — kill_tree P0·무음 pass 종결·인형극 전수조사 |

## 기타

| 파일 | 주제 |
|---|---|
| 20261002_AUDIT2_RENAME_PLAN.md | 리네임 감사 2차 (1차 흡수) |
| 20261003_LINTER_AUDIT_REPORT.md | 린터 감사 |
| 20261007_REVERSE_PARSING_RECENSUS_REPORT.md | 역파싱 재census (census 흡수) |
| 20261013_SITE_MEDIA_EXTENSIBILITY_REDESIGN_REPORT.md | 사이트 미디어 확장성 재설계 |
| 20261014_DOWNLOADER_HISTORY_RESEARCH.md | 다운로더 히스토리 리서치 |

## 이관됨 (tasks/archive/reports/)

| 파일 | 사유 |
|---|---|
| 20260913_LEGACY_AUDIT_REPORT.md | pre-v4.0.0 베이스라인 감사. v4.0.0 개편으로 supersede |
| 20260926_TEST_AUDIT_REPORT.md | pre-v4.0.0 테스트 감사. v4.0.0 개편으로 supersede |
| 20261002-AUDIT_RENAME_PLAN.md | 2차 리네임 감사로 supersede |
| 20261006_LOG_EMISSION_POINT_CENSUS.md | V2로 supersede |
| 20261006_REVERSE_PARSING_CENSUS.md | 재census로 supersede |
| 20261012_5AXIS_FULL_SCAN_REPORT.md | 최종으로 supersede |
| 20261013_5AXIS_REEVAL_REPORT.md | 재채점으로 supersede |

## 방향 문서 (tasks/directions/)

| 파일 | 주제 |
|---|---|
| DIR-20261002-ARCH-01.md | 아키텍처 방향 |
| DIR-20261003-REBRAND-01.md | 리브랜드 방향 |