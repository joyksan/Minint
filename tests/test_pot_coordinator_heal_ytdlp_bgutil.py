"""POTCoordinator ytdlp/bgutil heal 분기 검증 (P1 후속 Task 4.4).

[ADR-020 / 가드레일 §3-37 준수]
- _POTWorker 실객체를 생성하고 _detect_missing()/_heal_missing()을 실제 실행한다.
- inspect.getsource 매칭이나 자작 Mock View를 금지하고, 수급 계층 경계(bridge)만 교체한다.
- ytdlp/bgutil 부분 결손 시 탐지·복구 경로가 정상 동작하는지 검증한다.
"""
from minint.control.pot_coordinator import _POTWorker


def test_pot_worker_detect_missing_ytdlp_partial(monkeypatch):
    """_detect_missing()이 ytdlp 부분 결손(extractor 삭제 등)을 탐지한다."""
    worker = _POTWorker(mode="prewarm")

    # ytdlp 패키지 엔트리 포인트 부재 모의
    monkeypatch.setattr(
        "minint.infra.ytdlp.inprocess.package_entry",
        lambda: False,
    )
    # node/ffmpeg/bgutil은 정상으로 모의
    monkeypatch.setattr(
        "minint.infra.node_provider_service.node_exe",
        lambda probe_version=False: "fake_node",
    )
    # [F8] npm 판정은 manifest 표 — 같은 표를 패치한다.
    monkeypatch.setattr(
        "minint.infra.provisioning.manifest.component_intact",
        lambda *a, **k: True,
    )
    monkeypatch.setattr(
        "minint.infra.components_registry.ffmpeg_exe",
        lambda: "fake_ffmpeg",
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.built_server_js",
        lambda: True,
    )

    worker._detect_missing()

    assert "ytdlp" in worker.missing, f"ytdlp 부분 결손 탐지 실패: {worker.missing}"
    # 다른 정상 의존성은 missing에 없어야 함
    assert "node" not in worker.missing
    assert "ffmpeg" not in worker.missing
    assert "bgutil" not in worker.missing


def test_pot_worker_detect_missing_bgutil_absent(monkeypatch):
    """_detect_missing()이 bgutil 소스 부재를 탐지한다.

    [Task 23] 빌드 산출물만 없고 소스가 있으면 heal 대상이 아니다
    (prewarm 위임). 이 테스트는 소스 자체가 없는 경우를 본다.
    """
    worker = _POTWorker(mode="prewarm")

    monkeypatch.setattr(
        "minint.infra.pot_server_service.built_server_js",
        lambda: False,  # 빌드 산출물 없음
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.bgutil_source_present",
        lambda: False,  # 소스도 없음 — bridge 수급 대상
    )
    # 다른 건 정상으로
    monkeypatch.setattr(
        "minint.infra.node_provider_service.node_exe",
        lambda probe_version=False: "fake_node",
    )
    # [F8] npm 판정은 manifest 표 — 같은 표를 패치한다.
    monkeypatch.setattr(
        "minint.infra.provisioning.manifest.component_intact",
        lambda *a, **k: True,
    )
    monkeypatch.setattr(
        "minint.infra.components_registry.ffmpeg_exe",
        lambda: "fake_ffmpeg",
    )
    monkeypatch.setattr(
        "minint.infra.ytdlp.inprocess.package_entry",
        lambda: True,
    )

    worker._detect_missing()

    assert "bgutil" in worker.missing, f"bgutil 부재 탐지 실패: {worker.missing}"
    assert "ytdlp" not in worker.missing


def test_pot_worker_heal_missing_ytdlp_success(monkeypatch):
    """_heal_missing() 실행 시 ytdlp 수급 성공 케이스 검증."""
    worker = _POTWorker(mode="prewarm")
    worker.missing = ["ytdlp"]

    notes = []
    worker._note = lambda ev, to_tui=False, is_err=False: notes.append((ev, to_tui, is_err))

    # bridge.provision_component_sync 모의 — 성공
    from minint.infra.provisioning.executor import ProvisionResult
    fake_result = ProvisionResult(component="ytdlp", success=True, version="2026.10.04")
    
    from minint.infra.provisioning import bridge
    monkeypatch.setattr(bridge, "provision_component_sync", lambda comp, log_func=None: fake_result)

    worker._heal_missing()

    # 성공 시 emit_component("DEPS", "OK", "YTDL", "ytdlp repaired", component_id="deps_ytdlp") 발행 확인
    # — executor 진행 슬롯과 같은 ID에서 마감해야 제자리 확정된다 (§2.5, Task 23)
    assert any(
        getattr(ev, "scope", "") == "YTDL" and getattr(ev, "status", "") == "OK"
        and getattr(ev, "component_id", "") == "deps_ytdlp"
        for ev, to_tui, is_err in notes
    ), f"ytdlp 복구 성공 이벤트 미발행: {notes}"


