# 20261026 기술부채 전수 감사 — SOLID · 인형극 · 역사

> **상태**: 진단 완료. 코드 수정 없음.
> **범위**: `minint/` 154파일 44,852줄 · `tests/` 240파일 50,534줄 · `scripts/` 8파일 3,002줄
> **기준**: SOLID · YAGNI · 삭제 우선. 코드는 증거가 아니라 피고다.
> **검증**: 5개 병렬 조사 → 핵심 주장 전건 `grep`/AST/git 재확인. 조사관 오판 3건은 §12에 기록.

---

## 0. 판정 요약

1. **프로덕션 코드 29,055줄 중 약 2,650줄(9.1%)이 동작 변화 0으로 삭제 가능하다.** 그중 1,396줄은 모듈 단위 사문(死文)이다.
2. **테스트 34,221줄 중 약 1,890줄이 회귀 신호 0으로 삭제 가능하다.** 별도로 `scripts/heal_matrix.py` 1,671줄은 정책상 유보되어 있다(§5.8).
3. **가장 큰 구조 부채는 코드가 아니라 지표다.** God-file 분할이 "줄 수"를 낮추기 위해 수행됐고, 그 대가로 39개 위임 메서드와 23개 지연 초기화 블록이 생겼다. 파일은 작아졌고 복잡도는 그대로다.
4. **부채가 만든 결함이 3건 있다** (§3) — 드래그앤드롭 TXT 미동작(가시), 라이브 워치독 미발화(기능), yt-dlp 설치/탐색 경로 분열(잠재).
5. **2,512개 테스트가 사용자가 보는 픽셀을 단 한 번도 단언하지 않는다.** `RowDelegate.paint`가 아무것도 안 그려도 스위트는 전부 초록이다.

---

## 1. 측정 기준선

| 지표 | 값 | 비고 |
|---|---:|---|
| 프로덕션 총 줄 | 44,852 | code 29,055 (64%) · docstring 5,708 · 주석 4,351 · 공백 5,738 |
| 테스트 총 줄 | 50,534 | code 34,221 (68%) · docstring 5,630 · 주석 1,069 |
| 스크립트 | 3,002 | 8파일 |
| 테스트 수 | 2,489 passed / 23 skipped | 2026-10-26 기준 |
| `# noqa: BLE001` | 886 | 맹목 예외 억제 |
| `# noqa: S110` | 454 | try-except-pass 억제 |
| `except Exception` | 852 | 그중 `pass` 491 |
| `getattr(` | 853 | duck-typing |
| `hasattr(` | 103 | |
| 클래스 | 162 | Protocol 1개, ABC 0개 |
| 최대 파일 | 987줄 | `control/analyze_coordinator.py` |

**해석**: 예외 억제는 이 저장소의 지배적 문법이다. `except Exception: pass` 491개는 "오류 정책이 없다"는 뜻이지 "방어적 코드"라는 뜻이 아니다. 경계(네트워크·Qt 슬롯)에서의 억제는 정당하지만, 상태 기계 내부의 억제는 버그 마스크다.

---

## 2. 메타 발견 — 지표가 게임되었다

### 2.1 God-file 분할은 응집도가 아니라 줄 수를 줄였다

`4dadcc67` (2026-10-24) 커밋 메시지:

> `main_window.py 2,324 → 926줄 — 응집 믹신 6개로 순수 이동`
> **"계약면이므로 삭제가 아니라 이동이다(호출부 84곳 무접촉)."**

결과:

| 산출물 | 줄 | 실제 내용 |
|---|---:|---|
| `pick_delegates.py` | 181 | **47개 메서드 중 39개가 `return self._pick_ctrl.x(...)` 단일 행** |
| `main_window.py` 잔여 | 923 | 위임 230줄 + 24곳의 지연 초기화 블록 |
| 믹신 6개 (`window_lifecycle` 435 · `card_view` 368 · `log_windows` 202 · `key_routing` 170 · `pick_delegates` 181 · `input_surface` 144) | 1,500 | 대부분 포워더 |

**이건 분할이 아니라 이름 바꾸기다.** `quality_metrics.py`의 `max_module_lines`는 파일당 줄 수만 본다. 그래서 2,324줄짜리 God object가 923줄짜리 God object + 1,500줄짜리 위임 껍데기 6개가 됐다. 5축 Readability 100점은 이 방식으로 획득됐다.

**교훈**: 래칫 지표는 `max_module_lines`(파일)가 아니라 `max_class_methods`(클래스)와 `forwarder_ratio`(위임 비율)를 재야 한다. 지금 지표는 "파일 쪼개기"를 보상한다.

### 2.2 "100점"은 자기 채점이었다

`tasks/[v4.0.0][22]five_axis_100_plan.md`가 스스로 인정한다:

> "이 표는 판정이다. 다섯 축은 사람이 매긴 점수라 '왜 100인가'를 코드로 반증할 수 없다."

실측은 다르다. §3의 사용자 결함 3건은 5축 100점 달성 이후에도 존재한다.

