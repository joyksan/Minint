"""원자적 교체 계약 — 교체가 실패해도 이전 버전은 반드시 살아있어야 한다.

[왜 이 계약이 필요한가 — 실측 2026-09-28]
`executor._promote_extracted_binaries`의 node·bgutil 분기는 **제자리 교체**
였다:

    for item in src_dir.iterdir():
        dest_item = target_dest / item.name
        if dest_item.exists():
            shutil.rmtree(dest_item)      # ← 여기서 이전 버전이 사라진다
        shutil.move(item, dest_item)      # ← 여기까지 죽으면 둘 다 없는 상태

구멍이 셋이다:
  ① **rmtree 직후 죽으면 이전 버전 영구 소실** — 되돌릴 단위가 디스크에 없다
  ② 노드가 `lib/node_modules/npm` 수천 개를 항목별로 옮기므로 창이 수십 초
     — 그동안 앱이 죽거나 전원이 나가지 않으면 node가 **아예 없는** 상태
  ③ 부분 교체 상태(node는 갱신, bgutil은 구버전)가 관측 가능하다 —
     다음 기동이 "정상"으로 오판한다

`ffmpeg`만 `components._atomic_install`의 incoming → backup → replace
패턴을 쓰고 있었다. 즉 **동일 작업에 원자 교체 1개와 제자리 교체 2개**가
공존했다. 이 테스트는 node·bgutil에도 같은 계약을 강제한다.

[검증 전략 — 실패 주입]
"문제가 없다"는 테스트는 아무것도 증명하지 않는다. 이 파일은
**교체를 실제로 실패시킨 뒤에도 이전 버전이 살아있는지**를 본다.
"""
import os
import shutil
from pathlib import Path

import pytest

from chzzktube.infra.provisioning import executor


def _make_tree(root: Path, files: dict) -> Path:
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return root


def _staged(tmp: Path, files: dict, root: str = "node-v22.0.0") -> Path:
    td = tmp / "staged"
    _make_tree(td / root, files)
    return td


def _fail_copy_after(monkeypatch, n: int = 2):
    """n번째 shutil.copytree 호출에서 OSError를 주입한다.

    [구현이 바뀌면 주입 지점도 바뀐다]
    첫 구현은 항목별 `shutil.move`였고 원자 교체로 바꾸면서
    `shutil.copytree`가 되었다. 주입 지점을 구현에 맞춰야 실제로
    "교체 도중 죽는다"를 재현한다 — 옛 지점을 주입하면 아무 일도
    깨지지 않아 테스트가 조용히 통과한다.
    """
    real_copy = shutil.copytree
    calls = {"i": 0}

    def flaky(src, dst, *a, **kw):
        calls["i"] += 1
        if calls["i"] == n:
            raise OSError("injected copy failure")
        return real_copy(src, dst, *a, **kw)

    monkeypatch.setattr(executor.shutil, "copytree", flaky)
    return calls


class TestNodePromoteSuccess:
    """정상 경로 — 새 버전이 제자리로 들어간다."""

    def test_node_tree_is_promoted(self, tmp_path):
        dest = tmp_path / "node"
        dest.mkdir()
        _make_tree(dest, {"bin/node": "OLD"})
        td = _staged(tmp_path, {"bin/node": "NEW", "lib/node_modules/npm/package.json": "{}"})

        result = executor._promote_extracted_binaries(str(td), dest, "node")

        assert result == dest
        assert (dest / "bin" / "node").read_text() == "NEW"
        assert (dest / "lib" / "node_modules" / "npm" / "package.json").exists()

    def test_stale_files_from_old_version_are_removed(self, tmp_path):
        """구버전에만 있던 파일은 남으면 안 된다 — 없으면 구버전과 섞인다."""
        dest = tmp_path / "node"
        dest.mkdir()
        _make_tree(dest, {"bin/node": "OLD", "lib/obsolete/leftover.js": "x"})
        td = _staged(tmp_path, {"bin/node": "NEW"})

        executor._promote_extracted_binaries(str(td), dest, "node")

        assert not (dest / "lib" / "obsolete" / "leftover.js").exists()
        assert (dest / "bin" / "node").read_text() == "NEW"


