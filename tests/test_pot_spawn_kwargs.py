"""POT 온디맨드 스폰 호출 규약 — `_spawn_existing` 인자 오분류 회귀 방지.

[실측] 다운로드 진입 시 `dispatch error: _spawn_existing() got an
unexpected keyword argument 'log_func'`로 POT 서버 기동이 즉사했다.
호출부(`youtube_vod`)가 callee 규약(`log_full_func`)과 어긋난 오타성
불일치다. 시그니처는 코드로 고정한다.
"""

import ast
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent


def test_no_log_func_kwarg_to_spawn_existing():
    """`_spawn_existing(log_func=…)` 호출 0건 — 규약은 `log_full_func`."""
    tree = ast.parse(
        (_REPO / "minint/pipeline/target_downloader/youtube_vod.py").read_text(
            encoding="utf-8"
        )
    )
    bad = [
        n.lineno
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and getattr(getattr(n.func, "value", None), "id", "") == ""
        and getattr(n.func, "attr", "") == "_spawn_existing"
        for kw in n.keywords
        if kw.arg == "log_func"
    ]
    # attr 호출(`_spawn_existing(...)`) 중 log_func 키워드 사용 금지.
    # (위 collect는 Name 직접 호출을 제외하므로 아래 직접 검사를 병행한다.)
    src = (_REPO / "minint/pipeline/target_downloader/youtube_vod.py").read_text(
        encoding="utf-8"
    )
    assert "_spawn_existing(log_func=" not in src, (
        f"잘못된 키워드 호출 잔존 (AST 후보 줄: {bad})"
    )


def test_ensure_pot_ready_survives_spawn_path(monkeypatch):
    """서버 미기동 + 빌드 존재 → 스폰 경로가 TypeError 없이 끝난다."""
    import minint.pipeline.target_downloader.youtube_vod as yv
    from minint.infra import po_client
    from minint.infra import pot_server_service as srv

    calls = {"ping": 0, "spawn_kw": None}

    def _ping():
        calls["ping"] += 1
        return calls["ping"] >= 2

    def _fake_spawn(**kw):
        # 실제 규약과 같은 시그니처 — 모르는 키워드는 TypeError로 터진다.
        def _real_shape(*, log_full_func=None):
            calls["spawn_kw"] = {"log_full_func": log_full_func}
            return object()

        return _real_shape(**kw)

    # youtube_vod는 함수 안에서 lazy import하므로 원천을 패치한다.
    monkeypatch.setattr(po_client, "server_ping", _ping)
    monkeypatch.setattr(srv, "built_server_js", lambda: "/tmp/x/main.js")
    monkeypatch.setattr(srv, "_spawn_existing", _fake_spawn)

    class _Ctx:
        _download_watchdog = None

    assert yv._ensure_pot_server_ready(_Ctx(), timeout=60.0) is True
    assert set(calls["spawn_kw"]) <= {"log_full_func"}, calls["spawn_kw"]
