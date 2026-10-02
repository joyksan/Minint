# ADR-017: 의존성 상태는 4가지다 (판정 SSOT)

## Status
Accepted (✅ 구현 완료 — 4상태 판정 + probe 폐기, 2026-09-30)

## Date
2026-09-30

## Context

ADR-016에서 yt-dlp를 in-process 실행으로 전환하며 `probe()`를 추가했다.
사용자가 질문을 던졌다 — **"probe 판정이 check_binary랑 is_stale보다 상위
판정 아닌가? 논리곱으로 엮어야 하지 않나?"**

질문 자체가 설계의 빈틈을 드러냈다. 질문을 받기 전까지 나는 `probe()`가
필요한지 검토하지 않았고, 측량 없이 실행 경로를 갈아끼웠다.

### 실측: probe는 세 가지 잘못을 하고 있었다

| probe의 검사 | 이미 있는 대체 | 판정 |
|---|---|---|
| `yt_dlp/` 폴더 존재 | `component_intact()` | **중복** |
| `dist-info` METADATA | `deps`에 이미 있음 | **중복** |
| `import` 성공 | — | **부족** (아래) |

**부족의 근거 — 결손 시나리오 실측.** 실제 패키지 사본에 변이를 주고
3단계로 측정했다:

```
시나리오                       intact   import   실사용
① 온전한 상태                   True     True     True   (extractor 1751종)
② __init__.py 삭제              True     True     False  ★
③ extractor/ 삭제               True     False    False
⑤ utils/ 삭제                   True     False    False
⑥ __init__.py 빈 파일            True     True     False  ★
⑦ networking/ 삭제              True     False    False
⑧ YoutubeDL.py 삭제             True     False    False
```

★ 두 건이 결정적이다. `__init__.py`가 없으면 Python은 그 디렉터리를
**namespace 패키지**로 받아들이므로 **import가 성공한다.** 그런데 실제로는
`YoutubeDL`을 쓸 수 없다. probe는 "쓸 수 있다"고 **거짓말**을 한다.

세 번째 잘못이 더 심각하다. `extract_info`가 `probe().ok`로 **분기**했다.
사전 판정이 틀리면 그 잘못이 실행까지 전파되어 정당한 경로를 막는다.

### 논리곱은 성립하지 않는다

```
컴포넌트   probe   L0    is_stale  intact
ytdlp      True    -       -        -     ← probe는 yt-dlp 전용
ffmpeg       -     OK    False     True
node         -     OK    False     True
bgutil       -     OK    False     True
```

probe는 ffmpeg·node·bgutil에 **존재하지 않는다.** 논리곱을 걸면
`probe 없음 = False` → 정상 상태인데 전부 실패한다. 논리곱은 판정이 아니라
**모든 상태를 오판**하는 구조다.

## Decision

1. **`probe()`를 판정에서 제거한다.** 진단용으로만 남긴다(사용 금지).
2. **4상태 판정기**를 SSOT로 만든다 — `infra/provisioning/verdict.py`.
3. **`is_stale`은 느슨함을 유지한다.** 구성원을 보면 안 된다(아래).
4. **실행 가능성은 "시도 후 실패"로 판정한다.** 사전 판정을 쓰지 않는다.

## 4상태 — 서로 배타적

| 상태 | 조건 | 재수급 | 사용 가능 |
|---|---|---|---|
| `FIRST_RUN` | deps 기록 없음 | ✅ | ❌ |
| `UPDATE` | 경로/버전이 기준과 다름 | ✅ | ✅ |
| `DAMAGE` | 기록·기준은 맞으나 결손 | ✅ | ❌ |
| `READY` | 전부 통과 | ❌ | ✅ |

**판정 순서가 곧 우선순위**: FIRST_RUN → UPDATE → DAMAGE → READY.

UPDATE가 DAMAGE보다 앞인 이유: UPDATE는 "어느 버전으로 갈 것인가"가
정해진 상태고 DAMAGE는 "받은 것이 깨졌다"는 상태다. 후자에서 전자로 갈 수는
있어도 전자에서 후자로 가려면 그 사이에 실체가 망가져야 한다. 순서를
뒤집으면 "구버전이라 재수급했는데 그것이 손상 확정" 같은 모순이 나온다.

**`usable`이 READY뿐 아니라 UPDATE도 True인 게 핵심**이다. 구버전이어도
**돌아간다.** 이것이 없으면 "설치 안 됨"으로 뭉개져 사용자가 수백 MB의
불필요한 재수급을 겪는다.

## is_stale은 느슨해야 한다 — 깨면 안 되는 계약

`test_dependency_verdict_ssot`가 지킨 계약:

> is_stale은 ffprobe 부재를 재수급 사유로 들지 않는다. Cellar 배치에서
> 무한 재수급이 된다.

세 판정을 합치는 과정에서 **내가 이 계약을 깨뜨렸다.** Cellar 배치
(`ffmpeg/Cellar/ffmpeg/9.0.2/bin/`)에서 매 기동 20MB를 다시 받게 된다.
그래서 `classify()`에 `check_integrity` 인자를 두고, `is_stale`은 **무조건
False**를 준다. 구성원 판정은 `_check_deps`의 `component_intact`가 하고
그 실패가 heal을 움직인다. **느슨함은 heal이 메운다.**

## yt-dlp 무결성 기준 강화 — 실측 7/7

