# 역파싱(Reverse-parsing) 전수조사 — 2026-10-06

> **목표**: 발행 시점에 이미 알던 도메인 데이터를 버리고, 완성 문자열을 UI/렌더 계층에서
> 정규식·슬라이싱·문자열 메서드로 역추론해 스타일/동작을 결정하는 안티패턴 전수 적발.
> **방법**: 4영역 병렬 census (ui / core / pipeline+workers+control / infra) + UI F1–F6 복원 재조회.
> **정책 근거**: `docs/guides/LOGGING_POLICY.md` §1 방법론·§5.2 제9원칙 (커밋 `5102411`).
> **레거시 판정 보류** — 본 보고서는 팩트(위치·스니펫·취약점·개선안)만 기록한다.
> **총계**: 확정 35건 (UI 9 · core 6 · pipeline/workers/control 12 · infra 8) + 수리済 3건 + 참고 1건.

---

## A. `minint/ui/` — 9건

### A-F1. 스펙 태그 숫자 역추론 (정규식+isdigit)

- **위치**: `minint/ui/log_console.py:1181` (`_spec_id_segments`)
- **현재 코드 스니펫**:

```python
    tag_re = re.compile(r"\[([^\[\]]*)\]")
    for m in tag_re.finditer(line):
        cells = m.group(1).split(" ")
        fid = cells[0].strip() if cells else ""
        if not fid.isdigit():
            continue
```

- **역추론 대상 및 취약점**: 태그 첫 칸 문자열 → format_id 여부. `251-0` (하이픈) 탈락이 대표 실측 반례.
  비숫자 실ID(`audio`, `sb0`, `hls-1234`) 강조 누락, 숫자 일반 대괄호(`[2024 concert]`) 오강조,
  다중 공백 시 `cells[0]` 빈 문자열로 정상 ID 스킵.
- **구조화 개선안**: 발행측이 `("139", "format_id")` 토큰 전달. 렌더는 정규식·isdigit 폐지,
  `token_type == "format_id"`만 라벤더로.

### A-F2. 로그 줄 prefix/내용 문자열 역추론

- **위치**: `minint/ui/log_console.py:1217` (`_line_segments`)
- **현재 코드 스니펫**:

```python
    if is_status or " | 용량:" in line:
        return [(line, LOG_COLOR_INFO)]
    if line.startswith("[v]"):
        if "PO Token" in line:
            return [(line, LOG_COLOR_VALUE)]
```

  (동형: `startswith(("[+]","[~]"))`, `partition(": ")`, `line[:2] in (" ├"," └")`, `(" │","  ")`)

- **역추론 대상 및 취약점**: 렌더줄 prefix/부분문자열 → 색 위계. 제목·에러문에 `[v]`·`[+]`·`" | 용량:"`
  포함 시 오도색, `partition(": ")`은 URL(`https://`) 첫 콜론에서 오분할, CJK prefix에서 `line[:2]` 경계 어긋남.
- **구조화 개선안**: `(text, token_type)` + verdict 직교 — `status/success/tree_child` 토큰 매칭으로만 색 결정.
  트리 콜론 분할은 발행 시 `(head,"struct")+(tail,"value")` 두 토큰으로.

### A-F3. 렌더 줄 → 파일 경로 역추출 (클릭)

- **위치**: `minint/ui/log_console.py:173` (`GridTextEdit._extract_target_path`)
- **현재 코드 스니펫**:

```python
        for rec in media_library.load_library():
            if (rec.title and rec.title in line_text) or (
                rec.file_path and os.path.basename(rec.file_path) in line_text
            ):
                return rec.file_path
```

- **역추론 대상 및 취약점**: 렌더 텍스트 부분일치 → 클릭 대상 경로. 동명 basename 오매칭, 일반어 제목 오매칭,
  `…` 절단줄 클릭 무응답, 클릭마다 전체 라이브러리 디스크 순회.
- **구조화 개선안**: 삽입 시 `QTextBlock.userData`에 `(record_id, "media_ref")` 저장.
  클릭은 `block().userData()` → id → 경로 조회만. `line_text`는 표시용으로 격하.

### A-F4. 인사줄 스캔 + 심볼 추측 색 지정

- **위치**: `minint/ui/log_console.py:1005` (`ConciseLogConsole.insert_after_ready`)
- **현재 코드 스니펫**:

```python
            if "by Miorine" in t:
                ...
                if text.startswith("[v]"):
                    fmt.setForeground(QColor(LOG_COLOR_SUCCESS))
                elif text.startswith("[!]"):
                    fmt.setForeground(QColor(LOG_COLOR_ERROR))
```

  (최근 4블록 역주행 스캔, `for _ in range(4)` + `previous()`)

