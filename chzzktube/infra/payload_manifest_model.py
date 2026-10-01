##### payload_manifest.py — 배포판 자가 증명 (v3.13.0)
"""배포판(빌드 산출물) 매니페스트 — 발행과 검증.

[무엇이 이 모듈의 대상인가]
**앱 본체(빌드 산출물)만**이다. 의존성(노드·ffmpeg·ytdlp·bgutil)은
대상이 아니다 — 그건 `infra/provisioning/manifest.py`(`ProvisionManifest`)
가 이미 관리한다. 두 manifest를 헷갈리지 말 것:

  ProvisionManifest  — 의존성 SSOT. `~/.chzzktube/dl_config.json`의 deps 키.
  PayloadManifest    — 앱 본본 SSOT. 배포판 안(`payload.manifest.json`).

[왜 앱 본체가 대상이 되는가 — 실측]
의존성은 네트워크에서만 되살릴 수 있어 이력에 아무리 메타데이터를
남겨도 **파일이 없다.** 반면 앱 본체(ChzzkTube.exe·PYZ-00.pyz·
base_library.zip)는 이 프로젝트가 만든 산출물이라 배포판에 존재한다.
그래서 "손상됐는가"를 **판정**할 수 있다. 지금은 없다 — 자기가 다쳤는지
를 아는 방법이 전혀 없다.

[이 모듈이 하지 않는 것 — 거짓말 방지]
이 모듈은 **복구하지 않는다.** exe를 앱이 자기 자신에게 내려받는 것은
순환이고, 배포 채널·서명 검증 없이는 안전하지 않다. 매니페스트는
**진단 + 안전장치**다. 복구는 사용자가 배포판을 다시 받는 것이다.
(테스트 `test_module_offers_no_self_healing`이 이 경계를 지킨다.)

[2단계 검증]
    1단계: 크기 비교(stat)만 — 0.03ms
    2단계: 크기가 다르거나 **해시가 필요한 경우에만** SHA-256

왜 2단계인가 — 실측(16파일 38.8MB):
    1단계만         0.03ms   ← 정상 기동 경로는 이것만 쓴다
    전수 해시     56.3ms   ← import 596ms 대비 9%

더 중요한 이유: **크기가 같은 비트 변조는 1단계에서 못 잡는다.** stat만
보는 검증은 이를 정상으로 통과시킨다. 그래서 2단계가 필요하다.
다만 2단계를 "항상 전수 해시"로 읽으면 정상 경로가 9% 느려지므로,
**의심될 때만** 돌린다.

[예외 계약]
검증은 절대 예외를 던지지 않는다. 부팅 경로에서 검증기가 앱보다 더
신뢰받는 구조가 되면 안 되므로, 매니페스트가 없거나 손상됐으면
"미검증"으로 수렴한다.
"""
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

MANIFEST_FILENAME = "payload.manifest.json"
SCHEMA_VERSION = 1
_CHUNK = 1 << 20  # 1MB

