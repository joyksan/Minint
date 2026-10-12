"""분석 회전·EJS 런타임 계약 — 일반/멤버십 영상 분석 실패 근본 수정.

[배경] yt-dlp의 기본 JS 런타임은 'deno'뿐(PATH 탐색)인데 앱은 포터블 node를
PATH 밖(writable_base()/node)에 수급하므로 n-challenge가 실패했고, 회전
후보 'ios'는 쿠키 미지원(SUPPORTS_COOKIES=False)이라 쿠키 사용 중 yt-dlp가
클라이언트 자체를 스킵 → "No video formats found"로 즉사했다. 이 오류는
bot-block 판정에 없어 마지막 폴백까지 도달하지도 못했다.

[계약 — v3.8.0 순정 위임 개정]
1. _apply_ejs_opts는 node_exe()가 찾은 node를 js_runtimes로 명시 주입한다.
2. node가 없으면 js_runtimes를 건드리지 않는다(기본 deno 유지).
3. ejs:github remote_component는 항상 허용된다.
4. [개정] 앱 레벨 회전 체인(_RETRY_CLIENTS)은 폐기 — yt-dlp 순정 단일 auto
   호출로 완전 위임한다. 클라이언트 로테이션은 yt-dlp 내부
   _DEFAULT_CLIENTS가 담당한다.
5. "No video formats found" / "Requested format is not available"는
   봇 차단/포맷 상실 판정(다운로드 POT 승격) 대상이다.
6. [개정] 회전이 없으므로 '마지막 후보까지 회전' 계약은 소멸 — 분석은
   단일 auto 호출 1회이며, 실패 시 뷰의 POT 재시도(_maybe_retry_analysis)가
   후속한다.
"""
import copy
import errno
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

import pytest

import minint.workers.analyzer as aw
from minint.core import client_opts


def _worker():
    return aw.AnalyzeWorker(
        "https://www.youtube.com/watch?v=abc", {}, deep=False
    )


def test_ejs_opts_injects_node_runtime(monkeypatch):
    # [v3.12.8] node_exe()는 실제로 Path를 반환한다.
    # yt-dlp opts는 str 계약이라 경계에서 정규화되어야 한다.
    monkeypatch.setattr(
        "minint.infra.node_provider_service.node_exe", lambda: Path("/fake/bin/node")
    )
    opts = client_opts._apply_ejs_opts({})
    node_path = opts["js_runtimes"]["node"]["path"]
    # [Windows] str(Path)는 OS 구분자를 따른다 — 값 동등은 Path로 본다.
    assert Path(node_path) == Path("/fake/bin/node")
    assert isinstance(node_path, str), (
        f"js_runtimes는 str 계약이다: {type(node_path)}"
    )
    assert opts["remote_components"] == ["ejs:github"]


def test_ejs_opts_without_node_keeps_defaults(monkeypatch):
    monkeypatch.setattr("minint.infra.node_provider_service.node_exe", lambda: None)
    opts = client_opts._apply_ejs_opts({})
    assert "js_runtimes" not in opts
    assert opts["remote_components"] == ["ejs:github"]


def test_retry_clients_deprecated_to_stainless_chain():
    # [계약 4 개정] 앱 레벨 회전 체인 폐기 — 순정 위임 (v3.8.0).
    # 부활 금지: 빈 상수 존재 단언 대신 부재 단언 — 이름만 남아도 부활 통로다.
    assert not hasattr(aw.AnalyzeWorker, "_RETRY_CLIENTS")


def test_bot_block_covers_no_format_derivatives():
    # [계약 5] 봇 차단/포맷 상실 판정(다운로드 POT 승격 트리거) 대상.
    assert aw.AnalyzeWorker._is_bot_block(Exception("No video formats found!"))
    assert aw.AnalyzeWorker._is_bot_block(
        Exception("Requested format is not available.")
    )
    assert aw.AnalyzeWorker._is_bot_block(Exception("The page needs to be reloaded."))
    assert aw.AnalyzeWorker._is_bot_block(Exception("n challenge solving failed: x"))


