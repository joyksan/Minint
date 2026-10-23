"""manifest 이력(롤백 메타데이터) 계약 — 버려지지 않는 기록.

[왜 이 계약이 필요한가 — 실측 2026-09-28]
`ProvisionManifest.components`는 컴포넌트당 **단일 레코드**라 수급이
성공할 때 덮어써진다. 그래서 지금 상태는:

    v3.12.0 → v3.13.0 (성공) → [레코드는 v3.13.0만 존재, v3.12.0 흔적 없음]

업데이트가 성공했는데 앱이 안 돌아가도 **되돌릴 단위 자체가 없다.**
`ComponentRecord.sha256` 필드는 기록만 되고 `is_stale()`는 아예 읽지
않는다(실측: manifest.py에서 sha256 참조는 정의 1곳뿐).

[이 슬라이스의 범위 — 저장만]
사용자 결정: **저장만 한다. 읽는 자는 P3가 추가한다.**
이 선택이 옳은 이유를 테스트가 고정한다:
  - 쓰기 전용 장부는 읽지 않으면 부피만 늘고 아무것도 하지 않는다
  - 그러나 **저장하지 않으면 나중에 되돌릴 정보가 이미 사라진다**
    (애플리케이션을 롤백시키면 그 롤백 자체가 이력을 덮어쓴다)
  - 즉 지금 저장해야 P3에서 읽을 데이터가 살아남는다

[약속]
이 파일은 **쓰기 전용**이다. 여기서 읽기 API를 추가하지 않는다 —
읽기가 필요해지면 그 요구와 함께 테스트를 추가한다.
"""
import json
import os
from dataclasses import asdict

import pytest

from minint.infra.provisioning.manifest import (
    ComponentRecord,
    ProvisionManifest,
)


def _rec(name: str, version: str, sha: str = "", install_path: str = "bin/x") -> ComponentRecord:
    return ComponentRecord(
        name=name,
        version=version,
        source="github",
        mirror="github",
        install_path=install_path,
        verified_at=1.0,
        verify_version=version,
        sha256=sha,
    )


def _nightly_rec(name: str = "ytdlp") -> ComponentRecord:
    return ComponentRecord(
        name=name,
        version="2026.10.04",
        source="github",
        mirror="github",
        install_path="yt-dlp",
        verified_at=1.0,
        verify_version="2026.10.04",
        channel="nightly",
    )


class TestHistoryIsRecorded:
    def test_update_pushes_previous_version_to_history(self, tmp_path):
        """v2로 갱신하면 v1이 이력에 남는다 — 덮어쓰지 않는다."""
        m = ProvisionManifest.load(tmp_path)
        m.update_component(_rec("ytdlp", "1.0", "aaa"))

        m.update_component(_rec("ytdlp", "2.0", "bbb"))

        hist = m.get_history("ytdlp")
        assert [r.version for r in hist] == ["1.0"], (
            f"이전 버전이 이력에 안 남았다: {[r.version for r in hist]}"
        )
        assert hist[0].sha256 == "aaa", "이전 해시도 보존되어야 한다"

    def test_history_is_newest_first(self, tmp_path):
        """이력은 최근 것이 앞에 온다 — 롤백은 '직전'을 택해야 하므로."""
        m = ProvisionManifest.load(tmp_path)
        for v in ("1.0", "2.0", "3.0"):
            m.update_component(_rec("ytdlp", v))

        assert [r.version for r in m.get_history("ytdlp")] == ["2.0", "1.0"]

    def test_same_version_reupdate_does_not_grow_history(self, tmp_path):
        """같은 버전을 다시 기록해도 이력이 불어나지 않는다.

        [실측으로 맞춘 계약] 커밋터는 수급 결과가 나올 때마다 레코드를
        쓰는데, 버전이 같으면(재시도·idempotent 재실행) 이력에 같은
        항목이 반복된다. 무한 증식하면 manifest가 수십 회 실행으로
        비대해진다.
        """
        m = ProvisionManifest.load(tmp_path)
        m.update_component(_rec("ytdlp", "1.0"))
        m.update_component(_rec("ytdlp", "1.0", "different-sha"))
        m.update_component(_rec("ytdlp", "1.0"))

        assert m.get_history("ytdlp") == []

    def test_history_is_bounded(self, tmp_path):
        """이력은 상한이 있다 — 무한 증식되면 manifest가 상태 파일을 먹는다."""
        m = ProvisionManifest.load(tmp_path)
        for i in range(30):
            m.update_component(_rec("ytdlp", f"{i}.0"))

        history = m.get_history("ytdlp")

        assert len(history) == ProvisionManifest.HISTORY_LIMIT, (
            f"이력 상한이 안 걸린다: {len(history)}건 "
            f"(상한 {ProvisionManifest.HISTORY_LIMIT})"
        )
        # 최신순 보관 — 상한을 넘긴 옛 기록(0.0~18.0)은 버려진다.
        assert [r.version for r in history] == [
            f"{i}.0" for i in range(28, 18, -1)
        ], "가장 오래된 이력부터 버려지지 않았다 (FIFO 위반)"


