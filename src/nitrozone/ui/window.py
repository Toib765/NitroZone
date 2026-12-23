"""Qt window, navigation, and tray lifetime."""

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QPlainTextEdit,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from nitrozone.ui import components as w
from nitrozone.ui.actions import WindowActionsMixin
from nitrozone.ui.brand import app_icon
from nitrozone.ui.components.layout import (
    Choice,
    button,
    frame,
    label,
    row,
    rule,
)
from nitrozone.ui.icons import icon
from nitrozone.ui.pages.battery import BatteryMixin
from nitrozone.ui.pages.diagnostics import DiagnosticsMixin
from nitrozone.ui.pages.lighting import LightingPageMixin
from nitrozone.ui.pages.overview import OverviewMixin
from nitrozone.ui.pages.system import SystemMixin
from nitrozone.ui.refresh import WindowRefreshMixin
from nitrozone.ui.tray import TrayMixin
from nitrozone.version import VERSION


class NitroWindow(
    OverviewMixin,
    BatteryMixin,
    SystemMixin,
    DiagnosticsMixin,
    LightingPageMixin,
    TrayMixin,
    WindowActionsMixin,
    WindowRefreshMixin,
    QMainWindow,
):
    def __init__(self, core, bridge):
        super().__init__()
        self.core = core
        self.view = core.view
        self.bridge = bridge
        self.selected_zones = {0, 1, 2, 3, "logo"}
        self._dark_bar_applied = False
        self._syncing_ui = False
        self._last_tray_mode = None

        self.setWindowTitle("NitroZone")
        self.preview = "win"
        self.reading, self.power_reading = ({}, []), (None, None)
        self.confirming, self.mux_busy = None, False
        screen = self.screen().availableGeometry()
        self.resize(min(1000, screen.width() - 32), min(810, screen.height() - 56))
        self.setMinimumSize(854, 570)
        self.setWindowIcon(app_icon())

        self._drag_timer = QTimer(self)
        self._drag_timer.setSingleShot(True)
        self._drag_timer.setInterval(90)
        self._drag_timer.timeout.connect(self._flush_drag_color)
        self._pending_color = None

        self._tray_sig = None
        self._build_ui()
        self._no_wheel = w.install_no_wheel(self)
        self._build_tray()

        bridge.power_changed.connect(self.on_power, Qt.ConnectionType.QueuedConnection)
        bridge.mux_finished.connect(self.finish_switch, Qt.ConnectionType.QueuedConnection)
        bridge.notice.connect(self.show_notice, Qt.ConnectionType.QueuedConnection)
        bridge.stale.connect(self.on_stale, Qt.ConnectionType.QueuedConnection)
        bridge.state_changed.connect(self.refresh_all, Qt.ConnectionType.QueuedConnection)
        bridge.telemetry_ready.connect(self.on_telemetry, Qt.ConnectionType.QueuedConnection)
        bridge.fx_preview.connect(self.on_fx_preview, Qt.ConnectionType.QueuedConnection)
        bridge.fx_status.connect(self.on_fx_status, Qt.ConnectionType.QueuedConnection)
        bridge.log_line.connect(self.on_log_line, Qt.ConnectionType.QueuedConnection)
        bridge.show_window.connect(self.bring_to_front, Qt.ConnectionType.QueuedConnection)

        self.log_box.setPlainText(self.core.logger.dump())
        self.log_box.moveCursor(QTextCursor.MoveOperation.End)
        self.refresh_all()

    def showEvent(self, event):
        super().showEvent(event)
        self.core.window_visible = not self.isMinimized()
        if self.core.preview_enabled and self.core.window_visible:
            self.core.post(self.core.replay_preview, key="preview")
        if not self._dark_bar_applied:
            self._dark_bar_applied = True
            w.apply_dark_titlebar(self)

    def hideEvent(self, event):
        self.core.window_visible = False
        super().hideEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.core.window_visible = self.isVisible() and not self.isMinimized()

    def closeEvent(self, event):
        if self.core.demo or not self.tray.isSystemTrayAvailable():
            event.accept()
            QApplication.instance().quit()
        elif self.core.quitting or QApplication.instance().closingDown():
            event.accept()
        else:
            self.log_dialog.hide()
            event.ignore()
            self.hide()

    def prepare_shutdown(self, _manager=None):
        self.core.stop()
        self.tray.hide()
        self.close()

    def bring_to_front(self):
        was_visible = self.core.window_visible
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        self.core.post(self.core.sync_led_from_hw)
        self.core.post(self.core.refresh_graphics)
        # Restoring a window already schedules a fresh telemetry sample.
        if was_visible:
            self.core.post(self.core.refresh_cooling, key="read-cooling")
        self.refresh_all()

    def quit_app(self):
        self.core.stop()
        self.tray.hide()
        QApplication.instance().quit()

    def _build_ui(self):
        root = QWidget()
        root.setObjectName("rootBg")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())
        body = QHBoxLayout()
        body.setSpacing(0)
        body.addWidget(self._build_rail())
        self.stack = QStackedWidget()
        for builder in (self.build_overview, self.build_lighting, self.build_battery, self.build_system, self.build_diagnostics):
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setWidget(builder())
            self.stack.addWidget(area)
        body.addWidget(self.stack, 1)
        outer.addLayout(body, 1)
        self._build_log()
        self.switch_tab(0)

    def _build_header(self):
        top, bar = frame("topBar", QHBoxLayout, (21, 0, 20, 0), 11)
        top.setFixedHeight(68)
        mark = label()
        mark.setFixedSize(36, 36)
        mark.setPixmap(app_icon().pixmap(QSize(36, 36), self.devicePixelRatioF()))
        bar.addWidget(mark)
        bar.addWidget(label("NitroZone", "brand"))
        separator = rule()
        separator.setFixedSize(1, 22)
        bar.addSpacing(6)
        bar.addWidget(separator)
        bar.addSpacing(6)
        model = label(self.core.device_labels[0])
        model.setMaximumWidth(300)
        bar.addWidget(model)
        bar.addStretch()
        context = "Sample data" if self.core.demo else "Windows"
        self.header_version = label(f"{context}    ·    v{VERSION}")
        bar.addWidget(self.header_version)
        if self.core.demo:
            self.environment = Choice(
                "Simulation environment",
                {"win": "Windows demo", "offline": "Offline demo"},
                self.change_preview,
                162,
            )
            bar.addWidget(self.environment)
        return top

    def _build_rail(self):
        rail, layout = frame("rail", pad=(10, 18, 10, 17), gap=6)
        rail.setFixedWidth(167)
        self.navigation = []
        for i, name in enumerate(("Overview", "Lighting", "Battery", "System", "Diagnostics")):
            action = lambda idx=i: self.switch_tab(idx)
            control = button("  " + name, action, "nav", symbol=name)
            control.setFixedHeight(46)
            control.setAccessibleName(name)
            control.setToolTip(f"{name}  ·  Ctrl+{i + 1}")
            QShortcut(f"Ctrl+{i + 1}", self, activated=action)
            layout.addWidget(control)
            self.navigation.append(control)
        layout.addStretch()
        log = button("  Activity log", self.toggle_log, "log", symbol="log")
        log.setFixedHeight(40)
        layout.addWidget(log)
        layout.addSpacing(4)
        layout.addWidget(rule())
        layout.addSpacing(8)
        self.conn_dot = label()
        self.conn_dot.setFixedSize(8, 8)
        self.health = label("", "status")
        self.backend = label("", "small")
        health = row(self.conn_dot, self.health, None)
        health.setContentsMargins(13, 0, 0, 0)
        layout.addLayout(health)
        self.backend.setContentsMargins(13, 0, 0, 0)
        layout.addWidget(self.backend)
        return rail

    def _build_log(self):
        self.log_dialog = QDialog(self)
        self.log_dialog.setWindowTitle("NitroZone  ·  Activity log")
        self.log_dialog.resize(695, 415)
        layout = QVBoxLayout(self.log_dialog)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.document().setMaximumBlockCount(1200)
        layout.addLayout(row(label("Activity log", "cardTitle"), None, button("Clear", self.clear_log)))
        layout.addWidget(self.log_box)
        w.apply_dark_titlebar(self.log_dialog)

    def switch_tab(self, idx):
        if idx != 3 and self.confirming:
            self.cancel_switch()
        self.core.preview_enabled = idx == 1
        self.stack.setCurrentIndex(idx)
        if self.core.preview_enabled and self.core.window_visible:
            self.core.post(self.core.replay_preview, key="preview")
        for i, control in enumerate(self.navigation):
            color = "#5cdcfb" if i == idx else "#a6b3c5"
            control.setIcon(icon(control.accessibleName(), color))
            w.set_accent(control, "on" if i == idx else "")
        if idx == 3 and not self.core.demo:
            self.core.post(self.core.refresh_graphics, key="check-displays")
        if self.writable and (idx == 3 or (idx == 2 and self.view.quiet_hz is None)):
            self.core.post(self.core.refresh_switches, key="read-switches")
