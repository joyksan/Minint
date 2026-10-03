# sync_mirrors.py - .py source -> mirrors/*.md mirror auto-sync script
"""
Usage:
    python sync_mirrors.py              # sync changed mirrors, drop orphans, rebuild bundle
    python sync_mirrors.py --check      # check only (no writes); orphans also fail
    python sync_mirrors.py main utils   # target specific modules (by file name)
"""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIRRORS_DIR = ROOT / "mirrors"
SCRIPTS_DIR = ROOT / "scripts"

# Mirror targets (extension excluded). .py -> mirrors/*.md
# New .py modules MUST be added here too.
MIRROR_MODULES = [
    # root
    "main",
    # scripts (previously in root)
    "app_pilot_hook",
    "bump_version",
    "qt_pilot_server",
    "smoke_test",
    "sync_mirrors",
    # package root
    "minint.__init__",
    # minint.ui
    # minint.ui.dialogs (subpackage)
    "minint.ui.dialogs.__init__",
    "minint.ui.dialogs.custom_combo",
    "minint.ui.dialogs.notice",
    "minint.ui.dialogs.countdown",
    "minint.ui.dialogs.cookie",
    "minint.ui.dialogs.deps_provisioning",
    "minint.ui.dialogs.verbose_log",
    "minint.ui.dialogs.settings",
    "minint.ui.log_console",
    "minint.ui.log_mirror",
    "minint.ui.main_window",
    "minint.ui.theme",
    "minint.ui.tui_grid",
    # minint.ui.components
    "minint.ui.components.action_bar",
    "minint.ui.components.header_bar",
    "minint.ui.components.healing_hud",
    # minint.control
    "minint.control.controller",
    "minint.control.event_bridge",
    "minint.control.gate_state",
    "minint.control.integrity_notice",
    "minint.control.pot_coordinator",
    "minint.control.pot_manager",
    "minint.control.startup_coordinator",
    "minint.control.startup_state",
    # minint.workers
    "minint.workers.analyzer",
    "minint.workers.downloader",
    "minint.workers.updater",
    # minint.pipeline
    "minint.pipeline.classifier_service",
    "minint.pipeline.dl_context",
    "minint.pipeline.finalizer_handler",
    "minint.pipeline.live_recorder_handler",
    "minint.pipeline.progress_emitter_service",
    # minint.pipeline.target_downloader (package)
    "minint.pipeline.target_downloader.__init__",
    "minint.pipeline.target_downloader.chzzk",
    "minint.pipeline.target_downloader.container",
    "minint.pipeline.target_downloader.dispatch",
    "minint.pipeline.target_downloader.error",
    "minint.pipeline.target_downloader.flatten",
    "minint.pipeline.target_downloader.options",
    "minint.pipeline.target_downloader.naming",
    "minint.pipeline.target_downloader.youtube_live",
    "minint.pipeline.target_downloader.youtube_vod",
    # minint.core
    "minint.core.chzzk_client",
    "minint.core.client_opts",
    "minint.core.config",
    "minint.core.content_type",
    "minint.core.cookies",
    "minint.core.event_bus",
    "minint.core.media_library",
    "minint.core.diagnostics.log_emitter_service",
    "minint.core.diagnostics.error_log_handler",
    "minint.core.diagnostics.log_event",
    "minint.core.diagnostics.log_history",
    "minint.core.diagnostics.progress_bar",
    "minint.core.media",
    "minint.core.playlist",
    "minint.core.diagnostics.raw_log_handler",
    "minint.core.site_detector",
    "minint.core.speed_window",
    "minint.core.tool_log",
    "minint.core.text_parser",
    "minint.core.time_helper",
    # minint.infra
    "minint.infra.archiver",
    "minint.infra.cleaner",
    "minint.infra.components_registry",
    # [v3.13.3] ADR-020 런타임 결함 신호 분석기 — heal 트리거의 유일한
    # 판단 지점. 미등록이면 코드가 바뀌어도 거울이 조용히 낡는다.
    "minint.infra.dep_fault_signal",
    "minint.infra.node_provider_service",
    "minint.infra.os_platform",
    "minint.infra.paths",
    "minint.infra.payload_manifest",
    "minint.infra.po_client",
    "minint.infra.pot_provider_service",
    "minint.infra.pot_server_service",
    "minint.infra.updater",
    "minint.infra.watchdog",
    "minint.infra.ytdlp.binary",
    "minint.infra.ytdlp.logger_bridge",
    # [v3.13.2] yt-dlp 단일 출처/실행 경계 (ADR-016) — 직접 import 금지가
    # 핵심 계약이라 거울로 항상 감사할 수 있어야 한다.
    "minint.infra.ytdlp.inprocess",
    "minint.infra.ytdlp.runner_service",
    # minint package inits
    "minint.control.__init__",
    "minint.core.__init__",
    "minint.core.diagnostics.__init__",
    "minint.infra.__init__",
    "minint.infra.ytdlp.__init__",
    "minint.pipeline.__init__",
    "minint.ui.__init__",
    "minint.ui.components.__init__",
    "minint.workers.__init__",
    # minint.infra.provisioning (flat basename 충돌 회피: provisioning_<name>.md)
    "minint.infra.provisioning.__init__",
    "minint.infra.provisioning.bridge",
    "minint.infra.provisioning.committer",
    "minint.infra.provisioning.downloader",
    "minint.infra.provisioning.executor",
    "minint.infra.provisioning.lock",
    "minint.infra.provisioning.installer",
    "minint.infra.provisioning.manifest",
    "minint.infra.provisioning.planner",
    "minint.infra.provisioning.resolver",
    "minint.infra.provisioning.verdict",
    "minint.infra.provisioning.verifier",
]


