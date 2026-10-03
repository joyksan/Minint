"""파괴 주입으로 실측한 결함 — 복원을 설계로 대체하지 않는다.

[왜 이 파일이 있는가]
문서 리뷰로는 이 결함을 못 찾는다. "downloads/ 정리를 한다"는 문장만 보면
정상이다. 문제는 **두 워커 스레드가 같은 디렉터리를 공유**한다는 것이며,
그것은 실행시켜야 보인다.

[실측 재현 — 2026-09-29, 실제 앱 기동]
`<앱 상태 루트>/node/bin/node` (112MB) 하나만 삭제하고 앱을 띄웠다:
    02:26:39  ffmpeg missing — restoring          ← POTManager heal 시작
    02:26:39  HTTP GET formulae.brew.sh/...       ← 다운로드 시작
    02:26:40  tar -xzf ffmpeg.tar.gz -C ...      ← 성공
    02:26:10  install failed: FileNotFoundError:
              /Users/jskim/Library/Application Support/Minint/downloads/ffmpeg
    02:26:10  deps fail (ffmpeg) → check network
그리고 **25초 동안 아무것도 복구되지 않았다.**

[근본 — downloads/ 공유 디렉터리 경쟁]
두 경로가 동시에 같은 디렉터리를 쓴다:
    UpdateWorker(500ms)  → ensure_all() → commit() → rmtree(downloads/)  ← 전체 삭제
    POTManager(700ms)    → _repair_broken_runtimes() → ensure_ffmpeg()  ← 여기에 쓰는 중
두 타이머는 `MainWindow.__init__`에서 200ms 간격으로 걸린다(QTimer 500/700).
`Committer.commit()`은 plan을 **개별 commit하지 않고 마지막에 한 번**이라,
"내 다운로드가 끝나기 전에 남의 commit이 전부 지워버린다"가 가능하다.

[왜 지금까지 안 드러났나]
정상 경로에서는 `ensure_ffmpeg()`가 `ffmpeg_exe()`를 찾으면 즉시 반환하므로
경쟁이 없다. **손상 상태에서만** heal이 실행되므로, 진짜로 손상된 사용자만
만나는 버그다. 테스트는 tmp 디렉터리에서 한 번에 한 경로만 실행하므로
재현하지 못했다.
"""
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from minint.infra.provisioning import committer
from minint.infra.provisioning import manifest as mf
from minint.infra.provisioning.manifest import ProvisionManifest


def _rec(name, version, install_path="bin/x", sha="") -> "object":
    from minint.infra.provisioning.manifest import ComponentRecord

    return ComponentRecord(
        name=name,
        version=version,
        source="github",
        mirror="github",
        install_path=install_path,
        verified_at=1.0,
        verify_version=version,
        sha256=sha,
    )


def _payload(base: Path, component: str, size: int = 4096) -> Path:
    """`downloads/<component>` 페이로드를 만든다 — 실제 레이아웃.

    [실측] `executor.provision`은 `dest = base_dir/"downloads"/component`
    를 **dest 파일 경로**로 쓴다. `dest.parent.mkdir(...)`만 하므로
    `downloads/<component>/` 같은 디렉터리는 만들지 않는다 — 즉 실제로
    존재하는 것은 **파일** 하나다.

    [왜 이걸 고정했나] 첫 픽스처는 `downloads/ytdlp`을 파일로 만들었는데
    커밋터가 `rmtree(파일)`을 하려다 조용히 실패해, "자기 것인데 안 지워짐"
    이라는 **거짓 실패**가 났다. 실제로는 `rmtree(파일)`이
    `ignore_errors=True`로 예외를 삼키고 아무것도 하지 않는다 — 정리
    코드가 있는 것처럼 보이지만 동작하지 않는 상태였다.
    """
    p = base / "downloads" / component
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * size)
    return p


def _committer(base: Path):
    c = committer.Committer(base)
    c.base_dir = base
    c._refresh_overlay = lambda: None
    c._refresh_path = lambda: None
    return c


def _plan(component: str):
    return type("P", (), {"component": component})()


def _state(tmp_path: Path, component: str, install_path: str,
           version: str, files: dict) -> Path:
    """manifest에 기록된 컴포넌트 + 실제 파일 트리를 만든다.

    [P3-8] 현실 레이아웃을 만든다 — 판정이 `bin/`과 `lib/`을 함께 보므로
    가짜 형태(`ffmpeg/ffmpeg`)로 만들면 영영 불완전으로 판정된다.
    """
    for rel in files:
        p = tmp_path / install_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    rec = mf.ComponentRecord(
        name=component, version=version, source="t", mirror="t",
        install_path=install_path, verified_at=1.0, verify_version=version,
    )
    (tmp_path / "provision_manifest.json").write_text(
        json.dumps({"schema_version": 1, "components": {component: asdict(rec)}}),
        encoding="utf-8",
    )
    return tmp_path


