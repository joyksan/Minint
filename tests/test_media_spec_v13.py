# tests/test_media_spec_v13.py (E4 계약으로 전환)
"""[E4 A안] 고정폭 분석 카드 조판 계약.

[v4.0.0][13] 태그 규격에서 E4 카드 규격으로 전환:
`▪ 1080p30  AV1  3.2M · OPUS 135k  (399·251)  VOD (public)`.
고정 구간 열 고정 + ID 노출 + fps 보존 + 개별 BR 정규화는 유지된다.
"""

from minint.core.media import format_analysis_card


def _spec(v, a, kind="VOD", avail="public"):
    return format_analysis_card(v, a, media_kind=kind, availability=avail)


class TestNewSpecLayout:
    """E4 A안 고정폭 카드."""

    def test_exact_target_string(self):
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 51, "vcodec": "av01.0.05M.08"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        assert spec == (
            "▪ 720p25   VOD  AV1  51k   · OPUS 143k (398·251)"
        ), f"기대 형식 불일치: {spec!r}"

    def test_fixed_columns_align_across_resolutions(self):
        """해상도가 달라도 고정 구간 열이 어긋나지 않는다 (E4 핵심)."""
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        v_720 = [{"format_id": "398", "height": 720, "fps": 25,
                  "tbr": 51, "vcodec": "av01"}]
        v_1080 = [{"format_id": "616", "height": 1080, "fps": 30,
                   "tbr": 4039, "vcodec": "vp09"}]
        s720, s1080 = _spec(v_720, a), _spec(v_1080, a)
        # IDs 시작 열이 같다 — 고정 구간의 증명.
        assert s720.index("(") == s1080.index("("), (s720, s1080)

    def test_format_ids_exposed(self):
        """ID 가 있어야 어떤 포맷이 쓰이는지 알 수 있다 (yt-dlp 친화)."""
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 50000, "vcodec": "av01.0.05M.08"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        assert "398" in spec
        assert "251" in spec

    def test_resolution_appears_exactly_once(self):
        """해상도 중복이 없다."""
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
        """각 비트레이트를 자기 단위로 정규화해야 한다."""
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 51, "vcodec": "av01"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        spec = _spec(v, a)
        assert "51k" in spec, f"비디오 51k 누락: {spec!r}"
        assert "143k" in spec, f"오디오 143k 누락: {spec!r}"
        assert "193k" not in spec, f"합산이 남아있다: {spec!r}"

    def test_megabit_video_still_formats_as_m(self):
        """1000 kbps 이상은 M 으로 표기한다."""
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

    def test_asr_slot_keeps_width(self):
        """같은 형태 행끼리 ID 괄호 열이 고정된다 (A안 폭 고정).

        [2026-10-09] 구 assert는 avail 괄호(`VOD (public)`의 `(`)를 재고
        있었다 — 가용성 폐지로 드러남. asr 없는 행은 U17 빈열 제거로
        ID 괄호가 당겨지므로, 동일 형태(asr 있음) 행끼리 비교한다.
        """
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 51, "vcodec": "av01"}]
        a_asr = [{"format_id": "251", "abr": 143, "acodec": "opus", "asr": 48000}]
        v2 = [{"format_id": "399", "height": 1080, "fps": 60,
               "tbr": 9000, "vcodec": "av01"}]
        assert _spec(v, a_asr).index("(") == _spec(v2, a_asr).index("(")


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
        """해상도가 달라도 한 줄로 조판돼야 한다."""
        a = [{"format_id": "140", "abr": 128, "acodec": "opus"}]
        v_720 = [{"format_id": "1", "height": 720, "fps": 30,
                  "tbr": 2500, "vcodec": "av01"}]
        v_1080 = [{"format_id": "1", "height": 1080, "fps": 30,
                    "tbr": 2500, "vcodec": "av01"}]
        for spec in (_spec(v_720, a), _spec(v_1080, a)):
            assert "\n" not in spec, f"한 줄을 넘어선다: {spec!r}"
            assert spec.startswith("▪"), f"쐐기로 시작해야 한다: {spec!r}"
            assert "(public)" not in spec, f"가용성 표기가 남았다: {spec!r}"
        assert "1080p" in _spec(v_1080, a)
        assert "720p" in _spec(v_720, a)

    def test_media_kind_preserved_availability_dropped(self):
        """[2026-10-09] 종류는 남고 가용성 표기는 폐지 — 제한은 팝업+에러가 알린다."""
        v = [{"format_id": "1", "height": 720, "fps": 30,
               "tbr": 2500, "vcodec": "av01"}]
        a = [{"format_id": "2", "abr": 70, "acodec": "opus"}]
        spec = _spec(v, a, kind="SHORTS", avail="member")
        assert "SHORTS" in spec
        assert "member" not in spec
        assert "(public)" not in _spec(v, a, kind="VOD", avail="public")


class TestAudioOnlyCard:
    """[A-1] 오디오 전용행 — 비디오는 보여주지 않고 KIND는 유지."""

    def _spans(self, v, a, kind="VOD", audio_only=True):
        from minint.core.media import format_analysis_card_spans

        return format_analysis_card_spans(
            v, a, media_kind=kind, availability="public",
            audio_only=audio_only,
        )

    def test_audio_only_line_text(self):
        v = [{"format_id": "401", "height": 2160, "fps": 60,
              "tbr": 9000, "vcodec": "av01"}]
        a = [{"format_id": "251", "abr": 141, "acodec": "opus", "asr": 48000}]
        line = "".join(t for t, _r in self._spans(v, a))
        assert line == "▪ AUDIO ONLY  VOD  · OPUS 141k · 48kHz (251)", f"{line!r}"

    def test_audio_only_keeps_gold_roles_and_kind(self):
        from minint.ui.theme import LOG_COLOR_KIND_AUDIOONLY

        v = [{"format_id": "401", "height": 2160, "fps": 60,
              "tbr": 9000, "vcodec": "av01"}]
        a = [{"format_id": "251", "abr": 141, "acodec": "opus"}]
        spans = self._spans(v, a, kind="SHORTS")
        by_role: dict = {}
        for text, role in spans:
            by_role.setdefault(role, []).append(text)
        gold = "".join(by_role.get("kind_audioonly", []))
        assert "▪" in gold and "AUDIO ONLY" in gold, f"{spans!r}"
        assert any("SHORTS" in t for t, r in spans if r == "kind_shorts"), f"{spans!r}"
        assert LOG_COLOR_KIND_AUDIOONLY.upper() == "#A9B1D6"

    def test_audio_only_hides_video_id(self):
        v = [{"format_id": "401", "height": 2160, "fps": 60,
              "tbr": 9000, "vcodec": "av01"}]
        a = [{"format_id": "251", "abr": 141, "acodec": "opus"}]
        line = "".join(t for t, _r in self._spans(v, a))
        assert "401" not in line and "2160p" not in line and "AV1" not in line

    def test_default_stays_video_card(self):
        """기본값(False)은 기존 비디오 카드 — 회귀 방지."""
        v = [{"format_id": "398", "height": 720, "fps": 25,
               "tbr": 51, "vcodec": "av01.0.05M.08"}]
        a = [{"format_id": "251", "abr": 143, "acodec": "opus"}]
        assert "720p25" in _spec(v, a)
        assert "Audio only" not in _spec(v, a)
