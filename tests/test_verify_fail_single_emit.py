"""Task 18 — verify 실패 단일 발행 (msg=TUI 요약, detail=F12 원문).

하나의 verify 실패가 ① log_f12_cli ② log_f12_net ③ _emit 3회로 발행됐다.
원문은 `detail` 필드로 같은 발행에 싣고 중복 `log_f12_net`을 제거한다.
실행 명령 + 결과(`log_f12_cli`)는 별도 사건이므로 유지된다.
"""
import asyncio
from unittest.mock import MagicMock, patch

from minint.infra.provisioning.executor import Executor
from minint.infra.provisioning.planner import ProvisionPlan
from minint.infra.provisioning.resolver import MIRROR_REGISTRY


def test_verify_failure_emits_once_with_detail(tmp_path):
    """FAIL 1회 + detail에 원문 + 중복 log_f12_net 없음 + CLI 유지."""
    emitted = []
    executor = Executor(base_dir=tmp_path, log_func=lambda ev, **kw: emitted.append(ev))
    spec = MIRROR_REGISTRY["node"]
    assert spec.verify_cmd, "실행 검증 분기에 진입해야 한다"
    plan = ProvisionPlan(
        "node", spec, "m1", "v99-test", "http://fake/node",
        "0" * 64, tmp_path / "node", False, "zip",
    )

    async def fake_download_stream(tasks):
        from minint.infra.provisioning.downloader import DownloadResult
        for t in tasks:
            yield DownloadResult(t, True, bytes_downloaded=1024)

    executor._downloader.download_as_completed = fake_download_stream
    err = "integrity check failed (missing: server/build/main.js)"
    fails = []
    clis = []
    with (
        patch.object(executor, "_extract_and_install", return_value=tmp_path / "installed"),
        patch("minint.infra.provisioning.verifier.Verifier.verify") as mock_v,
        patch("minint.foundation.diagnostics.raw_log_handler.raw") as mock_raw,
        patch(
            "minint.infra.provisioning.executor.log_f12_net",
            side_effect=lambda *a, **k: fails.append((a, k)),
        ),
        patch(
            "minint.infra.provisioning.verifier.log_f12_cli",
            side_effect=lambda *a, **k: clis.append((a, k)),
        ),
    ):
        mock_v.return_value = MagicMock(
            success=False, error=err, version=None, installed_path="/fake/exe",
        )
        results = asyncio.run(executor.provision([plan]))

    assert len(results) == 1 and not results[0].success
    # 한 _emit = raw() 1회: FAIL 이벤트가 정확히 1건.
    fail_events = [
        c.args[1] for c in mock_raw.call_args_list
        if getattr(c.args[1], "is_error", False)
        and getattr(c.args[1], "component_id", "") == "deps_node"
    ]
    assert len(fail_events) == 1, f"FAIL 발행 {len(fail_events)}건"
    assert fail_events[0].detail == err, "원문이 detail에 없음 (F12 손실)"
    # 중복 log_f12_net 제거: 같은 사건을 다시 부르지 않는다.
    assert not any("verification failed for" in str(a) for a, _ in fails), (
        f"중복 발행 잔존: {fails}"
    )
    # CLI는 스폰한 verifier의 몫이다 — executor가 찍으면 미실행 `$`가
    # 생긴다(12:01 ytdlp `$ .../yt-dlp --version` 실측). 여기선 verify를
    # mock했으므로 CLI가 없어야 한다 (아래 실실행 테스트가 계약을 잡는다).
    assert not clis, f"executor가 CLI를 찍었다 — 이중 출처 회귀: {clis}"


def test_verifier_logs_only_real_spawns(tmp_path):
    """`$` 실행문은 실제 스폰에만 붙는다 (12:01 첫실행 실측).

    종전엔 executor가 verify_cmd 유무로 찍어, 스폰하지 않는 whl/서버
    검증까지 `$ <디렉터리> --version`처럼 거짓말했다. 스폰 주체가
    직접 남기면 미실행은 기록이 없다 — 진짜 바이너리로 검증한다.
    """
    import sys
    from pathlib import Path

    from minint.infra.provisioning.resolver import ComponentSpec, ComponentType
    from minint.infra.provisioning.verifier import Verifier

    spec = ComponentSpec(
        name="t", type=ComponentType.BINARY, mirrors=(),
        verify_cmd=("t", "--version"), install_rel_path="x",
    )
    clis = []
    with patch(
        "minint.infra.provisioning.verifier.log_f12_cli",
        side_effect=lambda *a, **k: clis.append((a, k)),
    ):
        ok_res = Verifier.verify_binary(spec, Path(sys.executable))
    assert ok_res.success, f"실행 실패: {ok_res.error!r}"
    assert len(clis) == 1, f"스폰 1회에 CLI 1건이어야 한다: {clis}"
    assert clis[0][0][0].startswith("$ ") is False  # cmd는 `$ ` 없이 전달
    assert str(sys.executable) in clis[0][0][0], f"실행 경로 아님: {clis}"

    clis.clear()
    with patch(
        "minint.infra.provisioning.verifier.log_f12_cli",
        side_effect=lambda *a, **k: clis.append((a, k)),
    ):
        miss_res = Verifier.verify_binary(spec, tmp_path / "no-such-bin")
    assert not miss_res.success
    assert clis == [], f"미실행에 로그가 남았다 — 거짓 `$`: {clis}"
