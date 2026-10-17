# 로그 발행점 전수조사 — TUI vs F12 (2026-10-06)

> **트리거**: 사용자 실측 — "F12에 TUI 냄새나는 로그가 꽤 보인다. 발행 1회 통일 후 남은 레거시 관행 아니냐"
> **방법**: `raw(`/`log_f12_*`/`emit_*`/`log_func` 전수 grep + 래퍼별 라우팅 확정 후 4영역 병렬 판정 + 의심지 직접 실행 실측
> **기준**: `minint/core/diagnostics/raw_log_handler.py` `_dispatch` (아래 §1)

---

## 0. 한 줄 결론

- **Qt 로그 시그널 잔재 0건** — 단일 발행 파이프라인은 지켜지고 있다.
- **`to_tui=True` 하드코딩 53건** (15 파일) — 레거시 관행의 본체. 절반은 정당(에러·헤더·게이트 강제 표시), 나머지는 자동 판정(`None`)으로 돌려도 되는 후보.
- **TUI 누수 1건 확정**: `live_recorder_handler.py:274` — ffmpeg stderr 펌프가 TUI로 간다 (dispatcher auto 가시).
- **CRASH 6건 확정 (P0, 미수정)**: `raw(EVENT)` 1인자 호출 5곳 + `emit_event(url=)` 1종 — 호출 즉시 `TypeError`. 성공/스킵/실패 라인 + 런타임 heal 브리지가 걸려 있다.
- **주석-코드 불일치 1건**: `pot_coordinator.py:359` ("F12로만" vs component 노출).

---

## 1. 판정 SSOT (직접 실측)

`_dispatch` (`raw_log_handler.py:199-244`):

| 입력 | TUI | F12 |
| :--- | :--- | :--- |
| 명시 `to_tui=True/False` | 명시값 승리 | `not is_progress` |
| `LogEvent` + `to_tui=None` | `audit_only`도 `DEBUG`도 아니면 **보임** | `not is_progress` |
| `str` + `to_tui=None` | 안 보임 (`False` 강제 + `audit_only=True`) | 보임 |
| `log_f12_net/cli` | 안 보임 (내부 강제) | 보임 |

**주의**: `visibility_of()` (is_status/is_progress/is_error/ready/degraded/rebuild)는 dispatcher가 보지 않는다.
생산자 래퍼(`executor`·`planner`·`installer` `_emit`, `_provision_cb`의 `show`)가 명시 bool을 계산할 때만 쓴다.
`committer._emit`은 `to_tui=is_status` 명시. `progress_bar._emit`은 `to_tui=is_status`.
`pot_coordinator._note`는 `to_tui=(mode!="prewarm" or force_tui or is_error or is_progress or component)` 명시.

---

## 2. 전체표

범례 — TUI 칸이 비어 있으면 "해당 없음"(생성자·plumbing·무발행). 별표(\*)는 원안 정정.

### 2.1 `minint/ui` · `minint/control`

