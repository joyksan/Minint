"""게이지 규격 단일화 — 어느 컴포넌트든 같은 순서여야 한다.

[실측으로 발견된 분열 — 2026-09-29, 실제 앱 캡처]
    [02:41:56] DEPS FETCH NODE ━━━━━━━━━━━━━━━━ 100% · 43.2 MB/s · 47.6/47.6 MB
    [02:41:55] DEPS RUN   BGUT 100% · 1.9 KB/s ━━━━━━━━━━━━━━━━ · downloading
같은 DEPS stage인데 **NODE과 BGUT의 게이지 순서가 정반대**였다. 사용자가
"이게 왜 다른지" 물어指出 became the finding.

[근본 — 규격이 두 개가 된 구조]
    executor._fmt_progress   GAUGE → PCT → SPEED → NM → MSG  (신규, 09-27)
    log_emitter.format_log_line  PCT → SPEED → GAUGE → MSG   (구형)
문제는 복제만이 아니다. **executor가 게이지를 문자열로 만들어 `msg`에
박아넣고** pct/speed/bar_frac 필드를 LogEvent에 싣지 않는다. 그래서
`log_emitter`의 게이지 조립이 개입하지 않고, 렌더러가 규격을 한 곳에서
만드는 성질이 깨진다.

[어느 쪽이 정답인가 — 실측]
최초 실행이 최신 의도다. 근거:
  - executor 경로: 2026-09-27 "implement full State 1 provisioning" 커밋
  - 최초 실행은 `UpdateWorker(upgrade=True)` → `ProvisioningManager`
    → `executor.provision`을 돈다 = executor 경로가 **사용자 첫인상**이다
  - "Sleek Dash & **Head**" 명명 자체가 바가 앞에 오는 걸 전제한다
  - executor만 `NM(47.6/47.6 MB)`를 갖고 있다 — 실측 캡처에서 node만
    이 정보를 보여준다. GAUGE 선두면 이 정보가 자연스럽게 살아남는다.
따라서 **새 규격 = GAUGE → PCT → SPEED → MSG**로 통일한다.

[남은 판단 — NM → Task 20에서 해결]
`nm` 필드를 추가했다 (`LogEvent.nm`). 발행자는 msg에 박아넣지 않고
필드로 실어 보내며, 렌더러(`format_log_line`)가 조립한다 — 출력은 바이트 동일.
"""

from minint.foundation.diagnostics.log_emitter_service import (
    emit_progress,
    format_log_line,
)
from minint.infra.provisioning.executor import Executor

BAR = "━"


def _rendered(event) -> str:
    return format_log_line(
        stage=event.stage,
        status=event.status,
        scope=event.scope,
        msg=event.msg,
        speed=event.speed,
        pct=event.pct,
        bar_frac=event.bar_frac,
        nm=getattr(event, "nm", ""),
    )


class TestGaugeOrderIsSingle:
    """렌더러 경로는 GAUGE → PCT → SPEED → MSG."""

    def test_renderer_uses_gauge_first(self):
        line = format_log_line(
            "DL", "RUN", "YT", "video.mp4",
            speed="12.4M/s", pct=65, bar_frac=0.65,
        )
        i_gauge = line.index(BAR)
        i_pct = line.index("65%")
        i_spd = line.index("12.4M/s")
        i_msg = line.index("video.mp4")
        assert i_gauge < i_pct < i_spd < i_msg, f"순서 위반: {line!r}"

    def test_pct_and_speed_fields_exist_on_event(self):
        """LogEvent가 pct/speed/bar_frac를 운반한다 — 발행자가 문자열을 만들지 않는다."""
        ev = emit_progress(
            stage="DEPS", status="RUN", scope="NODE", msg="downloading",
            speed="43.2 MB/s", pct=100, bar_frac=1.0,
        )
        assert ev.pct == 100
        assert ev.speed == "43.2 MB/s"
        assert ev.bar_frac == 1.0

    def test_omitted_field_drops_its_separator(self):
        """값이 없는 필드는 구분자까지 함께 제거된다 — '·  ·' 잔재 금지."""
        line = format_log_line("DL", "RUN", "YT", "msg", bar_frac=0.5)
        assert "M/s" not in line
        assert " · · " not in line


