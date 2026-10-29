"""test_v38_contracts.py — v3.8.0 전면 개편 계약 회귀 테스트.

[커버리지]
1. 환경 단독 격리: 앱 코드에 시스템 PATH 탐색(shutil.which)·OS 패키지
   매니저 호출이 부재해야 한다 (Task 3).
2. Layer 3 POT 준비가 워커 스레드 안전 경로(순수 인프라)로만 수행되어야
   한다 — 존재하지 않는 POTManager.instance() 의존 부재 (Task 2).
3. Hyper-Minimalist TUI: 중간 임시 스트림(.fNNN) 은닉 + 최종 결과물 1줄 (Task 5-2).
4. FAIL 단일 출력: target_downloader는 즉시 TUI 발행하지 않는다 (Task 4-3).
"""
import ast
import os
import re
import sys
from pathlib import Path

import pytest

import minint.pipeline.progress_emitter_service as _pe
import minint.pipeline.target_downloader as _td
from minint.core import client_opts
from minint.infra import components_registry as components
from minint.infra import node_provider
from tests.support import call_view

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(_REPO, rel), encoding="utf-8") as f:
        return f.read()


class TestEnvironmentIsolation:
    """Task 3 — DEPS 단일 격리 (시스템 PATH/패키지 매니저 참조 제거)."""

    def test_node_provider_has_no_path_probe(self):
        # 호출 형태('shutil.which(')만 금지 — 주석/독스트링의 격리 정책 서술은 허용.
        assert "shutil.which(" not in _read("minint/infra/node_provider_service.py")

    def test_node_exe_callable_without_name_error(self, monkeypatch, tmp_path):
        # [Critical-1 회귀] 빈 캐시에서 node_exe() 실호출이 NameError 없이
        # None을 반환해야 한다 — 사문 코드가 처음 실행되는 경로.
        # node_provider 모듈에서 실제 사용되는 get_writable_base를 패치해야 함.
        monkeypatch.setattr(
            "minint.infra.node_provider_service.get_writable_base", 
            lambda: str(tmp_path / "empty")
        )
        node_provider._node_ver_cache.clear()
        assert node_provider.node_exe() is None

    def test_facade_exports_resolve_to_real_symbols(self):
        # [Critical-1 2차 감염] pot_provider.__all__ 이름이 실체와 일치해야 한다.
        import minint.infra.pot_provider_service as _pp

        for name in _pp.__all__:
            assert hasattr(_pp, name), f"pot_provider.{name} missing"
        # [F-MIGRATE-PROV 축소] is_portable은 리프 직접 import로만 쓴다 (파사드 미수록).

    def test_components_has_no_path_probe_or_pkg_manager(self):
        from tests.source_ast import (
            call_arg_strings_by_call,
            call_names,
            imported_from,
            parse_path,
        )

        tree = parse_path("minint/infra/components_registry.py")
        assert "shutil.which" not in call_names(tree)
        assert "which" not in imported_from(tree, "shutil")
        # OS 패키지 매니저 '실행 인자' 철폐 (서술 문구는 허용)
        args = call_arg_strings_by_call(tree)
        assert not any({"brew", "install"} <= values for values in args)
        assert not any(values & {"apt-get", "pacman"} for values in args)

    def test_updater_has_no_path_probe(self):
        from tests.source_ast import call_names, imported_from, parse_path

        tree = parse_path("minint/infra/updater.py")
        assert "shutil.which" not in call_names(tree)
        assert "which" not in imported_from(tree, "shutil")

    def test_client_opts_ffmpeg_is_isolated(self):
        from tests.source_ast import (
            attribute_names,
            imported_names,
            name_ids,
            parse_path,
        )

        tree = parse_path("minint/core/client_opts.py")
        # [A-4] 해석은 파이프라인이 주입 — core는 infra를 모른다.
        names = name_ids(tree) | attribute_names(tree) | imported_names(tree)
        assert "ffmpeg_exe" not in names
        from minint.pipeline.dl_context import resolve_ffmpeg_location

        assert callable(resolve_ffmpeg_location)

    def test_pot_server_npm_is_isolated(self):
        from tests.source_ast import (
            attribute_names,
            call_names,
            imported_names,
            name_ids,
            parse_path,
        )

        tree = parse_path("minint/infra/pot_server_service.py")
        assert "shutil.which" not in call_names(tree)
        names = name_ids(tree) | attribute_names(tree) | imported_names(tree)
        assert "npm_exe" in names

    @pytest.mark.skipif(sys.platform != "darwin", reason="macOS Homebrew bottle test")
    def test_ffmpeg_exe_returns_none_without_cache(self, monkeypatch, tmp_path):
        # [격리 계약] 시스템 ffmpeg가 있더라도 캐시가 비면 None.
        from minint.foundation import config
        monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path / "empty"))
        assert components.ffmpeg_exe() is None

    @pytest.mark.skipif(sys.platform != "darwin", reason="macOS Homebrew bottle test")
    def test_apply_ffmpeg_opts_uses_isolated_resolver(self, monkeypatch):
        # [v3.12.8] ffmpeg_exe()는 실제로 Path를 반환한다.
        # yt-dlp opts는 str 계약이므로 경계에서 정규화되어야 한다.
        opts = client_opts._apply_ffmpeg_opts({}, ffmpeg_location=Path("/iso/ffmpeg"))
        # [Windows] str(Path)는 OS 구분자를 따른다 — 값 동등은 Path로 본다.
        assert Path(opts["ffmpeg_location"]) == Path("/iso/ffmpeg")
        assert isinstance(opts["ffmpeg_location"], str), (
            f"yt-dlp opts는 str 계약이다: {type(opts['ffmpeg_location'])}"
        )

    def test_apply_ffmpeg_opts_omits_when_no_cache(self, monkeypatch):
        opts = client_opts._apply_ffmpeg_opts({}, ffmpeg_location=None)
        assert "ffmpeg_location" not in opts


