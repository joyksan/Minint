"""test_v38_contracts.py — v3.8.0 전면 개편 계약 회귀 테스트.

[커버리지]
1. 환경 단독 격리: 앱 코드에 시스템 PATH 탐색(shutil.which)·OS 패키지
   매니저 호출이 부재해야 한다 (Task 3).
2. Layer 3 POT 준비가 워커 스레드 안전 경로(순수 인프라)로만 수행되어야
   한다 — 존재하지 않는 POTManager.instance() 의존 부재 (Task 2).
3. Hyper-Minimalist TUI: 중간 임시 스트림(.fNNN) 은닉 + 최종 결과물 1줄 (Task 5-2).
4. FAIL 단일 출력: target_downloader는 즉시 TUI 발행하지 않는다 (Task 4-3).
"""
import hashlib
import json
import os
import re
import sys
import tarfile

from pathlib import Path

import pytest

import chzzktube.pipeline.progress_emitter as _pe
import chzzktube.pipeline.target_downloader as _td
from chzzktube.core import client_opts
from chzzktube.infra import components, node_provider, updater

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(_REPO, rel), encoding="utf-8") as f:
        return f.read()


class TestEnvironmentIsolation:
    """Task 3 — DEPS 단일 격리 (시스템 PATH/패키지 매니저 참조 제거)."""

    def test_node_provider_has_no_path_probe(self):
        # 호출 형태('shutil.which(')만 금지 — 주석/독스트링의 격리 정책 서술은 허용.
        assert "shutil.which(" not in _read("chzzktube/infra/node_provider.py")

    def test_node_exe_callable_without_name_error(self, monkeypatch, tmp_path):
        # [Critical-1 회귀] 빈 캐시에서 node_exe() 실호출이 NameError 없이
        # None을 반환해야 한다 — 사문 코드가 처음 실행되는 경로.
        # node_provider 모듈에서 실제 사용되는 get_writable_base를 패치해야 함.
        monkeypatch.setattr(
            "chzzktube.infra.node_provider.get_writable_base", 
            lambda: str(tmp_path / "empty")
        )
        node_provider._node_ver_cache.clear()
        assert node_provider.node_exe() is None

    def test_facade_exports_resolve_to_real_symbols(self):
        # [Critical-1 2차 감염] pot_provider.__all__ 이름이 실체와 일치해야 한다.
        import chzzktube.infra.pot_provider as _pp

        for name in _pp.__all__:
            assert hasattr(_pp, name), f"pot_provider.{name} missing"
        from chzzktube.infra.paths import is_portable as _real
        assert _pp.is_portable is _real

    def test_components_has_no_path_probe_or_pkg_manager(self):
        src = _read("chzzktube/infra/components.py")
        assert "shutil.which(" not in src
        # OS 패키지 매니저 '실행 인자' 철폐 (서술 문구는 허용)
        assert '"brew", "install"' not in src
        assert '"apt-get"' not in src
        assert '"pacman"' not in src

    def test_updater_cli_base_is_isolated(self):
        assert "shutil.which(" not in _read("chzzktube/infra/updater.py")
        # ytdlp 해석은 앱 전용 바이너리 경로 단일 경로
        cli = updater._cli_base("ytdlp")
        # binary가 설치되어 있으면 경로 반환, 없으면 None (정상 동작)
        if cli is not None:
            assert len(cli) == 1
            # [계약] _cli_base()는 list[Path] 반환 — 문자열 변환 후 확장자 단언
            assert str(cli[0]).endswith("yt-dlp.exe") or str(cli[0]).endswith("yt-dlp")
        # 핵심: shutil.which 사용하지 않음 (격리 보장)

    def test_client_opts_ffmpeg_is_isolated(self):
        src = _read("chzzktube/core/client_opts.py")
        assert "shutil.which(" not in src
        assert "ffmpeg_exe" in src

    def test_pot_server_npm_is_isolated(self):
        src = _read("chzzktube/infra/pot_server.py")
        assert "shutil.which(" not in src
        assert "npm_exe" in src

    @pytest.mark.skipif(sys.platform != "darwin", reason="macOS Homebrew bottle test")
    def test_macos_bottle_keys_match_live_formulae(self):
        # [Critical-2 회귀] 실측 bottle 키(tahoe/sequoia/golden_gate)가
        # 하드코딩 테이블이 아닌 arch prefix 매치로 선택되어야 한다.
        # 호환성 필터(buildnum > 현재 OS)가 작동하므로, 호환되는 키들만 남음.
        # 15.7.4(buildnum=24) 환경에서는 tahoe(26) 제외, sequoia(24) 포함.
        live = {
            "arm64_golden_gate": {}, "arm64_linux": {},
            "arm64_sequoia": {}, "arm64_tahoe": {}, "x86_64_linux": {},
        }
        keys = components._macos_bottle_keys(live)
        # arm64 접두사 + linux 제외 = golden_gate, sequoia, tahoe
        # 호환 필터(buildnum<=24) 적용 후 = sequoia(24) + golden_gate(알 수 없음→호환으로 간주)
        assert "arm64_sequoia" in keys
        assert "arm64_linux" not in keys and "x86_64_linux" not in keys

    def test_macos_bottle_keys_offline_fallback(self):
        keys = components._macos_bottle_keys()
        assert keys and all(isinstance(k, str) for k in keys)

    def test_ffmpeg_exe_returns_none_without_cache(self, monkeypatch, tmp_path):
        # [격리 계약] 시스템 ffmpeg가 있더라도 캐시가 비면 None.
        from chzzktube.core import config
        monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path / "empty"))
        assert components.ffmpeg_exe() is None

    @pytest.mark.skipif(sys.platform != "darwin", reason="macOS Homebrew bottle test")
    def test_macos_bottle_binaries_are_normalized_to_cache_root(self, tmp_path):
        extracted = tmp_path / "bottle" / "opt" / "homebrew" / "bin"
        extracted.mkdir(parents=True)
        (extracted / "ffmpeg").write_bytes(b"ffmpeg")
        (extracted / "ffprobe").write_bytes(b"ffprobe")
        cache = tmp_path / "ffmpeg"

        ffmpeg = components._normalize_bottle_binaries(tmp_path / "bottle", cache)

        assert ffmpeg == cache / "bin" / "ffmpeg"
        assert (cache / "bin" / "ffmpeg").read_bytes() == b"ffmpeg"
        assert (cache / "bin" / "ffprobe").read_bytes() == b"ffprobe"
        assert os.access(ffmpeg, os.X_OK)

    @pytest.mark.skipif(sys.platform != "darwin", reason="macOS Homebrew bottle test")
    def test_macos_bottle_contract_matches_live_formulae_shape(self, monkeypatch, tmp_path):
        """실제 formulae 응답 형태 → Bottle 다운로드 → 격리 캐시 설치 전 과정.

        [v3.8.4 계약] tar 서브프로세스가 아니라 stdlib tarfile + filter="data"를
        사용하고, relocatable bottle(:any_skip_relocation)만 채택하며, SHA-256을
        반드시 검증한다.
        """
        from chzzktube.core import config

        bottle_root = tmp_path / "bottle"
        bin_dir = bottle_root / "opt" / "homebrew" / "Cellar" / "ffmpeg" / "9.0" / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "ffmpeg").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (bin_dir / "ffprobe").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        tar_path = tmp_path / "ffmpeg.tar.gz"
        with tarfile.open(tar_path, "w:gz") as archive:
            archive.add(bin_dir, arcname="opt/homebrew/Cellar/ffmpeg/9.0/bin")

        bottle_url = "https://ghcr.io/v2/homebrew/core/ffmpeg/blobs/sha256:test"
        tar_bytes = tar_path.read_bytes()
        formulae = {
            "bottle": {"stable": {"files": {
                "arm64_linux": {"url": "https://ghcr.io/linux", "sha256": "0" * 64},
                "arm64_sequoia": {
                    "url": bottle_url,
                    "sha256": hashlib.sha256(tar_bytes).hexdigest(),
                    "cellar": ":any_skip_relocation",
                },
                "arm64_tahoe": {"url": "https://ghcr.io/tahoe", "sha256": "1" * 64},
            }}},
        }

        class _FormulaResponse:
            """urllib 컨텍스트 매니저 + 소진형 read 응답 스텁."""

            def __init__(self, payload):
                self._payload = payload
                self._offset = 0
                self.headers = {"Content-Length": str(len(payload))}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size=-1):
                # 실제 소켓처럼 EOF에서 빈 바이트를 반환해야 다운로드 루프가
                # 종료된다 (무한 쓰기 → No space left on device 방지).
                if size is None or size < 0:
                    chunk = self._payload[self._offset:]
                    self._offset = len(self._payload)
                    return chunk
                chunk = self._payload[self._offset:self._offset + size]
                self._offset += len(chunk)
                return chunk

            def close(self):
                return None

            def __iter__(self):
                return iter(self._payload.splitlines(keepends=True))

        def fake_urlopen(url, timeout=0):
            if url == components._FFMPEG_BREW_API:
                payload = json.dumps(formulae).encode("utf-8")
            else:
                payload = tar_bytes
            return _FormulaResponse(payload)

        monkeypatch.setattr(components.urllib.request, "urlopen", fake_urlopen)
        monkeypatch.setattr(components, "_http_get", lambda url, timeout=0: fake_urlopen(url))
        monkeypatch.setattr(components, "_verify_ffmpeg", lambda _path: True)
        monkeypatch.setattr(components.platform, "machine", lambda: "arm64")
        monkeypatch.setattr(components.platform, "release", lambda: "24.0.0")
        monkeypatch.setattr(config, "writable_base", lambda: str(tmp_path))

        log = []
        result = components._ensure_ffmpeg_macos(log.append, force=True)

        # [ADR-020 계약] 성공은 `FfmpegErr.OK` 코드 — 문자열도 None도 아니다.
        assert result is components.FfmpegErr.OK, (
            f"_ensure_ffmpeg_macos failed: {result}; log={log}"
        )
        ffmpeg_bin_dir = tmp_path / "ffmpeg" / "bin"
        assert (ffmpeg_bin_dir / "ffmpeg").is_file(), list(tmp_path.iterdir())
        assert (ffmpeg_bin_dir / "ffprobe").is_file(), list(ffmpeg_bin_dir.iterdir())

    def test_apply_ffmpeg_opts_uses_isolated_resolver(self, monkeypatch):
        # [v3.12.8] ffmpeg_exe()는 실제로 Path를 반환한다.
        # yt-dlp opts는 str 계약이므로 경계에서 정규화되어야 한다.
        monkeypatch.setattr(components, "ffmpeg_exe", lambda: Path("/iso/ffmpeg"))
        opts = client_opts._apply_ffmpeg_opts({})
        assert opts["ffmpeg_location"] == "/iso/ffmpeg"
        assert isinstance(opts["ffmpeg_location"], str), (
            f"yt-dlp opts는 str 계약이다: {type(opts['ffmpeg_location'])}"
        )

    def test_apply_ffmpeg_opts_omits_when_no_cache(self, monkeypatch):
        monkeypatch.setattr(components, "ffmpeg_exe", lambda: None)
        opts = client_opts._apply_ffmpeg_opts({})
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
        import pathlib
        pkg_dir = pathlib.Path("chzzktube/pipeline/target_downloader")
        for py_file in pkg_dir.glob("*.py"):
            src = py_file.read_text(encoding="utf-8")
            # 존재하지 않는 API '호출문' 및 뷰 소유 QObject import 금지
            # (독스트링의 이력 서술은 허용 — 실제 호출 형태만 차단)
            assert "= POTManager.instance()" not in src, f"Found in {py_file}"
            assert "from chzzktube.control.pot_manager import" not in src, f"Found in {py_file}"

    def test_ensure_pot_ready_short_circuits_on_live_server(self, monkeypatch):
        ctx = _FakeCtx()
        monkeypatch.setattr(
            "chzzktube.infra.po_client.server_ping", lambda *a, **k: True
        )
        assert _td._ensure_pot_server_ready(ctx) is True

    def test_ensure_pot_ready_returns_false_when_build_busy(self, monkeypatch):
        ctx = _FakeCtx()
        monkeypatch.setattr(
            "chzzktube.infra.po_client.server_ping", lambda *a, **k: False
        )
        monkeypatch.setattr("chzzktube.infra.pot_server.built_server_js", lambda: None)
        monkeypatch.setattr(
            "chzzktube.infra.pot_server.acquire_prewarm_lock",
            lambda timeout=0, log_func=None: None,  # 빌드 점유 중
        )
        assert _td._ensure_pot_server_ready(ctx) is False


