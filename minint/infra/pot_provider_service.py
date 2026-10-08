"""pot_provider — PO Token 3개 모듈 재수출 facade (F-MIGRATE-PROV 축소판).

실측: 30개 재수출 중 파사드 경로 실사용은 7개뿐. 나머지는 리프 직접 import가
정착돼서 speculative surface만 남았다 (사용처 0). 미사용 재수출을 제거하고
7개만 유지한다 — 호출부 이전 없이, 테스트 패치 표적도 유지된다.
"""
from minint.infra.node_provider_service import (  # SRP: Node.js 런타임만 담당
    ensure_node_runtime,
    node_exe,
    node_major_version,
    npm_exe,
)
from minint.infra.po_client import (  # L0 leaf — 계층 역전 방지
    server_ping,
)
from minint.infra.pot_server_service import (  # SRP: bgutil 서버 빌드/기동만 담당
    built_server_js,
    pot_readiness,
)

__all__ = [
    "built_server_js",
    "ensure_node_runtime",
    "node_exe",
    "node_major_version",
    "npm_exe",
    "pot_readiness",
    "server_ping",
]
