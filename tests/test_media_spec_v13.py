# tests/test_media_stream_spec.py (신규 계약 추가분)
"""[v4.0.0][13] 신규 스펙 줄 조판 계약.

[배경] 종전 형식은 해상도가 두 번 등장했다.
    720p25 · 193k │ AV1 (720p25) │ OPUS (143k) │ VOD (public)
                        ^^^^^^^^ 중복
그리고 format_id 가 없어서 어떤 포맷이 쓰이는지 알 수 없었다. yt-dlp CLI 처럼
ID 를 노출하되, 해상도 중복을 없애고 fps 는 살려 `[ 720p 25 ]` 로 표기한다.

[핵심] 종전 합산 비트레이트에는 **단위 함정**이 있었다. `tbr`(bps)와
`abr`(kbps)를 그냥 더해 50k+143k 를 50143 으로 계산, 143k 오디오가 143 bps로
취급됐다. 신규 형식은 각자 정규화하므로 사라진다.
"""

from minint.core.media import format_clean_stream_spec


def _spec(v, a, kind="VOD", avail="public"):
    return format_clean_stream_spec(v, a, media_kind=kind, availability=avail)


class TestNewSpecLayout:
    """[ 398  AV1  50k ]  [ 251  OPUS  143k ]  [ 720p 25 ]  VOD  (public)"""

    def test_exact_target_string(self):
        """사용자 확정 형식과 문자 단위로 일치해야 한다.

        [픽스처 정합성] yt-dlp 실측에서 #398 의 tbr 은 **51kbps** 다
        (스크린샷 `398 mp4 1280x720 25 ... 51k https av01.0.05M.08`).
        50000 으로 두면 50M 으로 표기되어 확정 형식과 어긋난다.
        """
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 51, "vcodec": "av01.0.05M.08"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        assert spec == (
            "[398 AV1 51k]  [251 OPUS 143k]"
            "  [720p 25]  VOD  (public)"
        ), f"기대 형식 불일치: {spec!r}"

    def test_no_cell_padding_spaces(self):
        """괄호 안은 공백 1칸 — 값이 또렷해야 한다.

        [사용자 확정 규격] 괄호 안은 빽빽하게(`[398 AV1 51k]`), 태그 사이는
        넉넉하게(2칸). 모노스페이스에서 괄호 안이 흩어지면 세 칸이 따로 놀아
        보였고, 고정폭 패딩은 값 앞에 공백을 쌓였다. 둘 다 여기서 막는다.
        """
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 51, "vcodec": "av01.0.05M.08"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        # 괄호와 텍스트 사이에 공백이 없어야 한다
        assert "[ 398" not in spec, f"대괄호 뒤에 공백이 있다: {spec!r}"
        assert "k ]" not in spec, f"닫는 괄호 앞에 공백이 있다: {spec!r}"
        # 셀 사이는 정확히 1칸
        assert "AV1 51k" in spec, f"코덱과 비트레이트 사이에 1칸: {spec!r}"
        assert "AV1  51k" not in spec, f"2칸 이상 벌어져 있다: {spec!r}"
        # 태그 사이는 2칸
        assert "]  [" in spec, f"태그 사이 구분은 2칸: {spec!r}"

    def test_format_ids_exposed(self):
        """ID 가 있어야 어떤 포맷이 쓰이는지 알 수 있다 (yt-dlp 친화)."""
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 50000, "vcodec": "av01.0.05M.08"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        assert "398" in spec
        assert "251" in spec

    def test_resolution_appears_exactly_once(self):
        """해상도 중복이 사라졌어야 한다 — 종전 '720p25' 이 두 번 나왔다."""
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 50000, "vcodec": "av01.0.05M.08"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        assert spec.count("720p") == 1, f"해상도 중복: {spec!r}"

    def test_fps_preserved_as_separate_token(self):
        """fps 를 버리면 720p30 과 720p60 을 구분할 수 없다."""
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 50000, "vcodec": "av01.0.05M.08"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        assert "25" in _spec(v, a)

    def test_60fps_distinguishable_from_30fps(self):
        """실무 판정 — 30fps 와 60fps 출력이 달라야 한다."""
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        v30 = [{"format_id": "x", "height": 720, "fps": 30,
                "tbr": 50000, "vcodec": "av01"}]
        v60 = [{"format_id": "x", "height": 720, "fps": 60,
                "tbr": 50000, "vcodec": "av01"}]
        assert _spec(v30, a) != _spec(v60, a)

    def test_bitrate_normalized_per_stream(self):
        """각 비트레이트를 자기 단위로 정규화해야 한다.

        [왜 합이 무의미한가] 종전에는 두 스트림을 더해 `193k` 로 표기했는데,
        비디오와 오디오의 합은 어느 하나의 화질도 말해주지 않는다. 각자
        표기해야 사람이 판단할 수 있다.
        """
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 51, "vcodec": "av01"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        assert "51k" in spec, f"비디오 51k 누락: {spec!r}"
        assert "143k" in spec, f"오디오 143k 누락: {spec!r}"
        # 합산값은 더 이상 나오지 않는다
        assert "193k" not in spec, f"합산이 남아있다: {spec!r}"

    def test_megabit_video_still_formats_as_m(self):
        """1000 kbps 이상은 M 으로 표기한다 (1080p 급은 M 단위가 읽기 쉽다)."""
        v = [{"format_id": "616", "height": 1080, "fps": 30,
               "tbr": 4039, "vcodec": "vp09.00.40.08"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        assert "4.0M" in spec, f"1080p M 표기 누락: {spec!r}"

    def test_no_legacy_pipe_columns(self):
        """종전 ' │ ' 4컬럼 형식은 더 이상 아니다."""
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 50000, "vcodec": "av01"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        assert "│" not in _spec(v, a)

    def test_missing_format_id_degrades_gracefully(self):
        """ID 가 없어도 줄이 깨지지 않아야 한다."""
        v = [{"height": 720, "fps": 25, "tbr": 50000, "vcodec": "av01"}]
        a = [{"abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        assert spec and "720p" in spec
        assert "AV1" in spec


class TestNewSpecEdgeCases:
    def test_audio_only_stream(self):
        """비디오가 없을 때 오디오만 표기 — 크래시 없이."""
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec([], a, kind="AUDIO", avail="-")
        assert "251" in spec
        assert "OPUS" in spec
        assert "143k" in spec

    def test_both_streams_empty(self):
        """완전 빈 입력에서도 조판이 성립해야 한다."""
        spec = _spec([], [], kind="VOD", avail="-")
        assert isinstance(spec, str)
        assert spec.strip()

    def test_height_variation_is_still_one_line(self):
        """해상도가 달라도 한 줄로 조판돼야 한다.

        [주의 — 고정폭 계약을 더 이상 요구하지 않는다]
        앞선 구현은 셀마다 ljust 고정폭을 적용해 720p/1080p 의 길이를 같게
        맞췄다. 그러나 그렇게 하니 값이 짧을 때마다 앞에 공백이 쌓여
        `AV1    50k` 처럼 읽혔고, 사용자가 "비트레이트 앞에 공백 더있음"
        이라고 지적했다. 확정 형식도 고정폭이 아닌 구분자 2칸 연결이다.
        따라서 **길이 일치는 더 이상 계약이 아니다.** 남기는 계약은 다음
        둘뿐이다: 해상도가 줄을 밀지 않는다, 값이 잘리지 않는다.
        """
        a = [{"format_id": "140", "abr": 128, "acodec": "opus"}]
        v_720 = [{"format_id": "1", "height": 720, "fps": 30,
                  "tbr": 2500, "vcodec": "av01"}]
        v_1080 = [{"format_id": "1", "height": 1080, "fps": 30,
                   "tbr": 2500, "vcodec": "av01"}]
        for spec in (_spec(v_720, a), _spec(v_1080, a)):
            assert "\n" not in spec, f"한 줄을 넘어선다: {spec!r}"
            assert spec.startswith("["), f"태그로 시작해야 한다: {spec!r}"
            # 마지막은 메타( VOD  (public) ) 가 오므로 닫는 대괄호가 아니다.
            assert "(public)" in spec, f"메타가 유실됐다: {spec!r}"
        # 값이 통째로 잘리지 않았는지
        assert "1080p" in _spec(v_1080, a)
        assert "720p" in _spec(v_720, a)

    def test_bitrate_width_does_not_get_padded(self):
        """비트레이트 자릿수가 달라도 **값 앞에 공백이 쌓이지 않아야** 한다.

        [계약의 방향이 바뀌었다] 종전엔 "길이 같음" 이 계약이었다. 그러나 그걸
        맞추려고 넣은 고정폭 패딩이 오히려 공백 더미를 만들어 읽기를 방해했다.
        지금 계약은 "값이 또렷함" 이다 — `143k` 앞에 3칸 이상의 공백이
        없어야 한다.
        """
        a = [{"format_id": "140", "abr": 128, "acodec": "opus"}]
        for tbr in (51, 143, 2500, 4039):
            v = [{"format_id": "398", "height": 720, "fps": 25,
                  "tbr": tbr, "vcodec": "av01"}]
            spec = _spec(v, a)
            assert "   " not in spec.replace("[ ", "["), (
                f"tbr={tbr} 에서 공백 더미: {spec!r}"
            )

    def test_media_kind_and_availability_preserved(self):
        v = [{"format_id": "1", "height": 720, "fps": 30,
              "tbr": 2500, "vcodec": "av01"}]
        a = [{"format_id": "2", "abr": 70, "acodec": "opus"}]
        spec = _spec(v, a, kind="SHORTS", avail="member")
        assert "SHORTS" in spec
        assert "member" in spec

