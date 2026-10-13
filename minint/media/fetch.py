"""단일 이미지·갤러리 수신 (M5b 증명) — urllib + zipfile, yt-dlp 불필요.

이미지는 비디오 파이프(V/A 선택·병합·자막)를 타지 않는다: 바이트를 받아
그대로 두고, 갤러리는 zip 하나로 묶는다. 실패는 None (조용한 스킵 금지 —
호출부가 skip 사유로 말한다).
"""
import os
import urllib.request
import zipfile
from urllib.parse import urlparse

from minint.pipeline.target_downloader.naming import sanitize_path_part

_IMAGE_EXTS = ("jpg", "jpeg", "png", "webp", "gif")
_READ_CAP = 50 * 1024 * 1024  # 50MB — 비정상 거대 응답 차단


def _ext_for(url: str, default: str) -> str:
    stem = os.path.basename(str(urlparse(url or "").path or ""))
    ext = stem.rsplit(".", 1)[-1].strip().lower() if "." in stem else ""
    return ext if ext in _IMAGE_EXTS else default


def _fetch_bytes(url: str) -> bytes | None:
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read(_READ_CAP + 1) or b""
            # 상한 초과는 비정상 — 잘라 붙이지 않고 버린다.
            return data if len(data) <= _READ_CAP else None
    except Exception:  # noqa: BLE001 — 수신 실패는 None (호출부가 skip)
        return None


def download_image(url: str, dest_dir: str, name: str = "image") -> str | None:
    """단일 이미지 수신 — 저장 경로 반환, 실패 시 None."""
    data = _fetch_bytes(url)
    if not data:
        return None
    try:
        os.makedirs(dest_dir, exist_ok=True)
        path = os.path.join(
            dest_dir,
            f"{sanitize_path_part(name, 'image')}.{_ext_for(url, 'jpg')}")
        with open(path, "wb") as f:
            f.write(data)
        return path
    except OSError:
        return None


def download_gallery(urls, dest_dir: str, name: str = "gallery") -> str | None:
    """갤러리 zip — 받은 것만 묶는다. 0건이면 None."""
    items = []
    for i, url in enumerate(list(urls or [])):
        data = _fetch_bytes(url)
        if not data:
            continue
        stem = f"{sanitize_path_part(name, 'gallery')}-{i + 1:02d}"
        items.append((f"{stem}.{_ext_for(url, 'jpg')}", data))
    if not items:
        return None
    try:
        os.makedirs(dest_dir, exist_ok=True)
        path = os.path.join(
            dest_dir, f"{sanitize_path_part(name, 'gallery')}.zip")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            seen: set[str] = set()
            for arcname, data in items:
                base, dot, ext = arcname.rpartition(".")
                n = 1
                while arcname in seen:
                    n += 1
                    arcname = f"{base}-{n}.{ext}" if dot else f"{arcname}-{n}"
                seen.add(arcname)
                zf.writestr(arcname, data)
        return path
    except OSError:
        return None
