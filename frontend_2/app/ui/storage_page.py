"""Status and diagnostic view; all network work is delegated to the controller."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QScrollArea, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)


class Metric(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(8)
        title_label = QLabel(title)
        title_label.setObjectName("metricTitle")
        self.value_label = QLabel("—")
        self.value_label.setObjectName("metricValue")
        self.detail_label = QLabel("—")
        self.detail_label.setObjectName("metricSub")
        layout.addWidget(title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.detail_label)
        layout.addStretch(1)
        self.setMinimumHeight(137)

    def update_value(self, value: str, detail: str) -> None:
        self.value_label.setText(value)
        self.detail_label.setText(detail)


class StoragePage(QScrollArea):
    refresh_requested = Signal()
    test_requested = Signal()
    deep_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._build()
        self.reset()

    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("contentRoot")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(30, 28, 30, 28)
        layout.setSpacing(18)
        eyebrow = QLabel("ИНФРАСТРУКТУРА")
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)
        row = QHBoxLayout()
        heading = QLabel("Хранилище данных")
        heading.setObjectName("pageTitle")
        row.addWidget(heading)
        row.addStretch()
        self.refresh_btn = QPushButton("Обновить")
        self.refresh_btn.setObjectName("refreshStatus")
        self.refresh_btn.clicked.connect(self.refresh_requested.emit)
        row.addWidget(self.refresh_btn)
        layout.addLayout(row)
        description = QLabel("Текущий сервер и проверка выбранного SQL или S3-хранилища.")
        description.setObjectName("muted")
        layout.addWidget(description)

        self.error_label = QLabel()
        self.error_label.setObjectName("errorText")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        metrics = QGridLayout()
        metrics.setSpacing(12)
        self.mode = Metric("Режим хранения")
        self.state = Metric("Состояние")
        self.records = Metric("Записи")
        self.blobs = Metric("Оригиналы")
        for idx, metric in enumerate((self.mode, self.state, self.records, self.blobs)):
            metrics.addWidget(metric, idx // 2, idx % 2)
        layout.addLayout(metrics)

        diag = QFrame()
        diag.setObjectName("panel")
        diag_layout = QVBoxLayout(diag)
        diag_layout.setContentsMargins(20, 20, 20, 20)
        diag_layout.setSpacing(12)
        label = QLabel("Проверка чтения и записи")
        label.setObjectName("sectionTitle")
        diag_layout.addWidget(label)
        hint = QLabel("Временно создаёт JSON и бинарный объект, проверяет SHA-256 и удаляет тестовые данные.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        diag_layout.addWidget(hint)
        btn_row = QHBoxLayout()
        self.test_btn = QPushButton("Запустить проверку")
        self.test_btn.setObjectName("primary")
        self.test_btn.clicked.connect(self.test_requested.emit)
        btn_row.addWidget(self.test_btn)
        btn_row.addStretch(1)
        diag_layout.addLayout(btn_row)
        self.result_label = QLabel()
        self.result_label.setObjectName("successText")
        self.result_label.setWordWrap(True)
        diag_layout.addWidget(self.result_label)
        layout.addWidget(diag)
        deep = QPushButton("Глубокая диагностика и отчёты")
        deep.clicked.connect(self.deep_requested.emit)
        layout.addWidget(deep)

        panel = QFrame()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(20, 20, 20, 20)
        config_label = QLabel("Активная конфигурация")
        config_label.setObjectName("sectionTitle")
        panel_layout.addWidget(config_label)
        self.details = QTableWidget(0, 2)
        self.details.setHorizontalHeaderLabels(["Параметр", "Значение"])
        self.details.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.details.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.details.verticalHeader().setVisible(False)
        self.details.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.details.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.details.setAlternatingRowColors(True)
        self.details.setMinimumHeight(150)
        panel_layout.addWidget(self.details)
        layout.addWidget(panel)
        layout.addStretch(1)
        self.setWidget(root)

    def reset(self) -> None:
        self.mode.update_value("—", "Не подключено")
        self.state.update_value("—", "—")
        self.records.update_value("—", "—")
        self.blobs.update_value("—", "—")
        self.details.setRowCount(0)
        self.error_label.clear()
        self.result_label.clear()
        self.set_busy(False, False, connected=False)

    def set_busy(self, refreshing: bool, testing: bool, connected: bool = True) -> None:
        self.refresh_btn.setEnabled(connected and not refreshing and not testing)
        self.test_btn.setEnabled(connected and not refreshing and not testing)
        self.test_btn.setText("Проверка…" if testing else "Запустить проверку")
        self.refresh_btn.setText("Загрузка…" if refreshing else "Обновить")

    def show_error(self, message: str) -> None:
        self.error_label.setText(message)

    def render_status(self, status: dict[str, Any]) -> None:
        self.error_label.clear()
        self.mode.update_value(str(status["mode"]).upper(), str(status["provider"]))
        state = str(status["state"])
        self.state.update_value("Готово" if state == "ready" else state, f"Схема v{status['schema_version']}")
        self.records.update_value(f"{int(status['records_count']):,}".replace(",", " "), "Объекты каталога")
        self.blobs.update_value(f"{int(status['blobs_count']):,}".replace(",", " "), "Бинарные объекты")
        details = {**status.get("details", {}), "API": "/api/v1", "Секреты": "Не отображаются"}
        self.details.setRowCount(len(details))
        for i, (key, value) in enumerate(details.items()):
            self.details.setItem(i, 0, QTableWidgetItem(str(key)))
            self.details.setItem(i, 1, QTableWidgetItem(str(value)))
        self.details.resizeRowsToContents()

    def render_test(self, result: dict[str, Any]) -> None:
        self.error_label.clear()
        if (result.get("ok") is True and result.get("metadata_valid") is True and
                result.get("binary_valid") is True and
                isinstance(result.get("sha256"), str) and len(result["sha256"]) == 64):
            self.result_label.setText(
                "✓ Чтение и запись работают. JSON, бинарные данные, SHA-256 и очистка проверены.\n"
                f"SHA-256: {result['sha256']}"
            )
        else:
            self.result_label.clear()
            self.show_error("Сервер не подтвердил полное прохождение диагностики")
