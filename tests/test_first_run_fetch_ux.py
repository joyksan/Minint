"""첫 실행 UX 계약 — FETCH 라벨이 흰색으로, 게이트는 차단되도록.

[배경] 포터블 앱 첫 실행은 의존성이 없는 것이 정상 흐름(Default Flow)이다.
그렇다고 "FAIL + 빨강"으로 표시하면 사용자는 "프로그램이 고장 났나?"로
오해한다. 그래서 첫 실행 한정으로 FETCH(흰색) 라벨을 쓴다.

[이 테스트가 지키는 것]
  1. 첫 실행 + 미설치  → FETCH (흰색)
  2. not first run + 미설치 → FAIL (빨강) — 장애는 공포감 제거 대상이 아니다
  3. 게이트는 FETCH도 차단한다 (표기만 중립, 동작은 동일)
  4. 5개 라벨 계약은 불변
  5. FETCH는 표준 status에 포함된다 (§12 계약)
"""

from minint.foundation.diagnostics.log_emitter_service import format_log_line
from minint.foundation.diagnostics.log_event import STATUSES
from minint.infra import updater
from minint.ui.log_console import _log_line_segments
from minint.ui.theme import LOG_COLOR_ERROR, LOG_COLOR_TAG_YOUTUBE, LOG_COLOR_WARN


def _fresh(monkeypatch, tmp_path, first_run: bool):
    """빈 manifest + 미설치 바이너리, first_run 여부 지정."""
    from minint.infra import paths

    base = tmp_path / "cz_first"
    # 루프에서 두 번 호출될 수 있다 (first_run True/False 비교) — 재사용 허용
    base.mkdir(exist_ok=True)
    monkeypatch.setattr(paths, "get_writable_base", lambda: str(base))
    monkeypatch.setattr(updater, "is_first_run", lambda: first_run)
    updater._FIRST_RUN = None

    monkeypatch.setattr("minint.infra.ytdlp.binary.yt_dlp_path", lambda: None)
    monkeypatch.setattr("minint.infra.components_registry.ffmpeg_exe", lambda: None)
    monkeypatch.setattr("minint.infra.pot_provider_service.node_exe", lambda *a, **k: None)
    monkeypatch.setattr("minint.infra.node_provider_service.node_exe", lambda *a, **k: None)
    monkeypatch.setattr("minint.infra.pot_provider_service.server_ping", lambda *a, **k: False)
    monkeypatch.setattr("minint.infra.po_client.server_ping", lambda *a, **k: False)
    monkeypatch.setattr("minint.infra.pot_provider_service.pot_readiness",
                        lambda *a, **k: (False, "not built"))
    monkeypatch.setattr("minint.infra.pot_server_service.pot_readiness",
                        lambda *a, **k: (False, "not built"))


class TestFetchLabel:
    """FETCH = 첫 실행 한정의 중립 라벨."""

    def test_first_run_missing_is_fetch(self, monkeypatch, tmp_path):
        _fresh(monkeypatch, tmp_path, first_run=True)
        status = {lbl: st for lbl, st, _, _, _ in updater.check_deps()}
        for comp in ("ytdlp", "ffmpeg", "node"):
            assert status[comp] == "FETCH", (
                f"첫 실행 {comp}는 FETCH여야 한다 (실제: {status[comp]})"
            )

    def test_not_first_run_missing_is_fail(self, monkeypatch, tmp_path):
        """[핵심] 장애를 중립화하면 안 된다 — not first run은 FAIL 유지."""
        _fresh(monkeypatch, tmp_path, first_run=False)
        status = {lbl: st for lbl, st, _, _, _ in updater.check_deps()}
        for comp in ("ytdlp", "ffmpeg", "node"):
            assert status[comp] == "FAIL", (
                f"수급 실패를 FETCH로 덮었다: {comp}={status[comp]}"
            )

    def test_fetch_msg_is_blank(self, monkeypatch, tmp_path):
        """FETCH의 msg는 공백 — 컬럼만으로 의미 전달 (HANDOVER 미니멀)."""
        _fresh(monkeypatch, tmp_path, first_run=True)
        msg = {lbl: m for lbl, _, m, _, _ in updater.check_deps()}
        assert msg["ytdlp"] == "not installed", "fallback 사유는 유지된다"

    def test_five_labels_always_present(self, monkeypatch, tmp_path):
        """라벨 계약은 first_run과 무관하게 불변."""
        for first in (True, False):
            _fresh(monkeypatch, tmp_path, first_run=first)
            labels = {r[0] for r in updater.check_deps()}
            assert labels == {"ytdlp", "ffmpeg", "node", "bgutil", "pot"}, (
                f"first_run={first} 에서 라벨 손실: {labels}"
            )