종전 기준은 `yt_dlp/` **폴더 하나**뿐이었다. 그래서 위 표의 7개 결손에서
**전부 True**를 반환했다. 게다가 `_ROOT_MARKER`에 ytdlp 항목이 아예 없어서
`_deploy_root`가 `None`을 반환하고 "기준이 없는 컴포넌트 — 통과"로 넘어갔다.

```
_MULTI_MARKER_PACKAGE = {
    "ytdlp": (
        "yt_dlp/__init__.py",   # ② namespace 패키지 함정
        "yt_dlp/YoutubeDL.py",  # ⑧ 실행 진입점
        "yt_dlp/extractor",    # ③
        "yt_dlp/networking",   # ⑦
        "yt_dlp/utils",        # ⑤
    ),
}
```

강화 후 **5건 추가 포착** (②③⑤⑦⑧).

**못 잡는 것을 남긴다 — ⑥(빈 파일).** 존재하기만 하면 통과하므로 import가
필요하다. 그런데 매 기동 판정에 import를 넣으면 0.14초 + L0 계약(~1ms,
subprocess 0회)을 깬다. **이 한계는 heal 시점의 2단계 판정이 잡는다.**
없는 것을 "있다"고 하지 않는 편이 낫다.

## "시도 후 실패" — 사전 판정을 버린 이유

`extract_info`는 이제 이렇게 동작한다:

```python
try:
    return _run_inprocess(url, ydl_opts)   # 1차: 그냥 시도
except YtdlpError as e:
    if e.code != "NOT_INSTALLED":
        raise
    # 2차: subprocess fallback (마이그레이션 안전망)
```

사전 판정이 틀려도 **결과는 틀리지 않는다.** 진짜 실패가 관측되어야 heal이
움직인다. 반대로 사전 판정은 오염의 전파 경로였다.

## Verification

`classify()` 7개 시나리오 전부 정확:

```
FIRST_RUN  (기록 없음)        first_run  True  False
UPDATE     (옛 경로)          update     True  True
UPDATE     (구버전)            update     True  True
DAMAGE     (폴더 통째 삭제)     damage     True  False
DAMAGE     (파일 결손)          damage     True  False
DAMAGE     (__init__ 삭제)     damage     True  False
READY      (온전)             ready      False True
```

DAMAGE는 **어떤 파일이 없는지**까지 `missing`로 진단한다
(예: `missing=('yt_dlp/extractor',)`). 판정과 진단이 같은 표를 쓴다.

**테스트: 873 passed, 1 failed** (원본 863/9). 남은 1건
(`TestStagedMessageIsPlain`)은 stash로 원본에서도 재현되는 기존 결함.

## Alternatives Considered

### 대안 A: 논리곱(AND)으로 셋을 합친다
- **거부**: 실측으로 불가능하다. probe가 ffmpeg·node·bgutil에 없다.
  정상 상태를 실패로 바꾼다.

### 대안 B: probe를 상위 판정으로 둔다
- **거부**: 그것이 사용자의 제안이었고, **틀렸다.** ②⑥에서 "쓸 수 있다"고
  거짓말하며 상위 판정일수록 오염이 실행까지 전파된다.

### 대안 C: 판정을 그대로 두고 probe만 제거
- **채택과 인접**: probe 제거만 하고 4상태를 안 만들면 UPDATE와 DAMAGE가
  여전히 뭉개진다. 사용자가 요구한 "정확히 알고 동작"을 못 채운다.

## Consequences

**좋음**
- 4상태가 서로 배타적이고 순서가 명확해, heal과 TUI가 같은 말을 한다.
- 결손 시 **무엇이 없는지** F12에 남는다.
- probe의 거짓말이 제거됐다.
- 게이트 판정은 `Gate` enum이며, 문자열 변환은 Qt 경계에서만 한다 (ADR-018).

**완료된 작업 (이 ADR 이후)**
- `updater._check_binary` / `_resolve_component`를 Verdict에 배선 완료.
  UPDATE가 "not installed"로 뭉개지지 않는다.
- 게이트를 `Gate` enum으로 교체해 문자열 판정을 제거했다 (ADR-018).
- `probe()`는 진단용으로만 남기고 판정 경로에서 완전히 제거했다.
- UPDATE가 파일 없는 옛 경로 기록을 UPDATE로 잘못 판정하던 순서 결함 수정 —
  존재 확인이 UPDATE보다 먼저 온다.

**주의 — 아직 안 묶은 것**
- `updater._check_binary`가 아직 자체 로직을 쓴다. Verdict를 **읽도록**
  배선하면 UPDATE가 "not installed"로 뭉개지는 결함이 사라진다. (별도 작업)

**주의 — L0 비용 계약**
- `is_stale`이 `component_intact`를 부르지 않는다. 계약을 깨면 무한 재수급.
  `test_dependency_verdict_ssot`가 이걸 지킨다.
- 구성원 판정은 `_check_deps`가 하고 그 실패가 heal을 움직인다.
  **느슨함은 heal이 메운다.**

## Related
- ADR-016: yt-dlp in-process 전환 (분석 14.4초 → 2.5초)
- ADR-015: 11.7초 지연의 원인 규명 (서명이 아니라 onefile 부팅)
- ADR-009: manifest 제거 — deps가 SSOT
- `test_dependency_verdict_ssot`: is_stale의 느슨함 계약