| 발행점 | TUI | F12 |
| :--- | :--- | :--- |
| main_window.py:267 기동 헤더 | 보임 | 보임 |
| main_window.py:473 POT 종료 브리지(str+False) | | 보임 |
| main_window.py:482 history 직접 기록 | | 파일만 |
| main_window.py:556/573/591 종료 WARN(False) | | 보임 |
| main_window.py:615 종료 마커(audit_only) | | 보임 |
| main_window.py:835 TXT 로드(audit_only) | | 보임 |
| main_window.py:840/849/986/998/1090 FAIL·RUN (append→True) | 보임 | 보임 |
| main_window.py:893 PATH 변경(audit_only) | | 보임 |
| main_window.py:983 pot-gate RUN(False) | | 보임 |
| main_window.py:1160/1179/2188 ANAL OK(True) | 보임 | 보임 |
| main_window.py:1241 무결성 보고(위임) | 조건부(손상 1줄) | 보임 |
| main_window.py:1301/1314/1322/1342/1730 report_deps (상태 기록, 무발행) | | |
| main_window.py:1328/1417 report_upgrade (실패 분기만 발행) | 조건부(ok=False) | 조건부 |
| main_window.py:1379 DEPS WARN 라벨(True) | 보임 | 보임 |
| main_window.py:1431 DEPS FAIL(False) | | 보임 |
| main_window.py:1535/1561/1579/1667 ANAL·POT FAIL·RUN(True) | 보임 | 보임 |
| main_window.py:1674 err.detail(False) | | 보임 |
| main_window.py:1690 쿠키(audit_only) | | 보임 |
| main_window.py:1721/1961/2002 Invalid URL(True) | 보임 | 보임 |
| main_window.py:1814-1820 append_concise_log 정의(to_tui=True) | 보임(하류 17곳) | 보임 |
| main_window.py:1831 empty buffer (미발행 문자열 생성) | | |
| main_window.py:1925/1978/1988/2013/2047 RUN(True) | 보임 | 보임 |
| main_window.py:2058/2080 ANAL RUN/FAIL(True) | 보임 | 보임 |
| main_window.py:2126 picked(False) | | 보임 |
| main_window.py:2151 ABORT(False) | | 보임 |
| main_window.py:2218 SKIP(True) | 보임 | 보임 |
| dialogs/settings.py:476/496 쿠키(audit_only) | | 보임 |
| dialogs/settings.py:525 설정(audit_only) | | 보임 |
| integrity_notice.py:75/90/105/107/109 (False) | | 보임 |
| integrity_notice.py:102 손상 1줄(True·is_error) | 보임 | 보임 |
| log_console.py / log_mirror.py | | (투영 소비자, 무발행) |
| startup_coordinator.py:170 restoring WARN(True) | 보임 | 보임 |
| startup_coordinator.py:179-188 _emit 정의(True) | 보임(하류) | 보임 |
| startup_coordinator.py:288 update failed(True) | 보임 | 보임 |
| startup_coordinator.py:325 report_ready(True) | 보임 | 보임 |
| startup_coordinator.py:346 POT 토글(FAIL만 True) | 조건부 | 보임 |
| startup_coordinator.py:391 READY 발산(True) | 보임 | 보임 |
| startup_coordinator.py:396 env ready(F12) | | 보임 |
| pot_coordinator.py:96/97 worker crash(False·F12) | | 보임 |
| pot_coordinator.py:138/375/387/413/417/419/422/437/443/459/464 _dbg | | 보임 |
| pot_coordinator.py:265/283/306 repaired(component→True) | 보임 | 보임 |
| pot_coordinator.py:269/289/312/338/396/411/550 에러(is_error→True) | 보임 | 보임 |
| pot_coordinator.py:280/303/333/388 bridge→_note 공식 | 조건부 | 조건부 |
| pot_coordinator.py:359/406 restored (주석 "F12로만"≠코드 보임) | 보임\* | 보임 |
| pot_coordinator.py:420 probing (prewarm ẩn) | 조건부 | 보임 |
| pot_coordinator.py:441/444/464/539 _dbg 브리지 | | 보임 |
| pot_coordinator.py:469 prewarm staging(숨김) | | 보임 |
| pot_coordinator.py:477 provisioner.ensure 혼합 브리지 | 조건부 | 조건부 |
| pot_coordinator.py:519 staged (prewarm 숨김) | | 보임 |
| pot_coordinator.py:536 POT 에러(True) | 보임 | 보임 |
| pot_coordinator.py:542 starting (gate 보임) | 조건부 | 보임 |
| controller/pot_manager/gate_state/startup_state | | (무발행) |

### 2.2 `minint/pipeline` · `minint/workers`

