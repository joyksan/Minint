"""의존성 모듈 부재 시나리오 검증 — 격리 경계 계약.

[목적] 컴포넌트가 사라졌을 때 각 시나리오가
      (a) 크래시 없이 판정하고  (b) 올바른 status를 낸다  (c) 진단 로그를 남긴다
      를 확인한다. "설치 안 됨"과 "코드가 깨짐"이 구분되어야 한다.

[시나리오]
  S1 전량 제거        : ytdlp·ffmpeg·node·bgutil·pot 전부 없음
  S2 일부 제거        : ffmpeg·node만 제거 (파생 영향 확인)
  S3 POT 서버만 제거  : bgutil 빌드 + pot 서버만 없음 (binary 3종 정상)
  S4 yt-dlp만 제거    : manifest 기록 대비 파일 소실
  S5 verify 무결성    : 각 부재 시 missing 목록이 올바른가

[핵심 계약]
  - 판정 결과는 항상 5개 라벨(ytdlp/ffmpeg/node/bgutil/pot)을 유지한다.
    모듈이 없어도 라벨이 사라지지 않는다 (TUI 5줄 계약).
  - 예외가 삼켜져도 status는 FAIL/WARN/SKIP 중 하나로 명시된다.
  - POT 부재는 게이트를 막지 않는다 (다운로드는 POT 없이도 가능).
"""
from pathlib import Path
from unittest.mock import patch

from minint.infra import updater

EXPECTED_LABELS = {"ytdlp", "ffmpeg", "node", "bgutil", "pot"}


def _clear_caches():
    """테스트 간 상태 누출 차단.

    [v3.12.7] check_deps의 60초 캐시(_CHECK_DEPS_CACHE)는 제거되었다.
    대신 first-run 판별 고정값(_FIRST_RUN)이 생겼다 — 이것이 반드시 초기화 대상이다.
    테스트는 '설정 파일 없음'(first run)과 '있음'(not first run) 두 상태를
    모두 다루므로 매 케이스마다 리셋한다.
    """
    updater._FIRST_RUN = None
    updater._DEPS_INTEGRITY_CACHE["result"] = None
    updater._DEPS_INTEGRITY_CACHE["timestamp"] = 0.0
    import minint.infra.node_provider_service as nodep
    from minint.infra.ytdlp import inprocess

    nodep._node_ver_cache.clear()
    inprocess.reset_cache()


def _as_not_first_run(monkeypatch):
    """설정 파일이 있는(= 이미 실행한) 상태로 고정 — 미설치는 FAIL로 판정된다."""
    monkeypatch.setattr(updater, "is_first_run", lambda: False)
    updater._FIRST_RUN = None


def _empty_manifest(monkeypatch, tmp_path):
    """manifest가 비어 있는 base_dir — 전 컴포넌트가 '미기록' 상태."""
    from minint.infra import paths

    base = tmp_path / "cz_empty"
    base.mkdir()
    monkeypatch.setattr(paths, "get_writable_base", lambda: str(base))
    return base


def _run():
    _clear_caches()
    return updater._check_deps_uncached()


def _kill_all_binaries(monkeypatch):
    """모든 바이너리 resolver를 None으로 강제 — 전량 부재.

    [주의] pot_provider는 `from node_provider import node_exe`로 심볼을 복사한
    파사드다. node_provider를 monkeypatch해도 파사드에 반영되지 않으므로
    updater.py가 실제로 호출하는 지점(pot_provider)을 반드시 함께 패치한다.
    """
    # [ADR-016/019] yt-dlp는 더 이상 실행 파일이 아니라 **파이썬 패키지**다.
    # 판정 대상이 `yt_dlp_binary.yt_dlp_path()`(바이너리 탐색)에서
    # `ytdlp_inprocess.package_entry()`(패키지 대표 파일)로 바뀌었다.
    # 여기를 안 바꾸면 정상 설치 상태가 "yt-dlp 누락"으로 보고된다 —
    # 실제로 ADR-019 수정 중 그렇게 깨졌고 이 테스트가 잡아냈다.
    monkeypatch.setattr(
        "minint.infra.ytdlp.inprocess.package_entry", lambda: None
    )
    monkeypatch.setattr("minint.infra.ytdlp.binary.yt_dlp_path", lambda: None)
    monkeypatch.setattr("minint.infra.components_registry.ffmpeg_exe", lambda: None)
    # 파사드 + 원본 양쪽 (updater는 pot_provider를 통해 호출한다)
    monkeypatch.setattr("minint.infra.pot_provider_service.node_exe", lambda *a, **k: None)
    monkeypatch.setattr("minint.infra.node_provider_service.node_exe", lambda *a, **k: None)
    monkeypatch.setattr("minint.infra.pot_server_service.built_server_js", lambda: None)
    monkeypatch.setattr("minint.infra.pot_provider_service.built_server_js", lambda: None)
    # POT 서버도 기동하지 않는다 — 살아있는 서버가 있으면 SKIP이 아니라 OK가 된다
    monkeypatch.setattr("minint.infra.pot_provider_service.server_ping", lambda *a, **k: False)
    monkeypatch.setattr("minint.infra.po_client.server_ping", lambda *a, **k: False)
    monkeypatch.setattr(
        "minint.infra.pot_provider_service.pot_readiness",
        lambda *a, **k: (False, "not installed"),
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.pot_readiness",
        lambda *a, **k: (False, "not installed"),
    )


