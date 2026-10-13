"""P3-17 — 원문 보존 + 컨테이너/코덱 정합성 (실기동 2026-09-30 03:37 캡처).

[왜 이것이 1순위인가 — 진단이 불가능했던 순간]
유저가 "다운로드 실패"라고 보고했고 F12을 올렸는데 그 안에 있던 건
딱 한 줄이었다:
    [2026-09-30 03:38:33] [ERROR] [raw] download failed → check logs (F12)
진짜 예외 원문은 **어디에도 없었다.** `downloader.report_error`가
`emit_error_standard("DL", scope, "download failed", message)`를 부르는데,
`emit_error_standard`은 `action`을 `_normalize_action()`으로 정규화하면서
표준에 없는 문자열을 **빈 문자열로 버린다.** 실측:
    >>> emit_error_standard('DL','yt','download failed',
    ...     'ERROR: [youtube] X: unable to write metadata: [Errno 22]').msg
    'download failed'
원문 60자가 사라졌다. 그래서 "왜 실패했는가"를 추적할 수 없었고,
버그의 정체를 ffprobe로 뒤늦게 찾아야 했다.

**결함 1 — 예외 원문 소실 (P0, 진단 가능성)**
`emit_error_standard`가 상세 원문을 버린다. LOGGING_POLICY §47이
"F12에 원문 보존"을 규정하는데 정작 오류 경로가 이를 지킨 적이 없다.

**결함 2 — mp4에 VP9/Opus를 밀어넣음 (P0, 산출물 자체가 손상)**
ffprobe 실측 (2026-09-30):
    같은 JavaScript…mp4   format=mp4 | video=vp9 1080x1920 | audio=opus
    Hackhub…mp4           format=mp4 | video=vp9 1920x1080 | audio=opus
포맷 선택 실측:
    yt-dlp가 616(vp09, tbr 4039kbps) + 251-2(opus, ext=webm)를 골랐다.
    그런데 `merge_output_format: "mp4"`가 **한쪽의 ext=mp4만 보고**
    mp4로 병합해 버린다. MPEG-4 계열 컨테이너는 VP9/Opus를 표준으로
    담지 않으므로 대다수 플레이어가 재생하지 못한다. 유저가 "영상 재생이
    안 된다"고 한 것이 이것이다.

    [중요 — "최고 품질"이 이르지 않은 이유]
    같은 영상에 1080p avc1(270, tbr 1430, ext=mp4)과 1080p av01(399,
    tbr 531)이 있다. yt-dlp가 616을 고른 것은 **판정이 틀리지 않았다** —
    4039kbps는 1430kbps의 2.8배다. 문제는 병합 컨테이너다. 그래서
    해법은 "포맷 선택을 깎아서 mp4에 맞추라"가 아니라
    **"비호환 코덱이면 컨테이너를 바꿔라"** 이다.

**설계 계약 — webm 폴백은 넣지 않는다**
유저 확정: "vp9면 mkv병합해. webm 은 웹전용 품질이니까 별도로 두고.
(그렇다고 mkv안되면 webm 폴백 이런거도 넣지말고)"
→ 컨테이너 폴백 체인은 **mkv까지만**이고, 그 다음은 사용자에게
   알리지 자동 확장하지 않는다. 조용히 화질/용량을 깎는 쪽이 나쁘다.
"""
from minint.foundation.diagnostics import log_emitter_service as log_emitter
from minint.pipeline.target_downloader import container as container_mod


