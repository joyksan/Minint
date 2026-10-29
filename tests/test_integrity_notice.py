from minint.control import integrity_notice as notice
from minint.infra import payload_manifest as pm


def _report(**kw):
    return pm.VerifyReport(**kw)


class TestEnglishMinimal:
    """사용자 대면 문구는 영문 소문자 — HANDOVER §6.2-3·§8.5 준수.

    [왜 이게 계약인가] 한국어 안내가 한 줄이라도 섞이면 TUI 55자 예산
    (한글은 폭이 넓다)과 "미니멀 영문 오류 코드" 규격을 즉시 어긴다.
    실측 규격: "payload corrupt → reinstall (F12)" = 35자.
    """

    def test_tui_line_is_ascii_lowercase(self):
        """TUI 줄은 순수 ASCII — 소문자 원칙에 `F12`만 예외(관례).

        [실측 근거 — 이 단언이 처음엔 거짓 실패했다]
        대문자를 금지했더니 `reinstall (F12)`가 걸렸다. 그런데 기존 코드가
        이미 `F12`를 대문자로 쓴다:
            components_registry.py:370  "check network (F12)"
            pot_coordinator.py:272  "reinstall failed (F12)"
            update_worker.py    "check logs (F12)"
        `F12`은 **키 이름**이라 관례상 대문자다. 문법이 아니라 관례를
        따라야 하므로 이 예외를 명시한다. 관례가 바뀌면 이 테스트가
        함께 바뀐다.

        [→ 기호] `→`(U+2192)는 조합 기호라 ASCII가 아니다. 로그
        포맷터가 만들어 주므로 **내 문자열에는 넣지 않는다.**
        """
        assert notice._TUI_CAUSE.isascii()
        assert notice._TUI_ACTION.isascii()
        for s in (notice._TUI_CAUSE, notice._TUI_ACTION):
            stripped = s.replace("F12", "")  # 키 이름 예외
            assert stripped == stripped.lower(), f"대문자 섞임: {s!r}"

    def test_tui_line_within_55_chars(self):
        """§6.2-3의 55자 예산 — 조합된 출력 기준으로 잰다."""
        line = f"{notice._TUI_CAUSE} → {notice._TUI_ACTION}"
        assert len(line) <= 55, f"{len(line)}자 — 55자 예산 초과: {line!r}"

    def test_dialog_text_is_ascii(self):
        text = notice.integrity_dialog_text()
        assert text.isascii(), f"대화상자에 비ASCII가 섞였다: {text!r}"

    def test_dialog_text_is_lowercase(self):
        for line in notice.integrity_dialog_text().splitlines():
            assert line == line.lower(), f"대문자가 섞였다: {line!r}"

    def test_dialog_text_is_short_lines(self):
        """한 줄에 사실 하나 — §6.2-4(1타임스탬프 1정보) 같은 원칙."""
        for line in notice.integrity_dialog_text().splitlines():
            assert len(line) <= 46, f"대화상자 줄이 너무 길다: {line!r}"

    def test_dialog_title_matches_app_convention(self):
        """제목은 "Minint" 고정 — dialogs.py의 모든 앱 창과 동일."""
        assert notice.integrity_dialog_title() == "Minint"

    def test_no_korean_in_any_user_facing_string(self):
        """사용자에게 나가는 모든 문자열에 한글이 없는지 전수 검사."""
        strings = [
            notice._TUI_CAUSE,
            notice._TUI_ACTION,
            notice._DLG_TITLE,
            *notice._DLG_LINES,
        ]
        for s in strings:
            assert s.isascii(), f"한글/비ASCII 포함: {s!r}"


class TestReportSemantics:
    def test_unverified_is_silent(self):
        """검증 안 함은 조용히 — 매 기동 경고로 채우면 개발이 불가능해진다.

        dev에서는 매니페스트가 없다(is_portable False). 여기서 경고를
        내면 "검증 시스템이 있는데 항상 경고"가 되어 존재 이유가
        사라진다. 조용히 넘어가는 게 맞다.
        """
        assert notice.report_startup_integrity(_report(unverified=True)) is False

    def test_ok_returns_false(self):
        assert notice.report_startup_integrity(_report(ok=True)) is False

    def test_corrupt_returns_true(self):
        assert notice.report_startup_integrity(
            _report(ok=False, hash_mismatch=["app.exe"])
        ) is True