def resolve_mirror_path(clean_name: str) -> Path:
    """모듈 경로(확장자 제외) → 미러 파일 경로 결정 (순수 함수).

    미러 파일명 결정:
    - minint.<leaf> (단일 세그먼트, e.g. core/config.py) → <leaf>.md (기존 flat 규칙 유지)
    - minint.infra.provisioning.<leaf> (프리미티브 충돌 회피) → provisioning_<leaf>.md
    - minint.infra.ytdlp.<leaf> (신설 패키지 충돌 회피) → ytdlp_<leaf>.md
    - minint.core.diagnostics.<leaf> (신설 서브패키지) → diagnostics_<leaf>.md
    - minint.workers.<leaf> (infra 충돌 회피) → workers_<leaf>.md
      (e.g. workers.updater ↔ infra.updater, workers.downloader ↔ provisioning.downloader)

    [분리 이유] 고아 미러 탐지(`find_orphan_mirrors`)도 같은 규칙을 써야 한다.
    규칙이 `sync_module` 안에 박혀 있으면 "생성되는 파일"과 "있어야 할 파일"의
    판정이 따로 놀게 되어, 서브패키지 이관 뒤 옛 이름 미러가 방치된다.
    """
    basename = clean_name.split(".")[-1]
    if clean_name == "minint.ui.dialogs.__init__":
        return MIRRORS_DIR / "dialogs_init.md"
    if clean_name.startswith("minint.ui.dialogs."):
        return MIRRORS_DIR / f"dialogs_{basename}.md"
    if clean_name == "minint.infra.provisioning.__init__":
        return MIRRORS_DIR / "provisioning_init.md"
    if clean_name.startswith("minint.infra.provisioning."):
        return MIRRORS_DIR / f"provisioning_{basename}.md"
    if clean_name == "minint.infra.ytdlp.__init__":
        return MIRRORS_DIR / "ytdlp_init.md"
    if clean_name.startswith("minint.infra.ytdlp."):
        return MIRRORS_DIR / f"ytdlp_{basename}.md"
    if clean_name == "minint.core.diagnostics.__init__":
        return MIRRORS_DIR / "diagnostics_init.md"
    if clean_name.startswith("minint.core.diagnostics."):
        return MIRRORS_DIR / f"diagnostics_{basename}.md"
    if clean_name == "minint.workers.__init__":
        return MIRRORS_DIR / "workers_init.md"
    if clean_name.startswith("minint.workers."):
        return MIRRORS_DIR / f"workers_{basename}.md"
    if clean_name == "minint.pipeline.target_downloader.__init__":
        return MIRRORS_DIR / "target_downloader_init.md"
    if clean_name == "minint.__init__":
        return MIRRORS_DIR / "pkg_init.md"
    if clean_name == "minint.core.__init__":
        return MIRRORS_DIR / "core_init.md"
    if clean_name == "minint.infra.__init__":
        return MIRRORS_DIR / "infra_init.md"
    if clean_name == "minint.ui.__init__":
        return MIRRORS_DIR / "ui_init.md"
    if clean_name == "minint.ui.components.__init__":
        return MIRRORS_DIR / "ui_components_init.md"
    if clean_name == "minint.control.__init__":
        return MIRRORS_DIR / "control_init.md"
    if clean_name == "minint.pipeline.__init__":
        return MIRRORS_DIR / "pipeline_init.md"
    return MIRRORS_DIR / f"{basename}.md"


