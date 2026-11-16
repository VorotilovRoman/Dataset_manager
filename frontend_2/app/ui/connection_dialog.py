"""Connection dialog: no token is persisted on disk."""
from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout)

from frontend_2.app.config import DEFAULT_API_URL, read_local_token


class ConnectionDialog(QDialog):
    def __init__(self, current_url: str = DEFAULT_API_URL, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Подключение к FastAPI")
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        heading = QLabel("Подключение к серверу")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        info = QLabel("Используется тот же REST API, что и у React. Токен хранится только в памяти приложения.")
        info.setWordWrap(True)
        info.setObjectName("muted")
        layout.addWidget(info)

        form = QFormLayout()
        self.url_edit = QLineEdit(current_url)
        self.url_edit.setObjectName("backendUrl")
        self.url_edit.setPlaceholderText("http://127.0.0.1:8000")
        self.token_edit = QLineEdit()
        self.token_edit.setObjectName("apiToken")
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_edit.setPlaceholderText("API_TOKEN из корневого .env")
        form.addRow("Адрес backend:", self.url_edit)
        form.addRow("API Token:", self.token_edit)
        layout.addLayout(form)

        actions = QHBoxLayout()
        read_button = QPushButton("Взять токен из .env")
        read_button.setObjectName("loadToken")
        read_button.setToolTip("Только для локальной разработки, не сохраняет токен")
        read_button.clicked.connect(self._load_token)
        actions.addWidget(read_button)
        actions.addStretch(1)
        layout.addLayout(actions)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Подключиться")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Позже")
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _load_token(self) -> None:
        try:
            self.token_edit.setText(read_local_token())
        except ValueError as exc:
            QMessageBox.warning(self, "Токен не найден", str(exc))

    def _accept_if_valid(self) -> None:
        if not self.token_edit.text().strip():
            QMessageBox.warning(self, "Подключение", "Введите токен или выберите «Взять токен из .env»")
            return
        self.accept()

    def credentials(self) -> tuple[str, str]:
        return self.url_edit.text().strip(), self.token_edit.text().strip()
