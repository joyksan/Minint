# ADR-015: yt-dlp 11.7초는 서명이 아니라 Onefile 부팅이다

## Status
Accepted (✅ 조사 완료 — 원인 규명, 2026-09-30)

## Date
2026-09-30

## Context

이 ADR는 [ADR-013](ADR-013-download-verdict-by-code-not-string.md)이 "버그 3:
분석 14초"에 대해 기록한 **원인 규명을 기각**한다. ADR-013의 관측은 맞았고
인과는 틀렸다. 기각 근거는 아래 A/B 실험에 있다.

### ADR-013이 주장한 것

> macOS에서 ad-hoc 서명된 yt-dlp 바이너리를 실행할 때 PlugInKit 로드 지연으로
> 매 실행마다 ~11.5초가 소요된다. 정식 Apple Developer 인증서로 서명해야 한다
> (유료 계정 필요).

관측값(11.5초)은 재현된다. **인과 관계와 처방이 틀렸다.**

## Decision

1. **11.7초의 원인은 PyInstaller onefile 부팅이다.** 서명·Gatekeeper·xattr가
   아니다. 서명 검증 비용은 0.1초다.
2. **ADR-013의 "정식 인증서 필요" 결론을 철회한다.** 유료 계정 구매는
   이 지연에 0초라도 기여하지 않는다.
3. **코드 경로에는 구조적 개선 여지가 남는다.** 같은 yt-dlp 코드가 순수 Python
   실행에서는 0.48초다(24배). onefile을 쓰지 않는 것으로 이 지연은 제거된다.

## 근거 — 통제 실험 4종 (원인 반증)

같은 바이너리 복사본에 변수를 하나씩만 바꿔 붙였다. 원본 = 11.86초.

| 실험 | 측정 | 판정 |
|---|---|---|
| `codesign --verify --deep` | **0.10초** | 서명 검증은 무시 가능 |
| `spctl -a -t execute` (Gatekeeper) | **0.27초** | Gatekeeper 판단은 무시 가능 |
| `com.apple.provenance` xattr 제거 | 11.66초 | **무변화** |
| `codesign --force --sign -` ad-hoc 재서명 | 11.77초 | **무변화** |
| TMPDIR 재지정 | 11.91초 | 무변화 |
| 연속 2회 실행 | 11.67초 | 캐시로 가려지지 않음 |

네 변수가 **모두 원본과 ±0.2초 안에 있다.** 서명·xattr·재서명 중 무엇을 바꿔도
지연이 그대로다.

### 결정적 단서: CPU가 아니라 대기다

```
$ time ~/Library/Application\ Support/ChzzkTube/yt-dlp/yt-dlp --version
real 11.60    user 0.70    sys 0.30
```

**CPU는 1.0초, 나머지 10.6초는 순수 대기다.** 코드서명 검증은 37MB 해싱 같은
CPU 작업이다. 서명 검증이 원인이라면 `user`/`sys`가 11초여야 한다. 1초라는
수는 병목이 서명이 **아니라 I/O**임을 뜻한다.

### 진짜 원인: onefile 부팅

`sample`로 실제 프로세스를 잡았다.

```
부모: 2313/2327 샘플 = __wait4                      (자식 대기)
자식: 2615 샘플 = PyImport_ImportModuleLevelObject  (import_find_and_load)
```

그리고 매 실행마다 TMPDIR에 다음이 생긴다.

```
_MEIXXXX/    72MB    파일 128개    실행권한 103개
```

onefile 부팅 = **매 실행마다 72MB를 풀어 103개의 Mach-O를 디스크에 쓰고**
그 위에서 Python을 기동한다. 그 동기화가 10.6초다.

> **남은 미확정**: 추출(쓰기)과 자식 import(읽기) 중 어느 쪽이 몇 초인지는
> 분리 계측하지 않았다. onefile은 추출 위치를 지정하는 런타임 옵션이 없어
> 외부에서 강제 분리가 불가능했다. **어느 쪽이든 결론(부팅 비용)은 같다.**

### A/B: 같은 코드, 다른 포장