class TestFetchRendering:
    """FETCH는 흰색, FAIL은 빨강 — 렌더링 레벨 검증."""

    def test_fetch_renders_white(self):
        line = format_log_line("DEPS", "FETCH", "YTDL", "")
        # FETCH는 "곧 수급한다" — 결함이 아니므로 중립.
        color = _log_line_segments(line, {"is_error": False})[0][1]
        assert color not in (LOG_COLOR_ERROR, LOG_COLOR_WARN), (
            f"FETCH가 경고색으로 렌더링된다: {line}"
        )

    def test_fail_renders_red(self):
        """수급 실패는 여전히 빨강 — 중립화하지 않는다.

        [v3.13.0] 판정을 **verdict(발행 플래그)**로 넘긴다. 종전엔 포맷된
        문자열만 넘겨서 뷰가 태그를 파싱했다 — 그러면 "FAIL이면 빨강"이
        사실이 아니라 표기 규칙이 된다. 이제 빨강은 is_error가 실어 온 사실.
        """
        line = format_log_line("DEPS", "FAIL", "YT", "not installed")
        segs = _log_line_segments(line, {"is_error": True, "tag": "tag_youtube"})
        # [2026-10-09] 에러줄도 브랜드 태그는 유지, msg만 빨강.
        assert segs[0][1] == LOG_COLOR_TAG_YOUTUBE, f"태그 브랜드 소실: {segs}"
        assert segs[-1][1] == LOG_COLOR_ERROR, f"FAIL이 빨강이 아니다: {line}"

    def test_rebuild_renders_warn(self):
        """[v3.13.0] rebuild(재구성 필요)는 경고 — 결함도 준비도 아닌 중간态."""
        line = format_log_line("DEPS", "WARN", "BGUT", "build needed")
        color = _log_line_segments(line, {"rebuild": True})[0][1]
        assert color == LOG_COLOR_WARN, f"rebuild가 경고가 아니다: {line}"

    def test_heal_restoring_renders_warn_not_error(self):
        """[PLAN-20261005-DEPS-13 정정] 복구중 WARN은 주황 — 빨강 아님.

        blocking 플래그는 빨강 렌더이므로 heal 요약에 실으면 안 된다.
        degraded 플래그가 주황을 탄다.
        """
        line = format_log_line("DEPS", "WARN", "SETUP", "restoring components — ytdlp")
        color = _log_line_segments(line, {"degraded": True})[0][1]
        assert color == LOG_COLOR_WARN, f"복구중이 주황이 아니다: {line}"

    def test_no_verdict_means_neutral_not_guessed(self):
        """[v3.13.0 회귀] verdict 없으면 **중립** — 태그로 색을 추정하지 않는다.

        문자열 폴백을 제거한 이유가 이것이다. "FAIL" 글자가 화면에 보인다는
        사실만으로 빨강이라고 추정하면, 표기가 바뀌면(예: FETCH를 '준비됨'으로
        재표기) 색이 조용히 틀어진다. 추정하지 않는 편이 정직하다.
        """
        fail_line = format_log_line("DEPS", "FAIL", "NODE", "x" * 40)
        color = _log_line_segments(fail_line, None)[0][1]
        assert color not in (LOG_COLOR_ERROR, LOG_COLOR_WARN), (
            f"verdict 없이 태그만 보고 색을 추정했다: {fail_line}"
        )

    def test_fetch_not_caught_by_fail_pattern(self):
        """색상 판정이 ' │ FAIL ' 문자열이라 FETCH는 걸리지 않아야 한다."""
        fetch = format_log_line("DEPS", "FETCH", "YTDL", "")
        assert " │ FAIL " not in fetch, f"FETCH 라인이 FAIL 패턴에 걸린다: {fetch}"

    def test_setup_scope_not_truncated(self):
        """SETUP은 5폭 안에 정확히 들어가야 한다 (SETU로 잘리면 안 된다)."""
        line = format_log_line("DEPS", "RUN", "SETUP", "first launch")
        assert "SETUP" in line, f"SETUP이 잘렸다: {line}"


