"""Render the most recent controller snapshot without sending commands."""

from nitrozone.version import VERSION


class WindowRefreshMixin:
    @property
    def writable(self):
        return self.view.connected and self.preview == "win"

    def change_preview(self, preview):
        if not self.core.demo:
            return
        self._drag_timer.stop()
        self._pending_color = None
        self.preview = preview
        self.confirming = None
        self.refresh_all()

    def refresh_connection(self):
        active = self.writable
        linux = self.preview == "linux"
        color = "#69d9a5" if active else "#a6b3c5" if linux else "#ffc277"
        self.conn_dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
        status = "Driver ready" if active else "Read only" if linux else "Offline"
        if self.core.demo and active:
            status = "Simulated"
        self.health.setText(status)
        self.health.setToolTip(self.view.connection_error or status)
        backend = "Windows · DCHU" if active else "Linux · Preview" if linux else "No connection"
        self.backend.setText(backend)
        self.backend_label.setText(f"{backend}   ·   v{VERSION}")
        reason = self.view.connection_error or "The BIOS driver isn’t ready. Device controls are paused."
        if self.preview == "offline":
            reason = "The simulated driver is offline. Device controls are paused."
        for panel, msg in (
            (self.overview_note, "This read-only Linux preview shows sample CPU and battery data."),
            (self.lighting_note, "The sample Linux device has no keyboard lighting controls."),
            (self.battery_note, "Charge limits are unavailable in this read-only preview."),
            (self.system_note, "The CachyOS preview uses sample data. All device controls are disabled."),
        ):
            panel.setText(msg if linux else reason)
            panel.setVisible(not active)

    def refresh_all(self):
        self._syncing_ui = True
        try:
            self.view = self.core.view
            self.refresh_connection()
            self.refresh_overview(self.writable)
            self.refresh_lighting(self.writable)
            self.refresh_battery(self.writable)
            self.refresh_system(self.writable)
            self._rebuild_tray_menu()
        finally:
            self._syncing_ui = False
