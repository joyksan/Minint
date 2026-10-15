### test_task_card_text.py - 콘솔 네이티브 태스크 카드 조판 단위 테스트
"""규격 원본: tasks/preview/task_button_proposal.html (ASCII 7버튼 확정안).

- 5대 상태별 4행 문자열·버튼 슬롯·클릭 구간·무반응 집합을 고정한다.
- 게이지 바는 정본(`_log_bar`)과 동일함을 단언한다 (복제 방지).
- spans는 join하면 행 문자열과 일치해야 한다 (색 어긋남 방지).
"""
from __future__ import annotations

from minint.core.task_model import DownloadTask, TaskState
from minint.foundation.diagnostics.log_emitter_service import _log_bar
from minint.media.variant import variants_from_lists
from minint.ui.task_card_batch import (
    batch_button_zones,
    batch_card_spans,
    batch_hit,
    render_batch_card,
)
from minint.ui.task_card_text import (
    BAR_WIDTH,
    TUI_PREFIX,
    button_zones,
    card_spans,
    display_id,
    noop_actions,
    render_buttons,
    render_task_card,
    toggle_action,
    toggle_glyph,
)


def _task(**kwargs) -> DownloadTask:
    base = {
        "url": "https://youtu.be/k9Xm2P80aL",
        "task_id": "k9Xm2P80aL",
        "platform": "YOUTUBE",
        "author": "Studio 4SHOP",
        "title": "지하 70m 승강장의 기묘한 역 도아이역",
        "resolution": "1080p60",
        "kind": "VOD",
        "vcodec": "AV1 2.8M",
        "acodec": "OPUS 128k",
        "format_id": "401+251",
    }
    base.update(kwargs)
    return DownloadTask(**base)


class TestDisplayId:
    def test_youtube_urls_resolve_to_video_id(self) -> None:
        t = _task(url="https://youtu.be/dQw4w9WgXcQ", task_id="task_deadbeef")
        assert display_id(t) == "dQw4w9WgXcQ"
        t2 = _task(
            url="https://www.youtube.com/watch?v=dQw4w9WgXcQ", task_id="task_deadbeef"
        )
        assert display_id(t2) == "dQw4w9WgXcQ"

    def test_path_id_fallback(self) -> None:
        t = _task(url="https://chzzk.naver.com/video/9999", task_id="task_deadbeef")
        assert display_id(t) == "9999"

    def test_unparseable_falls_back_to_task_id(self) -> None:
        t = _task(url="not a url at all !!!", task_id="task_deadbeef")
        assert display_id(t) == "task_deadbeef"

    def test_l3_shows_display_id(self) -> None:
        t = _task(url="https://youtu.be/dQw4w9WgXcQ", task_id="task_deadbeef")
        t.state = TaskState.READY
        assert "[dQw4w9WgXcQ]" in render_task_card(t)[2]


class TestSpecCodecs:
    def test_composes_from_format_lists(self) -> None:
        import re

        t = _task()
        t.variants = variants_from_lists([{"format_id": "401", "vcodec": "av01.0.08M.08", "vbr": "2.8M"}], [{"format_id": "251", "acodec": "opus", "abr": "128k"}])
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        line = render_task_card(t)[1]
        assert re.search(r"AV1\s+2\.8M\s+·\s+OPUS\s+128k\s+\(401\+251\)$", line)

    def test_selected_wins_over_first(self) -> None:
        import re

        t = _task()
        t.variants = variants_from_lists([
            {"format_id": "401", "vcodec": "avc1.640028", "vbr": "2.8M"},
            {"format_id": "399", "vcodec": "av01", "vbr": "1.3M"},
        ], [])
        t.selected_v_id = "399"
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        line = render_task_card(t)[1]
        assert re.search(r"AV1\s+1\.3M", line)
        assert "(399)" in line

    def test_selected_ids_win_over_stale_format_id(self) -> None:
        t = _task()
        t.variants = variants_from_lists([
            {"format_id": "401", "vcodec": "av01", "vbr": "2.8M"},
            {"format_id": "303", "vcodec": "avc1", "vbr": "1.3M"},
        ], [
            {"format_id": "251", "acodec": "opus", "abr": "128k"},
            {"format_id": "249-drc", "acodec": "opus", "abr": "45k"},
        ])
        t.format_id = "401+251"
        t.selected_v_id = "303"
        t.selected_a_id = "249-drc"
        t.vcodec = ""
        t.acodec = ""
        line = render_task_card(t)[1]
        assert "(303+249-drc)" in line
        assert "(401+251)" not in line

    def test_asr_chunk_included(self) -> None:
        t = _task()
        t.variants = variants_from_lists([{"format_id": "401", "vcodec": "av01", "vbr": "2.8M"}], [{"format_id": "251", "acodec": "opus", "abr": "128k", "asr": 48000}])
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        assert "48kHz" in render_task_card(t)[1]

    def test_columns_stable_across_selection(self) -> None:
        t = _task()
        t.variants = variants_from_lists([
            {"format_id": "401", "vcodec": "av01", "vbr": "2.8M", "height": 2160, "fps": 60},
            {"format_id": "399", "vcodec": "av01", "vbr": "359k", "height": 720, "fps": 30},
        ], [{"format_id": "251", "acodec": "opus", "abr": "128k", "asr": 48000}])
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        l1 = render_task_card(t)[1]
        t.selected_v_id = "399"
        l2 = render_task_card(t)[1]
        assert l1.index("·") == l2.index("·")

    def test_video_change_keeps_audio_and_id_columns(self) -> None:
        t = _task()
        t.variants = variants_from_lists([
            {"format_id": "401", "vcodec": "av01", "vbr": "12.4M"},
            {"format_id": "399", "vcodec": "vp09", "vbr": "359k"},
        ], [{"format_id": "251", "acodec": "opus", "abr": "128k"}])
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        l1 = render_task_card(t)[1]
        t.selected_v_id = "399"
        l2 = render_task_card(t)[1]
        assert l1.index("OPUS") == l2.index("OPUS")
        assert l1.index("(") == l2.index("(")

    def test_audio_change_keeps_id_column(self) -> None:
        t = _task()
        t.variants = variants_from_lists([{"format_id": "401", "vcodec": "av01", "vbr": "12.4M"}], [
            {"format_id": "251", "acodec": "opus", "abr": "128k"},
            {"format_id": "140", "acodec": "mp4a.40.2", "abr": "64k"},
        ])
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        l1 = render_task_card(t)[1]
        t.selected_a_id = "140"
        l2 = render_task_card(t)[1]
        assert l1.index("(") == l2.index("(")

    def test_none_codec_dropped(self) -> None:
        t = _task()
        t.variants = variants_from_lists([{"format_id": "251", "vcodec": "none", "acodec": "opus"}], [])
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        line = render_task_card(t)[1]
        assert "none" not in line.lower()