class TestErrorDetailSurvives:
    """[결함 1] 예외 원문이 TUI/F12 어디에도 안 남는다 — P0.

    실측 재현: `emit_error_standard`가 상세 원문을 버리고 원인 한 단어로
    증발시킨다. 그러면 유저가 F12을 열어도 "왜 실패했는가"를 알 수 없다.
    """

    RAW = (
        "ERROR: [youtube] HWQz19cO2JQ: unable to write metadata: "
        "[Errno 22] Invalid argument"
    )

    def test_detail_is_not_silently_dropped(self):
        """상세 원문이 표준에 없으면 조용히 버려지지 않는다.

        [설계] 원문은 `LogEvent.detail`에 실린다. TUI용 `msg`는 55자로
        잘리는데, 거기에 원문을 넣으면 잘린 뒤를 읽을 방법이 없고
        **F12로도 안 넘어간다.** 그래서 전문은 별도 필드다.
        """
        ev = log_emitter.emit_error_standard("DL", "yt", "download failed", self.RAW)
        assert ev.detail == self.RAW, (
            f"상세 원문이 증발했다: detail={ev.detail!r} — F12에서 원인을 알 수 없다"
        )

    def test_standard_action_is_still_normalized(self):
        """[무회귀] 표준 액션은 정규화되어 spans 합이 '원인 → 액션' 형식을 유지한다."""
        ev = log_emitter.emit_error_standard(
            "DL", "yt", "network error", "check network (F12)"
        )
        assert ev.msg == "network error", (
            f"F12/파일 msg에 액션이 남았다: {ev.msg!r}"
        )
        assert "".join(t for t, _r in ev.spans) == "network error (check network (F12))", (
            f"표준 액션 정규화가 깨졌다: {ev.spans!r}"
        )

    def test_detail_goes_to_tui_and_full(self):
        """원문은 TUI에 남고, 동시에 F12에도 적재된다.

        LOGGING_POLICY §47: "TUI는 요약, F12에 원문 보존."
        원문 하나를 두 채널이 함께 보면 F12로 진단하러 갈 필요가 없다.
        """
        from minint.foundation.diagnostics import raw_log_handler as raw_log

        tui, full = [], []
        disp = raw_log._dispatcher
        with disp._lock:
            disp._concise_subs.clear()
            disp._full_subs.clear()
            disp._concise_subs.append(lambda e, s, er: tui.append(e))
            disp._full_subs.append(lambda e, s: full.append(e))
        try:
            raw_log.raw(
                "dl",
                log_emitter.emit_error_standard("DL", "yt", "download failed", self.RAW),
                to_tui=True,
            )
            raw_log.flush(timeout=1.0)
        finally:
            with disp._lock:
                disp._concise_subs.clear()
                disp._full_subs.clear()
                disp._full_events.clear()

        assert any("Invalid argument" in str(e.detail) for e in tui), (
            f"이벤트에 원문이 없다: {[(e.msg, e.detail) for e in tui]}"
        )
        assert any("Invalid argument" in str(e.detail) for e in full), (
            "F12 이벤��에 원문이 없다 — §47 위반"
        )

    def test_column_safety_is_preserved(self):
        """[무회귀] 원문이 길어도 컬럼 파괴 문자를 넣지 않는다."""
        ev = log_emitter.emit_error_standard(
            "DL", "yt", "download failed", "line1\nline2│col3\rmore"
        )
        assert "\n" not in ev.msg and "\r" not in ev.msg, (
            f"개행이 살아있다 — 로그가 컬럼을 깨뜨린다: {ev.msg!r}"
        )
        assert "│" not in ev.msg, f"열 구분자가 살아있다: {ev.msg!r}"


class TestContainerCodecCompatibility:
    """[결함 2] mp4에 VP9/Opus를 밀어넣어 재생 불가 파일을 만든다 — P0.

    실측(2026-09-30): yt-dlp가 616(vp09) + 251-2(opus) 를 골랐는데
    `merge_output_format: "mp4"`가 한쪽 ext=mp4만 보고 mp4로 병합했다.
    결과물은 ffprobe상 `format=mp4 | video=vp9 | audio=opus` — 대다수
    플레이어가 재생하지 못한다.
    """

    def test_vp9_never_merges_into_mp4(self):
        """[핵심] VP9 + Opus는 mp4에 담기지 않는다 → mkv로 병합해야 한다."""
        from minint.pipeline.target_downloader.container import resolve_merge_container

        got = resolve_merge_container(
            requested=("mp4", "mp4"),
            user_preference="mp4",
        )
        assert got == "mkv", (
            f"vp9가 mp4로 병합된다: {got!r} — 산출물이 재생 불가해진다"
        )

    def test_h264_av1_mp4_is_kept(self):
        """[무회귀] mp4 네이티브 조합은 mp4를 유지한다 (폴백 발동 금지)."""
        from minint.pipeline.target_downloader.container import resolve_merge_container

        got = resolve_merge_container(
            requested=("avc1.640028", "mp4a.40.2"),
            user_preference="mp4",
        )
        assert got == "mp4", f"mp4 네이티브 조합이 바뀌었다: {got!r}"

    def test_av1_in_mp4_is_kept(self):
        """[무회귀] AV1은 mp4 규격에 정식 포함된다(av01). 유지해야 한다."""
        from minint.pipeline.target_downloader.container import resolve_merge_container

        got = resolve_merge_container(
            requested=("av01.0.08M.08", "mp4a.40.2"),
            user_preference="mp4",
        )
        assert got == "mp4", f"AV1+mp4 조합이 mkv로 밀렸다: {got!r}"

    def test_mkv_preference_is_respected(self):
        """[무회귀] 사용자가 mkv를 골랐으면 그대로 간다."""
        from minint.pipeline.target_downloader.container import resolve_merge_container

        got = resolve_merge_container(
            requested=("vp09.00.40.08", "opus"),
            user_preference="mkv",
        )
        assert got == "mkv"

    def test_webm_is_never_auto_selected(self):
        """[사용자 확정] webm 자동 폴백 금지 — 그건 웹전용 품질이다.

        "그렇다고 mkv안되면 webm 폴백 이런거도 넣지말고"
        → 컨테이너 폴백 체인은 **mkv까지만**이다. 조용히 확장하지 않는다.
        """
        from minint.pipeline.target_downloader.container import resolve_merge_container

        for pref in ("mp4", "mkv"):
            for codec in ("vp09.00.40.08", "av01.0.12M.08", "weird_unknown"):
                got = resolve_merge_container(
                    requested=(codec, "opus"),
                    user_preference=pref,
                )
                assert got != "webm", (
                    f"webm이 자동 선택됐다 (pref={pref}, vcodec={codec}) — "
                    "사용자 확정 금지 사항"
                )