### 2.3 2026-10-08 감사는 130건을 찾았고, 절반은 아직 그 자리에 있다

`tasks/reports/20261008_OVERENGINEERING_AUDIT_REPORT.md`가 이미 지목한 항목 중 현재도 잔존:

| 2026-10-08 항목 | 현재 상태 |
|---|---|
| W-3 `scripts/qt_pilot_server.py` | **존재** (130줄, 런타임 미검증) |
| W-10 `updater.cli_raw` | **존재** (102줄, 호출자 0) |
| W-12 `_emit_via_log` / `_format_speed` | **존재** (executor.py) |
| `mirrors/` 310k줄 | 해결됨 (gitignore, 미추적) |
| httpx/dotenv/fastmcp/mcp | 해결됨 (pyproject에서 제거) |

**패턴**: 감사 보고서는 쓰였고, 항목은 실행되지 않았고, 다음 감사가 같은 것을 다시 찾는다. 이 리포트가 네 번째가 되지 않으려면 §10의 순서를 지켜야 한다.

---

## 3. P0 — 부채가 만든 실제 결함

정확성 버그는 범위 밖이지만, **부채의 직접 결과**인 것만 기록한다.

### 3.1 TXT 드래그앤드롭이 동작하지 않는다 (사용자 가시)

`main_window.py:438-439`:

```python
self.action_bar.load_txt_requested.connect(self.pick_txt)   # Signal(str)
self.action_bar.txt_requested.connect(self.pick_txt)        # Signal()
```

`load_txt_requested`는 경로를 실어 보내지만(`action_bar.py:231`), 슬롯 `pick_txt(self)`는 인자를 받지 않아 PySide가 경로를 버린다. 결과: **TXT를 드롭하면 파일을 읽지 않고 파일 선택 다이얼로그가 열린다.**

정답 슬롯 `pick_txt_from_path(path)`(`input_surface.py:99`)는 존재하지만, 그것을 호출하는 `_on_url_drop`(`input_surface.py:86-97`)이 죽어 있어서 도달 불가다.

- 테스트: `grep load_txt_requested tests/` → **0건**. 배선이 전혀 고정되지 않았다.
- 역사: `action_bar.py:231`의 emit은 살아 있고, 슬롯은 `4dadcc67`의 이동 과정에서 인자 계약이 끊겼다.

### 3.2 라이브 녹화 워치독이 영원히 발화하지 않는다

`live_recorder_handler.py:760-761`:

```python
_try_watchdog_heartbeat(ctx, last_watchdog_heartbeat)
last_watchdog_heartbeat = time.monotonic()   # ← 무조건 리셋
```

`_try_watchdog_heartbeat`는 `now - last < 5.0`이면 반환하고, 호출부는 **호출 직후 무조건 리셋**한다. 유휴 루프 간격은 `_SELECTOR_TIMEOUT = 0.05`(50ms)이므로 조건이 항상 참이다. **하트비트는 0회 발화한다.**

부채의 형태: `_WATCHDOG_HEARTBEAT_INTERVAL`이 `live_recorder_handler.py:49`와 `target_downloader/error.py:50`에 **두 번 정의**되어 있고, 호출 계약(값 전달 vs 참조)이 어긋났다.

### 3.3 TaskManager가 20번 방송하고 아무도 듣지 않는다

| 시그널 | emit | connect |
|---|---:|---:|
| `task_added` | 1 | 0 |
| `task_removed` | 2 | 0 |
| `task_state_changed` | 20 | **0** |
| `task_progress` | 1 | 0 |
| `task_finished` | 1 | 0 |
| `all_tasks_finished` | 1 | 0 |
| `analysis_adopted` | 1 | 1 ✅ |

카드 갱신은 `TaskCardEvent` 버스(`emit_card`)로 이사했고, 구 시그널 6개는 남았다. `task_state_changed` 20개 emit은 매 상태 전이마다 Qt 시그널 디스패치 비용을 쓰고 아무 효과가 없다.

### 3.4 잠재 결함 — yt-dlp 설치 위치와 탐색 위치가 다르다

- `_bin_dir()` → `writable_base()/bin` (`binary.py:42-51`)
- `yt_dlp_path()` → `MIRROR_REGISTRY["ytdlp"].install_rel_path` = `writable_base()/yt-dlp` (`binary.py:134-162`)

설치기(`ensure_yt_dlp`)는 현재 호출자 0이라 잠복 중이다. 부활시키면 즉시 "설치했는데 없다"가 된다. ADR-016(in-process import) 이후 폐기된 경로가 남은 것.

### 3.5 성능 — `_role_color`가 span마다 33엔트리 dict를 재생성

`log_render.py:209-241`: `_ROLE_COLORS`가 **함수 본문 안**에 있다. 호출 경로는 `entry_to_rows` → `_line_segments` → `_spans_to_segments` → `_role_color`이고, 카드 갱신 틱마다 반복된다. 모듈 스코프로 올리면 사라진다. (D-2 실측 tick 0.75ms에는 영향이 작지만, 낭비는 낭비다.)

### 3.6 유령 export