def _kill_pot_only(monkeypatch):
    """POT 서버만 부재 — 바이너리는 건드리지 않는다.

    서버가 기동되지 않고 빌드 산출물도 없는 상태.
    """
    monkeypatch.setattr("minint.infra.pot_server_service.built_server_js", lambda: None)
    monkeypatch.setattr("minint.infra.pot_provider_service.built_server_js", lambda: None)
    monkeypatch.setattr("minint.infra.pot_provider_service.server_ping", lambda *a, **k: False)
    monkeypatch.setattr("minint.infra.po_client.server_ping", lambda *a, **k: False)
    monkeypatch.setattr(
        "minint.infra.pot_provider_service.pot_readiness",
        lambda *a, **k: (False, "not built"),
    )
    monkeypatch.setattr(
        "minint.infra.pot_server_service.pot_readiness",
        lambda *a, **k: (False, "not built"),
    )


def _manifest_with_all(monkeypatch, tmp_path):
    """바이너리 파일과 manifest 레코드가 모두 있는 '정상 설치' 상태를 만든다.

    [_empty_manifest와의 차이] _empty_manifest는 manifest가 비어 있어 fallback
    probe(서버 subprocess)로 버전을 얻어야 한다. 그런데 이 시나리오는
    '바이너리는 정상인데 POT만 없다' 를 검증하므로, 정상 기록을 심어야 한다.
    그래야 POT 부재가 다른 컴포넌트를 오염시키지 않는지 관찰할 수 있다.
    """
    from minint.infra import paths
    from minint.infra.provisioning.manifest import (
        ComponentRecord,
        ProvisionManifest,
    )

    base = tmp_path / "cz_healthy"
    (base / "bin").mkdir(parents=True)
    (base / "ffmpeg").mkdir(parents=True)
    (base / "node").mkdir(parents=True)
    # [P3-8 교정] 현실 레이아웃을 따른다.
    #   ffmpeg  → ffmpeg/bin/ffmpeg **+ bin/ffprobe** (한 패키지)
    #   node    → node/bin/node **+ lib/node_modules/npm/package.json**
    # 종전 픽스처는 `ffmpeg/ffmpeg`, `node/node`처럼 **구형·단일 파일**
    # 형태였는데, `component_intact`는 패키지 구성원을 본다(경로 모양과
    # 무관하게 형제 파일 관계). 옛 형태로는 ffmpeg 옆에 ffprobe가 없어
    # 항상 "불완전"으로 판정됐다 — **픽스처가 현실을 반영하지 못한 것**이다.
    for rel in (
        "bin/yt-dlp",
        "ffmpeg/bin/ffmpeg",
        "ffmpeg/bin/ffprobe",
        "node/bin/node",
    ):
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text("x")

    # [v3.13.0] node는 **바이너리만으론 '정상 설치'가 아니다.**
    # npm이 같은 배포본의 lib/node_modules에 별도 서브트리로 산다. 실측에서
    # node/bin/node만 있고 npm이 없을 때 check_deps는 node=OK로 거짓말했고,
    # POT는 매번 "npm not found"로 죽었다. deps가 이제 정합성(intact)을
    # 보므로 "정상" 픽스처는 npm까지 갖춰야 정상이다 — 이걸 빠뜨리면
    # 'POT만 없음' 시나리오에서 node FAIL을 목격한다(실제로 그럼).
    npm_dir = base / "node" / "lib" / "node_modules" / "npm"
    npm_dir.mkdir(parents=True)
    (npm_dir / "package.json").write_text('{"name":"npm","version":"10.9.0"}')

    # [ADR-016/019] yt-dlp 패키지 무결성 마커 생성
    ytdlp_pkg = base / "yt-dlp" / "yt_dlp"
    ytdlp_pkg.mkdir(parents=True, exist_ok=True)
    (ytdlp_pkg / "__init__.py").write_text("")
    (ytdlp_pkg / "YoutubeDL.py").write_text("")
    (ytdlp_pkg / "extractor").mkdir(parents=True, exist_ok=True)
    (ytdlp_pkg / "networking").mkdir(parents=True, exist_ok=True)
    (ytdlp_pkg / "utils").mkdir(parents=True, exist_ok=True)

    mf = ProvisionManifest.load(base)
    for name, ver, rel in (
        ("ytdlp", "2026.08.19", "bin/yt-dlp"),
        ("ffmpeg", "9.0.2", "ffmpeg"),
        ("node", "v22.23.3", "node"),
    ):
        mf.components[name] = ComponentRecord(
            name=name, version=ver, source="github", mirror="m",
            install_path=rel, verified_at=0.0, verify_version=ver,
        )
    mf.save(base)
    monkeypatch.setattr(paths, "get_writable_base", lambda: str(base))
    return base