- **역추론 대상 및 취약점**: 블록 내 `"by Miorine"` 포함 → 앵커 위치, prefix `[v]`/`[!]` → 전경색.
  앵커가 4블록 밖이면 데드 경로, 제목에 `"by Miorine"` 포함 시 오삽입, `[v]` 시작 일반문 오도색,
  append 파이프라인과 중복된 제2 색 판정이라 위치별 색 불일치 가능.
- **구조화 개선안**: 인사줄 블록을 `userData` 마커(`is_greeting_anchor`)로 고정, 삽입 텍스트는
  `(text, "success"|"error"|"info")` 토큰으로 받아 매핑표만 적용.

### A-F5. 글리프 스캔 바 분할

- **위치**: `minint/ui/log_console.py:1117` (`_parse_progress_bar_segments`)
- **현재 코드 스니펫**:

```python
    glyphs = set("━╸┈")
    start_idx = -1
    for idx, ch in enumerate(line):
        if ch in glyphs:
            start_idx = idx
```

  (후속 `while … in glyphs`, `ch == "━"/"╸"/"┈"` 삼분할, 호출측 `any(g in line)` 바 경로 판정)

- **역추론 대상 및 취약점**: 본문 글리프 출현 → 바 구간(prefix/bar/suffix). 일반 구분선·장식이 바 오인식,
  바 앞 글리프가 경계 앞당김, 글리프 1자로 바 경로 진입이라 오분할 전파, 신규 head 문자 시 조용한 퇴화.
- **구조화 개선안**: 진행 이벤트가 `{prefix: (str,"label"), bar: (filled_ratio, head_pos, "progress_bar"),
  suffix: (str,"value")}` 구조 전달. 렌더는 비율→셀 수 생성만, 글리프 집합은 출력 상수로만 잔류.

### A-F6. 35공백 blank 계약 데이터 손실

- **위치**: `minint/ui/dialogs/verbose_log.py:63` (`_VerboseLogView.insert_log_entry`)
- **현재 코드 스니펫**:

```python
        for line in lines:
            if line.startswith(" " * 35):
                bf = bf_sub
                content = line[35:]
```

  (상대측: `log_mirror.py:119` 24자 + `:173-177` 11자 = 35자, 매직넘버 3파일 분산)

- **역추론 대상 및 취약점**: 선행 공백 35개 → continuation 여부 + `line[35:]` 절삭이 내용이라는 가정.
  선행 공백 35개인 실내용(들여쓴 원문·스택)은 35자 영구 손실, 탭/NBSP·폭 변경 시 오분류,
  한 곳 변경 시 나머지 조용히 파기.
- **구조화 개선안**: 공백 약속 폐지, `("…","body_first")` vs `("…","continuation")` 토큰으로 `bf` 선택만.
  `line[35:]` 절삭 삭제, 시각 들여쓰기는 블록 포맷이 전담.

### A-F7. 타임스탬프 존재의 위치-문자 판정

- **위치**: `minint/ui/log_mirror.py:166-171` (`mirror_full_log`)
- **현재 코드 스니펫**:

```python
    raw_lines = msg.split("\n")
    if raw_lines:
        first = raw_lines[0]
        if first.startswith("[") and len(first) >= 10 and first[9] == "]":
            stamped_lines = [first]
```

- **역추론 대상 및 취약점**: 첫 줄 10번째 문자 → "스탬프済" 판정. `[` 시작+10번째 `]` 본문은 스탬프 누락,
  포맷 변경 시 판정식 전체 무효. 불리언 사실을 문자열 모양으로 되읽음.
- **구조화 개선안**: `stamped: bool` 인자 추가. 찍은 생산자가 `True` 표시해 전달, 렌더는 문자열을 보지 않음.

### A-F8. 스탬프 제거의 역분할

- **위치**: `minint/ui/log_mirror.py:228` (`_mirror_to_window_only`)
- **현재 코드 스니펫**:

```python
            return override(stamped.split("] ", 1)[-1] if "] " in stamped else stamped,
                            is_status)
```

- **역추론 대상 및 취약점**: 찍은 `[HH:MM:SS]`를 레거시 호환용으로 도로 벗겨냄 (왕복 역변환).
  본문 `"] "` 포함 시 앞부분 유실·오절단.
- **구조화 개선안**: 스탬프 전 원문(`msg`) 별도 보관, 오버라이드엔 원문 전달. `stamped → msg` 역변환 금지.
  레거시 오버라이드 제거 시 분기ごと 삭제.

### A-F9. 표시 문자열에서 힌트 역분할

- **위치**: `minint/ui/dialogs/custom_combo.py:154-163` (`CustomComboDelegate.paint`)
- **현재 코드 스니펫**:

```python
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        sep = self._const("_DIM_HINT_SEP", "  ·  ")
        ...
        head, found, tail = text.partition(sep)
```