`infra/ytdlp/__init__.py:24`의 `__all__`에 `"ProbeResult"`가 있으나 import 문에 없다. `from minint.infra.ytdlp import ProbeResult` → **ImportError**.

---

## 4. 삭제 확정 — 프로덕션 (검증 완료)

각 항목은 `grep`으로 프로덕션 호출자 0을 확인했다. 테스트만 참조하는 것은 "테스트가 떠받치는 사문"으로 분류했다.

### 4.1 모듈 단위 사문 — 1,486줄

| # | 파일 | 줄 | 증거 | 대체 |
|---|---|---:|---|---|
| 1 | `ui/tui_grid.py` 전체 | 384 | 참조 0. `68f7b1fe`에서 마지막 소비자 삭제 후 모듈 잔존. `mirrors/` 목록에도 등재 | `log_row_view._paint_grid`가 동일 기능 수행 |
| 2 | `ui/card_rows.py` 전체 | 142 | 파일 헤더가 직접 `"Y-2b, 미배선"`. 프로덕션 import 0 | `task_card_text.render_task_card` |
| 3 | `ui/log_render.py:45-182` (`LogRenderMixin`/`_VerbatimMark`/`_MediaRef`) | 138 | 클래스 정의 1회, 서브클래스 0 | `log_rows.entry_to_rows`가 분기 순서를 이미 복제 |
| 4 | `infra/provisioning/channel_transition.py` 전체 | 92 | `record_stable_channel` 호출자 0. `decide_stable_transition`은 그 함수에서만 호출 | 없음 |
| 5 | `media/fetch.py` 전체 | 80 | 프로덕션 0. `tests/test_m5_extensibility.py`만 사용 | 없음 |
| 6 | `ui/components/format_picker_overlay.py:253-406` 기하 모델 | 161 | `hit_test`/`compute_section_specs`/`get_row_rect` 호출자는 테스트뿐. `hit_test`는 자기 내부에서만 `get_row_rect` 호출 | Qt `indexAt` + `col_at_px` |
| 7 | `infra/ytdlp/binary.py:29-133, 223-311` 설치기 | ~190 | `ensure_yt_dlp` 호출자 0. `upgrade_yt_dlp`는 재수출만 | ADR-016 in-process import |
| 8 | `infra/updater.py:724-821, 841-844` CLI 프로브 | ~102 | `cli_raw` 호출자 0 (2026-10-08 W-10 재확인) | 없음 |
| 9 | `sites/youtube_vod.py:345-382` `_already_have_final` | 38 | 호출자 0 | 없음 |
| 10 | `ui/row_interact.py:106-156` 5함수 | 37 | `col_at`/`hit_zone`/`card_action_at`/`l4_row_of`/`char_width_of` 프로덕션 0 | `col_at_px`/`hit_zone_at` |
| 11 | `sites/protocol.py:14-20` `classify` | 18 | 4개 구현 전부 `return ""`, 호출자 0 | `classifier_service` |
| 12 | `pipeline/target_downloader/naming.py:52-65` | 14 | 본문이 `return name` (no-op), 호출자 0 | 없음 |

**소계: 1,396줄**

### 4.2 쓰기 전용 영속화 — 121줄

`core/media_library.py` 111줄 + `workers/downloader.py:34-79,419` 호출부 ~10줄.

- 매 다운로드 성공 시 `library.json`을 원자적으로 쓴다.
- **읽는 프로덕션 코드가 0이다.** `load_library`의 유일 호출자는 `add_record`(읽고-수정-쓰기)와 테스트.
- 독스트링이 소비자로 지목한 `MediaExplorerWindow`는 저장소에 존재한 적이 없다.
- 역사: 2026-10-08 감사는 `get_record_by_path/get_record_by_id`만 삭제하고 `add_record`는 유지했다. 그 판단이 틀렸다 — 소비자 창이 없으니 쓰기 전체가 추측성이다.
- 동반 수정: `scripts/sync_mirrors.py:77,98` 허용목록.

### 4.3 죽은 상태·배선 — ~190줄