class TestHistoryPersistence:
    """이력은 디스크에 남는다 — 안 남으면 아무것도 남지 않는다."""

    def test_history_survives_save_load_roundtrip(self, tmp_path):
        m = ProvisionManifest.load(tmp_path)
        m.update_component(_rec("ytdlp", "1.0", "sha1"))
        m.update_component(_rec("ytdlp", "2.0", "sha2"))
        m.save(tmp_path)

        again = ProvisionManifest.load(tmp_path)

        assert [r.version for r in again.get_history("ytdlp")] == ["1.0"]
        assert again.get_record("ytdlp").version == "2.0"

    def test_history_is_persisted_in_json(self, tmp_path):
        """이력이 실제 파일에 들어간다 — 구조를 눈으로 확인 가능하게."""
        m = ProvisionManifest.load(tmp_path)
        m.update_component(_rec("ytdlp", "1.0", "sha1"))
        m.update_component(_rec("ytdlp", "2.0", "sha2"))
        m.save(tmp_path)

        data = json.loads(
            (tmp_path / ProvisionManifest.MANIFEST_FILENAME).read_text(encoding="utf-8")
        )

        assert "ytdlp" in data.get("history", {})
        assert data["history"]["ytdlp"][0]["version"] == "1.0"

    def test_save_flushes_and_syncs_before_replace(self, tmp_path, monkeypatch):
        m = ProvisionManifest.load(tmp_path)
        m.update_component(_rec("ytdlp", "1.0"))
        fsync_calls = []
        original_fsync = os.fsync

        def record_fsync(fd):
            fsync_calls.append(fd)
            return original_fsync(fd)

        monkeypatch.setattr(os, "fsync", record_fsync)
        m.save(tmp_path)

        assert fsync_calls, "manifest 저장은 atomic replace 전에 fsync해야 한다"
        assert (tmp_path / ProvisionManifest.MANIFEST_FILENAME).exists()

    def test_channel_round_trip_defaults_stable(self, tmp_path):
        manifest = ProvisionManifest.load(tmp_path)
        manifest.update_component(_rec("ytdlp", "1.0"))
        manifest.save(tmp_path)

        loaded = ProvisionManifest.load(tmp_path)
        assert loaded.get_record("ytdlp").channel == "stable"

        loaded.update_component(_nightly_rec())
        loaded.save(tmp_path)
        assert ProvisionManifest.load(tmp_path).get_record("ytdlp").channel == "nightly"

    def test_missing_history_key_loads_empty(self, tmp_path):
        """구버전 manifest(히스토리 없음)도 빈 이력으로 열린다.

        스키마를 깨뜨리면 기존 사용자의 상태 파일을 못 읽는다. 이건
        반드시 성립해야 한다.
        """
        (tmp_path / ProvisionManifest.MANIFEST_FILENAME).write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "components": {"ytdlp": asdict(_rec("ytdlp", "1.0"))},
                }
            ),
            encoding="utf-8",
        )

        m = ProvisionManifest.load(tmp_path)

        assert m.get_record("ytdlp").version == "1.0"
        assert m.get_history("ytdlp") == []


class TestNoReaderYet:
    """이 파일은 저장만 한다 — 읽는 로직은 P3."""

    def test_no_rollback_api_exists(self, tmp_path):
        """롤백/복원 API가 아직 없다는 것을 고정한다.

        존재하지 않음을 테스트하는 게 이상해 보이지만, **없어야 할
        것이 생기는 것**을 막는다. P3에서 추가할 때는 이 테스트를
        함께 지운다.
        """
        m = ProvisionManifest.load(tmp_path)
        for forbidden in ("rollback", "restore", "revert", "downgrade"):
            assert not hasattr(m, forbidden), (
                f"ProvisionManifest.{forbidden}이 생겼다 — P3에서 테스트와 함께 추가할 것"
            )

    def test_get_history_returns_records_not_paths(self, tmp_path):
        """이력은 메타데이터다 — 파일 경로가 아니라 레코드다.

        [왜 이걸 고정하는가] 이 프로젝트에는 **복원할 파일이 없다**
        (의존성은 앱 상태 루트에만 있고 배포판에 동봉하지 않는다 —
        HANDOVER §4.2 v3.13.0). 그래서 이력에 경로를 넣으면 "되돌릴
        곳이 있다"는 **거짓말**을 데이터 구조로 남기게 된다. 지금은
        순수 메타데이터만 기록한다.
        """
        m = ProvisionManifest.load(tmp_path)
        m.update_component(_rec("ytdlp", "1.0"))
        m.update_component(_rec("ytdlp", "2.0"))

        rec = m.get_history("ytdlp")[0]

        assert isinstance(rec, ComponentRecord)
        assert rec.version == "1.0"
        # 경로 필드는 있되 "복원 위치"가 아니다 — install_path는
        # writable_base 기준 상대 경로일 뿐이고, 실제 파일이 그 자리에
        # 있다는 보장이 없다(교체 원자성 참조).
        assert rec.install_path == "bin/x"




