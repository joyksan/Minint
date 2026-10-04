"""Deterministic POT source/build readiness and provisioning facade."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


class POTProvisioner:
    """Own POT build freshness; delegate process execution to the service layer."""

    FINGERPRINT_FILENAME = ".build-fingerprint.json"

    def __init__(self, server_dir: Path):
        self.server_dir = Path(server_dir)
        self.fingerprint_path = self.server_dir / self.FINGERPRINT_FILENAME

    def fingerprint(self) -> dict[str, Any]:
        files = []
        if self.server_dir.exists():
            for path in sorted(self.server_dir.rglob("*")):
                if (
                    not path.is_file()
                    or path.name == self.FINGERPRINT_FILENAME
                    or "node_modules" in path.parts
                    or "build" in path.parts
                    or "dist" in path.parts
                ):
                    continue
                stat = path.stat()
                files.append(
                    {
                        "path": path.relative_to(self.server_dir).as_posix(),
                        "size": stat.st_size,
                        "mtime_ns": stat.st_mtime_ns,
                    }
                )
        payload = {
            "files": files,
            "node_modules_present": (self.server_dir / "node_modules").is_dir(),
        }
        encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
        return {
            **payload,
            "digest": hashlib.sha256(encoded).hexdigest(),
        }

    def needs_build(self, build_path: Path | None = None) -> bool:
        build_path = build_path or self.server_dir / "build" / "main.js"
        if not build_path.is_file() or build_path.stat().st_size == 0:
            return True
        if not (self.server_dir / "package.json").is_file():
            return True
        if not (self.server_dir / "package-lock.json").is_file():
            return True
        try:
            recorded = json.loads(self.fingerprint_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return True
        return recorded != self.fingerprint()

    def record_success(self) -> None:
        self.server_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self.fingerprint_path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(self.fingerprint(), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        with tmp_path.open("r+", encoding="utf-8") as handle:
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, self.fingerprint_path)

    def ensure(self, log, log_full, want_ver, tick_func=None, proc_registry=None):
        from minint.infra.pot_server_service import ensure_node_server

        rebuild = self.needs_build()
        result = ensure_node_server(
            log,
            log_full,
            want_ver,
            rebuild=rebuild,
            tick_func=tick_func,
            proc_registry=proc_registry,
        )
        if result.success:
            self.record_success()
        return result
