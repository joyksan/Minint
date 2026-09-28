"""ProgressBar — 시각적 다운로드 진행률 표시 (stdlib-only).

raw_log 버스에 진행률 이벤트(pct, bar_frac, speed)를 발행한다.
is_status=False로 히스토리에만 쌓이게 하여 TUI 상태 줄 덮어쓰기 방지.
"""
import time
from collections.abc import Callable


class ProgressBar:
    """다운로드 진행률을 추적하고 raw_log에 시각적 진행 바를 발행한다.

    사용 예:
        bar = ProgressBar(component="yt-dlp", log_func=my_log_func)
        async with bar:
            # 다운로드 루프에서
            bar.update(downloaded, total)
        bar.finish("completed")
    """

    BAR_WIDTH = 10
    MIN_UPDATE_INTERVAL = 2.0
    MIN_PCT_DELTA = 5

    def __init__(
        self,
        component: str,
        log_func: Callable | None = None,
        *,
        total: int | None = None,
        label: str = "",
        stage_gauge: bool = False,
    ):
        self.component = component
        self.log_func = log_func
        self.total = total
        self.label = label or component
        self._start_time: float | None = None
        self._last_update: float = 0
        self._last_downloaded: int = 0
        self._finished = False
        # [v3.13.0] 단계 게이지 모드 — set_stage()가 진행을 담당한다.
        # stage_gauge=True면 start()의 0%(starting) 행을 내지 않고, finish()는
        # 속도 없이 100%로 마감한다.
        self._stage_mode = bool(stage_gauge)
        self._skip_start_emit = self._stage_mode

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if not self._finished:
            # [v3.13.0] 단계 모드: total=100이라 finish()가 100%로 마감한다.
            # 속도는 단계 게이지에 의미가 없어 finish() 내부에서 빈 문자열이 된다.
            self.finish("completed" if exc_type is None else "failed")
        return False

    def start(self):
        self._start_time = time.monotonic()
        self._last_update = 0
        self._last_downloaded = 0
        self._finished = False
        # [v3.13.0] 단계 게이지 경로의 0% 행은 set_stage()가 첫 단계로 낸다.
        # 여기서 'starting'을 먼저 띄우면 "starting"과 "0%"이 0.2초 사이에
        # 깜빡여 정보가 아니라 잡음이 된다. 단계 모드는 stage_gauge=True로
        # 생성해 이 행을 건너뛴다(생성자는 pot_server.ensure_node_server).
        if getattr(self, "_skip_start_emit", False):
            return
        self._emit(0, 0.0, "starting", speed="")

    def set_stage(self, pct: int, msg: str):
        """[v3.13.0] **단계 게이지** — 진행률을 모르는 작업용.

        npm ci와 tsc 컴파일은 진짜 %를 제공하지 않는다(파일 단위 진행이
        없다). 그래서 숫자를 만들어내지 않고, **코드에 이미 있는 단계
        경계**에 고정 %를 붙인다. 단계는 코드에서 명확히 분리돼 있으므로
        거짓말 위험이 없다.

        [왜 indeterminate가 아니라 단계인가] 0%에서 막혔다 100%로 뛰는
        indeterminate 바도 정직하지만, "지금 npm ci 중"과 "지금 tsc 중"을
        구분해 주지 않는다. 단계 게이지는 그 구분을 준다.

        [pct 설계 — 단계 수에서 파생]
          1단계 소스 확보 10% · 2단계 node 25% · 3단계 npm 결정 30%
          4단계 npm ci 55%(가장 오래 걸림) · 5단계 tsc 85% · 6단계 검증 95%
          완료는 ProgressBar.finish()가 100%로 처리한다.
        """
        if self._finished:
            return
        self._stage_mode = True
        self.total = 100
        self._last_pct = int(pct)
        self._last_update = time.monotonic()
        self._emit(int(pct), min(pct / 100.0, 1.0), msg)

    def update(self, downloaded: int, total: int):
        if self._finished:
            return

        now = time.monotonic()
        if self.total is None or total != self.total:
            self.total = total

        # Rate limit: minimum time interval OR minimum percentage delta
        pct = 0
        if self.total and self.total > 0:
            pct = int(downloaded * 100 / self.total)
        
        if (now - self._last_update < self.MIN_UPDATE_INTERVAL and 
            pct - getattr(self, '_last_pct', 0) < self.MIN_PCT_DELTA and
            downloaded < self.total):
            return

        self._last_update = now
        self._last_pct = pct

        elapsed = now - self._start_time if self._start_time else 1.0
        speed_bps = downloaded / elapsed if elapsed > 0 else 0.0
        speed_str = self._format_speed(speed_bps)

        if self.total and self.total > 0:
            pct = int(downloaded * 100 / self.total)
            bar_frac = min(downloaded / self.total, 1.0)
        else:
            pct = 0
            bar_frac = 0.0

        # Minimal MSG for TUI: just "downloading"
        msg = "downloading"
        self._emit(pct, bar_frac, msg, speed=speed_str)

    def finish(self, status: str = "completed"):
        if self._finished:
            return
        self._finished = True

        if self.total and self.total > 0:
            pct = 100
            bar_frac = 1.0
        else:
            pct = 0
            bar_frac = 0.0

        elapsed = time.monotonic() - (self._start_time or time.monotonic())
        speed_bps = self.total / elapsed if self.total and elapsed > 0 else 0
        # [v3.13.0] 단계 게이지에는 속도가 없다 — total=100을 "속도"로 붙이면
        # "2.1 MB/s" 같은 거짓말이 화면에 남는다(그 100을 1초에 나갔다 계산).
        speed_str = "" if self._stage_mode else self._format_speed(speed_bps)

        # Minimal MSG for TUI
        msg = status  # "completed" | "failed" | "verifying"
        # 완료 로그는 is_status=False (히스토리만, 상태 줄 덮어쓰기 방지)
        self._emit(pct, bar_frac, msg, speed=speed_str, status="OK", is_status=False)

    def _emit(self, pct: int, bar_frac: float, msg: str, speed: str = "", status: str = "RUN", is_status: bool = True):
        event = emit_progress(
            stage="DEPS",
            status=status,
            scope=self.component.upper(),
            msg=msg,
            speed=speed,
            pct=pct,
            bar_frac=bar_frac,
            is_status=is_status,  # 진행중=True(갱신형), 완료=False(히스토리만)
            is_error=False,
        )
        raw_log.raw("provisioning", event, to_tui=is_status, is_error=False)
        if self.log_func:
            self.log_func(event)

    @staticmethod
    def _format_speed(bps: float) -> str:
        if bps >= 1024 * 1024:
            return f"{bps / (1024 * 1024):.1f} MB/s"
        elif bps >= 1024:
            return f"{bps / 1024:.1f} KB/s"
        elif bps > 0:
            return f"{bps:.0f} B/s"
        return ""

    @staticmethod
    def _format_eta(seconds: float) -> str:
        if seconds < 60:
            return f"{int(seconds)}s"
        elif seconds < 3600:
            return f"{int(seconds // 60)}m {int(seconds % 60)}s"
        else:
            return f"{int(seconds // 3600)}h {int((seconds % 3600) // 60)}m"
from chzzktube.core import raw_log
from chzzktube.core.log_emitter import emit_progress


class ProgressManager:
    """다중 ProgressBar를 관리하는 컨텍스트 매니저.

    여러 동시 다운로드의 진행 바를 각각 독립적으로 관리한다.
    """

    def __init__(self, log_func: Callable | None = None):
        self.log_func = log_func
        self._bars: dict[str, ProgressBar] = {}

    def create(self, component: str, *, total: int | None = None, label: str = "") -> ProgressBar:
        bar = ProgressBar(component, log_func=self.log_func, total=total, label=label)
        self._bars[component] = bar
        return bar

    def get(self, component: str) -> ProgressBar | None:
        return self._bars.get(component)

    def remove(self, component: str):
        self._bars.pop(component, None)

    def finish_all(self, status: str = "completed"):
        for bar in self._bars.values():
            if not bar._finished:
                bar.finish(status)
        self._bars.clear()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.finish_all("completed" if exc_type is None else "failed")
        return False