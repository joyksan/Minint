"""cleanup 모듈 테스트."""
from minint.foundation import config
from minint.infra import cleaner as cleanup


def test_cleanup_provisioning_artifacts(monkeypatch, tmp_path):
    """프로비저닝 아티팩트 정리 테스트."""
    # 임시 디렉터리를 writable_base로 설정
    test_base = tmp_path / "minint_test"
    test_base.mkdir()
    
    # ffmpeg .part 및 아카이브 파일 생성
    ffmpeg_dir = test_base / "ffmpeg"
    ffmpeg_dir.mkdir()
    (ffmpeg_dir / "ffmpeg.part").write_text("temp")
    (ffmpeg_dir / "ffmpeg.tar.xz").write_text("archive")
    (ffmpeg_dir / "ffmpeg.zip").write_text("archive")
    
    # node 아카이브 생성
    (test_base / "node_portable.zip").write_text("archive")
    (test_base / "node_portable.tar.gz").write_text("archive")
    
    # pot prewarm 락 생성
    pot_dir = test_base / "pot"
    pot_dir.mkdir()
    (pot_dir / ".prewarm.lock").write_text("lock")
    
    # 전역 .part 파일
    (test_base / "random.part").write_text("temp")
    
    # config.writable_base를 모킹
    monkeypatch.setattr(config, "writable_base", lambda: str(test_base))
    
    # cleanup 실행
    cleanup.cleanup_provisioning_artifacts()
    
    # 모든 아티팩트가 정리되었는지 확인
    assert not (ffmpeg_dir / "ffmpeg.part").exists()
    assert not (ffmpeg_dir / "ffmpeg.tar.xz").exists()
    assert not (ffmpeg_dir / "ffmpeg.zip").exists()
    assert not (test_base / "node_portable.zip").exists()
    assert not (test_base / "node_portable.tar.gz").exists()
    assert not (pot_dir / ".prewarm.lock").exists()
    assert not (test_base / "random.part").exists()


def test_cleanup_on_startup(monkeypatch, tmp_path):
    """기동 시 정리 테스트."""
    test_base = tmp_path / "minint_test"
    test_base.mkdir()
    (test_base / "test.part").write_text("temp")
    
    monkeypatch.setattr(config, "writable_base", lambda: str(test_base))
    
    cleanup.cleanup_on_startup()
    
    assert not (test_base / "test.part").exists()


def test_cleanup_on_shutdown(monkeypatch, tmp_path):
    """종료 시 정리 테스트."""
    test_base = tmp_path / "minint_test"
    test_base.mkdir()
    (test_base / "test.part").write_text("temp")
    
    monkeypatch.setattr(config, "writable_base", lambda: str(test_base))
    
    cleanup.cleanup_on_shutdown()
    
    assert not (test_base / "test.part").exists()


def test_cleanup_download_tmps(tmp_path):
    """상태머신 ③ — 확정 닫기면 미완성분만 한 번에 지운다."""
    dl = tmp_path / "dl"
    dl.mkdir()
    part = dl / "title [abcDEFghijk].mp4.part"
    part.write_text("partial")
    (dl / "title [abcDEFghijk].mp4.ytdl").write_text("meta")
    breakpoint = dl / "clip [gr4nlj8F1F].mp4"
    breakpoint.write_text("partial")
    keeper = dl / "done [OYqNuY3_XhE].mp3"
    keeper.write_text("complete")

    # OPEN batch 미완성분 지정 → 패턴 가족 + breakpoint 직접 삭제, 완성본 유지.
    cleanup.cleanup_download_tmps(str(dl), str(breakpoint))
    assert not part.exists()
    assert not (dl / "title [abcDEFghijk].mp4.ytdl").exists()
    assert not breakpoint.exists()
    assert keeper.exists()

    # CLOSED batch(in_flight 없음) → 패턴 sweep만, 완성본 유지.
    part.write_text("partial")
    cleanup.cleanup_download_tmps(str(dl), None)
    assert not part.exists()
    assert keeper.exists()