class TestAtomicityOnFailure:
    """실패해도 이전 버전은 살아있어야 한다 — 이게 이 계약의 핵심."""

    def test_previous_version_survives_move_failure(self, tmp_path, monkeypatch):
        """[실패 주입 ①] 항목 이동 도중 죽어도 이전 버전이 온전하다.

        node는 `lib/node_modules/npm`을 항목별로 옮기므로 실제 창이
        길다. 그동안 죽으면 구버전은 이미 rmtree된 뒤라 **되돌릴 곳이
        없다.** 원자 교체라면 아직 swap 전이므로 그대로 남아 있다.
        """
        dest = tmp_path / "node"
        dest.mkdir()
        _make_tree(dest, {"bin/node": "OLD", "lib/keep.js": "old-lib"})
        td = _staged(
            tmp_path,
            {"bin/node": "NEW", "lib/node_modules/npm/package.json": "{}", "a.js": "1"},
        )
        _fail_copy_after(monkeypatch, 2)

        with pytest.raises(OSError):
            executor._promote_extracted_binaries(str(td), dest, "node")

        # 핵심 단언: 구버전이 살아있어야 한다
        assert (dest / "bin" / "node").read_text() == "OLD", (
            "이전 버전이 사라졌다 — 되돌릴 단위가 없음"
        )
        assert (dest / "lib" / "keep.js").read_text() == "old-lib"

    def test_previous_version_survives_swap_failure(self, tmp_path, monkeypatch):
        """[실패 주입 ②] swap(rename) 실패 시 dest에 온전한 파일이 남는다."""
        dest = tmp_path / "node"
        dest.mkdir()
        _make_tree(dest, {"bin/node": "OLD"})
        td = _staged(tmp_path, {"bin/node": "NEW"})

        real_replace = os.replace
        state = {"i": 0}

        def flaky_replace(src, dst, *a, **kw):
            state["i"] += 1
            if state["i"] == 2:
                raise OSError("injected swap failure")
            return real_replace(src, dst, *a, **kw)

        monkeypatch.setattr(os, "replace", flaky_replace)

        try:
            executor._promote_extracted_binaries(str(td), dest, "node")
        except OSError:
            pass  # 예외로 알려도 계약은 "dest 온전"이므로 허용

        assert (dest / "bin" / "node").exists(), "교체 실패 후 dest가 사라졌다"
        assert (dest / "bin" / "node").read_text() in ("OLD", "NEW"), (
            "dest에 온전한 파일이 없다 — 부분 교체 상태"
        )

    def test_no_temp_dirs_left_behind(self, tmp_path):
        """incoming/backup 임시 디렉터리는 성공 후 반드시 사라진다."""
        dest = tmp_path / "node"
        dest.mkdir()
        _make_tree(dest, {"bin/node": "OLD"})
        td = _staged(tmp_path, {"bin/node": "NEW"})

        executor._promote_extracted_binaries(str(td), dest, "node")

        leftovers = [
            p.name
            for p in tmp_path.iterdir()
            if "incoming" in p.name or "backup" in p.name
        ]
        assert not leftovers, f"임시 디렉터리 잔존: {leftovers}"


