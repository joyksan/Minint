"""분석 카드 고정폭 — 분석별 최대폭 (실측 수정 3b).

[계약]
- 카드 열폭은 현재 분석의 `v_list`·`a_list` 전체에서 계산한다.
  같은 분석 내에서는 무엇을 골라도 열이 흔들리지 않는다.
- `HE-AAC v1`(8자)·`139-drc`(7자) 같은 실측치가 기존 상수
  (acodec 4 등)를 넘겨도, 폭이 따라가므로 요동이 없다.
- 기본값(폭 미지정)은 기존 상수와 동일 — 기존 테스트 불변.
"""

V_LIST = [
    {"id": "399", "format_id": "399", "height": 1080, "fps": 30,
     "vcodec": "av01", "tbr": 3200},
]
A_LIST = [
    {"id": "251", "format_id": "251", "acodec": "opus", "abr": 160,
     "asr": 48000},
    {"id": "139-drc", "format_id": "139-drc", "acodec": "mp4a.40.5",
     "abr": 48, "asr": 22050},
]


def _line(spans):
    return "".join(text for text, _role in spans)


def test_widths_cover_longest_codec_and_id():
    from minint.core.media import card_field_widths

    widths = card_field_widths(V_LIST, A_LIST)
    assert widths["acodec"] >= len("HE-AAC v1"), widths
    assert widths["ids"] >= len("(399·139-drc)"), widths


def test_kind_column_stable_across_selections():
    """OPUS 선택 ↔ HE-AAC 선택 — KIND 열 시작점이 같다."""
    from minint.core.media import card_field_widths, format_analysis_card_spans

    widths = card_field_widths(V_LIST, A_LIST)
    line_opus = _line(format_analysis_card_spans(
        V_LIST, A_LIST[:1], media_kind="SHORTS",
        availability="public", widths=widths,
    ))
    line_heaac = _line(format_analysis_card_spans(
        V_LIST, A_LIST[1:], media_kind="SHORTS",
        availability="public", widths=widths,
    ))
    assert "HE-AAC v1" in line_heaac
    assert line_opus.index("SHORTS") == line_heaac.index("SHORTS"), (
        f"\n{line_opus}\n{line_heaac}"
    )


def test_default_widths_unchanged():
    """폭 미지정 시 기존 상수 — 기존 테스트·호출부 불변."""
    from minint.core.media import format_analysis_card_spans

    line = _line(format_analysis_card_spans(V_LIST, A_LIST[:1]))
    assert "OPUS" in line


CHZZK_LIST = [
    {"id": "1080p/hdntl=exp=1791427164~acl=abc%2F*~data=hdntl~hmac=zzz",
     "format_id": "1080p/hdntl=exp=1791427164~acl=abc%2F*~data=hdntl~hmac=zzz",
     "height": 1080, "fps": 30, "vcodec": "avc", "tbr": 8400},
]


def test_short_display_id_rules():
    from minint.core.media import short_display_id

    assert short_display_id("1080p/hdntl=exp=1&mac=2") == "1080p"
    assert short_display_id("https://b01-x.example/glive/abc") == "https://b01-x.ex…"
    assert short_display_id("PD_1080P_1920_8000_192") == "PD_1080P_1920_8000_192"
    assert short_display_id("399") == "399"


def test_chzzk_long_id_card_stays_compact():
    """치지직 장문 ID — 카드에 원문이 통째로 나오지 않는다."""
    from minint.core.media import card_field_widths, format_analysis_card_spans

    widths = card_field_widths(CHZZK_LIST, [])
    line = _line(format_analysis_card_spans(
        CHZZK_LIST, [], media_kind="LIVE", widths=widths,
    ))
    assert "hdntl" not in line
    assert "(1080p)" in line


