"""통합 테스트 — 다운로드 파이프라인(D) 컨텍스트 흐름과 facade 재수출 검증.

[커버리지]
- DownloadContext: 속도 창·메타 로깅 플래그 상태 변화
- emit_dl / emit_err: 포맷 규격 (stage/status/platform/spec/speed/pct/bar)
- minint.infra.pot_provider_service facade: minint.infra.node_provider_service/minint.infra.pot_server 함수 재수출 확인
"""
from contextlib import contextmanager
from unittest.mock import Mock, patch

import minint
from minint.core.diagnostics.log_emitter_service import (
    emit_dl,
    emit_err,
    format_log_line_for_event,
)
from minint.pipeline.dl_context import DownloadContext


def _rendered(event):
    """LogEvent 빌더 결과 → TUI 컬럼 문자열 (v3.3.0: 빌더는 라벨링만, 렌더는 뷰 몫)."""
    return format_log_line_for_event(event)


@contextmanager
def patch_cli_raw_output(fake_out):
    """updater.cli_raw의 subprocess 실행을 우회 — 출력 가공 로직만 검증."""
    import subprocess
    fake_proc = Mock()
    fake_proc.stdout = fake_out
    fake_proc.stderr = ""
    with patch.object(subprocess, "run", return_value=fake_proc), \
         patch.object(minint.infra.updater, "_cli_base", return_value=["ffmpeg"]):
        yield


class TestDownloadContext:
    """DownloadContext dataclass의 기본 속성 테스트."""

    def test_defaults(self):
        ctx = DownloadContext(cfg={}, current_url="https://youtu.be/test")
        assert ctx.current_url == "https://youtu.be/test"
        assert ctx.current_file is None
        assert ctx.live_partially_saved is False
        assert ctx.v_spec == {}
        assert ctx.speed_win is None
        assert ctx._errors == []

    def test_add_error(self):
        ctx = DownloadContext(cfg={}, current_url="https://youtu.be/test")
        ctx.add_error("download failed")
        assert ctx.errors == ["download failed"]
        assert len(ctx.errors) == 1


class TestEmitDl:
    """emit_dl: DL 단계 진행률 이벤트 라벨링 검증 (v3.3.0: LogEvent 반환 → _rendered로 컬럼화)."""

    def test_run_format(self):
        line = _rendered(emit_dl(status="RUN", scope="YT", speed="12.4M/s", pct=65.0, bar_frac=0.65))
        assert "RUN" in line
        assert "YT" in line
        assert "12.4M/s" in line
        assert "65%" in line

    def test_done_with_title(self):
        line = _rendered(emit_dl(status="DONE", scope="YT", speed="-", pct=100.0, bar_frac=1.0, msg="video title"))
        assert "DONE" in line
        assert "video title" in line

    def test_minimal_args(self):
        event = emit_dl(status="SKIP")
        assert event.status == "SKIP"
        line = _rendered(event)
        assert "SKIP" in line
        assert line.strip() != ""


class TestEmitErr:
    """emit_err: 실패 이벤트 라벨링 검증 (v3.3.0: LogEvent 반환 → _rendered로 컬럼화)."""

    def test_err_format(self):
        line = _rendered(emit_err("age restricted"))
        assert "FAIL" in line
        assert "age restricted" in line

    def test_err_truncates_long_msg(self):
        long_msg = "x" * 200
        event = emit_err(long_msg)
        assert event.status == "FAIL"
        assert event.msg == long_msg
        line = _rendered(event)
        assert "FAIL" in line