- **역추론 대상 및 취약점**: 모델이 `(이름, 힌트)`를 합성 문자열로 만들면 delegate가 도로 쪼개 착색.
  이름에 구분자 포함 시 오분할, sep 변경 시 양측 동시 수정, 미발견 시 통째 단색 폴백.
- **구조화 개선안**: 모델에 `HintRole(UserRole+1)`로 힌트 별도 보관, delegate는 직접 조회.
  합성 문자열은 만들지도 파싱하지도 않음.

---

## B. `minint/core/` — 6건

### B-F1. 스펙 줄 format_id 청록 강조 (A-F1의 생산측)

- **위치**: 소비 `minint/ui/log_console.py:1181-1191`, 생산 `minint/core/media.py:219-281` (`format_clean_stream_spec`)
- **현재 코드 스니펫**: A-F1과 동일 (정규식+공백분할+isdigit 3단 역추론).
- **역추론 대상 및 취약점**: A-F1에 기록. chzzk 클립의 URL 통ID, 공백 포함 ID, `cells[0]` fragment 오강조,
  `(public)` 꼬리 등 무차별 매칭을 isdigit 가드로 우연 회피.
- **구조화 개선안**: `format_clean_stream_spec_spans(v_list, a_list, …) -> list[(text, token_type)]`
  (`format_id|codec|bitrate|res|fps|kind|avail|gap|tag_bracket`), `render_spans()`는 `join` 래퍼로 강등.
  기존 `str` 함수는 래퍼로 유지해 호출부(`main_window.py:1175,2179`) 무수정.

### B-F2. 앞 2문자 고정 슬라이싱 트리 판정

- **위치**: `minint/core/diagnostics/log_emitter_service.py:117` (`_flow_lines`)
- **현재 코드 스니펫**:

```python
    if line[:2] in (" ├", " └", " │"):
        return [line]
    if line.startswith(" " * STEMLESS_CONT_WIDTH):
        return [line]
```

- **역추론 대상 및 취약점**: 완성줄 앞 2문자 → 트리 가지 여부 → wrap 스킵. 외부 출력이 우연히 그 prefix면
  줄바꿈 예산 스킵으로 가로 침범, 접두 포맷 변경 시 판정 무력화. 모듈 docstring의 "뜯어 판단 금지" 계약 위반 구멍.
- **구조화 개선안**: `(text, token_type)` — `"tree_branch"|"tree_cont"|"plain"`. 외부툴 원문은 `"plain"`으로 감싸 유입,
  `line[:2]` 분기 삭제. `STEMLESS_CONT_WIDTH` 공백 판정도 `"tree_cont"` 토큰으로 대체.

### B-F3. 고정 인덱스 타임스탬프 역추론 (사망 코드, 제거 후보)

- **위치**: `minint/core/diagnostics/log_emitter_service.py:197-211` (`is_tui_line`)
- **현재 코드 스니펫**:

```python
    s = str(msg).strip()
    if not (len(s) >= 12 and s[0] == "[" and s[3] == ":"
            and s[6] == ":" and s[9] == "]" and s[10] == " "
            and s[1:3].isdigit() and s[4:6].isdigit() and s[7:9].isdigit()):
        return False
    idx = s.find("│", 11)
    return idx > 11 and idx < len(s) - 1
```

- **역추론 대상 및 취약점**: 고정 인덱스 7곳+`find("│")`로 "TUI 라인인가" 추론. 현 포맷에서 참이 되는 입력은
  오판정뿐 (정상 경로에서 그 형태 줄이 더 이상 생성되지 않음). docstring "호환 shim·신설 금지", 호출부 0건.
- **구조화 개선안**: 삭제가 정답 (export+테스트 참조 정리). 유예 시 `is_tui_spans()` — `{"stage","status","scope"} <= types`.

### B-F4. `line[21:]` 고정폭 절단 (3곳 하드코딩 경계)

- **위치**: `minint/core/diagnostics/log_emitter_service.py:414-434` (`_blank_header`)
- **현재 코드 스니펫**:

```python
    from minint.core.diagnostics.log_event import TUI_HEADER_CHARS

    return " " * TUI_HEADER_CHARS + line[TUI_HEADER_CHARS:]
```

- **역추론 대상 및 취약점**: 완성줄 앞 21char를 헤더로 간주해 공백 치환. char 수==표시 폭 전제라 전각/CJK·이모지
  scope에서 경계 어긋나 선두 절단·헤더 잔재. 경계가 `_blank_header`·`_render_clamp`·`TuiGridOverlay` 3곳 하드코딩.
- **구조화 개선안**: `blank_header_spans()` — 토큰 경계 연산으로 교체, 폭 문제는 `_display_width` 1곳으로 수렴.

### B-F5. 표시 라벨 문자열로 엔티티 동일성 판정 (데이터 손실 가능)