class TestKindRoles:
    def test_clip_maps_to_shorts_role(self) -> None:
        t = _task(kind="clip", state=TaskState.READY)
        roles = [role for _, role in card_spans(t)[1]]
        assert "kind_shorts" in roles

    def test_live_maps_to_live_role(self) -> None:
        t = _task(kind="live", state=TaskState.READY)
        roles = [role for _, role in card_spans(t)[1]]
        assert "kind_live" in roles


class TestLiveBar:
    def test_live_downloading_shows_recording(self) -> None:
        t = _task(kind="live", state=TaskState.DOWNLOADING)
        l3 = render_task_card(t)[2]
        assert "recording" in l3
        assert "%" not in l3
        assert f"[{t.task_id}]" in l3

    def test_live_step_moves_bounce(self) -> None:
        t = _task(kind="live", state=TaskState.DOWNLOADING)
        l3a = render_task_card(t)[2]
        t.live_step += 5
        l3b = render_task_card(t)[2]
        assert l3a != l3b
        assert "recording" in l3b

    def test_live_spans_join_back(self) -> None:
        t = _task(kind="live", state=TaskState.DOWNLOADING)
        t.live_step = 3
        lines = render_task_card(t)
        for line, spans in zip(lines, card_spans(t)):
            assert "".join(text for text, _ in spans) == line


class TestNormBr:
    def test_k_to_m(self) -> None:
        from minint.ui.task_card_text import _norm_br

        assert _norm_br("5552k") == "5.6M"
        assert _norm_br("5000k") == "5M"
        assert _norm_br("119k") == "119k"
        assert _norm_br("2.8M") == "2.8M"
        assert _norm_br(5552) == "5.6M"
        assert _norm_br("") == ""
        assert _norm_br("abc") == "abc"

    def test_card_l2_normalizes(self) -> None:
        t = _task()
        t.variants = variants_from_lists([{"format_id": "312", "vcodec": "avc1", "vbr": "5552k"}], [{"format_id": "234", "acodec": "mp4a", "abr": "128k"}])
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        assert "5.6M" in render_task_card(t)[1]


class TestFormatIdLavender:
    def test_fmt_span_uses_format_id_role(self) -> None:
        t = _task(state=TaskState.READY)
        spans = card_spans(t)[1]
        fmt_spans = [(text, role) for text, role in spans if text.startswith("(")]
        assert fmt_spans == [("(401+251)", "format_id")]


class TestResLabel:
    def test_wxh_normalizes_to_p(self) -> None:
        from minint.ui.task_card_text import _res_label

        assert _res_label(_task(resolution="1920x1080")) == "1080p"

    def test_format_height_fps(self) -> None:
        from minint.ui.task_card_text import _res_label

        t = _task(resolution="")
        t.variants = variants_from_lists(
            [{"format_id": "312", "height": 1080, "fps": 60}], [])
        assert _res_label(t) == "1080p60"
        t2 = _task(resolution="")
        t2.variants = variants_from_lists(
            [{"format_id": "311", "height": 720}], [])
        assert _res_label(t2) == "720p"

    def test_canonical_passthrough(self) -> None:
        from minint.ui.task_card_text import _res_label

        assert _res_label(_task(resolution="1080p60")) == "1080p60"
        assert _res_label(_task(resolution="720p")) == "720p"
        assert _res_label(_task(resolution="")) == "-"