| # | 위치 | 줄 | 증거 |
|---|---|---:|---|
| 1 | `control/task_manager.py:48-53` 시그널 6개 + emit 26곳 | ~25 | §3.3 |
| 2 | `control/gate_state.py:35-59,70-73` watchdog 절반 | ~28 | `start_gate`/`stop_gate`/`on_pot_work_tick`/`gate_active` 호출자 0 |
| 3 | `ui/task_card_console.py:151-160` `refresh_batch_for` | 10 | 호출자 0, `baa1d272`에서 죽은 채로 태어남 |
| 4 | `ui/pick_controller.py:451-474` `_refresh_batch_live` | 24 | 호출자 0 (`f2574b82`에서 마지막 호출자 유실) |
| 5 | `ui/theme.py:99,195,214,341` shadowed QSS | ~30 | 같은 파일에서 213/347/353/360이 재바인딩 → 도달 불가 |
| 6 | `ui/log_console.py:14-34` 재수출 shim | 21 | 7개 심볼 중 5개가 `noqa: F401 — 상동`, 모듈 본문 사용 0 |
| 7 | `ui/task_card_text.py:90,133,538` `render_buttons`/`hit_button`/`_spec_codecs` | 17 | 프로덕션 0 |
| 8 | `ui/components/action_bar.py:73-75,187-197` 죽은 타이머·QSS 속성 | ~16 | `_analyze_timer`는 `stop()`만, `validationColor/Width`는 읽는 곳 0 |
| 9 | `ui/dialogs/custom_combo.py:228-229` `_const` | ~12 | 7개 호출부가 클래스 상수값을 기본값으로 중복 |
| 10 | `ui/log_mirror.py:256-259` 도달 불가 블록 | 4 | `buf is None`은 236에서 이미 반환 |
| 11 | `ui/main_window.py:664-691` `_ensure_gate_state` 마이그레이션 본문 | ~20 | 조기 반환 이후는 테스트 대역 전용 (메서드 자체는 라이브) |
| 12 | `ui/window_lifecycle.py:232-245` `_zombie_workers` | 14 | 쓰는 곳 0 — 루프가 영원히 `[]`를 순회 |
| 13 | `ui/input_surface.py:86-97` `_on_url_drop` | 12 | `action_bar.py:223`의 라이브 경로와 중복 |
| 14 | `ui/main_window.py:641-645, 560-567` 테스트 전용 shim | ~14 | 프로덕션 호출자 0 |

### 4.4 추상화 껍데기 — ~295줄

| # | 위치 | 줄 | 증거 |
|---|---|---:|---|
| 1 | `infra/provisioning/__init__.py` + `infra/ytdlp/__init__.py` | ~99 | 프로덕션은 리프 모듈만 import. `resolve_all_sync` 호출자 0, `ProbeResult` 유령 export |
| 2 | `infra/provisioning/executor.py` 위임/포맷 래퍼 | ~90 | `_SCOPE_MAP` 5키 표는 폴백이 이미 처리, `_settle_download` 단일 호출 래퍼 |
| 3 | `pipeline/classifier_service.py` 3상태 필드 | ~55 | `has_video`/`has_audio` 리더 0, `CookiePolicyContext` 리더 0, `classify_entry_kind` 호출자 0 |
| 4 | `core/__init__.py` 재수출 | 23 | `from minint.core import <CONST>` 소비자 0 |
| 5 | `pipeline/target_downloader/__init__.py` export 4개 | 15 | 전부 소비자 0, `_WATCHDOG_HEARTBEAT_INTERVAL`은 두 번째 진실 |
| 6 | `ui/dialogs/deps_provisioning.py` 중복 스켈레톤 | ~35 | `notice.py:45-89`와 동일 위젯·동일 QSS·동일 버튼 배선 |

### 4.5 프로덕션 삭제 합계

| 묶음 | 줄 |
|---|---:|
| 모듈 단위 사문 | 1,396 |
| 쓰기 전용 영속화 | 121 |
| 죽은 상태·배선 | ~190 |
| 추상화 껍데기 | ~295 |
| **소계** | **~2,000** |

중복 로직 축소(§6)까지 포함하면 **~2,650줄 (코드의 9.1%)**.

---

## 5. 삭제 확정 — 테스트·스크립트

### 5.1 죽은 코드를 떠받치는 테스트 — 420줄

| 파일 | 줄 | 고정 대상 |
|---|---:|---|
| `tests/test_card_rows.py` | 92 | `card_rows.py` (사문) |
| `tests/test_row_interact.py` | 75 | `row_interact` 5함수 (사문) |
| `tests/test_channel_transition.py` | 91 | `channel_transition.py` (사문) |
| `tests/test_format_picker_pixel_render.py::TestGeometryModel` | 113 | `hit_test` 등 (사문) |
| `tests/test_m5_extensibility.py` M5b | ~50 | `media/fetch.py` (사문) |

**증거**: `tests/test_card_rows.py:20`은 자기 자신과 비교한다.

```python
assert [r.component_id for r in rows] == [
    rows[0].component_id.replace("#l1", "#l1"),   # ← no-op
```

### 5.2 이미 스킵된 테스트 — 287줄 / 21개

`test_config_state_paths.py:152-373` (3클래스), `test_manifest_history.py:238-308`. 사유는 전부 "v4.0.0에서 제거됨". 스킵된 테스트는 실패할 수 없으므로 신호가 0이다.

### 5.3 중복·근접 중복 — ~134줄

- `test_coordinator.py:24,52,58` — AST 정규화 본문이 동일. 2개 삭제.
- `test_v38_contracts.py:109,578` — 바이트 동일 함수. 1개 삭제.
- `test_content_type.py:552` — 536의 진부분집합.
- `test_task_separator.py:797,826,844` — 동일 문자열 단언 3개 → 파라미터화.
- `test_dependency_verdict_ssot.py:58,66` — 189/198이 더 강한 단언.

### 5.4 픽스처 복제 — ~140줄