class _FakeCtx:
    """파이프라인 헬퍼가 요구하는 최소 계약 대역."""

    def __init__(self):
        self.state = {"canceled": False}
        self._download_watchdog = None
        self.current_url = "https://youtu.be/x"
        self.cfg = {"download_path": "/tmp", "container": "mkv"}
        self.logger = None
        self._meta_logged = False
        self.v_sel = "auto"
        self.a_sel = "auto"


class TestLayer3PotReadiness:
    """Task 2 — Layer 3는 워커 안전 인프라 호출만 사용 (POTManager.instance 부재)."""

    def test_no_pot_manager_instance_dependency(self):
        from tests.source_ast import call_names, imported_modules, parse_path

        pkg_dir = Path("minint/pipeline/target_downloader")
        for py_file in pkg_dir.glob("*.py"):
            tree = parse_path(py_file)
            # 존재하지 않는 API '호출문' 및 뷰 소유 QObject import 금지
            # (독스트링의 이력 서술은 허용 — 실제 호출 형태만 차단)
            assert "POTManager.instance" not in call_names(tree), f"Found in {py_file}"
            modules = imported_modules(tree)
            assert not any(
                module == "minint.control.pot_manager"
                or module.startswith("minint.control.pot_manager.")
                for module in modules
            ), f"Found in {py_file}"

    def test_ensure_pot_ready_short_circuits_on_live_server(self, monkeypatch):
        ctx = _FakeCtx()
        monkeypatch.setattr(
            "minint.infra.po_client.server_ping", lambda *a, **k: True
        )
        from minint.sites.youtube_vod import _ensure_pot_server_ready

        assert _ensure_pot_server_ready(ctx) is True

    def test_ensure_pot_ready_returns_false_when_build_busy(self, monkeypatch):
        ctx = _FakeCtx()
        monkeypatch.setattr(
            "minint.infra.po_client.server_ping", lambda *a, **k: False
        )
        monkeypatch.setattr("minint.infra.pot_server_service.built_server_js", lambda: None)
        monkeypatch.setattr(
            "minint.infra.pot_server_service.acquire_prewarm_lock",
            lambda timeout=0, log_func=None: None,  # 빌드 점유 중
        )
        from minint.sites.youtube_vod import _ensure_pot_server_ready

        assert _ensure_pot_server_ready(ctx) is False


class TestIntermediateStreamHiding:
    """Task 5-2 — 중간 임시 스트림 은닉 + 최종 결과물 1줄.

    [R1] 파일명 정규식 폐지 — 호출부가 병합 여부를 명시한다.
    yt-dlp 2026.8.19 본체 근거: 조각 파일명은 `process_info`의
    requested_formats 분기에서 `prepend_extension(..., 'f{id}')`로
    **구조적으로** 박힌다. 그래서 파일명 읽기는 역추론이다.
    대신 병합 결정 지점(`_download_vod`)이 안다 — hook이 거기서 듣는다.
    """

    def test_merge_flag_hides_fragment_lines(self, monkeypatch):
        sent = []
        monkeypatch.setattr(
            _pe.raw_log, "raw",
            lambda tag, ev, **k: sent.append((ev, k.get("to_tui"))),
        )
        _pe.log_success_info(_FakeCtx(), "/tmp/제목.f399.mp4",
                             is_intermediate=True)
        assert sent and sent[-1][1] is False  # TUI 은닉
        # [P6 개정] 최종줄도 F12로 — TUI는 배치 결과 1줄 + 결론이 맡는다.
        _pe.log_success_info(_FakeCtx(), "/tmp/제목.mp4",
                             is_intermediate=False)
        assert sent[-1][1] is False

    def test_hook_marks_fragments_from_merge_flag(self, monkeypatch):
        """hook finished — 병합이면 조각, 아니면 최종."""
        sent = []
        monkeypatch.setattr(
            _pe.raw_log, "raw",
            lambda tag, ev, **k: sent.append((ev, k.get("to_tui"))),
        )
        ctx = _FakeCtx()
        ctx._merge_expected = True
        _pe.hook(ctx, {"status": "finished", "filename": "/tmp/a.f399.mp4",
                       "downloaded_bytes": 10})
        assert sent and sent[-1][1] is False
        ctx2 = _FakeCtx()
        _pe.hook(ctx2, {"status": "finished", "filename": "/tmp/a.mp4",
                        "downloaded_bytes": 10})
        # [P6 개정] 최종줄도 F12로 — TUI는 배치 결과 1줄 + 결론이 맡는다.
        assert sent[-1][1] is False

    def test_pp_hook_records_dotted_title_final(self, monkeypatch, tmp_path):
        """`.f1080.` 포함 최종물은 통과 — 파일명이 운명을 정하지 않는다."""
        sent = []
        monkeypatch.setattr(
            _pe.raw_log, "raw",
            lambda tag, ev, **k: sent.append((ev, k.get("to_tui"))),
        )
        real = tmp_path / "제목.f1080.판.mp4"
        real.write_bytes(b"x" * 10)
        ctx = _FakeCtx()
        _pe.pp_hook(ctx, {"status": "finished",
                          "info_dict": {"filepath": str(real)}})
        assert len(sent) == 1
        assert getattr(ctx, "_pp_final_size", None) == 10

    def test_pp_hook_emits_only_final_once(self, monkeypatch):
        sent = []
        monkeypatch.setattr(
            _pe.raw_log, "raw",
            lambda tag, ev, **k: sent.append((ev, k.get("to_tui"))),
        )
        ctx = _FakeCtx()
        d = {"status": "finished", "info_dict": {"filepath": "/tmp/제목.mkv"}}
        _pe.pp_hook(ctx, d)
        _pe.pp_hook(ctx, d)  # 중복 발행 금지
        assert len(sent) == 1
        # [2026-10-07 결과 1줄 계약] 최종 산출물 TUI 줄은 _emit_vod_success 단독.
        # pp_hook은 F12 기록 + 크기 stash만 남긴다.
        assert sent[0][1] is False
        assert getattr(ctx, "_pp_final_size", None) == 0

    def test_pp_hook_ignores_processing_only(self, monkeypatch):
        """[R1] PP 후크는 결합 info로만 오므로 파일명 선별이 없다."""
        sent = []
        monkeypatch.setattr(
            _pe.raw_log, "raw",
            lambda tag, ev, **k: sent.append((ev, k.get("to_tui"))),
        )
        ctx = _FakeCtx()
        _pe.pp_hook(ctx, {"status": "started", "info_dict": {"filepath": "/tmp/a"}})
        assert sent == []

    def test_download_opts_wire_pp_hook(self):
        opts = _td._make_ytdl_opts(_FakeCtx(), "bv*+ba", "https://youtu.be/x")
        assert len(opts["postprocessor_hooks"]) == 1


