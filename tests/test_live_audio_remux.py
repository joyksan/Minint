"""[A-4] 라이브 오디오 컨테이너 추종 — 매핑·경로·리먹스 명령."""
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

    def test_video_container_means_legacy(self):
        from minint.pipeline.live_recorder_handler import _live_audio_target

        assert _live_audio_target(_ctx("mp4", True, "AAC")) is None

    def test_audio_matrix(self):
        from minint.pipeline.live_recorder_handler import _live_audio_target

        assert _live_audio_target(_ctx("mp3", True, "AAC")) == ("mp3", "libmp3lame")
        assert _live_audio_target(_ctx("m4a", True, "AAC")) == ("m4a", "aac")
        assert _live_audio_target(_ctx("mp4a", True, "AAC")) == ("m4a", "aac")
        assert _live_audio_target(_ctx("webm", True, "AAC")) == ("webm", "libopus")
        assert _live_audio_target(_ctx("mkv", True, "opus")) == ("mkv", "libopus")
        assert _live_audio_target(_ctx("avi", True, "AAC")) is None


class TestLiveSrcMatches:
    def test_same_family_copies(self):
        from minint.pipeline.live_recorder_handler import _live_src_matches

        assert _live_src_matches("opus", "libopus") is True
        assert _live_src_matches("mp4a.40.2", "aac") is True
        assert _live_src_matches("AAC", "aac") is True
        assert _live_src_matches("mp3", "libmp3lame") is True

    def test_cross_family_transcodes(self):
        from minint.pipeline.live_recorder_handler import _live_src_matches

        assert _live_src_matches("AAC", "libopus") is False
        assert _live_src_matches("opus", "aac") is False
        assert _live_src_matches(None, "libopus") is False


class TestPrepareAudioPaths:
    def test_resolves_audio_ext(self, tmp_path):
        from minint.pipeline import live_recorder_handler as lr

        out = str(tmp_path / "title [1].mp4")
        temp_ts, _thumb, resolved = lr.prepare_live_paths(
            _ctx("mp3", True, "AAC"), out)
        assert temp_ts.endswith("_temp.ts")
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

    def test_transcode_path(self, tmp_path, monkeypatch):
        import minint.pipeline.live_recorder_handler as lr  # noqa: F401

        out, cmds = self._run_remux(
            monkeypatch, tmp_path, _ctx("webm", True, "AAC"))
        assert out is not None and out.endswith(".webm"), out
        cmd = cmds[0]
        assert "-vn" in cmd and "libopus" in cmd
        assert "-c" not in cmd  # copy 아님

    def test_copy_path_same_family(self, tmp_path, monkeypatch):
        import minint.pipeline.live_recorder_handler as lr  # noqa: F401

        out, cmds = self._run_remux(
            monkeypatch, tmp_path, _ctx("m4a", True, "mp4a.40.2"))
        assert out is not None and out.endswith(".m4a"), out
        cmd = cmds[0]
        assert cmd[cmd.index("-vn") + 1:cmd.index("-vn") + 3] == ["-c", "copy"]

    def test_mkv_always_copies(self, tmp_path, monkeypatch):
        """[mkv] AAC 소스도 변환 없이 그대로 — "Original audio"."""
        import minint.pipeline.live_recorder_handler as lr  # noqa: F401

        out, cmds = self._run_remux(
            monkeypatch, tmp_path, _ctx("mkv", True, "AAC"))
        assert out is not None and out.endswith(".mkv"), out
        cmd = cmds[0]
        assert cmd[cmd.index("-vn") + 1:cmd.index("-vn") + 3] == ["-c", "copy"]
        assert "libopus" not in cmd

    def test_legacy_copy_without_flag(self, tmp_path, monkeypatch):
        import minint.pipeline.live_recorder_handler as lr  # noqa: F401

        out, cmds = self._run_remux(
            monkeypatch, tmp_path, _ctx("mp3", True, None))
        assert out is not None and out.endswith(".mp4"), out
        assert cmds[0].count("-vn") == 0
