# ADR-013: 다운로드 판정은 코드로 한다 (문자열 판정식 제거)

## Status
Accepted (기반만 착수 — ErrorCode 배선은 후속)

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

### 근본: 예외 원문 증발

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

4. **(후속) 판정은 코드로 한다.** `failed_targets`가 `(url, str)` 대신
   `(url, AnalysisError)`를 들고, `finalizer`는 `reason`을 파싱하지 않고
   `.code`로만 분기한다. `log_error.ErrorCode`가 SSOT다.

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

**아직 남은 것 (이번 ADR로 해결 안 됨)**
- **버그 1의 진짜 근본은 여전히 미확정.** `_needs_pot_promotion`이
  `height=None` 포맷에서 TypeError를 던지는 것은 재현했다. 그런데
  `_start_download`가 `v_spec=None`을 넘겨 `requested=0` → 조기 반환이라
  raise가 안 되는 **모순**이 있다. 원문 보존 덕분에 이제 실기동 재현으로
  확인할 수 있다.
- `finalizer`의 문자열 판정식 8개가 아직 남아 있다(ErrorCode 배선 대기).
- 분류 로직 3곳 분산이 아직 해소되지 않았다.

## 부수 결정: 컨테이너는 코덡이 정한다 (P3-17)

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

**결정**: 컨테이너는 **코덡이 정한다.** mp4에 못 담는 조합이면 mkv.
폴백 체인은 **mkv까지만**이며, 조용히 화질/용량을 깎지 않는다.

**주의 (yt-dlp 판단이 옳았음)**: 같은 영상에 1080p `avc1`(tbr 1430, ext=mp4)과
1080p `av01`(tbr 531)이 있었고 yt-dlp가 616(vp9, tbr 4039)을 골랐다.
**이건 틀린 판정이 아니다** — 4039kbps는 1430kbps의 2.8배다. 해법은
"포맷 선택을 깎아서 mp4에 맞추라"가 아니라 "컨테이너를 코덡에 맞추라"였다.

## Related

- §12-48: 출력된 로그로 판정식 세우기 금지
- HANDOVER §47: F12 = 원문 창고, 진행률 하트비트 제외
- LOGGING_POLICY: TUI는 요약, F12에 원문 보존
- ADR-012: TUI 문구는 사실만 말한다