버전이 동일한 `2026.08.19` 네 개.

| 실행 방식 | 시간 |
|---|---|
| onefile 바이너리 (현재 채택) | **11.7초** |
| 순수 Python (`.venv`) | **0.48초** |
| pyenv 설치본 | 0.32초 |
| `import yt_dlp`만 (프로세스 없음) | 0.24초 |
| ffmpeg -version (참고) | 0.00초 |
| node --version (참고) | 0.02초 |

**24배 차이.** 같은 yt-dlp 코드에서 포장만 바꾸면 11.7초 → 0.5초다.
플랫폼 제약이 아니라 **채택한 실행 모델의 비용**이다.

## Alternatives Considered

### 대안 A: 정식 Apple Developer 인증서로 서명
- ADR-013의 처방.
- **거부**: 서명 검증 자체가 0.1초다. 11.7초 중 0.1초만 걸리는 단계에
  인증서를 사서 무엇을 얻는가. **기각의 근거는 실험 4종**이며, 유료 계정
  구매를 정당화할 수 없다.

### 대안 B: 플랫폼 제약을 받아들이고 문서화만
- ADR-013이採택한 접근.
- **거부**: "제약"으로 정규화하면 대안 C가 보이지 않는다. 그리고
  **24배 빠른 선택지가实测**으로 존재한다는 사실을 기록에서 지운다.

### 대안 C: onefile 대신 순수 Python/zipapp 실행 (미채택)
- 11.7초 → 0.5초.
- **보류**: `tests/test_ytdlp_binary_only.py`의 사용자 확정 계약
  ("앱이 쓰고 읽는 모듈은 항상 바이너리")과 부딪힌다.
  계약의 **진짜 의도는 "판정 대상 = 실행 대상"**이므로, 배포 zipapp를 단일
  바이너리로 삼으면 의도는 지키면서 빠를 수 있다. **설계는 별도 ADR로.**

## 부수 발견: opts_to_args() 유실 (성능과 무관한 정합성 결함)

조사 중 별개 결함을 발견했다. 기록만 남기고 여기서는 고치지 않는다.

`_apply_light_analysis_opts` / `_apply_pot_opts` / `_apply_ejs_opts`가 만든
옵션이 **CLI로 전달되지 않는다.** 조용히 버려진다.

```python
>>> opts = {}
>>> _apply_light_analysis_opts(opts); _apply_pot_opts(opts, "HWQz19cO2JQ")
>>> opts_to_args(opts)
[]          # extractor_args(HLS/DASH 스킵)·po_token·visitor_data 전부 소실
```

`opts_to_args()`의 `_SCALAR`/`_FLAGS` 변환표에 `extractor_args`가 없다.
그리고 `po_token`·`visitor_data`·`remote_components`·`js_runtimes`·
`ffmpeg_location`은 `_APP_ONLY`에도 없어서 **조용히 증발**한다 — 폐기가
 아니라 유실이라 F12에도 남지 않는다.

즉 PO 토큰 주입·매니페스트 스킵·EJS 런타임 설정이 전부 **no-op**이다.
성능 문제가 아니라 정합성 문제이며, 별도 작업으로 다룬다.

## Consequences

**좋음**
- 11.7초 지연의 원인이 규명되어, 다음 행동이 사실에 기반한다.
- 유료 인증서 구매가 불필요하다는 것이 실험으로 뒷받침된다.
- onefile 부팅이 다른 PyInstaller 배포물에도 적용될 가능성을 열어둔다.

**주의**
- 서브프로세스 1회 추가 = 이 기기에서 +11.7초. `updater.py`의 probe 생략
  결정(ADR-009)은 **여전히 정답**이다. 원인이 규명돼도 probe를 되살리진 않는다.

## Related
- ADR-007: yt-dlp binary-only 계약 (대안 C가 만나야 할 제약)
- ADR-009: manifest 제거 — probe를 없앤 결정의 근거
- ADR-013: 원인 규명을 기각한 원 ADR
- OPEN-QUESTIONS §G: 12초 지연 항목 → 본 ADR로 해소