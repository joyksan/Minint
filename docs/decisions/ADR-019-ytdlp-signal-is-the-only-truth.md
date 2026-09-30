# ADR-019: yt-dlp 신호만이 유일한 진실이다 (문자열 판정 금지)

## Status
Accepted (✅ 구현 완료 — 897 passed, 2026-09-30)

## Date
2026-09-30

## Context

사용자가 물었다:

> 앱이 yt-dlp와 ffmpeg를 감싸고 있는 구조이므로 동작 이벤트는 무조건
> yt-dlp 시그널로 직접 배선한다. 문자열 파싱, 추측성 로직 절대금지

여기서 "감싸고 있는 구조"가 문제의 실체를 드러낸다. yt-dlp은 같은 파일에 대해
진행을 **두 경로**로 낸다.

```
① progress_hooks (dict)      → pipeline/progress_emitter.hook()    ← 직접
② logger        (문자열)    → core/yt_logger_bridge               ← 래거
```

두 경로가 **같은 `PROGRESS_COMPONENT_ID`**("dl_progress")로 TUI/F12에 썼다.
같은 틱이 두 번 도착하고, 어느 쪽이 완료인지를 **문자열 모양**이 결정했다.

## Decision

1. **진행·완료 판정은 yt-dlp의 `d["status"]`만이 근거다.**
2. **`yt_logger_bridge`는 판정하지 않는다.** 원문만 F12에 남긴다.
3. **raw 버스는 판정하지 않는다.** `not event.is_progress`만 본다.
4. **ffmpeg 병합은 yt-dlp이 실행한다** — 앱은 `ffmpeg_location`만 넘긴다.
5. **시그널 수집 레이어는 `pipeline/progress_emitter` 하나.** 새로 만들지 않는다.

## 근거 1: `pct=100`은 완료가 아니다 (사용자 지적이 정확했다)

사용자가 "pct 100이 진짜 다운로드 완료일까?"라고 물었을 때, 코드가 답을 보여줬다.

| 위치 | 상태 | pct | is_progress |
|---|---|---|---|
| `executor.py:510` | 다운로드 **실패** | **100** | False |
| `executor.py:520` | "extracting..." (추출 시작) | **100** | True |

**같은 100이 상반된 두 상태에 붙는다.** 즉 `pct`는 "바가 가득 찼다"일 뿐
성공/실패/다음단계를 구분하지 않는다. `pct==100`을 완료로 읽으면
**다운로드 실패를 성공으로 기록한다.**

## 근거 2: Bug 2가 이미 같은 문제를 증명했다

`_DONE_RE = re.compile(r"^\s*\[download\]\s+100(?:\.0)?%\s+of\s+(?!.*\(frag\s)")`

이 정규식이 존재한 이유는 실측된 결함이었다:

```
[download] 100.0% of ~ 1.91GiB at 11.56MiB/s ETA 00:01 (frag 1157/1158)
```

바는 100%지만 HLS 프래그먼트 진행이라 미완이다. 해법은 정규식에
`frag` 부정을 넣는 것이었다 — **출력 형식에 묶인 판정.**

문자열로 구분하려 들면 반드시 틀린다. yt-dlp이 `d["status"]`로
"downloading"이라고 직접 말해준다. **정규식이 필요 없다.**

## 근거 3: 논리곱·추측 모두 실패했다

시도하고 버린 것들(모두 테스트가 잡아냈다):

| 시도 | 왜 틀렸나 |
|---|---|
| 버스가 시간 기반 반복으로 판정 | `pct=100`을 완료로 오인. 판단 근거가 추측 |
| `is_f12_raw` 예외 플래그 추가 | 판정 예외 축이 또 하나 생김 — 단일 출처 증가 |
| `tag:scope:status`로 키 대체 | CLI `$ 명령`과 `출력 6줄`이 같은 키 → **F12에서 CLI 출력 소실**(v38 계약이 실제로 깨짐) |
| `component_id` 부재로 판정 생략 | 이것만 **정답**이었다. 플래그가 필요 없었다 |

마지막이 핵심이다. **`log_f12_cli`/`log_f12_net`은 원래 `component_id`를
쓰지 않는다.** 판정기가 그 부재로 충분히 구분하므로, 별도 예외 축은
중복 출처였다. 사용자가 "component_id를 잘못 주는 CLI 호출을 막으면
되는거 아님?"이라고 지적한 것이 그 지점이었고, 맞았다.

## 계층 — 역참조가 없는 이유

사용자가 "역참조 발생하나? 레이어를 추가하는 게 맞나?"라고 물었다.
**둘 다 아니다.** 전수 조사 결과:

- `import yt_dlp`는 `infra/ytdlp_inprocess.py:177` **한 곳에서만** 실행된다
  (앱 모듈 0건 — 전부 주석에 "직접 import 금지" 명시)
- yt-dlp 신호를 받는 지점이 **infra가 아니라 pipeline**에 있다
  → 상층이 하층에 주입하고 하층은 전달만 한다. 순환이 생길 수 없다

```
pipeline/options.py ──progress_hooks 주입──→ infra/ytdlp_runner (전달만)
                                              ↓
pipeline/progress_emitter ──── d["status"] → is_progress → raw 버스
```

새 레이어를 만들면 이 구조 **위에** 중복이 쌓인다.

## 변경 내역

| 파일 | 변경 |
|---|---|
| `core/yt_logger_bridge.py` | `_DONE_RE`·`_PROGRESS_RE` 삭제, `_is_progress`→`False`, `_emit_progress`→`NotImplementedError`, `_MERGE_TEXT` 병합 추론 삭제 |
| `core/raw_log.py` | 시간 기반 반복 트래커·진행 기억 dict 삭제. `not event.is_progress`만 유지 |
| `infra/provisioning/committer.py` | `ytdlp_inprocess.bootstrap()` → 자기 `overlay_root` (역참조 제거) |
| `tests/test_bug2_done_re_hls.py` | 정규식 계약 → yt-dlp 신호 계약으로 이관 |
| `tests/test_yt_logger_bridge.py` | 진행 스로틀 테스트 → 경합 금지 계약으로 교체 |
| `tests/test_progress_inplace_and_terminal.py` | 로거 진행 계약 → 미발행 계약으로 교체 |
| `tests/test_raw_log_pipeline.py` | 반복 판정 테스트 → 신호 기반 계약으로 교체 |

## Consequences

**좋음**
- 판정 출처가 1곳(`progress_emitter`) → 2곳(`yt_logger_bridge`)에서 1곳
- 버스가 상태를 갖지 않는다 — 전달 계층이 그대로다
- CLI/Network 원문은 판정 없이 **전부** F12에 남는다
- HLS 프래그먼트 진행이 바이트 수와 무관하게 정확히 분류된다

**주의 — F12은 여전히 진행을 받지 않는다**
`is_progress=True`는 F12에서 빠진다. 이건 계약이다(HANDOVER: "F12 = 원문
창고, 진행률 제외"). 진행은 TUI에서 `component_id`로 제자리 갱신된다.

**남은 것**
`_ALREADY_DOWNLOADED`는 판정이 아니라 **표시 정리**용으로 남겼다
(존재 파일 안내 문구를 읽기 좋게 다듬는 용도). 이 구분이 코드에서 명확히
주석 처리됐다.

## Related
- ADR-013: §12-48 판정식 금지 — 본 ADR이 그것을 yt-dlp 신호 수준에서 집행
- ADR-016: in-process 전환 (`import yt_dlp` 단일 출처)
- ADR-017: 4상태 판정 SSOT (의존성 상태 판정. 본 ADR은 **이벤트** 판정)