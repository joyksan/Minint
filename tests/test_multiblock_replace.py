"""[P-1b] 피커 표 제자리 치환 — 행 수 변동 시 행 매핑(row_ids) 신선도.

표 컴포넌트는 여러 줄 msg 1건으로 적재된다. 진행 틱이 미니바를 갱신하며
행 수가 바뀔 때 (a) 주변 엔트리 보존, (b) 모델 행 수 동기, (c) 클릭
매핑이 stale해지지 않는지(row_ids 갱신)를 고정한다.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QTextEdit

from minint.ui.log_console import ConciseLogConsole
from minint.ui.log_row_view import ROW_ROLE


def test_replace_component_refreshes_row_ids(qapp):
    c = ConciseLogConsole(QTextEdit())
    c.append("head")
    c.append("row-1\nrow-2\nrow-3", component_id="tbl", verbatim=True,
             row_ids=["a", "b", "c"])
    c.append("tail")

    assert c.replace_component(
        "tbl", "new-1\nnew-2", row_ids=["x", "y"]) is True

    tbl = [e for e in c._buffer if e.get("component_id") == "tbl"]
    assert len(tbl) == 1
    assert tbl[0]["msg"] == "new-1\nnew-2"
    assert tbl[0]["row_ids"] == ["x", "y"], "row_ids stale — 클릭이 엉뚱한 행"

    # 주변 엔트리 보존 + 행 수 정합.
    assert c._buffer[0].get("msg") == "head"
    assert c._buffer[-1].get("msg") == "tail"
    assert c.store.model.rowCount() == sum(c._row_counts)

    # 모델 행에 새 매핑이 실렸는지 (구 3행 → 신 2행).
    model = c.store.model
    ids = [model.data(model.index(i, 0), ROW_ROLE).row_id
           for i in range(model.rowCount())]
    assert "x" in ids and "y" in ids and "c" not in ids
