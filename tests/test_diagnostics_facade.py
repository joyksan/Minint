"""minint.foundation.diagnostics 서브패키지 Facade 및 인터페이스 정합화 테스트.

[DIR-20261002-ARCH-01 §2.1 & §2.3 준수]
- Facade(__init__.py) 선택적 Re-export(옵션 B) 및 __all__ 목록 완전성 검증
- 내부 모듈 상대 임포트 안전성 및 순환 참조 방어 검증
- 진단/로깅 심볼 단일 진입점 계약 검증
"""
import pathlib

import minint.foundation.diagnostics as diag


class TestDiagnosticsFacadeIntegrity:
    """core.diagnostics 서브패키지 공개 API 및 __all__ 정합성 검증."""

    def test_all_symbols_exist_in_facade(self):
        """__all__에 정의된 모든 심볼이 패키지 네임스페이스에 실제 존재하는지 확인."""
        assert hasattr(diag, "__all__"), "minint.foundation.diagnostics에 __all__이 정의되어야 한다"
        assert len(diag.__all__) > 0

        for symbol in diag.__all__:
            assert hasattr(diag, symbol), f"심볼 '{symbol}'이 diagnostics 패키지에 노출되지 않았습니다"

    def test_submodules_exported(self):
        """5대 핵심 진단 서브모듈이 Facade를 통해 정상 노출되는지 확인."""
        expected_modules = {
            "error_log_handler",
            "log_emitter_service",
            "log_event",
            "log_history",
            "raw_log_handler",
        }
        for mod in expected_modules:
            assert mod in diag.__all__, f"{mod} 모듈이 __all__에 포함되어야 한다"
            assert hasattr(diag, mod), f"{mod} 모듈이 diag에 노출되어야 한다"

    def test_reexported_classes_identity(self):
        """Facade에서 re-export된 클래스 및 열거형이 하위 모듈의 원본 객체와 동일한지 확인."""
        from minint.foundation.diagnostics.error_log_handler import (
            AnalysisError as OrigAnalysisError,
        )
        from minint.foundation.diagnostics.error_log_handler import (
            ErrorCode as OrigErrorCode,
        )
        from minint.foundation.diagnostics.log_event import (
            STAGES as OrigSTAGES,
        )
        from minint.foundation.diagnostics.log_event import (
            STATUSES as OrigSTATUSES,
        )
        from minint.foundation.diagnostics.log_event import (
            LogEvent as OrigLogEvent,
        )

        assert diag.LogEvent is OrigLogEvent
        assert diag.ErrorCode is OrigErrorCode
        assert diag.AnalysisError is OrigAnalysisError
        assert diag.STAGES is OrigSTAGES
        assert diag.STATUSES is OrigSTATUSES

    def test_reexported_functions_identity(self):
        """Facade에서 re-export된 함수들이 하위 모듈의 원본 함수와 동일한지 확인."""
        from minint.foundation.diagnostics.error_log_handler import (
            classify as orig_classify,
        )
        from minint.foundation.diagnostics.log_emitter_service import (
            emit_component as orig_emit_component,
        )
        from minint.foundation.diagnostics.log_emitter_service import (
            format_log_line as orig_format_log_line,
        )
        from minint.foundation.diagnostics.log_history import log as orig_log
        from minint.foundation.diagnostics.raw_log_handler import raw as orig_raw

        assert diag.classify is orig_classify
        assert diag.emit_component is orig_emit_component
        assert diag.format_log_line is orig_format_log_line
        assert diag.log is orig_log
        assert diag.raw is orig_raw


class TestDiagnosticsInternalImportsCircularDefense:
    """[DIR-20261002-ARCH-01 §2.1 규약] 내부 모듈 간 참조 시 Facade 경유 금지 검증."""

    def test_no_internal_module_imports_from_init(self):
        """diagnostics/ 내부 모듈들은 minint.foundation.diagnostics 패키지 레벨 임포트를 쓰지 않고
        상대 임포트를 써야 한다.
        """
        diag_dir = pathlib.Path(__file__).parent.parent / "minint" / "core" / "diagnostics"
        py_files = [f for f in diag_dir.glob("*.py") if f.name != "__init__.py"]

        forbidden_patterns = [
            "from minint.foundation.diagnostics import",
            "from minint.core import diagnostics",
        ]

        violations = []
        for pf in py_files:
            content = pf.read_text(encoding="utf-8")
            for pattern in forbidden_patterns:
                if pattern in content:
                    violations.append(f"{pf.name}: '{pattern}' 발견")

        assert not violations, (
            "Circular Import 방어를 위해 diagnostics 내부 모듈은 Facade를 경유할 수 없습니다:\n"
            + "\n".join(violations)
        )


class TestDiagnosticsWorkflowSmoke:
    """Facade 심볼을 통한 기본 진단 워크플로 스모크 테스트."""

    def test_emit_and_format_via_facade(self):
        """Facade에서 임포트한 심볼로 이벤트 생성 및 조판이 원활하게 동작하는지 확인."""
        event = diag.emit_component(
            stage="DEPS",
            status="RUN",
            scope="SETUP",
            msg="ffmpeg checking",
            component_id="ffmpeg",
        )
        assert isinstance(event, diag.LogEvent)
        assert event.component_id == "ffmpeg"

        formatted = diag.format_log_line(
            stage=event.stage,
            status=event.status,
            scope=event.scope,
            msg=event.msg,
        )
        assert "SETUP" in formatted
        assert "ffmpeg checking" in formatted

    def test_error_classify_via_facade(self):
        """Facade에서 임포트한 classify를 통해 ErrorCode 매핑이 정상 동작하는지 확인."""
        err = diag.classify("Sign in to confirm you’re not a bot")
        assert err.code is diag.ErrorCode.BOT_CHECK
        assert isinstance(err, diag.AnalysisError)
