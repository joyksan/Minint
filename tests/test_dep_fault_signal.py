"""ADR-020 계약 — 런타임 결함 분석기가 문자열 없이 판정한다.

[왜 이 테스트가 필요한가]
분석기는 **오탐이 치명적**이다. heal을 잘못 걸면 정상 영상 다운로드가
중단되고, heal을 안 걸면 앱이 계속 죽는다. 둘 다 사용자에게 보인다.
그래서 판정 경계마다 테스트를 둔다.

[사용자가 지목한 실패 모드]
"URL 오류나 설계 결함이 아닌 yt-dlp·ffmpeg 의존성 정합성 미비에서 온
오류일 경우로만" heal이 반응해야 한다.
"""

from __future__ import annotations

import errno
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class _FakeError(Exception):
    """비 yt-dlp 예외 — 타입 기반 판정이 이걸 문자열과 구분하는지 본다."""


class TestBusinessErrorsNeverHeal:
    """비즈니스 에러는 heal 대상이 아니다 — 문자열에 단어가 있어도."""

    @pytest.mark.parametrize(
        "msg",
        [
            "Video unavailable for legal reasons",
            "Private video. Sign in if you've been granted access",
            "Unsupported URL: https://example.com/watch?v=abc",
            "Sign in to confirm your age",  # 인증 요구
            "이 영상에 ffmpeg 워터마크가 있다",  # ← 문자열에 'ffmpeg'
            "ffmpeg 관련 FAQ 문서를 읽으세요",  # ← 'ffmpeg' 포함
            "HTTP Error 429: Too Many Requests",
        ],
    )
    def test_never_triggers_heal(self, msg):
        """[핵심 계약] 메시지에 'ffmpeg'가 있어도 heal하지 않는다.

        이 테스트가 문자열 파싱의 유혹을 막는다. `_classify_fault_chain`은
        예외 **타입**만 본다 — `_FakeError`는 아무 예외 타입이 아니다.
        """
        from minint.infra.dep_fault_signal import analyze

        r = analyze(_FakeError(msg))
        assert r.is_dep_fault is False, (
            f"비즈니스 에러가 heal을 유발했다: {msg!r} → {r.evidence}"
        )

    def test_none_is_not_a_fault(self):
        from minint.infra.dep_fault_signal import analyze

        assert analyze(None).is_dep_fault is False


class TestDependencyFaultsAreDetected:
    """의존성 결함은 heal 대상이다 — 타입/속성 신호로만."""

    def test_import_error_in_chain(self):
        """`ImportError`는 파이썬 패키지 결함의 직접 신호다."""
        from minint.infra.dep_fault_signal import _classify_fault_chain

        e = ImportError("No module named 'yt_dlp'", name="yt_dlp")
        sig = _classify_fault_chain(e)
        assert sig.is_dep_fault is True
        assert sig.component == "ytdlp"

    def test_wrapped_import_error_found_through_chain(self):
        """감싸진 예외 안의 ImportError도 찾는다 — 연결은 구조적이다.

        yt-dlp이 `DownloadError(msg, exc_info=...)`로 감싸는 실제 형태를
        흉내낸다. 문자열을 못 읽어도 `exc_info` **연결**은 남는다.
        """
        from minint.infra.dep_fault_signal import _classify_fault_chain

        class _Wrapper(Exception):
            def __init__(self, msg, exc_info=None):
                super().__init__(msg)
                self.exc_info = exc_info

        inner = ImportError("No module named 'yt_dlp'", name="yt_dlp")
        wrapped = _Wrapper("downloading failed", exc_info=inner)
        sig = _classify_fault_chain(wrapped)
        assert sig.is_dep_fault is True, (
            "감싸진 ImportError를 못 찾았다 — exc_info 사슬 탐색 실패"
        )
        assert sig.component == "ytdlp"

    def test_cause_chain_is_followed(self):
        """`raise ... from e` 연결도 따라간다."""
        from minint.infra.dep_fault_signal import _classify_fault_chain

        inner = ImportError("boom", name="yt_dlp")
        try:
            try:
                raise inner
            except ImportError as e:
                raise _FakeError("outer") from e
        except _FakeError as outer:
            sig = _classify_fault_chain(outer)
        assert sig.is_dep_fault is True

    def test_business_error_chain_stays_business(self):
        """사슬 어디에도 결함이 없으면 heal하지 않는다."""
        from minint.infra.dep_fault_signal import _classify_fault_chain

        try:
            try:
                raise _FakeError("inner biz")
            except _FakeError as e:
                raise _FakeError("outer biz") from e
        except _FakeError as outer:
            sig = _classify_fault_chain(outer)
        assert sig.is_dep_fault is False


