# 20261009 TUI 로그 보고서 검토 — 표본 원본 대조 판정서

> 문서 상태: 초안 (Plan 모드 작성 — 빌드 모드에서 `tasks/reports/`로 이관 요), 2026-10-09
> 조사 대상: `tasks/preview/tui_specimen.html` 전문 (212행, 갤러리 23섹션, 실측 175줄 + 빈 2줄)
> 조사 목적: 기 작성된 TUI 로그 보고서(§1–§5)의 각 주장을 표본 원본과 대조하여 확정·기각·조건부로 판정
> 수리 현황: 미수리. 본 문서는 판정서이며 코드 변경을 포함하지 않는다

## 1. 종합 요약 (Executive Summary)

표본 원본과 대조한 결과, 검토 대상 보고서의 **§2·§5는 대체로 실측과 일치**하나,
**§1은 프로브 오염, §3·§4는 구 스냅샷 인용과 설계 오독**이 섞여 있어 그대로 공수에 올릴 수 없다.
색상 3가지는 렌더 결과로 확정된다: FAIL 빨강(`#FF5555`) · 복구중 주황(`#e5c07b`) ·
그 외 흰색(`#e8eaed`). 단 WARN 태그가 3색에 걸쳐 있으므로 "WARN=주황 통일" 처방은 설계 변경이다.

| 분류 | 표본 섹션 | 줄 수 | 판정 |
| :--- | :--- | ---: | :--- |
| 기동·분석·카드 | §1–§3 | 11 | 정상 (카드 2행 공백헤더·종류별 색 확인) |
| 에러 어휘 22종 | §4 | 22 | 정상 (택소노미 완결) |
| 진행 바 | §5 | 10 | 정상 (게이지·바운스·FETCH·NM 확인) |
| 결과·배치 | §6–§7 | 11 | 정상 (ABORT 적/백 2종 병존 확인) |
| 의존성·POT | §8 | 16 | 정상 (RUN 슬롯 실패행 포함) |
| 경고 | §9 + §23 | 15 | 정상 (백/주황/빨강 3색 병존 확인) |
| 치지직·라이브 | §10–§11 | 17 | 정상 |
| 기타·분석실패 | §12–§13 | 33 | 정상 (단 §1 인용 3종은 shape만 실측) |
| 엣지·센서스 | §14–§18 | 25 | 정상 |
| 비분류·프로비저닝·브리지 | §19–§22 | 23 | 정상 (shape 실측, payload 예시) |
| 제외 목록 | 말미 note | — | F12-only 20종 명시 (판정 근거로 사용) |

## 2. 판정 기준 및 심각도 (Classification & Severity)

- **P0 (치명적):** 즉시 수리 — 상시 FAIL·크래시 유발. 본 검토에서 P0 확정은 0건.
- **P1 (심각):** 다음 패치 수리 권장 — 사용자 영향 존재.
- **P2 (중간):** 정리 대상 — 죽은 코드·문서 어긋남·계약 위반.
- **P3 (개선):** 방향성 조율 — 색·어휘 등 취향/정책 영역.
- **기각:** 원본과 모순되거나 근거 오염 — 공수 제외.

## 3. 결함 유형별 세부 분석 (Detailed Analysis by Type)

### 3.1 §1 로우 예외 누출 — [기각 3 · 조건부 3]

표본 §20에 문제의 문자열이确实 존재한다:

```text
DL      FAIL    YT      download failed → ERROR: ffmpeg exited with code 1
DEPS    FAIL    YTDL    yt-dlp download failed: TimeoutError: timed out
DEPS    FAIL    YTDL    install failed: FileNotFoundError: bin/yt-dlp
DEPS    FAIL    DEPS    worker crash: RuntimeError: boom
```

그러나 이 3종 detail(`TimeoutError…`, `FileNotFoundError…`, `RuntimeError: boom`)은
측정 하네스의 예시 입력이지 관측된 실출력이 아니다. **형태(shape)는 실빌더 실측,
payload는 예시** — 보고서가 "현재:" 실측인 것처럼 인용한 것은 근거 오염이다. [기각]
살아남는 실재 항목 (호출점 verified):

```text
DEPS    FAIL    FFMP    FfmpegErr.NETWORK → check network (F12)
DEPS    FAIL    POT     NODE_MISSING → check logs (F12)
SYS     FAIL    MAIN    unhandled RuntimeError → check logs (F12)
```

[P1] 조치: 위 3종(열거형 원문·Result.code 원문·excepthook 타입명)만 정규화 대상으로 한정.
`ERROR:` 접두 삭제는 F12 원문 보존(P3-17)과 상충하므로 TUI 요약 분리 형태로만 가능. [P2]

### 3.2 §2 색상·상태 — [확정 5 · 결정필요 3]

표본에서 전부 재현된다:

```text
DL      WARN    YT      bot blocked — fallback exhausted            (흰색)
DL      WARN    YT      batch finished (success: 1, fail: 1)         (빨강)
SYS     WARN    RAW     raw_log queue overflow: UI mirror dropped    (빨강)
DEPS    OK      FFMP    ffmpeg degraded                              (주황)
DL      ABORT   YT      download canceled by user                    (빨강)
DL      ABORT   YT      batch finished (success: 0)                  (흰색)
```

- WARN 흰색 7종(§9 후반·§23): 확정. 단 verdict-flag 설계상 흰색=일반고지이므로
  "앰버 통일"은 설계 변경이다. [P3 — 유지 권장, 결정 필요]
- batch/overflow 빨강: `is_error=True` 동봉이라 렌더 정합상 정상. 실패 포함 batch는
  빨강이 맞다. [기각 — 유지]