- **위치**: `minint/core/client_opts.py:206-212` (`_dedupe_by_label`)
- **현재 코드 스니펫**:

```python
def _dedupe_by_label(formats):
    seen, unique = set(), []
    for fmt in formats:
        if fmt["label"] not in seen:
            seen.add(fmt["label"])
            unique.append(fmt)
```

- **역추론 대상 및 취약점**: 표시용 조판 문자열(`label`)을 dedupe 키로. 비트레이트·해상도 같고 ID만 다른
  HLS variant가 같은 라벨이면 실제 포맷 1개가 조용히 소실. 라벨 포맷 변경이 dedupe 결과를 바꿈.
- **구조화 개선안**: 키를 구조화 필드로 — `(id, height, bitrate, vcodec)`. `label` 토큰은 렌더 전용으로 강등, 판정 금지.

### B-F6. `format_picker_lines` plain-string 방출 (잠재)

- **위치**: `minint/core/media.py:339-447` (`format_picker_lines`)
- **현재 코드 스니펫**:

```python
    lines = []
    def emit(text: str = "") -> None:
        lines.append(str(text).ljust(total_w))
        ...
        emit(left + gap + right)
```

- **역추론 대상 및 취약점**: 행 모델+선택 상태를 고정폭 문자열로만 방출. 오늘 하류 파싱 없음(양호)이나 문자열이
  곧 좌표계라 hit-test·ID 추출을 문자열 인덱스로 하려는 유혹이 구조 내장. `_fit` 절단 ID는 원본 복원 불가.
- **구조화 개선안**: `(list[str], list[PickerRowSpans])` 함께 반환 — 셀 `(text, token_type)`, `selected/focus` 비트.
  렌더는 `render_spans`, hit-test·선택은 구조체로. 문자열 역파싱 경로 생성 자체를 차단.

---

## C. `pipeline/` + `workers/` + `control/` — 12건

### C-F1. 봇차단 판정 — 예외 원문 substring 매칭 (중복 정의)

- **위치**: `minint/pipeline/target_downloader/error.py:60-65` (`_is_retryable_bot_error`)
- **현재 코드 스니펫**:

```python
    msg = str(err).lower()
    if any(term in msg for term in _TERMINAL_FAIL_MARKERS):
        return False
    return any(bot in msg for bot in _RETRYABLE_BOT_MARKERS)
```

- **역추론 대상 및 취약점**: `str(err)` → 재시도/터미널 판정, 마커 12+8 하드코딩. 업스트림 문구 변경 시 무대응,
  `"not a bot"` 순서 의존, 제목 내 `private`·`copyright` 오판, `workers/analyzer.py:88-104`와 이중 정의 drift.
- **구조화 개선안**: `error_log_handler.classify()` 1회 → `ErrorCode` 매핑 후 enum 비교만. 마커 집합은 `classify()` 내부 SSOT로 흡수.

### C-F2. finalizer 레거시 문자열 7-way 분기

- **위치**: `minint/pipeline/finalizer_handler.py:57-73` (`finalize`)
- **현재 코드 스니펫**:

```python
                reason_lower = str(reason).lower()
                if "bot" in reason_lower or "bot check" in reason_lower:
                    cause, action = "bot check", "check network (F12)"
                elif "network" in reason_lower or "timeout" in reason_lower or "connection" in reason_lower:
```

  (이하 `not found/404`, `private/member/unavailable`, else `download failed` — "전환 기간용" 주석이나 데드라인 없음)

- **역추론 대상 및 취약점**: `reason` 문자열 → `(cause, action)`. `"bot" in s`는 `robot`·`bottom`·URL에 오판,
  `"404"`은 날짜·해상도·포트에 매칭, `str` 유입 전 경로가 이 분기를 탐.
- **구조화 개선안**: `failed_targets: list[tuple[str, AnalysisError]]` 강제. `str` 유입 지점
  (`dispatch.py:54,75`, `youtube_vod.py:374`)에서 `classify(reason, fallback=DOWNLOAD_FAILED)` 1회 변환 후 append.
  else 폴백 삭제 + `isinstance(reason, str)` 유입 시 fail하는 계약 테스트.

### C-F3. ffmpeg provisioning 결과 — error 문자열 역추론 → enum

- **위치**: `minint/control/pot_coordinator.py:18-38` (`_provision_ffmpeg_sync`)
- **현재 코드 스니펫**:

```python
        err_msg = (res.error or "").lower()
        if "incompatible" in err_msg:
            return components.FfmpegErr.BINARY_INCOMPATIBLE
        if "checksum" in err_msg:
            return components.FfmpegErr.CHECKSUM_MISMATCH
        if "network" in err_msg:
            return components.FfmpegErr.NETWORK
```

