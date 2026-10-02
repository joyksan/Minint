# 미결 사항 — 2026-09-29

> 결정된 것 → `docs/decisions/ADR-*.md`
> 이 문서는 **아직 결정하지 않은 것**과 **내가 틀렸던 것**의 목록이다.
> 다음 세션이 여기부터 읽으면 된다.

---

## A. 착수 순서 (사용자 확정)

```
P3-15a (전수·단일경로) ✅
  → P3-15b (임베드 7곳 → subprocess)
    → P3-15c (pyproject 의존 제거)
      → P3-15d (POT 플러그인 배선)
        → P3-11 (폴더 구조 완전 통일)
          → P3-9 (판정 SSOT) → P3-10 (TUI 4경로)
          → P3-13 (죽은 분기) → P3-12 (CI 락) → P3-14 (보안)
```

**선행 조건**
- P3-15b는 P3-15d의 전제 (바이너리가 있어야 플러그인 로더가 동작)
- P3-15d는 P3-11의 전제 (플러그인 위치가 `yt-dlp/yt-dlp-plugins/`로 확정돼야
  폴더 구조를 확정할 수 있다)
- ADR-009(manifest 제거)는 P3-9와 함께 처리하는 게 좋음 — 판정 경로를
  완전히 정리함

---

## B. P3-15b — subprocess 계약 (가장 큰 미결)

### 결정되지 않은 것
- [ ] **프로세스 수명주기** — spawn → stdout/stderr 스트리밍 → 종료 대기 →
      강제 종료 조건
- [ ] **진행 파싱** — `--newline` 출력 형식 → 기존 `PROGRESS` 이벤트 규격으로
      매핑. 속도 절단(gauge) 규칙이 이미 있으므로 그것을 따라야 한다
- [ ] **오류 분류** — `DownloadError` 예외 → stderr 문자열 → `ErrorCode`.
      **문자열 추측 금지.** `ERROR_PATTERNS` 같은 단일 표를 두되
      "문자열이 아니라 정규화된 코드"로 만들어야 heal이 재수급을 결정할 수 있다
- [ ] **`--dump-single-json` / `--print-json` 선택** — 분석 경로는 `--dump-json`,
      다운로드 경로는 진행 출력 필요. 서로 다른 호출이 될 수 있음
- [ ] **live_recorder 상주 프로세스** — 지속 녹화라 spawn 패턴이 다른 6곳과 다름.
      재시작·누적 녹화·중단 처리 계약 필요
- [ ] **쿠키 위임** — `ui/dialogs.py:226`의 `import yt_dlp.cookies`를
      `--cookies-from-browser`로 대체. 브라우저 탐지 책임이 yt-dlp로 이동
- [ ] **분석(analyze) vs 다운로드(download) 경로 분리** — 같은 opts를
      4곳에서 번역할지, 공용 어댑터로 감쌀지

### 위험 (예상보다 큼)
| 위험 | 설명 |
|---|---|
| stderr 파싱 | `DownloadError` 판정을 문자열로 대체 → **오판 위험** |
| 쿠키 | 브라우저 탐지 책임 이동. 실패 메시지가 yt-dlp 포맷으로 나온다 |
| 상주 프로세스 | `live_recorder`는 지속 실행 — 실패해도 앱이 죽지 않아야 한다 |

---

## C. P3-15d — POT 플러그인

- [ ] **플러그인 배포 방식** — 수급 zip(`ComponentSpec` 항목 추가) / 직접 작성.
      exe 옆 `yt-dlp/yt-dlp-plugins/`에 어떻게 배치하는가
- [ ] **spec의 조용한 실패 제거** — `_plugin_dir() is None`일 때 경고 출력.
      지금은 "동봉한다"는 주석과 실제 빌드 결과가 다르다 (선행 작업)
- [ ] **플러그인 부재 시 폴백** — HTTP 직접 주입을 남길지, 실패를 명시할지.
      **플러그인은 최적이지 전제조건이 아니다**
- [ ] **이중 주입 차단** — 지금 `po_client`이 직접 HTTP를 부른다. 배선하면
      같은 서버에 두 경로가 붙어 토큰 충돌. `clean_stale_plugin()`도 자기 자신을
      지우므로 삭제 대상
- [ ] **Windows 검증** — exe 옆 플러그인 경로가 실제로 로드되는지
      **아직 실행으로 확인하지 않았다**
- [ ] **이벤트 배선** — 플러그인 미로딩 감지 → `POTManager`가 서버 기동 →
      1회 재시도. 기존 `pot_retry_pending` 재활용 (새 상태 변수 만들지 말 것)

---

## D. ADR-009 — manifest 제거

- [ ] **구버전 사용자 마이그레이션 유지 여부** — `provision_manifest.json`을
      지우면 deps가 없는 구사용자는 **전부 재수급**된다(1시간 이상).
      `migrate_manifest_to_state()`를 한 번 더 배포할지