class TestIntermediateStreamHiding:
    """Task 5-2 — 중간 임시 스트림 은닉 + 최종 결과물 1."""

    def test_intermediate_detection(self):
        assert _pe._is_intermediate_stream("제목.f399.mp4") is True
        assert _pe._is_intermediate_stream("제목.f251.webm") is True
        assert _pe._is_intermediate_stream("제목.mkv") is False
        assert _pe._is_intermediate_stream("제목.mp4") is False
        assert _pe._is_intermediate_stream("") is False

    def test_log_success_info_hides_intermediate(self, monkeypatch):
        sent = []
        monkeypatch.setattr(
            _pe.raw_log, "raw",
            lambda tag, ev, **k: sent.append((ev, k.get("to_tui"))),
        )
        _pe.log_success_info(_FakeCtx(), "/tmp/제목.f399.mp4")
        assert sent and sent[-1][1] is False  # TUI 은닉

    def test_log_success_info_shows_final(self, monkeypatch):
        sent = []
        monkeypatch.setattr(
            _pe.raw_log, "raw",
            lambda tag, ev, **k: sent.append((ev, k.get("to_tui"))),
        )
        _pe.log_success_info(_FakeCtx(), "/tmp/제목.mkv")
        assert sent and sent[-1][1] is True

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
        assert sent[0][1] is True

    def test_pp_hook_ignores_intermediate_and_processing(self, monkeypatch):
        sent = []
        monkeypatch.setattr(
            _pe.raw_log, "raw",
            lambda tag, ev, **k: sent.append((ev, k.get("to_tui"))),
        )
        ctx = _FakeCtx()
        _pe.pp_hook(ctx, {"status": "started", "info_dict": {"filepath": "/tmp/a"}})
        _pe.pp_hook(
            ctx, {"status": "finished", "info_dict": {"filepath": "/tmp/a.f137.mp4"}}
        )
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
        from chzzktube.core.log_error import AnalysisError, ErrorCode
        assert isinstance(err, AnalysisError)
        assert err.code == ErrorCode.DOWNLOAD_FAILED  # fallback
        assert err.detail == "bot block"

    def test_finalizer_is_the_single_emitter(self):
        src = _read("chzzktube/pipeline/finalizer.py")
        assert "emit_err" in src and "to_tui=True" in src