- `qapp` 픽스처가 `conftest.py:83`에 있는데 **11개 파일에서 재정의**.
- `win` 픽스처가 **9개 파일에서 바이트 동일**(14-16줄). 이미 드리프트 발생(`test_batch_expand.py`만 내부 import).
- `_sample_formats()`가 3곳, 동일 미디어 dict가 6개 파일.

### 5.5 소스 텍스트 grep 계약 — ~120줄

`test_v38_contracts.py` 51개 중 20개가 소스 문자열 검사:

```python
assert "shutil.which(" not in _read("minint/infra/node_provider_service.py")
assert "_emit_format_logs" not in code
assert "is_continuation=True" in code
```

`"is_continuation=True"`가 **다른 함수에** 추가돼도 통과한다. 같은 파일의 `test_continuation_header_is_all_blank_5`가 이미 행위로 검증한다. 가드레일 §104("금지 사항은 주석이 아닌 테스트로")의 취지에 정면으로 어긋난다 — 문자열 검사는 테스트가 아니라 주석이다.

### 5.6 `test_ytdlp_binary_only.py` — 1,821줄 → ~1,100줄

- docstring 630줄 (34%), 단언 114개 → **단언당 5.5줄의 서사**.
- 동일 속성("4개 의존성은 하나의 경로")을 **5개 클래스 472줄**로 반복.
- 739줄 떨어진 두 함수가 같은 단언:
  - `:206` `test_registry_is_the_single_source_of_truth`
  - `:951` `test_four_dependencies_all_have_registry_entries`
- `importlib.reload(resolver)`를 `try/finally`로 3회 — 상수에 `sys.platform` 분기가 없음을 증명하려고 모듈을 재로드. 바로 위 `:224`의 `assert rel == "yt-dlp"`가 이미 끝낸 일.

### 5.7 테스트 삭제 합계

| 묶음 | 줄 |
|---|---:|
| 죽은 코드 테스트 | 420 |
| 스킵된 테스트 | 287 |
| 중복 테스트 | 134 |
| 픽스처 복제 | 140 |
| 소스 grep | 120 |
| ytdlp 축소 | ~700 |
| 인형극 fake 교체 | ~90 |
| **소계** | **~1,890** |

### 5.8 `scripts/` — 정책 유보 항목

`heal_matrix.py` 1,671줄은 `tasks/todo.md`가 **"제외·유보 (재론 금지)"**로 못 박았다. 사유: "단일 목적 E2E 드라이버, 정책 범위 `minint/` 한정".

그러나 증거는 반대다:

- CI(`.github/workflows/test.yml`)에서 실행되지 않는다.
- 테스트에서 참조되지 않는다.
- 문서에서 "실제로 돌려 확인했다"는 과거형 증거로만 등장한다(`docs/decisions/archive/020...`).
- 파일 자체가 과거 구조 결함 이력을 갖고 있다(`linter_debt_recovery_plan.md:93` — `probe_spawn_race()`가 `run_case()` 중간에 삽입되어 판정 54줄 고아화, F821 44건).

**이 유보는 재검토 대상이다.** "정책 범위 밖"은 "검증되지 않아도 된다"는 뜻이 아니다. 1,671줄은 프로덕션 코드의 5.8%다.

`qt_pilot_server.py` 130줄도 같은 처지다 — `fastmcp`는 dev 그룹에만 있고, 유일한 테스트는 소스 문자열 grep이다.

---

## 6. SOLID 위반 — 구조

### 6.1 DIP 위반 — 코디네이터가 `MainWindow`의 사설 속성에 직접 의존

실측:

- `control/`이 `MainWindow`의 **사설 속성 59개를 읽고, 22개를 직접 쓴다** (총 200회).
- 상위 5: `_platform_of_url`(14), `_pot_manager`(10), `_ensure_gate_state`(6), `_retire_qthread`(5), `_dependency_orchestrator`(5).
- 쓰기 상위: `_pending_download`(5), `_last_dl_aborted`(5), `_last_dl_failed`(5), `_stale_updates`(4).

**고수준 정책(코디네이터)이 저수준 세부(MainWindow 필드)에 의존한다.** 이것이 §6.2의 모든 복제의 뿌리다 — 코디네이터들이 서로의 존재를 모른 채 같은 필드를 같은 순서로 긁는다.

### 6.2 LSP 위반 — 테스트 대역이 치환 가능하지 않아 프로덕션에 보정 코드가 있다

- `analyze_coord`는 `main_window.py:155`에서 **무조건** 생성된다.
- 그런데 23곳에서 `getattr(self, "analyze_coord", None)` 후 없으면 재생성한다.
- `getattr(..., "console", ...)` 27회, `getattr(..., "base_anim_url", ...)` 21회, `getattr(..., "_format_picker_controller", ...)` 19회, `hasattr(win, "task_manager")` 47회.

**원인**: `tests/`의 81개 파일이 `SimpleNamespace` 대역을 쓴다. 대역이 실제 `MainWindow`를 대체하지 못하므로(LSP 위반), 프로덕션이 모든 속성을 "없을 수도 있는 것"으로 취급한다.

