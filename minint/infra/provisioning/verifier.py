"""Verifier — 다층 검증 (해시/실행 테스트/헬스체크)."""
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from minint.foundation.diagnostics.raw_log_handler import log_f12_cli
from minint.infra.os_platform import (
    bundled_lib_dirs,
    exe_suffix,
    is_macos,
    sanitized_spawn_env,
    spawn_kwargs,
    strip_macos_quarantine,
)
from minint.infra.provisioning.manifest import component_intact, missing_members
from minint.infra.provisioning.resolver import ComponentSpec, ComponentType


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
            if not os.access(binary_path, os.X_OK):
                binary_path.chmod(0o755)

            # macOS: quarantine 속성 제거
            if is_macos():
                strip_macos_quarantine(str(binary_path))
            
            # 실행 테스트 (바이너리 경로를 PATH 및 cwd에 주입하여 companion DLL 탐색 보장)
            env = os.environ.copy()
            bin_dir = str(binary_path.parent)
            env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
            # [Task 17 · 가드레일 §32 1차] bottle 동봉 lib/를 dyld fallback으로
            # 주입한다. 절대 Cellar 경로가 dangling인 기계에서 leaf 이름으로
            # 재탐색해 살아난다. lib/ 없으면 no-op(기존 동작 불변).
            lib_dirs = bundled_lib_dirs(binary_path)
            if lib_dirs:
                prior = env.get("DYLD_FALLBACK_LIBRARY_PATH", "")
                env["DYLD_FALLBACK_LIBRARY_PATH"] = os.pathsep.join(
                    lib_dirs + ([prior] if prior else [])
                )

            result = subprocess.run(
                [str(binary_path), *spec.verify_cmd[1:]],
                capture_output=True, text=True, timeout=15,
                cwd=bin_dir,
                env=sanitized_spawn_env(env),
                encoding="utf-8",
                errors="replace",
                check=False,  # PLW1510: returncode로 VerifyResult 판정
                **spawn_kwargs()
            )
            # [실실행만 기록 — 12:01 첫실행 실측] `$` 로그는 스폰한 주체가
            # 남긴다. 호출부(executor)가 verify_cmd 유무로 찍으면 스폰하지
            # 않은 whl/서버 검증까지 `$ <디렉터리> --version`처럼 거짓말한다.
            # 스폰 전 early return(binary 없음)은 기록 없다 — 안 돌렸으니까.
            cmd_str = f"{binary_path} {' '.join(spec.verify_cmd[1:])}"
            cmd_out = (result.stdout or result.stderr or "").strip()
            log_f12_cli(cmd_str, cmd_out, is_error=result.returncode != 0)
            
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
            log_f12_cli(
                f"{binary_path} {' '.join(spec.verify_cmd[1:])}",
                "verification timeout", is_error=True,
            )
            return VerifyResult(spec.name, False, error="verification timeout", installed_path=binary_path)
        except Exception as e:  # noqa: BLE001 — 검증 실행 예외(권한/경로)는 실패 VerifyResult로
            log_f12_cli(
                f"{binary_path} {' '.join(spec.verify_cmd[1:])}",
                str(e), is_error=True,
            )
            return VerifyResult(spec.name, False, error=str(e), installed_path=binary_path)

    @staticmethod
    def verify_python_pkg(spec: ComponentSpec, overlay_root: Path) -> VerifyResult:
        """Python 패키지 검증: whl 해제 확인 + 버전 확인.

        [F2] `overlay_root` 인자는 "설치 루트"다 (ytdlp 오버레이 한정 아님).
        조회명은 `dist_name`(비어 있으면 name), 코드 디렉터리는
        `top_package`(비어 있으면 배포명 유도) — 플러그인은 배포와 코드가 다르다.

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

            dist = (getattr(spec, "dist_name", "") or spec.name).replace("-", "_")
            top = (getattr(spec, "top_package", "") or dist)
            dist_info_pattern = str(Path(overlay_root) / f"{dist}-*.dist-info")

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
                if not (Path(overlay_root) / top).is_dir():
                    return VerifyResult(
                        spec.name, False,
                        error=f"dist-info present but package code missing: {top}",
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
        """스펙 타입에 따라 적절한 검증 메서드 디스패치.

        [무결성 게이트 — 실행과 배치를 하나의 계약으로]
        실행이 성공해도 패키지가 온전하지 않으면 실패다. 종전엔 실행
        파일 하나만 살아 있으면 통과해 `provision complete`를 출력했는데,
        판정(`component_intact`)은 같은 시점에 실패했다. 그 사이가
        어긋나면 heal이 성공을 보고하고 다음 판정에서 재수급한다.
        게이트는 **실제 실행한 경로**를 판정에 넘긴다 — 설치 디렉터리
        가 아니라 실행 파일이 배포물 루트를 찾는 기준이므로(manifest
        `_deploy_root`), 여기서 경로가 갈리면 판정이 어긋난다.

        [AD-8 — SERVER 타입은 게이트 제외] bgutil은 2단계다: 1단계(소스 전개)는
        ProvisioningManager, 2단계(npm ci + tsc → server/build/main.js)는
        prewarm의 POTProvisioner가 수행한다 (deps_architecture.md §3.3).
        1단계 완료 신호에 2단계 산출물을 요구하면 WARN이어야 할 상태가 FAIL로
        닫혀 prewarm에 도달하지 못한다 (실측 2026-10-06,
        deps_integrity_flow.md §11 S3, 가드레일 §3-44). 빌드 산출물 기준은
        L0 판정(component_intact)·스폰 전 검사에 남는다 — 여기가 아니다.
        """
        result = cls._verify_by_type(spec, install_path)
        if not result.success:
            return result

        if spec.type is ComponentType.SERVER:
            return result

        root = result.installed_path or install_path
        if not component_intact(spec.name, root):
            missing = missing_members(spec.name, root)
            detail = ", ".join(missing) if missing else "unknown"
            return VerifyResult(
                spec.name,
                False,
                error=f"integrity check failed (missing: {detail})",
                version=result.version,
                installed_path=result.installed_path,
            )
        return result

    @classmethod
    def _verify_by_type(cls, spec: ComponentSpec, install_path: Path) -> VerifyResult:
        if spec.type == ComponentType.PYTHON_PKG:
            return cls.verify_python_pkg(spec, install_path)

        elif spec.type == ComponentType.BINARY:
            # [지능형 리졸버] 단일 수식의 환상을 버리고 실측 다중 후보를 검증
            binary_path = install_path

            if install_path.is_dir():
                # [Task 4 E2E · 확장자 불문 후보] Windows 레이아웃(node.exe)을
                # posix에서 검증해도 찾는다. 순서는 플랫폼 기본이 먼저라
                # 실동작은 불변이다. 존재 자체가 사실이지 확장자가 아니다.
                target_names = tuple(dict.fromkeys(
                    (spec.name + exe_suffix(), spec.name, spec.name + ".exe")
                ))

                # 1. 우선순위 후보군 구성 (승격된 bin/ 우선, 루트 폴백, 상대경로 조합)
                candidates = (
                    [install_path / "bin" / n for n in target_names]
                    + [install_path / n for n in target_names]
                )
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
                    for n in target_names:
                        for p in install_path.rglob(n):
                            if p.is_file():
                                found = p
                                break
                        if found:
                            break

                binary_path = found if found else (install_path / "bin" / (spec.name + exe_suffix()))

            return cls.verify_binary(spec, binary_path)

        elif spec.type == ComponentType.SERVER:
            return cls.verify_bgutil(spec, install_path)
        else:
            return VerifyResult(spec.name, False, error=f"unknown component type: {spec.type}")