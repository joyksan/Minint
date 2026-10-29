"""analyze_formats — 분석 워커의 순수 변환부 (포맷 분리·플리 요약·피드 판정).

[왜 분리했나] `workers/analyzer.py`가 1000줄을 넘겨 워커(스레드·추출·재시도)와
순수 함수가 한 파일에 섞였다. 여기 있는 것은 네트워크·스레드·Qt가 없는
데이터 변환뿐이라 단위 테스트가 직접 본다.
"""

from minint.core.client_opts import _dedupe_by_label
from minint.core.media import (
    audio_quality_key,
    format_dropdown_label,
    get_video_codec_rank,
    keep_original_audio_only,
)
from minint.foundation.diagnostics import error_log_handler as log_error
from minint.foundation.errors import Boundary, guard

# 피드 탭 제목 — 받을 수 없는 추출 결과 (FEED 게이트).
_FEED_TAB_TITLES = frozenset({"recommended", "home"})


def _is_feed_tab(info) -> bool:
    """피드 탭 판정 — 추출 결과 필드로만 (URL 문자열 금지)."""
    try:
        if not isinstance(info, dict):
            return False
        if str(info.get("_type") or "") != "playlist":
            return False
        if str(info.get("extractor_key") or "") != "YoutubeTab":
            return False
        return str(info.get("title") or "").strip().lower() in _FEED_TAB_TITLES
    except Exception:  # noqa: BLE001 — 판정 실패 시 피드 아님
        return False


def _record_error_code(entry, ex) -> None:
    """probe 실패 코드 기록 — 발행 시점 1회 분류 (T-14).

    소비자는 코드만 읽는다 (§12-48). 성공 시 호출부가 지운다.
    """
    with guard(Boundary.NETWORK, "analyze_formats._record_error_code:39"):
        if isinstance(entry, dict):
            entry["error_code"] = log_error.classify(str(ex)).code.value


def _clear_error_code(entry) -> None:
    """치유 시 코드 제거 — stale 코드 오표시 방지."""
    with guard(Boundary.NETWORK, "analyze_formats._clear_error_code:48"):
        if isinstance(entry, dict):
            entry.pop("error_code", None)


def _summarize_playlist_entries(entries, expanded=None) -> dict:
    """재생목록 2행 팩트 — 트랙/앨범 수 + 총재생시간.

    duration 있는 항목만 합산하고, 하나라도 빠지면 근사扱い.
    전부 없으면 total_duration=None (시간 생략, 구성만).
    전개분이 있으면 멤버 시간도 합산한다 (플리 카드는 멤버 합이 총시간).
    """
    tracks = [e for e in entries if str(e.get("ie_key") or "") == "Youtube"]
    lists = [e for e in entries if str(e.get("ie_key") or "") == "YoutubeTab"]
    durs = [e.get("duration") for e in entries
            if isinstance(e.get("duration"), (int, float))]
    member_durs = []
    member_total = 0
    for vs in (expanded or {}).values():
        member_total += len(vs)
        member_durs.extend(
            v.get("duration") for v in vs
            if isinstance(v.get("duration"), (int, float)))
    all_durs = durs + member_durs
    return {
        "tracks": len(tracks),
        "lists": len(lists),
        "total_duration": int(sum(all_durs)) if all_durs else None,
        "durations_known": len(all_durs),
        "durations_total": len(tracks) + member_total,
    }


def _is_audio_candidate(fmt) -> bool:
    """비디오 없는 포맷의 오디오 후보 판정 (YouTube HLS audio-only).

    HLS 오디오 renditions(233/234)는 `vcodec='none'` + `acodec=None`
    (yt-dlp -F 표기 "unknown")이라 기존 `has_a` 판정에서 통째로
    탈락해 오디오열이 `auto` 빈 껍데기가 됐다 (YouTube 라이브 실측).
    코덱 미상은 후보에서 제외 사유가 아니다 — 스토리보드 잔재만 걷는다
    (ext `mhtml` / note `storyboard`, 렌더단 제외 규칙과 동일).
    """
    acodec = str(fmt.get("acodec") or "").strip()
    if acodec.lower() not in ("none", "", "None"):
        return True
    if str(fmt.get("ext") or "").lower() == "mhtml":
        return False
    return str(fmt.get("format_note") or "") != "storyboard"


