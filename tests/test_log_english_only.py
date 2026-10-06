"""발행 호출 인자의 문자열 리터럴에 한글 금지 — 영문 미니멀 규격 회귀 방지.

LOGGING_POLICY §5.2-5 (TUI 한글 금지) + integrity_notice 헤더 (사용자 대면 영문).
F12 전용 메시지(`log_f12_*`)도 자저 문자열은 영문이어야 한다 — 외부 원문
(CLI 출력·예외 텍스트·yt-dlp 메타)은 변수로 흘러들어 리터럴 스캔에 걸리지 않으므로 면제된다.
엠대시(—) 등 구두점은 기존 로그 문체이므로 대상이 아니다.
실측 근거: updater.py `기준표 불일치`, ytdlp/binary.py `판정 실패 — 미설치가 아님` 2건 수정.
"""

import ast
import pathlib
import re

_HANGUL = re.compile("[가-힣ㄱ-ㅎㅏ-ㅣ]")

EMIT_NAMES = {
    "raw", "log_f12_net", "log_f12_cli",
    "emit_event", "emit_dl", "emit_err", "emit_progress",
    "emit_component", "emit_error_standard", "emit_error_warn", "emit_warn",
}


def _func_name(call: ast.Call) -> str:
    f = call.func
    if isinstance(f, ast.Attribute):
        return f.attr
    return getattr(f, "id", "")


def korean_literals_in_emissions() -> list[str]:
    hits = []
    root = pathlib.Path(__file__).resolve().parent.parent / "minint"
    for path in sorted(root.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if _func_name(node) not in EMIT_NAMES:
                continue
            for arg in list(node.args) + [k.value for k in node.keywords]:
                for sub in ast.walk(arg):
                    if (
                        isinstance(sub, ast.Constant)
                        and isinstance(sub.value, str)
                        and _HANGUL.search(sub.value)
                    ):
                        hits.append(
                            f"{path.relative_to(root.parent)}:{sub.lineno}: "
                            f"{sub.value[:80]!r}"
                        )
    return hits


def test_emission_literals_have_no_korean():
    hits = korean_literals_in_emissions()
    assert not hits, "발행 호출에 한글 리터럴:\n" + "\n".join(hits)
