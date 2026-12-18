"""NitroZone dark appearance."""

DARK_QSS = """
QMainWindow, QWidget#rootBg, QWidget#pageBg {
    background-color: #0b0e14;
    color: #f1f5f9;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 13px;
}
QWidget {
    color: #f1f5f9;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
}
QFrame#topBar {
    background-color: #131824;
    border-bottom: 1px solid rgba(255, 255, 255, 20);
}
QFrame#card {
    background-color: #141a27;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 14px;
}
QFrame#pill {
    background-color: #1a2233;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 14px;
}
QLabel#cardTitle {
    color: #94a3b8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.7px;
}
QLabel#muted {
    color: #94a3b8;
    font-size: 12px;
}
QLabel#badge {
    background-color: #1a2233;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton {
    background-color: #20283a;
    color: #f1f5f9;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 9px;
    padding: 7px 12px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton:hover {
    background-color: #2a354d;
    border-color: rgba(255, 255, 255, 42);
}
QPushButton:pressed {
    background-color: #1a2130;
}
QPushButton[size="sm"] {
    padding: 5px 10px;
    font-size: 11px;
    border-radius: 8px;
}
QPushButton[accent="cyan"] {
    background-color: #00d4ff;
    color: #06111a;
    border-color: #00d4ff;
    font-weight: 700;
}
QPushButton[accent="green"] {
    background-color: #22c55e;
    color: #05140b;
    border-color: #22c55e;
    font-weight: 700;
}
QPushButton[accent="amber"] {
    background-color: #f59e0b;
    color: #161004;
    border-color: #f59e0b;
    font-weight: 700;
}
QPushButton[accent="nitro"] {
    background-color: #ff2a6d;
    color: #ffffff;
    border-color: #ff2a6d;
    font-weight: 700;
}
QPushButton[accent="dangerOff"] {
    background-color: #361825;
    color: #fda4af;
    border-color: #9f1239;
    font-weight: 700;
}
QPushButton#tabBtn {
    background-color: #131824;
    color: #94a3b8;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 10px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#tabBtn:hover {
    background-color: #1a2233;
    color: #f1f5f9;
}
QPushButton#tabBtn[active="true"] {
    background-color: rgba(0, 212, 255, 36);
    color: #00d4ff;
    border-color: rgba(0, 212, 255, 130);
}
QComboBox, QLineEdit, QSpinBox {
    background-color: #20283a;
    color: #f1f5f9;
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 8px;
    padding: 4px 8px;
    font-size: 12px;
}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus {
    border-color: #00d4ff;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #141a27;
    color: #f1f5f9;
    border: 1px solid #2d3952;
    selection-background-color: #00d4ff;
    selection-color: #06111a;
    outline: none;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 14px;
    background: transparent;
    border: none;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #20283a;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #00d4ff;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #00d4ff;
    border: 2px solid #0b0e14;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}
QSlider[tint="red"]::sub-page:horizontal, QSlider[tint="red"]::handle:horizontal { background: #ff4d6d; }
QSlider[tint="green"]::sub-page:horizontal, QSlider[tint="green"]::handle:horizontal { background: #22c55e; }
QSlider[tint="blue"]::sub-page:horizontal, QSlider[tint="blue"]::handle:horizontal { background: #38bdf8; }
QSlider[tint="nitro"]::sub-page:horizontal, QSlider[tint="nitro"]::handle:horizontal { background: #ff2a6d; }
QPlainTextEdit#logBox {
    background-color: #080b10;
    color: #94a3b8;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 10px;
    font-family: Consolas, monospace;
    font-size: 11px;
    padding: 6px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #263147;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QMenu {
    background-color: #131824;
    color: #f1f5f9;
    border: 1px solid #2b364d;
    border-radius: 10px;
    padding: 6px 4px;
}
QMenu::item {
    padding: 6px 24px 6px 14px;
    border-radius: 6px;
    margin: 1px 4px;
}
QMenu::item:selected {
    background-color: #202b40;
    color: #00d4ff;
}
QMenu::separator {
    height: 1px;
    background: rgba(255, 255, 255, 22);
    margin: 5px 10px;
}
QDialog, QMessageBox {
    background-color: #131824;
    color: #f1f5f9;
}
"""