def _FailThenYDL_extract_info(url, ydl_opts=None):
    """[P3-15b] 바이너리 계약 대역 — `ytdlp_runner.extract_info` 형태.

    [왜 형태가 바뀌었나]
    이전엔 `YoutubeDL(opts)` **클래스**를 대역으로 넣고 `with` 블록 안에서
    `extract_info(url, download=False)`를 불렀다. 이제 실행은
    `ytdlp_runner.extract_info(url, ydl_opts)` **함수** 한 번이다.
    계약(단일 호출·클라이언트 미지정)은 그대로 두고 연결 방식만 바꾼다.
    """
    opts = ydl_opts or {}
    ea = opts.get("extractor_args") or {}
    client = (ea.get("youtube") or {}).get("player_client", ["auto"])[0]
    _FailThenYDL.seen_clients.append(client)
    if len(_FailThenYDL.seen_clients) <= _FailThenYDL.fail_times:
        raise RuntimeError(_FailThenYDL.failures[0])
    return {"formats": [{"id": "f1"}], "title": "t"}


class _FailThenYDL:
    """fail_times번째 시도까지 실패하고 이후 성공하는 실행 대역.

    [P3-15b] `_CountingYDL`과 같은 이유로 staticmethod — 호출은
    `ytdlp_runner.extract_info(url, ydl_opts)` (모듈 함수)라 `self`가 없다.
    """

    failures: ClassVar[list] = []
    fail_times: ClassVar[int] = 0
    seen_clients: ClassVar[list] = []

    extract_info = staticmethod(_FailThenYDL_extract_info)


def test_stainless_single_call_no_rotation(monkeypatch):
    # [계약 6 개정] 분석은 순정 단일 호출 1회 — 앱 레벨 회전 없음.
    # 실패 시 예외가 그대로 상승하고, 뷰의 POT 재시도 인터락이 후속한다.
    # [계약 6 재개정 — 라이브 폴백] NO_FORMATS + 매니페스트 스킵 적용 중에만
    # 스킵 해제 1회 재시도. 클라이언트 지정은 여전히 없음(auto 유지) —
    # 회전이 아니라 스킵 해제이므로 stainless는 깨지지 않는다.
    _FailThenYDL.failures = ["ERROR: [youtube] x: No video formats found!"]
    _FailThenYDL.fail_times = 99
    _FailThenYDL.seen_clients = []
    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", _FailThenYDL.extract_info)
    w = _worker()
    with pytest.raises(RuntimeError):
        w._extract_youtube("u")
    assert _FailThenYDL.seen_clients == ["auto", "auto"]


def test_stainless_call_success(monkeypatch):
    _FailThenYDL.failures = []
    _FailThenYDL.fail_times = 0
    _FailThenYDL.seen_clients = []
    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", _FailThenYDL.extract_info)
    w = _worker()
    info = w._extract_youtube("u")
    assert info["formats"] == [{"id": "f1"}]
    # [v3.13.0] client_used 필드 삭제 — 순정 위임. 이 필드는 예전에도 항상
    # "auto"였고 아무 정보도 담지 못했다(yt-dlp가 실제로 쓴 클라이언트를
    # 기록하지 않으므로). 필드가 아예 없는 것을 단언한다.
    assert not hasattr(w, "client_used"), (
        "client_used가 되살아났다 — 순정 위임 시대에 강제 클라이언트가 "
        "폴백 체인을 덮어쓴다"
    )


def test_dependency_fault_repairs_and_retries_once(monkeypatch):
    w = _worker()
    calls = 0

    def extract(_url):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError(errno.ENOEXEC, "Exec format error")
        return {"formats": [{"id": "f1"}]}

    monkeypatch.setattr(w, "_extract_youtube", extract)
    monkeypatch.setattr(
        "minint.infra.provisioning.bridge.provision_component_sync",
        lambda *args, **kwargs: SimpleNamespace(success=True),
    )
    monkeypatch.setattr(
        "minint.infra.provisioning.bridge.provision_all_sync",
        lambda *args, **kwargs: [SimpleNamespace(success=True)],
    )

    assert w._extract_with_repair("u")["formats"] == [{"id": "f1"}]
    assert calls == 2