# 2단계(무조건 해시) 대상 — 네이티브 바이너리와 파이썬 진입 아카이브.
#
# [왜 이 파일들만 무조건 해시하는가 — 실측]
# 크기 비교만으로는 **비트 변조를 못 잡는다.** 크기가 그대로인데 내용이
# 바뀌면 stat은 통과시킨다. 그러면 "검증했다"고 말하면서 실제로는
# 가장 위험한 손상을 놓친 셈이다.
#
# 대상을 네이티브로 한정한 이유 — 실측(build/ChzzkTube, 16파일 38.8MB):
#     exe + PYZ + base_library.zip  3개 20.8MB   19.3ms
#     38.8MB 전수                              56.3ms
# import 596ms 대비 각각 3.2% / 9.4%. 실행이 실제로 깨질 수 있는
# 파일만 해시하면 **비용이 3분의 1로 줄고 효과는 동일**하다.
#
# [절충을 정직하게 밝힌다] 데이터 파일(폰트·아이콘·문서)의 동일 크기
# 변조는 **잡지 않는다.** 전수 해시는 9%를 쓰고 아무것도 더 하지 않기
# 때문이다. 테스트 `test_data_file_same_size_corruption_is_deferred`가
# 이 구분을 고정한다 — "전부 검증한다"고 말하면 거짓말이고, 모르게
# 하면 사고다.
_CRITICAL_SUFFIXES = frozenset(
    {
        ".exe",     # Windows 실행 파일
        ".dll",     # Windows 네이티브 확장
        ".so",      # Linux 공유 객체
        ".dylib",   # macOS 동적 라이브러리
        ".node",    # Node 네이티브 애드온
        ".pyz",     # PyInstaller 파이썬 진입 아카이브
        ".zip",     # base_library.zip — 표준 라이브러리 묶음
    }
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_path(root) -> Path:
    """배포판 루트에서 매니페스트 경로."""
    return Path(root) / MANIFEST_FILENAME


def build_manifest(root, app_version: str) -> dict:
    """배포판 트리를 훑어 매니페스트를 만든다 (빌드 시 호출).

    [매니페스트 자체는 제외] 자체 해시를 넣으면 발행 시점과 로드 시점의
    내용이 달라져 자기 자신을 검증하는 순환이 생긴다.
    """
    root = Path(root)
    files = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if rel.as_posix() == MANIFEST_FILENAME:
            continue
        files[rel.as_posix()] = {
            "size": p.stat().st_size,
            "sha256": _sha256(p),
        }
    return {
        "schema": SCHEMA_VERSION,
        "app_version": app_version,
        "files": files,
    }


def save_manifest(manifest: dict, path) -> Path:
    """매니페스트를 UTF-8 JSON으로 원자 기록."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    tmp.replace(path)
    return path


def load_manifest(path) -> dict | None:
    """매니페스트를 읽는다 — 없거나 손상됐으면 None.

    [왜 예외가 아니라 None인가] 부팅 경로다. 매니페스트가 깨졌다고
    앱까지 부팅 실패하면 안 된다. None은 "검증하지 않았다"를 뜻하며
    `verify_manifest`가 그것을 `unverified`로 표현한다.
    """
    try:
        p = Path(path)
        if not p.exists():
            return None
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or "files" not in data:
        return None
    return data



@dataclass
class VerifyReport:
    """검증 결과 — 4상태를 구분한다.

    [왜 상태를 나누는가]
    전부 `ok: bool`로 접으면 다음이 구분되지 않는다:
      - 검증했고 정상  /  검증하지 않았음(매니페스트 없음)
      - 손상          /  매니페스트에 없는 파일이 추가됨
    "검증 시스템이 있어도 아무것도 하지 않았다"를 "전부 정상"이라고
    보고하면 무결성 기능의 존재 이유가 사라진다. 그래서 4상태를 둔다.
    """

    ok: bool = True
    unverified: bool = False   # 매니페스트가 없어 검증하지 않음
    missing: list = field(default_factory=list)       # 없음(삭제됨)
    hash_mismatch: list = field(default_factory=list)  # 내용 다름
    unlisted: list = field(default_factory=list)       # 매니페스트에 없음
    hashed: int = 0           # 2단계(해시)를 실제로 돌린 파일 수 — 비용 지표

    def summary(self) -> str:
        """사람이 읽는 1줄 — F12와 복구 안내에 쓴다."""
        if self.unverified:
            return "unverified (no manifest)"
        if self.ok:
            return "ok" if not self.unlisted else f"ok (+{len(self.unlisted)} unlisted)"
        parts = []
        if self.missing:
            parts.append(f"{len(self.missing)} missing")
        if self.hash_mismatch:
            parts.append(f"{len(self.hash_mismatch)} corrupted")
        return ", ".join(parts)


def verify_manifest(manifest, root) -> VerifyReport:
    """배포판을 매니페스트와 대조한다 — 2단계(stat → 필요 시 해시).

    [2단계가 필요한 이유 — 실측]
    크기가 같은 비트 변조는 stat으로 못 잡는다. 반대로 **정상 경로에서
    전수 해시를 돌리면 56ms** (import 596ms의 9%)를 쓰고 아무것도 못
    얻는다. 그래서 1단계로 전원을 보고, **크기가 다른 파일만** 해시로
    확정한다. 이것이 2단계 필터링의 실제 이득이다.

    [왜 1단계도 놓치지 않는가]
    1단계는 0.03ms — 비용이 사실상 없다. 그러니 크기 비교는 항상 한다.

    예외는 던지지 않는다. 매니페스트 결함으로 부팅이 막히면 안 된다.
    """
    if not manifest:
        return VerifyReport(unverified=True)

    root = Path(root)
    expected = manifest.get("files") or {}
    report = VerifyReport()

    for rel, meta in expected.items():
        p = root / rel
        try:
            actual_size = p.stat().st_size
        except OSError:
            report.missing.append(rel)
            continue

        # 2단계 대상 판정: ① 크기가 다르면 무조건 의심 ② 네이티브는 항상
        #   해시(동일 크기 비트 변조는 stat으로 못 잡는다)
        size_differs = actual_size != meta.get("size")
        is_critical = Path(rel).suffix.lower() in _CRITICAL_SUFFIXES
        if not size_differs and not is_critical:
            continue  # 1단계 통과 — 해시 불필요

        report.hashed += 1
        try:
            if _sha256(p) != meta.get("sha256"):
                report.hash_mismatch.append(rel)
            elif size_differs:
                # 크기만 다르고 해시는 같으면 — 매니페스트가 낡았다.
                # 손상으로 단정하지 않는다(정직성).
                report.unlisted.append(rel)
        except OSError:
            report.missing.append(rel)

    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel in expected or rel == MANIFEST_FILENAME:
            continue
        report.unlisted.append(rel)

    report.ok = not report.missing and not report.hash_mismatch
    return report


def verify_deployment(root=None) -> VerifyReport:
    """실행 중인 배포판을 검증한다 — 부팅 경로 진입점.

    dev(`is_portable()` False)이면 매니페스트가 없으므로 자동으로
    `unverified`가 된다. 별도 분기를 두지 않아도 정확한데, 그렇게
    하는 이유는 "개발 중 매 기동이 경고로 가득 차는 것"을 막기
    위해서다 — 없음은 손상이 아니라 미검증이다.
    """
    from chzzktube.infra.paths_util import bundle_root, is_portable

    if not is_portable():
        return VerifyReport(unverified=True)
    target = root or bundle_root() or _exe_sibling()
    return verify_manifest(load_manifest(manifest_path(target)), target)


def _exe_sibling() -> str:
    """onedir에서 exe 옆 — `_MEIPASS`가 없을 때의 대안."""
    import sys

    return str(Path(sys.executable).resolve().parent)
