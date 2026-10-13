"""결함 1: 순정 위임 계약 — 수동 로테이션 잔재 금지 (v3.9.0 갱신).

[v3.9.0 방침 전환] 구 todo Task 3(수동 client_chain 구성)는 폐기.
HANDOVER §5-6.x: 앱 수동 클라 로테이션(_RETRY_CLIENTS, client_chain) 완전 제거 →
yt-dlp 순정 단일 auto 호출 위임. 빈 스텁 테스트를 실제 계약 단언으로 교체.
"""
import pytest

import minint.pipeline.target_downloader as td
from minint.foundation.speed_window import SpeedWindow
from minint.pipeline.dl_context import DownloadContext


class TestFormatSelector:
    """_format_selector 계약 검증."""

    def test_auto_returns_bv_plus_ba_with_b_fallback(self):
        """자동 모드에서 'bv*+ba/b' 반환 — 결합 단일 포맷 폴백 유지 (D-FMT b)."""
        ctx = DownloadContext(cfg={}, v_sel="auto", a_sel="auto")
        fmt = td._format_selector(ctx)
        # PO 실패 360p SABR 등 분리 스트림 부재 시 단일 포맷으로 수신
        assert fmt == "bv*+ba/b"

    def test_max_res_returns_height_constrained(self):
        """최대 해상도 제한 시 height 제약 포함."""
        ctx = DownloadContext(cfg={"max_video_res": "720"}, v_sel="auto", a_sel="auto")
        fmt = td._format_selector(ctx)
        assert "height<=720" in fmt
        assert "+ba" in fmt

    def test_audio_only_returns_bestaudio(self):
        """오디오 전용 모드."""
        ctx = DownloadContext(cfg={"audio_only": True}, v_sel="auto", a_sel="auto")
        fmt = td._format_selector(ctx)
        assert fmt == "bestaudio/best"

    def test_audio_only_honors_picked_audio(self):
        """[A-2] 오디오 전용 + 고른 오디오 → 그 ID 단독. 목록이 장식이 아니다."""
        ctx = DownloadContext(cfg={"audio_only": True}, v_sel="", a_sel="251-21")
        fmt = td._format_selector(ctx)
        assert fmt == "251-21"

    def test_manual_format_selection(self):
        """수동 포맷 지정."""
        ctx = DownloadContext(cfg={}, v_sel="123", a_sel="456")
        fmt = td._format_selector(ctx)
        assert fmt == "123+456"

    def test_manual_video_auto_audio(self):
        """비디오만 수동, 오디오는 자동."""
        ctx = DownloadContext(cfg={}, v_sel="123", a_sel="auto")
        fmt = td._format_selector(ctx)
        assert fmt == "123+bestaudio"


class TestNoManualClientChain:
    """수동 클라이언트 체인 잔재 금지 — 순정 위임 계약."""

    def test_no_retry_clients_constant(self):
        """AnalyzeWorker._RETRY_CLIENTS는 존재하지 않는다 (순정 위임, 부활 금지)."""
        from minint.workers.analyzer import AnalyzeWorker

        assert not hasattr(AnalyzeWorker, "_RETRY_CLIENTS")

    def test_no_client_chain_symbol(self):
        """target_downloader 패키지에 앱 레벨 클라이언트 회전 **코드**가 없다.downloader 패키지에 앱 레벨 클라이언트 회전 **코드**가 없다.

        [v3.13.0] `_QUALITY_CLIENT_CHAIN`(web→web_safari→ios→tv)도
        함께 사라져야 한다. 그 체인은 yt-dlp 순정이 이미 하는 일의 모사였고,
        존재하는 한 순정 폴백을 덮어썼다.

        [주의] 주석이 아니라 **실행 가능한 코드**를 검사한다. 폐기 이유를
        적은 주석에 기호명이 남는 건 좋은，留下야 나중에 읽을 사람이
        "이미 지웠다"고 오해하기 때문이다.
        """
        import ast
        import pathlib

        pkg_dir = pathlib.Path("minint/pipeline/target_downloader")
        banned = {"_QUALITY_CLIENT_CHAIN", "_POT_CLIENTS", "_RETRY_CLIENTS",
                  "forced_client", "client_chain"}

        for py_file in pkg_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Name):
                    names = [node.id]
                elif isinstance(node, ast.Attribute):
                    names = [node.attr]
                elif isinstance(node, ast.keyword) and node.arg or isinstance(node, ast.arg):
                    names = [node.arg]
                for n in names:
                    assert n not in banned, (
                        f"{n}이(가) {py_file}에 코드로 되살아났다 — "
                        "앱 레벨 회전은 yt-dlp 순정 폴백 체인을 덮어쓴다"
                    )

    def test_no_client_guess_repo_wide(self):
        """저장소 전역에 앱 레벨 클라이언트 지정 코드가 없다 (Q5 구조 보장).

        `_apply_client_opts` tombstone 삭제 후의 대체 장치 — 주석·문자열은
        허용하고 실행 코드만 검사한다. `player_client` 키가 코드에 있으면
        순정 폴백이 덮어써진다.
        """
        import ast
        import pathlib

        repo = pathlib.Path("minint")
        banned = {"player_client", "player_clients", "client_chain",
                  "_QUALITY_CLIENT_CHAIN", "_POT_CLIENTS", "forced_client",
                  "_RETRY_CLIENTS", "_apply_client_opts"}
        offenders = []
        for py_file in repo.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Name):
                    names = [node.id]
                elif isinstance(node, ast.Attribute):
                    names = [node.attr]
                elif isinstance(node, ast.keyword) and node.arg or isinstance(node, ast.arg):
                    names = [node.arg]
                for n in names:
                    if n in banned:
                        offenders.append(f"{py_file}:{node.lineno} {n}")
        assert not offenders, (
            "앱 레벨 클라이언트 지정 코드 부활:\n" + "\n".join(offenders)
        )

    def test_pure_delegation_runtime_options(self):
        """yt-dlp 옵션 빌더가 클라이언트를 지정하지 않고 순정 위임하는지."""
        from minint.pipeline.target_downloader.options import _make_ytdl_opts

        ctx = DownloadContext(
            cfg={"download_path": "/tmp"},
            current_url="https://youtu.be/test1234",
            speed_win=SpeedWindow(),
        )
        opts = _make_ytdl_opts(ctx, "bv*+ba", ctx.current_url)

        # [v3.13.0 순정 위임] player_client 키가 **아예 없어야** 한다.
        # 예전엔 ["auto"]를 넣었는데, 그것조차 yt-dlp의 기본값을 덮어써
        # 순정 체인 대신 "auto"라는 이름의 단일 클라이언트만 보게 만든다.
        # 키가 없으면 순정이 visionos → web_embedded → tv_downgraded → …
        # 로 스스로 폴백한다.
        ext_args = opts.get("extractor_args", {})
        yt_args = ext_args.get("youtube", {})
        assert "player_client" not in yt_args, (
            f"player_client가 지정되었다: {yt_args.get('player_client')!r} — "
            "순정 폴백 체인이 덮어써진다"
        )