| 발행점 | TUI | F12 |
| :--- | :--- | :--- |
| progress_emitter:119 tick(False+progress) | | |
| progress_emitter:149 다운로드 틱(True+progress) | 보임 | |
| progress_emitter:181 최종 산출물(중간 스트림 제외) | 조건부 | 보임 |
| progress_emitter:215 pp 완료(True) | 보임 | 보임 |
| progress_emitter:241/256 헤더(True) | 보임 | 보임 |
| progress_emitter:264 라이브 통계(True) | 보임 | 보임 |
| finalizer:35 ABORT / :56/:74 건별 FAIL / :108 결론(True) | 보임 | 보임 |
| live_recorder:122 remux 실패(False) | | 보임 |
| live_recorder:142/146/150/349 ABORT·FAIL(True) | 보임 | 보임 |
| live_recorder:160 DONE(True) | 보임 | 보임 |
| live_recorder:172/342 하류 위임 | 조건부 | 보임 |
| live_recorder:187/193 log_func=None (무발행) | | |
| live_recorder:252/281/379 drain 오류(False) | | 보임 |
| live_recorder:274 \*ffmpeg stderr 펌프(auto 가시) | 보임\* | 보임 |
| live_recorder:319 rec 틱(True) | 보임 | 보임 |
| youtube_vod:63 _log(True) | 보임 | 보임 |
| youtube_vod:125 성공 \*\*CRASH(§4) | — | — |
| youtube_vod:152 _provision_log_func 정의(True 하드코딩) | 보임(강제) | 조건부 |
| youtube_vod:199/205 bridge→상기 | 보임(강제) | 조건부 |
| youtube_vod:208/229/234/247/319/323 heal F12 | | 보임 |
| youtube_vod:212/220/235/240/250/255 HEAL 요약(True) | 보임 | 보임 |
| youtube_vod:341/356 하류 위임 | 조건부/보임 | 보임 |
| youtube_vod:370 bot WARN(False) | | 보임 |
| youtube_vod:374 누적만 (무발행) | | |
| chzzk:47 \*\*CRASH(§4) | — | — |
| chzzk:60/80 누적만 (무발행) | | |
| chzzk:65/106/74 (위임·True) | 보임 | 보임 |
| error.py:84 \*\*CRASH(§4) | — | — |
| error.py:68 누적만 (무발행) | | |
| dispatch:46/54/75 · flatten:124 | 상위 따름(46만 보임) | — |
| options:107/108 hook plumbing | 하류 따름 | — |
| workers/updater:66 crash(True) | 보임 | 보임 |
| workers/updater:76 readiness(False) | | 보임 |
| workers/updater:114 첫실행 선언(True) | 보임 | 보임 |
| workers/updater:124 항목 상세(False) | | 보임 |
| workers/updater:151/162 BLOCK·REBUILD 요약(True) | 보임 | 보임 |
| workers/updater:224 READY 단독 금지(False) | | 보임 |
| workers/updater:267/269 pypi str | | 보임 |
| workers/updater:280/318 _provision_cb (visibility 명시) | 조건부 | 조건부 |
| workers/updater:330 bridge plumbing | 하류 따름 | — |
| workers/updater:343/353 str·False | | 보임 |
| workers/updater:361 실패별행(True) | 보임 | 보임 |
| workers/downloader:184/213/256 (True) | 보임 | 보임 |
| workers/downloader:237/242 누적·위임 | —/하류 | — |
| workers/analyzer:108/187/193 (무발행 plumbing) | | |
| workers/analyzer:209 str (None→False) | | 보임 |
| workers/analyzer:287/291/467/487 AnalysisError Qt (버스 아님) | | |

### 2.3 `minint/infra`

| 발행점 | TUI | F12 |
| :--- | :--- | :--- |
| po_client:56/92 (False) | | 보임 |
| cleaner:96 (audit_only) | | 보임 |
| updater:149/345/349/357/429/432/443 F12 | | 보임 |
| updater:192/209/219 str+False | | 보임 |
| updater:605/638/682/690/698/712/804/817/831/849/898/918/933 F12 | | 보임 |
| components_registry:90/581 ProgressBar 릴레이 | 조건부 | 보임 |
| components_registry:563/625/643/668 생성자 (하류 raw 결정) | 조건부 | 조건부 |
| components_registry:562/578/579/600/624/631/665/674 F12·CLI | | 보임 |
| components_registry:757/764 ffmpeg verify CLI | | 보임 |
| node_provider:57/79/86 node verify CLI | | 보임 |
| node_provider:112 F12 | | 보임 |
| node_provider:286-338 log_func str (하류 브리지 종속) | 조건부 | 조건부 |
| node_provider:299 bridge 릴레이 | 조건부 | 조건부 |
| pot_server:171/175/185/276/296/302/314 str (하류 종속) | 조건부 | 조건부 |
| pot_server:238/411/437/651 log_full_func 메타 (하류 종속) | 조건부 | 조건부 |
| pot_server:360/365 펄스 틱 (is_progress) | 보임 | |
| pot_server:384/424 자식 출력 CLI | | 보임 |
| pot_server:536 F12 | | 보임 |
| pot_server:538 ProgressBar 릴레이 | 조건부 | 보임 |
| pot_server:612 펄스 기동 | 보임 | |
| pot_server:636/641 마감 확정 | 조건부 | 조건부 |
| ytdlp/binary:88/94/118/123 F12 | | 보임 |
| ytdlp/binary:96/116/120/125/232/236/253/275/279/283 (하류 종속) | 조건부 | 조건부 |
| ytdlp/binary:202/209/216 verify CLI | | 보임 |
| ytdlp/runner:141/154 CLI · :159/339/379/543/556 F12 | | 보임 |
| ytdlp/inprocess:86/169/173/180/183 F12 | | 보임 |
| ytdlp/logger_bridge:114 (auto 가시) | 보임 | 보임 |
| ytdlp/logger_bridge:138 (True) | 보임 | 보임 |
| executor:114/272/344/360/390/410/809 F12 | | 보임 |
| executor:456/488/597 생성자 (하류 raw 결정) | — | — |
| executor:469/607 초기·하트비트(True+progress) | 보임 | |
| executor:505/515 _emit 본체 (visibility 명시) | 조건부 | 조건부 |
| executor:524 TypeError 폴백 중계 | 조건부 | 조건부 |
| executor:625/689/698/716/767 F12 원문 | | 보임 |
| executor:645 crash F12+traceback | | 보임 |
| executor:650/682/708/737 FAIL 요약 (is_error→보임) | 보임 | 보임 |
| executor:695 extracting (progress) | 보임 | |
| executor:755 verified F12 | | 보임 |
| executor:764 성공 마감 (is_status→보임) | 보임 | 보임 |
| planner:72/78 _emit 본체 (visibility 명시) | 조건부 | 조건부 |
| planner:91/97/106/112/126/141/149/270/368 F12 | | 보임 |
| planner:152/153 str+False / 미러별 근거 | | 보임 |
| planner:413 digest WARN (is_status→보임) | 보임 | 보임 |
| planner:454/510 WARN·RUN·DONE·SKIP (플래그 없음→숨김) | | 보임 |
| installer:87/102/113 (플래그 없음→숨김) | | 보임 |
| installer:119 FAIL (보임) · :130/:136 생성자·본체 | 보임/조건부 | 보임/조건부 |
| installer:143 progress 위임 | 보임 | |
| committer:34/37 (is_status 명시) | 조건부 | 조건부 |
| committer:47/55 중계 | 조건부 | 조건부 |
| committer:171/176/196 (is_status 미지정→숨김) | | 보임 |
| orchestrator:134 lifecycle 감사(False) | | 보임 |
| lock:75/91 (audit_only) | | 보임 |
| downloader:108/150/168/210/222/226/239 F12 | | 보임 |
| verifier:78/109/115 CLI (스폰 주체) | | 보임 |
| manifest:442 / resolver:193 str+False | | 보임 |
| dep_fault_signal:127/343/356/371 F12 | | 보임 |
| pot_provisioner:77 릴레이 (무발행) | 조건부 | 조건부 |
| archiver/watchdog/payload/paths/os_platform/auditor/state_resolver/channel_transition | | (무발행) |

