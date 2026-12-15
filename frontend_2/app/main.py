"""Entrypoint for the independent desktop client."""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from frontend_2.app.ui.main_window import MainWindow
from frontend_2.app.ui.theme import STYLE
from frontend_2.app.qt_runtime import configure_font_directory


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    smoke = "--smoke-ui" in args
    configure_font_directory()
    app = QApplication.instance() or QApplication(["Image Dataset Manager"])
    app.setApplicationName("Image Dataset Manager · PySide6")
    app.setStyleSheet(STYLE)
    from frontend_2.app.local_launch import take_local_ticket, URL

    local_token = take_local_ticket() if not smoke else None
    window = MainWindow(show_connect_dialog=not smoke and local_token is None)
    if local_token is not None:
        QTimer.singleShot(100, lambda: window.connect_api(URL, local_token))
    if smoke:
        QTimer.singleShot(0, app.quit)
    else:
        window.show()
    return app.exec()