# 번들 파일은 개별 모듈 미러가 아니라 소스 전체를 묶은 산출물이다.
BUNDLE_NAME = "minint_codebase.md"


def find_orphan_mirrors() -> list[Path]:
    """`MIRROR_MODULES`가 더 이상 생성하지 않는 방치된 미러 파일 목록.

    [왜 필요한가] 모듈이 서브패키지로 이동하면 미러 파일명도 바뀐다
    (`core/log_history.py` → `core/diagnostics/log_history.py`는
    `log_history.md` → `diagnostics_log_history.md`). 옛 파일은 자동으로 지워지지
    않고, 더 이상 동기화 대상이 아니므로 `--check`도 조용히 통과시킨다.
    결과로 옛 패키지명이 담긴 미러가 리포지토리에 남는다.
    """
    if not MIRRORS_DIR.is_dir():
        return []
    expected = {resolve_mirror_path(m).name for m in MIRROR_MODULES}
    expected.add(BUNDLE_NAME)
    return sorted(
        p
        for p in MIRRORS_DIR.glob("*.md")
        if p.name not in expected
    )


def sync_module(name: str, dry_run: bool = False) -> int:
    """Sync one module .py -> mirrors/*.md. (1=changed, 0=same, 2=missing)"""
    clean_name = name.removesuffix(".py")

    # Modules inside the minint package live under minint/<subpkg>/
    if name.startswith("minint."):
        parts = clean_name.split(".")
        # parts = ["minint", "core", "yt_dlp_logger_bridge"]
        # src = minint/core/yt_dlp_logger_bridge.py
        src = ROOT / "minint" / Path(*parts[1:-1]) / f"{parts[-1]}.py"
    elif name.startswith("scripts."):
        parts = clean_name.split(".")
        src = ROOT / "scripts" / Path(*parts[1:-1]) / f"{parts[-1]}.py"
    elif (SCRIPTS_DIR / f"{clean_name}.py").exists():
        src = SCRIPTS_DIR / f"{clean_name}.py"
    else:
        src = ROOT / f"{clean_name}.py"

    # 미러 파일명 결정은 resolve_mirror_path()가 단일 출처다 (고아 탐지와 공유).
    dst = resolve_mirror_path(clean_name)

    if not src.exists():
        print(f"[skip] {src.name} missing - target mirror not found")
        return 2

    content = src.read_bytes()
    if dst.exists() and dst.read_bytes() == content:
        print(f"[same] mirrors/{dst.name} up to date")
        return 0

    action = "check" if dry_run else "update"
    print(
        f"[{action}] {clean_name}.py -> mirrors/{dst.name} ({len(content)} bytes)"
    )
    if not dry_run:
        MIRRORS_DIR.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(content)
    return 1