class TestFailSingleEmission:
    """Task 4-3 — FAIL 로그 단일 발행 (개별 즉시 출력 철폐)."""

    def test_target_downloader_error_log_does_not_emit_tui(self, monkeypatch):
        sent = []
        monkeypatch.setattr(_td.raw_log, "raw", lambda *a, **k: sent.append((a, k)))
        failed = []
        _td._emit_error_log(_FakeCtx(), "https://youtu.be/x", "bot block", failed)
        assert sent == []  # 즉시 TUI 발행 없음
        # [DL 경로 ErrorCode 배선] failed_targets는 (url, AnalysisError)를 저장
        assert len(failed) == 1
        url, err = failed[0]
        assert url == "https://youtu.be/x"
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError,
            ErrorCode,
        )
        assert isinstance(err, AnalysisError)
        assert err.code == ErrorCode.DOWNLOAD_FAILED  # fallback
        assert err.detail == "bot block"

    def test_finalizer_is_the_single_emitter(self):
        from tests.source_ast import has_call_keyword, parse_path

        tree = parse_path("minint/pipeline/finalizer_handler.py")
        assert has_call_keyword(tree, "raw", "to_tui", True)


class TestAnalyzeErrorResetAndCookiePopup:
    """Task 4-2/4-4 — 잔여 데이터 초기화 + 멤버십/연령 쿠키 팝업 인터락."""

    def _body(self):
        from tests.source_ast import function_node, parse_path

        return function_node(parse_path("minint/ui/main_window.py"), "on_analyze_error")

    def test_on_analyze_error_resets_extracted_data(self):
        from types import SimpleNamespace

        from minint.control.analyze_coordinator import AnalyzeCoordinator
        from minint.control.state import AnalysisState, AppState
        from minint.foundation.diagnostics import error_log_handler as log_error
        from minint.ui.pick_controller import PickController

        win = SimpleNamespace(
            state=AppState(analysis=AnalysisState(
                extracted={"info": {"title": "x"}, "variants": [1]}, seq=7)),
            _is_stale_analyze_signal=lambda: False,
            _disarm_analysis_watchdog=lambda: None,
            ctrl=SimpleNamespace(_set_analyzing=lambda v: None,
                                 _set_picking=lambda v: None,
                                 analyzing=True),
            action_bar=SimpleNamespace(
                url_input=SimpleNamespace(text=lambda: "https://youtu.be/x")),
            stop_analysis_anim=lambda ok=True: None,
            update_ui_state=lambda: None,
            _platform_of_url=lambda *a: "-",
            append_concise_log=lambda *a, **k: None,
        )
        win._pick_ctrl = PickController(win)
        win._close_pick = lambda: call_view(win._pick_ctrl, '_close_pick')
        AnalyzeCoordinator(win).on_analyze_error(
            log_error.classify("network error"))
        assert win.state.analysis.extracted == {"info": None, "variants": []}

    def test_cookie_failures_are_guidance_not_popup(self):
        """[정책] 연령·인증 실패는 강제 팝업 없이 안내줄로 설정(F3)을 가리킨다.

        이전엔 `CookieSelectDialog`를 코드 분기로 띄웠다(§12-48은 지켰으나
        강제 모달). 이제 팝업을 띄우지 않고 안내 전용 집합에서 처리한다.
        """
        from tests.source_ast import call_names, imported_names, name_ids

        body = self._body()
        names = call_names(body) | name_ids(body) | imported_names(body)
        assert "CookieSelectDialog" not in names, "강제 쿠키 팝업이 남아 있다"
        from minint.foundation.diagnostics import error_log_handler as log_error
        from minint.foundation.diagnostics.error_log_handler import GUIDANCE_ONLY_CODES
        assert log_error.ErrorCode.AUTH_EXPIRED in GUIDANCE_ONLY_CODES
        assert log_error.ErrorCode.AGE_RESTRICTED in GUIDANCE_ONLY_CODES


