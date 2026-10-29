import json

from PySide6.QtCore import QObject, QPoint, Qt
from PySide6.QtNetwork import QHostAddress, QTcpServer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

_KEY_TABLE = {
    "enter": Qt.Key.Key_Return, "return": Qt.Key.Key_Return,
    "tab": Qt.Key.Key_Tab, "esc": Qt.Key.Key_Escape, "escape": Qt.Key.Key_Escape,
    "space": Qt.Key.Key_Space, "backspace": Qt.Key.Key_Backspace,
    "delete": Qt.Key.Key_Delete, "up": Qt.Key.Key_Up, "down": Qt.Key.Key_Down,
    "left": Qt.Key.Key_Left, "right": Qt.Key.Key_Right,
}
_KEY_TABLE.update({f"f{i}": getattr(Qt.Key, f"Key_F{i}") for i in range(1, 13)})


def _qt_key(name: str):
    """키 이름 → Qt.Key. 한글자 영문은 그대로 (대소문자 무시)."""
    if not name:
        return None
    if len(name) == 1 and name.isascii() and name.isalpha():
        return getattr(Qt.Key, f"Key_{name.upper()}", None)
    return _KEY_TABLE.get(name.strip().lower())


def _qt_mod(name: str):
    return {
        "ctrl": Qt.KeyboardModifier.ControlModifier,
        "control": Qt.KeyboardModifier.ControlModifier,
        "shift": Qt.KeyboardModifier.ShiftModifier,
        "alt": Qt.KeyboardModifier.AltModifier,
        "meta": Qt.KeyboardModifier.MetaModifier,
    }.get(str(name or "").strip().lower(), Qt.KeyboardModifier.NoModifier)


class QtPilotHook(QObject):
    def __init__(self, main_window: QWidget, port: int = 49152):
        super().__init__()
        self.window = main_window
        self.server = QTcpServer(self)
        self.server.newConnection.connect(self._handle_connection)
        self.server.listen(QHostAddress.LocalHost, port)

    def _handle_connection(self):
        socket = self.server.nextPendingConnection()
        socket.readyRead.connect(lambda: self._process_command(socket))

    def _process_command(self, socket):
        raw_data = socket.readAll().data().decode("utf-8")
        try:
            cmd = json.loads(raw_data)
        except json.JSONDecodeError:
            return
        
        action = cmd.get("action")
        response = {"status": "ok"}

        if action == "dump_tree":
            response["widgets"] = [
                {
                    "name": w.objectName(),
                    "class": w.metaObject().className(),
                    "visible": w.isVisible(),
                    "enabled": w.isEnabled(),
                    "text": w.text() if hasattr(w, "text") and callable(w.text) else "",
                }
                for w in self.window.findChildren(QWidget) if w.objectName()
            ]
            response["window_geo"] = [
                self.window.x(), self.window.y(), self.window.width(), self.window.height()
            ]
            if hasattr(self.window, "get_current_app_state"):
                response["app_state"] = self.window.get_current_app_state()

        elif action == "capture":
            target_name = cmd.get("target")
            target = None
            if target_name:
                target = self.window.findChild(QWidget, target_name)
                if not target:
                    for top in QApplication.topLevelWidgets():
                        if top.objectName() == target_name or top.windowTitle() == target_name or type(top).__name__ == target_name:
                            target = top
                            break
            else:
                target = self.window
            if target:
                pixmap = target.grab()
                save_path = cmd.get("path", "ui_debug.png")
                pixmap.save(save_path)
                response["path"] = save_path
            else:
                response = {"status": "error", "message": "Widget not found"}

        elif action == "click":
            target = self.window.findChild(QWidget, cmd.get("target"))
            if target:
                from PySide6.QtWidgets import QAbstractButton
                if isinstance(target, QAbstractButton):
                    target.click()
                else:
                    QTest.mouseClick(target, Qt.MouseButton.LeftButton)
            else:
                response = {"status": "error", "message": "Widget not found"}

        elif action == "click_at":
            target_name = cmd.get("target")
            target = (
                self.window.findChild(QWidget, target_name)
                if target_name else self.window
            )
            if not target:
                response = {"status": "error", "message": "Widget not found"}
            else:
                try:
                    x = int(cmd["x"])
                    y = int(cmd["y"])
                except (KeyError, TypeError, ValueError):
                    response = {
                        "status": "error",
                        "message": "x and y must be integers",
                    }
                else:
                    QTest.mouseClick(
                        target,
                        Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier,
                        QPoint(x, y),
                    )
                    response["clicked_at"] = [x, y]

        elif action == "type":
            target = self.window.findChild(QWidget, cmd.get("target"))
            text = cmd.get("text", "")
            if target:
                target.setFocus()
                from PySide6.QtWidgets import QLineEdit
                if isinstance(target, QLineEdit):
                    target.setText(text)
                else:
                    QTest.keyClicks(target, text)
            else:
                response = {"status": "error", "message": "Widget not found"}

        elif action == "press_enter":
            target_name = cmd.get("target")
            target = self.window.findChild(QWidget, target_name) if target_name else self.window
            if target:
                if hasattr(target, "returnPressed"):
                    target.returnPressed.emit()
                else:
                    QTest.keyClick(target, Qt.Key.Key_Return)
            else:
                response = {"status": "error", "message": "Widget not found"}

        elif action == "hover":
            target = self.window.findChild(QWidget, cmd.get("target"))
            if target:
                QTest.mouseMove(target, target.rect().center())
            else:
                response = {"status": "error", "message": "Widget not found"}

        elif action == "press_key":
            target = QApplication.focusWidget() or self.window
            key = _qt_key(cmd.get("key", ""))
            mods = Qt.KeyboardModifier.NoModifier
            for m in cmd.get("modifiers") or []:
                mods |= _qt_mod(m)
            if key is None:
                response = {"status": "error", "message": f"Unknown key: {cmd.get('key')}"}
            else:
                QTest.keyClick(target, key, mods)

        elif action == "widget_info":
            target = self.window.findChild(QWidget, cmd.get("target"))
            if target:
                response = {
                    "status": "ok",
                    "class": target.metaObject().className(),
                    "enabled": target.isEnabled(),
                    "visible": target.isVisible(),
                    "geometry": [target.x(), target.y(), target.width(), target.height()],
                    "text": target.text() if hasattr(target, "text") and callable(target.text) else "",
                }
            else:
                response = {"status": "error", "message": "Widget not found"}

        # [S-2b] eval 분기 삭제 — 무인증 로컬 RCE. 세션 도구는
        # dump/click/type 등 선언형 액션만 쓴다 (송신처 0건 실측).

        elif action == "resize":
            w = cmd.get("width", 900)
            h = cmd.get("height", 700)
            self.window.resize(w, h)
            response["resized"] = [w, h]

        socket.write(json.dumps(response).encode("utf-8"))
        socket.flush()
        socket.disconnectFromHost()

