# ADR-013: 다운로드 판정은 코드로 한다 (문자열 판정식 제거)

## Status
Accepted (✅ 완료 — ErrorCode 배선 완료, 2026-09-30)

## Date
2026-09-30

## Context
실기동 캡처(03:37~03:43)에서 유저가 5건의 버그를 올렸습니다. 그중
**"다운로드 실패: 진짜 문제"**가 핵심이었고, 추적 과정에서 근본이 드러났습니다.

### 실측 증거

두 영상이 실제로는 **완성**돼 있었습니다.

```
같은 JavaScript…mp4   5.4 MB   (ffprobe 정상)
Hackhub…mp4           2.1 GB   (ffprobe 정상)
```

그런데 TUI는 `download failed → check logs (F12)`을 냈습니다. 유저가 F12을
올렸는데 그 안에 남은 건 **딱 한 줄**이었습니다.

```
[2026-09-30 03:38:33] [ERROR] [raw] download failed → check logs (F12)
```

**예외 원문 100자가 사라졌다.** 그래서 "어떤 예외 때문인지"를 알 수 없었고,
진단이 불가능한 상태였다.

### 근본: 예외 원문 소실

`log_emitter.emit_error_standard()`가 `action`을 `_normalize_action()`으로
정규화하면서, **표준 목록에 없는 문자열을 빈 문자열로 버렸다.** 실측:

```python
>>> ev = emit_error_standard('DL','yt','download failed',
...     'ERROR: [youtube] X: unable to write metadata: [Errno 22]')
>>> ev.msg
'download failed'          # 원문 60자 증발
>>> 'Errno 22' in ev.msg
False
```

`report_error(message)`가 넘긴 `message`(진짜 원인)가 통째로 사라졌습니다.
LOGGING_POLICY §47 "F12에 원문 보존"이 **오류 경로에서 지켜지지 않았던 것**입니다.

### §12-48 위반이 DL 경로에 남아 있었다

사용자 지적:

> "이거도 결국 이벤트 드리븐 아키텍처로 나아가야하는 이유야. 이미 yt-dlp랑
> ffmpeg가 성공. 실패, 오류 등등 이벤트 시그널을 전부 내보내고 있는데 그거에
> 앱 동작을 배선해야지, 이상한 판정식이 난립해 있으니 앱이 제대로 안굴러가는거임."

정확합니다. 오류 분류 로직이 **3곳에 분산**돼 있었습니다:

| 위치 | 형태 | 판정 방식 |
|---|---|---|
| `core/log_error.py` | `classify()` + `_RULES` | ANAL/DEPS 경로 (설계됨) |
| `infra/ytdlp_runner.py` | `classify()` + `_PATTERNS` | B형 subprocess (독자 복제) |
| `pipeline/finalizer.py` | `if "bot" in reason_lower` 8개 | **문자열 직접 파싱** |

`finalizer`는 예외 문자열을 받아 8개 키워드로 다시 파싱해 cause/action을
정했습니다. 문구가 바뀌면 판정이 조용히 깨집니다.

## Decision

1. **원문은 `LogEvent.detail`로 실린다.** `msg`는 TUI용 짧은 요약(55자)이고,
   잘린 뒤는 읽을 방법이 없으므로 **잘린 문자열은 F12로도 넘어가지 않는다.**
   전문은 별도 필드가 실어야 한다.

2. **F12는 원문을 받는다.** `raw_log._dispatch`와 `log_mirror.mirror_event_full`이
   `detail`을 F12 버퍼와 파일 히스토리에 함께 적재한다. F12를 열지 않고 grep만
   해도 원인을 찾을 수 있어야 한다.

3. **정규화는 정보를 잃지 않는다.** 표준 액션을 찾았으면 그걸 쓰고, **못
   찾았으면 표준화 전 원문을 그대로 보존한다.** 정규화는 표현의 일관성을 위한
   것이지 은폐가 아니다.

4. **판정은 코드로 한다.** `failed_targets`가 `(url, str)` 대신
   `(url, AnalysisError)`를 들고, `finalizer`는 `reason`을 파싱하지 않고
   `.code`로만 분기한다. `log_error.ErrorCode`가 SSOT다.

## Implementation (✅ 완료, 2026-09-30)

- **`log_emitter.py` P3-17**: `emit_error_standard`가 비표준 action을 `detail`에 보존
- **`pipeline/target_downloader/utils.py`**: `_emit_error_log`가 `log_error.classify()`로 1회 분류해 `AnalysisError(code, detail)` 저장
- **`pipeline/finalizer.py`**: 문자열 파싱(8개 키워드) 제거 → `err.code` / `err.summary()`로 TUI 포맷 결정
- **`workers/downloader.py`**: 직접 `failed_targets.append` → `_emit_error_log`로 통합
- **테스트**: `test_dl_errorcode_wiring.py` (10개), `test_error_detail_preservation.py` (4개) 추가
- **기존 계약 테스트 업데이트**: `test_v38_contracts.py::TestFailSingleEmission`

## Alternatives Considered

