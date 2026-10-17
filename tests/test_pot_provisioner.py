import json

from minint.infra import pot_server_service
from minint.infra.provisioning.pot_provisioner import POTProvisioner


def _ready_server(tmp_path):
    server = tmp_path / "server"
    (server / "build").mkdir(parents=True)
    (server / "build" / "main.js").write_text("compiled", encoding="utf-8")
    (server / "package.json").write_text("{}", encoding="utf-8")
    (server / "package-lock.json").write_text("{}", encoding="utf-8")
    return server


def test_missing_build_requires_provision(tmp_path):
    provisioner = POTProvisioner(tmp_path / "server")

    assert provisioner.needs_build() is True


def test_matching_fingerprint_reuses_build(tmp_path):
    server = _ready_server(tmp_path)
    provisioner = POTProvisioner(server)
    provisioner.record_success()

    assert provisioner.needs_build() is False


def test_source_change_invalidates_build(tmp_path):
    server = _ready_server(tmp_path)
    provisioner = POTProvisioner(server)
    provisioner.record_success()
    (server / "package.json").write_text(json.dumps({"version": "changed"}), encoding="utf-8")

    assert provisioner.needs_build() is True


def test_node_modules_removal_invalidates_build(tmp_path):
    server = _ready_server(tmp_path)
    (server / "node_modules").mkdir()
    provisioner = POTProvisioner(server)
    provisioner.record_success()
    (server / "node_modules").rmdir()

    assert provisioner.needs_build() is True


def test_npm_install_keeps_typescript_build_dependency(monkeypatch, tmp_path):
    commands = []

    def run(command, *args, **kwargs):
        commands.append(command)
        return 0

    monkeypatch.setattr(pot_server_service, "_run_and_stream_log", run)

    # [d1c43fb] `_run_npm_install` 서명 변경 (log_func/slot 제거) — 호출 맞춤.
    result = pot_server_service._run_npm_install(
        str(tmp_path),
        ["/isolated/node", "/isolated/npm-cli.js"],
        "/isolated/node",
        lambda _message: None,
        lambda _message: None,
        None,
    )

    assert result.success is True
    assert commands == [[
        "/isolated/node",
        "/isolated/npm-cli.js",
        "ci",
        "--include=dev",
        "--no-audit",
        "--no-fund",
        "--ignore-scripts",
    ]]
