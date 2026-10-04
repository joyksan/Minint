from minint.infra.provisioning.executor import ProvisionResult
from minint.infra.provisioning.models import ComponentUpdateResult


def test_component_update_result_preserves_structured_action():
    result = ComponentUpdateResult.from_provision(
        ProvisionResult("node", True, action="update")
    )

    assert result.changed is True
    assert result.action == "update"


def test_component_update_result_does_not_parse_log_text():
    result = ComponentUpdateResult.from_provision(
        ProvisionResult("node", True, action="noop", error="downloading in prior log")
    )

    assert result.changed is False
