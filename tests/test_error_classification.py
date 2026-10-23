"""Task 19 — 오류 분류표(`_RULES`)는 현실을 알아야 한다.

[왜 이 테스트가 있는가 — 실측 2026-10-10]
사용자가 bgutil의 `server/` 폴더만 지우고 기동을 재현했다. verify가
무결성 실패를 잡아내 **올바르게 실패**했는데, TUI에는 이렇게 나왔다:

    DEPS FAIL BGUT ━━━━ · 100% · 7.8M/s · verification timeout → retry…

F12에는 이렇게 남았다:

    executor  integrity check failed (missing: server/build/main.js)

**TUI는 다른 원인을 말했다.** "verification timeout"은 실행이 15초를 넘겼다는
뜻이고, 실제로는 파일이 빠져 있었다. 원인 추적의 마지막 hop이 끊긴다.

[기전 — 실측]
`classify()`는 `_RULES`에서 키워드를 찾는데 `integrity`/`missing members`
규칙이 없다 → 전부 miss → 호출부가 준 `fallback`이 그대로 반환된다.
그리고 호출부가 `fallback=VERIFICATION_TIMEOUT`을 강제했다.
**판정표가 현실을 모르면, 호출부의 fallback이 임의로 정한 말(origin)이 된다.**

[원칙 4 — 조용히 넘어가지 않는다]
"판정 불가"를 다른 말로 바꾸면 안 된다. 사실이 그만큼 모를 뿐이다.
이 테스트는 그 사실이 드러나는지 확인한다.
"""
import pytest

from minint.foundation.diagnostics.error_log_handler import (
    ErrorCode,
    classify,
    summarize,
)


class TestIntegrityFailureIsNotTimeout:
    """[핵심 회귀] 무결성 실패가 시간 초과로 오분류되지 않는다."""

    RAW = "verification failed: integrity check failed (missing: server/build/main.js)"

    def test_classify_finds_missing_instead_of_falling_back(self):
        err = classify(self.RAW, fallback=ErrorCode.VERIFICATION_TIMEOUT)

        assert err.code is ErrorCode.MISSING, (
            f"무결성 결손을 다른 코드로 분류했다: {err.code} — "
            "TUI가 존재하지 않는 원인을 말하게 된다"
        )

    def test_detail_keeps_which_member_was_missing(self):
        """판정만으로는 진단이 안 된다 — 뭐가 빠졌는지가 F12 원문이다."""
        err = classify(self.RAW, fallback=ErrorCode.VERIFICATION_TIMEOUT)

        assert "server/build/main.js" in err.detail, (
            f"누락된 구성원이 원문에서 사라졌다: {err.detail!r}"
        )

    def test_summary_names_the_real_cause(self):
        summary = summarize(self.RAW, fallback=ErrorCode.VERIFICATION_TIMEOUT)

        assert "verification timeout" not in summary, (
            f"시간 초과로 남았다 — 사실과 다르다: {summary!r}"
        )
        assert summary.startswith(str(ErrorCode.MISSING.value)), summary


class TestCorruptArchiveIsNotMissing:
    """[A7 — T19 후속] 아카이브 손상은 결손과 원인이 다르다."""

    def test_classify_finds_corrupt(self):
        cases = {
            "zipfile.BadZipFile: File is not a zip file": ErrorCode.CORRUPT,
            "downloaded file truncated at 12MB": ErrorCode.CORRUPT,
            "CRC check failed for ffmpeg.tar.gz": ErrorCode.CORRUPT,
            "tar: Unexpected EOF in archive": ErrorCode.CORRUPT,
        }
        for raw, expected in cases.items():
            got = classify(raw, fallback=ErrorCode.SETUP_FAILED).code
            assert got is expected, f"{raw[:40]!r} → {got} (기대 {expected})"

    def test_corrupt_summary_offers_retry(self):
        """손상은 재수급으로 복구 — TUI 액션이 retry다."""
        summary = summarize("archive corrupt: bad CRC", fallback=ErrorCode.SETUP_FAILED)
        assert summary.startswith(str(ErrorCode.CORRUPT.value)), summary
        assert "retry mirror" in summary, f"재수급 액션 누락: {summary!r}"
        assert len(summary) <= 55