def _wire_all_but_ytdlp(monkeypatch, base):
    """정상 manifest에서 ffmpeg·node resolver만 실제 경로에 연결한다.

    ytdlp는 호출자가 원하는 상태(부재 등)로 두기 위해 건드리지 않는다.

    [v3.13.0] bundled_npm_ok까지 패치해야 한다. node_provider는
    `from minint.infra.paths import get_writable_base`로 **모듈 시점에
    캡처**하므로 paths 쪽만 바꾸면 정합성 검사가 진짜 <앱 상태 루트>를 본다
    (이 테스트가 처음 실패한 이유 — 실제 환경에 npm이 없음). 판정과 탐색이
    **같은 경로**를 보게 해야 "정상 픽스처"가 정말 정상이다.
    """
    # [P3-8 교정] 현실 레이아웃을 resolver에 연결한다.
    #   ffmpeg → ffmpeg/bin/ffmpeg (형제 ffprobe도 같은 bin/에 있음)
    #   node   → node/bin/node     (npm은 node/lib/… — 배포물 루트는 node/)
    # 옛 코드(`ffmpeg/ffmpeg`, `node/node`)는 `component_intact`의 배포물
    # 루트 판별(`_ROOT_MARKER`)이 잡지 못해 ffmpeg이 영영 불완전이 된다.
    f = base / "ffmpeg" / "bin" / "ffmpeg"
    n = base / "node" / "bin" / "node"
    monkeypatch.setattr("minint.infra.components_registry.ffmpeg_exe", lambda: f)
    monkeypatch.setattr("minint.infra.pot_provider_service.node_exe", lambda *a, **k: n)
    monkeypatch.setattr("minint.infra.node_provider_service.node_exe", lambda *a, **k: n)
    monkeypatch.setattr(
        "minint.infra.node_provider_service.get_writable_base", lambda: str(base)
    )
    monkeypatch.setattr("minint.infra.pot_server_service.built_server_js", lambda: None)
    monkeypatch.setattr("minint.infra.pot_provider_service.built_server_js", lambda: None)


def _drop_manifest_record(monkeypatch, base, name):
    """manifest에서 특정 컴포넌트 기록만 제거 — '기록 없는' 상태를 만든다.

    [_manifest_with_all과의 차이] 파일은 그대로 두고 기록만 지운다.
    L0 판정이 실패해 fallback probe로 내려가는 경로를 관찰하기 위한 설정.
    """
    from minint.infra import paths
    from minint.infra.provisioning.manifest import ProvisionManifest

    mf = ProvisionManifest.load(base)
    mf.components.pop(name, None)
    mf.save(base)
    monkeypatch.setattr(paths, "get_writable_base", lambda: str(base))


