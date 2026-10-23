"""프로비저닝 아티팩트 정리 유틸리티.

앱 기동 시 또는 종료 시 호출하여 .part 파일, 아카이브, 락 파일 등을 정리한다.
"""
import glob
import os
import shutil

from minint.foundation import config


def cleanup_provisioning_artifacts():
    """수급 과정에서 생성된 임시 파일/락 파일 정리."""
    base = config.writable_base()
    if not os.path.isdir(base):
        return

    purged_count = 0

    # 1. ffmpeg .part 파일 정리
    ffmpeg_dir = os.path.join(base, "ffmpeg")
    if os.path.isdir(ffmpeg_dir):
        for part_file in glob.glob(os.path.join(ffmpeg_dir, "*.part")):
            try:
                os.remove(part_file)
            except OSError:
                logger.debug("silent OSError", exc_info=True)
                pass

    # 2. node 아카이브 정리 (node_portable.zip/tar.gz)
    for archive in glob.glob(os.path.join(base, "node_portable.*")):
        try:
            if os.path.isfile(archive):
                os.remove(archive)
            elif os.path.isdir(archive):
                shutil.rmtree(archive, ignore_errors=True)
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass

    # 3. pot prewarm 락 파일 정리
    pot_dir = os.path.join(base, "pot")
    if os.path.isdir(pot_dir):
        lock_file = os.path.join(pot_dir, ".prewarm.lock")
        if os.path.isfile(lock_file):
            try:
                os.remove(lock_file)
            except OSError:
                logger.debug("silent OSError", exc_info=True)
                pass

    # 4. ffmpeg 루트의 .part 파일 정리 (Homebrew bottle 다운로드 등)
    comp_root = os.path.join(base, "ffmpeg")
    if os.path.isdir(comp_root):
        for part_file in glob.glob(os.path.join(comp_root, "*.part")):
            try:
                os.remove(part_file)
            except OSError:
                logger.debug("silent OSError", exc_info=True)
                pass
        # ffmpeg 아카이브 정리
        for archive in glob.glob(os.path.join(comp_root, "ffmpeg*.tar.xz")):
            try:
                os.remove(archive)
            except OSError:
                logger.debug("silent OSError", exc_info=True)
                pass
        for archive in glob.glob(os.path.join(comp_root, "ffmpeg*.zip")):
            try:
                os.remove(archive)
            except OSError:
                logger.debug("silent OSError", exc_info=True)
                pass

    # 5. 임의의 .part 파일 정리 (전역)
    for part_file in glob.glob(os.path.join(base, "*.part")):
        try:
            os.remove(part_file)
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass

    # 6. cz_* 임시 디렉터리 정리 (base 및 base 하위 디렉터리)
    for cz_dir in glob.glob(os.path.join(base, "cz_*")):
        try:
            if os.path.isdir(cz_dir):
                shutil.rmtree(cz_dir, ignore_errors=True)
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass
    for cz_dir in glob.glob(os.path.join(base, "*", "cz_*")):
        try:
            if os.path.isdir(cz_dir):
                shutil.rmtree(cz_dir, ignore_errors=True)
                purged_count += 1
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass

    if purged_count > 0:
        # [v4.0.0 Zero Redundancy] 임시 파일 정리는 백그라운드 작업이므로 TUI 배제, F12/파일에만 기록
        from minint.foundation.diagnostics import raw_log_handler as raw_log
        from minint.foundation.diagnostics.log_event import LogEvent

        raw_log.raw(
            "clean",
            LogEvent(
                stage="DISK",
                status="OK",
                scope="CLEAN",
                msg=f"purged {purged_count} temporary artifacts",
                audit_only=True,
            ),
        )


def cleanup_on_startup():
    """앱 기동 시 호출 — 이전 세션 잔재 정리."""
    cleanup_provisioning_artifacts()
    try:
        from minint.infra.ytdlp.pinned_cookies import cleanup_snapshot

        cleanup_snapshot()  # [S-4] 비정상 종료 잔재 쿠키 회수
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
        pass


def cleanup_on_shutdown():
    """앱 종료 시 호출 — 현재 세션 잔재 정리."""
    cleanup_provisioning_artifacts()
    try:
        from minint.infra.ytdlp.pinned_cookies import cleanup_snapshot

        cleanup_snapshot()  # [S-4] 평문 쿠키 노출창 축소
    except Exception:  # noqa: BLE001, S110 — 정리 실패 무시
        logger.debug("noqa: BLE001, S110 — 정리 실패 무시", exc_info=True)
        pass


def cleanup_download_tmps(download_dir, in_flight=None):
    """종료 확정 시 다운로드 임시파일 일괄 삭제 (상태머신 ③).

    - download_dir 하위 *.part마다 cleanup_temp_files로 가족ごと 삭제.
      패턴은 미완성분에만 걸린다 (최종물은 `[id].ext`).
    - in_flight(OPEN batch의 미완성 경로): 최종명으로 직접 쓰는 경로
      (chzzk breakpoint)는 패턴에 안 걸리므로 직접 삭제 — VOD 중단 시
      부분 삭제 정책(chzzk.py)과 동형. None이면 스킵.
    정리 실패는 무시한다 (종료를 막지 않음).
    """
    from contextlib import suppress

    try:
        from minint.foundation.file_utils import cleanup_temp_files
    except ImportError:  # 헬퍼 없으면 종료만은 진행
        cleanup_temp_files = None
    if download_dir and os.path.isdir(download_dir):
        with suppress(OSError):
            for _part in glob.glob(os.path.join(
                    glob.escape(download_dir), "**", "*.part"),
                    recursive=True):
                if cleanup_temp_files is None:
                    with suppress(OSError):
                        os.remove(_part)
                else:
                    with suppress(OSError):
                        cleanup_temp_files(_part)
    if in_flight:
        try:
            if os.path.isfile(in_flight):
                # 패턴 밖 직접쓰기(chzzk)까지 — 완성·CLOSE분은 호출자가 가린다.
                with suppress(OSError):
                    os.remove(in_flight)
                if cleanup_temp_files is not None:
                    with suppress(OSError):
                        cleanup_temp_files(in_flight)
        except OSError:
            logger.debug("silent OSError", exc_info=True)
            pass