def test_pot_worker_heal_missing_ytdlp_failure(monkeypatch):
    """_heal_missing() 실행 시 ytdlp 수급 실패 케이스 검증 (표준 에러)."""
    worker = _POTWorker(mode="prewarm")
    worker.missing = ["ytdlp"]

    notes = []
    worker._note = lambda ev, to_tui=False, is_err=False: notes.append((ev, to_tui, is_err))

    # bridge 실패 모의
    from minint.infra.provisioning.executor import ProvisionResult
    fake_result = ProvisionResult(component="ytdlp", success=False, error="pypi timeout")
    
    from minint.infra.provisioning import bridge
    monkeypatch.setattr(bridge, "provision_component_sync", lambda comp, log_func=None: fake_result)

    worker._heal_missing()

    # 실패 시 표준 에러 emit_error_standard("DEPS", "YTDL", ..., is_error=True) 발행 확인
    assert any(
        getattr(ev, "scope", "") == "YTDL" and is_err is True
        for ev, to_tui, is_err in notes
    ), f"ytdlp 복구 실패 에러 이벤트 미발행: {notes}"


def test_pot_worker_heal_missing_bgutil_success(monkeypatch):
    """_heal_missing() 실행 시 bgutil 수급 성공 케이스 검증."""
    worker = _POTWorker(mode="prewarm")
    worker.missing = ["bgutil"]

    notes = []
    worker._note = lambda ev, to_tui=False, is_err=False: notes.append((ev, to_tui, is_err))

    from minint.infra.provisioning.executor import ProvisionResult
    fake_result = ProvisionResult(component="bgutil", success=True, version="1.0.0")
    
    from minint.infra.provisioning import bridge
    monkeypatch.setattr(bridge, "provision_component_sync", lambda comp, log_func=None: fake_result)

    worker._heal_missing()

    # 성공 시 emit_component("DEPS", "OK", "BGUT", "bgutil repaired", component_id="deps_bgutil") 발행 확인
    # — executor 진행 슬롯과 같은 ID에서 마감해야 제자리 확정된다 (§2.5, Task 23)
    assert any(
        getattr(ev, "scope", "") == "BGUT" and getattr(ev, "status", "") == "OK"
        and getattr(ev, "component_id", "") == "deps_bgutil"
        for ev, to_tui, is_err in notes
    ), f"bgutil 복구 성공 이벤트 미발행: {notes}"


def test_pot_worker_heal_missing_bgutil_failure(monkeypatch):
    """_heal_missing() 실행 시 bgutil 수급 실패 케이스 검증 (표준 에러)."""
    worker = _POTWorker(mode="prewarm")
    worker.missing = ["bgutil"]

    notes = []
    worker._note = lambda ev, to_tui=False, is_err=False: notes.append((ev, to_tui, is_err))

    from minint.infra.provisioning.executor import ProvisionResult
    fake_result = ProvisionResult(component="bgutil", success=False, error="build failed")
    
    from minint.infra.provisioning import bridge
    monkeypatch.setattr(bridge, "provision_component_sync", lambda comp, log_func=None: fake_result)

    worker._heal_missing()

    # 실패 시 표준 에러 emit_error_standard("DEPS", "BGUT", ..., is_error=True) 발행 확인
    assert any(
        getattr(ev, "scope", "") == "BGUT" and is_err is True
        for ev, to_tui, is_err in notes
    ), f"bgutil 복구 실패 에러 이벤트 미발행: {notes}"


def test_pot_worker_detect_missing_reports_degraded_only(monkeypatch):
    """_detect_missing()가 결손 항목만 names로 낸다 (감지 지점은 이름만 알린다).

    종전 테스트는 `missing_detected.emit(worker.missing)`으로 **스스로 신호를
    만들어** 감지→발행 파이프라인을 우회했다(run() 시뮬레이션 주석).
    감지 결과 자체를 검증하고, 버스 전달은 `_emit_bus_missing` 계약이 담당한다.
    """
    worker = _POTWorker(mode="prewarm")

    # ytdlp+bgutil 모두 결손
    monkeypatch.setattr("minint.infra.ytdlp.inprocess.package_entry", lambda: False)
    monkeypatch.setattr("minint.infra.pot_server_service.built_server_js", lambda: False)
    monkeypatch.setattr("minint.infra.pot_server_service.bgutil_source_present", lambda: False)
    monkeypatch.setattr("minint.infra.node_provider_service.node_exe", lambda probe_version=False: "fake_node")
    # [F8] npm 판정은 manifest 표 — 같은 표를 패치한다.
    monkeypatch.setattr("minint.infra.provisioning.manifest.component_intact", lambda *a, **k: True)
    monkeypatch.setattr("minint.infra.components_registry.ffmpeg_exe", lambda: "fake_ffmpeg")

    worker._detect_missing()

    missing_list = worker.missing
    assert "ytdlp" in missing_list
    assert "bgutil" in missing_list
    # 정상은 포함되지 않아야 함
    assert "node" not in missing_list
    assert "ffmpeg" not in missing_list