class TestPotWorkerMissingDetection:
    def test_detect_missing_marks_node_when_runtime_is_absent(self, monkeypatch):
        from minint.control.pot_coordinator import _POTWorker

        worker = _POTWorker()
        monkeypatch.setattr(
            "minint.infra.node_provider_service.node_exe",
            lambda probe_version=False: None,
        )
        monkeypatch.setattr(
            "minint.infra.components_registry.ffmpeg_exe",
            lambda: object(),
        )
        monkeypatch.setattr(
            "minint.infra.pot_server_service.built_server_js",
            lambda: object(),
        )
        monkeypatch.setattr(
            "minint.infra.ytdlp.inprocess.package_entry",
            lambda: object(),
        )

        worker._detect_missing()

        assert worker.missing == ["node"]

    def test_detect_missing_marks_ytdlp_and_bgutil_artifacts(self, monkeypatch):
        from minint.control.pot_coordinator import _POTWorker

        worker = _POTWorker()
        monkeypatch.setattr(
            "minint.infra.node_provider_service.node_exe",
            lambda probe_version=False: object(),
        )
        monkeypatch.setattr(
            "minint.infra.node_provider_service.bundled_npm_ok",
            lambda node: True,
        )
        monkeypatch.setattr(
            "minint.infra.components_registry.ffmpeg_exe",
            lambda: object(),
        )
        monkeypatch.setattr(
            "minint.infra.pot_server_service.built_server_js",
            lambda: None,
        )
        monkeypatch.setattr(
            "minint.infra.pot_server_service.bgutil_source_present",
            lambda: False,  # [Task 23] 소스 자체가 없음 — bridge 수급 대상
        )
        monkeypatch.setattr(
            "minint.infra.ytdlp.inprocess.package_entry",
            lambda: None,
        )

        worker._detect_missing()

        assert worker.missing == ["ytdlp", "bgutil"]


class TestS1AllModulesMissing:
    """S1: 네 개 컴포넌트 + POT 서버가 전부 없는 첫 실행."""

    def test_all_missing_keeps_five_labels(self, monkeypatch, tmp_path):
        """전량 제거 시에도 5개 라벨이 유지된다 (TUI 5줄 계약)."""
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        labels = {r[0] for r in _run()}
        assert labels == EXPECTED_LABELS, f"라벨 손실: {EXPECTED_LABELS - labels}"

    def test_all_missing_binaries_are_fail(self, monkeypatch, tmp_path):
        """[not first run] ytdlp·ffmpeg·node 전부 FAIL이어야 한다.

        첫 실행이면 FETCH가 된다 — 여기서는 "이미 실행했는데 없다"=장애를 본다.
        """
        _as_not_first_run(monkeypatch)
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        status = {lbl: st for lbl, st, _, _, _ in _run()}
        assert status["ytdlp"] == "FAIL", "미설치 yt-dlp는 FAIL"
        assert status["ffmpeg"] == "FAIL", "미설치 ffmpeg는 FAIL"
        assert status["node"] == "FAIL", "미설치 node는 FAIL"

    def test_all_missing_first_run_is_fetch_not_fail(self, monkeypatch, tmp_path):
        """[first run] 같은 부재 상태가 FETCH(중립)로 판정된다 — 공포감 제거의 핵심."""
        monkeypatch.setattr(updater, "is_first_run", lambda: True)
        updater._FIRST_RUN = None
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        status = {lbl: st for lbl, st, _, _, _ in _run()}
        assert status["ytdlp"] == "FETCH", "첫 실행 yt-dlp는 FETCH (흰색)"
        assert status["ffmpeg"] == "FETCH", "첫 실행 ffmpeg는 FETCH"
        assert status["node"] == "FETCH", "첫 실행 node는 FETCH"
        assert status["pot"] == "SKIP", "pot은 SKIP 유지"

    def test_all_missing_bgutil_is_fail_not_warn(self, monkeypatch, tmp_path):
        """node가 없으면 bgutil은 FAIL — build needed(WARN)로 숨기지 않는다."""
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        msg = {lbl: m for lbl, _, m, _, _ in _run()}
        assert msg["bgutil"] == "node missing", (
            f"node 부재 시 bgutil은 'node missing'. 실제: {msg['bgutil']}"
        )

    def test_all_missing_pot_is_skip(self, monkeypatch, tmp_path):
        """POT 미기동은 SKIP — 게이트를 통과한다."""
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        status = {lbl: st for lbl, st, _, _, _ in _run()}
        assert status["pot"] == "SKIP"

    def test_all_missing_no_subprocess(self, monkeypatch, tmp_path):
        """바이너리 부재 상태에서 subprocess를 띄우지 않는다 (프로브 대상 없음)."""
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        calls: list = []

        def _spy(cmd, *a, **k):
            calls.append([str(c) for c in cmd])
            raise AssertionError(f"부재 상태에서 subprocess 호출: {cmd}")

        with patch("subprocess.run", side_effect=_spy):
            _run()
        assert not calls, calls

    def test_all_missing_logs_diagnosable_reason(self, monkeypatch, tmp_path):
        """전량 제거는 진단 가능해야 한다 — F12에 근거가 남는다."""
        captured: list = []
        monkeypatch.setattr(
            updater,
            "log_f12_net",
            lambda msg, is_error=False, **kw: captured.append((bool(is_error), str(msg))),
        )
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        _run()
        assert captured, "전량 제거인데 F12 로그가 없다 — 진단 불가"
        assert any("ytdlp" in m for _, m in captured), "ytdlp 근거 로그 누락"
        assert any("ffmpeg" in m for _, m in captured), "ffmpeg 근거 로그 누락"
        assert any("node" in m for _, m in captured), "node 근거 로그 누락"



