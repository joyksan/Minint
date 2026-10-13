### text_parser.py - ANSI 제어문자 및 파일명 템플릿 처리
import re

# Python 3.11+의 FutureWarning (nested set) 방지를 위해 대괄호 이스케이프 정밀화 적용
ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\-_]|\[[0-?]*[ -/]*[@-~])")


def clean_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text)


# 파일명 stem 바이트 예산 — APFS/NTFS/ext4 공히 255B. 접미사·확장자 자리를
# 남긴다. CJK 3B·이모지 4B를 문자 수가 아닌 바이트로 재야 넘치지 않는다.
_FILENAME_STEM_BUDGET = 200


def fit_filename_stem(stem: str, budget_bytes: int = _FILENAME_STEM_BUDGET) -> str:
    """파일명 stem을 바이트 예산에 맞춘다 — 넘치지 않으면 그대로 둔다.

    UTF-8 경계에서 잘라 깨진 문자를 만들지 않고, 잘린 꼬리 공백·점은
    제거한다(후행 공백 파일명은 탐색기 표기와 달라진다).
    """
    raw = stem.encode("utf-8")[:budget_bytes].decode("utf-8", "ignore").rstrip(" .")
    return raw or "untitled"


def get_filename_template(cfg: dict) -> str:
    prefix_key = cfg.get("filename_prefix", "none")
    suffix_key = cfg.get("filename_suffix", "id")

    prefix_map = {
        "none": "",
        "uploader": "[%(uploader)s] ",
        "date_dash_uploader": "%(upload_date>%Y-%m-%d)s [%(uploader)s] ",
        "date_compact_uploader": "%(upload_date>%Y%m%d)s [%(uploader)s] ",
        "date_dash": "%(upload_date>%Y-%m-%d)s ",
        "date_compact": "%(upload_date>%Y%m%d)s ",
    }

    suffix_map = {
        "id_res_fps": " [%(id)s] [%(height)sp] [%(fps)sfps]",
        "id_res": " [%(id)s] [%(height)sp]",
        "id": " [%(id)s]",
    }
    prefix = prefix_map.get(prefix_key, "")
    suffix = suffix_map.get(suffix_key, "")
    return f"{prefix}%(title)s{suffix}.%(ext)s"


def truncate_for_full_log(out, max_lines=6, max_width=160):
    """F12 적재 시점 절취 — history는 원문 전량을 이미 기록했으므로 뷰만 자른다.

    max_lines>0 → 앞 N줄만 + '… (M lines truncated)' 꼬리.
    over-long 단일 줄은 max_width로 절단 (ffmpeg configuration: 500자 대책).
    ffmpeg configuration: 라인 및 이어지는 빌드 설정 줄들은 제거.
    """
    text = str(out or "")
    if not text:
        return ""
    # ffmpeg -version의 configuration: 부터 끝까지 제거 (빌드 설정 10+줄 방지)
    text = re.sub(r"(?m)^configuration:.*\n(?:^ .*\n)*", "", text)
    lines = text.splitlines()
    if max_width and max_width > 0:
        lines = [l if len(l) <= max_width else l[:max_width] + "…" for l in lines]
    if max_lines and max_lines > 0 and len(lines) > max_lines:
        kept = lines[:max_lines]
        kept.append(f"… ({len(lines) - max_lines} lines truncated)")
        return "\n".join(kept)
    return "\n".join(lines)


def cap_title(title, budget_cols) -> str:
    """제목 cols 캡 (E-1) — 초과분은 … 1자, CJK 보수폭이라 안전측.

    발행점 3곳(카드 L1·_with_title·ENTRY 제목)이 공유. 예산은 호출부가
    96 - 헤드실폭으로 계산한다. 원본 객체는 건드리지 않는다(표시 문자열만).
    """
    from minint.foundation.diagnostics.log_emitter_service import display_width

    t = str(title or "")
    budget = max(int(budget_cols), 1)
    if display_width(t) <= budget:
        return t
    ell_w = display_width("…")
    out, w = [], 0
    for ch in t:
        if w + display_width(ch) + ell_w > budget:
            break
        out.append(ch)
        w += display_width(ch)
    return "".join(out) + "…"