class TestIsStaleAnswersNeedsRefetchNotIntegrity:
    """[P3-8에서 설계가 바뀌어 단언도 고쳤다]

    P3-4에서 이 자리에 이렇게 썼다:
        "node/bin/node가 없는데 is_stale=False — 존재만 보고 '신선함'으로
         통과해 재수급이 생략된다"

    그 주장이 **틀렸다.** `is_stale`의 질문은 "다시 받을 필요가 있는가"이고
    `node/` 루트 디렉터리는 살아 있으므로 답은 "필요 없다"가 맞다.
    "쓸 수 있는가"를 묻는 곳은 `component_intact`다(P3-8).

    [왜 is_stale은 느슨해야 하는가]
    여기까지 무결성을 보면 Homebrew bottle 배치
    (`ffmpeg/Cellar/ffmpeg/9.0.2/bin/`)에서 루트를 못 찾아
    **매 기동 20MB를 다시 받는 무한 재수급**이 된다.
    느슨함은 heal이 메운다: 무결성 판정 실패 → deps FAIL → 실제 재수급.

    [원래 고쳐야 했던 것 — 실측 재현]
    `rm node/bin/node` 후 앱 기동:
        02:32:52  resolved node: v22.23.3      ← 조회 성공
        02:32:53  queue download: ffmpeg       ← ffmpeg만 큐에 들어감
                  ★ node의 queue download 줄이 없음
        45초 동안 node가 복구되지 않았다
    즉 고쳐야 했던 것은 `is_stale`이 아니라
    **check_deps가 ffmpeg만 재수급하고 node는 건너뛰는 것**이었다.
    지금은 `component_intact`가 두 판정의 공통 기준이라 어느 경로로
    들어와도 같은 답을 낸다.
    """

    def test_is_stale_stays_loose_by_design(self, tmp_path):
        """[설계 고정] is_stale은 내부 실체를 재판정하지 않는다."""
        _state(tmp_path, "node", "node", "v22.23.3", {"bin/node": ""})
        m = ProvisionManifest.load(tmp_path)

        assert not m.is_stale("node", "v22.23.3", base_dir=tmp_path), (
            "is_stale이 내부까지 보면 Cellar 배치에서 무한 재수급이 된다"
        )

    def test_component_intact_triggers_refetch_for_missing_npm(self, tmp_path):
        """[핵심] 재수급을 유발하는 건 `component_intact`의 실패다."""
        _state(tmp_path, "node", "node", "v22.23.3", {"bin/node": ""})
        exe = tmp_path / "node" / "bin" / "node"

        assert not mf.component_intact("node", exe), (
            "node 바이너리만 남고 npm이 없는데 '정상'이다 — heal이 안 트리거된다"
        )

    def test_component_intact_triggers_refetch_for_missing_ffprobe(self, tmp_path):
        _state(tmp_path, "ffmpeg", "ffmpeg", "9.0.2", {"bin/ffmpeg": ""})
        exe = tmp_path / "ffmpeg" / "bin" / "ffmpeg"

        assert not mf.component_intact("ffmpeg", exe)

    def test_yt_dlp_still_detected(self, tmp_path):
        """yt-dlp은 파일 경로라 원래대로 잡힌다 — 회귀 없음 확인."""
        _state(tmp_path, "ytdlp", "bin/yt-dlp", "2026.08.19", {})
        m = ProvisionManifest.load(tmp_path)

        assert m.is_stale("ytdlp", "2026.08.19", base_dir=tmp_path)


class TestDownloadsDirIsNotShared:
    """[재현] `downloads/`를 서로 다른 워커가 공유하면 안 된다."""

    def test_committer_does_not_wipe_shared_downloads(self, tmp_path):
        """커밋터의 정리로 다른 워커의 다운로드가 사라진다.

        실제로 관측된 실패 (2026-09-29):
            install failed: FileNotFoundError:
            /Users/jskim/Library/Application Support/Minint/downloads/ffmpeg
        다운로드가 끝난 직후 커밋터가 `rmtree(downloads/)`를 하므로
        추출 시작 전에 파일이 사라진다.
        """
        base = tmp_path / "state"
        mine = _payload(base, "ffmpeg")  # POTManager heal이 받은 것

        # ytdlp만 커밋한 상황 — ffmpeg은 남의 소유물이다
        _committer(base).commit(plans=[_plan("ytdlp")], results=[])

        assert mine.exists(), (
            "커밋터가 다른 워커의 다운로드 디렉터리를 지웠다 — "
            "추출이 시작되기 전에 파일이 사라진다 (실측 재현)"
        )

    def test_committer_cleans_its_own_downloads(self, tmp_path):
        """[보완] 자기 호출이 만든 파일은 치운다 — 정리를 안 하면 잔여한다.

        앞 테스트가 "남겨둔다"만 요구하면 잔해를 놓친다. 실제로 정리
        책임이 있는 경로도 함께 고정한다.

        [이 테스트가 잡은 것] 첫 수정은 `rmtree(downloads/<component>)`였는데
        **파일에선 동작하지 않는다**(ignore_errors로 조용히 실패). 즉
        정리가 있는 것처럼 보이지만 아무것도 안 하는 상태였다. 파일과
        디렉터리 양쪽을 모두 처리하도록 고쳤다.
        """
        base = tmp_path / "state"
        mine = _payload(base, "ytdlp")

        _committer(base).commit(plans=[_plan("ytdlp")], results=[])

        assert not mine.exists(), "자기 호출이 만든 다운로드는 치워야 한다"


class TestManualRetryPathExists:
    """[관측] 자동 복구가 실패해도 수동 경로가 남아야 한다.

    실제 화면 캡처(2026-09-29): 헤더에 `↵ Retry Setup`이 **있었다**
    (내가 처음엔 사라졌다고 읽었으나 다시 보니 존재한다 — 첫 캡처의
    `Start`는 손상 *직전* 상태고, 두 번째 캡처의 `Retry Setup`이
    deps 실패 후 상태다).

    [왜 이 계약을 고정하는가] 자동 복구가 실패했을 때 사용자가 남는
    경로가 이것 하나뿐이다. 이게 사라지면 사용자는 재시도 방법 없이
    앱을 닫을 수밖에 없다.
    """

    def test_retry_setup_path_exists_in_ui(self):
        from minint.ui.components import action_bar

        src = Path(action_bar.__file__).read_text(encoding="utf-8")
        assert "Retry Setup" in src, (
            "자동 복구 실패 후 수동 재시도 경로가 없다 — 사용자가 막힌다"
        )