class TestS2PartialMissing:
    """S2: ffmpeg·node만 제거 — 바이너리 계열 일부 부재와 파생 영향."""

    def test_partial_ffmpeg_node_fail_others_unaffected(self, monkeypatch, tmp_path):
        """ffmpeg·node만 FAIL, ytdlp는 자기 상태로 판정된다."""
        _as_not_first_run(monkeypatch)
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        monkeypatch.setattr(
            "minint.infra.ytdlp.binary.yt_dlp_path",
            lambda: Path("/nonexistent/yt-dlp"),
        )
        status = {lbl: st for lbl, st, _, _, _ in _run()}

        assert status["ffmpeg"] == "FAIL"
        assert status["node"] == "FAIL"
        assert status["ytdlp"] == "FAIL", "없는 경로이므로 FAIL"
        assert status["pot"] == "SKIP"

    def test_partial_node_missing_cascades_to_bgutil(self, monkeypatch, tmp_path):
        """node 제거는 bgutil로 전파된다 — node는 bgutil의 선행 조건."""
        _as_not_first_run(monkeypatch)
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        results = _run()
        msg = {lbl: m for lbl, _, m, _, _ in results}
        status = {lbl: st for lbl, st, _, _, _ in results}

        assert status["node"] == "FAIL"
        assert msg["bgutil"] == "node missing", "node 부재가 bgutil까지 전파돼야 한다"

    def test_partial_ffmpeg_missing_does_not_cascade(self, monkeypatch, tmp_path):
        """ffmpeg 제거는 bgutil에 전파되지 않는다 — ffmpeg는 bgutil과 무관."""
        _as_not_first_run(monkeypatch)
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        # node만 정상 경로로 복구
        node_bin = tmp_path / "node"
        node_bin.write_text("x")
        monkeypatch.setattr(
            "minint.infra.pot_provider_service.node_exe", lambda *a, **k: node_bin
        )
        monkeypatch.setattr(
            "minint.infra.node_provider_service.node_exe", lambda *a, **k: node_bin
        )
        monkeypatch.setattr("minint.infra.pot_server_service.built_server_js", lambda: None)
        monkeypatch.setattr("minint.infra.pot_provider_service.built_server_js", lambda: None)

        results = _run()
        msg = {lbl: m for lbl, _, m, _, _ in results}
        status = {lbl: st for lbl, st, _, _, _ in results}

        assert status["ffmpeg"] == "FAIL"
        assert msg["bgutil"] == "build needed", (
            f"ffmpeg 부재가 bgutil에 전파되면 안 된다. 실제: {msg['bgutil']}"
        )

    def test_partial_keeps_all_five_labels(self, monkeypatch, tmp_path):
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        assert {r[0] for r in _run()} == EXPECTED_LABELS



