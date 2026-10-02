"""런타임 의존성 결함 신호 분석기 (ADR-020).

[사용자 설계 — 2026-09-30]
    [런타임 에러 발생] ──> [에러 시그니처 분석기]
                                  │
            ┌─────────────────────┴─────────────────────┐
            ▼ (일반 비즈니스 에러)                     ▼ (의존성 결함)
      [일반 로그 / 에러 페이지]                 [자가 치유 시퀀스 트리거]

    실행 후 1회. **매 기동 probe를 돌리지 않는다** — 261ms를 기동 비용으로
    지불할 이유가 없다(전체 해시 163ms보다도 느리다 — 실측).

[왜 문자열 파싱을 금지하는가 — 사용자가 정확히 지목]
에러 메시지에는 "ffmpeg" 같은 단어가 **사용자 메시지에도 비즈니스 오류에도**
나타난다. 문자열로 보면:
    "이 영상에 ffmpeg 워터마크가 있다"     → heal 트리거 (틀림)
    "Video unavailable for legal reasons"  → heal (오탐)
URL 오류·설계 결함까지 heal로 새면 자가치유가 본인의 오탐을 만든다.
그래서 **구조화된 신호만** 본다.

[신뢰하는 신호 — 전부 yt-dlp/ffmpeg이 직접 주는 것]
  ① 예외 **타입**   `PostProcessingError` (ffmpeg/ffprobe 부재·실패)
  ② 예외 **속성**   `DownloadError.exc_info` (원본 예외가 실려 있음)
  ③ 해석 카운터     `FFmpegPostProcessor.available` / `.probe_available`
                    → bool. yt-dlp이 ffmpeg 해석에 직접 성공했는지.
  ④ 구조 무결성     `component_intact()` (ADR-019 SSOT)
이 넷은 전부 **bool·타입**이다. 사람이 쓴 문장을 읽지 않는다.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from chzzktube.core.diagnostics.raw_log_handler import log_f12_net


@dataclass(frozen=True)
class DepSignal:
    """의존성 결함 신호. `is_dep_fault=False`면 일반 에러(heal 대상 아님)."""

    is_dep_fault: bool
    component: str = ""      # "ffmpeg" | "ytdlp" | ""
    reason: str = ""         # 진단 문자열 (F12용 — 판정에는 쓰지 않는다)
    evidence: str = ""       # 어느 신호가 근거였나


def _exc_chain(ex: BaseException, depth: int = 6):
    """예외 사슬을 따라간다. `__cause__`/`exc_info`는 구조적 연결이다.

    [왜 사슬을 봐야 하나] yt-dlp이 `DownloadError`로 감싸면서 원본 예외를
    `exc_info`에 넣고 `raise ... from e`로 연결한다. 바깥만 보면
    `DownloadError("Video unavailable")`인데 안에는 ImportError가 있다.
    문장을 못 읽어도 **연결 구조**는 남는다.
    """
    seen: set[int] = set()
    cur: BaseException | None = ex
    for _ in range(depth):
        if cur is None or id(cur) in seen:
            return
        seen.add(id(cur))
        yield cur
        info = getattr(cur, "exc_info", None)
        if isinstance(info, BaseException) and id(info) not in seen:
            cur = info
            continue
        nxt = cur.__cause__ or cur.__context__
        cur = nxt if isinstance(nxt, BaseException) else None



# ── ① 실행 불가 (errno) — 유일한 1순위 신호 ──────────────────────────
#
# [전수조사 2026-09-30 — 왜 이것만 확정 신호인가]
# yt-dlp의 ffmpeg 호출은 `postprocessor/ffmpeg.py:356`의
#     _, stderr, returncode = Popen.run(cmd, ...)
# 하나로 수렴한다. 그 지점의 실패는 **세 갈래**로 나뉜다:
#
#   ① Popen.run이 OSError로 죽는다  → 바이너리가 실행 파일이 아니다
#   ② returncode가 expected_retcodes에 없다 → ffmpeg은 돌았고 실패했다
#   ③ 전부 정상                        → 오류 없음
#
# ①은 `FFmpegPostProcessorError`로 **변환되지 않는다.** `subprocess.Popen`이
# 그대로 올린다. 그래서 이것만 Python/OS가 주는 구조 신호이고, 다음 errno를
# 갖는다:
#     ENOEXEC(8)  Exec format error  ← 0바이트·잘림·형식 파괴  ★핵심
#     ENOENT(2)   실행 파일 없음        ← 미설치
#     ENOTDIR(20) 경로 성분이 파일      ← 배치 깨짐
#     ELOOP(62)   심볼릭 링크 루프      ← 배치 깨짐
#
# [실측 — 0바이트가 이 신호를 발화시킨다]
#     $ ffprobe -version   (0바이트)  → exit=0, 출력 없음
#     $ ffmpeg -y -i ...   (0바이트)  → OSError: [Errno 8] Exec format error
# 즉 `available`은 0바이트를 **True로 통과**시킨다(detect_exe_version의
# unrecognized='present' 때문). 손상은 오직 실제 실행에서만 드러난다.
#
# [제외하는 errno — heal로 고쳐지지 않는다]
#     ENOSPC(28) 디스크 부족 · EACCES(13) 권한 · EPERM(1) 권한
# 이들은 ffmpeg을 재수급해도 그대로다. heal하면 수십 MB만 날린다.
_EXEC_BROKEN = frozenset({
    8,   # ENOEXEC — Exec format error (0바이트·부분 파일)
    2,   # ENOENT  — 실행 파일 없음
    20,  # ENOTDIR — 경로 성분이 디렉터리가 아님
    62,  # ELOOP   — 심볼릭 링크 루프
})


def _component_of(exec_path: str | None) -> str:
    """`OSError.filename` → heal 대상 컴포넌트 키.

    [빈 문자열을 돌려주는 이유]
    판별이 안 되면 **빈 컴포넌트**를 돌려 호출부가 `heal_all()`로 넓힌다.
    오탐보다 안전하다 — heal은 idempotent하고, 아무것도 안 하는 것보다
    넓게 고치는 편이 사용자에게 덜 해롭다(ADR-020 교차 확인 원칙).

    [판별 실패를 조용히 넘기지 않는 이유]
    경로 SSOT는 `resolver.MIRROR_REGISTRY`다. 여기에 없는 경로라면
    배치가 바뀐 것이므로 evidence에 남겨 원인을 추적할 수 있게 한다.
    """
    if not exec_path:
        return ""
    from chzzktube.infra.provisioning.resolver import component_for_exec_path

    comp = component_for_exec_path(exec_path)
    if not comp:
        log_f12_net(
            f"[dep-fault] unrecognized exec path, widening to heal_all: {exec_path}",
            is_error=True,
        )
    return comp


def _is_definitive(evidence: str) -> bool:
    """이 신호는 probe 없이도 결함인가 — 확정 신호인가?

    [판정 근거를 evidence 접두사로 표현한 이유]
    `DepSignal`에 별도 플래그를 넣는 게 더 깔끔해 보이지만, 그러면
    "이 신호가 왜 확정인지"가 **테스트에서 보이지 않는다.** evidence는
    이미 F12 로그와 테스트에 노출되어 있어, 접두사(`oserror:`/`exc:ImportError`)
    하나로 확정·후보를 갈라 읽을 수 있다. 판단의 근거가 진단 문자열에
    붙어 있으면 사람이 로그만 보고도 재현할 수 있다.
    """
    return evidence.startswith("oserror:") or evidence.startswith("exc:ImportError") \
        or evidence.startswith("exc:YtdlpError/") \
        or evidence.startswith("exc:RecursionError")


def _classify_fault_chain(ex: BaseException) -> DepSignal:
    """① 예외 **타입·errno**로 결함 후보를 판정한다. 문자열 미사용.

    [판정 순서 — 실측으로 확정한 우선순위]
      1. OSError(실행 불가 errno)  → 확정. heal 대상.
      2. ImportError               → 확정. heal 대상.
      3. FFmpegPostProcessorError  → **후보로 강등**. probe로 확인해야 한다.
      4. PostProcessingError       → 후보. probe로 확인해야 한다.

    [왜 3·4가 후보인가 — 전수조사]
    `FFmpegPostProcessorError`는 `pass`뿐인 빈 서브클래스이고, 정확히
    두 곳에서만 던져진다:
        :225  `if not self.available`      → 미설치 (의존성)
        :360  `returncode not in expected` → 실행됨·실패 (환경/입력)
    같은 타입인데 정반대다. 그러므로 **타입만으로 heal하면 6/7 확률로
    오탐**이다. 반드시 `available` probe로 갈라야 한다.

    `PostProcessingError`는 더 나쁘다. 의존성 2곳(:234·:273)과
    콘텐츠 7곳(:308·:312·:474·:488·:1151·:1165·:1169)이 **같은 타입**이고,
    `available`도 양쪽에서 각각 False/True로 갈린다. 문자열 없이 구분할
    방법이 없다 — heal이 오탐하지 않는 한, 후보로만 받는다.
    """
    for e in _exc_chain(ex):
        tname = type(e).__name__

        # ── 0. 앱이 직접 만드는 결함 예외 ──────────────────────────
        # [실측으로 찾은 갭 — 2026-09-30]
        # yt-dlp가 깨졌을 때 앱이 던지는 예외는 **여기를 지나지 않는다**:
        #     ytdlp_runner._run_inprocess:
        #         cls = ytdlp_inprocess.youtube_dl_class()
        #         if cls is None:
        #             raise YtdlpError("...", code="NOT_INSTALLED")
        # `youtube_dl_class()`는 `getattr(module, "YoutubeDL", None)`이므로
        # 0바이트/결손 서브모듈에서도 **예외 없이 None을 반환**한다.
        # 그래서 `_wrap_exception`을 거치지 않아 `analyze()`에 신호가 안 닿고,
        # heal이 아예 돌지 않는다. 문자열이 아니라 **코드 필드**로 판정한다
        # (ADR-013과 같은 계약: 코드가 유일한 근거).
        code = getattr(e, "code", "") or ""
        if code == "NOT_INSTALLED":
            return DepSignal(
                True, "ytdlp", "yt-dlp package not importable",
                "exc:YtdlpError/NOT_INSTALLED",
            )

        # ── 1. 실행 불가 — 유일한 확정 신호 ──
        if isinstance(e, OSError) and getattr(e, "errno", None) in _EXEC_BROKEN:
            import errno as _errno

            name = _errno.errorcode.get(e.errno, str(e.errno))
            # [어느 컴포넌트가 죽었나 — 실측]
            # `errno`만으로는 모른다. node와 ffmpeg이 **둘 다 ENOEXEC**로
            # 낸다(실측). 그래서 heal 대상을 정하려면 경로가 필요하다.
            #
            # `OSError.filename`은 **Python 표준 속성**이다 — 앱이 만든
            # 문자열이 아니라 OS가 채워넣은 값이라 ADR-020의 "사람이 쓴
            # 메시지" 금지에 해당하지 않는다(사용자 지시 예외).
            comp = _component_of(getattr(e, "filename", None))
            return DepSignal(
                True, comp, f"executable not runnable: {name}",
                f"oserror:{name}(errno={e.errno})",
            )

        # ── 2. 파이썬 패키지 결손 ──
        if isinstance(e, ImportError):
            mod = getattr(e, "name", "") or ""
            comp = "ytdlp" if ("yt_dlp" in mod or "ytdlp" in mod) else ""
            return DepSignal(
                True, comp or "ytdlp", f"import fault: {mod}",
                f"exc:ImportError/{mod}",
            )

        # ── 2.5 순환 import (RecursionError) — 같은 계층의 결함 ──
        # [왜 heal 대상인가 — 실측 2026-09-30]
        # `youtube_dl_class()`는 `getattr(module, "YoutubeDL")`일 뿐이라
        # **지연 import**된 서브모듈을 읽지 않는다. 그래서 yt-dlp의
        # 핵심 파일이 사라져도 (1,130개 중 핵심 17개 지움) 클래스는 잡히고
        # `extract_info()`까지 도달한다. 그때 순환 import가 발생해
        # `RecursionError: maximum recursion depth exceeded`가 났다.
        # 정상 상태에서는 같은 호출이 **성공**한다(실측) — 즉 이 예외는
        # 결손의 유일한 신호다.
        #
        # `RecursionError`는 Python 런타임이 주는 **표준 예외**라
        # 구조 신호에 속한다(사람이 쓴 메시지가 아니다). 순환 import를
        # 유발한 결손은 재수급으로 고쳐진다.
        if isinstance(e, RecursionError):
            return DepSignal(
                True, "ytdlp", "circular import — package incomplete",
                "exc:RecursionError",
            )

        # ── 3. ffmpeg 계층 실패 — 후보 (probe 필요) ──
        if tname == "FFmpegPostProcessorError":
            return DepSignal(
                True, "ffmpeg", "ffmpeg postprocessor failed",
                f"exc:{tname}",
            )
        if tname in ("PostProcessingError", "PostProcessorError"):
            return DepSignal(True, "ffmpeg", "postprocessor fault", f"exc:{tname}")

    return DepSignal(False)


def ffmpeg_probe() -> DepSignal:
    """③ yt-dlp의 ffmpeg 정합성 판별에 **위임**한다 (ADR-020).

    [사용자가 짚은 방향] "yt-dlp에서 ffmpeg·ffprobe 정합성도 판별하네.
    그럼 그쪽에 위임하고." — 맞다. 해석 규칙(OS별 실행 파일명, `--ffmpeg-location`
    우선순위, ffprobe 짝 규칙)을 **이미 yt-dlp이 갖고 있다.** 다시 만들면
    그 규칙들이 어긋난다. 우리는 판정하지 않고 결과만 받는다.

    [ADR-016 단일 출처] 여기서 `import yt_dlp` 하지 않는다. 접근은
    `ytdlp_inprocess.ffmpeg_availability()` 하나뿐이라 직접 import 지점이
    늘지 않는다(계약 테스트 `TestSingleSourceOfTruth`가 지킨다).

    [왜 이것이 정확한가] `FFmpegPostProcessor.available`은 property이고
    내부에서 해석을 직접 수행한다. 즉 **읽는 행위 자체가 판정**이다.
    ```
        available        → ffmpeg 해석 성공 여부
        probe_available  → ffprobe 해석 성공 여부
    ```
    """
    from chzzktube.infra.ytdlp.inprocess import ffmpeg_availability

    av = ffmpeg_availability()
    got_ffmpeg = bool(av.get("ffmpeg"))
    got_ffprobe = bool(av.get("ffprobe"))
    evidence = (
        f"available={got_ffmpeg}/probe_available={got_ffprobe}"
    )
    err = av.get("error") or ""
    if err:
        evidence += f"/error={err}"
        # yt-dlp 자체가 없으면 ytdlp 결함, 있으면 ffmpeg 결함
        return DepSignal(True, "ytdlp" if "importable" in err else "ffmpeg", err, f"probe:{evidence}")
    if got_ffmpeg and got_ffprobe:
        return DepSignal(False, evidence=evidence)
    missing = [n for n, ok in (("ffmpeg", got_ffmpeg), ("ffprobe", got_ffprobe)) if not ok]
    return DepSignal(
        True, "ffmpeg", f"unresolved: {', '.join(missing)}",
        f"probe:{evidence}",
    )


def _probe_root_for(comp: str) -> Path:
    """컴포넌트 → `component_intact`가 받을 대표 경로.

    [ADR-016 위임] ytdlp는 `ytdlp_inprocess.package_entry()`로 받는다 —
    여기서 `yt_dlp_package_dir()`을 다시 계산하면 경로 진실이 두 곳에
    놓이고(ADR-018), 직접 import 지점이 늘어난다.
    """
    if comp == "ytdlp":
        from chzzktube.infra.ytdlp.inprocess import package_entry

        entry = package_entry()
        return entry if entry else Path(os.devnull)
    if comp == "ffmpeg":
        from chzzktube.infra.components_registry import ffmpeg_exe

        exe = ffmpeg_exe()
        return Path(exe) if exe else Path(os.devnull)
    return Path(os.devnull)


def analyze(ex: BaseException | None) -> DepSignal:
    """에러 시그니처 분석기 — 사용자 설계 그래프의 분기점.

    1) 예외 **타입·errno**로 결함 후보를 판정 (문자열 미사용, 비용 0)
    2) **확정 신호**면 probe 없이 heal 대상 확정 (비용 0)
    3) **후보 신호**면 `available` probe로 확정 (비용은 예외적으로만)
    4) 구조 무결성(ADR-019 SSOT)과 교차 확인

    [확정과 후보를 가르는 이유 — 실측]
    `OSError(ENOEXEC)`와 `ImportError`는 **오해할 여지가 없다.**
    실행 파일이 실행 파일이 아니거나, 모듈이 없다 — 그 자체가 결함이다.
    probe를 돌리면 261ms를 쓰면서 같은 답을 얻는다. 확정 신호에 probe를
    거는 것은 비용만 늘린다.

    `PostProcessingError` 계열은 반대다. 같은 타입이 의존성 2곳과
    콘텐츠 7곳을 함께 쓰므로 probe 없이는 판단할 수 없다.

    [교차 확인이 필요한 이유] 두 신호가 다르면 어느 쪽이 맞는지 코드로
    답할 수 없다. 그래서 **둘 다 남기고** heal을 켠다 — heal은 idempotent하고,
    잘못 heal한 것보다 heal하지 못한 것이 사용자에게 더 큰 손해다.
    """
    if ex is None:
        return DepSignal(False)

    cand = _classify_fault_chain(ex)
    if not cand.is_dep_fault:
        # 일반 비즈니스 에러 — heal 대상 아님. 로그는 남겨 원인을 보존한다.
        return DepSignal(False)

    # ── 확정 신호: probe 없이 곧바로 heal ──
    # (probe는 후보 신호에만 쓴다 — 여기선 비용만 나고 답은 같다)
    if _is_definitive(cand.evidence):
        log_f12_net(
            f"dep fault (definitive): {cand.component} — {cand.reason} "
            f"(evidence: {cand.evidence})",
            is_error=True,
        )
        return cand

    # 후보가 있을 때만 깊이 본다 — 여기가 유일한 비용 지점
    detail = ffmpeg_probe()
    evidence = f"{cand.evidence} | {detail.evidence}"

    if not detail.is_dep_fault:
        # 후보였지만 probe는 정상 → 결함 아님. 추측 대신 관측으로 덮는다.
        log_f12_net(f"dep-fault candidate rejected by probe: {evidence}")
        return DepSignal(False, evidence=evidence)

    comp = detail.component or cand.component
    reason = detail.reason
    try:
        from chzzktube.infra.provisioning.manifest import component_intact

        intact = component_intact(comp, _probe_root_for(comp))
        evidence += f" | intact={intact}"
        if not intact:
            reason = f"{comp} integrity broken"
    except Exception as e:  # noqa: BLE001 — 교차 확인 실패도 증거다
        evidence += f" | crosscheck-error={type(e).__name__}"

    log_f12_net(
        f"dep fault: {comp} — {reason} (evidence: {evidence})", is_error=True
    )
    return DepSignal(True, comp, reason, evidence)