def test_base_format_id_retained_but_not_used_for_display():
    """[C] 접미사 제거 함수는 남기되 **표시에서 제외**한다 (실측 2026-10-08).

    [U24 계약의 정정 — §3-9 근거 기록]
    U24는 카드에 `251-1`→`251` 단축을 붙였다. 근거는 "원본 필터 후 itag당
    1행이라 접미사가 소음"이었다. 실측(2026-10-07 23:22 화면기록)에서 이
    근거가 유튜브에는 **성립하지 않음**이 드러났다 — 표의 행은 하나인데
    **표가 접미사를 붙여 표시**한다(`251-21`). 결과는 카드 `(401·251)` ·
    표 `251-21` · 완료줄 `[244+251-21]`로 SAME 포맷이 세 갈래.

    카드와 표 중 하나는 반드시 틀린다. 카드가 틀렸고(표에 없는 ID를 제시),
    표가 옳았다 — 표가 곧 매칭 기준(완료줄은 원본 ID가 나간다).
    → 표시에서 접미사 제거를 접는다. 함수는 치지직 ID 정리에 쓰려면 되돌린다.

    살아있는 계약: 카드·표·완료줄이 **같은 문자열**을 본다.
    """
    from minint.core.media import base_format_id, short_display_id

    assert base_format_id("251-1") == "251"
    assert base_format_id("251-20") == "251"
    assert base_format_id("251-drc") == "251-drc"
    assert base_format_id("251") == "251"
    assert base_format_id("PD_1080P_1920_8000_192") == "PD_1080P_1920_8000_192"
    assert base_format_id("hls-1080p") == "hls-1080p"
    # 표시 단축은 **URL만** 한다 — 접미사는 매칭 기준이므로 보존.
    assert short_display_id("251-0") == "251-0"
    assert short_display_id("251-21") == "251-21"


def test_picker_column_width_matches_rendered_id():
    """[C 2차 결함] 오디오 열 폭이 렌더 문자열과 일치해야 한다.

    `_dual_audio_cells`가 `251`로 폭을 재고 렌더는 `251-21`을 쓰면
    ID 열이 3자 넘쳐 다음 열이 밀린다. 폭 산출과 렌더가 같은 출처를 쓴다.
    """
    from minint.core.media_tables import _dual_audio_cells, picker_dual_widths
    from minint.ui.components.format_picker_overlay import FormatRow

    a_rows = [FormatRow(id="251-21", bitrate="123k", codec="OPUS", ext="webm")]
    _vw, aw = picker_dual_widths([], a_rows)
    assert aw[0] >= len("251-21")
    assert _dual_audio_cells(a_rows[0])[0] == "251-21"


def test_card_and_picker_show_same_id_for_youtube_audio():
    """[C — 실측 2026-10-08] 표시 ID가 카드↔표↔완료줄 사이에서 갈라진다.

    [실측] 화면기록 2026-10-07 23:22 — 카드 `(401·251)` · 표 `251-21` ·
    완료줄 `[244+251-21]`. 같은 포맷이 세 갈래로 보인다.

    [근본] `base_format_id`가 숫자 접미사를 **무조건** 벗긴다. U24의 근거는
    "치지직은 원본 필터 후 itag당 1행이라 접미사가 소음"이었는데, 유튜브는
    표에 `251-21` 행 하나뿐이고 **표는 접미사를 붙여 표시한다**. 그러니
    카드가 표에 없는 ID(`251`)를 보여준다 — §12-48(표시 ID ≠ 매칭 ID)의
    반대 방향. 카드가 유일하게 잘못 말하고 있다.

    [해법] 벗김이 아니라 **표도 같은 ID를 쓰게** 맞춘다. 표시 단일 출처를
    `_display_id()` 하나로 두고 카드·표가 함께 부른다. 어느 쪽이 옳은 표기
    이든 일관성이 확보되고(핵심), 매칭은 계속 원본 ID로 한다.
    """
    from minint.core.media import _display_id
    from minint.ui.components.format_picker_overlay import FormatRow

    row = FormatRow(id="251-21", bitrate="123k", codec="OPUS", ext="webm")
    assert _display_id(row) == "251-21"
    assert _display_id("251-21") == "251-21"
    # 치지직 슬래시 ID는 URL 분기가 소유한다 (기존 계약 유지).
    assert _display_id("1080p/hdntl=exp=1&mac=2") == "1080p"
    assert _display_id("PD_1080P_1920_8000_192") == "PD_1080P_1920_8000_192"