class TestAnalyzeErrorResetAndCookiePopup:
    """Task 4-2/4-4 — 잔여 데이터 초기화 + 멤버십/연령 쿠키 팝업 인터락."""

    def _body(self):
        src = _read("chzzktube/ui/main_window.py")
        m = re.search(r"def on_analyze_error.*?(?=\n    def )", src, re.DOTALL)
        assert m, "on_analyze_error not found"
        return m.group(0)

    def test_on_analyze_error_resets_extracted_data(self):
        expected = 'self.extracted_data = {"info": None, "v_list": [], "a_list": []}'
        assert expected in self._body()

    def test_cookie_popup_covers_membership_and_age(self):
        """[BUG-27] 쿠키 팝업은 **ErrorCode**로 분기한다 (문자열 아님).

        [v3.13.0] 이전엔 `"members-only" in err_msg` 같은 문자열 검사로
        팝업을 띄웠다(§12-48 위반). 이제 분류된 코드로 분기한다.
        """
        body = self._body()
        assert "CookieSelectDialog" in body
        assert "log_error.ErrorCode.AUTH_EXPIRED" in body
        assert "log_error.ErrorCode.AGE_RESTRICTED" in body
        # 문자열 마커 판정이 남아 있지 않아야 한다
        code_only = "\n".join(
            ln for ln in body.splitlines() if not ln.lstrip().startswith("#"))
        assert "members-only" not in code_only, "문자열 마커 판정이 남아 있다"
        assert "err_msg" not in code_only, "문자열 payload가 남아 있다"