class TestS3PotServerOnlyMissing:
    """S3: POT 서버만 제거 — 바이너리 3종은 정상인데 bgutil 빌드/서버만 없음.

    이 시나리오가 UX에서 가장 중요하다. POT는 n-challenge solving에만 쓰이므로
    없어도 앱은 뜨고, 채널(일반) 분석·다운로드가 가능해야 한다.
    """

    def _healthy_binaries(self, monkeypatch, base):
        """정상 manifest + 실제 파일 경로를 resolver에 연결한다.

        [v3.13.0] node_provider.get_writable_base도 묶어야 한다 —
        bundled_npm_ok가 모듈 시점에 캡처한 경로를 쓰기 때문에 paths 쪽만
        바꾸면 정합성 검사가 진짜 <앱 상태 루트>를 본다. 탐색과 판정이
        **같은 경로**를 보게 해야 이 픽스처가 정말 "정상"이다.
        """
        y = base / "bin" / "yt-dlp"
        f = base / "ffmpeg" / "bin" / "ffmpeg"   # [P3-8] 현실 경로
        n = base / "node" / "bin" / "node"       # [P3-8] 현실 경로
        monkeypatch.setattr("minint.infra.ytdlp.binary.yt_dlp_path", lambda: y)
        monkeypatch.setattr("minint.infra.components_registry.ffmpeg_exe", lambda: f)
        monkeypatch.setattr("minint.infra.pot_provider_service.node_exe", lambda *a, **k: n)
        monkeypatch.setattr("minint.infra.node_provider_service.node_exe", lambda *a, **k: n)
        monkeypatch.setattr(
            "minint.infra.node_provider_service.get_writable_base", lambda: str(base)
        )

    def test_pot_missing_does_not_fail_binaries(self, monkeypatch, tmp_path):
        """POT 서버가 없어도 바이너리 3종 판정은 영향받지 않는다."""
        base = _manifest_with_all(monkeypatch, tmp_path)
        self._healthy_binaries(monkeypatch, base)
        _kill_pot_only(monkeypatch)

        results = _run()
        status = {lbl: st for lbl, st, _, _, _ in results}
        assert status["ytdlp"] == "OK", "POT 부재가 yt-dlp 판정을 오염시켰다"
        assert status["ffmpeg"] == "OK", "POT 부재가 ffmpeg 판정을 오염시켰다"
        assert status["node"] == "OK", "POT 부재가 node 판정을 오염시켰다"

    def test_pot_missing_bgutil_is_warn_not_fail(self, monkeypatch, tmp_path):
        """빌드 없음은 WARN — FAIL이 아니다. 지연 가능 상태다."""
        base = _manifest_with_all(monkeypatch, tmp_path)
        self._healthy_binaries(monkeypatch, base)
        _kill_pot_only(monkeypatch)

        results = _run()
        msg = {lbl: m for lbl, _, m, _, _ in results}
        status = {lbl: st for lbl, st, _, _, _ in results}
        assert status["bgutil"] == "WARN", "빌드 미완은 WARN이어야 한다"
        assert "build" in msg["bgutil"].lower()

    def test_pot_missing_is_skip_never_fail(self, monkeypatch, tmp_path):
        """pot은 SKIP 또는 OK — 절대 FAIL이 아니다 (게이트 차단 금지)."""
        base = _manifest_with_all(monkeypatch, tmp_path)
        self._healthy_binaries(monkeypatch, base)
        _kill_pot_only(monkeypatch)

        status = {lbl: st for lbl, st, _, _, _ in _run()}
        assert status["pot"] in ("SKIP", "OK"), f"POT 부재가 게이트를 막는다: {status['pot']}"
        assert status["pot"] != "FAIL"

    def test_pot_ping_exception_is_skip(self, monkeypatch, tmp_path):
        """pot 판정 중 예외가 나도 SKIP으로 안전 처리된다."""
        base = _manifest_with_all(monkeypatch, tmp_path)
        self._healthy_binaries(monkeypatch, base)
        _kill_pot_only(monkeypatch)

        def _boom(*a, **k):
            raise RuntimeError("po_client unavailable")

        monkeypatch.setattr("minint.infra.pot_provider_service.server_ping", _boom)
        status = {lbl: st for lbl, st, _, _, _ in _run()}
        assert status["pot"] == "SKIP", "pot 예외는 SKIP이어야 한다"

    def test_pot_missing_gate_still_opens(self, monkeypatch, tmp_path):
        """[핵심 UX] POT 부재만으로는 READY 게이트가 닫히지 않는다."""
        _as_not_first_run(monkeypatch)
        base = _manifest_with_all(monkeypatch, tmp_path)
        self._healthy_binaries(monkeypatch, base)
        _kill_pot_only(monkeypatch)

        results = _run()
        # 게이트는 FAIL과 FETCH를 모두 차단 사유로 본다
        gate_blocking = [lbl for lbl, st, _, _, _ in results if st in ("FAIL", "FETCH")]
        assert gate_blocking == [], (
            f"POT 부재만으로 게이트가 닫혔다: {gate_blocking}"
        )