def test_business_error_is_not_retried(monkeypatch):
    w = _worker()
    calls = 0

    def extract(_url):
        nonlocal calls
        calls += 1
        raise RuntimeError("Video unavailable for legal reasons")

    monkeypatch.setattr(w, "_extract_youtube", extract)

    with pytest.raises(RuntimeError, match="Video unavailable"):
        w._extract_with_repair("u")
    assert calls == 1


# ── [PERF v3.13.0] 단일 영상 분석은 extract_info 1회로 끝난다 ──────────
# [배경] 예전엔 _extract_youtube를 두 번 불랐다 — 1회차(flat=in_playlist)로
# playlist를 판별하고, 단일 영상이면 2회차(flat=False)로 포맷을 다시 받던
# 구조였다. 그런데 1회차 결과가 이미 단일 영상의 완전한 info였다(실측:
# 포맷 36개 동일, 표시 필드 차이 0건). 2회차는 순수 중복이었다.
#
# [중요] 2회차가 '레거시 중복'이었다는 근거는 **동일성**이다.
# 처음엔 "1회차가 포맷을 22개만 준다(360p 누락)"고 보고 1회차를 범인으로
# 지목했으나, 통제 실험(같은 설정 4회 반복)에서 뒤집혔다:
#   1회차 36/36/36/36(안정) vs 2회차 36/36/36/37(불안정)
# 설정 차이였다면 매번 달라야 한다. 즉 그건 YouTube 변동 노이즈였고
# 오히려 2회차 쪽이 더 흔들린다.


def _CountingYDL_extract_info(url, ydl_opts=None):
    """[P3-15b] 바이너리 계약 대역 — `ytdlp_runner.extract_info` 형태."""
    _CountingYDL.calls += 1
    opts = ydl_opts or {}
    _CountingYDL.flat_modes.append(opts.get("extract_flat"))
    _CountingYDL.noplaylist_modes.append(opts.get("noplaylist"))
    # deepcopy: run()이 info를 변형한다(예: info = info['entries'][0]).
    # 얕은 dict()는 최상위만 복사하니 원본이 오염돼 순서 의존에 걸린다.
    return copy.deepcopy(_CountingYDL.infos[len(_CountingYDL.calls) - 1])


class _CountingYDL:
    """extract_info 호출 횟수와 extract_flat 값을 기록하는 실행 대역.

    [P3-15b] 호출 형태가 두 번 바뀌었다:
        1. `YoutubeDL(opts)` 클래스 → `with` 안에서 `extract_info(url, download=False)`
        2. `ytdlp_runner.extract_info(url, ydl_opts)` **모듈 함수**
    monkeypatch는 모듈 속성을 대체하므로 2번 형태에서는 `self`가 없다.
    그래서 `extract_info`를 **staticmethod**로 둔다 —
    정적메서드로 두면 호출부의 `ytdlp_runner.extract_info(url, opts)`가
    그대로 `(url, opts)`로 바인딩된다.
    """

    calls: ClassVar[int] = 0
    infos: ClassVar[list] = []
    flat_modes: ClassVar[list] = []
    noplaylist_modes: ClassVar[list] = []

    extract_info = staticmethod(_CountingYDL_extract_info)


def _reset(infolist):
    """ClassVar 상태 초기화 — 테스트 간 누수를 막는다."""
    _CountingYDL.calls = 0
    _CountingYDL.infos = infolist
    _CountingYDL.flat_modes = []
    _CountingYDL.noplaylist_modes = []


def _single_video_info():
    return {
        "_type": "video",
        "title": "제목",
        "channel": "채널",
        "duration": 635,
        "media_type": "video",
        "live_status": "not_live",
        "thumbnail": "https://i.ytimg.com/vi/x/maxres.jpg",
        "webpage_url": "https://www.youtube.com/watch?v=aqz-KE-bpKQ",
        "formats": [
            {"format_id": "137", "ext": "mp4", "height": 1080, "fps": 30,
             "vcodec": "avc1", "acodec": "none", "tbr": 4000, "protocol": "https"},
            {"format_id": "140", "ext": "m4a", "height": None, "fps": 0,
             "vcodec": "none", "acodec": "mp4a", "tbr": 128, "protocol": "https"},
        ],
    }