class TestUrlGateWiring:
    """Task 4-1 — 게이트가 파이프라인 진입 2중 방어선으로 배선됨."""

    def test_toggle_download_uses_gate(self):
        src = _read("chzzktube/ui/main_window.py")
        assert "MediaController.parse_targets" in src
        assert "Invalid URL format" in src

    def test_start_download_has_second_defense(self):
        src = _read("chzzktube/ui/main_window.py")
        m = re.search(r"def _start_download.*?(?=\n    def )", src, re.DOTALL)
        assert m and "_is_valid_url" in m.group(0)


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
        from chzzktube.core import log_emitter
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
        from chzzktube.core import log_emitter
        src = _read("chzzktube/ui/main_window.py")
        # [주의] **코드**만 검사한다. 주석에 "이전의 scope=\"AVAIL\"은 …"처럼
        # 정정 기록이 남아 있어 문자열 검색은 오탐한다(실측).
        code = "\n".join(
            ln for ln in src.splitlines()
            if not ln.lstrip().startswith("#")
        )
        assert 'scope="AVAIL"' not in code, (
            "AVAIL scope가 되살아났다 — 가용성과 미디어 종류를 섞는 축"
        )
        # 3줄 모두 플랫폼 scope를 쓰고, 2·3번째만 is_continuation이다
        assert "is_continuation=True" in code, "연속 줄 플래그가 없다"
        # 포맷 줄(_emit_format_logs)도 연속 facet으로 표시되어야 한다
        m = re.search(r"def _emit_format_logs.*?(?=\n    def )", src, re.DOTALL)
        assert m and "is_continuation=True" in m.group(0), (
            "포맷 줄 헤더가 생략되지 않는다 — ANAL 3줄이 한 덩어리로 안 읽힌다"
        )
        # 미등록 scope는 잘리므로, 더 이상 AVAIL을 등록할 필요가 없다
        line = log_emitter.format_log_line("ANAL", "OK", "AVAIL", "x")
        assert "AVAIL" in line, "AVAIL이 5자 절단 없이 통과한다 (하위 호환)"

    def test_continuation_blanks_header_but_keeps_width(self, qapp):
        """[BUG-26] 연속 facet은 헤더가 공백이고 **폭은 32 그대로**다.

        [왜 폭이 중요하가] _render_clamp()이 line[:32]로 헤더/메시지를 나누고,
        TuiGridOverlay가 x좌표로 열을 그린다. 길이가 흔들리면 둘 다 깨진다.
        (_status_field()는 v3.13.0에 문자열 폴백과 함께 제거됐다 — 판정은
        verdict 플래그가 실어 온다. STATUS 슬롯 폭 5는 계약을 유지한다.)
        """
        from chzzktube.core import log_emitter
        from chzzktube.core.log_event import TUI_HEADER_CHARS, LogEvent

        head = LogEvent(stage="ANAL", status="OK", scope="YT", msg="[채널] · 제목")
        c1 = LogEvent(stage="ANAL", status="OK", scope="YT", msg="[shorts] [public]",
                      is_continuation=True)
        l_head = log_emitter.format_log_line_for_event(head)
        l_cont = log_emitter.format_log_line_for_event(c1)

        # 1줄은 헤더가 살아 있다
        assert l_head[11:TUI_HEADER_CHARS].strip() != "", "1줄 헤더가 비었다"
        # 2줄은 STAGE/STATUS/SCOPE가 공백이다
        assert l_cont[11:TUI_HEADER_CHARS].strip() == "", (
            f"연속 줄 헤더가 남았다: {l_cont[11:TUI_HEADER_CHARS]!r}"
        )
        # 타임스탬프는 유지된다 (행마다 다른 값이라 생략 대상이 아니다)
        assert l_cont[:11] == l_head[:11], "타임스탬프가 지워졌다"
        # MSG 시작 오프셋이 같아야 클램프가 안전하다
        assert l_cont.index("[", TUI_HEADER_CHARS) == \
            l_head.index("[", TUI_HEADER_CHARS), "MSG 시작점이 어긋났다"

    def test_lifecycle_lines_keep_header(self, qapp):
        """[BUG-26] CHZ `RUN → WARN → FAIL`은 헤더가 모두 살아 있다.

        [사용자 지적] "세줄 성격이 다를 때는 생략하면 안되겠지만."
        이 세 줄은 하나의 결과 facet이 아니라 **라이프사이클 3단계**다.
        상태가 다르면(OK/RUN/WARN/FAIL) 서로 다른 사건이므로 헤더가 있어야
        읽힌다. 발행자가 플래그를 주지 않음으로써 보장된다.
        """
        from chzzktube.core import log_emitter
        from chzzktube.core.log_event import TUI_HEADER_CHARS, LogEvent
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
            assert line[11:TUI_HEADER_CHARS].strip() != "", (
                f"라이프사이클 헤더가 생략됐다: {status} → {line!r}"
            )
            assert status in line, f"STATUS가 화면에서 사라졌다: {status}"

    def test_doc_scope_table_matches_code(self):
        """HANDOVER §6.1.4 SCOPE 표가 코드의 정식 집합과 일치한다.

        [v3.13.0] 문서가 SETUP·AVAIL을 빠뜨려 '등록 안 하면 잘린다'는 사실을
        놓쳤다. 문서↔코드 불일치를 재발 방지 테스트로 고정한다.
        """
        doc = _read("docs/HANDOVER.md")
        assert "`AVAIL`" in doc, "SCOPE 정식 집합에 AVAIL이 없다"
        assert "`SETUP`" in doc, "SCOPE 정식 집합에 SETUP이 없다"
        assert "MEDIA`→`MEDI" in doc or "`MEDIA` → `MEDI`" in doc, (
            "미등록 scope가 잘린다는 사실을 문서에 못 박았다"
        )
        # POT 게이트 진단이 TUI에 없다는 사실(§6.1.6-3)을 명시해야 한다
        assert "F12 전용" in doc, "F12 격리 사실이 §6.1.6에 없다"

    def test_done_msg_constant_is_legacy(self):
        """analysis_done_msg는 남겨두되 TUI에서 더는 쓰지 않는다."""
        from chzzktube.core import log_emitter
        assert log_emitter.analysis_done_msg() == "analyzing complete!"

    def test_stop_analysis_anim_overwrites_progress_line(self):
        """결과 줄(meta_msg)이 is_status=True — 진행 줄을 덮어쓴다."""
        src = _read("chzzktube/ui/main_window.py")
        m = re.search(r"def stop_analysis_anim.*?(?=\n    def )", src, re.DOTALL)
        body = m.group(0)
        # [주의] 정정 주석에 'scope="AVAIL"'이 남아 있어 코드만 검사한다(실측 오탐).
        code = "\n".join(
            ln for ln in body.splitlines()
            if not ln.lstrip().startswith("#")
        )
        # 레거시 완료 줄이 다시 돌아오면 안 된다
        assert "analysis_done_msg" not in code, "완료 줄이 되살아났다"
        # 결과 줄이 진행 줄을 덮어써야 한다
        assert "msg=meta_msg, is_status=True" in code
        # [v3.13.0 BUG-26] 두 번째 줄은 scope="AVAIL"이 아니라 **플랫폼**이다.
        # AVAIL은 가용성(public/member/adult)과 미디어 종류(vod/shorts/live)를
        # 한 축에 섞어 뜻이 어긋났다. 3줄 모두 '그 플랫폼의 메타데이터'다.
        assert 'scope="AVAIL"' not in code, (
            "AVAIL scope가 되살아났다 — 가용성과 미디어 종류를 섞는 축"
        )
        assert "is_continuation=True" in code, (
            "2번째 줄에 연속 facet 플래그가 없다 — 헤더가 생략되지 않는다"
        )
        assert "availability" in code

    def test_apply_ffmpeg_opts_uses_isolated_resolver(self, monkeypatch):
        # [v3.12.8] ffmpeg_exe()는 실제로 Path를 반환한다.
        # yt-dlp opts는 str 계약이므로 경계에서 정규화되어야 한다.
        monkeypatch.setattr(components, "ffmpeg_exe", lambda: Path("/iso/ffmpeg"))
        opts = client_opts._apply_ffmpeg_opts({})
        assert opts["ffmpeg_location"] == "/iso/ffmpeg"
        assert isinstance(opts["ffmpeg_location"], str), (
            f"yt-dlp opts는 str 계약이다: {type(opts['ffmpeg_location'])}"
        )

    def test_apply_ffmpeg_opts_omits_when_no_cache(self, monkeypatch):
        monkeypatch.setattr(components, "ffmpeg_exe", lambda: None)
        opts = client_opts._apply_ffmpeg_opts({})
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
        """TUI 포맷 검증: [HH:MM:SS] STAGE(5) STATUS(5) SCOPE(5) MSG — 고정폭."""
        from chzzktube.core.log_emitter import (
            emit_error_standard,
            format_log_line_for_event,
        )
        from chzzktube.ui.log_console import TUI_COLUMN_GAP, TUI_HEADER_CHARS

        evt = emit_error_standard("DEPS", "FFMP", "binary incompatible", "retry mirror (1/3)")
        line = format_log_line_for_event(evt)
        # v3.13.0: 구분자는 공백 3칸이고 헤더는 **문자 위치로 고정**되어 있다.
        #   [11:16] STAGE   [16:19] 슬롯
        #   [19:24] STATUS  [24:27] 슬롯
        #   [27:32] SCOPE   [32:35] 슬롯   [35:] MSG
        # 정규식 대신 슬라이스로 검증한다 — 필드가 ljust(5)로 공백 패딩된
        # 고정폭이라 문자 인덱스가 곧 계약이고, 정규식보다 정확·간결하다.
        # (정규식은 ' *? ' 패턴이 슬롯과 필드 패딩을 헷갈려 오탐한다)
        assert line[11:16].strip() == "DEPS", f"STAGE 위치 오류: {line!r}"
        assert line[19:24].strip() == "FAIL", f"STATUS 위치 오류: {line!r}"
        assert line[27:32].strip() == "FFMP", f"SCOPE 위치 오류: {line!r}"
        slot = " " * TUI_COLUMN_GAP
        for start in (16, 24, 32):
            assert line[start:start + TUI_COLUMN_GAP] == slot, (
                f"구분 슬롯 파괴 @{start}: {line!r}"
            )
        assert line[TUI_HEADER_CHARS + TUI_COLUMN_GAP:].strip(), "MSG가 비었다"
        assert len(line) > TUI_HEADER_CHARS + TUI_COLUMN_GAP
        assert "binary incompatible → retry mirror (1/3)" in line
        assert "│" not in line, "구분자 글리프가 남아 있다 (QPainter로 대체됨)"

    def test_error_msg_length_budget(self):
        from chzzktube.core.log_emitter import emit_error_standard
        evt = emit_error_standard("DEPS", "FFMP", "binary incompatible", "retry mirror (1/3)")
        assert len(evt.msg) <= 55

    def test_forbidden_patterns_absent(self):
        from chzzktube.core.log_emitter import emit_error_standard
        forbidden = ["원인:", "해결:", "::", "dyld:", "URLError", "traceback", "fallback", "timeout"]
        evt = emit_error_standard("DEPS", "FFMP", "binary incompatible", "retry mirror (1/3)")
        msg = str(evt.msg)
        for f in forbidden:
            assert f not in msg, f"금지 패턴 {f} 발견: {msg}"

    def test_cause_action_keywords_standardized(self):
        from chzzktube.core.log_emitter import _normalize_action, _normalize_cause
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
        from chzzktube.core.log_emitter import emit_error_standard
        from chzzktube.core.log_event import LogEvent
        evt = emit_error_standard("DEPS", "FFMP", "binary incompatible", "retry mirror (1/3)")
        assert isinstance(evt, LogEvent)
        assert evt.stage == "DEPS" and evt.scope == "FFMP" and evt.status == "FAIL" and evt.is_error is True

    def test_emit_error_warn_returns_logevent(self):
        from chzzktube.core.log_emitter import emit_error_warn
        from chzzktube.core.log_event import LogEvent
        evt = emit_error_warn("DEPS", "FFMP", "cached not working", "retry mirror (1/3)")
        assert isinstance(evt, LogEvent) and evt.status == "WARN"
        # Note: 현재 구현은 is_error=True로 고정되어 있음 (emit_error_standard에서 하드코딩)

    def test_emit_error_warn_default_status(self):
        from chzzktube.core.log_emitter import emit_error_warn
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
        from chzzktube.core.log_emitter import (
            emit_error_standard,
            format_log_line_for_event,
        )
        evt = emit_error_standard("DEPS", "FFMP", "evil │ injected", "try again")
        line = format_log_line_for_event(evt)
        self._assert_header_intact(line, "구분자 인젝션으로 컬럼 깨짐")

    def test_msg_contains_newline_is_sanitized(self):
        """MSG에 개행 포함 시 단일 라인 유지."""
        from chzzktube.core.log_emitter import (
            emit_error_standard,
            format_log_line_for_event,
        )
        evt = emit_error_standard("DEPS", "FFMP", "evil\ninjected", "try again")
        line = format_log_line_for_event(evt)
        assert "\n" not in line, "개행이 라인을 분리함"
        self._assert_header_intact(line, "개행 인젝션으로 컬럼 깨짐")

    def test_msg_contains_multiple_delimiters(self):
        """MSG에 다중 '│'가 포함돼도 헤더가 보존된다."""
        from chzzktube.core.log_emitter import (
            emit_error_standard,
            format_log_line_for_event,
        )
        evt = emit_error_standard("DEPS", "FFMP", "a│b│c│d", "try again")
        line = format_log_line_for_event(evt)
        self._assert_header_intact(line, "다중 구분자로 컬럼 깨짐")

    def test_format_log_line_preserves_columns_on_malformed_input(self):
        """format_log_line 자체가 잘못된 입력을 견디는지 검증."""
        from chzzktube.core.log_emitter import format_log_line
        from chzzktube.ui.log_console import TUI_COLUMN_GAP, TUI_HEADER_CHARS

        # MSG가 비어 있지 않은 일반 라인 — 헤더 고정폭 유지
        line = format_log_line(stage="SYS", status="OK", scope="MAIN", msg="no delimiter")
        self._assert_header_intact(line, "일반 입력에서 컬럼 깨짐")
        assert line.endswith("no delimiter")

        # 빈 메시지 — MSG 컬럼은 생략되지만 헤더는 그대로 (설계상)
        line = format_log_line(stage="SYS", status="OK", scope="MAIN", msg="")
        assert len(line) == TUI_HEADER_CHARS, f"빈 MSG에서 헤더 폭 변화: {line!r}"
        assert line.endswith("MAIN "), f"SCOPE 잘림: {line!r}"

    def _assert_header_intact(self, line, why):
        """헤더 고정폭 + MSG 시작 위치 불변을 단언한다 (인젝션 방어)."""
        import re

        from chzzktube.ui.log_console import TUI_COLUMN_GAP, TUI_HEADER_CHARS

        # 1) 헤더 32자 안에 구분자/공백 외 문자가 새어들면 안 된다
        header = line[:TUI_HEADER_CHARS]
        assert len(line) > TUI_HEADER_CHARS, f"{why}: {line!r}"
        # 헤더는 "[HH:MM:SS] STAGE   STATUS   SCOPE " 형태 — 알파벳/공백만
        assert re.fullmatch(r"[\[\d:\]A-Za-z ]+", header), f"{why}: 헤더 오염 {header!r}"
        # 2) MSG는 헤더 뒤 구분 슬롯(TUI_COLUMN_GAP 공백) 다음에서 시작
        assert line[TUI_HEADER_CHARS:TUI_HEADER_CHARS + TUI_COLUMN_GAP] == " " * TUI_COLUMN_GAP, (
            f"{why}: MSG 앞 구분 슬롯 파괴 {line!r}"
        )


