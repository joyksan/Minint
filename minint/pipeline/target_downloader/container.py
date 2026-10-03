##### container.py - 컨테이너 ↔ 코덱 정합성 (P3-17)
"""병합 컨테이너 결정 — **코덱이 컨테이너를 따라간다**.

[왜 이 모듈이 있는가 — 실기동 2026-09-30 03:37]

ffprobe 실측:
    같은 JavaScript…mp4   format=mp4 | video=vp9 1080x1920 | audio=opus
    Hackhub…mp4           format=mp4 | video=vp9 1920x1080 | audio=opus

포맷 선택 실측(yt-dlp, 순정):
    616    1920x1080  vp09.00.40.08  tbr=4039   ext=mp4
    251-2  (음성)     opus                    ext=webm

`merge_output_format: "mp4"`가 **한쪽의 ext=mp4만 보고** mp4로 병합했다.
MPEG-4 계열 컨테이너(ISO BMFF)는 VP9/Opus를 표준으로 담지 않으므로
대다수 플레이어가 재생하지 못한다. 유저가 "영상 재생이 안 된다"고 한 것이
이것이다. 파일 크기만 보면 5.4MB / 2.1GB로 **정상 수급**이므로
"다운로드 실패"로 보이지도 않는다.

[중요 — "최고 품질"이 이르지 않은 이유]
같은 영상에 1080p `avc1`(270, tbr=1430, ext=mp4)과 1080p `av01`
(399, tbr=531)이 있다. yt-dlp가 616을 고른 것은 **판정이 틀리지 않았다** —
4039kbps는 1430kbps의 2.8배다. 해법은 "포맷 선택을 깎아서 mp4에
맞추라"가 아니라 **"컨테이너를 코덱에 맞춘다"** 이다. 사용자가 이 방향을
명시적으로 확정했다: "616이 399보다 좋은거 맞어. vp9면 mkv병합해."

[폴백 체인은 mkv까지만 — webm 자동 폴백 금지]
사용자 확정: "webm 은 웹전용 품질이니까 별도로 두고. (그렇다고 mkv안되면
webm 폴백 이런거도 넣지말고)"
→ mkv는 모든 코덱을 담는 완전 컨테이너이므로 폴백의 끝이다. 그 다음은
**사용자에게 알리지 자동 확장하지 않는다.** 조용히 화질/용량을 깎거나
조용히 더 나쁜 컨테이너로 내리는 쪽이 정직함보다 나쁘다.
"""

# mp4(ISO BMFF) 규격이 **정식 포함**하는 영상/오디오 코덱 (계열명 기준).
#
# 영상: avc1·avc3(H.264) · hev1·hvc1·hev2(H.265) · av01(AV1) · mp4v
# 오디오: mp4a(AAC) · ac-3·ec-3(Dolby) · mp3 · alac(Apple Lossless)
# VP8/VP9는 Matroska/WebM 계열이라 mp4에 없다. Opus도 없다.
#
# [주의 — 이 목록은 계열명("_codec_family" 출력)으로 쓴다]
# 원래 코덱 문자열("avc1.640028")과 섞어 비교하면 전부 불일치한다.
# 구현 중 한 번 실제로 그랬고, 그 결과 mp4 네이티브 조합을
# "비호환"으로 오판해 mkv로 밀었다. 계층을 섞지 말 것.
_MP4_VIDEO_FAMILIES = ("h264", "h265", "av1", "mp4v")
_MP4_AUDIO_FAMILIES = ("aac", "ac3", "eac3", "mp3", "alac")

# mkv = 폴백 종착점. webm 자동 폴백은 **금지**(사용자 확정).
# mkv는 VP8/VP9/AV1 + Opus/Vorbis까지 모두 담는다 — 정의 자체가
# "모든 것을 담는다"이므로 코드에서 재현하려 들지 않는다(ADR-007 spirit).
FALLBACK_CONTAINER = "mkv"


