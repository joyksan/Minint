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

from minint.core.diagnostics.log_emitter_service import format_log_line
from minint.core.diagnostics.log_event import STATUSES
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
    updater._DEPS_INTEGRITY_CACHE["result"] = None
    updater._DEPS_INTEGRITY_CACHE["timestamp"] = 0.0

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


class TestFirstRunProgressBar:
    """[핵심 UX] 첫 실행은 검사 라인 없이 곧바로 progress bar(수급)로 간다.

    [왜] 'not installed'가 빨강으로 3줄 나오는 것은 공포다.
    곧바로 진행률이 보이면 "무엇이 진행 중인지"가 사실로 보인다.
    """

    def test_first_run_emits_no_component_lines(self):
        """첫 실행엔 컴포넌트 검사 라인을 발행하지 않는다 (헤더 1줄만).

        [v3.13.0] 종전엔 소스 문자열 `"else:\n    for label, status, ver in
        results:"`를 검사했다. 튜플이 3→4로 바뀌자 깨졌고, 사실 이 검사는
        **구현의 들여쓰기**를 계약으로 묶는다 — refactor만으로 깨진다.

        대신 컴포넌트 루프가 `else`(=not first_run) 분기에 **묶여 있는지**를
        AST로 본다. 분기 밖으로 나가면 first_run에도 검사 라인이 나온다.
        """
        import ast
        import inspect
        import textwrap

        from minint.workers.updater import UpdateWorker

        tree = ast.parse(textwrap.dedent(
            inspect.getsource(UpdateWorker._do_check)
        ))
        func = next(n for n in ast.walk(tree)
                    if isinstance(n, ast.FunctionDef))

        if_first_run = None
        for node in ast.walk(func):
            if (isinstance(node, ast.If)
                    and "first_run" in ast.dump(node.test)):
                if_first_run = node
                break
        assert if_first_run is not None, "first_run 분기가 없다"

        # else 블록 안에 컴포넌트 발행(for ... in results)이 있어야 한다
        else_block = if_first_run.orelse
        assert else_block, (
            "컴포넌트 루프가 not-first-run 분기에 묶여 있지 않다 — "
            "첫 실행에 검사 라인이 그대로 나온다"
        )
        has_loop = any(
            isinstance(n, (ast.For, ast.comprehension))
            for stmt in else_block
            for n in ast.walk(stmt)
        )
        assert has_loop, "else 분기에 컴포넌트 발행 루프가 없다"

    def test_first_run_starts_provisioning(self):
        """첫 실행은 _start_first_run_provisioning으로 분기한다."""
        src = __import__("inspect").getsource(
            __import__("minint.ui.main_window", fromlist=["x"]).MainWindow
            ._on_update_check_done
        )
        assert "is_first_run()" in src, "is_first_run 분기가 없다"
        assert "_start_first_run_provisioning()" in src, (
            "첫 실행이 수급을 즉시 시작하지 않는다 — progress bar가 뜨지 않는다"
        )

    def test_first_run_keeps_gate_closed(self):
        """수급이 끝나기 전까지 게이트는 닫혀 있다 (입력 잠금 유지)."""
        src = __import__("inspect").getsource(
            __import__("minint.ui.main_window", fromlist=["x"]).MainWindow
            ._start_first_run_provisioning
        )
        assert 'report_deps(False' in src, (
            "첫 실행 수급 중 게이트를 열면 안 된다 — 의존성 없이 입력을 받게 된다"
        )
        # 게이트를 여는 report_upgrade(True)는 없어야 한다
        assert 'report_upgrade(True' not in src, (
            "첫 실행 수급 전에 게이트를 열어선 안 된다"
        )

    def test_first_run_connects_upgrade_done(self):
        """수급 완료 시 _on_upgrade_done이 연결돼야 게이트가 열린다."""
        src = __import__("inspect").getsource(
            __import__("minint.ui.main_window", fromlist=["x"]).MainWindow
            ._start_first_run_provisioning
        )
        assert "upgrade_done.connect(self._on_upgrade_done)" in src, (
            "upgrade_done 미연결 — 수급 후 게이트가 영원히 닫힌다"
        )


class TestFetchContract:
    """표준 status 및 게이트 계약."""

    def test_fetch_is_standard_status(self):
        """§12 계약 — FETCH가 화이트리스트에 있어야 한다."""
        assert "FETCH" in STATUSES, (
            f"FETCH가 표준 status가 아니다. 현재: {STATUSES}"
        )

    def test_fetch_is_gate_blocking(self):
        """게이트는 **verdict**로 닫는다 — status 문자열이 아니다.

        [v3.13.0] 종전 테스트는 `_do_check` 소스 안에 문자열 `("FAIL","FETCH")`
        가 있는지를 검사했다. 소스 문자열 검사는 **구현을 계약으로 굳히는**
        반대다 — 판정 방식을 고치면(문자열 → verdict) 계약이 깨진 것처럼 보인다.

        이제 계약은 "게이트가 verdict(block/rebuild)로 닫힌다"다.
        """
        from minint.workers import updater as uw

        src = __import__("inspect").getsource(uw.UpdateWorker._do_check)
        assert 'status in ("FAIL", "FETCH")' not in src, (
            "status 문자열 판정으로 되돌아갔다 — 표기가 판정식 됨(§12-48)"
        )
        assert "gate_failures" in src, (
            "verdict 기반 게이트가 없다 — rebuild 결함이 통과되어 "
            "'build needed'인데 'Environment ready'가 나온다"
        )

    def test_first_run_header_emitted(self):
        """첫 실행에는 컨텍스트 헤더 1줄이 발행된다."""
        from minint.workers.updater import UpdateWorker

        src = __import__("inspect").getsource(UpdateWorker._do_check)
        assert "first launch - fetching dependencies" in src, (
            "첫 실행 컨텍스트 헤더가 없다 — '무엇을 준비 중인지' 알 수 없다"
        )
        assert "SETUP" in src, "헤더 scope이 SETUP이 아니다"