가장 노골적인 사례 — `pick_controller.py:737-744`가 `getattr(self.win, "_pick_first_url")`로 **자기 자신의 메서드**를 찾고, 없으면 그 본문을 재구현한다. 3줄 위에 같은 클래스의 메서드가 있다.

### 6.3 SRP 위반 — `MainWindow`는 150개 메서드의 파사드

- `main_window.py` 923줄 + 믹신 6개 1,500줄 = **2,423줄, 154개 메서드**.
- 그중 **58개가 순수 포워더**(단일 `return`/호출).
- `__init__` 193줄이 조립 루트 — 이건 한 책임이므로 유지.
- `setup_ui` 147줄 — 뷰 조립, 분리 가능.
- 나머지 ~230줄은 포워더 + 죽은 회로를 설명하는 40줄 주석 블록.

### 6.4 OCP 위반 — 새 카드 종류를 추가하려면 6곳을 고쳐야 한다

`concise_render.py`에 동일한 카드 갱신 블록이 **6번** 복제되어 있다(`:88-105, 125-142, 167-184, 244-268, 285-305, 310-320`). 변수 접두사만 `_sk_`, `_dn_` 등으로 다르다. 하나의 `_refresh_owner_card(win, tid, task)`로 접으면 ~100줄 → ~20줄.

같은 병의 다른 발현:

| 위치 | 복제 횟수 | 절감 |
|---|---:|---:|
| `download_coordinator.py:279-346` vs `395-445` (abort/pause ctx) | 2 | ~35 |
| `controller.py:227-272` `_emit_bus_*` 6형제 | 6 | ~35 |
| `card_view.py:38-51, 88-108, 142-161` (카드/배치 디스패치) | 3 | ~36 |
| `entry_flow.py:260-283, 511-527, 638-658` (배치 해석) | 3 | ~40 |
| `window_lifecycle.py:218-227, 232-245, 256-270` (1.5s 대기) | 3 | ~24 |
| `card_action_coordinator.py:288-313` vs `316-343` (start/start_retry) | 2 | ~12 |
| `card_action_coordinator.py:498-508` vs `736-744` (save) | 2 | ~9 |

**소계 ~190줄**, 그리고 6곳을 동기화해야 하는 유지비.

### 6.5 ISP 위반 — 코디네이터가 `win` 전체를 받는다

`AnalyzeCoordinator(self)`, `DownloadCoordinator(self)` — 필요한 것은 5-10개 필드인데 2,246줄짜리 객체를 통째로 받는다. `StartupCoordinator`는 `win`을 10개 메서드의 첫 인자로 받고, `MainWindow`에 9개 원라이너 래퍼가 있다. **소유권 모델 2개가 공존**한다.

### 6.6 지표 게임 — §2.1

`max_module_lines` 래칫이 987인데, 이는 "가장 큰 파일"이 987줄이라는 뜻일 뿐 "가장 큰 클래스"가 아니다. `MainWindow`는 2,246줄이다.

---

## 7. 인형극 판정 — 정직한 결론

**"대부분 인형극"은 아니다.** 실측:

| 지표 | 값 | 해석 |
|---|---:|---|
| `.called`/`call_count` 단언 | 52 / 2,512 | 2% — mock 자기 단언은 드물다 |
| 사설 속성 단언 | 375 | 구현 결합 |
| `SimpleNamespace` 사용 파일 | 81 | 대역 남용 |
| `patch(` | 92 | |
| `pytest.mark.skip` | 14 | |
| `text_lines()` 테스트 참조 | 102 | 모델 투영만 검증 |
| `rows()` 테스트 참조 | 67 | 〃 |
| 픽셀 단언 | **0** | |

**진짜 문제는 인형극이 아니라 "투영만 검증"이다.**

`ConciseLogConsole.text_lines()`와 `rows()`는 프로덕션 호출자가 **0**이다(테스트 102/67회). 즉 콘솔 스위트 9,860줄이 사용자가 보는 것과 다른 면을 검증한다.

구체적 증거:

1. `test_log_row_view.py:66-79` — `QImage`에 paint하고 `sizeHint().height()`만 단언. 이미지는 검사하지 않는다.
2. `test_reverse_parsing_tail.py:111,132` — 테스트가 `cb.show_platform_tags = True`로 설정하고, 21줄 뒤에 `assert cb.show_platform_tags is True`. `paint()`가 `pass`여도 통과.
3. `test_format_picker_pixel_render.py:573-577`:
   ```python
   assert hit_test(*args) == hit_test(*args)
   ```
   결정성만 검증하는데, 대상은 20줄 산술 함수이고 **프로덕션 호출자도 0**이다.

**가장 가치 있는 누락 테스트 1개** (~10줄): 알려진 `Row`를 `QImage`에 paint하고 첫 span의 x 좌표에 배경이 아닌 잉크가 있는지 단언. 지금은 `RowDelegate.paint`가 아무것도 안 그려도 2,489개가 초록이다.