class TestAudioOnly:
    def test_lead_pink_kind_kept_video_dropped(self) -> None:
        t = _task(kind="VOD", state=TaskState.READY)
        t.info = {"audio_only": True}
        t.variants = variants_from_lists([{"format_id": "401", "vcodec": "av01", "vbr": "2.8M"}], [{"format_id": "251", "acodec": "opus", "abr": "128k"}])
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        line = render_task_card(t)[1]
        assert line.startswith(f"{TUI_PREFIX}▪ AUDIO ONLY VOD")
        assert "AV1" not in line
        assert "OPUS" in line
        roles = {role for _, role in card_spans(t)[1]}
        assert "kind_audioonly" in roles

    def test_normal_card_unaffected(self) -> None:
        t = _task(state=TaskState.READY)
        roles = [role for _, role in card_spans(t)[1]]
        assert "kind_audioonly" not in roles
        assert "res" in roles


class TestBatchCard:
    def _members(self, states) -> list:
        from minint.core.task_model import DownloadTask

        return [
            DownloadTask(
                url=f"https://youtu.be/v{i}",
                task_id=f"b{i}",
                title=f"영상{i}",
                state=st,
            )
            for i, st in enumerate(states)
        ]

    def _batch(self, title="플리"):
        from minint.core.task_model import BatchGroup

        members = self._members([TaskState.QUEUED] * 3)
        return (
            BatchGroup(
                title=title, member_ids=[t.task_id for t in members]
            ),
            members,
        )

    def test_l1_title_only(self) -> None:
        from minint.ui.task_card_batch import render_batch_card

        batch, members = self._batch("플리제목")
        l1 = render_batch_card(batch, members)[0]
        assert l1 == f"{TUI_PREFIX}플리제목"
        assert "10" not in l1 and "task" not in l1 and "b0" not in l1

    def test_l2_counts_and_fixed_title_column(self) -> None:
        from minint.ui.task_card_batch import render_batch_card

        batch, members = self._batch()
        members[0].state = TaskState.FINISHED
        members[1].state = TaskState.DOWNLOADING
        l2 = render_batch_card(batch, members)[1]
        assert l2.startswith(f"{TUI_PREFIX}▪ 2/3 · fin 1 fail 0")
        assert "· 영상1" in l2
        assert "✓" not in l2 and "✕" not in l2

        big = self._members([TaskState.QUEUED] * 1492)
        big_batch, _ = self._batch()
        big_batch.member_ids = [t.task_id for t in big]
        l2_small = render_batch_card(batch, members)[1]
        l2_big = render_batch_card(big_batch, big)[1]
        assert l2_big.index("· 영상") > l2_small.index("· 영상")

    def test_l3_bar_only(self) -> None:
        # [U-4c3] L3는 바만 — word·pct·tails 전부 제거, 버튼은 L4로.
        from minint.ui.task_card_batch import render_batch_card

        batch, members = self._batch()
        members[0].state = TaskState.DOWNLOADING
        members[0].progress_pct = 96.0
        l3 = render_batch_card(batch, members)[2]
        assert "downloading..." not in l3
        assert "%" not in l3
        assert "╸" in l3  # 진행 중 헤드
        assert render_batch_card(batch, members)[3].endswith("P | R | / | L | C | E | X")
        for t in members:
            t.state = TaskState.FINISHED
        l3 = render_batch_card(batch, members)[2]
        assert l3.startswith(f"{TUI_PREFIX}{'━' * BAR_WIDTH}")

    def test_batch_zones_have_select(self) -> None:
        from minint.ui.task_card_batch import batch_button_zones, batch_hit

        zones = batch_button_zones(TaskState.DOWNLOADING)
        actions = [a for a, _, _ in zones]
        assert actions == [
            "pause",
            "retry",
            "folder",
            "log",
            "copy",
            "select",
            "abort",
        ]
        zones = batch_button_zones(TaskState.DOWNLOADING)
        off = next(s for a, s, _e in zones if a == "select")
        assert batch_hit(TaskState.DOWNLOADING, off) == "select"

    def test_batch_noop(self) -> None:
        from minint.ui.task_card_batch import batch_noop

        # 다운 중 잠금 — 실패 유무 무관.
        assert "retry" in batch_noop(TaskState.DOWNLOADING, False)
        assert "retry" in batch_noop(TaskState.DOWNLOADING, True)
        assert "retry" in batch_noop(TaskState.PAUSED, True)
        # 완주 후 [R] 전체 재기동 — 실패 없어도 산다.
        assert "retry" not in batch_noop(TaskState.FAILED, True)
        assert "retry" not in batch_noop(TaskState.FINISHED, False)
        # [③] 전체완료 [>] play는 폴더로 간다 — 무반응이 아니다.
        assert "play" not in batch_noop(TaskState.FINISHED, False)
        assert "play" not in batch_noop(TaskState.DOWNLOADING, False)

    def test_batch_spans_join(self) -> None:
        from minint.ui.task_card_batch import batch_card_spans, render_batch_card

        for states in (
            [TaskState.QUEUED] * 2,
            [TaskState.FINISHED, TaskState.DOWNLOADING],
            [TaskState.FINISHED] * 2,
            [TaskState.FAILED, TaskState.PAUSED],
        ):
            batch, _ = self._batch()
            members = self._members(states)
            batch.member_ids = [t.task_id for t in members]
            batch.last_pct = 32.0
            lines = render_batch_card(batch, members)
            for line, spans in zip(lines, batch_card_spans(batch, members)):
                assert "".join(text for text, _ in spans) == line


