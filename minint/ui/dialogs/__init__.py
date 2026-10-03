"""minint.ui.dialogs 서브패키지 파사드 (Facade).

기존 minint.ui.dialogs 단일 모듈의 모든 공개 심볼을 100% 하위 호환으로 re-export합니다.
"""

from minint.ui.dialogs.cookie import CookieSelectDialog, CookieViewerDialog
from minint.ui.dialogs.countdown import ActionCountdownDialog
from minint.ui.dialogs.custom_combo import (
    CONTAINER_OPTIONS,
    CustomComboBox,
    _FixedWidthComboView,
    _TuiComboDelegate,
)
from minint.ui.dialogs.deps_provisioning import DepsProvisioningDialog
from minint.ui.dialogs.notice import (
    ExitConfirmDialog,
    TuiNoticeDialog,
    show_info_message,
)
from minint.ui.dialogs.settings import SettingsDialog
from minint.ui.dialogs.verbose_log import VerboseLogWindow

__all__ = [
    "CONTAINER_OPTIONS",
    "ActionCountdownDialog",
    "CookieSelectDialog",
    "CookieViewerDialog",
    "CustomComboBox",
    "DepsProvisioningDialog",
    "ExitConfirmDialog",
    "SettingsDialog",
    "TuiNoticeDialog",
    "VerboseLogWindow",
    "_FixedWidthComboView",
    "_TuiComboDelegate",
    "show_info_message",
]
