"""Task 9 — 표기 정정 (거짓 메시지, WARN 중복 발행).

1. `ensure_node_runtime` 재검증: 버전 충족 + npm 결손을 "below requirement"로
   거짓 보고했음 → 조건 분리 후 사실을 말한다.
2. `_on_missing_detected`: Qt + Bus 이중 수렴 시 동일 WARN 2회 → dedup 가드로 1회.
   (Qt 직결은 AD-9로 제거, 가드는 재발 방지망.)
"""
from unittest.mock import MagicMock, patch

from minint.control.startup_coordinator import StartupCoordinator


def _bare_coord():
    return StartupCoordinator.__new__(StartupCoordinator)


def test_missing_warn_dedups_identical_redelivery():
    """같은 이름 집합의 재보고는 2번째부터 표기 생략 (Qt+Bus 수렴 대비)."""
    coord = _bare_coord()
    calls = []
    with patch(
        "minint.foundation.diagnostics.raw_log_handler.raw",
        side_effect=lambda *a, **k: calls.append((a, k)),
    ):
        coord._on_missing_detected(["ffmpeg"])
        coord._on_missing_detected(["ffmpeg"])
        coord._on_missing_detected(["node"])
    assert len(calls) == 2, f"중복 WARN 또는 누락: {len(calls)}건"


def test_node_reverify_distinguishes_npm_damage():
    """버전 충족 + npm 결손은 버전 탓이 아니라 npm 탓이라 말한다."""
    from minint.infra import node_provider_service as nps

    msgs = []
    good_result = MagicMock(success=True, error="")
    with (
        patch.object(nps, "node_exe", return_value="C:/fake/node.exe"),
        patch.object(nps, "node_major_version", return_value=22),
        # [F8] npm 판정은 manifest 표 — 같은 표를 패치한다.
        patch(
            "minint.infra.provisioning.manifest.component_intact",
            return_value=False,
        ),
        patch(
            "minint.infra.provisioning.bridge.provision_component_sync",
            return_value=good_result,
        ),
    ):
        ok = nps.ensure_node_runtime(lambda *a: msgs.append(a))

    assert ok is False
    text = " ".join(str(m[0]) for m in msgs if m)
    assert "npm" in text.lower(), f"npm 결손 미언급: {text!r}"
    assert "below requirement" not in text, f"거짓 메시지 잔존: {text!r}"


def test_node_reverify_below_requirement_message_kept():
    """버전이 정말 낮으면 기존 below-requirement 문구를 유지한다."""
    from minint.infra import node_provider_service as nps

    msgs = []
    good_result = MagicMock(success=True, error="")
    with (
        patch.object(nps, "node_exe", return_value="C:/fake/node.exe"),
        patch.object(nps, "node_major_version", return_value=18),
        patch(
            "minint.infra.provisioning.manifest.component_intact",
            return_value=True,
        ),
        patch(
            "minint.infra.provisioning.bridge.provision_component_sync",
            return_value=good_result,
        ),
    ):
        ok = nps.ensure_node_runtime(lambda *a: msgs.append(a))

    assert ok is False
    text = " ".join(str(m[0]) for m in msgs if m)
    assert "below requirement" in text, f"문구 소실: {text!r}"