### 대안 A: 새 EventBus 클래스 도입
- 장점: 깔끔한 분리
- **기각**: 오버엔지. 이미 `raw_log` 버스와 `LogEvent`가 있다. BUG-26이 만든
  `blocking`/`ready`/`degraded`/`rebuild` 플래그가 **같은 패턴**이므로, 새
  개념이 아니라 기존 패턴의 확장이다.

### 대안 B: 원문 없이 TUI 메시지만 개선
- **기각**: 근본을 못 건드린다. 진단 불가능 상태가 그대로다.

### 대안 C: 최소 수리만 (개별 픽스)
- **기각**: 빠르지만 판정식(§12-48 위반)이 남는다. 표기가 바뀌면 조용히 깨진다.

## Consequences

**좋음**
- 예외 원문이 F12에 남아 **진단이 가능**해진다.
- 표기가 바뀌어도 판정이 안 깨진다(코드 기반).
- LOGGING_POLICY §47이 실제로 지켜진다.

**완료된 작업 (이번 세션)**
- **버그 2: `_DONE_RE` HLS 100.0% 과잉 판정** — `100.0% of ~ 1.91GiB (frag 1157/1158)`이 완료로 오인돼 F12 누수
  - **수정**: `yt_logger_bridge.py` `_DONE_RE`에 negative lookahead `(?!.*\(frag\s)` 추가
  - **테스트**: `test_bug2_done_re_hls.py` (7개) 추가

**조사 완료 (원인 규명 — [ADR-015](ADR-015-ytdlp-onefile-boot-not-signing.md))**
- **버그 3: 분석 14초** — yt-dlp 서브프로세스 1회 = **11.7초** (기동 11.6 + 분석 3)
  - **원인 규명은 ADR-015에서 기각되었다.** 처음에 macOS ad-hoc 서명과
    PlugInKit 로드 지연으로 정리했으나 **틀렸다.**
  - **진짜 원인: PyInstaller onefile 부팅.** 서명 검증 자체는 0.1초다
    (codesign --verify 0.10초 / spctl 0.27초). com.apple.provenance xattr
    제거(11.66초)와 ad-hoc 재서명(11.77초) 모두 **무변화(±0.2초)**로 반증.
  - **결정적 단서**: real 11.60 / user 0.70 / sys 0.30 — CPU 1.0초에
    10.6초는 I/O 대기. 서명 검증(37MB 해싱)이 원인이면 user/sys가 11초여야 한다.
  - 매 실행마다 TMPDIR에 **72MB(파일 128개, 실행권한 103개)**를 풀어 쓴다.
  - 같은 버전(2026.08.19) 순수 Python 실행 = **0.48초**. 24배 차이.
  - **정식 Apple Developer 인증서 필요라는 결론 철회** — 유료 계정 구매가
    이 지연에 0초라도 기여하지 않는다.
  - **대안(onefile → zipapp)은 미채택** — binary-only 사용자 계약과 부딪혀
    보류. 계약의 진짜 의도(판정 대상 = 실행 대상)를 지키면서 달성 가능한지는
    별도 설계로 남긴다.

**다음 작업 (별도 ADR/작업으로 진행)**
- **버그 4: 분석 중 Start 큐잉 → 잔존 진행 라인 마감** — 분석 중 Enter 시 `start queued` + 이전 진행 라인 부활
- **버그 5: 게이지 미표시** — 1단계 코드는 `component_id` 없이 TUI append (2단계로 해결 가능성)

## 부수 결정: 컨테이너는 코덱이 정한다 (P3-17)

같은 추적에서 발견한 별개 결함. ffprobe 실측:

```
format=mp4 | video=vp9 | audio=opus
```

`merge_output_format: "mp4"`가 고정인데, 순정 yt-dlp가 AV1 요청을 못 받고
**VP9+Opus(WebM 규격)** 로 폴백한 뒤 mp4에 억지로 병합했습니다. MPEG-4 계열
컨테이너는 VP9/Opus를 정식 포함하지 않아 대다수 플레이어가 재생하지 못합니다.
(유저: "실제 다운로드 받은 영상들도 재생이 안돼")

사용자 확정:
> "vp9일 경우에는 mkv로 자동 폴백해야함. webm 은 웹전용 품질이니까 별도로 두고.
> (그렇다고 mkv안되면 webm 폴백 이런거도 넣지말고)"

**결정**: 컨테이너는 **코덱이 정한다.** mp4에 못 담는 조합이면 mkv.
폴백 체인은 **mkv까지만**이며, 조용히 화질/용량을 깎지 않는다.

**주의 (yt-dlp 판단이 옳았음)**: 같은 영상에 1080p `avc1`(tbr 1430, ext=mp4)과
1080p `av01`(tbr 531)이 있었고 yt-dlp가 616(vp9, tbr 4039)을 골랐다.
**이건 틀린 판정이 아니다** — 4039kbps는 1430kbps의 2.8배다. 해법은
"포맷 선택을 깎아서 mp4에 맞추라"가 아니라 "컨테이너에 맞추라"였다.

## Related
- §12-48: 출력된 로그로 판정식 세우기 금지
- HANDOVER §47: F12 = 원문 창고, 진행률 하트비트 제외
- LOGGING_POLICY: TUI는 요약, F12에 원문 보존
- ADR-012: TUI 문구는 사실만 말한다
- ADR-015: 버그 3 원인 규명 (onefile 부팅)