class TestS4YtdlpOnlyMissing:
    """S4: yt-dlp만 제거 — 독립 실행형 바이너리 소실과 manifest 불일치."""

    def test_ytdlp_missing_is_fail(self, monkeypatch, tmp_path):
        _as_not_first_run(monkeypatch)
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        status = {lbl: st for lbl, st, _, _, _ in _run()}
        assert status["ytdlp"] == "FAIL"

    def test_ytdlp_missing_keeps_five_labels(self, monkeypatch, tmp_path):
        """yt-dlp만 제거 — 다른 라벨 판정 영향 없음.

        [fixture 주의] ytdlp는 L0(manifest) 판정이 먼저라 resolver 부재만으로는
        미설치가 되지 않는다. '제거'를 재현하려면 manifest 기록을 비워
        fallback probe 경로로 강제해야 한다.
        """
        _as_not_first_run(monkeypatch)
        base = _manifest_with_all(monkeypatch, tmp_path)
        _drop_manifest_record(monkeypatch, base, "ytdlp")
        _wire_all_but_ytdlp(monkeypatch, base)
        monkeypatch.setattr("minint.infra.ytdlp.binary.yt_dlp_path", lambda: None)
        monkeypatch.setattr("minint.infra.pot_provider_service.server_ping", lambda *a, **k: False)
        monkeypatch.setattr("minint.infra.pot_provider_service.pot_readiness",
                            lambda *a, **k: (False, "not built"))

        results = _run()
        status = {lbl: st for lbl, st, _, _, _ in results}
        assert {r[0] for r in results} == EXPECTED_LABELS
        assert status["ytdlp"] == "FAIL", "yt-dlp 제거는 FAIL이어야 한다"
        assert status["ffmpeg"] == "OK", "yt-dlp 소실이 ffmpeg를 오염시켰다"
        assert status["node"] == "OK", "yt-dlp 소실이 node를 오염시켰다"

    def test_manifest_record_but_file_gone(self, monkeypatch, tmp_path):
        """manifest 기록 대비 파일 소실 — file gone(ERROR) 로그 + FAIL.

        [실제 사고 시나리오] 사용자가 캐시를 수동 정리했거나, 정리 로직이
        바이너리만 지운 경우. manifest는 남았으므로 재수급이 필요하다.
        """
        from minint.infra import paths
        from minint.infra.provisioning.manifest import (
            ComponentRecord,
            ProvisionManifest,
        )

        _as_not_first_run(monkeypatch)
        base = tmp_path / "cz_gone"
        base.mkdir()
        mf = ProvisionManifest.load(base)
        mf.components["ytdlp"] = ComponentRecord(
            name="ytdlp", version="2026.08.19", source="github",
            mirror="github_ytdl", install_path="bin/yt-dlp-vanished",
            verified_at=0.0, verify_version="2026.08.19",
        )
        mf.save(base)
        monkeypatch.setattr(paths, "get_writable_base", lambda: str(base))

        captured: list = []
        monkeypatch.setattr(
            updater, "log_f12_net",
            lambda msg, is_error=False, **kw: captured.append((bool(is_error), str(msg))),
        )
        monkeypatch.setattr("minint.infra.ytdlp.binary.yt_dlp_path", lambda: None)

        results = _run()
        status = {lbl: st for lbl, st, _, _, _ in results}
        assert status["ytdlp"] == "FAIL", "파일 소실은 FAIL이어야 한다"

        gone = [(e, m) for e, m in captured if "file gone" in m]
        assert gone, "파일 소실 로그가 없다 — 재수급 판단 근거 없음"
        assert any(e for e, _ in gone), "file gone은 is_error=True여야 한다"

    def test_manifest_record_and_file_present_is_ok(self, monkeypatch, tmp_path):
        """기록 있고 파일도 있으면 OK — 소실 오탐이 없어야 한다."""
        base = _manifest_with_all(monkeypatch, tmp_path)
        _wire_all_but_ytdlp(monkeypatch, base)
        monkeypatch.setattr("minint.infra.pot_provider_service.server_ping", lambda *a, **k: False)
        monkeypatch.setattr("minint.infra.pot_provider_service.pot_readiness",
                            lambda *a, **k: (False, "not built"))

        status = {lbl: st for lbl, st, _, _, _ in _run()}
        assert status["ytdlp"] == "OK", "기록+파일 모두 있으면 OK여야 한다"



