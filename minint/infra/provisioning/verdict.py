"""의존성 상태 판정 SSOT — 4상태, 서로 배타적 (ADR-017).

[왜 이 모듈이 있는가]
"이 의존성이 지금 어떤 상태인가"를 **세 곳이 각자 답**하고 있었다:
    updater._check_binary  → deps 기록 + 파일 실존
    manifest.is_stale     → deps + registry + 버전
    (ytdlp) probe()       → 디스크 + import   ← ADR-016에서 추가, 제거함

질문이 사실 하나("받을까? 사용할 수 있는가?")인데 답이 셋이었다. 그래서
"설치 안 됨"과 "구버전"과 "손상"이 **같은 문자열**로 뭉개졌다. 사용자는
"설치 안 됨"을 보고 재설치를 기대하지만 실제로는 돌아가고 있을 수 있다.

[4상태 — 순서가 곧 우선순위]
    FIRST_RUN  deps 기록이 없다        → 아무것도 안 함
    UPDATE     경로/버전이 기준과 다름  → 구버전(또는 옛 위치)
    DAMAGE     기록은 맞으나 결손      → 그 자리에 찌꺼기 있음
    READY      전부 통과

    판정 순서: FIRST_RUN → UPDATE → DAMAGE → READY
    (기록이 없으면 UPDATE도 DAMAGE도 성립하지 않는다. 순서가 성립한다.)

[왜 UPDATE가 DAMAGE보다 앞인가]
    UPDATE는 "어느 버전으로 갈 것인가"가 정해진 상태고, DAMAGE는
    "받은 것이 깨졌다"는 상태다. 후자에서 전자로 갈 수는 있어도
    전자에서 후자로 가려면 그 사이에 실체가 망가져야 한다. 로직이
    순서를 뒤집으면 "구버전이라 재수급했는데 그것이 손상 확정"처럼
    모순된 메시지가 나온다.

[세 판정이 하나여야 하는 이유 — 논리곱이 틀린 이유]
    논리곱(and)은 **모든** 판정이 같은 대상을 보아야 성립한다. 하지만
    - probe는 yt-dlp에만 존재하고 ffmpeg/node/bgutil엔 없다(실측)
    - UPDATE는 "쓸 수 있지만 구버전"이라 READY와 같은 결론이 난다
    그래서 AND는 정상 상태를 실패로 바꾼다. 여기서는 **판정을 하나로
    합성**한다 — 소비자는 Verdict 하나만 읽는다.

[L0 비용 계약]
    이 판정은 **매 기동** 돌아간다. 그래서 import를 하지 않는다.
    import는 0.14초이고, 게다가 namespace 패키지 때문에 "성공"이
    "사용 가능"을 보장하지 않는다(ADR-017 실측: __init__.py가 없으면
    import는 성공하지만 YoutubeDL은 못 쓴다).
    파일 손상은 **heal 시점의 2단계 판정**이 잡는다.

[ADR-029] 부분 결손 판정 계약 (Partial Damage Contract)
- 정식 문서: `docs/decisions/archive/029-partial-damage-verdict-contract.md`
- 결정: `HealthReport`는 `MISSING`/`CORRUPTED`/`HEALTHY` 외에, 구성원 결손을
        `CORRUPTED`의 `reason`으로 **동일 분류**한다(신규 enum 없음).
        결손 표식은 `reason`에 `missing_members()` 결과를 실어 보존한다.
- 이유: 새로운 enum 값(`INCOMPLETE`)을 늘리지 않고 기존 계약을 재사용한다.
        `State.DAMAGE`와 `Gate.BLOCK`이 이미 결손을 표현하므로, 감사기 수준에서
        같은 사실을 또 다른 enum으로 표현하면 세 번째 표현이 생긴다.
- 근거: ADR-013(단일 표현), 결함 보고서 §4 결함 A
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class State(Enum):
    """의존성 상태. 값은 그대로 TUI/F12에 실릴 수 있는 사실이다."""

    READY = "ready"
    FIRST_RUN = "first_run"
    UPDATE = "update"
    DAMAGE = "damage"
    FAILED_LOCK = "failed_lock"


class Gate(Enum):
    """게이트 판정 — **문자열이 아니다** (ADR-018).

    [왜 enum인가 — 실측된 회귀]
    ADR-017 배선에서 `_verdict_to_status()`가 `"ok"` / `"block"`을 **문자열
    리터럴**로 반환했다. 그러자 판정값이 세 곳에 흩어졌다:
        verdict.py            State.UPDATE  (enum)
        updater                "ok"/"block"  (문자열)  ← ADR-017이 만든 회귀
        update_worker          v == "block"  (문자열 비교)
    그것은 ADR-013 §12-48 위반(표기가 판정식이 되는 것)의 reproducing이다.
    `"update available"` 같은 **문자열에 상태를 인코딩**한 노트까지 붙어
    `if "update" in msg` 같은 판정이 생길 자리를 남겼다.

    [경계 원칙]
    판정은 enum으로 끝까지 간다. 문자열 변환은 **Qt 시그널 경계에서만**
    한다 — LogEvent가 Qt를 넘어야 하므로 그곳은 직렬화가 불가피하다.
    그 한 곳을 제외하고 문자열은 판정에 등장하지 않는다.

    [REBUILD는 결함이다]
    "곧 수급한다"는 준비가 아니다. 게이트를 닫고 prewarm(실제 빌드 경로)으로
    넘긴다. OK와 구분하는 이유 — UPDATE도 `usable`이지만 갱신이 필요하고,
    REBUILD는 **아직 준비되지 않았다**다.
    """

    OK = "ok"
    REBUILD = "rebuild"
    BLOCK = "block"


# 사람이 읽는 설명 — F12 원문용. 판정에 "추측"을 섞지 않는다.
_STATE_WHY: dict[State, str] = {
    State.READY: "설치됨·기준 일치·산출물 온전",
    State.FIRST_RUN: "기록 없음 (최초 실행)",
    State.UPDATE: "설치됨이나 기준과 다름 (경로/버전)",
    State.DAMAGE: "기록은 맞으나 산출물 결손",
}


@dataclass(frozen=True)
class Verdict:
    """컴포넌트 하나의 상태. 소비자는 `state`만 분기한다."""

    component: str
    state: State
    why: str
    # 근거 (진단용). 판정 로직은 이것을 읽지 않는다.
    recorded_version: str | None = None
    expected_version: str | None = None
    install_path: str | None = None
    missing: tuple[str, ...] = ()

    @property
    def needs_provision(self) -> bool:
        """재수급이 필요한가 — `is_stale`의 대체.

        READY만 False다. UPDATE/DAMAGE/FIRST_RUN은 전부 True.
        (기존 is_stale 의미와 정확히 같다 — "받을 필요가 있는가")
        """
        return self.state is not State.READY

    @property
    def usable(self) -> bool:
        """지금 실행에 쓸 수 있는가.

        READY와 UPDATE는 **쓸 수 있다.** 구버전이어도 돌아간다.
        이 구분이 없으면 "설치 안 됨"으로 뭉개져 사용자가 불필요한
        재수급(수백 MB)을 겪게 된다.
        """
        return self.state in (State.READY, State.UPDATE)

    @property
    def gate(self) -> Gate:
        """이 상태가 만드는 게이트 — **계산**한다(저장하지 않는다).

        [왜 계산인가] `state`에서 완전히 결정된다. 둘을 따로 저장하면
        서로 어긋나는 상태(READY인데 BLOCK)가 만들어진다. 파생값이므로
        단일 출처가 유지된다.

        [FIRST_RUN이 REBUILD인 이유] "곧 수급한다"는 준비가 아니다.
        OK로 보내면 "빌드가 없는데 환경이 준비됐다"는 거짓말이 된다
        (ADR-013이 실제로 겪은 문제). 그래서 REBUILD다.
        """
        if self.state is State.READY or self.state is State.UPDATE:
            return Gate.OK
        if self.state is State.FIRST_RUN:
            return Gate.REBUILD
        return Gate.BLOCK

    @property
    def is_outdated(self) -> bool:
        """갱신 권고 대상인가 — UPDATE만 True.

        [왜 따로 필요한가] UPDATE는 `gate`가 OK라서 TUI는 "정상"으로
        본다. 그런데 사용자는 구버전이라는 **사실을 알아야** 한다.
        이 플래그가 없으면 UPDATE 정보가 경계에서 사라진다 — ADR-017의
        배선이 실제로 잃어버린 것이었다.
        """
        return self.state is State.UPDATE


def classify(
    name: str,
    rec_version: str | None,
    rec_path: str | None,
    expected_path: str | None,
    base_dir: Path,
    expected_version: str | None = None,
    check_integrity: bool = True,
) -> Verdict:
    """의존성 하나를 4상태로 분류한다.

    [인자 계약]
        rec_version      deps에 기록된 버전 (None = 기록 없음)
        rec_path         deps에 기록된 설치 경로
        expected_path    registry가 말하는 정답 경로
        expected_version 최신 버전 (None이면 **오프라인** — 버전 비교 불가)
        check_integrity  구성원(`component_intact`)까지 볼지

    [check_integrity=False — 느슨한 호출]
    `is_stale`이 이 인자로 False를 준다. 구성원을 보지 않고 **루트
    디렉터리 존재만**으로 내린다. Cellar 배치에서 매 기동 20MB를 다시
    받는 무한 재수급을 막기 위한 의도적 분업이다(ADR-009 계약).
    구성원 판정은 `_check_deps` 쪽 `component_intact`가 담당하고,
    그 실패가 heal을 움직인다. **느슨함은 heal이 메운다.**

    [오프라인 처리 — 추측 금지]
        `expected_version`이 None이면 UPDATE를 판정할 근거가 없다.
        억지로 "구버전이라 판정"하면 실제로는 최신인데 재수급한다.
        그래서 **경로·구조만 보고 READY/DAMAGE로 내린다.**
    """
    spec_ver = rec_version or ""
    spec_path = rec_path or ""

    # ① FIRST_RUN — 기록이 없다
    if not rec_version and not rec_path:
        return Verdict(
            name, State.FIRST_RUN, _STATE_WHY[State.FIRST_RUN],
        )

    # ③ DAMAGE(선행) — 기록이 가리키는 자리에 **파일이 없다**
    #
    # [왜 UPDATE보다 먼저인가 — 실측으로 확정]
    # 종전엔 UPDATE를 먼저 검사했다. 그 결과 install_path가 옛 경로이고
    # 그 자리에 파일이 없는 경우(사용자가 캐시를 수동 정리)가 UPDATE로
    # 판정되어 "OK · 갱신 권고"로 나왔다. **사용자는 파일이 사라진 걸
    # 모른다** — 조용한 실패의 전형이다.
    #
    # UPDATE는 "이 자리에 파일이 있다"는 전제다. 전제가 깨졌으면 UPDATE가
    # 아니다. 그래서 존재 확인이 앞으로 온다.
    full = base_dir / spec_path if spec_path else None
    if rec_path and (full is None or not full.exists()):
        return Verdict(
            name, State.DAMAGE, _STATE_WHY[State.DAMAGE],
            recorded_version=spec_ver, expected_version=expected_version,
            install_path=spec_path, missing=(spec_path or "?",),
        )

    # ② UPDATE — 경로가 기준과 다르거나, 버전이 아는 기준과 다르다
    #
    # [missing를 비워 두는 이유 — 실측으로 확정]
    # 종전엔 UPDATE에도 missing=(spec_path,)를 넣었다. 그 결과 **파일이
    # 없는 옛 경로 기록**(install_path="bin/yt-dlp-vanished")이 UPDATE로
    # 판정되어 OK · 갱신 권고로 나왔다. 사용자는 파일이 사라진 걸 모르고
    # 구버전이 있다고 믿는다 — 조용한 실패의 전형이다.
    #
    # UPDATE는 **이 자리에 파일이 있다**는 전제다. 그래서 아래에서
    # 존재 확인이 UPDATE보다 **먼저** 온다(③ 선행).
    if expected_path and spec_path != expected_path:
        return Verdict(
            name, State.UPDATE, _STATE_WHY[State.UPDATE],
            recorded_version=spec_ver, expected_version=expected_version,
            install_path=spec_path,
        )
    if expected_version and spec_ver and spec_ver != expected_version:
        return Verdict(
            name, State.UPDATE, _STATE_WHY[State.UPDATE],
            recorded_version=spec_ver, expected_version=expected_version,
            install_path=spec_path,
        )

    # ③ DAMAGE — 기록·기준은 맞는데 산출물이 온전하지 않다
    full = base_dir / spec_path if spec_path else None
    if full is None or not full.exists():
        return Verdict(
            name, State.DAMAGE, _STATE_WHY[State.DAMAGE],
            recorded_version=spec_ver, expected_version=expected_version,
            install_path=spec_path, missing=(spec_path or "?",),
        )

    if check_integrity:
        from minint.infra.provisioning.manifest import component_intact, missing_members

        if not component_intact(name, full):
            return Verdict(
                name, State.DAMAGE, _STATE_WHY[State.DAMAGE],
                recorded_version=spec_ver, expected_version=expected_version,
                install_path=spec_path, missing=missing_members(name, full),
            )

    # ④ READY
    return Verdict(
        name, State.READY, _STATE_WHY[State.READY],
        recorded_version=spec_ver, expected_version=expected_version,
        install_path=spec_path,
    )


def verdict_from_manifest(manifest, name: str, base_dir: Path, latest: str | None = None) -> Verdict:
    """`ProvisionManifest`에서 바로 판정 — 호출부 편의."""
    from minint.infra.provisioning.resolver import MIRROR_REGISTRY

    rec = manifest.components.get(name)
    spec = MIRROR_REGISTRY.get(name)
    return classify(
        name,
        rec.version if rec else None,
        rec.install_path if rec else None,
        spec.install_rel_path if spec else None,
        base_dir,
        expected_version=latest,
    )


__all__ = ["Gate", "State", "Verdict", "classify", "verdict_from_manifest"]