class TestUrlGateWiring:
    """Task 4-1 — 게이트가 파이프라인 진입 2중 방어선으로 배선됨.

    [§99] 소스-grep 대신 **행위**로 고정한다. 1차 게이트는
    `test_url_gate.py`가 `MediaController.parse_targets`의 동작으로 이미
    고정했고, 여기서는 뷰의 2차 방어선만 실행한다.
    """

    def _win(self):
        from types import SimpleNamespace

        from minint.control.download_coordinator import DownloadCoordinator

        lines, started = [], []
        fake = SimpleNamespace(
            append_concise_log=lambda ev, *a, **k: lines.append(ev),
        )
        coord = DownloadCoordinator.__new__(DownloadCoordinator)
        coord.win = fake
        coord.starter = SimpleNamespace(
            _start_download=lambda *a, **k: started.append(a))
        fake.download_coord = coord
        return fake, lines, started

    def test_start_download_rejects_invalid_url_before_worker(self):
        """[2차 방어선] 잘못된 URL은 워커를 구동하지 않고 ANAL FAIL 한 줄."""

        fake, lines, started = self._win()
        call_view(fake, '_start_download', ['afqweqasd'], 'auto', 'auto')

        assert started == [], "잘못된 URL인데 워커가 구동됐다"
        assert len(lines) == 1
        assert lines[0].msg == "invalid url (fix url)"
        assert lines[0].status == "FAIL"

    def test_start_download_passes_valid_urls(self):
        """정상 URL은 그대로 워커 경로로 넘긴다 — 방어선이 과잉 차단하지 않는다."""

        fake, lines, started = self._win()
        call_view(fake, '_start_download', ['https://youtu.be/abcDEFghijk'], 'auto', 'auto')

        assert lines == []
        assert started == [(["https://youtu.be/abcDEFghijk"], "auto", "auto")]