@pytest.mark.skip(reason="Legacy dl_config.json dependency-state contract removed in v4.0.0")
class TestStateRootRoundTrip:
    """SSOT 경로(dl_config.json)에서도 이력이 살아남는다.

    [왜 별도 테스트가 필요한가]
    manifest는 **이중 기록**한다 — 파일(`provision_manifest.json`)과
    SSOT(`dl_config.json`의 deps 키). v3.12.7이 manifest 파일을 "구형"으로
    밀어냈으므로, 이력을 파일에만 쓰면 **읽을 곳이 없다.**

    [실측으로 잡은 함정]
    첫 구현은 파일에만 이력을 쓰고 SSOT에는 안 썼다. 그 상태에서
    상태 루트 경로로 로드하면 이력이 조용히 사라졌다.
    """

    def test_history_written_to_state_file(self, tmp_path, monkeypatch):
        from minint.foundation import config
        from minint.infra.provisioning import manifest as manifest_mod

        captured: dict = {}

        # 상태 루트를 고정해 사용자 환경(<앱 상태 루트>)을 건드리지 않는다
        monkeypatch.setattr(manifest_mod, "_is_state_root", lambda base: True)
        monkeypatch.setattr(config, "save_state_deps", lambda deps: captured.update(deps))
        monkeypatch.setattr(config, "load_state_deps", lambda: dict(captured))

        m = ProvisionManifest.load(tmp_path)
        m.update_component(_rec("ytdlp", "1.0", "sha1"))
        m.update_component(_rec("ytdlp", "2.0", "sha2"))
        m.save(tmp_path)

        assert "__history__" in captured, (
            "SSOT(dl_config.json)에 이력이 없다 — manifest 파일은 곧 지워진다"
        )
        assert captured["__history__"]["ytdlp"][0]["version"] == "1.0"

    def test_state_file_load_excludes_meta_key(self, tmp_path, monkeypatch):
        """`__history__`는 컴포넌트로 오인되지 않아야 한다.

        [실측으로 잡은 함정] 이걸 안 빠지면 `ComponentRecord(**{'name':..., ...})`가
        list 값을 받아 TypeError가 나고, load()가 조용히 fallback으로 떨어진다 —
        **사용자에게는 "상태 파일이 손상됐다"는 잘못된 진단**이 보인다.
        """
        from minint.foundation import config
        from minint.infra.provisioning import manifest as manifest_mod

        state = {
            "ytdlp": asdict(_rec("ytdlp", "2.0", "sha2")),
            "__history__": {"ytdlp": [asdict(_rec("ytdlp", "1.0", "sha1"))]},
        }
        monkeypatch.setattr(manifest_mod, "_is_state_root", lambda base: True)
        monkeypatch.setattr(config, "load_state_deps", lambda: dict(state))

        m = ProvisionManifest.load(tmp_path)

        assert set(m.components) == {"ytdlp"}, (
            f"메타 키가 컴포넌트로 들어갔다: {sorted(m.components)}"
        )
        assert [r.version for r in m.get_history("ytdlp")] == ["1.0"]

    def test_legacy_state_file_without_history_loads(self, tmp_path, monkeypatch):
        """구버전 SSOT(__history__ 없음)도 정상 로드된다."""
        from minint.foundation import config
        from minint.infra.provisioning import manifest as manifest_mod

        state = {"ytdlp": asdict(_rec("ytdlp", "2.0", "sha2"))}
        monkeypatch.setattr(manifest_mod, "_is_state_root", lambda base: True)
        monkeypatch.setattr(config, "load_state_deps", lambda: dict(state))

        m = ProvisionManifest.load(tmp_path)

        assert m.get_record("ytdlp").version == "2.0"
        assert m.get_history("ytdlp") == []
