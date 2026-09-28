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


def _same_version(a: ComponentRecord, b: ComponentRecord) -> bool:
    """두 레코드가 같은 버전을 가리키는가 — 표기 차이(`v` 접두·leading zero)는 무력.

    `is_version_equal`을 재사용한다. manifest는 inf라 updater를 참조해도
    순환이 없다(실측: updater는 manifest를 import하지 않는다).
    """
    from chzzktube.infra.updater import is_version_equal

    return is_version_equal(a.version, b.version)


# 디렉터리 컴포넌트의 "실제로 쓸 수 있는가"를 판정하는 최소 신호.
# [v3.13.0 P3-3] **재수급에 필요한 최소 파일**만 본다. 전체 해시·실행
# 검증은 Verifier가 수급 직후에 한다 — 여기서는 "다운로드가 필요한가"만
# 답하면 된다.
#
# [왜 목록이 아니라 함수인가] 컴포넌트마다 필요한 파일이 다르다:
#   node    → bin/node **+ npm** (npm 없이는 POT 빌드가 못 돈다)
#   ffmpeg  → bin/ffmpeg **+ bin/ffprobe** (둘 다 있어야 병합 가능)
#   bgutil  → server/build/main.js (빌드 산출물)
# 그리고 npm·ffprobe처럼 **같은 배포물의 서브트리**라 부분 삭제가 현실적이다.
_RUNTIME_INTACT = {
    "node": ("bin/node", "lib/node_modules/npm/package.json"),
    "ffmpeg": ("bin/ffmpeg", "bin/ffprobe"),
    "bgutil-ytdlp-pot-provider": ("server/build/main.js",),
    "bgutil": ("server/build/main.js",),
}


def _runtime_intact(name: str, root: Path) -> bool:
    """디렉터리 컴포넌트가 실제로 쓸 수 있는 상태인가.

    [실측 근거 — 2026-09-29]
    `rm ~/.chzzktube/node/bin/node` 후 앱을 띄우면:
        resolved node: v22.23.3      (조회는 성공)
        queue download: ffmpeg       (ffmpeg만 큐에 들어감)
    node는 45초간 복구되지 않았다. 원인은 `is_stale()`가 `node/`의
    **존재만** 보고 "최신"으로 통과했기 때문이다.

    Returns:
        bool: 판정 대상이 아니면 True(모르는 것은 낙관하지 않되
        오판하지 않는다), 판정 대상이면 필수 파일이 모두 있는가.
    """
    required = _RUNTIME_INTACT.get(name)
    if not required:
        return True  # 판정 기준이 없는 컴포넌트 — 존재만으로 통과
    return all((root / rel).exists() for rel in required)


