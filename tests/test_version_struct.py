"""R3: 버전 구조 전달 — split 없이 요약."""

from minint.infra.provisioning.verdict import Gate


def test_summary_reads_struct_version():
    """5번째 요소(버전)로 요약 — msg를 뜯지 않는다."""
    from minint.infra.updater import summarize_env_versions

    results = [
        ("ytdlp", "OK", "2026.8.19 at C:\\app", Gate.OK, "2026.8.19"),
        ("ffmpeg", "OK", "7.1 at C:\\app", Gate.OK, "7.1"),
    ]
    s = summarize_env_versions(results)
    assert "ytdlp 2026.8.19" in s and "ffmpeg 7.1" in s
    assert "C:\\app" not in s, "경로가 요약에 샜다"


def test_check_deps_rows_carry_version():
    """check_deps 행에 버전 5번째 요소 (구조)."""
    import minint.infra.updater as up

    rows = list(up.check_deps())
    assert rows, "행 없음"
    for row in rows:
        assert len(row) == 5, f"5-tuple 아님: {row}"