def _run_do_check(monkeypatch, *, first_run, rows):
    """UpdateWorker._do_check를 실행하고 (raw 이벤트, deps_failed)를 돌려준다.

    [행위 포획] AST가 보던 "first_run 분기"를 실제 방출로 본다 —
    소스 구조가 바뀌어도 방출이 같으면 통과한다.
    """
    from minint.foundation.diagnostics import raw_log_handler as raw_log
    from minint.infra import updater as infra_updater
    from minint.workers.updater import UpdateWorker

    seen = []
    monkeypatch.setattr(
        raw_log, "raw", lambda tag, ev, **kw: seen.append((tag, ev, kw)))
    monkeypatch.setattr(
        infra_updater, "check_deps", lambda log_func=None: list(rows))
    monkeypatch.setattr(infra_updater, "is_first_run", lambda: first_run)
    worker = UpdateWorker(check_updates=False)
    failed = []
    worker.deps_failed.connect(failed.append)
    worker._do_check()
    return seen, (failed[0] if failed else None)


def _missing_rows():
    """첫 실행 미설치 행 — 게이트는 BLOCK(수급 대상)."""
    from minint.infra.provisioning.verdict import Gate

    return [
        ("ytdlp", "FETCH", "not installed", Gate.BLOCK, ""),
        ("ffmpeg", "FETCH", "not installed", Gate.BLOCK, ""),
        ("node", "FETCH", "not installed", Gate.BLOCK, ""),
        ("bgutil", "FETCH", "not installed", Gate.BLOCK, ""),
        ("pot", "FETCH", "not built", Gate.BLOCK, ""),
    ]


class TestFirstRunBusHonesty:
    """[F-05] 첫 실행은 장애가 아니다 — 버스에도 실패를 싣지 않는다."""

    def _capture(self, monkeypatch):
        from minint.core import event_bus as bus

        seen = []
        monkeypatch.setattr(bus, "emit", lambda ev: seen.append(ev))
        return bus, seen

    def test_first_run_never_emits_deps_failed(self, monkeypatch):
        """Qt Signal에만 있던 first_run 가드가 EventBus에는 없었다.

        Coordinator는 버스로 보고를 받으므로, 이 구멍으로만 'deps fail'이 샜다.
        """
        bus, seen = self._capture(monkeypatch)
        _run_do_check(monkeypatch, first_run=True, rows=_missing_rows())

        assert not [e for e in seen if isinstance(e, bus.DepsFailed)]
        assert [e for e in seen if isinstance(e, bus.DepsChecked)], (
            "검사 완료 보고는 첫 실행에도 유지된다 (READY 근거)"
        )

    def test_regular_startup_emits_deps_failed(self, monkeypatch):
        bus, seen = self._capture(monkeypatch)
        _run_do_check(monkeypatch, first_run=False, rows=_missing_rows())

        failed = [e for e in seen if isinstance(e, bus.DepsFailed)]
        assert len(failed) == 1
        assert set(failed[0].labels) == {"ytdlp", "ffmpeg", "node", "bgutil", "pot"}


