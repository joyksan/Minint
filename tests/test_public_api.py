"""공개 API 무결성 — `__all__`의 모든 이름은 실제 속성이어야 한다."""
import importlib

import pytest

MODULES = (
    "minint.infra.ytdlp",
    "minint.infra.ytdlp.inprocess",
)


@pytest.mark.parametrize("module_name", MODULES)
def test_all_names_resolve(module_name):
    module = importlib.import_module(module_name)
    missing = [name for name in module.__all__ if not hasattr(module, name)]
    assert missing == []