class TestContainerOptionIsHonest:
    """[사용자 요구] 설정창 컨테이너 드롭다운에 지원 코덱을 밝힌다.

    "설정창 컨테이너 선택 드롭다운에 옅은 희색으로 지원 코덱 써놓자고"
    → 사용자가 mp4를 고르기 전에 "VP9는 못 담는다"를 미리 알아야 한다.
    지금은 "mp4 (broad compatibility)"인데 실제로는 VP9/Opus를 담지 못한다.
    그 문구가 거짓말이다.
    """

    def test_mp4_option_advertises_limitation(self):
        from minint.ui.dialogs import CONTAINER_OPTIONS

        label = dict(CONTAINER_OPTIONS)["mp4"]
        assert "vp9" in label.lower() or "av1" in label.lower(), (
            f"mp4 옵션이 제약조건을 밝히지 않는다: {label!r} — "
            "'broad compatibility'가 거짓말이 된다"
        )

    def test_every_option_documents_codecs(self):
        """[2026-10-10 사용자 문구 확정] 옵션은 용도를 밝힌다.

        구 계약(전 옵션 코덱 열거)은 사용자 지정 문구로 대체됐다.
        mp4 제약 고지는 유지 — 아래 `test_mp4_option_advertises_limitation`.
        여기서는 개수·값·표시-값 분리(표시 "mp4a" → 값 "m4a")만 고정한다.
        """
        from minint.ui.dialogs import CONTAINER_OPTIONS

        assert len(CONTAINER_OPTIONS) == 3, (
            f"컨테이너 옵션 수 변경됨: {len(CONTAINER_OPTIONS)}"
        )
        assert [k for k, _v in CONTAINER_OPTIONS] == ["mkv", "mp4", "webm"]

    def test_default_container_is_mp4(self):
        """[무회귀] 기본값 계약은 config.py가 SSOT다.

        설정창 드롭다운은 mkv를 첫 항목으로 노출하지만 실제 기본값은 mp4다.
        이 불일치는 이번 작업 범위 밖이므로 **기존 계약을 고정**만 한다.
        """
        from minint.foundation import config

        assert config.default_config()["container"] == "mp4"