**단, 375개 사설 속성 단언 전부가 나쁜 것은 아니다.** `_ready_emitted` 같은 게이트 불변식은 공개 API가 없으므로 사설 단언이 유일한 방법이다. 문제는 **행위가 있는데도 사설을 보는** 경우다.

---

## 8. 주석 부채 — 프로덕션의 22%가 산문

| 구분 | 줄 | 비중 |
|---|---:|---:|
| code | 29,055 | 64% |
| docstring | 5,708 | 13% |
| 주석 | 4,351 | 10% |
| 공백 | 5,738 | 13% |

주석 자체는 죄가 아니다. 문제는 **비율이 뒤집힌 파일**이다:

| 파일 | 산문 | 코드 | 비율 |
|---|---:|---:|---:|
| `infra/updater.py` | 365 | 430 | 46% |
| `infra/provisioning/manifest.py` | 309 | 304 | **50%** |
| `infra/provisioning/executor.py` | 282 | 502 | 36% |
| `control/startup_coordinator.py` | 279 | 453 | 38% |
| `pipeline/classifier_service.py` | 182 | 258 | 41% |

이 산문의 대부분은 "2026-09-XX에 이런 버그가 있었다"는 **사후 서사**다. 가치가 없지는 않지만, 코드 옆에 두면 (a) 낡고, (b) 코드를 읽는 비용을 두 배로 만들고, (c) §8.1처럼 **거짓말이 된다**.

### 8.1 낡은 주석이 실제로 거짓말을 한다

| 위치 | 주석 | 현실 |
|---|---|---|
| `log_row_view.py:1`, `row_interact.py:1` | `"미배선"` | 이미 배선됨 |
| `log_row_view.py:271` | `"핸들러 계약은 GridTextEdit과 동일"` | `GridTextEdit`은 `68f7b1fe`에서 삭제 |
| `main_window.py:868` | `"Qt Signal 직결용으로 남아 있으며"` | 연결이 사라짐 |
| `infra/archiver.py:9-15` | 안전 추출을 "옛 불안전 지점"으로 지목 | 이미 이 모듈로 위임됨 |
| `ytdlp/__init__.py:24` | `"ProbeResult"` export | import에 없음 |

**권고**: 사후 서사는 `docs/decisions/` ADR로 옮기고, 코드에는 "왜" 한 줄만 남긴다. 이건 삭제가 아니라 이전이다 — 정보를 버리지 않고 위치를 바꾸는 것.

---

## 9. 역사 — 왜 이렇게 됐나

### 9.1 렌더 경로가 두 번 교체됐고, 매번 전신의 껍데기가 남았다

| 세대 | 커밋 | 잔존물 |
|---|---|---|
| QTextDocument | ~2026-09 | `tui_grid.py` 384줄, `LogRenderMixin` 138줄, `log_console` 재수출 shim |
| QListView (Y-2) | `1f456b19` | `card_rows.py` 142줄 ("미배선"), `row_interact` 5함수 |
| D-2 (행 단일 진실) | `1c4211f2` | `LogStore`/`LogJournal` (2026-10-26 삭제 완료) |

**패턴**: 대체재를 만들고, 원본을 지우지 않는다. `log_row_view.py:184`가 스스로 증언한다 — *"compute_column_x 동치"*. 대체재를 원본의 복사로 작성하고 원본은 남겼다.

### 9.2 Y-5는 목표("4096 링 삭제")를 달성하지 못하고 저널만 추가했다

`591f2be4`는 "sqlite overflow journal behind model window"를 넣었지만, 콘솔은 `LogStore.append_entry`를 쓴 적이 없어 `_trim()`이 한 번도 실행되지 않았다. 저널은 lazy connect라 파일조차 생성되지 않았다. 2026-10-26 삭제.

### 9.3 2026-10-08 감사의 미실행 항목이 2026-10-26에도 그대로

§2.3 참조. 감사 보고서가 실행 계획 없이 발행되면 문서 부채가 된다.

---

## 10. 실행 순서 — 위험 낮은 순

### 배치 0 — 사용자 결함 (먼저, 코드 삭제 아님)

1. §3.1 TXT 드롭 배선 수정 + 회귀 테스트 1개
2. §3.2 하트비트 반환값 사용 + 상수 단일화
3. §3.6 유령 export 제거

**이유**: 삭제보다 먼저 고쳐야 한다. 결함이 있는 상태에서 대규모 삭제를 하면 원인 귀속이 불가능해진다.

### 배치 1 — 모듈 단위 사문 (무위험, ~1,400줄)

`tui_grid` → `card_rows` → `LogRenderMixin` → `channel_transition` → `media/fetch` → `row_interact` 5함수 → `format_picker` 기하 → `ytdlp` 설치기 → `updater.cli_raw` → `_already_have_final` → `naming.resolve_folder_collision` → `sites/protocol.classify`

각 항목은 "프로덕션 호출자 0"이 검증됐다. 테스트는 함께 삭제.

### 배치 2 — 쓰기 전용·죽은 배선 (~310줄)

`media_library` + 쓰기 호출부 → TaskManager 시그널 6개 → gate watchdog 절반 → `refresh_batch_for`/`_refresh_batch_live` → theme shadow → `log_console` shim.