class TestNormBrZero:
    def test_zero_means_unknown(self) -> None:
        from minint.ui.task_card_text import _norm_br

        assert _norm_br(0) == ""
        assert _norm_br("0k") == ""
        assert _norm_br(0.0) == ""


class TestDedupFmt:
    def test_combined_single_id(self) -> None:
        t = _task()
        t.variants = variants_from_lists([], [])
        t.vcodec = "H264 5.6M"
        t.acodec = "AAC-LC"
        t.format_id = "hls-1080p+hls-1080p"
        line = render_task_card(t)[1]
        assert line.endswith("(hls-1080p)")
        assert "+" not in line.split("(")[-1]

    def test_picked_same_id_single(self) -> None:
        t = _task()
        combo = {"format_id": "hls-1080p", "vcodec": "avc1", "acodec": "mp4a"}
        t.variants = variants_from_lists([combo], [combo])
        t.format_id = ""
        t.vcodec = ""
        t.acodec = ""
        line = render_task_card(t)[1]
        assert line.endswith("(hls-1080p)")


class TestResolvePickIds:
    def test_combined_splits(self) -> None:
        from minint.ui.task_card_text import _resolve_pick_ids

        v_list = [{"format_id": "303"}, {"format_id": "399"}]
        a_list = [{"format_id": "249-drc"}, {"format_id": "251"}]
        assert _resolve_pick_ids(v_list, a_list, "303+249-drc", "249-drc") == (
            "303",
            "249-drc",
        )

    def test_separate_passthrough(self) -> None:
        from minint.ui.task_card_text import _resolve_pick_ids

        v_list = [{"format_id": "303"}]
        a_list = [{"format_id": "251"}]
        assert _resolve_pick_ids(v_list, a_list, "303", "251") == ("303", "251")

    def test_unknown_keeps_raw(self) -> None:
        from minint.ui.task_card_text import _resolve_pick_ids

        assert _resolve_pick_ids([], [], "xyz", "") == ("xyz", "")


class TestToggle:
    def test_downloading_shows_pause(self) -> None:
        assert toggle_glyph(TaskState.DOWNLOADING) == "P"
        assert toggle_action(TaskState.DOWNLOADING) == "pause"

    def test_others_show_go(self) -> None:
        for st in (
            TaskState.QUEUED,
            TaskState.ANALYZING,
            TaskState.READY,
            TaskState.PAUSED,
        ):
            assert toggle_glyph(st) == "»"

    def test_toggle_action_per_state(self) -> None:
        assert toggle_action(TaskState.READY) == "start"
        assert toggle_action(TaskState.PAUSED) == "start"
        assert toggle_action(TaskState.FINISHED) == "play"
        assert toggle_action(TaskState.FAILED) == "retry"
        assert toggle_action(TaskState.ABORTED) == "retry"


class TestButtonsRow:
    def test_ready_row(self) -> None:
        assert render_buttons(TaskState.READY) == "» | R | / | L | C | O | X"

    def test_downloading_row(self) -> None:
        assert render_buttons(TaskState.DOWNLOADING) == "P | R | / | L | C | O | X"

    def test_finished_paused_failed_rows(self) -> None:
        expected = "» | R | / | L | C | O | X"
        for st in (TaskState.FINISHED, TaskState.PAUSED, TaskState.FAILED):
            assert render_buttons(st) == expected


class TestButtonZones:
    def test_zones_cover_buttons_in_order(self) -> None:
        row = render_task_card(_task(state=TaskState.READY))[3]
        zones = button_zones(TaskState.READY)
        assert [a for a, _, _ in zones] == [
            "start",
            "retry",
            "folder",
            "log",
            "copy",
            "options",
            "abort",
        ]
        for action, start, end in zones:
            assert row[start:start + 1] in (">", "R", "/", "L", "C", "O", "X")
        spans = sorted(zones, key=lambda z: z[1])
        assert spans[0][1] == len(TUI_PREFIX)
        for (_, _, e1), (_, s2, _) in zip(spans, spans[1:]):
            assert e1 == s2, "버튼대 틈 존재"

    def test_downloading_toggle_zone_is_pause(self) -> None:
        row = render_task_card(_task(state=TaskState.DOWNLOADING))[3]
        action, start, end = button_zones(TaskState.DOWNLOADING)[0]
        assert (action, row[start:start + 1]) == ("pause", "P")


class TestNoop:
    def test_retry_dead_until_content(self) -> None:
        for st in (
            TaskState.QUEUED,
            TaskState.ANALYZING,
            TaskState.READY,
            TaskState.DOWNLOADING,
        ):
            assert "retry" in noop_actions(st)
        for st in (TaskState.FINISHED, TaskState.PAUSED, TaskState.FAILED):
            assert "retry" not in noop_actions(st)

    def test_options_only_around_analysis(self) -> None:
        for st in (TaskState.QUEUED, TaskState.ANALYZING, TaskState.READY):
            assert "options" not in noop_actions(st)
        for st in (
            TaskState.DOWNLOADING,
            TaskState.FINISHED,
            TaskState.PAUSED,
            TaskState.FAILED,
        ):
            assert "options" in noop_actions(st)


