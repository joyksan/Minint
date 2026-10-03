import json

from PySide6.QtCore import QObject, Qt
from PySide6.QtNetwork import QHostAddress, QTcpServer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget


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

        elif action == "eval":
            code = cmd.get("code", "")
            try:
                env = {"win": self.window, "app": QApplication.instance()}
                res = eval(code, env)
                response["result"] = str(res)
            except Exception as e:  # noqa: BLE001 — 원격 eval 실행 예외 포획
                response = {"status": "error", "message": str(e)}

        elif action == "resize":
            w = cmd.get("width", 900)
            h = cmd.get("height", 700)
            self.window.resize(w, h)
            response["resized"] = [w, h]

        socket.write(json.dumps(response).encode("utf-8"))
        socket.flush()
        socket.disconnectFromHost()

