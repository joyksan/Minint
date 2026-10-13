# 사이트·미디어 확장성 전면 재설계 리포트

> 일자: 2026-10-13 / 상태: 릴리스 전, 호환성 보장 불필요 / 전제: 기존 경로 의존 금지, 전면 삭제·재배치 허용
> 범위: 사이트 추가 확장성 + 미디어 종류 추가 확장성(이미지 등) + L1~L4 카드 범용성
> 판정 요약: 현행은 2사이트·V/A 전용 하드코딩. 점진 확장은 불가, 재설계가 정답.

전수 실측 근거: `minint/pipeline/classifier_service.py:17-24` site×kind enum 폭발,
`minint/pipeline/classifier_service.py:267` CHZ/YT/EXT 3값, `minint/pipeline/target_downloader/dispatch.py:15-20,92-98`
가짜 테이블+재분기, `minint/core/content_type.py:26-33` 도메인 `in` 체인,
`minint/core/task_model.py:169-172`·`minint/pipeline/dl_context.py:29-36` v/a 듀얼리스트 고정,
`minint/pipeline/target_downloader/naming.py:71` `.mp4` 고정,
`minint/ui/task_card_text.py:630-688` L2 V/A 전용 포매터.

---

## 1. 목표 아키텍처 (신설, 기존 파일 재사용 금지)

```
minint/sites/       # 사이트 플러그인 — 유일한 사이트 지식 보유처
  protocol.py       # SiteHandler Protocol: match/classify/analyze/download/cookies/referer
  registry.py       # 핸들러 등록·조회 — dict, if/elif 금지
  youtube.py        # 기존 youtube_vod/live + chzzk_client급 커스텀 로직을 각 핸들러 안으로 흡수
  chzzk.py
  generic.py        # yt-dlp 범용 폴백 (제3사이트 기본값 — EXT 뭉개기 대체)

minint/media/       # 미디어 추상화 — video/audio/image/gallery가 동등 시민
  kinds.py          # MediaKind = VIDEO|AUDIO|IMAGE|GALLERY (+LIVE는 수명축으로 분리, 아래 참조)
  variant.py        # FormatVariant 단일 리스트 — v_list/a_list 삭제, m_list 하나로 통합
  options.py        # 핸들러+미디어별 옵션 빌더 — bv*+ba 하드코딩 삭제
  naming.py         # 미디어별 확장자·템플릿 — .mp4 고정 삭제

minint/cards/       # 카드 조판 — 데이터 구동, 사이트·미디어 분기 금지
  spec.py           # CardSpec {L1 title, L2 fields[], L3 progress, L4 actions} — L1~L4 스키마 선언
  render.py         # 단일 렌더러 — _spec_parts 같은 V/A 전용 포매터 삭제, fields 순회로 대체
```

핵심 결정 3건 (되돌리기 없음):

1. **사이트축 × 종류축 분리.** `ContentKind.LIVE_YOUTUBE/LIVE_CHZZK` 삭제.
   `kind ∈ {VOD, LIVE, CLIP, PLAYLIST, IMAGE, GALLERY}` + `site ∈ registry key` + `lifecycle ∈ {live, over, upcoming}`.
   `resolve_live_state`(`minint/foundation/site_detector.py:170-190`)는 유지 — 유일하게 멀쩡한 SSOT이므로 여기로 흡수.
2. **듀얼리스트 삭제.** `v_list/a_list/selected_v/a`, `v_sel/a_sel`, `vcodec/acodec` 분리를
   `variants: list[FormatVariant]` + `selected_ids` 로 통일. 비디오는 variants 2건, 이미지는 N건, 오디오는 1건 — 동일 코드 경로.
3. **카드 조건문 금지.** 렌더러에 `if video/if chzzk` 0건 계약. 사이트는 `tag_display` 뱃지 1칸,
   미디어는 `fields[]` 선언으로만 표현. L3 진행률은 `determinate|indeterminate` 2종 — LIVE 바운스바를 indeterminate로 일반화.

삭제 목록 (이관 금지, 그냥 삭제):
`content_type.py` 도메인 체인, `dispatch.py` `_is_chzzk`, `classifier` CHZ/YT/EXT 분기,
`options.py` merge 게이트, `naming.py` mp4 고정, `task_card_text.py` `_spec_parts` V/A 포매터,
`format_picker_overlay.py` V/A 2열표, `chzzk_client.py` 쿠키 하드코딩 (핸들러 메서드로 이동).

---

## 2. 마일스톤 (순서 고정, 앞이 뒤의 선행조건)

### M0 — 계약 동결 (S, 1~2파일 신설, 코드 삭제 없음)

규격만 선언, 구현 없음. 이후 전 마일스톤의 컴파일 기준.

- `sites/protocol.py`: `SiteHandler` Protocol 확정 (match/classify/download/cookie_domains/referer).
- `media/kinds.py` + `variant.py`: `MediaKind`, `FormatVariant{kind, ext, label, sort_keys}` 확정.
- `cards/spec.py`: `CardSpec{L1,L2 fields,L3 mode,L4 actions}` 확정.
- 수용: 세 계약에 대한 단위 테스트(타입·필드 존재)만 녹색. 구현체 0건이어도 통과.
- 검증: `uv run pytest tests/ -q` + `uv run ruff check minint/ tests/`.

### M1 — 사이트 레지스트리 + 라우팅 교체 (M, 3~5파일)

- `sites/registry.py` + `sites/generic.py` 신설. `youtube.py`·`chzzk.py`를 현행 코드에서 껍데기 이식
  (로직 개선 금지 — 이동만).