def test_single_video_calls_extract_info_once(monkeypatch):
    """[핵심 계약] 단일 영상 URL은 네트워크 왕복 1회로 끝난다.

    2회 호출로 돌아가면 사용자가 1~2.6초를 더 기다린다. 이 테스트는
    성능 개선이 되돌아가지 않게 지킨다.
    """
    _CountingYDL.calls = 0
    _CountingYDL.infos = [_single_video_info()]
    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", _CountingYDL.extract_info)

    w = _worker()
    w.result_ready.connect(lambda p: None)
    w.run()

    assert _CountingYDL.calls == 1, (
        f"단일 영상이 extract_info를 {_CountingYDL.calls}회 불렀다 "
        "(2회차 중복이 되살아났을 수 있음)"
    )


def test_playlist_single_call_and_never_takes_flat_false(monkeypatch):
    """[핵심 계약] playlist는 1회차에서 끝나고 2회차(flat=False)를 밟지 않는다.

    [왜 payload 대신 호출 기록을 보는가] 2회차 제거는 '표시 결과가 같아서'
    가 아니라 **왕복이 줄어서** 얻는 것이다. 그런데 시그널 payload는 Qt
    이벤트 루프에 걸려 그 자리에서 검증하면 안 된다(플리커 발생).
    계약의 본질인 '몇 번 호출했는가'를 직접 세는 편이 결정적이다.
    """
    _reset([{
        "_type": "playlist",
        "title": "재생목록",
        "entries": [
            {"ie_key": "Youtube", "id": "a"},
            {"ie_key": "Youtube", "id": "b"},
        ],
    }])
    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", _CountingYDL.extract_info)

    w = _worker()
    w.result_ready.connect(lambda p: None)
    w.run()

    assert _CountingYDL.calls == 1, (
        f"playlist 분석이 extract_info를 {_CountingYDL.calls}회 불렀다"
    )
    assert _CountingYDL.flat_modes == ["in_playlist"], (
        f"playlist이 평탄화 경로를 밟지 않았다: {_CountingYDL.flat_modes!r}"
    )


def test_single_video_never_takes_flat_false(monkeypatch):
    """[핵심 계약] 단일 영상도 extract_flat='in_playlist'로 풀 추출된다.

    2회차 제거 전에는 `flat=False` 호출이 뒤따랐다. 그 경로가 되살아나면
    네트워크 왕복이 1회 늘고 사용자는 1~2.6초를 더 기다린다.
    """
    _reset([_single_video_info()])
    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", _CountingYDL.extract_info)

    w = _worker()
    w.result_ready.connect(lambda p: None)
    w.run()

    assert _CountingYDL.calls == 1, (
        f"단일 영상이 extract_info를 {_CountingYDL.calls}회 불렀다 "
        "(2회차 중복이 되살아났을 수 있음)"
    )
    assert _CountingYDL.flat_modes == ["in_playlist"], (
        f"2회차(flat=False)가 되살아났다: {_CountingYDL.flat_modes!r}"
    )


def test_flat_parameter_is_gone(monkeypatch):
    """[v3.13.0] `flat` 인자는 제거됐다 — 선택지가 없는 내부 분기였다.

    프로덕션 호출부가 `flat=True` 하나였고 설정에도 노출되지 않았다. 남겨두면
    "언제든 deep로 바꿀 수 있다"는 환상을 만들고, 실제로는 playlist가 40초
    경로에 빠지는 함정만 남는다. 시그니처에서 사라졌음을 단언한다.
    """
    import inspect

    params = inspect.signature(aw.AnalyzeWorker._extract_youtube).parameters
    assert list(params) == ["self", "url"], (
        f"_extract_youtube 시그니처에 {list(params)} — flat/lazy_flat가 "
        "되살아났다"
    )