def _codec_family(codec: str | None) -> str:
    """`vp09.00.40.08` → `vp9`, `av01.0.08M.08` → `av1`, `none` → ''.

    [왜 접두만 보는가] yt-dlp 코덱 문자열은 `이름.프로파일.레벨.…`로
    이어진다. 지수 표기(vp09 = vp9)가 섞여 있어 **일치 비교**는 놓친다.
    video.js 규칙을 그대로 따른다 — 유일하게 검증된 매핑이다.
    """
    c = str(codec or "").strip().lower()
    if not c or c == "none":
        return ""
    if c.startswith(("vp09", "vp9")):
        return "vp9"
    if c.startswith("vp8"):
        return "vp8"
    if c.startswith("av01") or c == "av1":
        return "av1"
    if c.startswith(("avc1", "avc3", "h264")):
        return "h264"
    if c.startswith(("hev1", "hvc1", "hev2", "h265")):
        return "h265"
    if c.startswith("mp4v"):
        return "mp4v"
    if c.startswith("mp4a") or c == "aac":
        return "aac"
    if c.startswith("opus"):
        return "opus"
    if c.startswith("vorbis"):
        return "vorbis"
    if c.startswith(("ac-3", "ac3")):
        return "ac3"
    if c.startswith(("ec-3", "eac3")):
        return "eac3"
    if c.startswith("mp3") or c == "mpeg":
        return "mp3"
    if c.startswith("alac"):
        return "alac"
    return c


def container_supports(requested: tuple[str | None, str | None],
                       container: str) -> bool:
    """`requested=(vcodec, acodec)` 조합을 `container`가 담을 수 있는가.

    [모르는 코덱은 보수적으로] 표에 없는 코덱은 **담는다고 가정하지
    않는다.** webm처럼 쓸 수 없는 컨테이너에 밀어넣는 사고가 원인이므로
    "모르면 비호환"이 안전한 기본값이다. mkv는 예외적으로 관대하다
    (모든 코덱을 담는 게 정의 자체이므로).
    """
    c = str(container or "").strip().lower()
    if c == "mkv":
        # [mkv = 폴백 종착점] 정의상 전 코덱을 담는다. 여기서 막으면
        # "mkv도 안 되면?"라는 금지된 폴백이 열린다.
        return True
    if c == "mp4":
        # [_codec_family가 이미 정규화했으므로 정규화된 이름으로 비교한다.
        #  원래 문자열(avc1.640028)과 섞어 비교하면 전부 False가 된다 —
        #  이 버그가 한 번 실제로 있었다.]
        table_v, table_a = _MP4_VIDEO_FAMILIES, _MP4_AUDIO_FAMILIES
    elif c == "webm":
        table_v, table_a = ("vp8", "vp9", "av1"), ("opus", "vorbis")
    else:
        # 모르는 컨테이너는 webm급 보수 판정으로 보낸다(조용한 성공 금지).
        table_v, table_a = ("vp8", "vp9", "av1"), ("opus", "vorbis")

    vcodec, acodec = requested
    vf, af = _codec_family(vcodec), _codec_family(acodec)
    if vf and vf not in table_v:
        return False
    if af and af not in table_a:
        return False
    return True


def resolve_merge_container(requested: tuple[str | None, str | None],
                           user_preference: str) -> str:
    """최종 병합 컨테이너를 정한다 — **mkv까지만** 폴백한다.

    [미리 돌파되는 지점]
    이 함수는 **병합이 일어나기 전**에 컨테이너를 확정하는 용도다.
    `requested`는 yt-dlp가 `extract_info(download=True)`로 **선택한**
    포맷에서 온다. 그런데 그 시점에는 아직 **다운로드 전**이라 선택 결과
    (`info['requested_formats']`)를 미리 볼 수 없다.

    → 그래서 이 모듈은 두 자리에서 쓴다:
      1. **다운로드 후** 산출물 검증(재생 불가 탐지·경고)
      2. **yt-dlp opts 구성 시** 컨테이너를 mkv로 미리 열어두기
    (2)가 실제로는 유일한 경로다. VP9/Opus를 고를 가능성이 있는 조합이면
    애초에 mp4를 지시하지 않고 mkv를 지시한다.被判자가 세는 게 아니라
    **규칙으로 미리 정한다** — 이게 순정 위임과 양립하는 지점이다.
    """
    pref = str(user_preference or "mp4").strip().lower()
    if container_supports(requested, pref):
        return pref
    # [폴백 1단계 — 마지막] webm은 넣지 않는다(사용자 확정).
    if container_supports(requested, "mkv"):
        return "mkv"
    # mkv는 정의상 전 코덱을 담으므로 여기로 온다는 것은 판정 데이터가
    # 부실하다는 뜻이다. 조용히 webm으로 내려가지 않고 **mkv를 준다.**
    return "mkv"


__all__ = [
    "container_supports",
    "resolve_merge_container",
]
