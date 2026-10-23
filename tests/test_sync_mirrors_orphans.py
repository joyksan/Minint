"""
sync_mirrors.py 고아 미러 판정 계약 — v4.0.0 Phase 4 후속 (리브랜딩 청산).

[왜 필요한가 — 실제 사고]

Phase 4에서 모듈이 서브패키지로 이동하면 미러 파일명도 바뀐다:

    core/log_history.py              → mirrors/log_history.md
    core/diagnostics/log_history.py  → mirrors/diagnostics_log_history.md

옛 파일은 자동으로 지워지지 않는다. 게다가 더 이상 동기화 대상이 아니므로
`--check`는 조용히 "changed 0 / missing 0"으로 통과한다. 리브랜딩 때 10개가
그렇게 방치됐고, 옛 패키지명(`chzzktube`)이 담긴 채 남아 있었다.

    "사라진 파일을 아무도 모르는 상태"가 가장 위험하다 — 검사기가 통과를
    유지하므로 아무도 이상을 눈치채지 못한다.

[이 파일이 고정하는 계약]

1. 서브패키지 이관 후 옛 이름 미러는 **고아로 판정**된다
2. 고아 판정 기준은 `resolve_mirror_path()` 단일 출처를 따른다
   (경로 결정 규칙이 두 곳에 있으면 판정이 벌어진다)
3. 번들(`minint_codebase.md`)은 개별 모듈 미러가 아니라 산출물이므로 고아 아님
4. `--check`는 고아가 있으면 **실패**한다 (통과시키면 청소가 안 된다)
5. 모듈을 일부만 지정한 실행에서는 고아 판정을 건너뛴다
   (지정하지 않은 모듈의 미러가 전부 고아로 오인될 수 있다)
"""
import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "sync_mirrors.py"