### 배치 3 — 중복 축소 (~465줄)

`concise_render` 6× → `analyze_coord` 23× lazy → `card_view` 3× → `entry_flow` 3× → `download_coordinator` ctx → `controller._emit_bus_*` → `window_lifecycle` 3×.

**주의**: 이 배치는 행위 변경 위험이 가장 크다. 각 항목마다 기존 테스트가 통과하는지 확인하고, 통과하지 않으면 그 차이가 곧 숨은 분기다.

### 배치 4 — 테스트 정리 (~1,900줄)

죽은 테스트 → 스킵 → 중복 → 픽스처 통합 → 소스 grep → ytdlp 축소.

### 배치 5 — 지표 교체 (코드 아님)

`quality_baseline.json`에 추가:
- `max_class_methods` (현재 `MainWindow` 150)
- `forwarder_ratio` (단일 `return`/호출만 하는 메서드 비율)
- `test_assertion_density` (단언당 줄 수)
- `prose_ratio` (산문/코드)

**이게 없으면 배치 1-4를 해도 같은 병이 재발한다.** §2.1이 그 증거다.

---

## 11. 삭제 금지 — 검증된 라이브

조사 중 "죽었다"고 의심했으나 **살아 있음이 확인된** 것들. 삭제하면 안 된다.

| 대상 | 판정 근거 |
|---|---|
| `core/media.py` | 20+ importer의 재수출 파사드. 실제로 단일 import 지점 역할 |
| `infra/archiver.py` | `safe_extract_zip/tar`가 유일한 경화 추출 경로. updater가 여기로 위임 |
| `sites/twitch.py` | `sites/registry.py:8` + M5a 확장성 테스트 |
| `infra/payload_manifest.py` | `startup_coordinator.py:547` `verify_deployment`, `integrity_notice` |
| `workers/analyze_formats.py` | `analyzer.py:50`이 5개 헬퍼 import |
| `_platform_of_url` CHZZK 분기 | 의도적 오버라이드 — `chzzk → "CHZ"` 매핑을 뒤집으면 TUI 라벨 전부 변경 |
| `task_card_console._CardLedger` | 카드 존재의 단일 진실. 올바르게 분리됨 |
| `except Exception: pass` 정책 | `aacc604e`가 `53456d03`을 전량 리버트한 결정. 재론하려면 별도 근거 필요 |
| `scripts/sync_mirrors.py`, `quality_metrics.py`, `prof_tickstorm.py` | 각각 테스트/래칫/계측으로 사용 중 |

---

## 12. 반박 — 조사관 주장 중 틀린 것

| 주장 | 실제 | 판정 |
|---|---|---|
| `_ensure_gate_state`는 테스트 전용 shim | **메서드는 라이브** — `startup_coordinator.py:599`, `analysis_aux.py:23,37,51,87,280`이 호출. 테스트 전용은 조기 반환 **이후 본문**뿐 | 부분 정정 |
| `verdict.py`의 ③ DAMAGE 분기 도달 불가 | **도달 가능** — `rec_version`만 있고 `rec_path`가 비고 `expected_path`가 None(오프라인)이면 ①(FIRST_RUN)·②(UPDATE)를 통과해 ③으로 온다 | **기각** |
| `core/media_library.py`는 완전 사문 | **쓰기 전용** — `workers/downloader.py:419`가 매 다운로드마다 호출. 리더가 0인 것이 문제 | 정정 |
| `pick_delegates` 전체 삭제 가능 | 47개 중 13개만 control 호출자 0. 전체 삭제는 `control/` 129개 호출부의 타입 핸들 필요 — 별건 | 과장 |
| `task_state_changed`도 죽은 시그널 | emit 20회, **connect 0회** — 죽은 것은 맞으나 "선언만"이 아니라 "방송만" | 정정(결론 동일) |
| 테스트 대부분이 인형극 | `.called` 단언 52/2,512 = 2%. 인형극보다 **투영 검증**과 **죽은 코드 고정**이 문제 | 과장 |

---

## 13. 최종 수치

| 구분 | 줄 | 비중 |
|---|---:|---:|
| 프로덕션 삭제 확정 | ~2,000 | 코드의 6.9% |
| 프로덕션 중복 축소 | ~650 | 2.2% |
| **프로덕션 합계** | **~2,650** | **9.1%** |
| 테스트 삭제·축소 | ~1,890 | 테스트 코드의 5.5% |
| 정책 유보 재검토 | 1,671 | `heal_matrix.py` |
| **총계** | **~6,211** | |

파일 수: 삭제 5개(`tui_grid`, `card_rows`, `media/fetch`, `channel_transition`, `media_library`), 테스트 5개(`test_card_rows`, `test_row_interact`, `test_channel_transition`, `test_log_store`(완료), `test_log_journal`(완료)).

**기대 효과**: 코드 9% 감소, 테스트 5.5% 감소, 사용자 결함 3건 수정, 지표 게임 차단. 기능 추가는 0 — 이건 순수 회수다.