@dataclass
class ProvisionManifest:
    schema_version: int = 1
    components: dict[str, ComponentRecord] = field(default_factory=dict)
    # [v3.13.0] 컴포넌트별 과거 레코드 — 롤백 메타데이터.
    # 구조: {컴포넌트명: [ComponentRecord, ...]} (최근 것이 앞).
    # 이 dict는 "어느 버전이었는가"만 남긴다. **되돌릴 파일은 없다** —
    # 의존성은 writable_base에만 있고 배포판에 동봉하지 않으므로
    # (HANDOVER §4.2) 경로를 기록하면 "되돌릴 곳이 있다"는 거짓말을
    # 데이터 구조로 남기게 된다.
    history: dict[str, list[ComponentRecord]] = field(default_factory=dict)
    last_check: float = 0
    last_full_update: float = 0

    MANIFEST_FILENAME = "provision_manifest.json"
    # 이력 상한 — 무한 증식하면 manifest가 앱 상태 파일을 먹는다.
    # 새 수급이 잦은 컴포넌트(ffmpeg/node)는 한 달에 수십 회 바뀐다.
    HISTORY_LIMIT = 10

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
                # [v3.13.0] `__history__`는 상태 파일 안의 메타 키다. 이걸
                # 먼저 꺼내야 한다 — 안 하면 `ComponentRecord(**v)`가
                # list 값을 받아 **손상된 것으로 오인해 fallback으로 떨어진다.**
                raw_hist = state_deps.get("__history__") or {}
                comps = {
                    k: ComponentRecord(**v)
                    for k, v in state_deps.items()
                    if k != "__history__"
                }
                history = {
                    k: [ComponentRecord(**r) for r in v]
                    for k, v in raw_hist.items()
                }
                return cls(schema_version=1, components=comps, history=history)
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
                    history={
                        k: [ComponentRecord(**r) for r in v]
                        for k, v in (data.get("history") or {}).items()
                    },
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
            # [v3.13.0] 이력 직렬화 — 비어 있으면 키 자체를 생략해
            # 구버전과 같은 형태를 유지한다(불필요한 노이즈 방지).
            **(
                {"history": {k: [asdict(r) for r in v] for k, v in self.history.items() if v}}
                if any(self.history.values())
                else {}
            ),
            "last_check": self.last_check,
            "last_full_update": self.last_full_update,
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

        if _is_state_root(base_dir):
            from chzzktube.core import config
            try:
                payload = {k: asdict(v) for k, v in self.components.items()}
                # [v3.13.0] 이력을 SSOT(dl_config.json)에도 쓴다. 안 쓰면
                # manifest를 곧 지운다는 기존 계획 때문에 **이력이 사라진다** —
                # v3.12.7이 manifest 파일을 "구형"으로 밀어낸 상태라 이중 기록이
                # 아니면 읽을 곳이 없다. 빈 이력이면 키를 생략해 구버전과
                # 같은 형태를 유지한다.
                if any(self.history.values()):
                    payload["__history__"] = {
                        k: [asdict(r) for r in v]
                        for k, v in self.history.items()
                        if v
                    }
                config.save_state_deps(payload)
            except OSError:
                pass  # best-effort — 수급 자체를 막지 않는다


    def is_stale(self, name: str, latest_version: str, base_dir: Path | None = None) -> bool:
        """manifest 버전 vs 최신 버전 비교 및 **실제 사용 가능 여부** 확인.

        [v3.13.0 P3-3] 종전엔 `base_dir / install_path`의 **존재**만
        봤다. 그런데 node·ffmpeg·bgutil의 `install_path`는 **디렉터리**
        ("node", "ffmpeg", "bgutil-ytdlp-pot-provider")이므로, 바이너리
        하나만 사라져도 디렉터리는 남아 "최신"으로 통과했다.

        실측 재현 (2026-09-29, 실제 앱 기동):
            $ rm ~/.chzzktube/node/bin/node
            02:32:52  resolved node: v22.23.3        ← 조회 성공
            02:32:53  queue download: ffmpeg         ← ffmpeg만 큐에 들어감
                      ★ node의 queue download 줄이 없음
            45초 동안 node가 복구되지 않았다.
        같은 3분 안에 112MB를 받아야 했다.

        [왜 P1에서 고치지 않았나] v3.13.0이 `_resolve_component(intact=…)`로
        node/npm 부분 손상을 잡았으나 **yt-dlp 경로에만** 넣었다.
        같은 버그가 판정하는 **다른 함수(is_stale)**에 그대로 남아 있었다.
        한 줄을 고쳤다고 판정이 고쳐진 줄 알았다 — 이 테스트가 그걸 잡는다.
        """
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
            # 디렉터리 컴포넌트는 **내부 실체**까지 본다 — 존재만으론
            # 아무것도 증명되지 않는다(위 실측).
            if full_path.is_dir() and not _runtime_intact(name, full_path):
                return True
        return False

    def get_record(self, name: str) -> ComponentRecord | None:
        return self.components.get(name)

    def get_history(self, name: str) -> list[ComponentRecord]:
        """컴포넌트의 과거 레코드 (최근 것이 앞, 빈 리스트면 없음).

        [v3.13.0] **쓰기 전용 장부의 읽기 accessor다.** 실제로 소비하는
        로직(롤백·downgrade 감지)은 P3에서 추가한다 — 이 프로젝트에는
        **되돌릴 파일이 없다**(의존성은 `~/.chzzktube`에만 있고 배포판에
        동봉하지 않는다). 지금 이 accessor는 상태 파일이 손상됐을 때
        무엇이 깔려 있었는지 확인하는 진단 용도에 한정된다.
        """
        return list(self.history.get(name, []))

    def update_component(self, record: ComponentRecord) -> None:
        """현재 레코드를 갱신하고 **이전 레코드를 이력으로 밀어 넣는다**.

        [v3.13.0] 종전엔 그냥 덮어써서 이전 버전의 흔적이 0이었다.
        롤백의 전제조건이 "어느 버전이었는가"이므로 그것만 남긴다.

        [같은 버전은 이력에 안 넣는 이유] 커밋터는 수급 결과가 나올 때마다
        기록하므로 버전이 같을 때(재시도·idempotent 재실행) 같은 항목이
        반복된다. 무한 증식하면 manifest가 앱 상태 파일을 먹는다.
        """
        previous = self.components.get(record.name)
        if previous is not None and not _same_version(previous, record):
            entries = self.history.setdefault(record.name, [])
            entries.insert(0, previous)
            del entries[self.HISTORY_LIMIT:]
        self.components[record.name] = record

    def remove_component(self, name: str) -> None:
        self.components.pop(name, None)