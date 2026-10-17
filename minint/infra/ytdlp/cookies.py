### cookies.py - 브라우저 쿠키 추출 (yt-dlp 네이티브 위임)

"""
yt-dlp의 extract_cookies_from_browser를 위임하여 브라우저별 경로 탐색,
암호화 복호화(DPAPI/Keychain), SQLite 락 처리, 프로필 다중 선택을 모두 맡긴다.

지원 브라우저: chrome, chromium, edge, brave, vivaldi, firefox, opera, safari

[ADR-016] yt_dlp를 직접 import하지 않는다 — 실행은 인프라가 소유한다.
앱 코드가 직접 부르면 venv의 yt_dlp를 집어삼킬 여지가 생기고,
판정(우리 컴포넌트 폴더)과 실행(venv)이 갈라진다.

[왜 core가 아니라 infra인가] 이 모듈은 OS 브라우저 접근·키체인·yt-dlp 실행을
한다 — 순수 도메인이 아니다. core(L1)에 두면 core→infra 역방향 import가
생긴다. 실행 계층(L2)이 소유해야 방향이 맞는다(`inprocess`와 같은 폴더).
"""

from __future__ import annotations

import platform


def _iter_cookie_fields(raw) -> list[tuple[str, str, str]]:
    """yt-dlp 쿠키 결과 → `(domain, name, value)` 목록으로 정규화.

    [왜 이 함수가 필요한가 — 실측 버그]
    yt-dlp의 `extract_cookies_from_browser()`는 **`http.cookiejar.Cookie`
    객체 리스트**를 돌려준다. `.get()`이 **없다.** 예전엔
    `if extract_cookies_from_browser is None: return {}`가 먼저 반환해서
    이 코드가 실행되지 않았고, venv의 yt_dlp가 없으면 import 실패로 같은
    결과였다. 즉 **잠재 버그가 실행되지 않고 숨어 있었다.**

    [해결] 두 형태를 모두 받는다:
        - cookiejar.Cookie → 속성 접근 (.domain, .name, .value)
        - dict → .get() 사용 (구버전/테스트 픽스처 호환)
    """
    out: list[tuple[str, str, str]] = []
    for c in raw or []:
        if isinstance(c, dict):
            domain = c.get("domain", "")
            name = c.get("name", "")
            value = c.get("value", "")
        else:
            domain = getattr(c, "domain", "") or ""
            name = getattr(c, "name", "") or ""
            value = getattr(c, "value", "") or ""
        if domain and name:
            out.append((domain, name, value))
    return out


def _extract(browser: str):
    """브라우저 쿠키 추출 위임. 미설치/미지원/실패면 None.

    [예외를 삼키는 이유] 쿠키는 **선택 사항**이다. 브라우저가 실행 중이거나
    키체인 권한이 거부되면 yt-dlp가 예외를 던지는데, 그건 앱을 죽일 일이
    아니라 "이 브라우저는 못 읽는다"다. 다음 후보로 넘어가야 한다.
    """
    try:
        from .inprocess import cookies_from_browser

        return cookies_from_browser(browser)
    except Exception:  # noqa: BLE001 — 선택 사항 경로 (브라우저 실행 중·권한 거부)
        return None


# yt-dlp가 인식하는 브라우저 이름 매핑 (한글/별칭 → 표준 이름)
_BROWSER_ALIASES = {
    "chrome": "chrome",
    "크롬": "chrome",
    "google chrome": "chrome",
    "chromium": "chromium",
    "edge": "edge",
    "msedge": "edge",
    "microsoft edge": "edge",
    "brave": "brave",
    "vivaldi": "vivaldi",
    "opera": "opera",
    "opera gx": "opera",
    "firefox": "firefox",
    "ff": "firefox",
    "mozilla": "firefox",
    "safari": "safari",
}


def _normalize_browser_name(name: str) -> str | None:
    """사용자 입력/설정값을 yt-dlp 표준 브라우저명으로 정규화."""
    if not name:
        return None
    key = name.strip().lower()
    return _BROWSER_ALIASES.get(key)


def get_browser_cookies(browser: str | None = None) -> dict[str, dict[str, str]]:
    """
    yt-dlp 네이티브 쿠키 추출기로 브라우저 쿠키 획득.

    Args:
        browser: 브라우저 이름 (None이면 자동 탐색 시도)

    Returns:
        {domain: {name: value}} 형태의 쿠키 딕셔너리.
        실패/미지원 시 빈 딕셔너리 반환.
    """
    cookie_data: dict[str, dict[str, str]] = {}

    # 브라우저 지정 시 단일 시도
    if browser:
        norm = _normalize_browser_name(browser)
        if norm:
            for domain, name, value in _iter_cookie_fields(_extract(norm)):
                cookie_data.setdefault(domain, {})[name] = value
        return cookie_data

    # 자동 탐색: 플랫폼별 우선순위대로 시도
    system = platform.system().lower()
    candidates = []
    if system == "windows":
        candidates = ["chrome", "edge", "brave", "vivaldi", "opera", "firefox"]
    elif system == "darwin":
        candidates = ["chrome", "edge", "brave", "vivaldi", "opera", "firefox", "safari"]
    else:  # linux
        candidates = ["chrome", "chromium", "edge", "brave", "vivaldi", "opera", "firefox"]

    for b in candidates:
        for domain, name, value in _iter_cookie_fields(_extract(b)):
            cookie_data.setdefault(domain, {})[name] = value
        if cookie_data:
            # 첫 성공 시 종료 — 이후 브라우저는 같은 도메인에 중복 쿠키를 만든다
            break

    return cookie_data