class TestCardLines:
    def test_ready_card(self) -> None:
        l1, l2, l3, l4 = render_task_card(_task(state=TaskState.READY))
        assert l1 == "YOUTUBE     [Studio 4SHOP] · 지하 70m 승강장의 기묘한 역 도아이역"
        assert l2 == f"{TUI_PREFIX}▪ 1080p60 VOD AV1 2.8M · OPUS 128k (401+251)"
        assert l3.startswith(f"{TUI_PREFIX}{'━' * BAR_WIDTH} · [k9Xm2P80aL] · ready")
        assert l4 == f"{TUI_PREFIX}> | R | / | L | C | O | X"

    def test_pot_gate_l3_matrix(self) -> None:
        """게이트 L3 상태기계 — READY/대기/기동/진행."""
        from minint.ui.task_card_text import _line3

        t = _task(state=TaskState.READY, gated=True)
        assert "· [k9Xm2P80aL] · ready" in _line3(t)
        t.pot_wait = True
        assert "· [k9Xm2P80aL] · probing server..." in _line3(t)
        t.transition_to(TaskState.DOWNLOADING)
        assert "server running · downloading..." in _line3(t)
        assert t.pot_wait is False
        plain = _task(state=TaskState.DOWNLOADING)
        assert "downloading..." in _line3(plain)
        assert "server running" not in _line3(plain)
        ticking = _task(state=TaskState.DOWNLOADING, progress_pct=45.0, speed="14.8 MB/s")
        assert "14.8 MB/s" in _line3(ticking)

    def test_transition_to_downloading_clears_pot_wait(self) -> None:
        t = _task(state=TaskState.READY)
        t.pot_wait = True
        t.gated = True
        t.transition_to(TaskState.DOWNLOADING)
        assert t.pot_wait is False
        assert t.gated is True

    def test_invisible_error_falls_back(self) -> None:
        """불가시 error_msg(U+200B·ANSI 잔해)는 빈 줄 대신 폴백 — 빈 상태어 금지."""
        t = _task(state=TaskState.FAILED)
        for em in ["\u200b", "\u200b  \u200b", "\x1b[0m", "  "]:
            t.error_msg = em
            l2 = render_task_card(t)[1]
            assert "unknown error \u2192 check logs (F12)" in l2
            assert "DL FAILED:  \u00b7" not in l2
        t.error_msg = "Sign in to confirm your age"
        assert "Sign in to confirm your age" in render_task_card(t)[1]


    def test_downloading_bar_matches_canonical(self) -> None:
        t = _task(state=TaskState.DOWNLOADING, progress_pct=45.0, speed="14.8 MB/s")
        _, _, l3, l4 = render_task_card(t)
        assert l3.startswith(TUI_PREFIX + _log_bar(0.45, BAR_WIDTH))
        assert "14.8 MB/s" in l3
        assert "[k9Xm2P80aL]" in l3
        assert l4 == f"{TUI_PREFIX}P | R | / | L | C | O | X"

    def test_finished_card(self) -> None:
        t = _task(state=TaskState.FINISHED, file_size=14889779)
        _, _, l3, l4 = render_task_card(t)
        assert l3.startswith(f"{TUI_PREFIX}{'━' * BAR_WIDTH} · [k9Xm2P80aL] · done (14.2 MB)")
        assert l4 == f"{TUI_PREFIX}> | R | / | L | C | O | X"

    def test_paused_card(self) -> None:
        t = _task(state=TaskState.PAUSED, progress_pct=38.0)
        _, _, l3, l4 = render_task_card(t)
        # [U-4 모노] 일시중지는 헤드 없이 filled만 warn.
        assert l3.startswith(TUI_PREFIX + _log_bar(0.38, BAR_WIDTH, head=False))
        assert "paused" in l3

    def test_failed_card(self) -> None:
        t = _task(state=TaskState.FAILED, error_msg="HTTP 403")
        _, l2, l3, l4 = render_task_card(t)
        # [U-4c2] 에러는 L2 경고존 — L3는 바 + tid만.
        assert f"{'━' * BAR_WIDTH} · [k9Xm2P80aL]" in l3
        assert "DL FAILED" not in l3
        assert "DL FAILED: HTTP 403" in l2
        assert l4 == f"{TUI_PREFIX}> | R | / | L | C | O | X"

    def test_failed_empty_reason_never_repeats_state(self) -> None:
        t = _task(state=TaskState.FAILED, error_msg="")
        _, l2, l3, l4 = render_task_card(t)
        assert "DL FAILED: failed" not in l2
        assert "unknown error → check logs (F12)" in l2
        assert "DL FAILED" not in l3

    def test_aborted_empty_reason_says_canceled(self) -> None:
        t = _task(state=TaskState.ABORTED, error_msg="")
        _, l2, l3, l4 = render_task_card(t)
        assert "DL ABORTED: user canceled" in l2
        assert "DL ABORTED" not in l3

    def test_title_falls_back_to_video_id(self) -> None:
        t = DownloadTask(url="https://youtu.be/dQw4w9WgXcQ", task_id="abc")
        assert render_task_card(t)[0] == f"{TUI_PREFIX}dQw4w9WgXcQ"

    def test_gutter_header_and_roles(self) -> None:
        from minint.ui.task_card_text import _header

        assert _header(_task())[0] == "YOUTUBE     "
        assert _header(_task())[1] == "tag_youtube"
        assert _header(_task(platform="")) == (TUI_PREFIX, "value")
        l1, _, _, _ = render_task_card(_task(state=TaskState.READY))
        assert l1.startswith("YOUTUBE     [Studio 4SHOP]")

    def test_all_lines_align_to_message_column(self) -> None:
        for st in TaskState:
            lines = render_task_card(_task(state=st))
            assert lines[0].startswith("YOUTUBE     ")
            for line in lines[1:]:
                assert line.startswith(TUI_PREFIX)
            for line in lines:
                assert len(line) > len(TUI_PREFIX)
                assert not line[len(TUI_PREFIX):].startswith(" ")


