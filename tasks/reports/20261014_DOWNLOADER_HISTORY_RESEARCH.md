# 다운로더 다운로드 히스토리 보존 방식 조사 (2026-10-14)

> 대상: Hitomi Downloader · yt-dlp (`--download-archive`) · JDownloader2 · N_m3u8DL-RE · gallery-dl · Lux/you-get/annie.
> 1차 자료(공식 문서·소스코드·릴리즈노트) 우선. 각 주장에 출처 URL 인용.
> 핵심 선행 발견: 지시문의 `https://github.com/Kurtawski/Hitomi-Downloader`는 존재하지 않음(404, 해당 유저 없음).
> 실제 프로젝트는 `KurtBestor/Hitomi-Downloader`이며 현재 DMCA로 접근 차단(451) 상태. 아래 §1 상술.

## 1. Hitomi Downloader (KurtBestor) — 코어는 클로즈드, 행위 증거로 복원

| 항목 | 내용 |
|---|---|
| 저장소 상태 | `Kurtawski/Hitomi-Downloader` → 404 (사용자 `Kurtawski` 자체가 없음, GitHub API `Not Found`). 실제 원본 `KurtBestor/Hitomi-Downloader` → 451 Repository access blocked (DMCA). 잔재: `fp08/Hitomi-Downloader-issues`(구 이슈 트래커, 본문에서 `KurtBestor` 링크), 미러 `huaruitech/Hitomi-Downloader` |
| 완료 기록 위치 | **`*.ini` 설정 파일** (포터블, 실행 파일 경로). 작업 목록+설정을 통째로 저장. UTF-8 통일 (#1533) |
| 보관 상한 | **작업 목록 총량 cap: 50,000개 (#5655) → 100,000개 (#6488)**. 완료분 별도 cap 없음. Eviction 정책 없음 — 상한은 하드 리밋 |
| UI/저장소 분리 | **분리 안 함 (단일 모델)**. UI 작업 목록 자체가 영속 상태. `File - Save [Ctrl+S]` 명시 저장 + `Save & Quit`/`Quit`(저장 안 함) 선택 + OS 종료 시 자동 저장 (#1197) + 비정상 종료 시 복구 (#598). 실행 시 "가장 최근 저장 상태"로 복원 |
| 중복방지 겸용 | 예. 리스트 멤버십이 곧 히스토리: `dup:` 필터로 중복 작업 조회, 파일명 중복 처리, Searcher `done:o`/`done:x`(다운로드済/未 갤러리 표시) |
| 완료 삭제 정책 | **수동**: 우클릭 `Remove all complete tasks` (locked 제외). 자동 삭제 없음. 상태 색상: 연회색 대기/읽기중, 진회색 다운로드중, **녹색 완료**, 주황 불완전, 빨강 실패 |

근거:
- 프로젝트 설명 "Desktop utility to download images/videos/music/text from various websites" — https://github.com/KurtBestor/Hitomi-Downloader (Wayback 2026-03-29 스냅샷 http://web.archive.org/web/20260329141519/https://github.com/KurtBestor/Hitomi-Downloader )
- 소스 한계: 공개 repo는 `src/extractor/*_downloader.py`(사이트별 유저 스크립트, `from utils import Downloader`로 **클로즈드 코어** 호출), `translation/`, `imgs/`만 포함 — 미러 https://github.com/huaruitech/Hitomi-Downloader (`src/` 아래 `extractor/`만 존재) 로 확인. 즉 **작업목록 영속 코드는 공개 소스에 없음**. 아래는 행위 문서(help/changelog, Wayback raw) 기준
- `translation/help_en.html`: "Save the preferences and tasks currently added. File - Save [Ctrl+S]", "Remove all complete tasks which are not locked", "Save & Quit : Quit with saving settings and currently added lists / Quit : Quit without saving / When launching the app, it starts with the most recent saved state", task colors, `dup:`/`done:o`/`done:x` 필터 — https://raw.githubusercontent.com/KurtBestor/Hitomi-Downloader/ (commit `4f93427` 기준, via web.archive.org)
- `translation/changelog_ko.txt`: "작업 목록 제한 100,000 개로 늘림 (#6488)", "작업 목록 제한 50,000 개로 늘림 (#5655)", "설정 파일 (*.ini) … UTF-8 로 통일 (#1533)", "컴퓨터 종료 시 자동으로 저장하고 종료 (#1197)", "설정 저장 중 예기치 않게 종료 된 경우에, 다시 실행할 때 설정 파일 복구 (#598)" — 동일 commit 기준, via web.archive.org
- README 기능 목록(Simple UI, Portable, Clipboard monitor 등) — https://github.com/KurtBestor/Hitomi-Downloader (Wayback)

## 2. yt-dlp `--download-archive`

| 항목 | 내용 |
|---|---|
| 기록 위치 | **사용자가 지정한 일반 텍스트 파일** 1줄=1건. 형식 `"<extractor> <video_id>"` 소문자 (예: `youtube abc123`) |
| 상한 | **없음. 무제한 append, eviction 없음.** 삭제=사용자가 파일 직접 편집 |
| UI/저장소 분리 | 해당 없음(CLI). 구조는 **디스크 전체 + 메모리 전체 미러**: 시작 시 파일 전량을 `set`으로 preload → `in_download_archive()`로 skip 판정 → 성공 시 파일 append + set 추가 |
| 중복방지 겸용 | **예. 그것이 본 기능.** 아카이브에 있으면 다운로드 스킵. `--break-on-existing`는 아카이브 적중 시 전체 중단(증분 크롤링용), `--break-per-input`로 입력별 리셋. `--force-write-download-archive`는 스킵/실패분도 기록 |

근거 (소스):
- `YoutubeDL.preload_download_archive` (set preload, ENOENT면 빈 집합), `in_download_archive`, `record_download_archive`(`locked_file(fn,'a')` append) — https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/YoutubeDL.py
- `make_archive_id`: `f'{ie_key.lower()} {video_id}'` — https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/utils/_utils.py
- 공식 문서: "`--download-archive FILE — Download only videos not listed in the archive file. Record the IDs of all downloaded videos in it`", `--break-on-existing` 설명 — https://github.com/yt-dlp/yt-dlp/blob/master/README.md

## 3. gallery-dl `--download-archive` / `archive` 설정

| 항목 | 내용 |
|---|---|
| 기록 위치 | **SQLite 파일** (또는 `postgres://` URI). 테이블 `archive(entry TEXT PRIMARY KEY) WITHOUT ROWID`, `INSERT OR IGNORE`. 키 형식은 `archive-format` 설정(기본 extractor별 `category/id` 조합) |
| 상한 | **없음. 무제한, eviction 없음.** 수동 삭제만 |
| UI/저장소 분리 | 해당 없음(CLI). 변형으로 **`mode:memory`**: 실행 중엔 메모리 set에 모아 `finalize()` 때 일괄 flush(100건↑면 executemany) — 디스크 I/O 절감용, 표시 분리 아님 |
| 중복방지 겸용 | **예.** 다운로드 전 `check()` 적중 시 스킵, 성공 후 `add()`. `--download-archive FILE` = CLI 단축 지정. (`--cache-file` sqlite는 별도 — 로그인 세션/쿠키용) |

근거 (소스):
- `gallery_dl/archive.py` `DownloadArchive`/`DownloadArchiveMemory`/`DownloadArchivePostgresql` 전문 — https://github.com/mikf/gallery-dl/blob/master/gallery_dl/archive.py
- 호출부: `job.py` (`archive.check(kwdict)` → skip, 성공 후 `archive.add(kwdict)`, 종료 시 `finalize()/close()`) — https://github.com/mikf/gallery-dl/blob/master/gallery_dl/job.py
- 옵션 문서: "`--download-archive FILE — Record successfully downloaded files in FILE and skip downloading any file already in it`", "`--cache-file PATH — Use PATH as cache file`" — https://github.com/mikf/gallery-dl/blob/master/docs/options.md

## 4. JDownloader2

| 항목 | 내용 |
|---|---|
| 기록 위치 | **`cfg/downloadList[N].zip`** — FilePackage/DownloadLink 객체 통째를 JSON 직렬화 저장. 설정(`cfg/*.json`)과 같은 디렉토리 |
| 상한 | **엔트리 수 cap 없음.** 있는 것은 **세대 rotation**: `KeepXOldLists` 기본 **5** (0–20) — 오래된 리스트 백업 파일 유지 개수. 종료/주기 저장, 시작 시 자동 로드 |
| UI/저장소 분리 | **분리 안 함 (단일 모델)**. Downloads 탭 목록 자체가 영속 상태. 완료 항목도 리스트에 잔류(체크 표시) 후 재시작 복원 |
| 중복방지 겸용 | **아님.** 중복 처리는 LinkGrabber 수집 시점의 리스트 기반 판정. 영속 아카이브를 재다운 방지에 쓰지 않음(yt-dlp/gallery-dl과 반대) |
| 완료 삭제 정책 | 기본 **삭제 안 함**. `CleanupAfterDownloadAction` (기본 `NEVER`) 설정 시 완료 링크/패키지 자동 제거. 그 외 수동 정리 + 시작 시 `CleanupOnStartup` |

근거 (소스, 공식 SVN 미러):
- `DownloadController.java`: `^downloadList.*?\.zip$` 탐색→로드(≈L434–541), `JSonStorage.getMapper().writeObject` 저장 + `keepXOld` 초과분 삭제(≈L1021–1190), `CleanupOnStartup` 시 Finished 제거(≈L979) — https://github.com/mirror/jdownloader/blob/master/src/jd/controlling/downloadcontroller/DownloadController.java
- `GeneralSettings.java`: `getCleanupAfterDownloadAction()` (기본 `NEVER`, "Configure when finished links/packages should be automatically removed"), `getKeepXOldLists()` (기본 5, "Keep max X old lists on disk") — https://github.com/mirror/jdownloader/blob/master/src/org/jdownloader/settings/GeneralSettings.java

## 5. N_m3u8DL-RE

| 항목 | 내용 |
|---|---|
| 기록 위치 | **중앙 히스토리 없음.** 실행별 텍스트 로그 `Logs/*.log`만 (`--log-file-path` 지정 가능, `--no-log`로 끔) |
| 상한/eviction | 해당 없음 (기록 자체가 없음) |
| UI/저장소 분리 | 해당 없음(CLI 단일 실행 모델) |
| 중복방지 겸용 | **아님.** 같은 URL 재실행 시 재다운로드. 이어받기는 세그먼트 캐시 수준이지 히스토리 기반이 아님 |

근거 (소스):
- `Logger.cs`: `InitLogFile()` → `Logs` 디렉토리에 타임스탬프 `.log` 생성(`ClaimAutoLogFile`), append 기록 — https://github.com/nilaoda/N_m3u8DL-RE/blob/master/src/N_m3u8DL-RE.Common/Log/Logger.cs
- 옵션 문서: `--log-file-path`, `--no-log`, `--log-level` — https://github.com/nilaoda/N_m3u8DL-RE/blob/master/README.md

## 6. Lux / you-get / annie

| 항목 | 내용 |
|---|---|
| 기록 위치 | **셋 다 없음.** 다운로드 히스토리를 어디에도 남기지 않음 |
| you-get | sqlite 언급은 **쿠키 import**(`cookies.sqlite` 읽기) 한 곳뿐. `common.py`에 history/archive/record 개념 없음 — https://github.com/soimort/you-get/blob/master/src/you_get/common.py |
| Lux | `app.go`의 json은 `--json`(추출 결과 stdout 출력) 옵션용. 영속 저장 코드 없음 — https://github.com/iawia002/lux/blob/master/app/app.go |
| annie | **Lux로 개명됨.** `iawia002/annie` repo가 현재 Lux README를 서빙 ("Lux … Let there be Lux!"). 별개 도구가 아니라 동일 계보 |

## 종합 비교표

| 다운로더 | 저장 형식 | cap | eviction | UI/저장소 분리 | 중복방지 겸용 | 재시작 복원 |
|---|---|---|---|---|---|---|
| Hitomi DL | `*.ini` (전체 작업+설정) | 목록 총 100,000건 | 없음 (수동 `Remove all complete`) | × 단일모델 | ○ (리스트=`dup:`/`done:`) | ○ (최근 저장 상태) |
| yt-dlp | txt 1줄=ID | 무제한 | 없음 (수동 편집) | — (CLI, mem 전체미러) | ○ (본기능) | ○ (preload) |
| gallery-dl | sqlite/postgres | 무제한 | 없음 (수동) | — (CLI, memory모드는 flush 지연) | ○ (본기능) | ○ |
| JDownloader2 | `cfg/downloadList[N].zip` JSON | 세대 5개만 (엔트리 무제한) | 조건부 자동 (`NEVER` 기본) | × 단일모델 | × | ○ (자동 저장/로드) |
| N_m3u8DL-RE | 실행별 `Logs/*.log` | — | — | — | × | × |
| Lux/you-get/annie | 없음 | — | — | — | × | × |

**패턴:** GUI형(Hitomi, JD2)은 "UI 목록=영속 상태, 완료 잔류, 삭제는 수동이 기본"으로 수렴. CLI형(yt-dlp, gallery-dl)은 "ID 아카이브 무제한 + 중복방지 겸용"으로 수렴. **어느 누구도 완료 히스토리에 LRU eviction을 쓰지 않음.** cap이 있는 유일 사례(Hitomi 10만)는 전체 목록 하드리밋이지 완료분 prune이 아님. 자동삭제(JD2 cleanup)는 기본 OFF.

## Minint 적용 제안 (P-6 cap 결정용)

전제 (`tasks/todo.md`): 현안은 "완료분 200 LRU prune"의 사용자 게이트. 위 조사 결과는 **LRU-200에 대한 외부 선례가 전무**함을 시사.

### 안 1 (推奨): 무제한 SQLite 아카이브 + UI 표시 상한 분리 — gallery-dl형을 GUI에 맞게

- 완료 ID는 `archive(entry TEXT PRIMARY KEY)` sqlite에 **무제한 영속** (중복방지 겸용 — enqueue 시 `check()`로 재다운 스킵).
- UI 목록에만 표시 상한(예: 완료 섹션 5,000건 윈도우 + "모두 보기/삭제" 동선). **저장소와 표시를 분리**하므로 prune이 데이터 손실이 아님.
- 삭제는 수동 일괄(`Remove all complete`, Hitomi식, locked 제외) + JD2식 `auto_remove_finished` 토글(기본 OFF).
- P-6의 "200 LRU"는 폐기: 200은 조사 대상 그 누구의 수량감과도 맞지 않음(Hitomi 10만, 나머지 무제한). LRU는 "사용자가 완료 증거를 잃는" 방식으로 UX 반발이 큼.

### 안 2 (차선, 최소diff): 단일 JSON 상태 + 총량 cap + 수동 정리 — Hitomi형

- 현 구조 유지前提: 전체 작업 목록을 단일 파일에 저장, 총량 cap만 둠(예: 50,000 — Hitomi 10만의 절반, Minint 규모 감안).
- 완료분 별도 prune 없음. 대신 완료 일괄삭제 버튼 + 설정 토글(기본 OFF).
- 구현 1줄~수줄이면 끝나 ponytail-ultra 적합. 단, 파일肥大 시 gallery-dl형(안 1)으로 이행하는 `ponytail:` 주석을 남길 것.

### 안 3 (절대 비권장 — 기록용): 완료분 200 LRU prune 유지

- 선례 0건. 200건 초과 시 사용자의 완료 증거가 조용히 증발 → "받았는데 목록에 없음" 문의를 유발. 채택 시 반드시 토글+기본 OFF로.