- `dispatch.py`·`classifier`·`content_type`의 사이트 분기 삭제, 전부 `registry.resolve(url|extractor_key)` 위임 1줄로 교체.
- `ContentKind` 사이트축 삭제 (`LIVE` 단일화 + `site` 필드).
- 수용: 기존 유튜브·치지직 다운로드 E2E 동일 동작 + `registry`에 미등록 URL이 `generic`으로 흘러 VOD 시도함.
- 검증: 전환 테스트 + 실네트워크 VOD 1건씩.

### Checkpoint 1 (M0+M1)

- [ ] 유튜브·치지직 회귀 0건, `grep -rn "CHZ\|_is_chzzk" minint/` 0건 (테스트 제외).

### M2 — 다운로더 플러그인화 (M, 핸들러당 1파일)

- 사이트별 쿠키·Referer·API·후처리(mp3 변환 등)를 핸들러 안으로 격리.
  `chzzk_client.py`·`cookies.py` 분산 소비처 삭제, `handler.cookie_domains()` 단일 출처.
- `container.py`·`youtube_vod/live`·`chzzk.py`를 핸들러 메서드로 흡수 후 구 모듈 삭제.
- 수용: 치지직 mp3 후처리·유튜브 LIVE TS 경로가 핸들러 경유로 동일 산출물.
- 검증: 컨테이너별 실파일 1건씩 + 코덱 프로브.

### M3 — 미디어 단일리스트 전환 (L → S×2로 분할 권장: M3a 모델, M3b 옵션·네이밍)

- M3a: `task_model`·`dl_context`의 v/a 듀얼 삭제 → `variants/selected_ids`. `media.py` 코덱랭킹·`media_tables` 3폭 상수 삭제.
- M3b: `options.py` 셀렉터·merge 게이트를 `handler.build_options(variants)` 위임. `naming.py`를 미디어별 ext 테이블로.
- 수용: 기존 V/A pick·다운로드가 단일리스트 경로로 동일 동작. `grep "v_list\|a_list" minint/` 0건.
- 검증: pick/entry/spec 테스트 전량 + 수동 pick 1건.

### Checkpoint 2 (M2+M3)

- [ ] 사이트 지식의 `sites/` 밖 참조 0건, V/A 전용 심볼 0건.

### M4 — 카드 스키마 구동화 (M, 2~3파일)

- `cards/render.py` 단일 렌더러. `_spec_parts`·V/A 2열표·`_KIND_ROLE` 하드코딩 삭제.
  L2 = `fields[]` 순회, L3 = `determinate|indeterminate`, L4 = `actions[]`.
- 사이트 뱃지는 `tag_display` 1칸 유지. 미디어별 fields 선언은 핸들러가 제공 (카드가 모름).
- 수용: 기존 VOD/LIVE 카드 픽셀 동일 (trailing-space 제외) + 이미지용 fields 선언만으로 깨짐 없는 렌더.
- 검증: 카드 스냅샷 테스트 + 목업 IMAGE variants 렌더 1건.

### M5 — 증명 (S, 신규 코드만 — 이 마일스톤이 실패하면 M0~M4 설계 실패)

확장성의 정의: **신사이트·신미디어가 기존 파일 수정 없이 추가되는 것.**

- M5a 신사이트: `sites/<third>.py` 1파일 추가로 제3 사이트(예: twitch VOD) 분석→다운로드→카드 L1~L4 정상.
  기존 파일 수정 0건 (registry 등록 1줄 제외).
- M5b 신미디어: `MediaKind.IMAGE/GALLERY` + fields 선언으로 단일 이미지·갤러리(zip) 다운로드→카드 정상.
  `flatten` 탈락 분기·`.mp4` 고정 부활 금지.
- 수용: M5a·M5b 각 `신규파일 ≤3, 기존파일 수정 ≤1(등록줄)` + E2E 1건씩.
- 검증: 신규 테스트 + 실파일 확인. 초과 시 M1/M3 재설계로 회귀.

### M6 — 삭제·문서 마감 (S)

- 구 모듈·shim·re-export 삭제. `docs/architecture/` 갱신 1건 (본 보고서 링크).
- 수용: `pytest` 전량 + `ruff` clean + 아키텍처 문서-코드 불일치 0건.

---

## 3. 리스크·비목표

| 항목 | 판단 |
|---|---|
| 호환성 | 보장 안 함. DB·설정 마이그레이션 없음, 릴리스 전이므로 파기 허용 |
| YouTube-LIVE 오디오전용 레코더 개조 | 비목표 — M5 증명 후에 별건으로 (현행 `-c copy` TS 고정과 충돌, 선행 실측 필요) |
| 썸네일 합성 라이브/치지직 | 비목표 — 원천 URL 확보 전 착수 금지 (A-5b와 동일 사유) |
| God-object 분할(Phase G/X) | 본 프로그램과 직교 — M0~M6 중 main_window 손대기 금지, 카드 경계는 `cards/` 계약으로만 만남 |
| 성능 | M0~M6 계측 없음. M5 증명 후 tick/viewport 프로파일 1회만 |

## 4. DoD (전 마일스톤 공통)

1. 항목 착수 전 전수 grep → 수정 → `uv run pytest tests/ -q` + `uv run ruff check minint/ tests/` → 1 마일스톤 = 1 커밋.
2. 마일스톤마다 수용 기준의 실파일·실네트워크 1건 (sham 텍스트 단언만으로 닫기 금지).
3. 삭제 항목은 해당 마일스톤에서 `grep` 0건으로 증명하고 보고서에 커맨드 기록.
