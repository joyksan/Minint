import json
import socket
import time

from fastmcp import FastMCP

mcp = FastMCP("qt-pilot")


def send_ipc(command: dict, wait_seconds: float = 8.0) -> dict:
    start = time.time()
    last_err = None
    while time.time() - start < wait_seconds:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
                client.settimeout(4.0)
                client.connect(("127.0.0.1", 49152))
                client.sendall(json.dumps(command).encode("utf-8"))
                res = client.recv(65536)
                return json.loads(res.decode("utf-8"))
        except (TimeoutError, ConnectionRefusedError, OSError) as e:
            last_err = e
            time.sleep(0.3)
    raise ConnectionError(f"Cannot connect to PySide6 QtPilotHook on port 49152: {last_err}")

@mcp.tool()
def get_widget_tree() -> str:
    """현재 화면에 활성화된 위젯의 objectName, 클래스, 가시성 목록을 조회합니다."""
    res = send_ipc({"action": "dump_tree"})
    return json.dumps(res.get("widgets", []), indent=2)


@mcp.tool()
def capture_ui(target_object_name: str = "", output_path: str = "debug_screenshot.png") -> str:
    """전체 창 또는 특정 위젯을 캡처하여 로컬 이미지 파일로 저장합니다."""
    res = send_ipc({"action": "capture", "target": target_object_name, "path": output_path})
    return f"Screenshot saved to {res.get('path')}"


@mcp.tool()
def click_widget(target_object_name: str) -> str:
    """지정된 objectName을 가진 위젯(버튼, 탭 등)을 클릭합니다."""
    res = send_ipc({"action": "click", "target": target_object_name})
    return res.get("status", "error")


@mcp.tool()
def click_at(target_object_name: str, x: int, y: int) -> str:
    """위젯 로컬 좌표 (x, y)를 좌클릭합니다.

    `target_object_name`이 빈 문자열이면 메인 창 기준 좌표를 사용합니다.
    콘솔 카드처럼 위젯이 아닌 페인트 영역을 클릭할 때 씁니다.
    """
    res = send_ipc({
        "action": "click_at",
        "target": target_object_name,
        "x": x,
        "y": y,
    })
    return res.get("status", "error")


@mcp.tool()
def type_text(target_object_name: str, text: str) -> str:
    """지정된 objectName을 가진 입력창(QLineEdit 등)에 텍스트를 입력합니다."""
    res = send_ipc({"action": "type", "target": target_object_name, "text": text})
    return res.get("status", "error")


@mcp.tool()
def capture_sequence(count: int = 3, interval: float = 1.0, prefix: str = "startup") -> str:
    """기동 과정 중 여러 시점의 화면을 연속으로 캡처합니다."""
    paths = []
    for i in range(count):
        path = f"{prefix}_{i+1}.png"
        res = send_ipc({"action": "capture", "target": "", "path": path}, wait_seconds=8.0 if i == 0 else 2.0)
        paths.append(res.get("path", path))
        if i < count - 1:
            time.sleep(interval)
    return f"Sequence saved: {', '.join(paths)}"


# ... 기존 capture_sequence 함수 하단에 이어서 추가 ...

# [삭제됨 — launch_app] 실행 중인 앱에 "앱을 실행하라"고 요청하는 설계 오류.
# 기동은 프로세스 실행이 담당한다. 필요하면 MCP 호스트가 직접 앱을 띄운다.


@mcp.tool()
def hover_widget(target_object_name: str) -> str:
    """지정된 objectName을 가진 위젯 위에 마우스 커서를 올리는 호버(Hover) 액션을 시뮬레이션합니다."""
    res = send_ipc({"action": "hover", "target": target_object_name})
    return res.get("status", "error")


@mcp.tool()
def press_key(key: str, modifiers: list[str] | None = None) -> str:
    """엔터('Enter'), 탭('Tab') 및 단축키(modifiers 포함) 등의 키보드 입력을 시뮬레이션합니다.
    
    Args:
        key: 입력할 키 이름 (예: "Enter", "Tab", "S", "A")
        modifiers: 함께 누를 보조 키 목록 (예: ["Ctrl"], ["Shift"], ["Ctrl", "Alt"])
    """
    payload: dict[str, object] = {"action": "press_key", "key": key}
    if modifiers:
        payload["modifiers"] = modifiers

    res = send_ipc(payload)
    return res.get("status", "error")


@mcp.tool()
def get_widget_info(target_object_name: str) -> str:
    """지정된 objectName을 가진 특정 위젯의 타입, 활성화 여부(Enabled), 체크 여부, 가시성, 좌표 등 상세 데이터 상태를 조회합니다."""
    res = send_ipc({"action": "widget_info", "target": target_object_name})
    return json.dumps(res, indent=2)


if __name__ == "__main__":
    mcp.run()