"""Subtle, state-dependent prompts for the standard annotation and export flow."""


def suggest(button, active):
    if button.property("suggested") == bool(active):
        return
    button.setProperty("suggested", bool(active))
    button.setStyleSheet("""
        QPushButton:enabled {background:#e7f0ff; border:1px solid #83aaf6; color:#184caa;}
        QPushButton:enabled:hover {background:#d5e6ff;}
        QCheckBox:enabled {background:#e7f0ff; color:#184caa; border-radius:4px;}
    """ if active else "")