class TestCardSpans:
    def test_spans_join_back_to_lines(self) -> None:
        for st in TaskState:
            t = _task(state=st, progress_pct=38.0, speed="1.0 MB/s")
            lines = render_task_card(t)
            for line, spans in zip(lines, card_spans(t)):
                assert "".join(text for text, _ in spans) == line

    def test_paused_bar_tinted_warn(self) -> None:
        t = _task(state=TaskState.PAUSED, progress_pct=38.0)
        roles = [role for _, role in card_spans(t)[2]]
        assert "warn" in roles
        assert "bar_filled" not in roles

    def test_downloading_bar_uses_canonical_roles(self) -> None:
        t = _task(state=TaskState.DOWNLOADING, progress_pct=45.0)
        roles = [role for _, role in card_spans(t)[2]]
        assert "bar_filled" in roles
        assert "bar_head" in roles

    def test_buttons_are_info_role(self) -> None:
        t = _task(state=TaskState.READY)
        assert ("O", "info") in card_spans(t)[3]


class TestS4Labels:
    """U-4b S-4 파이프 베어 — 툴팁 없이 라벨이 자명하다."""

    def test_toggle_glyph(self) -> None:
        assert toggle_glyph(TaskState.DOWNLOADING) == "P"
        assert toggle_glyph(TaskState.READY) == "»"

    def test_pick_open_swaps_o_to_s(self) -> None:
        assert render_buttons(TaskState.READY, True) == "» | R | / | L | C | S | X"


class TestRightEdge:
    """U-4c1 우측 고정 — 버튼열 75~100, L3행 폭 100 (800px 최소 예산)."""

    def test_buttons_width_constant(self) -> None:
        for st in TaskState:
            assert len(render_buttons(st)) == 25
            assert len(render_buttons(st, True)) == 25

    def test_l4_buttons_at_head(self) -> None:
        for st in TaskState:
            t = _task(state=st, progress_pct=38.0, speed="1.0 MB/s")
            l4 = render_task_card(t)[3]
            assert l4.startswith(TUI_PREFIX)
            assert l4[len(TUI_PREFIX):] == render_buttons(st).replace("»", ">", 1) if "»" in render_buttons(st) else l4[len(TUI_PREFIX):] == render_buttons(st)

    def test_l2_alert_right_edge(self) -> None:
        t = _task(state=TaskState.FAILED, error_msg="HTTP 403")
        _, l2, _, _ = render_task_card(t)
        assert len(l2) == 100, len(l2)
        assert "DL FAILED: HTTP 403" in l2


class TestHoverSpans:
    def test_hovered_button_uses_pick_sel(self) -> None:
        from minint.core.task_model import TaskState as _ST

        t = _task(state=_ST.READY)
        zones = button_zones(_ST.READY)
        idx = next(i for i, (a, _s, _e) in enumerate(zones) if a == "options")
        spans = card_spans(t, idx)
        l3s = [s for s in spans[3] if s[0]]
        assert ("O", "pick_sel") in l3s
        assert {role for _, role in l3s} <= {"pick_sel", "info", "value", "bar_filled", "bar_head", "bar_empty", "dim", "subtle"}
        lines = render_task_card(t)
        assert "".join(text for text, _ in spans[2]) == lines[2]

    def test_batch_hover(self) -> None:
        from minint.core.task_model import BatchGroup, DownloadTask
        from minint.core.task_model import TaskState as _ST

        members = [DownloadTask(url="https://youtu.be/v1", task_id="m1")]
        batch = BatchGroup(title="b", member_ids=["m1"])
        zones = batch_button_zones(_ST.READY)
        idx = next(i for i, (a, _s, _e) in enumerate(zones) if a == "select")
        spans = batch_card_spans(batch, members, idx)
        assert ("E", "pick_sel") in spans[3]

    def test_sav_toggle_labels_and_save_zone(self) -> None:
        from minint.core.task_model import TaskState as _ST
        from minint.ui.task_card_text import hit_button

        row = render_task_card(_task(state=_ST.READY), True)[3]
        assert " | S | " in row and " | O | " not in row
        zones = button_zones(_ST.READY, True)
        idx = next(i for i, (a, _s, _e) in enumerate(zones) if a == "save")
        assert hit_button(_ST.READY, zones[idx][1], True) == "save"
        assert render_task_card(_task(state=_ST.READY))[3] != row

    def test_sav_persistent_mint_and_abort_red_hover(self) -> None:
        from minint.core.task_model import TaskState as _ST

        t = _task(state=_ST.READY)
        zones = button_zones(_ST.READY, True)
        sav = next(i for i, (a, _s, _e) in enumerate(zones) if a == "save")
        abt = next(i for i, (a, _s, _e) in enumerate(zones) if a == "abort")
        spans = card_spans(t, None, True)
        assert ("S", "pick_sel") in spans[3]
        spans = card_spans(t, abt, True)
        assert ("X", "error") in spans[3]
        spans = card_spans(t, sav, True)
        assert ("S", "pick_sel") in spans[3]
        lines = render_task_card(t, True)
        assert "".join(text for text, _ in spans[2]) == lines[2]