def build_codebase_bundle():
    """Bundle all .py sources into mirrors/minint_codebase.md single file."""
    bundle_path = MIRRORS_DIR / BUNDLE_NAME
    exclude_dirs = {
        ".git",
        ".github",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".pylib",
        "build",
        "dist",
        "tests",
        "mirrors",
    }

    MIRRORS_DIR.mkdir(parents=True, exist_ok=True)
    parts = ["# Minint Project Full Codebase\n\n"]
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in exclude_dirs]
        for file in sorted(files):
            if file.endswith(".py"):
                rel = os.path.relpath(os.path.join(root, file), ROOT)
                with open(
                    os.path.join(root, file), "r", encoding="utf-8",
                    errors="ignore"
                ) as infile:
                    parts.append(f"\n## File: {rel}\n\n```python\n")
                    parts.append(infile.read())
                    parts.append("\n```\n")
    bundle_text = "".join(parts)
    # git diff --check passes: strip trailing whitespace from blank lines (bundle artifact)
    bundle_text = "\n".join(
        line.rstrip() if line.rstrip() == "" else line
        for line in bundle_text.split("\n")
    ).rstrip() + "\n"
    bundle_path.write_text(bundle_text, encoding="utf-8")
    print(f"[created] mirrors/{bundle_path.name} bundle")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Minint .py source .md mirror file sync tool."
    )
    parser.add_argument(
        "modules",
        nargs="*",
        help="target modules (e.g. main downloader). Default: all.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="check only (no writes)",
    )
    args = parser.parse_args()

    targets = args.modules or MIRROR_MODULES
    results = [sync_module(m, dry_run=args.check) for m in targets]

    changed = sum(1 for r in results if r == 1)
    missing = sum(1 for r in results if r == 2)

    # [고아 미러 정리 — v4.0.0] 모듈 이관으로 생긴 옛 미러를 회수한다.
    # [왜 --check에 묶었나] 고아 파일은 동기화 대상이 아니므로 아무도 지우지
    # 않는다. 그대로면 옛 패키지명이 담긴 미러가 계속 남고, 정합성 검사가
    # "통과"를 유지한다 — 사라진 파일을 아무도 모르는 상태가 가장 위험하다.
    #
    # [부분 지정 가드] `sync_mirrors.py config`처럼 모듈 몇 개만 지정하면
    # 그 모듈의 미러가 전부 "고아"로 오인될 수 있다. 삭제는 되돌릴 수 없는
    # 방향의 실수이므로 판정을 건너뛴다.
    orphans: list[Path] = []
    if args.modules:
        print("[skip] orphan scan (partial module selection)")
    else:
        orphans = find_orphan_mirrors()
        if orphans:
            if args.check:
                for p in orphans:
                    print(f"[orphan] mirrors/{p.name} (no longer generated)")
            else:
                for p in orphans:
                    p.unlink()
                    print(f"[removed] mirrors/{p.name} (orphan)")

    print("-" * 40)
    print(
        f"total {len(targets)}: changed {changed} / missing {missing}"
        f" / orphan {len(orphans)}"
    )

    # When not in --check mode, also generate/refresh the single bundle file
    if not args.check:
        build_codebase_bundle()
        return 0

    # [CI 게이트 — v3.13.0] --check는 불일치가 있으면 **실패로 끝낸다.**
    #
    # [왜 바꿨나] 종전엔 무조건 `return 0`이었다. 즉 "check" 모드가면서 통과를
    # 알려주는 도구였다. CI에 붙이면 항상 초록불이므로 게이트가 아니었다.
    # 불일치 개수를 출력만 하고 0을 돌려주는 건, 문서화된 계약("--check는
    # 미러 정합성 검사")과 반환값이 어긋나는 상태였다.
    #
    # [사용처] .github/workflows/test.yml 의 mirrors job이 이 반환값으로
    # PR을 막는다. 로컬에서 먼저 고친 뒤 커밋:
    #     uv run python sync_mirrors.py
    if changed or missing or orphans:
        print(
            f"[FAIL] mirrors out of sync: {changed} changed / {missing} missing"
            f" / {len(orphans)} orphan"
        )
        print("       fix: uv run python scripts/sync_mirrors.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())