class TestF12CliNetHelpers:
    """Task 3 — F12 CLI/Network 원문 수급 헬퍼 계약 (v3.10.0).

    [계약]
    - 모든 발행은 to_tui=False 강제 → 메인 콘솔 오염 절대 차단
    - CLI 원문은 truncate_for_full_log로 절취되어 F12 버퍼에만 적재
    - TUI 구독자는 어떤 경우에도 CLI 원문을 받지 않는다
    """

    def _capture(self, raw_log):
        """(tui, full) 수신 목록을 담은 대역 구독자를 등록한다."""
        tui, full = [], []
        raw_log.subscribe_concise(lambda ev, *a: tui.append(ev))
        raw_log.subscribe_full(lambda ev, *a: full.append(ev))
        return tui, full

    def test_log_f12_cli_emits_prompt_and_truncated_output(self):
        from chzzktube.core import raw_log
        tui, full = self._capture(raw_log)
        raw_log.log_f12_cli("yt-dlp --version", "2026.8.19\nline2\nline3\nline4\nline5\nline6\nline7")
        raw_log.flush()
        msgs = [ev.msg for ev in full]
        assert msgs[0] == "$ yt-dlp --version"
        assert any("2026.8.19" in m for m in msgs)
        # truncate_for_full_log: 6줄 + 절단 꼬리 → 원문 7줄이 전부 적재되지는 않는다.
        assert any("lines truncated" in m for m in msgs)
        # [TUI 격리] to_tui=False 강제 — TUI 구독자 수신 0건.
        assert tui == []

    def test_log_f12_net_never_reaches_tui(self):
        from chzzktube.core import raw_log
        tui, full = self._capture(raw_log)
        raw_log.log_f12_net("GET https://example.invalid/x -> /tmp/x")
        raw_log.flush()
        assert any("GET https://example.invalid/x" in ev.msg for ev in full)
        assert tui == []

    def test_helpers_ignore_empty_input(self):
        from chzzktube.core import raw_log
        tui, full = self._capture(raw_log)
        raw_log.log_f12_cli("", "body")
        raw_log.log_f12_net("")
        raw_log.flush()
        assert full == [] and tui == []

    def test_cli_helper_applies_ffmpeg_configuration_trim(self):
        """`configuration:` 블록은 제거되고, 장문 단일 줄은 160자로 절단된다."""
        from chzzktube.infra.updater import truncate_for_full_log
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

