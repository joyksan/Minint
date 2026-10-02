# ADR-009: 의존성 장부는 `dl_config.json`의 `deps` 하나뿐이다 (manifest 제거)

## Status
Accepted (구현 예정)

## Date
2026-09-29

## Context
`ProvisionManifest`가 `provision_manifest.json` 파일과 `dl_config.json`의 `deps`를
**둘 다** 읽고 **둘 다** 썼다. `config.py:274` 주석에 이미 적혀 있었다:

> SSOT — v3.12.7: 앱 상태 루트면 설정 파일(dl_config.json)의 `deps` 키를 읽는다.
> 이것이 단일 진실이다. provision_manifest.json은 **구(舊) 형식**으로 남겨두되,
> 설정에 deps가 없을 때만 fallback으로 읽는다.

`save()`도 `_is_state_root()`면 deps에 쓰고, 구 manifest 파일에도 쓴다 — 이중 기록.

**내가 이걸 몰랐다.** `is_stale`에 registry 대조를 추가하고 "죽은 파일을 보고 있다"고
진단했다. 실측으로 반박당했다:

```
provision_manifest.json의 ytdlp.install_path를 'yt-dlp/vanished'로 바꾸고
_check_deps_uncached() 실행 → 0.02초, 판정은 'yt-dlp/yt-dlp'
```
vs
```
dl_config.json의 deps.ytdlp.install_path를 'yt-dlp/vanished'로 바꾸고
ProvisionManifest.load() → 'yt-dlp/vanished' 로드됨, is_stale=True
```

**두 파일의 값이 같아서** manifest가 SSOT처럼 보였고, 그 가정 위에 작업을 쌓았다.

## Decision
1. **`dl_config.json`의 `deps`가 유일한 SSOT.** `provision_manifest.json`은 삭제.
2. **이력(history)을 완전히 제거한다.** `ComponentRecord.history`,
   `get_history()`, `__history__` 일괄 삭제.
3. **`last_check` / `last_full_update`를 제거한다** (dead field).

## 근거 — grep으로 확인한 사실

| 요소 | 상태 | 근거 |
|---|---|---|
| `last_check` | **읽는 곳 0** | `planner.py:355`가 쓰기만 함 |
| `last_full_update` | **읽는 곳 0** | `committer.py:69`가 쓰기만 함 |
| `get_history` | **읽는 곳 0** (테스트만) | `TestNoReaderYet`가 "읽는 로직은 P3"라고 명시 |
| `rollback`/`revert`/`downgrade` | **없음** | `test_no_rollback_api_exists`가 **없어야 함**을 고정 |

코드가 이미 답을 적어뒀다 — `get_history` docstring:
> **"쓰기 전용 장부의 읽기 accessor다."** 이 프로젝트에는 **되돌릴 파일이 없다**
> (의존성은 `~/.chzzktube`에만 있고 배포판에 동봉하지 않는다)

이력은 롤백용인데 **롤백할 파일이 없다.** 이력을 데이터로 남기는 것은
"되돌릴 곳이 있다"는 **거짓말**을 데이터 구조로 남기는 것이다.
`test_get_history_returns_records_not_paths`가 이걸 고정하고 있었다.

## Alternatives Considered

### 대안 A: manifest 파일 유지 (구 호환)
- 장점: 구버전 상태 호환
- **거부**: SSOT가 deps임이 이미 확정돼 있다. 이중 기록이 분열의 근원이다.
  실제로 내가 그 이중 기록 위에 잘못된 진단을 쌓았다.

### 대안 B: deps 제거, manifest 되살리기
- **거부**: v3.12.7이 의도적으로 반대 방향으로 갔다. 되돌리면 되돌릴 수 없는
  상태(배포판 동봉 제거)와 충돌한다.

### 대안 C: 이력만 남기고 파일 삭제
- **거부**: 사용자가 "이력까지 완전제거"로 명시. 되돌릴 파일이 없다.

## Consequences
- `ProvisionManifest`는 파일 I/O가 아니라 deps 딕셔너리 래퍼로 단순화된다
- `migrate_manifest_to_state()`는 1회성 마이그레이션이므로 **삭제 가능**
  (구버전 사용자에게는 필요하지만, 앱이 deps를 안 쓰고 있으면 전부 재수급됨 —
  판단 필요, 미결 항목으로 남김)
- 테스트 `test_manifest_history.py` 다수 삭제 필요

## 미결
- [ ] 구버전 사용자 마이그레이션 유지 여부 (파일 삭제 시 deps 없으면 전부 재수급)
- [ ] `migrate_manifest_to_state()` 삭제 timing — 한 번 배포하면 되돌릴 수 없다
- [ ] `TestNoReaderYet` 정리 (클래스 자체가 사라질 수 있음)

## 관련
- ADR-006: 경로 SSOT를 `MIRROR_REGISTRY`로 — manifest 의존을 제거하면
  판정 경로가 완전히 registry + deps로 정리된다
