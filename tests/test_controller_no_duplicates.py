"""Task 1-1: MediaController 상태 머신 전이 및 수명주기 런타임 검증."""
from unittest.mock import Mock

from minint.control.controller import MediaController


def test_cancel_signal_reaches_download_worker_live_state(tmp_path):
    """취소 신호가 워커까지 전달돼야 ESC가 산다 (인자 구독 경로 고정).

    [왜 이 테스트가 필요한가] `canceled_changed`/`skip_changed`의 소비자는
    `.connect()`로 붙지 않고 DownloadWorker 생성자 **인자**로 넘어간다.
    그래서 `.connect()` grep으로는 "구독자 0"으로 오판되고, 통째로 지우면
    ESC가 즉시 무반응이 된다(과거 사고: property가 매번 새 dict를 만들어
    ctx가 옛 스냅샷을 들고 취소 플래그를 못 봄). 전달 경로를 한 곳에서 고정한다.
    """
    from minint.control.state import AppState

    ctrl = MediaController(Mock(), AppState())
    ctrl.begin_download()

    # spawn_worker는 반환값이 없다 — 워커는 ctrl.worker_dl로 접근한다.
    ctrl.spawn_worker(
        ["https://youtu.be/abcDEFghijk"],
        {"download_path": str(tmp_path)},
        "auto",
        "auto",
    )
    seen = ctrl.worker_dl.state
    ctrl.worker_dl.wait(2000)  # 실제 스레드 종료 — QThread 파괴 경고 방지

    ctrl.request_cancel()
    assert seen["canceled"] is True, "취소가 워커 라이브 dict에 닿지 않았다"

    ctrl.request_skip()
    assert seen["skip"] is True, "스킵이 워커 라이브 dict에 닿지 않았다"


def test_media_controller_lifecycle_state_transitions():
    """MediaController의 다운로드 및 취소/스킵 상태 머신 전이를 런타임에 검증."""
    view_mock = Mock()
    view_mock.extracted_data = {"info": "existing", "v_list": [1], "a_list": [2]}
    from minint.control.state import AppState

    ctrl = MediaController(view_mock, AppState())

    # 초기 상태
    assert ctrl.running is False
    assert ctrl.canceled is False
    assert ctrl.skip is False

    # 1. begin_download
    ctrl.begin_download()
    assert ctrl.running is True
    assert ctrl.canceled is False
    assert ctrl.skip is False

    # 2. request_cancel (running 상태일 때 canceled=True 전이 및 시그널 방출)
    canceled_spies = []
    ctrl.canceled_changed.connect(canceled_spies.append)
    ctrl.request_cancel()
    assert ctrl.canceled is True
    assert canceled_spies == [True]

    # 3. request_skip (running 상태일 때 skip=True 전이 및 시그널 방출)
    skip_spies = []
    ctrl.skip_changed.connect(skip_spies.append)
    ctrl.request_skip()
    assert ctrl.skip is True
    assert skip_spies == [True]

    # 4. on_download_finished (종료 및 상태 리셋)
    # [v4.0.0 Phase 3 / Task 3.1] View 직접 쓰기 제거로 extracted_data 초기화는
    # View가 DownloadFinished 이벤트 수신 시 수행한다. Controller는 내부 상태만 리셋.
    ctrl.on_download_finished(success_count=1, fail_count=0)
    assert ctrl.running is False
    assert ctrl.canceled is False
    assert ctrl.skip is False
    # view_mock.extracted_data는 Controller가 더 이상 건드리지 않음