class TestBgutilPromoteAtomicity:
    """bgutil 서버도 같은 계약 — POT 게이트가 이 트리에 의존한다."""

    def test_bgutil_tree_is_promoted(self, tmp_path):
        dest = tmp_path / "bgutil-ytdlp-pot-provider"
        dest.mkdir()
        _make_tree(dest, {"server/build/main.js": "OLD"})
        td = _staged(
            tmp_path, {"server/build/main.js": "NEW", "server/package.json": "{}"}
        )

        result = executor._promote_extracted_binaries(str(td), dest, "bgutil")

        assert result == dest
        assert (dest / "server" / "build" / "main.js").read_text() == "NEW"

    def test_bgutil_previous_survives_failure(self, tmp_path, monkeypatch):
        dest = tmp_path / "bgutil-ytdlp-pot-provider"
        dest.mkdir()
        _make_tree(dest, {"server/build/main.js": "OLD"})
        # 최상위를 2개로 만들어 move가 2회 이상 호출되게 한다 —
        # [실측] `server/` 하나뿐이면 move가 1회만 불려 2번째 주입이
        # 성립하지 않고, 그 테스트는 "DID NOT RAISE"로 조용히 통과했다.
        td = _staged(
            tmp_path,
            {"server/build/main.js": "NEW", "server/package.json": "{}", "README.md": "r"},
        )
        calls = _fail_copy_after(monkeypatch, 1)

        with pytest.raises(OSError):
            executor._promote_extracted_binaries(str(td), dest, "bgutil")

        # 주입이 실제로 성립했는지 — 안 성립했으면 위 단언이 무의미하다
        assert calls["i"] >= 1, "실패 주입이 성립하지 않았다"
        assert (dest / "server" / "build" / "main.js").read_text() == "OLD", (
            "bgutil 이전 버전이 사라졌다 — POT 게이트가 이 파일을 스폰한다"
        )


class TestFfmpegPromoteUnchanged:
    """컴포넌트 분기가 서로 새지 않는지 확인한다.

    [실측으로 고친 함정] 첫 시도는 이 테스트가 `ffmpeg/`를 검사했다.
    그런데 ffmpeg 분기는 **macOS에서 호스트 /opt/homebrew/bin/ffmpeg을
    먼저 복사해 반환**하고, 스테이징 트리 안에 `ffmpeg` **디렉터리**가
    있으면 `entries[0]`이 그것을 잡아 목적지가 엉뚱하게 계산됐다.
    즉 그 테스트는 의도한 경로가 아니었고, 자기 자신과 무관한
    `node/`를 읽고 있었다. 컴포넌트 분기를 직접 고정한다.
    """

    def test_node_promote_does_not_swallow_sibling_dirs(self, tmp_path):
        """node 승격에 형제 디렉터리가 섞이지 않는다 — 루트 식별 계약.

        [실측으로 확인한 두 번째 버그]
        첫 시도는 `ffmpeg` 디렉터리를 넣어 컴포넌트 간 오염을 검증하려 했고
        진짜 오염이 잡혔다. 그런데 원인은 컴포넌트 분기가 아니라
        **루트 판정이었다**: `entries[0] if len(entries) == 1 else td_path`
        는 최상위 폴더가 하나일 때만 그것을 루트로 본다. 형제 디렉터리가
        있으면 `td_path`를 통째로 고르고, 그 안에 진짜 루트
        (`node-v22.0.0-darwin-arm64/`)와 형제(`ffmpeg/`)가 **나란히** 있는
        상태로 설치된다.

        원자 교체 구현을 넣은 뒤에도 남았는데, 그건 `_single_root`에서
        "최상위 폴더가 하나" 검사를 접두사 매칭보다 **먼저** 해 버려서다.
        순서를 뒤집고 컴포넌트 고유 이름(`node-v22.0.0-darwin-arm64/`)으로
        루트를 찾게 고쳤다.

        루트 이름은 실제 배포물 규약을 따른다 — planner가 만드는 nodejs.org
        tarball URL이 `node-v22.0.0-darwin-arm64.tar.gz`다.
        """
        dest = tmp_path / "node"
        dest.mkdir()
        _make_tree(dest, {"bin/node": "OLD"})
        td = tmp_path / "staged"
        _make_tree(td / "node-v22.0.0-darwin-arm64", {"bin/node": "NEW"})
        # 형제 디렉터리 — 옛 코드가 temp_dir를 통째로 복사해 섞어 넣었다
        _make_tree(td / "ffmpeg", {"bin/ffmpeg": "F"})

        executor._promote_extracted_binaries(str(td), dest, "node")

        assert (dest / "bin" / "node").read_text() == "NEW", "루트를 못 찾았다"
        assert not (dest / "ffmpeg").exists(), (
            "형제 디렉터리가 node에 섞였다 — 루트 식별이 실패했다"
        )
        assert not (dest / "node-v22.0.0-darwin-arm64").exists(), (
            "루트 디렉터리 자체가 올라왔다 — 승격이 아니라 복사다"
        )
