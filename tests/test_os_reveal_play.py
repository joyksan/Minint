"""reveal/play 크로스플랫폼 분기 — 완료 카드 [/]/[>] 회귀."""
import minint.infra.os_platform as plat


def _run(monkeypatch, fn, *args):
    argv = []

    class _P:
        def __init__(self, cmd, **kw):
            argv.append(cmd)

    monkeypatch.setattr("subprocess.Popen", _P)
    fn(*args)
    return argv


def test_reveal_file_mac_uses_dash_R(monkeypatch, tmp_path):
    monkeypatch.setattr(plat, "is_macos", lambda: True)
    monkeypatch.setattr(plat, "is_windows", lambda: False)
    f = tmp_path / "a.mkv"
    f.write_bytes(b"x")
    assert _run(monkeypatch, plat.reveal_in_file_manager, str(f)) == [
        ["open", "-R", str(f)]
    ]


def test_reveal_dir_mac_opens_plain(monkeypatch, tmp_path):
    monkeypatch.setattr(plat, "is_macos", lambda: True)
    monkeypatch.setattr(plat, "is_windows", lambda: False)
    assert _run(monkeypatch, plat.reveal_in_file_manager, str(tmp_path)) == [
        ["open", str(tmp_path)]
    ]


def test_reveal_file_windows_selects(monkeypatch, tmp_path):
    monkeypatch.setattr(plat, "is_macos", lambda: False)
    monkeypatch.setattr(plat, "is_windows", lambda: True)
    f = tmp_path / "a.mkv"
    f.write_bytes(b"x")
    assert _run(monkeypatch, plat.reveal_in_file_manager, str(f)) == [
        ["explorer.exe", "/n,", "/select," + str(f)]
    ]


def test_play_file_uses_open_on_macos(monkeypatch, tmp_path):
    monkeypatch.setattr(plat, "is_macos", lambda: True)
    monkeypatch.setattr(plat, "is_windows", lambda: False)
    f = tmp_path / "a.mkv"
    f.write_bytes(b"x")
    assert _run(monkeypatch, plat.play_file, str(f)) == [["open", str(f)]]
