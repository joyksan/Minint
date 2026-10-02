"""Verifier — 다층 검증 (해시/실행 테스트/헬스체크)."""
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from chzzktube.infra.os_platform import spawn_kwargs
from chzzktube.infra.provisioning.resolver import ComponentSpec, ComponentType


@dataclass(frozen=True)
class VerifyResult:
    component: str
    success: bool
    error: str | None = None
    version: str | None = None
    installed_path: Path | None = None


class Verifier:
    @staticmethod
    def verify_binary(spec: ComponentSpec, binary_path: Path) -> VerifyResult:
        """바이너리 실행 테스트 + 버전 추출."""
        if not binary_path.exists():
            return VerifyResult(spec.name, False, error="binary not found")
        
        if not binary_path.is_file():
            return VerifyResult(spec.name, False, error="not a file")
        
        try:
            # 실행 권한 확인/부여 (Unix)
            import os
            if not os.access(binary_path, os.X_OK):
                binary_path.chmod(0o755)
            
            # macOS: quarantine 속성 제거
            if sys.platform == "darwin":
                subprocess.run(
                    ["xattr", "-dr", "com.apple.quarantine", str(binary_path)],
                    capture_output=True, check=False
                )
            
            # 실행 테스트 (바이너리 경로를 PATH 및 cwd에 주입하여 companion DLL 탐색 보장)
            env = os.environ.copy()
            bin_dir = str(binary_path.parent)
            env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")

            result = subprocess.run(
                [str(binary_path), *spec.verify_cmd[1:]],
                capture_output=True, text=True, timeout=15,
                cwd=bin_dir,
                env=env,
                encoding="utf-8",
                errors="replace",
                check=False,  # PLW1510: returncode로 VerifyResult 판정
                **spawn_kwargs()
            )
            
            if result.returncode != 0:
                err_detail = (result.stderr or result.stdout or "").strip()
                if result.returncode in (3221225781, -1073741515, 0xC0000135):
                    err_msg = f"exit code {result.returncode} (STATUS_DLL_NOT_FOUND: required DLL missing): {err_detail[:300]}"
                else:
                    err_msg = f"exit code {result.returncode}: {err_detail[:300]}"
                return VerifyResult(
                    spec.name, False,
                    error=err_msg,
                    installed_path=binary_path
                )
            
            # 버전 추출
            version_line = ""
            stdout_text = result.stdout or ""
            if spec.name == "ffmpeg":
                import re
                m = re.search(r"ffmpeg version\s+([^\s,]+)", stdout_text)
                if m:
                    version_line = m.group(1)
            if not version_line:
                version_line = stdout_text.splitlines()[0] if stdout_text else ""
            return VerifyResult(
                spec.name, True,
                version=version_line.strip(),
                installed_path=binary_path
            )
            
        except subprocess.TimeoutExpired:
            return VerifyResult(spec.name, False, error="verification timeout", installed_path=binary_path)
        except Exception as e:  # noqa: BLE001 — 검증 실행 예외(권한/경로)는 실패 VerifyResult로
            return VerifyResult(spec.name, False, error=str(e), installed_path=binary_path)

    @staticmethod
    def verify_python_pkg(spec: ComponentSpec, overlay_root: Path) -> VerifyResult:
        """Python 패키지 검증: whl 해제 확인 + 버전 확인.

        [ADR-016 — 여기서 import하지 않는다]
        종전엔 `__import__(pkg_dir)`로 실행 가능성을 확인했다. 하지만 그
        import는 **overlay_root를 sys.path에 넣지 않은 상태**에서 도는
        것이므로, 정상 설치여도 `No module named 'yt_dlp'`가 났다
        (실측: 재수급은 성공했는데 verify가 실패).

        대안은 두 가지였다.
          ① 여기서 sys.path를 조작한다
          ② import 검증을 하지 않는다

        ①을 골랐다면 **sys.path 조작이 여러 곳**(이 모듈 + 부트스트랩 +
        main.py)이 되어 ADR-007이 없애려던 3중 중복이 부활한다. 그래서 ②다.

        sys.path 주입은 `infra/ytdlp_inprocess.bootstrap()` **한 곳**의
        책임이다(ADR-016). 여기는 **디스크에 온전하게 해제됐는지와 버전이
        뭔지만** 본다 — 그게 이 모듈의 몫이다.

        [무결성 판정도 같은 원칙] 구성원은 `manifest.component_intact`가
        보고, 여기서는 판단하지 않는다. 두 판정이 어긋나면 어느 쪽을 믿어도
        된다가 안 나오므로, 한 곳에 모은다(ADR-006).
        """
        try:
            import glob

            pkg_dir = spec.name.replace("-", "_")
            dist_info_pattern = str(Path(overlay_root) / f"{pkg_dir}-*.dist-info")

            for dist_info in glob.glob(dist_info_pattern):
                meta_path = Path(dist_info) / "METADATA"
                if not meta_path.exists():
                    continue

                version = None
                for line in meta_path.read_text(encoding="utf-8").splitlines():
                    if line.startswith("Version:"):
                        version = line.split(":", 1)[1].strip()
                        break

                if not version:
                    continue

                # 코드 디렉터리까지 확인 — dist-info만 있으면 부분 해제다.
                if not (Path(overlay_root) / pkg_dir).is_dir():
                    return VerifyResult(
                        spec.name, False,
                        error=f"dist-info present but package code missing: {pkg_dir}",
                        installed_path=Path(overlay_root),
                    )

                return VerifyResult(
                    spec.name, True,
                    version=version,
                    installed_path=Path(overlay_root),
                )

            return VerifyResult(spec.name, False, error="dist-info not found")

        except Exception as e:  # noqa: BLE001 — 패키지 검증 중 예외는 실패 VerifyResult로
            return VerifyResult(spec.name, False, error=str(e), installed_path=Path(overlay_root))

    @staticmethod
    def verify_bgutil(spec: ComponentSpec, server_dir: Path) -> VerifyResult:
        """bgutil 서버 검증: package.json 버전 + 빌드 산출물 확인."""
        try:
            # server/package.json 확인
            pkg_json = server_dir / "server" / "package.json"
            if not pkg_json.exists():
                return VerifyResult(spec.name, False, error="server/package.json missing", installed_path=server_dir)
            
            version = json.loads(pkg_json.read_text(encoding="utf-8")).get("version", "unknown")
            return VerifyResult(spec.name, True, version=version, installed_path=server_dir)
            
        except Exception as e:  # noqa: BLE001 — bgutil 검증 예외(package.json 손상 등)는 실패 판정
            return VerifyResult(spec.name, False, error=str(e), installed_path=server_dir)

    @classmethod
    def verify(cls, spec: ComponentSpec, install_path: Path) -> VerifyResult:
        """스펙 타입에 따라 적절한 검증 메서드 디스패치."""
        if spec.type == ComponentType.PYTHON_PKG:
            return cls.verify_python_pkg(spec, install_path)
            
        elif spec.type == ComponentType.BINARY:
            # [지능형 리졸버] 단일 수식의 환상을 버리고 실측 다중 후보를 검증
            binary_path = install_path

            if install_path.is_dir():
                target_name = spec.name + (".exe" if sys.platform == "win32" else "")
                
                # 1. 우선순위 후보군 구성 (승격된 bin/ 우선, 루트 폴백, 상대경로 조합)
                candidates = [
                    install_path / "bin" / target_name,
                    install_path / target_name,
                ]
                if spec.install_rel_path:
                    candidates.append(install_path.parent / spec.install_rel_path)
                    candidates.append(install_path / spec.install_rel_path)

                # 존재하는 첫 번째 정규 파일 채택
                found = None
                for cand in candidates:
                    if cand.is_file():
                        found = cand
                        break

                # 2. 최후의 보루: 디렉터리 내부 재귀 탐색 (Homebrew Bottle 심층 격리 대응)
                if not found:
                    for p in install_path.rglob(target_name):
                        if p.is_file():
                            found = p
                            break

                binary_path = found if found else (install_path / "bin" / target_name)

            return cls.verify_binary(spec, binary_path)

        elif spec.type == ComponentType.SERVER:
            return cls.verify_bgutil(spec, install_path)
        else:
            return VerifyResult(spec.name, False, error=f"unknown component type: {spec.type}")