class TestUnclassifiableStaysUnclassifiable:
    """판정 표에 없는 원문은 '판정 불가'로 남는다 (원칙 4)."""

    def test_unknown_raw_uses_fallback_not_a_guess(self):
        raw = "something nobody ever anticipated"
        err = classify(raw, fallback=ErrorCode.SETUP_FAILED)
        assert err.code is ErrorCode.SETUP_FAILED

    def test_rules_win_over_fallback_when_they_match(self):
        """fallback이 규칙에 걸리면 규칙이 이긴다 — 그게 계약이다.

        그래야 호출부가 "이 문장은 판정 불가"라고 말했을 때 실제로
        판정 불가한 것이고, 아니면 규칙이 이미 답을 안다는 뜻이다.
        """
        err = classify("verification timeout", fallback=ErrorCode.SETUP_FAILED)
        assert err.code is ErrorCode.VERIFICATION_TIMEOUT, (
            "fallback이 규칙을 이겼다 — 판정표와 호출부의 우선관계가 뒤집혔다"
        )


class TestRulesTableIsWellFormed:
    """[구조] `_RULES` 자체가 건전해야 한다 — 실측에서 중복·역전이 발견됐다."""

    def test_no_duplicate_error_codes(self):
        """같은 코드가 두 번 정의되면 **먼저 온 쪽만** 살아 있다.

        실측: `VERIFICATION_TIMEOUT`이 174행과 204행에 있었다. 두 번째는
        도달 불가능한 죽은 코드다. 죽은 항목은 규칙이 아니라 오해다.
        """
        from minint.foundation.diagnostics.error_log_handler import _RULES

        codes = [code for code, _ in _RULES]
        duplicates = {c for c in codes if codes.count(c) > 1}

        assert not duplicates, f"중복 정의된 분류코드: {sorted(str(d) for d in duplicates)}"

    def test_every_error_code_has_a_tui_action(self):
        """액션이 없는 코드는 TUI에서 원인만 말한다 — 의도인지 확인한다.

        `ABORTED`는 사용자 취소라 빈 액션이 맞다. 그 외에 비면 그건
        표가 아니라 우연이다.
        """
        from minint.foundation.diagnostics.error_log_handler import _TUI_ACTION

        missing = [
            str(c.value)
            for c in ErrorCode
            if c not in _TUI_ACTION and c is not ErrorCode.ABORTED
        ]
        assert not missing, f"TUI 액션이 없는 분류코드: {missing}"


class TestExistingClassificationUnchanged:
    """[무회귀] 기존 분류가 뒤바뀌지 않는다 — 교정이 회귀를 만들면 안 된다."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("HTTP Error 404: Not Found", ErrorCode.NOT_FOUND),
            (("ERROR: [youtube:tab] PLCIcKfHs: Unable to download API page: "
              "HTTP Error 400: Bad Request"), ErrorCode.NOT_FOUND),
            ("checksum mismatch: abc != def", ErrorCode.CHECKSUM_MISMATCH),
            ("sign in to confirm you're not a bot", ErrorCode.BOT_CHECK),
            ("binary incompatible (dyld)", ErrorCode.BINARY_INCOMPATIBLE),
            ("[Errno 13] Permission denied", ErrorCode.PERMISSION_DENIED),
            ("Requested format is not available", ErrorCode.NO_FORMATS),
        ],
    )
    def test_known_raws_keep_their_codes(self, raw, expected):
        err = classify(raw, fallback=ErrorCode.UNKNOWN)
        assert err.code is expected, f"{raw!r} → {err.code} (기대 {expected})"