class TestMergeContainerIsWiredIntoOpts:
    """[통합] 컨테이너 판정이 **실제 yt-dlp 옵션**까지 도달하는가.

    순수 함수 테스트만으로는 배선을 안 해도 통과한다. `resolve_merge_container`
    가 만들어졌지만 `merge_output_format`에 안 물려도 GREEN이다 —
    그건 무효 테스트다. opts를 실제로 만들어 확인한다.
    """

    def _ctx(self, **cfg):
        from types import SimpleNamespace

        return SimpleNamespace(
            cfg=cfg,
            v_sel="auto",
            a_sel="auto",
            v_spec={},
            current_url="https://youtu.be/abcDEFghijk",
            logger=None,
        )

    def test_mp4_pref_opens_to_mkv_when_vp9_possible(self):
        """[핵심 재현] mp4 설정 + bv*+ba → mkv를 지시해야 한다.

        실기동(2026-09-30) 그대로: 순정이 616(vp9)을 골랐는데 mp4로
        병합되어 재생 불가가 됐다. 앱이 mkv를 미리 지시하면 그 자체로
        재발을 막는다.
        """
        from minint.pipeline.target_downloader.options import _make_ytdl_opts

        opts = _make_ytdl_opts(self._ctx(container="mp4"), None, "https://youtu.be/x")
        assert opts["merge_output_format"] == "mkv", (
            f"mp4가 그대로 지시된다: {opts['merge_output_format']!r} — "
            "VP9가 선택되면 재생 불가가 재발한다"
        )

    def test_mkv_pref_is_untouched(self):
        from minint.pipeline.target_downloader.options import _make_ytdl_opts

        opts = _make_ytdl_opts(self._ctx(container="mkv"), None, "https://youtu.be/x")
        assert opts["merge_output_format"] == "mkv"

    def test_audio_only_is_untouched(self):
        """[무회귀] 오디오 전용은 컨테이너 제약을 받지 않는다."""
        from minint.pipeline.target_downloader.options import _make_ytdl_opts

        opts = _make_ytdl_opts(
            self._ctx(container="mp4", audio_only=True), None, "https://youtu.be/x"
        )
        assert opts["merge_output_format"] == "mp4", (
            "오디오 전용까지 mkv로 밀렸다 — 불필요한 컨테이너 변경"
        )

    def test_real_vp9_pair_is_rejected_by_mp4(self):
        """[실측 데이터 고정] yt-dlp가 실제로 고른 조합을 그대로 넣는다."""
        ok = container_mod.container_supports(("vp09.00.40.08", "opus"), "mp4")
        assert not ok, "실제 yt-dlp 출력(616+251-2)이 mp4 호환으로 판정됐다"
        assert container_mod.container_supports(("vp09.00.40.08", "opus"), "mkv")

    def test_vp9_alone_is_enough_to_reject_mp4(self):
        """[함정 차단] **영상 코덱만** mp4를 막는다 — 오디오를 함께 뺐어야 한다.

        [왜 이 테스트가 필요한가 — 실측]
        `_merge_container_for`는 ("vp9", "opus") **둘 다** 요구한다. 그래서
        mp4 영상 허용 목록에 "vp9"만 추가(mutate)해도 `opus`가 여전히 mp4를
        막아서 폴백이 일어나고, **모든 테스트가 통과했다.** 즉 그 mutate는
        실질적으로 아무것도 못 바꿨다.
        → 진짜 계약("비디오 vp9는 mp4를 막는다")을 직접 단언해, 이 통로를
        못 열게 한다. 오디오가 어떤 값이든 결과는 같아야 한다.
        """
        assert not container_mod.container_supports(("vp09.00.40.08", "aac"), "mp4"), (
            "Opus 없이 영상 vp9만으로 mp4를 막지 못하고 있다 — "
            "오디오가 없으면 영상이 mp4에 들어간다고 판정한다"
        )
        assert not container_mod.container_supports(("vp9", "none"), "mp4"), (
            "영상만 있는 조합에서 mp4가 허용됐다"
        )

    def test_each_mp4_native_codec_is_individually_accepted(self):
        """[표 자체를 검증] 각 mp4 네이티브 코덱이 **혼자**로도 통과하는지 본다.

        [왜 항목별로 떼어내나] 표를 묶어서 검사하면 두 항목이 서로를
        가리는 경우가 생긴다. 실제로 한 번 그랬다: `_merge_container_for`는
        ("vp9","opus") **둘 다** 요구하므로, mp4 영상 목록에 "vp9"만 추가해도
        `opus`가 계속 막아서 **모든 테스트가 통과**했다. 그 mutate는 실질적으로
        아무것도 못 바꿨다.
        → 여기서는 각 조합을 단독으로 넣어 "이건 mp4에 들어간다"를 직접
        단언해, 어느 한 항목이 다른 항목을 가리는 일이 없게 한다.
        """
        for vcodec, acodec, label in [
            ("vp09.00.40.08", "aac", "vp9 + aac"),
            ("avc1.640028", "opus", "h264 + opus"),
            ("hev1.1.6.L93.B0", "aac", "h265 + aac"),
            ("av01.0.08M.08", "aac", "av1 + aac"),
        ]:
            accepted = container_mod.container_supports((vcodec, acodec), "mp4")
            if vcodec.startswith(("vp09", "vp9")) or acodec == "opus":
                assert not accepted, (
                    f"{label} 이 mp4에서 허용됐다 — VP9/Opus는 mp4 규격이 아니다"
                )
            else:
                assert accepted, f"{label} 이 mp4에서 거부됐다 — mp4 네이티브다"