def test_detect_missing_skips_bridge_when_source_present_without_build(
    monkeypatch, tmp_path
):
    """Task 23: 소스만 있고 빌드만 없으면 heal 대상이 아니다 (AD-8/F3).

    실측 2026-10-06: updater가 소스를 커밋한 1초 뒤 heal이 같은 소스를
    재다운로드해 바가 100→0으로 리셋됐다. 소스 판정·빌드 판정 함수는
    실물을 쓰고, `server_home`만 tmp로 옮겨 실제 디렉터리 레이아웃으로
    검증한다 (네트워크 없음).
    """
    from minint.infra.provisioning import bridge

    home = tmp_path / "bgutil-ytdlp-pot-provider"
    server_dir = home / "server"
    server_dir.mkdir(parents=True)
    (server_dir / "package.json").write_text('{"version": "2.0.1"}', encoding="utf-8")
    (server_dir / "package-lock.json").write_text("{}", encoding="utf-8")
    # build/ 없음 — built_server_js()는 실물 그대로 None이다.

    monkeypatch.setattr(
        "minint.infra.pot_server_service.server_home", lambda: str(home)
    )
    monkeypatch.setattr(
        "minint.infra.node_provider_service.node_exe",
        lambda probe_version=False: "fake_node",
    )
    # [F8] npm 판정은 manifest 표 — 같은 표를 패치한다.
    monkeypatch.setattr(
        "minint.infra.provisioning.manifest.component_intact", lambda *a, **k: True
    )
    monkeypatch.setattr(
        "minint.infra.components_registry.ffmpeg_exe", lambda: "fake_ffmpeg"
    )
    monkeypatch.setattr("minint.infra.ytdlp.inprocess.package_entry", lambda: True)

    worker = _POTWorker(mode="prewarm")
    worker._detect_missing()

    assert "bgutil" not in worker.missing, (
        f"빌드-only 결손이 heal로 감지됐다 — prewarm 위임이어야 한다: {worker.missing}"
    )

    calls = []
    monkeypatch.setattr(
        bridge,
        "provision_component_sync",
        lambda comp, log_func=None: calls.append(comp),
    )
    worker._heal_missing()

    assert "bgutil" not in calls, f"소스 재수급 발생: {calls}"

def test_heal_missing_uses_one_provisioning_channel(monkeypatch):
    """[F-06] heal의 네 컴포넌트가 **같은 채널**(bridge → ProvisioningManager)을 탄다.

    독자 수급 루프가 다시 생기면 이 테스트가 잡는다 — 수급 계층 경계인
    bridge를 가로채 호출된 컴포넌트 집합을 본다.
    """
    worker = _POTWorker(mode="prewarm")
    worker.missing = ["node", "ytdlp", "bgutil", "ffmpeg"]
    worker._note = lambda *a, **k: None

    from minint.infra.provisioning import bridge
    from minint.infra.provisioning.executor import ProvisionResult

    seen = []

    def _fake(comp, log_func=None, **kw):
        seen.append(comp)
        return ProvisionResult(component=comp, success=True, version="1")

    monkeypatch.setattr(bridge, "provision_component_sync", _fake)
    # node는 사전 판정(버전·무결성)을 통과해야 bridge에 도달한다.
    monkeypatch.setattr(
        "minint.infra.node_provider_service.node_exe", lambda *a, **k: None)
    monkeypatch.setattr(
        "minint.infra.node_provider_service.node_major_version", lambda *a, **k: None)

    worker._heal_missing()

    assert sorted(seen) == ["bgutil", "ffmpeg", "node", "ytdlp"], (
        f"수급 채널이 갈라졌다: {seen}")


def test_heal_missing_treats_none_as_no_action(monkeypatch):
    """[F-06] None(이미 최신 또는 다른 주체가 수급 중)은 실패가 아니다.

    종전엔 None을 "provision skipped" 실패로 적어 허위 빨간 줄을 냈다
    (F-02 계열). 잠금 양보가 None으로 오므로 이 계약이 더 중요해졌다.
    """
    worker = _POTWorker(mode="prewarm")
    worker.missing = ["ytdlp", "bgutil", "ffmpeg"]

    notes = []
    worker._note = lambda ev, to_tui=False, is_err=False: notes.append(
        (ev, to_tui, is_err))

    from minint.infra.provisioning import bridge
    monkeypatch.setattr(bridge, "provision_component_sync", lambda *a, **k: None)

    worker._heal_missing()

    assert not [n for n in notes if n[2]], f"양보를 실패로 적었다: {notes}"
