"""테마 SSOT — theme.py 밖 하드코드 색 금지 (R-92)."""
import re

_ROOTS = ("minint/ui", "minint/core", "minint/control", "minint/foundation")
_ALLOW_FILES = ("theme.py",)
_HEX_RE = re.compile(r'"#[0-9A-Fa-f]{6}"')


def _code_lines(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for i, ln in enumerate(f, 1):
            s = ln.strip()
            if not s or s.startswith(("#", '"""', "'''")):
                continue
            code = ln.split("#", 1)[0]
            out.append((i, code))
    return out


def test_no_hardcoded_hex_outside_theme():
    import os

    bad = []
    for root in _ROOTS:
        for dp, _, fns in os.walk(root):
            for fn in fns:
                if not fn.endswith(".py") or fn in _ALLOW_FILES:
                    continue
                p = os.path.join(dp, fn)
                for i, code in _code_lines(p):
                    for m in _HEX_RE.finditer(code):
                        bad.append(f"{p}:{i}: {m.group(0)}")
    assert not bad, "theme 상수 경유 바람:\n" + "\n".join(bad)
