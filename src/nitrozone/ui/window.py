"""Qt window, navigation, and tray lifetime."""

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from nitrozone.ui import components as w

from nitrozone.version import VERSION
from nitrozone.ui.pages.performance import PerformancePageMixin
from nitrozone.ui.pages.lighting import LightingPageMixin
from nitrozone.ui.tray import TrayMixin
from nitrozone.ui.actions import WindowActionsMixin
from nitrozone.ui.refresh import WindowRefreshMixin


class NitroWindow(
    PerformancePageMixin, LightingPageMixin, TrayMixin, WindowActionsMixin, WindowRefreshMixin, QMainWindow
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

        self.setWindowTitle(f"NitroZone v{VERSION}" + ("  •  DEMO — simulated device" if core.demo else ""))
        self.resize(980, 740)
        self.setMinimumSize(840, 620)
        self.setWindowIcon(w.make_tray_icon(self.view._ls().get("mode", "ent")))

        self._drag_timer = QTimer(self)
        self._drag_timer.setSingleShot(True)
        self._drag_timer.setInterval(90)
        self._drag_timer.timeout.connect(self._flush_drag_color)
        self._pending_color = None

        self._pill_sig = {}
        self._tray_sig = None
        self._build_ui()
        self._no_wheel = w.install_no_wheel(self)
        self._build_tray()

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
        self.core.window_visible = True
        if not self._dark_bar_applied:
            self._dark_bar_applied = True
            w.apply_dark_titlebar(self)

    def closeEvent(self, event):
        if self.core.demo or not self.tray.isSystemTrayAvailable():
            event.accept()
            QApplication.instance().quit()
        elif self.core.quitting or QApplication.instance().closingDown():
            event.accept()
        else:
            event.ignore()
            self.core.window_visible = False
            self.hide()

    def prepare_shutdown(self, _manager=None):
        self.core.stop()
        self.tray.hide()
        self.close()

    def bring_to_front(self):
        self.core.window_visible = True
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        self.core.post(self.core.sync_led_from_hw)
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

        top = QFrame()
        top.setObjectName("topBar")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(16, 10, 16, 10)
        tl.setSpacing(10)

        logo = QLabel("⚡")
        logo.setFixedSize(28, 28)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #00d4ff,stop:1 #ff2a6d);"
            "color: #090c12; font-weight: 900; font-size: 14px; border-radius: 8px;"
        )
        title = QLabel("NITROZONE")
        title.setStyleSheet("font-size: 15px; font-weight: 800; letter-spacing: 0.8px;")
        ver = QLabel("DEMO" if self.core.demo else f"v{VERSION}")
        ver.setObjectName("badge")
        ver.setStyleSheet("color: #94a3b8; border-radius: 10px; padding: 2px 7px;")

        pill = QFrame()
        pill.setObjectName("pill")
        pl = QHBoxLayout(pill)
        pl.setContentsMargins(10, 4, 12, 4)
        pl.setSpacing(8)
        self.conn_dot = QLabel("●")
        self.conn_dot.setStyleSheet("color: #22c55e; font-size: 10px;")
        self.hdr_tele = QLabel("CPU --°C  |  GPU --°C  |  Fans -- / -- RPM")
        self.hdr_tele.setStyleSheet("font-size: 12px; font-weight: 600;")
        pl.addWidget(self.conn_dot)
        pl.addWidget(self.hdr_tele)

        tl.addWidget(logo)
        tl.addWidget(title)
        tl.addWidget(ver)
        tl.addWidget(pill)
        tl.addStretch(1)

        p_lbl = QLabel("Profiles")
        p_lbl.setObjectName("muted")
        tl.addWidget(p_lbl)
        self.prof_layout = QHBoxLayout()
        self.prof_layout.setSpacing(5)
        tl.addLayout(self.prof_layout)
        self.prof_btns = {}

        btn_psave = QPushButton("Save")
        btn_psave.setProperty("size", "sm")
        btn_psave.clicked.connect(lambda: self.request(self.core.save_global_profile))
        btn_pren = QPushButton("Rename")
        btn_pren.setProperty("size", "sm")
        btn_pren.clicked.connect(self.rename_global_dialog)
        tl.addWidget(btn_psave)
        tl.addWidget(btn_pren)
        outer.addWidget(top)

        nav = QHBoxLayout()
        nav.setContentsMargins(16, 10, 16, 4)
        nav.setSpacing(8)
        self.btn_tab_perf = QPushButton("⚡  Performance && System")
        self.btn_tab_perf.setObjectName("tabBtn")
        self.btn_tab_perf.clicked.connect(lambda: self.switch_tab(0))
        self.btn_tab_led = QPushButton("✦  Lighting Studio")
        self.btn_tab_led.setObjectName("tabBtn")
        self.btn_tab_led.clicked.connect(lambda: self.switch_tab(1))
        nav.addWidget(self.btn_tab_perf)
        nav.addWidget(self.btn_tab_led)
        nav.addStretch(1)
        if self.core.demo:
            note = QLabel("Simulated device   •   Changes last for this session")
            note.setStyleSheet("color: #fbbf24; font-weight: 600;")
            nav.addWidget(note)
        outer.addLayout(nav)

        self.stack = QStackedWidget()
        self.perf_scroll = self._wrap_scroll(self._build_perf_page())
        self.led_scroll = self._wrap_scroll(self._build_led_page())
        self.stack.addWidget(self.perf_scroll)
        self.stack.addWidget(self.led_scroll)
        outer.addWidget(self.stack, 1)
        self.switch_tab(0)

    def _wrap_scroll(self, widget):
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        widget.setObjectName("pageBg")
        sc.setWidget(widget)
        return sc

    def switch_tab(self, idx):
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate((self.btn_tab_perf, self.btn_tab_led)):
            b.setProperty("active", "true" if i == idx else "false")
            b.style().unpolish(b)
            b.style().polish(b)