- **역추론 대상 및 취약점**: `Result.error` 표시 문자열 → enum 역추론. 구조 신호를 손에 쥐고도 문자열로 회귀.
  bridge 문구 변경 시 전부 `SETUP_FAILED` 뭉개짐, 경로 내 `network` 오판, `res is None → OK` 계약 모호.
- **구조화 개선안**: `Result`에 `code: FfmpegErr | ProvisionCode` 구조 필드 추가 (`pot provisioner`의 `Result.code` 선례).
  본 함수는 `return res.code` 단일행으로, `None` 계약은 호출자 3곳 통일.

### C-F4. 취소 판정 — 예외 문구 2개 매칭 (한글 포함)

- **위치**: `minint/workers/downloader.py:236` (`DownloadWorker.run` except)
- **현재 코드 스니펫**:

```python
        except Exception as ex:  # noqa: BLE001
            if "CANCELED_BY_USER" not in str(ex) and "중지되었습니다" not in str(ex) and not self.state["canceled"]:
```

- **역추론 대상 및 취약점**: `str(ex)` → 취소/실패 판정. 로케일 변경 시 취소가 실패로 오기록+TUI 오표시,
  정상 에러 내 문구 포함 시 실패 누락, `state["canceled"]` 구조 신호가 있는데도 문자열이 우선 게이트.
- **구조화 개선안**: `UserCanceled` 전용 예외 + `except UserCanceled: pass` 우선 처리. `state["canceled"]`를
  1차 판정으로 승격, 문자열 매칭 제거. stderr 취소 문구는 `logger_bridge`에서 `canceled=True` 플래그로 정규화.

### C-F5. analyzer 봇블록 판정 — C-F1과 중복된 5개 문구

- **위치**: `minint/workers/analyzer.py:88-104` (`_is_bot_block`)
- **현재 코드 스니펫**:

```python
        s = str(ex).lower()
        return (
            "the page needs to be reloaded" in s
            or "n challenge solving failed" in s
            or "challenge solving failed" in s
            or "no video formats found" in s
            or "requested format is not available" in s
        )
```

- **역추론 대상 및 취약점**: C-F1과 같은 문구 두 파일 하드코딩 — 한쪽만 갱신되면 분석 회전과 다운로드 POT 승격이 엇갈림.
- **구조화 개선안**: `classify_bot_block(ex) -> bool` 단일 함수를 `error_log_handler.py`에 두고 양쪽 호출.
  장기 `ErrorCode.BOT_CHALLENGE` enum 비교 (except 블록은 이미 `classify()` 사용 중 — 그 결과로 대체).

### C-F6. READY 합성 여부 — 완성 요약 문자열 `in` 검사

- **위치**: `minint/control/startup_coordinator.py:386-388` (`_try_emit_ready`)
- **현재 코드 스니펫**:

```python
                update_summary = (self._upgrade_summary or "").strip()
                if update_summary and "0 components" not in update_summary:
```

- **역추론 대상 및 취약점**: 완성 표시 문자열 → READY 합성 여부. 포맷·i18n 변경 시 `"0 components provisioned —
  Environment ready"` 팽창 표시, 생산자-소비자 문자열 암묵 결합.
- **구조화 개선안**: `UpgradeDone`에 `changed: int` 구조 필드 (`ComponentUpdateResult.changed` 이미 존재).
  `if update_changed > 0:`, `report_upgrade(ok, summary, kind, changed=0)`.

### C-F7. POT ready 승격 — 시그널 페이로드 토큰 문자열 분기

- **위치**: `minint/control/startup_coordinator.py:295-299` (`report_pot`)
- **현재 코드 스니펫**:

```python
    def report_pot(self, ok: bool, msg: str, env_summary: str = ""):
        with self._lock:
            status = msg if ok else "failed"
            ready = ok and status in ("ready", "staged")
```

- **역추론 대상 및 취약점**: `msg` 토큰 → `pot_ready`. 발신(`pot_coordinator.py:709`)과 `"ready"/"staged"` 리터럴 암묵 결합.
  신규 모드 추가 시 `ready` 영구 False → READY 미발산·UI 잠금. `msg`명이 표시 문구 오해 유발.
- **구조화 개선안**: `PotFinished`의 `msg`를 `status: PotStatus` enum으로, 또는 `ready: bool`을 발신측이 직접 계산해 전달.

### C-F8. 완성 `audio_desc` 표시 문자열 재검사

- **위치**: `minint/pipeline/progress_emitter_service.py:37-47` (`_dl_spec`)
- **현재 코드 스니펫**:

```python
    a_desc = ctx.audio_desc or ""
    if a_desc and ("(" in a_desc or "AAC" in a_desc or "OPUS" in a_desc):
        return a_desc
```