class TestDownloadVodTerminalFailFast:
    """터미널 에러(비공개/삭제)는 봇 차단으로 오판하지 않고 즉시 중단."""

    def test_private_video_not_retried(self, monkeypatch):
        """비공개 영상은 재시도 없이 즉시 에러."""
        from minint.pipeline.classifier_service import (
            ClassifiedTarget,
            ContentKind,
            StreamCapability,
        )

        ctx = DownloadContext(
            cfg={},
            current_url="https://youtu.be/private",
            speed_win=SpeedWindow(),
        )
        # _download_vod expects ctx.current_item to be set
        ctx.current_item = ClassifiedTarget(
            url="https://youtu.be/private",
            title="private",
            kind=ContentKind.VOD,
            capability=StreamCapability(has_video=True, has_audio=True),
            platform_tag="youtube",
        )

        def _fail(url, opts):
            raise td.YtDownloadError("ERROR: [youtube] Private video")

        # [ADR-016] 실행은 인프라 진입점(`_yt_download`)이 소유한다.
        # 예전처럼 `youtube_vod.yt_dlp.YoutubeDL`을 patch하면 모듈이 없어서
        # AttributeError/ImportError로 새 테스트가 조용히 실패한다.
        monkeypatch.setattr(
            "minint.sites.youtube_vod._yt_download", _fail
        )
        # POT 서버 체크 건너뛰기 (터미널 에러는 POT 재시도 전에 즉시 전파되어야 함)
        monkeypatch.setattr("minint.sites.youtube_vod._ensure_pot_server_ready", lambda ctx, timeout=60.0: False)

        from minint.sites.youtube_vod import _download_vod

        with pytest.raises(td.YtDownloadError, match="Private video"):
            _download_vod(ctx, "https://youtu.be/private")


class TestHttpDownloadWatchdogHeartbeat:
    """결함 5: _http_download 루프 내 워치독 하트비트 호출."""

    def test_http_download_heartbeat_interval(self, monkeypatch, tmp_path):
        """5초마다 워치독 하트비트 호출 — 테스트용 0.5초 간격으로 단축."""
        import time

        import minint.pipeline.target_downloader.error as td_error

        # [테스트용] 모듈 내 상수 단축 (5초 → 0.05초로 안전 경화, 자동 복원)
        monkeypatch.setattr(td_error, "_WATCHDOG_HEARTBEAT_INTERVAL", 0.05)

        # 느린 응답 시뮬레이션 - 0.02초 지연으로 하트비트 3회 이상 유발
        class SlowResponse:
            def __init__(self):
                self.chunks = [b"a" * 1024] * 8
                self.idx = 0
            def read(self, n):
                if self.idx >= len(self.chunks):
                    return b""
                chunk = self.chunks[self.idx]
                self.idx += 1
                time.sleep(0.02)  # 0.02초 지연 (총 0.16초)
                return chunk
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        ctx = DownloadContext(
            cfg={"download_path": str(tmp_path)},
            current_url="https://chzzk.naver.com/video/123",
            speed_win=SpeedWindow(),
        )

        # 워치독 모킹
        heartbeats = []
        class FakeWatchdog:
            def heartbeat(self):
                heartbeats.append(time.monotonic())
        ctx._download_watchdog = FakeWatchdog()

        monkeypatch.setattr("minint.sites.chzzk_downloader.urllib.request.urlopen", lambda req, timeout=None: SlowResponse())

        out_path = tmp_path / "test.mp4"
        from minint.sites.chzzk_downloader import _http_download

        _http_download(ctx, "https://example.com/video.mp4", str(out_path))

        # 0.5초 간격으로 하트비트 호출되었는지 (최소 2회: 1.2초 / 0.5초)
        assert len(heartbeats) >= 2, f"워치독 하트비트가 호출되지 않음: {len(heartbeats)}회"