class TestExecutorNoLongerFormatsGauge:
    """executor는 게이지를 만들지 않는다 — 필드로 값을 보낸다."""

    def test_fmt_progress_returns_text_only(self):
        """`_fmt_progress` 결과에 게이지 글리프·pct·NM이 없다 (Task 20).

        게이지·NM을 여기서 만들면 렌더러 규격이 두 개가 된다.
        값은 LogEvent 필드로 가고 조립은 렌더러가 맡는다.
        """
        line = Executor._fmt_progress(100, "43.2 MB/s", "extracting...")
        assert BAR not in line, f"게이지를 직접 만들고 있다: {line!r}"
        assert "%" not in line, f"pct도 직접 만들고 있다: {line!r}"
        assert "47.6" not in line, f"NM을 msg에 박고 있다: {line!r}"

    def test_nm_travels_in_field_not_msg(self):
        """NM은 필드로 간다 — 렌더 결과에는 있고 msg에는 없다 (Task 20)."""
        from minint.foundation.diagnostics.log_event import LogEvent
        ev = LogEvent(stage="DEPS", status="FETCH", scope="NODE",
                      msg="extracting...", nm="47.6/47.6 MB")
        assert "47.6" not in ev.msg
        line = _rendered(ev)
        assert "47.6/47.6 MB" in line, f"다운로드량을 잃었다: {line!r}"
        assert "extracting..." in line

    def test_waiting_state_is_bare_word(self):
        """대기 상태는 'waiting' 한 단어 — 게이지 없이."""
        assert Executor._fmt_progress(0, "", msg="waiting") == "waiting"


class TestBothPathsAgree:
    """두 경로가 같은 순서를 낸다 — 이것이 진짜 계약."""

    def test_executor_and_progressbar_render_identically(self):
        """[재현] 같은 값이 두 경로에서 다른 순서로 나왔다.

        이전:
            executor   ━━━ 100% ·   43.2 MB/s ·  47.6/47.6 MB · extracting...
            emitter      100% · 1.9 KB/s ━━━ · downloading
        그리고 게이지가 **두 개** 나란히 렌더링됐다.

        [속도 표기 주의] executor는 `M/s`로 내보낸다(`MB/s`는 9자라
        렌더러의 `s[-8:]` 절단에 걸려 `3.2 MB/s`로 숫자가 바뀌었다 —
        실측으로 확인한 거짓 정보). 여기서도 같은 함수를 쓴다.
        """
        from minint.foundation.diagnostics.log_event import LogEvent

        speed = Executor._format_speed(43.2 * 1024 * 1024)
        ev = LogEvent(
            stage="DEPS", status="FETCH", scope="NODE",
            msg=Executor._fmt_progress(100, speed, "extracting..."),
            speed=speed, pct=100, bar_frac=1.0, is_status=True,
            nm="47.6/47.6 MB",
        )
        rendered = _rendered(ev)

        i_gauge = rendered.index(BAR)
        i_pct = rendered.index("100%")
        i_spd = rendered.index(speed)
        i_nm = rendered.index("47.6/47.6 MB")
        i_msg = rendered.index("extracting...")
        assert i_gauge < i_pct < i_spd < i_nm < i_msg, (
            f"순서 위반: {rendered!r}"
        )

    def test_speed_value_is_not_truncated(self):
        """[실측 회귀] 속도 숫자가 잘려 거짓 값이 되면 안 된다.

        종전 `43.2 MB/s`(9자)가 렌더러의 `s[-8:]` 절단에 걸려
        `3.2 MB/s`로 **숫자가 바뀌어** 표시됐다. 14배 오류이고,
        게이지가 100%인데 3.2 MB/s면 사용자가 오판한다.

        [표기] 렌더러가 8폭 우측 정렬(`" 43.2M/s"`)하므로 비교 전에
        공백을 제거한다. 앞 공백을 두고 단언하면 **잘림이 아닌 정렬을
        오판**한다 — 이 함정이 세 번째였다.
        """
        speed = Executor._format_speed(43.2 * 1024 * 1024)
        line = format_log_line(
            "DEPS", "FETCH", "NODE", "x",
            speed=speed, pct=100, bar_frac=1.0,
        )
        assert speed in line, f"속도가 잘렸다: {line!r} (기대 {speed!r})"
        # [실측으로 잡은 세 번째 함정] `"43.2M/s"` **안에** `"3.2M/s"`가
        # 부분 문자열로 들어 있다. `not in`으로 검사하면 잘리지 않은
        # 정상 값까지 "잘림"으로 오판한다. 구분자 경계를 확인한다.
        assert "·   3.2M/s" not in line and "· 3.2M/s" not in line, (
            f"숫자가 잘려 거짓 값이 됐다: {line!r}"
        )