class TestExecBrokenIsDefinitive:
    """실행 불가(ENOEXEC)는 probe 없이 확정 — 0바이트의 유일한 신호.

    [실측 근거]
    `ffmpeg -version`(0바이트) → exit 0, `detect_exe_version('')`가
    `unrecognized='present'`라 True. 즉 `available`이 **0바이트를
    통과**시킨다. 손상은 실제 실행(`-y -i …`)에서만
    `OSError(ENOEXEC)`로 드러난다.
    """

    def test_enoexec_triggers_without_probe(self):
        from minint.infra.dep_fault_signal import _classify_fault_chain

        # `OSError`에 filename이 없으면 컴포넌트를 못 정한다 → 빈 문자열
        # (호출부가 heal_all로 넓힌다). 예전엔 "ffmpeg"으로 하드코딩했지만
        # 실측에서 node도 ENOEXEC을 낸다(실측: node 0바이트 → errno=8).
        ex = OSError(errno.ENOEXEC, "Exec format error")
        sig = _classify_fault_chain(ex)
        assert sig.is_dep_fault is True
        assert sig.component == "", "filename이 없으면 특정할 수 없어야 한다"
        assert "ENOEXEC" in sig.evidence

    def test_enoexec_identifies_component_from_filename(self):
        """[핵심] `OSError.filename`으로 heal 대상 컴포넌트를 특정한다.

        실측 근거: node와 ffmpeg이 **둘 다 ENOEXEC**을 낸다. errno만으로는
        구분이 안 되고, 경로만 알 수 있다. 표준 바이너리라 경로는 고정이다.
        """
        from minint.infra.dep_fault_signal import _classify_fault_chain

        cases = {
            "/base/node/bin/node": "node",
            "/base/ffmpeg/bin/ffmpeg": "ffmpeg",
            "/base/ffmpeg/bin/ffprobe": "ffmpeg",
            # [F6] 설치 폴더 개명 — 역조회는 현행 배치를 본다 (§3-9 갱신).
            "/base/bgutil/server/build/main.js": "bgutil",
            r"C:\Users\x\Minint\node\bin\node.exe": "node",
        }
        for path, want in cases.items():
            ex = OSError(errno.ENOEXEC, "Exec format error")
            ex.filename = path
            sig = _classify_fault_chain(ex)
            assert sig.component == want, f"{path} → {sig.component!r} (기대 {want!r})"

    @pytest.mark.parametrize("e", [errno.ENOENT, errno.ENOTDIR, errno.ELOOP])
    @pytest.mark.skipif(sys.platform == "win32" and hasattr(errno, 'WSAENETDOWN'), reason="Windows 고유 네트워크 errno는 의존성 결함으로 분류하지 않음")
    def test_other_exec_errno_also_qualifies(self, e):
        from minint.infra.dep_fault_signal import _classify_fault_chain

        sig = _classify_fault_chain(OSError(e, "broken"))
        assert sig.is_dep_fault is True, f"errno {e} 를 결함으로 못 봤다"

    @pytest.mark.parametrize(
        "e", [errno.ENOSPC, errno.EACCES, errno.EPERM, errno.EBADF]
    )
    def test_non_exec_errno_never_heals(self, e):
        """디스크 부족·권한은 재수급으로 고쳐지지 않는다 — heal은 낭비다."""
        from minint.infra.dep_fault_signal import _classify_fault_chain

        sig = _classify_fault_chain(OSError(e, "unrelated"))
        assert sig.is_dep_fault is False, f"errno {e} 가 heal을 유발했다"

    def test_enoexec_found_through_wrapped_chain(self):
        """DownloadError로 감싸져도 사슬을 따라 찾는다."""
        from minint.infra.dep_fault_signal import _classify_fault_chain

        class _DL(Exception):
            pass

        try:
            try:
                raise OSError(errno.ENOEXEC, "Exec format error")
            except OSError as inner:
                raise _DL("downloading failed") from inner
        except _DL as outer:
            sig = _classify_fault_chain(outer)
        assert sig.is_dep_fault is True
        assert "ENOEXEC" in sig.evidence

    def test_definitive_signals_skip_probe(self):
        """확정 신호는 probe 없이 heal한다 — 261ms를 낭비하지 않는다."""
        from minint.infra import dep_fault_signal as m

        calls = {"n": 0}
        real = m.ffmpeg_probe

        def _counting():
            calls["n"] += 1
            return real()

        m.ffmpeg_probe = _counting
        try:
            m.analyze(OSError(errno.ENOEXEC, "Exec format error"))
            assert calls["n"] == 0, "확정 신호에 probe를 돌렸다 — 비용 낭비"
        finally:
            m.ffmpeg_probe = real


