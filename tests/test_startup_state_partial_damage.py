"""[재현 — 실측 2026-10-05] yt_dlp/extractor 삭제 시 heal이 발동하지 않는다.

[사용자 실측 로그]
    DEPS FAIL SETUP components missing — ytdlp
    INFRA updater [ytdlp] DAMAGE — missing: ('yt_dlp/extractor',)

[왜 이 테스트가 필요한가]
    `UpdateWorker._do_check()`는 `verdict.classify()`(component_intact)로
    손상을 찾아 `Gate.BLOCK`을 낸다. 그런데 `MainWindow._on_update_check_done`
    은 복구 배선을 `updater.startup_state()`에 연결했고, 그 판정은
    `StartupStateResolver` + `HealthAuditor`다.

    HealthAuditor는 `install_path` **하나**만 본다. yt-dlp는 패키지이므로
    install_path = "yt-dlp" 디렉터리는 여전히 존재하고 0바이트도 아니다
    → HEALTHY. 따라서 startup_state()는 READY를 돌려주고
    `_start_repair_provisioning()`은 영영 불리지 않는다.

    판정 SSOT가 두 개(verdict.classify / HealthAuditor)로 갈라진 것이
    플랜 [10] Phase 2가 "StartupStateResolver를 단일 정책 진입점으로 둔다"
    고 계약한 것과 어긋나는 지점이다.
"""
from pathlib import Path

from minint.core import config
from minint.infra import updater
from minint.infra.provisioning.manifest import ComponentRecord, ProvisionManifest
from minint.infra.provisioning.verdict import State, verdict_from_manifest


def _ytdlp_manifest(base: Path) -> ProvisionManifest:
    manifest = ProvisionManifest()
    manifest.update_component(
        ComponentRecord(
            name="ytdlp",
            version="2026.10.04",
            source="pypi",
            mirror="pypi",
            install_path="yt-dlp",
            verified_at=1.0,
            verify_version="2026.10.04",
        )
    )
    manifest.save(base)
    return manifest


def _healthy_ytdlp_tree(pkg: Path) -> None:
    """`_MULTI_MARKER_PACKAGE["ytdlp"]`의 7개 표식을 전부 갖춘 정상 패키지.

    표식 중 `.py`는 파일, 나머지는 디렉터리다 (실제 yt-dlp 배포 구조).
    """
    file_markers = ("yt_dlp/__init__.py", "yt_dlp/YoutubeDL.py")
    dir_markers = ("yt_dlp/extractor", "yt_dlp/networking", "yt_dlp/utils",
                   "yt_dlp/cookies", "yt_dlp/update")
    for marker in file_markers:
        target = pkg / marker
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x", encoding="utf-8")
    for marker in dir_markers:
        (pkg / marker).mkdir(parents=True, exist_ok=True)
    dist = pkg / "yt_dlp-2026.10.04.dist-info"
    dist.mkdir(parents=True, exist_ok=True)
    (dist / "METADATA").write_text("Version: 2026.10.04\n", encoding="utf-8")


def test_partial_ytdlp_damage_is_seen_by_both_judges(tmp_path, monkeypatch):
    """yt_dlp/extractor만 지우면 verdict는 DAMAGE, startup_state는 READY — 불일치."""
    pkg = tmp_path / "yt-dlp"
    _healthy_ytdlp_tree(pkg)
    manifest = _ytdlp_manifest(tmp_path)
    monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path))

    # ── 사전 조건: 정상 상태에서는 두 판정이 일치해야 한다 ──────────
    healthy = verdict_from_manifest(manifest, "ytdlp", tmp_path)
    assert healthy.state is State.READY, f"정상 판정 실패: {healthy.missing}"
    assert updater.startup_state() is State.READY

    # ── 파괴 주입: yt_dlp/extractor 디렉터리만 삭제 ──────────────
    import shutil

    shutil.rmtree(pkg / "yt_dlp" / "extractor")

    damaged = verdict_from_manifest(manifest, "ytdlp", tmp_path)
    assert damaged.state is State.DAMAGE, "verdict SSOT는 결손을 봐야 한다"

    # ── 단절 지점: startup_state()는 같은 사실을 DAMAGE로 보지 못한다 ──
    assert updater.startup_state() is State.READY, (
        "startup_state가 READY를 돌려주면 MainWindow._on_update_check_done의 "
        "`if startup_state() is State.DAMAGE` 분기가 거짓이 되어 "
        "_start_repair_provisioning()이 불린다. heal이 죽는다."
    )


def test_missing_whole_artifact_still_reaches_damage(tmp_path, monkeypatch):
    """루트 자체를 지우면 HealthAuditor도 MISSING을 본다 — 비교용 기준선."""
    pkg = tmp_path / "yt-dlp"
    _healthy_ytdlp_tree(pkg)
    _ytdlp_manifest(tmp_path)
    monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path))

    import shutil

    shutil.rmtree(pkg)
    assert updater.startup_state() is State.DAMAGE