def test_noplaylist_is_never_true_for_analysis(monkeypatch):
    """[v3.13.0] 분석은 `noplaylist=True`를 쓰지 않는다.

    `noplaylist=True`는 playlist를 단일 영상으로 강등시킨다. 'watch+list'
    URL이 영상 1개로 보이게 되어 playlist 개수가 거짓말을 한다.
    """
    _reset([_single_video_info()])
    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", _CountingYDL.extract_info)

    w = _worker()
    w.result_ready.connect(lambda p: None)
    w.run()

    assert _CountingYDL.noplaylist_modes == [False], (
        f"분석이 noplaylist를 켰다: {_CountingYDL.noplaylist_modes!r} — "
        "playlist가 단일 영상으로 강등된다"
    )


# [참고] '1회차는 extract_flat="in_playlist"이어야 한다'는 위 두 테스트의
# `flat_modes == ["in_playlist"]` 단언이 이미 지킨다. 이 값이 playlist를
# 40초 → 0.7초로 만드는 장치다(실측) — 불리언/True로 바꾸면 playlist 분석이
# 30~40초로 폭발하는데, 성능만 흐려지므로 화면에 아무 흔적도 없다.


# ── [TUI 규격] 최종 analysis error 메시지 축약 ──────────────────────────
# [배경] yt-dlp 원문은 "please report this issue on ..." 보일러플레이트가
# 뒤에 붙어 TUI MSG 컬럼을 넘쳤다. 핵심 구문 추출 + 60자 절단이 계약.


def _minimal(msg: str) -> str:
    msg = aw.clean_ansi(str(msg))
    m = aw.re.search(r"ERROR:\s*\[[^\]]+\]\s*[^:]+:\s*(.+)", msg)
    if m:
        msg = m.group(1).strip()
    msg = aw.re.split(r";\s*please report|;\s*filling out|\.\s*[Uu]se --list-formats", msg)[0]
    return f"analysis error: {msg[:60]}"


def test_minimal_error_strips_report_boilerplate():
    raw = (
        "ERROR: [youtube] 0VxDq_vzXcg: No video formats found!; please report "
        "this issue on  https://github.com/yt-dlp/yt-dlp/issues?q= , filling "
        "out the appropriate issue template. Confirm you are on the latest "
        "version using  yt-dlp -U"
    )
    assert _minimal(raw) == "analysis error: No video formats found!"


def test_minimal_error_truncates_to_tui_budget():
    raw = "ERROR: [youtube] x: Requested format is not available. Use --list-formats for a list of available formats"
    assert _minimal(raw) == "analysis error: Requested format is not available"
    raw2 = "Only images are available for download. use --list-formats to see them"
    assert _minimal(raw2) == "analysis error: Only images are available for download"


def test_summarize_playlist_entries():
    """2행 팩트 — 트랙/앨범 수 + 총재생시간 (빠진 duration은 ≈ 근거)."""
    s = aw._summarize_playlist_entries(
        [{"ie_key": "Youtube", "duration": 99},
         {"ie_key": "Youtube", "duration": 101},
         {"ie_key": "YoutubeTab"}])
    assert s["tracks"] == 2
    assert s["lists"] == 1
    assert s["total_duration"] == 200
    assert s["durations_known"] == 2

    assert aw._summarize_playlist_entries([]) == {
        "tracks": 0, "lists": 0, "total_duration": None,
            "durations_known": 0, "durations_total": 0,
    }


def _probe_with(monkeypatch, info=None, exc=None):
    def _fake(url, opts, secs=30):
        if exc is not None:
            raise exc
        return info

    monkeypatch.setattr(
        aw.AnalyzeWorker, "_probe_one", staticmethod(_fake))


def test_probe_marks_live_state(monkeypatch):
    """[T-2 S1] probe 응답 live 플래그가 entry에 기록된다 — 추가 요청 없음."""
    _probe_with(monkeypatch, {"duration": 60, "live_status": "is_live",
                              "subtitles": {}})
    w, e = _worker(), {"url": "https://www.youtube.com/watch?v=live1"}
    w._probe_one_duration(e)
    assert e["live_state"] == "live"
    assert e["duration"] == 60