- **역추론 대상 및 취약점**: 조판済 문자열 포함 여부 → 유효 오디오 설명 판정. 포맷 변경(`Opus`·`aac`) 시 `""` 반환 →
  헤더 spec 누락. 비디오(`v_spec` 구조)와 비대칭 — 오디오만 문자열 의존.
- **구조화 개선안**: `DownloadContext`에 `a_spec: dict {abr, acodec}` 구조 필드 (v_spec 대칭). 유무 판정 후 포맷팅만.

### C-F9. 중간 스트림 은닉 — 완성 파일명 regex 판정

- **위치**: `minint/pipeline/progress_emitter_service.py:189-196` (`_INTERMEDIATE_RE`, `_is_intermediate_stream`)
- **현재 코드 스니펫**:

```python
_INTERMEDIATE_RE = re.compile(r"\.f\d+\.")
def _is_intermediate_stream(fname):
    return bool(_INTERMEDIATE_RE.search(str(fname or "")))
```

  (소비: `log_success_info:184` `to_tui=not _is_intermediate_stream(fname)`, `pp_hook:209`)

- **역추론 대상 및 취약점**: 완성 파일명 → 중간산출물 여부 → TUI 은닉. outtmpl 규칙 변경 시 중간 조각 노출,
  정상 제목에 `.f123.` 포함 시 최종 산출물 은닉 ("성공인데 화면에 없음").
- **구조화 개선안**: `pp_hook`의 `d` dict 구조 (`info_dict`, `postprocessor` 체인)로 `(is_final, path)` 전달.
  은닉 판정은 `d.get("postprocessor")` 존재 등 구조 필드 기준.

### C-F10. 버전 요약 파싱 — `" at "` split 절단 (2곳 중복)

- **위치**: `minint/workers/updater.py:187-200` + `minint/control/pot_coordinator.py:124-131` (동일 로직 복제)
- **현재 코드 스니펫**:

```python
                clean_ver = v.split(" at ")[0].strip()
                    if clean_ver.startswith("N-"):
                        short_ff = "-".join(clean_ver.split("-")[:2])
```

- **역추론 대상 및 취약점**: 버전 표시 문자열 절단. 경로 내 `" at "` 시 오절단, `N-` 태그 변경 시 분기 오작동,
  두 파일 복제라 한쪽 누락 확정.
- **구조화 개선안**: `check_deps()`가 `(label, status, version, path, gate)` 분리 반환 (합치는 생산자 1곳 수정).
  요약 조립은 `format_env_summary()` 단일 헬퍼로 통합.

### C-F11. 채널/플레이리스트 2차 판정 — 판정 후 URL 재검사

- **위치**: `minint/pipeline/target_downloader/flatten.py:106-114` (`expand_targets`)
- **현재 코드 스니펫**:

```python
            if detect_content_type(url) == "playlist":
                urls = _flatten(ctx, url)
            else:
                u = url.lower()
                if "/@" in u or "/channel/" in u or "/c/" in u or "/user/" in u:
```

- **역추론 대상 및 취약점**: 구조 판정 탈락분을 URL substring 4종으로 재판정 (이중 판정). 신형 채널 URL 누락 →
  오분류, `/c/`·`/user/` 일반 경로 출현 시 오평탄화, `content_type` 갱신과 drift.
- **구조화 개선안**: `detect_content_type()` 반환을 `"playlist"|"channel"|"video"` 3치로 확장, 호출측은
  `if kind in ("playlist", "channel"):` 단일 분기. substring 검사는 모듈 내부 first-parse로 흡수 후 삭제.

### C-F12. classifier 미주입 폴백 — URL 리터럴 매칭

- **위치**: `minint/pipeline/target_downloader/naming.py:61-67` (`_is_youtube_live_url`)
- **현재 코드 스니펫**:

```python
    try:
        return ctx.classifier.is_youtube_live(url)
    except AttributeError:
        return "youtube.com/live" in url or "youtu.be/" in url and "live" in url
```

- **역추론 대상 및 취약점**: URL 문자열 → 라이브 여부 (폴백). `/live/` 경로는 종료 방송에도 잔류해 실체와 불일치
  (실측 기록), 호출자 전원이 classifier 없는 `DownloadContext`라 폴백이 사실상 주경로일 가능.
- **구조화 개선안**: `ClassifiedTarget.kind == ContentKind.LIVE_YOUTUBE` (추출기 플래그)로 대체 후 함수 삭제.
  유예 시 `ctx.classifier`를 `DownloadContext` 명시 필드로 승격해 폴백 제거.

---

## D. `minint/infra/` — 8건

### D-F1. probe 3상태 문자열 + `== "ok"` 게이트 (파급 최대)

- **위치**: 발행 `infra/po_client.py:39-64` (`probe_server`), 소비 `pot_server_service.py:233`,
  `control/pot_coordinator.py:436,444,448`, `core/client_opts.py:183`
