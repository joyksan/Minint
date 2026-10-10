"""[A-4b] 치지직 오디오 mp3/mkv 이중 — 매핑·경로·리먹스 명령."""
from types import SimpleNamespace


def _ctx(container=None, audio_only=True, src="AAC"):
    cfg = {"audio_only": audio_only}
    if container is not None:
        cfg["container"] = container
    ctx = SimpleNamespace(cfg=cfg)
    if src is not None:
        ctx._live_src_acodec = src
    return ctx


class TestLiveAudioTarget:
    def test_no_flag_means_legacy(self):
        from minint.pipeline.live_recorder_handler import _live_audio_target

        assert _live_audio_target(_ctx("mp3", True, None)) is None

    def test_normal_mode_means_legacy(self):
        from minint.pipeline.live_recorder_handler import _live_audio_target

        assert _live_audio_target(_ctx("mp3", False, "AAC")) is None

    def test_mp3_setting_maps_to_mp3(self):
        from minint.pipeline.live_recorder_handler import _live_audio_target

        assert _live_audio_target(
            _ctx("mp3", True, "AAC")) == ("mp3", "libmp3lame")

    def test_others_map_to_mkv(self):
        """mkv/m4a/webm/기타 → mp3-in-mkv (Matroska는 MP3 정식 지원)."""
        from minint.pipeline.live_recorder_handler import _live_audio_target

        for container in ("mkv", "m4a", "mp4a", "webm", "avi"):
            assert _live_audio_target(
                _ctx(container, True, "AAC")) == ("mkv", "libmp3lame")


class TestPrepareAudioPaths:
    def test_resolves_mkv_ext(self, tmp_path):
        from minint.pipeline import live_recorder_handler as lr

        out = str(tmp_path / "title [1].mp4")
        temp_ts, _thumb, resolved = lr.prepare_live_paths(
            _ctx("webm", True, "AAC"), out)
        assert temp_ts.endswith("_temp.ts")
        assert resolved.endswith(".mkv")

    def test_resolves_mp3_ext(self, tmp_path):
        from minint.pipeline import live_recorder_handler as lr

        out = str(tmp_path / "title [1].mp4")
        _temp_ts, _thumb, resolved = lr.prepare_live_paths(
            _ctx("mp3", True, "AAC"), out)
        assert resolved.endswith(".mp3")

    def test_legacy_keeps_mp4(self, tmp_path):
        from minint.pipeline import live_recorder_handler as lr

        out = str(tmp_path / "title [1].mp4")
        _temp_ts, _thumb, resolved = lr.prepare_live_paths(
            _ctx("mp3", False, "AAC"), out)
        assert resolved.endswith(".mp4")


class TestRemuxAudioCommand:
    def _run_remux(self, monkeypatch, tmp_path, ctx, payload=b"x" * 64):
        import subprocess

        import minint.pipeline.live_recorder_handler as lr

        src = tmp_path / "t_temp.ts"
        src.write_bytes(payload)
        cmds = []

        def _fake_run(cmd, **kw):
            cmds.append(cmd)
            # staging(마지막 인자)에 산출물을 써준다.
            with open(cmd[-1], "wb") as f:
                f.write(b"o" * 32)
            return subprocess.CompletedProcess(args=cmd, returncode=0)

        monkeypatch.setattr(subprocess, "run", _fake_run)
        out = lr._remux_live_output(ctx, str(src))
        return out, cmds

    def test_mp3_transcode(self, tmp_path, monkeypatch):
        import minint.pipeline.live_recorder_handler as lr  # noqa: F401

        out, cmds = self._run_remux(
            monkeypatch, tmp_path, _ctx("mp3", True, "AAC"))
        assert out is not None and out.endswith(".mp3"), out
        cmd = cmds[0]
        assert "-vn" in cmd and "libmp3lame" in cmd and "-q:a" in cmd

    def test_mkv_transcode(self, tmp_path, monkeypatch):
        import minint.pipeline.live_recorder_handler as lr  # noqa: F401

        out, cmds = self._run_remux(
            monkeypatch, tmp_path, _ctx("webm", True, "AAC"))
        assert out is not None and out.endswith(".mkv"), out
        cmd = cmds[0]
        assert "-vn" in cmd and "libmp3lame" in cmd

    def test_legacy_copy_without_flag(self, tmp_path, monkeypatch):
        import minint.pipeline.live_recorder_handler as lr  # noqa: F401

        out, cmds = self._run_remux(
            monkeypatch, tmp_path, _ctx("mp3", True, None))
        assert out is not None and out.endswith(".mp4"), out
        assert cmds[0].count("-vn") == 0


class TestConvertingNotice:
    """[변환 표시] 100% 뒤 인코딩 시간 — 슬롯에 converting을 박는다."""

    def test_transcode_emits_converting(self, tmp_path, monkeypatch):
        import subprocess
        from types import SimpleNamespace

        import minint.pipeline.live_recorder_handler as lr

        src = tmp_path / "t_temp.ts"
        src.write_bytes(b"x" * 64)

        def _fake_run(cmd, **kw):
            with open(cmd[-1], "wb") as f:
                f.write(b"o" * 32)
            return subprocess.CompletedProcess(args=cmd, returncode=0)

        monkeypatch.setattr(subprocess, "run", _fake_run)
        seen = []
        monkeypatch.setattr(
            lr.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(
            cfg={"audio_only": True, "container": "mp3"},
            _live_src_acodec="AAC")
        out = lr._remux_live_output(ctx, str(src))
        assert out is not None and out.endswith(".mp3"), out
        conv = [e for e, k in seen
                if k.get("to_tui") and "converting to mp3" in (e.msg or "")]
        assert conv, "converting 표시 없음"
        assert conv[0].bar_frac == 1.0

    def test_copy_emits_no_converting(self, tmp_path, monkeypatch):
        import subprocess
        from types import SimpleNamespace

        import minint.pipeline.live_recorder_handler as lr

        src = tmp_path / "t_temp.ts"
        src.write_bytes(b"x" * 64)

        def _fake_run(cmd, **kw):
            with open(cmd[-1], "wb") as f:
                f.write(b"o" * 32)
            return subprocess.CompletedProcess(args=cmd, returncode=0)

        monkeypatch.setattr(subprocess, "run", _fake_run)
        seen = []
        monkeypatch.setattr(
            lr.raw_log, "raw", lambda tag, ev, **k: seen.append((ev, k)))
        ctx = SimpleNamespace(cfg={"container": "mp4"})
        out = lr._remux_live_output(ctx, str(src))
        assert out is not None and out.endswith(".mp4"), out
        assert not [e for e, k in seen
                    if "converting" in (getattr(e, "msg", "") or "")]