def _list_batch(**kwargs):
    from minint.core.task_model import BatchGroup

    base = {
        "title": "PL Title",
        "platform": "YOUTUBE",
        "kind": "playlist",
        "page_tab": "",
        "entries": [
            {"title": "V1", "url": "https://youtu.be/aaa111BBB22", "duration": 3720},
            {"title": "V2", "url": "https://youtu.be/bbb222CCC33", "duration": 4860},
        ],
        "expanded": {},
        "selected": [],
    }
    base.update(kwargs)
    return BatchGroup(**base)


class TestBatchListCard:
    def test_l1_gutter_title(self) -> None:
        b = _list_batch()
        l1 = render_batch_card(b, [])[0]
        assert l1 == "YOUTUBE     PL Title"

    def test_l2_kind_gutter_and_counts(self) -> None:
        b = _list_batch(selected=["https://youtu.be/aaa111BBB22"])
        l2 = render_batch_card(b, [])[1]
        assert l2 == f"{'PLAYLIST':9s}   ▪ 2 Videos · 1 selected · 1h 2m"

    def test_l2_no_duration_chunk_when_unknown(self) -> None:
        b = _list_batch()
        for e in b.entries:
            e.pop("duration", None)
        l2 = render_batch_card(b, [])[1]
        assert l2 == f"{'PLAYLIST':9s}   ▪ 2 Videos · 2 selected"

    def test_l3_no_id(self) -> None:
        b = _list_batch()
        l3 = render_batch_card(b, [])[2]
        assert l3 == f"{TUI_PREFIX}{'━' * BAR_WIDTH}"
        assert "ready" not in l3

    def test_l4_select_buttons(self) -> None:
        b = _list_batch()
        l4 = render_batch_card(b, [])[3]
        assert l4 == f"{TUI_PREFIX}> | R | / | L | C | E | X"

    def test_sav_label_and_zone(self) -> None:
        from minint.core.task_model import TaskState as _ST

        b = _list_batch()
        lines = render_batch_card(b, [], True)
        l3 = lines[2]
        l4 = lines[3]
        assert " | S | " in l4
        assert " | E | " not in l4
        assert "S" not in l3
        spans = batch_card_spans(b, [], None, True)
        for line, sp in zip(lines, spans):
            assert "".join(text for text, _ in sp) == line
        zones = batch_button_zones(_ST.READY, True)
        sav = next(z for z in zones if z[0] == "save")
        assert l4[sav[1]:sav[1] + 1] == "S"
        assert batch_hit(_ST.READY, sav[1], True) == "save"
        plain = batch_button_zones(_ST.READY, False)
        assert "save" not in [a for a, _s, _e in plain]

    def test_page_tab_kind_and_unit(self) -> None:
        b = _list_batch(kind="page", page_tab="videos")
        assert render_batch_card(b, [])[1].startswith(f"{'VIDEOS':9s}   ▪ 2 Videos")
        b.page_tab = "playlists"
        assert render_batch_card(b, [])[1].startswith(f"{'PLAYLISTS':9s}   ")
        b2 = _list_batch(kind="txt")
        assert render_batch_card(b2, [])[1].startswith(f"{'TXT':9s}   ")

    def test_spans_roles_and_join(self) -> None:
        b = _list_batch()
        lines = render_batch_card(b, [])
        spans = batch_card_spans(b, [])
        assert spans[1][0] == ("PLAYLIST    ", "kind_list")
        for line, sp in zip(lines, spans):
            assert "".join(text for text, _ in sp) == line

    def test_single_lead_is_res_role(self) -> None:
        t = _task(state=TaskState.READY)
        roles = [role for _, role in card_spans(t)[1]]
        assert "res" in roles
        assert "lead" not in roles

    def test_nested_counts_videos_and_duration(self) -> None:
        b = _list_batch(
            kind="page", page_tab="playlists",
            entries=[
                {"title": "P1", "url": "https://www.youtube.com/playlist?list=PL1",
                 "kind": "Playlist"},
                {"title": "P2", "url": "https://www.youtube.com/playlist?list=PL2",
                 "kind": "Playlist"},
            ],
            expanded={
                "https://www.youtube.com/playlist?list=PL1": [
                    {"title": "a", "url": "https://youtu.be/aaa111BBB22", "duration": 3600},
                    {"title": "b", "url": "https://youtu.be/bbb222CCC33", "duration": 3600},
                ],
                "https://www.youtube.com/playlist?list=PL2": [
                    {"title": "c", "url": "https://youtu.be/ccc333DDD44", "duration": 3600},
                ],
            },
            selected=["https://youtu.be/aaa111BBB22", "https://youtu.be/ccc333DDD44"],
        )
        l2 = render_batch_card(b, [])[1]
        assert l2 == f"{'PLAYLISTS':9s}   ▪ 2 Playlists · 1 selected · 1h"

    def test_downloading_progress_line(self) -> None:
        from minint.core.task_model import DownloadTask

        url1 = "https://youtu.be/aaa111BBB22"
        url2 = "https://youtu.be/bbb222CCC33"
        b = _list_batch()
        m1 = DownloadTask(url=url1, task_id="m1", state=TaskState.FINISHED)
        m1.title = "V1"
        m2 = DownloadTask(url=url2, task_id="m2", state=TaskState.DOWNLOADING)
        m2.title = "V2"
        m2.progress_pct = 50.0
        l2 = render_batch_card(b, [m1, m2])[1]
        assert l2 == f"{'PLAYLIST':9s}   [2/2] V2"
        l3 = render_batch_card(b, [m1, m2])[2]
        assert "(success" not in l3
        assert "downloading" not in l3
        assert render_batch_card(b, [m1, m2])[3].endswith("P | R | / | L | C | E | X")

    def test_overall_bar_no_sawtooth(self) -> None:
        from minint.core.task_model import DownloadTask

        b = _list_batch()
        m1 = DownloadTask(url="https://youtu.be/aaa111BBB22", task_id="m1",
                          state=TaskState.FINISHED)
        m2 = DownloadTask(url="https://youtu.be/bbb222CCC33", task_id="m2",
                          state=TaskState.DOWNLOADING)
        m2.progress_pct = 50.0
        from minint.ui.task_card_batch import _batch_bar
        # 전체 2 중 1완료 + 둘째 절반 = 75% (멤버 pct 50 그대로가 아님).
        assert _batch_bar(b, [m1, m2])[0] == 0.75
        # 멤버 교체 직후 (둘째 0%) — 50%이지 0으로 후퇴하지 않는다.
        m2.progress_pct = 0.0
        assert _batch_bar(b, [m1, m2])[0] == 0.5

    def test_kindless_bar_overall(self) -> None:
        from minint.core.task_model import BatchGroup, DownloadTask

        b = BatchGroup(title="OLD")
        m1 = DownloadTask(url="https://youtu.be/aaa111BBB22", task_id="m1",
                          state=TaskState.FINISHED)
        m2 = DownloadTask(url="https://youtu.be/bbb222CCC33", task_id="m2",
                          state=TaskState.DOWNLOADING)
        m2.progress_pct = 50.0
        from minint.ui.task_card_batch import _batch_bar
        assert _batch_bar(b, [m1, m2])[0] == 0.75
        m2.progress_pct = 0.0
        assert _batch_bar(b, [m1, m2])[0] == 0.5

    def test_tails_suppressed_when_all_zero(self) -> None:
        from minint.core.task_model import DownloadTask

        b = _list_batch()
        m1 = DownloadTask(url="https://youtu.be/aaa111BBB22", task_id="m1",
                          state=TaskState.DOWNLOADING)
        m1.progress_pct = 10.0
        l3 = render_batch_card(b, [m1])[2]
        assert "(" not in l3
        assert "downloading" not in l3

    def test_skip_tails_and_done(self) -> None:
        from minint.core.task_model import DownloadTask

        b = _list_batch()
        m1 = DownloadTask(url="https://youtu.be/aaa111BBB22", task_id="m1",
                          state=TaskState.FINISHED)
        m1.skipped = True
        m2 = DownloadTask(url="https://youtu.be/bbb222CCC33", task_id="m2",
                          state=TaskState.DOWNLOADING)
        m2.title = "V2"
        m2.progress_pct = 20.0
        l2 = render_batch_card(b, [m1, m2])[1]
        assert l2 == f"{'PLAYLIST':9s}   [2/2] V2"
        l3 = render_batch_card(b, [m1, m2])[2]
        assert "(success" not in l3
        assert render_batch_card(b, [m1, m2])[3].endswith("P | R | / | L | C | E | X")

    def test_single_skipped_line(self) -> None:
        t = _task(state=TaskState.FINISHED)
        t.skipped = True
        assert "done (skipped)" in render_task_card(t)[2]

    def test_single_speed_uses_log_spec(self) -> None:
        t = _task(state=TaskState.DOWNLOADING)
        t.progress_pct = 10.0
        t.speed = "12.4M/s"
        l3 = render_task_card(t)[2]
        assert " 12.4M/s" in l3
        t.speed = "-"
        l3 = render_task_card(t)[2]
        assert "downloading..." in l3
        assert "-" not in l3.split("·")[1]

    def test_batch_l3_shows_member_speed(self) -> None:
        from minint.core.task_model import DownloadTask

        b = _list_batch()
        m1 = DownloadTask(url="https://youtu.be/aaa111BBB22", task_id="m1",
                          state=TaskState.FINISHED)
        m2 = DownloadTask(url="https://youtu.be/bbb222CCC33", task_id="m2",
                          state=TaskState.DOWNLOADING)
        m2.progress_pct = 50.0
        m2.speed = "8.1M/s"
        # [U-4c3] 속도는 L3에 안 나온다 — frac만 남는다.
        from minint.ui.task_card_batch import _batch_bar
        l3 = render_batch_card(b, [m1, m2])[2]
        assert "8.1M/s" not in l3
        assert _batch_bar(b, [m1, m2])[0] == 0.75