def test_display_id_matches_download_selector():
    """[C] 표시 ID가 매칭 ID다 — 카드의 ID로 그 포맷이 선택돼야 한다."""
    from minint.core.media import _display_id

    # 표에 보이는 ID = 완료줄에 나오는 ID = yt-dlp이 받는 ID
    shown = _display_id("251-21")
    assert "251-21" in f"244+{shown}"


def test_cleanup_escapes_glob_metachars_in_title(tmp_path):
    """[D — 실측 2026-10-08] 제목에 `[` `]`가 있으면 .part가 남는다.

    [실측] 화면기록 2026-10-07 Downloads 폴더에
    `[26.10.01] 고인물을 이갈게...즈] [xfjwwR_SNYM].f399.mp4.part` 241.2MB가
    어제로부터 남아 있었다. 어제 그 영상을 **취소**했다 — `cleanup_temp_files`는
    호출됐는데 못 지웠다.

    [근본] glob 패턴에 `[...]`가 그대로 실린다. glob은 그걸 **문자 클래스**로
    해석해(`[xfjwwR_SNYM]` = x/f/j/w/R/S/N/Y/M 중 한 글자) 패턴이 실제
    경로와 영영 안 맞아 0건이 나온다. 취소 = 가장 많이 쓰고 가장 조용히
    실패하는 경로였다.

    → `glob.escape()`로 패턴을 리터럴화한다.
    """
    import os

    from minint.foundation.file_utils import cleanup_temp_files

    title = "[26.10.01] 고인물을 이갈게...즈] [xfjwwR_SNYM]"
    frag = tmp_path / f"{title}.f399.mp4.part"
    final = tmp_path / f"{title}.mp4"
    frag.write_bytes(b"x" * 10)
    final.write_bytes(b"y" * 10)

    cleanup_temp_files(str(frag))

    assert not frag.exists(), (
        f"취소한 조각이 남았다 — glob이 제목의 [ ]를 문자클래스로 해석: {list(tmp_path.iterdir())}"
    )
    assert final.exists(), "완성 파일까지 지웠다 — 조각만 지워야 한다"
    assert os.listdir(tmp_path) == [f"{title}.mp4"]


def test_cleanup_still_handles_plain_titles(tmp_path):
    """[D] 메타문자 없는 제목 — 종전 동작 유지 (회귀 방어)."""
    from minint.foundation.file_utils import cleanup_temp_files

    plain = tmp_path / "simple title [x] f251.webm"
    frag = tmp_path / "simple-title.f399.mp4.part"
    plain.write_bytes(b"x")
    frag.write_bytes(b"y")
    cleanup_temp_files(str(frag))
    assert not frag.exists()
    assert plain.exists()


def test_cleanup_removes_frag_and_orphan_streams(tmp_path):
    """T5 — 취소 잔여: `-Frag` 조각 + 미병합 `.fNNN` 고아. 완성물은 유지."""
    from minint.foundation.file_utils import cleanup_temp_files

    base = "Rubato [2BgWMrUaUM]"
    part = tmp_path / f"{base}.webm.part"
    frag = tmp_path / f"{base}.webm.part-Frag3"
    ytdl = tmp_path / f"{base}.webm.ytdl"
    orphan = tmp_path / "Other [487xVmGPDjA].f616.mp4"
    done_mp3 = tmp_path / "Done [abcDEF12345].mp3"
    for f in (part, frag, ytdl, orphan, done_mp3):
        f.write_bytes(b"x" * 10)

    cleanup_temp_files(str(part))
    left = {p.name for p in tmp_path.iterdir()}
    assert f"{base}.webm.part" not in left
    assert f"{base}.webm.part-Frag3" not in left
    assert f"{base}.webm.ytdl" not in left
    assert done_mp3.name in left, "완성 mp3까지 지웠다"

    cleanup_temp_files(str(tmp_path / "Other [487xVmGPDjA].f251.webm.part"))
    left = {p.name for p in tmp_path.iterdir()}
    assert "Other [487xVmGPDjA].f616.mp4" not in left, "미병합 고아 잔류"
    assert done_mp3.name in left