class TestS5VerifyIntegrityUnderAbsence:
    """S5: verify_deps_integrity()가 각 부재 시나리오에서 무엇을 missing으로 올리는가.

    check_deps(표시용)와 verify_deps_integrity(게이트용)는 다른 소비자다.
    전자가 WARN/SKIP을 허용해도 후자는 다운로드 전夜的 마지막 방어선이므로
    누락 목록이 정확해야 한다.
    """

    def test_verify_reports_all_missing(self, monkeypatch, tmp_path):
        """전량 부재 — 세 개 이상을 missing으로 올린다."""
        _as_not_first_run(monkeypatch)
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        monkeypatch.setattr(
            "minint.infra.pot_server_service.server_installed_ver", lambda: None
        )
        _clear_caches()
        ok, missing = updater.verify_deps_integrity()
        assert ok is False, "전량 부재인데 OK를 반환했다"
        assert len(missing) >= 3, f"누락 목록이 너무 짧다: {missing}"
        joined = " ".join(missing)
        assert "yt-dlp" in joined or "ytdlp" in joined, f"yt-dlp 누락: {missing}"
        assert "ffmpeg" in joined, f"ffmpeg 누락: {missing}"
        assert "node" in joined, f"node 누락: {missing}"

    def test_verify_pot_absence_does_not_block(self, monkeypatch, tmp_path):
        """POT만 없으면 verify는 OK — POT은 다운로드 게이트 사유가 아니다."""
        base = _manifest_with_all(monkeypatch, tmp_path)
        _wire_all_but_ytdlp(monkeypatch, base)
        y = base / "bin" / "yt-dlp"
        y_pkg = base / "yt-dlp" / "yt_dlp" / "__init__.py"
        monkeypatch.setattr("minint.infra.ytdlp.binary.yt_dlp_path", lambda: y)
        monkeypatch.setattr("minint.infra.ytdlp.inprocess.package_entry", lambda: y_pkg)
        # bgutil만 없음 (POT 서버 소실)
        monkeypatch.setattr(
            "minint.infra.pot_server_service.server_installed_ver", lambda: None
        )
        _clear_caches()
        ok, missing = updater.verify_deps_integrity()
        # bgutil 부재는 기록되지만, POT 자체는 게이트를 막지 않는다
        if not ok:
            assert all("bgutil" in m or "pot" in m for m in missing), (
                f"POT 외의 컴포넌트가 missing으로 올랐다: {missing}"
            )

    def test_verify_missing_reasons_are_human_readable(self, monkeypatch, tmp_path):
        """missing 사유는 사용자에게 보여줄 문장이다 — 라벨만 던지지 않는다."""
        _as_not_first_run(monkeypatch)
        _empty_manifest(monkeypatch, tmp_path)
        _kill_all_binaries(monkeypatch)
        monkeypatch.setattr(
            "minint.infra.pot_server_service.server_installed_ver", lambda: None
        )
        _clear_caches()
        _ok, missing = updater.verify_deps_integrity()
        assert missing, "missing 목록이 비었다"
        for item in missing:
            assert isinstance(item, str), f"문자열이 아니다: {type(item)}"
            assert len(item) > 4, f"사유가 너무 짧다: {item!r}"
            # 대괄호 노출이나 traceback이 TUI로 새어나오면 안 된다
            assert "Traceback" not in item, f"traceback이 사용자 대면에 노출됨: {item}"
            assert "object at 0x" not in item, f" repr가 노출됨: {item}"

    def test_verify_exception_does_not_propagate(self, monkeypatch, tmp_path):
        """resolver가 예외를 던져도 verify는 예외를 전파하지 않는다."""
        base = _manifest_with_all(monkeypatch, tmp_path)
        _wire_all_but_ytdlp(monkeypatch, base)
        y = base / "bin" / "yt-dlp"
        monkeypatch.setattr("minint.infra.ytdlp.binary.yt_dlp_path", lambda: y)

        def _boom(*a, **k):
            raise OSError("disk failure")

        monkeypatch.setattr("minint.infra.components_registry.ffmpeg_exe", _boom)
        _clear_caches()
        # 예외가 전파되면 여기서 테스트가 실패한다
        ok, missing = updater.verify_deps_integrity()
        assert isinstance(ok, bool)
        assert isinstance(missing, list)