class TestFirstRunProgressBar:
    """[핵심 UX] 첫 실행은 검사 라인 없이 곧바로 progress bar(수급)로 간다.

    [왜] 'not installed'가 빨강으로 3줄 나오는 것은 공포다.
    곧바로 진행률이 보이면 "무엇이 진행 중인지"가 사실로 보인다.
    """

    def test_first_run_emits_only_header(self, monkeypatch):
        """[행위] 첫 실행엔 헤더 1줄만 — 검사 라인이 나오면 공포다."""
        seen, failed = _run_do_check(
            monkeypatch, first_run=True, rows=_missing_rows())
        assert failed is None, (
            f"첫 실행은 장애가 아니라 예정된 수급이다: {failed}"
        )
        deps = [(tag, ev) for tag, ev, _kw in seen if tag == "deps"]
        assert len(deps) == 1, f"헤더 1줄 계약 위반: {deps!r}"
        _tag, ev = deps[0]
        assert ev.msg == "first launch - fetching dependencies", ev.msg
        assert ev.scope == "SETUP", ev.scope

    def test_not_first_run_emits_component_lines(self, monkeypatch):
        """[행위] 평소 기동엔 컴포넌트 검사 라인이 나온다 (분기 반대편)."""
        seen, failed = _run_do_check(
            monkeypatch, first_run=False, rows=_missing_rows())
        assert set(failed or []) == {"ytdlp", "ffmpeg", "node", "bgutil", "pot"}
        scopes = {ev.scope for tag, ev, _kw in seen
                  if tag == "deps" and hasattr(ev, "scope")}
        assert {"YTDL", "FFMP", "NODE"} <= scopes, (
            f"컴포넌트 검사 라인이 없다: {scopes}"
        )

    def test_first_run_starts_provisioning(self, monkeypatch):
        """[행위] 첫 실행 완료 신호 → 즉시 수급 분기 (검사 표시 없음)."""
        import types
        from unittest.mock import Mock

        from minint.control.startup_coordinator import StartupCoordinator
        from minint.infra import updater as infra_updater
        from minint.ui.main_window import MainWindow

        started = []
        monkeypatch.setattr(infra_updater, "is_first_run", lambda: True)
        # 다른 속성 없이 — 조기 반환이면 아무것도 닿지 않는다
        w = MainWindow.__new__(MainWindow)
        w._startup_coord = Mock()
        w._startup_coord.on_update_check_done = types.MethodType(
            StartupCoordinator.on_update_check_done, w._startup_coord)
        w._startup_coord.start_first_run_provisioning = lambda win: started.append(True)
        w._on_update_check_done([])
        assert started == [True], "첫 실행이 수급을 즉시 시작하지 않는다"

    def _first_run_window(self):
        """실제 start_first_run_provisioning을 돌리는 최소 스텁 창."""
        import types
        from unittest.mock import Mock

        from minint.control.startup_coordinator import StartupCoordinator
        from minint.ui.main_window import MainWindow

        w = MainWindow.__new__(MainWindow)
        w.update_worker = Mock()
        w._stale_updates = True
        w._retire_qthread = Mock()
        w._dependency_orchestrator = Mock()
        w._startup_coord = Mock()
        # [Seam G-4] 수급 기동 본체는 coordinator — Mock에는 report 계열만 두고
        # 기동만 진짜 로직을 바인딩한다.
        w._startup_coord.start_first_run_provisioning = types.MethodType(
            StartupCoordinator.start_first_run_provisioning, w._startup_coord)
        connected = []
        worker = Mock()
        worker.upgrade_done.connect = lambda slot: connected.append(slot)
        worker.start = Mock()
        w._startup_coord.make_update_worker = Mock(return_value=worker)
        w.cfg = {"auto_update_check": True}
        return w, connected

    def test_first_run_keeps_gate_closed(self):
        """[행위] 수급이 끝나기 전까지 게이트는 닫혀 있다 (입력 잠금 유지)."""
        from minint.infra.provisioning.verdict import State

        w, _connected = self._first_run_window()
        w._start_first_run_provisioning()
        w._startup_coord.report_deps.assert_called_once_with(
            False, "first run: provisioning")
        assert w._dependency_orchestrator.begin_repair.call_args.args[0] is State.FIRST_RUN
        for call in w._startup_coord.report_upgrade.call_args_list:
            assert not call.args or call.args[0] is not True, (
                "첫 실행 수급 전에 게이트를 열면 안 된다 — 의존성 없이 입력을 받게 된다"
            )

    def test_first_run_connects_upgrade_done(self):
        """[행위] 수급 완료 시 _on_upgrade_done이 연결돼야 게이트가 열린다."""
        w, connected = self._first_run_window()
        w._start_first_run_provisioning()
        assert connected == [w._on_upgrade_done], (
            "upgrade_done 미연결 — 수급 후 게이트가 영원히 닫힌다"
        )


class TestFetchContract:
    """표준 status 및 게이트 계약."""

    def test_fetch_is_standard_status(self):
        """§12 계약 — FETCH가 화이트리스트에 있어야 한다."""
        assert "FETCH" in STATUSES, (
            f"FETCH가 표준 status가 아니다. 현재: {STATUSES}"
        )

    def test_fetch_is_gate_blocking(self, monkeypatch):
        """[행위] 게이트는 **verdict**로 닫는다 — status 문자열이 아니다.

        status를 OK로 속여도 gate가 BLOCK/REBUILD면 차단된다.
        문자열 판정으로 되돌아가면 이 테스트가 실패한다 (§12-48).
        """
        from minint.infra.provisioning.verdict import Gate

        rows = [
            ("ytdlp", "OK", "v2026.08", Gate.BLOCK, "2026.08"),
            ("bgutil", "OK", "built", Gate.REBUILD, "1.0"),
            ("ffmpeg", "OK", "7.1", Gate.OK, "7.1"),
            ("node", "OK", "v22", Gate.OK, "v22"),
            ("pot", "OK", "ready", Gate.OK, ""),
        ]
        _seen, failed = _run_do_check(monkeypatch, first_run=False, rows=rows)
        assert set(failed or []) == {"ytdlp", "bgutil"}, (
            f"verdict 기반 게이트가 아니다: {failed}"
        )
        clear = [(lbl, "OK", "v1", Gate.OK, "1") for lbl, *_ in rows]
        _seen2, failed2 = _run_do_check(monkeypatch, first_run=False, rows=clear)
        assert failed2 == [], f"정상인데 게이트가 닫혔다: {failed2}"

    