- **현재 코드 스니펫**:

```python
if 200 <= resp.status < 300:
    return "ok", ""
return "conflict", f"HTTP {resp.status}"
# 소비측
if probe_server()[0] == "ok":
if state == "ok" and not build_js:
```

- **역추론 대상 및 취약점**: `"ok"/"conflict"/"down"` 문자열 → 생존 판정. 오타·신상태 시 4소비자 전부 갱신,
  `conflict`(생존 무응답)/`down`(사망) 의미 차이가 호출부마다 다르게 해석 (좀비 판정 우회 코드 잔존).
- **구조화 개선안**: `ProbeResult(reachable: bool, state: ProbeState[OK|NO_RESPONSE|DOWN], detail: str)` 반환.
  소비자는 `if probe.reachable:` 하나만. 좀비 분기는 `reachable and build_js is None` 조합으로.

### D-F2. 자기 발행 evidence 문자열 prefix 재파싱

- **위치**: `infra/dep_fault_signal.py:134-145` (`_is_definitive`), 발행 `:187-236`
- **현재 코드 스니펫**:

```python
def _is_definitive(evidence: str) -> bool:
    return evidence.startswith(("oserror:", "exc:ImportError",
                                "exc:YtdlpError/", "exc:RecursionError"))
```

- **역추론 대상 및 취약점**: 자기 발행 진단 문자열 접두사 → 확정 여부. 포맷 변경·접두사 충돌 시 판정 붕괴,
  F12 표시 수정이 판정을 깰 수 있음 (docstring "의도적 설계" 주장과 무관하게 결합 실재).
- **구조화 개선안**: `DepSignal`에 `definitive: bool = False` 추가, 발행 3분기에서 세팅. `_is_definitive` 삭제,
  evidence는 순수 진단 문자열로 격리.

### D-F3. `"importable" in err` 부분문자열로 ytdlp/ffmpeg 구분

- **위치**: `infra/dep_fault_signal.py:277-281` (`ffmpeg_probe`)
- **현재 코드 스니펫**:

```python
err = av.get("error") or ""
if err:
    evidence += f"/error={err}"
    return DepSignal(True, "ytdlp" if "importable" in err else "ffmpeg", err, f"probe:{evidence}")
```

- **역추론 대상 및 취약점**: 부분문자열 포함 → heal 대상 컴포넌트. `inprocess.py:322` 단일 문구에 의존,
  대소문자 변형·ffmpeg측 우연 포함 시 ytdlp 오heal.
- **구조화 개선안**: `ffmpeg_availability()`가 `missing_runtime: "ytdlp" | None` 구조 필드 함께 반환.
  판정은 그 필드로, error 문자열은 진단 전용.

### D-F4. `"SHA256 mismatch" in str(exc)` 예외 메시지 포함 판별

- **위치**: `infra/provisioning/downloader.py:58` (`_format_network_error`),
  raise `components_registry.py:133,519`, `provisioning/downloader.py:211,215`
- **현재 코드 스니펫**:

```python
if isinstance(exc, ValueError) and "SHA256 mismatch" in str(exc):
    return f"{exc} — corrupted download file removed, retry recommended"
```

- **역추론 대상 및 취약점**: 예외 메시지 부분문자열 → 무결성 실패 분기. 문구 수정 시 분기 조용 소실,
  raise 4곳 문구 불일치 (`"SHA256 mismatch for bottle:"` vs `"SHA256 mismatch:"`) 이미 존재.
- **구조화 개선안**: `ChecksumMismatchError(ValueError)` 전용 타입 신설, raise 4곳 교체,
  `expected/computed`는 예외 필드로, 판정은 `except` 체인으로.

### D-F5. skip 추론 + replace-strip 파일명 추출

- **위치**: `infra/ytdlp/logger_bridge.py:132-147` (`_emit_non_progress`)
- **현재 코드 스니펫**:

```python
if _ALREADY_DOWNLOADED in clean_msg:
    fname = (
        clean_msg.replace("[download]", "")
        .replace(_ALREADY_DOWNLOADED, "")
        .strip()
    )
    ... msg=f"skip - exists ({os.path.basename(fname)})",
```

- **역추론 대상 및 취약점**: yt-dlp 영어 문구 포함 → skip 판정, replace 잔여물 → 파일명. 문구 변경·로케일 시
  skip줄 통째 소실, 파일명에 마커 포함 시 오추출, `basename()` 디렉터리 절단. ADR-018 후 skip 추론만 잔존
  (동일 파일 docstring이 경고한 패턴의 잔재).
- **구조화 개선안**: skip 판정을 `progress_hooks` dict 경로로 이관 (`finished` + `downloaded_bytes==0` + 파일 실존),
  파일명은 hook dict의 `filename`/`info_dict` 사용. 로거는 원문 통과만.