def _split_youtube_av(formats, content_type):
    """yt-dlp 포맷 목록 → (video_rows, audio_rows). run()의 순수 변환부.

    방출점(result_ready)에서 variants로 적재한다. 내부는 dict행 유지.

    [LIVE 단일화] YouTube Live는 오디오 분리 없이 단일 컬럼화(Combined Table)로
    제공되므로 오디오행을 생성하지 않는다.
    정렬(U22 코덱 랭크)·원본 유지(U23)·라벨 중복 제거까지 포함한다.
    네트워크·스레드 없이 돌므로 단위 테스트가 직접 본다.
    """
    is_live = str(content_type).upper() == "LIVE"
    video_rows, audio_rows = [], []

    # [LIVE 오디오 코덱] 메타데이터에 명시된 오디오 코덱이 있으면 반영하고,
    # 메타데이터에 없거나 unknown이면 임의 추정 없이 정직하게 미상(-)을 유지한다.
    live_acodec = None
    if is_live:
        for f in formats or []:
            if _is_audio_candidate(f):
                raw_a = str(f.get("acodec") or "").strip()
                if raw_a and raw_a.lower() not in ("none", "unknown"):
                    live_acodec = raw_a
                    break

    for f in formats or []:
        fid, ext = f.get("format_id", "?"), f.get("ext", "?")
        vcodec, acodec = f.get("vcodec", "none"), f.get("acodec", "none")
        tbr, fps, height = (
            int(f.get("tbr") or 0),
            f.get("fps") or 0,
            f.get("height") or 0,
        )
        proto = f.get("protocol") or ""
        has_v = str(vcodec or "").strip() not in ("none", "", "None")

        if has_v:
            eff_acodec = acodec
            if is_live and (not acodec or str(acodec).strip().lower() in ("none", "unknown", "")):
                eff_acodec = live_acodec or acodec

            # 비디오 드롭다운: 비디오 정보만 (오디오 코덱 생략)
            video_rows.append(
                {
                    "id": fid,
                    "height": height,
                    "fps": fps,
                    "tbr": tbr,
                    "vcodec": vcodec,
                    "acodec": eff_acodec,
                    "proto": proto,
                    "ext": ext,
                    # [E4] 오디오 샘플레이트 — 카드 재설계 입력.
                    "asr": int(f.get("asr") or 0),
                    "label": format_dropdown_label(
                        {**f, "acodec": ""}, content_type
                    ),
                }
            )
        elif not is_live and _is_audio_candidate(f):
            audio_rows.append(
                {
                    "id": fid,
                    "abr": int(f.get("abr") or tbr or 0),
                    "acodec": acodec,
                    "ext": ext,
                    "proto": proto,
                    # [LANG] 원본 판정·태그용 — yt-dlp이 준다.
                    # 없으면 U23 휴리스틱으로 폴백한다.
                    "language": f.get("language"),
                    "language_preference": f.get(
                        "language_preference", -1),
                    # [E4] 오디오 샘플레이트 — 카드 재설계 입력.
                    "asr": int(f.get("asr") or 0),
                    "label": format_dropdown_label(f, content_type),
                }
            )

    video_rows.sort(
        key=lambda x: (
            x["height"],
            x["fps"],
            get_video_codec_rank(x["vcodec"]),
            x["tbr"],
        ),
        reverse=True,
    )
    # [U22] 코덱 랭크 우선 — opus 128k가 AAC 129k보다 위다.
    # 비트레이트만 보면 압축 효율이 좋은 코덱이 진다 (실측:
    # 140 129k AAC가 251 128k opus를 이기던 전도). yt-dlp
    # -F도 251을 최상단에 둔다. DRC 패널티는 랭크 안에 있다.
    audio_rows.sort(key=audio_quality_key, reverse=True)
    # [U23] 원본 오디오만 — itag별 최대 접미사 생존.
    audio_rows = keep_original_audio_only(audio_rows)

    video_rows = _dedupe_by_label(video_rows)
    audio_rows = _dedupe_by_label(audio_rows)
    return video_rows, audio_rows