### 2.4 `minint/core`

| 발행점 | TUI | F12 |
| :--- | :--- | :--- |
| tool_log:105 pump (기본 False) | 조건부 | 보임 |
| client_opts:29 (False) | | 보임 |
| chzzk_client:87/147/240/456 (False) | | 보임 |
| chzzk_client:480 live 안내(True, 의도적) | 보임 | 보임 |
| media:675 (False) | | 보임 |
| progress_bar:162 (is_status 직결) | 조건부 | 보임 |
| progress_bar:151 생성자 · :164 외부 콜백 | — | — |
| raw_log_handler:393/411 CLI 정의 | | 보임 |
| raw_log_handler:430 net 정의 | | 보임 |

---

## 3. 레거시 관행 잔류 판정

1. **`to_tui=True` 53건** (main_window 17 + updater 11 + pipeline 다수 …). 정당(에러·게이트·헤더 강제)과 관성(자동 판정으로 충분한 요약행)이 혼재. 정책은 `None`+자동을 정본으로 하나 강제 오버라이드는 허용 — 전수 교체가 아니라 건별 심사가 맞다.
2. **`_provision_log_func` (youtube_vod:152) 하드코딩 True** — 바 살리려 자동 우회. 진행틱엔 정당하나 에러 요약까지 강제 TUI라 과노출 소지.
3. **TUI 누수**: live_recorder:274 (stderr 펌프 TUI 가시), pot:359 주석 불일치.
4. **Qt 로그 시그널 0건** — "발행 1회"는 코드로 지켜지고 있다.

## 4. CRASH 결함 (P0, 미수정 — 별도 태스크 필요)

`raw(tag, msg)`에 1인자로 이벤트를 넣어 호출 즉시 `TypeError: raw() missing 1 required positional argument: 'msg'` (실행 실측):

| 위치 | 영향 |
| :--- | :--- |
| error.py:84 `_emit_skip_log` (+`emit_event(url=)` 2중) | 스킵 라인 — dispatch:46, chzzk:65, youtube_vod:341 전부 사망 |
| youtube_vod:126 `_emit_vod_success` | VOD 성공 라인 사망 (성공 후 크래시 → 실패 오인 가능) |
| chzzk.py:47/76 | 치지직 실패·성공 라인 사망 |
| youtube_vod:162 `_provision_log_func._emit` | 런타임 heal 브리지 사망 |

suite가 그린인 이유는 이 경로들이 테스트에 닿지 않기 때문이다 (mock raw 또는 미커버). 수정은 `raw("dl", evt, …)` 형태 + `emit_event`의 `url` kwarg 정리이며 본 보고서 범위 밖이다.
