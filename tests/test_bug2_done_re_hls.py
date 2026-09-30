"""Bug 2: _DONE_RE over-detection — HLS fragment progress misclassified as completion."""
import pytest
from chzzktube.core.yt_logger_bridge import YtLoggerBridge, _DONE_RE, _PROGRESS_RE


class TestDoneReHlsFragmentOverdetection:
    """_DONE_RE가 HLS 프래그먼트 진행을 완료로 오인하지 않아야 한다."""

    def test_done_re_matches_true_completion(self):
        """진짜 완료 라인(단일 파일, frag 없음)은 매칭돼야 한다."""
        true_done = "[download] 100% of    1.91GiB in 00:01:43 at 18.82MiB/s"
        assert _DONE_RE.match(true_done), "진짜 완료를 못 잡음"

    def test_done_re_matches_100_0_percent(self):
        """100.0% 형태도 완료로 잡아야 한다."""
        true_done = "[download] 100.0% of    1.91GiB in 00:01:43 at 18.82MiB/s"
        assert _DONE_RE.match(true_done), "100.0% 완료를 못 잡음"

    def test_done_re_excludes_hls_fragment_progress(self):
        """HLS 프래그먼트 진행(frag N/M 포함)은 완료가 아니다."""
        hls_frag = "[download]  100.0% of ~   1.91GiB at   11.56MiB/s ETA 00:01 (frag 1157/1158)"
        # 이 라인은 'frag'가 있고 'ETA'가 있으며 '~' 추정 크기다
        assert not _DONE_RE.match(hls_frag), (
            f"HLS 프래그먼트 진행을 완료로 오인: {hls_frag!r}"
        )

    def test_done_re_excludes_hls_fragment_progress_variants(self):
        """다양한 HLS 프래그먼트 변형도 완료가 아니다."""
        cases = [
            "[download]  100.0% of ~   1.95GiB at      0.00B/s ETA Unknown (frag 200/1158)",
            "[download]  100.0% of ~   1.94GiB at    8.79KiB/s ETA Unknown (frag 201/1158)",
            "[download] 100% of ~  500MiB at 10.5MiB/s ETA 00:00 (frag 50/100)",
        ]
        for case in cases:
            assert not _DONE_RE.match(case), f"오인: {case!r}"

    def test_is_progress_excludes_true_done(self):
        """_is_progress는 진짜 완료를 진행으로 취급하지 않아야 한다."""
        true_done = "[download] 100% of    1.91GiB in 00:01:43 at 18.82MiB/s"
        assert not YtLoggerBridge._is_progress(true_done)

    def test_is_progress_includes_hls_fragment(self):
        """_is_progress는 HLS 프래그먼트 진행을 진행으로 취급해야 한다."""
        hls_frag = "[download]  100.0% of ~   1.91GiB at   11.56MiB/s ETA 00:01 (frag 1157/1158)"
        assert YtLoggerBridge._is_progress(hls_frag), (
            f"HLS 프래그먼트 진행을 진행으로 분류 못 함: {hls_frag!r}"
        )

    def test_progress_re_matches_hls_fragment(self):
        """_PROGRESS_RE는 HLS 프래그먼트 진행도 잡아야 한다."""
        hls_frag = "[download]  100.0% of ~   1.91GiB at   11.56MiB/s ETA 00:01 (frag 1157/1158)"
        assert _PROGRESS_RE.match(hls_frag), "진행 정규식이 HLS 프래그먼트 놓침"