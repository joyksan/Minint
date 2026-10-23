"""file_utils — 파일 정리 소품 (W-16).

`core/media.py`에서 분리 — 다운로드 임시 산출물 정리는 OS 수준 책임이라
foundation에 둔다. core·pipeline·infra 모두 하향 참조한다.
"""
from __future__ import annotations

import glob
import os
import re


def cleanup_temp_files(filepath):
    """작업 중단 시 .part, .ytdl, .f*** 스트림 조각 및 임시 썸네일 일괄 삭제.

    [cleanup.py 통합] .f251 등 yt-dlp 스트림 조각(f코드)과 mp4/webm 등
    출력 확장자를 정규식으로 먼저 벗겨 base 경로를 산정한다 — splitext만
    쓰는 구버전은 '제목.f251.mp4' 형태의 조각을 잡지 못했다.
    """
    if not filepath:
        return
    try:
        dir_name = os.path.dirname(filepath)
        file_name = os.path.basename(filepath)

        # f코드 검출 및 제거 (예: .f251, .f137, .f401)
        file_name_clean = re.sub(r"\.f\d+.*$", "", file_name)

        # 일반 확장자 제거 (예: .part, .ytdl, .webm, .mp4)
        file_name_clean = re.sub(
            r"\.(part|ytdl|temp|mp4|webm|mkv|3gp|flv|ts)$",
            "",
            file_name_clean,
            flags=re.IGNORECASE,
        )

        base_path = os.path.join(dir_name, file_name_clean)
        # [D — 실측 2026-10-08] glob 패턴에 `[` `]`가 그대로 실리면 문자
        # 클래스로 해석돼 0건이 나온다. 영상 제목은 `[26.10.01] … [xfjwwR_SNYM]`
        # 처럼 대괄호를 자주 담고 그래서, 취소 후 241MB `.part`가 남았다.
        # `escape`는 경로를 **리터럴**로 만든다 — 우리가 원하는 동작이다.
        # (반대로 `_combined_cells`의 ID 폭 산출은 escape가 아니다 — 거긴
        #  문자열 폭만 재고 glob을 타지 않는다.)
        search_pattern = glob.escape(base_path) + "*"

        for target in glob.glob(search_pattern):
            base = os.path.basename(target)
            # [T5] 취소 잔여 2종 추가 — `-Frag`(DASH/HLS 조각, audio opus 포함)와
            # 미병합 `.fNNN` 스트림 고아. 둘 다 최종 산출물에 올 수 없는 이름이다
            # (최종물은 `[id].ext`로 끝나고 PP 출력에 f코드가 없다 — R1).
            if (target.endswith(
                (
                    ".part",
                    ".ytdl",
                    ".temp",
                    "_temp.ts",
                    "_temp_thumb.jpg",
                    ".webp",
                    ".jpg",
                    ".png",
                )
            ) or "-Frag" in base
                    or re.search(r"\.f\d+\.(mp4|webm|mkv|m4a|opus|m4v|mov|flv|ts)$",
                                 base, re.IGNORECASE)
                    ) and os.path.exists(target):
                try:
                    os.remove(target)
                except OSError:
                    logger.debug("silent OSError", exc_info=True)
                    pass
    except OSError:
        logger.debug("silent OSError", exc_info=True)
        pass