- degraded 주황 + OK 상태: 플래그가 색을 정하는 구조이므로 상태를 WARN으로 바꾸면
  게이트 판정과 어긋날 수 있다. [기각 — 유지]
- `ready — input unlocked` WARN: 희귀 경로 실재. INFO/READY 변경 찬성. [P1]
- `DL RUN POT` 실패 3종(§8: `pot spawn failed`, `pot server timeout`,
  `pot infra unavailable (ImportError)`): staging 슬롯 문구로 실재. 중간 슬롯을
  FAIL로 뒤집고 계속 진행하는 편이 더 나쁜 UX이므로 [기각 — 유지]. 최종 실패줄
  (`POT FAIL POT server failed`)는 이미 빨강으로 별도 존재.
- ABORT 적/백 병존: 즉시줄 빨강(피드백 가시성 목적) vs 결론줄 흰색. 뮤트 제안은
  [P3 — 결정 필요, 유지 권장].

### 3.3 §3 그리드 — [과장 1 · 오독 1 · 확인필요 1]

- 코덱 붕괴 "치명적": 표본상 기각. §3 `▪ 1080p60  VOD  AV1  679k`와 §10 치지직
  `▪ 1080p60  VOD  H264 8.2M` 모두 kind 필드(`VOD  ` 5칸) 고정이라 줄 내 정합은
  유지된다. `(public)` 제거로 바뀐 것은 VOD끼리 13칸→5칸뿐이다. 종류 간 정렬은
  `(public)` 시절에도 없었다(폭 패딩 없음). [P2로 강등 — `kind`를 SHORTS폭(6)으로
  패딩할지만 결정하면 1줄 수정]
- 타깃 공백: 표본 §12 `ANAL    FAIL            Invalid URL format…` 재현 확인.
  그러나 scope `-` 공백은 Zero Redundancy 설계 의도다. 플레이스홀더 제안은
  규칙 폐기와 동치. [기각]
- 이모지: 표본 §12末 `…알아보기 🎮` 잔존 확인. 단 행높이 보정(BUG-7) 설계와
  타 세션 리팩터 이후 상태가 본 턴 미확인. 렌더 직전 제거는 타이틀 훼손이라
  [확인필요 — 현행 코드 재현 후 판단].

### 3.4 §4 노이즈 — [기각 1 · 확정 1]

- 플레이리스트 중복: 표본과 모순. 원본 §3은 타이틀에 개수 없음 +
  2행 단독 표기다:

```text
ANAL    OK      YT      [Channel] · playlist title (43 videos)
```
  위 형태는 원본 어디에도 없다. 구 손작성 스냅샷 인용으로 판정. [기각 — 증거 갱신 후 재상정]
- 0% 파일명 누락: §16 `┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈ ·   0%` 재현 확인 (DEPS FETCH, msg 없음).
  컴포넌트 라벨 보충에 찬성. [P1]

### 3.5 §5 포맷 — [전부 확정, 즉시 일정 가능]

구분자 3종 혼용(`→` 요약 22종, `—` 경고/상태, `:` 상세, `-` timeout/pick)과
`broadcast ended`(§4) 대 `live offline`(§23) 병존을 원본에서 전부 확인.
`원인 — 결과` / `에러 → 액션` 2역할 정리안에 찬성. 가정 없이 기계적 수정
가능한 묶음. [P1 — 최우선 일정 권장]

## 4. 정비 로드맵 (Action Items / Next Steps)

| 우선순위 | 작업 항목 | 대상 | 상태 | 비고 |
| :--- | :--- | :--- | :--- | :--- |
| P0 | 없음 (본 검토 범위) | — | — | — |
| P1 | §5 구분자 2역할 통일 + live ended 어휘 단일화 | 전역 | 대기 | 기계적 수정 가능 |
| P1 | ready-unlocked WARN→INFO/READY | coordinator | 대기 | 1줄 |
| P1 | 0% DEPS 진행줄 컴포넌트 라벨 | executor | 대기 | msg 부여 |
| P1 | FfmpegErr·NODE_MISSING·unhandled 정규화 | pot/infra/ui | 대기 | §1 잔존 3종만 |
| P2 | kind 필드 폭 패딩 여부 결정 | media 카드 | 대기 | SHORTS폭(6) 제안 |
| P2 | ERROR: 접두 TUI 요약 분리 (F12 보존 전제) | emitter | 대기 | P3-17과 정합 조건 |
| P3 | WARN 앰버 통일 / ABORT 뮤트 / degraded 상태변경 | 정책 | 대기 | 유지 권장, 결정 필요 |
| — | 보고서 snapshot 행번호 인용 폐기 | 보고 절차 | 대기 | file:line + 재현으로 교체 |
| — | §1 프로브 문자열 3건 삭제 | 보고 절차 | 대기 | shape/예시 분리 표기 |
| — | 이모지·플레이리스트 중복 재검증 | 검증 | 대기 | 현행 코드/신규 캡처 |

## 5. 최종 검증 결과 (Final Verification)

- 원본: `tasks/preview/tui_specimen.html` 212행 전문読了 — 갤러리 23섹션 + 제외 note.
- 색상 판정은 파일 내 `<span style="color:…">` 실측값 기준 (빨강/주황/흰색 3색 체계 확인).
- 한계: §19–§22 detail payload는 빌더 실측 shape + 예시 입력 혼합. 개별 주장 검증 시
  해당 payload를 실관측치로 인용하지 말 것.
- 미수정 항목: 본 문서는 판정서이며 코드·스냅샷 변경을 포함하지 않는다 (Plan 모드).