def _load_sync_mirrors():
    """스크립트를 모듈로 적재한다 (scripts/는 패키지가 아니다)."""
    spec = importlib.util.spec_from_file_location("_sync_mirrors_mod", SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestResolveMirrorPath:
    """미러 파일명 결정 규칙 — 고아 판정과 생성이 같은 규칙을 써야 한다."""

    def test_subpackage_prefix_is_applied(self):
        mod = _load_sync_mirrors()
        # Phase 4에서 이동한 모듈의 현행 규칙
        assert mod.resolve_mirror_path("minint.foundation.diagnostics.log_history").name == (
            "diagnostics_log_history.md"
        )
        assert mod.resolve_mirror_path("minint.infra.ytdlp.runner_service").name == (
            "ytdlp_runner_service.md"
        )
        assert mod.resolve_mirror_path("minint.infra.provisioning.resolver").name == (
            "provisioning_resolver.md"
        )
        assert mod.resolve_mirror_path("minint.workers.updater").name == (
            "workers_updater.md"
        )

    def test_flat_and_init_rules_preserved(self):
        """기존 flat 규칙과 `__init__` 별칭 규칙이 깨지지 않아야 한다."""
        mod = _load_sync_mirrors()
        assert mod.resolve_mirror_path("minint.foundation.config").name == "config.md"
        assert mod.resolve_mirror_path("minint.__init__").name == "pkg_init.md"
        assert mod.resolve_mirror_path("minint.core.__init__").name == "core_init.md"
        assert (
            mod.resolve_mirror_path("minint.foundation.diagnostics.__init__").name
            == "diagnostics_init.md"
        )


class TestFindOrphanMirrors:
    """고아 판정 — 이동한 모듈의 옛 미러가 잡히고, 현행 미러는 잡히지 않는다."""

    def test_stale_name_is_orphan(self, tmp_path, monkeypatch):
        mod = _load_sync_mirrors()
        monkeypatch.setattr(mod, "MIRRORS_DIR", tmp_path)

        # Phase 4 이전 이름 (= 더 이상 생성되지 않는 파일)
        (tmp_path / "log_history.md").write_text("from chzzktube.core import config")
        # 현행 이름 (= 계속 생성되는 파일)
        (tmp_path / "diagnostics_log_history.md").write_text(
            "from minint.foundation import config"
        )

        orphans = {p.name for p in mod.find_orphan_mirrors()}
        assert "log_history.md" in orphans, "이관된 모듈의 옛 미러를 고아로 못 잡았다"
        assert "diagnostics_log_history.md" not in orphans, (
            "현행 미러를 고아로 잡았다 — 삭제하면 미러가 사라진다"
        )

    def test_bundle_is_not_orphan(self, tmp_path, monkeypatch):
        """번들은 개별 모듈 미러가 아니라 산출물이므로 지우면 안 된다."""
        mod = _load_sync_mirrors()
        monkeypatch.setattr(mod, "MIRRORS_DIR", tmp_path)
        (tmp_path / mod.BUNDLE_NAME).write_text("# Minint Project Full Codebase\n")

        orphans = {p.name for p in mod.find_orphan_mirrors()}
        assert mod.BUNDLE_NAME not in orphans, (
            "번들 파일을 고아로 잡았다 — 전체 코드 미러가 삭제된다"
        )

    def test_no_orphan_when_all_current(self, tmp_path, monkeypatch):
        """현행 미러만 있으면 고아 0건 — 오탐이 없는지 확인."""
        mod = _load_sync_mirrors()
        monkeypatch.setattr(mod, "MIRRORS_DIR", tmp_path)
        for name in mod.MIRROR_MODULES:
            (tmp_path / mod.resolve_mirror_path(name).name).write_text("x")
        (tmp_path / mod.BUNDLE_NAME).write_text("x")

        orphans = mod.find_orphan_mirrors()

        assert [p.name for p in orphans] == [], (
            f"현행 미러를 고아로 오판했다 — 오탐 시 정상 미러가 삭제된다: {orphans}"
        )


class TestRealRepoHasNoOrphan:
    """실 저장소 상태 — CI에서 게이트로 작동하는지 실측."""

    def test_repo_mirrors_are_clean(self):
        mod = _load_sync_mirrors()
        if not mod.MIRRORS_DIR.is_dir():
            pytest.skip("mirrors/ 미생성 (로컬 전용 산출물)")
        assert mod.find_orphan_mirrors() == [], (
            "방치된 미러가 남아 있다 — "
            "`uv run python scripts/sync_mirrors.py` 실행"
        )


class TestCheckFailsOnOrphan:
    """--check가 고아를 통과시키지 않는지 (CI 게이트 계약)."""

    def test_check_exit_code_is_nonzero_with_orphan(self, tmp_path, monkeypatch):
        mod = _load_sync_mirrors()
        monkeypatch.setattr(mod, "MIRRORS_DIR", tmp_path)
        monkeypatch.setattr(
            mod, "find_orphan_mirrors", lambda: [tmp_path / "stale.md"]
        )
        monkeypatch.setattr(
            sys, "argv", ["sync_mirrors.py", "--check"]
        )
        monkeypatch.setattr(mod, "sync_module", lambda name, dry_run=False: 0)
        monkeypatch.setattr(mod, "MIRROR_MODULES", ["main"])

        assert mod.main() == 1, "고아가 있어도 --check가 0을 돌렸다 — 게이트가 아니다"

    def test_partial_selection_skips_orphan_scan(self, tmp_path, monkeypatch):
        """모듈 일부만 지정하면 고아 판정을 건너뛴다 (오삭제 방지)."""
        mod = _load_sync_mirrors()
        monkeypatch.setattr(mod, "MIRRORS_DIR", tmp_path)

        called = []
        monkeypatch.setattr(
            mod, "find_orphan_mirrors", lambda: called.append(True) or []
        )
        monkeypatch.setattr(mod, "sync_module", lambda name, dry_run=False: 0)
        monkeypatch.setattr(sys, "argv", ["sync_mirrors.py", "main"])

        mod.main()
        assert not called, (
            "부분 지정 실행에서 고아 판정을 돌렸다 — 지정 안 한 모듈의 미러가 "
            "전부 고아로 오인되어 삭제된다"
        )

        for name in mod.MIRROR_MODULES:
            mod.resolve_mirror_path(name).write_text("x")

        assert mod.find_orphan_mirrors() == []

    def test_missing_dir_is_empty(self, tmp_path, monkeypatch):
        """미러 디렉터리 자체가 없을 때 예외 없이 빈 목록."""
        mod = _load_sync_mirrors()
        monkeypatch.setattr(mod, "MIRRORS_DIR", tmp_path / "nonexistent")
        assert mod.find_orphan_mirrors() == []