### D-F6. 오버로드 인자를 문자열 모양으로 구분

- **위치**: `infra/updater.py:780-786` (`_ffmpeg_version`)
- **현재 코드 스니펫**:

```python
def _ffmpeg_version(path, timeout=3):
    if not path:
        return None
    path_str = str(path)
    if "\n" in path_str or path_str.startswith("ffmpeg version"):
        return _parse_ffmpeg_version_text(path_str)
```

- **역추론 대상 및 취약점**: `"\n"` 포함/prefix → 인자 종류(경로 vs 원문). 개행 포함 경로·해당 prefix 디렉터리명·
  prefix 없는 빌드에서 오판. 호출부 실수(원문↔경로)가 타입체크로 안 잡힘.
- **구조화 개선안**: `_ffmpeg_version_of(exe: Path)` / `_ffmpeg_version_from_text(text: str)` 분리.
  호출 2곳이 각자 맞는 함수 호출.

### D-F7. `lstrip('v')` major 추출 (약함)

- **위치**: `infra/updater.py:474`
- **현재 코드 스니펫**:

```python
lambda v: f"v{str(v).lstrip('v').split('.')[0]}",
```

- **역추론 대상 및 취약점**: `lstrip('v')`는 prefix가 아니라 문자 집합 strip. 현재 숫자 major라 실해 없음.
- **구조화 개선안**: `re.match(r"v?(\d+)", …)` (node_provider_service.py:58과 동일 계약) 또는 split 1곳으로.

### D-F8. `Result.code: str` + 집합 멤버십 (경계선)

- **위치**: `infra/pot_server_service.py:42-65` (`Result`, `_HEALABLE_CODES`)
- **현재 코드 스니펫**:

```python
@dataclass
class Result:
    success: bool
    ...
    code: str = ""
    @property
    def healable(self) -> bool:
        return self.code in _HEALABLE_CODES
```

- **역추론 대상 및 취약점**: `code` 리터럴 분산 생성(`"NPM_FAILED"`, `"TSC_FAILED"`, `"OK"`). 오타 시 `healable`
  조용히 False. 집합 1곳 정의는 양호, 생성 비일원화가 문제.
- **구조화 개선안**: `code: ResultCode(StrEnum)` + 생성 지점 enum화. 또는 `healable: bool`을 발행 시점에 직접 세팅.

---

## E. 수리済 (재발 방지 계약만)

- **C-S1** `pot_coordinator` `force_tui` 문구 매칭 → `is_progress`/`component_id` 신호 기반 (잔재: 미사용 `force_tui` 파라미터 제거 권장).
- **C-S2** updater `status in (…)` 복제 집합 → `visibility_of()` + `Gate` enum (완료).
- **C-S3** analyzer 문자열 4분기 → `classify()` + `ErrorCode` (단 C-F5 `_is_bot_block`은 잔재).
- **infra `status in ("OK",…)` 실행 코드 0건** — `visibility_of()` 4곳이 대체 (리팩터 성공).

## F. 제외 판정 (legitimate first-parse)

- 외부 ingest 1회 파싱: URL 입력 검증, yt-dlp/ffmpeg/외부 API·매니페스트·CLI `--version` 출력, DASH 매니페스트,
  파일시스템 스캔, 외부 예외 원문 `classify()` 분류, yt-dlp metadata dict 파싱, 설정 입력 정규화.
- `text_parser.py` 전체: display-parsing 0건, ingest-exempt 확정.
- `runner_service.py:419-471` `parse_progress_line` pct→finished 합성: 외부 CLI 1회 파싱→hook-dict 어댑터로 제외
  (단 `logger_bridge` 경고와 동형이라 경계 계약 명시 가치あり).
- `payload_manifest.summary()`·`"(not installed)"` 조립: 소비자 파싱 없음 확인 (단 `main_window.py:1374`
  `s[2] != "not installed"` 방어 비교는 범위 외 참고 잔재).

## G. 권장 순서

1. D-F1 (프로브 구조화 — 소비자 4곳, 파급 최대)
2. A-F6 (35공백 — 데이터 손실 실존) ＞ A-F3 (클릭 오매칭 — 잘못된 파일 연결)
3. C-F2 (finalizer 7-way — `robot`/`bottom` 오판) · C-F1+C-F5 (봇 마커 단일화) · D-F4 (전용 예외)
4. A-F1+B-F1 (spans 발행 — 정책 선언의 첫 구현) · A-F5 · A-F2 · B-F2/B-F4
5. C-F3/C-F4/C-F6/C-F7 (小) · D-F2/D-F3/D-F5/D-F6/D-F8 · B-F3 (삭제) · B-F5 · B-F6 · C-F8–F12 · A-F4/A-F7/A-F8/A-F9