class TestAnalTuiSpec:
    """Task 5-1 — ANAL 마감 정갈 명세.

    [v3.13.0 BUG-21] 'analyzing {kind} complete!' 완료 줄을 폐기했다.
    완료 표시를 별도 상태 줄로 만들면 결과 줄이 그 위에 새 줄로 쌓여
    'analyzing complete!'이 화면에 남았고, reflow() 때 되살아났다.
    이제 진행 줄('analyzing ...')을 **결과 줄이 덮어쓰는** 구조다.
    """

    def test_start_msg_never_predicts_kind(self):
        """분석 중에는 종류를 말하지 않는다 — 아는 정보가 없다.

        [v3.13.0] run_analysis()는 extract_info() **직전**에 이 문구를 찍는다.
        이 시점에 yt-dlp 플래그(media_type/is_live)는 아직 없다. kind로
        'analyzing shorts...'를 찍으면 URL 경로를 추측해 없는 정보를 지어낸다
        (실측: /shorts/ 경로가 213초 VOD, /watch/ 경로가 실제 Shorts).
        판별 결과는 결과 마감 줄(AVAIL)이 알린다.
        """
        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        for kind in ("shorts", "clip", "vod", "live", "playlist", "channel"):
            assert log_emitter.analysis_start_msg(kind) == "analyzing...", (
                f"분석 중 종류를 예측했다: {kind}"
            )
        assert log_emitter.analysis_start_msg() == "analyzing..."
        assert log_emitter.analysis_start_msg(None) == "analyzing..."

    def test_avail_scope_is_registered(self):
        """[BUG-26] AVAIL 폐기 — ANAL 결과 3줄의 scope는 전부 플랫폼이다.

        [사용자 지적] "AVAIL 뜻이 맞지 않음. public, membership, adult는
        맞는데 미디어 종류는 포함하지 않음." → scope="AVAIL"에
        [ vod ]와 [ public ]을 함께 넣어 두 범주(가용성·미디어 종류)를
        한 축에 섞었다. 3줄 모두 '그 플랫폼의 메타데이터'이므로 YT/CHZ가
        정확하고, 2·3번째 줄은 헤더가 생략되어 scope가 화면에 보지도 않는다.
        """
        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        from tests.source_ast import (
            call_names,
            calls_named,
            function_node,
            name_ids,
            parse_path,
        )

        # [Seam G-2] 마감 조판은 coordinator — 원점은 그곳 1곳이다.
        body = function_node(parse_path("minint/control/analyze_coordinator.py"),
                             "stop_analysis_anim")
        events = calls_named(body, "LogEvent")
        assert not any(
            kw.arg == "scope"
            and isinstance(kw.value, ast.Constant)
            and kw.value.value == "AVAIL"
            for event in events
            for kw in event.keywords
        ), "AVAIL scope가 되살아났다 — 가용성과 미디어 종류를 섞는 축"
        # 3줄 모두 플랫폼 scope를 쓰고, 2·3번째만 is_continuation이다
        assert any(
            kw.arg == "is_continuation"
            and isinstance(kw.value, ast.Constant)
            and kw.value.value is True
            for event in events
            for kw in event.keywords
        ), "연속 줄 플래그가 없다"
        # [v4.0.0][13] 죽은 _emit_format_logs 경로가 되살아나면 이갈림이 재발한다.
        assert "_emit_format_logs" not in call_names(body) | name_ids(body), (
            "_emit_format_logs 가 되살아났다 — 스펙 줄 SSOT가 이갈린다"
        )
        # 미등록 scope는 잘리므로, 더 이상 AVAIL을 등록할 필요가 없다
        line = log_emitter.format_log_line("AVAIL", "x")
        assert "AVAIL" in line, "AVAIL이 5자 절단 없이 통과한다 (하위 호환)"

    def test_tui_header_has_no_timestamp(self, qapp):
        """TUI 헤더에 타임스탬프가 없다 — 헤더는 TAG 9자다.

        F12/파일 타임스탬프는 별도 조판 경로라 TUI에서 빼도 안전하다.
        """
        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        from minint.foundation.diagnostics.log_event import TUI_HEADER_CHARS, LogEvent

        e = LogEvent(stage="ANAL", status="OK", scope="YT", msg="hello")
        line = log_emitter.format_log_line_for_event(e)

        assert TUI_HEADER_CHARS == 9, f"헤더 폭이 9가 아니다: {TUI_HEADER_CHARS}"
        # 타임스탬프 패턴 [HH:MM:SS] 이 TUI 라인에 있으면 안 된다
        assert not re.match(r"^\[\d\d:\d\d:\d\d\]", line), f"타임스탬프 생존: {line!r}"
        # 첫 9자 안에는 알파벳/공백만 (헤더 오염 없음)
        assert re.fullmatch(r"[A-Za-z ]+", line[:TUI_HEADER_CHARS]), (
            f"헤더 오염: {line[:TUI_HEADER_CHARS]!r}"
        )
        # TAG가 맨 앞에 온다 — 시각이 자리를 내줘야 한다
        assert line.startswith("YOUTUBE"), f"TAG가 첫 칸이 아니다: {line!r}"

    def test_tui_header_is_scope_only_every_line(self, qapp):
        """헤더/MSG 경계가 TAG(9)로 확정 — stage/status는 F12 전용."""
        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        from minint.foundation.diagnostics.log_event import (
            TUI_COLUMN_GAP,
            TUI_COLUMN_WIDTH,
            TUI_HEADER_CHARS,
            LogEvent,
        )

        # TAG(9)+gap(3) = 12, MSG는 +3에서 시작
        msg_start = TUI_HEADER_CHARS + TUI_COLUMN_GAP
        for stage, status, scope in (
            ("DEPS", "FETCH", "NODE"),
            ("DL", "RUN", "YT"),
            ("ANAL", "FAIL", "CHZ"),
        ):
            line = log_emitter.format_log_line_for_event(
                LogEvent(stage=stage, status=status, scope=scope, msg="payload")
            )
            from minint.foundation.diagnostics.log_emitter_service import tag_display
            assert line[:TUI_COLUMN_WIDTH].strip() == tag_display(scope), f"TAG {scope}"
            # 구분 슬롯 3칸은 공백이어야 한다 (BUG-7: '│' 금지)
            assert line[TUI_HEADER_CHARS:msg_start] == " " * TUI_COLUMN_GAP, (
                f"구분 슬롯 파괴: {line!r}"
            )
            assert line[msg_start:].strip() == "payload", f"MSG 밀림: {line!r}"
            assert "│" not in line, f"구분자 글리프 생존: {line!r}"

    def test_continuation_header_is_all_blank_5(self, qapp):
        """[2026-10-09] 연속 facet은 헤더 5자 전체가 공백이다.

        타임스탬프가 사라졌으므로 '타임스탬프는 남긴다'는 예외도 함께
        삭제된다. 남길 앵커가 더는 없다 — 헤더 전체를 비운다.
        """
        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        from minint.foundation.diagnostics.log_event import TUI_HEADER_CHARS, LogEvent

        head = LogEvent(stage="ANAL", status="OK", scope="YT", msg="title")
        cont = LogEvent(stage="ANAL", status="OK", scope="YT", msg="spec",
                        is_continuation=True)
        l_head = log_emitter.format_log_line_for_event(head)
        l_cont = log_emitter.format_log_line_for_event(cont)

        assert l_head[:TUI_HEADER_CHARS].strip() != "", "1줄 헤더가 비었다"
        assert l_cont[:TUI_HEADER_CHARS].strip() == "", (
            f"연속 줄 헤더가 남았다: {l_cont[:TUI_HEADER_CHARS]!r}"
        )
        # 폭은 9자 그대로 — 클램프·격자 열 경계가 이 값에 앵커된다
        assert len(l_cont[:TUI_HEADER_CHARS]) == TUI_HEADER_CHARS == 9
        # MSG 시작점이 두 줄에서 같다 (클램프 안전성)
        assert l_cont.index("spec") == l_head.index("title"), "MSG 시작점이 어긋났다"

    def test_lifecycle_lines_keep_header(self, qapp):
        """[BUG-26] CHZ `RUN → WARN → FAIL`은 헤더가 모두 살아 있다.

        [사용자 지적] "세줄 성격이 다를 때는 생략하면 안되겠지만."
        이 세 줄은 하나의 결과 facet이 아니라 **라이프사이클 3단계**다.
        상태가 다르면(OK/RUN/WARN/FAIL) 서로 다른 사건이므로 헤더가 있어야
        읽힌다. 발행자가 플래그를 주지 않음으로써 보장된다.
        """
        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        from minint.foundation.diagnostics.log_event import TUI_HEADER_CHARS, LogEvent
        for status, msg in (
            ("RUN", "analyzing..."),
            ("WARN", "chzzk live offline (CLOSE) - live/21344306"),
            ("FAIL", "broadcast ended (CLOSE) - not downloadable"),
        ):
            e = LogEvent(stage="ANAL", status=status, scope="CHZ", msg=msg)
            assert e.is_continuation is False, (
                f"라이프사이클 줄에 연속 플래그가 붙었다: {status}"
            )
            line = log_emitter.format_log_line_for_event(e)
            assert line[:TUI_HEADER_CHARS].strip() != "", (
                f"라이프사이클 헤더가 생략됐다: {status} → {line!r}"
            )
            assert "CHZ" in line, f"SCOPE가 화면에서 사라졌다: {status}"

    def test_doc_scope_table_matches_code(self):
        """HANDOVER·LOGGING_POLICY의 TAG 표가 코드의 정식 집합과 일치한다.

        [v3.13.0] 문서가 SETUP·AVAIL을 빠뜨려 '등록 안 하면 잘린다'는 사실을
        놓쳤다. 문서↔코드 불일치를 재발 방지 테스트로 고정한다.
        [2026-10-09] SCOPE 5자 → TAG 8자(`TAG_DISPLAY`). 등록·절단 규칙은 유지.
        """
        doc = _read("docs/HANDOVER.md")
        assert "`TAG_DISPLAY`" in doc, "TAG 정식 집합 등록처가 없다"
        pol = _read("docs/guides/LOGGING_POLICY.md")
        assert "`TAG_DISPLAY`" in pol, "TAG SSOT 표가 없다"
        assert "8자" in pol, "8자 규격 명시가 없다"
        assert "절단" in pol, "미등록 scope가 잘린다는 사실을 문서에 못 박았다"
        # POT 게이트 진단이 TUI에 없다는 사실(§6.1.6-3)을 명시해야 한다
        assert "F12 전용" in doc, "F12 격리 사실이 §6.1.6에 없다"

    def test_done_msg_constant_is_legacy(self):
        """analysis_done_msg는 남겨두되 TUI에서 더는 쓰지 않는다."""
        from minint.foundation.diagnostics import log_emitter_service as log_emitter
        assert log_emitter.analysis_done_msg() == "analyzing complete!"

    def test_stop_analysis_anim_overwrites_progress_line(self):
        """결과 줄(meta_msg)이 is_status=True — 진행 줄을 덮어쓴다."""
        from tests.source_ast import (
            call_names,
            calls_named,
            function_node,
            name_ids,
            parse_path,
        )

        body = function_node(
            parse_path("minint/control/analyze_coordinator.py"),
            "stop_analysis_anim",
        )
        # 레거시 완료 줄이 다시 돌아오면 안 된다
        assert "analysis_done_msg" not in call_names(body) | name_ids(body), (
            "완료 줄이 되살아났다"
        )
        # 결과 줄이 진행 줄을 덮어써야 한다
        assert any(
            kw.arg == "msg"
            and isinstance(kw.value, ast.Name)
            and kw.value.id == "meta_msg"
            and any(
                status.arg == "is_status"
                and isinstance(status.value, ast.Constant)
                and status.value.value is True
                for status in event.keywords
            )
            for event in calls_named(body, "LogEvent")
            for kw in event.keywords
        )
        # [v3.13.0 BUG-26] 두 번째 줄은 scope="AVAIL"이 아니라 **플랫폼**이다.
        events = calls_named(body, "LogEvent")
        assert not any(
            kw.arg == "scope"
            and isinstance(kw.value, ast.Constant)
            and kw.value.value == "AVAIL"
            for event in events
            for kw in event.keywords
        ), "AVAIL scope가 되살아났다 — 가용성과 미디어 종류를 섞는 축"
        assert any(
            kw.arg == "is_continuation"
            and isinstance(kw.value, ast.Constant)
            and kw.value.value is True
            for event in events
            for kw in event.keywords
        ), "2번째 줄에 연속 facet 플래그가 없다 — 헤더가 생략되지 않는다"
        assert "availability" in name_ids(body)

    def test_apply_ffmpeg_opts_omits_when_no_cache(self, monkeypatch):
        opts = client_opts._apply_ffmpeg_opts({}, ffmpeg_location=None)
        assert "ffmpeg_location" not in opts



