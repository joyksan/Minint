##### speed_window.py - 10초 이동평균 속도계
"""네트워크에서 실제 흐른 바이트만 샘플로 누적해 평균 속도를 계산한다.

라이브=릴레이 파이프 계수, VOD=yt-dlp downloaded_bytes 를 add()에 넘기며,
스트림 전환(비디오→오디오)·타겟 전환 시 reset()으로 윈도우를 비운다.
"""
import time
from collections import deque


class SpeedWindow:
    """10초 이동평균 속도계.

    add(총 바이트 누적값)를 계속 공급하면 speed()가 초당 바이트를 반환.
    내부적으로 (타임스탬프, 누적바이트) 표본을 10초 윈도우로 유지한다.
    [v3.9.0] 리스트 재구성 → deque popleft O(1) 상각.
    """

    def __init__(self, window=10.0):
        self._window = float(window)
        self._samples = deque()
        self._last_total = 0
        self._last_t = 0.0

    @property
    def last_total(self):
        """마지막으로 관측한 누적 바이트."""
        return self._last_total

    def reset(self):
        """윈도우 초기화 — 스트림 전환·타겟 전환 시 호출."""
        self._samples.clear()
        self._last_total = 0
        self._last_t = 0.0
    def add(self, total_bytes, t=None):
        """누적 바이트를 샘플로 추가 (t는 monotonic 초, 기본 now)."""
        now = t if t is not None else time.monotonic()
        self._last_total = total_bytes
        self._last_t = now
        self._samples.append((now, float(total_bytes)))
        cutoff = now - self._window
        if cutoff > 0:
            while self._samples and self._samples[0][0] < cutoff:
                self._samples.popleft()

    def speed(self):
        """초당 바이트. 표본 2개 미만 또는 시간차 없으면 0.0."""
        if len(self._samples) < 2:
            return 0.0
        t0, b0 = self._samples[0]
        t1, b1 = self._samples[-1]
        dt = t1 - t0
        if dt <= 0:
            return 0.0
        delta = b1 - b0
        # [A — 실측 2026-10-08] 표본은 **스트림별** 누적바이트다. yt-dlp이
        # 399(2GB) → 251(18MB)로 넘어가면 `downloaded_bytes`가 0으로 돌아가서
        # `delta`가 -2GB급이 되고, 카드에 `-178412114.77 B/s`가 찍혔다.
        # 속도는 음수가 될 수 없다 — 후퇴는 0으로 본다(호출부가 reset()).
        if delta <= 0:
            return 0.0
        return delta / dt


def format_speed(bps: float) -> str:
    """초당 바이트 → 짧은 속도 문자열. 속도 표기의 단일 진실 (U-SPEED).

    GB/s 승격으로 자릿수 폭주를 원천 차단. 단위 표기는 **`M/s`로 통일**
    (공백 없음) — 렌더러 8폭 절단(`s[-8:]`)이 `"43.2 MB/s"`를 `"3.2 MB/s"`로
    바꾸던 실측 때문. `M/s`는 8자 이내라 절단되지 않는다.
    """
    if bps >= 1024 * 1024 * 1024:
        return f"{bps / (1024 * 1024 * 1024):.1f}G/s"
    if bps >= 1024 * 1024:
        return f"{bps / (1024 * 1024):.1f}M/s"
    if bps >= 1024:
        return f"{bps / 1024:.1f}K/s"
    if bps > 0:
        return f"{bps:.0f}B/s"
    return ""