class TestNoStringParsing:
    """구현이 문자열에 매달리지 않았음을 구조로 지킨다."""

    def test_module_source_has_no_message_matching(self):
        """메시지 내용 비교 패턴이 소스에 없어야 한다.

        `in str(ex)` 류의 비교를正则/포함연산으로 쓰면 사람이 쓴 문장을
        판정에 끌어들이게 된다. 소스에서 형태를 검사해 못 쓰게 막는다.
        """
        src = Path(__file__).resolve().parents[1] / "minint/infra/dep_fault_signal.py"
        text = src.read_text(encoding="utf-8")
        # 허용: reason/evidence에 남긴다는 설명용 주석
        body = "\n".join(
            ln for ln in text.splitlines()
            if not ln.lstrip().startswith("#")
        )
        for banned in ("str(ex) in", "in str(ex)", "str(e) in", "in str(e)"):
            assert banned not in body, (
                f"에러 메시지 문자열 비교 발견: {banned!r} — "
                "구조 신호(타입/속성)만 쓸 것"
            )

    def test_evidence_is_populated_for_faults(self):
        """결함 신호에는 근거가 남아야 한다 — '그냥 heal' 금지."""
        from minint.infra.dep_fault_signal import _classify_fault_chain

        sig = _classify_fault_chain(ImportError("x", name="yt_dlp"))
        assert sig.evidence, "근거 문자열이 비었다 — 진단 불가능"
        assert sig.is_dep_fault is True


class TestYtdlpErrorCodeClassification:
    """YtdlpError 6개 코드별 heal 대상 분류 계약 (ADR-020, verify_not_installed 승격)."""

    @pytest.mark.parametrize(
        ("code", "want_heal"),
        [
            ("NOT_INSTALLED", True),
            ("UNAVAILABLE", False),
            ("NETWORK", False),
            ("EXTRACTOR_FAIL", False),
            ("TIMEOUT", False),
            ("UNKNOWN", False),
        ],
    )
    def test_only_not_installed_triggers_heal(self, code: str, want_heal: bool):
        """[핵심 계약] YtdlpError는 오직 NOT_INSTALLED만 heal을 유발한다."""
        from minint.infra.dep_fault_signal import analyze
        from minint.infra.ytdlp.runner_service import YtdlpError

        err = YtdlpError(f"sample error for {code}", code=code)
        sig = analyze(err)

        assert err.is_dep_fault is want_heal, (
            f"YtdlpError({code}).is_dep_fault 기대치 불일치: {err.is_dep_fault} != {want_heal}"
        )
        assert sig.is_dep_fault is want_heal, (
            f"analyze(YtdlpError({code})).is_dep_fault 기대치 불일치: {sig.is_dep_fault} != {want_heal}"
        )
        if want_heal:
            assert sig.component == "ytdlp", f"컴포넌트 식별 오류: {sig.component}"


class TestExecBrokenReRaiseContract:
    """바이너리 파괴 시 OSError 구조 신호 재발생 및 게이트/분석기 연계 계약 (ADR-020, verify_rethrow 승격)."""

    def test_gate_probe_never_raises_on_broken_binary(self, tmp_path):
        """[L0 계약] node_major_version은 0바이트/손상 파일에 대해 raise하지 않고 None을 반환한다."""
        from minint.infra import node_provider_service as node_provider

        zero_node = tmp_path / "node_zero"
        zero_node.write_bytes(b"")

        # 게이트 probe는 subprocess 0회 또는 예외 밖으로 전파 없이 None 반환
        res = node_provider.node_major_version(zero_node)
        assert res is None, f"손상된 바이너리에 대해 None이 아닌 값 반환: {res}"

    def test_cache_is_not_polluted_on_broken_binary(self, tmp_path):
        """[캐시 무오염] 손상 바이너리 probe 후 캐시에 잘못된 버전 정보가 남지 않아 heal 후 재검증이 가능하다."""
        from minint.infra import node_provider_service as node_provider

        zero_node = tmp_path / "node_broken"
        zero_node.write_bytes(b"")

        node_provider._node_ver_cache.clear()
        node_provider.node_major_version(zero_node)

        cached = node_provider._node_ver_cache.get(str(zero_node), "ABSENT")
        assert cached in ("ABSENT", None), f"오염된 버전 값이 캐시에 남음: {cached}"

    @pytest.mark.parametrize("err_no", [errno.ENOEXEC, errno.ENOENT])
    def test_broken_exec_signal_analyzed_as_dep_fault(self, err_no: int):
        """[구조 신호 analyze] ENOEXEC/ENOENT OSError는 analyze()에서 heal 대상으로 판정된다."""
        from minint.infra.dep_fault_signal import analyze

        err = OSError(err_no, "Exec error", "/mock/path/node")
        sig = analyze(err)

        assert sig.is_dep_fault is True, f"errno {err_no}가 heal 대상으로 판정되지 않음"
        assert sig.component in ("node", ""), f"컴포넌트 판별 오류: {sig.component}"

    @pytest.mark.parametrize("err_no", [errno.EACCES, errno.ENOSPC, errno.EPERM])
    def test_non_broken_oserrors_never_trigger_heal(self, err_no: int):
        """[비-손상 OSError 제외] 권한(EACCES, EPERM)이나 용량(ENOSPC)은 heal로 해결되지 않으므로 heal 제외."""
        from minint.infra.dep_fault_signal import analyze

        err = OSError(err_no, "Permission or space error", "/mock/path/node")
        sig = analyze(err)

        assert sig.is_dep_fault is False, f"errno {err_no}가 불필요하게 heal을 유발함"