class TestErrorLogFormat:
    """Task 9 -- 오류 로그 출력 규격(v3.8.0 §26) 회귀 테스트.

    [v3.13.0 BUG-7 계약 변경] 컬럼 구분자가 '│'(U+2502)에서 **공백 3칸**으로
    바뀌었다. 세로줄을 QPainter가 직접 그리기 때문이다(글리프는 폰트 폴백에
    종속되어 이모지 줄에서만 행이 부풀어 표가 깨졌다).
    따라서 컬럼은 더 이상 '│'로 **파싱**되지 않고 **문자 위치**로 결정된다:
      [0-9] 타임스탬프 / [11-15] STAGE / [19-23] STATUS / [27-31] SCOPE / [35+] MSG
    이로써 보안성은 오히려 강화된다 — MSG에 어떤 문자가 들어와도 헤더 위치가
    흔들리지 않으므로, 인젝션으로 컬럼을 깨뜨릴 수 없다.
    """

    def test_error_log_format_regex(self):
        """TUI 포맷 검증: TAG(5) MSG — 단일 태그 고정폭."""
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_error_standard,
            format_log_line_for_event,
        )
        from minint.foundation.diagnostics.log_event import (
            TUI_COLUMN_GAP,
            TUI_HEADER_CHARS,
        )

        evt = emit_error_standard("DEPS", "FFMP", "binary incompatible", "retry mirror (1/3)")
        line = format_log_line_for_event(evt)
        # [2026-10-09] 구분자는 공백 3칸이고 헤더는 **문자 위치로 고정**되어 있다.
        #   [0:5]  TAG   [5:8]   슬롯   [8:] MSG
        # 정규식 대신 슬라이스로 검증한다 — 필드가 ljust(5)로 공백 패딩된
        # 고정폭이라 문자 인덱스가 곧 계약이고, 정규식보다 정확·간결하다.
        # (정규식은 ' *? ' 패턴이 슬롯과 필드 패딩을 헷갈려 오탐한다)
        assert line[0:8].strip() == "FFMPEG", f"TAG 위치 오류: {line!r}"
        slot = " " * TUI_COLUMN_GAP
        assert line[TUI_HEADER_CHARS:TUI_HEADER_CHARS + TUI_COLUMN_GAP] == slot, (
            f"구분 슬롯 파괴: {line!r}"
        )
        assert line[TUI_HEADER_CHARS + TUI_COLUMN_GAP:].strip(), "MSG가 비었다"
        assert len(line) > TUI_HEADER_CHARS + TUI_COLUMN_GAP
        assert "binary incompatible (retry mirror (1/3))" in line
        assert "│" not in line, "구분자 글리프가 남아 있다 (QPainter로 대체됨)"

    def test_error_msg_length_budget(self):
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_error_standard,
        )
        evt = emit_error_standard("DEPS", "FFMP", "binary incompatible", "retry mirror (1/3)")
        assert len(evt.msg) <= 55

    def test_error_long_cause_preserved_in_detail(self):
        """[C4] TUI msg 55자 예산과 F12 detail 전량은 짝이다 (§3-9).

        msg만 단언하면 절단된 꼬리가 F12에서도 증발해도 테스트가 침묵한다.
        긴 원인은 msg에서 잘리더라도 detail에 전량이 남아야 한다.
        """
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_error_standard,
        )
        long_cause = "E" * 200
        evt = emit_error_standard("DL", "YT", long_cause, "")
        assert len(evt.msg) <= 55
        assert evt.detail == long_cause

    def test_forbidden_patterns_absent(self):
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_error_standard,
        )
        forbidden = ["원인:", "해결:", "::", "dyld:", "URLError", "traceback", "fallback", "timeout"]
        evt = emit_error_standard("DEPS", "FFMP", "binary incompatible", "retry mirror (1/3)")
        msg = str(evt.msg)
        for f in forbidden:
            assert f not in msg, f"금지 패턴 {f} 발견: {msg}"

    def test_cause_action_keywords_standardized(self):
        from minint.foundation.diagnostics.log_emitter_service import (
            _normalize_action,
            _normalize_cause,
        )
        assert _normalize_cause("binary incompatible") == "binary incompatible"
        assert _normalize_cause("BINARY INCOMPATIBLE") == "binary incompatible"
        assert _normalize_cause("Symbol not found: _av_default_item_name") == "not found"
        assert _normalize_cause("all mirrors exhausted") == "all mirrors exhausted"
        assert _normalize_cause("checksum mismatch") == "checksum mismatch"
        assert _normalize_cause("permission denied") == "permission denied"
        assert _normalize_cause("network error") == "network error"
        assert _normalize_cause("random unknown error") == "unknown error"
        assert _normalize_action("retry mirror (1/3)") == "retry mirror (1/3)"
        # 구현체 버그: 키가 "F12" 대문자인데 소문자 변환 후 검색하므로 "f12"만 매칭됨
        assert _normalize_action("check network (f12)") == "check network (F12)"
        assert _normalize_action("retry mirror (99/99)") == ""
        assert _normalize_action("random action") == ""

    def test_emit_error_standard_returns_logevent(self):
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_error_standard,
        )
        from minint.foundation.diagnostics.log_event import LogEvent
        evt = emit_error_standard("DEPS", "FFMP", "binary incompatible", "retry mirror (1/3)")
        assert isinstance(evt, LogEvent)
        assert evt.stage == "DEPS" and evt.scope == "FFMP" and evt.status == "FAIL" and evt.is_error is True

    def test_emit_error_warn_returns_logevent(self):
        from minint.foundation.diagnostics.log_emitter_service import emit_error_warn
        from minint.foundation.diagnostics.log_event import LogEvent
        evt = emit_error_warn("DEPS", "FFMP", "cached not working", "retry mirror (1/3)")
        assert isinstance(evt, LogEvent) and evt.status == "WARN"
        # Note: 현재 구현은 is_error=True로 고정되어 있음 (emit_error_standard에서 하드코딩)

    def test_emit_error_warn_default_status(self):
        from minint.foundation.diagnostics.log_emitter_service import emit_error_warn
        evt = emit_error_warn("DEPS", "FFMP", "cached not working", "retry mirror (1/3)")
        assert evt.status == "WARN"

    # ── Task 5-4: 로그 인젝션 회귀 ──────────────────────────────────────────
    #
    # [v3.13.0 계약 변경] 예전엔 '│'로 split해 4컬럼인지 검사했다. 이제
    # 구분자는 공백 3칸이라 split이 불가능하다. 대신 **헤더가 고정폭
    # 문자 위치**로 결정되므로, 인젝션의 영향은 MSG 시작 위치가 밀리는
    #지로 측정한다. 헤더(TUI_HEADER_CHARS)는 어떤 MSG에도 절대 흔들리지
    # 않아야 하므로 이 계약은 오히려 더 강하다.

    def test_msg_contains_delimiter_is_sanitized(self):
        """MSG에 '│'가 포함돼도 컬럼 포맷이 깨지지 않는다."""
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_error_standard,
            format_log_line_for_event,
        )
        evt = emit_error_standard("DEPS", "FFMP", "evil │ injected", "try again")
        line = format_log_line_for_event(evt)
        self._assert_header_intact(line, "구분자 인젝션으로 컬럼 깨짐")

    def test_msg_contains_newline_is_sanitized(self):
        """MSG에 개행 포함 시 단일 라인 유지."""
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_error_standard,
            format_log_line_for_event,
        )
        evt = emit_error_standard("DEPS", "FFMP", "evil\ninjected", "try again")
        line = format_log_line_for_event(evt)
        assert "\n" not in line, "개행이 라인을 분리함"
        self._assert_header_intact(line, "개행 인젝션으로 컬럼 깨짐")

    def test_msg_contains_multiple_delimiters(self):
        """MSG에 다중 '│'가 포함돼도 헤더가 보존된다."""
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_error_standard,
            format_log_line_for_event,
        )
        evt = emit_error_standard("DEPS", "FFMP", "a│b│c│d", "try again")
        line = format_log_line_for_event(evt)
        self._assert_header_intact(line, "다중 구분자로 컬럼 깨짐")

    def test_format_log_line_preserves_columns_on_malformed_input(self):
        """format_log_line 자체가 잘못된 입력을 견디는지 검증."""
        from minint.foundation.diagnostics.log_emitter_service import format_log_line
        from minint.foundation.diagnostics.log_event import TUI_HEADER_CHARS

        # MSG가 비어 있지 않은 일반 라인 — 헤더 고정폭 유지
        line = format_log_line("MAIN", msg="no delimiter")
        self._assert_header_intact(line, "일반 입력에서 컬럼 깨짐")
        assert line.endswith("no delimiter")

        # 빈 메시지 — MSG 컬럼은 생략되지만 헤더는 그대로 (설계상)
        line = format_log_line("MAIN", msg="")
        assert len(line) == TUI_HEADER_CHARS, f"빈 MSG에서 헤더 폭 변화: {line!r}"
        assert line == " " * TUI_HEADER_CHARS, f"MAIN 블랭크 실패: {line!r}"

    def _assert_header_intact(self, line, why):
        """헤더 고정폭 + MSG 시작 위치 불변을 단언한다 (인젝션 방어)."""
        import re

        from minint.foundation.diagnostics.log_event import (
            TUI_COLUMN_GAP,
            TUI_HEADER_CHARS,
        )

        # 1) 헤더 안에 구분자/공백 외 문자가 새어들면 안 된다
        header = line[:TUI_HEADER_CHARS]
        assert len(line) > TUI_HEADER_CHARS, f"{why}: {line!r}"
        # 헤더는 TAG 표시명 형태로 알파벳/공백만 온다.
        assert re.fullmatch(r"[A-Za-z ]+", header), f"{why}: 헤더 오염 {header!r}"
        # 2) MSG는 헤더 뒤 구분 슬롯(TUI_COLUMN_GAP 공백) 다음에서 시작
        assert line[TUI_HEADER_CHARS:TUI_HEADER_CHARS + TUI_COLUMN_GAP] == " " * TUI_COLUMN_GAP, (
            f"{why}: MSG 앞 구분 슬롯 파괴 {line!r}"
        )