class TestPotProviderFacade:
    """minint.infra.pot_provider_service facade: minint.infra.node_provider_service/minint.infra.pot_server 함수 재수출 검증."""

    def test_reexports_from_node_provider(self):
        """facade가 minint.infra.node_provider_service 함수들을 올바르게 재수출하는지 확인."""
        # [F8] bundled_npm_ok은 삭제됨 — 판정은 manifest 표에 위임. 목록에
        # 다시 넣으면 이중 판정이 부활한 것이므로 이 단언이 방벽이다.
        for name in ["node_exe", "node_major_version", "npm_exe", "node_ok",
                      "ensure_node_runtime"]:
            assert hasattr(minint.infra.pot_provider_service, name), f"pot_provider.{name} missing"
            assert getattr(minint.infra.pot_provider_service, name) is getattr(minint.infra.node_provider_service, name), \
                f"pot_provider.{name} is not node_provider.{name}"
        assert not hasattr(minint.infra.pot_provider_service, "bundled_npm_ok")

    def test_reexports_from_pot_server(self):
        """facade가 minint.infra.pot_server 함수들을 올바르게 재수출하는지 확인."""
        for name in ["server_home", "latest_server_ver", "server_installed_ver",
                      "built_server_js", "pot_readiness", "_spawn_existing", "ensure_node_server",
                      "download_and_install_source"]:
            assert hasattr(minint.infra.pot_provider_service, name), f"pot_provider.{name} missing"
            assert getattr(minint.infra.pot_provider_service, name) is getattr(minint.infra.pot_server_service, name), \
                f"pot_provider.{name} is not pot_server.{name}"

    def test_pot_readiness_contract(self):
        """pot_readiness: 네트워크·Popen 없이 (bool, str) 반환."""
        from minint.infra.pot_server_service import pot_readiness
        ready, reason = pot_readiness()
        assert isinstance(ready, bool)
        assert isinstance(reason, str) and reason != ""

    def test_deps_pot_readiness_labels(self):
        """check_deps POT 분기: FAIL 오경보 금지 — OK running / SKIP *."""
        from minint.infra import updater
        results = {
            label: (status, msg, verdict)
            for label, status, msg, verdict, _version in updater.check_deps()
        }
        assert "pot" in results
        status, msg, gate = results["pot"]
        assert status in ("OK", "SKIP"), f"POT DEPS must not FAIL on idle: {status} {msg}"
        # [ADR-018] verdict가 status 파싱 없이 같은 결론을 준다 —
        # 소비자는 문자열이 아니라 **enum**을 읽어야 한다.
        from minint.infra.provisioning.verdict import Gate

        assert gate in (Gate.OK, Gate.REBUILD), f"pot gate 이상: {gate!r}"
        if status == "OK":
            assert msg == "running"
            assert gate is Gate.OK, "running인데 gate가 REBUILD다"
        else:
            assert msg in ("standby", "no build", "node missing", "unknown")
            if msg == "standby":
                assert gate is Gate.OK, "standby는 준비됨이므로 gate=OK"
            else:
                assert gate is Gate.REBUILD, (
                    f"{msg}는 재구성 대상인데 gate={gate!r}"
                )

    def test_prewarm_lock_mutual_exclusion(self):
        """acquire_prewarm_lock: 루프백 소켓 바인딩 상호배제 + 해제 후 재획득.

        [신 API] 파일 락(O_EXCL + PID + mtime)이 루프백 소켓 바인딩으로 교체됐다.
        stale 파일 자체가 없으므로 잔재 검사는 없다 — 상호배제만 단언한다.
        """
        from minint.infra import pot_server_service as pot_server
        fd1 = pot_server.acquire_prewarm_lock(timeout=0)
        assert fd1 is not None, "first lock acquire must succeed"
        try:
            fd2 = pot_server.acquire_prewarm_lock(timeout=0)
            assert fd2 is None, "second acquire while held must fail"
        finally:
            pot_server.release_prewarm_lock(fd1)
        fd3 = pot_server.acquire_prewarm_lock(timeout=0)
        assert fd3 is not None, "re-acquire after release must succeed"
        pot_server.release_prewarm_lock(fd3)

    def test_prewarm_lock_dead_holder_releasable(self):
        """홀더 사망 시 락이 남지 않는다 — stale 회수 검사가 불필요한 이유.

        [신 API] 소켓 바인딩은 OS가 회수하므로 stale 파일 상태 자체가 없다.
        close(비정상 종료 시뮬레이션) 후 재획득이 되면 stale 불능이 증명된다.
        구 `test_prewarm_lock_stale_recovery` + `live_holder_not_reclaimed` 대체.
        """
        import socket

        from minint.infra import pot_server_service as pot_server
        fd1 = pot_server.acquire_prewarm_lock(timeout=0)
        assert fd1 is not None
        assert isinstance(fd1, socket.socket)
        fd1.close()  # release 없이 사망 시뮬레이션
        fd2 = pot_server.acquire_prewarm_lock(timeout=0)
        assert fd2 is not None, "dead holder must not block re-acquire"
        pot_server.release_prewarm_lock(fd2)

    def test_pot_readiness_stale(self):
        """pot_readiness(check_stale): 버전 불일치 시 stale reason."""
        from unittest.mock import patch

        from minint.infra import pot_server_service as pot_server
        with patch.object(minint.infra.pot_server_service, "built_server_js", return_value="/tmp/main.js"), \
             patch("minint.infra.node_provider_service.node_exe", return_value="/tmp/node"), \
             patch.object(minint.infra.pot_server_service, "server_installed_ver", return_value="1.3.1"), \
             patch.object(minint.infra.pot_server_service, "latest_server_ver", return_value="1.3.2"):
            ready, reason = pot_server.pot_readiness(check_stale=True)
            assert ready is False
            assert "stale" in reason
        # 네트워크 실패(None) 시 판정 유지
        with patch.object(minint.infra.pot_server_service, "built_server_js", return_value="/tmp/main.js"), \
             patch("minint.infra.node_provider_service.node_exe", return_value="/tmp/node"), \
             patch.object(minint.infra.pot_server_service, "server_installed_ver", return_value="1.3.1"), \
             patch.object(minint.infra.pot_server_service, "latest_server_ver", return_value=None):
            ready, reason = pot_server.pot_readiness(check_stale=True)
            assert ready is True
            assert reason == "standby"

    def test_check_deps_single_call(self):
        """check_deps(log_func): POT 판정+로그 단일 호출 (중복 standby 금지)."""
        from unittest.mock import patch

        from minint.infra import updater
        notes = []
        with patch("minint.infra.pot_server_service.built_server_js", return_value="/tmp/main.js"), \
             patch("minint.infra.node_provider_service.node_exe", return_value="/tmp/node"), \
             patch("minint.infra.po_client.server_ping", return_value=False):
            results = {
                label: (status, msg, verdict)
                for label, status, msg, verdict, _version in updater.check_deps(
                    log_func=notes.append
                )
            }
        assert results["pot"][0] == "SKIP"
        from minint.infra.provisioning.verdict import Gate

        assert results["pot"][2] is Gate.OK, (
            f"pot gate가 OK가 아니다: {results['pot'][2]!r} — "
            "빌드까지 있으면 준비 완료여야 한다"
        )
        assert len(notes) == 1, f"readiness log must fire once, got {len(notes)}"

    def test_cli_raw_returns_full_output(self):
        """cli_raw: 수집층은 원문 전량 반환 (절취는 truncate_for_full_log가 담당)."""
        from minint.infra import updater
        long_line = "configuration: " + "x" * 500
        with patch_cli_raw_output(long_line + "\nline2\nline3"):
            cmdline, out = updater.cli_raw("ffmpeg", "-version")
        assert cmdline is not None
        out_lines = out.splitlines()
        assert len(out_lines) == 3  # 수집층 절단 없음
        assert len(out_lines[0]) == len(long_line)

    def test_truncate_for_full_log(self):
        """truncate_for_full_log: configuration 블록 제거 + max_lines 초과 시 절단 꼬리."""
        from minint.infra import updater

        # 1. configuration: 및 하위 빌드 설정 줄이 완벽히 제거되는지 검증
        ffmpeg_sample = (
            "ffmpeg version 7.1 Copyright (c) 2000-2024 the FFmpeg developers\n"
            "built with gcc 14.2.0 (Rev1, Built by MSYS2 project)\n"
            "configuration: --enable-gpl --enable-version3 --enable-static\n"
            "  libavutil      59. 39.100 / 59. 39.100\n"
            "  libavcodec     61. 19.100 / 61. 19.100\n"
            "libavdevice    61.  3.100 / 61.  3.100\n"
        )
        cleaned = updater.truncate_for_full_log(ffmpeg_sample, max_lines=6)
        assert "configuration:" not in cleaned
        assert "--enable-gpl" not in cleaned
        # configuration 블록 제거 후 3줄만 남으므로 절단 꼬리가 붙지 않아야 정상
        assert "lines truncated" not in cleaned

        # 2. 일반 로그에서 max_lines 초과 시 정상적으로 절단 꼬리가 부착되는지 검증
        long_log = "\n".join(f"log line {i}" for i in range(10))
        truncated = updater.truncate_for_full_log(long_log, max_lines=5)
        lines = truncated.splitlines()
        assert len(lines) == 6  # 상위 5줄 + 절단 꼬리 1줄
        assert lines[-1] == "… (5 lines truncated)"

    def test_prewarm_lock_log_callback(self):
        """log_func 콜백: 획득/해제/경합 경로에서 호출됨."""
        from minint.infra import pot_server_service as pot_server
        notes = []
        fd = pot_server.acquire_prewarm_lock(timeout=0, log_func=notes.append)
        assert fd is not None
        assert any("acquired" in m for m in notes)
        try:
            busy_notes = []
            fd_busy = pot_server.acquire_prewarm_lock(
                timeout=0, log_func=busy_notes.append)
            assert fd_busy is None, "held lock must fail fast"
            assert any("busy" in m for m in busy_notes)
        finally:
            pot_server.release_prewarm_lock(fd, log_func=notes.append)
        assert any("released" in m for m in notes)

    def test_raw_bus_fanout(self):
        """raw(): 포함관계 계약 — history/F12=전량, TUI=to_tui 선택 (v3.3.0).

        구 병렬-분리 계약(full_only 존재)은 v3.3.0에서 폐기 — 채널은 to_tui 1비트.
        """
        from minint.core.diagnostics import raw_log_handler as raw_log
        concise_got, full_got = [], []
        raw_log.subscribe_concise(lambda m, is_status=False, is_error=False: concise_got.append(m))
        raw_log.subscribe_full(lambda m, t=None: full_got.append(m))
        # to_tui=True → concise+TUI + full(F12) + history 전량
        event = emit_dl(status="RUN", scope="YT", msg="staged")
        raw_log.raw("pot-test", event, to_tui=True)
        raw_log.flush()
        assert concise_got and concise_got[-1] is event
        assert full_got and full_got[-1] is event
        # to_tui=False → full(F12)+history만, concise 제외
        n0 = len(concise_got)
        raw_log.raw("pot-test", "plain detail message")
        raw_log.flush()
        assert len(concise_got) == n0
        assert full_got and "plain detail message" in full_got[-1].msg

    def test_reexports_from_po_client(self):
        """facade가 minint.infra.po_client 함수들을 올리바르게 재수출하는지 확인."""
        # [F3] fetch_po_token은 삭제됨 — 직접 주입 폐지(ADR-008). 목록에
        # 다시 넣으면 위임이 깨진 것이므로 이 단언이 방벽이다.
        for name in ["DEFAULT_HOST", "DEFAULT_PORT", "probe_server"]:
            assert hasattr(minint.infra.pot_provider_service, name), f"pot_provider.{name} missing"
            assert getattr(minint.infra.pot_provider_service, name) is getattr(minint.infra.po_client, name), \
                f"pot_provider.{name} is not po_client.{name}"
        assert not hasattr(minint.infra.pot_provider_service, "fetch_po_token")
        assert not hasattr(minint.infra.pot_provider_service, "clean_stale_plugin")


class TestContextPipelineFlow:
    """DownloadContext가 파이프라인 함수들과 함께 흐르는 흐름 테스트."""

    def test_emit_dl_passes_status_scope_and_pct(self):
        """emit_dl이 status/scope/pct를 이벤트에 그대로 실어 렌더링하는지 검증.

        [F841 정정] 종전에는 사용하지도 않는 `ctx = DownloadContext(...)`를 만들고
        emit_dl에 넘기지 않아, 테스트명("ctx 속성을 사용하는지")과 실제 검증이
        어긋났다. emit_dl은 ctx를 받지 않는 순수 함수이므로 죽은 생성을 제거하고
        이름을 실제 검증 대상에 맞춘다.
        """
        # progress_emitter에서 emit_dl 호출 패턴 시뮬레이션
        line = _rendered(emit_dl(
            status="RUN",
            scope="YT",
            speed="-",
            pct=50.0,
        ))
        assert "RUN" in line
        assert "YT" in line  # scope propagation
        assert "50%" in line  # pct in gauge
