"""수급 중 종료 확인 다이얼로그 — 공통 컴팩트 규격을 재사용한다."""
from minint.ui.dialogs.notice import ExitConfirmDialog


class DepsProvisioningDialog(ExitConfirmDialog):
    """수급 중 종료 확인 — 280×125, 중앙 정렬, 영문 (HANDOVER §4.1 준수)."""

    def __init__(self, parent=None, is_upgrading=False, is_pot_busy=False):
        parts = []
        if is_upgrading:
            parts.append("updating dependencies")
        if is_pot_busy:
            parts.append("preparing pot server")
        msg = " ".join(parts) if parts else "provisioning in progress"
        msg += ".\nstop and exit?"
        super().__init__(
            parent,
            message=msg,
            exit_label="Stop && Exit",
            cancel_label="Continue",
        )
