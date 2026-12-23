"""Native dark surfaces shared by the window, tray, menus and dialogs."""

DARK_QSS = """
QWidget {
    font-family: "Segoe UI", "Inter", "DejaVu Sans";
    font-size: 14px; color: #f1f5fc; selection-color: #f1f5fc; selection-background-color: #205267;
}
QMainWindow, QWidget#rootBg, QWidget#pageBg, QScrollArea, QStackedWidget { background: #0e1116; border: none; }
QDialog, QMenu, QToolTip, QComboBox QAbstractItemView { background: #191e26; }
QFrame#topBar { background: #13171f; border-bottom: 1px solid #2a3240; }
QFrame#rail { background: #13171f; border-right: 1px solid #2a3240; }
QFrame#card { background: #191f27; border: 1px solid #2a3340; border-radius: 14px; }
QFrame#track { background: #10151c; border-radius: 10px; }
QFrame#rule { background: #2a3240; border: none; }
QLabel { background: transparent; border: none; }
QLabel#brand { font-size: 20px; font-weight: 750; letter-spacing: -0.8px; }
QLabel#heading { font-size: 27px; font-weight: 750; letter-spacing: -0.75px; }
QLabel#cardTitle { font-size: 16px; font-weight: 700; letter-spacing: -0.25px; }
QLabel#big { font-size: 40px; font-weight: 600; letter-spacing: -1.5px; }
QLabel#unit { font-size: 18px; color: #a9b5c5; }
QLabel#muted, QLabel#small { color: #a6b3c5; }
QLabel#small { font-size: 13px; }
QLabel#status {font-size: 14px; font-weight: 600;}
QLabel#cyan { color: #5cdcfb; font-weight: 600; }
QLabel#positive { color: #69d9a5; font-weight: 600; }
QLabel#warning { color: #ffc277; }
QLabel#note { background: #192530; color: #b6d8eb; padding: 13px; border-radius: 9px; border: 1px solid #304250; }
QPushButton, QComboBox, QLineEdit, QSpinBox {
    background: #202732; border: 1px solid #333d4b; border-radius: 8px; padding: 8px 12px;
    font-weight: 550; color: #e8eef7;
}
QPushButton:hover, QComboBox:hover { background: #2b3542; border-color: #425263; }
QPushButton:pressed { background: #17212c; }
QPushButton#nav, QPushButton#log, QPushButton#plain, QPushButton#segment {
    color: #acb8c9; background: transparent; border: 1px solid transparent; font-weight: 450;
}
QPushButton#nav, QPushButton#log { font-size: 14px; padding: 0 9px; text-align: left; }
QPushButton#plain { padding: 0; text-align: left; }
QPushButton#plain:hover { color: #ecf9ff; }
QPushButton#nav:hover, QPushButton#log:hover, QPushButton#segment:hover { background: #202833; color: #ecf6ff; }
QPushButton#nav[accent="on"] { color: #5cdcfb; background: #14323d; font-weight: 650; }
QPushButton#segment { padding: 7px 5px; border-radius: 7px; font-weight: 550; }
QPushButton#segment[accent="on"], QPushButton[accent="on"] {
    background: #14333e; color: #63dffa; border: 1px solid #2a6373; font-weight: 650;
}
QPushButton#primary { background: #5cdcfb; color: #0b2230; font-weight: 680; border-color: #5cdcfb; }
QPushButton#primary:hover { background: #8eeaff; }
QPushButton#primary:pressed { background: #39bede; }
QPushButton#mini { padding: 0; }
QPushButton::menu-indicator { image: none; width: 0px; }
QPushButton:disabled, QPushButton#segment:disabled, QComboBox:disabled, QLineEdit:disabled { color: #647180; }
QPushButton#segment[accent="on"]:disabled { color: #9dd9e6; }
QPushButton#primary:disabled { background: #243440; color: #85929f; border-color: #344552; }
QPushButton:focus, QPushButton#nav:focus, QPushButton#segment:focus, QComboBox:focus, QLineEdit:focus, QSpinBox:focus { border-color: #51c5e5; }
QComboBox { background: #1a2029; padding-right: 3px; min-height: 20px; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: none; }
QComboBox QAbstractItemView, QMenu, QToolTip { border: 1px solid #35404e; padding: 5px; outline: 0; }
QComboBox QAbstractItemView::item { padding: 5px 8px; min-height: 20px; }
QMenu::item { padding: 7px 26px 7px 22px; border-radius: 6px; }
QMenu::item:selected, QComboBox QAbstractItemView::item:selected { background: #204252; color: #8ce9ff; }
QMenu::item:disabled { color: #758494; }
QMenu::separator { height: 1px; background: #323c46; margin: 5px 10px; }
QToolTip { color: #dee7f3; padding: 6px; }
QDialog QLabel { color: #e6ecf6; }
QLineEdit, QSpinBox { padding: 4px 7px; background: #10151c; }
QPlainTextEdit { background: #0e1116; color: #b5c6d9; border: 1px solid #2a3240; border-radius: 8px; font: 12px "Consolas", "DejaVu Sans Mono"; padding: 9px; }
QSlider { min-height: 20px; }
QSlider::groove:horizontal { background: #303b49; height: 5px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #4acfe9; border-radius: 2px; }
QSlider::handle:horizontal { background: #77e4fc; width: 14px; margin: -5px 0; border-radius: 7px; }
QSlider[tint="red"]::sub-page:horizontal, QSlider[tint="red"]::handle:horizontal { background: #fa6682; }
QSlider[tint="green"]::sub-page:horizontal, QSlider[tint="green"]::handle:horizontal { background: #65d9aa; }
QSlider[tint="blue"]::sub-page:horizontal, QSlider[tint="blue"]::handle:horizontal { background: #69aaff; }
QSlider::groove:horizontal:disabled { background: #2b333e; }
QSlider::sub-page:horizontal:disabled { background: #394554; }
QSlider::handle:horizontal:disabled { background: #5b697b; }
#effectControls QLabel#cyan:disabled, #effectControls QLabel#muted:disabled { color: #8090a5; }
QProgressBar { background: #303b49; border: none; border-radius: 5px; }
QProgressBar::chunk { background: #66daad; border-radius: 5px; }
QScrollBar:vertical { border: none; background: transparent; width: 8px; margin: 5px 1px; }
QScrollBar::handle:vertical { background: #303b49; border-radius: 3px; min-height: 40px; }
QScrollBar::handle:vertical:hover { background: #49596d; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""
