"""Light palette compatible with the primary React client's visual language."""
STYLE = """
QWidget { font-family: 'Segoe UI'; font-size: 12px; color: #17243b; }
QMainWindow, QScrollArea, #contentRoot { background: #f6f8fb; }
#sidebar, #topbar { background: #ffffff; }
#sidebar { border-right: 1px solid #e9edf4; }
#topbar { border-bottom: 1px solid #e9edf4; }
QLabel#brand { font-size: 16px; font-weight: 700; }
QLabel#pageTitle { font-size: 27px; font-weight: 700; }
QLabel#sectionTitle { font-size: 16px; font-weight: 700; }
QLabel#eyebrow { color: #4069c8; font-size: 10px; font-weight: 700; }
QLabel#muted { color: #7889a2; }
QLabel#metricTitle { font-size: 11px; color: #8291a5; }
QLabel#metricValue { font-size: 24px; font-weight: 700; }
QLabel#metricSub { color: #91a0b4; font-size: 11px; }
QLabel#successText { color: #138d62; font-weight: 700; }
QLabel#errorText { color: #b44938; }
QFrame#panel, QFrame#card { background: #ffffff; border: 1px solid #e3eaf4; border-radius: 12px; }
QFrame#welcome { background: #2556ad; border-radius: 13px; }
QFrame#welcome QLabel { color: #ffffff; }
QPushButton { border-radius: 8px; background: #ffffff; border: 1px solid #dfe6f0; padding: 9px 14px; font-weight: 600; }
QPushButton:hover { background: #f0f4fb; }
QPushButton:disabled { color: #9ea9b9; background: #f4f6f9; }
QPushButton#primary { color: #ffffff; background: #2556d8; border: 1px solid #2556d8; }
QPushButton#primary:hover { background: #164ac7; }
QPushButton#nav { background: transparent; border: 0; text-align: left; color: #59677d; padding: 13px; }
QPushButton#nav:checked { background: #ebf1ff; color: #2453cd; }
QPushButton#nav:hover { background: #f1f5fc; }
QLineEdit { background: white; border-radius: 8px; border: 1px solid #cdd7e7; padding: 9px; min-height: 22px; }
QLineEdit:focus { border: 1px solid #2556d8; }
QTableWidget { background: white; border: none; alternate-background-color: #f8fafd; gridline-color: #edf1f7; }
QHeaderView::section { background: #f1f5fb; color: #516784; border: none; padding: 9px; font-weight: 700; }
QDialog { background: #f6f8fb; }
"""