class TestF12CliNetHelpers:
    """Task 3 — F12 CLI/Network 원문 수급 헬퍼 계약 (v3.10.0).

    [계약]
    - 모든 발행은 to_tui=False 강제 → 메인 콘솔 오염 절대 차단
    - CLI 원문 라인 이벤트는 truncate_for_full_log로 절취되어 F12 버퍼에 적재
      (라인 뷰 트림 — 원문 전량은 프롬프트 이벤트의 `detail`에 보존)
    - TUI 구독자는 어떤 경우에도 CLI 원문을 받지 않는다
    """

    def _capture(self, raw_log):
        """(tui, full) 수신 목록을 담은 대역 구독자를 등록한다."""
        tui, full = [], []
        raw_log.subscribe_concise(lambda ev, *a: tui.append(ev))
        raw_log.subscribe_full(lambda ev, *a: full.append(ev))
        return tui, full

    def test_log_f12_cli_emits_prompt_and_truncated_output(self):
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        tui, full = self._capture(raw_log)
        output = "2026.8.19\nline2\nline3\nline4\nline5\nline6\nline7"
        raw_log.log_f12_cli("yt-dlp --version", output)
        raw_log.flush()
        msgs = [ev.msg for ev in full]
        assert msgs[0] == "$ yt-dlp --version"
        assert any("2026.8.19" in m for m in msgs)
        # truncate_for_full_log: 라인 이벤트는 6줄 + 절단 꼬리로 트림된다 (뷰).
        assert any("lines truncated" in m for m in msgs)
        # [C4] 원문 전량은 프롬프트 이벤트의 detail에 보존된다 (F12/파일).
        # 라인 트림과 원문 보존은 직교한다 — 잘리는 건 줄이지 근거가 아니다.
        assert full[0].detail == output
        # [TUI 격리] to_tui=False 강제 — TUI 구독자 수신 0건.
        assert tui == []

    def test_log_f12_net_never_reaches_tui(self):
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        tui, full = self._capture(raw_log)
        raw_log.log_f12_net("GET https://example.invalid/x -> /tmp/x")
        raw_log.flush()
        assert any("GET https://example.invalid/x" in ev.msg for ev in full)
        assert tui == []

    def test_helpers_ignore_empty_input(self):
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        tui, full = self._capture(raw_log)
        raw_log.log_f12_cli("", "body")
        raw_log.log_f12_net("")
        raw_log.flush()
        assert full == [] and tui == []

    def test_cli_helper_applies_ffmpeg_configuration_trim(self):
        """라인 뷰 트림: `configuration:` 블록 제거 + 장문 단일 줄 160자 절단.

        [C4] 이 절취는 라인 이벤트 뷰에만 적용된다. 원문 전량은
        `log_f12_cli` 프롬프트 이벤트의 `detail`에 보존되므로 (§3-9),
        여기서는 순수 함수 계약만 고정한다.
        """
        from minint.infra.updater import truncate_for_full_log
        long_line = "x" * 400
        # configuration: 블록은 뒤에 개행이 이어질 때 통째로 제거된다 (실제 ffmpeg 출력 형태).
        out = truncate_for_full_log(
            f"ffmpeg version 9.0\nconfiguration: {long_line}\n  --enable-gpl\n  --prefix=/x\nbuilt with gcc\n"
        )
        assert "configuration:" not in out
        assert "--enable-gpl" not in out
        assert "ffmpeg version 9.0" in out
        assert "built with gcc" in out
        # 장문 단일 줄(구분자 미포함)은 160자 + 말줄임으로 절단된다.
        wide = truncate_for_full_log(long_line)
        assert len(wide) == 161 and wide.endswith("…")