class TestEvidenceGoesToF12:
    """TUI 1줄, 근거는 F12로 — §6.2-3(화면 폭 보호)."""

    def _capture(self, report):
        events = []

        def log_func(evt, **kw):
            events.append((evt, kw.get("to_tui", False)))

        notice.report_startup_integrity(report, log_func=log_func)
        return events

    def test_tui_gets_exactly_one_line(self):
        """손상 시 TUI는 1줄만 — 항목별 나열은 화면을 더럽힌다."""
        events = self._capture(
            _report(ok=False, missing=["a.exe", "b.pyz"], hash_mismatch=["c.dll"])
        )
        tui = [e for e, tui in events if tui]
        assert len(tui) == 1, f"TUI {len(tui)}줄 — 1줄이어야 한다"

    def test_each_broken_file_is_logged(self):
        """근거는 항목별로 — §6.2-4(배열을 한 줄에 몰아넣지 않는다)."""
        events = self._capture(
            _report(ok=False, missing=["a.exe", "b.pyz"], hash_mismatch=["c.dll"])
        )
        msgs = [e.msg for e, _ in events]
        assert any("a.exe" in m for m in msgs)
        assert any("b.pyz" in m for m in msgs)
        assert any("c.dll" in m for m in msgs)

    def test_evidence_lines_are_not_tui(self):
        events = self._capture(_report(ok=False, missing=["a.exe"]))
        evidence = [e for e, tui in events if "a.exe" in e.msg]
        assert evidence and not evidence[0].msg.startswith("payload")

    def test_unlisted_is_warn_not_fail(self):
        """매니페스트에 없는 파일은 손상이 아니라 '불명'이다 — WARN."""
        events = self._capture(_report(ok=True, unlisted=["user.dll"]))
        warn = [e for e, _ in events if e.status == "WARN"]
        assert warn, "불명 파일을 경고로 남기지 않는다"


class TestStartupWiring:
    """기동 경로에 검증이 실제 연결돼 있다 — 형식만 있고 안 불리면 죽은 코드."""

    def test_integrity_signal_reaches_view(self, win, monkeypatch):
        """기동 코디네이터의 신호가 View의 검증 훅까지 도달한다."""
        calls = []
        coord = win._startup_coord
        monkeypatch.setattr(
            coord, "verify_payload_integrity", lambda w: calls.append(w)
        )

        coord.integrity_check_due.emit()

        assert calls == [win]

    def test_check_is_deferred_off_init_path(self, qapp, monkeypatch):
        """검증은 __init__ 동기 호출이 아니라 타이머로 — 기동 프레임을 막지 않는다."""
        from types import SimpleNamespace

        from minint.control import startup_coordinator as sc

        delays = []

        class _Timer:
            def __init__(self, parent=None):
                self.timeout = SimpleNamespace(connect=lambda fn: None)

            def setInterval(self, ms):
                pass

            def start(self):
                pass

            def stop(self):
                pass

            @staticmethod
            def singleShot(ms, fn):
                delays.append(ms)

        monkeypatch.setattr(sc, "QTimer", _Timer)
        coord = sc.StartupCoordinator(pot_coordinator=object())
        coord.begin_startup()

        assert sc._INTEGRITY_CHECK_DELAY_MS in delays
        assert sc._UPDATE_CHECK_DELAY_MS in delays

    def test_integrity_failure_does_not_kill_app(self, monkeypatch):
        """[행위] 검증기 예외가 앱을 죽이지 않는다 — 조용히 귀환."""
        from types import SimpleNamespace

        from minint.infra import payload_manifest as _pm
        from minint.ui import main_window

        def _boom():
            raise RuntimeError("boom")

        monkeypatch.setattr(_pm, "verify_deployment", _boom)
        from types import MethodType

        from minint.control.startup_coordinator import StartupCoordinator
        fake = SimpleNamespace()
        fake._startup_coord = SimpleNamespace()
        fake._startup_coord.verify_payload_integrity = MethodType(
            StartupCoordinator.verify_payload_integrity, fake._startup_coord)
        main_window.MainWindow._verify_payload_integrity(fake)


class TestNoFalsePromise:
    """안내가 존재하지 않는 행동을 지시하지 않는다."""

    def test_text_says_reinstall_is_the_way(self):
        """복구 경로가 '재배포'임을 말해야 한다 — 이 앱은 스스로 고치지 못한다."""
        text = notice.integrity_dialog_text()
        assert "reinstall" in text
        assert "only way" in text, (
            "유일한 복구 경로라는 사실을 숨기면 사용자가 앱 내 조작을 찾는다"
        )

    def test_notice_does_not_promise_automatic_repair(self):
        """자동 복구 단정을 넣지 않는다 — 매니페스트는 진단만 한다."""
        text = notice.integrity_dialog_text().lower()
        for forbidden in ("auto", "will fix", "repairing", "restoring"):
            assert forbidden not in text, (
                f"'{forbidden}' — 앱은 스스로 복구하지 않는다(거짓말)"
            )