def test_probe_marks_over_and_unknown(monkeypatch):
    _probe_with(monkeypatch, {"duration": 3600, "live_status": "was_live"})
    w, e = _worker(), {"url": "https://www.youtube.com/watch?v=old1"}
    w._probe_one_duration(e)
    assert e["live_state"] == "over"
    _probe_with(monkeypatch, {"duration": 100})
    w._probe_one_duration(e := {"url": "https://youtu.be/plain1"})
    assert e["live_state"] == "unknown"


def test_probe_failure_leaves_no_live_mark(monkeypatch):
    import pytest

    _probe_with(monkeypatch, exc=RuntimeError("net down"))
    w, e = _worker(), {"url": "https://www.youtube.com/watch?v=zz9"}
    with pytest.raises(RuntimeError):
        w._probe_one_duration(e)
    assert "live_state" not in e
    assert "duration" not in e
    # 코드는 기록된다 (T-14) — 분류 불능은 ANALYSIS_FAILED 폴백.
    assert e.get("error_code") == "analysis failed"


def test_probe_failure_private_code(monkeypatch):
    import pytest

    _probe_with(monkeypatch,
                exc=RuntimeError("ERROR: Private video. Sign in if granted access"))
    w, e = _worker(), {"url": "https://www.youtube.com/watch?v=priv1"}
    with pytest.raises(RuntimeError):
        w._probe_one_duration(e)
    assert e.get("error_code") == "private video"


def test_probe_heal_clears_code(monkeypatch):
    """치유 시 stale 코드 제거 — 1패스 실패 + 2패스 성공."""
    calls = []

    def fake_probe(url, opts, secs=30):
        calls.append(url)
        if len(calls) == 1:
            raise RuntimeError("transient blip")
        return {"duration": 50}

    monkeypatch.setattr(aw.AnalyzeWorker, "_probe_one",
                        staticmethod(fake_probe))
    w, e = _worker(), {"url": "https://u/heal1"}
    with pytest.raises(RuntimeError):
        w._probe_one_duration(e)
    assert "error_code" in e
    w._probe_one_duration(e)
    assert "duration" in e
    assert "error_code" not in e
    assert calls == ["https://u/heal1"] * 2


def test_probe_records_gate_markers(monkeypatch):
    """probe 응답 접근 표식 저장 — MEMBERSHIP·ADULT 토큰용."""
    _probe_with(monkeypatch, {"duration": 60, "availability": "premium_only",
                              "age_limit": 18, "subtitles": {}})
    w, e = _worker(), {"url": "https://www.youtube.com/watch?v=gated01"}
    w._probe_one_duration(e)
    assert e["availability"] == "premium_only"
    assert e["age_limit"] == 18


def test_gate_badges():
    from minint.ui.main_window import _entry_gate_badges

    assert _entry_gate_badges({"availability": "premium_only"}) == ["MEMBERSHIP"]
    assert _entry_gate_badges({"availability": "subscriber_only"}) == ["MEMBERSHIP"]
    assert _entry_gate_badges({"age_limit": 18}) == ["ADULT"]
    assert _entry_gate_badges(
        {"availability": "premium_only", "age_limit": 18}) == ["MEMBERSHIP", "ADULT"]
    assert _entry_gate_badges({"availability": "public"}) == []
    assert _entry_gate_badges({}) == []


def test_empty_entries_fold_does_not_crash(monkeypatch, qapp):
    """[C-5] `"entries": []` 이어도 IndexError 없이 classified 실패로 마감."""
    _reset([{"_type": "url", "entries": [], "formats": [],
             "webpage_url": "https://www.youtube.com/watch?v=empty00001"}])
    monkeypatch.setattr(aw.ytdlp_runner, "extract_info", _CountingYDL.extract_info)

    w = _worker()
    errs = []
    oks = []
    w.error_occurred.connect(lambda e: errs.append(e))
    w.result_ready.connect(lambda p: oks.append(p))
    w.run()
    qapp.processEvents()
    # IndexError 없이 분류된 실패 1건으로 마감한다 (빈 포맷 후속 경로는 별건).
    assert oks == []
    assert len(errs) == 1
    assert isinstance(errs[0], aw.log_error.AnalysisError)