- [ ] **삭제 timing** — 한 번 배포하면 되돌릴 수 없다. 버전 게이트 필요
- [ ] **`TestNoReaderYet` 정리** — 클래스 자체가 사라질 수 있음

---

## E. P3-11 — 폴더 구조 (yt-dlp는 이미 완료)

| 컴포넌트 | 현재 | 목표 | 상태 |
|---|---|---|---|
| ffmpeg | `ffmpeg/bin/{ffmpeg,ffprobe}` | `ffmpeg/{ffmpeg,ffprobe}` | 미완 |
| yt-dlp | `yt-dlp/yt-dlp` | **완료** (P3-15a) | ✅ |
| node | `node/{bin,lib}` | **유지** (tarball 구조 — 예외) | 유지 |
| bgutil | `bgutil-ytdlp-pot-provider/` | `bgutil/` | 미완 |

- [ ] `resolver.py`의 ffmpeg·bgutil `install_rel_path` 수정
- [ ] `component_intact`의 `_ROOT_MARKER` 갱신 (ffmpeg가 평탄해지므로)
- [ ] bgutil 이름 변경의 파급 — `MIRROR_REGISTRY` 키 `"bgutil"`은 그대로 두고
      값만 바꾸는가

---

## F. P3-9 / P3-10 (순서 뒤)

- [ ] **P3-9 판정 SSOT** — 4개 의존성 판정을 하나로. ADR-006에서 경로는 정리됐고
      무결성은 `component_intact`가 담당한다. 남은 것은 "판정을 언제 부르는가"
- [ ] **P3-10 TUI 4경로 통합** — 같은 상태를 4경로가 4가지 말로 한다:
      `node repaired`(스모크 해제)와 `update failed`(heal)가 **동시에** 표시됨
- [ ] **P3-13 죽은 분기** — `ensure_yt_dlp`/`yt_dlp_ok`/`upgrade_yt_dlp`가
      **호출처 0**임을 확인했다(ADR-007). `last_check`/`last_full_update`도 dead
- [ ] **P3-12 CI 락** — `uv sync --group dev`가 락파일을 갱신한다.
      `--frozen`으로 강제
- [ ] **P3-14 보안** — 미착수

---

## G. 성능 (이번 세션에 발견)

- [x] **`yt_dlp_version`이 12초 걸린다** — **ADR-015로 해소.** 원인은 macOS
      provenance xattr나 PlugInKit가 **아니라 PyInstaller onefile 부팅**이었다
      (서명 검증 0.1초, xattr 제거·재서명 모두 무변화 ±0.2초로 반증).
      real 11.60 / user 0.70 / sys 0.30 = 10.6초는 I/O 대기. 같은 버전 순수
      Python은 0.48초. **정식 인증서 구매는 이 지연에 기여하지 않는다.**
- [x] **probe는 기동 경로에서 반복 호출된다** — ADR-009에서 probe 제거로 이미
      해소(L0 fast-path + fallback 미probe)
- [ ] **onefile 대체 (11.7초 → 0.5초)** — ADR-015 대안 C. binary-only 사용자
      계약과 부딪혀 보류. 계약 의도("판정=실행")를 지키는지가 설계 핵심.
- [ ] **opts_to_args() 유실** — extractor_args(PO 토큰·매니페스트 스킵)·
      po_token·visitor_data·js_runtimes가 CLI로 전달되지 않는다(조용히 증발).
      `_APP_ONLY` 폐기가 아니라 **유실**이라 F12에도 안 남음. 정합성 결함.

---

## H. 내가 틀렸던 것 (다시 하지 말 것)

| 실수 | 교훈 |
|---|---|
| 우선순위 폴백을 "고정"으로 제시 | **증상을 고친 것.** 원인(정답이 여러 개)은 그대로 |
| registry 키를 폴더명으로 읽음 | 키=내부 식별자, `install_rel_path`=실제 경로 |
| 플러그인이 "존재하지 않는다"고 단정 | `pyproject`만 보고 판단. **수급 대상은 pip에 없다** |
| manifest가 SSOT라고 가정 | 두 파일 값이 같아서. **변경해서 반응을 봐야 한다** |
| `main.js`가 "없다"고 보고 | 앱을 실행하기 전 상태였다. **ready 상태에서 봐야 한다** |
| `timeout=30`이 "고쳐졌다"고 결론 | 호출부가 dead code였다. **grep으로 호출처를 확인해야 한다** |
| 테스트가 10을 하드코딩 | 상수를 올려도 조용히 통과. **코드를 참조해야 한다** |

---

## I. 언어 규칙 (사용자 확정)

- TUI / F12 런타임 문자열: **영어 미니멀**
- CHANGELOG / HANDOVER / 추적성 주석: **한국어**
- `logs/` 보존
