"""yt-dlp --newline 진행줄 파서 (W-9: 운영 호출 0 → 테스트 명세로 이전).

원본: minint/infra/ytdlp/runner_service.py (C-DEAD-CORE에서 이동).
순수 파서 + 단위 테스트 전용 — 운영 경로는 progress hook을 쓴다.
"""
from __future__ import annotations

import re

# ── 진행 출력 파싱 (--newline) ───────────────────────────────────────
# [실측 2026-09-29 — 실제 yt-dlp 출력에서 확인한 형식]
#   [download] Destination: /tmp/x/aqz-KE-bpKQ.mp4
#   [download]   0.0% of   27.20MiB at  Unknown B/s ETA Unknown
#   [download]   0.1% of   27.20MiB at    4.71MiB/s ETA 00:05
#   [download] 100% of   27.20MiB in 00:07
#   [Merger]    Merging formats into "out.mp4"
#
# [왜 숫자보다 **비율**로 다시 구하는가]
# yt-dlp가 `4.71MiB/s`를 **사람이 읽는 문자열**로 준다. 바이트로 바꾸려면
# 단위 파싱이 필요하고( KiB/MiB/GiB ), 단위가 바뀔 때마다 오차가 생긴다.
# 이미 `0.1% of 27.20MiB`가 있으므로 **total × pct**가 더 정확하고
# 단위 해석 실패 여지가 없다. 총량만 단위를 해석한다.
#
# [Unknown 처리 — 실측에서 실제로 나온다]
# 시작 직후 몇 줄은 `at Unknown B/s ETA Unknown`이 나온다. 이를 0으로
# 고정하면 "속도가 0으로 표시"되고, today 확정한 **속도 절단 없음** 규칙이
# 깨진다(잘못된 숫자를 보여주는 게 정직한 것보다 나쁘다). 그래서
# None으로 두고 소비자가 "확인 중"으로 표시하게 한다.
_PCT_RE = re.compile(r"^\s*([\d.]+)%\s+of\s+(\S+)")
_TOTAL_RE = re.compile(r"^\s*([\d.]+)%\s+of\s+([\d.]+)\s*([KMGT]?i?B)\b")
_SPEED_RE = re.compile(r"at\s+([\d.]+)\s*([KMGT]?i?B)/s")
_ETA_RE = re.compile(r"ETA\s+(\d+):(\d+)")
_UNITS = {"B": 1, "KB": 1000, "KIB": 1024, "MB": 1000**2, "MIB": 1024**2,
          "GB": 1000**3, "GIB": 1024**3, "TB": 1000**4, "TIB": 1024**4}


def _to_bytes(value: float, unit: str) -> int:
    """`27.20` + `MiB` → 바이트. 알 수 없는 단위는 0(호출부가 방어)."""
    return int(value * _UNITS.get(unit.upper(), 0))


def parse_progress_line(line: str) -> dict | None:
    """`--newline` 한 줄 → 기존 `progress_hooks`가 받던 `d` 딕셔너리.

    [반환] 진행 줄이 아니면 None. 소비자는 "무시"만 하면 된다.
    [목적] `progress_emitter.hook(ctx, d)`가 **변경 없이** 받게 한다.
    """
    if not line or not line.startswith("[download]"):
        return None
    body = line[len("[download]"):].strip()
    if body.startswith("Destination:"):
        return None  # 파일 경고 — 진행이 아니다

    m = _TOTAL_RE.match(body)
    if not m:
        return None
    pct = float(m.group(1))
    total = _to_bytes(float(m.group(2)), m.group(3))
    if total <= 0:
        return None

    # [비율로 역산] 단위 해석이 한 번으로 끝나고, 표시용 %와 정확히 일치한다.
    done = int(total * pct / 100.0)

    sp = _SPEED_RE.search(body)
    speed = _to_bytes(float(sp.group(1)), sp.group(2)) if sp else None

    ep = _ETA_RE.search(body)
    eta = (int(ep.group(1)) * 60 + int(ep.group(2))) if ep else None

    finished = pct >= 100.0
    return {
        "status": "finished" if finished else "downloading",
        "downloaded_bytes": total if finished else done,
        "total_bytes": total,
        "total_bytes_estimate": total,
        "speed": speed,          # None = 아직 측정 전 (Unknown)
        "eta": eta,              # None = 산출 불가 (Unknown)
        "filename": "",          # Destination 줄을 따로 봤어야 한다
        "_percent": pct,
    }


def batch_percent(current, prev=None) -> float:
    """배치 전체 기준 진행률 — **단조 증가**를 보장한다.

    [왜 파일별로 계산하면 안 되는가 — 실측 2026-09-29]
    yt-dlp은 `401+251`(영상+오디오)을 **순차**로 받는다. 파일마다
    `total_bytes`가 다르므로 파일별 게이지는 두 번째 파일에서 다시 0부터
    시작한다:
        f401  99.0% of  679.44MiB
        f251  82.2% of    9.73MiB   ← 99%에서 82%로 **후퇴**
    사용자는 "되돌아갔다"고 본다. 실제로는 진행이 줄지 않았는데 **표현**이
    틀렸다.

    [왜 prev_done을 prev_total로 잡는가 — 핵심]
    yt-dlp의 마지막 틱이 `99.0%`로 끝나고 `100%`를 찍기 전에 다음 파일로
    넘어가는 경우가 있다. 그래서 **이전 파일이 있다는 사실 자체가
    "그 파일은 끝났다"는 증거**다. prev_done을 그대로 쓰면 99.0 → 99.2로
    미세하게나마 **아직 후퇴**한다(수학적으로 보장되지 않는다).
    prev_done = prev_total로 정규화하면 후퇴가 원천 차단된다.

    ```
    f401 완료(99.0% 틱 후 종료): prev = (679.44, 679.44)
    f251 진행(8.0 of 9.73): (679.44+8.0) / (679.44+9.73) = 99.7%
    ```
    `prev`가 없으면 파일 1개이므로 기존과 같다(회귀 없음).
    """
    cur_done, cur_total = current
    if prev is None:
        total = cur_total or 0
        return round(cur_done / total * 100.0, 1) if total > 0 else 0.0
    # [핵심] prev가 있다는 건 그 파일이 끝났다는 뜻 — done을 total로 맞춘다.
    prev_total = prev[1]
    total = prev_total + cur_total
    if total <= 0:
        return 0.0
    return round((prev_total + cur_done) / total * 100.0, 1)
