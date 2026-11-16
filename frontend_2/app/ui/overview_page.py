"""Overview and future feature placeholders; stage 1 scope only."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)


class OverviewPage(QScrollArea):
    open_storage = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        root = QWidget()
        root.setObjectName("contentRoot")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(30, 28, 30, 28)
        layout.setSpacing(18)
        eyebrow = QLabel("IMAGE DATASET MANAGER")
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)
        heading = QLabel("Обзор системы")
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)
        intro = QLabel("Настольный клиент PySide6 — независимая альтернатива React, работающая с тем же FastAPI.")
        intro.setWordWrap(True)
        intro.setObjectName("muted")
        layout.addWidget(intro)
        welcome = QFrame()
        welcome.setObjectName("welcome")
        wel_layout = QVBoxLayout(welcome)
        wel_layout.setContentsMargins(25, 25, 25, 25)
        title = QLabel("Каркас приложения готов")
        title.setStyleSheet("font-size: 19px; font-weight: 700;")
        title.setWordWrap(True)
        wel_layout.addWidget(title)
        desc = QLabel("SQL (SQLite / PostgreSQL) и S3 обслуживаются общим backend. Проверьте текущее подключение через диагностику.")
        desc.setWordWrap(True)
        wel_layout.addWidget(desc)
        jump = QPushButton("Открыть диагностику хранилища")
        jump.clicked.connect(self.open_storage.emit)
        wel_layout.addWidget(jump)
        layout.addWidget(welcome)
        section = QLabel("Модули приложения")
        section.setObjectName("sectionTitle")
        layout.addWidget(section)
        grid = QGridLayout()
        for i, (name, stage) in enumerate([
            ("Проекты", "Этап 2"), ("Галерея", "Этап 3"),
            ("Аннотации", "Этап 4"), ("Датасеты", "Этап 5"),
            ("Экспорт", "Этап 6"),
        ]):
            card = QFrame()
            card.setObjectName("card")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 16, 16, 16)
            name_label = QLabel(name)
            name_label.setStyleSheet("font-weight: 700; font-size: 14px;")
            card_layout.addWidget(name_label)
            stage_label = QLabel(stage + " · запланировано")
            stage_label.setObjectName("muted")
            card_layout.addWidget(stage_label)
            grid.addWidget(card, i // 2, i % 2)
        layout.addLayout(grid)
        layout.addStretch(1)
        self.setWidget(root)
