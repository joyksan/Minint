"""Provision Manifest — 단일 진실 공급원 (JSON).

writable_base()/provision_manifest.json에 저장.
모든 구성요소의 버전/출처/경로/검증시점 영구 기록.
"""
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


def _is_state_root(base_dir: Path) -> bool:
    """base_dir가 앱 상태 루트(설정·로그·의존성이 모인 곳)인가.

    [격리 계약] 테스트는 tmp_path를 base_dir로 넘긴다. 이 경우 False를 반환해
    사용자 설정 파일(dl_config.json)을 건드리지 않는다 — 테스트가 사용자
    환경(예: ~/.chzzktube)을 오염시키면 안 된다.
    """
    from chzzktube.core import config

    try:
        return Path(base_dir) == Path(config.writable_base())
    except (TypeError, ValueError, OSError):
        return False



@dataclass(frozen=True)
class ComponentRecord:
    name: str
    version: str
    source: str              # "pypi", "github", "nodejs.org", etc.
    mirror: str              # 실제 사용된 미러
    install_path: str        # writable_base 기준 상대 경로
    verified_at: float       # unix timestamp
    verify_version: str      # 검증 시 추출된 버전 문자열
    sha256: str = ""         # 다운로드 파일 해시


@dataclass
class ProvisionManifest:
    schema_version: int = 1
    components: dict[str, ComponentRecord] = field(default_factory=dict)
    last_check: float = 0
    last_full_update: float = 0

    MANIFEST_FILENAME = "provision_manifest.json"

    @classmethod
    def load(cls, base_dir: Path) -> "ProvisionManifest":
        """의존성 레지스트리를 읽는다.

        [SSOT — v3.12.7] 앱 상태 루트면 설정 파일(dl_config.json)의 `deps` 키를
        읽는다. 이것이 단일 진실이다. provision_manifest.json은 구(舊) 형식으로
        남겨두되, 설정에 deps가 없을 때만 fallback으로 읽는다 (구버전 상태 호환).

        테스트처럼 base_dir가 임시 디렉터리면 설정 파일이 없으므로 자연히
        manifest 파일 경로로 떨어진다 — 격리가 유지된다.
        """
        from chzzktube.core import config

        state_deps = {}
        if _is_state_root(base_dir):
            state_deps = config.load_state_deps()
        if state_deps:
            try:
                comps = {
                    k: ComponentRecord(**v) for k, v in state_deps.items()
                }
                return cls(schema_version=1, components=comps)
            except Exception as e:  # noqa: BLE001 — 손상 시 manifest fallback
                from chzzktube.core import raw_log
                raw_log.raw(
                    "DEPS", f"state deps read error: {type(e).__name__}: {e}",
                    is_error=True, to_tui=False,
                )

        path = base_dir / cls.MANIFEST_FILENAME
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                comps = {
                    k: ComponentRecord(**v) for k, v in data.get("components", {}).items()
                }
                return cls(
                    schema_version=data.get("schema_version", 1),
                    components=comps,
                    last_check=data.get("last_check", 0),
                    last_full_update=data.get("last_full_update", 0),
                )
            except Exception as e:  # noqa: BLE001 — 매니페스트 손상 시 raw 버스 로깅 후 기본값
                from chzzktube.core import raw_log
                raw_log.raw("DEPS", f"manifest load error: {type(e).__name__}: {e}", is_error=True, to_tui=False)
        return cls()

    def save(self, base_dir: Path) -> None:
        """수급 결과를 원자적 기록.

        [이중 기록 — v3.12.7] 앱 상태 루트면 manifest 파일에 쓰고 **동시에**
        설정 파일 deps 키에도 반영한다. manifest를 곧 지울 계획이므로
        지금 쓰고 있는 쪽이 즉시 손상되지 않게 이중 기록한다.
        base_dir가 임시 디렉터리(테스트)이면 manifest 파일에만 쓴다 —
        사용자 설정 파일이 테스트에 오염되지 않는다.
        """
        path = base_dir / self.MANIFEST_FILENAME
        data = {
            "schema_version": self.schema_version,
            "components": {k: asdict(v) for k, v in self.components.items()},
            "last_check": self.last_check,
            "last_full_update": self.last_full_update,
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

        if _is_state_root(base_dir):
            from chzzktube.core import config
            try:
                config.save_state_deps(
                    {k: asdict(v) for k, v in self.components.items()}
                )
            except OSError:
                pass  # best-effort — 수급 자체를 막지 않는다


    def is_stale(self, name: str, latest_version: str, base_dir: Path | None = None) -> bool:
        """manifest 버전 vs 최신 버전 비교 및 디스크 실존 확인."""
        from chzzktube.infra.updater import is_version_equal

        rec = self.components.get(name)
        if not rec:
            return True
        if not is_version_equal(rec.version, latest_version):
            return True
        if base_dir is not None and rec.install_path:
            full_path = base_dir / rec.install_path
            if not full_path.exists():
                return True
        return False

    def get_record(self, name: str) -> ComponentRecord | None:
        return self.components.get(name)

    def update_component(self, record: ComponentRecord) -> None:
        self.components[record.name] = record

    def remove_component(self, name: str) -> None:
        self.components.pop(name, None)